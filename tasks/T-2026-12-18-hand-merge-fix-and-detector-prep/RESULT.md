# RESULT — T-2026-12-18-hand-merge-fix-and-detector-prep

術具と手を合わせた注釈のずれを直し、手を検出するモデルの実験の前の調査 4 つを済ませた（impl、andrew、学習なし。試走だけ GPU 1 枚）。
命令と出力・対照は `audit.md`（以下「audit L行」）、全部の表は `experiments/analysis/hand_detector_prep/REPORT.md`（`tools/hdp_report.py` が記録から作る）、記録の JSON は同じ場所の `records/`。
`$P` = `/home/ubuntu/slocal2/stage2pilot_store/hand_detector_prep`、`$S` = その親。

## 1. 判定

- status: pass（A〜F をすべて行った）
- G1 通過: 材料が在り、sha256 が 1.1 節と一致し、本契約以外の compute は 0 件（audit L37）
- G2 通過: 直した併合の手が手だけの注釈と全行で一致し、術具の注釈は変わらず、置いてある版では train で一致しない（audit L72）
- G3: RF-DETR・D-FINE・Relation-DETR・DINO の 4 つとも通過（audit L116）。Relation-DETR は最大の Focal-L（1200×2000）が GPU 1 枚に載らず、次の Focal-L（800×1333、batch 1）で回した
- 参照: 注入された節のうち prohibitions・issuer_cautions・env_p0・folds・split は規約 2d946b07 の原文に従った。**naming は参照しなかった**（run を作らない）。`inputs.data.split_files` も参照しなかった（使う分割は Fold A）。
  validate は WARN なし、restamp は「変更なし」、preflight は 7 PASS・0 WARN・0 FAIL・7 SKIP（P2・P3・P4・P5・P12・P13・P14）

## 2. 完了判定（実測）

| # | 判定 | 実測 | 空振りでないこと |
|---|---|---|---|
| a | 開始状態 | 分岐・起点 e379dbf5・材料・未追跡・compute 0 件・空き 1.18 TB・試験の失敗 6 件の名前・仮想環境の hash（audit L20〜L35） | 存在しない実行ファイルで 0 件、`/usr/bin/zsh` で 6 件 |
| b | 動画 16〜22 | 手・把持・術具の注釈は 0 件。2 つの方法の結果と場所の表は REPORT 2 章 | 動画 01 の手は両方法で見つかる。17〜21 の工程は両方法で 2・4・12・12・10 本。**99 は `data/` で 0 だが、保存先で 1、repo で 2 の当たり**（3.1） |
| c | extra のフレーム | 3.2 の表 | 分割との共通 0。分割を入れると 15,397・14,977・14,967 の全数 |
| d | 手の正解の検査 | 3.4 の表 | 幅 0 を 1 個足した写しで train 1 → 2、val 0 → 1 |
| e | 成果の一覧 | 読む道具と設定 29 件、受ける run は手の特徴の 18 と 2026-05 の 3（REPORT 5 章） | 既知の `build_oracle_handfeature.py` が見つかる。存在しない名前は 0 件 |
| f | script と試験 | ファイル名で対応づけ、止まる条件 2 つと上書きの拒否を足した。6 passed | 直す前の版では 5 failed・1 skipped（audit L59〜L67） |
| g | 書き出す前の確認 | 手の全行一致 train 27,726・val 4,918・test 13,676 | 置いてある版では train 22,922 行・test 8,565 行が合わない |
| h | 書き出し | 3.3 の 3 ファイル。読み直して g と同じ確認を通過。既存の 6 ファイルの sha256 は前後で同じ | 1 バイト変えた写しの sha256 は e8d88510 → 63bb25b6 |
| i | モデルの表 | REPORT 7.1。1・2 クラスは組み立てて head の形を見ただけ | — |
| j | 試走 | 3.5 の表。4 モデルとも 200 反復、loss は全反復で有限 | 反復 0 回の GPU メモリは 0.31〜1.72 GiB で、試走（4.76〜35.00 GiB）より小さい |
| k | 評価と左右反転 | 正解を入れると AP 1.0。入れ替えあり [1,0,3,2] → [0,1,2,3] | 左右を入れ替えた予測で 4 モデルとも AP が下がる。入れ替えを切ると label は変わらない |
| l | 記録の訂正 | `docs/experiment_log.md`・`README.md`・`docs/hts_phase_tool_annotation_stats.md`、`experiments/` の一覧は REPORT 5.3 | 起点の版に `_handfix` は 0 件（audit L120） |
| m | test | モデルに通した動画は 01〜03・06・08〜15 で、test との共通 0。test の注釈から出したのは画像・行・照合の数だけ | 04 を足すと共通 1。道具は 04 のフレームを渡すと止まる |
| n | 変えていない | 既存の仮想環境 3 つ、`data/` の既存 236,177 ファイル、`$S` の既存 42,345 ファイル、`experiments/`・`third_party`・`tools` は開始時と同じ。試験 6 failed・1,064 passed（失敗の名前は同じ）（audit L130〜） | 偽の秘匿の文字列を検出。task なしの forbidden-check は違反を出す（audit の 6.3） |
| o | PR | 7 章 | 応答の baseRefName・headRefName・isDraft |

