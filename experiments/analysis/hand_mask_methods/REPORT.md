# REPORT — 手の mask の作り方の比較

契約 `T-2026-12-18-hand-mask-methods-two-hosts`（analysis、andrew と bengio）。`tools/hmm_report.py` が `records/` から作る。判定と逸脱は `tasks/T-2026-12-18-hand-mask-methods-two-hosts/RESULT.md`、命令と出力は同じ場所の `audit.md`。

## 1. 要点

- **最も高いのは C-2（Mask2Former の backbone を DINOv3 の ConvNeXt-L に替えたもの）で、val の mask の AP は 0.7396。** 今の手の塔（0.6778）より 0.062、同じフレームで学習し直した今の構成（C-1、0.6549）より 0.085 高い。backbone だけを替えた比較である
- ただし C-2 の値は 1 つの epoch の高さに寄っている。最良の epoch 5 の前後は 0.699 で、最後の epoch 9 は 0.663。val で epoch を選んでいるので、値の一部は選んだことによる高さの可能性がある。seed を増やして確かめるまで、0.74 を実力の値とは読まない
- **backbone を DINOv3 の ViT-L に替えた C-5 も、今の手の塔を 0.02 以上超えた。** C-5（DINOv3 ViT-L）は 0.7232。baseline との差は +0.0455（0.02 以上）、C-1 との差は +0.0684（0.02 以上）、C-2 との差は -0.0163（0.02 より小さく、優劣は読まない）。最良の epoch 8 の前後は 0.665・0.695（最良との差は 0.029 以上）、最後の epoch 12 は 0.6932。baseline を 0.02 以上超えた候補は、DINOv3 の 2 つだけである
- 最後の epoch どうしで比べると、C-1 の 0.6300 より C-2 は 0.033、C-5 は 0.063 高い。backbone を DINOv3 に替えた効果の向きは、epoch の選び方を変えても残る。一方、最後の epoch の値と今の手の塔（0.6778。val で選んだ epoch）との差は C-2 が −0.015、C-5 が +0.015 で、今の塔より良いとは読めない
- extra のフレームを足して今の構成を学習し直しても、値は上がらなかった（C-1 は baseline より 0.023 低い）。seed 1 つずつの比較なので、extra が害になったとは読まない
- 手の検出の bounding box を SAM 3 に渡す作り方は、学習なしで最高 0.6472（D-1）、bounding box を prompt に fine-tune して最高 0.6829（D-2）。今の手の塔と同じくらいである。**正解の mask も SAM で作られているので、高めに出やすい可能性がある**
- 「手」の 1 クラスだけを検出して左右と自他を後から付ける条件は、手の位置は 4 クラスの検出より正確（手だけの AP で +0.038・+0.052）だが、他者の手の左右の間違いが多く、mask の AP は 0.49〜0.53 にとどまる
- SAM 3 に自分で手を見つけさせる S-1 は、2 epoch で 0.6090（epoch 1 は 0.6040）。学習の長さは時間に収まるように置いたもので、長く学習したときの値は分からない

## 2. 手の mask の AP

Fold A の val の 1,515 フレーム、HTS の hand_seg の mask、pycocotools、1 画像あたり上位 100。C-1〜C-5 と S-1 は val で最も良い epoch、D-2 は人の bounding box を渡したときの平均 IoU が val で最も良い epoch。
★ は SAM 系のモデルを使う候補。**正解の mask は、人が描いた bounding box を SAM に渡して作り、医師が確かめたものなので、SAM 系の候補は正解に似やすい可能性がある。**
すべて seed 1 つの値。候補どうしの 0.02 より小さい差は順位として読まない。baseline は extra を足していないので、作り方の違いは C-1 との差で読む。

