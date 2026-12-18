"""調査 2（SPEC §4、完了判定 d）: 手の正解（手だけの注釈 egosurgery_tool_hand/{train,val}.json）の検査。本体の .venv。GPU は使わない。
test.json は画像の数と行の数だけを出す。"""
from __future__ import annotations

import collections
import copy
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image
from pycocotools import mask as M

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_box_sam3_probe/tools"))
import hbs_common as B  # noqa: E402

SMALL = 0.0001 * C.W * C.H      # 画像の 0.01%（SPEC §0.2 の 9）


def box_checks(d):
    im = {i["id"]: i for i in d["images"]}
    r = collections.defaultdict(list)
    seen = collections.defaultdict(list)
    for a in d["annotations"]:
        i = im[a["image_id"]]
        x, y, w, h = a["bbox"]
        e = [C.stem(i["file_name"]), C.HANDS[a["category_id"]], [float(v) for v in a["bbox"]]]
        if w <= 0 or h <= 0:
            r["幅か高さが 0 以下"].append(e)
        if x < 0 or y < 0 or x + w > i["width"] or y + h > i["height"]:
            r["画像の外に出る"].append(e)
        if w * h < SMALL:
            r["面積が画像の 0.01% 未満"].append(e)
        seen[a["image_id"], tuple(a["bbox"])].append(e)
    for v in seen.values():
        if len(v) > 1:
            r["同じ画像の中で完全に重なる"].append([v[0][0], [x[1] for x in v], v[0][2]])
    keys = ("幅か高さが 0 以下", "画像の外に出る", "同じ画像の中で完全に重なる", "面積が画像の 0.01% 未満")
    return {k: {"n": len(r[k]), "examples": r[k][:20]} for k in keys}


def size_of(p):
    with Image.open(p) as im:
        return im.size


