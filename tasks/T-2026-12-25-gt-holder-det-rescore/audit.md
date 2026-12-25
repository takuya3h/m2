# audit — T-2026-12-25-gt-holder-det-rescore

時刻は JST。道具はすべて `experiments/analysis/gt_holder_det_rescore/tools/`、仮想環境は本体の `.venv`。

## 0. 始める

- 分類: 「通す」（追跡下の変更 0、未追跡 0）。`[task-start] 自動:` の行は無い（無視の一覧への追加も退避もしていない）
- `[task-start] .sync-pause を作成`。`[task-start] 完了。` を確認した
- `make task-validate`: exit 0、WARN なし。`make task-restamp`: 「変更なし（書き換えない）」。注入する節の変化なし、runindex_commit 036d6a60、件数は契約の値と同じ
- `make gpu-acquire`: 「GPU を使わない契約。待たない・常駐を止めない」
- `make task-preflight`: 6 PASS / 0 WARN / 8 SKIP / 0 FAIL。SKIP は P2・P3・P4・P5・P11・P12・P13・P14（宣言が無いか、kind=analysis のため対象外）
- 注入された節は `context/conventions.md` の原文を読んだ（prohibitions、issuer_cautions、env_p0、split、eval_recipe）

開始状態（`start/git_start.txt`、`start/snapshot_start.txt`。一覧は経路・大きさ・更新時刻の hash で、中身は開かない。場所・件数・hash の順）:

```
734f202193c9c6ff98b7fe0b70098f1656a5eb58
feat/gt-holder-det-rescore
?? experiments/analysis/gt_holder_det_rescore/
?? tasks/T-2026-12-25-gt-holder-det-rescore/
2026-12-25T15:00:22+09:00
.venv 34201 11bbb78f7ef517426ae59e04053ea974
.venv-d2 23808 16a7e6649879feb4ad9cc0dfbef42529
.venv-dfine 28582 7bd2d34cb486f38076b2e45fdd90bc98
.venv-relation-detr 21305 2ce7652c82d8aec290d02f4ed430f105
.venv-rfdetr 28084 158e08d0bf267d53d4a890347ce36306
.venv-sam3 20032 52ece9dd77237f837576575346449422
.venv-sam3tr 25048 732b03f52fea8bc558a63276bf421f91
/home/ubuntu/slocal2/stage2pilot_store 156566 c5c1348e25099e4f33d53a75e531e626
data 236180 9e95a5bbfc6c35ae5a6c75460fde615f
experiments 50044 b7d9b50f455f524d3c92ed1decfc7981
scripts 433 ace06894cae2059e0722f9dd3d0c8c37
src 192 929f07a81e1aaf91c138283d0feed777
third_party 319 bb1bc92b1c5d2a237e049df47d7cacfa
tools 47 b0681157b4b3165db8e46d4803726990
```

開始時の試験（14:52）: `CUDA_VISIBLE_DEVICES="" PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider -rfE --continue-on-collection-errors`

```
6 failed, 1064 passed, 5 skipped, 26 warnings in 46.64s
FAILED tests/test_engines.py::test_mmdet_trainer_eval_recipe_in_metrics
FAILED tests/test_fetch_task.py::test_rejects_unknown_file_name
FAILED tests/test_research_logger.py::test_log_run_idempotent
FAILED tests/test_research_logger.py::test_run_logging_invokes_log_run_on_finally
FAILED tests/test_research_logger.py::test_run_logging_no_double_post_on_normal_exit
FAILED tests/test_research_logger.py::test_run_logging_swallows_exception_in_user_block
```

## 1. Task A（G1）

`a_start.py`（記録 `a/materials.json`、`a/repro.json`）。材料の行は、sha256 の先頭 16 桁、記録と一致、1 バイト変えた写しの一致、大きさ、経路の順。

