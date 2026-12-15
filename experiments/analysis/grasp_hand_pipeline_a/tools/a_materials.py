"""Task A: 材料の在りか・写し・hash・件数と Fold A のフレームの集合との集合差（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio、SPEC §9 Task A、完了判定 a）。

本体の .venv。bengio で動かす。andrew では読む（sha256sum と rsync の送り出し）だけで、書かない。
材料の一覧は 12-07 の契約の tools/a_materials.py から VLM・crop（切り出しの画像と COCO の重み）を除き、本契約の実装が読むもの
（D0・D0-RT、交差適合の検出塔の半分ずつの出力、12-07 の rc1 の入力の組み立ての結果＝照合用）を足したもの。

    copy    bengio の置き場 S に無い材料を andrew の同じ経路から O/inputs/<S からの相対経路> へ写す（rsync -L -t。known_hosts を書き換えない設定）
    check   各材料の bengio の経路・sha256・andrew の元の sha256・件数・Fold A の train と val のフレームの集合との集合差を出す（--out）

対照（完了判定 a）: 同じ数え方で、実在する動画の件数が 1 以上、存在しない動画番号 99 で 0 になること。
1 バイト変えた写し（scratch）では hash の照合が外れること（--tamper-dir）。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

import gp_common as G
import numpy as np
from gp_common import C

SSH = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no", "-o", "ConnectTimeout=15", "andrew"]
NO_VIDEO = "99"
A_REPO = "/home/ubuntu/slocal2/m2"            # andrew の repo の位置（context/env-facts.md の規則）
F18, SHUF, RAW, T2P = G.F18, G.SHUF, G.GHG_RAW, G.T2P
PT_FEAT = "T-2026-10-18-stage2-pilot-folda/efros_ptower/data/processed/stage1_features/p15ctl_coco_lr0.0001_foldA_seed42"
PT_HEAD = ("T-2026-10-18-stage2-pilot-folda/efros_ptower/experiments/phase1/"
           "stage1_ptower_20_009_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_seed42/checkpoints/best.pth")
RC12 = "reclass1_offline_ptower_folda/rc1"

# (S からの相対経路, 種類, part)。種類: npz（frame_ids）、det（COCO の検出結果の json）、map（入れ替えの対応表）、feat（工程塔の特徴）、file（件数なし）
ITEMS = [
    (f"{F18}/final/D0-INST-UQ_val.npz", "npz", "val"),
    (f"{F18}/cf/D0-INST-UQ_train.npz", "npz", "train"),
    (f"{F18}/cf_det_from_H1/D0-INST-UQ_train.npz", "npz", "train-half"),
    (f"{F18}/cf_det_from_H2/D0-INST-UQ_train.npz", "npz", "train-half"),
    (f"{F18}/final/pred_val_top300.json", "det", "val"),
    (f"{F18}/cf_det_from_H1/pred_train_top300.json", "det", "train-half"),
    (f"{F18}/cf_det_from_H2/pred_train_top300.json", "det", "train-half"),
    (f"{F18}/final/record_val.json", "file", None),
    (f"{F18}/cf_det_from_H1/record_train.json", "file", None),
    (f"{F18}/cf_det_from_H2/record_train.json", "file", None),
    (f"{F18}/final/D0_val.npz", "npz", "val"),
    (f"{F18}/cf/D0_train.npz", "npz", "train"),
    (f"{F18}/final/D0-RT_val.npz", "npz", "val"),
    (f"{F18}/cf/D0-RT_train.npz", "npz", "train"),
    *[(f"{RAW}/{t}_{v}.npz", "npz", p) for t in ("G3", "H4") for v, p in (("all_val", "val"), ("H1_train", "train-half"),
                                                                           ("H2_train", "train-half"))],
    *[(f"{RAW}/{t}_{v}_report.json", "file", None) for t in ("G3", "H4") for v in ("all_val", "H1_train", "H2_train")],
    *[(f"{T2P}/{arm}_{p}.npz", "npz", p) for arm in ("D-CF", "DGH-U-CF", "DGH-CF") for p in ("train", "val")],
    (f"{SHUF}/mapping_train.json", "map", "train"),
    (f"{SHUF}/mapping_val.json", "map", "val"),
    (f"{PT_FEAT}/all_gap.npz", "feat", None),
    (f"{PT_FEAT}/all_gap.json", "file", None),
    (PT_HEAD, "file", None),
    (f"{RC12}/data_train.npz", "npz", "train"),
    (f"{RC12}/data_val.npz", "npz", "val"),
]
# repo の側の材料（版管理の外のデータを含む）。andrew の repo の同じ経路と hash を突き合わせる
REPO_ITEMS = [
    ("data/annotations/egosurgery_tool_folds/A/instances_train.json", "ann", "train"),
    ("data/annotations/egosurgery_tool_folds/A/instances_val.json", "ann", "val"),
    ("data/processed/phase_manifest/train.json", "file", None),
    ("data/processed/phase_manifest/val.json", "file", None),
    ("data/processed/phase_manifest/phase_vocab.json", "file", None),
    ("docs/stage0/A1_fold_table.md", "file", None),
    ("data/splits/ego_train.txt", "file", None),
    ("data/splits/ego_val.txt", "file", None),
]


def remote_sha(paths):
    out = subprocess.run(SSH + ["sha256sum", "--", *paths], capture_output=True, text=True, timeout=3600)
    got = {}
    for line in out.stdout.splitlines():
        h, p = line.split(None, 1)
        got[p.strip()] = h
    return got, out.returncode, out.stderr.strip()[:500]


def fold_frames():
    split = C.fold_a()
    return split, {p: [f for _, fr, _ in C.phase_sequences(split[p]) for f in fr] for p in ("train", "val")}


def per_video(frames):
    out = {}
    for f in frames:
        out[C.video_of(f)] = out.get(C.video_of(f), 0) + 1
    return out


def frames_of(kind, path, part):
    if kind == "npz":
        with np.load(path) as d:
            return [str(f) for f in d["frame_ids"]], {k: list(d[k].shape) for k in d.files}
    if kind in ("det", "ann"):
        ann_part = "val" if part == "val" else "train"
        ann = json.loads((C.DET_ANN_A / f"instances_{ann_part}.json").read_text())
        stem = {im["id"]: Path(im["file_name"]).stem for im in ann["images"]}
        if kind == "ann":
            return [stem[i] for i in stem], {"n_images": len(ann["images"]), "n_gt_boxes": len(ann["annotations"])}
        per = {}
        for d in json.loads(Path(path).read_text()):
            per[d["image_id"]] = per.get(d["image_id"], 0) + 1
        return sorted(stem[i] for i in per), {"dets_per_image": sorted(set(per.values())), "n_dets": int(sum(per.values()))}
    if kind == "map":
        m = json.loads(Path(path).read_text())["mapping"]
        return list(m), {"values_equal_keys": set(m.values()) == set(m)}
    if kind == "feat":
        with np.load(path) as d:
            ids = [str(f) for f in d["frame_ids"]]
            shape = list(d["features"].shape)
        keep = [f for f in ids if C.video_of(f) not in C.TEST_VIDEOS]
        return keep, {"features_shape": shape, "test_frames_in_cache_not_read": len(ids) - len(keep)}
    raise ValueError(kind)


def compare(frames, part, fr, split):
    if part == "feat":
        return None
    exp = fr["val"] if part == "val" else fr["train"]
    if part == "train-half":
        vids = {C.video_of(f) for f in frames}
        exp = [f for f in fr["train"] if C.video_of(f) in vids]
    got, e = set(frames), set(exp)
    pv = per_video(frames)
    real = sorted(pv)[0] if pv else None
    return {"n_rows": len(frames), "n_unique": len(got), "n_expected": len(e), "missing_from_material": len(e - got),
            "extra_in_material": len(got - e), "test_videos_in_material": sorted({C.video_of(f) for f in got} & C.TEST_VIDEOS),
            "videos": sorted(pv), "control_real_video": {"video": real, "count": pv.get(real, 0)},
            "control_no_video": {"video": NO_VIDEO, "count": pv.get(NO_VIDEO, 0)},
            "ok": len(e - got) == 0 and len(got - e) == 0 and len(frames) == len(got)}


def cmd_copy(a):
    rep = []
    for rel, _, _ in ITEMS:
        if (G.S / rel).exists():
            continue
        dst = G.INPUTS / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["rsync", "-L", "-t", "-e", " ".join(SSH[:-1]), f"andrew:{G.S / rel}", str(dst)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        rep.append({"rel": rel, "dst": str(dst), "rc": r.returncode, "stderr": r.stderr.strip()[:300],
                    "bytes": dst.stat().st_size if dst.exists() else None})
        print(rel, "rc", r.returncode, rep[-1]["bytes"], flush=True)
    G.write_json(a.out, {"task_id": G.TASK_ID, "copied": rep})


def cmd_check(a):
    split, fr = fold_frames()
    recs = []
    for rel, kind, part in ITEMS:
        local = G.mat(rel)
        recs.append({"rel": rel, "kind": kind, "part": part, "bengio_path": str(local),
                     "where": "inputs（andrew から写した）" if str(local).startswith(str(G.INPUTS)) else "bengio の既存の置き場",
                     "andrew_path": str(G.S / rel), "exists": local.exists()})
    for rel, kind, part in REPO_ITEMS:
        recs.append({"rel": rel, "kind": kind, "part": part, "bengio_path": str(G.ROOT / rel), "where": "bengio の repo",
                     "andrew_path": f"{A_REPO}/{rel}", "exists": (G.ROOT / rel).exists()})
    rsha, rrc, rerr = remote_sha([r["andrew_path"] for r in recs])
    for r in recs:
        r["sha256"] = C.sha256(r["bengio_path"]) if r["exists"] else None
        r["andrew_sha256"] = rsha.get(r["andrew_path"])
        r["hash_match"] = r["sha256"] is not None and r["sha256"] == r["andrew_sha256"]
        r["bytes"] = Path(r["bengio_path"]).stat().st_size if r["exists"] else None
        if r["kind"] != "file" and r["exists"]:
            frames, extra = frames_of(r["kind"], r["bengio_path"], r["part"])
            r["extra"] = extra
            r["count"] = compare(frames, "feat" if r["kind"] == "feat" else r["part"], fr, split)
            if r["kind"] == "feat":
                c = {}
                for p in ("train", "val"):
                    sel = [f for f in frames if C.video_of(f) in split[p]]
                    c[p] = compare(sel, p, fr, split)
                r["count"] = c
        print(f"{'OK ' if r['hash_match'] else 'NG '} {r['where'][:6]} {r['rel'][-70:]:<70} "
              f"{'' if 'count' not in r else _short(r['count'])}", flush=True)
    counts = [c for r in recs if "count" in r for c in (r["count"].values() if r["kind"] == "feat" else [r["count"]])]
    tamper = None
    if a.tamper_dir:
        src = next(r for r in recs if r["where"].startswith("inputs") and r["kind"] == "file")
        Path(a.tamper_dir).mkdir(parents=True, exist_ok=True)
        cp = Path(a.tamper_dir) / Path(src["bengio_path"]).name
        shutil.copyfile(src["bengio_path"], cp)
        b = bytearray(cp.read_bytes())
        b[len(b) // 2] ^= 0x01
        cp.write_bytes(bytes(b))
        tamper = {"file": src["rel"], "copy": str(cp), "copy_sha256": C.sha256(cp), "andrew_sha256": src["andrew_sha256"],
                  "match": C.sha256(cp) == src["andrew_sha256"], "untampered_match": src["hash_match"]}
        cp.unlink()
    du = shutil.disk_usage(G.O)
    out = {"task_id": G.TASK_ID, "host": os.uname().nodename, "store": str(G.O), "inputs": str(G.INPUTS),
           "store_free_bytes": du.free, "fold": "A", "fold_videos": {k: split[k] for k in ("train", "val")},
           "fold_frames": {k: len(v) for k, v in fr.items()}, "remote_rc": rrc, "remote_stderr": rerr, "materials": recs,
           "all_exist": all(r["exists"] for r in recs), "all_hash_match": all(r["hash_match"] for r in recs),
           "all_sets_equal": all(c["ok"] for c in counts),
           "no_test_videos": all(not c["test_videos_in_material"] for c in counts),
           "control_all_real_ge1": all(c["control_real_video"]["count"] >= 1 for c in counts),
           "control_all_novideo_zero": all(c["control_no_video"]["count"] == 0 for c in counts),
           "n_counted": len(counts), "tamper_control": tamper}
    out["a_pass"] = all(out[k] for k in ("all_exist", "all_hash_match", "all_sets_equal", "no_test_videos"))
    G.write_json(a.out, out)
    print({k: out[k] for k in ("all_exist", "all_hash_match", "all_sets_equal", "no_test_videos", "control_all_real_ge1",
                               "control_all_novideo_zero", "n_counted", "a_pass", "fold_frames", "store_free_bytes")})
    print("tamper", tamper)


def _short(c):
    if "ok" not in c:
        return " ".join(f"{p}:{_short(v)}" for p, v in c.items())
    return (f"rows={c['n_rows']} exp={c['n_expected']} miss={c['missing_from_material']} extra={c['extra_in_material']} "
            f"test={c['test_videos_in_material']} ctl={c['control_real_video']['count']}/{c['control_no_video']['count']}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("copy")
    p.add_argument("--out", required=True)
    p = sub.add_parser("check")
    p.add_argument("--out", required=True)
    p.add_argument("--tamper-dir", default=None)
    a = ap.parse_args()
    {"copy": cmd_copy, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
