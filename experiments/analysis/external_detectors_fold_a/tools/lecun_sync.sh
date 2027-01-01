#!/usr/bin/env bash
# 道具と折り A の train・val の注釈を lecun の専用フォルダへ写す（test の注釈は写さない）。run の結果の取り込みは lecun_fetch
W=/home/ubuntu/slocal/edf_T-2027-01-01-external-detectors-fold-a; M=/home/ubuntu/slocal2/m2; A=data/annotations/egosurgery_tool_folds/A
ssh -o BatchMode=yes lecun "mkdir -p $W/m2/$A $W/m2/experiments/analysis/external_detectors_fold_a/{tools,records}"
rsync -a "$M/experiments/analysis/external_detectors_fold_a/tools/" lecun:$W/m2/experiments/analysis/external_detectors_fold_a/tools/
rsync -a "$M/$A/instances_train.json" "$M/$A/instances_val.json" lecun:$W/m2/$A/
