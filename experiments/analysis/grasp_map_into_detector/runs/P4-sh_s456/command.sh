#!/usr/bin/env bash
# 自動生成: この run を起動したコマンドの記録
# 生成日時: 2026-12-28T19:07:08+00:00
python /home/ubuntu/slocal/gmd_T-2026-12-28/m2/experiments/analysis/grasp_map_into_detector/tools/t_run.py --seed 456 --trainable film --task-id T-2026-12-28-grasp-map-into-detector --run-name P4-sh_s456 --det-ckpt /home/ubuntu/slocal/gmd_T-2026-12-28/m2/experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth --grasp-map pred --grasp-pred-train /home/ubuntu/slocal/gmd_T-2026-12-28/store/maps/view_P4-sh456_train.json --grasp-pred-val /home/ubuntu/slocal/gmd_T-2026-12-28/store/maps/view_P4-sh456_val.json --epochs 4 --fixed-epochs --amp bf16 --film-lr 0.0005 --ckpt-dir /home/ubuntu/slocal/gmd_T-2026-12-28/store/ckpt/P4-sh_s456 --save-trainable-only --save-trainable-each-epoch --print-freq 500
