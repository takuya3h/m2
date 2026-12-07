# 因果の時間ヘッドで回した過去の工程側の予備測定を、受け取り手だけ offline の時間ヘッドに替えて回し直す — 把持の要約・VLM の記述・グラフ・T→P の参照、bengio、学習は 60 分まで

**task_id:** T-2026-12-08-offline-redo-aux-arms-bengio  **kind:** analysis  **ホスト:** bengio（repo は ~/slocal2/m2。context/env-facts.md の「repo の位置」）  **PR の base:** phase0  **分岐:** feat/offline-redo-aux-arms-bengio

## 0. この契約の位置づけ

- **非公式の予備測定である。** 関門（Stage ごとに型や方向を落とすかを決める判定）の判定にも、設計の判断（案の採否を含む）にも使わない。提案カードは作らない
- 利用者の決定（2026-12-08。起票の会話での回答。実行者は Notion を読まないので要る部分を本書に写した）:
  1. 因果の時間ヘッド（過去のフレームだけを見る時間ヘッド）を受け取り手にして回してきた過去の工程側の予備測定について、offline の時間ヘッド（未来のフレームも見る時間ヘッド）を受け取り手にした値を出す
  2. 術具以外の補助情報（把持、グラフ、VLM）を入れた測定を優先する
  3. 学習に使う時間は 1 時間とする（本書 §5 で「学習の開始から 60 分」と定める）
  4. bengio で回す。bengio に配布していた T-2026-12-08-remeasure-w1-arms-bengio は取り下げ、本契約に替える
- 研究全体を offline にする利用者の決定（2026-12-03）が背景にある。過去の予備測定は全て因果の時間ヘッドの上で回している
- **重みの読み替えでは足りない。** 因果で学んだ時間ヘッドの重みをそのまま offline の形で読むと、val の確率が大きく変わる（tasks/T-2026-12-07-reclass1-offline-ptower-folda/RESULT.md §2 の完了判定 b の確認の欄）。そのため offline の時間ヘッドを別に学んだもの（§1.1）を受け取り手にし、interface を学び直す
- `meta.created_from` と `contract.conventions_rev` は起票者が origin/phase0（01d7cfce）で測った値（runindex は 036d6a60 で index 2,668・experiments 1,347・verdicts 2,067、規約は 2d946b07）。実行者が起点で測り直し、違えば差し替えて `meta.amendments` に記録する
- `inputs.data.split_files` は様式を通すための値で、本契約は参照しない（使う分割は conventions#folds の Fold A）。報告に「参照しなかった」と書く

## 1. 前提

### 1.1 分かっていること（出所つき）

- **元の受け取り手**: 過去の工程側の予備測定は全て、確定の工程塔（P\*-15-COCO の Fold A seed 42）の時間ヘッド（TeCNO、候補 C、8 層）を凍結して受け取り手にした。経路は `scripts/stage2pilot/common.py` の `PT_HEAD_RUN`、読み込みは同ファイルの `load_ptower_head`
- **offline の受け取り手**: T-2026-12-07-reclass1-offline-ptower-folda の追加の測定（同契約の `experiments/analysis/reclass1_offline_ptower_folda/REPORT.md` §10）で、確定の工程塔の config のまま TeCNO の各層を因果でない形（両側を参照する形）にして学んだ run がある。exp_id は `ptower_cmp_002_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed42`（以下 TO42）。記録は `experiments/analysis/reclass1_offline_ptower_folda/ptower_compare.json` の `rows` の TO_42（val の 7 工程の Jaccard 0.8478524308761849、最良の epoch 13）
  - 同じ道具で因果の形を学んだ run（TC_42）は、確定の工程塔の記録と全指標・最良の epoch・打ち切りの epoch まで全桁で一致した（同 json の `tc42_reproduces_reference`）。TO42 は「受け取り手の参照の範囲だけが違う」相手である
  - 学習対象の数は因果と offline で同じ（tasks/T-2026-12-07-reclass1-offline-ptower-folda/RESULT.md §2 の完了判定 d）
  - checkpoint: `scripts/stage1_ptower.py` は最良の epoch の重みを run の `checkpoints/best.pth` に保存する（同ファイル 646 行付近）。TO42 の run の置き場は REPORT §10 の記載で `$S/reclass1_offline_ptower_folda/ptower_compare/runs/phase1/`（$S は §1.3）
