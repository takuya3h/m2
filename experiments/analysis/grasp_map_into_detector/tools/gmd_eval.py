"""採点と後から直す方法。本体の .venv、CPU。gt_holder_det_rescore の道具を、変えずに読み込んで使う。

- 採点は同じ COCOeval（area all、maxDets 100、上位 300 件）。AP50 を足すために _accumulate だけを差し替える（precision の取り方は同じ）
- 後から直す方法（SPEC 2.3 の 0b・4.1）: 強さ 0.25 乗、対応づけは IoU 0.5 以上で最大のもの、数え表は train の注釈と把持の正解
  - 「両手」は持つ手に使わない（SPEC 6 章）。対応づけの相手から除く（excl）のが主。前の契約の主の条件は、相手に残して「直さない」としていた（keep）ので、その値も並べる
"""
from __future__ import annotations

import contextlib
import copy
import io
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402

sys.path.insert(0, str(C.M / "experiments/analysis/gt_holder_det_rescore/tools"))
import ghd_common as G  # noqa: E402
import measure as MS  # noqa: E402

G.READS = G.OLD.READS = C.S / "logs/reads/ghd_reads.jsonl"
G.READS.parent.mkdir(parents=True, exist_ok=True)
POWER = MS.POWER
VAL_SC = {"all": G.VAL_V, "09": ["09"], "10": ["10"]}


def _accumulate(names, ids, cube):
    ev = G.CocoEvalAlias(iouType="bbox")
    ev.params.catIds = list(range(len(names)))
    G._params(ev, list(ids))
    ev.evalImgs = [cube[i][k] for k in range(len(names)) for i in ids]
    ev._paramsEval = copy.deepcopy(ev.params)
    with contextlib.redirect_stdout(io.StringIO()):
        ev.accumulate()
    pr = ev.eval["precision"][:, :, :, 0, 0]
    per, per50 = {}, {}
    for k, c in enumerate(names):
        for d, q in ((per, pr[:, :, k]), (per50, pr[0, :, k])):
            q = q[q > -1]
            d[c] = float(q.mean()) if q.size else None
    v, w = pr[pr > -1], pr[0][pr[0] > -1]
    return {"AP": float(v.mean()), "AP50": float(w.mean()), "per_class": per, "per_class50": per50, "images": len(ids), "missing": [c for c, x in per.items() if x is None]}


G._accumulate = _accumulate


def evaluate(jobs, scopes=None, workers=12):
    """jobs: 名前 → (注釈, P, score)。返り値: 名前 → 範囲 → 採点（6 クラス・8 クラスの平均つき。クラスの足りない範囲では None）。"""
    ev = G.evaluate_all(jobs, scopes or {j: VAL_SC for j in jobs}, workers=workers)
    for r in ev.values():
        for x in r.values():
            x.update(groups(x["per_class"]))
    return ev


def groups(per):
    v = {k: x for k, x in per.items() if x is not None}
    rest = [k for k in per if k not in C.SIX]
    f = lambda ks: float(np.mean([v[k] for k in ks])) if all(k in v for k in ks) else None          # noqa: E731
    return {"six": f(C.SIX), "rest8": f([k for k in rest if k != C.MISSING]), "rest9": f(rest), "five": f([c for c in C.SIX if c != "Gauze"])}


def pool(held, sid, both):
    return G.pool_from_held([h for h in held if both == "keep" or h["side"] != "両手"], sid)


def apply(T, pl, r, way, power=POWER):
    """way: lr（左手と右手の両方を直す）か r（右手だけを直す）。返り値は直した score と、予測の bounding box ごとの手の label。"""
    lab, _, _ = G.match(T.gimg, T.gbox, pl)
    use = lab if way == "lr" else np.where(lab == G.LEFT, G.BOTH, lab)          # rescore は 両手 の label を直さない
    return G.rescore(T.P, T.inv, use, r, power), lab


def held_pred(part="val", swap=False):
    """今の把持塔の予測（score 0.5 以上）を、把持の正解と同じ形の並びにする（o_common.held_rows と同じ規則）。"""
    p = C.S / ("grasp/val_0of1.npz" if part == "val" else "grasp/train.npz")
    with np.load(p) as z:
        ids, lab, sc, bx = [str(f) for f in z["frame_ids"]], z["labels"], z["scores"], z["boxes"].astype(np.float64)
    out = []
    for i, k in zip(*np.nonzero((sc >= 0.5) & (lab >= 0))):
        x0, y0, x1, y1 = bx[i, k] * [1920, 1080, 1920, 1080]
        if x1 > x0:
            assert lab[i, k] in (0, 1)
            out.append({"stem": ids[i], "video": G.video_of(ids[i]), "side": G.SIDES[int(lab[i, k])], "maskbox": [x0, y0, x1 - x0, y1 - y0], "score": float(sc[i, k])})
    C.no_test(h["stem"] for h in out)
    return out


def table_train():
    tr = G.load_ann("train")
    return G.ratio(G.count_table(tr, G.load_held("train"), G.class_names(tr))[0])
