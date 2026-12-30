# VLM の 6 問の答えを offline の工程塔へ入れる方法を、条件を揃えて比べる

**task_id:** T-2026-12-30-qwen4-answers-into-ptower  **kind:** analysis  **ホスト:** andrew（repo は ~/slocal2/m2。context/env-facts.md の「repo の位置」）  **PR の base:** phase0  **分岐:** feat/ で始まる名前

## 0. 位置づけ

- **問い**: VLM（Qwen4-35B-A3B）が術野の画像に答えた 6 問の答えを、offline の工程塔へ入れる方法（type）と学習範囲（scope）を変えたとき、答えの中身が test の macro Jaccard を上げる組み合わせが在るか。上げたと言う条件は 5 章
- **探索である。** 提案カードを通さない（利用者の決定）。結果は、次に確かめる config の候補を出すためのもので、関門の判定と設計の判断には使わない。Fold A の test は、これまでに何度も正解を使って採点されている（9 章の一覧）
- この実験は、別の機械 feifei で計画され、一部（tower 単独と、交差適合なしの学習と選択）が feifei で回された。**feifei の結果は使わない。andrew で最初からすべて回す**（利用者の決定）。比べる値はすべて andrew の同じ GPU の型で出す
- 道具は、feifei で書かれた script 2 本を利用者が andrew へ写したものを使う（1.3 節）。git に入っていないので、本契約の分岐で初めて commit する
- VLM は動かさない。画像も読まない。使うのは、保存済みの backbone の feature と、VLM の答えの CSV だけである
- GPU は andrew の 1 枚を使う
- **test の採点の前に必ず止まり、利用者に尋ねる**（G4。4.4 節）。進むかどうかは、その時に利用者が答える
- 条件に届いたかどうかは、報告の verdict とは別である。測定が正しく終われば、候補が 0 個でも verdict は pass でよい
- `meta.created_from` と `contract.conventions_rev` は、起票者が前の契約の起票のときに測った値のままである。実行者が起点で測り、違えば差し替えて `meta.amendments` に記録する

### 0.1 利用者の決定（すべて 2026-12-30）

1. tower は offline の TeCNO、8 工程。答えの前処理は「前後 4 フレームの平均と、答えの有無の印」に固定する。変えるのは type と scope だけ
2. 2 章から 5 章の設定は、利用者が了承した feifei の計画の値である。起票者が足したのは次の 5 つである。andrew で回すための読み替え（1.3 節、7 章）。tower 単独の進む条件（2.2 節）。採点を 16 個すべての選択の後の 1 度にまとめたこと（4.4 節）。epoch の同点を小数第 4 位までの丸めで決めること（2026-12-09 の契約と同じ）。5 章の「hint が上がった」と「shift も上がった」の名前
3. 探索として扱い、test の正解を使った計算の一覧を報告の最初に置く
4. 候補の条件に「test の動画 3 本のそれぞれで、差の平均が 0 以上」を足す（5 章の (b)）
5. andrew で最初からすべて回す。script は feifei のものを写して使う
6. VLM に見せた test の crop の中心を決めたものは、feifei では決められなかった（1.1 節）。そのため、学習と選択までを進め、test の採点の前に止まって利用者に尋ねる
7. GPU の排他確保の常駐は止める（6 章）

### 0.2 本書の語

| 語 | 意味 |
|---|---|
| tower | 工程塔（工程を出すモデル）。保存済みの backbone の feature の上の時間ヘッド。「tower 単独」は interface を足す前の tower |
| half tower | train の動画の半分（5 本）だけで学習した tower。H1 と H2 の 2 つ。交差適合（train の動画の出力を、その動画を学習していない tower から作る手続き）に使う |
| 答え | VLM が 1 フレームについて 6 問に選んだ選択肢の番号 |
| signal | 答えを 28 次元の数にしたもの（2.3 節） |
| interface | signal を tower に入れるために足す、学習する部分 |
| type | interface の形。5 種類（3.1 節） |
| scope | 学習で重みを動かす範囲。W1 は interface だけ、W2 は interface と時間ヘッドの 2 段目、W3 は interface と時間ヘッドの全体 |
| CF、noCF | train の動画で interface を学習するときに、half tower の出力を使うのが CF、train 全体で学習した tower の出力を使うのが noCF |
| config | type と scope と CF の有無の組。16 個（3.3 節） |
| 実験条件 | 同じ config に入れる signal の種類。script の引数では arm。empty、pred、shift25、shift50、shift75、hint の 6 つ（4.1 節） |
| run | 1 つの config、実験条件、学習率、seed での 1 回の学習 |
| 学習前 | interface を足しただけで、1 歩も学習していない状態。epoch 0 |
| 保存先 | andrew の `/home/ubuntu/slocal2/stage2pilot_store`。本契約の置き場は、その下の `qwen4_answers_into_ptower`（以下 S1） |

