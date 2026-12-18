"""測定 1 と 2（SPEC §3・§4、完了判定 b〜e）。本体の .venv。GPU は使わない。

    eval       手の塔の予測（H4x・今の手の塔）の bounding box と mask の AP を、クラスのまとめ方 4 通りで出す。記録の値の再現と対照
    breakdown  正解の手ごとの誤りの内訳と混同の表（score の閾値ごと）と対照
    twoann     hand_seg（raw02 と同じ）と hand4 の突き合わせ（train と val）と対照
"""
from __future__ import annotations

import argparse
import collections
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np
from pycocotools import mask as M

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hbs_common as B  # noqa: E402

GROUPS = {"E4": {1: 1, 2: 2, 3: 3, 4: 4}, "EO": {1: 1, 2: 1, 3: 2, 4: 2}, "ES": {1: 1, 2: 2, 3: 1, 4: 2}, "E1": {1: 1, 2: 1, 3: 1, 4: 1}}
GROUP_NAMES = {"E4": B.HANDS, "EO": {1: "自分", 2: "他者"}, "ES": {1: "左", 2: "右"}, "E1": {1: "手"}}
RECORDED = {"H4x": 0.6777540176968195, "H4cur": 0.6044968167327793}
D: dict = {}


def load_preds(name):
    """予測。bounding box は mask の外接（toBbox）。空の mask は empty に数える。"""
    d = B.load(B.PREDS[name])
    out, rl = [], []
    for r in d["results"]["main"]:
        rle = B.to_rle(r["segmentation"])
        rl.append(rle)
        out.append({"image_id": r["image_id"], "category_id": r["category_id"], "score": r["score"], "segmentation": rle})
    bb = M.toBbox(rl)
    for r, b in zip(out, bb):
        r["bbox"] = [float(x) for x in b]
        r["empty"] = bool(b[2] <= 0 or b[3] <= 0)
    return out


def load_gt():
    d = B.load(B.H4_VAL)
    gts = [{**{k: a[k] for k in ("image_id", "category_id", "area", "iscrowd")}, "bbox": [float(x) for x in a["bbox"]],
            "segmentation": B.to_rle(a["segmentation"]), "ann_id": a["id"]} for a in d["annotations"]]
    return d["images"], gts


def gt_as_pred(gts):
    return [{"image_id": g["image_id"], "category_id": g["category_id"], "score": 1.0, "segmentation": g["segmentation"], "bbox": g["bbox"], "empty": False}
            for g in gts]


def job(t):
    src, grp, typ = t
    m = GROUPS[grp]
    dts = [{"image_id": d["image_id"], "category_id": m[d["category_id"]], "score": d["score"], typ_key(typ): d[typ_key(typ)]}
           for d in D[src] if typ == "segm" or not d["empty"]]
    gts = [{**g, "category_id": m[g["category_id"]]} for g in D["gts"]]
    return t, B.coco_eval(D["images"], gts, dts, typ, sorted(set(m.values())))


def typ_key(typ):
    return "bbox" if typ == "bbox" else "segmentation"


def gt_box_check(gts):
    """§3.2: 注釈の bbox の欄と mask の外接が 4 つの値とも 1 px 以内で一致する手の割合。"""
    a = np.array([g["bbox"] for g in gts])
    b = M.toBbox([g["segmentation"] for g in gts])
    ok = np.all(np.abs(a - b) <= 1, 1)
    bad = [float(B.iou_xywh(a[i:i + 1], b[i:i + 1])[0, 0]) for i in np.nonzero(~ok)[0]]
    per = {c: float(np.mean([o for o, g in zip(ok, gts) if g["category_id"] == c])) for c in B.HANDS}
    return {"n": len(gts), "within_1px": int(ok.sum()), "rate": float(ok.mean()), "exact": int(np.all(a == b, 1).sum()), "per_class": per,
            "not_matching_iou": B.dist(bad)}


