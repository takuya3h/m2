"""把持塔の教師（T-2026-12-15-grasp-hand-towers-rebuild-tool15、SPEC §3、Task B）。本体の .venv。GPU は使わない。

    statsref   統計の道具（docs/analysis_scripts/hts_phase_tool_annotation_stats.py）の「把持術具のクラスを決める」節までを、
               train と val の動画に限って回す（test・extra の注釈とファイルを開かない。開こうとしたら止まる）。
               道具の本文は変えず、読み込む範囲（SPLITS・FILES と glob の結果）だけを差し替えて実行する。mask ごとの種類と段を書く
    build      §3.1 の絞り込み（本道具の実装。4 段を同じ順・同じ閾値で決める）。G3f_{train,val}.json（3 クラス）と mask ごとの記録を書く
    crosscheck 本道具の種類と段を statsref と mask ごとに突き合わせる（完了判定 c と、その対照）
    radius     §3.2 の dilation の大きさ r の候補ごとに、train の境界が空にならない術具の割合（完了判定 d と、その対照）
    boundary   採った r で境界の instance を作り、G3fb_{train,val}.json（3 クラスと境界の 4 クラス）を書く
"""
from __future__ import annotations

import argparse
import collections
import glob as _glob
import json
import re
import sys
from pathlib import Path

import numpy as np

PROJ = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(PROJ / "scripts"))
sys.path.insert(0, str(PROJ / "src"))
from stage2pilot import common as C  # noqa: E402

TASK = "T-2026-12-15-grasp-hand-towers-rebuild-tool15"
STATS = PROJ / "docs/analysis_scripts/hts_phase_tool_annotation_stats.py"
HTS = PROJ / "data/annotations/egosurgery_hts"
JM = PROJ / "data/processed/joint_manifest"
MASTER = PROJ / "data/raw/OpenSurgery_Dataset/00_master_annotations/annotations_raw"
LOSS_MASK_DIR = HTS / "hand_tool_seg/loss_mask"
SIDE = {3: "左", 4: "右", 5: "両手"}
EXCL = ("Suture, Suture Needle", "BiClamp")
STATS_END = "src_cnt = collections.Counter("     # 統計の道具の「把持術具のクラスを決める」節の最後の行の頭


def fold_videos():
    f = C.fold_a()
    return {"train": f["train"], "val": f["val"]}, set(C.TEST_VIDEOS)


def det15():
    """検出塔の注釈のクラスの表（Fold A の instances_train.json と instances_val.json。同じであることを確かめる）。"""
    names = []
    for p in ("train", "val"):
        d = json.loads((C.DET_ANN_A / f"instances_{p}.json").read_text())
        names.append([c["name"] for c in sorted(d["categories"], key=lambda c: c["id"])])
    assert names[0] == names[1] and len(names[0]) == 15, names
    return names[0]


def group_of(cls, t15):
    if cls is None:
        return "untyped"
    if cls in t15:
        return cls
    if cls in EXCL:
        return cls
    return "other_not_in_15"