## 1. 前提

### 1.1 確かめた事実

出所の無い行は無い。repo の記録は、起点 phase0 の d23652f で起票者が読んだ。

| 事実 | 出所 |
|---|---|
| Fold A の、術具の注釈のあるフレームは train 9,657、val 1,515、test 4,265 | experiments/analysis/dia_t2p_offline_test/a_materials.json |
| offline の tower 単独（8 工程、学習率 5e-4 の 3 倍、bengio）の val の macro Jaccard は、seed 42、123、456 の順に 0.8596、0.8317、0.8528。平均 0.8480、seed 間の標準偏差 0.0145。test の平均は 0.4474 | experiments/analysis/dia_t2p_offline_test/REPORT.md の最初の表 |
| その tower の学習設定（2.2 節の値） | experiments/analysis/dia_t2p_offline_test/tools/to_train.py の冒頭の説明と本体 |
| 同じ実験で、選ばれた epoch が学習前だった run は 144 本中 92 本 | 同 REPORT の、起票者の予測を当てはめた表の 5 行目 |
| 同じ実験で、FiLM の「signal がすべて 0」の W1 は tower 単独から動いた（val の平均 0.8547） | 同 REPORT の D2、W1、empty の行 |
| backbone の feature の file は 127,016,156 バイト、sha256 は c402e214d28d32c68b396fe84bbefefffdf7577d9550c421364543af78f172da。train、val、test の全フレームを含む | a_materials.json の「ptower features」 |
| half の backbone の feature は、H1 の sha256 が 682538b499ebafe209d583930aa80178adeacee4f0d3a1fdf5773d3b16b9dafc、H2 が eb28aeaa6786a720a842ae9d6c6e6a11b0bfe167f995698a6578392c65361e52。各 91,923,736 バイト。2026-12-09 に andrew の保存先の `T-2026-10-18-stage2-pilot-folda/cf_ptower/` から写された | a_materials.json の「half backbone features」と、tasks/T-2026-12-09-dia-t2p-offline-test-bengio/audit.md の 40 行目 |
| half の file について記録で確かめられているのは、train の 9,657 行と val の 1,515 行だけである。大きさは backbone の feature の file より小さい | a_materials.json |
| train の半分の組は、H1 が動画 01、06、11、12、15、H2 が 02、03、08、13、14 | experiments/analysis/dia_t2p_offline_test/i_crossfit_check.json と scripts/stage2pilot/crossfit_split.py |
| repo の interface の定義には、FiLM、時間ヘッドの入口に足す形（bias なし）、logit を補正する形が在る。signal 専用の時間方向の畳み込みを足す形と、logistic regression は無い | scripts/stage2pilot/dp_model.py |
| val の動画 09 と 10 には irrigation のフレームが無い | docs/phase_tool_annotation_stats.md の「動画 × 工程」 |
| feifei の backbone の feature の sha256 の先頭 12 桁は c402e214d28d で、上の記録と同じ | 利用者が渡した feifei の表示（2026-12-30）。andrew では未確認 |
| VLM に見せた test の crop の中心を決めたものは、feifei では決められなかった。crop の表（test_crops.csv、sha256 は 30c0aaa143b49852d058dd00ae12ac55c234b68b921215dc060827256fb0fdbf）は 2026-12-29 に別の作業が feifei に置いたもので、作り方の記録が feifei に無い。feifei に在る検出の予測と注釈から作り直した中心との一致（2 画素以内）は 0.3% 以下だった。test だけが注釈に近いということは無かった。この比べ方では、test の動画を学習した検出のモデルかどうかは区別できない | 利用者が渡した feifei の報告（2026-12-30）。andrew では確かめられない（crop の表は受け渡しに含めない） |

### 1.2 確かめていない前提（契約の中で確かめる）

- 受け渡しの file（1.3 節）が andrew に在り、hash が本書と合うか
- backbone の feature と、half の backbone の feature が、andrew の保存先に今も在るか
- half の file に、どの動画のフレームが入っているか。**test のフレームは入っていない見込みである**（1.1 節の大きさ）。要るのは train と val のフレームだけなので、test の行が無くても止まらない
- script が andrew の `.venv` で動くか。feifei では torch 2.14 と Python 3.12 で動かされた。andrew の `.venv` の版は実行者が測る
- test の動画ごとに、正解に現れる工程の数（feifei の計画では 04 が 6、05 が 7、07 が 7）
- GPU 1 枚に run を並べたときの時間と記憶の大きさ（feifei の計画には「1 本 5 秒から 10 秒、16 本を並べて GPU 14 GB」と在る。andrew では未測定）

### 1.3 材料

**受け渡しの file**（利用者が、起動の前に feifei から S1 の `handoff/` へ写す。repo には入っていない）

