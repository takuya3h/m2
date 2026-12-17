# audit — T-2026-12-09-dia-p2t-offline-test-andrew（andrew）

時刻は JST。命令と出力の要点をこの順に置く。RESULT.md はこのファイルの行番号で指す。

## 0. 始める（2026-12-09 04:0x JST）

- 開始時の分岐 `feat/task-start-defaults-gpu-hold`（clean）。`feat/dia-p2t-offline-test-andrew` は手元にも origin にも無く、`tasks/T-2026-12-09-dia-p2t-offline-test-andrew` の履歴も無い。`.sync-pause` は無かった
- `python3 scripts/task_start_classify.py --auto --task-id ...` → 比較先 origin/phase0 8eb7a132、全区分 0 件、`[task-start] 分類: 通す`
- `make task-start TASK=... AUTO=1` →
  - `[task-start] 分岐を作成: feat/dia-p2t-offline-test-andrew（起点 origin/phase0）`
  - `[task-start] .sync-pause を作成（報告まで終えたら make task-release TASK=T-2026-12-09-dia-p2t-offline-test-andrew END=complete）`
  - `OK   T-2026-12-09-dia-p2t-offline-test-andrew` / `[task-start] 完了。`
  - `[task-start] 自動:` の行は出なかった（無視の一覧への追加・退避なし）
- 目印: この契約が作成した（中身 `task_id=T-2026-12-09-dia-p2t-offline-test-andrew` / `branch=feat/dia-p2t-offline-test-andrew`）。`grep -c sync-pause ~/bin/m2-sync.sh` → 5（対応済み）
- 0.3 の 7（別の契約 T-2026-12-08-task-start-defaults-gpu-hold）: origin/phase0 に result.yaml が在る（88d3e154）。終わった契約で、同じ作業ツリーで同時に回すものは無い

## 1〜2. 読む・検証する

- `make task-validate TASK=...` → `OK` / `1 task(s), 0 failed`、exit 0。WARN なし
- `make task-restamp TASK=...`（表示だけ）→ runindex_commit 036d6a60 → 036d6a60、counts 同じ、conventions_rev 2d946b07 → 2d946b07、注入する節のうち変わったもの: なし、`restamp: 変更なし（書き換えない）`。WRITE は付けていない（書く差が無い）
- 対の契約の本文（spec.yaml、SPEC.md）は台帳から読むだけで取り出し、repo の外（セッションの作業場所）に置いた（`tools/fetch_task.py` の `read_notion_bundle` と `parse_bundle` を直接呼んだ。tasks/ へは設置していない）。拘束するのは相手の分岐の handoff の印で、この写しは参考に読む。読んだ要点: 相手の出力先は `experiments/analysis/dia_t2p_offline_test/`、信号の形は `scripts/stage2pilot/phase_signals.py` の出す形（npz の frame_ids と x）で次元は八、相手の P1 の腕は 空・予測（交差適合なし）・入れ替え、相手の P1 の w は空の腕の分散

## 3. 参照の解決

- `inputs.denominator`・`inputs.sigma_policy`・`inputs.frozen_source` は契約に無い（spec.yaml）。`contract.inject_verbatim` の 6 節は context/conventions.md（2d946b07 と同じ版）の原文を読んだ（prohibitions 98-107、issuer_cautions 154-191、folds 297-364、symmetry 367-441、det_groups 443-455、crossfit 457-468 行）
- 12-07 の契約の w の式: `experiments/analysis/reclass1_offline_ptower_folda/REPORT.md` 1 節「プールした seed 内の SD」、`tools/aggregate.py` 59 行 `np.std(vals, ddof=1)`。本契約の 2.4 節（構成ごとの分散を平均して平方根）と同じ。標本分散（ddof=1）を使う

## 4. L3 プリフライト

- `make gpu-acquire TASK=...` →
  - `[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-09 04:07:27 JST 〜 2026-12-09 04:07:28 JST、判定 2 回）`
  - `[gpu-acquire] 埋めていたもの: なし`
  - `[gpu-acquire] 止めた常駐: GPU0 pid 3874437（解放を確かめた（GPU0 の memory.used 16 MiB）） / GPU1 pid 3874473（解放を確かめた（GPU1 の memory.used 16 MiB））`
- `make task-preflight TASK=...` → `RESULT: 7 PASS / 0 WARN / 7 SKIP / 0 FAIL`、exit 0。SKIP: P2 cuda_ext_loaded、P3 deterministic_flags（plan.env.preflight に記載なし）、P4 prereg_committed、P5 frozen_source_hash、P13、P14（kind=analysis）、P12 refs_resolved（解決前提の参照なし）。P9 spec_lint は 9 規則で該当なし

## Task A — 材料と道具の実在（2026-12-09 04:1x〜05:0x JST、GPU なし）

- `.venv/bin/python experiments/analysis/dia_p2t_offline_test/tools/a_materials.py` → a_materials.json
  - `{'train': (9657, 0, [01,02,03,06,08,11,12,13,14,15], 765405817), 'val': (1515, 0, [09,10], 149565081), 'test': (4265, 0, [04,05,07], 289913997)}`（画像の数、欠け、動画、バイト数）
  - `04: 1329 99: 0 pass True free 1240897642496`（実在の動画 04 で 1,329 件、存在しない 99 で 0 件。置き場の空き 1.24 TB）
  - 検出塔の checkpoint の sha256 = 30d199b1...（記録と一致）。全ての材料が andrew に在り、bengio から写したものは無い
- 0.3 の 3（既存の道具）: run_pd_fix.sh は `SEED=42` 固定、`EPOCHS=4` と `--fixed-epochs`（最後の epoch を結果にする）、`DIM=9`、置き場の既定値が絶対経路（`/home/ubuntu/slocal2/...`）。train_t1b.py は epoch ごとの界面の重みを保存しない（best_t1b.pth だけ）。val の読み込みは instances_val.json に固定（test を読む経路が無い）
- 0.3 の 4: 塔単独の val の採点（pd_eval.py、1,515 枚）は 161 秒（GPU1）。epoch ごとの界面の重みの保存は無かった（本契約で足した）
- 0.3 の 5: RTX A6000 × 2（49140 MiB）。常駐 2 本は gpu-acquire が止めた
- 関門 G1: pass（材料は全て andrew に在る）

## Task B — 道具の直しと対照（2026-12-09 04:1x〜05:3x JST）

- 直す前の train_t1b.py の sha256 501f4413...、直した後 c2470081...（`--save-trainable-each-epoch` を一つ足しただけ。15 行の追加）
- 完了判定 b: `b_smoke.sh before1/before2`（直す前）→ `after_default`（選択肢なし）、`after_option`（`--save-trainable-each-epoch --save-predictions-all`）。
  `b_default_path.py` → `before1_eq_before2 True, after_default_eq_before1 True, after_option_eq_before1 True, after_option_epoch_files ['epoch-1.pth','epoch0.pth'], control_shifted_init_mAP_eq False, control_shifted_weight_eq False, pass True`
  塔単独の val: AP 0.7273450248（記録 0.7273450、差 +2.48e-08）、signature 0.7950748009（差 +8.6e-10）、陰性対照 0.6726631818（差 −1.8e-08）。1e-6 ずらした写しは 3 指標とも不一致
