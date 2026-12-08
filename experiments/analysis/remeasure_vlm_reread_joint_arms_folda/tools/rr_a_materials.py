"""Task A: 材料の実在と記録の読み取り（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda、SPEC 0.3・Task A、G1）。本体の .venv。

読むだけで、材料を書き換えない。test の動画（04・05・07）のフレームは数えない（混ざれば記録する）。

    1  0.3 の 1: 前の二つの契約の PR（327・325）が phase0 に統合されているか（gh の応答と git の祖先関係）
    2  0.3 の 2: VLM の出力の原文の在りか（andrew の元の置き場と本契約の写し。bengio との照合は audit に記録）
    3  0.3 の 3: 前の契約の材料（信号の frame の集合、切り出しの特徴、交差適合で付け直した点数、分類器・TO 単独・工程塔の腕の記録）
    4  0.3 の 4: a の候補を足して計算し直すのに分類器の学び直しが要るか（保存物の種類から読む）
    A-2       前の契約の W2 の腕の出発点（seed ごとの TO 単独の run・水準・epoch・val の主指標）と、起票者の疑いの値
    A-3       前の契約の揺れの幅を、同じ run の重複（全ての seed で値が全桁で同じ構成の組）を除いて計算し直す

    .venv/bin/python …/rr_a_materials.py --out <json>
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import rr_common as RR
import yaml
from rr_common import C

import a_materials as AM  # 前の契約の数え方（compare・fold_frames・npz_frames）をそのまま使う

S = Path("/home/ubuntu/slocal2/stage2pilot_store")
F18 = S / "T-2026-10-18-stage2-pilot-folda/signals"
T2P = S / "grasp_hand_graph_t2p/graph"
RUNS = RR.OLD_O / "runs/phase1"


def sh(cmd):
    return subprocess.run(cmd, cwd=RR.ROOT, capture_output=True, text=True, check=False)


def pr_state():
    out = {}
    for n in (327, 325):
        r = sh(["gh", "pr", "view", str(n), "--json", "number,state,baseRefName,headRefName,mergedAt,mergeCommit"])
        d = json.loads(r.stdout) if r.returncode == 0 else {"error": r.stderr.strip()}
        oid = (d.get("mergeCommit") or {}).get("oid")
        anc = sh(["git", "merge-base", "--is-ancestor", oid, "origin/phase0"]).returncode == 0 if oid else None
        out[str(n)] = {**d, "merge_commit_in_origin_phase0": anc,
                       "merged": d.get("state") == "MERGED" and d.get("baseRefName") == "phase0" and bool(anc)}
    return out


def raw_location():
    orig = S / "vlm_frame_choice_answers/raw/generate-976c9b20eb12a2fa"
    copy = RR.O / "vlm_raw/generate-976c9b20eb12a2fa"
    def count(d):
        if not d.is_dir():
            return {"exists": False}
        vids = {p.name: len(list(p.glob("part-*.jsonl"))) for p in sorted(d.iterdir()) if p.is_dir()}
        rows = sum(sum(1 for _ in f.open()) for p in d.iterdir() if p.is_dir() for f in p.glob("part-*.jsonl"))
        return {"exists": True, "videos": vids, "part_files": sum(vids.values()), "rows": rows}
    return {"andrew_original": {"path": str(orig), **count(orig)},
            "copy_from_bengio": {"path": str(copy), **count(copy),
                                 "sha256_list": str(RR.O / "vlm_raw/sha256_copy.txt"),
                                 "sha256_list_sha256": C.sha256(RR.O / "vlm_raw/sha256_copy.txt")}}


def run_rec(exp_id):
    d = RUNS / exp_id
    m = d / "metrics.json"
    rec = {"exp_id": exp_id, "exists": d.is_dir(), "metrics": m.exists(), "config": (d / "config.yaml").exists(),
           "history": (d / "logs/history.json").exists(), "predictions": sorted(p.name for p in (d / "predictions").glob("*"))
           if (d / "predictions").is_dir() else [], "checkpoint": (d / "checkpoints/best.pth").exists()}
    if m.exists():
        mm = json.loads(m.read_text())
        rec["main"] = mm.get("phase_jaccard", mm.get("mAP", mm.get("val_mean_class_ap")))
        rec["best_epoch"] = mm.get("best_epoch")
    return rec


def materials(fr):
    rows = []
    sig = {
        "d3_pred": {"train": F18 / "cf/D0-INST-UQ_train.npz", "val": F18 / "final/D0-INST-UQ_val.npz"},
        "d3_shuffle": {p: RR.OLD_O / f"signals/d3/shuffle_{p}.npz" for p in ("train", "val")},
        "d3_rescored": {p: RR.OLD_O / f"signals/d3/rescored_{p}.npz" for p in ("train", "val")},
        "gr_D": {p: T2P / f"D-CF_{p}.npz" for p in ("train", "val")},
        "gr_DGH-U": {p: T2P / f"DGH-U-CF_{p}.npz" for p in ("train", "val")},
        "gr_DGH": {p: T2P / f"DGH-CF_{p}.npz" for p in ("train", "val")},
        "gr_DGH-S": {p: RR.OLD_O / f"signals/graph/DGH-CFS_{p}.npz" for p in ("train", "val")},
        "vlm_v1": {p: RR.VLM_V1 / f"vec_{p}.npz" for p in ("train", "val")},
        "vlm_v1_shuffle": {p: RR.VLM_V1 / f"vec_shuffle_{p}.npz" for p in ("train", "val")},
        "rc1_data": {p: RR.OLD_O / f"rc1/data_{p}.npz" for p in ("train", "val")},
    }
    for name, parts in sig.items():
        for part, path in parts.items():
            frames, shapes = AM.npz_frames(path)
            rows.append(AM.compare(name, part, frames, fr[part], path, {"shapes": shapes}))
    feats = C.load_features()
    for part in ("train", "val"):
        rows.append(AM.compare("ptower_features", part, [f for f in fr[part] if f in feats], fr[part], C.PT_CACHE))
    return rows


def crop_feats(agg):
    out = {}
    for exp_id, r in agg["crop"]["runs"].items():
        if r["scale"] != round(agg["crop"]["chosen_scale"], 6):
            continue
        m = json.loads((RUNS / exp_id / "metrics.json").read_text())
        fdir = Path(m["feat_dir"])
        rec = {"seed": r["seed"], "feat_dir": str(fdir)}
        for part, n in (("train", 9657), ("val", 1515)):
            p = fdir / f"feat_{part}.npy"
            f = np.load(p, mmap_mode="r")
            rec[part] = {"path": str(p), "shape": list(f.shape), "rows_expected": n * 10, "ok": f.shape[0] == n * 10,
                         "sha256": C.sha256(p)}
        out[exp_id] = rec
    return out


def start_points(agg):
    """A-2: W2 の腕の出発点。全ての W2 の run の config の receiver.ckpt を TO 単独の run に引き当てる。"""
    heads = {}
    for d in sorted(RUNS.glob("rc1_head_*")):
        c = d / "config.yaml"
        if not c.exists() or not (d / "metrics.json").exists():
            continue
        cfg = yaml.safe_load(c.read_text())
        m = json.loads((d / "metrics.json").read_text())
        heads[str(d / "checkpoints/best.pth")] = {"exp_id": d.name, "arch": cfg["arch"], "lr_scale": cfg["lr_scale"],
                                                  "seed": cfg["seed"], "epochs": cfg["epochs"], "best_epoch": m["best_epoch"],
                                                  "val_jaccard": m["phase_jaccard"]}
    per_seed, n_w2 = {}, 0
    for d in sorted(RUNS.glob("rc1_w2_*")):
        c = d / "config.yaml"
        if not c.exists() or not (d / "metrics.json").exists():
            continue
        cfg = yaml.safe_load(c.read_text())
        rc = cfg["receiver"]
        h = heads.get(rc["ckpt"])
        n_w2 += 1
        key = str(cfg["seed"])
        per_seed.setdefault(key, {})
        hid = h["exp_id"] if h else rc["ckpt"]
        per_seed[key].setdefault(hid, {"head": h, "ckpt_epoch_in_w2_config": rc.get("ckpt_epoch"),
                                       "ckpt_lr_scale_in_w2_config": rc.get("ckpt_lr_scale"), "n_w2_runs": 0})
        per_seed[key][hid]["n_w2_runs"] += 1
    p = agg["process"]
    to = p["TO 単独"]
    suspicion = {"TO_alone_lr1/3_seed42": to["lr_search_seed42"]["0.3333333333333333"],
                 "w2_empty_lr1/3_seed42": {n: p[n]["lr_search_seed42"]["0.3333333333333333"]
                                           for n in ("d3_empty", "gr-L1_empty", "gr-L2_empty", "vlm_empty", "all-L1_empty")
                                           if n in p}}
    suspicion["equal_full_precision"] = {n: v == suspicion["TO_alone_lr1/3_seed42"] for n, v in suspicion["w2_empty_lr1/3_seed42"].items()}
    suspicion["equal_4dp"] = {n: round(v, 4) == round(suspicion["TO_alone_lr1/3_seed42"], 4)
                              for n, v in suspicion["w2_empty_lr1/3_seed42"].items()}
    return {"n_w2_runs": n_w2, "per_seed": per_seed, "suspicion": suspicion,
            "TO_alone_runs": {s: {"exp_id": v["exp_id"], "jaccard": v["jaccard"], "best_epoch": v["best_epoch"]}
                              for s, v in to["runs"].items()}, "TO_alone_chosen_scale": to["chosen_scale"]}


def pooled(sds):
    return float(np.sqrt(np.mean(np.square(sds)))) if sds else None


def wobble(agg):
    """A-3: 揺れの幅 w（前の契約の規則: 構成ごとの seed 間の標本標準偏差をプールした平方根）を、同じ run の重複を除いて計算し直す。
    重複は「全ての seed の値が全桁で同じ構成の組」と定義し、組の中で名前の順で最初の一つだけを残す。"""
    out = {}
    for side, key, need in (("process", "jaccard", 3), ("detection", "mAP", 2)):
        rows = {n: r for n, r in agg[side].items() if r.get("complete") and r[key].get("n") == need and r[key].get("sd") is not None}
        sig = {}
        for n in sorted(rows):
            vals = tuple(rows[n][key]["values"])
            sig.setdefault(vals, []).append(n)
        dups = {g[0]: g[1:] for g in sig.values() if len(g) > 1}
        keep = [g[0] for g in sig.values()]
        before = pooled([rows[n][key]["sd"] for n in rows])
        after = pooled([rows[n][key]["sd"] for n in keep])
        out[side] = {"configs_before": len(rows), "w_before": before, "w_before_recorded": agg["yardstick"][f"{side}_w"],
                     "w_before_matches_record": before == agg["yardstick"][f"{side}_w"], "duplicates": dups,
                     "configs_after": len(keep), "w_after": after}
    return out


def retrain_needed():
    """0.3 の 4: 分類器の run の保存物。epoch ごとの付け直した点数が無ければ、a の候補を足した (epoch, a) の選び直しは学び直しが要る。"""
    recs = {}
    for d in sorted(RUNS.glob("rc1_cls_*")):
        preds = sorted(p.name for p in (d / "predictions").glob("*")) if (d / "predictions").is_dir() else []
        h = d / "logs/history.json"
        a_keys = sorted(json.loads(h.read_text())[0]["by_a"]) if h.exists() else None
        recs[d.name] = {"predictions": preds, "history_a_keys": a_keys}
    per_epoch_q = any(any(p.startswith("val_q_epoch") for p in r["predictions"]) for r in recs.values())
    return {"runs": len(recs), "prediction_files_seen": sorted({p for r in recs.values() for p in r["predictions"]}),
            "history_a_keys_seen": sorted({tuple(r["history_a_keys"]) for r in recs.values() if r["history_a_keys"]}),
            "per_epoch_scores_saved": per_epoch_q, "retrain_needed": not per_epoch_q}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    split, fr = AM.fold_frames()
    agg = json.loads((RR.PREV_ANALYSIS / "aggregate.json").read_text())
    det = agg["detection"]
    prev_runs = {}
    for arm in ("R-E", "R-H", "R-C", "R-HC", "R-V", "R-Vs", "R-all"):
        prev_runs[arm] = {s: run_rec(v["exp_id"]) for s, v in det[arm]["runs"].items()}
    for name in ("TO 単独",):
        prev_runs[name] = {s: run_rec(v["exp_id"]) for s, v in agg["process"][name]["runs"].items()}
    w2_names = [n for n in agg["process"] if n not in ("TO 単独", "TC 単独")]
    prev_runs["W2"] = {n: {s: run_rec(v["exp_id"]) for s, v in agg["process"][n]["runs"].items()} for n in w2_names}
    mats = materials(fr)
    rep = {"task_id": RR.TASK_ID, "fold_a_frames": {p: len(v) for p, v in fr.items()},
           "fold_a_videos": {p: list(split[p]) for p in ("train", "val")},
           "pr": pr_state(), "vlm_raw": raw_location(), "materials": mats,
           "materials_all_ok": all(m["ok"] and not m["test_videos_in_material"] for m in mats),
           "crop_features": crop_feats(agg), "previous_runs": prev_runs,
           "previous_runs_all_present": all(r["exists"] and r["metrics"] for k, v in prev_runs.items() if k != "W2" for r in v.values())
           and all(r["exists"] and r["metrics"] for v in prev_runs["W2"].values() for r in v.values()),
           "retrain": retrain_needed(), "start_points": start_points(agg), "wobble": wobble(agg)}
    rep["G1"] = bool(all(p["merged"] for p in rep["pr"].values()) and rep["materials_all_ok"]
                     and rep["previous_runs_all_present"] and all(c[p]["ok"] for c in rep["crop_features"].values() for p in ("train", "val"))
                     and rep["vlm_raw"]["copy_from_bengio"]["rows"] == 12484)
    RR.write_json(a.out, rep)
    print(json.dumps({"G1": rep["G1"], "pr": {k: v.get("merged") for k, v in rep["pr"].items()},
                      "materials_all_ok": rep["materials_all_ok"], "previous_runs_all_present": rep["previous_runs_all_present"],
                      "raw": {k: {kk: vv for kk, vv in v.items() if kk in ("part_files", "rows", "videos")} for k, v in rep["vlm_raw"].items()},
                      "retrain": {k: v for k, v in rep["retrain"].items()}, "wobble": rep["wobble"],
                      "suspicion": rep["start_points"]["suspicion"]}, ensure_ascii=False, indent=1))
    for s, d in sorted(rep["start_points"]["per_seed"].items()):
        for hid, v in d.items():
            print("seed", s, hid, v["head"] and {k: v["head"][k] for k in ("lr_scale", "best_epoch", "val_jaccard")}, "n_w2", v["n_w2_runs"])


if __name__ == "__main__":
    main()
