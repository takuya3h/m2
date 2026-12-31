#!/usr/bin/env bash
# lecun の GPU で、前の順番待ちが SLOT_END になったら、D-FINE の 1 epoch の試走（EMA の warmup 1000）を行い、
# EMA の重みの val の mAP が 0.05 以上のときだけ、C の D-FINE 3 本の順番待ちを始める（利用者の決定 2027-01-01）。 edf_dfine_chain.sh <GPU>
G=$1; D=$(cd "$(dirname "$0")" && pwd); R=T-2027-01-01-external-detectors-fold-a; S=/home/ubuntu/slocal/edf_$R/store/$R; L=$S/queue/log_gpu$G.txt
log() { echo "$(date -u +%FT%TZ) $(hostname) gpu$G $*" | tee -a "$L"; }
until grep -q SLOT_END "$L"; do sleep 10; done
log "START trial_dfine_warm"
bash "$D/edf_run.sh" "$G" dfine train dfine --name trial_dfine_warm --weight dfine_l_obj2coco --mult 1 --seed 42 --stop-after 1 > "$S/logs/trial_dfine_warm.log" 2>&1 < /dev/null
v=$(python3 -c "
import json;h=json.load(open('$S/runs/trial_dfine_warm/history.json'))[0];s=json.load(open('$S/runs/trial_dfine_warm/settings.json'))['ema'];ok=h['trainer_mAP']>=0.05 and s['warmups']==1000 and s['decay']==0.9999;print('OK' if ok else 'NG',h['trainer_mAP'],h['raw_mAP'],s)" 2>&1 | tail -1)
case $v in OK*) log "DONE trial_dfine_warm $v";; *) log "FAILED trial_dfine_warm $v（D-FINE の本番を始めない）"; exit 1;; esac
printf 'dfine dfine_x1_s42 dfine_l_obj2coco 1 42\ndfine dfine_third_s42 dfine_l_obj2coco 0.3333333333333333 42\ndfine dfine_x3_s42 dfine_l_obj2coco 3 42\n' > "$S/queue/gpu$G.txt"
exec bash "$D/edf_slot.sh" "$G"
