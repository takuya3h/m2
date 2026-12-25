"""左手・右手の誤りの内訳（利用者の質問、2026-12-23）。両手のフレームを外した val の 1,338 フレームで、3 クラスの塔と 2 クラスの塔を同じ数え方で比べる。
    gtm_lr_errors.py <予測> …
- AP・AP50・AP75: 左手と右手のクラスごと（pycocotools）。動画ごとも出す
- 正解から見た内訳: 正解ごとに、mask の IoU が 0.5 以上で対応する予測のうち score の最も高いもののクラス。対応が無ければ、IoU 0.1 以上の予測が在れば「位置ずれ」、無ければ「見逃し」（score 0.05 以上の予測だけを見る）
- AP50 を下げている原因: TIDE（Bolya 2020）と同じ分け方。その種類の誤りだけを直したときに AP50 がどれだけ上がるか"""
from __future__ import annotations

import collections
import contextlib
import io
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402

NAME = {1: "左手", 2: "右手", 3: "両手"}
KINDS = ("左右の取り違え", "両手と予測", "位置ずれ", "二重", "背景", "見逃し")


def rle(s):
    return {"size": s["size"], "counts": s["counts"].encode() if isinstance(s["counts"], str) else s["counts"]}


def coco_ap(gt, rows, ids):
    from pycocotools.cocoeval import COCOeval as Evaluator
    with contextlib.redirect_stdout(io.StringIO()):
        ev = Evaluator(gt, gt.loadRes([dict(r) for r in rows if r["category_id"] in (1, 2) and r["image_id"] in ids]), "segm")
        ev.params.imgIds, ev.params.catIds = sorted(ids), [1, 2]
        ev.evaluate()
        ev.accumulate()
    p = ev.eval["precision"][:, :, :, 0, -1]
    return {NAME[c]: {"AP": float(p[:, :, c - 1].mean()), "AP50": float(p[0, :, c - 1].mean()), "AP75": float(p[5, :, c - 1].mean())} for c in (1, 2)}


def ap50(score, tp, n):
    if not n or not len(score):
        return 0.0
    o = np.argsort(-np.asarray(score), kind="mergesort")
    t = np.cumsum(np.asarray(tp)[o])
    pr = np.maximum.accumulate((t / np.arange(1, len(t) + 1))[::-1])[::-1]
    q = np.searchsorted(t / n, np.linspace(0, 1, 101), side="left")
    return float(np.mean([pr[i] if i < len(pr) else 0 for i in q]))


