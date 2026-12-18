# 手の mask の作り方を比べる

**task_id:** T-2026-12-18-hand-mask-methods-two-hosts  **kind:** analysis

## 0. 位置づけ

目的は、手の mask を今より正確に出すこと。手の mask は、把持塔（持たれた術具の mask を出すモデル）の入力と、握り方の情報と、手と術具の対応づけに使う。その先の目的は、術具検出と工程認識の精度である。

比べるのは、手の mask の作り方である。主な指標は、Fold A の val での mask の AP。baseline は今の手の塔（手の mask を出すモデル。Mask2Former、backbone は Swin-L。記録では H4x_all）の 0.6778。

契約は 1 本で、andrew から bengio を ssh で動かす。実行者は、全体の時間が最も短くなるように、候補を 2 台の GPU（各 2 枚）に割り当てる。

語: extra は「HTS の注釈のうち、術具の注釈の分割に属さないフレームのファイル」、prompt は「SAM 系のモデルに渡す指示」、embedding は「モデルの中間の出力のベクトル」。

### 0.1 利用者の決定（2026-12-18）

- 主な指標は mask の AP。baseline は今の手の塔の mask
- 手の bounding box の注釈は、EgoSurgery-Tool の側（人が描いたもの）だけを使う。HTS の手の bounding box（mask を囲む長方形）は使わない。手の mask の正解は HTS の mask
- 学習には、extra のうち train の動画のフレームを足す（足さない条件は回さない）
- seed は、すべての候補で 1 つ（42）
- epoch は、val で最も良いものを選んでよい
- 手の検出のモデルは RF-DETR と D-FINE。入力の大きさは公式の既定だけ
- 手の検出は、4 クラスをそのまま検出する条件と、「手」の 1 クラスだけを検出して左右と自分・他者を別の部分で決める条件の、両方を回す。別の部分は 2 つの案（4.3 節）
- SAM 系のモデルを使う候補は、優先の順を後ろにする
- 24 時間以内に終える。契約の種類は analysis（提案カードを通さない）
- 環境や重みが無ければ、作る・取る。動くかどうかは契約の中で確かめる
- 配布元への login は、andrew と bengio で済ませた

### 0.2 起票者が決めた点（利用者が直すことがある）

1. 候補と優先の順（3 章）。DINOv3 の backbone は ConvNeXt-L と ViT-L の 2 つを候補にした
2. 今の手の塔を、extra を足して学習し直す候補（C-1）を足した。ほかの候補が extra を足して学習するので、差が extra によるものか作り方によるものかを分けるため
3. 24 時間に収まらない候補は、優先の順の後ろから回さずに残す（止まって聞かない）
4. 手の検出の学習の長さは、val の値の伸びが止まる所で決める（4.2 節）
5. SAM 系のモデルに渡す bounding box の score の下限は 0.05（前の契約と同じ）
6. 幅が 0 の bounding box 1 個（`01_1_0843`）は学習から除く。手の無いフレームは学習に入れる
7. bengio では、repo の作業ツリーを変えない。コードは、保存先の下に置いた別の写しで動かす（2 章）

## 1. 前提

### 1.1 確かめた事実（出所つき）

