# audit — 6 工程の Jaccard を andrew の記録から取り出す（読むだけ）

ホスト `Andrew`（`hostname` の出力）。時刻は UTC で記録し、JST は +9 時間。
書いた場所は phase0（01d7cfce）から作った worktree `/home/ubuntu/slocal2/m2-wt-sixphase`（枝 `feat/six-phase-jaccard-from-records`）。
主の作業ツリー `/home/ubuntu/slocal2/m2` は別の契約の枝（`feat/remeasure-vlm-reread-joint-arms-folda`）と未追跡の作業を抱えていたので触らず、
data/ と版管理に無い run の記録だけをそこから読んだ。`scripts/stage2pilot/common.py` は主の作業ツリーと phase0 で差が無い（`diff` の出力なし）。

## 手書きの部: 命令とその出力（要点）

### 1. 入力の指紋（worktree の版管理の写し）

```
$ sha256sum experiments/analysis/reclass1_offline_ptower_folda/ptower_compare.json experiments/analysis/conv_epoch_history_extract/epochs.csv
73bf12e581e3a0c4bffa9fcc3d0b1f09e4a5c99d9364ab1f384144cb91d4da8e  experiments/analysis/reclass1_offline_ptower_folda/ptower_compare.json
b69ca9441d55035365e8cd1638d69783e757b44bf466fc891bf540a91f023fe7  experiments/analysis/conv_epoch_history_extract/epochs.csv
```

### 2. A の置き場（REPORT §10 の記載）

```
$ ls /home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda/ptower_compare/runs/phase1
ptower_cmp_001_…_TC_seed42 … ptower_cmp_010_…_TO_seed1024   （10 個。exp_id は ptower_compare.json の rows と同じ）
$ cat …/ptower_cmp_001_…_TC_seed42/per_class_ap.json
{"anesthesia": 0.9603960396039604, "closure": 0.7539823008849558, "design": 0.9615384615384616, "disinfection": 0.0,
 "dissection": 0.7792207792207793, "dressing": 0.7692307692307693, "hemostasis": 0.3614457831325301,
 "incision": 0.8477157360406091, "irrigation": 0.0}
$ ls …/ptower_cmp_001_…_TC_seed42/predictions …/logs
（どちらも空。A は per_class_ap.json だけを使った）
```

`scripts/stage1_ptower.py` 655 行は `manager.log_per_class_ap(best["phase_per_class_jaccard"])`（最良の epoch の工程別 Jaccard）。

### 3. B の run の記録の形

```
$ ls experiments/phase1/grasp_hand_graph_arm_002_GR-W1-N10-L1_D_conv_seed42/{logs,predictions}   （主の作業ツリー）
logs: history.json
predictions: val_probs_best.npz val_probs_last.npz
$ git ls-files experiments/phase1/grasp_hand_graph_arm_002_GR-W1-N10-L1_D_conv_seed42
command.sh config.yaml git_commit.txt metrics.json metrics_last.json notes.md per_class_ap.json server.txt wandb_run.json
$ cat …/command.sh
python scripts/stage2pilot/dp_train.py train --type GR … --scope W1 --arm D --seed 42 --converge --task-id T-2026-11-20-grasp-hand-graph-pilot
  --exp-prefix grasp_hand_graph_arm --ckpt-dir /home/ubuntu/slocal2/stage2pilot_store/grasp_hand_graph/dp_ckpt --save-last-probs
$ python -c "…history.json の 1 行目…"
{"epoch": 1, "train_loss": …, "val_jaccard": 0.742275763619129, "val_accuracy": 0.8811881188118812, "iface_l2": …, "lr": [0.0005], "improved": true, …}
```

`scripts/stage2pilot/dp_train.py`:
- 1054–1055 行: `--record-epochs` は `--fixed-epochs` と組でなければ `SystemExit`
- 848–851 行: `--record-epochs` のときだけ `record_epoch`（`metrics_ep<E>.json`・`val_probs_ep<E>.npz`）。`tracking.log`（W&B）は `train/loss`・`val/jaccard`・`val/accuracy`（と gate）だけ
- 906–916 行: 最良の回の `per_class_ap.json`・`val_probs_best.npz`、`--save-last-probs` のとき最後の回の `metrics_last.json`・`val_probs_last.npz`

### 4. 探した木

```
$ for d in /home/ubuntu/m2-* /home/ubuntu/slocal2/m2* /home/ubuntu/slocal1; do … ls -d $d/experiments/phase1; done
experiments/phase1 が在る: /home/ubuntu/m2-evidence-h, /home/ubuntu/slocal2/m2, m2-four-andrew, m2-four-andrew-smoke, m2-s2fix-wt-andrewtest（と本 worktree）
無い: /home/ubuntu/m2-evacuated, m2-hold, m2-scratch, /home/ubuntu/slocal2/m2-incoming, /home/ubuntu/slocal1
```

前の 5 つは `experiments/phase1/<run>` の階層で引き、後の 4 つ（m2-incoming 含む）と `stage2pilot_store` 全体は os.walk で名前が run と完全一致するディレクトリを探した。
本 worktree の `experiments/phase1` は版管理の写しだけ（logs/・predictions/ が無い）なので探す対象から外した。

### 5. 計算（1 回の命令。GPU は使わない）

```
$ touch $SCRATCH/start_marker   # 2026-12-07T21:59:38+00:00（JST 2026-12-08 06:59:38）
$ cd experiments/analysis/six_phase_jaccard_andrew_records
$ PYTHONPATH=/home/ubuntu/slocal2/m2/src /home/ubuntu/slocal2/m2/.venv/bin/python tools/sixph.py all --audit-head <この手書きの部> [--pr <URL>]
（標準出力は下の「集計」と同じ JSON。A_check_a 10、A_controls {a_perturb_mismatch 10, b_dressing_changed_six 0, b_other_changed_six 10, c_extra_phase_mismatch 10, n 10}）
```

印より前に同じ道具を一度回した（同じく読むだけ。出力は上書きした）。

### 6. 記録を変えていないことの確かめ

```
$ find /home/ubuntu/slocal2/stage2pilot_store -newer $SCRATCH/start_marker -type f | awk -F/ '{print $6}' | sort | uniq -c
     11 remeasure_vlm_reread_joint_arms_folda
$ find <B の 344 run の在り処> -newer $SCRATCH/start_marker -type f | wc -l
0
```

store の 11 個は同じ時間帯に別の契約（remeasure_vlm_reread_joint_arms_folda）が GPU で回している run の書き込みで、本分析の道具は書いていない
（道具が書くのは本ディレクトリの a.json・b.json・RESULT.md・audit.md だけ）。A の置き場（reclass1_offline_ptower_folda）は 0 個。
`nvidia-smi` に見える python は同じ別の契約のもので、本分析の命令は CUDA を使わない（numpy の argmax と PhaseEvaluator だけ）。

### 7. PR（完了判定 f）

```
$ gh pr view feat/six-phase-jaccard-from-records --json number,url,baseRefName,isDraft,headRefName
{"baseRefName":"phase0","headRefName":"feat/six-phase-jaccard-from-records","isDraft":false,"number":330,"url":"https://github.com/takuya3h/m2/pull/330"}
```

base は phase0、Draft ではない。


## 生成部（`tools/sixph.py all` が書いた。手で写していない）

### 探した木

- 作業ツリー: `/home/ubuntu/slocal2/m2/experiments/phase1/<run>`
- 作業ツリー: `/home/ubuntu/slocal2/m2-four-andrew/experiments/phase1/<run>`
- 作業ツリー: `/home/ubuntu/slocal2/m2-four-andrew-smoke/experiments/phase1/<run>`
- 作業ツリー: `/home/ubuntu/slocal2/m2-s2fix-wt-andrewtest/experiments/phase1/<run>`
- 作業ツリー: `/home/ubuntu/m2-evidence-h/experiments/phase1/<run>`
- 全探索: `/home/ubuntu/slocal2/stage2pilot_store`
- 全探索: `/home/ubuntu/m2-hold`
- 全探索: `/home/ubuntu/m2-scratch`
- 全探索: `/home/ubuntu/m2-evacuated`
- 全探索: `/home/ubuntu/slocal2/m2-incoming`

### 集計（b.json の summary）

