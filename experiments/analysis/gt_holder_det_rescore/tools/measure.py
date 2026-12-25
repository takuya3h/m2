"""Task B と Task C の測定。

    .venv/bin/python .../measure.py b     数え表・対応づけ・対照（K-*）と R-main。G2 を出す
    .venv/bin/python .../measure.py c     参考の条件・参考の測定（train の動画）・混同の件数・基準。b の G2 が通っているときだけ動く

書くもの: b/tables.json、b/match.json、b/eval.json、b/g2.json、c/eval.json、c/confusion.json、c/criterion.json。
対応づけの相手の長方形は、mask を囲む長方形（pycocotools の toBbox）。把持の正解のファイルの bbox の欄（最大 1 画素違う）を使った版も並べる。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import criterion  # noqa: E402
import ghd_common as G  # noqa: E402

POWER = 0.25
PERM_SEEDS = [0, 1, 2, 3, 4]
HN = ["なし", "左", "右", "両手"]


def stems_of(ann):
    return {Path(i["file_name"]).stem: i["id"] for i in ann["images"]}


def table_json(names, n, total, r):
    return {c: {"注釈": int(total[k]), **{h: int(n[k, j]) for j, h in enumerate(HN)},
                "r_左": float(r[k, G.LEFT]), "r_右": float(r[k, G.RIGHT]), "r_なし": float(r[k, G.NONE])} for k, c in enumerate(names)}


def tables(names, tr, held_tr, va, held_va):
    """数え表（train 10 本）と、参考の測定の数え表（学習した側の 5 本ずつ）。記録の件数と比べる。"""
    summ = G.read_json(G.SUMMARY, "把持の正解の件数の記録", "record")["parts"]
    out = {"pseudo_count": 1, "used": "train の 10 本。val は件数の照合と表だけに使い、倍率に入れない"}
    n, total = G.count_table(tr, held_tr, names)
    r = {"train": G.ratio(n)}
    nv, tv = G.count_table(va, held_va, names)
    out["train"] = table_json(names, n, total, r["train"])
    out["val"] = {c: {"注釈": int(tv[k]), **{h: int(nv[k, j]) for j, h in enumerate(HN)}} for k, c in enumerate(names)}
    chk = {}
    for part, m, held in (("train", n, held_tr), ("val", nv, held_va)):
        def cmp(m):
            mine = {f"{c}|{s}": int(m[k, G.SIDE_ID[s]]) for k, c in enumerate(names) for s in G.SIDES if m[k, G.SIDE_ID[s]]}
            return [k for k in sorted(set(mine) | set(summ[part]["kept_by_class_side"])) if mine.get(k) != summ[part]["kept_by_class_side"].get(k)]
        ctl = G.count_table(tr if part == "train" else va, held[1:], names)[0]
        h0 = held[0]
        chk[part] = {"mismatch": cmp(m), "none_min": int(m[:, G.NONE].min()), "none_ge_0": bool((m[:, G.NONE] >= 0).all()),
                     "control_one_mask_removed": {"key": f"{h0['cls']}|{h0['side']}", "mismatch": cmp(ctl),
                                                  "change": int(ctl[names.index(h0["cls"]), G.SIDE_ID[h0["side"]]] - m[names.index(h0["cls"]), G.SIDE_ID[h0["side"]]])}}
    frames = {h["stem"] for h in held_tr}
    g = G.read_json(G.GRASP / "G3f_train.json", "把持の正解の画像の一覧（train）")
    gs = {i["stem"] for i in g["images"]}
    sid = stems_of(tr)
    noann = {sid[s] for s in set(sid) - gs}
    chk["train_frames_without_grasp_annotation"] = {"frames": len(noann), "tool_boxes_counted_as_none": sum(a["image_id"] in noann for a in tr["annotations"]),
                                                    "frames_with_held": len(frames)}
    halves = {}
    for h, v in G.HALVES.items():
        ids = {i["id"] for i in tr["images"] if G.video_of(i["file_name"]) in v["learn"]}
        a = {**tr, "images": [i for i in tr["images"] if i["id"] in ids], "annotations": [x for x in tr["annotations"] if x["image_id"] in ids]}
        m, t = G.count_table(a, [x for x in held_tr if x["video"] in v["learn"]], names)
        assert (m[:, G.NONE] >= 0).all()
        r[h] = G.ratio(m)
        tv_ = sorted({G.video_of(i["file_name"]) for i in a["images"]})
        halves[h] = {"table_videos": tv_, "eval_videos": v["eval"], "common": len(set(tv_) & set(v["eval"])),
                     "control_one_video_mixed_common": len(set(tv_ + v["eval"][:1]) & set(v["eval"])), "table": table_json(names, m, t, r[h])}
    out["halves"], out["check"] = halves, chk
    return out, r


class Tower:
    def __init__(self, P):
        self.P = P
        self.inv, self.gimg, self.gbox = G.groups_of(P)
        self.top = np.zeros(len(self.gimg), dtype=np.int64)     # 組の中で score が最大のクラス
        o = np.lexsort((P["score"], self.inv))
        last = np.r_[np.flatnonzero(np.diff(self.inv[o])), len(o) - 1]
        self.top[self.inv[o][last]] = P["category_id"][o][last]
        self.topscore = np.zeros(len(self.gimg))
        self.topscore[self.inv[o][last]] = P["score"][o][last]


def rescore_check(T, s, lab, use_none=False):
    """補正の前後で、組ごとの score の合計が同じことと、直した予測の数。"""
    n = len(T.gimg)
    a, b = np.bincount(T.inv, weights=T.P["score"], minlength=n), np.bincount(T.inv, weights=s, minlength=n)
    ch = s != T.P["score"]
    tgt = (lab == G.LEFT) | (lab == G.RIGHT)
    return {"predictions": len(s), "score_changed": int(ch.sum()), "changed_outside_target": int((ch & ~tgt[T.inv]).sum()),
            "group_sum_max_abs_diff": float(np.abs(a - b).max()), "all_finite": bool(np.isfinite(s).all())}


def match_record(T, lab, idx, tie, held, names):
    """対応づけの件数。bounding box（組）の単位と、把持の正解の側。"""
    hit = np.zeros(len(held), dtype=bool)
    hit[idx[idx >= 0]] = True
    by_top = {c: {HN[h]: int(((lab == h) & (T.top == k)).sum()) for h in range(4)} for k, c in enumerate(names)}
    vis = T.topscore >= 0.05
    by_top05 = {c: {HN[h]: int(((lab == h) & (T.top == k) & vis).sum()) for h in range(4)} for k, c in enumerate(names)}
    gt = {c: {s: {"mask": sum(h["cls"] == c and h["side"] == s for h in held),
                  "相手なし": sum(h["cls"] == c and h["side"] == s and not hit[i] for i, h in enumerate(held))} for s in G.SIDES} for c in names}
    return {"boxes": len(T.gimg), "boxes_by_hand": {HN[h]: int((lab == h).sum()) for h in range(4)},
            "boxes_by_hand_top_score_ge_0.05": {HN[h]: int(((lab == h) & vis).sum()) for h in range(4)},
            "boxes_by_top_class_and_hand": by_top, "boxes_by_top_class_and_hand_top_score_ge_0.05": by_top05,
            "predictions_by_hand": {HN[h]: int((lab[T.inv] == h).sum()) for h in range(4)},
            "held_masks": len(held), "held_masks_without_box": int((~hit).sum()), "held_by_class_side": gt, "ties_with_different_label": tie}


def held_without_iou(T, held, sid):
    """IoU 0.5 以上の予測の bounding box が 1 つも無い把持の正解の数（別の正解の方が IoU が大きくて選ばれなかったものを含めない数え方）。"""
    rows, n = G.by_image(T.gimg), 0
    for h in held:
        r = rows.get(sid[h["stem"]])
        n += r is None or G.iou(T.gbox[r], np.array([h["maskbox"]])).max() < G.IOU_MIN
    return int(n)


def match_controls(held, sid):
    """完了判定 d の対照: 把持の正解の長方形そのものを予測に入れる / 横に半分ずらす（IoU 1/3）。"""
    pool = G.pool_from_held(held, sid)
    img = np.array([sid[h["stem"]] for h in held])
    box = np.array([h["maskbox"] for h in held])
    side = np.array([G.SIDE_ID[h["side"]] for h in held])
    lab, idx, _ = G.match(img, box, pool)
    sh = box.copy()
    sh[:, 0] += box[:, 2] / 2
    single = np.array([len(pool[i][0]) == 1 for i in img])
    lab2, _, _ = G.match(img, sh, pool)
    return {"identity": {"n": len(held), "label_correct": int((lab == side).sum()), "same_mask": int((idx == np.arange(len(held))).sum())},
            "shifted_half_width_frames_with_one_held": {"n": int(single.sum()), "none": int((lab2[single] == 0).sum())},
            "shifted_half_width_all": {"n": len(held), "none": int((lab2 == 0).sum())}}


def link_held_to_ann(held, ann, sid, same_class, names):
    """R-near: 把持の正解の mask を、IoU が最大（0.5 以上）の術具の注釈に結び、注釈ごとの手の label を返す（結ばれなければ なし）。"""
    rows = G.by_image(np.array([a["image_id"] for a in ann["annotations"]]))
    box = np.array([a["bbox"] for a in ann["annotations"]], dtype=np.float64)
    cls = np.array([a["category_id"] for a in ann["annotations"]])
    lab, best = [G.NONE] * len(box), np.zeros(len(box))
    linked = conflict = 0
    for h in held:
        r = rows.get(sid[h["stem"]], np.zeros(0, dtype=np.int64))
        if same_class:
            r = r[cls[r] == names.index(h["cls"])]
        if not len(r):
            continue
        v = G.iou(np.array([h["maskbox"]]), box[r])[0]
        j = int(v.argmax())
        if v[j] < G.IOU_MIN:
            continue
        linked += 1
        conflict += best[r[j]] > 0
        if v[j] > best[r[j]]:
            best[r[j]], lab[r[j]] = v[j], G.SIDE_ID[h["side"]]
    return lab, {"held": len(held), "linked": linked, "two_masks_on_one_annotation": int(conflict),
                 "annotations_by_hand": {HN[k]: int(sum(x == k for x in lab)) for k in range(4)}}


def main_b():
    t0 = time.time()
    tr, va = G.load_ann("train"), G.load_ann("val")
    names = G.class_names(va)
    held_tr, held_va = G.load_held("train"), G.load_held("val")
    tab, r = tables(names, tr, held_tr, va, held_va)
    G.write_json(G.OUT / "b/tables.json", {"task_id": G.TASK, **tab})
    sid = stems_of(va)
    pools = {"R-main": G.pool_from_held(held_va, sid), "R-main/bbox欄": G.pool_from_held(held_va, sid, "bbox"), "K-swap": G.pool_from_held(held_va, sid, swap=True)}
    sides = np.array([G.SIDE_ID[h["side"]] for h in held_va])
    for k in PERM_SEEDS:
        rng = np.random.default_rng(k)
        lab = [None] * len(va["annotations"])
        for a, s in zip(rng.choice(len(lab), len(sides), replace=False), rng.permutation(sides)):
            lab[a] = int(s)
        pools[f"K-perm/{k}"] = G.pool_from_anns(va, lab)
    anns = G.pool_from_anns(va, [a["category_id"] for a in va["annotations"]])
    jobs, scopes, rec, chk = {}, {}, {}, {}
    for t, p in G.TOWERS.items():
        T = Tower(G.load_pred(p, f"{t} の val の予測"))
        jobs[f"{t}|base"] = (va, T.P, T.P["score"])
        g3 = G.groups_of(T.P, 3)
        rec[t] = {"groups_exact": len(T.gimg), "groups_round3": len(g3[1])}
        chk[t] = {}
        for c, pool in pools.items():
            lab, idx, tie = G.match(T.gimg, T.gbox, pool)
            s = G.rescore(T.P, T.inv, lab, r["train"], POWER)
            jobs[f"{t}|{c}"] = (va, T.P, s)
            chk[t][c] = rescore_check(T, s, lab)
            if c == "R-main":
                rec[t].update(match_record(T, lab, idx, tie, held_va, names), held_masks_without_iou05_box=held_without_iou(T, held_va, sid))
                main_lab = lab
                s0 = G.rescore(T.P, T.inv, lab, r["train"], 0.0)
                jobs[f"{t}|K-zero"] = (va, T.P, s0)
                chk[t]["K-zero"] = {"max_abs_score_diff": float(np.abs(s0 - T.P["score"]).max())}
            if c == "R-main/bbox欄":
                rec[t]["boxes_label_differs_bbox_field_vs_mask_rect"] = int((lab != main_lab).sum())
        if len(g3[1]) != len(T.gimg):
            lab, _, _ = G.match(g3[1], g3[2], pools["R-main"])
            jobs[f"{t}|R-main/組3桁"] = (va, T.P, G.rescore(T.P, g3[0], lab, r["train"], POWER))
        _, idx, _ = G.match(T.gimg, T.gbox, anns)
        gc = np.where(idx >= 0, np.array([a["category_id"] for a in va["annotations"]])[idx], -1)
        hit = gc[T.inv] == T.P["category_id"]
        jobs[f"{t}|K-class"] = (va, T.P, G.redistribute(T.P, T.inv, np.where(hit, 2.0, 1.0), idx >= 0))
        rec[t]["k_class_boxes_matched"] = int((idx >= 0).sum())
        rec[t]["k_class_predictions_doubled"] = int(hit.sum())
        np.savez_compressed(G.OUT / f"b/label_{t}.npz", box_label=main_lab.astype(np.int8), prediction_label=main_lab[T.inv].astype(np.int8))
    G.write_json(G.OUT / "b/match.json", {"task_id": G.TASK, "controls": match_controls(held_va, sid), "towers": rec, "rescore_check": chk})
    for j in jobs:
        scopes[j] = {"all": G.VAL_V, "09": ["09"], "10": ["10"]}
    ev = G.evaluate_all(jobs, scopes)
    G.write_json(G.OUT / "b/eval.json", ev)
    d = {t: {c.split("|")[1]: ev[c]["all"]["AP"] - ev[f"{t}|base"]["all"]["AP"] for c in ev if c.startswith(t + "|")} for t in G.TOWERS}
    perm = {t: float(np.mean([d[t][f"K-perm/{k}"] for k in PERM_SEEDS])) for t in d}
    g2 = {"K-zero": {"value": {t: d[t]["K-zero"] for t in d}, "ok": all(abs(d[t]["K-zero"]) < 1e-6 for t in d)},
          "K-swap": {"value": {t: d[t]["K-swap"] for t in d}, "ok": all(d[t]["K-swap"] < d[t]["R-main"] for t in d)},
          "K-perm": {"value": perm, "each": {t: [d[t][f"K-perm/{k}"] for k in PERM_SEEDS] for t in d}, "ok": all(perm[t] < d[t]["R-main"] for t in d)},
          "K-class": {"value": {t: d[t]["K-class"] for t in d}, "ok": all(d[t]["K-class"] > 0 for t in d)},
          "table_matches_record": {"ok": not tab["check"]["train"]["mismatch"] and not tab["check"]["val"]["mismatch"]
                                   and tab["check"]["train"]["none_ge_0"] and tab["check"]["val"]["none_ge_0"]},
          "R-main": {t: d[t]["R-main"] for t in d}}
    g2["G2"] = all(v["ok"] for v in g2.values() if isinstance(v, dict) and "ok" in v)
    G.write_json(G.OUT / "b/g2.json", g2)
    print(json.dumps(tab["check"], ensure_ascii=False))
    print(json.dumps(json.loads((G.OUT / "b/match.json").read_text())["controls"], ensure_ascii=False))
    for t in rec:
        print(t, json.dumps({k: v for k, v in rec[t].items() if "class" not in k or k.startswith("k_")}, ensure_ascii=False))
        print("  ", json.dumps(chk[t]["R-main"]), "R-main", d[t]["R-main"], "bbox欄", d[t]["R-main/bbox欄"])
    print(json.dumps(g2, ensure_ascii=False, indent=1))
    print("sec", round(time.time() - t0))


def confusion(ann, P, s, names):
    """前の契約の gt_side の読み 1（クラスを問わず IoU が最大の予測。同じ IoU なら score が最大）を、直した score で走らせる。"""
    keep = s >= G.OLD.SCORE_MIN
    Q = {"image_id": P["image_id"][keep], "category_id": P["category_id"][keep], "bbox": P["bbox"][keep], "score": s[keep]}
    gt = G.OLD.gt_arrays(ann)
    g = G.DEC.gt_side(gt, Q, len(names))
    out = {"predictions_ge_0.05": int(keep.sum()), "classes": {}, "partners": {}}
    for k, c in enumerate(names):
        m = gt["category_id"] == k
        out["classes"][c] = {"n_gt": int(m.sum()), **{n: int((g["r1"][m] == j).sum()) for j, n in enumerate(G.DEC.GT_CATS)}}
        p = np.bincount(g["p1"][m & (g["r1"] == 1)], minlength=len(names))
        out["partners"][c] = [[names[j], int(p[j])] for j in np.argsort(-p, kind="mergesort") if p[j]]
    out["totals"] = {n: int((g["r1"] == j).sum()) for j, n in enumerate(G.DEC.GT_CATS)}
    return out


def main_c():
    t0 = time.time()
    g2 = json.loads((G.OUT / "b/g2.json").read_text())
    if not g2["G2"]:
        raise SystemExit("G2 が通っていない")
    tr, va = G.load_ann("train"), G.load_ann("val")
    names = G.class_names(va)
    held_tr, held_va = G.load_held("train"), G.load_held("val")
    _, r = tables(names, tr, held_tr, va, held_va)
    sid = stems_of(va)
    link, near = {}, {}
    for k, same in (("R-near", False), ("R-near/同じクラス", True)):
        lab, link[k] = link_held_to_ann(held_va, va, sid, same, names)
        near[k] = G.pool_from_anns(va, lab)
    jobs, conf = {}, {}
    pool = G.pool_from_held(held_va, sid)
    for t, p in G.TOWERS.items():
        T = Tower(G.load_pred(p, f"{t} の val の予測"))
        lab, _, _ = G.match(T.gimg, T.gbox, pool)
        main = G.rescore(T.P, T.inv, lab, r["train"], POWER)
        jobs[f"{t}|R-01"] = (va, T.P, G.rescore(T.P, T.inv, lab, r["train"], 0.1))
        jobs[f"{t}|R-05"] = (va, T.P, G.rescore(T.P, T.inv, lab, r["train"], 0.5))
        jobs[f"{t}|R-none"] = (va, T.P, G.rescore(T.P, T.inv, lab, r["train"], POWER, use_none=True))
        for k in near:
            l2, _, _ = G.match(T.gimg, T.gbox, near[k])
            jobs[f"{t}|{k}"] = (va, T.P, G.rescore(T.P, T.inv, l2, r["train"], POWER))
        conf[t] = {"before": confusion(va, T.P, T.P["score"], names), "after": confusion(va, T.P, main, names)}
    scopes = {j: {"all": G.VAL_V, "09": ["09"], "10": ["10"]} for j in jobs}
    old = G.read_json(G.ROOT / "experiments/analysis/dtower_class_error_breakdown/c/decomp_T2_A.json", "前の契約の混同の件数", "record")
    b = conf["D-now"]["before"]
    same = {c: {k: b["classes"][c][k] for k in G.DEC.GT_CATS} == old["classes"][c]["r1"] for c in names}
    psame = {c: b["partners"][c] == [[x["class"], x["count"]] for x in old["top_partners"]["r1"][c]] for c in names}
    ctl = G.DEC.controls()
    G.write_json(G.OUT / "c/confusion.json", {"task_id": G.TASK, "towers": conf, "D-now_before_equals_previous": all(same.values()) and all(psame.values()),
                                              "control_synthetic": {k: ctl[k]["r1"] for k in ("identical", "class_changed")}})
    # 参考の測定（train の動画）
    H, S = {}, {}
    sid_tr = stems_of(tr)
    for h, v in G.HALVES.items():
        T = Tower(G.load_pred(G.CF_PRED[h], f"{h} の塔の、学習していない側の動画の予測"))
        ids = {i["id"] for i in tr["images"] if G.video_of(i["file_name"]) in v["eval"]}
        a = {**tr, "images": [i for i in tr["images"] if i["id"] in ids], "annotations": [x for x in tr["annotations"] if x["image_id"] in ids]}
        ev_held = [x for x in held_tr if x["video"] in v["eval"]]
        H[h], S[h] = T.P, {"base": T.P["score"]}
        for c, sw in (("R-main", False), ("K-swap", True)):
            lab, _, _ = G.match(T.gimg, T.gbox, G.pool_from_held(ev_held, sid_tr, swap=sw))
            S[h][c] = G.rescore(T.P, T.inv, lab, r[h], POWER)
        for c, s in S[h].items():
            jobs[f"{h}|{c}"] = (a, T.P, s)
            scopes[f"{h}|{c}"] = {"all": v["eval"], **{x: [x] for x in v["eval"]}}
    U = {k: np.concatenate([H["H1"][k], H["H2"][k]]) for k in ("image_id", "category_id", "bbox", "score")}
    for c in ("base", "R-main", "K-swap"):
        jobs[f"H1+H2|{c}"] = (tr, U, np.concatenate([S["H1"][c], S["H2"][c]]))
        scopes[f"H1+H2|{c}"] = {"all": G.TRAIN_V}
    ev = G.evaluate_all(jobs, scopes)
    G.write_json(G.OUT / "c/eval.json", {"near_link": link, "eval": ev})
    eb = json.loads((G.OUT / "b/eval.json").read_text())
    dv = {sc: {t: eb[f"{t}|R-main"][sc]["AP"] - eb[f"{t}|base"][sc]["AP"] for t in G.TOWERS} for sc in ("all", "09", "10")}
    alt = {sc: {t: eb[f"{t}|R-main/bbox欄"][sc]["AP"] - eb[f"{t}|base"][sc]["AP"] for t in G.TOWERS} for sc in ("all", "09", "10")}
    cr = {"R-main": criterion.judge(dv["all"], {k: dv[k] for k in ("09", "10")}), "R-main/bbox欄": criterion.judge(alt["all"], {k: alt[k] for k in ("09", "10")}),
          "diff": dv, "diff_bbox_field": alt, "control": criterion.control()}
    G.write_json(G.OUT / "c/criterion.json", cr)
    print("混同の件数が前の契約と同じ", all(same.values()), all(psame.values()), {t: (conf[t]["before"]["totals"], conf[t]["after"]["totals"]) for t in conf})
    print(json.dumps(link, ensure_ascii=False))
    for j in ev:
        t, c = j.split("|")
        base = ev[f"{t}|base"]["all"]["AP"] if f"{t}|base" in ev else eb[f"{t}|base"]["all"]["AP"]
        print(j, round(ev[j]["all"]["AP"], 6), round(ev[j]["all"]["AP"] - base, 6))
    print(json.dumps(cr, ensure_ascii=False, indent=1))
    print("sec", round(time.time() - t0))


if __name__ == "__main__":
    {"b": main_b, "c": main_c}[sys.argv[1]]()
