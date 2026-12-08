# audit — T-2026-12-08-offline-redo-aux-arms-bengio

時刻は JST。ホストは bengio（`hostname` = Bengio）。repo は /home/ubuntu/slocal2/m2。
`$S` = /home/ubuntu/slocal2/stage2pilot_store、`$O` = `$S/offline_redo_aux_arms`、`$OUT` = experiments/analysis/offline_redo_aux_arms。

## 0. 始める前（/task の「0. 始める」）

### 0.1 状態（2026-12-08 07:35 頃）

- 分岐 `feat/remeasure-w1-arms-bengio`（HEAD = origin/phase0 01d7cfce、commit なし、遠隔の分岐なし）。`feat/offline-redo-aux-arms-bengio` は手元にも遠隔にも無し。`tasks/<本契約>` の履歴なし
- `.sync-pause` = `task_id=T-2026-12-08-remeasure-w1-arms-bengio` / `branch=feat/remeasure-w1-arms-bengio`（21:37 UTC 作成）
- 分類器 `scripts/task_start_classify.py`: `分類: 止める`。未追跡・起点に無い 18 件（取り下げた契約 remeasure-w1-arms-bengio の出力 14 件〔experiments/ の下〕と契約の記録 4 件〔tasks/ の下〕）
- 取り下げた契約の audit（読むだけ）: 07:23 JST に利用者の指示「一旦学習停止して」で学習を止めていた。学習の処理 0 件、GPU の compute 0 件

### 0.2 利用者の選択と操作

1. 利用者の選択「1」（禁止領域に属さない未追跡を repo の外へ退避し task-start を一度だけやり直す）。退避の前に、移すと同期が他の台へ削除として伝えうることを示した
   - 退避先 `~/m2-evacuated/T-2026-12-08-offline-redo-aux-arms-bengio/`（経路の階層を保つ）。`MANIFEST.sha256` と `README.txt`（戻し方）を同じ場所に置いた
   - 退避した 4 件と sha256（移す前と後で一致）:

         3221e7bb4b02e3cd5b6b1bb6f0070dfa83ebc4977681412af1170badc60437fc  tasks/T-2026-12-08-remeasure-w1-arms-bengio/SPEC.md
         1a65ef3828d669fe069bb6864ca07814e22023f3ec329f085ca57e20fb2054d8  tasks/T-2026-12-08-remeasure-w1-arms-bengio/audit.md
         9d7d8c5eed399ffa47307e7effb3927d3107ef9dbf82d47ac65e5575c4b86bdf  tasks/T-2026-12-08-remeasure-w1-arms-bengio/spec.yaml
         98637f0681171c7de7a82f135221705d8d017d2f44c5946da01755e214049331  tasks/inbox.d/T-2026-12-08-remeasure-w1-arms-bengio.md

   - 空になったフォルダ `tasks/T-2026-12-08-remeasure-w1-arms-bengio/` は残した
   - task-start（一度だけ）: `分類: 止める`（禁止領域の 14 件が残る）。`[task-start] 完了。` なし。巻き戻し済み（分岐・契約のフォルダは作られず、目印は元のまま）
