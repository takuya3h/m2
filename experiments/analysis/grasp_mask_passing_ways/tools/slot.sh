#!/usr/bin/env bash
# 1 枚の GPU で、run を順に回す。 slot.sh <GPU> <run の名前...>（引数は plan.txt から引く）。落ちたら最初から 1 度だけ回し直す（SPEC 7.1）
#   run の名前の代わりに wait:<経路> を置くと、そのファイルができるまで待つ
# 始める前に、その GPU に本契約以外の compute プロセスが在れば、始めずに止まる（ほかのプロセスには触れない）
set -uo pipefail
export CUDA_VISIBLE_DEVICES=$1; shift
H=$(cd "$(dirname "$0")" && pwd); source "$H/gmp_env.sh"
for R in "$@"; do
  case $R in wait:*) until [ -e "${R#wait:}" ]; do sleep 20; done; continue ;; esac
  A=$(grep "^$R " $O/plan.txt) || { echo "計画に無い: $R"; exit 2; }
  for TRY in 1 2; do
    B=$(nvidia-smi -i $CUDA_VISIBLE_DEVICES --query-compute-apps=pid,name,used_memory --format=csv,noheader) || { echo "nvidia-smi が失敗"; exit 5; }
    [ -n "$B" ] && { echo "$(date -u '+%F %T UTC') SLOT_STOP GPU $CUDA_VISIBLE_DEVICES にほかの compute が在る: $B"; exit 6; }
    echo "$(date -u '+%F %T UTC') start $R try=$TRY gpu=$CUDA_VISIBLE_DEVICES"
    bash $H/run_one.sh $A; RC=$?
    echo "$(date -u '+%F %T UTC') end $R rc=$RC"
    [ $RC = 0 ] && break
    [ $RC = 4 ] && break
    [ $TRY = 1 ] && { mv $S/runs/$R $S/runs/$R.fail1; [ -d $S/ckpt/$R ] && mv $S/ckpt/$R $S/ckpt/$R.fail1; sleep 20; }
  done
done
echo "SLOT_DONE"