- 八次元の設定: `make_configs.py` → pd_clsbias_lin_d8.py、pd_film_d8.py（差は signal_dim の一行だけ）
- 試走（作り物の八次元の信号、`run_arm.sh ... smoke`）5 本すべて rc=0。P2L の学ぶ重み 135、P1 は 266816
- 完了判定 c: `b_iface_c.sh P2L|P1` → 学習前の val の予測は塔単独と score・bbox・ラベルとも差 0、AP 0.7273450248。最後の層を乱数にすると P2L 0.7270508（ラベル不一致 325269）、P1 0.7289983（341211）。pass
- 完了判定 d: `b_iface_controls.py --part d` → P2L・P1 とも学ぶ名前の集合 = phase_iface.*、検出塔の名前を一つ混ぜると不一致、試走の凍結部の要約値は前後一致、検出塔の重みを一つずらすと要約値が変わる。pass
- 完了判定 e: `select_epoch.py --controls` → 学習前が最良・最後が最良・丸めの同点（早い方）・途中が最良・丸めで上回る・学習前の無い記録を拒む、の 7 件すべて期待どおり
- 完了判定 f: `b_metrics_controls.py` → 取り違え 1・工程に合わない 1 の作り物で (読み1, 読み2, 工程) = (1,1,1)、足切りの下を足しても (1,1,1)、どちらも無い作り物で (0,0,0)。実物の塔単独の val の分解の合計は 11-22 の decomp_T2_A.json と全件一致（読み 1 の取り違え 261、読み 2 で 41）
- 完了判定 g・h: `signals_check.py` → 過去の入れ替えの信号は多重集合が予測と一致し対応が変わった割合 0.99868、予測そのものでは 0.0。sha256 は一バイト変えた写しで不一致。九次元の信号を八次元として調べると次元で落ち、train の信号を val として調べるとフレームの集合で落ちる。交差適合の検査は、学んだ動画に出した塔・確定の塔を渡すと落ちる
- 完了判定 i・j: `order_check.py --controls` → 正しい順で (i, j) = (True, True)、選定が test の後・w が予測の後・二度の採点・選定の記録なし・祖先でない、で落ちる。
  実物: 選定の記録が無い状態で `score.py --split test --plain` と `--run dia_P2L_pred_noCF_seed42` → 二つとも `[score] 選定の記録が commit・push されていない: {... 'in_head': False ...}` で拒まれ、scores/test と test_preds は作られなかった
- 完了判定 k: `plan.py --controls` → 全件で差 0、一件外すと差 1（dia_P2L_empty_seed42）
- P2L の空の腕の重みが動くことの事前の確認: 過去の空の腕の重み（T-2026-10-18 の stage2pilot_pd_P2L_empty_seed42/best_t1b.pth）は weight の最大の絶対値 0.0、bias 0.0825。零の入力でも bias が学ぶので、SPEC 2.3 節の「動いた場合は残りの seed も回す」に従い空の腕も三つの seed を回す
- 関門 G2: pass（b〜h の対照が両方向で働く）
- `make forbidden-check TASK=...` → status pass、violations []、permitted に本契約の出力先 34 件

## Task C — 信号の受け取り（待ち）

- 2026-12-09 04:23 JST `git fetch origin` → 対の分岐 `origin/feat/dia-t2p-offline-test-bengio` 6e81951e（Task A・C、phase_groups.json を commit）。`experiments/analysis/dia_t2p_offline_test/handoff/` はまだ無い（工程の群の印も信号の印も出ていない）
- 待ち方: セッションの作業場所の `watch_pair.sh`（10 分ごとに `git fetch origin` し、`origin/feat/dia-t2p*` の handoff の一覧が変わったら一覧を出して終わる。読むだけ）を裏で走らせた
- 写す経路の下見: `ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ConnectTimeout=15 bengio` は通った（rc 0、hostname Bengio）。known_hosts の md5 は前後で ce3bd548...（変わらない）
- 相手の置き場（bengio の stage2pilot_store/dia_t2p_offline_test）は inputs/cf_ptower だけ。bengio の GPU は 2 枚とも 39 GB 使用・使用率 0%（相手の audit では利用者の記憶量の確保の処理で、GPU の直前に止める決定）。相手の学習はまだ始まっていない
- 印に依らない作業（Task A・B、道具の印）は終わった。SPEC の「対の契約の印が出ない: 印に依らない作業を終えたら、状況を利用者に示す」に従い、状況を利用者に示した
- 2026-12-09 04:33 JST 見張りが終わった: 対の分岐 510611af で `handoff/handoff.json` が出た。項目は工程の群の一覧だけ（phase_groups、commit 6e81951e、7,719 バイト、sha256 9b154209...）。信号の項目はまだ無い
  - 受け取り: `git show 6e81951e:experiments/analysis/dia_t2p_offline_test/phase_groups.json` を置き場の received/phase_groups.json に写した。sha256 9b154209... で印と一致（分岐の先端の版も同じ）。相手が数えた元（instances_train.json fc63621e...、phase_manifest/train.json f8bee9f9...）は andrew の同じファイルの sha256 と一致
  - 中身: signature の群 anesthesia・closure・design・dissection・hemostasis・incision、陰性対照群 dressing・irrigation、disinfection はどちらにも入れない。数えた動画は Fold A の train と一致（subset_of_train true、equal_train true）
- 見張りは handoff.json の中身の変化（blob）で終わる形に直して、もう一度裏で走らせた（ファイル名の一覧だけでは項目の追加を捉えられないため）
- 相手の 510611af の `tools/ptower_signals.py` から信号の名前と形を読んだ: bengio の `stage2pilot_store/dia_t2p_offline_test/signals/phase/s<seed>/{P8_train,P8_val,P8_test,P8cf_train,P8shuf_train,P8shuf_val,P8shuf_test}.npz`（npz の frame_ids と x、八工程の softmax、disinfection を外した並び）と、交差適合の出所を書いた `record.json`（files.P8cf_train.provenance）
- 受け取りの道具 `tools/c_receive.py` を足した（印の在りかの `s<seed>/P8*.npz` を本契約の名前 pred_*・cf_train・shuffle_* へ写し、signals_check の関数で照合して c_signals.json を書く）。
  対照 → c_receive_controls.json: 正しい作り物の印で pass True。sha256 を一つ違えると hash_bytes False、学んだ動画に出した塔の出所で crossfit False（違反 01・02・03…）、seed 二つで seeds_and_sets False。実物の印（信号の項目なし）では書かずに rc 1
- 2026-12-09 04:54 JST 見張りが終わった: 対の分岐 df413dd0 の handoff.json（blob cb983486）に工程塔の信号が載った（commit 0c06eea1。seed 42・123・456 ごとに P8_{train,val,test}、P8cf_train、P8shuf_{train,val,test}、record.json。ほかに e_phase_signals.json、i_crossfit_check.json、tower_selection.json）
- `.venv/bin/python tools/c_receive.py`（record.json と repo の項目の hash も印と突き合わせる形に直してから。対照はやり直して同じ結果）→ c_signals.json、7 秒
  - 21 本を `rsync -L -t -e "ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ConnectTimeout=15" bengio:<在りか>` で置き場の signals/seed<seed>/ へ写した。バイト数と sha256 が全て印と一致。record.json 3 本、repo の項目 4 件（phase_groups、e_phase_signals、i_crossfit_check、tower_selection）も一致
  - フレームの集合が Fold A の各 split と一致（train 9,657、val 1,515、test 4,265）、次元 8、有限、seed 42・123・456
  - 入れ替え: 多重集合が予測と一致、対応が変わった割合 train 1.0、val 0.99868、test 0.99977（三つの seed で同じ対応）
  - 交差適合: H1 の塔（学んだ動画 01・06・11・12・15）が 02・03・08・13・14 に、H2 の塔が 01・06・11・12・15 に出した。違反なし、出所の無い動画なし（三つの seed）
  - known_hosts の md5 は前後で ce3bd548...（変わらない）
- 関門 G3: pass（不一致なし。交差適合の信号も揃ったので pred_CF の腕は省かない）
- `plan.py write` → plan.json（P2L、4 腕 × 3 seed = 12 本、波 1 = seed 42、波 2 = seed 123、波 3 = seed 456、一枚に同時に二本）。回す前に commit して push する

