"""共通の部品（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio）。本体の .venv。

- 実行ホストは bengio。大きな生成物と run の証拠（ExperimentManager の実験フォルダ）は repo の外 O に置く
  （既定 /home/ubuntu/slocal2/stage2pilot_store/grasp_hand_pipeline_a。環境変数 GHP_STORE で替えられる）
- 材料の在りか: bengio の既存の置き場 S に在るものはそのまま読み、無いものは andrew から O/inputs/<S からの相対経路> へ写したものを読む
  （mat()。どちらを読んだかは a_materials.py が materials.json に記録する）。既存の置き場の中身は変えない
- 本契約が作る信号は O/signals の下（環境変数 GHP_SIGNALS で替えられる。次の契約で作り直した塔の信号に当てるため）
- W&B は手元だけに記録する（WANDB_MODE=offline）
- test の動画（04・05・07）は読まない。読んだ動画の集合を記録し、test が混ざれば止まる
- 12-07 の契約の道具（experiments/analysis/reclass1_offline_ptower_folda/tools）は読むだけで、変えない。関数を import して使う
"""
from __future__ import annotations

import os
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
TOOLS = Path(__file__).resolve().parent
RC12 = ROOT / "experiments/analysis/reclass1_offline_ptower_folda/tools"
for p in (ROOT / "scripts", ROOT / "src", RC12, TOOLS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
if sys.path[0] != str(TOOLS):          # 12-07 の道具に同じ名前の plan・aggregate・report があるので、本契約の道具を先に置く
    sys.path.remove(str(TOOLS))
    sys.path.insert(0, str(TOOLS))
from stage2pilot import common as C  # noqa: E402

TASK_ID = "T-2026-12-15-grasp-hand-pipeline-a-bengio"
S = Path("/home/ubuntu/slocal2/stage2pilot_store")
O = Path(os.environ.get("GHP_STORE", str(S / "grasp_hand_pipeline_a")))  # noqa: E741
SIG = Path(os.environ.get("GHP_SIGNALS", str(O / "signals")))
INPUTS = O / "inputs"
ANALYSIS = ROOT / "experiments/analysis/grasp_hand_pipeline_a"
L_DEFAULT = 50                      # 12-07 の契約の L（現行の時間ヘッドの学習設定の schedule の終点）
HALVES = {"H1": ["01", "06", "11", "12", "15"], "H2": ["02", "03", "08", "13", "14"]}   # 検出・G3・H4 の交差適合の二分割
K = 10
NT = 15

# S からの相対経路
F18 = "T-2026-10-18-stage2-pilot-folda/signals"
SHUF = "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle"
GHG_RAW = "grasp_hand_graph/signals/raw"
T2P = "grasp_hand_graph_t2p/graph"


def mat(rel: str) -> Path:
    """材料の経路。O/inputs に写しが在ればそれ、無ければ bengio の既存の置き場 S。"""
    cp = INPUTS / rel
    return cp if cp.exists() else S / rel


def cf_half(video):
    """train の動画 v の交差適合の信号を出す半分（v を学んでいない側）。ghg_graph.cf_half と同じ。"""
    if video in HALVES["H1"]:
        return "H2"
    if video in HALVES["H2"]:
        return "H1"
    raise ValueError(video)


def seed_all(seed: int):
    import stage1_ptower as base
    base.deterministic(seed)            # random・numpy・torch の seed と決定性の設定（工程塔の学習と同じ。12-07 の rc_common.seed_all と同じ）
    import torch
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def new_run(step, desc, seed, cfg):
    """実験フォルダ（O/runs/phase1/<exp_id>）と W&B（offline）を始める。12-07 の rc_common.new_run と同じで、置き場だけ O。"""
    from egosurgery.utils import tracking
    from egosurgery.utils.experiment_manager import ExperimentManager
    os.environ["WANDB_MODE"] = "offline"
    os.environ.setdefault("WANDB_DIR", str(O / "wandb"))
    (O / "wandb").mkdir(parents=True, exist_ok=True)
    manager = ExperimentManager(O / "runs", "phase1", step, desc, seed)
    for _ in range(40):                          # 並行に起動した run の採番の衝突だけをやり直す
        try:
            manager.setup({**cfg, "task_id": TASK_ID, "unofficial": f"非公式（{TASK_ID}）", "host": os.uname().nodename})
            break
        except FileExistsError:
            import time
            time.sleep(1.0 + random.random())
    else:
        raise RuntimeError("実験フォルダを採番できない")
    run = tracking.init(manager.exp_id, config=cfg, group=TASK_ID, job_type=step, exp_dir=manager.exp_dir)
    if run is None:
        raise RuntimeError("W&B tracking could not start; no experiment executed（source scripts/load_env.sh を忘れていないか）")
    return manager, tracking


def write_json(path, value):
    C.write_json(path, value)
