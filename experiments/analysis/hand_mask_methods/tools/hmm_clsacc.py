"""手の検出の予測（score 0.05 以上）を人の bounding box と 1 対 1 に対応づけ、対応したものの左右・自他・4 クラスの正解率を出す。本体の .venv。
対応づけはクラスを使わず、score の高い順に、まだ対応していない正解のうち IoU が最大（0.5 以上）のものへ。score は検出の score（P1・P2 では分類器の確率を掛ける前）。"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402
import numpy as np  # noqa: E402
from pycocotools import mask as MU  # noqa: E402


def matched(pred, gt):
    g, d = defaultdict(list), defaultdict(list)
    for x in gt:
        g[x["image_id"]].append(x)
    for r in pred:
        s = r.get("det_score", r["score"])
        if s >= 0.05:
            d[r["image_id"]].append((s, r))
    out = []
    for i, gs in g.items():
        ds = sorted(d[i], key=lambda t: -t[0])
        if not ds:
            continue
        iou = MU.iou([r["bbox"] for _, r in ds], [x["bbox"] for x in gs], [0] * len(gs))
        free = np.ones(len(gs), bool)
        for k, (_, r) in enumerate(ds):
            v = np.where(free, iou[k], -1)
            j = int(v.argmax())
            if v[j] >= 0.5:
                free[j] = False
                out.append((r["category_id"], gs[j]["category_id"]))
    return np.array(out)


def main():
    gt = C.load(C.ANN / "det4_val.json")["annotations"]
    res = {"task_id": C.TASK, "rule": "score 0.05 以上、IoU 0.5 以上、クラスを使わずに 1 対 1"}
    for m, nm in (("rfdetr", "RF-DETR L"), ("dfine", "D-FINE X")):
        for k, p in (("4", ""), ("1", "P1"), ("1", "P2")):
            run = f"det_{m}{k}_seed42"
            a = matched(C.load(C.P / f"runs/{run}/pred_val{'_' + p if p else ''}.json"), gt)
            q, t = a[:, 0], a[:, 1]
            cm = np.zeros((4, 4), int)
            np.add.at(cm, (t, q), 1)
            res[f"{nm} {k} クラス" + (f"＋{p}" if p else "")] = {"run": run, "part": p, "gt": len(gt), "matched": len(a), "side": float((q % 2 == t % 2).mean()), "owner": float((q // 2 == t // 2).mean()), "four": float((q == t).mean()), "confusion_gt_by_pred": cm.tolist()}
    C.write_json(C.REC / "cls_accuracy.json", res)
    for k, v in res.items():
        print(k, v)


if __name__ == "__main__":
    main()