| file | 中身 | sha256 |
|---|---|---|
| phase_six_iface.py | 本契約の実験の本体（tower、interface、学習、選択、採点、報告の subcommand を持つ） | 126ed79801b8aee79537d994a413a6423f4a38942ac87eb8f006d3e00ee7c3e9 |
| phase_six_answers.py | 本体が読み込む道具（TeCNO の定義、採点、manifest の読み方） | 2ad3111b0fe01f51dde805ab20d3b7826b5ec2caae061d5c3c51d1a69414e1cc |
| qwen4_6q_full.csv | train と val の答え。11,161 行。列は frame_id、touch、spread、motion、threads、open、other | c4007ddaeaf1f707e5b12422dbb7f67b661d9a12c8e7fdc0e8b4ace18eee9602 |
| qwen4_6q_test.csv | test の答え。4,265 行。列は同じ | 4afc8b1aa25a577d8080d72aabf3a8152091fe2063d9306e90225648e5cc2cc9 |
| phase_manifest/train.json | train の動画、clip、フレームの並びと、工程の正解 | f8bee9f9b4651add6f692e4deb70c29bdfb6493cd85eca634446054acfe2b19d |
| phase_manifest/val.json | val の同じもの | 9f935375a093024a5124b873e243954d048d091c518534b7ee50079767309bd2 |
| phase_manifest/test.json | test の同じもの | f2077541feb0b3c98cdef34e7c1707b667c50316cf6f768f2a36f7da3dc6db4d |
| all_gap.npz（任意） | backbone の feature。andrew の保存先に見つからないときにだけ使う | 1.1 節 |
| plan.md（任意） | feifei の計画。参考。**本書と食い違う所は本書を正とする** | なし |

- 上の 7 つの sha256 は、利用者が渡した feifei の表示（2026-12-30）を起票者が書き写した値である。合わないときは止まり、どの file の何文字目が違うかを利用者に伝える（書き写しの誤りかどうかを利用者が feifei の表示と見比べる）

**andrew に在るはずの材料**

| 名前 | 探す場所 | 確かめ方 |
|---|---|---|
| backbone の feature | 保存先の `T-2026-10-18-stage2-pilot-folda/efros_ptower/data/processed/stage1_features/p15ctl_coco_lr0.0001_foldA_seed42/all_gap.npz`（bengio では同じ相対の位置に在った。andrew では未確認）。無ければ repo の `data/processed/stage1_features/` の下と、受け渡しの file | sha256 が 1.1 節と同じ |
| half の backbone の feature | 保存先の `T-2026-10-18-stage2-pilot-folda/cf_ptower/H1/all_gap.npz` と `H2/all_gap.npz`。同じ場所の `all_gap.json` | sha256 が 1.1 節と同じ。フレームの名前の並びを backbone の feature の file と突き合わせ、train と val のフレームがすべて在る |
| interface の定義 | repo の scripts/stage2pilot/dp_model.py | 起点の版の hash を記録する |

- 受け渡しの file と材料は、読むだけにする。写しを作るときは S1 の下に作る
- phase の manifest が repo の `data/processed/phase_manifest/` にも在る場合は、受け渡しの file と hash を比べて記録する。違えば受け渡しの file を使い、違いの中身（行の数、動画、工程の数）を報告に書く

## 2. 固定する設定（全 config で同じ）

### 2.1 data

- Fold A。train は動画 01、02、03、06、08、11、12、13、14、15、val は 09、10、test は 04、05、07
- 学習と採点に使うのは、術具の注釈のあるフレームだけ（1.1 節の数）
- 工程は 8 つ（design、anesthesia、incision、dissection、hemostasis、irrigation、closure、dressing）。disinfection のフレーム（train の動画 06 に 11 フレーム）は、入力の列には残し、loss と採点から外す
- 1 本の動画を、時間順の 1 本の列として tower に入れる。clip が 2 つある動画は、clip をつないで 1 本にする

### 2.2 tower

| 項目 | 値 |
|---|---|
| backbone | 学習しない。保存済みの feature（2,048 次元）を読む |
| 時間ヘッド | TeCNO、offline（前後のフレームを同じだけ見る）、2 段、各段 8 層、64 channel、kernel 3、dilation は層ごとに 2 倍、dropout 0.5。2 段目の入力は、1 段目の logit の softmax。出力は 8 工程の logit |
| 学習 | AdamW、学習率 5e-4 の 3 倍、weight decay 0.01。最初の 2 epoch で 0.5 倍から 1 倍へ上げ、その後は cosine で下げる。50 epoch 固定。1 本の動画が 1 batch で、順番は epoch ごとに並べ替える |
| loss | 両方の段の出力に、train の頻度の逆数で重みを付けた cross entropy と、0.3 倍の smoothing loss |
| checkpoint | 各 epoch の後に val の macro Jaccard を測り、最良の epoch を使う。小数第 4 位までの丸めが同じなら早い epoch |
| seed | 42、123、456、789、1024、1、2、3、4、5 の 10 個 |

