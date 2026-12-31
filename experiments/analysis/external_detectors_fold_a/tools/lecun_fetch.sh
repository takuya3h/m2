#!/usr/bin/env bash
# lecun の run の記録と予測を andrew の保存先へ写す。重みは、最良と最後の epoch だけを写す（fetch_weights）。 lecun_fetch.sh [weights]
R=T-2027-01-01-external-detectors-fold-a; L=lecun:/home/ubuntu/slocal/edf_$R/store/$R; S=/home/ubuntu/slocal2/stage2pilot_store/$R
mkdir -p "$S/runs_lecun" "$S/logs/lecun" "$S/preds"
rsync -a --exclude 'out/**' --exclude 'ema/**' --exclude 'pred/**' --exclude 'trial_*' "$L/runs/" "$S/runs_lecun/"
rsync -a --include 'tinyformer_*_s*' --include 'dfine*_s*' --exclude '*' "$L/preds/" "$S/preds/"
rsync -a "$L/logs/" "$L/queue" "$S/logs/lecun/"
[ "$1" = weights ] || exit 0
for h in "$S"/runs_lecun/*/done.json; do d=$(dirname "$h"); r=$(basename "$d"); mkdir -p "$d/ema"
  for e in $(python3 -c "
import json;h=json.load(open('$d/history.json'));b=max(h,key=lambda r:(r['trainer_mAP'],-r['epoch']));print(b['epoch'],h[-1]['epoch'])"); do rsync -a "$L/runs/$r/ema/ep$(printf %03d "$e").pth" "$d/ema/"; done; done
