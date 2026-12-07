# 非公式（T-2026-12-08-offline-redo-aux-arms-bengio） DP D1-L2 vlm_otsu_shuf seed 42 W2

受け取り手は確定塔の時間ヘッド（eval、dropout なし）。界面と時間ヘッドの最後の段を学ぶ（W2、受け取り手の学習率 0.0005）。16 epoch 学習し途中で止めない。結果は 16 epoch 目の状態（最良の回を選ばない）。test は通していない。
受け取り手の時間ヘッドを差し替えた: /home/ubuntu/slocal2/stage2pilot_store/offline_redo_aux_arms/inputs/to42/ptower_cmp_002_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed42/checkpoints/best.pth（offline、因果でない TeCNO）。
result epoch 16 / val macro Jaccard 0.699842233466892 / accuracy 0.8838283828382838
epochs 16（停止 None）、学習前 Jaccard 0.8478524308761849