- 出所は 1.1 節の to_train.py。**script の実装がこの表と違う所が在れば、表に合わせて直し、直した所を記録する**
- seed ごとに tower 単独を 1 本学習する。**すべての config と実験条件は、同じ seed の tower 単独の checkpoint から始める**
- **進む条件（G2）**: seed 42、123、456 の val の平均と、記録の 0.8480 との差の絶対値が 0.0290（記録の seed 間の標準偏差の 2 倍）以下。超えたら止まる。0.0145 を超えて 0.0290 以下のときは、記録して進む。この確かめに test の値を使わない
- half tower は、half の backbone の feature の上で、上の表と同じ学習設定で、その半分の 5 本だけで学習する。checkpoint は val で選ぶ。seed は同じ 10 個。H1 と H2 で 20 本

### 2.3 signal

1. 6 問の答えを、問いごとに one-hot にして並べる。選択肢の数は touch 5、spread 3、motion 5、threads 4、open 6、other 4 で、合わせて 27 次元
2. 答えの有無の印を 1 つ足して 28 次元にする。答えの在るフレームは 1、無いフレームは 28 次元すべて 0
3. 同じ clip の中で、そのフレームと前後 4 フレームずつ（最大 9 フレーム）の平均を取る。clip の端では、在るフレームだけで平均する。clip をまたいで平均しない

- 例: 9 フレームの touch の答えが、2 番が 4 枚、3 番が 4 枚、4 番が 1 枚なら、touch の 5 次元は 0、0.44、0.44、0.11、0（小数第 2 位までの丸め）
- NN の type には、平均した値をそのまま入れる。`stack_lr` だけは、train の平均と標準偏差で標準化する
- 検出塔の score は、どの config にも入れない

## 3. 変える設定

### 3.1 type（5 種類）

| type | signal を入れる場所 | 形 | 出所 |
|---|---|---|---|
| `film` | backbone の feature（時間ヘッドの前） | signal から、28、64、2 × 2,048 の 2 層（間に ReLU）で γ と β を作り、feature x を (1 ＋ γ) × x ＋ β にする | dp_model.py の FiLM |
| `concat` | 時間ヘッドの 1 段目の入口 | 入口の 1×1 の畳み込みの出力に、signal の 1×1 の畳み込み（28 から 64、bias なし）を足す | dp_model.py の concat |
| `branch` | 2 段目の出力の logit | signal を 1×1 の畳み込み（28 から 16）と、4 層の時間方向の畳み込み（16 channel、kernel 3、dilation 1、2、4、8、offline）に通し、1×1 の畳み込み（16 から 8）の出力を logit に足す | feifei の計画。repo に無い |
| `logit_corr` | 2 段目の出力の logit | logit に、W_out × GELU（W_in × signal ＋ W_p × softmax（logit）＋ b）を足す。W_in は 28 から 32、W_p は 8 から 32、W_out は 32 から 8 | dp_model.py の LogitCorrection |
| `stack_lr` | tower の出力の後（別のモデル） | tower の出力の確率の対数 8 次元と signal 28 次元を並べ、標準化して、L2 の正則化つきの多クラスの logistic regression に入れる。工程の頻度の補正はしない | feifei の計画。repo に無い |

- NN の 4 つ（`film`、`concat`、`branch`、`logit_corr`）は、出力側の最後の層を 0 で初期化する。**学習前の出力は tower 単独と同じになる**
- `film`、`concat`、`logit_corr` の形は dp_model.py に合わせる。`branch` の bias の有無と正規化の有無は、script の実装のとおりにして、報告に書く
- `stack_lr` は torch で書く（新しい依存を入れない）。tower は動かさない

### 3.2 scope（3 種類）

- W1: interface だけを学習する。時間ヘッドは固定し、dropout も止める
- W2: interface と、時間ヘッドの 2 段目を学習する
- W3: interface と、時間ヘッドの全体を学習する
- backbone はどの scope でも固定する。`stack_lr` は W1 に当たる

### 3.3 CF と config

- CF にできるのは、tower の logit だけを読む type（`branch`、`logit_corr`、`stack_lr`）の W1 に限る。`film` と `concat`、W2 と W3 は noCF だけである
- CF の config では、train の動画での tower の logit を、その動画を学習していない half tower の logit に置き換える。**val と test では、どの config でも train 全体で学習した tower を使う**