- **回し直す四つの群**（元の run の記録は repo の `experiments/phase1/` にある。集合は、run の `command.sh` の引数 `--task-id` と `--exp-prefix` の**完全一致**で決める。件数と学習時間の和は起票者が phase0 の `metrics.json` の `elapsed_seconds` から数えた）

| 群 | 元の契約 | `--task-id` | `--exp-prefix`（完全一致） | 本数 | 元の学習時間の和 | 元のホスト |
|---|---|---|---|---|---|---|
| 1 把持の要約（型 GA、旗なし 28 次元） | T-2026-11-06-grasp-pilot-arms | 同左 | grasparms_dp | 6 | 8.7 分 | bengio |
| 2 VLM の記述 → 工程塔 | T-2026-11-26-vlm-caption-signal-pilot | 同左 | vlm_caption_signal_pilot_dp_W1・W2・W3 | 63 | 45.8 分 | ilya |
| 3 把持・手・術具のグラフ | T-2026-11-21-grasp-hand-graph-t2p-match | 同左 | grasp_hand_graph_t2p_gr | 147 | 135.0 分 | andrew |
| 4 T→P の参照の型（D1-L1・D1-L2・D2・D3-L2） | 同上 | 同左 | grasp_hand_graph_t2p_tp_W1・W2・W3 | 36 | 30.2 分 | andrew |

- 群 2 の確かめの run（`--exp-prefix` が上と違うもの: 4 epoch で止める確かめ、既定の挙動の確かめ）と、群 3・4 の 4 epoch で止める確かめは含めない（`--exp-prefix` が違うので完全一致で外れる）
- 元の run の引数: 群 1 は `--fixed-epochs 4`（記録は 4 epoch 目だけ）。群 2・3・4 は `--fixed-epochs 16 --record-epochs 4 8 12 16`（主は 4 epoch 目、8・12・16 は副次）。型・腕・学習範囲・設定（群 3 の N・L）・seed・信号の置き場は各 run の `command.sh` にある
- 所要の実測: 群 3 と群 4 に確かめの 6 本を足した 189 本は、andrew で GPU 2 枚 × 4 本並行で壁時計 22 分 41 秒だった（tasks/T-2026-11-21-grasp-hand-graph-t2p-match/RESULT.md の「所要」）。bengio での速さとの比は起票者は repo で確かめていない。本契約の §4 の確かめの run で群ごとに測る
- この学習の道（`dp_train.py` の固定の長さ）は台をまたいで値が一致した記録がある: andrew で回し直した T→P の 36 本は bengio の前回の記録と 4 epoch 目の値と val の確率が 36/36 で一致（tasks/T-2026-11-21-grasp-hand-graph-t2p-match/RESULT.md の「T→P の回し直しと前回の記録の差」）。ilya で回し直した T→P の D2 の一本も記録と指標の差 0.0（tasks/T-2026-11-26-vlm-caption-signal-pilot/RESULT.md の完了判定 g）
- **6 工程**の定義: Fold A の val（動画 09・10）の正解に現れる 7 工程の工程別 Jaccard の平均から dressing を除いたもの（`experiments/analysis/grasp_hand_graph_t2p/REPORT.md` の冒頭、`experiments/analysis/reclass1_offline_ptower_folda/tools/aggregate.py` の `macro_jaccard_no_dressing`）
- **±0.015**: 工程塔側の予備測定で 6 工程の平均について測った幅（tasks/T-2026-11-09-grasp-pilot-converge/RESULT.md §3）。この幅の中の差は「読めない」と書く
- bengio の GPU には、前の契約の実行者が利用者の指示で置いた、記憶量を確保して眠る処理が残っている可能性がある（tasks/T-2026-12-07-reclass1-offline-ptower-folda/RESULT.md §6 の逸脱の節）。止めてよいかは起動時に利用者が決める（spec の decisions_required）