- 今の手の塔の val の mask の AP は 0.6777540176968195（クラス別: 自分の左 0.7813、自分の右 0.8794、他者の左 0.4958、他者の右 0.5546）。学習は GPU 1 枚で 7.50 時間。収束の規則で止め、val で選んだ回の値である（`tasks/T-2026-12-15-grasp-hand-towers-rebuild-tool15/RESULT.md`）
- 手の塔の予測の bounding box を、学習していない SAM 3 に渡した mask の AP は 0.6337 で、同じ bounding box・label・score の手の塔自身の mask は 0.6549。正解の bounding box を渡すと mask の IoU の中央値は 0.9616（`tasks/T-2026-12-18-hand-box-errors-sam3-box-prompt/RESULT.md` 3.6・3.7 節）
- SAM 3 の環境（`.venv-sam3`）と重みは andrew に在る。bounding box の渡し方、GPU メモリ、時間は同じ文書の 3.5 節
- 手の正解（人が描いた側の手だけの注釈）は `data/annotations/egosurgery_tool_hand/` の `train.json`（9,627 画像・27,726 行）と `val.json`（1,515・4,918）。併合した `instances_train.json` は手がずれているので使わない（`tasks/T-2026-12-18-hand-merge-fix-and-detector-prep/RESULT.md` 3.3・3.4 節）
- extra のうち train の動画の分は、手の mask が 2,986 フレーム・7,897 個。同じフレームに、人が描いた手の bounding box が `data/raw/OpenSurgery_Dataset/00_master_annotations/annotations_raw/` に在る（同じ文書の 3.2 節）
- RF-DETR（L）と D-FINE（X）は andrew で試走が回った。仮想環境は `.venv-rfdetr` と `.venv-dfine`。標準の左右反転は左右の label を入れ替えないので、入れ替える変換（`experiments/analysis/hand_detector_prep/tools/hdp_flip.py`）を使う。embedding は、最後の分類の head の入力（query ごとに 256 次元）から取り出せる（同じ文書の 3.5 節）
- `.venv` で始まる仮想環境、`.git`、git が追跡するコードは、台の間で同期されない。`data/` などの git の対象外の成果物は同期される（`.stglobalignore`）
- repo の位置は、andrew も bengio も `~/slocal2/m2`（`context/env-facts.md`）

### 1.2 確かめていない前提（契約の中で確かめる）

- andrew から bengio へ ssh が届くか。bengio の GPU が空いているか
- bengio に、手の塔の学習に使う仮想環境（`.venv`）と、保存先（`/home/ubuntu/slocal2/stage2pilot_store`）の材料が在るか
- Mask DINO、Mask R-CNN、DINOv3 の backbone を使う Mask2Former、SAM 3 の fine-tune が、動くか
- DINOv3 の重みの承認が下りているか

### 1.3 道具と材料

- 保存先: `$S` は `/home/ubuntu/slocal2/stage2pilot_store`。本契約の保存先は `$S/hand_mask_methods`（2 台とも同じ名前）
- 手の塔の学習と評価の道具: `experiments/analysis/grasp_hand_towers_tool15/tools/`（`ght15_tower.py`、`ght15_checks.py`）。保存された予測は `$S/grasp_hand_towers_tool15/checks/preds_H4x_all.json`
- SAM 3 の道具: `experiments/analysis/hand_box_sam3_probe/tools/`（`hbs_sam.py`、`hbs_measure.py`、`sam_env.sh`）
- 手の検出の道具: `experiments/analysis/hand_detector_prep/tools/`（`hdp_train.py`、`hdp_flip.py`、`hdp_infer.py`、`hdp_eval.py`、`hdp_extra.py`）
- Mask DINO を包むコード: `src/egosurgery/models/heads/mask_dino_head.py`

## 2. 禁止と申し送り

- 注入された節（prohibitions、issuer_cautions、env_p0、folds、split）を読む
- **test の動画のフレームを、どのモデルにも通さない。** extra のうち val の動画と test の動画のフレームを、学習に使わない
- 手の bounding box の注釈は、人が描いた側だけを使う。HTS の hand_seg の bbox の欄を、学習にも採点にも使わない
- `data/` に書かない。過去の run、過去の REPORT、既存の `experiments/` の中、既存の checkpoint、凍結した塔、`third_party`、検査の道具を変えない。禁止は実行者の操作に対するものであり、同期の処理による配布を含まない
- 既存の仮想環境に package を足さない。新しい仮想環境は、repo の直下に `.venv` で始まる名前で作る。OS の package を変えない。cache、重み、取得したコード、学習の出力は保存先に置く
- コードと重みは、公式の配布元から取る。取得元、版、sha256、license を記録する。Objects365 で事前学習した重みは使ってよい（利用者 2026-12-18）。配布元の同意の画面を、実行者が利用者の代わりに操作しない。承認が下りていない重みは、取らずに記録する
- **秘匿の値（token、ssh の鍵など）を、会話、ログ、記録、報告、commit のどこにも出さない。** 認証の有無は、在るか無いかだけで判定する。秘匿の値を repo や保存先のファイルに書かない。別の台へ写さない
- **bengio について。**
  - ssh は、既に在る設定と鍵で届く場合だけ使う。鍵を作らない。設定を書き換えない。初めての接続で `known_hosts` が変わるなら、別のファイルに向けて、既存のファイルを変えない
  - bengio の repo（`~/slocal2/m2`）の分岐、作業ツリー、未追跡のファイルを変えない。本契約の分岐のコードは、bengio の保存先の下に別の写しを置いて動かす。データと既存の仮想環境は、bengio の repo の場所のものを読む
  - bengio で新しく作ってよいのは、repo の直下の新しい仮想環境と、保存先の下のものだけ
  - bengio のほかの compute プロセスは止めない。在れば利用者に伝える
  - ssh が届かない、または実行基盤が拒むときは、回避せず、andrew だけで進めて、報告に書く
