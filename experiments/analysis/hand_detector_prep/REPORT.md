# REPORT — 手を検出するモデルの実験の前の修正と調査

契約 `T-2026-12-18-hand-merge-fix-and-detector-prep`（impl、andrew、学習なし）。`tools/hdp_report.py` が `records/` から作る。判定と逸脱は `tasks/T-2026-12-18-hand-merge-fix-and-detector-prep/RESULT.md`、命令と出力は同じ場所の `audit.md`。

## 1. 要点

- 術具と手を合わせた注釈のずれを直し、`instances_{train,val,test}_handfix.json` を作った。手は手だけの注釈と全行で一致する（6 章）
- 動画 16〜22 の手・把持・術具の注釈は、`data/`・保存先・repo のどこにも見つからなかった（2 章）
- extra のうち train の動画は、手の mask 2,986 フレーム・7,897 個。人が描いた手の bounding box も同じフレームに在る（3 章）
- 手の正解は、幅 0 の bounding box 1 個を除いて異常が無い（4 章）
- ずれた手で学習した run は、手の特徴の 18 run と、2026-05 の 19 クラスの 3 run（5 章）
- RF-DETR・D-FINE・Relation-DETR・DINO は、4 つとも andrew で試走が回った（Relation-DETR の Focal-L は、1200×2000 では載らず 800×1333・batch 1）。標準の左右反転は、どれも左右の label を入れ替えない（7 章）

## 2. 調査 1: 動画 16〜22 の注釈

**動画 16〜22 の手の mask・手の bounding box・持たれた術具の mask・術具の mask・術具の bounding box は、探した範囲に 1 件も無い。** 在るのは画像、工程の CSV、視線の CSV、工程塔の特徴である。

方法 1 はファイルとフォルダの名前、方法 2 はファイルを開いて中のフレームの名前（COCO 形式は `images` の file_name）を数える。

### 2.1 探した場所

| 場所 | ファイル | 画像（中は開かない） | 開けた | 開けない | COCO 形式 | COCO 形式に出る動画 |
|---|---|---|---|---|---|---|
| data/（symlink の先を含む） | 236,176 | 235,364 | 787 | 25 | 347 | 01〜15（15 本） |
| 版管理の外の保存先 $S（本契約の $P を除く） | 42,220 | 315 | 37,403 | 4,502 | 63 | 01〜15（15 本） |
| repo のほかの場所（data・.git・仮想環境を除く） | 61,437 | 521 | 57,012 | 3,904 | 0 | — |

開けないファイルの中に注釈が在る可能性は、この調査では否定できない。`data/` の開けない 25 件は 重みか実行の形 .pth 24 件、文字でない 拡張子なし 1 件（場所: `data/external/weights` 21、`data/processed/c5neck` 3、`data/raw/ego` 1）。保存先と repo のほかの場所の内訳は `records/videos_16_22.json` の `unopened_by_reason`・`unopened_by_place_top20`。

### 2.2 動画ごとに見つかったもの（`data/`）

| 動画 | 画像 | 工程の CSV（`data/annotations/egosurgery_phase`） | 工程の CSV（`data/raw/…/annotations/phase`） | 視線の CSV | 手（mask・bounding box） | 把持 | 術具（mask・bounding box） |
|---|---|---|---|---|---|---|---|
| 16 | 0 | 0 | 0 | 2 | 無し | 無し | 無し |
| 17 | 56 | 1 本・56 行 | 1 本・56 行 | 2 | 無し | 無し | 無し |
| 18 | 946 | 2 本・946 行 | 2 本・946 行 | 2 | 無し | 無し | 無し |
| 19 | 5,179 | 6 本・5,179 行 | 6 本・5,179 行 | 6 | 無し | 無し | 無し |
| 20 | 1,560 | 6 本・1,560 行 | 6 本・1,560 行 | 14 | 無し | 無し | 無し |
| 21 | 2,720 | 5 本・2,720 行 | 5 本・2,720 行 | 5 | 無し | 無し | 無し |
| 22 | 0 | 0 | 3 本・3,088 行 | 0 | 無し | 無し | 無し |

画像は `data/raw/ego/other(17~21)/`。17〜21 の工程の行の数は、画像の数と同じである。
`data/raw/OpenSurgery_Dataset/README.md` も「動画 16〜22 は … セグメンテーションは存在しない」と書いている。`docs/hts_phase_tool_annotation_stats.md` 0.2 節の「動画 17〜21 は含まない」は今の状態と合う。手の bounding box が見つからなかったので、「人が描いたものか mask の外接か」の見分けは対象が無い。

### 2.3 対照

| 対照 | 結果 |
|---|---|
| 動画 01 の手 | COCO 形式 33 ファイル、名前 12,218 ファイル |
| 動画 17〜21 の工程（方法 1 / 方法 2） | 17: 2/2、18: 4/4、19: 12/12、20: 12/12、21: 10/10 |
| 動画 99（方法 1 / 方法 2） | data: 0/0、store: 1/0、repo_rest: 0/2。0 でないものは、SAM 3 の例の画像 `assets/videos/0001/99.jpg` と、`scripts/analysis/hts_denominator.py`・`tests/test_joint_dataset.py` の中の文字列 |

## 3. 調査 1: extra のフレーム