### 1.2 この契約で確かめていない前提

- TO42 の `checkpoints/best.pth` が bengio から読めるか（保存先は bengio と andrew の間で同期している設定だが、起票者は在否を測っていない）
- 各群の信号（各 run の `command.sh` が指す置き場）が bengio に在るか。特に群 2 は元の学習を ilya で回しており、信号を作ったのは andrew の契約である
- `dp_train.py` に、受け取り手の checkpoint を差し替える口と因果でない形で組む口が無いこと（起票者が引数を読んだ範囲では無い。`--head-ckpt` を持つのは T-2026-12-07-reclass1-offline-ptower-folda の `tools/w2_train.py` で、学習範囲 W2 だけの別の道具）
- 群ごとの学習時間が bengio でどれだけかかるか。起票者の見込み（未測定）: 四群の元の学習時間の和 219.7 分を、§1.1 の 189 本の実測の並行の効き（学習時間の和 2.75 時間 ÷ 壁時計 22 分 41 秒、約 7.3）で割ると約 30 分。bengio と元のホストの速さの比は含めていない

### 1.3 前提の道具と材料（Task A で起点と bengio にあることを確かめる）

- 保存先 `/home/ubuntu/slocal2/stage2pilot_store`（以下 `$S`。bengio と andrew の間で Syncthing で共有）
- 元の受け取り手（`common.py` の `PT_HEAD_RUN` の checkpoint）と工程塔の特徴のキャッシュ
- TO42 の run（§1.1）
- 各群の元の run の `command.sh` が指す信号の置き場（群 1 は `$S/T-2026-11-05-grasp-tower-rebuild/` の下、群 2 は `$S/vlm_caption_signal_pilot/signals`、群 3 は `$S/grasp_hand_graph_t2p` と前回のグラフの `$S/grasp_hand_graph/`、群 4 は `common.py` の既定の置き場）
- `scripts/stage2pilot/dp_train.py`・`dp_model.py`・`common.py`（起点 phase0 のもの）

## 2. 禁止と申し送り

- 注入される規約の節（prohibitions・issuer_cautions・env_p0・folds・split・crossfit・symmetry）に従う
- 禁止は実行者の操作に対するものである。Syncthing による他の台への配布（本契約の出力が andrew に届くこと、他の契約の出力が届くこと）を含まない
- `$S` の既存の中身、過去の run の記録と集計、data の raw と external と注釈、凍結した塔の重み、TO42 を含む既存の checkpoint、third_party、既存の仮想環境を変えない。本契約の出力は `$S` の下の新しいフォルダ `offline_redo_aux_arms/` と、allow_write の二つの接頭辞の下にだけ書く
- **塔（検出塔・把持塔・手の塔・工程塔の backbone）は学ばない。信号を作り直さない。** 時間ヘッドを学ぶのは、TO42 の checkpoint がどこにも無い場合の作り直し（§3.2）だけ
- bengio に無い材料は、andrew から読むだけで写してよい。写す先は `$S/offline_redo_aux_arms/` の下にし、元と要約値が一致することを確かめる。andrew の中身を変えない。接続の副作用（known_hosts の追記など）を残さない形で行う。写せない群は省き、省いた理由を報告に書く（停止しない）
- run の記録は `experiments/phase1/offredo_` で始まる名前の下に置く。道具の既定の置き場が別で、引数で変えられないなら停止して利用者に尋ねる
- 既存の道具は足す形で直す。既定の挙動（引数を足さないときの挙動）を変えない（§4 と完了判定 b）
- runindex と context/auto の生成物は作り直さない。`*-check` は回さない（`make forbidden-check` は回す）
- W&B は offline（外部への送信は `make task-report` だけ）
- GPU を使ってよいのは bengio の 2 枚だけ。本契約以外の compute プロセスがあれば、spec の decisions_required の回答に従う。回答が無ければ止めずに停止して尋ねる（プロセスの数え方は `/proc/PID/exe` の解決か引数の完全一致で。容器の中なら全体の使用量とプロセス一覧の差も見る）
- andrew では別の契約（T-2026-12-08-remeasure-vlm-reread-joint-arms-folda）が動きうる。本契約は andrew の GPU を使わず、その契約の出力を読まない
- 取り下げた T-2026-12-08-remeasure-w1-arms-bengio の分岐や作業の跡が bengio にあっても触らず、在否だけを報告に書く