## 3. 実測（次の契約で使う値）

3.1 **動画 16〜22**: 手・把持・術具の注釈は、`data/`（symlink の先を含む 236,176 ファイル）、`$S`、repo のどこにも無い。在るのは次だけ。

- 画像（`data/raw/ego/other(17~21)/`）と工程の CSV は 17〜21 に在り、フレームの数は同じ: 56・946・5,179・1,560・2,720。22 は工程の CSV だけ（3,088 行）。視線の CSV は 16〜21
- 開けなかったファイルは `data/` 25、`$S` 4,502、repo 3,904（重みなど。内訳は記録に在る）。この中に注釈が在る可能性は否定できない
- `docs/hts_phase_tool_annotation_stats.md` 0.2 節の「17〜21 は含まない」は今の状態と合う
- 動画 99 の当たりは、SAM 3 の例の画像 `assets/videos/0001/99.jpg` と、repo の script・試験の中の文字列 2 件。どれも注釈ではない

3.2 **extra のフレーム**（フレーム・個数。画像は全フレームで在る。動画ごと・clip ごと・クラス別は REPORT 3 章）

| 種類 | 全体 | train の動画 | val の動画 | test の動画 | 分割のフレームとの番号の差の中央値（train） |
|---|---|---|---|---|---|
| 手の mask | 4,035・10,853 | 2,986・7,897 | 292・824 | 757・2,132 | 20 |
| 把持の mask | 3,420・9,945 | 2,492・7,260 | 285・983 | 643・1,702 | 17 |
| 術具の mask | 3,532・8,337 | 2,634・6,366 | 272・448 | 626・1,523 | 19 |

**extra の手の bounding box（人が描いたもの）も在る。** `data/raw/OpenSurgery_Dataset/` の `00_master_annotations/annotations_raw/*/annotations.json` に 4,035 フレーム・10,853 個（train の動画 2,986・7,897）。
同じファイルは手だけの注釈（train・val）の 11,142 フレームと全行で一致し、extra の mask の外接との IoU の中央値は 0.9224 なので、外接から作ったものではない。

3.3 **直したファイル**（`data/annotations/egosurgery_tool_hand/`）

| ファイル | 画像・行 | 手の行 | 今の版と手が違うフレーム | sha256（全桁は REPORT 6 章） |
|---|---|---|---|---|
| `instances_train_handfix.json` | 9,657・59,998 | 27,726 | 8,062（1.1 節と同じ） | 76497c46e279b4f6 |
| `instances_val_handfix.json` | 1,515・9,625 | 4,918 | 0（`instances_val.json` とバイトまで同じ） | e8d885109a7c9c28 |
| `instances_test_handfix.json` | 4,265・26,349 | 13,676 | 2,881（1.1 節の計算と同じ） | ef0b46ee158b97ad |

使わないもの: `instances_train.json`・`instances_test.json`、退避先の hand4 の train・test、`oracle_handfeature` の train。

3.4 **手の正解（手だけの注釈）の検査**

| 項目 | train | val |
|---|---|---|
| 画像・行 | 9,627・27,726 | 1,515・4,918 |
| 自分の左・右、他者の左・右 | 8,704・8,447・6,542・4,033 | 1,505・1,467・1,079・867 |
| 幅か高さが 0 以下（面積 0.01% 未満も同じ 1 個） | 1（`01_1_0843` 自分の右手） | 0 |
| 画像の外・完全な重なり | 0・0 | 0・0 |
| 手の無いフレーム（術具の側だけに在る画像） | 30 | 0 |
| 手の mask が持っている術具を覆う数 | 338/14,708 | 38/2,628（前の契約と同じ） |

画像はすべて在り、1920×1080。test の `test.json` は 4,255 枚・13,676 行。

3.5 **試走**（4 クラス、200 反復、RTX A6000 1 枚。**動作の確認であり、AP は性能として読まない**）

| | RF-DETR L | D-FINE X | Relation-DETR Focal-L | DINO Swin-L 5scale | 追加: Relation-DETR Swin-L |
|---|---|---|---|---|---|
| 仮想環境 | 新 `.venv-rfdetr`（7.7 GB） | 新 `.venv-dfine`（7.3 GB） | 既存 `.venv-relation-detr` | 既存 `.venv` | 既存 `.venv-relation-detr` |
| parameter 数 | 33.6M | 61.5M | 229.9M | 218.2M | 218.8M |
| 入力（既定） | 704×704 | 640×640 | 800×1333（縦横比を保つ） | 800×1333（同） | 800×1333（同） |
| batch・数値精度 | 4・bf16 | 8・fp16 | 1・fp32 | 2・fp32 | 2・fp32 |
| GPU メモリの最大: 割り当て・確保（GiB） | 4.76・5.78 | 17.51・19.60 | 27.07・33.89 | 35.00・46.43 | 25.01・28.09 |
| 1 反復・1 枚あたり（秒） | 0.130・0.033 | 0.453・0.057 | 0.776・0.776 | 1.802・0.901 | 0.932・0.466 |
| 推論 1 フレーム（秒）・GPU メモリ（GiB） | 0.015・0.21 | 0.029・0.38 | 0.350・2.53 | 0.297・1.96 | 0.197・1.50 |
| 学習の checkpoint の最大のファイル | 0.54 GB | 1.00 GB | 0.92 GB ＋ optimizer 1.84 GB | 2.62 GB | 0.88 GB ＋ optimizer 1.74 GB |
| AP（左右を入れ替えた対照） | 0.577（0.129） | 0.488（0.164） | 0.450（0.238） | 0.591（0.153） | 0.488（0.149） |