- compute プロセスは `/proc/PID/exe` の解決か、引数の要素の完全一致で数える。`scripts/gpu_hold.py`（GPU の排他確保の常駐）は数えない
- 生成物（`context/auto/`、`tasks/inbox.md`）の再生成と `-check` を行わない
- PR の base は phase0。分岐は `feat/` で始まる。PR が存在する状態で終える

## 3. 候補と優先の順

上から順に優先する。24 時間に収まらないと分かった候補は、後ろから回さずに残す。

| 順 | 記号 | 手の mask の作り方 | 学習するもの |
|---|---|---|---|
| 1 | C-1 | 今の手の塔と同じ構成を、extra を足して学習し直す | 手の塔 |
| 2 | C-2 | Mask2Former の backbone を DINOv3 の ConvNeXt-L に替える | 手の塔 |
| 3 | C-3 | Mask DINO | 手の塔 |
| 4 | C-4 | Mask R-CNN | 手の塔 |
| 5 | C-5 | Mask2Former の backbone を DINOv3 の ViT-L に替える（多段の特徴へつなぐ部品を足す） | 手の塔 |
| 6 | D-1 | 手の検出の bounding box を、学習していない SAM 3 に渡す | 手の検出（4.2 節）と、クラスを決める部分（4.3 節） |
| 7 | D-2 | 手の検出の bounding box を、bounding box を prompt にする形で fine-tune した SAM 3 に渡す | D-1 に加えて SAM 3 |
| 8 | S-1 | SAM 3 を、自分で手を見つけて 4 クラスの mask を出す形に fine-tune する | SAM 3 |

- baseline（今の手の塔。学習しない）は、保存された予測から値を再現する
- 候補の中の構成の選び方: C-3 と C-4 は、公開の重みのうち、GPU 1 枚で学習できる最大の backbone を使う。使った構成と重みを表に書く
- C-2 と C-5 は、DINOv3 の重みの承認が下りていなければ回さない
- D-2 と S-1 は、公式の fine-tune の設定が mask の loss を切っている（`claude` の調査の記録による。repo に出所は無い）。mask を学習させる設定を作れるかを確かめ、作れなければ記録して次へ進む

## 4. 設定

### 4.1 共通

| 設定 | 値 |
|---|---|
| 学習のフレーム | Fold A の train の動画のフレームと、extra のうち train の動画のフレーム |
| mask の正解 | HTS の hand_seg の mask（4 クラス: 自分の左手、自分の右手、他者の左手、他者の右手） |
| 手の bounding box の正解 | 人が描いた側（1.1 節）。extra の分は `00_master_annotations` のもの |
| 評価 | Fold A の val の 1,515 フレーム。mask の AP・AP50・AP75 とクラス別。pycocotools |
| seed | 42 |
| epoch の選び方 | val で最も良い epoch。最後の epoch の値も記録する |
| 左右反転 | 使うときは、左右の label を入れ替える |

### 4.2 手の塔の候補（C-1〜C-5）と手の検出

