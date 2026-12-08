"""共通の部品（非公式 T-2026-12-08-remeasure-w1-arms-bengio）。本体の .venv。

- 前の契約（T-2026-12-07-reclass1-offline-ptower-folda）の部品 rc_common の関数（評価・列の作り方・重み・seed・確率の保存）を
  そのまま使う。rc_common の置き場 O（andrew の経路）は使わない。本契約の生成物と run の証拠は repo の外 O に置く
- VLM の契約（T-2026-12-07-vlm-frame-choice-answers-bengio）の共通定義（質問の記号、選択肢の数、前の版の解析 validate）を読む
- W&B は手元だけに記録する（WANDB_MODE=offline）
- test の動画（04・05・07）は読まない。読んだ動画の集合を記録し、test が混ざれば止まる
"""
from __future__ import annotations

import importlib.util
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PREV_TOOLS = ROOT / "experiments/analysis/reclass1_offline_ptower_folda/tools"
VLM_TOOLS = ROOT / "experiments/analysis/vlm_frame_choice_answers/tools"
sys.path.insert(0, str(PREV_TOOLS))
import rc_common as R  # noqa: E402  前の契約の部品
from rc_common import C  # noqa: E402  stage2pilot.common

TASK_ID = "T-2026-12-08-remeasure-w1-arms-bengio"
S = Path("/home/ubuntu/slocal2/stage2pilot_store")
O = S / "remeasure_w1_arms_bengio"  # noqa: E741
ANALYSIS = ROOT / "experiments/analysis/remeasure_w1_arms_bengio"
VLM_STORE = S / "vlm_frame_choice_answers"
L_DEFAULT = R.L_DEFAULT              # 50（前の契約と同じ）
SEEDS = (42, 123, 456)
LR_SCALES = (1 / 3, 1.0, 3.0)
BASE_LR_SCALE = 1.0                  # 同値なら基準の値


def vlm_common():
    """VLM の契約の common.py を別名で読む（stage2pilot.common と名前がぶつからないように）。"""
    spec = importlib.util.spec_from_file_location("vlm_common", VLM_TOOLS / "common.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def new_run(step, desc, seed, cfg):
    """実験フォルダ（O/runs/phase1/<exp_id>）と W&B（offline）を始める。rc_common.new_run と同じで、置き場と task_id だけ本契約。"""
    from egosurgery.utils import tracking
    from egosurgery.utils.experiment_manager import ExperimentManager
    os.environ["WANDB_MODE"] = "offline"
    os.environ.setdefault("WANDB_DIR", str(O / "wandb"))
    (O / "wandb").mkdir(parents=True, exist_ok=True)
    manager = ExperimentManager(O / "runs", "phase1", step, desc, seed)
    for _ in range(20):                         # 並行に起動した run の採番の衝突だけをやり直す
        try:
            manager.setup({**cfg, "task_id": TASK_ID, "unofficial": f"非公式（{TASK_ID}）"})
            break
        except FileExistsError:
            time.sleep(1.0 + random.random())
    else:
        raise RuntimeError("実験フォルダを採番できない")
    run = tracking.init(manager.exp_id, config=cfg, group=TASK_ID, job_type=step, exp_dir=manager.exp_dir)
    if run is None:
        raise RuntimeError("W&B tracking could not start; no experiment executed（source scripts/load_env.sh を忘れていないか）")
    return manager, tracking


def write_json(path, value):
    C.write_json(path, value)
