"""把持塔（ght15_gtmlr_G0_seed43_prelowlr の最良）を、検出の注釈の train・val の全フレームに当てる（学習しない）。本体の .venv。

12-20 の契約の gtm_tower（モデルの組み立て）と 12-15 の契約の ght15_tower（取り出し・後処理）を読み込んで使う。モデルは 1 回だけ通し、次を保存する。
  <out>_tool.npy   術具の地図 (N, 2, 270, 480) uint8。左・右の順。class_P（score × mask の確率の、画素ごとの最大。足切りなし）→ 4×4 の平均 → 255 倍して丸める（g5_signals と同じ）
  <out>.npz        上位 100 の labels（0 左・1 右）・scores・boxes（mask を囲む長方形、画像の大きさで割った xyxy）。ght15_tower.cmd_infer と同じ並び（score の降順）
  <out>_feat.npz   score 0.5 以上の予測の、decoder の最後の query の embedding（256）と、mask の内側で平均した mask_features（256）
  <out>_rle.npz    --rle のときだけ。二値 mask の COCO RLE（ght15_tower と同じ形）

    GTM_LABELS=lr CUDA_VISIBLE_DEVICES=0 .venv/bin/python b_infer.py --part train --shard 0/4
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_reads  # noqa: E402
import gmd_common as C  # noqa: E402

assert os.environ.get("GTM_LABELS") == "lr"
sys.path.insert(0, str(C.M / "experiments/analysis/grasp_tower_methods/tools"))
import gtm_conds as K  # noqa: E402
import gtm_tower as T  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402

G = T.G
H, W = 1080, 1920


def zero_hands():
    """手の信号が無い train のフレームの、0 の channel を保存先に作る（無い手の信号は 0。SPEC 7.1）。"""
    have = set()
    for p in C.HAND_SIG["train"]:
        have |= set(C.load(str(p) + "_hand_index.json")["frames"])
    lack = [i["stem"] for i in C.det_images("train") if i["stem"] not in have]
    m = np.memmap(str(C.ZERO_HAND) + "_hand.u8", dtype=np.uint8, mode="w+", shape=(len(lack), 2, 540, 960))
    m[:] = 0
    m.flush()
    C.write_json(str(C.ZERO_HAND) + "_hand_index.json", {"frames": lack, "shape": [len(lack), 2, 540, 960], "dtype": "uint8", "rule": "手の信号が無いフレーム。すべて 0"})
    print("手の信号の無い train のフレーム", len(lack))


@torch.no_grad()
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=["train", "val"])
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--rle", action="store_true")
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--zero-hands", action="store_true")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    if a.zero_hands:
        return zero_hands()
    i, n = map(int, a.shard.split("/"))
    gmd_reads.install(f"b_infer_{a.part}_{i}of{n}{a.tag}")
    cond = K.resolve("G0", None)
    T.setup(cond)
    ims = C.det_images(a.part)
    ims = ims[len(ims) * i // n:len(ims) * (i + 1) // n]
    ims = ims[:a.limit or None]
    imgs = [{"id": x["id"], "file_name": "data/raw/ego/" + x["file_name"], "stem": x["stem"], "video": C.video_of(x["stem"]), "height": H, "width": W} for x in ims]
    hs = G.HandStore([str(p) for p in C.HAND_SIG[a.part]] + ([str(C.ZERO_HAND)] if a.part == "train" else []))
    assert all(x["stem"] in hs.where for x in imgs)
    tower = G.tower_of("G2B")
    keep = [c - 1 for c in tower["main"]]
    assert keep == [0, 1]
    model, info = G.load_trained(str(C.TOWER_CKPT), "cnxl", tower["n"], 5)
    head = model.panoptic_head
    cap = {}
    f0 = head._forward_head

    def fh(out, *x, **k):
        cap["emb"] = head.transformer_decoder.post_norm(out)
        return f0(out, *x, **k)
    head._forward_head = fh
    head.pixel_decoder.register_forward_hook(lambda m, x, o: cap.__setitem__("mf", o[0]))
    ds = G.AugDS({"images": imgs, "annotations": []}, False, tower["swap0"], hand=hs)
    loader = torch.utils.data.DataLoader(ds, batch_size=2, shuffle=False, num_workers=a.workers, collate_fn=G.T.collate)  # nosemgrep
    N, K1 = len(imgs), G.TOPK
    out = C.S / f"grasp/{a.part}_{i}of{n}{a.tag}"
    out.parent.mkdir(parents=True, exist_ok=True)
    maps = np.lib.format.open_memmap(str(out) + "_tool.npy", mode="w+", dtype=np.uint8, shape=(N, 2, 270, 480))
    lab, sco, box = np.full((N, K1), -1, np.int16), np.zeros((N, K1), np.float32), np.zeros((N, K1, 4), np.float32)
    ff, fj, fe, fm = [], [], [], []
    rc, ro = [], [0]
    t0, k = time.monotonic(), 0
    ar, ac = torch.arange(H, device="cuda"), torch.arange(W, device="cuda")
    for batch in loader:
        inputs, samples = G.to_inputs(model, batch, training=False)
        cls, masks = head.predict(model.extract_feat(inputs), samples)
        for b, s in enumerate(samples):
            h, w = s.metainfo["img_shape"]
            lb, top, q = G.postprocess(cls[b], None, keep)
            ml = F.interpolate(masks[b][q][:, None, :h, :w], size=(H, W), mode="bilinear", align_corners=False)[:, 0]
            bi = ml > 0
            sc = top * ((ml.sigmoid() * bi).flatten(1).sum(1) / (bi.float().flatten(1).sum(1) + 1e-6))
            o = torch.argsort(sc, descending=True)
            lb, sc, q, ml, bi = lb[o], sc[o], q[o], ml[o], bi[o]
            P = G.GT.class_P(lb, sc, ml.sigmoid(), tower["n"], (H, W))[:2]
            maps[k] = torch.round(F.avg_pool2d(P[None], 4)[0] * 255).clamp(0, 255).to(torch.uint8).cpu().numpy()
            rows, cols = bi.any(2), bi.any(1)
            has = rows.any(1)
            bx = torch.stack([torch.where(cols, ac, W).amin(1) / W, torch.where(rows, ar, H).amin(1) / H, (torch.where(cols, ac, -1).amax(1) + 1) / W, (torch.where(rows, ar, -1).amax(1) + 1) / H], 1).float()
            bx[~has] = 0
            assert batch[b][1]["stem"] == imgs[k]["stem"]
            m = len(lb)
            lab[k, :m], sco[k, :m], box[k, :m] = lb.cpu().numpy(), sc.float().cpu().numpy(), bx.cpu().numpy()
            for j in torch.nonzero((sc >= 0.5) & has)[:, 0].tolist():
                mf = cap["mf"][b]                                             # (256, 詰め物込みの高さ / 4, 幅 / 4)
                g = F.interpolate(masks[b][q[j]][None, None], size=(mf.shape[1] * 4, mf.shape[2] * 4), mode="bilinear", align_corners=False) if masks.shape[-2:] != (mf.shape[1] * 4, mf.shape[2] * 4) else masks[b][q[j]][None, None]
                on = g > 0
                on[..., h:, :] = False
                on[..., :, w:] = False
                wt = F.avg_pool2d(on.float(), 4)[0, 0]
                ff.append(k)
                fj.append(j)
                fe.append(cap["emb"][b][q[j]].float().cpu().numpy())
                fm.append(((mf.float() * wt).flatten(1).sum(1) / wt.sum().clamp_min(1e-6)).cpu().numpy())
            if a.rle:
                for r in G.T.rle_gpu(bi):
                    rc.append(r["counts"])
                    ro.append(ro[-1] + len(r["counts"]))
            k += 1
        if k % 200 < 2:
            print(f"[b_infer] {out.name} {k}/{N} {(time.monotonic() - t0) / k:.3f}s/frame", flush=True)
    assert k == N
    maps.flush()
    ids = np.asarray([x["stem"] for x in imgs])
    np.savez(str(out) + ".npz", frame_ids=ids, labels=lab, scores=sco, boxes=box, class_names=np.asarray(["1", "2"]))
    np.savez(str(out) + "_feat.npz", frame=np.asarray(ff, np.int32), rank=np.asarray(fj, np.int16), emb=np.asarray(fe, np.float32), feat=np.asarray(fm, np.float32))
    if a.rle:
        np.savez(str(out) + "_rle.npz", rle_blob=np.frombuffer(b"".join(rc), np.uint8), rle_offsets=np.asarray(ro, np.int64), mask_hw=np.asarray([H, W]))
    C.write_json(str(out) + "_report.json", {"task_id": C.TASK, **info, "part": a.part, "shard": a.shard, "frames": N, "videos": C.no_test(ids), "preds_ge_0.5": len(ff), "seconds": time.monotonic() - t0,
                                             "gpu_max_memory_MiB": torch.cuda.max_memory_allocated() / 2**20, "hand_prefixes": hs.prefixes, "code_sha256": C.sha256(__file__), "tool_npy_sha256": C.sha256(str(out) + "_tool.npy")})
    print("[b_infer] DONE", out.name, N, round(time.monotonic() - t0), flush=True)


if __name__ == "__main__":
    main()