| 種類 | フレーム | 個数 | clip | train の動画 | val の動画 | test の動画 | 画像が在るフレーム | 動画 16〜22 | 分割との共通 | 分割を extra として入れたときの共通 |
|---|---|---|---|---|---|---|---|---|---|---|
| 手の mask | 4,035 | 10,853 | 25 | 2,986 枚・7,897 個 | 292 枚・824 個 | 757 枚・2,132 個 | 4,035 | 0 | 0 | 15,397/15,397 |
| 把持の mask | 3,420 | 9,945 | 24 | 2,492 枚・7,260 個 | 285 枚・983 個 | 643 枚・1,702 個 | 3,420 | 0 | 0 | 14,977/14,977 |
| 術具の mask | 3,532 | 8,337 | 24 | 2,634 枚・6,366 個 | 272 枚・448 個 | 626 枚・1,523 個 | 3,532 | 0 | 0 | 14,967/14,967 |

画像は `data/raw/OpenSurgery_Dataset/01_frames/initial_videos` と `data/raw/EgoSurgery_HTS2/images` に在る（`data/raw/ego` には無い）。

### 3.1 動画ごと（フレーム・個数）

| 動画 | 分割 | 手の mask | 把持の mask | 術具の mask |
|---|---|---|---|---|
| 01 | train | 69・223 | 69・237 | 69・117 |
| 02 | train | 68・185 | 67・194 | 69・147 |
| 03 | train | 334・618 | 319・930 | 186・395 |
| 04 | test | 86・331 | 86・265 | 74・119 |
| 05 | test | 234・575 | 224・637 | 182・283 |
| 06 | train | 515・1,197 | 471・1,380 | 404・837 |
| 07 | test | 437・1,226 | 333・800 | 370・1,121 |
| 08 | train | 202・404 | 197・594 | 153・182 |
| 09 | val | 73・155 | 72・236 | 70・104 |
| 10 | val | 219・669 | 213・747 | 202・344 |
| 11 | train | 133・297 | 131・448 | 118・315 |
| 12 | train | 579・1,388 | 243・480 | 569・1,297 |
| 13 | train | 231・481 | 224・643 | 221・362 |
| 14 | train | 145・398 | 134・362 | 135・342 |
| 15 | train | 710・2,706 | 637・1,992 | 710・2,372 |

### 3.2 clip ごと（フレーム・個数）

| clip | 分割 | 手の mask | 把持の mask | 術具の mask |
|---|---|---|---|---|
| 01_1 | train | 69・223 | 69・237 | 69・117 |
| 02_1 | train | 68・185 | 67・194 | 69・147 |
| 03_1 | train | 127・270 | 123・345 | 0 |
| 03_2 | train | 207・348 | 196・585 | 186・395 |
| 04_1 | test | 69・261 | 69・212 | 58・84 |
| 04_2 | test | 17・70 | 17・53 | 16・35 |
| 05_1 | test | 197・499 | 188・542 | 154・255 |
| 05_2 | test | 37・76 | 36・95 | 28・28 |
| 06_1 | train | 297・634 | 258・666 | 198・355 |
| 06_2 | train | 218・563 | 213・714 | 206・482 |
| 07_1 | test | 347・942 | 267・640 | 291・842 |
| 07_2 | test | 90・284 | 66・160 | 79・279 |
| 08_1 | train | 131・265 | 128・372 | 98・113 |
| 08_2 | train | 71・139 | 69・222 | 55・69 |
| 09_1 | val | 73・155 | 72・236 | 70・104 |
| 10_1 | val | 158・491 | 156・532 | 155・288 |
| 10_2 | val | 61・178 | 57・215 | 47・56 |
| 11_1 | train | 133・297 | 131・448 | 118・315 |
| 12_1 | train | 571・1,380 | 243・480 | 561・1,284 |
| 12_2 | train | 8・8 | 0 | 8・13 |
| 13_1 | train | 231・481 | 224・643 | 221・362 |
| 14_1 | train | 93・268 | 82・236 | 94・253 |
| 14_2 | train | 52・130 | 52・126 | 41・89 |
| 15_1 | train | 393・1,466 | 340・1,112 | 393・1,321 |
| 15_2 | train | 317・1,240 | 297・880 | 317・1,051 |

### 3.3 train の動画のクラス別の個数

- 手の mask: First Person's Left Hand 2,236、First Person's Right Hand 2,012、Other Person's Left Hand 1,901、Other Person's Right Hand 1,748
- 把持の mask: First Person's Left Hand 2,236、First Person's Right Hand 2,012、Left Hand Tool 1,340、Right Hand Tool 1,222、Two Hands Tool 450
- 術具の mask: Tweezers 1,647、Retractor 1,344、Gauze 884、Suction Cannula 777、Needle Holders 418、Forceps 351、Nasogastric Tube 187、Malleable Retractor 121、Raspatory 96、Scissors 89、Screwdriver 79、Drill 75、Hook 69、Electric Cautery 56、Scalpel 45、Chisel 42、Hammer 26、Spoon 16、Ruler 14、BiClamp 8、Bipolar Forceps 7、Trephine 6、Petri Dish 4、Syringe 3、Cup 2

### 3.4 同じ clip の分割のフレームとの、番号の差の最小値（train の動画）

| 種類 | 数えたフレーム | 最小・四分位・最大 | 1 | 2 | 3〜5 | 6〜10 | 11〜30 | 31〜 | 分割のフレームが無い clip |
|---|---|---|---|---|---|---|---|---|---|
| 手の mask | 2,534 | 1・5・20・88・1006 | 206 | 162 | 307 | 282 | 496 | 1,081 | 15_2（317 枚）、03_1（127 枚）、12_2（8 枚） |
| 把持の mask | 2,072 | 1・4・17・103.25・1006 | 185 | 150 | 264 | 252 | 378 | 843 | 15_2（297 枚）、03_1（123 枚） |
| 術具の mask | 2,309 | 1・5・19・87・1006 | 200 | 149 | 274 | 257 | 446 | 983 | 15_2（317 枚）、12_2（8 枚） |

