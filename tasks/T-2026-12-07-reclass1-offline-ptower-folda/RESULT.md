# RESULT — T-2026-12-07-reclass1-offline-ptower-folda

ホスト andrew（RTX A6000 × 2）、分岐 `feat/reclass1-offline-ptower-folda`（起点 `origin/phase0` `8f3c0aac`）、Fold A の val だけ（test 04・05・07 は読んでいない）。時刻は JST。
命令と出力は `audit.md`（`audit.md:L`）、全構成の表は `experiments/analysis/reclass1_offline_ptower_folda/REPORT.md`（`tools/report.py` が `aggregate.json` から書く。手転記 0）。
run の証拠は版管理の外 `$R` = `/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda/runs/phase1/`（ExperimentManager、W&B は offline で手元だけ）。

解決された参照（手順書 3）: `contract.inject_verbatim` の 6 節（prohibitions・issuer_cautions・folds・crossfit・symmetry・det_groups）は `context/conventions.md`（`2d946b07` = `conventions_rev`）の原文を適用した。
`meta.created_from` と `conventions_rev` は起点で測って差し替えた（spec.yaml の amendments 2、audit.md:118-124）。denominator・frozen_source は無い。`inputs.data.split_files` は参照しなかった（Fold A は `docs/stage0/A1_fold_table.md`）。

## 1. 判定

- status: **pass**。計画した run 137 本が全て完了（失敗 0。先回りの 2 本が rc 137 で止まったが計画外で不要になった）。G1・G2・G3 とも pass
- G1 pass（audit.md:126-180）: 材料 36 項目が全て在り、Fold A の train 9,657・val 1,515 フレームと集合差が両方向 0
- G2 pass（audit.md:182-210、323-331）: 完了判定 b〜g の対照が両方向で働いた（e は本物の VLM の信号で回し直した）
- G3 pass（audit.md:303-321）: 利用者の決定（片方向の集合差と条件 (2)〜(5)、spec.yaml の amendments 3）どおり。こちらの集合 11,172 件のうち答えに無いもの 0、余分 1,312 件（train 923・val 389）は記録と一致、DONE.json の hash 12 本・questions.json・件数が一致

## 2. 完了判定

| # | 実測 | 空振りでないことの確認（実測） |
|---|---|---|
| a | 材料 36 項目の件数が Fold A の集合と一致、集合差 両方向 0（audit.md:128-147） | 実在する動画の件数 ≥ 1（36/36）、動画番号 99 で 0（36/36） |
| b | 既定の 4 経路（TC の時間ヘッド、dp_train の D3-L2・D2・GR）の val の確率の差 0.0（変更前 8f3c0aac と後）（audit.md:198） | 同じ重みを TO で読むと差 0.861・0.903 |
| c | t0 より後の特徴だけを変えると TO の t0 の出力が 0.0218・0.0525 変わり、TC は 0.0（audit.md:199） | t0 より前を変えると TC 0.0224・0.0209、TO 0.0205・0.0083 |
| d | 学習対象の数 TC 397,138 = TO 397,138（audit.md:200） | 層を 1 減らした TO は 364,114 |
| e | 本物の VLM で 20 件（D3-L2・グラフ L1/L2・D2・全部 L1/L2 の全腕）とも学習前の出力と TO 単独の差 0.0（audit.md:327） | 零初期化の層を乱数にすると入力のある腕は全て変わる（VLM 予測 0.176、全部 L2 予測 0.595） |
| f | D3-L2・DGH・VLM の入れ替えの値の集まりの要約値が元と一致、対応表どおり、値が変わった割合 train 1.0/0.954・val 0.9987/0.931（audit.md:202、328） | 恒等の並べ替えで値が変わった割合 0.0 |
| g | a = 0 で overall mAP 0.7273450248398429、クラス別まで元の値と一致（audit.md:203） | a = 1 で 0.0204、a = 0.5 で 0.5748 |
| h | run の config 220・解析の JSON 18・置き場の JSON 4 から集めた動画は train と val の 12 本だけ（audit.md:390、`h_videos.json`） | 一覧に 04 を混ぜた写しで同じ検査が落ちる |
| i | 計画 137 = 完了 137、未完了 0。計画外の完了 42 本は全て先回り（audit.md:389・395、REPORT §8） | 記録を一件外した写しで未完了 1 |
| j | 保存した値から §9 をやり直すと同じ構成（R-HC、TO 単独）（audit.md:389・396） | 選んだ構成の値を 1 下げた写しで R-all・vlm_pred に変わる |
| k | `make forbidden-check TASK=…` status pass、violations 0（audit.md:400-403） | permitted 43 件が全て本契約の出力先 `experiments/analysis/reclass1_offline_ptower_folda/` |
| l | PR #327（https://github.com/takuya3h/m2/pull/327）、base phase0、head feat/reclass1-offline-ptower-folda、OPEN | `gh pr view 327` の応答で baseRefName phase0・isDraft false を読んだ |

