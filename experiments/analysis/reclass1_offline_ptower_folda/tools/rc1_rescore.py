"""3.3 の付け直した点数で D3-L2 の信号を作る（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §3.3・§5.2）。本体の .venv。

選んだ腕（9 節の規則、aggregate.select_rc1）の点数を、交差適合で作る:
- train: train の動画を検出塔の交差適合と同じ二つ（H1・H2）に分け、片方で再判定 1（C を使う腕は切り出しの画像モデルも）を学び、
  学んでいない側の枠に点数を出す（rc1_train --cf-half、rc1_cropnet --train-half）。腕の採った学習率の水準・seed 42
- val: train の全部で学んだ再判定 1（選んだ腕の seed 42 の run）が点数を出す
最終の点数は (1 − a) p + a q（p は元の点数、q は付け直した点数、a は選んだ腕の seed 42 の run が val で選んだ値）。
D3-L2 のトークン（D0-INST-UQ の先頭 10 行の［15 クラスの点数｜枠 4｜埋め込み 256］）の 15 クラスの点数だけを最終の点数に替え、
O/signals/d3/rescored_{train,val}.npz に書く（枠と埋め込みは元のまま）。

    build --full-run <選んだ腕の seed 42 の実験フォルダ> --cf-runs <H1 の run> <H2 の run> --out <json>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import rc_common as R
from rc_common import C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build"])
    ap.add_argument("--full-run", required=True)
    ap.add_argument("--cf-runs", nargs=2, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    full = Path(a.full_run)
    fm = json.loads((full / "metrics.json").read_text())
    alpha = float(fm["best_a"])
    rep = {"full_run": str(full), "a": alpha, "cf_runs": a.cf_runs, "parts": {}}
    for part in ("train", "val"):
        with np.load(R.O / f"rc1/data_{part}.npz") as d:
            frames = [str(f) for f in d["frame_ids"]]
            tok = d["tok"].astype(np.float32)
        p = tok[..., :15].astype(np.float64)
        if part == "val":
            q = np.load(full / "predictions/val_q_best.npy").astype(np.float64)
            src = {"val": str(full / "predictions/val_q_best.npy")}
        else:
            q = np.full(p.shape, np.nan)
            flat = q.reshape(-1, 15)
            src = {}
            for run in a.cf_runs:
                run = Path(run)
                m = json.loads((run / "metrics.json").read_text())
                rows = np.load(run / "predictions/train_rows_other_half.npy")
                qo = np.load(run / "predictions/train_q_other_half.npy").astype(np.float64)
                if np.isfinite(flat[rows]).any():
                    raise SystemExit("二つの半分の枠が重なる")
                flat[rows] = qo
                src[m["other_half"]] = str(run)
            if not np.isfinite(q).all():
                raise SystemExit("付け直した点数の無い train の枠がある")
            vids_by_half = {}
            for h, vids in R.HALVES.items():
                vids_by_half[h] = sorted({C.video_of(f) for f in frames} & set(vids))
            rep["train_halves"] = vids_by_half
        final = (1.0 - alpha) * p + alpha * q
        x = tok.copy()
        x[..., :15] = final.astype(np.float32)
        out = R.O / f"signals/d3/rescored_{part}.npz"
        sha = C.save_signal(out, frames, x)
        rep["parts"][part] = {"frames": len(frames), "out": str(out), "out_sha256": sha, "q_sources": src,
                              "unchanged_box_and_embedding": bool(np.array_equal(x[..., 15:], tok[..., 15:])),
                              "mean_abs_score_change": float(np.abs(final - p).mean())}
    R.write_json(a.out, rep)
    print(json.dumps(rep, ensure_ascii=False)[:1000])


if __name__ == "__main__":
    main()