| 番号 | type | scope | CF |
|---|---|---|---|
| 1、2、3 | `film` | W1、W2、W3 | noCF |
| 4、5、6 | `concat` | W1、W2、W3 | noCF |
| 7 | `branch` | W1 | noCF |
| 8 | `branch` | W1 | CF |
| 9、10 | `branch` | W2、W3 | noCF |
| 11 | `logit_corr` | W1 | noCF |
| 12 | `logit_corr` | W1 | CF |
| 13、14 | `logit_corr` | W2、W3 | noCF |
| 15 | `stack_lr` | W1 | noCF |
| 16 | `stack_lr` | W1 | CF |

**config、type、scope、実験条件、候補の値を、結果を見て足さない。変えない。**

## 4. 実験条件と選び方

### 4.1 実験条件（6 つ）

| 名前 | signal の中身 |
|---|---|
| `empty` | 28 次元すべて 0（train、val、test とも）。baseline |
| `pred` | VLM の答え（2.3 節） |
| `shift25`、`shift50`、`shift75` | 同じ動画の中で、答えの列を、動画の長さの 25%、50%、75% だけ時間方向にずらしたもの。末尾は先頭に回す。ずらした後で 2.3 節の 3 の平均を取る。train、val、test で同じずらし方をする |
| `hint` | 正解の工程の one-hot（8 次元）に 2.3 節の 3 と同じ平均を取り、28 次元の先頭の 8 次元に入れる。残りの 20 次元は 0。pipeline が signal を渡せているかの確かめで、5 章の判定には使わない |

### 4.2 interface の学習（NN の type）

| 項目 | 値 |
|---|---|
| 始まり | 同じ seed の tower 単独の checkpoint と、0 で初期化した interface |
| 学習 | AdamW、weight decay 0.01。学習率は 5e-4 に倍率を掛けた値で、一定。50 epoch 固定。1 本の動画が 1 batch |
| loss | tower と同じ。W1 は最後の出力だけ、W2 と W3 は両方の段 |
| epoch の候補 | 学習前と、各 epoch の後の、51 個 |

### 4.3 学習率と epoch の選び方（val だけで選ぶ）

- 倍率の候補は 3 分の 1、1、3、10、30
- config ごとに、seed 42 で 5 つの倍率を回す。実験条件は `empty`、`pred`、`shift25`、`shift50`、`shift75`
- 倍率ごとに、まず shift の 3 つの val の macro Jaccard を平均して 1 つの値にする。次に `empty`、`pred`、shift の平均の、3 つを平均する
- この平均が最良の倍率を 1 つ選ぶ。小数第 4 位までの丸めが同じなら、1 倍に近い方を選ぶ（3 分の 1 と 3 が同じなら 3 分の 1）
- 最良が端（3 分の 1 か 30）なら、外側に 1 つ（10 分の 1 か 100）を足して選び直す。足すのは 1 度だけ
- 選んだ倍率を、その config の全ての実験条件と全ての seed で使う
- epoch は、run ごとに、51 個の候補から val の macro Jaccard が最良のものを選ぶ。小数第 4 位までの丸めが同じなら早い epoch。全ての実験条件で同じ手順にする
- `stack_lr` の正則化の強さ C は 0.001、0.003、0.01、0.03、0.1 から、config（15 と 16）ごとに 1 つ選び、全ての実験条件と全ての seed で使う。選び方は、seed 42 で、train の 10 本について「1 本を除いて学習し、除いた 1 本で採点する」を繰り返した macro Jaccard を、`empty`、`pred`、shift の平均の 3 つで平均し、最良の C。同じなら 0.01 に近い方

### 4.4 test を読む順番

1. 16 個の config の学習を、すべて終える
2. 学習率（C）と epoch を val だけで決め、選択の記録を書いて commit し、push する（G3）
3. **止まって、利用者に尋ねる（G4）。** G4 は、利用者が「進む」と答えるまで満たされない。尋ねるときに示すものは、1.1 節の crop の行、G1 から G3 の結果、val の値だけの要約（tower 単独の val、config ごとの選ばれた倍率と C、config と実験条件ごとの val の平均、学習前が選ばれた run の数）である。利用者の答えは、原文のまま時刻と一緒に `audit.md` に書く。尋ねている間は、GPU を使うプロセスを残さない
4. 利用者が「進む」と答えたら、test を採点する。config、実験条件、seed ごとに 1 度
5. 利用者が「進まない」と答えたら、Task D と Task E を行わず、val までの結果で Task F の報告を作る。verdict は partial にする
- **test の正解と test の答えを読んでよいのは、4 だけである。** 選択の前に行ってよいのは、test のフレームの feature を tower に通して logit を保存することまでである
- 採点の道具は、選択の記録を入力に取り、記録が無ければ止まる形にする

### 4.5 指標

