"""完了判定 f の VLM の分（非公式 T-2026-12-07-reclass1-offline-ptower-folda、G3 の後）。本体の .venv。CPU だけを使う。

vlm_signals.py build が書いた VLM の信号（vec）と入れ替え（vec_shuffle）を読むだけで、b_signals.py と同じ比べ方で
値の集まりの hash・対応表どおりか・値が変わった割合を測る。対照は恒等の並べ替え（値が変わった割合 0）。
VLM の答えは選択肢の並びなので、同じ答えのフレームが多く、値が変わった割合は 1 より下がる（値を記録する）。

    .venv/bin/python …/b_signals_vlm.py --out <json>
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import rc_common as R
from b_signals import stats
from rc_common import C
from vlm_signals import MAP


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rep = {"task_id": R.TASK_ID, "mapping_dir": str(MAP), "signals": {}}
    for part in ("train", "val"):
        mp = json.loads((MAP / f"mapping_{part}.json").read_text())["mapping"]
        src, out = R.O / f"signals/vlm/vec_{part}.npz", R.O / f"signals/vlm/vec_shuffle_{part}.npz"
        with np.load(src) as d:
            frames = [str(f) for f in d["frame_ids"]]
            x = d["x"]
        with np.load(out) as d:
            assert [str(f) for f in d["frame_ids"]] == frames
            y = d["x"]
        C.assert_no_test(frames, f"b_signals_vlm {part}")
        ident = {f: f for f in frames}
        rep["signals"][f"vlm/{part}"] = {"source": str(src), "source_sha256": C.sha256(src), "out": str(out),
                                         "out_sha256": C.sha256(out), "mapping_sha256": C.sha256(MAP / f"mapping_{part}.json"),
                                         "shape": list(x.shape), "n_distinct_rows": int(len(np.unique(x, axis=0))),
                                         "shuffle": stats(x, y, frames, mp), "control_identity": stats(x, x, frames, ident)}
    rep["f_pass"] = all(r["shuffle"]["multiset_hash_equal"] and r["shuffle"]["rows_follow_mapping"] for r in rep["signals"].values())
    rep["f_control_pass"] = all(r["control_identity"]["frac_value_changed"] == 0.0 for r in rep["signals"].values())
    R.write_json(a.out, rep)
    for k, r in rep["signals"].items():
        print(k, r["shape"], r["n_distinct_rows"], r["shuffle"])
    print("f_pass", rep["f_pass"], "control", rep["f_control_pass"])


if __name__ == "__main__":
    main()
