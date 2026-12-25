"""追加 A（ADDENDUM 2 章）: 把持と再判定 1 の部分を正解に置き換えたときの検出の mAP。学習なし。本体の .venv、CPU。

    a_measure.py cache          A-2 の保存済みの予測（約 550 MB の JSON 2 つ）から、score 0.5 以上だけを抜いて保存先に置く
    a_measure.py holder         A-1・A-2・A-3 の値と、持つ手の正しさの表
    a_measure.py teacher        A-4 の値

A-1  把持塔（2 クラス、seed 42・43・44 の best）の score 0.5 以上の予測を、把持の正解の代わりに R-main に入れる
A-2  3 クラスの把持塔 G3x に、予測の手を渡した出力と、正解の手を渡した出力（12-20 の契約の M-1）。両手の予測に結びついた box は直さない（R-main の両手と同じ）。
     両手の予測を対応づけの相手から除いた版（除くと、隣の左・右の予測に結びつくことがある）も出す
A-3  A-1 の予測を、IoU が最大（0.5 以上）の術具の注釈に結び、予測の box も注釈に結んで label を移す（R-near と同じ手順）
A-4  上位 10 個の box の 15 クラスの score p を、(1 − a) p + a q に替え、一枚ごとに上位 300 件を取り直す（再判定 1 の評価と同じ）。q は正解から作った教師。
     D-now の p は保存済みの token の値。ほかの 3 本は上位 300 件に在る (box, クラス) の値を使い、無いものは p = 0 とする（300 番目の score 以下）。
     D-now は両方の作り方で出し、作り方の違いの大きさを示す
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np
import o_common as O
from o_common import G, M

A_GRID = [0.0, 0.125, 0.25, 0.5, 0.75, 1.0]
LR = ["seed42", "seed43", "seed44", "seed42avg"]
SCOPES = {"all": G.VAL_V, "09": ["09"], "10": ["10"]}
OUT = O.ORACLE / "a"
CACHE = O.STORE / "grasp_val"


def cache():
    from pycocotools import mask as MK
    im = {i["id"]: i["stem"] for i in G.read_json(O.GTM / "ann/withextra/G3fb_val.json", "A-2 の予測の画像の番号")["images"]}
    for name, p in (("G3x_pred_hand", O.G3X / "checks/preds_G3x_all.json"), ("G3x_gt_hand", O.GTM / "measure/preds_M1.json")):
        d = G.read_json(p, f"A-2 の把持の予測（{name}）")
        rows = [r for r in (d["results"]["main"] if isinstance(d, dict) else d) if r["score"] >= O.SCORE_MIN and r["category_id"] <= 3]
        out = [{"stem": im[r["image_id"]], "video": G.video_of(im[r["image_id"]]), "side": G.SIDES[r["category_id"] - 1], "score": r["score"],
                "maskbox": [float(v) for v in MK.toBbox({"size": r["segmentation"]["size"], "counts": r["segmentation"]["counts"].encode()})]} for r in rows]
        out.sort(key=lambda r: (r["stem"], -r["score"]))         # IoU が同じ（同じ mask に 2 つの label）なら score の高い方。塔の npz の並び（score の降順）と揃える
        G.write_json(CACHE / f"{name}.json", {"source": str(p), "frames": sorted(im.values()), "rows": [r for r in out if r["maskbox"][2] > 0]})
        print(name, len(rows), len(out))


def load_grasp():
    out, info = {}, {}
    val = {i["stem"]: i["id"] for i in G.read_json(O.GTM / "ann/lr_withextra/G2b_val.json", "2 クラスの把持塔の val の画像の番号")["images"]}
    for n in LR:
        ids, rows = O.held_from_npz(CACHE / f"{n}.npz", f"A-1 の把持の予測（{n}）")
        out[n] = rows
        info[n] = {"frames": len(ids), "predictions": len(rows), "by_side": {s: sum(r["side"] == s for r in rows) for s in G.SIDES}, "frames_not_in_saved_eval": len(set(ids) - set(val))}
    for n in ("G3x_pred_hand", "G3x_gt_hand"):
        d = G.read_json(CACHE / f"{n}.json", f"A-2 の把持の予測（{n}、0.5 以上）")
        out[n] = d["rows"]
        info[n] = {"frames": len(d["frames"]), "predictions": len(d["rows"]), "by_side": {s: sum(r["side"] == s for r in d["rows"]) for s in G.SIDES}}
    return out, info


def table44(gt, pred, groups):
    t = np.zeros((4, 4), dtype=np.int64)
    np.add.at(t, (gt[groups], pred[groups]), 1)
    return {"rows": "正解", "cols": "予測", "order": O.HN, "counts": t.tolist(), "agree": int(np.trace(t)), "n": int(t.sum()),
            "held_n": int(t[1:].sum()), "held_agree": int(np.trace(t[1:, 1:]))}


def holder():
    t0 = time.time()
    tr, va = G.load_ann("train"), G.load_ann("val")
    names = G.class_names(va)
    held_tr, held_va = G.load_held("train"), G.load_held("val")
    r = G.ratio(G.count_table(tr, held_tr, names)[0])
    sid = M.stems_of(va)
    grasp, info = load_grasp()
    pools, links = {}, {}
    for n in LR:
        pools[f"A-1/{n}"] = G.pool_from_held(grasp[n], sid)
        lab, links[f"A-3/{n}"] = M.link_held_to_ann(grasp[n], va, sid, False, names)
        pools[f"A-3/{n}"] = G.pool_from_anns(va, lab)
    for n in ("G3x_pred_hand", "G3x_gt_hand"):
        pools[f"A-2/{n}"] = G.pool_from_held(grasp[n], sid)
        pools[f"A-2/{n}/両手を除く"] = G.pool_from_held([h for h in grasp[n] if h["side"] != "両手"], sid)
    as_pred = [{"stem": h["stem"], "video": h["video"], "side": h["side"], "maskbox": h["maskbox"], "score": 1.0} for h in held_va]
    gtpool, ctlpool = G.pool_from_held(held_va, sid), G.pool_from_held([h for h in as_pred if h["score"] >= O.SCORE_MIN], sid)
    jobs, tab, chk = {}, {}, {}
    for t, p in G.TOWERS.items():
        T = M.Tower(G.load_pred(p, f"{t} の val の予測"))
        jobs[f"{t}|base"] = (va, T.P, T.P["score"])
        top = O.top10_groups(T)
        grp = np.array([g for v in top.values() for g in v])
        gt, _, _ = G.match(T.gimg, T.gbox, gtpool)
        ctl, _, _ = G.match(T.gimg, T.gbox, ctlpool)
        tab[t] = {"boxes": len(grp), "正解を予測として入れる": table44(gt, ctl, grp)}
        chk[t] = {}
        for c, pool in pools.items():
            lab, _, tie = G.match(T.gimg, T.gbox, pool)
            s = G.rescore(T.P, T.inv, lab, r, M.POWER)
            jobs[f"{t}|{c}"] = (va, T.P, s)
            chk[t][c] = {**M.rescore_check(T, s, lab), "ties_with_different_label": tie}
            tab[t][c] = table44(gt, lab, grp)
    ev = G.evaluate_all(jobs, {j: SCOPES for j in jobs}, workers=16)
    G.write_json(OUT / "holder_eval.json", {"task_id": G.TASK, "grasp": info, "link": links, "rescore_check": chk, "eval": ev})
    G.write_json(OUT / "holder_table.json", {"task_id": G.TASK, "towers": tab})
    for t in G.TOWERS:
        print(t, {c: round(ev[f"{t}|{c}"]["all"]["AP"] - ev[f"{t}|base"]["all"]["AP"], 5) for c in pools})
    print(json.dumps(tab["D-now"], ensure_ascii=False))
    print("sec", round(time.time() - t0))


# ------------------------------------------------------------------ A-4
def slots(P, img_ids):
    """画像ごとの上位 10 個の box（score の順に、重複しない bounding box）と、各予測の box の番号（外は −1）。sig_build.det_table と同じ規則。"""
    o = np.lexsort((np.arange(len(P["score"])), -P["score"], P["image_id"]))
    im, bx = P["image_id"][o], P["bbox"][o]
    slot = np.full(len(o), -1)
    boxes = np.zeros((len(img_ids), O.K, 4))
    for f, i in enumerate(img_ids):
        a, b = np.searchsorted(im, i), np.searchsorted(im, i, side="right")
        seen = {}
        for j in range(a, b):
            key = tuple(bx[j])
            if key not in seen and len(seen) < O.K:
                boxes[f, len(seen)] = key
                seen[key] = len(seen)
            slot[j] = seen.get(key, -1)
        assert len(seen) == O.K
    back = np.empty(len(o), dtype=np.int64)
    back[o] = slot
    return boxes, back


def teachers(boxes, img_ids, ann):
    """T1: IoU 0.5 以上で IoU が最大の注釈のクラスが 1（再判定 1 の教師）。T2: 注釈ごとに、IoU が最大の box だけを残したもの。"""
    by = G.by_image(np.array([a["image_id"] for a in ann["annotations"]]))
    gb = np.array([a["bbox"] for a in ann["annotations"]], dtype=np.float64)
    gc = np.array([a["category_id"] for a in ann["annotations"]])
    q1, q2 = np.zeros((len(img_ids), O.K, O.NT)), np.zeros((len(img_ids), O.K, O.NT))
    cls = np.full((len(img_ids), O.K), -1)
    for f, i in enumerate(img_ids):
        r = by.get(i)
        if r is None:
            continue
        v = G.iou(boxes[f], gb[r])
        j, m = v.argmax(1), v.max(1)
        best = {}
        for k in np.flatnonzero(m >= G.IOU_MIN):
            c = gc[r[j[k]]]
            q1[f, k, c], cls[f, k] = 1, c
            if j[k] not in best or m[k] > m[best[j[k]]]:
                best[j[k]] = k
        for g, k in best.items():
            q2[f, k, gc[r[g]]] = 1
    return q1, q2, cls


def mixed(P, slot, boxes, img_ids, p, listed, q, a):
    """混ぜた後の予測。listed は、(box, クラス) の行を置くか（token なら全部、list なら上位 300 件に在るものと q = 1 のもの）。"""
    s = (1 - a) * p + a * q
    keep = listed | (a * q > 0)
    f, k, c = np.nonzero(keep)
    rest = slot < 0
    img = np.r_[np.asarray(img_ids)[f], P["image_id"][rest]]
    cat = np.r_[c, P["category_id"][rest]]
    box = np.r_[boxes[f, k], P["bbox"][rest]]
    sc = np.r_[s[f, k, c], P["score"][rest]]
    o = np.lexsort((np.arange(len(sc)), -sc, img))
    im = img[o]
    rank = np.arange(len(o)) - np.searchsorted(im, im)
    o = o[rank < 300]
    return {"image_id": img[o], "category_id": cat[o], "bbox": box[o], "score": sc[o]}


def teacher():
    t0 = time.time()
    va = G.load_ann("val")
    sid = M.stems_of(va)
    img_ids = sorted(sid.values())
    with np.load(O.log_read(O.S / "reclass1_offline_ptower_folda/rc1/data_val.npz", "再判定 1 の入力（val。token と教師）")) as z:
        rc = {k: z[k] for k in ("frame_ids", "tok", "teacher", "tok_bbox")}
    o = np.argsort([sid[str(f)] for f in rc["frame_ids"]])
    jobs, rec = {}, {}
    for t, path in G.TOWERS.items():
        P = G.load_pred(path, f"{t} の val の予測")
        boxes, slot = slots(P, img_ids)
        q1, q2, cls = teachers(boxes, img_ids, va)
        p = np.zeros((len(img_ids), O.K, O.NT))
        ls = np.zeros(p.shape, dtype=bool)
        m = slot >= 0
        ix = (np.searchsorted(img_ids, P["image_id"][m]), slot[m], P["category_id"][m])
        p[ix], ls[ix] = P["score"][m], True
        last = np.array([P["score"][P["image_id"] == i].min() for i in img_ids[:50]])
        rec[t] = {"boxes": int(np.prod(cls.shape)), "boxes_with_teacher": int((cls >= 0).sum()), "boxes_with_teacher_T2": int(q2.sum()), "teacher_pair_not_in_top300": int(((q1 > 0) & ~ls).sum()),
                  "annotations": len(va["annotations"]), "annotations_reached": int(q2.sum()), "score_of_300th_max_first50": float(last.max())}
        kinds = {"list": (p, ls)}
        if t == "D-now":
            pt = rc["tok"][o][..., :O.NT].astype(np.float64)
            rec[t]["token_vs_list"] = {"boxes_equal": bool(np.array_equal(rc["tok_bbox"][o], boxes)), "max_abs_diff_where_listed": float(np.abs(pt - p)[ls].max()),
                                       "teacher_equal_to_saved": bool(np.array_equal(rc["teacher"][o], q1)), "max_score_not_listed": float(pt[~ls].max())}
            kinds = {"token": (pt, np.ones_like(ls)), "list": (p, ls)}
        jobs[f"{t}|base"] = (va, P, P["score"])
        for kd, (pp, ll) in kinds.items():
            for tn, q in (("T1", q1), ("T2", q2)):
                for a in A_GRID:
                    if a == 0 and tn == "T2":
                        continue
                    Q = mixed(P, slot, boxes, img_ids, pp, ll, q, a)
                    jobs[f"{t}|{kd}|{tn}|{a:g}"] = (va, Q, Q["score"])
    ev = G.evaluate_all(jobs, {j: SCOPES for j in jobs}, workers=28)
    main = {t: "token" if t == "D-now" else "list" for t in G.TOWERS}
    a0 = {t: ev[f"{t}|{main[t]}|T1|0"]["all"]["AP"] - ev[f"{t}|base"]["all"]["AP"] for t in G.TOWERS}
    G.write_json(OUT / "teacher_eval.json", {"task_id": G.TASK, "a_grid": A_GRID, "used": main, "record": rec, "a0_minus_base": a0, "eval": ev})
    print(json.dumps(rec, ensure_ascii=False))
    print("a = 0 と補正なしの差", a0)
    for t in G.TOWERS:
        for kd in ("token", "list"):
            for tn in ("T1", "T2"):
                print(t, kd, tn, [round(ev[f"{t}|{kd}|{tn}|{a:g}"]["all"]["AP"], 4) for a in A_GRID if f"{t}|{kd}|{tn}|{a:g}" in ev])
    print("sec", round(time.time() - t0))


if __name__ == "__main__":
    {"cache": cache, "holder": holder, "teacher": teacher}[sys.argv[1]]()