- **4 つとも、標準の左右反転は左右の label を入れ替えない。** 設定だけでは足りず、変換を 1 つ足すコードが要る（動くものが `tools/hdp_flip.py` に在る）。反転を切るのは設定でできる
- embedding は、4 つとも最後の分類 head の入力（query ごとに 256 次元）を hook で取り出せる。query は RF-DETR・D-FINE が 300、ほかは 900
- `.venv-dfine` と `.venv-rfdetr` は、andrew では `LD_LIBRARY_PATH` を外して起動する
- コードの license は 4 つとも Apache-2.0。重みだけの license は、RF-DETR（N〜L が Apache-2.0、XL・2XL などは PML 1.0）以外は書かれていない

3.6 **ずれた手を読んだ成果**（やり直していない。値への影響は UNKNOWN）: 手の特徴の 18 run（`experiments/transfer/haux_hand_*`。「手は術具に冗長」の根拠）、2026-05 の 19 クラスの 3 run、注釈の集計、工程塔の帰属の train 側。
2026-05 の run が読んだのは今とは別の版で、残っていない。git の当時の分割から復元すると、画像の数が run の log（train 9,627・val 3,745）と合い、術具の側の train 7,427 枚のうち 5,832 枚に別のフレームの手が付いていた。崩れの原因がこれかどうかは測っていない。

## 4. 起票者の誤り

- self_contradiction: 6.5 節は 5 章で見つけた道具すべてに comment を足すよう求めるが、2 章は既存の `experiments/` を変えることを禁じる。見つかった道具のうち `experiments/` の中のものには足せない
- asserted_without_measuring: 3.4 節は「動画 99 は 0 件」を対照にするが、`$S` と repo まで探すと名前と文字列の当たりで 0 にならない
- asserted_without_measuring: 0.2 節の 6 は重みごとの license が分かる前提だが、Relation-DETR と DINO の重みには license の記載が無い

## 5. 逸脱

- spec_defect: `experiments/` の中の読み手には comment を足さず、REPORT 5.1 の一覧に載せた。重みの license の記載が無いものは、配布元の repo の license（Apache-2.0）で読んだ
- judgement: D-FINE は、README が「商用可と見なすべきでない」と注記する Objects365 の重みを避け、COCO の X を使った。Relation-DETR は Objects365 で事前学習した Focal-L を使った（repo に同じ注記は無い）。次の契約で扱いを決めてほしい
- judgement: Relation-DETR は、公開の重みの 1 つを見落として Swin-L を先に試走した。規則どおり Focal-L（800×1333）を測り直し、Swin-L は追加の材料として残した（audit L108）
- judgement: 試走の左右反転は、label を入れ替える変換に差し替えた。200 反復は、200 × batch 枚の部分集合の 1 epoch で回した。学習の直後に自動で回る評価は 8 枚だけにした
- judgement: コード・重みの取得と仮想環境の作成を、段 A〜B と並行して先に始めた。2026-05 の run が読んだ版の復元は SPEC に無い追加の測定である
- environment: `.venv-dfine` に matplotlib を足し、faster-coco-eval を 1.6.6 にした。新しい 2 つの環境では `LD_LIBRARY_PATH` を外した。家の cache に matplotlib の 38 KB のファイルが 1 つ出来た（audit の 6.2）

## 6. 想定外・UNKNOWN

- 利用者の記憶にある動画 17〜21 の手と把持の注釈は、andrew では見つからない。別の台か外部に在るかどうかは UNKNOWN
- ずれた手が過去の成果の値に与えた影響は UNKNOWN（やり直さない決定による）
- モデルの表の UNKNOWN: 試走していない構成の parameter の数の一部、D-FINE の backbone の事前学習のデータ、RF-DETR の COCO の前の段
- 複数の GPU での学習は、手段を文書で確かめただけで動かしていない。試走の時間とメモリは 1 回の測定である
- 同じ配布物の `egosurgery_tool_bbox/annotations/bbox/by_video/hands/` の手は、手だけの注釈と 4,289/11,142 フレームしか一致しない。理由は調べていない

## 7. 送出

- PR: #348（https://github.com/takuya3h/m2/pull/348、base phase0、Draft でない）
- make task-report: 終了コード 0
