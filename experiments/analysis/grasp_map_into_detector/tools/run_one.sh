#!/usr/bin/env bash
# 学習 1 本。前の測定の台本（scripts/grasppilot/run_pd_grasparms.sh）の写しで、変えたのは置き場・見取り・設定・学習率・長さ・起動の道具（t_run.py）だけ
#   run_one.sh <run の名前> <見取りの条件> <seed> <epoch> <学習率> <c5|c345> [追加の引数]     GPU は CUDA_VISIBLE_DEVICES
set -uo pipefail
RUN=$1; VIEW=$2; SEED=$3; EPOCHS=$4; LR=$5; LV=$6; shift 6
source "$(dirname "$0")/env_det.sh"
cd $M
export PYTHONPATH=$O/tools GMD_RUN=$RUN
case $LV in c5) CFG=$M/configs/stage2pilot/pd_graspmap_pred5.py ;; c345) CFG=$O/configs/pd_graspmap_pred5_c345.py ;; *) exit 2 ;; esac
WORK=$S/runs/$RUN
[ -e "$WORK" ] && { echo "既に在る: $WORK" >&2; exit 4; }
export T1B_MODEL_CFG=$CFG T1B_WORK_DIR=$WORK
mkdir -p $WORK
date -u '+%Y-%m-%d %H:%M:%S UTC' > $WORK/start.txt
hostname > $WORK/host.txt
nvidia-smi --query-compute-apps=gpu_uuid,pid,used_memory --format=csv > $WORK/gpu_at_start.txt
nvidia-smi --query-gpu=index,uuid,memory.used,power.limit --format=csv >> $WORK/gpu_at_start.txt
echo "CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES" >> $WORK/gpu_at_start.txt
sha256sum scripts/grasppilot/pd_grasp.py scripts/grasppilot/pd_grasp_model.py scripts/grasppilot/grasp_signals.py scripts/train_t1b.py $CFG $O/tools/t_run.py $O/tools/gmd_model.py $O/tools/run_one.sh > $WORK/code_sha256.txt
sha256sum $S/maps/view_${VIEW}_train.json $S/maps/view_${VIEW}_val.json > $WORK/view_sha256.txt
echo "${GMD_COMMIT:-$(git rev-parse HEAD)}" > $WORK/code_commit.txt
(cd $M/third_party/Relation-DETR && python -c "import torch, models.bricks.ms_deform_attn as m; print('[env] torch', torch.__version__, 'cuda', torch.cuda.is_available(), 'ms_deform_attn_ext', m._C is not None)") > $WORK/env_check.txt 2>&1
python $O/tools/t_run.py --seed $SEED --trainable film --task-id T-2026-12-28-grasp-map-into-detector --run-name $RUN \
  --det-ckpt $M/experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth \
  --grasp-map pred --grasp-pred-train $S/maps/view_${VIEW}_train.json --grasp-pred-val $S/maps/view_${VIEW}_val.json \
  --epochs $EPOCHS --fixed-epochs --amp bf16 --film-lr $LR --ckpt-dir $S/ckpt/$RUN --save-trainable-only --save-trainable-each-epoch --print-freq 500 "$@" > $WORK/train.log 2>&1
RC=$?
date -u '+%Y-%m-%d %H:%M:%S UTC' > $WORK/end.txt
echo $RC > $WORK/exit_code.txt
D=$O/runs/$RUN; mkdir -p $D/logs
for f in config.yaml command.sh git_commit.txt metrics.json per_class_ap.json t1b_result.json start.txt end.txt exit_code.txt host.txt gpu_at_start.txt env_check.txt code_sha256.txt code_commit.txt view_sha256.txt; do [ -f $WORK/$f ] && cp $WORK/$f $D/; done
cp $WORK/logs/val_metrics_by_epoch.json $D/logs/ 2>/dev/null
exit $RC