### 3.5 extra のフレームの、人が描いた手の bounding box

**在る。** `data/raw/OpenSurgery_Dataset/` の `00_master_annotations/annotations_raw/*/annotations.json` は、手だけの注釈（train・val）11,142 フレームと全行が一致し（11,142/11,142）、extra の 4,035 フレーム・10,853 個の手を含む（train の動画 2,986 枚・7,897 個）。mask の外接ではない: 外接と同じ bounding box は train の動画の 7,897 個のうち 1 個、対応した 7,885 個の IoU の中央値は 0.9224、クラスの一致は 7,885 個。

`egosurgery_tool_bbox/annotations/bbox/by_video/hands/` にも extra の手が在るが、手だけの注釈と全行が一致するのは 4,289/11,142 フレームだけで、使わない（違う理由は調べていない）。

## 4. 調査 2: 手の正解（手だけの注釈）の検査


| 項目 | train | val |
|---|---|---|
| 画像 | 9,627 | 1,515 |
| 行 | 27,726 | 4,918 |
| 自分の左手 | 8,704 | 1,505 |
| 自分の右手 | 8,447 | 1,467 |
| 他者の左手 | 6,542 | 1,079 |
| 他者の右手 | 4,033 | 867 |
| 幅か高さが 0 以下 | 1（`01_1_0843` 自分の右手 [1428.0, 753.0, 0.0, 7.0]） | 0 |
| 画像の外に出る | 0 | 0 |
| 同じ画像の中で完全に重なる | 0 | 0 |
| 面積が画像の 0.01% 未満 | 1（`01_1_0843` 自分の右手 [1428.0, 753.0, 0.0, 7.0]） | 0 |
| 術具の側に在って手の側に無い画像（手の無いフレーム） | 30 | 0 |
| 画像のファイルの実在 | 9,627/9,627 | 1,515/1,515 |
| 画像の大きさ | 1920x1080 9,627 枚 | 1920x1080 1,515 枚 |
| HTS の手との対応（クラスを使わず、IoU 0.5 以上） | 27,655/27,726 | 4,916/4,918 |
| 対応しなかった手（HTS の側 / 手だけの注釈の側） | 71 / 71 | 2 / 2 |
| 手の mask が持っている術具を覆う数（Tool15 の集合） | 338/14,708 | 38/2,628 |
| 同（hand_tool_seg の術具すべて） | 349/15,257 | 40/2,681 |
| 対照: 幅 0 を足さない写し / 1 個足した写し | 1 / 2 | 0 / 1 |

test は画像 4,255 枚・13,676 行（数だけ）。前の契約の val の 38 個は再現した（True）。対応しなかった手と、手が術具を覆う例の一覧は `records/hand_gt_check.json`。

### 4.1 動画ごとのクラス別の数

| 動画 | 分割 | フレーム | 自分の左手 | 自分の右手 | 他者の左手 | 他者の右手 |
|---|---|---|---|---|---|---|
| 01 | train | 913 | 913 | 913 | 772 | 457 |
| 02 | train | 461 | 440 | 455 | 230 | 121 |
| 03 | train | 1,072 | 953 | 949 | 95 | 117 |
| 06 | train | 1,375 | 1,291 | 1,203 | 968 | 334 |
| 08 | train | 1,397 | 1,102 | 1,031 | 1,065 | 45 |
| 11 | train | 752 | 710 | 715 | 349 | 236 |
| 12 | train | 608 | 328 | 405 | 796 | 667 |
| 13 | train | 819 | 770 | 691 | 360 | 275 |
| 14 | train | 1,810 | 1,788 | 1,677 | 1,558 | 1,463 |
| 15 | train | 420 | 409 | 408 | 349 | 318 |
| 09 | val | 518 | 517 | 509 | 280 | 231 |
| 10 | val | 997 | 988 | 958 | 799 | 636 |

## 5. 調査 3: ずれたファイルを読んだ成果

ずれているのは `instances_train.json`・`instances_test.json`、退避先の hand4 の train・test、`data/processed/oracle_handfeature` の train である。**過去の測定はやり直していない。** 値の大きさへの影響は UNKNOWN。

### 5.1 読む道具と設定