def top_matched(preds, gts):
    """正解と対応する（同じクラス、mask の IoU 0.5 以上）予測のうち score が最も高いものの番号。"""
    by = collections.defaultdict(list)
    for g in gts:
        by[g["image_id"], g["category_id"]].append(g["segmentation"])
    for i in sorted(range(len(preds)), key=lambda i: -preds[i]["score"]):
        p = preds[i]
        g = by.get((p["image_id"], p["category_id"]))
        if g and M.iou([p["segmentation"]], g, [0] * len(g)).max() >= 0.5:
            return i


def cmd_eval(a):
    D["images"], D["gts"] = load_gt()
    B.videos_checked([im["stem"] for im in D["images"]], "eval")
    h = D["H4x"] = load_preds("H4x")
    D["H4cur"] = load_preds("H4cur")
    empty_rle = M.encode(np.zeros((B.H, B.W), np.uint8, order="F"))
    k = top_matched(h, D["gts"])
    D["ctl_empty1"] = [*h[:k], {**h[k], "segmentation": empty_rle}, *h[k + 1:]]
    D["ctl_gt"] = gt_as_pred(D["gts"])
    D["ctl_swaplr"] = [{**d, "category_id": B.SWAP_LR[d["category_id"]]} for d in h]
    D["ctl_shift20"] = [{**d, "bbox": [d["bbox"][0] + 0.2 * d["bbox"][2], *d["bbox"][1:]]} for d in h]
    jobs = [(s, g, t) for s in ("H4x", "H4cur", "ctl_gt", "ctl_swaplr", "ctl_shift20") for g in GROUPS for t in ("bbox", "segm")]
    jobs.append(("ctl_empty1", "E4", "segm"))
    with mp.get_context("fork").Pool(a.workers) as pool:
        r = dict(pool.imap_unordered(job, jobs, chunksize=1))
    tab = collections.defaultdict(dict)
    for (s, g, t), v in r.items():
        v["per_class"] = {GROUP_NAMES[g][c]: x for c, x in v["per_class"].items()}
        v["per_class_AP50"] = {GROUP_NAMES[g][c]: x for c, x in v["per_class_AP50"].items()}
        tab[s][f"{g}_{t}"] = v
    ap = lambda s, g, t: tab[s][f"{g}_{t}"]["AP"]  # noqa: E731
    ctl = {
        "b_value_changes_when_one_mask_is_emptied": {"recorded": RECORDED["H4x"], "emptied": ap("ctl_empty1", "E4", "segm"), "score": h[k]["score"],
                                                     "pass": ap("ctl_empty1", "E4", "segm") != ap("H4x", "E4", "segm")},
        "gt_as_pred_all_one": {"values": {k2: v["AP"] for k2, v in tab["ctl_gt"].items()}, "pass": all(abs(v["AP"] - 1) < 1e-9 for v in tab["ctl_gt"].values())},
        "swap_left_right": {t: {g: [ap("H4x", g, t), ap("ctl_swaplr", g, t)] for g in GROUPS} for t in ("bbox", "segm")},
        "shift_20pct": {"bbox_AP75": {g: [tab["H4x"][f"{g}_bbox"]["AP75"], tab["ctl_shift20"][f"{g}_bbox"]["AP75"]] for g in GROUPS},
                        "segm_AP": {g: [ap("H4x", g, "segm"), ap("ctl_shift20", g, "segm")] for g in GROUPS}}}
    sw, sh = ctl["swap_left_right"], ctl["shift_20pct"]
    sw["pass"] = all(sw[t][g][0] == sw[t][g][1] for t in ("bbox", "segm") for g in ("EO", "E1")) and all(sw[t][g][1] < sw[t][g][0] for t in ("bbox", "segm") for g in ("E4", "ES"))
    sh["pass"] = all(x[1] < x[0] for x in sh["bbox_AP75"].values()) and all(x[0] == x[1] for x in sh["segm_AP"].values())
    res = {"task_id": B.TASK, "preds_sha256": {n: B.sha256(B.PREDS[n]) for n in ("H4x", "H4cur")}, "gt_sha256": B.sha256(B.H4_VAL),
           "n_preds": {n: len(D[n]) for n in ("H4x", "H4cur")}, "n_empty_masks": {n: sum(d["empty"] for d in D[n]) for n in ("H4x", "H4cur")},
           "gt_bbox_vs_mask": gt_box_check(D["gts"]),
           "reproduce": {n: {"recorded": RECORDED[n], "measured": ap(n, "E4", "segm"), "equal": ap(n, "E4", "segm") == RECORDED[n]} for n in RECORDED},
           "table": {n: tab[n] for n in ("H4x", "H4cur")}, "controls": ctl,
           "note": "まとめた評価で、同じ手に 2 つのクラスで出た予測の重複を除く処理は足していない"}
    B.write_json(B.REC / "box_eval.json", res)
    print("bbox=mask", res["gt_bbox_vs_mask"])
    print("reproduce", res["reproduce"])
    for n in ("H4x", "H4cur"):
        for k2, v in sorted(tab[n].items()):
            print(n, k2, {x: round(v[x], 4) for x in ("AP", "AP50", "AP75")}, {c: round(x, 4) for c, x in v["per_class"].items()})
    print("controls", {k2: v["pass"] for k2, v in ctl.items()})


