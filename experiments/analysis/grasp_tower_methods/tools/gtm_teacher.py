"""extra のフレーム（train の動画の分だけ）の把持の教師を、今の把持塔の教師と同じ規則で作る（SPEC 5.1、Task A）。本体の .venv。GPU は使わない。

前々の契約の道具 `ght15_teacher.py` の部品（15 クラスの表、IoU、境界の作り方）を変えずに読む。種類の決め方は同じ 4 段を同じ順・同じ閾値で当てる:
    1 tool_seg に同一の mask が在る → その種類　2 検出塔の bounding box と IoU 0.5 以上 → その種類
    3 元の注釈（master）の bounding box と IoU 0.5 以上 → その種類　4 どれにも当たらない → 種類なし（学習から除く）
extra のフレームは検出塔の注釈（分割のフレームだけ）に無いので、2 は当たらない。当たった数を記録する。

    build   $G/ann/G3fb_train.json（分割）の後ろに extra を足した G3fb_train.json と、val・extra なしの写しを書く
対照: 同じ関数を分割の train に当てて、前々の契約の記録（種類と段）との不一致を数える。"""
from __future__ import annotations

import collections
import shutil
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/grasp_hand_towers_tool15/tools"))
import ght15_teacher as T  # noqa: E402

R = 4
INV = {3: 1, 4: 2, 5: 3}
FRAMES = "data/raw/OpenSurgery_Dataset/01_frames/initial_videos"


def types(part):
    """part（"train" か "extra"）の、train の動画のフレームの術具の mask ごとの種類と段。"""
    t15 = T.det15()
    vids = set(C.FOLD_A["train"])
    hts, by = T.load_coco(T.HTS / "hand_tool_seg" / f"{part}.json")
    ts, tby = T.load_coco(T.HTS / "tool_seg" / f"{part}.json")
    tsn = {c["id"]: c["name"] for c in ts["categories"]}
    det = {f["frame"]: f for c in C.load(T.JM / "train.json")["clips"] for f in c["frames"]}
    names = C.load(T.JM / "tool_categories.json")
    master = collections.defaultdict(list)
    for v in sorted(vids):
        d = C.load(T.MASTER / v / "annotations.json")
        cats = {c["id"]: c["name"] for c in d["categories"]}
        m = {i["id"]: Path(i["file_name"]).stem for i in d["images"]}
        for x in d["annotations"]:
            if "Hand" not in cats[x["category_id"]]:
                master[m[x["image_id"]]].append((cats[x["category_id"]], x["bbox"]))
    recs = []
    stems = {Path(i["file_name"]).stem: i for i in hts["images"] if C.video(Path(i["file_name"]).stem) in vids}
    for s, anns in by.items():
        if s not in stems:
            continue
        same = {x["segmentation"]["counts"]: x for x in tby.get(s, [])}
        for x in anns:
            if x["category_id"] <= 2:
                continue
            t = same.get(x["segmentation"]["counts"])
            cls, src = (tsn[t["category_id"]], "tool_seg") if t is not None else (None, "none")
            if t is None:
                f = det.get(s)
                iou = [T.box_iou(x["bbox"], b) for b in (f["boxes"] if f else [])]
                cand = [(T.box_iou(x["bbox"], b), n) for n, b in master.get(s, [])]
                if iou and max(iou) >= 0.5:
                    cls, src = names[str(f["tool_labels"][int(np.argmax(iou))])], "bbox"
                elif cand and max(cand)[0] >= 0.5:
                    cls, src = max(cand)[1], "master"
            g = T.group_of(cls, t15)
            recs.append({"part": part, "stem": s, "ann_id": x["id"], "category_id": x["category_id"], "side": T.SIDE[x["category_id"]], "cls": cls, "src": src, "group": g, "keep": g in t15})
    return recs, stems, by, sum(s in det for s in stems), sum(s in master for s in stems)


def _frame(args):
    """1 フレームの、残した術具の境界（半径 R）。返す: [(術具の番号, 境界の mask か None, 手の有無)]"""
    from grasppilot.grasp_signals import decode
    from pycocotools import mask as M
    stem, tools, hands = args
    left, right, _ = T.hand_masks(hands, C.H, C.W)
    out = []
    for x in tools:
        tool = decode(x["segmentation"], C.H, C.W).astype(bool)
        hand = T.hand_for(INV[x["category_id"]], left, right)
        b = T.boundary_of(hand, tool, R, R + 1) if hand.any() else np.zeros_like(tool)
        if not b.any():
            out.append((x["id"], None, bool(hand.any())))
            continue
        r = M.encode(np.asfortranarray(b.astype(np.uint8)))
        bb = [float(v) for v in M.toBbox(r)]
        out.append((x["id"], {"segmentation": {"size": r["size"], "counts": r["counts"].decode()}, "bbox": bb, "area": int(M.area(r))}, True))
    return stem, out


def counts(recs):
    return {"tool_masks": len(recs), "by_stage": dict(collections.Counter(r["src"] for r in recs)), "by_group": dict(sorted(collections.Counter(r["group"] for r in recs).items())),
            "kept": sum(r["keep"] for r in recs), "removed": sum(not r["keep"] for r in recs), "kept_per_side": dict(collections.Counter(r["side"] for r in recs if r["keep"]))}


