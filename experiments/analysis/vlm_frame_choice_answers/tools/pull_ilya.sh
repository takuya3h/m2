#!/usr/bin/env bash
# ilya で生成し終えた動画の出力の原文（part-*.jsonl）を、bengio の同じ置き場へ取り込む（利用者の指示 2026-12-07
# 「ilya の GPU も使って並行して」）。bengio の generate の処理がその動画に来たとき part を読んで答えのファイルを書き、
# andrew へ送る。取り込むのは ilya の videos_done.txt に載った動画のうち、bengio がまだ始めていないものだけ。
# 既存のファイルは上書きしない（--ignore-existing）。画像と答えのファイルは運ばない。
# 使い方: bash pull_ilya.sh <ilya が受け持つ動画...>   （全部を取り込むか、bengio に先を越されたら終わる）
set -u
S=/home/ubuntu/slocal2/stage2pilot_store/vlm_frame_choice_answers
G=raw/generate-976c9b20eb12a2fa
RS=/home/linuxbrew/.linuxbrew/bin/rsync
SSH="ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ConnectTimeout=20"
LOG=$S/logs/ilya_pull.log
mkdir -p "$S/logs"
say() { echo "$(date -u +%FT%TZ) $*" | tee -a "$LOG"; }
# bengio が始めた = 置き場に動画の dir があり、それが本道具の取り込み（目印 .ilya_pull_<動画>）で作ったものでない
bengio_started() { [ -d "$S/$G/$1" ] && [ ! -f "$S/logs/.ilya_pull_$1" ]; }
pending=("$@")
say "start videos=${pending[*]}"
while [ ${#pending[@]} -gt 0 ]; do
  done_ilya=$($SSH ilya "cat $S/answers/videos_done.txt 2>/dev/null" || echo "__ssh_failed__")
  rest=()
  for v in "${pending[@]}"; do
    if ! grep -qx "$v" <<<"$done_ilya"; then
      if bengio_started "$v"; then
        say "give_up $v: bengio が先に始めた（ilya の分は取り込まない）"
      else
        rest+=("$v")
      fi
      continue
    fi
    if bengio_started "$v"; then
      say "give_up $v: ilya は終えたが bengio が先に始めた（取り込まない）"
      continue
    fi
    touch "$S/logs/.ilya_pull_$v"
    if $RS -a --ignore-existing -e "$SSH" --rsync-path=$RS --include='part-*.jsonl' --exclude='*' \
        "ilya:$S/$G/$v/" "$S/$G/$v/"; then
      n=$(cat "$S/$G/$v"/part-*.jsonl | wc -l)
      sums=$(cd "$S/$G/$v" && sha256sum part-*.jsonl | sha256sum | cut -d' ' -f1)
      remote=$($SSH ilya "cd $S/$G/$v && sha256sum part-*.jsonl | sha256sum | cut -d' ' -f1")
      say "pulled $v rows=$n parts_digest=$sums ilya_parts_digest=$remote match=$([ "$sums" = "$remote" ] && echo yes || echo no)"
    else
      say "pull_failed $v（次の周回でやり直す）"
      rest+=("$v")
    fi
  done
  pending=("${rest[@]}")
  [ ${#pending[@]} -gt 0 ] && sleep 30
done
say "end"