- **主: test の macro Jaccard。** test の 3 本のフレームをまとめて工程ごとに Jaccard を計算し、その split の正解に現れる工程で平均する（val は 7 工程、test は 8 工程）。定義は 2026-12-09 の契約と同じ
- 副: 正解率、動画ごとの macro Jaccard の 3 本の平均、工程ごとの Jaccard
- 動画ごとの macro Jaccard は、その動画の正解に現れる工程だけで平均する。動画ごとの工程の数は、実行者が manifest から数えて報告に書く

## 5. 判定（測る前に書く。後から変えない）

config ごとに、同じ seed どうしで差を取る（10 seed）。丸める前の値で比べる。

- d1 は `pred` から `empty` を引いた値
- d2 は `pred` から、shift の 3 つの平均を引いた値
- 区間は、10 個の差の平均と標準偏差から、自由度 9 の t 分布で作る両側 95% の区間

| 名前 | 条件 |
|---|---|
| 候補 | 次の (a) と (b) の両方を満たす config。(a) test の全体の macro Jaccard で、d1 と d2 の両方の区間の下端が 0 より大きい。(b) 動画 04、05、07 のそれぞれで、動画ごとの macro Jaccard の d1 と d2 の、seed 10 個の平均が 0 以上（6 個の平均がすべて 0 以上） |
| 再確認を通った | 候補の config を、新しい seed 11 から 20 で、tower 単独（CF の config は half tower も）から作り直して回し、(a) と (b) の両方を満たした config。学習率の倍率と C は、最初に選んだ値を使う。選び直さない |
| hint が上がった | `hint` から `empty` を引いた値の区間の下端が 0 より大きい config |
| shift も上がった | shift の 3 つの平均から `empty` を引いた値の区間の下端が 0 より大きい config |

- 下端がちょうど 0 のときは、候補にしない。(b) の平均がちょうど 0 のときは、満たしたとする
- 再確認でも、test の採点は config、実験条件、seed ごとに 1 度
- CF の config が、同じ type の noCF より低かったときは、両方の値を並べて書く。どちらが正しいかを書かない
- 採否、次に行うこと、解釈を書かない。決めるのは利用者である
- seed の区間は、動画が変わったときの値の変わり方を表さない。報告にこのとおり書く

**起票者の予測（結果に合わせようとしない）**: 候補は 0 個か 1 個。学習前が選ばれる run は、W1 の noCF で半分を超える（1.1 節の 92 本の記録からの見積もり）。`hint` は全ての NN の type で上がる。CF の config は、noCF より `pred` と `empty` の差が大きい。あとの 3 つは repo に根拠の記録が無い見積もりである。

## 6. 禁止と申し送り

- 注入された節を読む。禁止は実行者の操作に対するものであり、同期の処理による配布を含まない
- **test の正解と test の答えを、選択の記録の commit の前に読まない**（4.4 節）。学習と選択の経路が test の動画（04、05、07）の正解か答えを読んだら、止まる仕掛けを入れる
- **フレームごとの答え、signal、logit、確率、受け渡しの CSV を、repo に入れない。台帳への報告にも入れない。** 置き場は S1 だけにする。repo に入れてよいのは、道具、設定、選択の記録、run ごとの集計の値、報告である
- 受け渡しの file と答えを、andrew の外へ送らない。外部の API を使わない。外部から取得しない（外部への送信は台帳への報告と PR だけ）
- VLM を動かさない。画像を読まない
- `data/`、保存先の既存の中身、受け渡しの file、凍結した塔、既存の checkpoint、過去の契約の出力と道具、`scripts/`、`configs/`、既存の仮想環境を変えない。新しい道具と設定と run の記録は `experiments/analysis/qwen4_answers_into_ptower/` に置く。大きな出力は S1 の下に置く
- script の変更は、(1) file の経路を andrew と S1 に合わせる直し、(2) 本書と食い違う所を本書に合わせる直し、(3) andrew の torch の版で動かすための最小の直し、に限る。変えた所は、受け渡しの元との差分として記録する
- 新しい依存を入れない。新しい仮想環境を作らない
- 本契約では、andrew のほかのホストを使わない
- GPU は、本契約以外の compute プロセスが無いことを確かめてから使う。利用者の別の学習が動いていたら、止めずに利用者に伝える
- **GPU の排他確保の常駐は止める**（利用者の決定 2026-12-30）。止めるのは、手順書の GPU の待ちの道具（記録と実体を照合して、使う GPU の常駐を止める）に任せる。手で探して止めない。終わりの起動も手順書のとおりにする
- W&B には書かない
- 秘匿の値を、会話、ログ、記録、報告、commit に出さない
- 生成物（`context/auto/`、`tasks/inbox.md`）の再生成と `-check` を行わない

## 7. 手順

コマンドは書かない。実装と記録を読んで決めてよい。命令と出力は `audit.md` に残す。