| 記号 | 作り方 | AP | AP50 | AP75 | 自分の左 | 自分の右 | 他者の左 | 他者の右 | baseline との差 | C-1 との差 |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 今の手の塔（Mask2Former Swin-L、extra なし。学習していない） | 0.6778 | 0.8039 | 0.7042 | 0.7813 | 0.8794 | 0.4958 | 0.5546 | — | — |
| C-1 | Mask2Former Swin-L（今の手の塔と同じ構成） | 0.6549 | 0.8057 | 0.6813 | 0.7610 | 0.8672 | 0.4577 | 0.5335 | -0.0229 | — |
| C-2 | Mask2Former ＋ DINOv3 ConvNeXt-L | 0.7396 | 0.8450 | 0.7638 | 0.8439 | 0.8854 | 0.5576 | 0.6714 | +0.0618 | +0.0847 |
| C-3 | Mask DINO Swin-L | 0.6887 | 0.8650 | 0.7110 | 0.7275 | 0.8797 | 0.5309 | 0.6166 | +0.0109 | +0.0338 |
| C-4 | Mask R-CNN ＋ ViTDet ViT-L | 0.6295 | 0.8354 | 0.6912 | 0.6996 | 0.7920 | 0.4558 | 0.5705 | -0.0483 | -0.0254 |
| C-5 | Mask2Former ＋ DINOv3 ViT-L ＋ 多段の部品 | 0.7232 | 0.8870 | 0.7360 | 0.7512 | 0.8908 | 0.5640 | 0.6869 | +0.0455 | +0.0684 |
| D-1 ★ | D-FINE X 4 クラス → SAM 3（学習なし） | 0.6472 | 0.8487 | 0.6904 | 0.6642 | 0.8064 | 0.5368 | 0.5813 | -0.0306 | -0.0077 |
| D-1 ★ | D-FINE X 1 クラス＋P1 → SAM 3（学習なし） | 0.4864 | 0.6070 | 0.5306 | 0.7138 | 0.7794 | 0.2603 | 0.1920 | -0.1914 | -0.1685 |
| D-1 ★ | D-FINE X 1 クラス＋P2 → SAM 3（学習なし） | 0.5042 | 0.6259 | 0.5495 | 0.7357 | 0.8028 | 0.3045 | 0.1739 | -0.1735 | -0.1506 |
| D-1 ★ | RF-DETR L 4 クラス → SAM 3（学習なし） | 0.6384 | 0.8580 | 0.6774 | 0.6115 | 0.7923 | 0.5342 | 0.6156 | -0.0394 | -0.0165 |
| D-1 ★ | RF-DETR L 1 クラス＋P1 → SAM 3（学習なし） | 0.4987 | 0.6556 | 0.5344 | 0.6351 | 0.7686 | 0.3118 | 0.2793 | -0.1791 | -0.1562 |
| D-1 ★ | RF-DETR L 1 クラス＋P2 → SAM 3（学習なし） | 0.5005 | 0.6614 | 0.5380 | 0.6415 | 0.7927 | 0.3208 | 0.2471 | -0.1773 | -0.1544 |
| D-2 ★ | D-FINE X 4 クラス → SAM 3（bounding box を prompt に fine-tune） | 0.6829 | 0.8537 | 0.7064 | 0.6970 | 0.8660 | 0.5506 | 0.6181 | +0.0052 | +0.0280 |
| D-2 ★ | D-FINE X 1 クラス＋P1 → SAM 3（bounding box を prompt に fine-tune） | 0.5094 | 0.6087 | 0.5352 | 0.7341 | 0.8313 | 0.2642 | 0.2079 | -0.1684 | -0.1455 |
| D-2 ★ | D-FINE X 1 クラス＋P2 → SAM 3（bounding box を prompt に fine-tune） | 0.5285 | 0.6270 | 0.5547 | 0.7600 | 0.8562 | 0.3104 | 0.1873 | -0.1493 | -0.1264 |
| D-2 ★ | RF-DETR L 4 クラス → SAM 3（bounding box を prompt に fine-tune） | 0.6696 | 0.8607 | 0.6852 | 0.6354 | 0.8452 | 0.5500 | 0.6479 | -0.0081 | +0.0148 |
| D-2 ★ | RF-DETR L 1 クラス＋P1 → SAM 3（bounding box を prompt に fine-tune） | 0.5199 | 0.6567 | 0.5319 | 0.6488 | 0.8208 | 0.3172 | 0.2928 | -0.1578 | -0.1349 |
| D-2 ★ | RF-DETR L 1 クラス＋P2 → SAM 3（bounding box を prompt に fine-tune） | 0.5223 | 0.6603 | 0.5372 | 0.6555 | 0.8485 | 0.3263 | 0.2589 | -0.1555 | -0.1326 |
| S-1 ★ | SAM 3 を 4 クラスの mask に fine-tune | 0.6090 | 0.7765 | 0.6179 | 0.6367 | 0.8464 | 0.4673 | 0.4855 | -0.0688 | -0.0459 |
| 参考 ★ | 今の手の塔の予測の bounding box → SAM 3（学習なし。前の契約 `T-2026-12-18-hand-box-errors-sam3-box-prompt` の記録。測り直していない） | 0.6337 | 0.7848 | 0.6682 | 0.7491 | 0.8356 | 0.4599 | 0.4900 | -0.0441 | -0.0212 |

### 2.1 最良の epoch と最後の epoch