```json
{
 "n_runs": 344,
 "n_cells": 1376,
 "n_present": 52,
 "n_absent": 1324,
 "sum_equals_runs_x4": true,
 "by_epoch_kind": {
  "4": {
   "absent": 313,
   "best_per_class+val_probs_best": 31
  },
  "8": {
   "absent": 329,
   "best_per_class+val_probs_best": 15
  },
  "12": {
   "absent": 341,
   "best_per_class+val_probs_best": 3
  },
  "16": {
   "absent": 341,
   "best_per_class+val_probs_best": 3
  }
 },
 "runs_without_dir": [],
 "n_dirs_per_run": {
  "1": 344
 },
 "hierarchy_mismatch": [],
 "record_epochs_flag_runs": 0,
 "fixed_epochs_flag_runs": 0,
 "has_counts": {
  "per_class_ap.json": 344,
  "metrics_last.json": 344,
  "logs/history.json": 344,
  "predictions/val_probs_best.npz": 344,
  "predictions/val_probs_last.npz": 344
 },
 "epoch_files_anywhere": 1988,
 "epoch_files_dirs_in_set": [],
 "control_d_best_epoch_hits": 344,
 "control_d_fake_epoch_hits": 0,
 "check_e_equal": 52,
 "check_e_n_with_per_class": 52,
 "check_e_probs_equal": 52,
 "check_e_n_with_probs": 52,
 "control_e_mismatch": 52,
 "control_e_n": 52
}
```

### epoch ごとの記録を持つ run（探した範囲。B の集合の外）

- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_ep4chk_001_GR-W1-N10-L1_DGH-noCF_ep4_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_ep4chk_002_GR-W2-N10-L1_DGH-noCF_ep4_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_ep4chk_003_GR-W3-N10-L1_DGH-noCF_ep4_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_ep4chk_tp_W1_001_D1-L1_pred_noCF_ep4_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_ep4chk_tp_W2_001_D1-L1_pred_noCF_ep4_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_ep4chk_tp_W3_001_D1-L1_pred_noCF_ep4_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_001_GR-W3-N10-L1_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_002_GR-W1-N10-L1_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_003_GR-W2-N10-L1_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_004_GR-W1-N30-L1_D-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_005_GR-W1-N10-L1_D-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_006_GR-W1-N10-L1_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_007_GR-W1-N10-L1_D-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_008_GR-W1-N10-L1_DG-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_009_GR-W1-N30-L1_D-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_010_GR-W1-N30-L1_D-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_011_GR-W1-N10-L1_D-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_012_GR-W1-N30-L1_DG-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_013_GR-W1-N10-L1_DH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_014_GR-W1-N30-L1_DG-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_015_GR-W1-N10-L1_DG-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_016_GR-W1-N10-L1_DH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_017_GR-W1-N30-L1_DH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_018_GR-W1-N10-L1_DG-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_019_GR-W1-N30-L1_DG-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_020_GR-W1-N30-L1_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_021_GR-W1-N30-L1_DH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_022_GR-W1-N30-L2_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_023_GR-W1-N10-L1_DH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_024_GR-W1-N10-L2_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_025_GR-W1-N10-L1_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_026_GR-W1-N10-L2_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_027_GR-W1-N30-L1_DH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_028_GR-W1-N30-L1_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_029_GR-W1-N30-L1_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_030_GR-W1-N30-L2_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_031_GR-W1-N30-L2_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_032_GR-W1-N10-L1_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_033_GR-W1-N10-L2_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_034_GR-W1-N10-L2_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_035_GR-W1-N10-L1_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_036_GR-W1-N30-L1_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_037_GR-W1-N30-L1_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_038_GR-W1-N30-L2_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_039_GR-W1-N30-L2_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_040_GR-W1-N10-L1_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_041_GR-W1-N10-L2_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_042_GR-W1-N10-L1_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_043_GR-W1-N10-L2_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_044_GR-W1-N30-L1_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_045_GR-W1-N30-L1_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_046_GR-W1-N30-L2_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_047_GR-W1-N30-L2_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_048_GR-W1-N30-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_049_GR-W1-N10-L2_D-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_050_GR-W1-N10-L1_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_051_GR-W1-N10-L2_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_052_GR-W2-N30-L1_D-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_053_GR-W2-N10-L1_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_054_GR-W2-N10-L1_D-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_055_GR-W2-N10-L1_D-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_056_GR-W2-N30-L1_D-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_057_GR-W2-N10-L1_DG-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_058_GR-W2-N30-L1_D-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_059_GR-W2-N10-L1_D-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_060_GR-W2-N30-L1_DG-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_061_GR-W2-N30-L1_DG-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_062_GR-W2-N10-L1_DH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_063_GR-W2-N10-L1_DG-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_064_GR-W2-N30-L1_DH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_065_GR-W2-N10-L1_DH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_066_GR-W2-N10-L1_DG-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_067_GR-W2-N30-L1_DG-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_068_GR-W2-N30-L1_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_069_GR-W2-N30-L1_DH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_070_GR-W2-N30-L2_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_071_GR-W2-N10-L1_DH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_072_GR-W2-N10-L2_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_073_GR-W2-N10-L1_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_074_GR-W2-N10-L2_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_075_GR-W2-N30-L1_DH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_076_GR-W2-N30-L1_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_077_GR-W2-N30-L1_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_078_GR-W2-N30-L2_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_079_GR-W2-N30-L2_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_080_GR-W2-N10-L1_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_080_GR-W2-N10-L2_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_081_GR-W2-N10-L2_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_082_GR-W2-N10-L1_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_083_GR-W2-N30-L1_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_084_GR-W2-N30-L1_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_085_GR-W2-N30-L2_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_086_GR-W2-N30-L2_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_087_GR-W2-N10-L1_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_088_GR-W2-N10-L2_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_089_GR-W2-N10-L2_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_090_GR-W2-N10-L1_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_091_GR-W2-N30-L1_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_092_GR-W2-N30-L1_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_093_GR-W2-N30-L2_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_094_GR-W2-N30-L2_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_095_GR-W2-N30-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_096_GR-W2-N10-L2_D-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_097_GR-W2-N10-L2_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_098_GR-W2-N10-L1_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_099_GR-W3-N30-L1_D-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_100_GR-W3-N10-L1_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_101_GR-W3-N10-L1_D-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_102_GR-W3-N10-L1_D-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_103_GR-W3-N10-L1_DG-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_104_GR-W3-N30-L1_D-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_105_GR-W3-N10-L1_D-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_106_GR-W3-N30-L1_D-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_107_GR-W3-N30-L1_DG-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_108_GR-W3-N30-L1_DG-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_109_GR-W3-N10-L1_DH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_110_GR-W3-N10-L1_DG-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_111_GR-W3-N10-L1_DH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_112_GR-W3-N30-L1_DH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_113_GR-W3-N10-L1_DG-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_114_GR-W3-N30-L1_DG-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_115_GR-W3-N30-L1_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_116_GR-W3-N30-L1_DH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_117_GR-W3-N30-L2_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_118_GR-W3-N10-L1_DH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_119_GR-W3-N10-L2_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_120_GR-W3-N10-L1_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_121_GR-W3-N10-L2_DGH-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_122_GR-W3-N30-L1_DH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_123_GR-W3-N30-L1_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_124_GR-W3-N30-L1_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_125_GR-W3-N30-L2_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_126_GR-W3-N30-L2_DGH-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_127_GR-W3-N10-L2_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_128_GR-W3-N10-L1_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_129_GR-W3-N10-L2_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_130_GR-W3-N10-L1_DGH-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_131_GR-W3-N30-L1_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_132_GR-W3-N30-L1_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_133_GR-W3-N30-L2_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_134_GR-W3-N30-L2_DGH-U-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_135_GR-W3-N10-L2_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_136_GR-W3-N10-L1_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_137_GR-W3-N10-L2_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_138_GR-W3-N10-L1_DGH-U-CF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_139_GR-W3-N30-L1_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_140_GR-W3-N30-L1_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_141_GR-W3-N30-L2_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_142_GR-W3-N30-L2_DGH-U-S_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_143_GR-W3-N10-L2_D-noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_144_GR-W3-N30-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_145_GR-W3-N10-L2_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_gr_146_GR-W3-N10-L1_DGH-GT_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_001_D1-L1_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_002_D1-L2_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_003_D1-L1_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_004_D2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_005_D1-L1_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_006_D2_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_007_D1-L2_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_008_D2_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_009_D1-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_010_D3-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_011_D3-L2_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W1_012_D3-L2_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_001_D1-L1_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_002_D1-L1_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_003_D1-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_004_D1-L2_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_005_D1-L1_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_006_D1-L2_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_007_D3-L2_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_008_D2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_009_D2_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_010_D3-L2_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_011_D3-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W2_012_D2_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_001_D1-L1_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_002_D1-L1_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_003_D1-L1_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_004_D2_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_005_D1-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_006_D1-L2_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_007_D2_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_008_D3-L2_pred_noCF_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_009_D3-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_010_D2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_011_D1-L2_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_t2p_tp_W3_012_D3-L2_shuffle_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_001_D2_vlm_ko_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_002_D1-L2_vlm_ko_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_003_D1-L2_vlm_otsu_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_003_D2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_004_D1-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_005_D1-L2_vlm_hei_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_005_D1-L2_vlm_hei_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_006_D1-L2_vlm_ko_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_006_D1-L2_vlm_otsu_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_007_D2_vlm_otsu_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_008_D2_vlm_ko_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_009_D2_vlm_hei_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_010_D2_vlm_otsu_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_011_D2_vlm_hei_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_012_D3-L2_vlm_ko_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_013_D3-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_014_D3-L2_vlm_otsu_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_015_D3-L2_vlm_hei_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_016_D3-L2_vlm_ko_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_017_D3-L2_vlm_otsu_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_018_D3-L2_vlm_hei_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W1_ep4chk_001_D2_vlm_ko_ep4_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_001_D2_vlm_ko_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_002_D1-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_003_D1-L2_vlm_ko_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_004_D1-L2_vlm_otsu_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_005_D1-L2_vlm_hei_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_006_D1-L2_vlm_ko_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_007_D1-L2_vlm_otsu_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_008_D1-L2_vlm_hei_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_009_D2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_010_D2_vlm_otsu_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_011_D2_vlm_hei_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_012_D2_vlm_ko_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_013_D2_vlm_otsu_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_014_D2_vlm_hei_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_015_D3-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_016_D3-L2_vlm_ko_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_017_D3-L2_vlm_otsu_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_018_D3-L2_vlm_hei_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_019_D3-L2_vlm_ko_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_020_D3-L2_vlm_otsu_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_021_D3-L2_vlm_hei_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W2_ep4chk_001_D2_vlm_ko_ep4_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_001_D2_vlm_ko_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_002_D1-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_003_D1-L2_vlm_ko_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_004_D1-L2_vlm_otsu_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_005_D1-L2_vlm_hei_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_006_D1-L2_vlm_ko_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_007_D1-L2_vlm_otsu_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_008_D1-L2_vlm_hei_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_009_D2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_010_D2_vlm_otsu_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_011_D2_vlm_hei_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_012_D2_vlm_ko_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_013_D2_vlm_otsu_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_014_D2_vlm_hei_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_015_D3-L2_empty_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_016_D3-L2_vlm_ko_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_017_D3-L2_vlm_otsu_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_018_D3-L2_vlm_hei_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_019_D3-L2_vlm_ko_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_020_D3-L2_vlm_otsu_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_021_D3-L2_vlm_hei_shuf_ep16_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_W3_ep4chk_001_D2_vlm_ko_ep4_seed42`
- `/home/ubuntu/slocal2/m2/experiments/phase1/vlm_caption_signal_pilot_dp_defaultchk_002_D2_pred_noCF_ep4_seed42`

### A の run（全桁）

| key | exp_id | 7 工程 | 記録の 7 工程 | 一致 | 6 工程 |
|---|---|---|---|---|---|
| TC_42 | ptower_cmp_001_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TC_seed42 | 0.7762185528074379 | 0.7762185528074379 | True | 0.7773831834035493 |
| TO_42 | ptower_cmp_002_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed42 | 0.8478524308761849 | 0.8478524308761849 | True | 0.8224945026888824 |
| TC_123 | ptower_cmp_003_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TC_seed123 | 0.6891638204183245 | 0.6891638204183245 | True | 0.8040244571547119 |
| TO_123 | ptower_cmp_004_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed123 | 0.8055044981921847 | 0.8055044981921847 | True | 0.8008663590019932 |
| TC_456 | ptower_cmp_005_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TC_seed456 | 0.7867431491230029 | 0.7867431491230029 | True | 0.7914302257009745 |
| TO_456 | ptower_cmp_006_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed456 | 0.8678641429486987 | 0.8678641429486987 | True | 0.8525081667734818 |
| TC_789 | ptower_cmp_007_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TC_seed789 | 0.6934677961252966 | 0.6934677961252966 | True | 0.8090457621461794 |
| TO_789 | ptower_cmp_008_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed789 | 0.8449772022565042 | 0.8449772022565042 | True | 0.8330289581881436 |
| TC_1024 | ptower_cmp_009_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TC_seed1024 | 0.6931996130765691 | 0.6931996130765691 | True | 0.7551614533512353 |
| TO_1024 | ptower_cmp_010_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed1024 | 0.8673732172891996 | 0.8673732172891996 | True | 0.8452687535040662 |

### B の在否の全数（1376 区画 = run × epoch）

| task | run | 在り処 | best | last | 回した epoch 数 | 4 | 8 | 12 | 16 |
|---|---|---|---|---|---|---|---|---|---|
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_001_GR-W1-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_001_GR-W1-N10-L1_empty_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_002_GR-W1-N10-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_002_GR-W1-N10-L1_D_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_003_GR-W1-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_003_GR-W1-N10-L1_DG_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_004_GR-W1-N10-L2_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_004_GR-W1-N10-L2_empty_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_005_GR-W1-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_005_GR-W1-N10-L1_DH_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_006_GR-W1-N10-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_006_GR-W1-N10-L2_D_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_007_GR-W1-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_007_GR-W1-N10-L1_DGH_conv_seed42 | 10 | 26 | 26 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_008_GR-W1-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_008_GR-W1-N10-L1_DGH-U_conv_seed42 | 15 | 31 | 31 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_009_GR-W1-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_009_GR-W1-N10-L1_DGH-noCF_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_010_GR-W1-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_010_GR-W1-N10-L1_DGH-GT_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_011_GR-W1-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_011_GR-W1-N10-L2_DH_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_012_GR-W1-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_012_GR-W1-N10-L2_DG_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_013_GR-W1-N30-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_013_GR-W1-N30-L1_empty_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_014_GR-W1-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_014_GR-W1-N10-L2_DGH_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_015_GR-W1-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_015_GR-W1-N10-L2_DGH-noCF_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_016_GR-W1-N30-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_016_GR-W1-N30-L1_D_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_017_GR-W1-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_017_GR-W1-N10-L2_DGH-GT_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_018_GR-W1-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_018_GR-W1-N10-L2_DGH-U_conv_seed42 | 9 | 25 | 25 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_019_GR-W1-N30-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_019_GR-W1-N30-L1_DH_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_020_GR-W1-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_020_GR-W1-N30-L1_DG_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_021_GR-W1-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_021_GR-W1-N30-L1_DGH_conv_seed42 | 20 | 28 | 28 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_022_GR-W1-N30-L2_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_022_GR-W1-N30-L2_empty_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_023_GR-W1-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_023_GR-W1-N30-L1_DGH-GT_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_024_GR-W1-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_024_GR-W1-N30-L1_DGH-U_conv_seed42 | 15 | 31 | 31 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_025_GR-W1-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_025_GR-W1-N30-L1_DGH-noCF_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_026_GR-W1-N30-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_026_GR-W1-N30-L2_D_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_027_GR-W2-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_027_GR-W2-N10-L1_empty_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_028_GR-W1-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_028_GR-W1-N30-L2_DGH_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_029_GR-W1-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_029_GR-W1-N30-L2_DGH-GT_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_030_GR-W1-N30-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_030_GR-W1-N30-L2_DH_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_031_GR-W1-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_031_GR-W1-N30-L2_DG_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_032_GR-W1-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_032_GR-W1-N30-L2_DGH-noCF_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_033_GR-W1-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_033_GR-W1-N30-L2_DGH-U_conv_seed42 | 16 | 32 | 32 | 無 | 無 | 無 | best_per_class+val_probs_best |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_034_GR-W2-N10-L2_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_034_GR-W2-N10-L2_empty_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_035_GR-W2-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_035_GR-W2-N10-L1_DGH_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_036_GR-W2-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_036_GR-W2-N10-L1_DGH-noCF_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_037_GR-W2-N10-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_037_GR-W2-N10-L1_D_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_038_GR-W2-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_038_GR-W2-N10-L1_DGH-GT_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_039_GR-W2-N30-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_039_GR-W2-N30-L1_empty_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_040_GR-W2-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_040_GR-W2-N10-L1_DG_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_041_GR-W2-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_041_GR-W2-N10-L1_DH_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_042_GR-W2-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_042_GR-W2-N10-L1_DGH-U_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_043_GR-W2-N10-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_043_GR-W2-N10-L2_D_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_044_GR-W2-N30-L2_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_044_GR-W2-N30-L2_empty_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_045_GR-W2-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_045_GR-W2-N10-L2_DGH-noCF_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_046_GR-W2-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_046_GR-W2-N10-L2_DGH_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_047_GR-W2-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_047_GR-W2-N10-L2_DGH-GT_conv_seed42 | 31 | 47 | 47 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_048_GR-W2-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_048_GR-W2-N10-L2_DG_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_049_GR-W2-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_049_GR-W2-N10-L2_DH_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_050_GR-W2-N30-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_050_GR-W2-N30-L1_D_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_051_GR-W2-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_051_GR-W2-N10-L2_DGH-U_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_052_GR-W3-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_052_GR-W3-N10-L1_empty_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_053_GR-W2-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_053_GR-W2-N30-L1_DG_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_054_GR-W2-N30-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_054_GR-W2-N30-L2_D_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_055_GR-W2-N30-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_055_GR-W2-N30-L1_DH_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_056_GR-W2-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_056_GR-W2-N30-L1_DGH-noCF_conv_seed42 | 3 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_057_GR-W2-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_057_GR-W2-N30-L1_DGH_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_058_GR-W2-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_058_GR-W2-N30-L1_DGH-GT_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_059_GR-W2-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_059_GR-W2-N30-L1_DGH-U_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_060_GR-W2-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_060_GR-W2-N30-L2_DG_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_061_GR-W3-N10-L2_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_061_GR-W3-N10-L2_empty_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_062_GR-W3-N10-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_062_GR-W3-N10-L1_D_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_063_GR-W2-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_063_GR-W2-N30-L2_DGH-noCF_conv_seed42 | 3 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_064_GR-W2-N30-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_064_GR-W2-N30-L2_DH_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_065_GR-W2-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_065_GR-W2-N30-L2_DGH-U_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_066_GR-W3-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_066_GR-W3-N10-L1_DG_conv_seed42 | 17 | 33 | 33 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_067_GR-W3-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_067_GR-W3-N10-L1_DGH-noCF_conv_seed42 | 10 | 26 | 26 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_068_GR-W2-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_068_GR-W2-N30-L2_DGH_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_069_GR-W3-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_069_GR-W3-N10-L1_DH_conv_seed42 | 15 | 31 | 31 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_070_GR-W2-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_070_GR-W2-N30-L2_DGH-GT_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_071_GR-W3-N30-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_071_GR-W3-N30-L1_empty_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_072_GR-W3-N10-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_072_GR-W3-N10-L2_D_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_073_GR-W3-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_073_GR-W3-N10-L1_DGH-U_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_074_GR-W3-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_074_GR-W3-N10-L2_DGH-noCF_conv_seed42 | 3 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_075_GR-W3-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_075_GR-W3-N10-L2_DG_conv_seed42 | 17 | 33 | 33 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_076_GR-W3-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_076_GR-W3-N10-L2_DH_conv_seed42 | 15 | 31 | 31 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_077_GR-W3-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_077_GR-W3-N10-L1_DGH_conv_seed42 | 13 | 21 | 21 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_078_GR-W3-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_078_GR-W3-N10-L1_DGH-GT_conv_seed42 | 22 | 38 | 38 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_079_GR-W3-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_079_GR-W3-N10-L2_DGH-U_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_080_GR-W3-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_080_GR-W3-N30-L1_DGH-noCF_conv_seed42 | 3 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_081_GR-W3-N30-L2_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_081_GR-W3-N30-L2_empty_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_082_GR-W3-N30-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_082_GR-W3-N30-L1_D_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_083_GR-W3-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_083_GR-W3-N10-L2_DGH_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_084_GR-W3-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_084_GR-W3-N30-L1_DG_conv_seed42 | 35 | 51 | 51 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_085_GR-W3-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_085_GR-W3-N30-L2_DGH-noCF_conv_seed42 | 14 | 30 | 30 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_086_GR-W3-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_086_GR-W3-N30-L1_DGH-U_conv_seed42 | 16 | 32 | 32 | 無 | 無 | 無 | best_per_class+val_probs_best |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_087_GR-W3-N30-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_087_GR-W3-N30-L1_DH_conv_seed42 | 30 | 46 | 46 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_088_GR-W3-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_088_GR-W3-N10-L2_DGH-GT_conv_seed42 | 35 | 51 | 51 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_089_GR-W3-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_089_GR-W3-N30-L1_DGH_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_090_GR-W3-N30-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_090_GR-W3-N30-L2_D_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_091_GR-W3-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_091_GR-W3-N30-L2_DGH-U_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_092_GR-W3-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_092_GR-W3-N30-L2_DG_conv_seed42 | 35 | 51 | 51 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_093_GR-W3-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_093_GR-W3-N30-L2_DGH_conv_seed42 | 14 | 30 | 30 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_094_GR-W3-N30-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_094_GR-W3-N30-L2_DH_conv_seed42 | 30 | 46 | 46 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_095_GR-W3-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_095_GR-W3-N30-L1_DGH-GT_conv_seed42 | 22 | 38 | 38 | 無 | 無 | 無 | 無 |
| T-2026-11-20-grasp-hand-graph-pilot | grasp_hand_graph_arm_096_GR-W3-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_graph_arm_096_GR-W3-N30-L2_DGH-GT_conv_seed42 | 26 | 42 | 42 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_001_IRN-W1-N30-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_001_IRN-W1-N30-L2_D_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_002_IRN-W1-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_002_IRN-W1-N10-L1_DG_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_003_IRN-W1-N10-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_003_IRN-W1-N10-L1_D_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_004_IRN-W1-N10-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_004_IRN-W1-N10-L2_D_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_005_IRN-W1-N30-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_005_IRN-W1-N30-L1_D_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_006_IRN-W1-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_006_IRN-W1-N30-L1_DG_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_007_IRN-W1-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_007_IRN-W1-N10-L2_DG_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_008_IRN-W1-N30-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_008_IRN-W1-N30-L2_DH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_009_IRN-W1-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_009_IRN-W1-N10-L1_DGH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_010_IRN-W1-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_010_IRN-W1-N10-L1_DH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_011_IRN-W1-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_011_IRN-W1-N10-L2_DH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_012_IRN-W1-N30-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_012_IRN-W1-N30-L1_DH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_013_IRN-W1-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_013_IRN-W1-N30-L2_DG_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_014_IRN-W1-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_014_IRN-W1-N30-L1_DGH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_015_IRN-W1-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_015_IRN-W1-N10-L2_DGH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_016_IRN-W1-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_016_IRN-W1-N30-L2_DGH-U_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_017_IRN-W1-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_017_IRN-W1-N10-L1_DGH-noCF_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_018_IRN-W1-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_018_IRN-W1-N10-L1_DGH-U_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_019_IRN-W1-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_019_IRN-W1-N30-L1_DGH-U_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_020_IRN-W1-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_020_IRN-W1-N10-L2_DGH-U_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_021_IRN-W1-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_021_IRN-W1-N30-L2_DGH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_022_IRN-W1-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_022_IRN-W1-N30-L1_DGH-noCF_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_023_IRN-W1-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_023_IRN-W1-N10-L2_DGH-noCF_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_024_IRN-W1-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_024_IRN-W1-N30-L2_DGH-GT_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_025_IRN-W1-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_025_IRN-W1-N10-L1_empty_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_026_IRN-W1-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_026_IRN-W1-N10-L1_DGH-GT_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_027_IRN-W1-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_027_IRN-W1-N30-L1_DGH-GT_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_028_IRN-W1-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_028_IRN-W1-N10-L2_DGH-GT_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_029_IRN-W1-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_029_IRN-W1-N30-L2_DGH-noCF_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_030_IRN-W2-N10-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_030_IRN-W2-N10-L2_D_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_031_IRN-W2-N10-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_031_IRN-W2-N10-L1_D_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_032_IRN-W2-N30-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_032_IRN-W2-N30-L2_D_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_033_IRN-W2-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_033_IRN-W2-N10-L2_DG_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_034_IRN-W2-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_034_IRN-W2-N30-L2_DG_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_035_IRN-W2-N30-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_035_IRN-W2-N30-L1_D_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_036_IRN-W2-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_036_IRN-W2-N30-L1_DG_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_037_IRN-W2-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_037_IRN-W2-N10-L2_DH_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_038_IRN-W2-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_038_IRN-W2-N10-L1_DH_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_039_IRN-W2-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_039_IRN-W2-N10-L1_DG_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_040_IRN-W2-N30-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_040_IRN-W2-N30-L2_DH_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_041_IRN-W2-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_041_IRN-W2-N10-L2_DGH_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_042_IRN-W2-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_042_IRN-W2-N30-L2_DGH_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_043_IRN-W2-N30-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_043_IRN-W2-N30-L1_DH_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_044_IRN-W2-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_044_IRN-W2-N10-L2_DGH-U_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_045_IRN-W2-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_045_IRN-W2-N30-L1_DGH_conv_seed42 | 6 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_046_IRN-W2-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_046_IRN-W2-N10-L1_DGH-U_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_047_IRN-W2-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_047_IRN-W2-N10-L1_DGH_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_048_IRN-W2-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_048_IRN-W2-N10-L2_DGH-noCF_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_049_IRN-W2-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_049_IRN-W2-N30-L2_DGH-U_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_050_IRN-W2-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_050_IRN-W2-N30-L1_DGH-U_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_051_IRN-W2-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_051_IRN-W2-N30-L2_DGH-noCF_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_052_IRN-W2-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_052_IRN-W2-N10-L2_DGH-GT_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_053_IRN-W2-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_053_IRN-W2-N10-L1_DGH-GT_conv_seed42 | 27 | 43 | 43 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_054_IRN-W2-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_054_IRN-W2-N30-L1_DGH-noCF_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_055_IRN-W2-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_055_IRN-W2-N10-L1_DGH-noCF_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_056_IRN-W2-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_056_IRN-W2-N30-L1_DGH-GT_conv_seed42 | 27 | 43 | 43 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_057_IRN-W3-N10-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_057_IRN-W3-N10-L1_D_conv_seed42 | 22 | 30 | 30 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_058_IRN-W2-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_058_IRN-W2-N30-L2_DGH-GT_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_059_IRN-W3-N30-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_059_IRN-W3-N30-L1_D_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_060_IRN-W3-N10-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_060_IRN-W3-N10-L2_D_conv_seed42 | 44 | 52 | 52 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_061_IRN-W2-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_061_IRN-W2-N10-L1_empty_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_062_IRN-W3-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_062_IRN-W3-N10-L1_DG_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_063_IRN-W3-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_063_IRN-W3-N30-L2_DG_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_064_IRN-W3-N30-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_064_IRN-W3-N30-L2_D_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_065_IRN-W3-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_065_IRN-W3-N10-L1_DH_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_066_IRN-W3-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_066_IRN-W3-N30-L1_DG_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_067_IRN-W3-N30-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_067_IRN-W3-N30-L1_DH_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_068_IRN-W3-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_068_IRN-W3-N10-L2_DG_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_069_IRN-W3-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_069_IRN-W3-N10-L1_DGH_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_070_IRN-W3-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_070_IRN-W3-N10-L2_DH_conv_seed42 | 43 | 51 | 51 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_071_IRN-W3-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_071_IRN-W3-N30-L2_DGH_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_072_IRN-W3-N30-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_072_IRN-W3-N30-L2_DH_conv_seed42 | 28 | 44 | 44 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_073_IRN-W3-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_073_IRN-W3-N10-L1_DGH-U_conv_seed42 | 35 | 43 | 43 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_074_IRN-W3-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_074_IRN-W3-N30-L1_DGH_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_075_IRN-W3-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_075_IRN-W3-N30-L1_DGH-U_conv_seed42 | 27 | 43 | 43 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_076_IRN-W3-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_076_IRN-W3-N10-L2_DGH_conv_seed42 | 24 | 32 | 32 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_077_IRN-W3-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_077_IRN-W3-N10-L1_DGH-noCF_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_078_IRN-W3-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_078_IRN-W3-N30-L2_DGH-noCF_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_079_IRN-W3-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_079_IRN-W3-N30-L1_DGH-noCF_conv_seed42 | 24 | 32 | 32 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_080_IRN-W3-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_080_IRN-W3-N10-L1_DGH-GT_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_081_IRN-W3-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_081_IRN-W3-N10-L2_DGH-noCF_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_082_IRN-W3-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_082_IRN-W3-N30-L2_DGH-U_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_083_IRN-W3-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_083_IRN-W3-N10-L2_DGH-U_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_084_IRN-W3-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_084_IRN-W3-N30-L1_DGH-GT_conv_seed42 | 41 | 49 | 49 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_085_IRN-W3-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_085_IRN-W3-N10-L1_empty_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_086_HiCE-W1-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_086_HiCE-W1-N30-L1_DG_conv_seed42 | 9 | 25 | 25 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_087_HiCE-W1-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_087_HiCE-W1-N10-L2_DG_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_088_HiCE-W1-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_088_HiCE-W1-N30-L2_DG_conv_seed42 | 13 | 29 | 29 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_089_HiCE-W1-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_089_HiCE-W1-N10-L1_DG_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_090_IRN-W3-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_090_IRN-W3-N10-L2_DGH-GT_conv_seed42 | 45 | 61 | 61 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_091_IRN-W3-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_091_IRN-W3-N30-L2_DGH-GT_conv_seed42 | 30 | 46 | 46 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_092_HiCE-W1-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_092_HiCE-W1-N30-L1_DGH-U_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_093_HiCE-W1-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_093_HiCE-W1-N30-L2_DGH_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_094_HiCE-W1-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_094_HiCE-W1-N10-L2_DGH_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_095_HiCE-W1-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_095_HiCE-W1-N10-L2_DGH-U_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_096_HiCE-W1-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_096_HiCE-W1-N30-L2_DGH-U_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_097_HiCE-W1-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_097_HiCE-W1-N10-L1_DGH-U_conv_seed42 | 9 | 25 | 25 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_098_HiCE-W1-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_098_HiCE-W1-N30-L1_DGH-GT_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_099_HiCE-W1-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_099_HiCE-W1-N30-L2_DGH-noCF_conv_seed42 | 12 | 28 | 28 | 無 | 無 | best_per_class+val_probs_best | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_100_HiCE-W1-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_100_HiCE-W1-N10-L2_DGH-noCF_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_101_HiCE-W1-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_101_HiCE-W1-N10-L2_DGH-GT_conv_seed42 | 12 | 20 | 20 | 無 | 無 | best_per_class+val_probs_best | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_102_HiCE-W1-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_102_HiCE-W1-N30-L1_DGH_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_103_HiCE-W1-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_103_HiCE-W1-N30-L2_DGH-GT_conv_seed42 | 12 | 20 | 20 | 無 | 無 | best_per_class+val_probs_best | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_104_HiCE-W1-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_104_HiCE-W1-N10-L1_DGH-GT_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_105_HiCE-W2-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_105_HiCE-W2-N30-L2_DG_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_106_HiCE-W1-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_106_HiCE-W1-N10-L1_DGH_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_107_HiCE-W2-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_107_HiCE-W2-N30-L1_DG_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_108_HiCE-W2-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_108_HiCE-W2-N10-L1_DG_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_109_HiCE-W1-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_109_HiCE-W1-N30-L1_DGH-noCF_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_110_HiCE-W1-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_110_HiCE-W1-N10-L2_DH_conv_seed42 | 3 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_111_HiCE-W2-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_111_HiCE-W2-N10-L1_DGH_conv_seed42 | 14 | 30 | 30 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_112_HiCE-W2-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_112_HiCE-W2-N10-L2_DG_conv_seed42 | 11 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_113_HiCE-W2-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_113_HiCE-W2-N30-L1_DGH-U_conv_seed42 | 10 | 26 | 26 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_114_HiCE-W1-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_114_HiCE-W1-N10-L1_DGH-noCF_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_115_HiCE-W2-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_115_HiCE-W2-N10-L1_DGH-U_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_116_HiCE-W2-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_116_HiCE-W2-N30-L2_DGH-U_conv_seed42 | 3 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_117_HiCE-W2-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_117_HiCE-W2-N30-L1_DGH_conv_seed42 | 14 | 30 | 30 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_118_HiCE-W1-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_118_HiCE-W1-N10-L1_empty_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_119_HiCE-W2-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_119_HiCE-W2-N10-L2_DGH-U_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_120_HiCE-W2-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_120_HiCE-W2-N10-L1_DGH-noCF_conv_seed42 | 3 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_121_HiCE-W2-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_121_HiCE-W2-N30-L2_DGH-GT_conv_seed42 | 14 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_122_HiCE-W2-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_122_HiCE-W2-N30-L1_DGH-GT_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_123_HiCE-W1-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_123_HiCE-W1-N10-L1_DH_conv_seed42 | 3 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_124_HiCE-W2-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_124_HiCE-W2-N30-L2_DGH_conv_seed42 | 27 | 35 | 35 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_125_HiCE-W2-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_125_HiCE-W2-N30-L1_DGH-noCF_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_126_HiCE-W2-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_126_HiCE-W2-N10-L1_DH_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_127_HiCE-W2-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_127_HiCE-W2-N10-L1_DGH-GT_conv_seed42 | 13 | 21 | 21 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_128_HiCE-W2-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_128_HiCE-W2-N10-L2_DGH-GT_conv_seed42 | 14 | 22 | 22 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_129_HiCE-W3-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_129_HiCE-W3-N30-L2_DG_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_130_HiCE-W3-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_130_HiCE-W3-N10-L1_DGH_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_131_HiCE-W2-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_131_HiCE-W2-N10-L2_DGH_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_132_HiCE-W2-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_132_HiCE-W2-N10-L1_empty_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_133_HiCE-W3-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_133_HiCE-W3-N10-L2_DGH_conv_seed42 | 45 | 61 | 61 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_134_HiCE-W3-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_134_HiCE-W3-N10-L2_DG_conv_seed42 | 34 | 42 | 42 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_135_HiCE-W3-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_135_HiCE-W3-N30-L1_DG_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_136_HiCE-W2-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_136_HiCE-W2-N30-L2_DGH-noCF_conv_seed42 | 16 | 32 | 32 | 無 | 無 | 無 | best_per_class+val_probs_best |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_137_HiCE-W3-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_137_HiCE-W3-N30-L2_DGH_conv_seed42 | 9 | 25 | 25 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_138_HiCE-W3-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_138_HiCE-W3-N30-L2_DGH-U_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_139_HiCE-W3-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_139_HiCE-W3-N10-L1_DGH-noCF_conv_seed42 | 28 | 44 | 44 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_140_HiCE-W2-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_140_HiCE-W2-N10-L2_DGH-noCF_conv_seed42 | 3 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_141_HiCE-W3-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_141_HiCE-W3-N30-L1_DGH-U_conv_seed42 | 46 | 54 | 54 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_142_HiCE-W3-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_142_HiCE-W3-N10-L1_DG_conv_seed42 | 15 | 31 | 31 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_143_HiCE-W3-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_143_HiCE-W3-N10-L2_DGH-U_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_144_HiCE-W3-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_144_HiCE-W3-N30-L2_DGH-noCF_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_145_HiCE-W2-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_145_HiCE-W2-N10-L2_DH_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_146_HiCE-W3-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_146_HiCE-W3-N30-L2_DGH-GT_conv_seed42 | 25 | 41 | 41 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_147_HiCE-W3-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_147_HiCE-W3-N10-L2_DGH-noCF_conv_seed42 | 17 | 33 | 33 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_148_HiCE-W3-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_148_HiCE-W3-N30-L1_DGH_conv_seed42 | 29 | 45 | 45 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_149_HiCE-W3-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_149_HiCE-W3-N10-L1_DH_conv_seed42 | 15 | 31 | 31 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_150_HiCE-W3-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_150_HiCE-W3-N10-L1_DGH-U_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_151_HiCE-W3-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_151_HiCE-W3-N10-L2_DGH-GT_conv_seed42 | 31 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_152_HTT-W1-N10-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_152_HTT-W1-N10-L1_D_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_153_HiCE-W3-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_153_HiCE-W3-N30-L1_DGH-GT_conv_seed42 | 46 | 54 | 54 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_154_HiCE-W3-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_154_HiCE-W3-N10-L2_DH_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_155_HTT-W1-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_155_HTT-W1-N10-L1_DH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_156_HTT-W1-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_156_HTT-W1-N10-L2_DG_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_157_HTT-W1-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_157_HTT-W1-N10-L1_DG_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_158_HiCE-W3-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_158_HiCE-W3-N30-L1_DGH-noCF_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_159_HiCE-W3-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_159_HiCE-W3-N10-L1_DGH-GT_conv_seed42 | 40 | 48 | 48 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_160_HTT-W1-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_160_HTT-W1-N10-L1_DGH-U_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_161_HTT-W1-N30-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_161_HTT-W1-N30-L1_D_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_162_HTT-W1-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_162_HTT-W1-N10-L1_DGH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_163_HTT-W1-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_163_HTT-W1-N10-L2_DGH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_164_HTT-W1-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_164_HTT-W1-N30-L1_DG_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_165_HTT-W1-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_165_HTT-W1-N10-L1_DGH-GT_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_166_HTT-W1-N30-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_166_HTT-W1-N30-L1_DH_conv_seed42 | 9 | 25 | 25 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_167_HTT-W1-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_167_HTT-W1-N10-L1_DGH-noCF_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_168_HTT-W1-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_168_HTT-W1-N10-L2_DGH-noCF_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_169_HTT-W1-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_169_HTT-W1-N30-L1_DGH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_170_HTT-W1-N30-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_170_HTT-W1-N30-L2_D_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_171_HTT-W2-N30-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_171_HTT-W2-N30-L2_D_conv_seed42 | 26 | 42 | 42 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_172_HTT-W1-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_172_HTT-W1-N10-L1_empty_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_173_HiCE-W3-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_173_HiCE-W3-N10-L1_empty_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_174_HTT-W2-N10-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_174_HTT-W2-N10-L1_D_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_175_HTT-W1-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_175_HTT-W1-N30-L1_DGH-U_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_176_HTT-W1-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_176_HTT-W1-N30-L1_DGH-noCF_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_177_HTT-W1-N10-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_177_HTT-W1-N10-L2_D_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_178_HTT-W1-N30-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_178_HTT-W1-N30-L2_DH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_179_HTT-W2-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_179_HTT-W2-N10-L1_DH_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_180_HTT-W2-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_180_HTT-W2-N30-L2_DG_conv_seed42 | 14 | 30 | 30 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_181_HTT-W1-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_181_HTT-W1-N30-L1_DGH-GT_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_182_HTT-W2-N10-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_182_HTT-W2-N10-L2_D_conv_seed42 | 26 | 42 | 42 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_183_HTT-W1-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_183_HTT-W1-N10-L2_DH_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_184_HTT-W1-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_184_HTT-W1-N30-L2_DGH-U_conv_seed42 | 13 | 29 | 29 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_185_HTT-W1-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_185_HTT-W1-N30-L2_DG_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_186_HTT-W2-N30-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_186_HTT-W2-N30-L2_DH_conv_seed42 | 26 | 42 | 42 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_187_HTT-W2-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_187_HTT-W2-N10-L2_DG_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_188_HTT-W2-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_188_HTT-W2-N10-L1_DGH-U_conv_seed42 | 14 | 30 | 30 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_189_HTT-W1-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_189_HTT-W1-N10-L2_DGH-U_conv_seed42 | 8 | 24 | 24 | 無 | best_per_class+val_probs_best | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_190_HTT-W2-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_190_HTT-W2-N30-L2_DGH_conv_seed42 | 43 | 51 | 51 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_191_HTT-W1-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_191_HTT-W1-N30-L2_DGH_conv_seed42 | 11 | 27 | 27 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_192_HTT-W1-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_192_HTT-W1-N30-L2_DGH-GT_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_193_HTT-W2-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_193_HTT-W2-N10-L2_DGH_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_194_HTT-W2-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_194_HTT-W2-N10-L2_DH_conv_seed42 | 14 | 30 | 30 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_195_HTT-W1-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_195_HTT-W1-N10-L2_DGH-GT_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_196_HTT-W2-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_196_HTT-W2-N10-L1_DGH-GT_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_197_HTT-W2-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_197_HTT-W2-N30-L1_DG_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_198_HTT-W1-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_198_HTT-W1-N30-L2_DGH-noCF_conv_seed42 | 1 | 17 | 17 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_199_HTT-W2-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_199_HTT-W2-N30-L2_DGH-U_conv_seed42 | 14 | 30 | 30 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_200_HTT-W2-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_200_HTT-W2-N10-L1_DG_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_201_HTT-W2-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_201_HTT-W2-N10-L2_DGH-noCF_conv_seed42 | 38 | 54 | 54 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_202_HTT-W2-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_202_HTT-W2-N10-L2_DGH-U_conv_seed42 | 52 | 68 | 68 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_203_HTT-W2-N30-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_203_HTT-W2-N30-L1_D_conv_seed42 | 4 | 20 | 20 | best_per_class+val_probs_best | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_204_HTT-W2-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_204_HTT-W2-N30-L2_DGH-noCF_conv_seed42 | 18 | 34 | 34 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_205_HTT-W2-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_205_HTT-W2-N30-L2_DGH-GT_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_206_HTT-W3-N30-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_206_HTT-W3-N30-L2_D_conv_seed42 | 17 | 33 | 33 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_207_HTT-W2-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_207_HTT-W2-N30-L1_DGH_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_208_HTT-W2-N30-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_208_HTT-W2-N30-L1_DH_conv_seed42 | 26 | 42 | 42 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_209_HTT-W2-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_209_HTT-W2-N10-L1_DGH_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_210_HTT-W2-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_210_HTT-W2-N30-L1_DGH-noCF_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_211_HTT-W3-N30-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_211_HTT-W3-N30-L1_D_conv_seed42 | 56 | 64 | 64 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_212_HTT-W3-N10-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_212_HTT-W3-N10-L1_D_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_213_HTT-W3-N30-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_213_HTT-W3-N30-L2_DH_conv_seed42 | 15 | 31 | 31 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_214_HTT-W3-N30-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_214_HTT-W3-N30-L1_DG_conv_seed42 | 13 | 29 | 29 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_215_HTT-W2-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_215_HTT-W2-N30-L1_DGH-U_conv_seed42 | 14 | 30 | 30 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_216_HTT-W2-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_216_HTT-W2-N10-L1_DGH-noCF_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_217_HTT-W2-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_217_HTT-W2-N10-L2_DGH-GT_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_218_HTT-W3-N10-L2_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_218_HTT-W3-N10-L2_D_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_219_HTT-W3-N30-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_219_HTT-W3-N30-L2_DGH-U_conv_seed42 | 13 | 21 | 21 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_220_HTT-W3-N10-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_220_HTT-W3-N10-L1_DH_conv_seed42 | 37 | 53 | 53 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_221_HTT-W3-N30-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_221_HTT-W3-N30-L1_DGH_conv_seed42 | 13 | 21 | 21 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_222_HTT-W2-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_222_HTT-W2-N30-L1_DGH-GT_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_223_HTT-W3-N30-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_223_HTT-W3-N30-L2_DGH-GT_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_224_HTT-W2-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_224_HTT-W2-N10-L1_empty_conv_seed42 | 2 | 18 | 18 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_225_HTT-W3-N30-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_225_HTT-W3-N30-L1_DH_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_226_HTT-W3-N30-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_226_HTT-W3-N30-L1_DGH-noCF_conv_seed42 | 13 | 21 | 21 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_227_HTT-W3-N10-L1_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_227_HTT-W3-N10-L1_DG_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_228_HTT-W3-N10-L2_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_228_HTT-W3-N10-L2_DH_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_229_HTT-W3-N30-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_229_HTT-W3-N30-L2_DG_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_230_HTT-W3-N10-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_230_HTT-W3-N10-L1_DGH-U_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_231_HTT-W3-N10-L2_DG_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_231_HTT-W3-N10-L2_DG_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_232_HTT-W3-N30-L1_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_232_HTT-W3-N30-L1_DGH-U_conv_seed42 | 47 | 55 | 55 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_233_HTT-W3-N10-L1_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_233_HTT-W3-N10-L1_DGH_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_234_HTT-W3-N10-L2_DGH-U_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_234_HTT-W3-N10-L2_DGH-U_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_235_HTT-W3-N30-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_235_HTT-W3-N30-L2_DGH_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_236_HTT-W3-N10-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_236_HTT-W3-N10-L1_DGH-GT_conv_seed42 | 40 | 56 | 56 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_237_HTT-W3-N10-L2_DGH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_237_HTT-W3-N10-L2_DGH_conv_seed42 | 21 | 37 | 37 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_238_HTT-W3-N10-L1_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_238_HTT-W3-N10-L1_DGH-noCF_conv_seed42 | 54 | 62 | 62 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_239_HTT-W3-N10-L2_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_239_HTT-W3-N10-L2_DGH-GT_conv_seed42 | 23 | 39 | 39 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_240_HTT-W3-N30-L1_DGH-GT_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_240_HTT-W3-N30-L1_DGH-GT_conv_seed42 | 40 | 56 | 56 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_241_HTT-W3-N30-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_241_HTT-W3-N30-L2_DGH-noCF_conv_seed42 | 29 | 45 | 45 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_242_HTT-W3-N10-L2_DGH-noCF_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_242_HTT-W3-N10-L2_DGH-noCF_conv_seed42 | 24 | 40 | 40 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_arm_243_HTT-W3-N10-L1_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_arm_243_HTT-W3-N10-L1_empty_conv_seed42 | 20 | 36 | 36 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_chk_001_IRN-W1-N30-L2_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_chk_001_IRN-W1-N30-L2_empty_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_chk_002_HiCE-W1-N30-L2_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_chk_002_HiCE-W1-N30-L2_empty_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_chk_003_HTT-W1-N30-L2_empty_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_chk_003_HTT-W1-N30-L2_empty_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_chk_004_HiCE-W1-N30-L1_DH_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_chk_004_HiCE-W1-N30-L1_DH_conv_seed42 | 3 | 19 | 19 | 無 | 無 | 無 | 無 |
| T-2026-11-21-grasp-hand-irn-hice-htt-pilot | grasp_hand_irn_hice_htt_chk_005_HiCE-W1-N10-L1_D_conv_seed42 | /home/ubuntu/slocal2/m2/experiments/phase1/grasp_hand_irn_hice_htt_chk_005_HiCE-W1-N10-L1_D_conv_seed42 | 7 | 23 | 23 | 無 | 無 | 無 | 無 |

### B の在った分（全桁）

| run | epoch | 7 工程 | csv | 確率からの 7 工程 | 6 工程 | 確率からの 6 工程 | 対照の epoch |
|---|---|---|---|---|---|---|---|
| grasp_hand_graph_arm_009_GR-W1-N10-L1_DGH-noCF_conv_seed42 | 8 | 0.7770627880253497 | 0.7770627880253497 | 0.7770627880253497 | 0.7892893020789572 | 0.7892893020789572 | 1 |
| grasp_hand_graph_arm_010_GR-W1-N10-L1_DGH-GT_conv_seed42 | 8 | 0.7814810528796123 | 0.7814810528796123 | 0.7814810528796123 | 0.8067896234212761 | 0.8067896234212761 | 1 |
| grasp_hand_graph_arm_017_GR-W1-N10-L2_DGH-GT_conv_seed42 | 8 | 0.783721140833986 | 0.783721140833986 | 0.783721140833986 | 0.8094030593680454 | 0.8094030593680454 | 1 |
| grasp_hand_graph_arm_023_GR-W1-N30-L1_DGH-GT_conv_seed42 | 8 | 0.7800840441996906 | 0.7800840441996906 | 0.7800840441996906 | 0.8051597799613672 | 0.8051597799613672 | 1 |
| grasp_hand_graph_arm_028_GR-W1-N30-L2_DGH_conv_seed42 | 8 | 0.777152550099477 | 0.777152550099477 | 0.777152550099477 | 0.7784728469109283 | 0.7784728469109283 | 1 |
| grasp_hand_graph_arm_029_GR-W1-N30-L2_DGH-GT_conv_seed42 | 8 | 0.7831493641623493 | 0.7831493641623493 | 0.7831493641623493 | 0.8087359865844692 | 0.8087359865844692 | 1 |
| grasp_hand_graph_arm_033_GR-W1-N30-L2_DGH-U_conv_seed42 | 16 | 0.7809312212234115 | 0.7809312212234115 | 0.7809312212234115 | 0.7764710401452621 | 0.7764710401452621 | 1 |
| grasp_hand_graph_arm_037_GR-W2-N10-L1_D_conv_seed42 | 4 | 0.6874221352262817 | 0.6874221352262817 | 0.6874221352262817 | 0.8019924910973287 | 0.8019924910973287 | 1 |
| grasp_hand_graph_arm_040_GR-W2-N10-L1_DG_conv_seed42 | 4 | 0.6874221352262817 | 0.6874221352262817 | 0.6874221352262817 | 0.8019924910973287 | 0.8019924910973287 | 1 |
| grasp_hand_graph_arm_043_GR-W2-N10-L2_D_conv_seed42 | 4 | 0.6874221352262817 | 0.6874221352262817 | 0.6874221352262817 | 0.8019924910973287 | 0.8019924910973287 | 1 |
| grasp_hand_graph_arm_048_GR-W2-N10-L2_DG_conv_seed42 | 4 | 0.6874221352262817 | 0.6874221352262817 | 0.6874221352262817 | 0.8019924910973287 | 0.8019924910973287 | 1 |
| grasp_hand_graph_arm_050_GR-W2-N30-L1_D_conv_seed42 | 4 | 0.6888960879841015 | 0.6888960879841015 | 0.6888960879841015 | 0.8037121026481184 | 0.8037121026481184 | 1 |
| grasp_hand_graph_arm_054_GR-W2-N30-L2_D_conv_seed42 | 4 | 0.6888960879841015 | 0.6888960879841015 | 0.6888960879841015 | 0.8037121026481184 | 0.8037121026481184 | 1 |
| grasp_hand_graph_arm_073_GR-W3-N10-L1_DGH-U_conv_seed42 | 8 | 0.6815358239137341 | 0.6815358239137341 | 0.6815358239137341 | 0.7951251278993565 | 0.7951251278993565 | 1 |
| grasp_hand_graph_arm_086_GR-W3-N30-L1_DGH-U_conv_seed42 | 16 | 0.6853955565867099 | 0.6853955565867099 | 0.6853955565867099 | 0.7996281493511616 | 0.7996281493511616 | 1 |
| grasp_hand_irn_hice_htt_arm_030_IRN-W2-N10-L2_D_conv_seed42 | 4 | 0.6886839487348188 | 0.6886839487348188 | 0.6886839487348188 | 0.8034646068572885 | 0.8034646068572885 | 1 |
| grasp_hand_irn_hice_htt_arm_031_IRN-W2-N10-L1_D_conv_seed42 | 4 | 0.6877393561076921 | 0.6877393561076921 | 0.6877393561076921 | 0.8023625821256407 | 0.8023625821256407 | 1 |
| grasp_hand_irn_hice_htt_arm_033_IRN-W2-N10-L2_DG_conv_seed42 | 4 | 0.6878342374117753 | 0.6878342374117753 | 0.6878342374117753 | 0.8024732769804045 | 0.8024732769804045 | 1 |
| grasp_hand_irn_hice_htt_arm_035_IRN-W2-N30-L1_D_conv_seed42 | 4 | 0.6867226844599601 | 0.6867226844599601 | 0.6867226844599601 | 0.8011764652032868 | 0.8011764652032868 | 1 |
| grasp_hand_irn_hice_htt_arm_037_IRN-W2-N10-L2_DH_conv_seed42 | 4 | 0.6886839487348188 | 0.6886839487348188 | 0.6886839487348188 | 0.8034646068572885 | 0.8034646068572885 | 1 |
| grasp_hand_irn_hice_htt_arm_038_IRN-W2-N10-L1_DH_conv_seed42 | 4 | 0.6877393561076921 | 0.6877393561076921 | 0.6877393561076921 | 0.8023625821256407 | 0.8023625821256407 | 1 |
| grasp_hand_irn_hice_htt_arm_039_IRN-W2-N10-L1_DG_conv_seed42 | 4 | 0.6877393561076921 | 0.6877393561076921 | 0.6877393561076921 | 0.8023625821256407 | 0.8023625821256407 | 1 |
| grasp_hand_irn_hice_htt_arm_041_IRN-W2-N10-L2_DGH_conv_seed42 | 4 | 0.6878342374117753 | 0.6878342374117753 | 0.6878342374117753 | 0.8024732769804045 | 0.8024732769804045 | 1 |
| grasp_hand_irn_hice_htt_arm_043_IRN-W2-N30-L1_DH_conv_seed42 | 4 | 0.6867226844599601 | 0.6867226844599601 | 0.6867226844599601 | 0.8011764652032868 | 0.8011764652032868 | 1 |
| grasp_hand_irn_hice_htt_arm_044_IRN-W2-N10-L2_DGH-U_conv_seed42 | 4 | 0.6886839487348188 | 0.6886839487348188 | 0.6886839487348188 | 0.8034646068572885 | 0.8034646068572885 | 1 |
| grasp_hand_irn_hice_htt_arm_046_IRN-W2-N10-L1_DGH-U_conv_seed42 | 4 | 0.6875515535250886 | 0.6875515535250886 | 0.6875515535250886 | 0.8021434791126033 | 0.8021434791126033 | 1 |
| grasp_hand_irn_hice_htt_arm_047_IRN-W2-N10-L1_DGH_conv_seed42 | 4 | 0.6877393561076921 | 0.6877393561076921 | 0.6877393561076921 | 0.8023625821256407 | 0.8023625821256407 | 1 |
| grasp_hand_irn_hice_htt_arm_048_IRN-W2-N10-L2_DGH-noCF_conv_seed42 | 4 | 0.6906102232451351 | 0.6906102232451351 | 0.6906102232451351 | 0.8057119271193244 | 0.8057119271193244 | 1 |
| grasp_hand_irn_hice_htt_arm_049_IRN-W2-N30-L2_DGH-U_conv_seed42 | 4 | 0.6878342374117753 | 0.6878342374117753 | 0.6878342374117753 | 0.8024732769804045 | 0.8024732769804045 | 1 |
| grasp_hand_irn_hice_htt_arm_050_IRN-W2-N30-L1_DGH-U_conv_seed42 | 4 | 0.6867226844599601 | 0.6867226844599601 | 0.6867226844599601 | 0.8011764652032868 | 0.8011764652032868 | 1 |
| grasp_hand_irn_hice_htt_arm_051_IRN-W2-N30-L2_DGH-noCF_conv_seed42 | 4 | 0.6901862178047187 | 0.6901862178047187 | 0.6901862178047187 | 0.805217254105505 | 0.805217254105505 | 1 |
| grasp_hand_irn_hice_htt_arm_054_IRN-W2-N30-L1_DGH-noCF_conv_seed42 | 4 | 0.6865346585617322 | 0.6865346585617322 | 0.6865346585617322 | 0.8009571016553543 | 0.8009571016553543 | 1 |
| grasp_hand_irn_hice_htt_arm_055_IRN-W2-N10-L1_DGH-noCF_conv_seed42 | 4 | 0.6875515535250886 | 0.6875515535250886 | 0.6875515535250886 | 0.8021434791126033 | 0.8021434791126033 | 1 |
| grasp_hand_irn_hice_htt_arm_092_HiCE-W1-N30-L1_DGH-U_conv_seed42 | 8 | 0.7739761539119651 | 0.7739761539119651 | 0.7739761539119651 | 0.7898769414687209 | 0.7898769414687209 | 1 |
| grasp_hand_irn_hice_htt_arm_093_HiCE-W1-N30-L2_DGH_conv_seed42 | 8 | 0.7716780932657039 | 0.7716780932657039 | 0.7716780932657039 | 0.7720859806048597 | 0.7720859806048597 | 1 |
| grasp_hand_irn_hice_htt_arm_094_HiCE-W1-N10-L2_DGH_conv_seed42 | 8 | 0.7843476593481745 | 0.7843476593481745 | 0.7843476593481745 | 0.7804568846241523 | 0.7804568846241523 | 1 |
| grasp_hand_irn_hice_htt_arm_095_HiCE-W1-N10-L2_DGH-U_conv_seed42 | 8 | 0.7705822881295418 | 0.7705822881295418 | 0.7705822881295418 | 0.7896376694844655 | 0.7896376694844655 | 1 |
| grasp_hand_irn_hice_htt_arm_096_HiCE-W1-N30-L2_DGH-U_conv_seed42 | 8 | 0.7763733138953423 | 0.7763733138953423 | 0.7763733138953423 | 0.7926736281159945 | 0.7926736281159945 | 1 |
| grasp_hand_irn_hice_htt_arm_099_HiCE-W1-N30-L2_DGH-noCF_conv_seed42 | 12 | 0.7750533908992221 | 0.7750533908992221 | 0.7750533908992221 | 0.7708956227157593 | 0.7708956227157593 | 1 |
| grasp_hand_irn_hice_htt_arm_101_HiCE-W1-N10-L2_DGH-GT_conv_seed42 | 12 | 0.7778800913818592 | 0.7778800913818592 | 0.7778800913818592 | 0.7902428226615519 | 0.7902428226615519 | 1 |
| grasp_hand_irn_hice_htt_arm_102_HiCE-W1-N30-L1_DGH_conv_seed42 | 8 | 0.7716110533691249 | 0.7716110533691249 | 0.7716110533691249 | 0.7767561054738557 | 0.7767561054738557 | 1 |
| grasp_hand_irn_hice_htt_arm_103_HiCE-W1-N30-L2_DGH-GT_conv_seed42 | 12 | 0.7778800913818592 | 0.7778800913818592 | 0.7778800913818592 | 0.7902428226615519 | 0.7902428226615519 | 1 |
| grasp_hand_irn_hice_htt_arm_109_HiCE-W1-N30-L1_DGH-noCF_conv_seed42 | 8 | 0.7689990968026156 | 0.7689990968026156 | 0.7689990968026156 | 0.7704989462697182 | 0.7704989462697182 | 1 |
| grasp_hand_irn_hice_htt_arm_122_HiCE-W2-N30-L1_DGH-GT_conv_seed42 | 4 | 0.6898783398454243 | 0.6898783398454243 | 0.6898783398454243 | 0.8048580631529951 | 0.8048580631529951 | 1 |
| grasp_hand_irn_hice_htt_arm_125_HiCE-W2-N30-L1_DGH-noCF_conv_seed42 | 4 | 0.689435069047665 | 0.689435069047665 | 0.689435069047665 | 0.8043409138889426 | 0.8043409138889426 | 1 |
| grasp_hand_irn_hice_htt_arm_126_HiCE-W2-N10-L1_DH_conv_seed42 | 4 | 0.6905040334609456 | 0.6905040334609456 | 0.6905040334609456 | 0.8055880390377698 | 0.8055880390377698 | 1 |
| grasp_hand_irn_hice_htt_arm_136_HiCE-W2-N30-L2_DGH-noCF_conv_seed42 | 16 | 0.6972362651430816 | 0.6972362651430816 | 0.6972362651430816 | 0.8134423093335951 | 0.8134423093335951 | 1 |
| grasp_hand_irn_hice_htt_arm_145_HiCE-W2-N10-L2_DH_conv_seed42 | 4 | 0.6869927988749144 | 0.6869927988749144 | 0.6869927988749144 | 0.8014915986874 | 0.8014915986874 | 1 |
| grasp_hand_irn_hice_htt_arm_174_HTT-W2-N10-L1_D_conv_seed42 | 4 | 0.6894198268037093 | 0.6894198268037093 | 0.6894198268037093 | 0.8043231312709942 | 0.8043231312709942 | 1 |
| grasp_hand_irn_hice_htt_arm_179_HTT-W2-N10-L1_DH_conv_seed42 | 4 | 0.6909510016695756 | 0.6909510016695756 | 0.6909510016695756 | 0.8061095019478381 | 0.8061095019478381 | 1 |
| grasp_hand_irn_hice_htt_arm_189_HTT-W1-N10-L2_DGH-U_conv_seed42 | 8 | 0.7769686646625668 | 0.7769686646625668 | 0.7769686646625668 | 0.789796775439661 | 0.789796775439661 | 1 |
| grasp_hand_irn_hice_htt_arm_203_HTT-W2-N30-L1_D_conv_seed42 | 4 | 0.6894198268037093 | 0.6894198268037093 | 0.6894198268037093 | 0.8043231312709942 | 0.8043231312709942 | 1 |
