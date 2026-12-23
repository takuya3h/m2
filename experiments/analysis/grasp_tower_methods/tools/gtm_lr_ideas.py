"""把持塔（2 クラス）の精度を上げる案のうち、学習し直さずに試せるものを、保存してある val の予測で測る（利用者の依頼、2026-12-23）。GPU は使わない。
パラメータは値を見て選ばず、下に書いた 1 通りだけで測る。
- where    AP を IoU の閾値ごと・術具の種類ごとに見る
- top1     1 枚の中で、左手・右手それぞれ score が最も高い 1 個だけを残す（ほかは score を 0.1 倍）。正解は 1 つの手に 1 個まで
- rule     手の塔の予測の手の外接長方形と、予測の術具の外接長方形の IoU が、その画像の中で最大なら そのまま、最大でなければ score を 0.5 倍
- time     前後 1 フレームの同じクラスの予測と IoU 0.3 以上で重なるときの、相手の score の最大の平均を、自分の score と半々で足す
- ens3     3 つの seed の予測を集め、同じクラスで IoU 0.5 以上のものを 1 つにまとめる（score は 3 で割った和、mask は score が最も高いもの）
- bound    術具の mask がすべて正しいとして、手の塔の予測（または正解の手）と「長方形の IoU が最大」の規則だけで持ち手を決めたときの AP"""
from __future__ import annotations

import collections
import contextlib
import io
import json
import re
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "grasp_hand_towers_tool15/tools")]
import gtm_common as C  # noqa: E402
from gtm_lr_errors import rle  # noqa: E402

P = C.GT / "report/lr_preds"
RUNS = {"2cls_s42": P / "2cls_s42_andrew.json", "2cls_s43": P / "2cls_s43_bengio.json", "2cls_s44": P / "2cls_s44_bengio.json"}
GTJ = C.ANN / "lr_withextra/G2b_val.json"


def coco():
    from pycocotools.coco import COCO
    with contextlib.redirect_stdout(io.StringIO()):
        return COCO(str(GTJ))


def ap(gt, rows, per_iou=False):
    from pycocotools.cocoeval import COCOeval as Evaluator
    with contextlib.redirect_stdout(io.StringIO()):
        ev = Evaluator(gt, gt.loadRes([{k: r[k] for k in ("image_id", "category_id", "segmentation", "score")} for r in rows]), "segm")
        ev.params.imgIds, ev.params.catIds = sorted(gt.imgs), [1, 2]
        ev.evaluate()
        ev.accumulate()
    p = ev.eval["precision"][:, :, :, 0, -1]
    r = {"AP": float(p.mean()), "左手": float(p[:, :, 0].mean()), "右手": float(p[:, :, 1].mean())}
    return {**r, "IoU ごと": {f"{t:.2f}": [round(float(p[i, :, c].mean()), 3) for c in (0, 1)] for i, t in enumerate(ev.params.iouThrs)}} if per_iou else r


def load(name):
    from pycocotools import mask as M
    ids = {i["id"] for i in C.load(GTJ)["images"]}
    by = collections.defaultdict(list)
    for r in C.load(RUNS[name])["results"]["main"]:
        if r["image_id"] in ids and r["category_id"] in (1, 2):
            by[r["image_id"]].append({**r, "box": M.toBbox(rle(r["segmentation"])).tolist()})
    return by


def biou(a, b):
    x = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    y = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return x * y / (a[2] * a[3] + b[2] * b[3] - x * y + 1e-9)


def flat(by):
    return [r for v in by.values() for r in v]


def top1(by):
    o = {}
    for i, v in by.items():
        best = {c: max((r["score"] for r in v if r["category_id"] == c), default=0) for c in (1, 2)}
        o[i] = [{**r, "score": r["score"] * (1 if r["score"] == best[r["category_id"]] else .1)} for r in v]
    return o


def hands():
    """手の塔（seed 42）の val の予測から、自分の左手・右手の、score が最も高いもの（0.3 以上）の外接長方形。"""
    from pycocotools import mask as M
    d = C.load(C.HMM / "ckpt/ght15_hmm_C2_seed42/preds_best.json")
    d = d["results"]["main"] if isinstance(d, dict) else d
    st = {i["id"]: i["stem"] for i in C.load(C.HMM / "ann/H4_val.json")["images"]}
    b = {}
    for r in d:
        k = (st[r["image_id"]], r["category_id"])
        if r["category_id"] in (1, 2) and r["score"] >= .3 and r["score"] > b.get(k, (0,))[0]:
            b[k] = (r["score"], M.toBbox(rle(r["segmentation"])).tolist())
    return {k: v[1] for k, v in b.items()}


def rule(by, H, st):
    o = {}
    for i, v in by.items():
        o[i] = []
        for c in (1, 2):
            q = [r for r in v if r["category_id"] == c]
            h = H.get((st[i], c))
            s = [biou(h, r["box"]) if h else 0 for r in q]
            m = max((x for x, r in zip(s, q) if r["score"] >= .3), default=0)
            o[i] += [{**r, "score": r["score"] * (1 if not h or x >= m - 1e-6 else .5)} for x, r in zip(s, q)]
    return o


