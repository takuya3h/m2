"""本契約の道具が共有する部品（T-2026-12-18-hand-merge-fix-and-detector-prep）。標準ライブラリだけに依存する
（本体の .venv と、モデルごとの仮想環境の両方で読み込む）。読み取りだけ。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

PROJ = Path(__file__).resolve().parents[4]
TASK = "T-2026-12-18-hand-merge-fix-and-detector-prep"
S = Path("/home/ubuntu/slocal2/stage2pilot_store")
P = S / "hand_detector_prep"
OUT = PROJ / "experiments/analysis/hand_detector_prep"
REC = OUT / "records"
ANN = PROJ / "data/annotations"
TOOL = ANN / "egosurgery_tool"
TOOL_HAND = ANN / "egosurgery_tool_hand"
HTS = ANN / "egosurgery_hts"
RAW_EGO = PROJ / "data/raw/ego"
TEST_VIDEOS = {"04", "05", "07"}
FOLD_A = {"train": ["01", "02", "03", "06", "08", "11", "12", "13", "14", "15"], "val": ["09", "10"], "test": ["04", "05", "07"]}
PART_OF = {v: p for p, vs in FOLD_A.items() for v in vs}
W, H = 1920, 1080
HANDS = {1: "自分の左手", 2: "自分の右手", 3: "他者の左手", 4: "他者の右手"}      # 手だけの注釈の category_id（Own/Other hands left/right）
SWAP_LR = {1: 2, 2: 1, 3: 4, 4: 3}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def write_json(p, v):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(v, ensure_ascii=False, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)) + "\n")


def rel(p):
    try:
        return Path(p).relative_to(PROJ).as_posix()
    except ValueError:
        return str(p)


def stem(fn):
    return Path(fn).stem


def video(s):
    return s.split("_")[0]


def clip(s):
    return "_".join(s.split("_")[:2])


def videos_checked(stems, stage):
    """モデルに通す動画の集合を返す。test の動画が混ざれば止まる（完了判定 m）。"""
    v = sorted({video(s) for s in stems})
    bad = sorted(set(v) & TEST_VIDEOS)
    if bad:
        raise RuntimeError(f"{stage}: test の動画 {bad} が混ざっている")
    return v