| 道具か設定 | 読むファイル | ずれを受けるか | 使った run | 引いている文書 |
|---|---|---|---|---|
| `scripts/build_tool_hand_coco.py` | 手だけの train/val/test.json（入力）→ instances_*.json（19 クラス）（出力） | 作る側。train と test の手がずれる | 下の各行 | — |
| `scripts/build_hand_coco.py` | instances_*.json（19 クラス） → hand4 | 受ける（train・test） | hand4 を学習に使った run は 0 件 | docs/history/README_log_2026-05_to_2026-08.md 2026-07-31 |
| `scripts/build_oracle_handfeature.py` | instances_*.json（19 クラス） → oracle_handfeature | 受ける（train・test） | haux の 18 run | docs/experiment_log.md 2026-07-01〜02 |
| `scripts/train_haux.py` | oracle_handfeature | 受ける（学習に train、評価は val） | haux の 18 run（experiments/transfer/haux_hand_*） | experiments/analysis/haux/REPORT.md ほか（haux_citations） |
| `scripts/run_haux_oracle_gate.sh` | oracle_handfeature | 受ける（train_haux.py を呼ぶ） | haux の 18 run | 同上 |
| `scripts/ptower_attribution.py` | instances_*.json（19 クラス） | 受ける（train 側の 5 動画の手の枠）。val 09・10 は受けない | 学習の run は 0。帰属の図と表 1 組 | experiments/analysis/ptower_attribution/REPORT.md、docs/experiment_log.md（T-2026-10-04-ptower-attribution-val） |
| `scripts/run_s2.sh` | instances_*.json（19 クラス） | 受ける（学習に train）。無ければ併合の script を呼ぶ | S2 の 3 run（2026-05。今の版ではない） | docs/experiment_log.md 2026-05-23 [S2] |
| `configs/stage/s2_hand.yaml` | instances_*.json（19 クラス） | 受ける（学習に train） | S2 の 3 run（2026-05。今の版ではない） | docs/experiment_log.md 2026-05-23 [S2] |
| `configs/stage/s2_hand_independent.yaml` | hand4 | 受ける（学習に train）。今は読み先のファイルが無い（退避済み） | run は 0 件 | — |
| `configs/stage/s3_phase_frame.yaml` | instances_*.json（19 クラス） | 受けない（S3 の学習は工程の CSV と画像だけを読む。この欄は画像の数を記録に書くのに使う） | S3 の 3 run（2026-05） | docs/experiment_log.md 2026-05-23 [S3] |
| `scripts/analyze_annotations_eda.py` | instances_*.json（19 クラス） | 受ける（train の手） | 集計 1 組 | docs/phase_tool_annotation_stats.md（手の出所の違いを注記済み）、experiments/analysis/annotations_eda/REPORT.md、docs/experiment_log.md 2026-06-20 |
| `scripts/analyze_annotations_advanced.py` | instances_*.json（19 クラス） | 受ける（train の手） | 集計 1 組 | docs/phase_tool_annotation_stats.md（手の出所の違いを注記済み）、experiments/analysis/annotations_eda/REPORT.md、docs/experiment_log.md 2026-06-20 |
| `scripts/analyze_annotations_extra.py` | instances_*.json（19 クラス） | 受ける（train・test の手。手と術具の接触の統計を含む） | 集計 1 組 | docs/phase_tool_annotation_stats.md（手の出所の違いを注記済み）、experiments/analysis/annotations_eda/REPORT.md、docs/experiment_log.md 2026-06-20 |
| `scripts/diag_hand_coord_mismatch.py` | hand4 | 受ける（train・test）。「2 種の手は座標系が違う」の根拠になった | 診断 1 件 | experiments/analysis/hts_raw_provenance_2026-07-29/REPORT.md、docs/experiment_log.md 2026-07-29 |
| `scripts/diag_hand_tool_consistency.py` | instances_*.json（19 クラス）、hand4 | 受ける（train・test）。「術具と整合するのは raw02」の根拠になった | 診断 1 件 | 同上 |
| `scripts/audit_l0b_raw_provenance.py` | hand4 | 受ける（幾何の一致 C8）。件数は受けない | 監査 1 件 | 同上 |
| `scripts/audit_l0_hts_acceptance.py` | hand4、instances_*.json（19 クラス） | 受けない（件数・クラス・mask の型だけを見る） | 監査（2026-07-29、2026-08-30） | experiments/analysis/hts_candidate_acceptance/REPORT.md |
| `scripts/audit_tool_class_distribution.py` | 手だけの train/val/test.json | 受けない（手だけの注釈を読む） | 監査 1 件 | experiments/audit/tool_class_distribution_2026-07-31/REPORT.md |
| `scripts/audit_hts_coverage_export.py` | 手だけの train/val/test.json | 受けない（手だけの注釈のファイル名だけ） | 監査 1 件 | experiments/analysis/hts_coverage_2026-07-30/REPORT.md |
| `scripts/audit_hts_vs_tool_phase.py` | 手だけの train/val/test.json | 受けない（該当する行は comment の中） | 監査 1 件 | 同上 |
| `docs/analysis_scripts/phase_tool_annotation_stats.py` | instances_*.json（19 クラス）、手だけの train/val/test.json | 受けない（手の集計は HTS の側。19 クラス版は、ずれの割合を測るために読む） | 集計 1 組 | docs/phase_tool_annotation_stats.md |
| `experiments/analysis/dataset_eda/analyze.py` | 手だけの train/val/test.json | 受けない（手だけの注釈を読む） | 集計 1 組 | experiments/analysis/dataset_eda/ |
| `experiments/analysis/frame_signal_audit/tools/time_alignment_check.py` | instances_*.json（19 クラス）、oracle_handfeature | 受けない（val だけを読む） | 監査 1 件 | experiments/analysis/frame_signal_audit/REPORT.md |
| `experiments/analysis/hand_box_sam3_probe/tools/hbs_boxes.py` | instances_*.json（19 クラス）、手だけの train/val/test.json | 受ける（ずれを見つけた測定そのもの） | 前の契約 | tasks/T-2026-12-18-hand-box-errors-sam3-box-prompt/RESULT.md 3.4 節 |
| `experiments/analysis/hand_box_sam3_probe/tools/hbs_common.py` | instances_*.json（19 クラス）、hand4 | 受ける（ずれを見つけた測定そのもの） | 前の契約 | 同上 |
| `experiments/analysis/hand_box_sam3_probe/tools/hbs_hand4check.py` | instances_*.json（19 クラス）、hand4 | 受ける（ずれを見つけた測定そのもの） | 前の契約 | 同上 |
| `experiments/analysis/hts_candidate_acceptance/apply_criteria.py` | instances_*.json（19 クラス）、hand4、手だけの train/val/test.json | 受けない（件数・クラス・mask の型だけ） | 監査 1 件 | experiments/analysis/hts_candidate_acceptance/REPORT.md |
| `experiments/analysis/hts_candidate_acceptance/hand_count.py` | instances_*.json（19 クラス）、hand4、手だけの train/val/test.json | 受けない（件数だけ） | 監査 1 件 | 同上 |
| `experiments/analysis/hts_candidate_acceptance/make_outputs.py` | 置き場の名前だけ | 受けない | 監査 1 件 | 同上 |

