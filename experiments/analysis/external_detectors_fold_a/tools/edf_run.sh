#!/usr/bin/env bash
# edf_run.sh <GPU の番号（例 0 か 0,1）> <rfdetr|dfine|tinyformer> <edf_det.py の引数...>
# 環境変数は必要なものだけを渡す（LD_LIBRARY_PATH と秘匿の値を渡さない）。GPU が 2 枚なら torchrun で 2 過程に分ける。
G=$1; V=$2; shift 2
if [ "$(hostname)" = lecun ]; then W=/home/ubuntu/slocal/edf_T-2027-01-01-external-detectors-fold-a; M=$W/m2; P=$W/store; else M=/home/ubuntu/slocal2/m2; P=/home/ubuntu/slocal2/stage2pilot_store; fi
B=$M/.venv-$V/bin; T=$M/experiments/analysis/external_detectors_fold_a/tools/edf_det.py
S=$P/T-2027-01-01-external-detectors-fold-a
E=(env -i HOME="$HOME" PATH="$B:/usr/bin:/bin" LANG=C.UTF-8 EDF_M="$M" EDF_PILOT="$P" CUDA_VISIBLE_DEVICES="$G" CUDA_DEVICE_ORDER=PCI_BUS_ID NCCL_P2P_DISABLE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WANDB_MODE=disabled TORCH_HOME="$S/cache/torch" HF_HOME="$S/cache/hf" MPLCONFIGDIR="$S/cache/mpl" ${PYTORCH_CUDA_ALLOC_CONF:+PYTORCH_CUDA_ALLOC_CONF=$PYTORCH_CUDA_ALLOC_CONF})
cd "$S" || exit 1
h=$(ulimit -Hn); [ "$h" = unlimited ] && h=65536; ulimit -n $(( h > 65536 ? 65536 : h ))   # DataLoader の worker が渡すファイル記述子が 1,024 では足りない（lecun で落ちた）
if [[ $G == *,* ]]; then exec "${E[@]}" "$B/python" -m torch.distributed.run --nproc_per_node=2 --master_port="${PORT:-29651}" "$T" "$@"; fi
exec "${E[@]}" "$B/python" "$T" "$@"