# ---------------------------------------------------------------- breakdown（§3.4）
KINDS = ["位置もクラスも合う", "左右だけ違う", "自分と他者だけ違う", "両方違う", "位置がずれている", "見つからない"]


def kind(g, p, iou):
    if p is None or iou < 0.1:
        return KINDS[5]
    if iou < 0.5:
        return KINDS[4]
    own, side = (g <= 2) == (p <= 2), g % 2 == p % 2
    return KINDS[0] if own and side else KINDS[1] if own else KINDS[2] if side else KINDS[3]


def breakdown(gts, preds, s):
    """1 対 1: IoU の大きい順（同じ IoU は score の大きい順）。「最大の IoU」はこの対応での IoU。"""
    gi, pi = collections.defaultdict(list), collections.defaultdict(list)
    for k, g in enumerate(gts):
        gi[g["image_id"]].append(k)
    for k, p in enumerate(preds):
        if p["score"] >= s and not p["empty"]:
            pi[p["image_id"]].append(k)
    kinds = {c: collections.Counter() for c in B.HANDS}
    conf = {c: collections.Counter() for c in B.HANDS}
    ious = {c: [] for c in B.HANDS}
    ious50 = {c: [] for c in B.HANDS}
    un, bg = collections.Counter(), collections.Counter()
    pairs = []
    for im in set(gi) | set(pi):
        G, Q = gi.get(im, []), pi.get(im, [])
        iou = B.iou_xywh([gts[k]["bbox"] for k in G], [preds[k]["bbox"] for k in Q])
        m = {a: (b, v) for a, b, v in B.match1to1(iou, [preds[k]["score"] for k in Q])} if G and Q else {}
        used = set()
        for a, k in enumerate(G):
            b, v = m.get(a, (None, 0.0))
            c = gts[k]["category_id"]
            pc = None if b is None else preds[Q[b]]["category_id"]
            kinds[c][kind(c, pc, v)] += 1
            if b is not None:
                ious[c].append(v)
            if v >= 0.5:
                conf[c][pc] += 1
                ious50[c].append(v)
                used.add(b)
                pairs.append((k, Q[b], v))
            else:
                conf[c]["対応なし"] += 1
        for b, k in enumerate(Q):
            if b not in used:
                un[preds[k]["category_id"]] += 1
                if not G or iou[:, b].max() < 0.5:
                    bg[preds[k]["category_id"]] += 1
    n = {c: sum(kinds[c].values()) for c in B.HANDS}
    tot = sum(n.values())
    allk = sum(kinds.values(), collections.Counter())
    res = {"s": s, "n_pred": sum(map(len, pi.values())), "n_gt": tot,
           "kinds": {**{B.HANDS[c]: {k: {"n": kinds[c][k], "rate": kinds[c][k] / n[c]} for k in KINDS} for c in B.HANDS},
                     "全体": {k: {"n": allk[k], "rate": allk[k] / tot} for k in KINDS}},
           "iou_assigned": {**{B.HANDS[c]: B.dist(ious[c]) for c in B.HANDS}, "全体": B.dist(sum(ious.values(), []))},
           "iou_matched_ge50": {**{B.HANDS[c]: B.dist(ious50[c]) for c in B.HANDS}, "全体": B.dist(sum(ious50.values(), []))},
           "confusion": {B.HANDS[c]: {**{B.HANDS[d]: conf[c][d] for d in B.HANDS}, "対応なし": conf[c]["対応なし"]} for c in B.HANDS},
           "preds_unmatched": {**{B.HANDS[c]: un[c] for c in B.HANDS}, "全体": sum(un.values())},
           "preds_unmatched_max_iou_lt50": {**{B.HANDS[c]: bg[c] for c in B.HANDS}, "全体": sum(bg.values())}}
    return res, pairs


