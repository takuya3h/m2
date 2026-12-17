#!/usr/bin/env bash
# 工程塔から検出塔へ渡す腕の run を一本起こす（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、SPEC 2.3 節、Task D）。
#
#   run_arm.sh <型> <腕> <seed> [smoke]
#     型:   P2L（clsbias_lin）か P1（film）。学習範囲は W1（界面だけ。--trainable film）
#     腕:   empty（--zero-ctx）、pred_noCF、pred_CF、shuffle、gt（正解の工程の one-hot。契約の修正 4。$DIA_GT_DIR の gt_{train,val}.npz）
#     seed: interface の seed。送り手の工程塔の seed と同じ番号の信号を使う
#     smoke を付けると 1 epoch・6 step・val 20 枚の試走（run 名に _smoke）
#     dup を付けると同じ設定をもう一本（run 名に _dup）。並べ方を揃えるための相方で、結果には使わない
#   GPU は CUDA_VISIBLE_DEVICES で渡す。
#
# 学習設定は過去の測定（scripts/stage2pilot/run_pd_fix.sh）と同じ: 4 epoch を止めずに学ぶ（--fixed-epochs。学習率は一定）、
# 学習の順伝播は bf16、評価は単精度、増強と batch は train_t1b.py の既定。変えるのは信号（八次元）、seed、epoch の選び方だけ。
# epoch の選び方のために、学習前と各 epoch の界面の重み（--save-trainable-each-epoch）と val の予測（--save-predictions-all）を
# 全て残す。選ぶのは select_epoch.py（val の overall mAP が最良。学習前を含む。同点は早い方）。train_t1b.py の best_t1b.pth と
# metrics.json は --fixed-epochs により最後の epoch の状態で、本契約の結果には使わない。
#
# 経路（ホストごとに環境変数で差し替える。対の契約の P1 もこの道具を使う）:
#   DIA_BODY     データ・仮想環境・third_party/Relation-DETR・検出塔の重みを読む repo（既定 /home/ubuntu/slocal2/m2）
#   DIA_STORE    run の置き場（repo の外。既定 /home/ubuntu/slocal2/stage2pilot_store/dia_p2t_offline_test）
#   DIA_SIG_DIR  信号の置き場（既定 $DIA_STORE/signals）。seed<seed>/ の下に次の名前で置く（npz の frame_ids と x）:
#                pred_train.npz pred_val.npz pred_test.npz cf_train.npz shuffle_train.npz shuffle_val.npz shuffle_test.npz
#   DIA_DET_CKPT 検出塔の重み（既定 $DIA_BODY/experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth）
#   DIA_TASK_ID  config.yaml に書く task_id（既定 本契約）
#   DIA_DIM      信号の次元（既定 8。9 は過去の九次元の信号で対照を取るときだけ）
#   DIA_EPOCHS   学習の長さ（既定 4。契約の修正 2026-12-09 の延長は 8。4 以外は run 名に _ep<長さ> を付ける）
#   DIA_LR       interface の学習率の水準（契約の修正 2。既定 x1 = train_t1b.py の --film-lr の既定値 5e-4。
#                d10 d3 x3 x10 x30 x100 は 1/10 1/3 3 10 30 100 倍。x1 以外は run 名に _lr<水準> を付け、--film-lr を渡す。
#                値は common.py の LR_VALUE と同じ文字列。lr_select.py check-lr が config.yaml の film_lr と計画の値を照合する）
#   DIA_TRAINABLE 学習範囲（契約の修正 4。既定 film = W1 で、今の挙動）。w2 は interface と decoder の最後の層とそのクラスと枠のヘッド
#                （train_t1b.py --trainable w2）。w2 の run 名には _w2_dlr<DIA_DET_LR> を付ける
#   DIA_DET_LR   検出塔の側の学習率の水準（契約の修正 4。W2 だけ。既定 x1 = train_t1b.py の --lr の既定値 1e-4）。
#                d30 d10 d3 x3 は 1/30 1/10 1/3 3 倍で、--lr に渡す。値は common.py の DET_LR_VALUE と同じ文字列
#   DIA_GT_DIR   正解の信号の置き場（既定 $DIA_STORE/signals/gt。gt_signals.py make が書く）
set -euo pipefail
TYPE="$1"; ARM="$2"; SEED="$3"; MODE="${4:-}"
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BODY=${DIA_BODY:-/home/ubuntu/slocal2/m2}
STORE=${DIA_STORE:-/home/ubuntu/slocal2/stage2pilot_store/dia_p2t_offline_test}
SIG=${DIA_SIG_DIR:-$STORE/signals}/seed$SEED
DET=${DIA_DET_CKPT:-$BODY/experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth}
TASK=${DIA_TASK_ID:-T-2026-12-09-dia-p2t-offline-test-andrew}
DIM=${DIA_DIM:-8}
EPOCHS=${DIA_EPOCHS:-4}
LR=${DIA_LR:-x1}
TRAINABLE=${DIA_TRAINABLE:-film}
DET_LR=${DIA_DET_LR:-x1}
GT=${DIA_GT_DIR:-$STORE/signals/gt}
case "$TRAINABLE" in film|w2) ;; *) echo "学習範囲が不明: $TRAINABLE" >&2; exit 2 ;; esac
case "$DET_LR" in
  x1)  DLR_VAL="" ;;
  d30) DLR_VAL=3.3333333333333333e-06 ;;
  d10) DLR_VAL=1e-05 ;;
  d3)  DLR_VAL=3.3333333333333335e-05 ;;
  x3)  DLR_VAL=0.00030000000000000003 ;;
  *) echo "検出塔の側の学習率の水準が不明: $DET_LR" >&2; exit 2 ;;
