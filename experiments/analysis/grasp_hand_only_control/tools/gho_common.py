"""T-2026-12-30-grasp-hand-only-control の共通部分。元の契約（gmd_common）と前の契約（gmp_common）を読み込んで使い、置き場だけを本契約のものにする。どちらの仮想環境でも動く。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
M = Path("/home/ubuntu/slocal2/m2")
O1 = M / "experiments/analysis/grasp_mask_passing_ways"          # 前の契約の道具と記録（読むだけ）
if str(O1 / "tools") not in sys.path:
    sys.path.append(str(O1 / "tools"))
import gmp_common as Q  # noqa: E402
from gmp_common import (  # noqa: E402, F401
    ANN, BASE_AP, DET, DET_SHA, EPS, GRASP_ANN, O0, PART_N, PILOT, S0, SEEDS, SIX, TEST_V, base, det_images, groups, load, no_test, old_run, sha256, video_of, write_json)

TASK = "T-2026-12-30-grasp-hand-only-control"
S1 = Q.S                                                          # 前の契約の置き場（読むだけ）
O = M / "experiments/analysis/grasp_hand_only_control"
S = PILOT / TASK
# 条件 → (interface の重み, 採点の記録の名前)。SPEC 3 章の順
CONDS = {"G→P": ("G4", "P"), "Gh→Ph": ("Gh", "Ph"), "Gh→Ph-sh": ("Gh", "Ph-sh"), "Gh→Gh": ("Gh", "Gh"), "G→P(手)": ("G4", "P-hand"), "G→P(術具)": ("G4", "P-tool"), "G→P(左右入替)": ("G4", "P-swap")}
