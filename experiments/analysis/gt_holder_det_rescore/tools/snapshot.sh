#!/usr/bin/env bash
# 触れてはいけない場所の一覧（経路・大きさ・更新時刻）の sha256 を、場所ごとに 1 行で出す。中身は開かない。
# 使い方: bash snapshot.sh <出力>
cd "$(git rev-parse --show-toplevel)" || exit 1
one() { local n h; h=$(find "$1" \( -type f -o -type l \) -not -path "$2" -printf '%p\t%s\t%T@\n' | LC_ALL=C sort | tee >(wc -l > "$3.n") | sha256sum | cut -c1-32); sleep 0.1; echo "$1 $(cat "$3.n") $h" > "$3"; }
T=$(mktemp -d); i=0
for p in data third_party tools scripts src /home/ubuntu/slocal2/stage2pilot_store .venv .venv-*; do i=$((i+1)); one "$p" "/nonexistent" "$T/$i" & done
i=$((i+1)); one experiments "experiments/analysis/gt_holder_det_rescore/*" "$T/$i" &
wait; cat "$T"/[0-9] "$T"/[0-9][0-9] 2>/dev/null | LC_ALL=C sort > "$1"; rm -rf "$T"
