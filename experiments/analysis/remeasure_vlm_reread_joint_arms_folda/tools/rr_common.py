"""共通の部品（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda）。本体の .venv。

前の契約（T-2026-12-07-reclass1-offline-ptower-folda）の道具 rc_common を読み、run の置き場と task_id だけを本契約のものにする。

- 前の契約の材料（OLD_O の特徴・信号・run の記録と重み）は読むだけ（SPEC §1 の凍結源）。書くのは本契約の置き場 O だけ
- 大きな生成物と run の証拠（ExperimentManager の実験フォルダ）は repo の外 O に置く。repo に置くのは集計だけ
- W&B は手元だけに記録する（WANDB_MODE=offline。研究室の外への送信は push・PR・task-report だけ）
- test の動画（04・05・07）は読まない
"""
from __future__ import annotations

import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PREV_TOOLS = ROOT / "experiments/analysis/reclass1_offline_ptower_folda/tools"
sys.path.insert(1, str(PREV_TOOLS))
import rc_common as R  # noqa: E402  前の契約の部品（読むだけ）
from rc_common import C  # noqa: E402

TASK_ID = "T-2026-12-08-remeasure-vlm-reread-joint-arms-folda"
PREV_TASK_ID = R.TASK_ID
OLD_O = R.O                                                    # 前の契約の置き場（読むだけ）
O = Path("/home/ubuntu/slocal2/stage2pilot_store/remeasure_vlm_reread_joint_arms_folda")  # noqa: E741
ANALYSIS = ROOT / "experiments/analysis/remeasure_vlm_reread_joint_arms_folda"
PREV_ANALYSIS = R.ANALYSIS
L_DEFAULT = R.L_DEFAULT
HALVES = R.HALVES
VLM_V0 = OLD_O / "signals/vlm"                                 # 前の版の答えの数値化（前の契約の build）
VLM_V1 = O / "signals/vlm_v1"                                  # 読み直した答えの数値化（本契約）

seed_all = R.seed_all
video_data = R.video_data
class_weights = R.class_weights
phase_eval = R.phase_eval
phase_names = R.phase_names
save_probs = R.save_probs
write_json = R.write_json


def new_run(step, desc, seed, cfg):
    """実験フォルダ（O/runs/phase1/<exp_id>）と W&B（offline）を始める。rc_common.new_run と同じで、置き場と task_id だけが違う。"""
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
