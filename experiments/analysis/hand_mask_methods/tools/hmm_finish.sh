#!/usr/bin/env bash
# 段 F の値の集計。bengio の出力（学習の記録、val の予測、車線の記録）を andrew の保存先へ写し、値を集めて REPORT.md を作り直す。何度動かしてもよい。大きい重みは写さない。使い方: hmm_finish.sh <repo の根>
set -euo pipefail
R=$1; P=/home/ubuntu/slocal2/stage2pilot_store/hand_mask_methods; T=$R/experiments/analysis/hand_mask_methods/tools; REC=$R/experiments/analysis/hand_mask_methods/records
S="ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no"; PY="$R/.venv/bin/python"
cd "$R"; export PYTHONPATH=src
for r in hmm_C3_seed42 hmm_C4_seed42 hmm_S1_seed42 hmm_S1_seed42_par; do
  $S bengio "[ -d $P/runs/$r ]" && { mkdir -p $P/runs/$r; rsync -a -e "$S" --exclude='*.pt' --exclude='*.pth' bengio:$P/runs/$r/ $P/runs/$r/; } || echo "まだ無い: $r"
done
for r in hmm_C3_seed42 hmm_C4_seed42; do
  $S bengio "[ -d $P/ckpt/$r ]" && { mkdir -p $P/ckpt/$r; rsync -a -e "$S" --include='preds_*.json' --exclude='*' bengio:$P/ckpt/$r/ $P/ckpt/$r/; } || echo "まだ無い: $r"
done
[ "${QUEUE:-0}" = 1 ] && rsync -a -e "$S" --include='bengio?.jsonl' --exclude='*' bengio:$P/queue/ $P/queue/
$PY $T/hmm_collect.py eval > $P/logs/collect_eval.log 2>&1 & a=$!
$PY $T/hmm_collect.py runs time > $P/logs/collect_runs.log 2>&1 & b=$!
$PY $T/hmm_clsacc.py > $P/logs/collect_cls.log 2>&1 & c=$!
$PY $T/hmm_eval.py controls --mask-pred $P/ckpt/ght15_hmm_C2_seed42/preds_best.json --box-pred $P/runs/det_dfine4_seed42/pred_val.json --cls-pred $P/runs/det_dfine1_seed42/pred_val_P2.json --out $REC/controls.json > $P/logs/collect_controls.log 2>&1 & d=$!
for p in $a $b $c $d; do wait $p; done
$PY $T/hmm_report.py
grep -E '^(baseline|C-|S-|D[12])' $P/logs/collect_eval.log