### 5.2 run

- 手の特徴の 18 run（`experiments/transfer/`）: haux_hand_count_oracle 3、haux_hand_geom_oracle 3、haux_hand_own_other_oracle 3、haux_hand_presence_oracle 3、haux_hand_presence_oracle_shuffle 3、haux_hand_presence_oracle_withtooloracle 3。学習に train の手を読むので受ける
- 2026-05 の 19 クラスの学習（S2 の 3 run）: **ずれたファイルを読んでいた。** 当時のファイルは今と別の版（分割が違う）で、残っていない。git の当時の分割（['01', '02', '03', '06', '08', '11', '12', '13'] / ['14', '15']）を番号の併合で復元すると train 9,627 枚・val 3,745 枚になり、run の log（batch 4 で 2,407 batch、val 3,745 枚）と合う。今のファイル（9,657・1,515）では合わない。復元した版では、術具の側の train 7,427 枚のうち 5,832 枚に別のフレームの手が付き、2,200 枚は手だけの画像だった。当時の崩れの原因がこれかどうかは測っていない（UNKNOWN）
- 読み先を設定に書いている run の設定は 24 件（S2・S3 の 3 run ずつと、その写し・smoke）。S3 は手を読まないので受けない

対照: `build_oracle_handfeature.py` は同じ探し方で見つかり、存在しない名前 `egosurgery_tool_hand9` は 0 件。

### 5.3 `experiments/` の中の、訂正が要る文書（書き換えていない）

契約は起点に在る `experiments/` を書けないので、一覧だけを置く。

| 文書 | 訂正が要る点 |
|---|---|
| `experiments/analysis/haux/REPORT.md` | 手の特徴の 18 run。train の手が別のフレームのもの（8,062/9,657 フレーム）。「手は術具に冗長」という読みの根拠を含む |
| `experiments/analysis/delta_convention_2026-07-29/REPORT.md`・`g2_main_2026-07-29/REPORT.md`・`nondeterminism_audit_impact/REPORT.md`・`repro_variance_2026-07-29/REPORT.md` | 上の 18 run の値を引いている |
| `experiments/analysis/frame_signal_audit/REPORT.md` | 18 run の値を引いている。自分の測定は val だけなので受けない |
| `experiments/analysis/annotations_eda/REPORT.md`（3・14・18・22 節） | train・test の手の集計と、手と術具の接触の統計 |
| `experiments/analysis/ptower_attribution/REPORT.md` | train 側の 5 動画の手の枠の帰属。val は受けない |
| `experiments/analysis/hts_raw_provenance_2026-07-29/REPORT.md`・`hand_tool_consistency.json` | 「2 種類の手の注釈は別の世代の独立した注釈」「座標系が違う」という判定。train・test のずれたファイルで測っていた |

## 6. 併合の修正

`scripts/build_tool_hand_coco.py` は、手の側の画像を術具の側の画像にファイル名で対応づける。対応づかない手の画像か重複する名前が在れば何も書かずに止まり、既存のファイルには書き出せない。


| 分割 | 新しいファイル（`data/annotations/egosurgery_tool_hand/`） | sha256 | 大きさ（B） | 画像 | 行 | 手の行（手だけの注釈と全行一致） | 画像・術具の注釈・クラスが今のファイルと同じ | 今のファイルと手が違うフレーム | 今のファイルを入れた対照で合わない行 |
|---|---|---|---|---|---|---|---|---|---|
| train | `instances_train_handfix.json` | `76497c46e279b4f60fe02fc94ff027644a5f050425f60a3e5f7787ca1d07118b` | 10,843,769 | 9,657 | 59,998 | 27,726/27,726（True） | True | 8,062 | 22,922 |
| val | `instances_val_handfix.json` | `e8d885109a7c9c28556b8fbb88c30a12e6221d20d57ee66a711b7b93716acb99` | 1,723,615 | 1,515 | 9,625 | 4,918/4,918（True） | True | 0 | 0 |
| test | `instances_test_handfix.json` | `ef0b46ee158b97ad269cffb75a35af7fc85cacaa8096af89c6ebbfe45aa4c340` | 4,768,824 | 4,265 | 26,349 | 13,676/13,676（True） | True | 2,881 | 8,565 |

書き出す前（メモリの中）の確認: True、書き出した後に読み直した確認: True、メモリの中の併合と同じ中身: True。val は今の `instances_val.json` とバイトまで同じ。

今後の使い分け: 術具と手の 19 クラスなら `_handfix` の 3 つ。手だけなら `train.json`・`val.json`・`test.json`。`instances_train.json`・`instances_test.json`・退避先の hand4・`oracle_handfeature` の train は使わない。

## 7. 調査 4: 手を検出する 4 つのモデル

### 7.1 モデルの表

太字は試走した構成。分からない項目は UNKNOWN と書く。