def best_f1(gts, preds):
    """E1（クラスを使わない）、IoU 0.5 の F1 が最大になる score。対応は COCO と同じ（score の順に、残る正解のうち IoU が最大のもの）。"""
    gi = collections.defaultdict(list)
    for g in gts:
        gi[g["image_id"]].append(g["bbox"])
    by = collections.defaultdict(list)
    for p in preds:
        if not p["empty"]:
            by[p["image_id"]].append(p)
    sc, tp = [], []
    for im, ps in by.items():
        ps.sort(key=lambda p: -p["score"])
        iou = B.iou_xywh([p["bbox"] for p in ps], gi.get(im, []))
        free = np.ones(iou.shape[1], bool)
        for k, p in enumerate(ps):
            v = np.where(free, iou[k], -1) if iou.shape[1] else np.array([-1.0])
            j = int(v.argmax())
            hit = v[j] >= 0.5
            if hit:
                free[j] = False
            sc.append(p["score"])
            tp.append(hit)
    sc, tp = np.array(sc), np.array(tp)
    o = np.argsort(-sc, kind="stable")
    sc, ct = sc[o], np.cumsum(tp[o])
    f1 = 2 * ct / (np.arange(1, len(sc) + 1) + len(gts))
    k = int(f1.argmax())
    return {"s": float(sc[k]), "f1": float(f1[k]), "precision": float(ct[k] / (k + 1)), "recall": float(ct[k] / len(gts))}


def cmd_breakdown(a):
    images, gts = load_gt()
    vids = B.videos_checked([im["stem"] for im in images], "breakdown")
    res = {"task_id": B.TASK, "videos": vids, "towers": {}, "rule": breakdown.__doc__, "s_grid": "0.05・0.1・0.3・0.5・0.7・0.9 と、塔ごとの F1 最大の値 s* と s* ± 0.1"}
    for n in ("H4x", "H4cur"):
        ps = load_preds(n)
        b = best_f1(gts, ps)
        grid = sorted({0.05, 0.1, 0.3, 0.5, 0.7, 0.9, b["s"], b["s"] - 0.1, b["s"] + 0.1} & {x for x in [0.05, 0.1, 0.3, 0.5, 0.7, 0.9, b["s"], b["s"] - 0.1, b["s"] + 0.1] if 0 < x < 1})
        res["towers"][n] = {"best_f1_E1_iou50": b, "by_s": [breakdown(gts, ps, s)[0] for s in grid]}
        print(n, b)
        for r in res["towers"][n]["by_s"]:
            print("  s", round(r["s"], 4), "n_pred", r["n_pred"], {k: v["n"] for k, v in r["kinds"]["全体"].items()}, "unm", r["preds_unmatched"]["全体"], "bg", r["preds_unmatched_max_iou_lt50"]["全体"],
                  "sum_ok", sum(v["n"] for v in r["kinds"]["全体"].values()) == len(gts))
    r1, _ = breakdown(gts, gt_as_pred(gts), 0.5)
    r0, _ = breakdown(gts, [], 0.5)
    res["controls"] = {"gt_as_pred": {k: v["n"] for k, v in r1["kinds"]["全体"].items()}, "empty": {k: v["n"] for k, v in r0["kinds"]["全体"].items()},
                       "pass": r1["kinds"]["全体"][KINDS[0]]["n"] == len(gts) and r0["kinds"]["全体"][KINDS[5]]["n"] == len(gts),
                       "sums_equal_n_gt": all(r["n_gt"] == len(gts) for t in res["towers"].values() for r in t["by_s"])}
    print("controls", res["controls"])
    B.write_json(B.REC / "box_breakdown.json", res)


