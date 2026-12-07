"""完了判定 g（非公式 T-2026-12-07-reclass1-offline-ptower-folda、Task B）。本体の .venv。

付け直しの重み a を 0 にしたときの検出の値が、検出塔の元の val の値と一致するか。付け直した点数は乱数（固定の seed）で与える
（a = 0 では使われないはずなので、どんな値でも元に戻ることを示す）。対照: a = 1 にすると値が変わる。
元の値は二つ: 保存済みの上位 300 件をそのまま評価した値と、確定の検出塔の記録（common.DET_RECORD）。

    .venv/bin/python …/b_rc1_controls.py --out <json>
"""
from __future__ import annotations

import argparse

import numpy as np
import rc_common as R
from rc1_eval import Evaluator
from rc_common import C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ev = Evaluator(procs=3)
    orig = ev.evaluate_original()
    q = np.random.default_rng(5).random(ev.orig.shape)
    r0, r1, rh = ev.evaluate([(q, 0.0), (q, 1.0), (q, 0.5)])
    ev.close()
    out = {"original_saved_top300": orig, "a0_random_q": r0, "a1_random_q": r1, "a0.5_random_q": rh,
           "det_record_AP": C.DET_RECORD["AP"],
           "g_pass": r0["mAP"] == orig["mAP"] == C.DET_RECORD["AP"] and r0["per_class_AP"] == orig["per_class_AP"],
           "g_control_pass": r1["mAP"] != orig["mAP"]}
    R.write_json(a.out, out)
    for k in ("original_saved_top300", "a0_random_q", "a1_random_q", "a0.5_random_q"):
        r = out[k]
        print(k, r["mAP"], r["target_AP"], r["negctl_AP"], r["confusions"], r["boxes_with_teacher"])
    print("excluded", orig["target_excluded"], orig["negctl_excluded"], "g_pass", out["g_pass"], "control", out["g_control_pass"])


if __name__ == "__main__":
    main()
