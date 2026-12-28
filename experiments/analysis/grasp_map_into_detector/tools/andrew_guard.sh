#!/usr/bin/env bash
# andrew の 1 枚の GPU で、自分の run を、ほかの学習（VLM）が終わってから進める。 andrew_guard.sh <GPU> <process group> <run>
#   その GPU にほかの compute プロセスが無く、VLM の台本（run_fold.sh <GPU>。GPU 0 は続きの after.sh も）も動いていない → 6 回続いたら SIGCONT
#   その GPU にほかの compute プロセスが在る → 2 回続いたら SIGSTOP
# 相手は、引数に --run-name <run> を持つ t_run.py が居る、自分の uid の process group だけ。ほかのプロセスには触れない
set -u
G=$1; P=$2; R=$3; me=$(id -u); S=/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-28-grasp-map-into-detector
log() { echo "$(date -u '+%F %T') UTC GPU$G $R $*"; }
mine() { ps -u "$me" -o pid=,pgid= | awk -v g="$P" '$2==g{print $1}'; }
look() {  # → "<ほかの compute の数> <VLM の台本の数> <状態>"
  local u a o v
  u=$(nvidia-smi -i "$G" --query-gpu=uuid --format=csv,noheader) || return 1
  a=$(nvidia-smi --query-compute-apps=gpu_uuid,pid --format=csv,noheader) || return 1
  o=$(awk -F', ' -v u="$u" '$1==u{print $2}' <<<"$a" | grep -vxF -f <(mine; echo x) | grep -c .)
  v=$(ps -u "$me" -o args= | grep -cE "^bash run_fold.sh $G " ); [ "$G" = 0 ] && v=$((v + $(ps -u "$me" -o args= | grep -cE '^bash .*vlm_tower5/after.sh$')))
  echo "$o $v $(ps -o stat= -p "$(pgrep -u "$me" -g "$P" -f "t_run.py .*--run-name $R " | head -1)" | cut -c1)"
}
pgrep -u "$me" -g "$P" -f "t_run.py .*--run-name $R " > /dev/null || { log "相手が無い"; exit 1; }
o=$(look) || { log "始めの照会が失敗"; exit 1; }; log "始め: ほかの compute・VLM の台本・状態 = $o"
[ "${ONCE:-0}" = 1 ] && exit 0
busy=0; idle=0
while :; do
  [ -f "$S/runs/$R/exit_code.txt" ] && { log "GUARD_DONE rc=$(cat "$S/runs/$R/exit_code.txt")"; exit 0; }
  [ -n "$(mine)" ] || { log "プロセスが無いのに終わりの記録が無い"; exit 1; }
  o=$(look) || { busy=0; idle=0; sleep 30; continue; }
  read -r n v st <<<"$o"
  if [ "$n" -ge 1 ]; then busy=$((busy+1)); idle=0; elif [ "$v" -ge 1 ]; then busy=0; idle=0; else idle=$((idle+1)); busy=0; fi
  [ $busy -ge 2 ] && [ -n "${st:-}" ] && [ "$st" != T ] && { log "STOP"; kill -STOP -"$P"; }
  [ $idle -ge 6 ] && [ "${st:-}" = T ] && { log "CONT"; kill -CONT -"$P"; }
  sleep 20
done
