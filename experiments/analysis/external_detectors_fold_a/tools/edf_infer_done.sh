#!/usr/bin/env bash
# 終わった run の、最良の epoch（付属の評価の mAP が最大。同じ値なら早い方）と最後の epoch を、保存した EMA の重みから fp32 で推論し直す。 edf_infer_done.sh <GPU>
D=$(cd "$(dirname "$0")" && pwd); R=T-2027-01-01-external-detectors-fold-a
if [ "$(hostname)" = lecun ]; then S=/home/ubuntu/slocal/edf_$R/store/$R; else S=/home/ubuntu/slocal2/stage2pilot_store/$R; fi
for d in "$S"/runs/*_s[0-9]*/; do
  r=$(basename "$d"); [ -f "$d/done.json" ] || continue; case $r in trial*|*fail*) continue;; esac
  m=${r%%_*}; m=${m%coco}
  for e in $(python3 -c "
import json;h=json.load(open('$d/history.json'));b=max(h,key=lambda r:(r['trainer_mAP'],-r['epoch']));print(b['epoch'],h[-1]['epoch'])"); do
    p=$S/preds/${r}_ep$(printf %03d "$e"); [ -f "$p.json" ] && continue
    bash "$D/edf_run.sh" "$1" "$m" infer --name "$r" --epoch "$e" > "$S/logs/infer_${r}_$e.log" 2>&1 && tail -n1 "$S/logs/infer_${r}_$e.log" || echo "FAILED infer $r $e"
  done
done
