#!/usr/bin/env bash
# 自動生成: この実験を起動したコマンドの記録
# 生成日時: 2026-12-07T23:08:05+00:00
python /home/ubuntu/slocal2/m2/scripts/stage2pilot/dp_train.py train --type GR --gr-dir /home/ubuntu/slocal2/stage2pilot_store/offline_redo_aux_arms/inputs/grasp_hand_graph_t2p --gr-N 30 --gr-L 1 --scope W1 --arm DGH-U-noCF --fixed-epochs 16 --record-epochs 4 8 12 16 --seed 42 --task-id T-2026-12-08-offline-redo-aux-arms-bengio --exp-prefix offredo_grasp_hand_graph_t2p_gr --ckpt-dir /home/ubuntu/slocal2/stage2pilot_store/offline_redo_aux_arms/dp_ckpt --head-ckpt /home/ubuntu/slocal2/stage2pilot_store/offline_redo_aux_arms/inputs/to42/ptower_cmp_002_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed42/checkpoints/best.pth --head-offline
