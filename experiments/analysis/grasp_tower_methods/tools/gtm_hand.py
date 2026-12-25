"""手の塔（前の契約の C-2 と同じ構成）の学習と、把持塔へ渡す信号の作成（SPEC 4 章）。本体の .venv。

前の契約の道具 `hmm_tower.py` を変えずに読む。学習の引数は `ght15_tower.py` と同じで、変えるのは --seed（H-1）と --videos（H-2）だけ。
    gtm_hand.py train --tower H4 --arch cnxl --aug lsj ...      学習（契約の名前と W&B の置き場だけを本契約のものにする）
    gtm_hand.py signals --ckpt <重み> --frames <注釈の json> [--videos 01,06,...] --out <接頭辞> [--flip] [--eval-ann <手の注釈>]
信号（1 フレームごと）:
    <接頭辞>_hand.u8 と _hand_index.json   手の channel。今の把持塔と同じ作り方（自分の左手・右手の、score × mask の確率の画素ごとの最大。540×960、uint8）
    <接頭辞>_tok.npz                        G-8 用。decoder の最後の層の embedding（norm の後の 256 次元）と bounding box（mask の外接、画像の大きさで割った xyxy）と score。
                                            自分の左手・右手それぞれ score の上位 4 個（空の mask は除く。足りない所は score 0）。--flip は左右反転した画像に当てた分も書く
                                            （学習の augmentation で反転したフレームに渡す。左右の意味は反転した後の画像のもの）。hand_px は手の channel の値が 128 以上の画素の数
--eval-ann を渡すと、そのフレームでの手の塔の mask の AP（4 クラス）も測る。"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_mask_methods/tools"))
import hmm_tower as HT  # noqa: E402

G = HT.G
G.TASK, G.O = C.TASK, C.GT
PER = 4
ON = 128                       # 手の channel の値がこれ以上の画素を、手の在る画素として数える


def hook_embeddings(head):
    """decoder の最後の層の出力（norm の後。クラスと mask を出す直前の値）を head._last に残す。"""
    f = head._forward_head

    def g(out, *a, **k):
        head._last = head.transformer_decoder.post_norm(out)
        return f(out, *a, **k)
    head._forward_head = g


def boxes_of(b):
    h, w = b.shape[1:]
    rows, cols = b.any(2), b.any(1)
    ar, ac = torch.arange(h, device=b.device), torch.arange(w, device=b.device)
    x = torch.stack([torch.where(cols, ac, w).amin(1) / w, torch.where(rows, ar, h).amin(1) / h, (torch.where(cols, ac, -1).amax(1) + 1) / w, (torch.where(rows, ar, -1).amax(1) + 1) / h], 1).float()
    return x, rows.any(1)


@torch.no_grad()
def run(model, inputs, samples, n, want_masks=True):
    """G.frame_instances と同じ値に、embedding と query の番号を足したもの。"""
    head = model.panoptic_head
    cls, masks = head.predict(model.extract_feat(inputs), samples)
    out = []
    for i, s in enumerate(samples):
        h, w = s.metainfo["img_shape"]
        lb, top, q = G.postprocess(cls[i], None, list(range(n)))
        m = F.interpolate(masks[i][q][:, None, :h, :w], size=(C.H, C.W), mode="bilinear", align_corners=False)[:, 0]
        b = m > 0
        sc = top * ((m.sigmoid() * b).flatten(1).sum(1) / (b.flatten(1).sum(1) + 1e-6))
        box, has = boxes_of(b)
        emb, tb, ts = np.zeros((2 * PER, 256), np.float16), np.zeros((2 * PER, 4), np.float32), np.zeros(2 * PER, np.float32)
        for c in (0, 1):
            k = torch.nonzero((lb == c) & has)[:, 0]
            k = k[torch.argsort(sc[k], descending=True)][:PER]
            j = slice(c * PER, c * PER + len(k))
            emb[j], tb[j], ts[j] = head._last[i][q[k]].float().cpu().numpy(), box[k].cpu().numpy(), sc[k].float().cpu().numpy()
        out.append((lb, sc, m, b, (emb, tb, ts)))
    return out


def cmd_signals(a):
    ims = C.load(a.frames)["images"]
    if a.videos:
        keep = set(a.videos.split(","))
        ims = [i for i in ims if i["video"] in keep]
    ims = [{k: i[k] for k in ("id", "file_name", "stem", "video", "height", "width")} for i in ims][: a.limit or None]
    stems = [i["stem"] for i in ims]
    C.videos_checked(stems, "手の信号", a.part)
    tower = G.tower_of("H4")
    model, info = G.load_trained(a.ckpt, "cnxl", 4, 3)
    hook_embeddings(model.panoptic_head)
    loader = torch.utils.data.DataLoader(G.AugDS({"images": ims, "annotations": []}, False, tower["swap0"]), batch_size=2, shuffle=False, num_workers=a.workers, collate_fn=G.T.collate)  # nosemgrep
    n = len(ims)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    mm = np.memmap(str(out) + "_hand.u8", dtype=np.uint8, mode="w+", shape=(n, 2, *G.HAND_HW))
    nv = 2 if a.flip else 1
    tok = {"emb": np.zeros((n, nv, 2 * PER, 256), np.float16), "box": np.zeros((n, nv, 2 * PER, 4), np.float32), "score": np.zeros((n, nv, 2 * PER), np.float32)}
    px, rows, t0, k = np.zeros((n, 2), np.int64), [], time.monotonic(), 0
    for batch in loader:
        res = run(model, *G.to_inputs(model, batch, training=False), 4)
        flipped = run(model, *G.to_inputs(model, [(x[:, ::-1].copy(), m, t, h) for x, m, t, h in batch], training=False), 4) if a.flip else [None] * len(batch)
        for (lb, sc, m, b, t), f, (_, meta, _, _) in zip(res, flipped, batch):
            assert meta["stem"] == stems[k]
            P = G.GT.class_P(lb, sc, m.sigmoid(), 4, (C.H, C.W))[:2]
            mm[k] = (F.avg_pool2d(P[None], 2)[0].clamp(0, 1) * 255).round().to(torch.uint8).cpu().numpy()
            px[k] = (np.asarray(mm[k]) >= ON).reshape(2, -1).sum(1)
            for v, tk in enumerate([t] + ([f[4]] if f else [])):
                tok["emb"][k, v], tok["box"][k, v], tok["score"][k, v] = tk
            if a.eval_ann:
                for r, s, c in zip(G.T.rle_gpu(b), sc.cpu().numpy(), lb.cpu().numpy()):
                    rows.append({"image_id": meta["stem"], "category_id": int(c) + 1, "segmentation": {"size": r["size"], "counts": r["counts"].decode()}, "score": float(s)})
            k += 1
        if k % 500 < 2:
            print(f"[signals] {out.name} {k}/{n} {(time.monotonic() - t0) / k:.3f}s/frame", flush=True)
    assert k == n
    mm.flush()
    np.savez(str(out) + "_tok.npz", frame_ids=np.asarray(stems), hand_px=px, **tok)
    C.write_json(str(out) + "_hand_index.json", {"frames": stems, "shape": [n, 2, *G.HAND_HW], "dtype": "uint8", "rule": "今の把持塔の手の channel と同じ（ght15_tower.py の infer --hand-out）"}, indent=None)
    rep = {**info, "ckpt_task_id": info["task_id"], "ckpt_videos": info["videos"], "task_id": C.TASK, "kind": "pred", "frames": n, "videos": sorted({i["video"] for i in ims}), "part": a.part, "flip": a.flip, "seconds": time.monotonic() - t0,
           "hand_u8_sha256": C.sha256(str(out) + "_hand.u8"), "tok_sha256": C.sha256(str(out) + "_tok.npz")}
    if a.eval_ann:
        import hmm_eval as E
        g = C.load(a.eval_ann)
        ids = {i["stem"]: i["id"] for i in g["images"] if i["stem"] in set(stems)}
        g = {"images": [i for i in g["images"] if i["stem"] in ids], "annotations": [x for x in g["annotations"] if x["image_id"] in set(ids.values())]}
        r = E.mask_ap([{**x, "image_id": ids[x["image_id"]]} for x in rows], g)
        rep["mask_ap"] = {"frames": len(ids), **{q: r[q] for q in ("AP", "AP50", "AP75", "per_class")}}
    C.write_json(str(out) + "_report.json", rep)
    print("[signals] DONE", json.dumps(rep, ensure_ascii=False), flush=True)


def cmd_gt(a):
    """正解の手の mask（HTS の hand_seg の自分の左手・右手）から、同じ形の手の channel を作る（M-1、G-2）。mask の中を最大の値、外を 0 にし、同じ 2×2 の平均で縮める。"""
    import collections

    from pycocotools import mask as M
    ims = C.load(a.frames)["images"]
    stems = [i["stem"] for i in ims]
    C.videos_checked(stems, "正解の手の channel", a.part)
    want, by, have = set(stems), collections.defaultdict(list), set()
    for p in ["val"] if a.part == "val" else ["train", "extra"]:
        d = C.load(C.PROJ / f"data/annotations/egosurgery_hts/hand_seg/{p}.json")
        m = {i["id"]: Path(i["file_name"]).stem for i in d["images"]}
        have |= want & set(m.values())
        for x in d["annotations"]:
            if x["category_id"] <= 2 and m[x["image_id"]] in want:
                by[m[x["image_id"]]].append(x)
    out, n = Path(a.out), len(stems)
    out.parent.mkdir(parents=True, exist_ok=True)
    mm = np.memmap(str(out) + "_hand.u8", dtype=np.uint8, mode="w+", shape=(n, 2, *G.HAND_HW))
    px = np.zeros((n, 2), np.int64)
    for k, s in enumerate(stems):
        P = np.zeros((2, C.H, C.W), np.float32)
        for x in by[s]:
            P[x["category_id"] - 1] = np.maximum(P[x["category_id"] - 1], M.decode(x["segmentation"]))
        mm[k] = np.round(P.reshape(2, C.H // 2, 2, C.W // 2, 2).mean((2, 4)) * 255).astype(np.uint8)
        px[k] = (np.asarray(mm[k]) >= ON).reshape(2, -1).sum(1)
    mm.flush()
    np.savez(str(out) + "_tok.npz", frame_ids=np.asarray(stems), hand_px=px)
    C.write_json(str(out) + "_hand_index.json", {"frames": stems, "shape": [n, 2, *G.HAND_HW], "dtype": "uint8", "rule": "正解の mask の中を 255、外を 0 とし、2×2 の平均で 540×960 へ縮めた"}, indent=None)
    rep = {"task_id": C.TASK, "kind": "gt", "frames": n, "part": a.part, "videos": sorted({i["video"] for i in ims}), "frames_without_hand_annotation": sorted(want - have), "frames_left_zero": int((px[:, 0] == 0).sum()), "frames_right_zero": int((px[:, 1] == 0).sum()), "hand_u8_sha256": C.sha256(str(out) + "_hand.u8")}
    C.write_json(str(out) + "_report.json", rep)
    print("[gt] DONE", json.dumps(rep, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    if sys.argv[1] not in ("signals", "gt"):
        G.main()
        sys.exit()
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--ckpt")
    ap.add_argument("--frames", required=True)
    ap.add_argument("--part", choices=("train", "val"), required=True)
    ap.add_argument("--videos", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--flip", action="store_true")
    ap.add_argument("--eval-ann", default="")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    {"signals": cmd_signals, "gt": cmd_gt}[a.cmd](a)
