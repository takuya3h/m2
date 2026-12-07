"""再判定 1 の切り出し（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §3.1 の C）。本体の .venv。CPU だけを使う。

元の解像度の画像（data/raw/ego、検出の注釈の file_name）から、上位 10 個の枠（rc1_data の data_{part}.npz の tok の枠）を
各辺 2 割ずつ広げて切り出し（画像の外は画像の端で切る）、縦横 224 に縮めて（PIL の bilinear）uint8 で保存する。
保存先は repo の外（O/rc1/crops_{part}.u8、形 (フレーム × 10, 224, 224, 3)、行はフレームの順 × 枠の順）。画像と切り出しは repo に置かない。

    .venv/bin/python …/rc1_crops.py --part train --procs 24
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import time
from pathlib import Path

import numpy as np
import rc_common as R
from PIL import Image
from rc_common import C

K, SIDE, EXPAND = 10, 224, 0.2


def crop_boxes(args):
    path, boxes = args                                   # boxes (10, 4) cxcywh を画像の大きさで割ったもの
    img = Image.open(path).convert("RGB")
    w, h = img.size
    out = np.zeros((len(boxes), SIDE, SIDE, 3), np.uint8)
    for k, (cx, cy, bw, bh) in enumerate(boxes):
        x0, x1 = (cx - bw / 2) * w, (cx + bw / 2) * w
        y0, y1 = (cy - bh / 2) * h, (cy + bh / 2) * h
        ew, eh = (x1 - x0) * EXPAND, (y1 - y0) * EXPAND
        x0, x1 = max(0.0, x0 - ew), min(float(w), x1 + ew)
        y0, y1 = max(0.0, y0 - eh), min(float(h), y1 + eh)
        if x1 - x0 < 1:
            x1 = min(float(w), x0 + 1)
        if y1 - y0 < 1:
            y1 = min(float(h), y0 + 1)
        out[k] = np.asarray(img.resize((SIDE, SIDE), Image.BILINEAR, box=(x0, y0, x1, y1)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=["train", "val"], required=True)
    ap.add_argument("--procs", type=int, default=24)
    a = ap.parse_args()
    data = R.O / f"rc1/data_{a.part}.npz"
    with np.load(data) as d:
        frames = [str(f) for f in d["frame_ids"]]
        boxes = d["tok"][..., 15:19].astype(np.float64)
    C.assert_no_test(frames, f"rc1_crops {a.part}")
    ann = json.loads((C.DET_ANN_A / f"instances_{a.part}.json").read_text())
    file_of = {Path(im["file_name"]).stem: C.ROOT / "data/raw/ego" / im["file_name"] for im in ann["images"]}
    out_path = R.O / f"rc1/crops_{a.part}.u8"
    mm = np.memmap(out_path, dtype=np.uint8, mode="w+", shape=(len(frames) * K, SIDE, SIDE, 3))
    started = time.monotonic()
    with mp.get_context("fork").Pool(a.procs) as pool:
        for i, arr in enumerate(pool.imap(crop_boxes, ((file_of[f], boxes[i]) for i, f in enumerate(frames)), chunksize=8)):
            mm[i * K:(i + 1) * K] = arr
            if (i + 1) % 1000 == 0:
                print(f"{i + 1}/{len(frames)} {time.monotonic() - started:.0f}s", flush=True)
    mm.flush()
    rec = {"task_id": R.TASK_ID, "part": a.part, "frames": len(frames), "k": K, "side": SIDE, "expand_each_side": EXPAND,
           "resize": "PIL bilinear", "shape": [len(frames) * K, SIDE, SIDE, 3], "dtype": "uint8", "path": str(out_path),
           "boxes_source": str(data), "boxes_source_sha256": C.sha256(data), "videos": sorted({C.video_of(f) for f in frames}),
           "elapsed_seconds": time.monotonic() - started, "mean_pixel": float(np.asarray(mm[::97]).mean())}
    R.write_json(R.O / f"rc1/crops_{a.part}.json", rec)
    print(json.dumps(rec, ensure_ascii=False))


if __name__ == "__main__":
    main()
