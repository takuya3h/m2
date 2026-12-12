#!/usr/bin/env bash
# 本契約の包む道具（spec.yaml meta.amendments 2026-12-10 の修正 4。P1 の W2）。run_arm_lr.sh との差は、この行（説明）、
# 学習範囲を W2 にする（--trainable w2）、検出塔の側の学習率 DIA_DET_LR（train_t1b.py の --lr）と長さ DIA_EPOCHS を必ず受け取る、
# 正解の腕 gt（DIA_GT_DIR の gt_train.npz・gt_val.npz）を足す、run の名前を dia_P1W2_* にする、args.txt に det_lr・trainable・epochs を書く、の六つだけ。
# interface の学習率は DIA_FILM_LR（1 倍 = 5e-4）。置き場は DIA_STORE で水準ごとに分ける（p1_w2.py が渡す）
# 工程塔から検出塔へ渡す腕の run を一本起こす（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、SPEC 2.3 節、Task D）。
#
#   run_arm.sh <型> <腕> <seed> [smoke]
#     型:   P2L（clsbias_lin）か P1（film）。学習範囲は W1（界面だけ。--trainable film）
#     腕:   empty（--zero-ctx）、pred_noCF、pred_CF、shuffle
#     seed: interface の seed。送り手の工程塔の seed と同じ番号の信号を使う
#     smoke を付けると 1 epoch・6 step・val 20 枚の試走（run 名に _smoke）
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
set -euo pipefail
TYPE="$1"; ARM="$2"; SEED="$3"; MODE="${4:-}"
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")/../p1_tools" && pwd)"
BODY=${DIA_BODY:-/home/ubuntu/slocal2/m2}
STORE=${DIA_STORE:-/home/ubuntu/slocal2/stage2pilot_store/dia_p2t_offline_test}
SIG=${DIA_SIG_DIR:-$STORE/signals}/seed$SEED
DET=${DIA_DET_CKPT:-$BODY/experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth}
TASK=${DIA_TASK_ID:-T-2026-12-09-dia-p2t-offline-test-andrew}
DIM=${DIA_DIM:-8}
FILM_LR=${DIA_FILM_LR:?DIA_FILM_LR（界面の学習率）を渡す}
DET_LR=${DIA_DET_LR:?DIA_DET_LR（検出塔の側の学習率）を渡す}
EPOCHS=${DIA_EPOCHS:?DIA_EPOCHS（長さ）を渡す}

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
  gt)        TR=${DIA_GT_DIR:?}/gt_train.npz; VA=${DIA_GT_DIR:?}/gt_val.npz ;;
  *) echo "腕が不明: $ARM" >&2; exit 2 ;;
esac
for f in "$TR" "$VA" "$DET"; do [ -f "$f" ] || { echo "無い: $f" >&2; exit 3; }; done
if [ "$DIM" = 8 ]; then
  CFG=$TOOLS/configs/pd_${IFACE}_d8.py
else
  CFG=$BODY/configs/stage2pilot/pd_${IFACE}_d${DIM}.py
fi
[ -f "$CFG" ] || { echo "設定が無い: $CFG" >&2; exit 3; }

RUN="dia_${TYPE}W2_${ARM}_seed${SEED}${MODE:+_$MODE}"
OUT=$STORE/runs/$RUN
[ -e "$OUT" ] && { echo "既に在る: $OUT" >&2; exit 4; }
EXTRA=(--epochs "$EPOCHS" --fixed-epochs --amp bf16)
[ "$MODE" = smoke ] && EXTRA=(--epochs 1 --fixed-epochs --amp bf16 --smoke)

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
  echo "type=$TYPE iface=$IFACE arm=$ARM seed=$SEED dim=$DIM mode=${MODE:-full} film_lr=$FILM_LR det_lr=$DET_LR trainable=w2 epochs=$EPOCHS"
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
python scripts/train_t1b.py --seed "$SEED" --trainable w2 --lr "$DET_LR" --film-lr "$FILM_LR" --task-id "$TASK" --run-name "$RUN" \
  --det-ckpt "$DET" --signal-train "$TR" --signal-val "$VA" "${ZERO[@]}" "${EXTRA[@]}" \
  --ckpt-dir "$OUT/ckpt" --save-trainable-only --save-trainable-each-epoch --save-predictions-all \
  --print-freq 500 > "$OUT/train.log" 2>&1
RC=$?
set -e
date '+%Y-%m-%d %H:%M:%S %Z' > "$OUT/end.txt"
echo "$RC" > "$OUT/exit_code.txt"
echo "[run_arm] $RUN rc=$RC"
exit $RC
