"""見えている術具すべての事前学習の判定（records/pre_settings.json の読み方）。base の仕上げと、事前学習ありの仕上げを、重みの平均どうし・seed ごとに比べる。GPU は使わない。
IoU ごとの AP と、術具の種類ごとの形の合い方（同じ手の予測、score 0.3 以上との IoU の最大が 0.75 以上の正解の割合）も出す。"""
from __future__ import annotations

import collections
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "grasp_hand_towers_tool15/tools")]
import gtm_common as C  # noqa: E402
import gtm_lr_ideas as I  # noqa: E402
from gtm_lr_errors import rle  # noqa: E402

A = C.GT / "report/lr_avg"
F = {"base 42": A / "ght15_gtmlr_G0_seed42_lowlr/preds_ep00.json", "base 43": C.CKPT / "ght15_gtmlr_G0_seed43_lowlr/preds_ep06.json",
     "pre 42": A / "ght15_gtmlr_G0_seed42_prelowlr/preds_ep00.json", "pre 43": A / "ght15_gtmlr_G0_seed43_prelowlr/preds_ep00.json"}


def one(k):
    from pycocotools import mask as M
    I.RUNS.update(F)
    gt, by = I.coco(), I.load(k)
    r = I.ap(gt, I.flat(by), True)
    kind = {(x["stem"], x["ann_id"]): x["group"] for x in C.load(C.OLD / "ann/G3f_records.json")["records"] if x["part"] == "val"}
    s = collections.defaultdict(list)
    for a in gt.dataset["annotations"]:
        if a["category_id"] < 3:
            q = [p for p in by[a["image_id"]] if p["category_id"] == a["category_id"] and p["score"] >= .3]
            s[kind.get((gt.imgs[a["image_id"]]["stem"], a["source_ann_id"]))].append(float(np.max(M.iou([rle(p["segmentation"]) for p in q], [rle(a["segmentation"])], [0]))) if q else 0.)
    r["種類"] = {n: {"数": len(v), "0.75 以上": float(np.mean(np.array(v) >= .75))} for n, v in s.items()}
    return k, r


if __name__ == "__main__":
    with Pool(4) as p:
        R = dict(p.map(one, F))
    d = {s: R[f"pre {s}"]["AP"] - R[f"base {s}"]["AP"] for s in (42, 43)}
    m = float(np.mean(list(d.values())))
    ok = all(v > 0 for v in d.values()) and m >= .010
    mean = lambda g, f: float(np.mean([f(R[f"{g} {s}"]) for s in (42, 43)]))  # noqa: E731
    out = {"rule": "2 つの seed とも上がり、差の平均が 0.010 以上なら「効いた」と読む（学習の前に決めた）", "AP": {k: v["AP"] for k, v in R.items()}, "diff": d, "diff_mean": m, "effective": ok,
           "by_iou": {t: {g: [mean(g, lambda r, c=c, t=t: r["IoU ごと"][t][c]) for c in (0, 1)] for g in ("base", "pre")} for t in ("0.50", "0.75", "0.90")}, "hand": {g: [mean(g, lambda r, c=c: r[c]) for c in ("左手", "右手")] for g in ("base", "pre")},
           "kind_iou75": {n: {"数": v["数"], **{g: mean(g, lambda r, n=n: r["種類"][n]["0.75 以上"]) for g in ("base", "pre")}} for n, v in R["base 42"]["種類"].items()}, "per_run": R}
    C.write_json(C.REC / "pre_judge.json", {"task_id": C.TASK, "written_at": C.now(), "result": out})
    print({k: round(v, 4) for k, v in out["AP"].items()}, "差", {k: round(v, 4) for k, v in d.items()}, "平均", round(m, 4), "効いた" if ok else "効いたとは読まない")
    print("左右", {g: [round(x, 4) for x in v] for g, v in out["hand"].items()})
    for t, v in out["by_iou"].items():
        print("IoU", t, {g: [round(x, 3) for x in w] for g, w in v.items()})
    for n, v in sorted(out["kind_iou75"].items(), key=lambda x: -x[1]["数"]):
        print(n, v["数"], round(v["base"], 3), "→", round(v["pre"], 3), f"{v['pre'] - v['base']:+.3f}")
