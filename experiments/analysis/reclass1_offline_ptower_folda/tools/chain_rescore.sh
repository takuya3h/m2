#!/usr/bin/env bash
# 3.3 の交差適合 → 付け直した点数の信号 → D3-L2 の rescored の腕、を待ちなしでつなぐ（非公式 T-2026-12-07-reclass1-offline-ptower-folda）。
#   bash chain_rescore.sh <選んだ腕> <腕の学習率の倍率> <seed 42 の全体の run> <切り出し H1 の run> <切り出し H2 の run>
# 切り出しの run が終わった半分から順に、その半分の分類器（--cf-half、--batch-eval 24）を空いている GPU で起動する。
# 両方が揃ったら rc1_rescore.py build、続けて D3-L2 の rescored の腕を 3 水準 × 3 seed（9 本）で GPU 2 枚に振り分けて同時に回す
# （seed 123・456 の選ばなかった水準の run は先回りで、選定には使わない。plan.choose は seed 42 の三水準だけで水準を選ぶ）。
set -u
ARM=$1; SCALE=$2; FULL=$3; CROP_H1=$4; CROP_H2=$5
O=/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda
T=$(cd "$(dirname "$0")" && pwd)
PY=/home/ubuntu/slocal2/m2/.venv/bin/python
Q=$O/queues/chain_rescore
mkdir -p "$Q"
log() { echo "$(TZ=Asia/Tokyo date '+%F %T JST') $*" >> "$Q/events.log"; }
done_crop() { "$PY" -c "import json,sys; m=json.load(open('$1/metrics.json')); sys.exit(0 if 'feat_dir' in m else 1)" 2>/dev/null; }
pids=()
gpu_for() { [ "$1" = H1 ] && echo 1 || echo 0; }
for h in H1 H2; do
  (
    crop=$CROP_H1; [ "$h" = H2 ] && crop=$CROP_H2
    until done_crop "$crop"; do sleep 20; done
    g=$(gpu_for "$h")
    # GPU 1 が空いていればそちらを使う（切り出しの学習が残る GPU 0 を避ける）
    if [ "$h" = H2 ] && ! done_crop "$CROP_H1"; then g=1; fi
    log "start cf $h gpu=$g crop=$crop"
    echo "$PY $T/rc1_train.py --arm $ARM --lr-scale $SCALE --seed 42 --cf-half $h --crop-run $crop --batch-eval 24" > "$Q/cmds_cf_$h.txt"
    bash "$T/run_queue.sh" "$Q/cmds_cf_$h.txt" "$g" 1 "$Q/cf_$h"
    log "end cf $h"
  ) &
  pids+=($!)
done
wait "${pids[@]}"
CF_H1=$(ls -d "$O"/runs/phase1/rc1_cls_*_"$ARM"_H1_lr*_L50_seed42 | tail -1)
CF_H2=$(ls -d "$O"/runs/phase1/rc1_cls_*_"$ARM"_H2_lr*_L50_seed42 | tail -1)
log "cf runs $CF_H1 $CF_H2"
"$PY" "$T/rc1_rescore.py" build --full-run "$FULL" --cf-runs "$CF_H1" "$CF_H2" \
  --out /home/ubuntu/slocal2/m2/experiments/analysis/reclass1_offline_ptower_folda/rc1_rescore.json >> "$Q/rescore.log" 2>&1
rc=$?
log "rescore rc=$rc"
[ $rc -eq 0 ] || exit $rc
"$PY" - "$T" "$Q" <<'EOF'
import sys
sys.path.insert(0, sys.argv[1])
import plan as P
t = P.table()
lines = []
for s in P.SCALES:
    for seed in P.P_SEEDS:
        ck = P.head_ckpt(t, seed)
        lines.append(f"{P.PY} {P.TOOLS}/w2_train.py --group d3 --arm rescored --seed {seed} --lr-scale {s!r} --head-ckpt {ck}")
q = sys.argv[2]
open(f"{q}/cmds_w2_gpu0.txt", "w").write("\n".join(lines[0::2]) + "\n")
open(f"{q}/cmds_w2_gpu1.txt", "w").write("\n".join(lines[1::2]) + "\n")
EOF
log "start w2 rescored"
bash "$T/run_queue.sh" "$Q/cmds_w2_gpu0.txt" 0 5 "$Q/w2_gpu0" &
bash "$T/run_queue.sh" "$Q/cmds_w2_gpu1.txt" 1 4 "$Q/w2_gpu1" &
wait
log "end w2 rescored"