2. 利用者の指示「とにかく進めて」で、道具が認める二つの操作をした
   - 分類で「phase0 に無い」と出た 2 つのフォルダを `.git/info/exclude` に親フォルダ単位で足した（phase0 はこの 2 つの下を追跡していない: `git ls-tree -r origin/phase0 -- <2 つ>` が 0 件）:
     `experiments/analysis/remeasure_w1_arms_bengio/`、`experiments/analysis/remeasure_vlm_reread_joint_arms_folda/tools/`。分類が `通す` に変わった
   - 取り下げた契約の目印を道具で外し、同じ命令で task-start を続けた:

         make task-release TASK=T-2026-12-08-remeasure-w1-arms-bengio END=abort REASON="…"
         task-release: RELEASED task=T-2026-12-08-remeasure-w1-arms-bengio end=abort method=removed … — 目印が存在しないことを確かめた
         make task-start TASK=T-2026-12-08-offline-redo-aux-arms-bengio
         [task-start] 分類: 通す / 分岐を作成: feat/offline-redo-aux-arms-bengio（起点 origin/phase0）
         [task-start] .sync-pause を作成 / 契約を取り込みます … OK / [task-start] 完了。

   - 目印の記録: **「作成」**（本契約の所有）。`grep -c sync-pause ~/bin/m2-sync.sh` = 5（対応済み）
   - 本書 SPEC §0 の 4 に「remeasure-w1-arms-bengio は取り下げ、本契約に替える」とある（目印を外したのは本文を読む前。決定と合っていた）。
     SPEC §2「取り下げた契約の跡には触らない」に対し、退避と無視の一覧への追記は本文を読む前に行った（逸脱として RESULT に書く）
   - 取り下げた契約の跡の在否（触っていない）: 分岐 `feat/remeasure-w1-arms-bengio`（手元に在る、commit なし）、`experiments/analysis/remeasure_w1_arms_bengio/` の 13 件と
     `remeasure_vlm_reread_joint_arms_folda/tools/rr_common.py`（未追跡、無視の一覧で隠した）、`$S/remeasure_w1_arms_bengio/`（在る、読んでいない）

## 1. 検証とプリフライト

- `make task-validate`: OK（WARN なし）
- `make task-restamp`（表示だけ）: runindex_commit 036d6a60 → 036d6a60、counts 同じ、conventions_rev 2d946b07 → 2d946b07、注入する節の変化なし → 書き換えない
- `make task-preflight`（1 回目）: P6 decisions_answered FAIL（未回答 1 件）。利用者に選択式で示し、回答「止めてよい」（07:43 JST、GPU 2 枚とも 39/37 MiB、compute 0 件）。
  spec.yaml の `governance.decisions_required` を空にし `meta.amendments` に記録
- `make task-preflight`（2 回目）: 7 PASS / 0 WARN / 7 SKIP / 0 FAIL。SKIP: P2 cuda_ext_loaded・P3 deterministic_flags（plan.env.preflight に記載なし）、
  P4・P5・P13・P14（kind=analysis のため対象外）、P12（解決前提の参照なし）

## 2. Task A（開始状態と集合）— `$OUT/a_state.json`

命令: `python $OUT/tools/a_state.py start --pytest $OUT/a_pytest_start.txt --out $OUT/a_state.json`

- 分岐 feat/offline-redo-aux-arms-bengio、HEAD = merge-base(origin/phase0) = 01d7cfce
- 未追跡（記録の時点）: 本契約の spec・SPEC と `$OUT` の道具。`scripts/stage2pilot/dp_train.py` の変更（Task B の実装）は記録より先に入れた（順序の逸脱）
- compute プロセス: 0 件（陽性対照: 存在しない GPU 番号 99 で絞ると 0 件）
- GPU: 2 × RTX A6000（49,140 MiB）、電力の上限 220 W（最大 300 W）
- `$S` の空き: 831 GB（7.3 TB 中 89% 使用）
- 試験（`PYTHONPATH=src python -m pytest -q -p no:cacheprovider -rf`、`$OUT/a_pytest_start.txt`）: 11 failed・1019 passed。失敗の名前:
  test_check_spec::test_teacher_detection_rate、test_engines::test_mmdet_trainer_eval_recipe_in_metrics、test_fetch_task::test_rejects_unknown_file_name、
  test_research_logger の 4 件、test_stage1_ptower_heads::test_existing_candidates_match_baseline[A・B・C・linear]
- 既存の仮想環境の要約値（`uv pip freeze` の sha256 と lib の (経路, 大きさ, mtime) の digest）: `.venv` adb6ab88…（34,290 files）、`.venv-relation-detr` c1582899…（21,259 files）。全桁は a_state.json
- 集合（command.sh の `--task-id` と `--exp-prefix` の完全一致）: 群 1 = 6、群 2 = 63、群 3 = 147、群 4 = 36（SPEC と一致）。存在しない `--task-id` で全群 0 件
- 受け取り手: 既定（確定の工程塔の時間ヘッド）`0d76d446…` が bengio に在る。TO42 は bengio に無かった → andrew から写した（下）

### 2.1 andrew から写したもの（SPEC §2・§3.2）

