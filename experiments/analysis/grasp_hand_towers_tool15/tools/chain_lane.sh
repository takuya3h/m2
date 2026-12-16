#!/usr/bin/env bash
# 前の lane の終わりを待ってから次の lane を回す（T-2026-12-15-grasp-hand-towers-rebuild-tool15）。
#   chain_lane.sh <待つ pid> <GPU> <job> [<job> ...]
# 前の lane が「lane gpu=<GPU> done」を残して終わったときだけ run_lane.sh へ進む。失敗で終わったら何もしない（記録だけ残す）。
set -u
WAIT=$1; GPU=$2; shift 2
O=/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_towers_tool15
echo "$(date '+%F %T %Z') chain gpu=$GPU waits pid=$WAIT then: $*" >> "$O/logs/events.log"
while kill -0 "$WAIT" 2>/dev/null; do sleep 30; done
last=$(grep "lane gpu=$GPU " "$O/logs/events.log" | tail -n 1)
case "$last" in
  *"lane gpu=$GPU done"*) exec bash /home/ubuntu/slocal2/m2/experiments/analysis/grasp_hand_towers_tool15/tools/run_lane.sh "$GPU" "$@" ;;
  *) echo "$(date '+%F %T %Z') chain gpu=$GPU not started (previous lane: ${last:-記録なし})" >> "$O/logs/events.log" ;;
esac
