#!/usr/bin/env bash
# 自動生成: この実験を起動したコマンドの記録
# 生成日時: 2026-12-07T22:58:48+00:00
python /home/ubuntu/slocal2/m2/scripts/stage2pilot/dp_train.py train --type GA --arm gtpred_CF --seed 42 --fixed-epochs 4 --grasp-no-flag --grasp-signal-dir /home/ubuntu/slocal2/stage2pilot_store/T-2026-11-05-grasp-tower-rebuild/inputs/probe_signals --grasp-pred-dir /home/ubuntu/slocal2/stage2pilot_store/T-2026-11-05-grasp-tower-rebuild/signals/A --task-id T-2026-12-08-offline-redo-aux-arms-bengio --exp-prefix offredo_grasparms_dp --ckpt-dir /home/ubuntu/slocal2/stage2pilot_store/offline_redo_aux_arms/dp_ckpt --head-ckpt /home/ubuntu/slocal2/stage2pilot_store/offline_redo_aux_arms/inputs/to42/ptower_cmp_002_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed42/checkpoints/best.pth --head-offline
