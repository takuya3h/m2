"""完了判定 h（非公式 T-2026-12-07-reclass1-offline-ptower-folda、Task G）。本体の .venv。CPU だけを使う。

読んだ動画が Fold A の train と val だけであることを、本契約が書いた記録から集めて確かめる。
集める先: 全ての run の config.yaml（O/runs/phase1/rc1_*）、解析の置き場の JSON、O の下の JSON（rc1・signals・b・vlm_answers）。
名前に video を含む鍵の値（動画番号の並び・動画番号を鍵にした表・動画番号一つ）を集める。名前に control を含む鍵は
空振りでないことの確認のために置いた存在しない番号（99）なので集めない。
対照: 集めた一覧に test の動画（04）を一つ混ぜた写しでは、同じ検査（common.assert_no_test と、train と val の和に含まれること）が落ちる。

    .venv/bin/python …/h_videos.py --out <json>
"""
from __future__ import annotations

import argparse
import json
import re

import rc_common as R
import yaml
from rc_common import C

VID = re.compile(r"^\d{2}$")


def collect(node, found, src, under_video=False):
    if isinstance(node, dict):
        for k, v in node.items():
            ks = str(k)
            if "control" in ks:
                continue
            if under_video and VID.match(ks):
                found.setdefault(ks, set()).add(src)
            collect(v, found, src, under_video or "video" in ks)
    elif isinstance(node, list):
        for v in node:
            collect(v, found, src, under_video)
    elif under_video and isinstance(node, str) and VID.match(node):
        found.setdefault(node, set()).add(src)


def check(videos, allowed):
    ok_subset = set(videos) <= allowed
    try:
        C.assert_no_test(list(videos), "h")
        ok_test = True
    except RuntimeError:
        ok_test = False
    return ok_subset and ok_test, ok_subset, ok_test


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    split = C.fold_a()
    allowed = set(split["train"]) | set(split["val"])
    found, n_src = {}, {"run_configs": 0, "analysis_json": 0, "store_json": 0}
    for d in sorted((R.O / "runs/phase1").glob("rc1_*/")):
        c = d / "config.yaml"
        if c.exists():
            collect(yaml.safe_load(c.read_text()), found, f"run:{d.name}")
            n_src["run_configs"] += 1
    for p in sorted(R.ANALYSIS.glob("*.json")):
        if p.name == "h_videos.json":
            continue
        collect(json.loads(p.read_text()), found, f"analysis:{p.name}")
        n_src["analysis_json"] += 1
    for sub in ("rc1", "signals", "b", "vlm_answers"):
        for p in sorted((R.O / sub).rglob("*.json")):
            try:
                collect(json.loads(p.read_text()), found, f"store:{p.relative_to(R.O)}")
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            n_src["store_json"] += 1
    videos = sorted(found)
    ok, ok_subset, ok_test = check(videos, allowed)
    ctl_list = sorted(set(videos) | {"04"})
    c_ok, c_subset, c_test = check(ctl_list, allowed)
    out = {"task_id": R.TASK_ID, "sources": n_src, "videos_read": videos,
           "sources_per_video": {v: len(s) for v, s in found.items()},
           "allowed_train_val": sorted(allowed), "h_pass": ok, "subset_of_train_val": ok_subset, "no_test": ok_test,
           "control": {"list": ctl_list, "pass": c_ok, "subset_of_train_val": c_subset, "no_test": c_test,
                       "fails_as_expected": not c_ok}}
    R.write_json(a.out, out)
    print(json.dumps({k: out[k] for k in ("sources", "videos_read", "h_pass")}, ensure_ascii=False), out["control"])


if __name__ == "__main__":
    main()
