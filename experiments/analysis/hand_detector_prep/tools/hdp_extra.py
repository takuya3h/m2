"""調査 1 の後半（SPEC §3.6、完了判定 c）: HTS の 3 種類の extra のフレームの数と、extra のフレームに付いた人が描いた手の bounding box の在りか。本体の .venv。GPU は使わない。

    val と test の動画の分は、フレームの数と個数だけを出す（クラス別・位置・大きさは出さない）。"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402

SEGS = ("hand_seg", "hand_tool_seg", "tool_seg")
BBOX = C.PROJ / "data/raw/OpenSurgery_Dataset/05_egosurgery_hts/egosurgery_tool_bbox/annotations/bbox"
MASTER = C.PROJ / "data/raw/OpenSurgery_Dataset/00_master_annotations/annotations_raw"
MAP_MASTER = {"First Person's Left Hand": 1, "First Person's Right Hand": 2, "Other Person's Left Hand": 3, "Other Person's Right Hand": 4}
MAP_TOOLSIDE = {"Own hands left": 1, "Own hands right": 2, "Other hands left": 3, "Other hands right": 4}


def part_of(s):
    return C.PART_OF[C.video(s)]


def image_index():
    """画像のファイルの在りか: 置き場ごとの stem の集合。"""
    roots = {"data/raw/ego": C.RAW_EGO, "data/raw/OpenSurgery_Dataset/01_frames/initial_videos": C.PROJ / "data/raw/OpenSurgery_Dataset/01_frames/initial_videos",
             "data/raw/EgoSurgery_HTS2/images": C.PROJ / "data/raw/EgoSurgery_HTS2/images"}
    return {k: {p.stem for p in r.rglob("*.jpg")} for k, r in roots.items()}


def hands_of(files, cmap):
    """手の注釈 {frame: [(class 1..4, bbox)]}。注釈の無い画像は空で持つ。画像の無い注釈は数える。"""
    out, orphan, dup = {}, 0, 0
    for f in files:
        d = C.load(f)
        cid = {c["id"]: cmap[c["name"]] for c in d["categories"] if c["name"] in cmap}
        im = {i["id"]: C.stem(i["file_name"]) for i in d["images"]}
        for s in im.values():
            dup += s in out
            out.setdefault(s, [])
        for a in d["annotations"]:
            if a["category_id"] in cid:
                if a["image_id"] not in im:
                    orphan += 1
                    continue
                out[im[a["image_id"]]].append((cid[a["category_id"]], tuple(float(x) for x in a["bbox"])))
    return out, {"anns_without_image": orphan, "frames_listed_twice": dup}


def dist(v):
    v = np.asarray(v)
    q = np.percentile(v, [0, 25, 50, 75, 100]) if len(v) else []
    return {"n": int(len(v)), "min_q1_med_q3_max": [float(x) for x in q], "hist": {k: int(((v >= a) & (v < b)).sum()) for k, a, b in (("1", 1, 2), ("2", 2, 3), ("3-5", 3, 6), ("6-10", 6, 11), ("11-30", 11, 31), ("31-", 31, 10**9))}}


def same(a, b):
    return collections.Counter(a) == collections.Counter(b)


def main():
    imgs = image_index()
    anyimg = set().union(*imgs.values())
    tool_split = {p: {C.stem(i["file_name"]) for i in C.load(C.TOOL / f"instances_{p}.json")["images"]} for p in ("train", "val", "test")}
    res = {"task_id": C.TASK, "image_files": {k: len(v) for k, v in imgs.items()}, "tool_split_frames": {k: len(v) for k, v in tool_split.items()}, "types": {}}
    extra_frames = {}
    for t in SEGS:
        d = C.load(C.HTS / t / "extra.json")
        names = {c["id"]: c["name"] for c in d["categories"]}
        im = {i["id"]: C.stem(i["file_name"]) for i in d["images"]}
        n_ann = collections.Counter(im[a["image_id"]] for a in d["annotations"])
        ex = extra_frames[t] = set(im.values())
        split = {p: {C.stem(i["file_name"]) for i in C.load(C.HTS / t / f"{p}.json")["images"]} for p in ("train", "val", "test")}
        allsplit = set().union(*split.values())
        clips = {}
        for s in sorted(ex):
            e = clips.setdefault(C.clip(s), {"part": part_of(s), "frames": 0, "anns": 0})
            e["frames"] += 1
            e["anns"] += n_ann[s]
        agg = lambda key: {k: {"frames": sum(1 for s in ex if key(s) == k), "anns": sum(n for s, n in n_ann.items() if key(s) == k)} for k in sorted({key(s) for s in ex})}  # noqa: E731
        byclip = collections.defaultdict(list)
        for s in tool_split["train"]:
            byclip[C.clip(s)].append(int(s.split("_")[2]))
        gap, none = [], collections.Counter()
        for s in ex:
            if part_of(s) == "train":
                a = np.array(byclip.get(C.clip(s), []))
                if len(a):
                    gap.append(int(np.abs(a - int(s.split("_")[2])).min()))
                else:
                    none[C.clip(s)] += 1
        res["types"][t] = {
            "file_sha256": C.sha256(C.HTS / t / "extra.json"), "frames": len(ex), "anns": len(d["annotations"]), "frames_with_ann": len(n_ann), "n_clips": len(clips), "clips": clips,
            "by_video": agg(C.video), "by_part": agg(part_of),
            "train_videos_per_class": dict(sorted(collections.Counter(names[a["category_id"]] for a in d["annotations"] if part_of(im[a["image_id"]]) == "train").items(), key=lambda x: -x[1])),
            "frames_with_image_file": {"いずれか": len(ex & anyimg), **{k: len(ex & v) for k, v in imgs.items()}},
            "train_videos_frames_with_image_file": {k: len({s for s in ex if part_of(s) == "train"} & v) for k, v in imgs.items()},
            "frame_number_gap_to_tool_split_same_clip_train_videos": {**dist(gap), "frames_in_clips_without_split_frames": dict(none)},
            "videos_16_to_22": sorted({C.video(s) for s in ex} & {str(v) for v in range(16, 23)}),
            "control_common_with_own_split": len(ex & allsplit), "control_common_with_tool_split": len(ex & set().union(*tool_split.values())),
            "control_split_put_in_as_extra": {"put_in": len(allsplit), "common": len(allsplit & allsplit), "with_tool_split": len(allsplit & set().union(*tool_split.values()))}}
    # 人が描いた手の bounding box の在りか。正解の手だけの注釈（train・val）と、同じフレームで行が同じかを見て、同じ出所かを判定する
    gt = {}
    for p in ("train", "val"):
        gt.update(hands_of([C.TOOL_HAND / f"{p}.json"], MAP_TOOLSIDE)[0])
    segbox = {}
    for p in ("train", "val", "extra"):
        segbox.update(hands_of([C.HTS / "hand_seg" / f"{p}.json"], MAP_MASTER)[0])
    src = {"egosurgery_tool_bbox/annotations/bbox/by_video/hands/*/annotations.json": hands_of(sorted((BBOX / "by_video/hands").glob("*/annotations.json")), MAP_TOOLSIDE),
           "egosurgery_tool_bbox/annotations/bbox/by_split/hands/*.json": hands_of(sorted((BBOX / "by_split/hands").glob("*.json")), MAP_TOOLSIDE),
           "00_master_annotations/annotations_raw/*/annotations.json": hands_of(sorted(MASTER.glob("*/annotations.json")), MAP_MASTER),
           "（比べる相手）HTS の hand_seg の bbox の欄（mask の外接）": (segbox, {})}
    ex = extra_frames["hand_seg"]
    extr = {s for s in ex if part_of(s) == "train"}
    out = {}
    for k, (h, meta) in src.items():
        common = [s for s in gt if s in h]
        eq = sum(same(h[s], gt[s]) for s in common)
        seg_common = [s for s in h if s in segbox and C.video(s) not in C.TEST_VIDEOS]
        e = {"frames": len(h), "hands": sum(map(len, h.values())), **meta, "n_clips": len({C.clip(s) for s in h}),
             "gt_train_val_frames": len(gt), "gt_frames_found": len(common), "gt_frames_identical_rows": eq,
             "frames_identical_to_hand_seg_mask_box": [sum(same(h[s], segbox[s]) for s in seg_common), len(seg_common)],
             "extra_frames_found": len(ex & set(h)), "extra_frames_with_hand": sum(1 for s in ex if h.get(s)), "extra_hands": sum(len(h.get(s, [])) for s in ex),
             "extra_by_part": {p: {"frames_with_hand": sum(1 for s in ex if part_of(s) == p and h.get(s)), "hands": sum(len(h.get(s, [])) for s in ex if part_of(s) == p)} for p in ("train", "val", "test")},
             "extra_train_videos_per_class": {C.HANDS[c]: sum(1 for s in extr for x in h.get(s, []) if x[0] == c) for c in C.HANDS},
             "extra_train_frames_same_class_counts_as_hand_seg": [sum(collections.Counter(x[0] for x in h.get(s, [])) == collections.Counter(x[0] for x in segbox[s]) for s in extr), len(extr)],
             "frames_outside_tool_split_and_extra": {p: len([s for s in h if s not in ex and s not in set().union(*tool_split.values()) and part_of(s) == p]) for p in ("train", "val", "test")}}
        out[k] = e
    res["human_hand_boxes"] = out
    best = src["egosurgery_tool_bbox/annotations/bbox/by_video/hands/*/annotations.json"][0]
    other = src["00_master_annotations/annotations_raw/*/annotations.json"][0]
    common = [s for s in extr if best.get(s) and other.get(s)]
    res["by_video_vs_master_on_extra_train"] = {"frames": len(common), "identical_rows": sum(same(best[s], other[s]) for s in common)}
    # 対応づけた IoU（クラスを使わず 1 対 1、IoU 0.5 以上）。train の動画の extra と、分割の中で同じ測り方をした値を並べる
    sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_box_sam3_probe/tools"))
    import hbs_common as B

    def pair(h, frames):
        v, agree, n = [], 0, 0
        for s in frames:
            a, b = h.get(s, []), segbox.get(s, [])
            n += len(b)
            if a and b:
                for i, j, u in B.match1to1(B.iou_xywh([x[1] for x in b], [x[1] for x in a])):
                    if u >= 0.5:
                        v.append(u)
                        agree += b[i][0] == a[j][0]
        return {"hand_seg_hands": n, "matched": len(v), "iou_median": float(np.median(v)) if v else None, "identical_box": int(sum(x == 1.0 for x in v)), "class_agree": agree}
    res["iou_with_hand_seg"] = {"extra（train の動画）by_video": pair(best, sorted(extr)), "extra（train の動画）master": pair(other, sorted(extr)), "分割の train（手だけの注釈）": pair(gt, sorted(tool_split["train"] & set(segbox)))}
    C.write_json(C.REC / "extra_frames.json", res)
    for t, r in res["types"].items():
        print(t, r["frames"], r["anns"], r["by_part"], r["frames_with_image_file"], r["frame_number_gap_to_tool_split_same_clip_train_videos"], "共通", r["control_common_with_own_split"], r["control_common_with_tool_split"], r["control_split_put_in_as_extra"], r["n_clips"])
        print("   train class", r["train_videos_per_class"])
    print(json.dumps({k: res[k] for k in ("human_hand_boxes", "by_video_vs_master_on_extra_train", "iou_with_hand_seg")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
