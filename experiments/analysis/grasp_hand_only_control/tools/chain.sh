#!/usr/bin/env bash
# 学習 3 本と、残りの採点を順に回す。 chain.sh <GPU>
#   GPU 0: Gh_s42 → Gh_s456 → Gh_s456 の採点 3 本
#   GPU 1: Gh_s123 → G4 の重みの採点 9 本（4 本ずつ）→ Gh の seed 42・123 の採点と対照 7 本（4 本ずつ）
# 学習は GPU 1 枚に 1 本。落ちたら最初から 1 度だけ回し直す（SPEC 7.1）。始める前にほかの compute プロセスが在れば、始めずに止まる
set -uo pipefail
G=$1; H=$(cd "$(dirname "$0")" && pwd); export CUDA_VISIBLE_DEVICES=$G
S=/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-30-grasp-hand-only-control; S0=/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-28-grasp-map-into-detector
now() { date -u '+%F %T UTC'; }
train() {
  local try b rc
  for try in 1 2; do
    b=$(nvidia-smi -i $G --query-compute-apps=pid,name,used_memory --format=csv,noheader) || { echo "nvidia-smi が失敗"; exit 5; }
    [ -n "$b" ] && { echo "$(now) CHAIN_STOP GPU $G にほかの compute が在る: $b"; exit 6; }
    echo "$(now) start Gh_s$1 try=$try gpu=$G"; "$H/run_one.sh" Gh_s$1 $1; rc=$?; echo "$(now) end Gh_s$1 rc=$rc"
    [ $rc = 0 ] || [ $rc = 4 ] && return
    [ $try = 1 ] && { mv $S/runs/Gh_s$1 $S/runs/Gh_s$1.fail1; [ -d $S/ckpt/Gh_s$1 ] && mv $S/ckpt/Gh_s$1 $S/ckpt/Gh_s$1.fail1; sleep 20; }
  done
}
ev() { "$H/eval.sh" "$@"; echo "$(now) eval $1 rc=$?"; }
batch() { local i=0; while read -r a b c; do [ -z "$a" ] && continue; ev $a $b $c < /dev/null & i=$((i+1)); [ $((i % 4)) = 0 ] && wait; done; wait; }
g4() { echo $S0/ckpt/G4_s$1/best_t1b.pth; }; gh_() { echo $S/ckpt/Gh_s$1/epoch3.pth; }
ghs() { echo "eval/Ph_s$1 $S/maps/view_Ph_val.json $(gh_ $1)"; echo "eval/Ph-sh_s$1 $S/maps/view_Ph-sh$1_val.json $(gh_ $1)"; echo "eval/Gh_s$1 $S/maps/view_Gh_val.json $(gh_ $1)"; }
if [ $G = 0 ]; then
  train 42; train 456; ghs 456 | batch
else
  train 123
  for s in 42 123 456; do echo "eval/P-hand_s$s $S/maps/view_Ph_val.json $(g4 $s)"; echo "eval/P-tool_s$s $S/maps/view_Pt_val.json $(g4 $s)"; echo "eval/P-swap_s$s $S/maps/view_Pswap_val.json $(g4 $s)"; done | batch
  until [ -e $S/runs/Gh_s42/exit_code.txt ]; do sleep 10; done
  { ghs 42; ghs 123; echo "eval/Phid_s42 $S/maps/view_Phid_val.json $(gh_ 42)"; } | batch
fi
echo CHAIN_DONE