接続は `ssh -o BatchMode=yes -o StrictHostKeyChecking=yes`（rsync も同じ）。`~/.ssh/known_hosts` の sha256 は前後で 179b5d2a…（変化なし）。andrew では読むだけ。

| andrew の元 | bengio の写し | 照合 |
|---|---|---|
| `$S/reclass1_offline_ptower_folda/ptower_compare/runs/phase1/ptower_cmp_002_…_TO_seed42/`（9 files） | `$O/inputs/to42/<同名>/` | 9/9 一致。best.pth = f618795e… |
| `$S/vlm_caption_signal_pilot/signals/`（vec_* 12 files） | `$O/inputs/vlm_caption_signal_pilot/signals/` | 12/12 一致 |
| `$S/grasp_hand_graph_t2p/graph/`（実体 18、symlink 18） | `$O/inputs/grasp_hand_graph_t2p/graph/` | 実体 18/18 一致 |
| symlink の指す先 `$S/grasp_hand_graph/graph/` の 14 files（andrew では実体） | `$O/inputs/grasp_hand_graph/graph/` | 14/14 一致 |

- 写しの symlink 18 件は andrew の絶対経路（`$S/grasp_hand_graph/graph/…`）を指し bengio では切れていた。写しの中だけで指す先を `$O/inputs/grasp_hand_graph/graph/<同名>` に付け替えた（元の対応は `$OUT/a_graph_links_original.tsv`）
- **群 2 の D3-L2（21 本）は省く**: 元の run が読んだ `tok_{ko,otsu,hei}[_shuffle]_{train,val}.npz` が andrew の置き場に無い（`find $S /home/ubuntu/slocal2 -maxdepth 5 -name tok_ko_train.npz` が 0 件）。
  SPEC §2 が写し元に認めるのは andrew だけ。群 2 の D1-L2・D2 の 42 本は vec_* で回せるので、群ごとではなく D3-L2 の腕だけを省いた（判断。RESULT の逸脱に書く）
- 材料の照合（`a_state.json` の materials）: 省いた 21 本を除く全 run の config.yaml に記録された信号のファイルが bengio で読め、sha256 が記録と一致（不足 0、不一致 0）

### 2.2 G1

集合の件数が SPEC と一致、TO42 が bengio で読める（写して要約値一致）、各群の材料が読める（群 2 の D3-L2 は §2 の規則で省く一覧）→ **通過**。
G1 の文言は「各群の材料が読める（または用意できる）」で省く場合を書いていないが、SPEC §2・§8 Task A は「写せない群は省き…停止しない」「省く一覧に入れる。G1」と定める（起票者の誤りとして RESULT に書く）。

## 3. Task B（口と対照）

### 3.1 実装（`scripts/stage2pilot/dp_train.py`、足す形）

- `--head-ckpt PATH`（受け取り手の checkpoint、`state["model"]`）と `--head-offline`（`TeCNO(**C.PT_ARCH, causal=False)` で組む）を train と identity に足した。
  渡さなければ `load_receiver_head` は従来どおり `C.load_ptower_head` を呼ぶ
- config の `receiver.head`・`head_sha256` は実際に読んだ checkpoint を書く（既定では従来と同じ値）。差し替えたときだけ
  `receiver.{head_ckpt_arg, head_offline, temporal}` を足し、notes に一行足す
- `eval_recipe.test_cfg.inference_protocol` は `--head-offline` のとき `offline`、それ以外は従来どおり `online_causal`（SPEC §4 の罠）
- 型（GA・D1-L2・D2・GR・D1-L1・D3-L2）によらず、受け取り手は `setup_common` の一か所で読むので同じ口で効く（e で全型を確かめた）
- 本契約の run の引数（`$OUT/tools/oa_common.py` の `new_argv`）: 元の command.sh の引数から `--task-id`・`--exp-prefix`・`--ckpt-dir` を外して
  `--task-id <本契約> --exp-prefix offredo_<元の接頭辞> --ckpt-dir $O/dp_ckpt --head-ckpt <TO42 の写し> --head-offline` を足す。
  `--vlm-dir`・`--gr-dir` は bengio の写し（§2.1）へ読み替える（値は g で記録と一致を確かめた）。群 1 の元の引数には `--ckpt-dir` が無く、
  既定の置き場は `$S/<task-id>/dp_ckpt`（§2 の書いてよい場所の外）になるため、全群で `--ckpt-dir` を足した

