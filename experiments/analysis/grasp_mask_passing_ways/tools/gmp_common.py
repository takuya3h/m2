"""T-2026-12-29-grasp-mask-passing-ways の共通部分。どちらの仮想環境でも動く（標準ライブラリと numpy だけ）。

前の契約（T-2026-12-28-grasp-map-into-detector）の gmd_common.py を読み込んで使う。置き場だけを本契約のものにする。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
M = Path("/home/ubuntu/slocal2/m2")
O0 = M / "experiments/analysis/grasp_map_into_detector"          # 前の契約の道具と記録（読むだけ）
if str(O0 / "tools") not in sys.path:
    sys.path.append(str(O0 / "tools"))
import gmd_common as P  # noqa: E402
from gmd_common import ANN, GRASP_ANN, PART_N, PILOT, SEEDS, SIX, TEST_V, det_images, groups, load, no_test, sha256, video_of, write_json  # noqa: E402, F401

TASK = "T-2026-12-29-grasp-mask-passing-ways"
S0 = P.S                                                          # 前の契約の置き場（読むだけ）
O = M / "experiments/analysis/grasp_mask_passing_ways"
S = PILOT / TASK
DET = M / "experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth"
DET_SHA = "30d199b15201cf3c03954852d8acc6fb58fe5349baef2fd200e877237ff682c4"
BASE_AP = 0.7273450248398429
FOUR = [0, 1, 3, 4]                                               # 5 枚の並び（tool_L, tool_R, tool_B, hand_L, hand_R）のうち使う 4 枚。tool_B は常に 0
EPS = 1e-12                                                       # 2 進の丸めの分。「ちょうどの値は満たした」にするため


def old_run(name):
    """前の契約の run の結果（丸める前の値）。"""
    return load(O0 / f"runs/{name}/t1b_result.json")


def base():
    r = old_run("P4_s42")
    return groups(r["init_per_class_coco_map"]) | {"AP": r["init_mAP"], "per_class": r["init_per_class_coco_map"]}
