#!/usr/bin/env bash
# 1 枚の GPU の車線を、セッションから切り離して動かす。使い方: gtm_launch.sh <台> <GPU> <repo の根>。W&B は手元だけの記録（offline。鍵は使わない）
set -euo pipefail
P=/home/ubuntu/slocal2/stage2pilot_store/grasp_tower_methods
mkdir -p $P/queue $P/logs $P/runs $P/ckpt $P/wandb
cd $3
WANDB_MODE=offline WANDB_API_KEY=offline WANDB_DIR=$P/wandb setsid nohup /home/ubuntu/slocal2/m2/.venv/bin/python -u experiments/analysis/grasp_tower_methods/tools/gtm_queue.py --host $1 --gpu $2 --root $3 > $P/logs/queue_$1$2.log 2>&1 < /dev/null &
echo "lane $1$2 pid $!"
