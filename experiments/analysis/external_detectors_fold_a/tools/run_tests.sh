#!/usr/bin/env bash
# 試験をファイルごとの組に分けて同時に走らせ、通らない試験の名前を書く。 run_tests.sh <出力の前置き>（例 start/pytest）
cd "$(git rev-parse --show-toplevel)" || exit 1
source .venv/bin/activate
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=3 NCCL_P2P_DISABLE=1 CLAUDECODE=
O=experiments/analysis/external_detectors_fold_a; P=$O/$1; T=$(mktemp -d); N=9
ls tests/test_*.py | grep -v stage1_ptower_r3_dist > "$T/all"
for k in $(seq 0 $((N-1))); do
  awk -v n=$N -v k="$k" 'NR%n==k' "$T/all" > "$T/f$k"
  python -m pytest -q -p no:cacheprovider --basetemp="$T/bt$k" -rfE $(cat "$T/f$k") > "$T/o$k" 2>&1 &
done
timeout 900 python -m pytest -q -p no:cacheprovider --basetemp="$T/btd" -rfE tests/test_stage1_ptower_r3_dist.py > "$T/od" 2>&1 &
wait
tail -qn1 "$T"/o* > "$P.txt"
grep -hE '^(FAILED|ERROR) ' "$T"/o* | sed 's/ - .*//' | LC_ALL=C sort > "${P}_fail_names.txt"
cat "$P.txt"; cat "${P}_fail_names.txt"; mkdir -p "$2"; cp "$T"/o* "$2"/