def part_check(part):
    d = C.load(C.TOOL_HAND / f"{part}.json")
    tool = C.load(C.TOOL / f"instances_{part}.json")
    im = {i["id"]: C.stem(i["file_name"]) for i in d["images"]}
    tpath = {C.stem(i["file_name"]): C.RAW_EGO / i["file_name"] for i in tool["images"]}
    cls = {C.HANDS[c]: n for c, n in sorted(collections.Counter(a["category_id"] for a in d["annotations"]).items())}
    byv = collections.defaultdict(lambda: collections.Counter())
    for a in d["annotations"]:
        byv[C.video(im[a["image_id"]])][C.HANDS[a["category_id"]]] += 1
    fv = collections.Counter(C.video(s) for s in im.values())
    ps = [tpath[s] for s in im.values()]
    exist = [p for p in ps if p.is_file()]
    with ThreadPoolExecutor(16) as ex:
        sizes = collections.Counter(ex.map(size_of, exist))
    ck = box_checks(d)
    bad = copy.deepcopy(d)
    bad["annotations"].append({**copy.deepcopy(d["annotations"][0]), "id": 10**9, "bbox": [10, 10, 0, 50]})
    ctl = {"足さない写し": box_checks(copy.deepcopy(d))["幅か高さが 0 以下"]["n"], "幅 0 を 1 個足した写し": box_checks(bad)["幅か高さが 0 以下"]["n"]}
    have = {a["image_id"] for a in d["annotations"]}
    r = {"file": C.rel(C.TOOL_HAND / f"{part}.json"), "sha256": C.sha256(C.TOOL_HAND / f"{part}.json"), "images": len(d["images"]), "annotations": len(d["annotations"]), "per_class": cls,
         "per_video": {v: {"frames": fv[v], **byv[v]} for v in sorted(fv)}, "box_checks": ck, "control_zero_width": {**ctl, "pass": ctl["幅 0 を 1 個足した写し"] - ctl["足さない写し"] == 1 and ctl["足さない写し"] == ck["幅か高さが 0 以下"]["n"]},
         "images_listed_without_hand": len(set(im) - have), "tool_side_images": len(tpath), "tool_side_images_not_in_hand_side": len(set(tpath) - set(im.values())),
         "not_in_hand_side": sorted(set(tpath) - set(im.values())), "hand_side_images_not_in_tool_side": len(set(im.values()) - set(tpath)),
         "duplicate_file_names": len(d["images"]) - len(set(im.values())),
         "image_files_exist": [len(exist), len(ps)], "image_sizes": {f"{w}x{h}": n for (w, h), n in sizes.items()}, "declared_sizes": dict(collections.Counter(f"{i['width']}x{i['height']}" for i in d["images"]))}
    # HTS の側の手と対応しなかった手の一覧（前の契約と同じ対応づけ: クラスを使わず 1 対 1、IoU 0.5 以上）
    seg, gt = B.load_handseg(part), {s: [] for s in tpath}
    for a in d["annotations"]:
        gt[im[a["image_id"]]].append((a["category_id"], [float(x) for x in a["bbox"]]))
    matched, un = 0, {"HTS の側だけ": [], "手だけの注釈の側だけ": []}
    for s in sorted(set(seg) | set(gt)):
        a, b = seg.get(s, []), gt.get(s, [])
        m = [(i, j) for i, j, u in B.match1to1(B.iou_xywh([x[1] for x in a], [x[1] for x in b])) if u >= 0.5] if a and b else []
        matched += len(m)
        ui, uj = {i for i, _ in m}, {j for _, j in m}
        un["HTS の側だけ"] += [[s, C.HANDS[a[i][0]], a[i][1]] for i in range(len(a)) if i not in ui]
        un["手だけの注釈の側だけ"] += [[s, C.HANDS[b[j][0]], b[j][1]] for j in range(len(b)) if j not in uj]
    r["hts_match"] = {"hts_hands": sum(map(len, seg.values())), "matched": matched, "unmatched": {k: {"n": len(v), "per_class": dict(collections.Counter(x[1] for x in v)), "list": v} for k, v in un.items()}}
    # 手の mask が持っている術具を覆う例（術具の正解の mask と、持つ側の手の正解の mask の IoU が 0.5 以上）
    ht = C.load(C.HTS / f"hand_tool_seg/{part}.json")
    htn = {i["id"]: C.stem(i["file_name"]) for i in ht["images"]}
    own, held_all = collections.defaultdict(list), []
    for a in ht["annotations"]:
        (own[htn[a["image_id"]], a["category_id"]].append(B.to_rle(a["segmentation"])) if a["category_id"] <= 2 else held_all.append((htn[a["image_id"]], a["category_id"] - 2, a["segmentation"])))
    g3 = C.load(B.O / f"ann/G3fb_{part}.json")
    g3n = {i["id"]: i["stem"] for i in g3["images"]}
    held_15 = [(g3n[a["image_id"]], a["category_id"], a["segmentation"]) for a in g3["annotations"] if a["category_id"] <= 3]

    def cover(tools):
        out = []
        for s, c, seg in tools:
            hold = [m for k in {1: (1,), 2: (2,), 3: (1, 2)}[c] for m in own.get((s, k), [])]
            v = float(M.iou([B.to_rle(seg)], [M.merge(hold)], [0])[0, 0]) if hold else 0.0
            if v >= 0.5:
                out.append([s, B.TOOLS[c], round(v, 4)])
        return {"held_tools": len(tools), "n_iou_ge50": len(out), "by_video": dict(sorted(collections.Counter(C.video(x[0]) for x in out).items())), "by_kind": dict(collections.Counter(x[1] for x in out)), "list": out}
    r["hand_mask_covers_tool"] = {"前の契約と同じ術具の集合（Tool15。G3fb）": cover(held_15), "hand_tool_seg の持たれた術具すべて": cover(held_all)}
    return r


def main():
    res = {"task_id": C.TASK, "small_area_px": SMALL, "parts": {p: part_check(p) for p in ("train", "val")}}
    t = C.load(C.TOOL_HAND / "test.json")
    res["test_counts_only"] = {"images": len(t["images"]), "annotations": len(t["annotations"])}
    res["control_val_cover_equals_previous_contract_38"] = res["parts"]["val"]["hand_mask_covers_tool"]["前の契約と同じ術具の集合（Tool15。G3fb）"]["n_iou_ge50"] == 38
    C.write_json(C.REC / "hand_gt_check.json", res)
    for p, r in res["parts"].items():
        print(p, {k: r[k] for k in ("images", "annotations", "per_class", "control_zero_width", "tool_side_images_not_in_hand_side", "hand_side_images_not_in_tool_side", "duplicate_file_names", "images_listed_without_hand", "image_files_exist", "image_sizes", "declared_sizes")})
        print("  ", {k: (v["n"], v["examples"][:3]) for k, v in r["box_checks"].items()})
        print("   対応", r["hts_match"]["hts_hands"], r["hts_match"]["matched"], {k: (v["n"], v["per_class"]) for k, v in r["hts_match"]["unmatched"].items()})
        print("   覆う", {q: {k: v for k, v in x.items() if k != "list"} for q, x in r["hand_mask_covers_tool"].items()})
    print(res["test_counts_only"], "val 38:", res["control_val_cover_equals_previous_contract_38"])


if __name__ == "__main__":
    main()
