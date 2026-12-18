"""SAM 3 に bounding box を 1 個ずつ渡して mask を得る（SPEC §5.3）。SAM 3 の仮想環境（.venv-sam3）で動かす。重みは変えない。

公式の実装の predict_inst（SAM 1 の課題。画像 1 枚と、1 個の物体を指す bounding box を渡す。公式の例 sam3_for_sam1_task_example.ipynb と同じ）:
multimask_output=False（1 個の bounding box に mask が 1 つ）、bfloat16 の autocast、mask の logit > 0、
288×288 の logit の 256 画素以下の穴を埋めてから（公式の既定。max_hole_area=256）、元の解像度へ bilinear で戻す。文の prompt は使わない。
1 フレームの画像の特徴は 1 回だけ計算し、そのフレームの bounding box を 1 個ずつ渡す（--chunk 1）。
まとめて渡すと bfloat16 の丸めで値がわずかに変わり、同じ bounding box の結果が一緒に渡したものに依る。1 個ずつなら画像と bounding box だけで決まる。

    run   --prompts <jsonl> --out <jsonl> --shard i/n     各行に mask の RLE とモデル自身の score を足す
    check 公開の呼び出し（model.predict_inst）と本道具の値の一致、まとめて渡したときとの違い、重みの読み込みの照合（試走のフレーム）
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from pycocotools import mask as M

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hbs_common as B  # noqa: E402

CODE = B.P / "inputs/sam3_code"
CKPT = B.P / "inputs/sam3_weights/sam3.pt"
warnings.filterwarnings("error", message=".*Skipping the post-processing step.*")     # 穴埋めが黙って飛ばされたら止まる


def build():
    # andrew の既定の LD_LIBRARY_PATH（/usr/local/cuda/lib64、CUDA 12.9）が在ると、torch 同梱の cuBLAS（12.8）の bfloat16 の行列積が
    # CUBLAS_STATUS_INVALID_VALUE で落ちる。このプロセスの環境変数からだけ外して起動する（env -u LD_LIBRARY_PATH）
    assert not os.environ.get("LD_LIBRARY_PATH"), "env -u LD_LIBRARY_PATH で起動する"
    from sam3 import build_sam3_image_model
    from sam3.model.sam3_image_processor import Sam3Processor
    torch.backends.cuda.matmul.allow_tf32 = True       # 公式の例と同じ
    torch.backends.cudnn.allow_tf32 = True
    model = build_sam3_image_model(checkpoint_path=str(CKPT), load_from_HF=False, enable_inst_interactivity=True)
    assert not model.training
    for p in model.parameters():
        p.requires_grad_(False)
    return model, Sam3Processor(model)


def set_features(model, state):
    """model.predict_inst の前半（特徴を predictor に置く）と同じ。同じ画像に何度も渡すため、置いたままにする。"""
    ip = model.inst_interactive_predictor
    _, vf, _, _ = ip.model._prepare_backbone_features(state["backbone_out"]["sam2_backbone_out"])
    vf[-1] = vf[-1] + ip.model.no_mem_embed
    feats = [f.permute(1, 2, 0).view(1, -1, *s) for f, s in zip(vf[::-1], ip._bb_feat_sizes[::-1])][::-1]
    ip._features = {"image_embed": feats[-1], "high_res_feats": feats[:-1]}
    ip._is_image_set, ip._orig_hw = True, [(state["original_height"], state["original_width"])]
    return ip


def predict(ip, boxes, chunk):
    """boxes (n,4) xyxy の画素。返す: 二値の mask (n,H,W)（GPU、chunk ごと）、score。"""
    for k in range(0, len(boxes), chunk):
        mi, pc, pl, bx = ip._prep_prompts(None, None, np.asarray(boxes[k:k + chunk], np.float32), None, True)
        m, s, _ = ip._predict(pc, pl, bx, mi, False)
        yield k, m[:, 0], s[:, 0].float()


def rles(mask):
    """GPU の二値の mask（n,H,W）から COCO の圧縮 RLE。列優先の並びで値の変わる位置を GPU で求める。"""
    n, h, w = mask.shape
    f = mask.permute(0, 2, 1).reshape(n, -1)
    ch = torch.nonzero(f[:, 1:] != f[:, :-1])
    first = f[:, 0].cpu().numpy()
    ch = ch.cpu().numpy()
    sp = np.searchsorted(ch[:, 0], np.arange(n + 1))
    out = []
    for i in range(n):
        e = np.concatenate([[0], ch[sp[i]:sp[i + 1], 1] + 1, [h * w]])
        c = np.diff(e).tolist()
        r = M.frPyObjects({"size": [h, w], "counts": [0, *c] if first[i] else c}, h, w)
        out.append({"size": [h, w], "counts": r["counts"].decode()})
    return out


def frames(path):
    by = collections.OrderedDict()
    for ln in Path(path).open():
        r = json.loads(ln)
        by.setdefault(r["stem"], []).append(r)
    B.videos_checked(by, "sam")
    return by


def image(stem):
    return Image.open(B.PROJ / f"data/raw/ego/val/{stem.split('_')[0]}/{stem}.jpg").convert("RGB")


def cmd_run(a):
    by = frames(a.prompts)
    i, n = map(int, a.shard.split("/"))
    stems = list(by)[i::n]
    if a.limit:
        stems = stems[:a.limit]
    model, proc = build()
    ncount = 0
    te, td = [], []
    torch.cuda.reset_peak_memory_stats()
    t0 = time.monotonic()
    with open(a.out, "w") as f, torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
        for k, s in enumerate(stems):
            im = image(s)
            assert im.size == (B.W, B.H), (s, im.size)
            torch.cuda.synchronize()
            t = time.monotonic()
            ip = set_features(model, proc.set_image(im))
            torch.cuda.synchronize()
            t1 = time.monotonic()
            rows = by[s]
            for j, m, sc in predict(ip, [r["box"] for r in rows], a.chunk):
                for r, rle, q in zip(rows[j:j + a.chunk], rles(m), sc.cpu().tolist()):
                    f.write(json.dumps({**{x: r[x] for x in ("cond", "stem", "ref")}, "sam_score": q, "counts": rle["counts"]}) + "\n")
                    ncount += 1
            te.append(t1 - t)
            td.append((time.monotonic() - t1, len(rows)))
            if k % 50 == 0:
                print(f"[{a.shard}] {k + 1}/{len(stems)} frames {ncount} boxes {time.monotonic() - t0:.0f}s", flush=True)
    res = {"task_id": B.TASK, "prompts": a.prompts, "prompts_sha256": B.sha256(a.prompts), "out": a.out, "out_sha256": B.sha256(a.out), "shard": a.shard, "chunk": a.chunk,
           "frames": len(stems), "boxes": ncount, "videos": B.videos_checked(stems, "sam run"), "seconds_loop": time.monotonic() - t0,
           "image_encode_seconds_median": float(np.median(te[1:] or te)), "decode_seconds_per_box_mean": float(sum(x for x, _ in td) / max(sum(c for _, c in td), 1)),
           "peak_alloc_bytes": int(torch.cuda.max_memory_allocated()), "peak_reserved_bytes": int(torch.cuda.max_memory_reserved()),
           "device": torch.cuda.get_device_name(0), "param_device": str(next(model.parameters()).device), "model_input_resolution": proc.resolution,
           "torch": torch.__version__, "cuda": torch.version.cuda, "python": sys.version.split()[0], "n_params": sum(p.numel() for p in model.parameters()),
           "hole_area": ip._transforms.max_hole_area, "sprinkle_area": ip._transforms.max_sprinkle_area, "mask_threshold": ip.mask_threshold}
    B.write_json(a.report, res)
    print(json.dumps(res, ensure_ascii=False), flush=True)


def load_report(model):
    """checkpoint の鍵と、本道具が使う部分（画像の特徴と、1 個の物体の mask を出す部分）の重みが一致するか。"""
    ck = torch.load(CKPT, map_location="cpu", weights_only=True)
    ck = ck.get("model", ck)
    sd = model.state_dict()
    maps = {"detector.": "", "tracker.": "inst_interactive_predictor.model."}
    seen, eq = set(), 0
    for k, v in ck.items():
        for x, y in maps.items():
            if k.startswith(x) and y + k[len(x):] in sd:
                q = y + k[len(x):]
                seen.add(q)
                eq += bool(torch.equal(sd[q].cpu(), v))
    miss = sorted(set(sd) - seen)
    return {"ckpt_keys": len(ck), "model_keys": len(sd), "model_keys_found_in_ckpt": len(seen), "of_which_equal": eq,
            "model_keys_not_in_ckpt": len(miss), "examples_not_in_ckpt": miss[:8]}


def cmd_check(a):
    """1 個ずつの呼び出しで、公開の predict_inst と本道具が同じ mask と score を返すか。まとめて渡したときの違いも測る。"""
    by = frames(a.prompts)
    model, proc = build()
    n = same_api = same_rle = same_batch = 0
    iou1, ds = [], []
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
        for s in list(by)[:a.limit or None]:
            bx = np.array([r["box"] for r in by[s] if r["cond"] == "gt"], np.float32)
            st = proc.set_image(image(s))
            api = [model.predict_inst(st, point_coords=None, point_labels=None, box=b[None], multimask_output=False) for b in bx]
            ip = set_features(model, proc.set_image(image(s)))
            one = [(m, q) for _, m, q in predict(ip, bx, 1)]
            bat = torch.cat([m for _, m, _ in predict(ip, bx, 64)]).cpu().numpy()
            bsc = torch.cat([q for _, _, q in predict(ip, bx, 64)]).cpu().numpy()
            for i in range(len(bx)):
                n += 1
                o, sc = one[i][0][0].cpu().numpy(), float(one[i][1][0])
                same_api += bool((o == (api[i][0].reshape(B.H, B.W) > 0)).all()) and sc == float(api[i][1].reshape(-1)[0])
                same_rle += bool((M.decode(B.to_rle(rles(one[i][0])[0])).astype(bool) == o).all())
                same_batch += bool((o == bat[i]).all())
                iou1.append(float((o & bat[i]).sum() / max((o | bat[i]).sum(), 1)))
                ds.append(abs(sc - float(bsc[i])))
    res = {"task_id": B.TASK, "n": n, "equal_to_public_predict_inst_one_box": same_api, "rle_roundtrip_equal": same_rle, "equal_one_by_one_vs_batched": same_batch,
           "iou_one_by_one_vs_batched": {"min": min(iou1), "median": float(np.median(iou1))}, "score_abs_diff_max_one_by_one_vs_batched": max(ds),
           "weights": load_report(model)}
    B.write_json(a.report, res)
    print(res)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "check"])
    ap.add_argument("--prompts", required=True)
    ap.add_argument("--out")
    ap.add_argument("--report", required=True)
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--chunk", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    {"run": cmd_run, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
