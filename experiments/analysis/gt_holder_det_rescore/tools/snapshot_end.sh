#!/usr/bin/env bash
# snapshot.sh と同じ一覧を、追加の測定の出力の置き場（保存先の gt_holder_det_rescore/）を除いて取る。使い方: bash snapshot_end.sh <出力>
set -eu
here=$(cd "$(dirname "$0")" && pwd)
S=/home/ubuntu/slocal2/stage2pilot_store
t=$(mktemp)
sed "s#one \"\$p\" \"/nonexistent\"#one \"\$p\" \"$S/gt_holder_det_rescore/*\"#" "$here/snapshot.sh" > "$t"
grep -q "gt_holder_det_rescore/\*\" \"\$T" "$t"
bash "$t" "$1"
rm -f "$t"