## 3. 回し直しの中身

### 3.1 変えるもの、変えないもの

- **変えるのは受け取り手だけ。** 元の受け取り手（因果の TeCNO と確定の工程塔の重み）を、TO42（因果でない TeCNO と TO42 の重み）に替える
- 変えないもの: 群・型・腕・学習範囲（W1・W2・W3）・設定（群 3 の N・L）・信号・入れ替えた信号・学習の長さと記録する epoch・学習率と weight decay と optimizer・1 歩の単位・seed・評価の集合。元の run の `command.sh` の引数をそのまま使い、識別子（`--task-id`・`--exp-prefix`・`--ckpt-dir`）と、受け取り手を差し替える引数だけを足す
- 元の run と本契約の run の対応表（一対一）を作って残す
- W2・W3 で学ぶ受け取り手の側のパラメータは、元の run と同じ定義（W2 は時間ヘッドの最後の段、W3 は時間ヘッド全体）で、TO42 の同じ名前のパラメータになる

### 3.2 offline の受け取り手の用意

- TO42 の `checkpoints/best.pth` を bengio で読む。bengio に無ければ andrew から §2 の規則で写す
- どちらにも無い場合に限り、T-2026-12-07-reclass1-offline-ptower-folda の `tools/ptower_compare.py` の手順（offline、seed 42）で `$S/offline_redo_aux_arms/` の下に学び直し、`ptower_compare.json` の TO_42 の値と全指標・最良の epoch が一致することを示す。一致しなければ停止して尋ねる
- 本契約で使う受け取り手を単独で bengio で評価し、TO_42 の記録と一致することを示す（完了判定 c）

## 4. 実装の要件（手段は実装を読んで決めてよい）

- `dp_train.py` の学習と評価で、受け取り手の checkpoint と因果か否かを引数で指定できるようにする。引数を足さないときの挙動は変えない
- 罠: `dp_train.py` は評価の記録（eval_recipe）の推論の規約に `online_causal` を固定で書く（同ファイル 907 行付近）。offline の受け取り手の run では offline と書かれるようにする
- 罠: 群 1 の型 GA と群 3 の型 GR は、それぞれ別の引数で信号を読む（元の run の `command.sh` を参照）。受け取り手の差し替えは型によらず同じ口で効くこと（四つの群の型すべてで）を完了判定 e で示す
- 対照は §9 の完了判定 b〜g のとおり。特に次の三つを先に示してから学習に入る（G2）
  - 既定の道: 各群の元の run を一本ずつ（群 1 は空の腕、群 2 は W1 の D2 の予測-甲、群 3 は W1 の s1 の DGH-noCF、群 4 は W1 の D1-L1 の予測-noCF）、本契約の識別子と既定の受け取り手で bengio で回し、4 epoch 目の指標（6 工程・7 工程・frame accuracy）が記録と全桁で一致することを示す
  - 未来への応答: 時刻 t0 より後の特徴だけを変えると offline の受け取り手の t0 の出力が変わり、因果の受け取り手は変わらない。t0 より前を変えると両方変わる
  - 恒等性: 零で初期化した interface を足した学習前の出力が、全腕で TO42 の単独の出力と一致する

## 5. 順番と時間の上限