```
323805234ad09bb3 True False 26929542 re/T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/identity/plain_val_preds.json.gz
f0e10398f15e884e True False 69827986 /home/ubuntu/slocal2/m2/experiments/analysis/step0_recipe/pred_val_seed42.json
57763b21b53fec60 True False 69731746 /home/ubuntu/slocal2/m2/experiments/analysis/step0_recipe/pred_val_seed123.json
ae0bac83fe53318d True False 69751493 /home/ubuntu/slocal2/m2/experiments/analysis/step0_recipe/pred_val_seed456.json
fc63621ea496ccdc True False 14801507 /home/ubuntu/slocal2/m2/data/annotations/egosurgery_tool/instances_train.json
db605c06626ff824 True False 2184273 /home/ubuntu/slocal2/m2/data/annotations/egosurgery_tool/instances_val.json
89d9844f3a345378 True False 32550263 ome/ubuntu/slocal2/stage2pilot_store/grasp_hand_towers_tool15/ann/G3f_train.json
4f0550801651332e True False 5213842 /home/ubuntu/slocal2/stage2pilot_store/grasp_hand_towers_tool15/ann/G3f_val.json
091e747eb72c7299 None None 4124167 e/ubuntu/slocal2/stage2pilot_store/grasp_hand_towers_tool15/ann/G3f_records.json
9f4795c597e1d5bb True False 638816639 re/T-2026-10-18-stage2-pilot-folda/signals/cf_det_from_H1/pred_train_top300.json
ad69465f400809ed True False 466795637 re/T-2026-10-18-stage2-pilot-folda/signals/cf_det_from_H2/pred_train_top300.json
{"val": {"images": 1515, "annotations": 4707, "id0": 1, "held": 2628, "held_frames_not_in_ann": 0, "image_sizes_ann": [[1920, 1080]], "image_sizes_held": [[1920, 1080]], "bbox_field_differs_from_mask_rect": 2628, "bbox_field_vs_mask_rect_max_px": 1.0, "videos": ["09", "10"]}, "train": {"images": 9657, "annotations": 32272, "id0": 1, "held": 14708, "held_frames_not_in_ann": 0, "image_sizes_ann": [[1920, 1080]], "image_sizes_held": [[1920, 1080]], "bbox_field_differs_from_mask_rect": 14708, "bbox_field_vs_mask_rect_max_px": 1.0, "videos": ["01", "02", "03", "06", "08", "11", "12", "13", "14", "15"]}}
D-now {"AP": 0.7273450248398429, "record": 0.727345, "equal_4dp": true, "AP_old_evaluate": 0.7273450248398429, "abs_diff_old": 0.0, "missing": ["Retractor"], "images": 1515, "detections": 454500}
D-42 {"AP": 0.7302938994613697, "record": 0.7303, "equal_4dp": true, "AP_old_evaluate": 0.7302938994613697, "abs_diff_old": 0.0, "missing": ["Retractor"], "images": 1515, "detections": 454500}
D-123 {"AP": 0.7291778095772903, "record": 0.7292, "equal_4dp": true, "AP_old_evaluate": 0.7291778095772903, "abs_diff_old": 0.0, "missing": ["Retractor"], "images": 1515, "detections": 454500}
D-456 {"AP": 0.721658691470358, "record": 0.7217, "equal_4dp": true, "AP_old_evaluate": 0.721658691470358, "abs_diff_old": 0.0, "missing": ["Retractor"], "images": 1515, "detections": 454500}
H1 {"AP": 0.35615499733815353, "record": 0.3562, "equal_4dp": true, "AP_old_evaluate": null, "abs_diff_old": null, "missing": [], "images": 5582, "detections": 1674600}
H2 {"AP": 0.4534499735856436, "record": 0.4534, "equal_4dp": true, "AP_old_evaluate": null, "abs_diff_old": null, "missing": [], "images": 4075, "detections": 1222500}
H1+H2 {"AP": 0.4002144086002187, "record": 0.4002, "equal_4dp": true, "AP_old_evaluate": null, "abs_diff_old": null, "missing": [], "images": 9657, "detections": 2897100}
control_score_reversed_in_one_image {"tower": "D-now", "image_id": 0, "AP": 0.7271100316845088, "abs_diff": 0.00023499315533404008}
G1 True sec 55
```

## 2. 契約の語の読み

