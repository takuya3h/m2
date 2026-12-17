"""Task G: 工程塔から検出塔へ渡す P1 の腕（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC Task G）。GPU は run だけ。

対の契約（T-2026-12-09-dia-p2t-offline-test-andrew）の道具を、印の commit（9623474f）のまま使う。
- 解析の道具: $A/p1_tools/（印の commit の experiments/analysis/dia_p2t_offline_test/tools/ の写し。sha256 は handoff.py received で照合）。
  道具は自分の場所から 4 つ上を repo の根とみなすので、本契約の分岐の同じ深さに置く（選定と w の記録の commit・push を本分岐で確かめるため）
- 本体（DIA_BODY）: 印の commit を repo の外へ取り出した作業ツリー（scripts/train_t1b.py などが印の版）。追跡外の材料
  （画像、注釈、工程の正解、仮想環境、third_party/Relation-DETR）は本体の repo へのリンク
- 信号（DIA_SIG_DIR）: $O/p1/signals/seed<seed>/ の下に、対の道具の読む名前で本契約の工程塔の信号（八次元）へのリンク

    plan          $A/p1/plan.json を書く（回す前に commit・push する）。腕は空・予測（交差適合なし）・入れ替え、seed 42・123・456
    run --wave N  波 N の三つの腕を一枚の GPU に同時に載せて回す（並べ方は全ての腕で同じ: RTX A6000 一枚に同時に三本）
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

import dt_common as D

BODY = "/home/ubuntu/slocal2/m2-p2t-body-9623474f"
DEST = D.ANALYSIS / "p1"
STORE = D.O / "p1"
ARMS = ("empty", "pred_noCF", "shuffle")
WAVES = {1: (42, 0), 2: (123, 1), 3: (456, 0)}


def run_name(arm, seed):
    return f"dia_P1_{arm}_seed{seed}"


def cmd_plan(_):
    runs = [{"run": run_name(arm, sd), "type": "P1", "arm": arm, "seed": sd, "wave": w, "gpu": g}
            for w, (sd, g) in WAVES.items() for arm in ARMS]
    plan = {"task_id": D.TASK_ID, "type": "P1", "trainable": "W1（界面だけ。--trainable film）", "epochs": 4,
            "lr": "一定（train_t1b.py の既定。探索しない）",
            "arrangement": "RTX A6000、一枚に同時に三本（波ごとに一つの seed の三つの腕を同じ GPU に載せる）。波 1（seed 42、GPU0）と"
                           "波 2（seed 123、GPU1）を同時に、波 3（seed 456、GPU0）をその後に回す",
            "runs": runs, "waves": [{"wave": w, "seed": sd, "gpu": g, "runs": [run_name(a, sd) for a in ARMS]}
                                    for w, (sd, g) in WAVES.items()],
            "omitted": [{"arm": "pred_CF", "seeds": list(D.SEEDS), "reason": "SPEC Task G の腕は空・予測（交差適合なし）・入れ替えの三つ"}],
            "tools": "対の契約の道具（印の commit 9623474f）。$A/p1/tools_received.json", "body": BODY,
            "signals": str(STORE / "signals")}
    D.write_json(DEST / "plan.json", plan)
    print(f"wrote {DEST / 'plan.json'}: {len(runs)} runs")


def env():
    return {**os.environ, "DIA_BODY": BODY, "DIA_STORE": str(STORE), "DIA_SIG_DIR": str(STORE / "signals"),
            "DIA_DEST": str(DEST), "DIA_TASK_ID": D.TASK_ID, "EGOSURGERY_AUTOSYNC": "0", "CUDA_DEVICE_ORDER": "PCI_BUS_ID",
            "DIA_DET_CKPT": str(D.ROOT / "experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth")}


def cmd_run(a):
    sd, g = WAVES[a.wave]
    e = {**env(), "CUDA_VISIBLE_DEVICES": str(g)}
    procs = [subprocess.Popen(["bash", str(D.ANALYSIS / "p1_tools/run_arm.sh"), "P1", arm, str(sd)], env=e) for arm in ARMS]
    rcs = [p.wait() for p in procs]
    print(f"[p1] wave {a.wave} seed {sd} gpu {g} rc {rcs}", flush=True)
    sys.exit(max(rcs))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    r = sub.add_parser("run")
    r.add_argument("--wave", type=int, choices=sorted(WAVES), required=True)
    a = ap.parse_args()
    {"plan": cmd_plan, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
