"""入れ替えの腕の信号を作り、完了判定 f を測る（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §5.2、Task B）。本体の .venv。

予測の信号は交差適合あり（train は動画を学んでいない半分の塔、val は確定の塔）。入れ替えは、予測と同じ値の集まりで、
フレームとの対応だけを壊したもの。作り方は T-2026-11-21-grasp-hand-graph-t2p-match と同じ: T→P の対応表
mapping_{train,val}.json（seed 42、split 全体のフレームの並べ替え。入れ替えた信号でフレーム f が持つ値 = 元の信号でフレーム
mapping[f] が持っていた値）で、フレームごとの行を丸ごと並べ替える。

    d3   D3-L2 の予測 = 検出塔の D0-INST-UQ（train は cf、val は final）。入れ替え → O/signals/d3/shuffle_{part}.npz
    gr   グラフの DGH の予測 = t2p の graph/DGH-CF。入れ替え → O/signals/graph/DGH-CFS_{part}.npz

完了判定 f: 値の集まりの hash（行を並べ直した集合の要約値）が元と一致し、対応が変わった割合（元と同じフレームの行でない割合と、
元と値が違う割合）が高い。対照: 恒等の並べ替えで作った写しでは、対応が変わった割合が 0。

    .venv/bin/python …/b_signals.py --out <json>
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import rc_common as R
from rc_common import C

S = Path("/home/ubuntu/slocal2/stage2pilot_store")
F18 = S / "T-2026-10-18-stage2-pilot-folda/signals"
MAP = S / "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle"
T2P = S / "grasp_hand_graph_t2p/graph"
SOURCES = {"d3": {"train": F18 / "cf/D0-INST-UQ_train.npz", "val": F18 / "final/D0-INST-UQ_val.npz"},
           "gr": {"train": T2P / "DGH-CF_train.npz", "val": T2P / "DGH-CF_val.npz"}}
OUT = {"d3": R.O / "signals/d3/shuffle_{part}.npz", "gr": R.O / "signals/graph/DGH-CFS_{part}.npz"}


def multiset_hash(x):
    flat = np.ascontiguousarray(x.reshape(len(x), -1))
    rows = sorted(flat[i].tobytes() for i in range(len(flat)))
    return hashlib.sha256(b"".join(rows)).hexdigest()


def stats(x, y, frames, mapping):
    idx = {f: i for i, f in enumerate(frames)}
    rows = np.array([idx[mapping[f]] for f in frames])
    same_value = np.array([np.array_equal(y[i], x[i]) for i in range(len(frames))])
    return {"n": len(frames), "rows_follow_mapping": bool(np.array_equal(y, x[rows])),
            "multiset_hash_equal": multiset_hash(x) == multiset_hash(y),
            "frac_source_frame_changed": float(np.mean([mapping[f] != f for f in frames])),
            "frac_value_changed": float(1.0 - same_value.mean()),
            "frac_same_video_source": float(np.mean([C.video_of(mapping[f]) == C.video_of(f) for f in frames]))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rep = {"task_id": R.TASK_ID, "mapping_dir": str(MAP), "signals": {}}
    for kind, parts in SOURCES.items():
        for part, src in parts.items():
            mp = json.loads((MAP / f"mapping_{part}.json").read_text())["mapping"]
            with np.load(src) as d:
                frames = [str(f) for f in d["frame_ids"]]
                x = d["x"]
            if set(mp) != set(frames) or len(mp) != len(frames):
                raise SystemExit(f"対応表のフレームの集合が信号と違う {kind} {part}")
            C.assert_no_test(frames, f"b_signals {kind} {part}")
            idx = {f: i for i, f in enumerate(frames)}
            y = x[np.array([idx[mp[f]] for f in frames])]
            out = Path(str(OUT[kind]).format(part=part))
            sha = C.save_signal(out, frames, y)
            ident = {f: f for f in frames}
            yi = x[np.array([idx[ident[f]] for f in frames])]
            rep["signals"][f"{kind}/{part}"] = {
                "source": str(src), "source_sha256": C.sha256(src), "out": str(out), "out_sha256": sha,
                "mapping_sha256": C.sha256(MAP / f"mapping_{part}.json"), "shape": list(x.shape),
                "shuffle": stats(x, y, frames, mp), "control_identity": stats(x, yi, frames, ident)}
    ok = all(r["shuffle"]["multiset_hash_equal"] and r["shuffle"]["rows_follow_mapping"]
             and r["shuffle"]["frac_value_changed"] > 0.9 for r in rep["signals"].values())
    ctl = all(r["control_identity"]["frac_value_changed"] == 0.0 and r["control_identity"]["frac_source_frame_changed"] == 0.0
              for r in rep["signals"].values())
    rep.update(f_pass=ok, f_control_pass=ctl)
    R.write_json(a.out, rep)
    for k, r in rep["signals"].items():
        print(k, r["shape"], r["shuffle"], "| identity:", r["control_identity"]["frac_value_changed"])
    print("f_pass", ok, "control", ctl)


if __name__ == "__main__":
    main()
