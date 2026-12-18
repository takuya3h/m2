"""学習と評価の注釈を組む（SPEC §4.1、完了判定 h）。本体の .venv。GPU は使わない。書き先は保存先の $P/ann だけ。

学習のフレーム（全候補で同じ集合）: 分割の train 9,627 ＋ 手の無い 30（SPEC §0.2 の 6）＋ extra のうち train の動画 2,986。
    H4_train.json     手の塔（C-1〜C-5）: HTS の mask、4 クラス（1〜4）。経路は repo からの相対
    H4_val.json       手の塔の評価: 前の契約と同じファイルの写し
    det4_*.json       手の検出: 人が描いた bounding box、0 始まりの 4 クラス、絶対の経路。det1_* は「手」の 1 クラス
    rfdetr{4,1}/      RF-DETR が読む形（train/valid の _annotations.coco.json）
    sam_train.json    D-2: 人が描いた bounding box と HTS の mask を、同じクラスの中で IoU の大きい順に 1 対 1 で組にしたもの
幅か高さが 0 以下の bounding box は除く（01_1_0843 の 1 個）。val と test の動画の extra のフレームは、どのファイルにも書かない。"""
from __future__ import annotations

import collections
import shutil
import sys
from pathlib import Path

import numpy as np
from pycocotools import mask as M

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_detector_prep/tools"))
sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_box_sam3_probe/tools"))
import hbs_common as B  # noqa: E402
import hdp_extra as X  # noqa: E402

OLD = C.S / "grasp_hand_towers_tool15/ann"
HTS = C.PROJ / "data/annotations/egosurgery_hts/hand_seg"
TOOL_HAND = C.PROJ / "data/annotations/egosurgery_tool_hand"
FRAMES = "data/raw/OpenSurgery_Dataset/01_frames/initial_videos"


def rle(seg, h=C.H, w=C.W):
    if isinstance(seg, list):
        seg = M.merge(M.frPyObjects(seg, h, w))
    elif isinstance(seg["counts"], list):
        seg = M.frPyObjects(seg, h, w)
    c = seg["counts"]
    assert list(seg["size"]) == [h, w], seg["size"]
    return {"size": [h, w], "counts": c if isinstance(c, str) else c.decode()}


def det_json(frames, boxes, n_cls):
    im, an = [], []
    for k, (s, path) in enumerate(frames, 1):
        im.append({"id": k, "file_name": str(C.REPO / path), "width": C.W, "height": C.H})
        for c, b in boxes.get(s, []):
            an.append({"id": len(an) + 1, "image_id": k, "category_id": c - 1 if n_cls == 4 else 0, "bbox": list(b), "area": b[2] * b[3], "iscrowd": 0})
    names = C.DET_NAMES if n_cls == 4 else ["hand"]
    return {"info": {}, "licenses": [], "images": im, "annotations": an, "categories": [{"id": k, "name": n, "supercategory": "hand"} for k, n in enumerate(names)]}