def main(path):
    from pycocotools import mask as M
    from pycocotools.coco import COCO
    with contextlib.redirect_stdout(io.StringIO()):
        gt = COCO(str(C.ANN / "lr_withextra/G2b_val.json"))
    ids = set(gt.imgs)
    rows = [r for r in C.load(path)["results"]["main"] if r["image_id"] in ids]
    out = {"pred": str(path), "all": coco_ap(gt, rows, ids)}
    for v in ("09", "10"):
        out[f"video{v}"] = coco_ap(gt, rows, {i for i in ids if gt.imgs[i]["video"] == v})
    by, g = collections.defaultdict(list), collections.defaultdict(list)
    for r in rows:
        by[r["image_id"]].append(r)
    for a in gt.dataset["annotations"]:
        if a["category_id"] in (1, 2):
            g[a["image_id"]].append(a)
    view = {1: collections.Counter(), 2: collections.Counter()}
    det, lost = {1: [], 2: []}, {1: 0, 2: 0}                                  # det: (score, 種類, 直したときに当たるか)
    fixable = {k: {1: 0, 2: 0} for k in KINDS}
    n = {c: sum(a["category_id"] == c for v in g.values() for a in v) for c in (1, 2)}
    for i in ids:
        rs, gs = sorted(by[i], key=lambda r: -r["score"]), g[i]
        iou = np.asarray(M.iou([rle(r["segmentation"]) for r in rs], [rle(a["segmentation"]) for a in gs], [0] * len(gs))) if rs and gs else np.zeros((len(rs), len(gs)))
        gc = np.array([a["category_id"] for a in gs], int)
        for j, a in enumerate(gs):
            k = [q for q in range(len(rs)) if iou[q, j] >= .5 and rs[q]["score"] >= .05]
            near = any(iou[q, j] >= .1 and rs[q]["score"] >= .05 for q in range(len(rs)))
            view[a["category_id"]][NAME[rs[k[0]]["category_id"]] if k else "位置ずれ" if near else "見逃し"] += 1
        used, kind = set(), {}
        for q, r in enumerate(rs):                                              # 当たり（同じクラス、IoU 0.5 以上、まだ使っていない正解）
            js = [j for j in range(len(gs)) if gc[j] == r["category_id"] and j not in used and iou[q, j] >= .5]
            if js:
                used.add(max(js, key=lambda j: iou[q, j]))
                kind[q] = "当たり"
        cover = set()
        for q, r in enumerate(rs):
            if q in kind:
                continue
            c = r["category_id"]
            same = iou[q] * (gc == c) if len(gs) else np.zeros(1)
            oth = iou[q] * (gc != c) if len(gs) else np.zeros(1)
            if len(gs) and oth.max() >= .5:
                kind[q], t = "両手と予測" if c == 3 else "左右の取り違え", int(oth.argmax())
            elif c != 3 and len(gs) and .1 <= same.max() < .5:
                kind[q], t = "位置ずれ", int(same.argmax())
            elif c != 3 and len(gs) and same.max() >= .5:
                kind[q], t = "二重", None
            else:
                kind[q], t = "背景", None
            free = t is not None and t not in used and t not in cover
            if free:
                cover.add(t)
            if c != 3 or t is not None:
                tc = int(gc[t]) if t is not None else c
                det[c if c != 3 else tc].append((r["score"], kind[q], free, tc, c))
        for q, r in enumerate(rs):
            if kind[q] == "当たり":
                det[r["category_id"]].append((r["score"], "当たり", False, r["category_id"], r["category_id"]))
        for j in range(len(gs)):
            if j not in used and j not in cover:
                lost[int(gc[j])] += 1
    base = {}
    for c in (1, 2):
        own = [x for x in det[c] if x[4] == c]
        base[c] = ap50([x[0] for x in own], [x[1] == "当たり" for x in own], n[c])
        for k in KINDS:
            if k == "見逃し":
                fixable[k][c] = ap50([x[0] for x in own], [x[1] == "当たり" for x in own], n[c] - lost[c]) - base[c]
                continue
            s, t = [], []
            for x in own:
                if x[1] == k:
                    if k == "位置ずれ" and x[2]:
                        s.append(x[0])
                        t.append(True)
                    continue
                s.append(x[0])
                t.append(x[1] == "当たり")
            if k in ("左右の取り違え", "両手と予測"):                                # 直した予測は、正解のクラスに入る
                for x in det[1] + det[2]:
                    if x[1] == k and x[2] and x[3] == c:
                        s.append(x[0])
                        t.append(True)
            fixable[k][c] = ap50(s, t, n[c]) - base[c]
    out["from_gt"] = {NAME[c]: dict(view[c]) for c in (1, 2)}
    out["ap50_own"] = {NAME[c]: base[c] for c in (1, 2)}
    out["ap50_gain_if_fixed"] = {k: {NAME[c]: fixable[k][c] for c in (1, 2)} for k in KINDS}
    return out


if __name__ == "__main__":
    from multiprocessing import Pool
    with Pool(5) as p:
        res = dict(zip([Path(x).stem for x in sys.argv[1:]], p.map(main, sys.argv[1:])))
    C.write_json(C.REC / "lr_errors.json", {"task_id": C.TASK, "written_at": C.now(), "frames": 1338, "result": res})
    for k, r in res.items():
        print("==", k)
        for q in ("all", "video09", "video10"):
            print("  ", q, {c: {a: round(b, 3) for a, b in v.items()} for c, v in r[q].items()})
        print("   正解から", r["from_gt"])
        print("   AP50", {a: round(b, 3) for a, b in r["ap50_own"].items()}, "直すと上がる幅", {a: {c: round(d, 3) for c, d in b.items()} for a, b in r["ap50_gain_if_fixed"].items()})