| 記号 | 作り方 | 最良の epoch | AP | 最後の epoch | AP | 差 |
|---|---|---|---|---|---|---|
| C-1 | Mask2Former Swin-L（今の手の塔と同じ構成） | 2 | 0.6549 | 6 | 0.6300 | -0.0248 |
| C-2 | Mask2Former ＋ DINOv3 ConvNeXt-L | 5 | 0.7396 | 9 | 0.6629 | -0.0766 |
| C-3 | Mask DINO Swin-L | 2 | 0.6887 | 6 | 0.6581 | -0.0306 |
| C-4 | Mask R-CNN ＋ ViTDet ViT-L | 4 | 0.6295 | 8 | 0.6012 | -0.0283 |
| C-5 | Mask2Former ＋ DINOv3 ViT-L ＋ 多段の部品 | 8 | 0.7232 | 12 | 0.6932 | -0.0300 |
| D-2 | D-FINE X 4 クラス → SAM 3（bounding box を prompt に fine-tune） | 5 | 0.6829 | 5 | 0.6829 | +0.0000 |
| D-2 | D-FINE X 1 クラス＋P1 → SAM 3（bounding box を prompt に fine-tune） | 5 | 0.5094 | 5 | 0.5094 | +0.0000 |
| D-2 | D-FINE X 1 クラス＋P2 → SAM 3（bounding box を prompt に fine-tune） | 5 | 0.5285 | 5 | 0.5285 | +0.0000 |
| D-2 | RF-DETR L 4 クラス → SAM 3（bounding box を prompt に fine-tune） | 5 | 0.6696 | 5 | 0.6696 | +0.0000 |
| D-2 | RF-DETR L 1 クラス＋P1 → SAM 3（bounding box を prompt に fine-tune） | 5 | 0.5199 | 5 | 0.5199 | +0.0000 |
| D-2 | RF-DETR L 1 クラス＋P2 → SAM 3（bounding box を prompt に fine-tune） | 5 | 0.5223 | 5 | 0.5223 | +0.0000 |
| S-1 | SAM 3 を 4 クラスの mask に fine-tune | epoch2 | 0.6090 | epoch2 | 0.6090 | +0.0000 |

### 2.2 epoch ごとの val の mask の AP（学習中の採点）

| 記号 | epoch: AP |
|---|---|
| C-1 | 1: 0.5965、2: 0.6549、3: 0.6151、4: 0.6465、5: 0.6291、6: 0.6300 |
| C-2 | 1: 0.5852、2: 0.6269、3: 0.6721、4: 0.6994、5: 0.7396、6: 0.6994、7: 0.7043、8: 0.6783、9: 0.6629 |
| C-3 | 1: 0.6267、2: 0.6887、3: 0.6443、4: 0.6635、5: 0.6846、6: 0.6581 |
| C-4 | 1: 0.5726、2: 0.6032、3: 0.6212、4: 0.6295、5: 0.6212、6: 0.5948、7: 0.6288、8: 0.6012 |
| C-5 | 1: 0.5519、2: 0.6228、3: 0.6657、4: 0.6769、5: 0.6970、6: 0.6906、7: 0.6652、8: 0.7232、9: 0.6947、10: 0.6911、11: 0.6619、12: 0.6932 |

## 3. 手の検出の bounding box の AP

正解は人が描いた側の手の bounding box（`data/annotations/egosurgery_tool_hand/val.json`、1,515 フレーム・4,918 個）。HTS の hand_seg の bbox の欄は、学習にも採点にも使っていない。
「手だけ」は 4 クラスを 1 つにまとめた値。1 クラスの検出の「手だけ」は、検出の score をそのまま使う。P1・P2 の行の score は、検出の score と分類器の確率の積。

| 検出 | 4 クラス AP | AP50 | AP75 | 自分の左 | 自分の右 | 他者の左 | 他者の右 | 手だけ AP | AP50 | AP75 |
|---|---|---|---|---|---|---|---|---|---|---|
| RF-DETR L 4 クラス | 0.6207 | 0.8163 | 0.6265 | 0.5177 | 0.8414 | 0.4998 | 0.6239 | 0.6493 | 0.8726 | 0.6526 |
| RF-DETR L 1 クラス＋P1 | 0.4886 | 0.6406 | 0.4876 | 0.5487 | 0.8256 | 0.2929 | 0.2871 | 0.6667 | 0.8930 | 0.6673 |
| RF-DETR L 1 クラス＋P2 | 0.4924 | 0.6481 | 0.4879 | 0.5524 | 0.8489 | 0.3151 | 0.2532 | 0.6739 | 0.8956 | 0.6774 |
| D-FINE X 4 クラス | 0.6388 | 0.8206 | 0.6612 | 0.5884 | 0.8594 | 0.4985 | 0.6088 | 0.6827 | 0.8843 | 0.7070 |
| D-FINE X 1 クラス＋P1 | 0.4679 | 0.6008 | 0.4815 | 0.6391 | 0.8297 | 0.2161 | 0.1866 | 0.7123 | 0.9059 | 0.7480 |
| D-FINE X 1 クラス＋P2 | 0.4929 | 0.6202 | 0.5138 | 0.6716 | 0.8527 | 0.2766 | 0.1707 | 0.7193 | 0.9092 | 0.7564 |
| RF-DETR L 1 クラス | — | — | — | — | — | — | — | 0.6876 | 0.9016 | 0.6930 |
| D-FINE X 1 クラス | — | — | — | — | — | — | — | 0.7344 | 0.9187 | 0.7726 |

