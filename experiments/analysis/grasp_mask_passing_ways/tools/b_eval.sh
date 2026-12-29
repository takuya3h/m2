#!/usr/bin/env bash
# 今の形（C5 に 1×1）の採点 1 本。 b_eval.sh <出力の名前（a/… か s0/…）> <mask の view> [G4 の seed]     GPU は CUDA_VISIBLE_DEVICES
# seed が無ければ、interface は零初期化のまま
set -euo pipefail
source "$(dirname "$0")/gmp_env.sh"; cd $M
OUT=$O/$1.json; VIEW=$2; W=()
[ -n "${3:-}" ] && W=(--iface-state $S0/ckpt/G4_s$3/best_t1b.pth)
mkdir -p "$(dirname "$OUT")" $S/logs $S/preds
N=$(echo $1 | tr / _)
python $O/tools/gmp_eval.py --cfg ${CFG:-$M/configs/stage2pilot/pd_graspmap_pred5.py} --mode pred --pred-view $VIEW "${W[@]}" ${EXTRA:-} --save-preds $S/preds/$N.json.gz --out $OUT > $S/logs/$N.log 2>&1
tail -1 $S/logs/$N.log | cut -c1-300