# ---------------------------------------------------------------- statsref
def cmd_statsref(a):
    tv, test = fold_videos()
    pat = re.compile(r"(?:^|/)(\d\d)(?:_\d+)?(?:/|\.csv$|$)")
    opened = []

    def video_in(path):
        m = [x for x in pat.findall(str(path))]
        return m[-1] if m else None

    def guard(path):
        s = str(path)
        v = video_in(s)
        if v in test or re.search(r"/(test|extra)\.json$", s):
            raise RuntimeError(f"test・extra のファイルを開こうとした: {s}")
        opened.append(s)

    real_glob = _glob.glob

    class G:
        @staticmethod
        def glob(p):
            out = sorted(real_glob(p))
            return [x for x in out if video_in(x) not in test]

    real_open = open

    def guarded_open(path, *args, **kw):
        guard(path)
        return real_open(path, *args, **kw)

    src = STATS.read_text()
    lines = src.splitlines(keepends=True)
    end = next(i for i, ln in enumerate(lines) if ln.startswith(STATS_END))
    body = "".join(lines[:end + 1])
    patches = [('SPLITS = ["train", "val", "test"]', 'SPLITS = ["train", "val"]'), ('FILES = SPLITS + ["extra"]', 'FILES = SPLITS'),
               ('X = {k: H_[k]["extra"] for k in TYPES}', 'X = {}  # extra は開かない（この節までで X は使わない）')]
    for old, new in patches:
        assert body.count(old) == 1, old
        body = body.replace(old, new)
    ns = {"__name__": "hts_stats_trainval", "__file__": str(STATS), "open": guarded_open}
    sys_argv = sys.argv
    sys.argv = [str(STATS), "/dev/null"]
    try:
        import builtins
        saved_glob = _glob.glob
        _glob.glob = G.glob                        # 道具は `import glob` して glob.glob を呼ぶ
        try:
            exec(compile(body, str(STATS), "exec"), ns)    # nosemgrep: 本 repo の道具の本文（版管理下）を範囲を絞って実行する
        finally:
            _glob.glob = saved_glob
        del builtins
    finally:
        sys.argv = sys_argv
    held = ns["held"]
    frames = ns["frames"]
    split_of = {f["fid"]: f["split"] for f in frames}
    recs = []
    for x, rs in held.items():
        for r in rs:
            recs.append({"part": split_of[x], "stem": x, "ann_id": r["ann"]["id"], "side": r["side"], "cls": r.get("cls"), "src": r["src"]})
    vids = sorted({C.video_of(r["stem"]) for r in recs})
    assert not set(vids) & test, vids
    out = {"task_id": TASK, "tool": str(STATS.relative_to(PROJ)), "tool_sha256": C.sha256(STATS), "executed_lines": end + 1,
           "patches": patches, "glob_filter": "パスの動画番号（2 桁）が test（04・05・07）のものを glob の結果から除く",
           "open_guard": "test・extra の動画のファイルと test.json・extra.json を開こうとしたら止める",
           "files_opened": sorted(set(opened)), "videos": vids, "n_held": len(recs),
           "src_count": dict(collections.Counter(r["src"] for r in recs)), "records": recs}
    C.write_json(a.out, out)
    print("statsref", len(recs), out["src_count"], "videos", vids, flush=True)


# ---------------------------------------------------------------- build（本道具の実装）
def box_iou(a, b):
    """xywh どうしの IoU（統計の道具の box_iou と同じ式）。"""
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    u = a[2] * a[3] + b[2] * b[3] - inter
    return inter / u if u > 0 else 0.0


def load_coco(path):
    d = json.loads(Path(path).read_text())
    stem = {im["id"]: Path(im["file_name"]).stem for im in d["images"]}
    by = collections.defaultdict(list)
    for x in d["annotations"]:
        by[stem[x["image_id"]]].append(x)
    return d, by


def type_masks(part, t15):
    """part の hand_tool_seg の術具の mask（3・4・5）ごとに種類と段を決める（§3.1 の 4 段）。"""
    tv, test = fold_videos()
    hts, ht_by = load_coco(HTS / "hand_tool_seg" / f"{part}.json")
    ts, ts_by = load_coco(HTS / "tool_seg" / f"{part}.json")
    tsn = {c["id"]: c["name"] for c in ts["categories"]}
    jm = json.loads((JM / f"{part}.json").read_text())
    det = {f["frame"]: f for c in jm["clips"] for f in c["frames"]}
    t15 = det15()
    tool_names = json.loads((JM / "tool_categories.json").read_text())
    T = [tool_names[str(i)] for i in range(15)]
    master = collections.defaultdict(list)
    for v in tv[part]:
        d = json.loads((MASTER / v / "annotations.json").read_text())
        cats = {c["id"]: c["name"] for c in d["categories"]}
        m = {im["id"]: Path(im["file_name"]).stem for im in d["images"]}
        for x in d["annotations"]:
            if "Hand" not in cats[x["category_id"]]:
                master[m[x["image_id"]]].append((cats[x["category_id"]], x["bbox"]))
    recs = []
    for stem, anns in ht_by.items():
        assert C.video_of(stem) in tv[part]
        by_counts = {x["segmentation"]["counts"]: x for x in ts_by.get(stem, [])}
        for x in anns:
            c = x["category_id"]
            if c <= 2:
                continue
            t = by_counts.get(x["segmentation"]["counts"])
            if t is not None:
                cls, src = tsn[t["category_id"]], "tool_seg"
            else:
                cls, src = None, "none"
                f = det.get(stem)
                ious = [box_iou(x["bbox"], b) for b in (f["boxes"] if f else [])]
                if ious and max(ious) >= 0.5:
                    cls, src = T[f["tool_labels"][int(np.argmax(ious))]], "bbox"     # 統計の道具の f["labels"]（= tool_labels）
                else:
                    cand = [(box_iou(x["bbox"], b), n) for n, b in master.get(stem, [])]
                    if cand and max(cand)[0] >= 0.5:
                        cls, src = max(cand)[1], "master"
            g = group_of(cls, t15)
            recs.append({"part": part, "stem": stem, "ann_id": x["id"], "category_id": c, "side": SIDE[c], "cls": cls, "src": src,
                         "group": g, "keep": g in t15})
    return recs, hts


