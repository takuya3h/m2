#!/usr/bin/env bash
# 命令の一覧を GPU 1 枚の上で P 本ずつ並行に回す（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio。12-07 の run_queue.sh と同じ）。
#   bash run_queue.sh <命令のファイル> <GPU> <並行の数> <記録の置き場>
# 各命令の出力は <記録の置き場>/<番号>.log、始まりと終わり（rc）は <記録の置き場>/events.log。
# 命令は repo の直下で、仮想環境と資格情報（W&B の認証。記録は offline）を読み込んでから走る。
set -u
CMDS=$1
GPU=$2
P=$3
LOG=$4
mkdir -p "$LOG"
cd "$(dirname "$0")/../../../.." || exit 2
export CUDA_VISIBLE_DEVICES=$GPU WANDB_MODE=offline
# shellcheck disable=SC1091
source .venv/bin/activate
# shellcheck disable=SC1091
source scripts/load_env.sh > /dev/null 2>&1
export WANDB_MODE=offline
run_one() {
  n=$1; shift
  echo "$(TZ=Asia/Tokyo date '+%F %T JST') start $n gpu=$GPU $*" >> "$LOG/events.log"
  bash -c "$*" > "$LOG/$n.log" 2>&1
  rc=$?
  echo "$(TZ=Asia/Tokyo date '+%F %T JST') end $n rc=$rc" >> "$LOG/events.log"
}
export -f run_one
export LOG GPU
i=0
while IFS= read -r line; do
  [ -z "$line" ] && continue
  i=$((i + 1))
  printf '%s\0%s\0' "$(printf '%03d' $i)" "$line"
  sleep 0
done < "$CMDS" | xargs -0 -n 2 -P "$P" bash -c 'sleep $((10#$0 % 5)); run_one "$0" "$1"'
echo "$(TZ=Asia/Tokyo date '+%F %T JST') queue done $CMDS" >> "$LOG/events.log"
