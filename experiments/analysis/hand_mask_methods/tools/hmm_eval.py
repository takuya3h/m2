"""すべての候補を同じ採点で測る（SPEC §4.1、完了判定 e〜g）。本体の .venv。pycocotools、1 画像あたり上位 100。

    mask <名前=予測> ...       mask の AP・AP50・AP75 とクラス別。正解は HTS の hand_seg の mask（val の 1,515 フレーム）
    box  <名前=予測> ...       bounding box の AP。正解は人が描いた側（det4_val.json）。4 クラスと、手だけにまとめたもの
    controls --mask-pred F --box-pred F --cls-pred F         対照
    --out を渡すと、records に書く（同じ名前は置き換える）"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_box_sam3_probe/tools"))
import hbs_common as B  # noqa: E402


def gt_mask():
    return C.load(C.ANN / "H4_val.json")


def gt_box():
    return C.load(C.ANN / "det4_val.json")


def read(p):
    """予測のファイル。COCO の結果の並びか、手の塔の道具が書く形（results の main）。"""
    d = C.load(p)
    return d if isinstance(d, list) else d["results"]["main"]


def rows(p, ids):
    d = p if isinstance(p, list) else read(p)
    bad = {r["image_id"] for r in d} - ids
    assert not bad, f"val に無い image_id {sorted(bad)[:3]}"
    return d


def mask_ap(pred, gt=None):
    g = gt or gt_mask()
    r = B.coco_eval(g["images"], g["annotations"], rows(pred, {i["id"] for i in g["images"]}), "segm", [1, 2, 3, 4])
    return {**r, "per_class": {C.HANDS[c]: v for c, v in r["per_class"].items()}, "per_class_AP50": {C.HANDS[c]: v for c, v in r["per_class_AP50"].items()}}


def box_ap(pred, gt=None, only1=False):
    g = gt or gt_box()
    d = rows(pred, {i["id"] for i in g["images"]})
    hand = B.coco_eval(g["images"], [{**x, "category_id": 0} for x in g["annotations"]], [{**x, "category_id": 0} for x in d], "bbox", [0])
    out = {"hand_only": {k: hand[k] for k in ("AP", "AP50", "AP75", "n_dt", "n_gt")}}
    if not only1:
        r = B.coco_eval(g["images"], g["annotations"], d, "bbox", [0, 1, 2, 3])
        out["4class"] = {**r, "per_class": {C.DET_NAMES[c]: v for c, v in r["per_class"].items()}, "per_class_AP50": {C.DET_NAMES[c]: v for c, v in r["per_class_AP50"].items()}}
    return out


def same_images():
    """mask の正解と bounding box の正解で、image_id とフレームの対応が同じか。"""
    a, b = gt_mask()["images"], gt_box()["images"]
    return {i["id"]: i["stem"] for i in a} == {i["id"]: C.stem(i["file_name"]) for i in b}


def controls(a):
    gm, gb = gt_mask(), gt_box()
    res = {"same_image_ids": same_images(), "val_frames": len(gm["images"]), "val_videos": C.videos_checked([i["stem"] for i in gm["images"]], "採点", "val"), "gt_masks": len(gm["annotations"]), "gt_boxes": len(gb["annotations"])}
    res["mask_gt_as_prediction"] = mask_ap([{"image_id": x["image_id"], "category_id": x["category_id"], "segmentation": x["segmentation"], "score": 1.0} for x in gm["annotations"]])["AP"]
    res["box_gt_as_prediction"] = box_ap([{"image_id": x["image_id"], "category_id": x["category_id"], "bbox": x["bbox"], "score": 1.0} for x in gb["annotations"]])["4class"]["AP"]
    if a.mask_pred:
        d = read(a.mask_pred)
        res["mask_pred"] = a.mask_pred
        res["mask_AP"] = mask_ap(d)["AP"]
        res["mask_AP_swapped_left_right"] = mask_ap([{**r, "category_id": C.SWAP_LR[r["category_id"]]} for r in d])["AP"]
        res["mask_AP_one_mask_emptied"] = mask_ap(empty_one(d))["AP"]
    if a.box_pred:
        d = C.load(a.box_pred)
        m = {x["id"]: x for x in gm["annotations"]}
        hts = {"images": gb["images"], "annotations": [{"id": k, "image_id": x["image_id"], "category_id": x["category_id"] - 1, "bbox": x["bbox"], "area": x["bbox"][2] * x["bbox"][3], "iscrowd": 0} for k, x in m.items()]}
        res["box_pred"] = a.box_pred
        res["box_AP_human"], res["box_AP_hts_bbox_column"] = box_ap(d)["4class"]["AP"], box_ap(d, hts)["4class"]["AP"]
    if a.cls_pred:
        d = C.load(a.cls_pred)
        rng = random.Random(C.SEED)
        res["cls_pred"] = a.cls_pred
        res["cls_AP"] = box_ap(d)["4class"]["AP"]
        res["cls_AP_random_class"] = box_ap([{**r, "category_id": rng.randrange(4)} for r in d])["4class"]["AP"]
    return res


def empty_one(d):
    """正解と最もよく重なる予測（自分の右手、得点の最も高いもの）の mask を空にする。"""
    import numpy as np
    from pycocotools import mask as M
    k = max((i for i, r in enumerate(d) if r["category_id"] == 2), key=lambda i: d[i]["score"])
    e = M.encode(np.asfortranarray(np.zeros((C.H, C.W), np.uint8)))
    return [*d[:k], {**d[k], "segmentation": {"size": [C.H, C.W], "counts": e["counts"].decode()}}, *d[k + 1:]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["mask", "box", "controls"])
    ap.add_argument("items", nargs="*")
    ap.add_argument("--only1", action="store_true")
    ap.add_argument("--mask-pred")
    ap.add_argument("--box-pred")
    ap.add_argument("--cls-pred")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "controls":
        out = controls(a)
        print(out)
        if a.out:
            C.write_json(a.out, {"task_id": C.TASK, **out})
        return
    assert same_images()
    old = C.load(a.out) if a.out and Path(a.out).exists() else {"task_id": C.TASK}
    for it in a.items:
        n, p = it.split("=", 1)
        r = mask_ap(p) if a.cmd == "mask" else box_ap(p, only1=a.only1)
        old[n] = {**r, "pred": p, "pred_sha256": C.sha256(p)}
        print(n, {k: v for k, v in r.items() if k != "per_class_AP50"}, flush=True)
    if a.out:
        C.write_json(a.out, old)


if __name__ == "__main__":
    main()