def around(by, st):
    from pycocotools import mask as M
    at = {s: i for i, s in st.items()}
    o = {}
    for i, v in by.items():
        clip, n = re.fullmatch(r"(.+)_(\d+)", st[i]).groups()
        near = [at[k] for d in (-1, 1) if (k := f"{clip}_{int(n) + d:0{len(n)}d}") in at]
        o[i] = []
        for c in (1, 2):
            q = [r for r in v if r["category_id"] == c]
            sup = np.zeros((len(near), len(q)))
            for a, j in enumerate(near):
                w = [r for r in by[j] if r["category_id"] == c and r["score"] >= .05]
                if q and w:
                    u = np.asarray(M.iou([rle(r["segmentation"]) for r in q], [rle(r["segmentation"]) for r in w], [0] * len(w)))
                    sup[a] = np.where(u >= .3, np.array([r["score"] for r in w])[None], 0).max(1)
            o[i] += [{**r, "score": .5 * r["score"] + .5 * float(sup[:, k].mean())} if near else r for k, r in enumerate(q)]
    return o


def ens(bs):
    from pycocotools import mask as M
    o = {}
    for i in bs[0]:
        o[i] = []
        for c in (1, 2):
            q = sorted([r for b in bs for r in b[i] if r["category_id"] == c and r["score"] >= .01], key=lambda r: -r["score"])
            src = [k for r in q for k, b in enumerate(bs) if any(r is x for x in b[i])]
            if not q:
                continue
            s = [rle(r["segmentation"]) for r in q]
            u = np.asarray(M.iou(s, s, [0] * len(s)))
            used = np.zeros(len(q), bool)
            for k in range(len(q)):
                if used[k]:
                    continue
                g, seen = 0.0, set()
                for j in range(k, len(q)):
                    if not used[j] and u[k, j] >= .5 and src[j] not in seen:
                        seen.add(src[j])
                        used[j] = True
                        g += q[j]["score"]
                o[i].append({**q[k], "score": g / len(bs)})
    return o


def bound(gt, st):
    import ght15_teacher as T
    from grasppilot.grasp_signals import decode
    from pycocotools import mask as M
    _, hb = T.load_coco(T.HTS / "hand_tool_seg/val.json")
    _, tb = T.load_coco(T.HTS / "tool_seg/val.json")
    H = hands()
    enc = lambda a: M.encode(np.asfortranarray(decode(a["segmentation"], C.H, C.W).astype(np.uint8)))  # noqa: E731
    out = {}
    for name in ("正解の手", "手の塔の予測"):
        rows = []
        for i, s in st.items():
            pool = [(t["bbox"], enc(t)) for t in tb.get(s, [])]
            for x in hb[s]:                                                   # tool_seg に無い術具（Mouth Gag など）は、持っている印の mask を候補に足す
                if x["category_id"] in (3, 4):
                    e = enc(x)
                    if not any(M.iou([e], [q], [0])[0][0] >= .5 for _, q in pool):
                        pool.append((x["bbox"], e))
            for c in (1, 2):
                h = H.get((s, c)) if name != "正解の手" else next((x["bbox"] for x in hb[s] if x["category_id"] == c), None)
                if h and pool:
                    v = [biou(h, b) for b, _ in pool]
                    k = int(np.argmax(v))
                    if v[k] > 0:
                        rows.append({"image_id": i, "category_id": c, "segmentation": {"size": [C.H, C.W], "counts": pool[k][1]["counts"].decode()}, "score": .5 + v[k] / 2})
        out[name] = ap(gt, rows)
    return out


def one(n):
    gt, by, H = coco(), load(n), hands()
    st = {i: v["stem"] for i, v in gt.imgs.items()}
    r = {"base": ap(gt, flat(by), True), "top1": ap(gt, flat(top1(by))), "rule": ap(gt, flat(rule(by, H, st))), "time": ap(gt, flat(around(by, st)))}
    r["time+top1"] = ap(gt, flat(top1(around(by, st))))
    r["time+rule+top1"] = ap(gt, flat(top1(rule(around(by, st), H, st))))
    return r


def main():
    with Pool(3) as p:
        res = dict(zip(RUNS, p.map(one, RUNS)))
    gt = coco()
    st = {i: v["stem"] for i, v in gt.imgs.items()}
    e = ens([load(n) for n in RUNS])
    H = hands()
    res["ens3"] = {"ens3": ap(gt, flat(e), True), "ens3+time+top1": ap(gt, flat(top1(around(e, st)))), "ens3+time+rule+top1": ap(gt, flat(top1(rule(around(e, st), H, st))))}
    res["bound"] = bound(gt, st)
    C.write_json(C.REC / "lr_ideas.json", {"task_id": C.TASK, "written_at": C.now(), "note": __doc__, "result": res})
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
