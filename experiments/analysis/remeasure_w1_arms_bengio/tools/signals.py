"""Task A・B: 材料の件数（G1）と、渡す腕の信号（D3-L2 の入れ替え、VLM の数値化と入れ替え）、完了判定 e
（非公式 T-2026-12-08-remeasure-w1-arms-bengio、SPEC §2.3・§4）。本体の .venv。

- フレームの集合は前の契約と同じ（工程のマニフェストの Fold A の train・val の動画、C.phase_sequences の並び）
- D3-L2 の予測 = 検出塔の D0-INST-UQ（train は交差適合、val は確定）。入れ替えは前の契約の b_signals.py と同じ作り方
  （T→P の対応表 mapping_{part}.json、seed 42。入れ替えた信号でフレーム f が持つ値 = 元の信号でフレーム mapping[f] の値）
- VLM の数値化は前の契約の vlm_signals.py build と同じ（質問ごとに選んだ選択肢を 1、最後に解析の失敗の印。失敗は全て 0 ＋ 印 1）。
  入力は reread.py の読み直した答え（O/vlm_answers_v2_keystrip）。比べるため前の版の答えからも同じ数値化で数を数える（書き出さない）
- 完了判定 e: 値の集まりの hash（行を並べ直した集合の要約値）が元と一致し、対応が変わった割合が高い。対照: 恒等の並べ替えでは 0

    .venv/bin/python …/signals.py --out experiments/analysis/remeasure_w1_arms_bengio/b_signals.json
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json

import numpy as np
import rw_common as W

C = W.C
F18 = W.S / "T-2026-10-18-stage2-pilot-folda/signals"
MAP = W.S / "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle"
D3_SRC = {"train": F18 / "cf/D0-INST-UQ_train.npz", "val": F18 / "final/D0-INST-UQ_val.npz"}
PREV_B_SIGNALS = W.ROOT / "experiments/analysis/reclass1_offline_ptower_folda/b_signals.json"
PREV_VLM_BUILD = W.ROOT / "experiments/analysis/reclass1_offline_ptower_folda/vlm_build.json"
V2 = W.O / "vlm_answers_v2_keystrip"
V1 = W.VLM_STORE / "answers"


def multiset_hash(x):
    flat = np.ascontiguousarray(x.reshape(len(x), -1))
    return hashlib.sha256(b"".join(sorted(flat[i].tobytes() for i in range(len(flat))))).hexdigest()


def stats(x, y, frames, mapping):
    idx = {f: i for i, f in enumerate(frames)}
    rows = np.array([idx[mapping[f]] for f in frames])
    same = np.array([np.array_equal(y[i], x[i]) for i in range(len(frames))])
    return {"n": len(frames), "rows_follow_mapping": bool(np.array_equal(y, x[rows])),
            "multiset_hash_equal": multiset_hash(x) == multiset_hash(y),
            "frac_source_frame_changed": float(np.mean([mapping[f] != f for f in frames])),
            "frac_value_changed": float(1.0 - same.mean())}


def shuffled(x, frames, mapping):
    idx = {f: i for i, f in enumerate(frames)}
    return x[np.array([idx[mapping[f]] for f in frames])]


def read_answers(directory):
    q = json.loads((directory / "questions.json").read_text())
    keys = [x["id"] for x in q["questions"]]
    nopt = {x["id"]: int(x["n_options"]) for x in q["questions"]}
    rows = {}
    for path in sorted(directory.glob("*.csv")):
        with path.open() as fh:
            for r in csv.DictReader(fh):
                rows[r["frame"]] = r
    return keys, nopt, rows


def vectorize(frames, keys, nopt, rows):
    dim = sum(nopt.values()) + 1
    x = np.zeros((len(frames), dim), np.float32)
    fails = 0
    for i, f in enumerate(frames):
        r = rows[f]
        if r["parse_failed"] == "1":
            x[i, -1] = 1.0
            fails += 1
            continue
        off = 0
        for k in keys:
            v = int(r[k])
            assert 1 <= v <= nopt[k], (f, k, v)
            x[i, off + v - 1] = 1.0
            off += nopt[k]
    return x, fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    split = C.fold_a()
    frames = {p: [f for _, fr, _ in C.phase_sequences(split[p]) for f in fr] for p in ("train", "val")}
    feats_ids = set(C.load_features())
    prev_b = json.loads(PREV_B_SIGNALS.read_text())["signals"]
    rep = {"task_id": W.TASK_ID, "frames": {p: len(v) for p, v in frames.items()},
           "videos": {p: C.assert_no_test(split[p], f"signals {p}") for p in ("train", "val")},
           "features": {"path": str(C.PT_CACHE), "sha256": C.sha256(C.PT_CACHE),
                        "missing": {p: len(set(v) - feats_ids) for p, v in frames.items()}},
           "signals": {}}
    keys2, nopt2, rows2 = read_answers(V2)
    keys1, nopt1, rows1 = read_answers(V1)
    assert keys1 == keys2 and nopt1 == nopt2
    for part in ("train", "val"):
        fr = frames[part]
        mp = json.loads((MAP / f"mapping_{part}.json").read_text())["mapping"]
        if set(mp) != set(fr) or len(mp) != len(fr):
            raise SystemExit(f"対応表のフレームの集合が Fold A の {part} と違う")
        map_sha = C.sha256(MAP / f"mapping_{part}.json")
        # D3-L2
        with np.load(D3_SRC[part]) as d:
            d3_frames = [str(f) for f in d["frame_ids"]]
            x = d["x"]
        C.assert_no_test(d3_frames, f"signals d3 {part}")
        if set(d3_frames) != set(fr):
            raise SystemExit(f"D0-INST-UQ のフレームの集合が Fold A の {part} と違う")
        y = shuffled(x, d3_frames, mp)
        out = W.O / f"signals/d3/shuffle_{part}.npz"
        sha = C.save_signal(out, d3_frames, y)
        src_sha = C.sha256(D3_SRC[part])
        prev = prev_b[f"d3/{part}"]
        rep["signals"][f"d3/{part}"] = {
            "source": str(D3_SRC[part]), "source_sha256": src_sha, "out": str(out), "out_sha256": sha,
            "shape": list(x.shape), "mapping_sha256": map_sha,
            "same_inputs_as_prev_contract": src_sha == prev["source_sha256"] and map_sha == prev["mapping_sha256"],
            "shuffle": stats(x, y, d3_frames, mp),
            "control_identity": stats(x, shuffled(x, d3_frames, {f: f for f in d3_frames}), d3_frames, {f: f for f in d3_frames})}
        # グラフの DGH（andrew から読むだけで写した t2p の graph/DGH-CF）。在る場合だけ
        gsrc = W.O / f"inputs/grasp_hand_graph_t2p/graph/DGH-CF_{part}.npz"
        if gsrc.exists():
            with np.load(gsrc) as d:
                g_frames = [str(f) for f in d["frame_ids"]]
                gx = d["x"]
            C.assert_no_test(g_frames, f"signals gr {part}")
            if set(g_frames) != set(fr):
                raise SystemExit(f"DGH-CF のフレームの集合が Fold A の {part} と違う")
            gy = shuffled(gx, g_frames, mp)
            gout = W.O / f"signals/graph/DGH-CFS_{part}.npz"
            gsha = C.save_signal(gout, g_frames, gy)
            gsrc_sha = C.sha256(gsrc)
            prev = prev_b[f"gr/{part}"]
            rep["signals"][f"gr/{part}"] = {
                "source": str(gsrc), "source_sha256": gsrc_sha, "out": str(gout), "out_sha256": gsha,
                "shape": list(gx.shape), "mapping_sha256": map_sha,
                "same_inputs_as_prev_contract": gsrc_sha == prev["source_sha256"] and map_sha == prev["mapping_sha256"],
                "shuffle": stats(gx, gy, g_frames, mp),
                "control_identity": stats(gx, shuffled(gx, g_frames, {f: f for f in g_frames}), g_frames,
                                          {f: f for f in g_frames})}
        # VLM（読み直した答え）
        missing = [f for f in fr if f not in rows2]
        if missing:
            raise SystemExit(f"読み直した答えに無いフレーム {part}: {len(missing)}")
        v, fails = vectorize(fr, keys2, nopt2, rows2)
        _, fails_v1 = vectorize(fr, keys1, nopt1, rows1)
        vs = shuffled(v, fr, mp)
        p_vec = W.O / f"signals/vlm/vec_{part}.npz"
        p_shuf = W.O / f"signals/vlm/vec_shuffle_{part}.npz"
        rep["signals"][f"vlm/{part}"] = {
            "answers": str(V2), "dim": int(v.shape[1]), "parse_failed": fails, "parse_failed_prev_version": fails_v1,
            "vec": str(p_vec), "vec_sha256": C.save_signal(p_vec, fr, v),
            "shuffle_path": str(p_shuf), "shuffle_sha256": C.save_signal(p_shuf, fr, vs), "mapping_sha256": map_sha,
            "shuffle": stats(v, vs, fr, mp),
            "control_identity": stats(v, shuffled(v, fr, {f: f for f in fr}), fr, {f: f for f in fr})}
    if PREV_VLM_BUILD.exists():
        prev_vlm = json.loads(PREV_VLM_BUILD.read_text())
        rep["prev_contract_vlm_parse_failed"] = {p: prev_vlm["parts"][p]["parse_failed"] for p in ("train", "val")}
        rep["prev_version_count_matches_prev_contract"] = all(
            rep["signals"][f"vlm/{p}"]["parse_failed_prev_version"] == rep["prev_contract_vlm_parse_failed"][p]
            for p in ("train", "val"))
    sig = rep["signals"].values()
    rep["e_pass"] = all(r["shuffle"]["multiset_hash_equal"] and r["shuffle"]["rows_follow_mapping"]
                        and r["shuffle"]["frac_source_frame_changed"] > 0.9 for r in sig)
    rep["e_control_pass"] = all(r["control_identity"]["frac_value_changed"] == 0.0
                                and r["control_identity"]["frac_source_frame_changed"] == 0.0 for r in sig)
    rep["g1_features_cover_fold"] = all(n == 0 for n in rep["features"]["missing"].values())
    W.write_json(a.out, rep)
    for k, r in rep["signals"].items():
        print(k, r.get("shape", r.get("dim")), r["shuffle"], "| identity", r["control_identity"]["frac_value_changed"],
              "| fails", r.get("parse_failed"), r.get("parse_failed_prev_version"))
    print({k: rep[k] for k in ("frames", "e_pass", "e_control_pass", "g1_features_cover_fold")},
          rep.get("prev_version_count_matches_prev_contract"), rep["features"]["sha256"][:12])


if __name__ == "__main__":
    main()