| 語 | 読み | 値が変わりうるときにしたこと |
|---|---|---|
| mask を囲む長方形（2.2 節） | mask から pycocotools の toBbox で計算した長方形 | 注釈の `bbox` の欄（全部の mask で違い、最大 1 画素）の版も測った |
| IoU | pycocotools の bbox の IoU（前の契約と同じ） | — |
| 組（2.3 節） | 画像と 4 つの座標が完全に同じ予測 | 小数第 3 位まで同じ場合の数も数えた。4 本とも同じ数 |
| K-perm の相手 | 無作為に選んだ 2,628 個の注釈だけを対応づけの相手にする（種 0〜4） | — |
| R-near の「その術具が持たれている」 | 把持の正解の mask を、IoU が最大（0.5 以上）の注釈に結ぶ。クラスは問わない | 同じクラスに限る版も測った |
| K-class | 組に正解のクラスの予測が無いときは、何も変わらない | — |

## 3. Task B（G2）

`measure.py b`（記録 `b/`）。1 行目は数え表の照合、2 行目は対応づけの対照。

```
{"train": {"mismatch": [], "none_min": 34, "none_ge_0": true, "control_one_mask_removed": {"key": "Skewer|右", "mismatch": ["Skewer|右"], "change": -1}}, "val": {"mismatch": [], "none_min": 0, "none_ge_0": true, "control_one_mask_removed": {"key": "Skewer|右", "mismatch": ["Skewer|右"], "change": -1}}, "train_frames_without_grasp_annotation": {"frames": 301, "tool_boxes_counted_as_none": 751, "frames_with_held": 8964}}
{"identity": {"n": 2628, "label_correct": 2628, "same_mask": 2628}, "shifted_half_width_frames_with_one_held": {"n": 374, "none": 374}, "shifted_half_width_all": {"n": 2628, "none": 2611}}
D-now {"groups_exact": 228991, "groups_round3": 228991, "boxes": 228991, "boxes_by_hand": {"なし": 207978, "左": 5205, "右": 13409, "両手": 2399}, "boxes_by_hand_top_score_ge_0.05": {"なし": 11028, "左": 1567, "右": 1967, "両手": 282}, "predictions_by_hand": {"なし": 372493, "左": 24919, "右": 49649, "両手": 7439}, "held_masks": 2628, "held_masks_without_box": 15, "ties_with_different_label": 0, "held_masks_without_iou05_box": 15, "boxes_label_differs_bbox_field_vs_mask_rect": 192, "k_class_boxes_matched": 30669, "k_class_predictions_doubled": 20416}
   {"predictions": 454500, "score_changed": 67240, "changed_outside_target": 0, "group_sum_max_abs_diff": 1.3322676295501878e-15, "all_finite": true} R-main 0.0027325833934124244 bbox欄 0.0027524281168984643
D-42 {"groups_exact": 209955, "groups_round3": 209955, "boxes": 209955, "boxes_by_hand": {"なし": 185865, "左": 5097, "右": 16233, "両手": 2760}, "boxes_by_hand_top_score_ge_0.05": {"なし": 7920, "左": 1438, "右": 1711, "両手": 208}, "predictions_by_hand": {"なし": 363676, "左": 26607, "右": 55139, "両手": 9078}, "held_masks": 2628, "held_masks_without_box": 19, "ties_with_different_label": 0, "held_masks_without_iou05_box": 19, "boxes_label_differs_bbox_field_vs_mask_rect": 174, "k_class_boxes_matched": 31662, "k_class_predictions_doubled": 21783}
   {"predictions": 454500, "score_changed": 73846, "changed_outside_target": 0, "group_sum_max_abs_diff": 1.3322676295501878e-15, "all_finite": true} R-main 0.0025161910355468997 bbox欄 0.00251345490337318
D-123 {"groups_exact": 217778, "groups_round3": 217778, "boxes": 217778, "boxes_by_hand": {"なし": 196389, "左": 4753, "右": 14901, "両手": 1735}, "boxes_by_hand_top_score_ge_0.05": {"なし": 10218, "左": 1499, "右": 1838, "両手": 224}, "predictions_by_hand": {"なし": 370664, "左": 23912, "右": 52912, "両手": 7012}, "held_masks": 2628, "held_masks_without_box": 13, "ties_with_different_label": 0, "held_masks_without_iou05_box": 12, "boxes_label_differs_bbox_field_vs_mask_rect": 210, "k_class_boxes_matched": 30222, "k_class_predictions_doubled": 16939}
   {"predictions": 454500, "score_changed": 68261, "changed_outside_target": 0, "group_sum_max_abs_diff": 1.1102230246251565e-15, "all_finite": true} R-main 0.004301243825245327 bbox欄 0.004180398453001888
D-456 {"groups_exact": 221374, "groups_round3": 221374, "boxes": 221374, "boxes_by_hand": {"なし": 207575, "左": 4424, "右": 7787, "両手": 1588}, "boxes_by_hand_top_score_ge_0.05": {"なし": 10057, "左": 1617, "右": 1698, "両手": 221}, "predictions_by_hand": {"なし": 387374, "左": 23758, "右": 37433, "両手": 5935}, "held_masks": 2628, "held_masks_without_box": 13, "ties_with_different_label": 0, "held_masks_without_iou05_box": 13, "boxes_label_differs_bbox_field_vs_mask_rect": 126, "k_class_boxes_matched": 21143, "k_class_predictions_doubled": 15511}
   {"predictions": 454500, "score_changed": 57203, "changed_outside_target": 0, "group_sum_max_abs_diff": 1.3322676295501878e-15, "all_finite": true} R-main 0.004486946747806031 bbox欄 0.0047096228208575175
{
 "K-zero": {
  "value": {
   "D-now": 0.0,
   "D-42": 0.0,
   "D-123": 0.0,
   "D-456": 0.0
  },
  "ok": true
 },
 "K-swap": {
  "value": {
   "D-now": -0.04028434515476009,
   "D-42": -0.03850230170574609,
   "D-123": -0.0372386216710503,
   "D-456": -0.03210135381172341
  },
  "ok": true
 },
 "K-perm": {
  "value": {
   "D-now": -0.019580263477257654,
   "D-42": -0.02028385064795004,
   "D-123": -0.01956131597956585,
   "D-456": -0.01670305718626699
  },
  "each": {
   "D-now": [
    -0.017550642134021244,
    -0.023396808484861364,
    -0.020226922155388682,
    -0.019138926016218805,
    -0.01758801859579817
   ],
   "D-42": [
    -0.017322488919832235,
    -0.023659210715976764,
    -0.020217277390788824,
    -0.02059903604546165,
    -0.019621240167690734
   ],
   "D-123": [
    -0.019226827191520024,
    -0.019450204492396428,
    -0.021400232954087883,
    -0.01927293168075883,
    -0.018456383579066094
   ],
   "D-456": [
    -0.014742649356072501,
    -0.018176671115663567,
    -0.017162444413166833,
    -0.01697430327905014,
    -0.016459217767381906
   ]
  },
  "ok": true
 },
 "K-class": {
  "value": {
   "D-now": 0.03313412469307142,
   "D-42": 0.0344890803919673,
   "D-123": 0.03524655929535225,
   "D-456": 0.03584648025643877
  },
  "ok": true
 },
 "table_matches_record": {
  "ok": true
 },
 "R-main": {
  "D-now": 0.0027325833934124244,
  "D-42": 0.0025161910355468997,
  "D-123": 0.004301243825245327,
  "D-456": 0.004486946747806031
 },
 "G2": true
}
sec 38
```

