"""把持の正解のうち「両手」の付け方を調べる（利用者の依頼、2026-12-22）。正解・指標・学習は変えない。本体の .venv、GPU は使わない。
    two_hands_check.py measure   術具ごとに、自分の左手・右手の正解の mask までの最短の距離（画素、1080×1920）を測り、保存先に書く
    two_hands_check.py table     接していない手の割合と、前後のフレームで持ち手の正解が入れ替わる数を records/two_hands.json に書く"""
from __future__ import annotations

import collections
import re
import sys
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402

OUT = C.GT / "report/two_hands_dist.json"
SIDE = {1: "左手", 2: "右手", 3: "両手"}


def _dec(s):
    from pycocotools import mask as M
    if isinstance(s, dict) and isinstance(s["counts"], str):
        s = {"size": s["size"], "counts": s["counts"].encode()}
    return M.decode(s)[::2, ::2].astype(bool)


def _frame(a):
    cv2.setNumThreads(1)
    part, im, tools, hands = a
    dist = {}
    for side in (1, 2):
        m = np.zeros((540, 960), bool)
        for h in hands:
            if h["category_id"] == side:
                m |= _dec(h["segmentation"])
        dist[side] = cv2.distanceTransform((~m).astype(np.uint8), cv2.DIST_L2, 5) * 2 if m.any() else None
    out = []
    for t in tools:
        m = _dec(t["segmentation"])
        if not m.any():
            continue
        ys, xs = np.nonzero(m)
        r = {"part": part, "stem": im["stem"], "video": im["video"], "ann": t["id"], "side": t["category_id"], "src": t["source"], "src_ann": t["source_ann_id"], "cx": float(xs.mean() * 2), "cy": float(ys.mean() * 2), "area": int(m.sum() * 4)}
        for s, k in ((1, "left"), (2, "right")):
            r[f"d_{k}"] = float(dist[s][m].min()) if dist[s] is not None else None
            r[f"near_{k}"] = float((dist[s][m] <= 10).mean()) if dist[s] is not None else 0.0
        out.append(r)
    return out


def measure():
    kinds = {(r["part"], r["stem"], r["ann_id"]): r["group"] for p in (C.OLD / "ann/G3f_records.json", C.ANN / "extra_records.json") for r in C.load(p)["records"]}
    jobs = []
    for part in ("train", "val"):
        g, h = C.load(C.ANN / f"withextra/G3fb_{part}.json"), C.load(C.HMM / f"ann/H4_{part}.json")
        by, hb, hs = collections.defaultdict(list), collections.defaultdict(list), {i["id"]: i["stem"] for i in h["images"]}
        for x in g["annotations"]:
            if x["category_id"] in SIDE:
                by[x["image_id"]].append(x)
        for x in h["annotations"]:
            if x["category_id"] in (1, 2):
                hb[hs[x["image_id"]]].append(x)
        jobs += [(part, i, by[i["id"]], hb[i["stem"]]) for i in g["images"] if by[i["id"]]]
    with Pool(8) as p:
        rows = [r for x in p.imap(_frame, jobs, chunksize=32) for r in x]
    for r in rows:
        r["kind"] = kinds.get(("extra" if r["src"].endswith("extra") else r["part"], r["stem"], r["src_ann"]))
    C.write_json(OUT, rows, indent=None)
    print(len(rows), "個、種類の無いもの", sum(r["kind"] is None for r in rows))


def flips(rows):
    """同じ動画の隣り合う番号のフレームに、同じ種類の術具が 1 つずつ在るとき、持ち手の正解が変わったかを数える。"""
    f = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows:
        clip, n = re.fullmatch(r"(.+)_(\d+)", r["stem"]).groups()
        f[(clip, int(n))][r["kind"]].append(r)
    c = collections.Counter()
    for (clip, n), ks in f.items():
        for k, v in ks.items():
            w = f.get((clip, n + 1), {}).get(k, [])
            if len(v) == len(w) == 1:
                c[(v[0]["video"], *sorted((v[0]["side"], w[0]["side"])))] += 1
    return c


def table():
    rows, res = C.load(OUT), {}
    T = 20
    far = lambda r, k: r[f"d_{k}"] is None or r[f"d_{k}"] > T  # noqa: E731
    for part in ("train", "val"):
        rs = [r for r in rows if r["part"] == part]
        fl = flips(rs)
        for v in ["全体", *sorted({r["video"] for r in rs})]:
            q = [r for r in rs if v in ("全体", r["video"])]
            two = [r for r in q if r["side"] == 3]
            tr = lambda a, b: sum(n for (x, i, j), n in fl.items() if v in ("全体", x) and (i, j) == (a, b))  # noqa: E731, B023
            res[f"{part} {v}"] = {"両手": len(two), "左手に接しない": sum(far(r, "left") and not far(r, "right") for r in two), "右手に接しない": sum(far(r, "right") and not far(r, "left") for r in two),
                                 "どちらにも接しない": sum(far(r, "left") and far(r, "right") for r in two), "両方に接する": sum(not far(r, "left") and not far(r, "right") for r in two),
                                 "対照: 左手の術具が左手に接する": float(np.mean([not far(r, "left") for r in q if r["side"] == 1] or [np.nan])), "対照: 右手の術具が右手に接する": float(np.mean([not far(r, "right") for r in q if r["side"] == 2] or [np.nan])),
                                 "右手の術具のうち左手にも接する": float(np.mean([not far(r, "left") for r in q if r["side"] == 2] or [np.nan])), "左手の術具のうち右手にも接する": float(np.mean([not far(r, "right") for r in q if r["side"] == 1] or [np.nan])),
                                 "隣のフレーム": {"両手→両手": tr(3, 3), "右手↔両手": tr(2, 3), "左手↔両手": tr(1, 3), "左手↔右手": tr(1, 2), "左手→左手": tr(1, 1), "右手→右手": tr(2, 2)}}
        res[f"{part} 両手の種類"] = dict(collections.Counter(r["kind"] for r in rs if r["side"] == 3).most_common())
    C.write_json(C.REC / "two_hands.json", {"task_id": C.TASK, "written_at": C.now(), "contact_px": T, "result": res})
    for k, x in res.items():
        print(k, x)


if __name__ == "__main__":
    {"measure": measure, "table": table}[sys.argv[1]]()
