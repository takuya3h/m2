#!/usr/bin/env bash
# ほかの台（ilya、andrew）で生成し終えた動画の出力の原文（part-*.jsonl）を、bengio の同じ置き場へ取り込む（利用者の指示
# 2026-12-07「ilya の GPU も使って並行して」「andrew の GPU でも並行して」）。bengio の generate の処理がその動画に来たとき part を読んで答えのファイルを書き、
# andrew へ送る。取り込むのはその台の videos_done.txt に載った動画のうち、bengio がまだ始めていないものだけ。
# 既存のファイルは上書きしない（--ignore-existing）。画像と答えのファイルは運ばない。
# 使い方: bash pull_parts.sh <台> <その台が受け持つ動画...>   （全部を取り込むか、bengio に先を越されたら終わる）
set -u
HOST="$1"; shift
S=/home/ubuntu/slocal2/stage2pilot_store/vlm_frame_choice_answers
G=raw/generate-976c9b20eb12a2fa
RS=/home/linuxbrew/.linuxbrew/bin/rsync
SSH="ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ConnectTimeout=20"
LOG=$S/logs/pull_${HOST}.log
mkdir -p "$S/logs"
say() { echo "$(date -u +%FT%TZ) $*" | tee -a "$LOG"; }
# bengio が始めた = 置き場に動画の dir があり、それが本道具の取り込み（目印 .pull_<台>_<動画>）で作ったものでない
bengio_started() { [ -d "$S/$G/$1" ] && ! compgen -G "$S/logs/.pull_*_$1" > /dev/null; }
pending=("$@")
say "start host=$HOST videos=${pending[*]}"
while [ ${#pending[@]} -gt 0 ]; do
  done_remote=$($SSH "$HOST" "cat $S/answers/videos_done.txt 2>/dev/null" || echo "__ssh_failed__")
  rest=()
  for v in "${pending[@]}"; do
    if ! grep -qx "$v" <<<"$done_remote"; then
      if bengio_started "$v"; then
        say "give_up $v: bengio が先に始めた（$HOST の分は取り込まない）"
      else
        rest+=("$v")
      fi
      continue
    fi
    if bengio_started "$v"; then
      say "give_up $v: $HOST は終えたが bengio が先に始めた（取り込まない）"
      continue
    fi
    touch "$S/logs/.pull_${HOST}_$v"
    if $RS -a --ignore-existing -e "$SSH" --rsync-path=$RS --include='part-*.jsonl' --exclude='*' \
        "$HOST:$S/$G/$v/" "$S/$G/$v/"; then
      n=$(cat "$S/$G/$v"/part-*.jsonl | wc -l)
      sums=$(cd "$S/$G/$v" && sha256sum part-*.jsonl | sha256sum | cut -d' ' -f1)
      remote=$($SSH "$HOST" "cd $S/$G/$v && sha256sum part-*.jsonl | sha256sum | cut -d' ' -f1")
      say "pulled $v rows=$n parts_digest=$sums remote_parts_digest=$remote match=$([ "$sums" = "$remote" ] && echo yes || echo no)"
    else
      say "pull_failed $v（次の周回でやり直す）"
      rest+=("$v")
    fi
  done
  pending=("${rest[@]}")
  [ ${#pending[@]} -gt 0 ] && sleep 30
done
say "end"
