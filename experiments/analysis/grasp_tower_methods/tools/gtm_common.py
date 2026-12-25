"""本契約の道具が共有する部品（T-2026-12-20-hand-seeds-grasp-tower-methods）。標準ライブラリだけに依存する。
bengio では保存先の下の写しから動き、画像と仮想環境は bengio の repo のものを読む。"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path

PROJ = Path(__file__).resolve().parents[4]
TASK = "T-2026-12-20-hand-seeds-grasp-tower-methods"
S = Path("/home/ubuntu/slocal2/stage2pilot_store")
GT = S / "grasp_tower_methods"                  # 本契約の保存先（二台とも同じ）
HMM = S / "hand_mask_methods"                   # 手の塔（前の契約）
OLD = S / "grasp_hand_towers_tool15"            # 今の把持塔（前々の契約。andrew だけに在る）
ANN, SIG, RUNS, CKPT = GT / "ann", GT / "signals", GT / "runs", GT / "ckpt"
REC = PROJ / "experiments/analysis/grasp_tower_methods/records"
FOLD_A = {"train": ["01", "02", "03", "06", "08", "11", "12", "13", "14", "15"], "val": ["09", "10"], "test": ["04", "05", "07"]}
PART_OF = {v: p for p, vs in FOLD_A.items() for v in vs}
HALVES = {"H1": ["01", "06", "11", "12", "15"], "H2": ["02", "03", "08", "13", "14"]}
HALF_OF = {v: h for h, vs in HALVES.items() for v in vs}
H, W = 1080, 1920
LABELS = os.environ.get("GTM_LABELS", "")        # "pre" = 見えている術具すべてを 1 つのクラスにした、mask の形の事前学習（利用者の了承、2026-12-24。教師は gtm_pre.py ann）
LR = LABELS == "lr"                              # 利用者の方針（2026-12-22）: 両手のフレームを外し、左手・右手の 2 クラスで学習する（教師は gtm_lr.py ann）。無ければ今までの 3 クラス
TOWER, N_CLS, RUN = {"lr": ("G2B", 3, "ght15_gtmlr"), "pre": ("T1B", 2, "ght15_gtmpre")}.get(LABELS, ("G3B", 4, "ght15_gtm"))
JST = dt.timezone(dt.timedelta(hours=9))
REF = {"hand_seed42": 0.7395508999578387, "grasp_now": 0.6372107065351752, "grasp_now_handzero": 0.6228188933989277}


def ann_of(extra, part):
    d, n = {"lr": ("lr_", "G2b"), "pre": ("pre_", "T1b")}.get(LABELS, ("", "G3fb"))
    return ANN / f"{d}{'withextra' if extra else 'noextra'}/{n}_{part}.json"


def now():
    return dt.datetime.now(JST).isoformat(timespec="seconds")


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


def video(stem):
    return stem.split("_")[0]


def videos_checked(stems, stage, allow):
    """モデルに通す動画の集合を返す。allow（"train" か "val"）の動画でなければ止まる。"""
    v = sorted({video(s) for s in stems})
    bad = sorted(set(v) - set(FOLD_A[allow]))
    if bad:
        raise RuntimeError(f"{stage}: {allow} でない動画 {bad} が混ざっている")
    return v