| 項目 | RF-DETR | D-FINE | Relation-DETR | DINO |
|---|---|---|---|---|
| 実装と版 | rfdetr 1.13.2（github.com/roboflow/rf-detr、`b2b16ff8`） | github.com/Peterande/D-FINE、`c09540b2` | github.com/xiuqhou/Relation-DETR、`b485955c`（v1.0.1） | mmdet 3.3.0（`.venv`）。本家は github.com/IDEA-Research/DINO、`d84a491d` |
| コードの license | Apache-2.0 | Apache-2.0 | Apache-2.0 | Apache-2.0（mmdet も本家も） |
| 公開の重み（parameter 数） | N 30.5M、S 32.1M、M 33.7M、**L 33.9M**。A・F・P 7.4〜8.4M、XL 126.4M、2XL 126.9M | N 4M、S 10M、M 19M、L 31M、**X 62M**（COCO）。S〜X の Objects365 と Objects365→COCO | R50 12・24 epoch、Swin-L 12・24 epoch（COCO）、Focal-L（Objects365 → COCO、1200×2000）、**Focal-L（Objects365、800×1333）**、R50（SA-Det-100k）。公式の表に parameter の数は無い。4 クラスで組み立てて数えると Focal-L 229.9M、Swin-L 218.8M（R50 は UNKNOWN）。1200×2000 の Focal-L は学習が GPU 1 枚に載らない（7.4） | mmdet: R50 4scale 12 epoch（通常・improved）、**Swin-L 5scale 12 epoch**、36 epoch。本家: R50・Swin-L の 4・5scale 12〜36 epoch。試走した Swin-L 5scale 以外の数は UNKNOWN（表に無い） |
| 事前学習のデータ | 公開の L は COCO。その前の段は README に記載なし（backbone は DINOv2） | COCO（backbone の HGNetv2 の事前学習は設定の `pretrained`。データは UNKNOWN）。Objects365 の版も在る | 試走した Focal-L（800×1333）: ImageNet-22K → Objects365 4 epoch。1200×2000 の重みは、その後に COCO 24 epoch。Swin-L: ImageNet-22K → COCO 12・24 epoch | Swin-L の ImageNet-22K（384）→ COCO 12 epoch |
| 重みの license | N〜L は Apache-2.0。A・F・P・XL・2XL は PML 1.0（取得していない） | COCO の重みはコードと同じ Apache-2.0 と読んだ。Objects365 を使った重みは「商用可と見なすべきでない」と README に注記があり、使っていない | 重みだけの記載は無い。repo の license は Apache-2.0 | 重みだけの記載は無い。mmdet の license は Apache-2.0。mmdet の 36 epoch は第三者の置き場、本家の重みは Google Drive と百度で、どちらも取得していない |
| 取得した重み | `rf-detr-large-2026.pth`（135,954,129 B、sha256 `0f4e20e1…`、repo.roboflow.com/rfdetr/） | `dfine_x_coco.pth`（252,128,986 B、`9a82252f…`、github.com/Peterande/storage の dfinev1.0） | `relation_detr_focalnet_large_lrf_fl4_800_1333_o365_4e.pth`（923,246,536 B、`abf631e9…`）。ほかに `…fl4_1200_2000_o365_4e-coco_2x.pth`（920,747,494 B、`9ff33f7f…`）と `relation_detr_swin_l_800_1333_coco_2x.pth`（876,717,489 B、`bb501e19…`）。どれも同 repo の release v1.0.0 | `dino-5scale_swin-l_8xb2-12e_coco_20230228_072924-a654145f.pth`（877,491,712 B、`a654145f…`、download.openmmlab.com/mmdetection/v3.0/dino/） |
| 仮想環境 | 新しい `.venv-rfdetr` | 新しい `.venv-dfine` | 既存の `.venv-relation-detr`（足していない） | 既存の `.venv`（足していない） |
| Python・torch・package の数・大きさ | Python 3.11.16・torch 2.10.0+cu128・112 個・7.7 GB（一覧 `$P/logs/freeze_rfdetr.txt`） | Python 3.11.16・torch 2.10.0+cu128・85 個・7.3 GB（一覧 `$P/logs/freeze_dfine.txt`） | Python 3.11.16・torch 2.1.2+cu118・72 個・4.8 GB（一覧 `$P/start/a5_pkgs_venv-relation-detr.txt`） | Python 3.11.16・torch 2.1.2+cu118・108 個・6.2 GB（一覧 `$P/start/a5_pkgs_venv.txt`） |
| 入力の大きさ | 正方形に縮める（縦横比は保たない）。既定 704。`resolution` で変えられ、patch_size × num_windows の倍数。(高さ, 幅) の組も可 | 640×640 に縮める（縦横比は保たない）。学習は collate が batch ごとに大きさを変える。`eval_spatial_size` と `Resize` の設定で変えられ、32 の倍数 | 短辺と長辺の上限で縮める（縦横比を保つ）。試走した構成は 800・1333（1920×1080 → 1333×750）。1200・2000 の設定も在る（→ 2000×1125）。`min_size`・`max_size` と学習の変換で変えられる | 短辺と長辺の上限で縮める（縦横比を保つ）。800・1333。1920×1080 → 1333×750。pipeline の `scale` で変えられる |
| クラスの数の変え方 | dataset のクラスの数から自動（`num_classes` でも指定できる）。1・2・4 クラスで組み立てた head の重み: 2×256、3×256、5×256 | 設定の `num_classes`。category_id は 0 始まり。1・2・4 クラスで組み立てた head の重み: 1×256、2×256、4×256 | モデルの設定の `num_classes`。category_id は 0 始まり。1・2・4 クラスで組み立てた head の重み: 1×256、2×256、4×256 | `bbox_head.num_classes` と dataset の `metainfo`。1・2・4 クラスで組み立てた head の重み: 1×256、2×256、4×256 |
| 左右反転 | 学習で p = 0.5。bounding box の label は入れ替えない（keypoint の組だけ設定が在る）。**入れ替えにはコードが要る**（変換を 1 つ差し替える）。augmentation の設定から外せば切れる | 学習で p = 0.5。label は入れ替えない。**コードが要る**（登録した変換を設定に書く）。`ops` から外せば切れる | 学習で p = 0.5。label は入れ替えない。**コードが要る**（変換の class を 1 つ足す）。外せば切れる。`strong_album` 系の組は上下反転も含み、上下反転でも左右は入れ替わるので、使うなら同じ処理が要る | 学習で `RandomFlip` prob = 0.5。label は入れ替えない。**コードが要る**（`RandomFlip` の subclass を登録する）。`prob=0` か外せば切れる |
| query と embedding | query 300。最後の分類 head `class_embed` の入力 | query 300。`decoder.dec_score_head[eval_idx]` の入力 | query 900。`transformer.decoder.class_head[-1]` の入力 | query 900。`bbox_head.cls_branches[num_layers-1]` の入力 |
| COCO 形式と評価 | `predict` の出力を書き出し、pycocotools に通した | `postprocessor` の出力を同じ形で通した。学習中の評価は faster-coco-eval | model の出力（boxes・labels・scores）を同じ形で通した。公式の `test.py --result` も在る | `inference_detector` の出力を同じ形で通した。公式の `CocoMetric` も在る |
| seed と複数 GPU | `train(seed=)`。`torchrun` と `train(devices="auto")`（PyTorch Lightning の DDP） | `train.py --seed`。`torchrun`（DDP） | `main.py --seed`（と `--use-deterministic-algorithms`）。`accelerate launch` | `randomness = dict(seed=)`。`tools/dist_train.sh`（DDP） |
| 試走で測った parameter 数・embedding の形 | 33,623,790・[4, 1, 300, 256] | 61,543,115・[1, 300, 256] | 229,897,152・[1, 900, 256] | 218,176,364・[1, 900, 256] |

