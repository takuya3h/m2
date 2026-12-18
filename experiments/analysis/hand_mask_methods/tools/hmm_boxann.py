"""C-3（Mask DINO）と C-4（Mask R-CNN）の学習の注釈を組む。本体の .venv。GPU は使わない。

どちらも mask のほかに bounding box も学ぶ。利用者の決定により、手の bounding box の正解は人が描いた側だけを使うので、
`H4_train.json` の mask のそれぞれに、組になった人の bounding box（`sam_train.json`。同じクラスの中で 1 対 1、IoU 0.5 以上）を `hbox`（xywh）で付ける。
組になる bounding box が無い mask は、box の正解が無いので、この 2 つの候補の学習からだけ除く（数を記録する）。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402


def main():
    d = C.load(C.ANN / "H4_train.json")
    box = {}
    for f in C.load(C.ANN / "sam_train.json"):
        for r in f["rows"]:
            box.setdefault((f["stem"], r["category_id"], r["counts"]), []).append(r["box"])
    sid = {i["id"]: i["stem"] for i in d["images"]}
    sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_mask_methods/tools"))
    from hmm_data import rle
    keep, drop = [], []
    for a in d["annotations"]:
        seg = a["segmentation"]
        c = seg["counts"] if isinstance(seg, dict) and isinstance(seg["counts"], str) else rle(seg)["counts"]
        got = box.get((sid[a["image_id"]], a["category_id"], c))
        if got:
            x0, y0, x1, y1 = got.pop(0)
            keep.append({"id": a["id"], "image_id": a["image_id"], "category_id": a["category_id"], "segmentation": seg, "hbox": [x0, y0, x1 - x0, y1 - y0], "iscrowd": 0, "area": a["area"]})
        else:
            drop.append([sid[a["image_id"]], a["category_id"]])
    left = sum(map(len, box.values()))
    assert left == 0, left
    out = C.ANN / "H4box_train.json"
    C.write_json(out, {**d, "annotations": keep}, indent=None)
    rec = {"task_id": C.TASK, "masks": len(d["annotations"]), "with_human_box": len(keep), "dropped_without_human_box": len(drop), "dropped": drop, "images": len(d["images"]), "sha256": C.sha256(out)}
    C.write_json(C.REC / "boxann.json", rec)
    print({k: v for k, v in rec.items() if k != "dropped"})


if __name__ == "__main__":
    main()
