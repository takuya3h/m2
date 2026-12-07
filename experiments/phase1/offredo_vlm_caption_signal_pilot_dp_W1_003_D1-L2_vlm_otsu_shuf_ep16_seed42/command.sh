#!/usr/bin/env bash
# 自動生成: この実験を起動したコマンドの記録
# 生成日時: 2026-12-07T22:59:05+00:00
python /home/ubuntu/slocal2/m2/scripts/stage2pilot/dp_train.py train --type D1-L2 --arm vlm_otsu_shuf --seed 42 --scope W1 --fixed-epochs 16 --record-epochs 4 8 12 16 --save-last-probs --vlm-dir /home/ubuntu/slocal2/stage2pilot_store/offline_redo_aux_arms/inputs/vlm_caption_signal_pilot/signals --task-id T-2026-12-08-offline-redo-aux-arms-bengio --exp-prefix offredo_vlm_caption_signal_pilot_dp_W1 --ckpt-dir /home/ubuntu/slocal2/stage2pilot_store/offline_redo_aux_arms/dp_ckpt --head-ckpt /home/ubuntu/slocal2/stage2pilot_store/offline_redo_aux_arms/inputs/to42/ptower_cmp_002_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed42/checkpoints/best.pth --head-offline