### gpu-acquire（2026-12-09 04:55:21 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-09 04:55:21 JST 〜 2026-12-09 04:55:21 JST、判定 1 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: なし
```

## Task D — 学習（2026-12-09 04:55 JST〜）

- `make gpu-acquire TASK=...` → `[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-09 04:55:21 JST 〜 2026-12-09 04:55:21 JST、判定 1 回）`、埋めていたもの: なし、止めた常駐: なし
- `.venv/bin/python tools/run_plan.py | tee -a <置き場>/runs/run_plan.log`（波ごとに 4 本を plan.json の GPU で同時に起こし、全て終わってから次の波。失敗があれば止まる）。04:55:49 JST に第 1 波（seed 42）を起動
- 第 1 波の 4 本: env_check は torch 2.1.2+cu118、ms_deform_attn_ext True、RTX A6000。学ぶ重み 135（phase_params=total_trainable）、信号の無いフレーム train/val 0/0、zero_ctx は空の腕だけ True。学習前の val mAP は 4 本とも 0.7273（塔単独と同じ）
- 速さ: 一枚に二本で 2.9〜3.0 it/s、一 epoch 4,809 step で約 27 分。GPU の記憶量は一枚 8.8 GB（二本）
- W&B には記録しない（SPEC §1 が研究室の外への送信を push・PR・task-report に限るため。train_t1b.py は tracking を配線していない）
- run_plan.log: 第 1 波（seed 42）04:55:49〜07:09:06 JST（4 本とも rc 0）、第 2 波（seed 123）07:09:06〜09:21:58 JST（4 本とも rc 0）、第 3 波（seed 456）09:21:58 JST 起動。一本あたり約 2 時間 11〜13 分（一枚に二本、学習前の val と 4 epoch の val を含む）
- 見張りの不具合（記録のため）: 最初の Monitor の絞り込みに mawk を使ったところ、パイプの入力をまとめ読みするため行が届かなかった。python の絞り込みへ替え、作り物のログで即時に届くことを確かめてから張り直した（学習には影響なし）

## 利用者の指示による途中の test の採点（2026-12-09 10:1x JST）

- 利用者の指示: 「ここまでの結果を出して」、続けて「選定の記録を commit する前に読まない規則、無視して」
- 扱い: 選定は val だけで決まるので、終わった 8 本（seed 42・123）の選定の記録を `select_epoch.py --plan <8 本だけの計画（作業場所）>` で書き、commit・push してから test を読む（完了判定 i は保つ）。
  test の順序の規則（塔単独と全ての空の腕の後に入れ替え、w の記録の後に予測）だけを外す。`score.py` に `--order-override <理由>` を足し（既定は従来どおり）、外した理由と時刻を採点の記録に残す。予測の腕を w の記録より前に読むので、完了判定 j は満たさない（逸脱）
- 選定（8 本）: empty 42・123 は学習前（epoch −1、丸めで全 epoch 同点）、pred_noCF 42・123 は epoch 3、pred_CF 42・123 は epoch 2、shuffle 42 は epoch 1、123 は epoch 2。検出塔の凍結部の要約値は 8 本とも前後一致
- seed 456 の 4 本は終わってから同じ道具で選定を足す（8 本の行は変わらない。選定は run ごとに独立）

## 契約の修正（2026-12-09、利用者の決定）を受け取った後

- 11:3x JST に受け取った。spec.yaml の meta.amendments に日付・理由・変更点を書き、`make task-validate` → OK（0 failed）
- 受け取った時点: 交差適合ありの seed 42 の test の採点（11:29:15 開始）が走っていた。止めずに終え、「4 epoch の値」として残す（修正の前に始めた採点）。それ以後、P2L の test は延長と選び直しの push まで採点しない
- 延長の方式: 4 epoch の界面の重みには最適化（AdamW）の状態と乱数の状態が無く、train_t1b.py のデータの順序は学習の始めに seed で初期化した大域の乱数が epoch をまたいで進む。続きからでは最初から 8 epoch と同じにならないので、最初から 8 epoch で回す。学習率は一定（sched なし）で epoch の総数に依らないので、最初の 4 epoch の val は元の run と一致するはずで、一致を記録する（extend.py prefix）
- 道具: common.run_name に epoch 数（4 以外は _ep<n>）、common.primary_name（extend_decision.json から主の run を引く）、select_epoch.trigger と記録の trigger、extend.py（decide・prefix・対照）、plan.py extend（延長の run を計画に足す。最後の波が一枚に二本に満たないときは同じ設定の相方 _dup を同じ GPU に載せる）、run_plan.py（DIA_EPOCHS と mode を渡す）
- 対照: `extend.py --controls` → 最後が最良で延ばす、途中が最良で延ばさない、学習前で延ばさない、途中が最良で最後が丸めで同点なら延ばす、型の判定（一本も当たらなければ 4 epoch、一本当たれば学ぶ腕を 8 epoch、空は延ばさない）の 6 件すべて期待どおり。`select_epoch.py --controls` も 7 件とも通る
- 事故の手前（記録のため）: run_arm.sh に DIA_EPOCHS を足す変更を、第 3 波の 4 本の bash が実行中のファイルへ書いた（Python の書き込みで同じ実体を書き換え、続く sed -i で新しい実体に置き換え）。bash はスクリプトを逐次読むので、学習の後に続きを読む位置（5416 バイト目）が足した版では `python scripts/train_t1b.py ...` の前の行の途中に当たり、学習をもう一度起こして第 3 波の記録を上書きする恐れがあった。
  走っている bash が開いている実体（/proc/<pid>/fd/255、消えた inode 47732143）へ元の中身を書き戻し、4 本とも sha256 143ed578...（HEAD と同じ）、読む位置 5416 の先が `RC=$?` になったことを確かめた。経路の run_arm.sh も HEAD の中身に戻した。直した版は第 3 波が終わってから置く。第 1・2 波は書き換えの前に終わっていた
- 修正の前に始めた交差適合ありの seed 42 の test は 11:50:13 JST に終わった（rc 0）。修正の前の test の採点 9 件（塔単独と 8 本）を「4 epoch の値」として残す（scores/test/、置き場の test_preds/）。延ばした腕の主の値は延長の後に採点する。延長の判定（extend_decision.json）の後は、score.py が主でない run（置き換わった 4 epoch の run と相方）の test を拒む
- 第 3 波（seed 456）は 12:16:28 JST に 4 本とも rc 0 で終わった（test の採点が GPU から退いた後は速かった）
- 4 epoch の 12 本の選定の記録を commit・push（dafba911）。引き金: 交差適合なし 3 本（全て最後の epoch が最良）、交差適合あり 3 本（seed 42・123 は epoch 2 を選び最後の epoch が丸めで同点、seed 456 は最後の epoch が最良）。入れ替えと空は当たらない
- 延長の判定（extend.py decide）: P2L を延ばす、8 epoch、学ぶ腕（交差適合なし・あり・入れ替え）の全 seed の 9 本。空の腕は修正の (3) が名指しで延ばさない（なお空の腕の偏りは零の入力でもわずかに動き、val の差は 1e-6 程度。丸めでは全て学習前と同点）
- 計画に延長の 9 本と相方 1 本（波 6、入れ替え seed 456 の _dup、GPU0 に二本）を足した（plan.py extend）。波 4・5 は一枚に二本ずつ、波 6 は GPU0 に二本で GPU1 は空ける。起動は run_plan.py --waves 4,5,6（波 1〜3 は済み。run_arm.sh が既存の出力を拒むので波の指定が要る）

### gpu-acquire（2026-12-09 12:17:09 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-09 12:17:09 JST 〜 2026-12-09 12:17:09 JST、判定 1 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: なし
```
- 延長の第 1 回（波 4、12:17 JST 起動、一枚に二本）は、前のセッションが終わった 15:34 JST ごろに run_plan.py と 4 本の学習ごと止まった（Bash の裏の実行がセッションと一緒に終わった）。4 本とも epoch 5 まで（ckpt は epoch -1〜5）で、exit_code は無い。最適化の状態が無いので続けられない。出力は消さずに `runs/<run>.killed-1534` へ移した。epoch 0〜3 の val は小数第四位まで元の 4 epoch の run と同じだった（監視の表示）
- 利用者の決定（15:3x JST）: VRAM に余裕があるなら並行して早く終える → 一枚に五本で一度に回す（AskUserQuestion の回答）。延長の 9 本と相方 1 本（入れ替え seed 456 の _dup）を波 4 の一つにまとめ、GPU0 と GPU1 に五本ずつ（plan.py extend --per-gpu 5）。空の腕（4 epoch、一枚に二本）とは並べ方が違う。並べ方が値を動かしたかは extend.py prefix（最初の 4 epoch の val が元の run と全桁で一致するか）で確かめる
- 再発の防止: 学習は setsid nohup でセッションから切り離して起動する。利用者の指示で、落ちていないかを 10 分ごとに監視する

### gpu-acquire（2026-12-09 16:00:27 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-09 16:00:27 JST 〜 2026-12-09 16:00:27 JST、判定 1 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: なし
```

## 契約の修正 2（2026-12-09、interface の学習率の探索）を受け取った後

- 17:0x JST に受け取った。spec.yaml の meta.amendments に二件目として書き、`make task-validate` → OK（0 failed）。受け取った時点で、修正 1 の延長の 10 本（一枚に五本、16:00 起動）は epoch 0 の途中。止めずに 1 倍の 8 epoch の run として使う
- 基準の学習率: interface の重み（名前に phase を含む 135 個。P2L は phase_iface.weight と bias）は train_t1b.py の `--film-lr` の群で学ぶ（third_party/Relation-DETR/optimizer/param_dict.py の finetune_t1b）。既定値 5e-4 を run_arm.sh は渡していないので、5e-4 が 1 倍。weight decay 1e-4 と勾配の上限 0.1 は全群共通で変えない
- 水準の値（common.LR_VALUE、--film-lr にそのまま渡す文字列）: d10 5e-05、d3 0.00016666666666666666、x1 0.0005（渡さない）、x3 0.0015、x10 0.005、x30 0.015、x100 0.05。run 名は x1 以外で _lr<水準> を付ける（例 dia_P2L_pred_noCF_seed42_ep8_lrx3）
- 発散の扱い: train_t1b.py は損失が数でなくなると "[t1b] loss not finite, stop" を出して exit 1 で止まり、t1b_result.json を書かない。run_plan.py は探索の run のこの止まり方を発散として記録して続け、select_epoch.py は diverged の記録を書き、lr_select.py は同じ腕と seed の 1 倍の run の学習前の値をその水準の値にする（修正 2 の (7)）。plan.py diff は発散の記録を完了に数える
- 1 倍からの距離も同じ同点（1/3 と 3、1/10 と 10 など。|log 倍率| が等しい）は、契約の「1 倍に近い方」で決まらないので、lr_select.py は ambiguous として止め、利用者に諮る
- 起動の道具（run_arm.sh）は 10 本の bash が実行中だったので、直した版を別のファイルに書き mv で経路だけ差し替えた（経路の実体 47732136 → 47732580）。走っている 10 本は元の実体（sha256 ac02cd5b…、読む位置 5873）のまま。学習を起こさない写し（train_t1b.py の行を echo に替えたもの）で、x1・d3・x3 の run 名と --film-lr の値、知らない水準で止まることを確かめた
- 対照: `lr_select.py --controls` の 11 件（端が最良で外側を足す（上下）、同点は 1 倍に近い方、1 倍との同点は 1 倍、距離も同じ同点は ambiguous、足した外側が採られたら印、外側が採られなければ二度目は足さない、発散は学習前の値、水準の欠けは incomplete、学習率の記録が計画と一致、違う値の作り物で不一致）が全て期待どおり（b_lr_controls.json）
- 計画: 波 5（seed 42 の探索 10 本: 交差適合なし・ありの d3 x3 x10 x30 と入れ替えの d3 x3。一枚に五本）を plan.json に足した。並べ方は 1 倍の 8 epoch の run（波 4、一枚に五本）と同じ（修正 2 の (9)）。残りの固定の run（入れ替えの x10 x30、空の d3 x3 x10 x30、空の 1 倍の 8 epoch を三つの seed）と条件つきの run は、波 5 の後に足す
- 波 6（固定の残り 9 本: 入れ替えの x10 x30、空の d3 x3 x10 x30、空の 1 倍の 8 epoch の seed 42 123 456。相方 1 本で一枚に五本）を計画に足した。条件つきの run（外側の水準、採った水準の seed 123・456）は波 6 の後に lr_select.py next から足す
- 続けて起こす仕掛け（置き場の chain/ の下、setsid nohup で切り離し）: after_wave4.sh（波 4 の 10 本が全て exit 0 なら gpu-acquire の後に波 5）、after_wave5.sh（波 5 が全て exit 0 か発散なら gpu-acquire の後に波 6）。経過は runs/run_plan.log の [chain] の行

### gpu-acquire（2026-12-10 02:38:50 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-10 02:38:50 JST 〜 2026-12-10 02:38:50 JST、判定 1 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: なし
```

## 波 4（1 倍の 8 epoch、一枚に五本）の終わり（2026-12-10 02:38 JST）

- 10 本とも exit 0（GPU0 の 5 本 02:28、GPU1 の 5 本 02:38）。after_wave4.sh が gpu-acquire（待ち 0 秒、埋めていたもの・止めた常駐なし。上の追記）の後、02:38:50 に波 5 を起こした
- 監視の誤報（01:25）: 「CPU 時間が増えていない」が入れ替え seed 123・456、交差適合あり seed 456 に出た。pid が一巡し、epoch 7 の DataLoader の子（pid 380 など）が本体より小さい pid になって、監視（最小の pid を本体と見なしていた）が子を本体と取り違えた。本体（pid 4086021〜4086023）は R で CPU 時間が増えていた。監視（スクラッチの watch_alive.py）は本体を「親が同じ run のプロセスでないもの」で選ぶように直した。学習には触れていない
- 選定: select_epoch.py に --waves（計画の中の波を絞る）を足し、波 1〜4 の 22 本で selection.json を作り直した（波 5・6 は終わっていないため）
- 最初の 4 epoch の一致（修正 1 の記録）: extend.py prefix → extend_prefix_check.json。延長の 10 本（相方を含む）の学習前と epoch 0〜3 の val は、元の 4 epoch の run（一枚に二本）と全桁で一致（all_equal True、差の最大 0.0）。並べ方（一枚に二本 → 五本）は値を変えていない
- 8 epoch でもまだ当たる run（修正 1 の印。選んだ候補が学習前でなく、最後の epoch の val が丸めで同じ）: 交差適合なし seed 42（ep6 と ep7 が 0.7311 で同点）・123（ep7）・456（ep7）、交差適合あり seed 42（ep5〜7 が 0.7289 で同点）・456（ep7）、入れ替え seed 456（ep7。相方も同じ）。当たらない: 交差適合あり seed 123（ep4）、入れ替え seed 42（ep1）・123（ep2）。修正 2 により、これ以上延ばさない（採った水準の run の印は修正 2 の (8) で付ける）
- 学習率の照合（lr_select.py check-lr）: 波 1〜5 の 32 本は記録の film_lr が計画の値と一致。不一致は起動前の波 6 の 10 本（config.yaml がまだ無い）だけ。全部が終わってから取り直す
- 修正 2 により、P2L の test は採点しない（水準の選定と残りの seed の学習を終え、選定の記録を push するまで）

## 契約の修正 4（2026-12-10、W1 の探索の打ち切りと P1 の W2）を受け取った後

- 12:2x JST に受け取った。spec.yaml の meta.amendments に三件目（修正 4。修正 3 は bengio の契約の見込みの測定で本契約には無い）として書き、`make task-validate` → OK
- A（止める）: 12:25:42 に after_wave5.sh（pid 4107075。引数の完全一致を確かめて SIGTERM）を止め、波 6 を起こさないようにした。12:25:43 に波 5 の 10 本の本体（--run-name と --task-id の完全一致で特定。DataLoader の子は親が同じ run のものとして除いた）へ SIGTERM。10 本とも exit 143。run_plan.py は「波 5 に失敗がある」で止まり、after_wave4.sh も終わった。学習・起動の道具・仕掛けのプロセスが残っていないこと、GPU 2 枚が空いたことを確かめた。ほかのプロセスには触れていない
- 止めた位置: 10 本とも val は epoch 0〜6 まで済み、epoch 7 の途中（交差適合なしの 4 本と交差適合ありの d3 は 2500/4809、残りの 5 本は 1500/4809 まで表示）。出力（train.log、ckpt の epoch-1〜6、work の下の val の記録）は消していない。一覧は stopped_runs.json（波 6 の 10 本は not_started）
- plan.py diff は stopped_runs.json を読み、止めた run と起動しない run を一覧に残して完了を求めない（対照: 止めた run を一覧に入れれば差が空、計画に無い run を止めたと書いた作り物では空でない。b_plan_controls.json）

### gpu-acquire（2026-12-10 12:38:42 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-10 12:38:42 JST 〜 2026-12-10 12:38:42 JST、判定 1 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: なし
```
- B・C の準備（12:3x〜12:5x JST）: P1 の W2 の道具を足した（指定しなければ今の挙動）。run_arm.sh に DIA_TRAINABLE（既定 film。w2 は train_t1b.py --trainable w2）、DIA_DET_LR（既定 x1。d30 d10 d3 x3 を --lr に渡す。値は common.py の DET_LR_VALUE と同じ文字列）、腕 gt（$DIA_GT_DIR の gt_{train,val}.npz）。W2 の run 名は _w2_dlr<水準>（1 倍も付ける。W1 の _lr<水準> と重ならない）。run_plan.py は行の trainable と det_lr を渡す。plan.py に w2-wave、diff は selection_w2.json も完了に数える
- 正解の信号（gt_signals.py make。置き場は repo の外 signals/gt/）: 出所は metrics.frame_phase と同じ phase_manifest。列は九工程の語彙から disinfection を外した順（対の契約の dt_common.phase8() と同じ。対の契約の印の class_order は null だった）。train 9657 行（disinfection 11 行は零）、val 1515、test 4265。check: 三つの split で出所と完全一致、一フレームを書き換えた写しは一致しない、受け取った予測の val の最大の列と正解の一致率は seed 42・123・456 で 0.935・0.900・0.903（disinfection を外さない並びの読みでは 0.483・0.435・0.431）→ 並びはこの順で正しい。gt_signals.json
- W2 の対照（b_iface_controls.py --part w2、CPU）: 学ぶ重みの集合が W2 の定義（設定の transformer_dec_layers から作る）と一致（34 テンソル、1,949,139）。定義の外の decoder の重みを一つ混ぜた集合では一致しない。凍結部の要約値は定義の外を一つずらすと変わり、定義の中をずらしても変わらない。param_dict.finetune_t1b の群: interface は 5e-4、検出塔の側は水準の値とその 0.1 倍（sampling_offsets など）。w2_iface_controls.json
- 試走（12:38 JST、GPU0、dia_P1_gt_seed123_w2_dlrd10_smoke、置き場 b_runs/）: rc 0、config の lr 1e-05・film_lr 0.0005・trainable w2、学ぶ重み 1,949,139、凍結部の前後一致、GPU のメモリの最大は約 6 GB（2 秒ごとの標本）。`make gpu-acquire` は 12:38:42 に 0 秒で GPU 0,1
- 計画（回す前に置いた）: plan.json の波 7・8（seed 123 の 12 本。一枚に 3 本）。波 7 = 空・予測・正解 × d3（GPU0）と d10（GPU1）。波 8 = 空・予測・正解 × x1（GPU0）と入れ替え × x1 d3 d10（GPU1）

### gpu-acquire（2026-12-10 12:40:16 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-10 12:40:16 JST 〜 2026-12-10 12:40:16 JST、判定 1 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: なし
```
- B の W1 の test の採点（12:41〜13:25 JST、chain/score_w1a.sh。venv を有効化して起動）: 空 seed 456（epoch −1）0.5085215、入れ替え 8 epoch の seed 42（ep1）0.5085782・123（ep2）0.5087011・456（ep7）0.5086282
- 判明（13:0x〜14:0x）: 空 seed 456 は学習前（界面の重みが全て零）を選んでいるのに、test の予測が昨日の塔単独と一致しない（全 4265 枚で score が最大 0.082 違う、AP は +0.0000051）。昨日と同じ重み（sha256 一致）の入れ替え 42・123 も、昨日の test と違う（+0.0000067、+0.0000029）。切り分け: (1) val は今日も一致（score.py と同じ経路で空 seed 456 の val を評価し直すと塔単独の val の予測と完全一致。今日の W2 の 6 本の学習前の val の予測も塔単独と完全一致）。(2) 塔単独の test を診断として評価し直す（scratchpad。記録には書かない）と 0.5085214694781 で、今日の空 seed 456 と完全一致、昨日の塔単独とは不一致。(3) test の注釈・画像は 9 月・7 月から変わっていない（mtime・ctime）、道具の計算部の差分なし、ホストは 113 日再起動なし。(4) 昨日の採点の台本（test_lanes.sh）は .venv-relation-detr/bin/python を有効化せずに呼んでいた。有効化しないと PATH に ninja が無く、MS-Deform-Attn の CUDA 拡張の読み込みが失敗して PyTorch の代わりの実装に黙って切り替わる（昨日の 9 本のログ全てに "Failed to load MultiScaleDeformableAttention C++ extension"。今日の 4 本と pd_plain_val.log には無い。有効化の有無で読み込みの成否が変わることを再現した）
- 結論: 昨日の test の 9 本（塔単独、空 42・123、4 epoch の入れ替え 42・123、予測の交差適合なし 42・123、あり 42・123）は代わりの実装で計算された。学習・val・今日の test は CUDA 拡張。拡張ありの塔単独の test は 0.5085214694781（診断の値）
- 根の対処: score.py は拡張が読み込めなければ採点しない（陽性対照: 有効化しない PATH で score_test を呼ぶと拒む）。記録に ms_deform_attn_ext を書く。対の契約向けの使い方（handoff.py の USAGE の 5）も有効化してから回すと直した
- 塔単独と空 42・123 の test を拡張ありで採点し直すか（構成と seed ごとに一度の規則に当たる）を利用者に諮る。それまで w の記録と予測の腕の test は止める
- 利用者の決定（2026-12-10 13:5x JST）: 代わりの実装で計算された塔単独・空 42・空 123 の test を拡張ありで採点し直す（構成と seed ごとに一度の規則からの逸脱。利用者の決定）。昨日の 3 本の記録は消さずに scores/test_fallback/ へ移し（git mv）、予測は <store>/test_preds_fallback/ へ移した。13:54〜14:17 JST に拡張ありで採点（chain/score_w1b.sh）: 三本とも 0.5085214694781 で、予測は空 456・診断と完全一致。記録に ms_deform_attn_ext: true。順序の記録は「入れ替え（13:02）の後に塔単独と空（13:54）」になる（逸脱として報告）。代わりの実装で計算された 4 epoch の入れ替え・予測の 6 本（主ではない）は scores/test に残し、報告で代わりの実装と明記する
- w（w_record.py --arm shuffle --type P2L、14:18 JST）: test 0.0000618（入れ替え 8 epoch の三つの seed: 0.5085782、0.5087011、0.5086277）、val 0.0000678、val の全構成でまとめた w 0.0001374
- 利用者の決定（2026-12-10 14:2x JST。終わりを早める）: (1) 波を待たずに詰める（「同じ seed は同じ並べ方」を緩める。一枚に W2 は最大 5 本）、(2) これから起こす W2 の run は最初から 8 epoch で回す（4 epoch の値は epoch 3 までの候補から読む。--fixed-epochs で学習率は一定、データの順は seed で決まり、epoch の数に依らない: train_t1b.py の 399〜402 行）。計画: 波 8（4 epoch の 6 本）は起こさず stopped_runs.json に not_started と記録、同じ 6 本を 8 epoch の波 9（名前に _ep8）として計画に足した。計画の GPU で学習が 5 本未満かつ空きが 13000 MiB 以上なら、5 分おきに一本ずつ起こす（tools/run_fill.py）。波 7 は 4 epoch のまま続ける
- 14:26 JST に波 9 の 2 本を起こし（run_fill.py。GPU0 に空 x1、GPU1 に入れ替え x1）、run_plan.py --waves 7,8（pid 129500）を、引数と作業場所の完全一致で確かめて SIGTERM で止めた（波 7 の学習 6 本は続いている。止める前の一行の記録は pid の取得に失敗して何も止めておらず、run_plan.log に訂正を書いた）
- 利用者に諮った（14:3x JST）: 波 7（d3・d10、4 epoch）を止めて 8 epoch で起こし直すか。利用者の決定: そのまま続ける。引き金に当たれば、その水準を 8 epoch で回し直す。bengio の様子（読むだけ。known_hosts の md5 は前後で ce3bd548745c）: 同じ 6 本（dia_P1W2_{empty,gt,pred_noCF}_seed42、l0.333・l0.1、--epochs 4）が 12:37 JST 頃から走っている
- W1 の予測の腕の test（chain/score_w1c.sh、14:18〜14:57 JST、拡張あり、8 epoch の主の 6 本）: 交差適合なし 42（ep6）0.512051・123（ep7）0.511337・456（ep7）0.510291、あり 42（ep5）0.510099・123（ep4）0.510037・456（ep7）0.510350。order_check.py: n_scores 13、each_once・i_ok・j_ok・test_preds_match_scores が True（主でない 6 本は昨日の代わりの実装の 4 epoch の run）。W1 の test はこれで全部
- 8 epoch の run から 4 epoch の値を読む根拠（16:2x JST）: W1 の 8 epoch の run の epoch −1〜3 の val は、9 本（予測の交差適合なし・あり、入れ替え × 3 seed）とも 4 epoch の run と完全に一致（差 0.0）。学習は決定的で、--fixed-epochs の学習率は一定なので、8 epoch の run の epoch 3 までの候補は 4 epoch の run の候補と同じである
- w2.py の表: 学習の途中の run は、epoch ごとの val の予測の記録から overall mAP を計算する（終わった run の t1b_result.json の値と完全一致を確かめた: dia_P2L_pred_noCF_seed42_ep8 の epoch −1 と 2。train.log の小数第四位と照合して log_match を書く）。8 epoch の run は 4 epoch（epoch 3 までの候補）と 8 epoch の二つの読みを載せ、引き金は 4 epoch の読みだけで見る。作り物の確かめ（W1 の 8 epoch の run を W2 の行として読ませる）で、4 epoch の読みが 4 epoch の run と同じ epoch 3・0.730765 を選び、引き金に当たると出た
- 修正 4 の C の引き金（19:2x JST）: bengio の seed 42 の d3 の正解の腕が epoch 3 で最良（val 0.7316・0.7319・0.7300・0.7348、train.log の小数第四位。読むだけ）。d10 の bengio の 3 本は当たらない（どれも epoch 1 が最良）。規則（その水準の全部の腕、全部の seed を 8 epoch）により、andrew の seed 123 の d3 の空・予測・正解を 8 epoch の波 10 として計画に足した（相方なし）。根拠は w2_trigger_bengio.json。波 7 の d3 の 4 epoch の run は最後まで回す（4 epoch の読みと、波 10 の epoch 3 までとの一致の確かめに使える）
- 修正 4 の C の引き金（20:3x JST）: andrew の seed 123 の d10 の予測の腕が epoch 3 で最良（train.log の val 0.7273・0.7276・0.7304・0.7296・0.7321）。規則により seed 123 の d10 の空・予測・正解を 8 epoch の波 11 として計画に足した（相方なし）。全桁の値は run の t1b_result.json と w2.py の表で確かめる
- 終わりを早める工夫（20:3x JST）: 8 epoch の run が 12 本になり、一枚 5 本の 10 枠では 2 本が明日 7 時頃まで起きられない（見込みの終わり 明日 13:00〜17:50）。一枚 6 本にするため、20:38 以降に起こす run だけ PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True を渡す（埋める道具の環境から渡す。run_arm.sh と train_t1b.py は変えない）。計算は変わらない見込み（並べ方の違う W1 の 4 epoch と 8 epoch の run が完全一致した）。確かめ: 波 10・11（d3・d10 の 8 epoch）の epoch 0〜3 の val が、同じ設定の波 7（4 epoch、確保の設定なし）と完全に一致すること。一致しなければ設定を外す。先に起きた正解 x1（20:36）・入れ替え d10（20:37）は設定なし
- 一枚 6 本は保留（20:5x JST）: 新しく起きた run のメモリは学習の途中で増える（設定なしの run は起動直後 6.7 GB、学習を重ねた run は 8.7〜8.8 GB）。確保の設定つきの run の落ち着いた値をまだ測っていないため、埋める道具は一枚 5 本のまま（--max-per-gpu 5）。確保の設定は計算を変えない見込みなので残す（波 7 との一致で確かめる）。設定つきの run が epoch 0 の val を越えてメモリを測れたら、6 本目を足すかを決め直す。足すと一本のメモリ不足で長く回った run を巻き込みうるので、余裕が測れないうちは足さない
- 一枚 6 本は採らない（21:2x JST）: run ごとのメモリは、確保の設定なしで学習を重ねた run 8.8 GB、設定なしの起きたばかりの run 6.7→7.9 GB と増加中、設定つき 6.8 GB。GPU1 は 40 GB で余地が無く、GPU0 は 6 本目で 47 GB 前後（上限 49 GB）になる。待っている 2 本のうち 1 本しか前へ出せず、末尾（2 本目の起動 明日 6:35 頃）は変わらない。全体の律速は bengio の seed 42 の d3・d10 の 8 epoch で、andrew の seed 123 ではない。埋める道具は一枚 5 本のまま
- x1 の引き金（22:4x JST）: andrew の seed 123 の x1 の予測の腕の 4 epoch の読みで、epoch 3 が最良（train.log の val 0.7273・0.7270・0.7278・0.7261・0.7286）。修正 1 の引き金に当たる。x1 は両ホストとも初めから 8 epoch で回しているので計画は変わらない。x1 の run を epoch 3 で止める余地は無くなった。これで三つの水準すべてが 8 epoch になる
- 確保の設定の確かめで不一致（22:5x JST）: 波 10 の d3（確保の設定つき）の epoch 0 の重みが、波 7 の同じ設定（設定なし）と一致しない（空 34 個中 1 個だけ同一・最大差 0.043、予測 0 個・最大差 0.071。epoch −1 は両方とも完全一致）。val は空 0.7256 と 0.7256、予測 0.7277 と 0.7275。原因が確保の設定か、W2 の学習そのものの非決定性（W1 は界面だけを学ぶので決定的だったが、W2 は検出塔の最後の層を学ぶ）かを切り分けるため、同じ設定の試走（1 epoch・6 step）を設定なしで 2 回・ありで 1 回回し、epoch 0 の重みを比べる（出力は作業用の場所で、結果には使わない）
- 切り分けの結果（22:5x JST）: 試走の epoch 0 の重みは、設定なしどうし（A-B）でも 34 個中 5 個しか一致せず（最大差 2.1e-3）、設定つきとの差（A-C 2.6e-3、B-C 2.5e-3）と同じ大きさ。W2 の学習はそもそも非決定的で、確保の設定は原因ではない。設定は残す。W1 の「8 epoch の run の epoch 0〜3 は 4 epoch の run と完全一致」は W1 に限る。W2 の d3・d10 の主の run は 8 epoch の run（波 10・11）で、波 7 は引き金の判定に使った別の実現。記録は w2_determinism.json
- 入れ替えの腕の水準（2026-12-11 09:1x JST）: bengio の seed 42 の入れ替えの 3 水準（8 epoch）が終わった（三本とも exit_code 0）。最良は x1 学習前 0.7273、d3 学習前 0.7273、d10 epoch 1 の 0.7281。d10 が採られ、d10 は端なので、規則により外側の d30 を seed 42 で一度だけ足して選び直す（bengio が回す）。確定は d30 の後。記録は w2_level_bengio.json。空の腕も同じ向き（d10 の epoch 1 が 0.7289）だが、三つの水準が終わるまで決めない
- 操作の誤り（09:1x JST）: 記録の命令に誤って入力の無い `cat >>` が混じり、空のファイル tasks/T-2026-12-11-placeholder を作って命令が止まった。命令を止め、そのファイル（中身なし）を repo の外の作業用の場所へ移した（消していない。ほかに変えたものは無い）
- W2 の test の道具（2026-12-11 09:2x〜09:4x JST、波の学習の待ちのあいだ）: (1) w2.py level を足した。bengio の seed 42 の 8 epoch の run を読むだけで（ssh は known_hosts を変えない設定、要約値は前後で ce3bd548745c）、終わった run の t1b_result.json（丸める前の値）から腕ごとの水準を選び w2_level.json に書く。手で写した w2_level_bengio.json と同じ結論（入れ替えは d10、外側の d30 待ち）。作り物の対照 5 件（全部同点は x1、x3 と d3 の同点は利用者に諮る、など）は期待どおり。(2) common.w2_primary_name を足し、score.py が W2 の run は水準の確定した腕の主の run だけを採点し、w は空の腕（--w-from empty）に限り、正解の腕の信号を --gt-dir の gt_test.npz（hash は gt_signals.json と一致）から読むようにした。W1 の経路は変えていない。(3) 採点の経路の陽性対照（w2_scorepath_check.py。score.score_test を val で走らせ、test は読まない。作業用の置き場に書き、本物の test_preds には書かない）: 正解の腕 d3 の 4 epoch と予測の腕 x1 の 8 epoch（seed 123）で、学習中の val の予測と完全に一致（score・枠・クラスの差が零）、別の epoch の予測とは一致しない。GPU1 で数分
- 利用者の決定（2026-12-11 10:4x JST）: seed 123 の d30 の入れ替えの腕（8 epoch）を、seed 42 の d30 の結果を待たずに先回りで回す（波 12、plan.py w2-wave、回す前に push）。理由: 入れ替えの腕は seed 42 で端の d10 が採られ、外側の d30 を足して選び直す（w2_level.json）。d30 が採られれば seed 123 の d30 の run が要り、待つと終わりが約 8〜10 時間延びる。d30 が採られなければ、この run は主にせず使わない（記録は残す）。seed 456 は先回りしない（修正 4 の C「seed 456 は水準の選定の後に、四つの腕をまとめて回す」「同じ seed の四つの腕は同じホスト、同じ並べ方」。09:4x に一度提案したが、原文を読み直して取り下げた）。起こす GPU: 波 10・11 の残り 5 本が全部 GPU0 に載り、GPU1 は空いている（10:4x）。埋める道具は前回と同じ（--max-per-gpu 5 --any-gpu、PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True）
- 14:02 JST: 波 12（seed 123 の d30 の入れ替え）が終わった（exit_code 0、8 epoch とも学習前を超えず、選定は学習前）。w2.py level を回し直した（読むだけ、known_hosts の要約値は前後で一致）: 空の腕も seed 42 の三つの水準が終わり（x1 学習前 0.7273、d3 学習前 0.7273、d10 epoch 1 の 0.7289）、端の d10 が採られた。bengio は空と入れ替えの seed 42 の d30 を既に起動している（入れ替えの d30 は epoch 1 で 0.7286 と d10 の 0.7281 を上回っている途中）。予測と正解は seed 42 の d10 が未了（d3 が最良の途中: 予測 0.7308、正解 0.7344）。10:4x の利用者の決定で提案に含めた『空の腕も d10 と決まれば同じく回す』に従い、seed 123 の d30 の空の腕を波 13 として計画に足し（回す前に push）、空いた GPU1 で起こす
- 操作の誤りと直し（14:02〜14:03 JST）: 波 13 を run_fill.py --waves 13 --max-per-gpu 5 --any-gpu で起こしたところ、計画の GPU 0（d10 の予測・正解の 2 本が載り、メモリが空いていた）で起きた。GPU1 は空いており、GPU0 に 3 本目を載せると律速の d10 の 2 本が遅れるため、起きて約 20 秒（学習の step に入る前、warm-start の直後）で止めた。止めたのは本契約の run だけで、プロセス群 433190 の 6 つ全員が run_arm.sh P1 empty 123 と train_t1b.py --run-name dia_P1_empty_seed123_ep8_w2_dlrd30 であることを確かめてから SIGTERM を送った。途中の出力は消さず <store>/aborted/dia_P1_empty_seed123_ep8_w2_dlrd30__gpu0_stopped_1402 へ移した。14:03:05 に run_fill.py --waves 13 --max-per-gpu 2 --any-gpu（GPU0 の 2 本で満とみなし GPU1 へ）で起こし直し、GPU1・expandable_segments・計画どおりの引数（det_lr d30、3.3333333333333333e-06、8 epoch、空の腕は zero_ctx）を確かめた
- 17:4x JST: 利用者の決定（『今すぐ回す』）。予測と正解の腕も seed 42（bengio、読むだけ）の d10 が epoch 5 の時点で終わった x1・d3 の最良を超え（予測 0.7320 対 x1 0.7304・d3 0.7308、正解 0.7351→0.7355 対 x1 0.7335・d3 0.7344）、最良は残りの epoch で下がらないので端の d10 に確定した。seed 123 の d30 の予測・正解を波 14 として計画に足し（回す前に push）、空いている andrew の GPU0・GPU1 に 1 本ずつ起こす。seed 123 の d30 の空（波 13）は 17:26 に終わった（exit_code 0、選定は学習前）。波 13 を含めた W2 の確かめは 20 本とも合格（a8e6dc42）。並べ方: seed 123 の W2 の run は既に波ごとに一枚 1〜5 本と異なっており（W2 の学習は非決定的で、並べ方は処理量だけに効く）、ここでも一枚 1 本とする
- 18:56 JST: bengio の seed 42 の d30 の 4 本（入れ替え・空・予測・正解）が最初から回り直しているのを監視で見つけ、読むだけで確かめた。bengio の分岐の audit（cebfbdbb、d007b845）によれば、18:45 に bengio の実行者の操作の誤りで 4 本が止まり（出力は p1_w2/aborted/ へ移した）、18:46〜18:52 に 4 本とも最初から起こし直した（GPU0 に入れ替え・空、GPU1 に予測・正解）。18:25 に利用者へ『入れ替えの腕は seed 42 で d30 に確定』と伝えたのは、止まった run の途中の値（epoch 1 の 0.7286）に拠っていた。終わらなかった run は選定に使わない（w2.py level は exit_code 0 の run だけを読む）ため、この判断は取り消す。入れ替えの腕の水準は回し直しの d30 が終わるまで確定しない。見込み: 4 本とも 12/12 の 2 時前後に終わる
- 02:26 JST: bengio の seed 42 の d30 の 4 本が全部終わり（回し直しの run、exit_code 0）、w2.py level で四つの腕の水準が確定した（読むだけ、known_hosts の要約値は前後で一致）: 空 d10（d30 0.7277 < d10 0.7289）、予測 d30（0.7323 > d10 0.7320）、入れ替え d30（0.7290 > d10 0.7281）、正解 d30（0.7368 > d10 0.7355）。四つとも端の d10 から外側を一度だけ足して選び直した。seed 123 で使う run は空 d10（波 11 の後の波 10、dia_P1_empty_seed123_ep8_w2_dlrd10）、予測・正解 d30（波 14）、入れ替え d30（波 12）。seed 456: bengio の分岐の audit（45543ecf まで）に、四つの腕が確定したら bengio が seed 456 の四つの腕を自分の計画に足して回すとある。00:1x に利用者へ andrew と bengio のどちらで回すかを問い、答えが無いまま確定したので、二重に回さないよう andrew では回さない（問いで既定として示したとおり）
- 09:58 JST: bengio の seed 456 の 4 本が終わった（exit_code 0、読むだけ）。W2 の test の分担は、bengio が push した道具（p1_w2_test.py、d2b2d830 まで）で読み取れた: bengio は seed 42・456 だけを採点し（score の --seeds の既定 42,456）、w の記録は seed 123 の空の腕を andrew の分岐の scores/test/dia_P1_empty_seed123_ep8_w2_dlrd10.json から読む（w --seed123-from andrew）。00:1x に利用者へ勧めた分担（学習したホストが自分の seed を採点）と同じなので、andrew は seed 123 の 4 本だけを採点する。採点は bengio の seed 42・456 の選定の記録（p1_w2/selection_final.json）が push されてから始める（『三つの seed の学習と選定を終え、選定の記録を push するまで採点しない』）。w_record.py に --w2 を足した（空の腕の三つの seed の test。seed 42・456 は bengio の分岐の push 済みの採点を読む。出力は w2_w.json で W1 の w.json は変えない）
- 10:03 JST: bengio が seed 42・456 の選定の記録（p1_w2/selection_final.json、076b2b92）を push した。水準は andrew の w2_level.json と一致（空 1/10 倍、ほか 1/30 倍）。選んだ epoch: 空 42 ep1 0.7289・456 ep0 0.7307、予測 42 ep6 0.7323・456 ep5 0.7319、入れ替え 42 ep1 0.7290・456 ep0 0.7285、正解 42 ep5 0.7368・456 ep5 0.7355。三つの seed の学習と選定の記録の push が揃ったので、10:04:07 に seed 123 の空の腕（dia_P1_empty_seed123_ep8_w2_dlrd10、学習前）の W2 の test の採点を GPU0 で始めた（.venv-relation-detr、--selection selection_w2_ep8.json --w-from empty）。予測・入れ替え・正解の腕は w2_w.json を push してから
- 10:04:07 の一回目は採点の前に落ちた: --selection を相対の経路で渡したため、score_test が train_t1b を読み込んで cwd を third_party/Relation-DETR へ移した後に選定の記録を開けなかった（FileNotFoundError）。落ちたのは模型を作る前で、test の予測（test_preds/）も点数（scores/test/）も作られていない（ls で無いことを確かめた）。ログは score_logs/test_dia_P1_empty_seed123_ep8_w2_dlrd10.failed_relpath_1004.log に残した。10:04:25 に --selection を絶対の経路にして起こし直した（同じ run の test の採点は、この二回目が初めての実際の採点である）
- 10:12 JST: seed 123 の空の腕の W2 の test を採点した（dia_P1_empty_seed123_ep8_w2_dlrd10、選んだのは学習前 epoch −1、zero_ctx）。overall mAP 0.5085214694781、signature class の AP 0.6513439635291238、陰性対照群の AP 0.5388012605727548。三つとも検出塔単独の test（scores/test/plain.json）と浮動小数で完全に一致した（学習前は検出塔単独と同じ予測であるという陽性の確かめ）。予測は store の test_preds/ に置き、repo には点数だけを置く
- 10:2x JST: W2 の w の記録（w2_w.json）を w_record.py --w2 で書いた。空の腕の test の overall mAP: seed 42 0.5106517436131426・456 0.5100419473566731（bengio が push した採点、a1cbd2b4 で読んだ）、123 0.5085214694781（andrew）。平均 0.5097383868159718、w = 0.0010971001431095584（標本 SD）。bengio が独立に書いた w の記録（p1_w2/w.json、a350f51b。seed 123 は andrew の eb08c5df を読んだ）と三つの値・平均・w が浮動小数で完全に一致した。書いた時点で andrew の W2 の予測・入れ替え・正解の腕の test は一つも無い（記録の test_scores_present_at_write）。集計の道具 tools/w2_aggregate.py（W2_REPORT.md の様式を定める。seed 42・456 は bengio の分岐から読む）を足した。予測・入れ替え・正解の腕の採点は、この commit を push してから
- 10:14〜10:28 JST: seed 123 の予測・正解・入れ替えの腕の W2 の test を採点した（GPU0 に予測と入れ替え、GPU1 に正解。--w-from empty --w-record w2_w.json。三本とも記録に w の記録の push 済みの確かめ pushed=True が入った）。overall mAP: 予測（d30 ep3）0.508013（塔単独 −0.00051）、正解（d30 ep3）0.511250（+0.00273）、入れ替え（d30 学習前）0.5085214694781。入れ替えは学習前が選ばれ、三つの指標とも塔単独と完全に一致した（学習前の界面は信号を入れても塔単独と同じ出力）。andrew の W2 の test の採点は四本で終わり（各 run 一度）
- 10:4x JST: 完了判定の道具を W2 へ広げた。(1) order_check.py: 主の run に W2 の主の run（w2_level.json で採った水準）を足し、W2 は空以外の三つの腕を w の記録の後に求める（W1 は従来どおり予測の腕だけ）。作り物の対照に「W2 の入れ替えを w の記録より前に採点した」記録を足し、j が落ちることを示した（b_order_controls.json の pass True）。実物: 17 本、each_once True、i_ok True、j_ok True、test の予測のファイルの数と点数の数が一致。(2) plan.py diff: 完了の数え方に selection_w2_ep8.json（波 9〜14 の 8 epoch の run）を足した。計画 70 本、完了 44、止めた 10、起動しない 16、計画にあって完了しない 0、empty True。(3) W1（P2L）の集計 aggregate.py を回し、REPORT.md と aggregate.json を書いた（契約の must_have）
- 10:39 JST: bengio が seed 42・456 の W2 の test 8 本を push した（f139a882）。bengio の採点の記録（読むだけ）: 選定の記録 076b2b92（10:02:27 JST、pushed True）は空の腕の採点の開始 10:02:42 より前、w の記録 a350f51b（10:13:06 JST、pushed True）は予測・入れ替え・正解の 6 本の開始 10:13:24 より前、8 本とも ms_deform_attn_ext True。w2_aggregate.py を回し W2_REPORT.md と w2_aggregate.json を書いた（complete True）。test の overall mAP の三つの seed の平均: 塔単独 0.5085、空 0.5097、予測 0.5087、入れ替え 0.5093、正解 0.5134。差（w 0.0011 に対する読み）: 予測 − 塔単独 +0.0002（中）、予測 − 空 −0.0011（中）、予測 − 入れ替え −0.0006（中）、正解 − 塔単独 +0.0048（外（正））、正解 − 空 +0.0036（外（正））
- 10:4x JST: W1 の REPORT.md の val の表で空の腕が seed 456 だけだった（seed 42・123 の val の点数を作っていなかった）。score.py --split val で seed 42・123 の空の腕（学習前）を選定の記録の val の予測から採点し（GPU なし）、どちらも塔単独の val と同じ 0.727345・signature 0.7950748・陰性対照 0.6726632。aggregate.py を回し直した