- 群の順: **1（把持の要約）→ 2（VLM）→ 3（グラフ）→ 4（T→P の参照）**
- **学習の上限は、最初の群の最初の run を始めた時刻から 60 分。** Task A・B（実装と対照）と、Task D・E（集計と報告）はこの 60 分に含めない
- 群を始める前に、その群の終わる時刻を見込む。見込みは、§4 の既定の道の確かめで回したその群の一本の bengio での時間と、同じ run の元の時間の比を、その群の元の学習時間の和（§1.1 の表）に掛け、並行の数で割ったもので出す。上限までに終わらない見込みの群は始めない。始めた群は最後まで回す
- 始めなかった群は、未測定として理由と見込みの値とともに報告に書く。群の途中で止めない
- 並行は GPU 2 枚 × 4 本まで（元の契約と同じ）。並行の数と、群ごとの壁時計を記録する

## 6. 対称性の表（conventions#symmetry の様式）

**表 1 — 同じ腕の元の run と本契約の run（腕1 = 元の run、腕2 = 本契約の run。群・型・腕・W・設定・epoch が同じ）**

| 条件 | 腕1 | 腕2 | 判定 | 理由 |
|---|---|---|---|---|
| 受け取り手の時間ヘッドの参照の範囲 | 過去だけ（因果の TeCNO） | 過去と未来（因果でない TeCNO） | 意図的に変える | 本契約の問いそのもの |
| 受け取り手の初期化の鎖 | 確定の工程塔の特徴のキャッシュの上で、確定の工程塔の config で学んだ時間ヘッド | 同じ特徴のキャッシュの上で、同じ config で学んだ TO42 | 揃える | ptower_compare.json の TC_42 が確定の工程塔の記録と全桁一致 |
| 受け取り手の学習設定（optimizer、学習率、予定、平滑化、早期打ち切り、最良の epoch の選び方） | 確定の工程塔の config | 同じ config | 揃える | ptower_compare.py の説明のとおり、違いは参照の範囲だけ |
| 受け取り手の容量（学習対象の数） | TeCNO 8 層 | 同じ数 | 揃える | reclass1 の RESULT §2 の完了判定 d |
| 凍結範囲と学習範囲 W | 元の run の W | 同じ W | 揃える | 同じ W の中でだけ比べる |
| interface の型・容量・入れる位置 | 元の run の型 | 同じ | 揃える | |
| 入力解像度・前処理 | 確定の工程塔の特徴のキャッシュ | 同じ | 揃える | backbone は通さない |
| 送り手の信号と入れ替えた信号 | 元の run の信号 | 同じファイル | 揃える | 要約値で示す（完了判定 g） |
| 教師の種類と量 | Fold A の train の工程ラベル | 同じ | 揃える | |
| 学習の長さと読む epoch | 群 1 は 4 epoch、群 2〜4 は 16 epoch で 4・8・12・16 を記録 | 同じ | 揃える | 主は 4 epoch 目 |
| 学習率・weight decay・batch（1 歩 = 動画 1 本）・数値精度 | 元の run の引数と道具の既定 | 同じ | 揃える | 引数をそのまま使う |
| seed | 42 | 42 | 揃える | |
| ホストと装置型 | 群 1 は bengio、群 2 は ilya（RTX 6000 Ada）、群 3・4 は andrew（いずれも記録） | bengio（RTX A6000） | 意図的に変える | 利用者の決定で bengio。この道は台をまたいで値が一致した記録がある（§1.1）。本契約でも各群の一本を既定の受け取り手で回し直して示す（§4） |

UNKNOWN: 0 件。

**表 2 — 本契約の中の腕どうし**: 元の契約の対称性の表（tasks/T-2026-11-06-grasp-pilot-arms、T-2026-11-26-vlm-caption-signal-pilot、T-2026-11-21-grasp-hand-graph-t2p-match の SPEC）と同じで、受け取り手が全腕で TO42 に替わるだけである。