def cmd_build(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fold = C.fold_a()
    seqs = {v: fr for v, fr, _ in C.phase_sequences(fold["train"] + fold["val"])}
    t15 = det15()
    summary = {"task_id": TASK, "t15": t15, "builder_sha256": C.sha256(Path(__file__)), "parts": {}}
    all_recs = []
    for part in ("train", "val"):
        recs, hts = type_masks(part, t15)
        all_recs += recs
        keep_ids = {r["ann_id"] for r in recs if r["keep"]}
        stems = {Path(im["file_name"]).stem: im for im in hts["images"]}
        phase = [f for v in fold[part] for f in seqs[v]]
        C.assert_no_test(phase, f"G3f_{part}")
        extra = sorted(set(stems) - set(phase))
        if extra:
            raise RuntimeError(f"工程の経路に無い注釈のフレーム {len(extra)} 件")
        keep_frames = [s for s in phase if s in stems]                    # ghg_tower build と同じ（注釈の在るフレームだけ）
        lm = set((LOSS_MASK_DIR / f"{part}.txt").read_text().split())
        if set(keep_frames) & lm:
            raise RuntimeError("欠落の印のフレームが学ぶフレームにある")
        by = collections.defaultdict(list)
        id2stem = {im["id"]: Path(im["file_name"]).stem for im in hts["images"]}
        for x in hts["annotations"]:
            by[id2stem[x["image_id"]]].append(x)
        images, annotations = [], []
        inv = {3: 1, 4: 2, 5: 3}
        for i, stem in enumerate(keep_frames, start=1):
            sim = stems[stem]
            v = C.video_of(stem)
            images.append({"id": i, "file_name": f"data/raw/ego/{part}/{v}/{stem}.jpg", "stem": stem, "video": v,
                           "height": sim["height"], "width": sim["width"]})
            for x in by.get(stem, []):
                if x["category_id"] not in inv or x["id"] not in keep_ids:
                    continue
                annotations.append({"id": len(annotations) + 1, "image_id": i, "category_id": inv[x["category_id"]],
                                    "segmentation": x["segmentation"], "bbox": x["bbox"], "area": x.get("area"), "iscrowd": 0,
                                    "source": "hand_tool_seg", "source_category_id": x["category_id"], "source_ann_id": x["id"]})
        cats = [{"id": 1, "name": "Left Hand Tool"}, {"id": 2, "name": "Right Hand Tool"}, {"id": 3, "name": "Two Hands Tool"}]
        hcats = {c["id"]: c["name"] for c in hts["categories"]}
        assert [hcats[k] for k in (3, 4, 5)] == [c["name"] for c in cats], hcats
        coco = {"info": {"description": f"G3f（{TASK}、§3.1 の絞り込み）"}, "images": images, "annotations": annotations, "categories": cats}
        p = out / f"G3f_{part}.json"
        p.write_text(json.dumps(coco))
        pr = [r for r in recs if r["stem"] in set(keep_frames)]
        with_any = {x["image_id"] for x in annotations}
        removed_frames = {r["stem"] for r in pr if not r["keep"]}
        orig_with_any = {r["stem"] for r in pr}
        summary["parts"][part] = {
            "path": str(p), "sha256": C.sha256(p), "phase_frames": len(phase), "frames": len(keep_frames),
            "videos": sorted({im["video"] for im in images}),
            "tool_masks_total": len(pr), "kept": sum(r["keep"] for r in pr), "removed": sum(not r["keep"] for r in pr),
            "by_stage": dict(collections.Counter(r["src"] for r in pr)),
            "by_group": dict(sorted(collections.Counter(r["group"] for r in pr).items())),
            "kept_by_class_side": dict(sorted(collections.Counter(f"{r['cls']}|{r['side']}" for r in pr if r["keep"]).items())),
            "kept_per_side": dict(collections.Counter(r["side"] for r in pr if r["keep"])),
            "frames_with_removed_mask": len(removed_frames),
            "frames_with_any_tool_before": len(orig_with_any), "frames_with_any_tool_after": len(with_any),
            "frames_without_tool_after": len(keep_frames) - len(with_any),
            "frames_emptied_by_filter": len(orig_with_any) - len({im["stem"] for im in images if im["id"] in with_any}),
            "n_annotations": len(annotations)}
        print(part, json.dumps({k: v for k, v in summary["parts"][part].items() if k not in ("kept_by_class_side",)}, ensure_ascii=False),
              flush=True)
    C.write_json(out / "G3f_summary.json", summary)
    C.write_json(out / "G3f_records.json", {"task_id": TASK, "records": all_recs})


# ---------------------------------------------------------------- crosscheck
def compare(mine, ref):
    key = lambda r: (r["part"], r["stem"], r["ann_id"])  # noqa: E731
    rm = {key(r): r for r in mine}
    rr = {key(r): r for r in ref}
    only_mine = sorted(set(rm) - set(rr))
    only_ref = sorted(set(rr) - set(rm))
    mism = [k for k in set(rm) & set(rr) if (rm[k]["cls"], rm[k]["src"]) != (rr[k]["cls"], rr[k]["src"])]
    return {"n_mine": len(rm), "n_ref": len(rr), "only_mine": len(only_mine), "only_ref": len(only_ref), "mismatch": len(mism),
            "mismatch_examples": [{"key": list(k), "mine": [rm[k]["cls"], rm[k]["src"]], "ref": [rr[k]["cls"], rr[k]["src"]]}
                                  for k in sorted(mism)[:10]]}


def cmd_crosscheck(a):
    mine = json.loads(Path(a.records).read_text())["records"]
    ref = json.loads(Path(a.statsref).read_text())["records"]
    t15 = det15()
    for r in ref:
        r["group"] = group_of(r["cls"], t15)
        r["keep"] = r["group"] in t15
    res = {"task_id": TASK, "main": compare(mine, ref)}
    # 対照: Suture, Suture Needle と判定された mask を 1 個「残す」（種類を 15 クラスの一つ）に書き換えた写し
    sut = sorted((r for r in mine if r["cls"] == "Suture, Suture Needle"), key=lambda r: (r["part"], r["stem"], r["ann_id"]))
    spiked = [dict(r) for r in mine]
    tgt = (sut[0]["part"], sut[0]["stem"], sut[0]["ann_id"])
    for r in spiked:
        if (r["part"], r["stem"], r["ann_id"]) == tgt:
            r["cls"], r["keep"] = t15[0], True
    res["control_one_suture_kept"] = {"changed": list(tgt), **{k: v for k, v in compare(spiked, ref).items() if k != "mismatch_examples"}}
    res["kept_from_tool_seg_identical"] = sum(1 for r in mine if r["keep"] and r["src"] == "tool_seg")
    by = collections.defaultdict(collections.Counter)
    for name, rs in (("mine", mine), ("statsref", ref)):
        for r in rs:
            by[name][(r["part"], "stage", r["src"])] += 1
            by[name][(r["part"], "group", r["group"])] += 1
    keys = sorted(set(by["mine"]) | set(by["statsref"]))
    res["counts"] = [{"part": k[0], "kind": k[1], "name": k[2], "mine": by["mine"][k], "statsref": by["statsref"][k]} for k in keys]
    res["counts_all_equal"] = all(r["mine"] == r["statsref"] for r in res["counts"])
    C.write_json(a.out, res)
    print(json.dumps({k: v for k, v in res.items() if k != "counts"}, ensure_ascii=False), flush=True)


# ---------------------------------------------------------------- 境界（§3.2）
def disk(r):
    import cv2
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def boundary_of(hand, tool, r, pad):
    """hand・tool（同じ大きさの bool）。dilation（半径 r の円盤）を当てた両者の共通の画素。計算は両者の外接矩形を pad だけ広げた範囲で行う。"""
    import cv2
    ys, xs = np.nonzero(hand | tool)
    if not len(ys):
        return np.zeros_like(tool)
    H, W = tool.shape
    y0, y1 = max(0, ys.min() - pad), min(H, ys.max() + pad + 1)
    x0, x1 = max(0, xs.min() - pad), min(W, xs.max() + pad + 1)
    h = hand[y0:y1, x0:x1].astype(np.uint8)
    t = tool[y0:y1, x0:x1].astype(np.uint8)
    if r > 0:
        k = disk(r)
        h = cv2.dilate(h, k)
        t = cv2.dilate(t, k)
    out = np.zeros_like(tool)
    out[y0:y1, x0:x1] = (h & t).astype(bool)
    return out


def hand_masks(anns, H, W):
    from grasppilot.grasp_signals import decode
    left = np.zeros((H, W), bool)
    right = np.zeros((H, W), bool)
    n = {1: 0, 2: 0}
    for x in anns:
        if x["category_id"] == 1:
            left |= decode(x["segmentation"], H, W).astype(bool)
            n[1] += 1
        elif x["category_id"] == 2:
            right |= decode(x["segmentation"], H, W).astype(bool)
            n[2] += 1
    return left, right, n


def hand_for(side_cat, left, right, swap=False):
    if swap:
        left, right = right, left
    return {1: left, 2: right, 3: left | right}[side_cat]


def iter_tools(part, g3f_path, lo=0, hi=None):
    """G3f の残した術具の mask（クラス 1 左・2 右・3 両手）と、同じフレームの hand_tool_seg の自分の手（1 左・2 右）。画像の番号 [lo, hi)。"""
    from grasppilot.grasp_signals import decode
    g3f = json.loads(Path(g3f_path).read_text())
    _, ht_by = load_coco(HTS / "hand_tool_seg" / f"{part}.json")
    by = collections.defaultdict(list)
    for x in g3f["annotations"]:
        by[x["image_id"]].append(x)
    for im in g3f["images"][lo:hi]:
        tools = by.get(im["id"], [])
        if not tools:
            continue
        H, W = im["height"], im["width"]
        left, right, n = hand_masks(ht_by.get(im["stem"], []), H, W)
        for x in tools:
            yield im, x, decode(x["segmentation"], H, W).astype(bool), left, right, n


def _radius_frame(args):
    part, g3f_path, cands, swap_r, lo, hi = args
    rows = []
    for im, x, tool, left, right, n in iter_tools(part, g3f_path, lo, hi):
        hand = hand_for(x["category_id"], left, right)
        row = {"stem": im["stem"], "ann": x["id"], "cat": x["category_id"], "hand_present": bool(hand.any()),
               "multi_left": n[1] > 1, "multi_right": n[2] > 1}
        if hand.any():
            row["nonempty"] = [bool(boundary_of(hand, tool, r, r + 1).any()) for r in cands]
            if swap_r is not None and x["category_id"] in (1, 2):
                sw = hand_for(x["category_id"], left, right, swap=True)
                b0 = boundary_of(hand, tool, swap_r, swap_r + 1)
                b1 = boundary_of(sw, tool, swap_r, swap_r + 1)
                row["swap_pixels_differ"] = int((b0 != b1).sum())
        rows.append(row)
    return rows


def cmd_radius(a):
    from multiprocessing import Pool
    cands = [int(x) for x in a.cands.split(",")]
    g3f = Path(a.ann_dir) / "G3f_train.json"
    n = len(json.loads(g3f.read_text())["images"])
    chunks = [("train", str(g3f), cands, a.swap_r, i, min(n, i + a.chunk)) for i in range(0, n, a.chunk)]
    with Pool(a.procs) as pool:
        rows = [r for part in pool.map(_radius_frame, chunks) for r in part]
    present = [r for r in rows if r["hand_present"]]
    frac = {str(r): float(np.mean([row["nonempty"][i] for row in present])) for i, r in enumerate(cands)}
    chosen = next((r for r in cands if frac[str(r)] >= a.target), None)
    res = {"task_id": TASK, "part": "train", "candidates": cands, "target": a.target, "tools": len(rows),
           "tools_hand_present": len(present), "tools_hand_absent": len(rows) - len(present),
           "tools_hand_absent_by_cat": dict(collections.Counter(str(r["cat"]) for r in rows if not r["hand_present"])),
           "tools_with_multiple_same_side_hand": sum(1 for r in rows if (r["cat"] in (1, 3) and r["multi_left"]) or (r["cat"] in (2, 3) and r["multi_right"])),
           "fraction_nonempty": frac, "chosen_r": chosen,
           "dilation": "cv2.dilate、円盤（cv2.MORPH_ELLIPSE、(2r+1)×(2r+1)）、元の解像度の画素。r=0 は広げない（素の共通部分）",
           "hand_rule": "左手の術具は hand_tool_seg の自分の左手（クラス 1）の mask、右手は自分の右手（2）、両手は両方の和。同じ側に複数の mask があれば和"}
    if a.swap_r is not None:
        sw = [r["swap_pixels_differ"] for r in rows if "swap_pixels_differ" in r]
        res["control_swap_hands"] = {"r": a.swap_r, "lr_tools": len(sw), "tools_with_changed_boundary": int(sum(1 for v in sw if v > 0)),
                                     "changed_pixels_total": int(sum(sw))}
    C.write_json(a.out, res)
    print(json.dumps(res, ensure_ascii=False), flush=True)


def _boundary_part(args):
    part, g3f_path, r, lo, hi = args
    from pycocotools import mask as M
    out = []
    for im, x, tool, left, right, n in iter_tools(part, g3f_path, lo, hi):
        hand = hand_for(x["category_id"], left, right)
        b = boundary_of(hand, tool, r, r + 1) if hand.any() else np.zeros_like(tool)
        if not b.any():
            out.append((im["id"], x["id"], None, bool(hand.any())))
            continue
        rle = M.encode(np.asfortranarray(b.astype(np.uint8)))
        bb = [float(v) for v in M.toBbox(rle)]
        rle["counts"] = rle["counts"].decode()
        out.append((im["id"], x["id"], {"segmentation": rle, "bbox": bb, "area": int(M.area(rle))}, bool(hand.any())))
    return out


def cmd_boundary(a):
    from multiprocessing import Pool
    ann = Path(a.ann_dir)
    summary = {"task_id": TASK, "r": a.r, "builder_sha256": C.sha256(Path(__file__)), "parts": {}}
    for part in ("train", "val"):
        g3f_path = ann / f"G3f_{part}.json"
        g3f = json.loads(g3f_path.read_text())
        n = len(g3f["annotations"])
        ni = len(g3f["images"])
        chunks = [(part, str(g3f_path), a.r, i, min(ni, i + a.chunk)) for i in range(0, ni, a.chunk)]
        with Pool(a.procs) as pool:
            res = [r for c in pool.map(_boundary_part, chunks) for r in c]
        assert len(res) == n
        anns = [dict(x) for x in g3f["annotations"]]
        nid = max((x["id"] for x in anns), default=0)
        made, empty, absent = 0, 0, 0
        for img_id, tool_id, b, hp in res:
            if b is None:
                empty += 1
                absent += (not hp)
                continue
            nid += 1
            made += 1
            anns.append({"id": nid, "image_id": img_id, "category_id": 4, **b, "iscrowd": 0, "source": "boundary",
                         "tool_ann_id": tool_id, "r": a.r})
        coco = {**g3f, "info": {"description": f"G3fb（{TASK}、§3.1 の 3 クラスと §3.2 の境界、r={a.r}）"}, "annotations": anns,
                "categories": g3f["categories"] + [{"id": 4, "name": "Boundary"}]}
        p = ann / f"G3fb_{part}.json"
        p.write_text(json.dumps(coco))
        tools_same = [x for x in anns if x["category_id"] <= 3] == g3f["annotations"]
        summary["parts"][part] = {"path": str(p), "sha256": C.sha256(p), "tool_masks": n, "boundary_instances": made,
                                  "tools_without_boundary": empty, "of_which_hand_absent": absent,
                                  "empty_fraction": empty / max(n, 1), "tool_annotations_identical_to_G3f": tools_same}
        print(part, summary["parts"][part], flush=True)
    C.write_json(ann / "G3fb_summary.json", summary)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("statsref")
    p.add_argument("--out", required=True)
    p = sub.add_parser("build")
    p.add_argument("--out", required=True)
    p = sub.add_parser("crosscheck")
    p.add_argument("--records", required=True)
    p.add_argument("--statsref", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("radius")
    p.add_argument("--ann-dir", required=True)
    p.add_argument("--cands", default="0,1,2,3,4,6,8,10,12,16,20,24,32,40,48,64")
    p.add_argument("--target", type=float, default=0.95)
    p.add_argument("--swap-r", type=int, default=None)
    p.add_argument("--procs", type=int, default=24)
    p.add_argument("--chunk", type=int, default=300)
    p.add_argument("--out", required=True)
    p = sub.add_parser("boundary")
    p.add_argument("--ann-dir", required=True)
    p.add_argument("--r", type=int, required=True)
    p.add_argument("--procs", type=int, default=24)
    p.add_argument("--chunk", type=int, default=300)
    a = ap.parse_args()
    {"statsref": cmd_statsref, "build": cmd_build, "crosscheck": cmd_crosscheck, "radius": cmd_radius, "boundary": cmd_boundary}[a.cmd](a)


if __name__ == "__main__":
    main()