### 3.2 b: 既定（因果）の道 — `$OUT/b_default.json`

命令: `source .venv/bin/activate && source scripts/load_env.sh && WANDB_MODE=offline python $OUT/tools/b_controls.py default --out $OUT/b_default.json`
（4 本を同時に、GPU 0・1 に 2 本ずつ。接頭辞は `offredo_b_<元>`）

| 群 | 元の run | 本契約の run | 6 工程・7 工程・frame acc | 元の時間（秒） | bengio（秒） | 比 |
|---|---|---|---|---|---|---|
| 1 | grasparms_dp_001_GA-noflag_empty_ep4_seed42 | offredo_b_grasparms_dp_001_… | 全桁一致 | 11.9 | 6.1 | 0.510 |
| 2 | vlm_caption_signal_pilot_dp_W1_001_D2_vlm_ko_ep16_seed42 | offredo_b_vlm_…_W1_001_… | 全桁一致 | 35.3 | 34.1 | 0.967 |
| 3 | grasp_hand_graph_t2p_gr_002_GR-W1-N10-L1_DGH-noCF_ep16_seed42 | offredo_b_grasp_hand_graph_t2p_gr_001_… | 全桁一致 | 53.5 | 11.1 | 0.207 |
| 4 | grasp_hand_graph_t2p_tp_W1_001_D1-L1_pred_noCF_ep16_seed42 | offredo_b_grasp_hand_graph_t2p_tp_W1_001_… | 全桁一致 | 12.7 | 31.8 | 2.501 |

- 時間は metrics.json の `elapsed_seconds`（学習の部分）。4 本とも rc 0、記録の規約は `online_causal`（既定の挙動が変わっていない）
- 陽性対照: 元の値を 1e-6 ずらした写しと比べると 4 群 × 3 指標すべて不一致になる（`positive_control_shifted_1e-6_equal` が全て false）

### 3.3 c・d: 受け取り手 — `$OUT/b_head.json`

命令: `CUDA_VISIBLE_DEVICES=0 PYTHONPATH=src python $OUT/tools/b_controls.py head --out $OUT/b_head.json`

- c: TO42 単独（dp_train の `load_receiver_head` で `--head-ckpt <写し> --head-offline` と同じ読み方）の val の 7 工程 0.8478524308761849 =
  ptower_compare.json の TO_42 と全桁一致。frame accuracy も一致。工程別 9 値が TO42 の run の per_class_ap.json と全て一致
- c の陽性対照: TO42 の重みを因果の形で読むと 0.5482413576576443（外れる）。確定の工程塔の重み（既定の道）で同じ評価をすると 0.7762185528074379
- d: val の動画 09（T = 518）、t0 = 259。特徴に N(0,1) の雑音を足す。t0 の出力の最大の差:

| 受け取り手 | t0 より後だけを変える | t0 より前だけを変える |
|---|---|---|
| offline（TO42） | 0.1241 | 0.1251 |
| 因果（既定の確定の工程塔） | 0.0 | 0.2954 |
| 因果の形で読んだ TO42 | 0.0 | 0.3488 |

### 3.4 e・f・g: 全腕 — `$OUT/b_arms.json`

命令: `CUDA_VISIBLE_DEVICES=1 PYTHONPATH=src python $OUT/tools/b_controls.py arms --out $OUT/b_arms.json`（53 秒）

- 対象: 省いた 21 本を除く 231 run、腕の組（群・型・腕・N・L・inst_variant）81 個
- e: 零で初期化した interface を足した学習前の出力と TO42 単独の出力の差の最大が、81 組すべてで 0.0。
  零初期化の層（`iface_last_params`）を N(0, 0.05²)（seed 1234）にすると、入力のある 72 組すべてで変わる。
  入力が全部 0 の 9 組: GA empty 0.0、D1-L2 empty（群 2・4）0.0、D1-L1 empty 0.0、D3-L2 empty（群 4、uq）0.0、
  D2 empty（群 2）0.1051・（群 4）0.1486、GR empty（N10L1・N30L2）0.1004（FiLM とグラフの界面は入力が 0 でも bias で出力が変わる）
