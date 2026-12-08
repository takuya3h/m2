"""完了判定 g（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda）。本体の .venv。CPU だけを使う。

読んだ動画が Fold A の train と val だけであることを、本契約が書いた記録から集めて確かめる。集め方と検査は前の契約の
h_videos.py（collect・check、書き換えない）と同じ: 名前に video を含む鍵の値を集め、名前に control を含む鍵は集めない。
集める先: 本契約の run の config.yaml（O/runs/phase1 と、完了判定 d の対照の O/controls_prev_path）、解析の置き場の JSON、
読み直した答えのファイル名（O/vlm_answers_v1/<動画>.csv）。
対照: 集めた一覧に test の動画（04）を一つ混ぜた写しでは、同じ検査が落ちる。

    .venv/bin/python …/rr_g_videos.py --out <json>
"""
from __future__ import annotations

import argparse
import json

import rr_common as RR
import yaml
from rr_common import C

import h_videos as HV  # 前の契約の検査（collect・check。読むだけ）


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    split = C.fold_a()
    allowed = set(split["train"]) | set(split["val"])
    found, n_src = {}, {"run_configs": 0, "analysis_json": 0, "answer_files": 0}
    for base in (RR.O / "runs/phase1", RR.O / "controls_prev_path/runs/phase1"):
        for d in sorted(base.glob("*/")):
            c = d / "config.yaml"
            if c.exists():
                HV.collect(yaml.safe_load(c.read_text()), found, f"run:{d.name}")
                n_src["run_configs"] += 1
    for p in sorted(RR.ANALYSIS.glob("*.json")):
        if p.name == "g_videos.json":
            continue
        HV.collect(json.loads(p.read_text()), found, f"analysis:{p.name}")
        n_src["analysis_json"] += 1
    for p in sorted((RR.O / "vlm_answers_v1").glob("*.csv")):
        HV.collect({"video": p.stem}, found, f"store:vlm_answers_v1/{p.name}")
        n_src["answer_files"] += 1
    videos = sorted(found)
    ok, ok_subset, ok_test = HV.check(videos, allowed)
    ctl_list = sorted(set(videos) | {"04"})
    c_ok, c_subset, c_test = HV.check(ctl_list, allowed)
    out = {"task_id": RR.TASK_ID, "sources": n_src, "videos_read": videos,
           "sources_per_video": {v: len(s) for v, s in sorted(found.items())},
           "allowed_train_val": sorted(allowed), "g_pass": ok, "subset_of_train_val": ok_subset, "no_test": ok_test,
           "control": {"list": ctl_list, "pass": c_ok, "subset_of_train_val": c_subset, "no_test": c_test,
                       "fails_as_expected": not c_ok}}
    RR.write_json(a.out, out)
    print(json.dumps({k: out[k] for k in ("sources", "videos_read", "g_pass")}, ensure_ascii=False), out["control"])


if __name__ == "__main__":
    main()
