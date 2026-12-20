#!/usr/bin/env bash
# 1 つの車線を、セッションから切り離して動かす。使い方: hmm_launch.sh <車線> <repo の根> <t0 ISO>。W&B は手元だけの記録（offline。鍵は使わない）
set -euo pipefail
L=$1; R=$2; T0=$3; P=/home/ubuntu/slocal2/stage2pilot_store/hand_mask_methods
mkdir -p $P/queue $P/logs $P/runs $P/ckpt $P/wandb
cd $R
WANDB_MODE=offline WANDB_API_KEY=offline WANDB_DIR=$P/wandb setsid nohup /home/ubuntu/slocal2/m2/.venv/bin/python -u experiments/analysis/hand_mask_methods/tools/hmm_queue.py --plan experiments/analysis/hand_mask_methods/records/plan.json --lane $L --root $R --t0 $T0 > $P/logs/queue_$L.log 2>&1 < /dev/null &
echo "lane $L pid $!"