- **Task A**: 起点、分岐、試験の失敗の名前、仮想環境の版、GPU、S1 の空きを記録する。受け渡しの file と材料の経路と hash を確かめる。script 2 本を本契約の `tools/` に写し、全体を読む。経路を直す。本書と script の食い違いの一覧を作り、直す。8 章の c、d、e の検査をする（G1）
- **Task B**: tower 単独 10 本と half tower 20 本を学習する。2.2 節の進む条件を当てる。half tower の、学習に使っていない train の動画での正解率を記録する（G2）
- **Task C**: 16 個の config について、4.3 節の選択の run と、残りの run を回す。選択の記録を書き、commit して push する（G3）。4.4 節の 3 のとおりに止まり、利用者に尋ねる（G4）
- **Task D**: 利用者が「進む」と答えた場合に、test を採点し、5 章の判定を道具で出す
- **Task E**: 候補が在れば、5 章の再確認を回す。無ければ「候補なし」と記録する
- **Task F**: 表を記録から道具で作る。8 章と 9 章に沿って書き、`make forbidden-check`（task を渡す）を回し、commit、push、PR、台帳への報告を行う

時間の上限は無い。run を同じ GPU に並べる数は、記憶の大きさを測って決めてよい。同じ run を 2 回回して同じ値になるかを、1 本で確かめて記録する。

### 7.1 想定外のとき

| 起きたこと | すること |
|---|---|
| half の file に、test のフレームの行が無い | そのまま進む。half tower は train と val のフレームしか使わない |
| half の file に、train か val のフレームの行が足りない | 止まる |
| script が、選択と採点を 2 回に分ける作り（noCF を先に採点する）になっている | 4.4 節に合わせ、16 個すべての選択の後に 1 度だけ採点する形に直す |
| script が、S1 の外（`data/` の下など）へ書く作りになっている | 書く先を S1 に直す |
| andrew の torch の版で動かない関数が在る | 同じ計算をする最小の書き換えをして記録する。値が変わる書き換えになるときは止まる |
| 学習が途中で落ちた | 最初から回し直す。2 回落ちたら、その run を UNKNOWN にして次へ進む |
| G4 で尋ねた後、利用者の答えが「進む」とも「進まない」とも読めない | 採点せずに、もう一度尋ねる。読みを自分で決めない |
| ある config で、値の出ない seed が在る | その config の 5 章の判定を行わず、在る値だけを報告する |
| 本書の定義に複数の読みが在る | 値が変わるなら、両方の値を出して並べる。出せないときだけ尋ねる |

## 8. 完了判定

| # | 判定 | 期待 | 空振りでないことの確認 |
|---|---|---|---|
| a | 開始状態と材料 | 受け渡しの file と、1.3 節の材料すべてに、経路、hash、在るか無いかが書かれている。hash が本書と同じ | 1 バイト変えた写しで、hash の照合が違いを出す |
| b | 環境と script | 仮想環境の版と GPU の記録が在る。script の、受け渡しの元との差分が在り、変更が 6 章の 3 種類に限られている | 変えていない file の差分は 0 行で、変えた file の差分は 1 行以上になる |
| c | 学習前の一致 | NN の 4 つの type の全ての scope で、学習前の出力と tower 単独の出力の差の最大が 0 | 最後の層の 0 の初期化を外すと、差が 0 でなくなる |
| d | signal | 2.3 節の例が 0、0.44、0.44、0.11、0 になる。shift の 3 つは、動画ごとの答えの割合が `pred` と同じで、元と同じ位置に来るフレームが 0。`hint` は先頭の 8 次元だけが 0 でない | ずらす量を 0 にした作り物では、元と同じ位置に来るフレームの割合が 1 になる |
| e | `empty` の W1 | `concat` は学習の後も tower 単独と同じ値。`film`、`branch`、`logit_corr` は、動いた量が seed ごとに書かれている | `concat` に 0 でない signal を入れて学習すると、出力が変わる |
| f | tower | tower 単独 10 本と half tower 20 本の val の値が在る。2.2 節の進む条件の当てはめが在る。half tower の出力の動画と学習の動画の重なりが 0 本 | 重なりの検査に、学習の動画を 1 本混ぜた作り物を入れると 1 本を返す |
| g | 選択の記録と G4 | 16 個の config の倍率（`stack_lr` は C）と、run ごとの epoch が記録に在る。その commit の後に、利用者に尋ねた記録と答えの原文が在る。test の値の commit は、その答えより後に在る（採点しなかった場合は、test の値の file が無い） | 選択の道具に、3 分の 1 と 3 が同じ値の作り物を入れると 3 分の 1 を返す。端が最良の作り物では外側の値を足す |
| h | test を先に読まない | 学習と選択の経路が読んだ file とフレームの一覧に、test の正解と test の答えが 0 件。採点の道具は、選択の記録が無いと止まる | 一覧に test のフレームの名前を 1 つ混ぜると、検査が 1 件を返す。選択の記録を外した写しで、採点の道具が止まる |
| i | 採点（進んだ場合） | 16 個の config、6 つの実験条件、10 個の seed の test の値が 1 度ずつ在る。保存した確率から別の道具で計算し直した macro Jaccard と一致する | 予測を 1 フレーム変えた写しで、計算し直した値が変わる |
| j | 判定（進んだ場合） | config ごとに、d1 と d2 の平均、区間、(a) と (b) の当てはめ、動画ごとの値、5 章の 4 つの名前の結果が在る | 判定の道具に、全体は通って 1 本の動画だけ平均が負の作り物を入れると「候補でない」になる。下端がちょうど 0 の作り物も「候補でない」になる |
| k | 再確認（進んだ場合） | 候補が在れば、seed 11 から 20 の値と判定が在る。無ければ「候補なし」と書かれている | 候補の一覧の道具に、候補が 1 個の作り物を入れると、再確認の対象が 1 個になる |
| l | 報告の表 | 9 章の「3 実測」の表がすべて在る | 学習前の数を数える道具に、epoch 0 が選ばれた作り物を 1 本入れると 1 を返し、epoch 1 の作り物では 0 を返す |
| m | 変えていない、repo に入れていない | `data/`、保存先の既存の中身、受け渡しの file、既存の仮想環境、既存の道具の hash か一覧が、開始時と終了時で同じ。試験の失敗の名前が開始時と同じ。秘匿の値が出力に無い。repo の差分に、フレームごとの答え、signal、logit、確率、CSV が無い | 差分の検査に、フレームの名前を列に持つ CSV を 1 つ混ぜた作り物を入れると検出する。秘匿の検査に偽の文字列を 1 件入れると検出する |
| n | PR | Draft でなく存在し、base が phase0、分岐が `feat/` で始まる | PR の応答の base、head、Draft の欄 |

