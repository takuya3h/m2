"""G-10 の crop の広げ方と、G-12 の閾値を、train の正解から決める（SPEC 5.3 節）。CPU だけ。
    gtm_crop.py decide     広げ方ごとの割合、選んだ広げ方、閾値を records/crop_threshold.json に書く
広げ方 f: 手の mask（手の channel の値が 128 以上の画素）を囲む長方形を、中心を変えずに幅も高さも f 倍し、画像の中に収めたもの。
割合: 持たれた術具の mask の画素のうち crop に入るもの。左手の術具は左手の crop、右手の術具は右手の crop、両手の術具は左右の crop のうち多く入る方。"""
from __future__ import annotations

import collections
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402

FACTORS = [1.0, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 3.0, 3.5, 4.0]
NEED = 0.95
OUT = C.REC / "crop_threshold.json"
MAX_UP, LONG = 4.0, 1024


def hand_box(h):
    """手の channel（540×960、0〜1 か 0〜255）の 1 枚 → 元の画素の xyxy。無ければ None。"""
    b = h >= (128 if h.dtype == np.uint8 else 128 / 255 - 1e-6)
    if not b.any():
        return None
    r, c = np.flatnonzero(b.any(1)), np.flatnonzero(b.any(0))
    return [2 * c[0], 2 * r[0], 2 * (c[-1] + 1), 2 * (r[-1] + 1)]


def expand(b, f):
    cx, cy, w, h = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, (b[2] - b[0]) * f, (b[3] - b[1]) * f
    return [int(max(0, np.floor(cx - w / 2))), int(max(0, np.floor(cy - h / 2))), int(min(C.W, np.ceil(cx + w / 2))), int(min(C.H, np.ceil(cy + h / 2)))]


def scale_of(r):
    """crop の拡大率。長辺が 1024 になるまで拡大し（上限 4 倍）、縮めない。"""
    return min(MAX_UP, max(1.0, LONG / max(r[2] - r[0], r[3] - r[1])))


def measure(prefixes, ann):
    from pycocotools import mask as M
    d = C.load(ann)
    stem = {i["id"]: i["stem"] for i in d["images"]}
    maps, where = [], {}
    for j, p in enumerate(prefixes):
        x = C.load(str(p) + "_hand_index.json")
        maps.append(np.memmap(str(p) + "_hand.u8", dtype=np.uint8, mode="r", shape=tuple(x["shape"])))
        where.update({s: (j, i) for i, s in enumerate(x["frames"])})
    by = collections.defaultdict(list)
    for a in d["annotations"]:
        if a["category_id"] <= 3:
            by[stem[a["image_id"]]].append(a)
    frac, nohand, longest = {f: collections.defaultdict(list) for f in FACTORS}, collections.Counter(), {f: [] for f in FACTORS}
    for s, xs in by.items():
        j, i = where[s]
        box = [hand_box(np.asarray(maps[j][i, h])) for h in (0, 1)]
        for a in xs:
            m = M.decode(a["segmentation"])
            n, c = m.sum(), a["category_id"]
            bs = [b for b in ([box[c - 1]] if c <= 2 else box) if b is not None]
            if not bs:
                nohand[c] += 1
                continue
            for f in FACTORS:
                rs = [expand(b, f) for b in bs]
                v = [m[r[1]:r[3], r[0]:r[2]].sum() / n for r in rs]
                frac[f][c].append(float(max(v)))
        for f in FACTORS:
            longest[f] += [max(r[2] - r[0], r[3] - r[1]) for r in (expand(b, f) for b in box if b is not None)]
    rows = []
    for f in FACTORS:
        al = sum(frac[f].values(), [])
        rows.append({"factor": f, "n": len(al), "median": float(np.median(al)), "mean": float(np.mean(al)), "share_ge_0.95": float(np.mean(np.asarray(al) >= 0.95)),
                     "median_by_class": {str(c): float(np.median(v)) for c, v in sorted(frac[f].items())}, "crop_long_side_median": float(np.median(longest[f])), "crop_long_side_p90": float(np.percentile(longest[f], 90)),
                     "share_long_side_over_1024": float(np.mean(np.asarray(longest[f]) > LONG))})
    return rows, dict(nohand)


def decide():
    rows, nohand = measure([C.SIG / "gt_train"], C.ANN / "withextra/G3fb_train.json")
    pick = next((r["factor"] for r in rows if r["median"] >= NEED), None)
    z = np.load(str(C.SIG / "gt_train_tok.npz"))
    px = z["hand_px"]
    on = px[px > 0]
    tau = float(np.percentile(on, 1))
    res = {"task_id": C.TASK, "written_at": C.now(), "source": "train の正解（分割の train と extra のうち train の動画）", "crop": {"need_median": NEED, "rows": rows, "held_tools_without_hand_mask": nohand, "factor": pick,
           "scale_rule": f"crop の長辺が {LONG} になるまで拡大（上限 {MAX_UP} 倍）。縮めない"},
           "threshold": {"unit": "手の channel（540×960）で値が 128 以上の画素の数", "n_hand_masks": int(len(on)), "percentile": 1, "tau": tau, "quantiles": {str(q): float(np.percentile(on, q)) for q in (0, 0.5, 1, 2, 5, 25, 50)},
                         "by_side": {s: float(np.percentile(px[:, k][px[:, k] > 0], 1)) for k, s in enumerate(("left", "right"))}}}
    C.write_json(OUT, res)
    for r in rows:
        print(r)
    print("factor", pick, "tau", tau, res["threshold"], nohand)


if __name__ == "__main__":
    {"decide": decide}[sys.argv[1]]()