## 4. Task C

`measure.py c`（記録 `c/`）。各行は、塔と条件、mAP、補正なしとの差。

```
混同の件数が前の契約と同じ True True {'D-now': ({'correct': 4272, 'confusion': 261, 'localization': 134, 'missed': 40}, {'correct': 4295, 'confusion': 245, 'localization': 129, 'missed': 38}), 'D-42': ({'correct': 4283, 'confusion': 248, 'localization': 126, 'missed': 50}, {'correct': 4300, 'confusion': 230, 'localization': 128, 'missed': 49}), 'D-123': ({'correct': 4302, 'confusion': 253, 'localization': 109, 'missed': 43}, {'correct': 4307, 'confusion': 249, 'localization': 109, 'missed': 42}), 'D-456': ({'correct': 4296, 'confusion': 257, 'localization': 110, 'missed': 44}, {'correct': 4318, 'confusion': 238, 'localization': 107, 'missed': 44})}
{"R-near": {"held": 2628, "linked": 2596, "two_masks_on_one_annotation": 1, "annotations_by_hand": {"なし": 2112, "左": 1159, "右": 1260, "両手": 176}}, "R-near/同じクラス": {"held": 2628, "linked": 2596, "two_masks_on_one_annotation": 1, "annotations_by_hand": {"なし": 2112, "左": 1159, "右": 1260, "両手": 176}}}
D-now|R-near/同じクラス 0.730662 0.003317
D-now|R-01 0.730787 0.003442
D-now|R-05 0.726619 -0.000726
D-now|R-near 0.73067 0.003325
D-42|R-none 0.73304 0.002746
D-42|R-05 0.730902 0.000608
D-now|R-none 0.729519 0.002174
D-42|R-01 0.733219 0.002925
D-42|R-near 0.733233 0.002939
D-42|R-near/同じクラス 0.733208 0.002915
D-123|R-01 0.733923 0.004745
D-123|R-05 0.729961 0.000783
D-123|R-none 0.733075 0.003897
D-123|R-near/同じクラス 0.733427 0.004249
D-123|R-near 0.73344 0.004262
D-456|R-01 0.726491 0.004832
D-456|R-none 0.725984 0.004325
D-456|R-05 0.723941 0.002283
D-456|R-near 0.726297 0.004638
H1|base 0.356155 0.0
D-456|R-near/同じクラス 0.72629 0.004631
H1|R-main 0.351238 -0.004917
H1|K-swap 0.312514 -0.043641
H2|base 0.45345 0.0
H2|R-main 0.461032 0.007582
H2|K-swap 0.416946 -0.036504
H1+H2|K-swap 0.349676 -0.050539
H1+H2|base 0.400214 0.0
H1+H2|R-main 0.398958 -0.001256
{
 "R-main": {
  "conditions": {
   "1_mean_ge_0.006": {
    "value": 0.0035092412505026704,
    "ok": false
   },
   "2_all_positive": {
    "value": {
     "D-now": 0.0027325833934124244,
     "D-42": 0.0025161910355468997,
     "D-123": 0.004301243825245327,
     "D-456": 0.004486946747806031
    },
    "ok": true
   },
   "3_each_video_mean_positive": {
    "value": {
     "09": 0.005326817396833855,
     "10": 0.005202940511898679
    },
    "ok": true
   }
  },
  "missed": [
   "1_mean_ge_0.006"
  ],
  "verdict": "届かない"
 },
 "R-main/bbox欄": {
  "conditions": {
   "1_mean_ge_0.006": {
    "value": 0.0035389760735327624,
    "ok": false
   },
   "2_all_positive": {
    "value": {
     "D-now": 0.0027524281168984643,
     "D-42": 0.00251345490337318,
     "D-123": 0.004180398453001888,
     "D-456": 0.0047096228208575175
    },
    "ok": true
   },
   "3_each_video_mean_positive": {
    "value": {
     "09": 0.005324979206344949,
     "10": 0.005236013476062229
    },
    "ok": true
   }
  },
  "missed": [
   "1_mean_ge_0.006"
  ],
  "verdict": "届かない"
 },
 "diff": {
  "all": {
   "D-now": 0.0027325833934124244,
   "D-42": 0.0025161910355468997,
   "D-123": 0.004301243825245327,
   "D-456": 0.004486946747806031
  },
  "09": {
   "D-now": 0.0030012771036053154,
   "D-42": 0.003104771205803214,
   "D-123": 0.006524717775183375,
   "D-456": 0.008676503502743516
  },
  "10": {
   "D-now": 0.006661354191897062,
   "D-42": 0.006034880374748641,
   "D-123": 0.006780854604144015,
   "D-456": 0.0013346728768049987
  }
 },
 "diff_bbox_field": {
  "all": {
   "D-now": 0.0027524281168984643,
   "D-42": 0.00251345490337318,
   "D-123": 0.004180398453001888,
   "D-456": 0.0047096228208575175
  },
  "09": {
   "D-now": 0.0029954049219865775,
   "D-42": 0.0031066461994241346,
   "D-123": 0.00651986131784954,
   "D-456": 0.008678004386119542
  },
  "10": {
   "D-now": 0.006688123213699826,
   "D-42": 0.006029372449405934,
   "D-123": 0.006655404986833369,
   "D-456": 0.0015711532543097873
  }
 },
 "control": {
  "0.0059": "届かない",
  "0.006": "基準に届いた",
  "one_negative": "届かない",
  "video10_negative": "届かない",
  "pass": true
 }
}
sec 67
```

