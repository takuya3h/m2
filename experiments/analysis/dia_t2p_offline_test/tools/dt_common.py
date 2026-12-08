"""共通の部品（T-2026-12-09-dia-t2p-offline-test-bengio）。本体の .venv。

- 大きな生成物と run の証拠（ExperimentManager の実験フォルダ）は repo の外 O に置く（SPEC §1、Task A-4）
- W&B は手元だけに記録する（WANDB_MODE=offline）
- 工程塔の出力は八工程（disinfection を外す。SPEC §2.1）。disinfection のフレームは列に残し、交差エントロピーに入れない
- test（04・05・07）は学習と選定の経路では読まない。test を読むのは二つの経路だけ:
    material  test の材料（特徴・信号）を作る。正解は読まない（frames_only）
    score     test の採点。選定の記録と（腕なら）w の記録を確かめてから（score_gate.py が鍵を渡す）
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from stage2pilot import common as C  # noqa: E402

TASK_ID = "T-2026-12-09-dia-t2p-offline-test-bengio"
S = Path("/home/ubuntu/slocal2/stage2pilot_store")
O = S / "dia_t2p_offline_test"  # noqa: E741
ANALYSIS = ROOT / "experiments/analysis/dia_t2p_offline_test"
F18 = S / "T-2026-10-18-stage2-pilot-folda/signals"
SHUF = S / "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle"
SPLIT_JSON = ROOT / "experiments/analysis/stage2_pilot_folda/crossfit/split.json"
PT_CACHE = C.PT_CACHE                                   # 確定の工程塔の backbone の特徴（train・val・test の 15,437 行）
HALF_CACHE = {h: O / f"inputs/cf_ptower/{h}/all_gap.npz" for h in ("H1", "H2")}   # andrew から写した半分の backbone の特徴

SEEDS = (42, 123, 456)
L = 50                                                  # 長さ固定、早期打ち切りなし（SPEC §2.4・§2.5）
MULTS = (1 / 3, 1.0, 3.0, 10.0, 30.0)                   # SPEC §2.6
EXTRA = {1 / 3: 1 / 10, 30.0: 100.0}                    # 端が採られたら外側に一水準（一度だけ）
BASE_LR = 5e-4                                          # 工程塔単独（12-07 の本体の手順）、界面（dp_train.STOP）、受け取り手（dp_train.RECEIVER）
WD, WARMUP, SMOOTH = 0.01, 2, 0.3
IGNORE = -100
DROP = "disinfection"
TEST_KEY = "score-after-selection"                       # score_gate.py だけが渡す


def mult_tag(m: float) -> str:
    """倍率の名前（1/3 → 0.333、1/10 → 0.1）。小数第三位までで一意。"""
    return f"{m:.3g}"


def phase9() -> list[str]:
    return C.phase_names()


def phase8() -> list[str]:
    return [p for p in phase9() if p != DROP]


def map98() -> np.ndarray:
    """九工程の番号 → 八工程の番号。disinfection は IGNORE。"""
    p8 = phase8()
    return np.array([p8.index(p) if p != DROP else IGNORE for p in phase9()], np.int64)


def fold() -> dict[str, list[str]]:
    return C.fold_a()


def halves() -> dict[str, list[str]]:
    ch = json.loads(SPLIT_JSON.read_text())["chosen"]
    return {"H1": list(ch["H1"]), "H2": list(ch["H2"])}


def _manifest(part):
    return json.loads((C.MANIFEST_DIR / f"{part}.json").read_text())["clips"]


def sequences(videos, *, allow_test=None, frames_only=False):
    """動画ごとの (動画, フレーム名, 九工程の正解)。並びは工程塔の学習（C.phase_sequences）と同じ。

    test の動画を含むときは allow_test に "material"（正解を返さない）か TEST_KEY（採点）を渡す。
    """
    videos = list(videos)
    has_test = bool(set(videos) & C.TEST_VIDEOS)
    if has_test and allow_test not in ("material", TEST_KEY):
        raise RuntimeError(f"test の動画 {sorted(set(videos) & C.TEST_VIDEOS)} を許可なしに読もうとした")
    if has_test and allow_test == "material" and not frames_only:
        raise RuntimeError("material の経路は test の正解を読まない（frames_only=True）")
    parts = ["train", "val"] + (["test"] if has_test else [])
    clips = [c for p in parts for c in _manifest(p)]
    out = []
    for video in videos:
        sel = sorted((c for c in clips if c["video"] == video), key=lambda c: int(c["clip_id"].split("_")[1]))
        if not sel:
            raise ValueError(f"動画 {video} がマニフェストに無い")
        frames = [f["frame"] for c in sel for f in c["frames"]]
        labels = None if frames_only else np.array([f["label"] for c in sel for f in c["frames"]], np.int64)
        out.append((video, frames, labels))
    return out


def load_features(cache, videos, *, allow_test=None):
    """特徴キャッシュから、指定の動画のフレームだけをフレーム名で引ける形にする。"""
    videos = set(videos)
    if videos & C.TEST_VIDEOS and allow_test not in ("material", TEST_KEY):
        raise RuntimeError("test の特徴を許可なしに読もうとした")
    with np.load(cache) as d:
        ids = [str(x) for x in d["frame_ids"]]
        keep = [i for i, f in enumerate(ids) if C.video_of(f) in videos]
        feats = d["features"][keep]
    return {ids[i]: feats[j] for j, i in enumerate(keep)}


def video_tensors(seqs, feats, device="cuda"):
    """(動画, フレーム名, 特徴 (T, 2048), 八工程の正解 (T,) か None)。disinfection は IGNORE。"""
    import torch
    m = map98()
    out = []
    for video, frames, labels in seqs:
        x = torch.from_numpy(np.stack([feats[f] for f in frames])).to(device)
        y = None if labels is None else torch.from_numpy(m[labels]).to(device)
        out.append((video, frames, x, y))
    return out


def class_weights8(train):
    """train の八工程の逆頻度（IGNORE を数えない）。12-07 の rc_common.class_weights と同じ式。"""
    ys = np.concatenate([d[3].cpu().numpy() for d in train])
    ys = ys[ys != IGNORE]
    counts = np.bincount(ys, minlength=len(phase8()))
    w = np.divide(1.0, counts, out=np.zeros(len(counts)), where=counts > 0)
    return w / w[w > 0].mean(), counts


def seed_all(seed: int):
    import torch

    import stage1_ptower as base
    base.deterministic(seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def sha256(path) -> str:
    return C.sha256(path)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def write_json(path, value):
    C.write_json(path, value)


def read_json(path):
    return json.loads(Path(path).read_text())


def save_probs(path, probs):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, **{v: np.asarray(p, np.float32) for v, p in probs.items()})
    return C.sha256(path)


def new_run(step, desc, seed, cfg):
    """実験フォルダ（O/runs/phase1/<exp_id>）と W&B（offline）を始める。"""
    from egosurgery.utils import tracking
    from egosurgery.utils.experiment_manager import ExperimentManager
    os.environ["WANDB_MODE"] = "offline"
    os.environ.setdefault("WANDB_DIR", str(O / "wandb"))
    (O / "wandb").mkdir(parents=True, exist_ok=True)
    manager = ExperimentManager(O / "runs", "phase1", step, desc, seed)
    import time
    for _ in range(40):                                 # 並行に起動した run の採番の衝突だけをやり直す
        try:
            manager.setup({**cfg, "task_id": TASK_ID})
            break
        except FileExistsError:
            time.sleep(1.0 + random.random())
    else:
        raise RuntimeError("実験フォルダを採番できない")
    run = tracking.init(manager.exp_id, config=cfg, group=TASK_ID, job_type=step, exp_dir=manager.exp_dir)
    if run is None:
        raise RuntimeError("W&B tracking could not start; no experiment executed（source scripts/load_env.sh を忘れていないか）")
    return manager, tracking


def git_head() -> str:
    import subprocess
    return subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