- 1・2 クラスは、その数で model を組み立てて head の形を見ただけで、学習の反復は回していない
- `.venv-dfine` には、公式の一覧に無い matplotlib を足し、faster-coco-eval を 1.6.6 に固定した（1.8.1 では D-FINE の評価が落ちる）
- `.venv-dfine` と `.venv-rfdetr`（CUDA 12.8 の torch）は、`LD_LIBRARY_PATH` を外して起動する。andrew の既定（CUDA 12.9）のままでは cuBLAS が落ちる

### 7.2 短い試走（4 クラス、Fold A の train の動画、反復 200 回、GPU 1 枚 = RTX A6000）

**動作の確認であり、性能の測定ではない。** 学習の中身・checkpoint・AP は成果として使わない。

| 項目 | RF-DETR | D-FINE | Relation-DETR（Focal-L 800×1333） | DINO | 追加: Relation-DETR（Swin-L） |
|---|---|---|---|---|---|
| 落ちずに回った反復 | 200 | 200 | 200 | 200 | 200 |
| loss が全反復で有限 | True | True | True | True | True |
| batch・数値精度 | 4・bf16（既定の `amp`） | 8・fp16（設定の `use_amp`） | 1・fp32 | 2・fp32 | 2・fp32 |
| 学習の入力（backbone に入る形。多い順に 3 つ / 種類） | 4x3x640x640、4x3x768x768、4x3x576x576 / 11 種類 | 8x3x640x640、8x3x480x480、8x3x672x672 / 11 種類 | 1x3x768x1344、1x3x544x992、1x3x640x1152 / 40 種類以上（記録は上位 40 種類まで） | 2x3x750x1333、2x3x704x1252、2x3x736x1308 / 40 種類以上（記録は上位 40 種類まで） | 2x3x768x1344、2x3x640x1152、2x3x736x1312 / 40 種類以上（記録は上位 40 種類まで） |
| GPU メモリの最大: 割り当て / 確保 / GPU 全体の使用（GiB） | 4.76 / 5.78 / 6.13 | 17.51 / 19.60 / 19.95 | 27.07 / 33.89 / 34.27 | 35.00 / 46.43 / 43.06 | 25.01 / 28.09 / 28.48 |
| 対照: 反復 0 回の割り当て / GPU 全体の使用（GiB） | 0.31 / 0.66 | 1.72 / 2.12 | 0.87 / 1.26 | 0.88 / 1.21 | 0.87 / 1.22 |
| 1 反復の時間: 中央値 / 上位 1 割の境（秒） | 0.131 / 0.149 | 0.444 / 0.544 | 0.741 / 1.079 | 1.827 / 2.185 | 0.931 / 1.106 |
| 同: 51 回目から最後までの平均（同期あり、秒） | 0.130 | 0.453 | 0.776 | 1.802 | 0.932 |
| 1 枚あたり（上の平均 ÷ batch、秒） | 0.033 | 0.057 | 0.776 | 0.901 | 0.466 |
| checkpoint（B） | checkpoint_best_ema.pth 134,836,443、checkpoint_best_total.pth 134,829,275、last.ckpt 538,860,579、last_ema.pth 134,830,787 | best_stg1.pth 1,003,102,205、last.pth 1,002,832,093 | best_ap.pth 919,938,086、best_ap50.pth 919,940,282、optimizer.bin 1,839,880,929、pytorch_model.bin 919,943,650 | epoch_1.pth 2,623,221,085 | best_ap.pth 875,908,514、best_ap50.pth 875,910,330、optimizer.bin 1,741,309,212、pytorch_model.bin 875,913,066 |
| val の推論 | 1,515 枚・予測 435,877 個 | 1,515 枚・予測 454,500 個 | 1,515 枚・予測 454,500 個 | 1,515 枚・予測 454,500 個 | 1,515 枚・予測 454,500 個 |
| 推論の 1 フレームの時間: 中央値 / 上位 1 割の境（秒、画像の読み込みを含む、batch 1） | 0.0147 / 0.0150 | 0.0295 / 0.0298 | 0.3498 / 0.3505 | 0.2966 / 0.2978 | 0.1965 / 0.1972 |
| 推論の GPU メモリの最大（割り当て、GiB） | 0.21 | 0.38 | 2.53 | 1.96 | 1.50 |
| pycocotools の AP（**性能として読まない**） | 0.5767 | 0.4883 | 0.4504 | 0.5908 | 0.4882 |
| 対照: 予測の左右の label を入れ替えた AP | 0.1291 | 0.1642 | 0.2381 | 0.1533 | 0.1492 |

