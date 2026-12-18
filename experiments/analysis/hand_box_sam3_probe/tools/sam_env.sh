#!/usr/bin/env bash
# SAM 3 の仮想環境で道具を動かす。cache の置き場を保存先の下に向け、LD_LIBRARY_PATH をこのプロセスからだけ外す。使い方: GPU=0 bash sam_env.sh <hbs_sam.py の引数>
set -euo pipefail
P=/home/ubuntu/slocal2/stage2pilot_store/hand_box_sam3_probe
cd "$(dirname "$0")/../../../.."
exec env -u LD_LIBRARY_PATH -u PYTHONPATH CUDA_VISIBLE_DEVICES="${GPU:-0}" XDG_CACHE_HOME=$P/cache/xdg TORCH_HOME=$P/cache/torch HF_HUB_CACHE=$P/cache/hf HF_HUB_OFFLINE=1 \
  .venv-sam3/bin/python experiments/analysis/hand_box_sam3_probe/tools/hbs_sam.py "$@"
