"""Task A-1: 材料の在りかと件数、Fold A の train と val のフレームの集合との集合差（非公式 T-2026-12-07-reclass1-offline-ptower-folda）。

本体の .venv で動かす。読むだけで、材料を書き換えない。test の動画（04・05・07）のフレームは数えない（混ざれば記録する）。

Fold A の train と val のフレームの集合 = 工程のマニフェスト（data/processed/phase_manifest の train.json・val.json）のうち
Fold A の train と val の動画のフレーム（stage2pilot.common.phase_sequences と同じ並び）。

    .venv/bin/python experiments/analysis/reclass1_offline_ptower_folda/tools/a_materials.py --out <json>

完了判定 a の対照: 同じ数え方で、実在する動画の件数が 1 以上、存在しない動画番号 99 で 0 になること。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
from stage2pilot import common as C  # noqa: E402

S = Path("/home/ubuntu/slocal2/stage2pilot_store")
F18 = S / "T-2026-10-18-stage2-pilot-folda/signals"
SHUF = S / "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle"
GHG = S / "grasp_hand_graph"
T2P = S / "grasp_hand_graph_t2p"
NO_VIDEO = "99"


def fold_frames():
    split = C.fold_a()
    out = {}
    for part in ("train", "val"):
        frames = [f for _, fr, _ in C.phase_sequences(split[part]) for f in fr]
        out[part] = frames
    return split, out


def per_video(frames):
    counts = {}
    for f in frames:
        counts[C.video_of(f)] = counts.get(C.video_of(f), 0) + 1
    return counts


def compare(name, part, frames, expected, path, extra=None):
    got, exp = set(frames), set(expected)
    pv = per_video(frames)
    real = sorted(pv)[0] if pv else None
    rec = {"name": name, "part": part, "path": str(path), "sha256": C.sha256(path) if Path(path).is_file() else None,
           "n_rows": len(frames), "n_unique": len(got), "n_expected": len(exp),
           "missing_from_material": len(exp - got), "extra_in_material": len(got - exp),
           "test_videos_in_material": sorted({C.video_of(f) for f in got} & C.TEST_VIDEOS),
           "videos": sorted(pv),
           "control_real_video": {"video": real, "count": pv.get(real, 0)},
           "control_no_video": {"video": NO_VIDEO, "count": pv.get(NO_VIDEO, 0)},
           "ok": len(exp - got) == 0 and len(got - exp) == 0 and len(frames) == len(got)}
    if extra:
        rec.update(extra)
    return rec


def npz_frames(path, key="frame_ids"):
    with np.load(path) as d:
        return [str(f) for f in d[key]], {k: list(d[k].shape) for k in d.files}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    split, fr = fold_frames()
    recs = []

    # 検出塔（D3 の型のトークン、確定と交差適合）
    for name, path, part in (("D0-INST-UQ final", F18 / "final/D0-INST-UQ_val.npz", "val"),
                             ("D0-INST-UQ final", F18 / "final/D0-INST-UQ_train.npz", "train"),
                             ("D0-INST-UQ cf", F18 / "cf/D0-INST-UQ_train.npz", "train"),
                             ("D0-INST-UQ cf H1->H2", F18 / "cf_det_from_H1/D0-INST-UQ_train.npz", "train-half"),
                             ("D0-INST-UQ cf H2->H1", F18 / "cf_det_from_H2/D0-INST-UQ_train.npz", "train-half"),
                             ("D0-INST-UQ shuffle(noCF)", SHUF / "D0-INST-UQ_train.npz", "train"),
                             ("D0-INST-UQ shuffle(noCF)", SHUF / "D0-INST-UQ_val.npz", "val")):
        frames, shapes = npz_frames(path)
        exp = fr["train"] if part.startswith("train") else fr["val"]
        if part == "train-half":
            vids = {C.video_of(f) for f in frames}
            exp = [f for f in fr["train"] if C.video_of(f) in vids]
        recs.append(compare(name, part, frames, exp, path, {"shapes": shapes}))

    # 検出塔の後処理後の出力（上位 300、COCO の検出結果の形）
    for name, path, part in (("pred top300 final", F18 / "final/pred_val_top300.json", "val"),
                             ("pred top300 cf H1->H2", F18 / "cf_det_from_H1/pred_train_top300.json", "train-half"),
                             ("pred top300 cf H2->H1", F18 / "cf_det_from_H2/pred_train_top300.json", "train-half")):
        ann = json.loads((C.DET_ANN_A / f"instances_{'val' if part == 'val' else 'train'}.json").read_text())
        stem = {im["id"]: Path(im["file_name"]).stem for im in ann["images"]}
        dets = json.loads(Path(path).read_text())
        per = {}
        for d in dets:
            per[d["image_id"]] = per.get(d["image_id"], 0) + 1
        frames = sorted(stem[i] for i in per)
        exp = fr["val"] if part == "val" else [f for f in fr["train"] if C.video_of(f) in {C.video_of(x) for x in frames}]
        recs.append(compare(name, part, frames, exp, path, {"dets_per_image": sorted(set(per.values())),
                                                             "n_dets": len(dets)}))

    # 把持塔 G3・手の塔 H4（確定 = val、交差適合 = train の半分ずつ）
    for tower in ("G3", "H4"):
        for v, part in (("all_val", "val"), ("H1_train", "train-half"), ("H2_train", "train-half"), ("all_train", "train")):
            path = GHG / f"signals/raw/{tower}_{v}.npz"
            frames, shapes = npz_frames(path)
            exp = fr["val"] if part == "val" else fr["train"]
            if part == "train-half":
                vids = {C.video_of(f) for f in frames}
                exp = [f for f in fr["train"] if C.video_of(f) in vids]
            rep = json.loads(Path(str(path)[:-4] + "_report.json").read_text())
            recs.append(compare(f"{tower} {v}", part, frames, exp, path,
                                {"shapes": shapes, "ckpt_sha256": rep.get("ckpt_sha256"), "report_videos": rep.get("videos")}))

    # グラフの材料（t2p の契約が組んだもの。CF の腕と空の腕の形の D）
    for arm in ("D-CF", "DGH-U-CF", "DGH-CF", "D", "DGH-S", "DGH-noCF"):
        for part in ("train", "val"):
            path = T2P / f"graph/{arm}_{part}.npz"
            frames, shapes = npz_frames(path)
            recs.append(compare(f"graph {arm}", part, frames, fr[part], path, {"shapes": shapes,
                                                                             "resolved": str(path.resolve())}))

    # 入れ替えの対応表（T→P の契約の seed 42）
    for part in ("train", "val"):
        path = SHUF / f"mapping_{part}.json"
        m = json.loads(path.read_text())["mapping"]
        recs.append(compare("shuffle mapping (keys)", part, list(m), fr[part], path,
                            {"values_equal_keys": set(m.values()) == set(m)}))

    # 工程塔の backbone の特徴（確定の工程塔の写し）
    with np.load(C.PT_CACHE) as d:
        ids = [str(f) for f in d["frame_ids"]]
        fshape = list(d["features"].shape)
    audit = json.loads(C.PT_CACHE.with_suffix(".json").read_text()) if C.PT_CACHE.with_suffix(".json").is_file() else {}
    keep = [f for f in ids if C.video_of(f) not in C.TEST_VIDEOS]
    for part in ("train", "val"):
        sel = [f for f in keep if C.video_of(f) in split[part]]
        recs.append(compare("ptower features (all_gap)", part, sel, fr[part], C.PT_CACHE,
                            {"cache_shape": fshape, "cache_sha256_recorded": audit.get("cache_sha256"),
                             "test_frames_in_cache_not_read": len(ids) - len(keep)}))
    # 工程塔の時間ヘッド（TC の現行の重み）
    head = {"path": str(C.PT_HEAD_CKPT), "sha256": C.sha256(C.PT_HEAD_CKPT), "arch": C.PT_ARCH, "record": C.PT_RECORD}

    # フレームの画像（検出の注釈の画像。元の解像度）
    for part in ("train", "val"):
        ann = json.loads((C.DET_ANN_A / f"instances_{part}.json").read_text())
        stems = [Path(im["file_name"]).stem for im in ann["images"]
                 if (C.ROOT / "data/raw/ego" / im["file_name"]).is_file()]
        sizes = sorted({(im["width"], im["height"]) for im in ann["images"]})
        recs.append(compare("frame images (data/raw/ego)", part, stems, fr[part],
                            C.DET_ANN_A / f"instances_{part}.json",
                            {"n_images_in_ann": len(ann["images"]), "sizes": sizes,
                             "n_gt_boxes": len(ann["annotations"])}))

    out = {"task_id": "T-2026-12-07-reclass1-offline-ptower-folda", "fold": "A",
           "fold_videos": {k: split[k] for k in ("train", "val")},
           "fold_frames": {k: len(v) for k, v in fr.items()}, "materials": recs, "ptower_head": head,
           "all_ok": all(r["ok"] for r in recs),
           "control_all_real_ge1": all(r["control_real_video"]["count"] >= 1 for r in recs),
           "control_all_novideo_zero": all(r["control_no_video"]["count"] == 0 for r in recs)}
    C.write_json(a.out, out)
    for r in recs:
        print(f"{'OK ' if r['ok'] else 'NG '} {r['name']:<32} {r['part']:<10} rows={r['n_rows']:<6} exp={r['n_expected']:<6} "
              f"miss={r['missing_from_material']} extra={r['extra_in_material']} test={r['test_videos_in_material']} "
              f"ctl={r['control_real_video']['count']}/{r['control_no_video']['count']}")
    print("all_ok", out["all_ok"], "controls", out["control_all_real_ge1"], out["control_all_novideo_zero"], out["fold_frames"])


if __name__ == "__main__":
    main()