## 7. 読み方（差を出すだけ。採否・順位は書かない）

- **同じ群・同じ型・同じ W・同じ設定・同じ epoch の中だけで比べる。** 主は 4 epoch 目。指標は 6 工程の Jaccard、frame accuracy、7 工程の Jaccard、工程別の Jaccard を並べる
- 出すもの:

| 出すもの | 読むこと |
|---|---|
| 各腕の値（本契約）と、同じ腕の元の値 | 受け取り手を替えたことの全体 |
| 各腕の 本契約 − 元 | 同上を腕ごとに |
| 元の契約の §7 の主な差（群 1: 予測-noCF − 入れ替え、予測-noCF − 空、正解 − 空。群 2: 予測-x − 入替-x、予測-x − 空。群 3: c-noCF − c-S、DG-noCF − D-noCF、DGH-noCF − A0、DGH-GT − A0。群 4: 予測-noCF − 入れ替え、予測-noCF − 空）を、本契約の値で出したものと元の値で出したもの | 信号の中身による差が、受け取り手を替えると変わるか |
| W1 の各腕 − TO42 の単独 | W1 で interface を足したことの全体 |

- 元の値は、元の run の記録（工程別の値と、在れば val の確率）から道具で出す。手で写さない
- 差には ±0.015 を並べて書き、この幅の中の差は「読めない」と書く。符号で解釈しない
- 設定・epoch・群の間で最良を選ばない。全部の値を並べる
- 腕の間で指標がちょうど同じになった差の数を、群・W・epoch ごとに記録する

### 7.1 予測（結果を見る前に書く。当たり外れを報告する）

1. 群 4 の 4 epoch 目の 6 工程の 予測-noCF − 入れ替え は、型 × W の 12 組のうち 8 組以上で、元（因果）の同じ差より小さい
2. 群 2 の 4 epoch 目の 6 工程の 予測-x − 入替-x は、27 組すべてで ±0.015 の中
3. 群 3 の 4 epoch 目の 6 工程の c-noCF − c-S が ±0.015 の外になる組の数は、元の同じ数以下
4. 群 1 の 6 工程の 予測-noCF − 入れ替え の絶対値は 0.005 未満

## 8. 手順

**コマンドは書かない。実装と記録を読んで決めてよい。** 命令と出力は `audit.md` に残す。

- **Task A（開始状態と集合）**: 分岐が `feat/` で始まること、起点、`meta.created_from` と `conventions_rev` の測り直し、未追跡、compute プロセス（本契約以外の処理の有無と利用者の回答）、`$S` の空き、試験の失敗の名前、既存の仮想環境の要約値、GPU の電力の上限を記録する。§1.1 の表の四つの群の run の集合を `command.sh` の引数の完全一致で作り、件数（6・63・147・36）と一致させる。§1.3 の材料と TO42 の checkpoint の在否を bengio で測り、無ければ §2・§3.2 の規則で用意する。欠けて用意できない群は省く一覧に入れる。G1
- **Task B（口と対照）**: §4 の実装と、§9 の完了判定 b〜g の対照を回す。受け取り手を単独で評価し記録と比べる。G2
- **Task C（腕の学習）**: §5 の順と上限で回す。各 run で、記録する epoch ごとに val の確率、§7 の指標、interface の出力の射影の大きさを保存する。群ごとに計画と完了の集合を突き合わせる（存在しない run の名前で 0 件になることも示す）
- **Task D（集計）**: §7 の表を記録から道具で作る。元の値も同じ道具で記録から出す。§7.1 の予測の当たり外れを書く
- **Task E（報告と PR）**: §10 の構成で報告を書き、`make forbidden-check` を回し、commit・push・PR（base phase0、Draft でない）・`make task-report` を行う

## 9. 完了判定

