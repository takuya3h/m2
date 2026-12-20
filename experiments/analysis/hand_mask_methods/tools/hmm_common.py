"""本契約の道具が共有する部品（T-2026-12-18-hand-mask-methods-two-hosts）。標準ライブラリと numpy だけに依存する
（本体の .venv と、候補ごとの仮想環境の両方で読み込む）。bengio では保存先の下の写しから動き、data は bengio の repo のものを読む。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

PROJ = Path(__file__).resolve().parents[4]
REPO = Path("/home/ubuntu/slocal2/m2")          # データと仮想環境の置き場（二台とも同じ）
TASK = "T-2026-12-18-hand-mask-methods-two-hosts"
S = Path("/home/ubuntu/slocal2/stage2pilot_store")
P = S / "hand_mask_methods"
ANN = P / "ann"
REC = PROJ / "experiments/analysis/hand_mask_methods/records"
TEST_VIDEOS = {"04", "05", "07"}
FOLD_A = {"train": ["01", "02", "03", "06", "08", "11", "12", "13", "14", "15"], "val": ["09", "10"], "test": ["04", "05", "07"]}
PART_OF = {v: p for p, vs in FOLD_A.items() for v in vs}
W, H = 1920, 1080
HANDS = {1: "First Person's Left Hand", 2: "First Person's Right Hand", 3: "Other Person's Left Hand", 4: "Other Person's Right Hand"}
HANDS_JA = {1: "自分の左手", 2: "自分の右手", 3: "他者の左手", 4: "他者の右手"}
DET_NAMES = ["own_left", "own_right", "other_left", "other_right"]
SWAP_LR = {1: 2, 2: 1, 3: 4, 4: 3}
BASELINE = 0.6777540176968195
SEED = 42


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def write_json(p, v, indent=1):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(v, ensure_ascii=False, indent=indent, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)) + "\n")


def stem(fn):
    return Path(fn).stem


def video(s):
    return s.split("_")[0]


def videos_checked(stems, stage, allow):
    """モデルに通す動画の集合を返す。allow（"train" か "val"）の動画でなければ止まる。"""
    v = sorted({video(s) for s in stems})
    bad = sorted(set(v) - set(FOLD_A[allow]))
    if bad:
        raise RuntimeError(f"{stage}: {allow} でない動画 {bad} が混ざっている")
    return v
