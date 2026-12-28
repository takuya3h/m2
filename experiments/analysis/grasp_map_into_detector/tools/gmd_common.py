"""T-2026-12-28-grasp-map-into-detector の共通部分。どちらの仮想環境でも動く（標準ライブラリと numpy だけ）。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

TASK = "T-2026-12-28-grasp-map-into-detector"
M = Path("/home/ubuntu/slocal2/m2")
O = M / "experiments/analysis/grasp_map_into_detector"
PILOT = Path("/home/ubuntu/slocal2/stage2pilot_store")
S = PILOT / TASK
ANN = M / "data/annotations/egosurgery_tool_folds/A"
HTS = M / "data/annotations/egosurgery_hts"
GRASP_ANN = PILOT / "grasp_hand_towers_tool15/ann"
GTM = PILOT / "grasp_tower_methods"
TOWER_CKPT = GTM / "ckpt/ght15_gtmlr_G0_seed43_prelowlr/best.pth"
HAND_SIG = {"train": [GTM / "signals/H2_onH1_train", GTM / "signals/H1_onH2_train"], "val": [GTM / "signals/all_val"]}
ZERO_HAND = S / "maps/zero_hand_train"                   # 手の信号が無い train のフレームの、0 の手の channel
CHANNELS = ["tool_L", "tool_R", "tool_B", "hand_L", "hand_R"]          # pd_grasp の並び。tool_B は本契約では常に 0
TEST_V = {"04", "05", "07"}
SIX = ["Syringe", "Bipolar Forceps", "Scalpel", "Scissors", "Raspatory", "Gauze"]
MISSING = "Retractor"                                       # val に注釈が無い
SEEDS = [42, 123, 456]
PART_N = {"train": 9657, "val": 1515}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def load(p):
    return json.loads(Path(p).read_text())


def write_json(p, v, indent=1):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(v, ensure_ascii=False, indent=indent) + "\n")


def video_of(s):
    return Path(str(s)).name.split("_")[0]


def no_test(names):
    v = sorted({video_of(n) for n in names})
    if set(v) & TEST_V:
        raise RuntimeError(f"test の動画が混ざっている: {sorted(set(v) & TEST_V)}")
    return v


def det_images(part):
    """検出の注釈の画像（id の並び）。"""
    ims = sorted(load(ANN / f"instances_{part}.json")["images"], key=lambda i: i["id"])
    no_test(i["file_name"] for i in ims)
    assert len(ims) == PART_N[part]
    return [{**i, "stem": Path(i["file_name"]).stem} for i in ims]


def groups(per_class):
    """クラスごとの AP → 6 クラス・ほかの 8 クラス・Gauze を除いた 5 クラスの平均。"""
    v = {k: x for k, x in per_class.items() if x is not None and not np.isnan(x)}
    rest = [k for k in v if k not in SIX and k != MISSING]
    assert len(rest) == 8 and set(SIX) <= set(v), sorted(v)
    return {"six": float(np.mean([v[c] for c in SIX])), "rest8": float(np.mean([v[c] for c in rest])),
            "five": float(np.mean([v[c] for c in SIX if c != "Gauze"]))}