- f: 231 run すべてで、学ぶパラメータの名前の集合が元の run の記録（W2・W3 は scope_check、W1 は optim_groups か trainable）と一致。
  数（要素数）は記録のある 225 run で一致（群 1 の 6 run は記録が名前だけ）。陽性対照: 名前を一つ外した写しは 231 run すべてで不一致
- g: 231 run すべてで、dp_train の Signals が本契約の引数で開く train・val の信号の sha256 の並びが、元の run の config の記録と一致。
  陽性対照: 1 バイト変えた写し（`$O/b_arms_scratch/`、確かめた後に消した）の sha256 は元と違う

### 3.5 G2

b〜g の対照が両方向で働いた → **通過**。

## 4. Task C（腕の学習）— `$O/plan/`（events.jsonl・runs.jsonl・plan.json・logs/）

命令: `source scripts/load_env.sh && export WANDB_MODE=offline && python $OUT/tools/run_plan.py --b-default $OUT/b_default.json`（裏で実行。8 枠 = GPU 0・1 × 4）

- t0 2026-12-08 07:58:45 JST、上限 08:58:45。群の判定（見込み = b の時間の比 × 元の分 / 8）と結果:

| 群 | 判定の時刻 | 比 | 見込み（分） | 本数 | 並べ終えた時刻 | 壁時計（分） | 元（分） |
|---|---|---|---|---|---|---|---|
| 1 | 07:58:45 | 0.510 | 0.55 | 6 | 07:58:45 | 0.37 | 8.7 |
| 2 | 07:58:45 | 0.967 | 5.53 | 42 | 08:03:21 | 5.67 | 45.8 |
| 3 | 08:03:21 | 0.207 | 3.50 | 147 | 08:22:19 | 20.04 | 135.0 |
| 4 | 08:22:19 | 2.501 | 9.44 | 36 | 08:27:03 | 5.53 | 30.2 |

- 完了 08:27:51（t0 から 29.1 分）。231/231 本が rc 0、失敗 0、飛ばした群 0。回し直しは無い
- 完了した run はすべて評価の手順 `offline`、学習前の 7 工程が 0.8478524308761849（TO42 単独と同じ）

## 5. Task D・E（集計と報告）

- 集計: `PYTHONPATH=src python $OUT/tools/aggregate.py --out $OUT/aggregate.json --report $OUT/REPORT.md`（17 秒）、
  要約: `python $OUT/tools/summarize.py --agg $OUT/aggregate.json --out $OUT/summary.md`
- h: 群 1 6/6、群 2 42/42（省いた 21 本）、群 3 147/147、群 4 36/36。陽性対照: 存在しない名前で 0 件、一件外すと差 1
- i: val の確率から測り直した 1812 個が記録と全て一致。1e-6 ずらすと全て不一致
- g（学習後）: 231/231 で信号の sha256 の並びが元と一致
- j: 通した動画は 01〜03・06・08〜15。test（04・05・07）との共通 0 件、04 を混ぜると 1 件
- k: `python $OUT/tools/a_state.py snapshot --out $OUT/k_snapshot_end.json` を始めの記録と比べ、24 項目のうち 23 が一致。
  違う 1 項目は `store_existing`。`find $S -path $S/offline_redo_aux_arms -prune -o -newer $OUT/a_state.json -print` で変わったのは
  `T-2026-11-06-grasp-pilot-d-rerun/logs/gpu_watch.csv` だけで、書いているのは 2026-11-06 から動く
  `bash experiments/analysis/grasp_pilot_d_rerun/taskD/gpu_watch.sh`（pid 1505649、本契約の処理ではない）。
  pytest は終わりも 11 failed / 1019 passed で失敗の名前は始めと同じ（`$OUT/k_pytest_end.txt`）
- `make forbidden-check TASK=T-2026-12-08-offline-redo-aux-arms-bengio`: pass（changed 2859、permitted 2852、違反 0）。
  TASK を付けないと本契約のファイルが違反に出て fail（陽性対照）