### 3.1 検出の学習（学習中の採点）

| 検出 | 最良の epoch | AP | 最後の epoch | AP | 止まった理由 | epoch: AP |
|---|---|---|---|---|---|---|
| RF-DETR L 4 クラス | 6 | 0.6205 | 7 | 0.6151 | 規則 | 1: 0.6021、2: 0.6162、3: 0.6118、4: 0.6118、5: 0.6057、6: 0.6205、7: 0.6151 |
| RF-DETR L 1 クラス | 1 | 0.6887 | 6 | 0.6622 | 規則 | 1: 0.6887、2: 0.6722、3: 0.6817、4: 0.6612、5: 0.6709、6: 0.6622 |
| D-FINE X 4 クラス | 9 | 0.6387 | 14 | 0.6156 | 規則 | 1: 0.5775、2: 0.5717、3: 0.5979、4: 0.5922、5: 0.6071、6: 0.5902、7: 0.6199、8: 0.6229、9: 0.6387、10: 0.6092、11: 0.6146、12: 0.6221、13: 0.6219、14: 0.6156 |
| D-FINE X 1 クラス | 1 | 0.7342 | 6 | 0.7016 | 規則 | 1: 0.7342、2: 0.7142、3: 0.6929、4: 0.6921、5: 0.7326、6: 0.7016 |

### 3.2 クラスを決める部分（P1・P2）

| 検出 | 案 | parameter の数 | 最良の epoch | AP | 最後の epoch | AP | 学習に使った bounding box（正解と対応 / score 0.05 以上） | 左右の正解率 | 自他の正解率 | 4 クラスの正解率 |
|---|---|---|---|---|---|---|---|---|---|---|
| RF-DETR L 1 クラス | P1 | 134,158 | 19 | 0.4886 | 30 | 0.4785 | 50,396 / 114,119 | 0.8647 | 0.9463 | 0.8388 |
| RF-DETR L 1 クラス | P2 | 1,123,086 | 15 | 0.4924 | 30 | 0.4824 | 50,396 / 114,119 | 0.8658 | 0.9679 | 0.8543 |
| D-FINE X 1 クラス | P1 | 134,158 | 7 | 0.4679 | 30 | 0.4592 | 65,598 / 267,573 | 0.8279 | 0.9261 | 0.7937 |
| D-FINE X 1 クラス | P2 | 1,123,086 | 15 | 0.4929 | 30 | 0.4791 | 65,598 / 267,573 | 0.8469 | 0.9590 | 0.8307 |

正解率は、val の予測（score 0.05 以上）のうち正解と IoU 0.5 以上で 1 対 1 に対応したものについて、分類器の label と正解のクラスを比べた値（`records/cls_accuracy.json`）。4 クラスの検出の行は 3.3 節。

### 3.3 対応した手のクラスの正解率（4 クラスの検出と並べる）

| 検出 | 対応した数 | 左右の正解率 | 自他の正解率 | 4 クラスの正解率 |
|---|---|---|---|---|
| RF-DETR L 4 クラス | 4,563 | 0.9424 | 0.9871 | 0.9358 |
| RF-DETR L 1 クラス＋P1 | 4,709 | 0.8647 | 0.9463 | 0.8388 |
| RF-DETR L 1 クラス＋P2 | 4,709 | 0.8658 | 0.9679 | 0.8543 |
| D-FINE X 4 クラス | 4,785 | 0.9310 | 0.9852 | 0.9241 |
| D-FINE X 1 クラス＋P1 | 4,833 | 0.8279 | 0.9261 | 0.7937 |
| D-FINE X 1 クラス＋P2 | 4,833 | 0.8469 | 0.9590 | 0.8307 |

## 4. 候補ごとの設定

`records/settings.json`（学習の前、2026-12-19T00:50:09+09:00 に書いた）の写し。重みの sha256 と出所はそのファイルに在る。

### C-1

- 学習の設定: 今の手の塔と同じ
- batch: 8
- 1 度に通す枚数: 2
- optimizer: AdamW lr 1e-4、backbone ×0.1、weight decay 0.05、clip 0.01
- augmentation: 左右反転（左右の label を入れ替え）、LSJ {'scale': (1024, 1024), 'ratio_range': (0.1, 2.0), 'crop_size': (1024, 1024), 'crop_type': 'absolute', 'allow_negative_crop': True, 'flip_prob': 0.5}、色の揺らし
- 評価の入力: 短辺 800・長辺 1333
- 収束の規則: val の mask の AP の最良が 4 epoch 更新されなければ止める。上限 36 epoch
- 精度: bfloat16
- 正解: HTS の mask
- 環境: .venv
- 構成: Mask2Former Swin-L
- 重み: `mask2former_swin-l-p4-w12-384-in21k_16xb1-lsj-100e_coco-panoptic_20220407_104949-82f8d28d.pth`（mmdet の配布（Mask2Former Swin-L、COCO panoptic）、Apache-2.0、sha256 82f8d28d3d096dec…）
- 違い: 学習のフレームに extra を足しただけ

