"""完了判定 d の対照: 前の契約の TO 単独の経路（head_train.py、書き換えない）を、run の置き場だけ本契約の置き場の下へ向けて回す。

前の契約の run の記録（凍結源）へ書かないため、rc_common の O と TASK_ID だけを実行時に差し替える。学習の処理は head_train.main のまま。

    .venv/bin/python …/rr_prev_head_train.py --arch TO --lr-scale 3.0 --seed 42
"""
from __future__ import annotations

import sys

import rr_common as RR

import rc_common as R  # 前の契約の部品（head_train が使う同じモジュール）

R.O = RR.O / "controls_prev_path"
R.TASK_ID = RR.TASK_ID
import head_train  # noqa: E402

if __name__ == "__main__":
    sys.argv = ["head_train.py", *sys.argv[1:]]
    head_train.main()
