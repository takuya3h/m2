"""REPORT.md を、書いた本文と tables.md から作る。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402

HEAD = """# RF-DETR、D-FINE、TinyFormer を Fold A の術具検出で学習し、検出塔と同じ採点で比べる — REPORT

契約 `T-2027-01-01-external-detectors-fold-a`（analysis）。学習は 14 本で、全部 1 回で最後の epoch まで終わった（2027-01-01 04:10 〜 01-02 05:25 JST）。判定・逸脱・起票者の誤りは `tasks/T-2027-01-01-external-detectors-fold-a/RESULT.md`、命令と出力は同じ場所の `audit.md`。
表 T1〜T10 は `tools/edf_report.py` が `records/` から作った。

## 1 読むときの注意

- 値は val で、学習率と epoch を同じ val で選んでいるので、高めに出うる。Fold A だけである。test は読んでいない
- 学習の前の重み、入力の大きさ、探索の量が検出塔と揃っていない（2 章）
- D-FINE は、全部の run で EMA の warmup を公式の設定の 0 から 1000 に変えた（利用者の決定。学習を始める前に決めた）
- D-FINE と TinyFormer は、学習率の端の水準（3 倍）が選ばれた。さらに高い学習率は測っていない
- 「印」は、選んだ epoch が学習の最後の 1 割に在る run（学習が足りない疑い）。D-FINE と TinyFormer は、増強を止めた後の最後の段で値が上がる作りなので、印だけでは足りないと決められない
- 台: RF-DETR と D-FINE は andrew、TinyFormer は lecun（どちらも RTX A6000）。検出塔と台は揃えていない。TinyFormer の時間の値は、lecun をほかの誰かが同時に使っていた時間（1/3 倍の run は約 3 時間、1 倍の run は約 15 時間）を含む
- small（32×32 画素未満）の AP は、val に 4 個しか無い bounding box の値である（medium は 86 個、全部で 4,707 個）

## 2 検出塔と揃わないもの（SPEC 2.3 節。測った値を入れた）

| 項目 | 検出塔 | RF-DETR L | D-FINE L | TinyFormer L |
|---|---|---|---|---|
| 学習の前の重み | ImageNet、COCO | DINOv2、Objects365、COCO（DINOv2 と COCO は README、Objects365 は論文 arXiv 2511.09554 の記載） | Objects365、COCO。別の行で COCO だけ | DINOv3、COCO（論文 arXiv 2605.25046 と README の記載。Objects365 を経た重みは X と XL だけ） |
| 評価の入力 | 1333×750 前後（縦横比を保つ） | 704×704（保たない） | 640×640（保たない） | 640×640（保たない） |
| 学習設定の探索 | 無し（学習率 1e-4）。別の行で 20 点の探索 | 学習率 3 点 | 学習率 3 点 | 学習率 3 点 |
| 長さの決め方 | val で止める | 固定（100 epoch） | 固定（36 epoch） | 固定（68 epoch） |
| parameter の数 | 48,693,600 | 33,663,368 | 31,110,577 | 33,903,337 |
| EMA | 使っていない | 使う（decay 0.993） | 使う（decay 0.9999、warmup 1000） | 使う（decay 0.9999、warmup 1000） |
| 数値精度（学習） | fp16 | bf16 | fp16 | fp16 |

- 15 クラスで組み立てたときの数。公式の表の値（RF-DETR 33.9M、D-FINE 31M、TinyFormer 33.6M）と違うのは、分類の部分の大きさと、推論では使わない部分を数えるかによる
- RF-DETR の分類の部分には、COCO の重みの先頭の 16 行がそのまま写る（公式の作り）。D-FINE と TinyFormer の分類の部分は乱数から始まる（番号の対応で写す処理は、15 クラスでは途中で例外になり、写されない）
- 使われた設定の全文は `records/runs/<run>/settings.json`、モデルに入った画像の大きさと batch は `inputs.json`、epoch ごとの値は `history.json`。RF-DETR の学習の変換は `records/rfdetr_transforms.json`

## 3 採点

- 相手と本契約の run に、同じ pycocotools の COCOeval（IoU 0.5〜0.95、area all、maxDets 100）を使った。本契約の run の予測は、保存した EMA の重みから fp32 で推論し直したもの。NMS なし、score の下限なし、上位 300 件、元の画像の座標
- 相手 10 本の採点は、どれも過去の記録と差 0.0
- **注釈の番号 0 の正解（動画 09 の Skewer 1 個）は、当たっても pycocotools が「当たっていない」と数える。** 記録の値と揃えるため、そのまま使った。全部の行が同じ影響を受ける。番号を 1 ずつ足すと、検出塔 seed 42 は 0.727345 から 0.728696 になる
- val に注釈の無い Retractor は平均から除いた
- RF-DETR の出力は 15 クラスのほかに枠を 1 つ持つ。その枠の予測を落としたので、1 枚あたりの予測が 300 件より少ないことが在る（1,515 枚で最大 41 件の差）
- 1 枚の時間（T1）: val の 200 枚のうち始めの 20 枚を捨てた 180 枚の中央値。andrew の GPU 1 枚に単独、batch 1、fp32。元の大きさの画像を GPU に置いた所から、縮小・正規化・モデル・後処理まで。画像の読み込みと、CPU での縮小は含まない

"""


def main():
    t = (C.O / "tables.md").read_text().split("\n", 1)[1]
    (C.O / "REPORT.md").write_text(HEAD + "# 表\n\n" + t)


if __name__ == "__main__":
    main()
