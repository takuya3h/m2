#!/usr/bin/env bash
# 採点 1 本（学習なし）。 eval.sh <出力の名前> <mask の view> <interface の重み|->     GPU は CUDA_VISIBLE_DEVICES
# 前の契約の gmp_eval.py（scripts/grasppilot/pd_grasp_eval.py を変えずに動かす）を使う。検出器の設定は今の形（C5 に 1×1）
set -euo pipefail
source "$(dirname "$0")/env.sh"; cd $M
W=(); [ "$3" != - ] && W=(--iface-state "$3")
N=$(echo $1 | tr / _)
python $M/experiments/analysis/grasp_mask_passing_ways/tools/gmp_eval.py --cfg $M/configs/stage2pilot/pd_graspmap_pred5.py --mode pred --pred-view $2 "${W[@]}" --save-preds $S/preds/$N.json.gz --out $O/$1.json > $S/logs/$N.log 2>&1
python - "$O/$1.json" <<'P'
import json, sys
r = json.load(open(sys.argv[1])); r["task_id"] = "T-2026-12-30-grasp-hand-only-control"
open(sys.argv[1], "w").write(json.dumps(r, ensure_ascii=False, indent=1) + "\n")
print(sys.argv[1].split("/")[-1], r["metrics"]["AP"])
P