## 3. 実測

- 時間ヘッド（audit.md:151-154）: TeCNO 2 段・8 層・64・kernel 3・膨張 2^i・dropout 0.5。TC は左だけの pad、TO は両側の pad（学習対象の数は同じ）。
  AdamW 5e-4・wd 0.01、LinearLR 0.5→1（2 epoch）の後 cosine（T_max 48）、逆頻度の重みつき交差エントロピー ＋ 平滑化 0.3。**L = 50**、早期打ち切りなし
- W2（audit.md:155-156）: 界面 ＋ `head.refine_stages` の最後の要素。出発点は同じ seed の TO 単独の選んだ checkpoint。起票者の読みと一致
- 評価器（audit.md:162-165）: 工程は PhaseEvaluator（val を連結し、正解に在る工程だけで macro Jaccard。§2.1 と同じ。全 63 run で保存した確率からの再計算が記録と一致）。
  検出は pycocotools の bbox、一枚 300 件、NMS なし
- 再判定 1: 分類器は Linear(in, 512)→ReLU→Linear(512, 15)・BCE。切り出しの画像モデルは ResNet-50（COCO の検出塔の backbone で初期化、FrozenBN、12 epoch、10 epoch 目で学習率 0.1 倍）
- VLM の答え: 12 本 12,484 行、質問 12 問・数値化 58 次元。こちらの集合での解析の失敗 2,231 件（train 1,959・val 272）は §4 どおり全て 0 ＋ 印 1
- 揺れの幅 w（結果の前に書いた規則）: 工程 0.0224（21 構成）、検出 0.0014（8 構成）
- 一本あたりの所要（中央値、並行の混み具合を含む）: 時間ヘッド 2.2 分、W2 3.1 分、分類器 11.2 分（単独なら約 3 分）、切り出しの画像モデル 52.9 分（単独 30.4 分）

## 4. 結果

| 側 | 構成 | 主指標（seed の平均） | 備考 |
|---|---|---|---|
| 工程 | TO 単独（選定） | 0.8705 | TC 単独 0.7364（+0.1340、d/w +5.99） |
| 工程 | W2 の最高（VLM の空） | 0.8513 | W2 の腕は全て TO 単独より低い。集計に使った 57 本中 35 本が最良 epoch 1 |
| 工程 | D3-L2 予測 − 入れ替え / DGH − 入れ替え（L1）/ VLM 予測 − 入れ替え | +0.0041 / +0.0029 / +0.0010 | どれも w の中 |
| 検出 | R-HC（選定） | 0.7296 | R0 0.7273（+0.0023、w の外）。取り違え 1,205 → 564.5 件。標的群 AP 0.7987（R0 0.7951） |
| 検出 | R-all / R-C / R-V / R-E | 0.7296 / 0.7290 / 0.7275 / 0.7260 | R-all − R-HC −0.00004（同点で部品の少ない R-HC）。R-C − R-E +0.0030（外）、R-V − R-Vs +0.0007（中） |

- 予測（SPEC §8）は 6 件中 5 件当たり（w での読み）。2（D3-L2 の予測 − 入れ替えが目安の外で正）が外れ。6 は w では中、目安 ±0.015 では外（+0.0167）
- 未収束の印: D3-L2 の群（rescored seed 123）で二倍が上回り群を二倍で回し直した。グラフの空の二倍は同値。切り出しの画像モデルは利用者の読み（11・12 epoch 目）で 3 本に印、
  12 ＋ 3 epoch の確かめは 1〜12 epoch が元と全て一致し最良 0.6720 のまま → 12 epoch のまま（audit.md:377-384）