def main():
    C.ANN.mkdir(parents=True, exist_ok=True)
    rec = {"task_id": C.TASK, "files": {}}
    # ---- フレームの集合
    old = C.load(OLD / "H4_train.json")
    split = [(i["stem"], i["file_name"]) for i in old["images"]]
    both = C.load(TOOL_HAND / "instances_train_handfix.json")
    have = {s for s, _ in split}
    nohand = sorted({C.stem(i["file_name"]) for i in both["images"]} - have)
    with_hand_rows = {i["id"]: C.stem(i["file_name"]) for i in both["images"]}
    hand_cats = {c["id"] for c in both["categories"] if "hand" in c["name"].lower()}
    assert not {with_hand_rows[a["image_id"]] for a in both["annotations"] if a["category_id"] in hand_cats} & set(nohand)
    ex = C.load(HTS / "extra.json")
    exs = sorted(C.stem(i["file_name"]) for i in ex["images"] if C.PART_OF[C.video(C.stem(i["file_name"]))] == "train")
    frames = split + [(s, f"data/raw/ego/train/{C.video(s)}/{s}.jpg") for s in nohand] + [(s, f"{FRAMES}/{s.rsplit('_', 1)[0]}/{s}.jpg") for s in exs]
    stems = [s for s, _ in frames]
    assert len(set(stems)) == len(stems)
    miss = [p for _, p in frames if not (C.REPO / p).exists()]
    assert not miss, miss[:3]
    vids = C.videos_checked(stems, "学習のフレーム", "train")
    valstems = [i["stem"] for i in C.load(OLD / "H4_val.json")["images"]]
    ctrl = set(vids) | {"04"}
    rec["train_frames"] = {"split": len(split), "no_hand": len(nohand), "no_hand_stems": nohand, "extra_train_videos": len(exs), "total": len(frames), "videos": vids,
                           "per_video": dict(sorted(collections.Counter(map(C.video, stems)).items())), "common_with_val_test_videos": sorted(set(vids) & set(C.FOLD_A["val"] + C.FOLD_A["test"])),
                           "common_with_val_frames": len(set(stems) & set(valstems)), "control_04_added_common": sorted(ctrl & set(C.FOLD_A["val"] + C.FOLD_A["test"])),
                           "stems_sha256": __import__("hashlib").sha256("\n".join(sorted(stems)).encode()).hexdigest()}
    # ---- 手の塔（mask）
    imgs = list(old["images"])
    anns = list(old["annotations"])
    cats = {c["id"]: c["name"] for c in ex["categories"]}
    assert cats == C.HANDS == {c["id"]: c["name"] for c in old["categories"]}, cats
    exid = {i["id"]: C.stem(i["file_name"]) for i in ex["images"]}
    by = collections.defaultdict(list)
    for a in ex["annotations"]:
        by[exid[a["image_id"]]].append(a)
    for s, p in frames[len(split):]:
        k = len(imgs) + 1
        imgs.append({"id": k, "file_name": p, "stem": s, "video": C.video(s), "height": C.H, "width": C.W})
        for a in by.get(s, []):
            r = rle(a["segmentation"])
            anns.append({"id": len(anns) + 1, "image_id": k, "category_id": a["category_id"], "segmentation": r, "bbox": [float(v) for v in M.toBbox({**r, "counts": r["counts"].encode()})],
                         "area": int(M.area({**r, "counts": r["counts"].encode()})), "iscrowd": 0, "source": "hand_seg_extra", "source_category_id": a["category_id"], "source_ann_id": a["id"]})
    assert [i["id"] for i in imgs] == list(range(1, len(imgs) + 1)) and len({a["id"] for a in anns}) == len(anns)
    C.write_json(C.ANN / "H4_train.json", {"info": {"description": C.TASK}, "images": imgs, "annotations": anns, "categories": old["categories"]}, indent=None)
    shutil.copyfile(OLD / "H4_val.json", C.ANN / "H4_val.json")
    rec["masks"] = {"split": len(old["annotations"]), "extra": len(anns) - len(old["annotations"]), "total": len(anns), "per_class": dict(sorted(collections.Counter(a["category_id"] for a in anns).items())),
                    "empty_masks": sum(1 for a in anns if not M.area({**a["segmentation"], "counts": a["segmentation"]["counts"].encode()} if isinstance(a["segmentation"], dict) else a["segmentation"]))}
    # ---- 手の検出（人が描いた bounding box）
    hb, meta = X.hands_of([TOOL_HAND / "train.json"], X.MAP_TOOLSIDE)
    master, _ = X.hands_of(sorted(X.MASTER.glob("*/annotations.json")), X.MAP_MASTER)
    boxes = {**{s: hb[s] for s, _ in split}, **{s: [] for s in nohand}, **{s: master[s] for s in exs}}
    bad = [(s, c, b) for s, v in boxes.items() for c, b in v if b[2] <= 0 or b[3] <= 0]
    boxes = {s: [(c, b) for c, b in v if b[2] > 0 and b[3] > 0] for s, v in boxes.items()}
    vb, _ = X.hands_of([TOOL_HAND / "val.json"], X.MAP_TOOLSIDE)
    vframes = [(i["stem"], i["file_name"]) for i in C.load(C.ANN / "H4_val.json")["images"]]
    C.videos_checked([s for s, _ in vframes], "評価のフレーム", "val")
    assert set(vb) == {s for s, _ in vframes}
    for n in (4, 1):
        tr, va = det_json(frames, boxes, n), det_json(vframes, vb, n)
        assert [i["id"] for i in va["images"]] == [i["id"] for i in C.load(C.ANN / "H4_val.json")["images"]]      # 手の塔の評価と同じ画像の番号
        for part, d in (("train", tr), ("val", va)):
            C.write_json(C.ANN / f"det{n}_{part}.json", d, indent=None)
            C.write_json(C.ANN / f"rfdetr{n}" / {"train": "train", "val": "valid"}[part] / "_annotations.coco.json", d, indent=None)
    rec["boxes"] = {"split": sum(len(hb[s]) for s, _ in split), "extra": sum(len(master[s]) for s in exs), "removed_zero_size": bad, "total": sum(map(len, boxes.values())),
                    "per_class": dict(sorted(collections.Counter(c for v in boxes.values() for c, _ in v).items())), "val_images": len(vframes), "val": sum(map(len, vb.values())), "source": meta}
    # ---- D-2 の組（同じクラスの中で 1 対 1、IoU 0.5 以上）
    mk = collections.defaultdict(list)
    sid = {i["id"]: i["stem"] for i in imgs}
    for a in anns:
        mk[sid[a["image_id"]]].append(a)
    pairs, iou, unpaired = [], [], 0
    for s, p in frames:
        rows = []
        for c in C.HANDS:
            g, m = [b for k, b in boxes[s] if k == c], [a for a in mk[s] if a["category_id"] == c]
            if not g:
                continue
            got = [(i, j, u) for i, j, u in B.match1to1(B.iou_xywh(g, [a["bbox"] for a in m])) if u >= 0.5] if m else []
            unpaired += len(g) - len(got)
            for i, j, u in got:
                seg = m[j]["segmentation"]
                rows.append({"category_id": c, "box": [g[i][0], g[i][1], g[i][0] + g[i][2], g[i][1] + g[i][3]], "counts": seg["counts"] if isinstance(seg["counts"], str) else rle(seg)["counts"]})
                iou.append(u)
        if rows:
            pairs.append({"stem": s, "file_name": p, "rows": rows})
    C.write_json(C.ANN / "sam_train.json", pairs, indent=None)
    rec["sam_pairs"] = {"frames": len(pairs), "pairs": len(iou), "unpaired_boxes": unpaired, "iou_median": float(np.median(iou)), "iou_min": float(min(iou))}
    for f in sorted(C.ANN.rglob("*.json")):
        rec["files"][str(f.relative_to(C.ANN))] = {"bytes": f.stat().st_size, "sha256": C.sha256(f)}
    C.write_json(C.REC / "data.json", rec)
    print({k: v for k, v in rec.items() if k != "files"})


if __name__ == "__main__":
    main()
