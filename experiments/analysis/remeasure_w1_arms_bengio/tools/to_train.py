"""TO 単独の学習（非公式 T-2026-12-08-remeasure-w1-arms-bengio、SPEC §2.2）。本体の .venv。

前の契約（andrew）と同じ構成と学習設定にするため、前の契約の head_train.py の main をそのまま呼ぶ
（TeCNO(causal=False)、L 50、AdamW 5e-4 × 倍率・wd 0.01、LinearLR 0.5→1（2 epoch）の後に cosine、平滑化 0.3、
長さ固定・早期打ち切りなし、val の macro Jaccard が最良の epoch を選ぶ）。違いは run の置き場と task_id だけで、
rc_common.new_run を本契約の rw_common.new_run（置き場 O、step rw_to）に差し替えて呼ぶ。

    .venv/bin/python …/to_train.py --lr-scale 3 --seed 42 [--epochs 50]
"""
from __future__ import annotations

import sys

import rw_common as W

import head_train as H  # noqa: E402  前の契約の道具（rw_common が経路を通す）

W.R.new_run = lambda step, desc, seed, cfg: W.new_run("rw_to", desc, seed, cfg)
W.R.TASK_ID = W.TASK_ID          # notes.md の表記だけに使われる


if __name__ == "__main__":
    if "--arch" in sys.argv:
        raise SystemExit("--arch は渡さない（TO に固定）")
    sys.argv[1:1] = ["--arch", "TO"]
    H.main()
