"""検出塔の checkpoint で val を推論し、予測を保存先に置く（.venv-relation-detr、GPU）。前の契約の eval_dump.py（公式の評価の道具を変えずに動かし、集めた予測を書き出す）をそのまま使う。
    edf_tower.py <名前>      名前は edf_rivals.CKPT の 3 つ"""
import os
import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402
import edf_rivals as R  # noqa: E402

n = sys.argv[1]
C.log_reads("tower_" + n)
R.OWN.mkdir(exist_ok=True)
os.environ.update(EGO_ROOT=str(C.RAW), EGO_ANN_DIR=str(C.ANN0), EVAL_DUMP_PREFIX=str(R.OWN / n), RELDETR_OUTPUT_DIR="/nonexistent-not-written", RELDETR_EVIDENCE_DIR=str(R.OWN))          # EVIDENCE_DIR は終わりの検査の後に足した。無いと third_party の下の epoch_000.json を上書きする
t = C.M / "experiments/analysis/dtower_rerun/tools/eval_dump.py"
sys.argv = [str(t), "--checkpoint", str(R.CKPT[n]), "--split", "val", "--out", str(R.OWN / f"{n}.json")]
sys.path[0] = str(t.parent)
runpy.run_path(str(t), run_name="__main__")