- C-1〜C-5 の学習の設定（入力の大きさ、augmentation、学習率の決め方、収束の規則、上限）は、今の手の塔と同じにする。モデルの種類のために同じにできない項目は、そのモデルの公式の設定に従い、違いを表に書く
- 手の検出（RF-DETR の L、D-FINE の X）は、COCO の公開の重みから始める。入力の大きさ、学習率、batch、augmentation は、入っている版の公式の fine-tune の設定に従う。値を読んで表に書く
- 手の検出は、モデルごとに 2 本: 4 クラスをそのまま検出するものと、「手」の 1 クラスだけを検出するもの
- 手の検出の学習の長さ: epoch ごとに val の bounding box の AP を測り、続く 5 epoch での伸びが 0.005 より小さくなった最初の epoch で止める。上限は公式の fine-tune の設定の epoch の数。0.005 と 5 は起票者が置いた値で、repo に出所は無い
- 手の検出の bounding box の AP を、人が描いた側の val の正解で出す（4 クラスと、手だけにまとめたもの。AP・AP50・AP75）

### 4.3 クラスを決める部分（「手」の 1 クラスの検出に付ける）

検出のモデルは動かさない。小さな分類器を学習し、bounding box ごとに「左か右か」と「自分か他者か」を出す。

| 案 | 入力 |
|---|---|
| P1 | bounding box ごとの embedding と、bounding box の位置と大きさ |
| P2 | P1 の入力を、同じフレームの bounding box すべてについてまとめて受け取る |

- 学習に使う bounding box: 検出のモデルが学習のフレームで出した予測のうち、正解と IoU 0.5 以上で対応したもの。label は対応した正解のクラス
- 4 クラスの採点: bounding box ごとに最も確率の高いクラスを付け、score は検出の score とその確率の積
- 分類器の構造は実行者が小さいものを 1 つずつ決め、parameter の数を書く

### 4.4 SAM 3 に渡す mask（D-1、D-2）

- 渡す bounding box: 手の検出の val の予測のうち、score が 0.05 以上のもの。label と score は、4 クラスの検出ではその出力、1 クラスの検出では 4.3 節の出力
- 渡し方は、前の契約で確かめたもの（bounding box を 1 個ずつ）
- D-2 の fine-tune は、人が描いた bounding box を prompt にし、HTS の mask を正解にして学習する
- 比べる相手として、手の塔の予測の bounding box を渡した値（前の契約の 0.6337）を表に並べる

## 5. 時間と割り当て

- 段 A で、候補ごとの環境を用意し、短い試走で 1 反復の時間と GPU メモリを測る。試走の出力は成果に使わない
- 候補ごとの学習の時間を見積もり、2 台の 4 枚の GPU への割り当てを決める。1 つの候補の学習は 1 台の中で完結させる
- 最初の学習を始めた時刻から 24 時間に収まらない候補は、3 章の順の後ろから残す。残した候補は「回していない」と書く。推定の値を書かない
- 見積もりが外れて途中で 24 時間を超えそうなときは、走っている学習は止めずに終わらせ、新しい学習を始めない

## 6. 読み方（測る前に書く）

- すべて seed 1 つの値である。前の契約で、学習する動画を半分にした手の塔が、全部で学習した手の塔より高く出た（0.6870 対 0.6778）。候補どうしの 0.02 より小さい差は、順位として読まない
- 正解の mask は、人が描いた bounding box を SAM に渡して作り、医師が確かめたものである（利用者の説明）。SAM 系のモデルを使う候補は、正解に似やすい可能性がある。値の横にこの注を付ける
- baseline の 0.6778 は extra を足していない値である。作り方の違いは C-1 と比べて読む
- 起票者の予測: C-1 は baseline 以上。D-1 の mask の AP は、手の検出の 4 クラスの bounding box の AP より高くならない。当たり外れを報告に書く

## 7. 手順

### Task A: 開始状態と用意（GPU は試走だけ）

- andrew: 分岐、起点、材料の実在、未追跡のファイル、compute プロセス、保存先の空き、試験の失敗の名前、既存の仮想環境の hash（中身の hash）
- 保存された予測から、今の手の塔の値を再現する（G1）
- bengio: ssh が届くか、compute プロセス、GPU の空き、保存先の空き、repo の分岐と未追跡のファイル（見るだけ）、既存の仮想環境の hash、配布元の認証の有無（在るか無いかだけ）
- 2 台に、要る環境と重みとコードの写しを用意する。候補ごとの設定の表（3 章と 4 章の項目の実際の値）を確定して記録する

### Task B: 見積もりと割り当て

5 章を行う。G2 を判定する。見積もりと割り当てと残す候補を記録してから、学習を始める。

### Task C〜E: 学習と評価