### C-2

- 学習の設定: 今の手の塔と同じ
- batch: 8
- 1 度に通す枚数: 2
- optimizer: AdamW lr 1e-4、backbone ×0.1、weight decay 0.05、clip 0.01
- augmentation: 左右反転（左右の label を入れ替え）、LSJ {'scale': (1024, 1024), 'ratio_range': (0.1, 2.0), 'crop_size': (1024, 1024), 'crop_type': 'absolute', 'allow_negative_crop': True, 'flip_prob': 0.5}、色の揺らし
- 評価の入力: 短辺 800・長辺 1333
- 収束の規則: val の mask の AP の最良が 4 epoch 更新されなければ止める。上限 36 epoch
- 精度: bfloat16
- 正解: HTS の mask
- 環境: .venv
- 構成: Mask2Former ＋ DINOv3 ConvNeXt-L（4 段の出力に LayerNorm を足す。drop path 0.3 は今の塔と同じ）
- 重み: `model.safetensors`（Hugging Face facebook/dinov3-convnext-large-pretrain-lvd1689m、DINOv3 License、sha256 8bab82eaa133954d…）、`mask2former_swin-l-p4-w12-384-in21k_16xb1-lsj-100e_coco-panoptic_20220407_104949-82f8d28d.pth`（mmdet の配布（Mask2Former Swin-L、COCO panoptic）、Apache-2.0、sha256 82f8d28d3d096dec…）
- 違い: backbone だけ

### C-3

- 学習の設定: 今の手の塔と同じ
- batch: 8
- 1 度に通す枚数: 1
- optimizer: AdamW lr 1e-4、backbone ×0.1、weight decay 0.05、clip 0.01
- augmentation: 左右反転（左右の label を入れ替え）、LSJ {'scale': (1024, 1024), 'ratio_range': (0.1, 2.0), 'crop_size': (1024, 1024), 'crop_type': 'absolute', 'allow_negative_crop': True, 'flip_prob': 0.5}、色の揺らし
- 評価の入力: 短辺 800・長辺 1333
- 収束の規則: val の mask の AP の最良が 4 epoch 更新されなければ止める。上限 36 epoch
- 精度: bfloat16
- 正解: HTS の mask
- 環境: .venv-d2
- 構成: Mask DINO Swin-L
- code: IDEA-Research/MaskDINO 3831d8514a3728535ace8d4ecc7d28044c42dd14（Apache-2.0）、detectron2 8b61e102e7708427e039ecd9691bf159f4d34e5d（Apache-2.0）
- 重み: `maskdino_swinl_instance_maskenhanced_52.3.pth`（MaskDINO の公式の配布（COCO instance、Swin-L）、Apache-2.0、sha256 6ad634ffb2b7d802…）
- 違い: box の学習の目標は人の bounding box（mask と組めない 84 個の mask は、この候補の学習からだけ除く）。loss の重みと query 300 は公式。クラスの層は COCO の person の行を写して始める。変形注意は fp32（公式のコードが自動混合精度を切る）、行列積は TF32

### C-4

- 学習の設定: 今の手の塔と同じ
- batch: 8
- 1 度に通す枚数: 2
- optimizer: AdamW lr 1e-4、backbone ×0.1、weight decay 0.05、clip 0.01
- augmentation: 左右反転（左右の label を入れ替え）、LSJ {'scale': (1024, 1024), 'ratio_range': (0.1, 2.0), 'crop_size': (1024, 1024), 'crop_type': 'absolute', 'allow_negative_crop': True, 'flip_prob': 0.5}、色の揺らし
- 評価の入力: 長辺 1024（公式の設定）
- 収束の規則: val の mask の AP の最良が 4 epoch 更新されなければ止める。上限 36 epoch
- 精度: bfloat16
- 正解: HTS の mask
- 環境: .venv-d2
- 構成: Mask R-CNN ＋ ViTDet ViT-L（1 段の head）
- code: detectron2 8b61e102e7708427e039ecd9691bf159f4d34e5d（Apache-2.0）
- 重み: `mask_rcnn_vitdet_l_6146ed.pkl`（detectron2 の公式の配布（ViTDet、Mask R-CNN ViT-L、COCO）、Apache-2.0、sha256 c4dd4e1f0abcac67…）
- 違い: box の学習の目標は C-3 と同じ。head の学習率は今の塔と同じ 1e-4、backbone ×0.1。最大の backbone の ViT-H は、試走で 1 更新 5.89 秒、1 epoch 約 2.7 時間（24 時間で 9 epoch に届かない）なので、ViT-L にした

