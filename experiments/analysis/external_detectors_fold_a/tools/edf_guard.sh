#!/usr/bin/env bash
# lecun の上で動かす見張り（GPU ごと）。この容器の外の誰かがその GPU を使っている間、本契約の学習を一時停止（SIGSTOP）し、空いたら再開（SIGCONT）する。 edf_guard.sh <GPU>
#   ほかの誰かの使用 = 使用メモリ − 見えている compute の合計。1,500 MiB 以上が 2 回続いたら止める。1,500 MiB 未満で、止めている間の使用率が 10% 未満が 6 回続いたら再開する。
#   相手は、引数に edf_det.py を持ち、CUDA_VISIBLE_DEVICES がこの GPU の、自分の過程だけ。ほかの過程には触れない。
G=$1; S=/home/ubuntu/slocal/edf_T-2027-01-01-external-detectors-fold-a/store/T-2027-01-01-external-detectors-fold-a; L=$S/queue/guard_gpu$G.txt; me=$(id -u)
log() { echo "$(date -u +%FT%TZ) guard gpu$G $*" >> "$L"; }
mine() { for d in /proc/[0-9]*; do [ "$(stat -c %u "$d" 2>/dev/null)" = "$me" ] || continue; tr '\0' ' ' < "$d/cmdline" 2>/dev/null | grep -q 'edf_det\.py ' || continue; tr '\0' '\n' < "$d/environ" 2>/dev/null | grep -qx "CUDA_VISIBLE_DEVICES=$G" && echo "${d#/proc/}"; done; }
val() { local u a; u=$(nvidia-smi -i "$G" --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits) || return 1; a=$(nvidia-smi -i "$G" --query-compute-apps=used_memory --format=csv,noheader,nounits) || return 1
  awk -v s="$(awk '{x+=$1}END{print x+0}' <<< "$a")" -F', ' '{print $1-s, $2+0}' <<< "$u"; }
o=$(val) || { log "始めの照会が失敗"; exit 1; }; log "始め: 説明できない使用 MiB と使用率 = $o、相手の過程 $(mine | wc -l)"
busy=0; idle=0; st=run; err=0
while :; do
  o=$(val) || { err=$((err+1)); [ $err -ge 15 ] && { log "GUARD_FAILED 照会が続けて失敗"; exit 1; }; sleep 20; continue; }; err=0; read -r m u <<< "$o"
  if [ "$m" -ge 1500 ]; then busy=$((busy+1)); idle=0; elif [ $st = stop ] && [ "$u" -ge 10 ]; then idle=0; busy=0; else idle=$((idle+1)); busy=0; fi
  if [ $busy -ge 2 ]; then p=$(mine); r=$(for x in $p; do awk '/^State/{print $2}' /proc/$x/status 2>/dev/null; done | grep -vc T); if [ "$r" -gt 0 ]; then kill -STOP $p 2>/dev/null; [ $st = run ] && log "STOP（説明できない使用 $m MiB、過程 $(wc -w <<< "$p")）"; st=stop; fi; fi
  if [ $idle -ge 6 ] && [ $st = stop ]; then kill -CONT $(mine) 2>/dev/null; log "CONT（説明できない使用 $m MiB、使用率 $u%）"; st=run; fi
  sleep 20
done