3 章の順と 5 章の割り当てに従う。候補ごとに G3 を判定する。各候補の val の予測（COCO 形式）と、選んだ epoch、学習の時間、GPU メモリ、学習に使ったフレームの集合を記録する。

### Task F: 集計、報告、PR

状態を変えない対照は commit の前に取る。bengio の保存先に残したもの、bengio に作った仮想環境の一覧を記録する。REPORT、RESULT、result.yaml、audit を書き、PR を作る。

### 7.1 想定外のとき

- bengio が使えない: andrew の 2 枚だけで、優先の順に進める
- 候補の環境が作れない、学習が落ちる、GPU 1 枚に載らない: 原因を記録して次へ進む（構成を小さくして載るなら、小さくして回し、表に書く）
- 今の手の塔の値が再現しない: 止まって伝える（G1）
- bengio の repo を変えないと進められない: 止まって伝える

## 8. 完了判定

| # | 判定 | 期待 | 空振りでないことの確認 |
|---|---|---|---|
| a | 開始状態 | Task A の項目が、2 台について記録されている | compute プロセスの数え方に、存在しない実行ファイルで 0 件、実在するもので 1 件以上を示す |
| b | 再現 | 今の手の塔の mask の AP が、記録の値と一致する | 予測の mask を 1 個空にすると値が変わる |
| c | 設定の表 | 候補ごとの環境、重み、license、学習の設定が、学習の前の時刻で記録されている | — |
| d | 見積もりと割り当て | 5 章の記録が在り、実際の時間と並んでいる | — |
| e | mask の AP | 回した候補すべてが、同じ採点で 1 つの表に並ぶ | 正解の mask を予測として入れると AP が 1.0、左右の label を入れ替えると下がる |
| f | 手の検出 | bounding box の AP が、人が描いた側の正解で在る | 正解を入れると 1.0。HTS の bbox の欄を正解にすると値が変わる（使っていないことの確認） |
| g | クラスを決める部分 | P1 と P2 の 4 クラスの AP が、4 クラスをそのまま検出した条件と並ぶ | クラスをでたらめに付けた対照で AP が下がる |
| h | 学習のフレーム | 候補ごとの動画の集合が、val と test の動画と共通 0 | 集合に 04 を足すと共通が 1 になる |
| i | 回さなかった候補 | 理由と一緒に一覧が在る | — |
| j | bengio | 行った操作と残したものの一覧が在る。bengio の repo の分岐と未追跡のファイルが、開始時と同じ | 保存先の写しにファイルを 1 つ足すと、一覧の数が 1 増える |
| k | 変えていない | 2 台の既存の仮想環境、`data/` の既存のファイル、保存先の既存の中身、凍結した塔、既存の checkpoint、検査の道具が開始時と同じ。秘匿の値が出力に無い。試験の失敗が増えていない | 秘匿の検査に偽の文字列を 1 件入れると検出する。forbidden-check は task を渡さないと違反を出す |
| l | PR | Draft でなく存在し、base が phase0、分岐が `feat/` で始まる | PR の応答の base と head と Draft の欄 |

禁止領域に触れていないことは `make forbidden-check`（task を渡す）で確かめる。

## 9. 報告の構成

`RESULT.md` は、起票者が判断に使う事実だけを書く。目安は 150 行以内。

| 章 | 内容 |
|---|---|
| 1 判定 | status と G1〜G3 の結果 |
| 2 完了判定 | a〜l の表。各行に実測の値 |
| 3 実測 | 候補ごとの mask の AP とクラス別の表（baseline、C-1 と並べる）。手の検出の bounding box の AP。クラスを決める部分の値。候補ごとの設定、時間、GPU メモリ。回さなかった候補 |
| 4 起票者の誤り | 型と内容。1 件 3 行以内 |
| 5 逸脱 | 何をなぜ |
| 6 想定外・UNKNOWN | 測れなかったものと理由 |
| 7 送出 | PR の番号と終了コードだけ |

命令と出力、検証の出力、秘匿の検査の出力、変更の範囲の一覧は `audit.md` に書き、`RESULT.md` から行の番号で指す。全部の表は `experiments/analysis/hand_mask_methods/REPORT.md` に置く。