### C-5

- 学習の設定: 今の手の塔と同じ
- batch: 8
- 1 度に通す枚数: 2
- optimizer: AdamW lr 1e-4、backbone ×0.1、weight decay 0.05、clip 0.01
- augmentation: 左右反転（左右の label を入れ替え）、LSJ {'scale': (1024, 1024), 'ratio_range': (0.1, 2.0), 'crop_size': (1024, 1024), 'crop_type': 'absolute', 'allow_negative_crop': True, 'flip_prob': 0.5}、色の揺らし
- 評価の入力: 短辺 800・長辺 1333
- 収束の規則: val の mask の AP の最良が 4 epoch 更新されなければ止める。上限 36 epoch
- 精度: bfloat16
- 正解: HTS の mask
- 環境: .venv
- 構成: Mask2Former ＋ DINOv3 ViT-L ＋ 公式の多段の部品 DINOv3_Adapter（層 5・12・18・24 の出力）
- code: facebookresearch/dinov3 6876159a11b4df116f30f667f8c9888617df0751（DINOv3 License）
- 重み: `model.safetensors`（Hugging Face facebook/dinov3-vitl16-pretrain-lvd1689m、DINOv3 License、sha256 dcb2e45127cccbf1…）、`mask2former_swin-l-p4-w12-384-in21k_16xb1-lsj-100e_coco-panoptic_20220407_104949-82f8d28d.pth`（mmdet の配布（Mask2Former Swin-L、COCO panoptic）、Apache-2.0、sha256 82f8d28d3d096dec…）
- 違い: backbone と多段の部品。部品の公式のコードから変えたのは 3 点: 変形注意を mmcv の拡張で計算、backbone も学習（×0.1）、BatchNorm を GroupNorm に替える（1 度に通すのが 2 枚で統計が取れないため）

### 検出 RF-DETR L

- 環境: .venv-rfdetr
- code: roboflow/rf-detr b2b16ff8c4287f5c7582fa9b4b97c4d9842f45d4（Apache-2.0）
- 重み: `rf-detr-large-2026.pth`（RF-DETR の公式の配布（COCO）、Apache-2.0、sha256 0f4e20e19a99c0f8…）
- batch: 4
- 上限の epoch: 100
- 設定: 入っている版の既定（TrainConfig）: lr 1e-4、encoder 1.5e-4、層ごとの減衰 0.8、weight decay 1e-4、EMA 0.993、多尺度、反転と切り取り。4 クラスだけ、反転で左右の label を入れ替える
- 収束の規則: 続く 5 epoch の val の bounding box の AP の伸びが 0.005 より小さくなった最初の epoch で止める。重みは val で最も良い epoch（EMA を含む公式の選び方）
- 本数: 4 クラスと 1 クラス

### 検出 D-FINE X

- 環境: .venv-dfine
- code: Peterande/D-FINE c09540b2475cc6eff45b1e1322bbb28eea19bb26（Apache-2.0）
- 重み: `dfine_x_coco.pth`（D-FINE の公式の配布（COCO）、Apache-2.0、sha256 9a82252f2d0426b2…）
- batch: 8
- 上限の epoch: 80
- 入力: 640×640（学習は多尺度）
- 設定: 公式の custom の設定（dfine_hgnetv2_x_custom.yml）に COCO の重みを -t で渡す。公式の batch 32（GPU 4 枚）は 1 枚に載らないので 8 にし、公式の README の線形の換算で lr 6.25e-5、backbone 6.25e-7、EMA 0.999975、warmup ×4。4 クラスだけ、反転で左右の label を入れ替える
- 収束の規則: RF-DETR と同じ
- 本数: 4 クラスと 1 クラス

### クラスを決める部分

- 環境: .venv
- P1: embedding（256 次元。検出の分類の head の入力）＋位置と大きさ 6 → MLP 3 層
- P2: 同じ入力を 1 フレームの bounding box すべて → transformer encoder 2 層（256 次元、4 head）
- 学習: AdamW lr 1e-3、weight decay 1e-2、cosine、30 epoch、batch 32 フレーム。score 0.05 以上の予測のうち IoU 0.5 以上で対応したもの
- epoch の選び方: val の 4 クラスの bounding box の AP

### D-1

- 環境: .venv-sam3
- 重み: `sam3.pt`（Hugging Face facebook/sam3、SAM License、sha256 9999e2341ceef5e1…）
- code: facebookresearch/sam3 a922b94a49a24e442a452361d1cc661bd969d2f4（SAM License）
- 渡し方: 前の契約の hbs_sam.py をそのまま。score 0.05 以上を 1 個ずつ
- 学習: 無し

