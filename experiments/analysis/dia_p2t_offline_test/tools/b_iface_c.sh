#!/usr/bin/env bash
# 完了判定 c の評価を回す（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task B-4）。
#   b_iface_c.sh <型 P2L|P1>   GPU は CUDA_VISIBLE_DEVICES で渡す
# scripts/stage2pilot/pd_eval.py を八次元の設定と作り物の八次元の信号（seed 42 の val）で呼び、学習前（零初期化）と
# 最後の層を乱数にした写し（--perturb）の val の予測を、塔単独の予測と比べる。集計は b_iface_controls.py --part c-collect。
set -euo pipefail
TYPE="$1"
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BODY=${DIA_BODY:-/home/ubuntu/slocal2/m2}
STORE=${DIA_STORE:-/home/ubuntu/slocal2/stage2pilot_store/dia_p2t_offline_test}
case "$TYPE" in P2L) IFACE=clsbias_lin ;; P1) IFACE=film ;; *) exit 2 ;; esac
OUT=$STORE/b_iface; mkdir -p "$OUT"
cd "$BODY"
# shellcheck disable=SC1091
source "$BODY/.venv-relation-detr/bin/activate"
export CUDA_HOME=/usr/local/cuda EGO_BODY=$BODY EGO_ANN_DIR=$BODY/data/annotations/egosurgery_tool_folds/A
SIG=$STORE/b_signals/seed42/pred_val.npz
for kind in init perturb; do
  P=(); [ "$kind" = perturb ] && P=(--perturb)
  python scripts/stage2pilot/pd_eval.py --cfg "$TOOLS/configs/pd_${IFACE}_d8.py" --signal-val "$SIG" "${P[@]}" \
    --ref-preds "$STORE/plain/plain_val_preds.json.gz" --out "$OUT/${TYPE}_${kind}.json" > "$OUT/${TYPE}_${kind}.log" 2>&1
  echo "[b_iface_c] $TYPE $kind rc=$?"
done
