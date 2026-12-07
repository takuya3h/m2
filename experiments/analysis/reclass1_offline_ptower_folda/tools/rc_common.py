"""共通の部品（非公式 T-2026-12-07-reclass1-offline-ptower-folda）。本体の .venv。

- 大きな生成物と run の証拠（ExperimentManager の実験フォルダ）は repo の外 O に置く。契約の allow_write は
  experiments/analysis/reclass1_offline_ptower_folda/ だけで、experiments/phase1/ を含まないため
- W&B は手元だけに記録する（WANDB_MODE=offline。SPEC §1）
- test の動画（04・05・07）は読まない。読んだ動画の集合を記録し、test が混ざれば止まる
"""
from __future__ import annotations

import os
import random
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from stage2pilot import common as C  # noqa: E402

TASK_ID = "T-2026-12-07-reclass1-offline-ptower-folda"
O = Path("/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda")  # noqa: E741
ANALYSIS = ROOT / "experiments/analysis/reclass1_offline_ptower_folda"
L_DEFAULT = 50                      # 現行の時間ヘッドの学習設定の schedule の終点（epochs 50、warmup 2 ＋ cosine 48）
HALVES = {"H1": ["01", "06", "11", "12", "15"], "H2": ["02", "03", "08", "13", "14"]}   # 検出塔の交差適合の二分割
PHASE_NAMES = None


def phase_names():
    global PHASE_NAMES
    if PHASE_NAMES is None:
        PHASE_NAMES = C.phase_names()
    return PHASE_NAMES


def seed_all(seed: int):
    import stage1_ptower as base
    base.deterministic(seed)            # random・numpy・torch の seed と決定性の設定（工程塔の学習と同じ）
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def video_data(part, feats, device="cuda"):
    """動画ごとの (動画, フレーム名, 特徴 (T, 2048), 正解 (T,))。工程塔の学習と同じ並び。"""
    split = C.fold_a()
    vids = C.assert_no_test(split[part], f"rc/{part}")
    out = []
    for video, frames, labels in C.phase_sequences(split[part]):
        x = torch.from_numpy(np.stack([feats[f] for f in frames])).to(device)
        out.append((video, frames, x, torch.from_numpy(labels).to(device)))
    return vids, out


def class_weights(train):
    n = len(phase_names())
    counts = np.bincount(np.concatenate([d[3].cpu().numpy() for d in train]), minlength=n)
    w = np.divide(1.0, counts, out=np.zeros(len(counts)), where=counts > 0)
    return w / w[w > 0].mean(), counts


def phase_eval(pred_by_video, y_by_video):
    """SPEC §2.1: val の動画の予測をまとめて一回計算し、val の正解に在る工程だけで平均（PhaseEvaluator と同じ）。"""
    from egosurgery.metrics.phase import PhaseEvaluator
    names = phase_names()
    ev = PhaseEvaluator(num_classes=len(names), class_names=names)
    per_video = {}
    for v in pred_by_video:
        ev.update(pred_by_video[v], y_by_video[v], video_id=v)
        one = PhaseEvaluator(num_classes=len(names), class_names=names)
        one.update(pred_by_video[v], y_by_video[v], video_id=v)
        r = one.compute()
        per_video[v] = {"phase_jaccard": r["phase_jaccard"], "phase_accuracy": r["phase_accuracy"]}
    r = ev.compute()
    return {"phase_jaccard": r["phase_jaccard"], "phase_accuracy": r["phase_accuracy"],
            "phase_macro_f1": r["phase_macro_f1"], "phase_per_class_jaccard": r["phase_per_class_jaccard"],
            "per_video": per_video}


def new_run(step, desc, seed, cfg):
    """実験フォルダ（O/runs/phase1/<exp_id>）と W&B（offline）を始める。"""
    from egosurgery.utils import tracking
    from egosurgery.utils.experiment_manager import ExperimentManager
    os.environ["WANDB_MODE"] = "offline"
    os.environ.setdefault("WANDB_DIR", str(O / "wandb"))
    (O / "wandb").mkdir(parents=True, exist_ok=True)
    manager = ExperimentManager(O / "runs", "phase1", step, desc, seed)
    for attempt in range(20):                   # 並行に起動した run の採番の衝突だけをやり直す
        try:
            manager.setup({**cfg, "task_id": TASK_ID, "unofficial": f"非公式（{TASK_ID}）"})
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


def save_probs(path, probs):
    np.savez(path, **{v: np.asarray(p, np.float32) for v, p in probs.items()})
    return C.sha256(path)


def write_json(path, value):
    C.write_json(path, value)