### D-2

- 環境: .venv-sam3
- 重み: D-1 と同じ重みから
- 学習する部分: prompt encoder と mask decoder（画像の encoder と neck は固定）
- optimizer: AdamW lr 8e-05、weight decay 0.1、clip 0.1、warmup 200、cosine
- epoch: 5
- batch: 4 フレーム
- loss: focal 20.0、dice 1.0、IoU の L1 1.0
- augmentation: 左右反転、bounding box の揺らし（標準偏差 0.1 × 辺、上限 20 画素）
- epoch の選び方: val の人の bounding box を渡したときの平均 IoU
- 違い: SAM 3 の公式のコードに、bounding box を渡す側の fine-tune の設定は無い。学習率・weight decay・clip・揺らしは公式の検出側の fine-tune の設定、loss は SAM 2 の公式の学習の設定から取った。epoch の数と cosine は実行者が置いた

### S-1

- 環境: .venv-sam3tr
- 重み: D-1 と同じ重みから
- code: 同じ版の写しに 1 行の直し（tools/sam3_train.patch。推論専用の計算が学習で止まるため） a922b94a49a24e442a452361d1cc661bd969d2f4
- 設定: 公式の fine-tune の設定（roboflow_v100_full_ft_100_images.yaml）に、同じファイルのコメントに在る mask の loss（focal 200、dice 10、semantic seg）を入れる
- batch: 1
- epoch: 2
- optimizer: 公式の値: transformer 8e-5、画像の encoder 2.5e-5（層ごとの減衰 0.9）、文の encoder 5e-6、weight decay 0.1、clip 0.1
- prompt: HTS の 4 クラスの名前
- augmentation: 公式の大きさの揺らし。反転なし
- epoch の選び方: val の mask の AP
- 違い: 公式は 100 枚 × 20 epoch、GPU 2 枚。学習率の timescale・warmup・cooldown（各 20）を更新の数に比例させた

## 5. 見積もりと実際の時間

最初の学習の開始は 2026-12-19T01:06:46+09:00、新しい学習を始めてよい期限は 2026-12-20T01:06:46+09:00。見積もりは `records/plan.json`（2026-12-19T01:02:30+09:00）。

| 仕事 | GPU | 見積もり（時間） | 実際（時間） | 開始（JST） | 終了（JST） | 最初の開始からの時間 | 結果 |
|---|---|---|---|---|---|---|---|
| C1 | andrew0 | 9.6 | 6.72 | 12-19 01:06 | 12-19 07:49 | 6.72 | 終了コード 0 |
| det_rfdetr4_seed42 | andrew0 | 3.0 | 1.53 | 12-19 07:50 | 12-19 09:22 | 8.26 | 終了コード 0 |
| det_rfdetr1_seed42 | andrew0 | 3.0 | 1.64 | 12-19 07:50 | 12-19 09:28 | 8.37 | 終了コード 0 |
| det_dfine4_seed42 | andrew0 | 4.6 | 3.57 | 12-19 09:28 | 12-19 13:03 | 11.94 | 終了コード 0 |
| det_dfine1_seed42 | andrew0 | 4.6 | 2.49 | 12-19 09:28 | 12-19 11:58 | 10.86 | 終了コード 0 |
| D1 | andrew0 | — | 0.15 | 12-19 13:03 | 12-19 13:12 | 12.09 | 終了コード 0 |
| D2 | andrew0 | 2.4 | 2.25 | 12-19 13:12 | 12-19 15:27 | 14.34 | 終了コード 0 |
| D2_infer | andrew0 | — | 0.3 | 12-19 15:27 | 12-19 15:45 | 14.64 | 終了コード 0 |
| C3 | bengio0 | 17.6 | 13.71 | 12-19 01:06 | 12-19 14:49 | 13.71 | 終了コード 0 |
| C2 | andrew1 | 6.8 | 7.84 | 12-19 01:06 | 12-19 08:57 | 7.84 | 終了コード 0 |
| C5 | andrew1 | 12.4 | 20.67 | 12-19 08:57 | 12-20 05:37 | 28.52 | 終了コード 0 |
| C4 | bengio1 | 14.8 | 13.53 | 12-19 01:06 | 12-19 14:38 | 13.53 | 終了コード 0 |
| S1 | bengio1 | 7.3 | 7.69 | 12-19 14:38 | 12-19 22:19 | 21.22 | 終了コード 0 |
| S1short | bengio1 | 3.8 | — | — | — | — | 見積もりを足すと 24 時間を超える |

時間は仕事の始めから終わりまで（学習、epoch ごとの評価、終わりの評価）。手の検出は 1 枚の GPU で同じモデルの 2 本を同時に動かした。D1 と D2_infer は学習の無い推論で、見積もりを置いていない。S1short は、S-1 を始めるのが遅れたときに 1 epoch に縮めて回すための予備で、S-1 が 2 epoch で回ったので要らなかった。C-5 の学習の間、同じ台で CPU の集計を何度か動かした。

