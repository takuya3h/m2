"""「両手」を使わない把持の教師と、その採点（利用者の方針、2026-12-22: 両手のラベルの精度が悪いので、学習に一切使わず、左手・右手の 2 クラスにする）。
両手の mask が在るフレームには、左手・右手の mask が 1 つも無い（train 1,252 フレーム、val 176 フレーム）。mask だけを消すと、手に持たれた術具を「何も無い」と教えることになるので、フレームごと外す。
    gtm_lr.py ann                      $G/ann/lr_{withextra,noextra}/G2b_{train,val}.json を作る（1 左手、2 右手、3 境界）
    gtm_lr.py rescore <run> …          3 クラスで学習した塔の、保存してある epoch ごとの予測を、左手と右手だけで採点し直す（両手のフレームを外した val）"""
from __future__ import annotations

import collections
import contextlib
import io
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402

CATS = [{"id": 1, "name": "Left Hand Tool"}, {"id": 2, "name": "Right Hand Tool"}, {"id": 3, "name": "Boundary"}]
NEW = {1: 1, 2: 2, 4: 3}


def ann():
    rep = {}
    for k in ("withextra", "noextra"):
        for part in ("train", "val"):
            d = C.load(C.ANN / k / f"G3fb_{part}.json")
            both = {a["image_id"] for a in d["annotations"] if a["category_id"] == 3}
            lost = collections.Counter(a["category_id"] for a in d["annotations"] if a["image_id"] in both)
            assert not lost[1] and not lost[2], lost                                   # 外すフレームに、左手・右手の mask は無い
            ims = [i for i in d["images"] if i["id"] not in both]
            an = [{**a, "category_id": NEW[a["category_id"]]} for a in d["annotations"] if a["image_id"] not in both]
            C.videos_checked([i["stem"] for i in ims], f"{k} {part}", part)
            p = C.ANN / f"lr_{k}/G2b_{part}.json"
            C.write_json(p, {"info": {"description": f"{C.TASK}: 両手のフレームを外した 2 クラス"}, "images": ims, "annotations": an, "categories": CATS}, indent=None)
            rep[f"{k} {part}"] = {"frames": len(ims), "frames_dropped": len(both), "per_class": dict(sorted(collections.Counter(a["category_id"] for a in an).items())), "dropped_per_class_old_id": dict(lost), "sha256": C.sha256(p)}
    C.write_json(C.REC / "lr_teacher.json", {"task_id": C.TASK, "written_at": C.now(), "result": rep})
    print(json.dumps(rep, ensure_ascii=False, indent=1))


def lr_ap(rows, gt, ids):
    from pycocotools.cocoeval import COCOeval as Evaluator
    with contextlib.redirect_stdout(io.StringIO()):
        ev = Evaluator(gt, gt.loadRes([r for r in rows if r["image_id"] in ids and r["category_id"] in (1, 2)]), "segm")
        ev.params.imgIds, ev.params.catIds = sorted(ids), [1, 2]
        ev.evaluate()
        ev.accumulate()
        ev.summarize()
    p = ev.eval["precision"]
    return {"AP": float(ev.stats[0]), "左手": float(np.mean(p[:, :, 0, 0, -1])), "右手": float(np.mean(p[:, :, 1, 0, -1]))}


def rescore(run):
    from pycocotools.coco import COCO
    with contextlib.redirect_stdout(io.StringIO()):
        gt = COCO(str(C.ANN / "lr_withextra/G2b_val.json"))
    ids, out = set(gt.imgs), C.GT / f"report/lr_rescore/{run}.json"
    have = {r["epoch"]: r for r in C.load(out)} if out.exists() else {}
    for p in sorted((C.CKPT / run).glob("preds_ep*.json")):
        e = int(p.stem[-2:])
        if e == 0 or e in have:
            continue
        have[e] = {"epoch": e, **lr_ap(C.load(p)["results"]["main"], gt, ids)}
        C.write_json(out, [have[k] for k in sorted(have)])
        print(run, have[e], flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "ann":
        ann()
    else:
        for r in sys.argv[2:]:
            rescore(r)
