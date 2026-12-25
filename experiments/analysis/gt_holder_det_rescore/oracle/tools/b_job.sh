#!/usr/bin/env bash
# 追加 B の 1 本。使い方: b_job.sh <名前> <GPU> <b_run.py train の引数…>
set -u
cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)" || exit 1
n=$1; g=$2; shift 2
source scripts/load_env.sh >/dev/null 2>&1
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CUDA_VISIBLE_DEVICES=$g CUDA_DEVICE_ORDER=PCI_BUS_ID
L=/home/ubuntu/slocal2/stage2pilot_store/gt_holder_det_rescore/logs
.venv/bin/python experiments/analysis/gt_holder_det_rescore/oracle/tools/b_run.py train "$@" > "$L/rc1_$n.log" 2>&1
echo "rc=$? $(date +%s)" >> "$L/rc1_$n.log"