## 9. 報告の構成

`RESULT.md` は、起票者が判断に使う事実だけを書く。目安は 150 行以内。

| 章 | 内容 |
|---|---|
| 1 判定 | verdict、G1 から G4 の結果（G4 は利用者の答え）、5 章の 4 つの名前の結果（config の番号つき） |
| 2 完了判定 | a から n の表。各行に実測の値 |
| 3 実測 | 下の一覧 |
| 4 起票者の誤り | 型と内容。1 件 3 行以内 |
| 5 逸脱 | 何をなぜ |
| 6 想定外・UNKNOWN | 測れなかったものと理由 |
| 7 送出 | PR の番号と終了コードだけ |

「3 実測」に置くもの:

- **test の正解を使った計算の一覧**（最初に置く）。行は次のとおり。本契約の行だけ実際の数を入れ、ほかの行の数は「feifei の記録。andrew からは数えられない」と書く
    - 2026-12-09 の tower 単独（seed 3 つ。repo に記録が在る）
    - feifei の 2026-12-29 の実験（学習率が 3 倍、1 倍、3 分の 1 倍の条件、実験条件ごとに学習率を選んだ分、効かなかった理由の分析）
    - feifei の、答えだけから工程を当てる分類器の test の値
    - 本契約の採点（config、実験条件、seed の数）
    - 本契約の再確認
- tower 単独の、seed ごとの val と test。half tower の val と、学習に使っていない train の動画での正解率
- 主な結果: config を行、実験条件を列にした test の macro Jaccard（10 seed の平均と seed 間の標準偏差）。d1 と d2 の平均と区間、(a) と (b) の当てはめ
- 動画ごとの d1 と d2（seed 10 個の平均）と、動画ごとの工程の数
- 選択の記録: config ごとの倍率（`stack_lr` は C）と、端を足したかどうか。**config と実験条件ごとの、学習前が選ばれた run の数**（10 seed 中）
- `hint` の値と、`hint` から `empty` を引いた値
- 副の指標（正解率、動画ごとの macro Jaccard の平均、工程ごとの Jaccard の、`pred` と `empty` の差）
- `empty` の W1 で動いた量。`branch` の作り（bias、正規化、足した parameter の数）
- 1 本の run の時間、並べた数、GPU の記憶の大きさ。同じ run を 2 回回した値の差
- 本書と script の食い違いの一覧と、直した所
- 起票者の予測との違い

限界として、次を `REPORT.md` に書く: test を何度も見ていること、`film` と `concat` と W2 と W3 は train の動画で tower が学習済みのままであること、test は 3 本で val は 2 本であること、backbone の seed が 1 つであること、6 問が train の動画の上で選ばれたこと、tower が Stage 1 の塔と違い offline で 8 工程であること、検出塔の score を使っていないこと、1.1 節の crop の出どころ。

命令と出力、検証の出力、変更の範囲の一覧は `audit.md` に書き、`RESULT.md` から行の番号で指す。同じ内容を 2 度書かない。
