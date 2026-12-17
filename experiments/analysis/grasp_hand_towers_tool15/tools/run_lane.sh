#!/usr/bin/env bash
# 学習の待ち行列（T-2026-12-15-grasp-hand-towers-rebuild-tool15）。GPU 1 枚に 1 本ずつ、順に回す。
#   run_lane.sh <GPU> <job> [<job> ...]     job は jobs.sh の関数名
# 記録: $O/logs/events.log（開始・終了・終了コード）、$O/logs/<job>.log（標準出力）。失敗しても次の job へは進まない。
set -u
GPU=$1; shift
cd /home/ubuntu/slocal2/m2
O=/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_towers_tool15
mkdir -p "$O/logs"
source experiments/analysis/grasp_hand_towers_tool15/tools/jobs.sh
for job in "$@"; do
  echo "$(date '+%F %T %Z') start $job gpu=$GPU pid=$$" >> "$O/logs/events.log"
  CUDA_VISIBLE_DEVICES=$GPU "$job" > "$O/logs/$job.log" 2>&1
  rc=$?
  echo "$(date '+%F %T %Z') end $job rc=$rc" >> "$O/logs/events.log"
  if [ $rc -ne 0 ]; then
    echo "$(date '+%F %T %Z') lane gpu=$GPU stopped at $job" >> "$O/logs/events.log"
    exit $rc
  fi
done
echo "$(date '+%F %T %Z') lane gpu=$GPU done" >> "$O/logs/events.log"
