#!/usr/bin/env bash
# 触れてはいけない場所の一覧（経路・大きさ・更新時刻）の sha256 を、場所ごとに 1 行で出す。中身は開かない。前の契約の snapshot.sh の写しで、違いは除く場所だけ。
# 除くのは本契約の出力の置き場（repo の grasp_hand_only_control/ と、保存先の本契約の名前のフォルダ）。前の契約の置き場は含める。
# 使い方: bash snapshot.sh <出力>
cd "$(git rev-parse --show-toplevel)" || exit 1
S=/home/ubuntu/slocal2/stage2pilot_store
one() { local h; h=$(find "$1" \( -type f -o -type l \) -not -path "$2" -printf '%p\t%s\t%T@\n' | LC_ALL=C sort | tee >(wc -l > "$3.n") | sha256sum | cut -c1-32); sleep 0.2; echo "$1 $(cat "$3.n") $h" > "$3"; }
T=$(mktemp -d); i=0
for p in data third_party tools scripts src configs .venv .venv-*; do i=$((i+1)); one "$p" "/nonexistent" "$T/$i" & done
i=$((i+1)); one "$S" "$S/T-2026-12-30-grasp-hand-only-control/*" "$T/$i" &
i=$((i+1)); one experiments "experiments/analysis/grasp_hand_only_control/*" "$T/$i" &
wait; cat "$T"/[0-9] "$T"/[0-9][0-9] 2>/dev/null | LC_ALL=C sort > "$1"; rm -rf "$T"
