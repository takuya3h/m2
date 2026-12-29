#!/usr/bin/env bash
# 学習 1 本。前の契約の run_one.sh の写しで、変えたのは置き場・設定（渡し方）・view・起動の道具だけ。学習率 5e-4、4 epoch 固定
#   run_one.sh <run の名前> <A|B|C> <view の名前（G4、P4、P4-sh42 など。C は C）> <seed>     GPU は CUDA_VISIBLE_DEVICES
set -uo pipefail
RUN=$1; FORM=$2; VIEW=$3; SEED=$4
source "$(dirname "$0")/gmp_env.sh"
cd $M
export GMD_RUN=$RUN
CFG=$O/configs/gmp_$FORM.py; VD=$S0/maps; [ "$VIEW" = C ] && VD=$S/maps
WORK=$S/runs/$RUN
[ -e "$WORK" ] && { echo "既に在る: $WORK" >&2; exit 4; }
export T1B_MODEL_CFG=$CFG T1B_WORK_DIR=$WORK
mkdir -p $WORK
date -u '+%Y-%m-%d %H:%M:%S UTC' > $WORK/start.txt
hostname > $WORK/host.txt
nvidia-smi --query-compute-apps=gpu_uuid,pid,used_memory --format=csv > $WORK/gpu_at_start.txt
nvidia-smi --query-gpu=index,uuid,memory.used,power.limit --format=csv >> $WORK/gpu_at_start.txt
echo "CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES" >> $WORK/gpu_at_start.txt
sha256sum scripts/grasppilot/pd_grasp.py scripts/grasppilot/pd_grasp_model.py scripts/grasppilot/grasp_signals.py scripts/train_t1b.py $O0/tools/t_run.py $CFG $O/tools/gmp_run.py $O/tools/gmp_model.py $O/tools/gmp_view.py $O/tools/run_one.sh > $WORK/code_sha256.txt
sha256sum $VD/view_${VIEW}_train.json $VD/view_${VIEW}_val.json > $WORK/view_sha256.txt
git rev-parse HEAD > $WORK/code_commit.txt
(cd $M/third_party/Relation-DETR && python -c "import torch, models.bricks.ms_deform_attn as m; print('[env] torch', torch.__version__, 'cuda', torch.cuda.is_available(), 'ms_deform_attn_ext', m._C is not None)") > $WORK/env_check.txt 2>&1
python $O/tools/gmp_run.py --seed $SEED --trainable film --task-id T-2026-12-29-grasp-mask-passing-ways --run-name $RUN \
  --det-ckpt $M/experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth \
  --grasp-map pred --grasp-pred-train $VD/view_${VIEW}_train.json --grasp-pred-val $VD/view_${VIEW}_val.json \
  --epochs 4 --fixed-epochs --amp bf16 --film-lr 0.0005 --ckpt-dir $S/ckpt/$RUN --save-trainable-only --save-trainable-each-epoch --print-freq 500 > $WORK/train.log 2>&1
RC=$?
date -u '+%Y-%m-%d %H:%M:%S UTC' > $WORK/end.txt
echo $RC > $WORK/exit_code.txt
D=$O/runs/$RUN; mkdir -p $D/logs
for f in config.yaml command.sh git_commit.txt metrics.json per_class_ap.json t1b_result.json start.txt end.txt exit_code.txt host.txt gpu_at_start.txt env_check.txt code_sha256.txt code_commit.txt view_sha256.txt; do [ -f $WORK/$f ] && cp $WORK/$f $D/; done
cp $WORK/logs/val_metrics_by_epoch.json $D/logs/ 2>/dev/null
grep -E '^\[t1b\]\[ep|gpu_max_memory' $WORK/train.log > $D/progress.txt
exit $RC
