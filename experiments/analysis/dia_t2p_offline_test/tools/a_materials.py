"""Task A: 材料と道具の実在（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC §4 Task A・完了判定 a）。GPU を使わない。

材料ごとに名前・在りか・バイト数・sha256・行数・動画の集合を測り、マニフェスト（術具注釈のあるフレーム）の集合と
両方向の集合差を取る。空振りでないことの確認として、実在の動画番号で一件以上、存在しない動画番号 99 で零件を示す。
test の材料は正解を読まない経路（allow_test="material"）で数える。

    .venv/bin/python experiments/analysis/dia_t2p_offline_test/tools/a_materials.py
"""
from __future__ import annotations

import json
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import dt_common as D
import numpy as np
from dt_common import C

DET_SIGS = ("D0", "D0-RT", "D0-INST-UQ")


def manifest_frames():
    f = D.fold()
    out = {}
    for part in ("train", "val", "test"):
        seqs = D.sequences(f[part], allow_test="material", frames_only=True)
        out[part] = [fr for _, frames, _ in seqs for fr in frames]
    return out


def labels_by_part():
    """九工程の正解の件数（train・val は正解、test は件数だけ。採点ではない: SPEC 0.3 の 5 を測る）。"""
    res = {}
    for part in ("train", "val", "test"):
        clips = json.loads((C.MANIFEST_DIR / f"{part}.json").read_text())["clips"]
        c = Counter()
        dis = Counter()
        for cl in clips:
            for fr in cl["frames"]:
                c[fr["phase"]] += 1
                if fr["phase"] == D.DROP:
                    dis[cl["video"]] += 1
        res[part] = {"phase_counts": dict(sorted(c.items())), "phases_present": sorted(c),
                     "n_phases_present": len(c), "disinfection_by_video": dict(sorted(dis.items()))}
    return res


def frame_check(name, path, frames_expected, part, ids):
    exp = set(frames_expected)
    got = list(ids)
    vids = sorted({C.video_of(x) for x in got})
    real = vids[0] if vids else None
    rec = {"name": name, "part": part, "path": str(path), "resolved": str(Path(path).resolve()),
           "bytes": Path(path).stat().st_size, "sha256": D.sha256(path), "n_rows": len(got),
           "n_unique": len(set(got)), "n_expected": len(exp), "missing_from_material": len(exp - set(got)),
           "extra_in_material": len(set(got) - exp), "videos": vids,
           "control_real_video": {"video": real, "count": sum(1 for x in got if C.video_of(x) == real)},
           "control_no_video": {"video": "99", "count": sum(1 for x in got if C.video_of(x) == "99")}}
    rec["ok"] = (rec["missing_from_material"] == 0 and rec["extra_in_material"] == 0 and rec["n_unique"] == rec["n_rows"])
    return rec


def npz_ids(path, key="frame_ids"):
    with np.load(path) as d:
        ids = [str(x) for x in d[key]]
        shapes = {k: list(d[k].shape) for k in d.files}
    return ids, shapes


