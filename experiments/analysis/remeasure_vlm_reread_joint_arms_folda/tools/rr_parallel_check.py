"""並べて回しても値が変わらないことの確かめ（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda、SPEC §3）。本体の .venv。

並べて回した run（rr_sched.py が起動したもの）と、同じ命令に --label _solo を足して機械に他の run が無い状態で回した run を比べる。
工程（rr_joint）: val の確率（val_probs_best.npz）の全要素と epoch ごとの記録（history.json）。
再判定 1（rr_rc1）: val の付け直した点数（val_q_best.npy）の全要素と epoch ごとの記録（history.json）と記録の値。

    .venv/bin/python …/rr_parallel_check.py --out <json> --pairs 名前=並べた実験フォルダ,一本だけの実験フォルダ ...
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import rr_common as RR


def arrays(d):
    p = d / "predictions/val_probs_best.npz"
    if p.exists():
        with np.load(p) as z:
            return {k: z[k] for k in z.files}
    return {"q": np.load(d / "predictions/val_q_best.npy")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--pairs", nargs="+", required=True)
    a = ap.parse_args()
    rows = []
    for spec in a.pairs:
        name, rest = spec.split("=", 1)
        x, y = (Path(p) for p in rest.split(","))
        ax, ay = arrays(x), arrays(y)
        hx, hy = (json.loads((p / "logs/history.json").read_text()) for p in (x, y))
        mx, my = (json.loads((p / "metrics.json").read_text()) for p in (x, y))
        key = "phase_jaccard" if "phase_jaccard" in mx else "mAP"
        same_arr = set(ax) == set(ay) and all(np.array_equal(ax[k], ay[k]) for k in ax)
        rows.append({"name": name, "x": str(x), "y": str(y), "metric": key, "x_value": mx[key], "y_value": my[key],
                     "x_best_epoch": mx["best_epoch"], "y_best_epoch": my["best_epoch"],
                     "arrays_equal": same_arr, "history_equal": hx == hy, "value_equal": mx[key] == my[key],
                     "max_abs_diff": max(float(np.abs(ax[k] - ay[k]).max()) for k in ax) if set(ax) == set(ay) else None,
                     "equal": same_arr and hx == hy and mx[key] == my[key]})
        print({k: rows[-1][k] for k in ("name", "equal", "x_value", "y_value", "max_abs_diff")})
    RR.write_json(a.out, {"task_id": RR.TASK_ID, "pairs": rows, "all_equal": all(r["equal"] for r in rows)})


if __name__ == "__main__":
    main()
