#!/usr/bin/env bash
# 1 枚の GPU の順番待ち。 edf_slot.sh <GPU>
# queue/gpu<GPU>.txt の行「<手法> <run の名前> <重み> <倍率> <seed>」を上から 1 本ずつ学習する。行は後から足してよい。行 END で終わる。
# 始める前に、その GPU に本契約以外の過程が居ないことを見る（居れば止めずに待ち、FOREIGN を記録する）。
# 落ちたら 1 度だけ、途中の状態から（無ければ始めから。始めの出力は _fail1 に移す）続ける。2 回落ちたら FAILED と記録して次へ進む（SPEC 8.1）。
G=$1; H=$(hostname); D=$(cd "$(dirname "$0")" && pwd)
if [ "$H" = lecun ]; then S=/home/ubuntu/slocal/edf_T-2027-01-01-external-detectors-fold-a/store/T-2027-01-01-external-detectors-fold-a; else S=/home/ubuntu/slocal2/stage2pilot_store/T-2027-01-01-external-detectors-fold-a; fi
Q=$S/queue/gpu$G.txt; L=$S/queue/log_gpu$G.txt; mkdir -p "$S/queue"; touch "$Q"; n=1
log() { echo "$(date -u +%FT%TZ) $H gpu$G $*" | tee -a "$L"; }
foreign() { for p in $(nvidia-smi -i "$G" --query-compute-apps=pid --format=csv,noheader); do tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | grep -q edf_det.py || echo "$p"; done; }
log "SLOT_START pid $$"
while :; do
  line=$(sed -n "${n}p" "$Q"); [ -z "$line" ] && { sleep 10; continue; }
  [ "$line" = END ] && { log SLOT_END; exit 0; }
  read -r m r w k s <<< "$line"; n=$((n+1))
  while f=$(foreign); [ -n "$f" ]; do log "FOREIGN pid $f"; sleep 120; done
  a=1; x=()
  while :; do
    log "START $r（$a 回目）${x[*]}"
    bash "$D/edf_run.sh" "$G" "$m" train "$m" --name "$r" --weight "$w" --mult "$k" --seed "$s" "${x[@]}" >> "$S/logs/$r.log" 2>&1 < /dev/null; rc=$?
    [ $rc = 0 ] && [ -f "$S/runs/$r/done.json" ] && { log "DONE $r"; break; }
    log "CRASH $r rc=$rc（$a 回目）"
    [ $a = 2 ] && { log "FAILED $r"; break; }
    a=2
    if ls "$S/runs/$r/out/"last*.pth "$S/runs/$r/out/"*.ckpt > /dev/null 2>&1; then x=(--resume); else mv "$S/runs/$r" "$S/runs/${r}_fail1"; fi
    sleep 20
  done
done
