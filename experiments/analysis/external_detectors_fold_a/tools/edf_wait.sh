#!/usr/bin/env bash
# 順番待ちの記録に、新しい DONE・CRASH・FAILED・FOREIGN・SLOT_END が出たら終わる（1 度だけ知らせる）。照会が 10 回続けて失敗しても終わる
R=T-2027-01-01-external-detectors-fold-a; P='DONE|CRASH|FAILED|FOREIGN|SLOT_END'
q() { grep -hE "$P" /home/ubuntu/slocal2/stage2pilot_store/$R/queue/log_gpu*.txt; ssh -o BatchMode=yes -o ConnectTimeout=15 lecun "grep -hE '$P' /home/ubuntu/slocal/edf_T-2027-01-01-external-detectors-fold-a/store/$R/queue/log_gpu*.txt; echo ok"; }
a=$(q); echo "始め: $(echo "$a" | grep -vc '^ok$') 件"; e=0
while sleep 30; do b=$(q); if ! grep -q '^ok$' <<< "$b"; then e=$((e+1)); [ $e -ge 10 ] && { echo "lecun の照会が続けて失敗"; exit 1; }; continue; fi; e=0; [ "$b" != "$a" ] && { diff <(echo "$a") <(echo "$b") | grep '^>'; exit 0; }; done
