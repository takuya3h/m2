"""追加 A-1 の材料: 2 クラスの把持塔（ght15_gtmlr_G0_seed*_lowlr）で val 1,515 フレームの推論だけを行う（学習しない）。本体の .venv。

12-20 の契約の gtm_tower（モデルの組み立て）と、12-15 の契約の ght15_tower.cmd_infer（保存の形）を、読み込んで使う。
保存済みの予測は、両手のフレームを外した val 1,338 フレームの分しか無いため、全フレームに当て直す。手の情報は 12-20 の契約の val の信号（all_val）。

    GTM_LABELS=lr PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=0 .venv/bin/python …/a_infer.py --name seed42 --ckpt <best.pth>
"""
import argparse
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "experiments/analysis/grasp_tower_methods/tools"))
assert os.environ.get("GTM_LABELS") == "lr"
import gtm_conds as K  # noqa: E402
import gtm_tower as T  # noqa: E402

TASK = "T-2026-12-25-gt-holder-det-rescore"
OUT = Path("/home/ubuntu/slocal2/stage2pilot_store/gt_holder_det_rescore/grasp_val")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    cond = K.resolve("G0", None)
    T.setup(cond)
    T.G.TASK = TASK
    n = argparse.Namespace(tower=T.C.TOWER, arch="cnxl", ckpt=a.ckpt, g="all", part="val", videos="09,10", hand_src=T.hands(cond)[1], hand_out=False,
                           out=str(OUT / a.name), workers=6, limit=a.limit)
    assert T.C.TOWER == "G2B" and not Path(n.out + ".npz").exists()
    T.G.cmd_infer(n)