esac
[ "$TRAINABLE" = w2 ] || [ "$DET_LR" = x1 ] || { echo "検出塔の側の学習率の水準は W2 だけ" >&2; exit 2; }
case "$LR" in
  x1)   FILM_LR="" ;;
  d10)  FILM_LR=5e-05 ;;
  d3)   FILM_LR=0.00016666666666666666 ;;
  x3)   FILM_LR=0.0015 ;;
  x10)  FILM_LR=0.005 ;;
  x30)  FILM_LR=0.015 ;;
  x100) FILM_LR=0.05 ;;
  *) echo "学習率の水準が不明: $LR" >&2; exit 2 ;;
esac

case "$TYPE" in
  P2L) IFACE=clsbias_lin ;;
  P1)  IFACE=film ;;
  *) echo "型が不明: $TYPE" >&2; exit 2 ;;
esac
case "$SEED" in 42|123|456) ;; *) echo "seed が不明: $SEED" >&2; exit 2 ;; esac
ZERO=()
case "$ARM" in
  empty)     TR=$SIG/pred_train.npz;    VA=$SIG/pred_val.npz; ZERO=(--zero-ctx) ;;
  pred_noCF) TR=$SIG/pred_train.npz;    VA=$SIG/pred_val.npz ;;
  pred_CF)   TR=$SIG/cf_train.npz;      VA=$SIG/pred_val.npz ;;
  shuffle)   TR=$SIG/shuffle_train.npz; VA=$SIG/shuffle_val.npz ;;
  gt)        TR=$GT/gt_train.npz;       VA=$GT/gt_val.npz ;;
  *) echo "腕が不明: $ARM" >&2; exit 2 ;;
esac
for f in "$TR" "$VA" "$DET"; do [ -f "$f" ] || { echo "無い: $f" >&2; exit 3; }; done
if [ "$DIM" = 8 ]; then
  CFG=$TOOLS/configs/pd_${IFACE}_d8.py
else
  CFG=$BODY/configs/stage2pilot/pd_${IFACE}_d${DIM}.py
