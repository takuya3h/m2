#!/usr/bin/env bash
# 禁止領域と秘匿の検査をして、REPORT.md と RESULT.md を作る。 final.sh <PR の番号か UNKNOWN>（資格情報を読み込んだシェルで）
set -euo pipefail
cd /home/ubuntu/slocal2/m2; O=experiments/analysis/grasp_hand_only_control
for i in 1 2; do
  make -s forbidden-check TASK=T-2026-12-30-grasp-hand-only-control | python -c "
import json,sys; d=json.loads(sys.stdin.read().strip().splitlines()[-1]); n=lambda v: len(v) if isinstance(v,(list,dict)) else v
json.dump({k:n(d[k]) for k in ('status','checked','permitted','violations','errors')}, open('$O/records/forbidden_check.json','w'), indent=1)"
  python $O/tools/checks.py secrets > /dev/null; python $O/tools/report.py $1
done
cat $O/records/forbidden_check.json; tail -c 200 $O/records/secrets_check.json