# ---------------------------------------------------------------- twoann（§4）
def two(a, b):
    """a = raw02 の側（hand_seg）、b = hand4 の側。クラスを使わず、IoU の大きい順に 1 対 1。"""
    both = sorted(set(a) & set(b))
    cnt = lambda d: {B.HANDS[c]: sum(1 for s in both for x, _ in d[s] if x == c) for c in B.HANDS}  # noqa: E731
    tab = {c: collections.Counter() for c in B.HANDS}
    v50, vall = [], []
    ua, ub = collections.Counter(), collections.Counter()
    for s in both:
        x, y = a[s], b[s]
        m = B.match1to1(B.iou_xywh([k[1] for k in x], [k[1] for k in y])) if x and y else []
        vall += [v for *_, v in m]
        m = [t for t in m if t[2] >= 0.5]
        for i, j, v in m:
            tab[x[i][0]][y[j][0]] += 1
            v50.append(v)
        for i in set(range(len(x))) - {t[0] for t in m}:
            ua[x[i][0]] += 1
        for j in set(range(len(y))) - {t[1] for t in m}:
            ub[y[j][0]] += 1
    n = len(v50)
    k = collections.Counter(kind(c, d, 1.0) for c in tab for d, q in tab[c].items() for _ in range(q))
    ids = {s: i + 1 for i, s in enumerate(both)}
    ims = [{"id": i, "height": B.H, "width": B.W} for i in ids.values()]
    ap = {}
    for g in ("E4", "E1"):
        f = GROUPS[g]
        gt = [{"image_id": ids[s], "category_id": f[c], "bbox": x, "area": x[2] * x[3], "iscrowd": 0} for s in both for c, x in b[s]]
        dt = [{"image_id": ids[s], "category_id": f[c], "bbox": x, "score": 1.0} for s in both for c, x in a[s]]
        ap[g] = B.coco_eval(ims, gt, dt, "bbox", sorted(set(f.values())))
        ap[g]["per_class"] = {GROUP_NAMES[g][c]: v for c, v in ap[g]["per_class"].items()}
        ap[g]["per_class_AP50"] = {GROUP_NAMES[g][c]: v for c, v in ap[g]["per_class_AP50"].items()}
    na, nb = sum(len(a[s]) for s in both), sum(len(b[s]) for s in both)
    return {"frames": {"both": len(both), "only_raw02": len(set(a) - set(b)), "only_hand4": len(set(b) - set(a)),
                       "with_hands_raw02": sum(bool(a[s]) for s in both), "with_hands_hand4": sum(bool(b[s]) for s in both),
                       "same_count": sum(len(a[s]) == len(b[s]) for s in both)},
            "hands": {"raw02": {**cnt(a), "全体": na}, "hand4": {**cnt(b), "全体": nb}},
            "matched_iou50": n, "matched_rate": {"raw02": n / na, "hand4": n / nb},
            "unmatched": {"raw02": {**{B.HANDS[c]: ua[c] for c in B.HANDS}, "全体": sum(ua.values())},
                          "hand4": {**{B.HANDS[c]: ub[c] for c in B.HANDS}, "全体": sum(ub.values())}},
            "iou_matched_ge50": B.dist(v50), "iou_all_assigned_gt0": B.dist(vall),
            "class_table_raw02_by_hand4": {B.HANDS[c]: {B.HANDS[d]: tab[c][d] for d in B.HANDS} for c in B.HANDS},
            "class_agreement": {q: {"n": k[q], "rate": k[q] / n} for q in KINDS[:4]}, "ap_raw02_as_pred": ap}