fi
[ -f "$CFG" ] || { echo "設定が無い: $CFG" >&2; exit 3; }

EPSUF=""; [ "$EPOCHS" = 4 ] || EPSUF="_ep$EPOCHS"
case "$MODE" in ""|smoke|dup) ;; *) echo "mode が不明: $MODE" >&2; exit 2 ;; esac
LRSUF=""; [ "$LR" = x1 ] || LRSUF="_lr$LR"
W2SUF=""; [ "$TRAINABLE" = w2 ] && W2SUF="_w2_dlr$DET_LR"
RUN="dia_${TYPE}_${ARM}_seed${SEED}${EPSUF}${LRSUF}${W2SUF}${MODE:+_$MODE}"
OUT=$STORE/runs/$RUN
[ -e "$OUT" ] && { echo "既に在る: $OUT" >&2; exit 4; }
EXTRA=(--epochs "$EPOCHS" --fixed-epochs --amp bf16)
[ "$MODE" = smoke ] && EXTRA=(--epochs 1 --fixed-epochs --amp bf16 --smoke)
[ -n "$FILM_LR" ] && EXTRA+=(--film-lr "$FILM_LR")
[ -n "$DLR_VAL" ] && EXTRA+=(--lr "$DLR_VAL")

mkdir -p "$OUT"
cd "$BODY"
# shellcheck disable=SC1091
source "$BODY/.venv-relation-detr/bin/activate"
export CUDA_HOME=/usr/local/cuda
export EGO_BODY=$BODY
export EGO_ROOT=$BODY/data/raw/ego
export EGO_ANN_DIR=$BODY/data/annotations/egosurgery_tool_folds/A
export T1B_MODEL_CFG=$CFG
export T1B_WORK_DIR=$OUT/work
{
  echo "type=$TYPE iface=$IFACE arm=$ARM seed=$SEED dim=$DIM epochs=$EPOCHS lr=$LR film_lr=${FILM_LR:-default} mode=${MODE:-full}"
  echo "trainable=$TRAINABLE det_lr=$DET_LR det_lr_value=${DLR_VAL:-default}"
  echo "signal_train=$TR"; echo "signal_val=$VA"; echo "det_ckpt=$DET"; echo "cfg=$CFG"
  echo "CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-}"
  echo "tools_commit=$(git -C "$TOOLS" rev-parse HEAD 2>/dev/null || echo UNKNOWN)"
  echo "train_t1b_sha256=$(sha256sum "$BODY/scripts/train_t1b.py" | cut -d' ' -f1)"
} > "$OUT/args.txt"
date '+%Y-%m-%d %H:%M:%S %Z' > "$OUT/start.txt"
nvidia-smi --query-compute-apps=pid,used_memory,gpu_uuid --format=csv > "$OUT/gpu_at_start.txt" 2>&1 || true
set +e
(cd "$BODY/third_party/Relation-DETR" && python -c "import torch, models.bricks.ms_deform_attn as m; print('[env] torch', torch.__version__, 'cuda', torch.cuda.is_available(), 'ms_deform_attn_ext', m._C is not None, 'device', torch.cuda.get_device_name(0))") \
  > "$OUT/env_check.txt" 2>&1
python scripts/train_t1b.py --seed "$SEED" --trainable "$TRAINABLE" --task-id "$TASK" --run-name "$RUN" \
  --det-ckpt "$DET" --signal-train "$TR" --signal-val "$VA" "${ZERO[@]}" "${EXTRA[@]}" \
  --ckpt-dir "$OUT/ckpt" --save-trainable-only --save-trainable-each-epoch --save-predictions-all \
  --print-freq 500 > "$OUT/train.log" 2>&1
RC=$?
set -e
date '+%Y-%m-%d %H:%M:%S %Z' > "$OUT/end.txt"
echo "$RC" > "$OUT/exit_code.txt"
echo "[run_arm] $RUN rc=$RC"
exit $RC
