"""把持塔の val の予測（evalckpt --save-preds の形）を、今の把持塔の記録と同じ採点で測る。本体の .venv。GPU は使わない。
pycocotools の segm、元の解像度、1 フレームあたり上位 100、術具の 3 クラス（左手・右手・両手）。

    ap <予測>                     AP・AP50・AP75・クラス別
    reproduce                     記録の値の再現（G1、完了判定 b）と対照
    relabel <予測>                M-3: 正解と IoU 0.5 以上で対応した予測のクラスを、正解のクラスに付け替える
    measure                       M-1・M-2・M-3 と対照を records/measure.json にまとめる
    gtcontrol                     正解を予測として入れる（1.0）、左右を入れ替える"""
from __future__ import annotations

import collections
import contextlib
import io
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402

NAMES = {1: "左手", 2: "右手", 3: "両手"}
SWAP = {1: 2, 2: 1, 3: 3}
GT = C.ANN / "withextra/G3fb_val.json"


def slim(rows):
    return [{"image_id": r["image_id"], "category_id": r["category_id"], "segmentation": r["segmentation"], "score": r["score"]} for r in rows]


def ap(rows, gt=None, cats=(1, 2, 3)):
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval as Evaluator
    with contextlib.redirect_stdout(io.StringIO()):
        g = COCO(str(gt or GT))
        ev = Evaluator(g, g.loadRes(slim(rows)), "segm")
        ev.params.imgIds = sorted(g.imgs)
        ev.params.catIds = list(cats)
        ev.evaluate()
        ev.accumulate()
        ev.summarize()
    p = ev.eval["precision"]
    per = {NAMES.get(c, str(c)): float(np.mean(q[q > -1])) for c, q in ((c, p[:, :, k, 0, -1]) for k, c in enumerate(cats))}
    return {"AP": float(ev.stats[0]), "AP50": float(ev.stats[1]), "AP75": float(ev.stats[2]), "per_class": per}


def read(p):
    d = C.load(p)
    return d["results"]["main"] if isinstance(d, dict) else d


def gt_rows(cats=(1, 2, 3)):
    return [{"image_id": a["image_id"], "category_id": a["category_id"], "segmentation": a["segmentation"], "score": 1.0} for a in C.load(GT)["annotations"] if a["category_id"] in cats]


def relabel(rows, one_to_one=True):
    """得点の高い順に、まだ対応していない正解のうち IoU の最も大きいもの（0.5 以上）と 1 対 1 で対応させ、クラスを正解のものにする。
    one_to_one=False は、正解の側の重なりを許す（同じ正解に重なる予測をすべて付け替える）版。"""
    from pycocotools import mask as M
    g, d = collections.defaultdict(list), collections.defaultdict(list)
    for a in gt_rows():
        g[a["image_id"]].append(a)
    for r in slim(rows):
        d[r["image_id"]].append(r)
    out, n, changed = [], 0, 0
    b = lambda s: {"size": s["size"], "counts": s["counts"].encode() if isinstance(s["counts"], str) else s["counts"]}  # noqa: E731
    for im, rs in d.items():
        rs = sorted(rs, key=lambda r: -r["score"])
        gs, used = g.get(im, []), set()
        iou = np.asarray(M.iou([b(r["segmentation"]) for r in rs], [b(x["segmentation"]) for x in gs], [0] * len(gs))) if gs else None
        for i, r in enumerate(rs):
            js = [j for j in range(len(gs)) if j not in used and iou[i, j] >= 0.5] if gs else []
            if js:
                j = max(js, key=lambda j: iou[i, j])
                if one_to_one:
                    used.add(j)
                n += 1
                changed += r["category_id"] != gs[j]["category_id"]
                r = {**r, "category_id": gs[j]["category_id"]}
            out.append(r)
    return out, {"matched": n, "class_changed": changed}


def m3(p):
    rows = read(p)
    a, ca = relabel(rows)
    b, cb = relabel(rows, one_to_one=False)
    g, _ = relabel(gt_rows())
    return {"pred": str(p), "before": ap(rows), "after": ap(a), **ca, "variant_many_to_one": {**ap(b), **cb}, "control_gt_as_prediction": ap(g)["AP"]}


def empty_one(rows):
    """得点の最も高い右手の予測の mask を空にした写し。"""
    from pycocotools import mask as M
    k = max((i for i, r in enumerate(rows) if r["category_id"] == 2), key=lambda i: rows[i]["score"])
    e = M.encode(np.asfortranarray(np.zeros((C.H, C.W), np.uint8)))
    return [*rows[:k], {**rows[k], "segmentation": {"size": [C.H, C.W], "counts": e["counts"].decode()}}, *rows[k + 1:]]


def controls(p):
    rows = read(p)
    g = gt_rows()
    return {"gt_as_prediction": ap(g)["AP"], "gt_left_right_swapped": ap([{**r, "category_id": SWAP[r["category_id"]]} for r in g])["AP"], "pred": str(p), "pred_AP": ap(rows)["AP"],
            "pred_left_right_swapped": ap([{**r, "category_id": SWAP[r["category_id"]]} for r in rows])["AP"], "pred_one_mask_emptied": ap(empty_one(rows))["AP"]}


def reproduce():
    sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_mask_methods/tools"))
    import hmm_eval as E
    hp, gp = C.HMM / "ckpt/ght15_hmm_C2_seed42/preds_best.json", C.OLD / "checks/preds_G3x_all.json"
    hd = E.read(hp)
    h, he = E.mask_ap(hd)["AP"], E.mask_ap(E.empty_one(hd))["AP"]
    c = controls(gp)
    res = {"task_id": C.TASK, "written_at": C.now(), "hand": {"pred": str(hp), "AP": h, "record": C.REF["hand_seed42"], "diff": h - C.REF["hand_seed42"], "one_mask_emptied": he},
           "grasp": {**c, "record": C.REF["grasp_now"], "diff": c["pred_AP"] - C.REF["grasp_now"]}}
    C.write_json(C.REC / "reproduce.json", res)
    return res


def measure():
    """3 章の M-1・M-2・M-3 と対照を records/measure.json にまとめる。"""
    m = C.GT / "measure"
    v = {k: C.load(m / f"eval_{k}.json") for k in ("M1", "M2", "M1swap", "handzero")}
    res = {"task_id": C.TASK, "written_at": C.now(), "frames": v["M1"]["n_images"], "now": C.REF["grasp_now"], "now_handzero_record": C.REF["grasp_now_handzero"],
           **{k: {"AP": d["segm_mAP"], "diff_from_now": d["segm_mAP"] - C.REF["grasp_now"], "per_class": d["per_class_ap"], "hand": d["hand_val"], "hand_zero": d["hand_zero"], "ckpt_sha256": d["ckpt_sha256"]} for k, d in v.items()},
           "M3": m3(C.OLD / "checks/preds_G3x_all.json")}
    res["handzero"]["diff_from_record"] = v["handzero"]["segm_mAP"] - C.REF["grasp_now_handzero"]
    C.write_json(C.REC / "measure.json", res)
    return {k: (res[k]["AP"] if "AP" in res[k] else res[k]["after"]["AP"]) for k in ("M1", "M2", "M1swap", "handzero", "M3")}


if __name__ == "__main__":
    cmd, *rest = sys.argv[1:]
    print({"ap": lambda: ap(read(rest[0])), "reproduce": reproduce, "measure": measure, "relabel": lambda: m3(rest[0]), "gtcontrol": lambda: controls(rest[0])}[cmd]())