def order_check():
    """SPEC に無い追加の測定: train の hand4 の手が、何番目のフレームに付いているか。
    hand4 の元（egosurgery_tool_hand/train.json、手だけ、9,627 枚）と、統合後の instances_train.json（9,657 枚）を、名前と番号の両方で hand_seg と組にする。"""
    a = B.load_handseg("train")
    d0, d1 = B.load(B.TOOL_HAND / "train.json"), B.load(B.TOOL_HAND / "instances_train.json")
    la = [B.stem(i["file_name"]) for i in sorted(B.load(B.HTS / "hand_seg/train.json")["images"], key=lambda i: i["id"])]
    l0 = [B.stem(i["file_name"]) for i in sorted(d0["images"], key=lambda i: i["id"])]
    l1 = [B.stem(i["file_name"]) for i in sorted(d1["images"], key=lambda i: i["id"])]
    b1 = B._hands(d1)
    cats = {c["id"]: c["name"] for c in d0["categories"]}
    ref = {c["name"]: c["id"] for c in B.load(B.HTS / "hand_seg/val.json")["categories"]}
    nm = {i["id"]: B.stem(i["file_name"]) for i in d0["images"]}
    b0 = {s: [] for s in l0}
    for x in d0["annotations"]:
        if cats[x["category_id"]] in B.NAME4:
            b0[nm[x["image_id"]]].append((ref[B.NAME4[cats[x["category_id"]]]], [float(v) for v in x["bbox"]]))

    def rate(pairs):
        n = m = same = ag = 0
        v50 = []
        for x, y in pairs:
            n += len(x)
            same += len(x) == len(y)
            for i, j, v in B.match1to1(B.iou_xywh([k[1] for k in x], [k[1] for k in y])) if x and y else []:
                if v >= 0.5:
                    m += 1
                    ag += x[i][0] == y[j][0]
                    v50.append(v)
        return {"frames": len(pairs), "frames_same_count": same, "hands": n, "matched_iou50": m, "rate": m / n, "class_agree": ag / max(m, 1), "iou": B.dist(v50)}
    miss = [s for s in l1 if s not in set(la)]
    first = l1.index(miss[0])
    return {"rule": order_check.__doc__, "images": {"hand_seg": len(la), "tool_hand_train.json": len(l0), "instances_train.json": len(l1)},
            "hands_tool_hand_train.json": sum(map(len, b0.values())), "frame_lists_equal_hand_seg_and_train.json": la == l0,
            "instances_frames_without_hands": [i for i, s in enumerate(l1) if not b1[s]], "frames_only_in_instances": miss,
            "first_missing_index": first, "first_missing_frame": miss[0],
            "by_name": {"instances_train.json": rate([(a[s], b1[s]) for s in la]), "train.json": rate([(a[s], b0.get(s, [])) for s in la])},
            "by_image_index": {"instances_train.json": rate([(a[s], b1[t]) for s, t in zip(la, l1)])},
            "instances_by_index_equals_train.json": all(collections.Counter((c, tuple(x)) for c, x in b1[t]) == collections.Counter((c, tuple(x)) for c, x in b0[s]) for s, t in zip(l0, l1)),
            "by_name_split": {"before_first_missing": rate([(a[s], b1[s]) for s in la[:first]]), "after": rate([(a[s], b1[s]) for s in la[first:]])}}