## 5. Task D の検査

独立の照合（`d_checks.py indep`。辞書と素の計算だけで R-main を作り直し、前の契約の evaluate で採点した）:

```
{
 "D-now": {
  "AP_independent": 0.7300776082332553,
  "AP_measure": 0.7300776082332553,
  "abs_diff": 0.0,
  "changed_predictions_outside_label_LR": 0,
  "changed": 67223,
  "changed_more_than_1e-12": 66572
 },
 "D-42": {
  "AP_independent": 0.7328100904969166,
  "AP_measure": 0.7328100904969166,
  "abs_diff": 0.0,
  "changed_predictions_outside_label_LR": 0,
  "changed": 73803,
  "changed_more_than_1e-12": 73164
 },
 "D-123": {
  "AP_independent": 0.7334790534025356,
  "AP_measure": 0.7334790534025356,
  "abs_diff": 0.0,
  "changed_predictions_outside_label_LR": 0,
  "changed": 68328,
  "changed_more_than_1e-12": 67659
 },
 "D-456": {
  "AP_independent": 0.726145638218164,
  "AP_measure": 0.726145638218164,
  "abs_diff": 0.0,
  "changed_predictions_outside_label_LR": 0,
  "changed": 57162,
  "changed_more_than_1e-12": 56859
 }
}
```