| # | 判定 | 期待 | 空振りでないことの確認 |
|---|---|---|---|
| a | 開始状態と集合 | spec の acceptance a の項目がすべて audit にあり、四つの群の件数が 6・63・147・36 | 存在しない `--task-id` で集合が 0 件、存在しない GPU の番号で列挙が 0 件 |
| b | 既定の道が変わらない | §4 の四本の 4 epoch 目の 6 工程・7 工程・frame accuracy が元の記録と全桁で一致 | 指標を一つ 1e-6 ずらした写しで比べが外れを出す |
| c | offline の受け取り手 | 本契約の受け取り手の単独の val の 7 工程が ptower_compare.json の TO_42 の値と全桁で一致し、工程別も一致 | TO42 の重みを因果の形で読むと値が外れる。確定の工程塔の重みで同じ評価をすると 0.7762185528074379 になる |
| d | 未来への応答 | t0 より後だけを変えると offline の t0 の出力が変わり、因果は変わらない | t0 より前を変えると両方の t0 の出力が変わる |
| e | 恒等性 | 学習前の出力が全腕で TO42 の単独の出力と一致 | interface の出力の射影を N(0, 0.05²) にすると入力のある腕で変わる（入力が全部 0 の腕は構造上変わらないので、その腕の一覧を添える） |
| f | 学ぶパラメータ | W ごとの受け取り手の側の学ぶパラメータの名前の集合と数が、元の run と本契約の run で一致 | 層を一つ外した写しで数が外れる |
| g | 入力が同じ | 本契約の各 run が読む信号と入れ替えた信号の要約値が、元の run が読んだものと一致 | 1 バイト変えた写しで照合が外れる |
| h | 全本の終了 | 群ごとに計画（元の run と一対一）と完了の集合の差が空。始めなかった群は理由と見込みの値とともに未測定として一覧にある | 存在しない run の名前で 0 件。完了の記録を一件外した写しで差が 1 件になる |
| i | 差の表 | §7 の表が全群・全 W・全設定・記録した epoch で、本契約の値と元の値を並べてある | 差を val の確率から測り直してずれが 0。1e-6 ずらした写しを検出する |
| j | test を通さない | 各段で通した動画の集合と {04, 05, 07} の共通が 0 件 | 04 を混ぜた入力で共通が 1 件になる |
| k | 変えていない | 既存の中身（`$S`、過去の run の記録、TO42 を含む checkpoint、仮想環境）の要約値が開始時と一致し、試験の失敗の名前が開始時と同じ。forbidden-check で本契約の経路の違反が 0 | 本契約の新しいファイルが変更として拾われ、allow_write の許可として名指されることを示す |
| l | PR | Draft でない PR が base phase0・分岐 feat/offline-redo-aux-arms-bengio で在る | 分岐名と base を PR の応答で示す |

## 10. 報告の構成

`RESULT.md` は 150 行以内。節は 判定（status と G1・G2）／完了判定（表。実測値つき）／実測（次の契約で使う値: 受け取り手の出どころと要約値、群ごとの完了数と壁時計、§7 の主な差の要約〔4 epoch 目、群と W ごと、本契約と元を並べる〕、予測の当たり外れ、指標がちょうど同じになった差の数）／起票者の誤り（一件 3 行以内）／逸脱／想定外・UNKNOWN（始めなかった群と理由を含む）／送出（PR 番号と終了コードだけ）。

命令とその出力、参照の解決の全文、対照の出力、変更範囲の一覧、台帳の応答は `audit.md` へ。`RESULT.md` から `audit.md` を行番号で指し、同じ内容を二度書かない。全値と表は `experiments/analysis/offline_redo_aux_arms/REPORT.md`（記録から道具で作る）。

## 11. 次の契約と申し送り

- 本契約の結果は、過去の予備測定の結論を offline のもとで読み直すかを利用者が考える材料にする。どう扱うかは利用者が決める
- 収束規則で回した予備測定（グラフの予備測定、IRN・HiCE・HTT）と、把持の案 3・案 5、工程塔から検出塔へ渡す型は本契約に含めない
- 費用（壁時計、GPU 時間）は記録であり、判断に使わない
