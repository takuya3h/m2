#!/usr/bin/env bash
# lecun の 1 枚の GPU で、自分の枠（t_slot.sh <GPU> <run...>）を、その GPU が空いているときだけ進める（andrew で動かす）。 lecun_guard.sh <GPU> <run...>
#   ほかの誰かの使用（使用メモリ − 見えている compute の合計）が 1,500 MiB 以上 → 2 回続いたら SIGSTOP
#   1,500 MiB 未満で、自分の枠が止まっている間の使用率が 10% 未満 → 6 回続いたら SIGCONT
# 相手は、引数が同じ t_slot.sh の、自分の uid の process group だけ。照会が 10 回続けて失敗したら終わる。枠の記録（slot_<最初の run>.log）に SLOT_DONE が出たら GUARD_DONE
set -u
G=$1; shift; R="$*"
q() { ssh -o BatchMode=yes -o ConnectTimeout=15 lecun bash -s -- "$1" "$G" $R <<'E'
act=$1; G=$2; shift 2; me=$(id -u)
u=$(nvidia-smi -i "$G" --query-gpu=uuid,memory.used,utilization.gpu --format=csv,noheader,nounits) || exit 1
a=$(nvidia-smi --query-compute-apps=gpu_uuid,used_memory --format=csv,noheader,nounits) || exit 1
x=$( { echo "$u"; echo "--"; echo "$a"; } | awk -F', ' '/^--/{f=1;next} !f{k=$1;t=$2;m=$3;n++;next} {s[$1]+=$2} END{if(n!=1)exit 1;print t-s[k],m+0}') || exit 1
dn=$(grep -c SLOT_DONE "/home/ubuntu/slocal/gmd_T-2026-12-28/store/logs/slot_$1.log")
p=$(ps -u "$me" -o pid=,pgid=,args= | awk -v r="t_slot.sh $G $*" '$1==$2 && substr($0,length($0)-length(r)+1)==r {print $1}')
if [ -n "$p" ]; then [ "$act" = none ] || kill -"$act" -"$p"; st=$(ps -o stat= -p "$p" | cut -c1); else st=none; fi
echo "$x $dn $st"
E
}
log() { echo "$(date -u '+%F %T') UTC GPU$G $*"; }
o=$(q "${ACT:-none}") || { log "始めの照会が失敗"; exit 1; }
log "始め: 説明できない使用・使用率・枠の終わり・状態 = $o"
[ "${ONCE:-0}" = 1 ] && exit 0
busy=0; idle=0; err=0
while :; do
  if ! o=$(q none) || [ -z "$o" ]; then err=$((err+1)); [ $err -ge 10 ] && { log "照会が続けて失敗したので終わる"; exit 1; }; sleep 30; continue; fi
  err=0; read -r mem util dn st <<<"$o"
  [ "$dn" -ge 1 ] && { log GUARD_DONE; exit 0; }
  [ "$st" = none ] && { log "枠のプロセスが無いのに終わりの記録が無い"; exit 1; }
  if [ "$mem" -ge 1500 ]; then busy=$((busy+1)); idle=0
  elif [ "$st" = T ] && [ "$util" -ge 10 ]; then idle=0; busy=0
  else idle=$((idle+1)); busy=0; fi
  if [ $busy -ge 2 ] && [ "$st" != T ]; then log "STOP（説明できない使用 $mem MiB）→ $(q STOP)"; fi
  if [ $idle -ge 6 ] && [ "$st" = T ]; then log "CONT（説明できない使用 $mem MiB、使用率 $util%）→ $(q CONT)"; fi
  sleep 20
done