読んだファイルの一覧（`d_checks.py reads`）:

```
{
 "rows": 53,
 "files": 14,
 "test_files": [],
 "control_injected": 1,
 "changed_since_first_read": [],
 "inconsistent_within_log": [],
 "videos_of_frames": {
  "train": [
   "01",
   "02",
   "03",
   "06",
   "08",
   "11",
   "12",
   "13",
   "14",
   "15"
  ],
  "val": [
   "09",
   "10"
  ]
 },
 "test_videos_in_frames": []
}
```

秘匿の検査（`d_checks.py secrets`。値は出さない）:

```
{"names_checked": ["CLAUDE_CODE_MESSAGING_TOKEN", "NOTION_API_KEY", "WANDB_API_KEY"], "files": 41, "hits": [], "control_fake_detected": 1}
```

終わりの試験（同じ引数。試験のファイルを 4 組に分けて並列に走らせた）。失敗の名前は開始時と同じ（`diff` が空）:

```
301 passed, 20 warnings in 14.49s
1 failed, 303 passed, 1 skipped, 6 warnings in 18.08s
260 passed, 4 skipped, 4 warnings in 15.47s
5 failed, 200 passed in 9.36s
FAILED tests/test_engines.py::test_mmdet_trainer_eval_recipe_in_metrics
FAILED tests/test_fetch_task.py::test_rejects_unknown_file_name
FAILED tests/test_research_logger.py::test_log_run_idempotent
FAILED tests/test_research_logger.py::test_run_logging_invokes_log_run_on_finally
FAILED tests/test_research_logger.py::test_run_logging_no_double_post_on_normal_exit
FAILED tests/test_research_logger.py::test_run_logging_swallows_exception_in_user_block
```

終わりの一覧（`end/snapshot_end.txt`）は、開始時の一覧と `diff` が空。

`make forbidden-check TASK=T-2026-12-25-gt-holder-det-rescore`:

```
{"status": "pass", "base": "origin/phase0", "checked": 38, "declared_allowances": ["experiments/analysis/gt_holder_det_rescore/"], "violations": [], "errors": []}
```

## 6. 経緯

- 測定の道具と基準の道具（`criterion.py`）は、測る前に書き終えていた。ただし、測る前に commit するつもりだった操作が lint の指摘で止まり、最初の commit は Task B の測定の後になった。その後に直したのは、使っていない import の 1 行だけである
- 一覧（snapshot）は Task A の再現の後に取った。材料の hash は Task A の始めに取った