時間と GPU メモリは 1 回の測定で、batch・入力の大きさ・数値精度がモデルごとに違う。横に並べて速さの優劣とは読まない。反復の時間はデータの読み込み（worker 4）を含む。GPU 全体の使用は反復の区切りで見た値なので、確保の最大を下回ることがある（DINO）。
記録は `records/trials.json`、出力は版管理の外の `/home/ubuntu/slocal2/stage2pilot_store/hand_detector_prep/trial/`。

### 7.3 対照

| 対照 | 結果 |
|---|---|
| 正解を予測として入れる | AP 1.0000 |
| 正解の左右の label を入れ替えて入れる | AP 0.0000 |
| 左右反転（実画像 01_1_0241.jpg）。入れ替えあり | RF-DETR [1, 0, 3, 2] → [0, 1, 2, 3]、D-FINE [1, 0, 3, 2] → [0, 1, 2, 3]、Relation-DETR [1, 0, 3, 2] → [0, 1, 2, 3]、DINO [1, 0, 3, 2] → [0, 1, 2, 3]。位置は鏡像と 1 画素以内 |
| 同。入れ替えなし | RF-DETR → [1, 0, 3, 2]、D-FINE → [1, 0, 3, 2]、Relation-DETR → [1, 0, 3, 2]、DINO → [1, 0, 3, 2] |
| 自分の左手の bounding box | 反転後の位置で自分の右手の label になる（4 モデルとも True） |
| モデルに通した動画 | ['01', '02', '03', '06', '08', '09', '10', '11', '12', '13', '14', '15']。test との共通 0、04 を足すと 1。道具は 04 のフレームを渡すと止まる（True） |

label は 0 = 自分の左手、1 = 自分の右手、2 = 他者の左手、3 = 他者の右手。

### 7.4 Relation-DETR の構成の決め方

parameter の数が最大の公開の構成は Focal-L で、入力の大きさが 2 つ在る。1200×2000 は、batch と数値精度を下げても GPU メモリが足りなかったので、SPEC 0.2 節の規則に従い、次の Focal-L（800×1333）を 7.2 の試走に使った。800×1333 も batch 2 では足りず、batch 1 で回った。

| 入力 | batch | 数値精度 | 結果 | 表示 |
|---|---|---|---|---|
| 1200×2000 | 2 | fp32 | OutOfMemoryError（最初の反復） | CUDA out of memory. Tried to allocate 284.00 MiB. GPU 0 has a total capacty of 47.40 GiB of which 289.94 MiB is free. Including non-PyTorch memory, this process has 47.10 GiB memory in use. Of the allocated memory 46.33 GiB is allocated by PyTorch, and 440.08 MiB is reserved by PyTorch but unallocated. |
| 1200×2000 | 1 | fp32 | OutOfMemoryError（0 反復の後） | CUDA out of memory. Tried to allocate 1.00 GiB. GPU 0 has a total capacty of 47.40 GiB of which 669.94 MiB is free. Including non-PyTorch memory, this process has 46.73 GiB memory in use. Of the allocated memory 45.09 GiB is allocated by PyTorch, and 1.29 GiB is reserved by PyTorch but unallocated. |
| 1200×2000 | 1 | fp16 | OutOfMemoryError（10 反復の後） | CUDA out of memory. Tried to allocate 2.01 GiB. GPU 0 has a total capacty of 47.40 GiB of which 801.94 MiB is free. Including non-PyTorch memory, this process has 46.60 GiB memory in use. Of the allocated memory 41.61 GiB is allocated by PyTorch, and 4.61 GiB is reserved by PyTorch but unallocated. |
| 800×1333 | 2 | fp32 | OutOfMemoryError（5 反復の後） | CUDA out of memory. Tried to allocate 148.00 MiB. GPU 0 has a total capacty of 47.40 GiB of which 95.94 MiB is free. Including non-PyTorch memory, this process has 47.29 GiB memory in use. Of the allocated memory 45.34 GiB is allocated by PyTorch, and 1.58 GiB is reserved by PyTorch but unallocated. |

Swin-L（COCO 24 epoch、800×1333）は、Focal-L（800×1333）の公開の重みを見落として先に試走したもので、batch 2 で回った。比べる材料として 7.2 の表の右端に残す。
