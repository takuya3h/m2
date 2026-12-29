"""段階 0a: 前の interface の重み（正解の地図で学習。seed 42）に地図の見取りを入れて val を採点する。scripts/grasppilot/pd_grasp_eval.py を変えずに動かす（.venv-relation-detr、GPU）。
見取りの経路では使われない HTS の索引だけを空の代わりにする（t_run.py と同じ）。引数は pd_grasp_eval.py と同じ。"""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_reads  # noqa: E402

gmd_reads.install("s0a")
sys.path.insert(0, os.environ.get("GMD_M", "/home/ubuntu/slocal2/m2") + "/scripts")
import grasppilot.pd_grasp_eval as E  # noqa: E402

E.G.HTSIndex = type("NoIndex", (), {"__init__": lambda self, parts=(): None})
E.main()
