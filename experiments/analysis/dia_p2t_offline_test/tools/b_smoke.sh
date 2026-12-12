#!/usr/bin/env bash
# 完了判定 b の試走（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task B-4）。
#
#   b_smoke.sh <ラベル> [train_t1b.py に足す引数 ...]
#
# 過去の設定（scripts/stage2pilot/run_pd_fix.sh の P2L pred_noCF の smoke と同じ引数: 1 epoch・6 step・val 20 枚、
# 九次元の信号は前回の置き場から読むだけ）で scripts/train_t1b.py を一本回す。run_pd_fix.sh は run の置き場を
# repo の experiments/phase1 に作るので使わず、同じ引数を直接渡し、置き場を repo の外（$STORE/b_smoke/<ラベル>）にする。
# 直す前と直した後で同じラベルの規則で回し、b_default_path.py が値を突き合わせる。GPU は CUDA_VISIBLE_DEVICES で渡す。
set -euo pipefail
LABEL="$1"; shift
BODY=${DIA_BODY:-/home/ubuntu/slocal2/m2}
STORE=${DIA_STORE:-/home/ubuntu/slocal2/stage2pilot_store/dia_p2t_offline_test}
OLD=/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-18-stage2-pilot-folda/signals/final
WORK=$STORE/b_smoke/$LABEL
[ -e "$WORK" ] && { echo "既に在る: $WORK" >&2; exit 4; }
mkdir -p "$WORK"
cd "$BODY"
# shellcheck disable=SC1091
source "$BODY/.venv-relation-detr/bin/activate"
export CUDA_HOME=/usr/local/cuda
export EGO_BODY=$BODY
export EGO_ROOT=$BODY/data/raw/ego
export EGO_ANN_DIR=$BODY/data/annotations/egosurgery_tool_folds/A
export T1B_MODEL_CFG=$BODY/configs/stage2pilot/pd_clsbias_lin_d9.py
export T1B_WORK_DIR=$WORK/run
set +e
python scripts/train_t1b.py --seed 42 --trainable film --task-id T-2026-12-09-dia-p2t-offline-test-andrew \
  --run-name "b_smoke_$LABEL" \
  --det-ckpt "$BODY/experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth" \
  --signal-train "$OLD/P0_train.npz" --signal-val "$OLD/P0_val.npz" \
  --epochs 1 --fixed-epochs --amp bf16 --smoke \
  --ckpt-dir "$WORK/ckpt" --save-trainable-only --print-freq 500 "$@" > "$WORK/train.log" 2>&1
RC=$?
echo "$RC" > "$WORK/exit_code.txt"
echo "[b_smoke] $LABEL rc=$RC"
exit $RC
