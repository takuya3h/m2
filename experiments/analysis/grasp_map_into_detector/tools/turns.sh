#!/usr/bin/env bash
# 1 枚の GPU に載せた自分の run を、止めて（SIGSTOP）1 本ずつ進める。計算の中身と順序は変わらない。 turns.sh <run...>
# 相手は、自分の uid で、引数に t_run.py と --run-name <run> を持つプロセスと、その子だけ
set -u
pids() { for p in $(pgrep -u "$(id -u)" -f "t_run.py .*--run-name $1 "); do [ "$(ps -o comm= -p $p)" = python ] && echo $p; done; }
for r in "$@"; do echo "$(date -u '+%F %T') $r: $(pids $r | tr '\n' ' ')"; done
[ "${DRY:-0}" = 1 ] && exit 0
for r in "${@:2}"; do P=$(pids $r); [ -n "$P" ] && kill -STOP $P && echo "$(date -u '+%F %T') STOP $r"; done
for r in "$@"; do
  P=$(pids $r); [ -n "$P" ] && kill -CONT $P && echo "$(date -u '+%F %T') CONT $r"
  while [ -n "$(pids $r)" ]; do sleep 5; done
  echo "$(date -u '+%F %T') END $r"
done
echo TURNS_DONE