def main():
    fold = D.fold()
    frames = manifest_frames()
    mats = []
    # 確定の工程塔の backbone の特徴（train・val・test）
    ids, shapes = npz_ids(D.PT_CACHE)
    for part in ("train", "val", "test"):
        vs = set(fold[part])
        sub = [x for x in ids if C.video_of(x) in vs]
        r = frame_check("ptower features (all_gap, 確定の backbone)", D.PT_CACHE, frames[part], part, sub)
        r["shapes"] = shapes
        mats.append(r)
    # 半分の backbone の特徴（andrew から写した。train と val）
    for h, path in D.HALF_CACHE.items():
        ids, shapes = npz_ids(path)
        meta = json.loads((path.parent / "all_gap.json").read_text())
        for part in ("train", "val"):
            vs = set(fold[part])
            sub = [x for x in ids if C.video_of(x) in vs]
            r = frame_check(f"half backbone features {h}", path, frames[part], part, sub)
            r.update(shapes=shapes, copied_from="andrew:" + str(D.S / f"T-2026-10-18-stage2-pilot-folda/cf_ptower/{h}/all_gap.npz"),
                     record_cache_sha256=meta["cache_sha256"], sha_equal_record=r["sha256"] == meta["cache_sha256"],
                     test_videos_in_material=sorted({C.video_of(x) for x in ids} & C.TEST_VIDEOS))
            mats.append(r)
    # 検出の信号（確定の検出塔の train・val、交差適合の train、入れ替えの train・val）
    for sig in DET_SIGS:
        for part in ("train", "val"):
            p = D.F18 / f"final/{sig}_{part}.npz"
            ids, shapes = npz_ids(p)
            mats.append({**frame_check(f"{sig} final", p, frames[part], part, ids), "shapes": shapes})
        p = D.F18 / f"cf/{sig}_train.npz"
        ids, shapes = npz_ids(p)
        mats.append({**frame_check(f"{sig} cf", p, frames["train"], "train", ids), "shapes": shapes})
        for part in ("train", "val"):
            p = D.SHUF / f"{sig}_{part}.npz"
            ids, shapes = npz_ids(p)
            mats.append({**frame_check(f"{sig} shuffle(noCF)", p, frames[part], part, ids), "shapes": shapes})
    for part in ("train", "val"):
        p = D.SHUF / f"mapping_{part}.json"
        mp = json.loads(p.read_text())
        keys = list(mp["mapping"].keys()) if isinstance(mp, dict) and "mapping" in mp else list(mp)
        mats.append(frame_check("shuffle mapping (keys)", p, frames[part], part, keys))
    # 画像（Task G と test の検出の信号の材料）と折りの注釈
    ann = {}
    for part in ("train", "val", "test"):
        p = C.DET_ANN_A / f"instances_{part}.json"
        blob = json.loads(p.read_text())
        names = [Path(im["file_name"]).stem for im in blob["images"]]
        r = frame_check(f"tool annotations instances_{part}", p, frames[part], part, names)
        missing_img = sum(1 for im in blob["images"] if not (C.ROOT / "data/raw/ego" / im["file_name"]).exists())
        r.update(n_annotations=len(blob["annotations"]), images_missing_on_disk=missing_img,
                 categories=[c["name"] for c in sorted(blob["categories"], key=lambda c: c["id"])])
        mats.append(r)
        ann[part] = r["categories"]
    # checkpoint
    ck = {}
    ck["det_tower"] = {"path": str(C.DET_CKPT), "bytes": C.DET_CKPT.stat().st_size, "sha256": D.sha256(C.DET_CKPT),
                       "expected": C.DET_SHA256}
    ck["det_tower"]["ok"] = ck["det_tower"]["sha256"] == C.DET_SHA256
    half_bb = {"H1": C.ROOT / "experiments/phase1/stage2pilot_cf_ptower_002_ft_coco_lr0.0001_foldAH1_seed42/checkpoints/best.pth",
               "H2": C.ROOT / "experiments/phase1/stage2pilot_cf_ptower_001_ft_coco_lr0.0001_foldAH2_seed42/checkpoints/best.pth"}
    for h, p in half_bb.items():
        meta = json.loads((D.HALF_CACHE[h].parent / "all_gap.json").read_text())
        ck[f"half_backbone_{h}"] = {"path": str(p), "bytes": p.stat().st_size, "sha256": D.sha256(p),
                                   "record_checkpoint_sha256": meta["checkpoint_sha256"]}
        ck[f"half_backbone_{h}"]["ok"] = ck[f"half_backbone_{h}"]["sha256"] == meta["checkpoint_sha256"]
    bb = C.ROOT / "experiments/phase1/stage1_ptower_20_005_ft_coco_lr0.0001_foldA_seed42"
    ck["final_backbone"] = {"path": str(bb / "checkpoints/best.pth"), "bytes": (bb / "checkpoints/best.pth").stat().st_size,
                            "sha256": D.sha256(bb / "checkpoints/best.pth")}
    # backbone の教師（SPEC 0.3 の 2）
    import yaml
    cfg = yaml.safe_load((bb / "config.yaml").read_text())
    pca = json.loads((bb / "per_class_ap.json").read_text())
    teacher = {"run": bb.name, "manifest_dir": cfg.get("manifest_dir"), "data_setting": cfg.get("data_setting"),
               "train_frames": cfg.get("fold_info", {}).get("train_frames") if isinstance(cfg.get("fold_info"), dict) else None,
               "classes": list(pca), "n_classes": len(pca), "includes_disinfection": D.DROP in pca,
               "config_train_frames_line": [ln.strip() for ln in (bb / "config.yaml").read_text().splitlines()
                                            if "train_frames" in ln or "val_frames" in ln]}
    # 交差適合の記録（検出塔の側: 半分の塔が出した動画）
    cf_det = {}
    for h in ("H1", "H2"):
        r = json.loads((C.ROOT / f"experiments/analysis/stage2_pilot_folda/crossfit/record_det_from_{h}.json").read_text())
        cf_det[h] = {"ckpt": r["ckpt"], "ckpt_sha256": r["ckpt_sha256"], "videos_predicted": r["videos"], "frames": r["frames"]}
    # 環境
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=index,name,memory.total", "--format=csv,noheader"],
                         capture_output=True, text=True).stdout.strip().splitlines()
    du = shutil.disk_usage(D.S)
    pr331 = subprocess.run(["git", "-C", str(C.ROOT), "merge-base", "--is-ancestor", "dfb491ec", "origin/phase0"]).returncode
    res = {"task_id": D.TASK_ID, "host": subprocess.check_output(["hostname"], text=True).strip(),
           "git_head": D.git_head(), "fold": fold,
           "fold_frames": {p: len(frames[p]) for p in frames},
           "fold_frames_expected_spec": {"train": 9657, "val": 1515, "test": 4265},
           "labels": labels_by_part(), "phase8": D.phase8(), "materials": mats, "checkpoints": ck,
           "backbone_teacher": teacher, "crossfit_det_record": cf_det, "halves": D.halves(),
           "gpu": gpu, "store_parent": str(D.S), "store": str(D.O),
           "disk_free_bytes": du.free, "disk_total_bytes": du.total,
           "pr331_branch_tip_dfb491ec_in_phase0": pr331 == 0,
           "to_create": ["test の検出の信号 D0・D0-RT・D0-INST-UQ（確定の検出塔、GPU）と val の作り直しでの一致の確認",
                         "test の入れ替えの対応と信号（shuffle_signals の規則と seed 42）",
                         "工程塔の信号（Task D・E）"]}
    res["all_ok"] = all(m["ok"] for m in mats) and all(v.get("ok", True) for v in ck.values())
    res["control_all_real_ge1"] = all(m["control_real_video"]["count"] >= 1 for m in mats)
    res["control_all_novideo_zero"] = all(m["control_no_video"]["count"] == 0 for m in mats)
    res["fold_frames_match_spec"] = res["fold_frames"] == res["fold_frames_expected_spec"]
    D.write_json(D.ANALYSIS / "a_materials.json", res)
    print(json.dumps({k: res[k] for k in ("host", "fold_frames", "fold_frames_match_spec", "all_ok", "control_all_real_ge1",
                                          "control_all_novideo_zero", "pr331_branch_tip_dfb491ec_in_phase0", "disk_free_bytes")},
                     ensure_ascii=False))
    for m in mats:
        if not m["ok"]:
            print("NG", m["name"], m["part"], m["missing_from_material"], m["extra_in_material"])
    for k, v in ck.items():
        print(k, v.get("ok"), v["sha256"][:16])
    print(json.dumps(teacher, ensure_ascii=False))
    print(json.dumps(res["labels"], ensure_ascii=False))


if __name__ == "__main__":
    main()
