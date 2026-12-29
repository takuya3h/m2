#!/usr/bin/env bash
# G1: 前の測定の道具（pd_grasp_eval.py）で、すべて 0 の地図の val を採点する。対照は、地図の 1 種類を 1 で埋め、畳み込みの重みを 0 でない値にしたもの
#   a_g1.sh zero|control|zero_oldw   GPU は CUDA_VISIBLE_DEVICES
set -euo pipefail
source "$(dirname "$0")/env_det.sh"
cd $M
C=$M/configs/stage2pilot/pd_graspmap_pred5.py
W=$S/../T-2026-11-01-grasp-pilot-g/pd_ckpt/grasppilot2_B_gt_ep4_seed42/best_t1b.pth
mkdir -p $S/logs $S/preds $O/a
case $1 in
  zero) A=(--mode zero --trainable-check --save-preds $S/preds/zero_val.json.gz) ;;
  zero_oldw) A=(--mode zero --iface-state $W) ;;
  control) A=(--mode pred --pred-view $S/maps/view_control_ones_val.json --perturb) ;;
esac
python $O/tools/gmd_reads.py a_g1_$1 scripts/grasppilot/pd_grasp_eval.py --cfg $C "${A[@]}" --out $O/a/g1_$1.json > $S/logs/a_g1_$1.log 2>&1