### gpu-acquire（2026-12-25 15:20:49 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-25 15:20:48 JST 〜 2026-12-25 15:20:49 JST、判定 2 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: GPU0 pid 2864914（解放を確かめた（GPU0 の memory.used 16 MiB）） / GPU1 pid 2864950（解放を確かめた（GPU1 の memory.used 16 MiB））
```

## 7. 追加の測定（ADDENDUM.md）

道具は `experiments/analysis/gt_holder_det_rescore/oracle/tools/`（以下 `T/`）、記録は `oracle/`、run・信号・log は `/home/ubuntu/slocal2/stage2pilot_store/gt_holder_det_rescore/`（以下 `ST/`）。W&B は offline。GPU の仕事は `setsid nohup` で切り離して回した。

### 7.0 始める前

- `ADDENDUM.md` は受け取った全文の写し（`cmp` で一致、sha256 `18dd9501…`）。`spec.yaml` の `meta.amendments` に 1 件。`make task-validate`: OK。`make task-preflight`: 6 PASS / 0 WARN / 8 SKIP / 0 FAIL
- PR takuya3h/m2#354 は OPEN（未統合）、base は phase0。GPU 2 枚に居たのは、記録と一致する排他確保の常駐だけ（上の gpu-acquire の行）
- 見積もり（`oracle/plan.json`、始める前に置いた）: 39 条件、282 から 322 本、107 から 122 分（参考の 1 本 23.1 秒から）

### 7.1 命令

```
GTM_LABELS=lr … T/a_infer.py --name seed{42,43,44} --ckpt ST/../grasp_tower_methods/ckpt/ght15_gtmlr_G0_seed*_lowlr/best.pth   # A-1 の val の推論（seed42avg は重みの平均）
T/a_measure.py cache | holder | teacher                                  # A
T/b_run.py data --check-rc12 | gt | check、T/b_job.sh <名前> <GPU> …      # B（R-E ×3 seed 42、R-Ha-GT と入れ替え × 3 水準 seed 42、採った水準の seed 123。100 epoch）
T/b_select.py
T/c_run.py tower --mult 3 --seed {42,123,456}、T/c_select.py towers      # C: 工程塔
T/c_signals.py、T/c_signals.py now                                        # C: 信号
T/c_queue.py plan | run --slots 8（18 分後に 11 に替えた）| check [--drop-one]
T/c_select.py arms、T/o_report.py control、tools/make_report.py
T/o_checks.py frames | infer | rt
```

### 7.2 再現と対照

- 当て直した把持塔の予測（`oracle/a/check_infer.json`）: 保存済みの 1,338 フレームの予測（同じ epoch）と、3 本とも label と個数が全部同じ。score の差は最大 6.5e-06、box の差は最大 0.00015 画素
- 工程塔（`oracle/c_towers.json`）: 3 本とも記録と差 0.0。D2 の予測 seed 42 ×10: 0.9329284310769947（epoch 49）
- B の入力（`oracle/b/rc1data.json`）: 12-07 の保存と train・val の全部の配列が一致。採点を面積の範囲 all だけにした版は、元の採点と mAP・クラス別とも同じ（`oracle/b/eval_check.json`）
- R-E ×3 seed 42: 先頭 50 epoch 0.7284576（epoch 33）、100 epoch 0.7297989（epoch 100）。記録（`grasp_hand_pipeline_a/aggregate.json` の `detection_1x_reference` と `detection`）と同じ
- 正解の信号（`oracle/check_frames.json`）: 27 種のフレームの集合が一致。別の書き方で作り直した 11 種と違うフレームは train 0 / 9,657、val 0 / 1,515。1 フレームの正解を書き換えた写しで 11 種とも違いが出た。動画 04 を混ぜた写し: `落ちた: test の動画がある: ['04']`
- C-1 の D1-L2（`oracle/check_rt.json`）: 同じ作り方に今の score を入れると、クラスの最大の score が上位 10 個に在る 140,534 組（train）と 21,958 組（val）の全部で、既存の D0-RT と差 0.0
- 本数: `{"planned": 297, "done": 297, "missing": [], "extra": [], "now_runs": 1}`。1 つ外すと `"done": 296, "missing": ["(('arm', 'D1-L1', 'W1', 'C5-HS'), '1', 42)"]`
- まとめの表（`oracle/check_summary.json`）: C5-HS の平均に 0.01、A-3 の seed 43 の 1 つに 0.012 を足した写しで、変わった欄は「6 全部・工程 正解」と「3 対応づけ・検出 正解」の 2 つだけ
- 終わりの順番待ち: `[queue] 終わり 完了 251、失敗 0、92.0 分`（前の順番待ちで終わった 42 本を足して 293 本。別に回した D2 の再現 1 本と工程塔 3 本を足して 297 本）

### 7.3 one-hot の対照（完了判定 q）が期待どおりでなかったときに調べたこと

D1-L1 の one-hot の seed 42 は、×1/3 から ×100 で 0.8760、0.8949、0.9177、0.9243、0.9347、0.9443。C-1 の D1-L2 の 0.9692 より低い。道具の間違いを先に疑い、次を確かめた。

1. one-hot の番号と学習の label の対応: train 9,657、val 1,515 フレームとも 1 対 1（disinfection の 11 フレームは学習から外す label）
2. 同じ one-hot をほかの条件で回した（名前に `_ctl`。計画の本数に数えない）:

```
D2 PGT x30 L50: 0.995719 (epoch 13, accuracy 0.9947)
D1-L1 PGT x1000 L50: 0.989739 (epoch 17, accuracy 0.9908)
D1-L1 PGT-sh x10 L50: 0.864242 (epoch 1, accuracy 0.9333)
D1-L1 PGT x300 L50: 0.968800 (epoch 2, accuracy 0.9881)
D1-L1 PGT x30 L300: 0.940211 (epoch 263, accuracy 0.9723)
D1-L1 PGT x100 L300: 0.949016 (epoch 101, accuracy 0.9762)
D1-L1 PGT-sh x100 L50: 0.859648 (epoch 0, accuracy 0.9347)
D2 PGT x10 L50: 0.994601 (epoch 9, accuracy 0.9941)
```

one-hot を D2 で渡すか、D1-L1 の学習率を決められた水準の外まで上げると、どの条件よりも高くなる。対応を入れ替えると工程塔だけの値の近くに戻る。信号の経路と採点は働いていて、D1-L1（9 次元を足すだけで時間ヘッドは凍結）が、決められた学習率と 50 epoch では正解の工程を使い切れないことが理由と判断した。C の run は既に全部終わっていたので、止めた部分は無い。

### 7.4 終わりの検査（21:59 JST）

- 試験（4 組に分けて並列。開始時と同じ引数）: `5 failed, 200 passed`、`301 passed`、`1 failed, 303 passed, 1 skipped`、`260 passed, 4 skipped`。失敗の名前は開始時・元の測定の終わりと同じ 6 件（`diff` が空）
- 一覧（`tools/snapshot_end.sh`。新しい出力の置き場 `ST/` だけを除く）は、開始時の一覧と `diff` が空
- 読んだファイル（`d_checks.py reads`。`oracle/reads.jsonl` も足した）: 169 行、47 ファイル。test は 0 件、`instances_test.json` を混ぜると 1 件。フレームの動画は train 10 本と 09・10 だけ。学習の道具（12-09 と 12-07 の契約のもの）が中で読むファイルはこの一覧に載らない。そちらは、渡したフレームの集合（`oracle/check_frames.json`、`oracle/b/rc1data.json`）で確かめた
- 読んだ後に hash が変わったファイルは 2 つ（`ST/grasp_val/G3x_{pred,gt}_hand.json`）。この契約が作った中間の出力で、A-2 の予測を score の降順に並べ直して作り直したため（同じ mask に 2 つの label が付くときの決まり方を、保存済みの形と揃えた）。最後に読んだ hash は、42 ファイルとも今の中身と同じ
- `ruff check`: All checks passed
- 秘匿の検査: 75 ファイル、0 件（偽の文字列は 1 件検出）。`make task-validate`: OK。`make forbidden-check`: pass、違反 0