- 選んだ a は集計に使った 16 本全てで格子の下限 0.25
- **追加の測定（利用者の依頼、選定に使わない、REPORT §10）**: 確定の工程塔の手順（stage1_ptower.py の候補 C、patience 10）のまま時間ヘッドだけを変えて 5 seed。因果・seed 42 は確定の工程塔の記録と全桁一致。macro Jaccard 因果 0.7278 ± 0.0492 → offline 0.8467 ± 0.0254（+0.119、5/5 seed で上）、frame accuracy 0.8801 → 0.9151、edit score 39.6 → 80.9、区間 F1@25 0.457 → 0.752

## 5. 起票者の誤り

- asserted_without_measuring: §4 の G3 の「集合差」は、答えのフレームが Fold A の train と val と同じだと見なしていた。答えは工程の注釈だけのフレームも含み 1,312 件多い。両方向で読むと全フレームが揃っていても G3 で止まる（利用者の決定で片方向に）
- asserted_without_measuring: §2.2 の「最後の一割」と「二倍」は長さ 12 の切り出しの画像モデルで 1.2 epoch・24 epoch になり、切り捨てか切り上げかが書かれていない。実装（切り捨て）と利用者の読み（切り上げ）で印の有無が割れた
- asserted_without_measuring: §5.2 のグラフの空と D の腕を L1・L2 の両方で置いたが、手の節が無いと伝播の段数が効かず、値が全桁で同じになる。同じ run が二組でき、揺れの幅の平均に二度入る

## 6. 逸脱

- G3 の集合差を片方向で読んだ（利用者の決定、amendments 3）。印の読みを切り上げにし、切り出しの延長を 12 ＋ 3 epoch（学習率を下げる位置 10）にした（利用者の決定、amendments 4）
- 実行ホストを andrew 以外（lecun・bengio、RTX A6000）にも広げる準備をした（利用者の決定、amendments 5）。延長が上回らなかったので使っていない。利用者の指示で両台の GPU 4 枚に VRAM の約 8 割を確保する処理を置き、利用者の回答で残している
- 分類器に `--batch-eval`（全 epoch を学んでから (epoch, a) を並列で評価）を足した。epoch ごとの評価と全桁一致を確かめた（audit.md:284-286）
- 早く終えるため seed 123・456 の選ばなかった水準を先回りで回した（42 本、選定に使わない）。R-all の交差適合 2 本も先回りで、rc 137 で止まり不要になった
- 「同じ群」は §5.2 の群（D3-L2 の 4 腕）と読み、二倍は印の付いた seed で一本回した。R-all と R-HC の比較は §9 の同点の規則（小数第 4 位）に合わせた
- 再判定 1 の予測は検出結果の一覧ではなく付け直した点数 `val_q_best.npy` で保存した（a と rc1_data から作り直せる）。切り出しの画像モデルは val の点数と特徴を保存した
- 報告の後、利用者の依頼で追加の測定（REPORT §10）を足した。task-release の後だったので、本契約の所有の記録で同期の抑止を置き直し、記録を更新して台帳へ送り直した（audit の末尾の節）
- 開始時: 分類器が実行権を比べず task-start が止まったので利用者の選択で 2 件を chmod 644、未追跡の退避、利用者の許しで GPU の負荷生成の処理を停止、同期で届いた別の契約の道具を無視の一覧へ（audit.md:6-124、293-299）

## 7. 想定外・UNKNOWN

- 先回りの 2 本（rc1_cls_037・038）の rc 137 の原因は、カーネルの記録が権限で読めず UNKNOWN（メモリの逼迫による OOM とみるが断定しない）
- a を 0.25 より小さくした値、W2 で出発点（epoch 0）を候補に入れた場合の値は未測定（UNKNOWN）
- pytest: 変更後 7 failed・989 passed、変更前（origin/phase0 の一時的な作業ツリー）8 failed・972 passed・16 skipped。共通の 7 件は名前まで同じ（test_engines 1・test_fetch_task 1・test_research_logger 4・test_stage1_ptower_r3_dist 1）。変更前だけの 1 件と skip は作業ツリーに版管理の外の COCO の重みが無いため

## 8. 送出

- PR: #327（https://github.com/takuya3h/m2/pull/327、base phase0、Draft でない）
- task-report: 終了コード 0（verdict pass、n_issuer_defects 3、report_sha256 fb47b043…、11,033 バイト）
- task-report（追加の測定の後に送り直し）: 終了コード 0（verdict pass、report_sha256 a1f7463b…、11,837 バイト、replaced_blocks 1）
