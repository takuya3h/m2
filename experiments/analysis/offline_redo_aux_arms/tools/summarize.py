"""aggregate.json から RESULT.md §3 の要約（4 epoch 目、群と W ごと）を markdown で書く。本体の .venv。

    summarize.py --agg $OUT/aggregate.json --out $OUT/summary.md
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

BAND = 0.015


def f4(x):
    return "—" if x is None else f"{x:+.4f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agg", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    o = json.loads(Path(a.agg).read_text())
    L = ["| 群 | W | 腕の数 | 本契約 − 元（6 工程）の平均 | 最小 | 最大 | W1 の腕 − TO42 単独（6 工程）の平均 |", "|---|---|---|---|---|---|---|"]
    for g in ("1", "2", "3", "4"):
        for w in ("W1", "W2", "W3"):
            rs = [r for r in o["rows"] if r["key"][0] == g and r["key"][5] == w and r["key"][6] == 4]
            if not rs:
                continue
            d = [r["d"]["six"] for r in rs]
            t = [x["six"] for x in o["w1_minus_to42"] if x["key"][0] == g and x["key"][6] == 4] if w == "W1" else []
            L.append(f"| {g} | {w} | {len(rs)} | {f4(float(np.mean(d)))} | {f4(min(d))} | {f4(max(d))} | "
                     f"{f4(float(np.mean(t))) if t else '—'} |")
    L += ["", "主な差（§7 の元の契約の差、4 epoch 目、6 工程）: ±0.015 の外の数（本契約 / 元）と、本契約の値の範囲", "",
          "| 群 | 差 | W | 組 | 外（本契約） | 外（元） | 本契約の最小 | 最大 | 元の最小 | 最大 |", "|---|---|---|---|---|---|---|---|---|---|"]
    labels = []
    for d in o["main_diffs"]:
        lab = d["label"]
        if d["group"] == "2":
            lab = "vlm_x − vlm_x_shuf" if "_shuf" in lab else "vlm_x − empty"
        if d["group"] == "3" and lab.endswith("-S"):
            lab = "c-noCF − c-S"
        key = (d["group"], lab)
        if key not in labels:
            labels.append(key)
    for g, lab in labels:
        for w in ("W1", "W2", "W3"):
            ds = [d for d in o["main_diffs"] if d["group"] == g and d["scope"] == w and d["epoch"] == 4 and d["new"] and d["orig"]
                  and (d["label"] == lab or (lab == "vlm_x − vlm_x_shuf" and "_shuf" in d["label"])
                       or (lab == "vlm_x − empty" and g == "2" and d["label"].endswith("− empty"))
                       or (lab == "c-noCF − c-S" and g == "3" and d["label"].endswith("-S")
                           and not (d["label"].split("-noCF")[0] in ("D", "DG", "DH") and d["setting"].endswith("L2"))))]
            if g == "3" and lab == "DG-noCF − D-noCF":           # 辺の無い腕どうしは L2 の設定が L1 の値の写し
                ds = [d for d in ds if not d["setting"].endswith("L2")]
            if not ds:
                continue
            n = [d["new"]["six"] for d in ds]
            r = [d["orig"]["six"] for d in ds]
            L.append(f"| {g} | {lab} | {w} | {len(ds)} | {sum(abs(x) > BAND for x in n)} | {sum(abs(x) > BAND for x in r)} | "
                     f"{f4(min(n))} | {f4(max(n))} | {f4(min(r))} | {f4(max(r))} |")
    L += ["", "指標がちょうど同じになった差の数（4 epoch 目、主な差。6 工程 / acc / 7 工程）: " + "、".join(
        f"{k.replace(':ep4', '')} {v['six']}/{v['acc']}/{v['seven']}（{v['n']} 中）" for k, v in sorted(o["ties"].items()) if ":ep4:" in k)]
    Path(a.out).write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
