#!/usr/bin/env bash
# 1 つの枠で、run を順に回す。 t_slot.sh <GPU> <run の名前...>（引数は plan.txt から引く）。落ちたら最初から 1 度だけ回し直す（SPEC 7.1）
set -uo pipefail
export CUDA_VISIBLE_DEVICES=$1; shift
H=$(cd "$(dirname "$0")" && pwd); source "$H/env_det.sh"
for R in "$@"; do
  A=$(grep "^$R " $O/plan.txt) || { echo "計画に無い: $R"; exit 2; }
  for TRY in 1 2; do
    echo "$(date -u '+%F %T UTC') start $R try=$TRY gpu=$CUDA_VISIBLE_DEVICES"
    bash $H/run_one.sh $A; RC=$?
    echo "$(date -u '+%F %T UTC') end $R rc=$RC"
    [ $RC = 0 ] && break
    [ $RC = 4 ] && break
    [ $TRY = 1 ] && { mv $S/runs/$R $S/runs/$R.fail1; [ -d $S/ckpt/$R ] && mv $S/ckpt/$R $S/ckpt/$R.fail1; }
  done
done
echo "SLOT_DONE"
