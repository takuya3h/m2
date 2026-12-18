"""SAM 3 が返した mask を測る（SPEC §5.4・§6・§7、完了判定 g〜l）。本体の .venv。GPU は使わない。

    trial   渡し方の対照 4 つ（G3）
    hand    測定 3（P-A・P-4・ずらした bounding box・手の塔の予測）と対照
    tool    測定 4（術具か手か、把持塔の予測）と対照
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import numpy as np
from pycocotools import mask as M

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hbs_boxes as X  # noqa: E402
import hbs_common as B  # noqa: E402

CONDS = ["P-A", "P-J100", "P-J90", "P-J80", "P-J70", "P-J60", "P-J50", "P-W10", "P-W25", "P-W50", "P-N10", "P-N25", "P-4"]
EMPTY = M.encode(np.zeros((B.H, B.W), np.uint8, order="F"))


def read(paths):
    """{cond: {ref: (rle, score)}}"""
    out, stems = collections.defaultdict(dict), set()
    for p in paths:
        for ln in Path(p).open():
            r = json.loads(ln)
            assert r["ref"] not in out[r["cond"]], r["ref"]
            out[r["cond"]][r["ref"]] = ({"size": [B.H, B.W], "counts": r["counts"].encode()}, r["sam_score"])
            stems.add(r["stem"])
    return out, B.videos_checked(stems, "measure")


def iou1(a, b):
    return float(M.iou([a], [b], [0])[0, 0])


def main_files():
    return sorted((B.P / "sam").glob("main_shard*.jsonl"))


def cmd_trial():
    _, gts = X.load_gt()
    g = {x["ann_id"]: x for x in gts}
    d, vids = read([B.P / "trial/trial.jsonl"])
    iou = {c: {r: iou1(m, g[r]["segmentation"]) for r, (m, _) in q.items()} for c, q in d.items()}
    v = {c: list(q.values()) for c, q in iou.items()}
    rr = [iou1(d["gt"][r][0], d["gt_again"][r][0]) for r in d["gt"]]
    same = sum(d["gt"][r] == d["gt_again"][r] for r in d["gt"])
    med = {c: float(np.median(x)) for c, x in v.items()}
    el = iou["elsewhere"]
    res = {"task_id": B.TASK, "videos": vids, "iou_with_gt_mask": {c: B.dist(x) for c, x in v.items()}, "gt_on_hands_of_elsewhere": B.dist([iou["gt"][r] for r in el]),
           "median": med, "same_input_twice": {"n": len(rr), "identical_mask_and_score": same, "iou_min": min(rr)},
           "per_class_gt": {B.HANDS[c]: B.dist([x for r, x in iou["gt"].items() if g[r]["category_id"] == c]) for c in B.HANDS}}
    res["pass"] = {"elsewhere_near_zero": med["elsewhere"] < 0.05, "swap_xy_lower": med["swap_xy"] < med["gt"], "twice_identical": same == len(rr)}
    B.write_json(B.REC / "trial_controls.json", res)
    print(json.dumps(res, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- 測定 3
def summarize(vals, gts, sizes):
    """vals: {ann_id: 値}。クラス別・全体・大きさ別の分布。"""
    r = {"全体": B.dist(list(vals.values()))}
    r.update({B.HANDS[c]: B.dist([v for k, v in vals.items() if gts[k]["category_id"] == c]) for c in B.HANDS})
    r["大きさ別"] = {n: B.dist([v for k, v in vals.items() if sizes[k] == n]) for n in ("小", "中", "大")}
    return r


def seg_ap(images, gts, dts, cats):
    return B.coco_eval(images, gts, dts, "segm", cats)


def ap_pair(images, gts, preds, own, sam, cats, names):
    """同じ予測の集合の上で、塔自身の mask と SAM 3 の mask の AP。label と score は塔のもの。"""
    out = {}
    for n, f in (("tower_mask", own), ("sam3_mask", sam)):
        r = seg_ap(images, gts, [{**{k: preds[i][k] for k in ("image_id", "category_id", "score")}, "segmentation": f[i]} for i in sam], cats)
        r["per_class"] = {names[c]: v for c, v in r["per_class"].items()}
        r["per_class_AP50"] = {names[c]: v for c, v in r["per_class_AP50"].items()}
        out[n] = r
    out["diff_sam3_minus_tower"] = {k: out["sam3_mask"][k] - out["tower_mask"][k] for k in ("AP", "AP50", "AP75")}
    out["diff_per_class"] = {k: out["sam3_mask"]["per_class"][k] - out["tower_mask"]["per_class"][k] for k in out["tower_mask"]["per_class"]}
    return out


def diff_dist(v):
    v = np.asarray(v, float)
    if not len(v):
        return {"n": 0}
    q = np.percentile(v, [0, 5, 25, 50, 75, 95, 100])
    return {"n": len(v), **dict(zip(("min", "p5", "q1", "median", "q3", "p95", "max"), map(float, q))), "mean": float(v.mean()),
            "sam3_higher": float((v > 0).mean()), "tower_higher": float((v < 0).mean())}


def hand_tower(images, gts, preds, pairs, sam):
    own = {i: preds[i]["segmentation"] for i in sam}
    r = {"ap": ap_pair(images, gts, preds, own, sam, list(B.HANDS), B.HANDS)}
    t, s, c = [], [], []
    for g, p, _ in pairs:
        if p in sam:
            t.append(iou1(own[p], gts[g]["segmentation"]))
            s.append(iou1(sam[p], gts[g]["segmentation"]))
            c.append(gts[g]["category_id"])
    t, s, c = map(np.array, (t, s, c))
    r["matched_diff"] = {"全体": diff_dist(s - t), **{B.HANDS[k]: diff_dist((s - t)[c == k]) for k in B.HANDS}}
    r["matched_iou_tower"] = {"全体": B.dist(t), **{B.HANDS[k]: B.dist(t[c == k]) for k in B.HANDS}}
    r["matched_iou_sam3"] = {"全体": B.dist(s), **{B.HANDS[k]: B.dist(s[c == k]) for k in B.HANDS}}
    return r


def cmd_hand():
    images, gl = X.load_gt()
    gts = {g["ann_id"]: g for g in gl}
    d, vids = read(main_files())
    ar = np.array([g["area"] for g in gl])
    q = np.percentile(ar, [100 / 3, 200 / 3])
    sizes = {g["ann_id"]: "小" if g["area"] <= q[0] else "中" if g["area"] <= q[1] else "大" for g in gl}
    res = {"task_id": B.TASK, "videos": vids, "size_rule": "正解の mask の面積の三分位", "size_cuts_px": q.tolist(),
           "size_n": dict(collections.Counter(sizes.values())), "conditions": {}, "n_empty_returned": {}}
    val = {}
    for c in CONDS:
        val[c] = {r: iou1(m, gts[r]["segmentation"]) for r, (m, _) in d[c].items()}
        res["conditions"][c] = summarize(val[c], gts, sizes)
        res["n_empty_returned"][c] = int(sum(M.area([m for m, _ in d[c].values()]) == 0))
    assert all(len(val[c]) == len(gts) for c in CONDS if c != "P-4")
    sub = {k: v for k, v in val["P-A"].items() if k in val["P-4"]}
    res["P-A_on_hands_of_P-4"] = summarize(sub, gts, sizes)
    res["P-4_minus_P-A"] = diff_dist([val["P-4"][k] - sub[k] for k in sub])
    pa = seg_ap(images, gl, [{"image_id": gts[r]["image_id"], "category_id": gts[r]["category_id"], "score": s, "segmentation": m} for r, (m, s) in d["P-A"].items()], list(B.HANDS))
    pa["per_class"] = {B.HANDS[c]: v for c, v in pa["per_class"].items()}
    pa["per_class_AP50"] = {B.HANDS[c]: v for c, v in pa["per_class_AP50"].items()}
    res["P-A_mask_AP_reference"] = pa
    # P-H
    preds = X.load_preds("H4x")
    sam = {r: m for r, (m, _) in d["P-H"].items()}
    _, pairs = X.breakdown(gl, preds, 0.05)
    h = hand_tower(images, gl, preds, pairs, sam)
    h["n_set"] = len(sam)
    h["full_100_recorded_AP"] = X.RECORDED["H4x"]
    h["empty_returned"] = int(sum(M.area(list(sam.values())) == 0))
    res["P-H"] = h
    # 対照
    own = {i: preds[i]["segmentation"] for i in sam}
    cj = hand_tower(images, gl, preds, pairs, own)
    dj = cj["matched_diff"]["全体"]
    hg = B.dist([iou1(g["segmentation"], g["segmentation"]) for g in gl])
    he = B.dist([iou1(EMPTY, g["segmentation"]) for g in gl])
    res["controls"] = {"h_gt_mask_as_returned": hg, "h_empty_mask_as_returned": he, "i_unshifted_equals_P-A": val["P-J100"] == val["P-A"],
                       "j_tower_mask_as_sam3": {"AP": [cj["ap"]["tower_mask"]["AP"], cj["ap"]["sam3_mask"]["AP"]], "diff_min": dj["min"], "diff_max": dj["max"]},
                       "pass": hg["min"] == 1 and he["max"] == 0 and val["P-J100"] == val["P-A"] and cj["ap"]["tower_mask"]["AP"] == cj["ap"]["sam3_mask"]["AP"] and dj["min"] == dj["max"] == 0}
    B.write_json(B.REC / "measure_hand.json", res)
    for c, v in res["conditions"].items():
        print(c, {k: round(v["全体"][k], 4) for k in ("median", "mean", "ge50", "ge75", "ge90")}, {h_: round(v[h_]["median"], 4) for h_ in B.HANDS.values()}, {k: round(x["median"], 4) for k, x in v["大きさ別"].items()})
    print("P-A on P-4 hands", res["P-A_on_hands_of_P-4"]["全体"])
    print("P-A AP", pa["AP"], pa["per_class"])
    print("P-H", json.dumps(h, ensure_ascii=False, indent=1))
    print("controls", res["controls"], "empty", res["n_empty_returned"])


# ---------------------------------------------------------------- 測定 4
TK = ["術具を返した", "手を返した", "どちらでもない"]


def judge(m, g, hand_all, hand_side):
    """返った mask m、術具の正解 g、同じフレームの自分の手の和、持つ側の手（無ければ None）。"""
    a = float(M.area(m))
    ti = iou1(m, g)
    hf = float(M.area(M.merge([m, hand_all], intersect=True))) / a if a > 0 and hand_all is not None else 0.0
    hi = iou1(m, hand_side) if hand_side is not None else 0.0
    k = TK[0] if ti >= 0.5 and hf < 0.5 else TK[1] if hf >= 0.5 or (hi > ti and hi >= 0.5) else TK[2]
    return k, ti, hf, hi


def tool_table(masks, tools, own_hands):
    kinds, ti, hf, hi, no_side = collections.defaultdict(collections.Counter), collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list), collections.Counter()
    for r, m in masks.items():
        t = tools[r]
        L, R = own_hands.get((t["stem"], 1), []), own_hands.get((t["stem"], 2), [])
        al = M.merge(L + R) if L + R else None
        side = {1: L, 2: R, 3: L + R}[t["category_id"]]
        k, a, b, c = judge(m, t["rle"], al, M.merge(side) if side else None)
        for key in (B.TOOLS[t["category_id"]], "全体"):
            kinds[key][k] += 1
            ti[key].append(a)
            hf[key].append(b)
            hi[key].append(c)
            no_side[key] += not side
    out = {}
    for key in [*B.TOOLS.values(), "全体"]:
        n = sum(kinds[key].values())
        out[key] = {"n": n, "kinds": {k: {"n": kinds[key][k], "rate": kinds[key][k] / max(n, 1)} for k in TK}, "no_holding_hand_mask": no_side[key],
                    "tool_iou": B.dist(ti[key]), "hand_fraction": B.dist(hf[key]), "holding_hand_iou": B.dist(hi[key])}
    return out


def cmd_tool():
    d, vids = read(main_files())
    g3 = B.load(B.G3_VAL)
    st = {im["id"]: im["stem"] for im in g3["images"]}
    tools = {a["id"]: {"stem": st[a["image_id"]], "category_id": a["category_id"], "rle": B.to_rle(a["segmentation"])} for a in g3["annotations"] if a["category_id"] in B.TOOLS}
    hts = B.load(B.HTS / "hand_tool_seg/val.json")
    hs = {i["id"]: B.stem(i["file_name"]) for i in hts["images"]}
    own = collections.defaultdict(list)
    for a in hts["annotations"]:
        if a["category_id"] in (1, 2):
            own[hs[a["image_id"]], a["category_id"]].append(B.to_rle(a["segmentation"]))
    ta, td = ({r: m for r, (m, _) in d[c].items()} for c in ("T-A", "T-D"))
    res = {"task_id": B.TASK, "videos": vids, "n_tools": len(tools), "T-A": tool_table(ta, tools, own), "T-D": tool_table(td, tools, own),
           "T-A_on_tools_of_T-D": tool_table({r: m for r, m in ta.items() if r in td}, tools, own), "tools_without_box_T-D": len(tools) - len(td)}
    # T-G
    preds = X.load_preds("G3x")
    sam = {r: m for r, (m, _) in d["T-G"].items()}
    gl = [{**{k: a[k] for k in ("image_id", "category_id", "area", "iscrowd")}, "bbox": a["bbox"], "segmentation": B.to_rle(a["segmentation"])} for a in g3["annotations"] if a["category_id"] in B.TOOLS]
    tw = {i: preds[i]["segmentation"] for i in sam}
    cats = list(B.TOOLS)

    def hand_frac(ms):
        o = collections.defaultdict(list)
        for i, m in ms.items():
            s = st[preds[i]["image_id"]]
            h = own.get((s, 1), []) + own.get((s, 2), [])
            a = float(M.area(m))
            f = float(M.area(M.merge([m, M.merge(h)], intersect=True))) / a if h and a > 0 else 0.0
            for key in (B.TOOLS[preds[i]["category_id"]], "全体"):
                o[key].append(f)
        return {k: B.dist(v) for k, v in o.items()}
    tg = {"n_set": len(sam), "ap": ap_pair(g3["images"], gl, preds, tw, sam, cats, B.TOOLS), "full_100_recorded_AP": 0.6372107065351752,
          "full_100_measured_AP": seg_ap(g3["images"], gl, [{k: p[k] for k in ("image_id", "category_id", "score", "segmentation")} for p in preds], cats)["AP"],
          "hand_fraction_sam3": hand_frac(sam), "hand_fraction_tower": hand_frac(tw)}
    res["T-G"] = tg
    # 対照
    cg = tool_table({r: t["rle"] for r, t in tools.items()}, tools, own)["全体"]
    # 追加の測定（SPEC に無い）: 術具の正解の mask 自身が、同じフレームの自分の手の mask に 0.5 以上入っているかで分ける。7.2 節の定義では、
    # そのような術具は正解の mask をそのまま返しても「手を返した」になる
    gf = {}
    for r, t in tools.items():
        h = own.get((t["stem"], 1), []) + own.get((t["stem"], 2), [])
        gf[r] = float(M.area(M.merge([t["rle"], M.merge(h)], intersect=True))) / float(M.area(t["rle"])) if h else 0.0
    hold = {r: iou1(t["rle"], M.merge([m for c in {1: (1,), 2: (2,), 3: (1, 2)}[t["category_id"]] for m in own[t["stem"], c]])) for r, t in tools.items()}
    inh = {r for r, v in gf.items() if v >= 0.5}
    res["extra_gt_tool_inside_hand"] = {
        "rule": "術具の正解の mask の画素のうち、自分の手の正解の mask に入る割合が 0.5 以上",
        "n_inside": len(inh), "n_outside": len(tools) - len(inh), "n_inside_with_gt_iou_with_holding_hand_ge50": sum(hold[r] >= 0.5 for r in inh),
        "gt_tool_hand_fraction": B.dist(list(gf.values())),
        "by_video_and_class": dict(sorted(collections.Counter(f"{tools[r]['stem'][:2]} {B.TOOLS[tools[r]['category_id']]}" for r in inh).items())),
        **{f"{c}_{n}": {k: v["n"] for k, v in tool_table({r: m for r, m in q.items() if (r in inh) == f}, tools, own)["全体"]["kinds"].items()}
           for c, q in (("T-A", ta), ("T-D", td)) for n, f in (("inside", True), ("outside", False))},
        "control_tool_mask_outside": {k: v["n"] for k, v in tool_table({r: t["rle"] for r, t in tools.items() if r not in inh}, tools, own)["全体"]["kinds"].items()}}
    side = {}
    for r, t in tools.items():
        h = [m for c in {1: (1,), 2: (2,), 3: (1, 2)}[t["category_id"]] for m in own.get((t["stem"], c), [])]
        if h:
            side[r] = M.merge(h)
    ch = tool_table(side, tools, own)["全体"]
    cl = ap_pair(g3["images"], gl, preds, tw, tw, cats, B.TOOLS)
    res["controls"] = {"tool_mask_as_returned": {k: v["n"] for k, v in cg["kinds"].items()}, "hand_mask_as_returned": {"n": ch["n"], **{k: v["n"] for k, v in ch["kinds"].items()}},
                       "l_tower_mask_as_sam3": [cl["tower_mask"]["AP"], cl["sam3_mask"]["AP"]],
                       "sums": {c: sum(v["n"] for v in res[c]["全体"]["kinds"].values()) for c in ("T-A", "T-D")}}
    k = res["controls"]
    k["checks"] = {"tool_mask_all_judged_tool": k["tool_mask_as_returned"][TK[0]] == len(tools),
                   "tool_mask_all_judged_tool_where_gt_not_inside_hand": res["extra_gt_tool_inside_hand"]["control_tool_mask_outside"][TK[0]] == len(tools) - len(inh),
                   "hand_mask_all_judged_hand": k["hand_mask_as_returned"][TK[1]] == len(side) == len(tools), "l_ap_equal": cl["tower_mask"]["AP"] == cl["sam3_mask"]["AP"],
                   "sum_equals_n_tools": k["sums"]["T-A"] == len(tools) and k["sums"]["T-D"] == len(td), "full_100_reproduces_record": tg["full_100_measured_AP"] == tg["full_100_recorded_AP"]}
    B.write_json(B.REC / "measure_tool.json", res)
    for c in ("T-A", "T-D", "T-A_on_tools_of_T-D"):
        for key, v in res[c].items():
            print(c, key, v["n"], {x: y["n"] for x, y in v["kinds"].items()}, "no side", v["no_holding_hand_mask"], "tool iou med", round(v["tool_iou"]["median"], 4), "mean", round(v["tool_iou"]["mean"], 4), "hand frac med", round(v["hand_fraction"]["median"], 4), "ge50", round(v["hand_fraction"]["ge50"], 4))
    print("T-G", json.dumps(tg, ensure_ascii=False, indent=1))
    print("extra", json.dumps(res["extra_gt_tool_inside_hand"], ensure_ascii=False))
    print("controls", k)


if __name__ == "__main__":
    {"trial": cmd_trial, "hand": cmd_hand, "tool": cmd_tool}[sys.argv[1]]()