def cmd_twoann(a):
    res = {"task_id": B.TASK, "rule": two.__doc__, "class_map_by_name": B.NAME4, "parts": {}, "sources": {
        "raw02": "data/annotations/egosurgery_hts/hand_seg/{train,val}.json の bbox の欄", "hand4": "data/annotations/egosurgery_tool_hand/instances_{train,val}.json の手の 4 クラス"},
        "note_ap": "raw02 の側は score がすべて 1 なので、AP は同点の並び（フレームの順）に依る",
        "recorded_2026_07_29": {"source": "experiments/analysis/hts_raw_provenance_2026-07-29/hand_coord_mismatch.json", "rule": "同じクラスどうし、train・val・test の全体", "n": 46243,
                                "q1": 0.1486, "median": 0.5175, "q3": 0.8772, "same_count_pct": 62.3}}
    ctl = {}
    for part in ("train", "val"):
        x, y = B.load_handseg(part), B.load_hand4(part)
        r = two(x, y)
        r["videos"] = B.videos_checked([*x, *y], f"twoann {part}")
        assert set(r["videos"]) <= set(B.FOLD_A[part])
        res["parts"][part] = r
        # 面積 0 の bounding box は自分自身との IoU も 0 になり、対照では対応しようがない。対照からだけ除き、数と、除かない値も残す
        deg = [[f, c, x4] for f, v in y.items() for c, x4 in v if x4[2] <= 0 or x4[3] <= 0]
        yd = {f: [t for t in v if t[1][2] > 0 and t[1][3] > 0] for f, v in y.items()}
        raw_self = two(y, y)
        self_ = two(yd, yd)
        sw = two({s: [(B.SWAP_LR[c], b) for c, b in v] for s, v in x.items()}, y)
        ctl[part] = {"self": {"matched": self_["matched_iou50"], "hands": self_["hands"]["hand4"]["全体"], "agree": self_["class_agreement"][KINDS[0]]["rate"],
                              "AP_E4": self_["ap_raw02_as_pred"]["E4"]["AP"], "AP_E1": self_["ap_raw02_as_pred"]["E1"]["AP"]},
                     "swap_left_right": {"agree": [r["class_agreement"][KINDS[0]]["rate"], sw["class_agreement"][KINDS[0]]["rate"]],
                                         "AP_E1": [r["ap_raw02_as_pred"]["E1"]["AP"], sw["ap_raw02_as_pred"]["E1"]["AP"]]}}
        c = ctl[part]
        c["degenerate_hand4_boxes"] = deg
        c["self_without_exclusion"] = {"matched": raw_self["matched_iou50"], "hands": raw_self["hands"]["hand4"]["全体"],
                                       "AP_E4": raw_self["ap_raw02_as_pred"]["E4"]["AP"], "AP_E1": raw_self["ap_raw02_as_pred"]["E1"]["AP"]}
        c["pass"] = (c["self"]["matched"] == c["self"]["hands"] and c["self"]["agree"] == 1 and abs(c["self"]["AP_E4"] - 1) < 1e-9 and abs(c["self"]["AP_E1"] - 1) < 1e-9
                     and c["swap_left_right"]["agree"][1] < c["swap_left_right"]["agree"][0] and c["swap_left_right"]["AP_E1"][0] == c["swap_left_right"]["AP_E1"][1])
        print(part, {k: r[k] for k in ("frames", "hands", "matched_iou50", "matched_rate", "unmatched", "iou_matched_ge50", "iou_all_assigned_gt0", "class_table_raw02_by_hand4", "class_agreement")})
        print("  AP", {g: {q: round(v[q], 4) for q in ("AP", "AP50", "AP75")} for g, v in r["ap_raw02_as_pred"].items()})
        print("  control", c, flush=True)
    res["controls"] = ctl
    res["extra_order_check_train"] = order_check()
    print("order", {k: v for k, v in res["extra_order_check_train"].items() if k not in ("rule", "instances_frames_without_hands")})
    B.write_json(B.REC / "two_annotations.json", res)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["eval", "breakdown", "twoann"])
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    {"eval": cmd_eval, "breakdown": cmd_breakdown, "twoann": cmd_twoann}[a.cmd](a)


if __name__ == "__main__":
    main()