### 5.1 学習の GPU メモリと台

| 学習 | 台 | 選んだ epoch | 止まった epoch | 学習と評価の時間 | GPU メモリの最大（割り当て、GiB） |
|---|---|---|---|---|---|
| C-1 | Andrew | 2 | 6 | 6.42 | 22.4 |
| C-2 | Andrew | 5 | 9 | 7.58 | 16.6 |
| C-3 | Bengio | 2 | 6 | 13.71 | 22.5 |
| C-4 | Bengio | 4 | 8 | 13.52 | 34.0 |
| C-5 | Andrew | 8 | 12 | 20.01 | 26.6 |
| D-2 | Andrew | 5 | 5 | 2.24 | 9.2 |
| S-1 | Bengio | 2 | 2 | 7.40 | 18 GB（公式の道具の表示。1e9 で割って切り捨て） |
| RF-DETR L 4 クラス | Andrew | 6 | 7 | 1.52 | 4.9 |
| RF-DETR L 1 クラス | Andrew | 1 | 6 | 1.36 | 4.9 |
| D-FINE X 4 クラス | Andrew | 9 | 14 | 3.56 | 13.3 |
| D-FINE X 1 クラス | Andrew | 1 | 6 | 2.04 | 13.3 |

## 6. 学習のフレーム

分割の train 9,627 枚 ＋ extra のうち train の動画 2,986 枚 ＋ 手の正解が無い train の 30 枚 = 12,643 枚。extra の val・test の動画のフレームは使っていない。手の正解が無い 30 枚の中には、手が写っている画像が在る（03_2_0569・03_2_0813 など。注釈の漏れの疑い。直していない）。

| 注釈 | 使う候補 | フレーム | 動画 | val・test の動画との共通 | 対照（04 を足す） |
|---|---|---|---|---|---|
| H4_train.json | C-1、C-2、C-5 | 12,643 | 01・02・03・06・08・11・12・13・14・15 | 0 | 1（04） |
| H4box_train.json | C-3、C-4 | 12,643 | 01・02・03・06・08・11・12・13・14・15 | 0 | 1（04） |
| sam_train.json | D-2 | 12,609 | 01・02・03・06・08・11・12・13・14・15 | 0 | 1（04） |
| s1_train.json | S-1 | 12,643 | 01・02・03・06・08・11・12・13・14・15 | 0 | 1（04） |
| det4_train.json | RF-DETR L 4 クラス、D-FINE X 4 クラス | 12,643 | 01・02・03・06・08・11・12・13・14・15 | 0 | 1（04） |
| det1_train.json | RF-DETR L 1 クラス、D-FINE X 1 クラス | 12,643 | 01・02・03・06・08・11・12・13・14・15 | 0 | 1（04） |

## 7. 起票者の予測の当否

- 「C-1 は baseline 以上」: **外れ**。C-1 0.6549、baseline 0.6778（差 -0.0229）
- 「D-1 の mask の AP は、手の検出の 4 クラスの bounding box の AP より高くならない」: **外れ**。6 通りのうち 6 通りで mask の AP のほうが高い。正解の作り方が違う 2 つの AP（人の bounding box と、SAM で作った mask）の比較である

| 検出 | D-1 の mask の AP | 検出の 4 クラスの bounding box の AP | 差 |
|---|---|---|---|
| D-FINE X 4 クラス | 0.6472 | 0.6388 | +0.0084 |
| D-FINE X 1 クラス＋P1 | 0.4864 | 0.4679 | +0.0185 |
| D-FINE X 1 クラス＋P2 | 0.5042 | 0.4929 | +0.0113 |
| RF-DETR L 4 クラス | 0.6384 | 0.6207 | +0.0177 |
| RF-DETR L 1 クラス＋P1 | 0.4987 | 0.4886 | +0.0101 |
| RF-DETR L 1 クラス＋P2 | 0.5005 | 0.4924 | +0.0081 |

## 8. 採点の対照

| 対照 | 期待 | 実測 |
|---|---|---|
| 正解の mask を予測として入れる | AP 1.0 | 1.0000 |
| 左右の label を入れ替える（ght15_hmm_C2_seed42/preds_best.json） | 0.7396 から下がる | 0.0824 |
| mask を 1 個空にする | 0.739551 から変わる | 0.738783 |
| 正解の bounding box を予測として入れる | AP 1.0 | 1.0000 |
| bounding box の正解を HTS の bbox の欄に替える | 0.6388 から変わる（人の側を使っていることの確認） | 0.6360 |
| P の label をでたらめに付ける | 0.4929 から下がる | 0.0859 |
