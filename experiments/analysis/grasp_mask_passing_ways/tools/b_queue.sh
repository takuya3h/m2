#!/usr/bin/env bash
# 段階 0 と G1 の対照の採点を、GPU ごとに並べて回す（学習なし。値は並べ方で変わらない）
H=$(cd "$(dirname "$0")" && pwd); source "$H/gmp_env.sh"
g=0
run() { ( CUDA_VISIBLE_DEVICES=$g "$H/b_eval.sh" "$@"; echo "rc=$? $1" ) & g=$((1-g)); }
for s in 42 123 456; do run s0/P_s$s $S0/maps/view_P4_val.json $s; run s0/Psh_s$s $S0/maps/view_P4-sh${s}_val.json $s; run a/G4_s${s}_swap $S/maps/view_G4swap_val.json $s; done
run s0/Pid_s42 $S/maps/view_P4id_val.json 42
wait; echo B_QUEUE_DONE
