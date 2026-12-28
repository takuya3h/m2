#!/usr/bin/env bash
# lecun の GPU 0 に残した自分の run を、GPU 0 が空いているときだけ進める（andrew で動かす）。 lecun_guard.sh <run...>
#   ほかの誰かの使用（使用メモリ − 見えている compute の合計）が 1,500 MiB 以上 → 2 回続いたら SIGSTOP
#   1,500 MiB 未満で、自分の run が止まっている間の使用率が 10% 未満 → 6 回続いたら SIGCONT
# 相手は、t_slot.sh の引数がその run の、自分の uid の process group だけ。照会が 10 回続けて失敗したら終わる。全部の run が終わったら GUARD_DONE
set -u
L=/home/ubuntu/slocal/gmd_T-2026-12-28
R="$*"
q() { ssh -o BatchMode=yes -o ConnectTimeout=15 lecun bash -s -- "$1" "$L" $R <<'E'
act=$1; L=$2; shift 2; me=$(id -u)
u=$(nvidia-smi -i 0 --query-gpu=uuid,memory.used,utilization.gpu --format=csv,noheader,nounits) || exit 1
a=$(nvidia-smi --query-compute-apps=gpu_uuid,used_memory --format=csv,noheader,nounits) || exit 1
x=$( { echo "$u"; echo "--"; echo "$a"; } | awk -F', ' '/^--/{f=1;next} !f{t[$1]=$2;m2=$3;n++;next} {s[$1]+=$2} END{if(n!=1)exit 1;for(k in t){d=t[k]-s[k];if(d>m)m=d} print m+0,m2+0}') || exit 1
st=""; dn=0; try=0
for r in "$@"; do
  f=$L/store/logs/slot_$r.log; grep -q SLOT_DONE "$f" && dn=$((dn+1)); grep -q 'try=2' "$f" && try=1
  g=$(ps -u "$me" -o pid=,pgid=,args= | awk -v r="$r" '$1==$2 && $0 ~ ("t_slot.sh [01] " r "$") {print $1}')
  [ -n "$g" ] || continue
  [ "$act" = none ] || kill -"$act" -"$g"
  st="$st$(ps -o stat= -p "$g" | cut -c1)"
done
echo "$x $dn $try ${st:-none}"
E
}
log() { echo "$(date -u '+%F %T') UTC $*"; }
o=$(q none) || { log "始めの照会が失敗"; exit 1; }
log "始め: 説明できない使用・使用率・終わった run・回し直し・状態 = $o"
[ "${ONCE:-0}" = 1 ] && exit 0
busy=0; idle=0; err=0
while :; do
  if ! o=$(q none) || [ -z "$o" ]; then err=$((err+1)); [ $err -ge 10 ] && { log "照会が続けて失敗したので終わる"; exit 1; }; sleep 30; continue; fi
  err=0; read -r mem util dn try st <<<"$o"
  [ "$dn" = $# ] && { log GUARD_DONE; exit 0; }
  [ "$try" = 1 ] && { log "回し直しが始まった（lecun では回し直さない）。止める"; q STOP >/dev/null; exit 1; }
  if [ "$mem" -ge 1500 ]; then busy=$((busy+1)); idle=0
  elif [[ $st == *T* && $util -ge 10 ]]; then idle=0; busy=0
  else idle=$((idle+1)); busy=0; fi
  if [ $busy -ge 2 ] && [[ $st == *[!T]* && $st != none ]]; then log "STOP（説明できない使用 $mem MiB）→ $(q STOP)"; fi
  if [ $idle -ge 6 ] && [[ $st == *T* ]]; then log "CONT（説明できない使用 $mem MiB、使用率 $util%）→ $(q CONT)"; fi
  sleep 20
done
