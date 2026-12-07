#!/usr/bin/env bash
# 使い方: bash run_stage.sh <stage> [answers.py の引数...]
# GPU に本契約以外の compute が載っていれば止まる（利用者の回答 2026-12-07「止まって確かめる」）。
# GPU の記憶量を 2 秒ごとに記録しながら answers.py を vlm-venv で回す。
set -euo pipefail
STAGE="$1"; shift
REPO="${VLM_CHOICE_REPO:-/home/ubuntu/slocal2/m2}"  # ilya では写しの木（tools と data への symlink）を渡す
RT=/home/ubuntu/slocal2/vlm_frame_choice_answers_runtime
ST=/home/ubuntu/slocal2/stage2pilot_store/vlm_frame_choice_answers
mkdir -p "$ST/logs" "$RT/cache" "$RT/tmp"
TAG="${STAGE}-$(date -u +%Y%m%dT%H%M%SZ)"

others=0
for pid in $(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null); do
  exe=$(readlink -f "/proc/$pid/exe" 2>/dev/null || echo "?")
  echo "compute pid=$pid exe=$exe" | tee -a "$ST/logs/$TAG.gpu_precheck.txt"
  others=$((others + 1))
done
echo "compute_apps_before_start=$others" | tee -a "$ST/logs/$TAG.gpu_precheck.txt"
if [ "$others" -ne 0 ]; then
  echo "GPU に本契約以外の処理が載っている。止まる" >&2
  exit 3
fi

nvidia-smi --query-gpu=timestamp,index,memory.used,utilization.gpu --format=csv,noheader -lms 2000 \
  > "$ST/logs/$TAG.gpu_mem.csv" &
SAMPLER=$!
trap 'kill $SAMPLER 2>/dev/null || true' EXIT

cd "$REPO"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1
export HF_HOME="$RT/hf" XDG_CACHE_HOME="$RT/cache" VLLM_CACHE_ROOT="$RT/cache/vllm" TMPDIR="$RT/tmp"
export TRITON_CACHE_DIR="$RT/cache/triton" TORCH_EXTENSIONS_DIR="$RT/torch-extensions"
start=$(date -u +%FT%TZ)
set +e
"$RT/vlm-venv/bin/python" experiments/analysis/vlm_frame_choice_answers/tools/answers.py "$STAGE" "$@" \
  > "$ST/logs/$TAG.log" 2>&1
rc=$?
set -e
echo "stage=$STAGE start=$start end=$(date -u +%FT%TZ) rc=$rc" | tee -a "$ST/logs/$TAG.log" "$ST/logs/runs.txt"
exit $rc