def main():
    C.ANN.mkdir(parents=True, exist_ok=True)
    res = {"task_id": C.TASK, "written_at": C.now(), "r": R}
    # ---- 対照: 分割の train に同じ関数を当てる
    mine, *_ = types("train")
    ref = [r for r in C.load(C.OLD / "ann/G3f_records.json")["records"] if r["part"] == "train"]
    c = T.compare(mine, ref)
    spiked = [dict(r) for r in mine]
    spiked[0]["cls"] = "x"
    res["control_split_train"] = {**c, "control_one_changed_mismatch": T.compare(spiked, ref)["mismatch"]}
    assert not (c["mismatch"] or c["only_mine"] or c["only_ref"]), c
    # ---- extra
    recs, stems, by, in_det, in_master = types("extra")
    keep = {r["ann_id"] for r in recs if r["keep"]}
    base = C.load(C.OLD / "ann/G3fb_train.json")
    val = C.load(C.OLD / "ann/G3fb_val.json")
    have = {i["stem"] for i in base["images"]}
    names = sorted(stems)
    C.videos_checked(names, "extra の把持の教師", "train")
    assert not have & set(names) and not {i["stem"] for i in val["images"]} & set(names)
    paths = {s: f"{FRAMES}/{s.rsplit('_', 1)[0]}/{s}.jpg" for s in names}
    miss = [p for p in paths.values() if not (C.PROJ / p).exists()]
    assert not miss, miss[:3]
    hand, hby = T.load_coco(T.HTS / "hand_seg/extra.json")
    hstems = {Path(i["file_name"]).stem for i in hand["images"]}
    tools = {s: [x for x in by.get(s, []) if x["category_id"] in INV and x["id"] in keep] for s in names}
    with Pool(24) as pool:
        bnd = dict(pool.imap_unordered(_frame, [(s, tools[s], [x for x in by.get(s, []) if x["category_id"] <= 2]) for s in names], chunksize=8))
    images, anns = list(base["images"]), list(base["annotations"])
    nid, made = max(a["id"] for a in anns), 0
    for s in names:
        k = len(images) + 1
        images.append({"id": k, "file_name": paths[s], "stem": s, "video": C.video(s), "height": stems[s]["height"], "width": stems[s]["width"]})
        b = {i: m for i, m, _ in bnd[s]}
        for x in tools[s]:
            nid += 1
            anns.append({"id": nid, "image_id": k, "category_id": INV[x["category_id"]], "segmentation": x["segmentation"], "bbox": x["bbox"], "area": x.get("area"), "iscrowd": 0,
                         "source": "hand_tool_seg_extra", "source_category_id": x["category_id"], "source_ann_id": x["id"]})
            t = nid
            if b[x["id"]] is not None:
                nid, made = nid + 1, made + 1
                anns.append({"id": nid, "image_id": k, "category_id": 4, **b[x["id"]], "iscrowd": 0, "source": "boundary", "tool_ann_id": t, "r": R})
    assert [i["id"] for i in images] == list(range(1, len(images) + 1)) and len({a["id"] for a in anns}) == len(anns)
    assert images[:len(base["images"])] == base["images"] and anns[:len(base["annotations"])] == base["annotations"]
    withx = C.ANN / "withextra"
    noex = C.ANN / "noextra"
    for d in (withx, noex):
        d.mkdir(exist_ok=True)
        shutil.copyfile(C.OLD / "ann/G3fb_val.json", d / "G3fb_val.json")
    C.write_json(withx / "G3fb_train.json", {**base, "info": {"description": f"{C.TASK}: 分割の train ＋ extra のうち train の動画"}, "images": images, "annotations": anns}, indent=None)
    shutil.copyfile(C.OLD / "ann/G3fb_train.json", noex / "G3fb_train.json")
    fs = sorted(i["stem"] for i in images)
    forbidden = set(C.FOLD_A["val"] + C.FOLD_A["test"])
    vids = {C.video(s) for s in fs}
    res["extra"] = {"frames": len(names), "videos": sorted({C.video(s) for s in names}), "per_video": dict(sorted(collections.Counter(map(C.video, names)).items())), **counts(recs),
                    "frames_in_detector_annotations": in_det, "frames_in_master": in_master, "boundary_instances": made, "tools_without_boundary": sum(m is None for v in bnd.values() for _, m, _ in v),
                    "tools_hand_absent": sum(not h for v in bnd.values() for _, _, h in v), "frames_without_tool_after": sum(not tools[s] for s in names),
                    "frames_emptied_by_filter": len({r["stem"] for r in recs} - {s for s in names if tools[s]}), "grasp_frames_without_hand_mask_annotation": sorted(set(names) - hstems)}
    res["split"] = {"frames": len(base["images"]), "annotations": len(base["annotations"])}
    res["train_total"] = {"frames": len(images), "annotations": len(anns), "per_class": dict(sorted(collections.Counter(a["category_id"] for a in anns).items())), "videos": sorted(vids), "common_with_val_test_videos": sorted(vids & forbidden),
                          "control_04_added_common": sorted((vids | {"04"}) & forbidden), "common_with_val_frames": len(set(fs) & {i["stem"] for i in val["images"]})}
    res["files"] = {str(f.relative_to(C.ANN)): {"bytes": f.stat().st_size, "sha256": C.sha256(f)} for f in sorted(C.ANN.rglob("G3fb_*.json"))}
    C.write_json(C.ANN / "extra_records.json", {"task_id": C.TASK, "records": recs}, indent=None)
    C.write_json(C.REC / "teacher.json", res)
    print({k: v for k, v in res.items() if k != "files"})


if __name__ == "__main__":
    main()
