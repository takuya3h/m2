
### gpu-acquire（2026-12-31 00:18:39 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0（必要 1 枚）。待ち 0:00:00（0 秒、2026-12-31 00:18:39 JST 〜 2026-12-31 00:18:39 JST、判定 2 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: GPU0 pid 3743557（解放を確かめた（GPU0 の memory.used 16 MiB））
```

### 開始状態・手順 0〜4（2026-12-31 00:08〜00:19 JST）

- `make task-start TASK=T-2026-12-30-qwen4-answers-into-ptower AUTO=1`:
  - 分類: 通す（追跡下の変更 0、未追跡 0）。自動処理なし。
  - 分岐作成: `feat/qwen4-answers-into-ptower`（起点 `origin/phase0` = `d23652ffd14817e0310a975b92e3087285362666`）
  - `.sync-pause` を作成（`task_id=T-2026-12-30-qwen4-answers-into-ptower` / `branch=feat/qwen4-answers-into-ptower`）。`~/bin/m2-sync.sh` の `sync-pause` 対応箇所 5 件。
- `make task-validate TASK=T-2026-12-30-qwen4-answers-into-ptower`: `OK`（0 failed, 0 WARN）。
- `make task-restamp TASK=T-2026-12-30-qwen4-answers-into-ptower`: `変更なし（書き換えない）`（`runindex_commit: 036d6a60`、counts `{index: 2668, experiments: 1347, verdicts: 2067}`、`conventions_rev: 2d946b07`、注入節の変更なし）。
- `make task-preflight TASK=T-2026-12-30-qwen4-answers-into-ptower`: `7 PASS / 0 WARN / 7 SKIP / 0 FAIL`（SKIP: P2, P3, P4, P5, P12, P13, P14）。
- 環境: ホスト `andrew`（`NVIDIA RTX A6000` × 2, 各 49140 MiB, driver 595.84）、Python 3.11.16（`.venv`）、torch 2.1.2+cu118、cuDNN 8700、numpy 1.26.4、scipy 1.17.1、`/home/ubuntu/slocal2` 空き 747G。
- 開始時 `pytest -q --tb=no`: `7 failed, 1068 passed, 27 warnings`。失敗 7 件は `experiments/analysis/qwen4_answers_into_ptower/start_state.json` に記録。

### Task A（G1 通過、2026-12-31 00:56〜01:46 JST）

- 受け渡し 7 件（`phase_six_iface.py`, `phase_six_answers.py`, `qwen4_6q_full.csv`, `qwen4_6q_test.csv`, `phase_manifest/{train,val,test}.json`）すべて実在・sha256 完全一致。
- 材料（`all_gap.npz`, `cf_ptower/H1/all_gap.npz`, `cf_ptower/H2/all_gap.npz`）すべて実在・sha256 完全一致。repo の `data/processed/phase_manifest/{train,val,test}.json` も受け渡しと sha256 一致。H1/H2 の `all_gap.npz` は train+val 全 11,172 フレームを含み、`all_gap.npz` の相対順と一致（test 動画は含まない）。
- script 修正内容（`experiments/analysis/qwen4_answers_into_ptower/task_a_checks.json` に統一 diff 保存）:
  1. 経路: `OUT` を S1 配下（`/home/ubuntu/slocal2/stage2pilot_store/qwen4_answers_into_ptower/run_out`）へ変更、`CACHE`/`HALF_CACHE`/`MANIFEST`/`ANSWERS` を andrew/handoff 経路へ変更。
  2. SPEC 食い違い修正: `logit_corr` の `w_out` を `dp_model.py` の `LogitCorrection` に合わせ `bias=True`（weight/bias 零初期化）へ修正、`pick`/`pick_c` の同点判定を浮動小数誤差で `3` が勝つ不具合を直し `1/3`（および `0.001`）優先へ修正、`select`/`score` を noCF/CF 分割から 16 config 一括選択・一括採点へ統一、`videos()` に `allow_test=False` 遮断とアクセスログ（`access_log.jsonl`）を追加、`report()` に `hint_up`/`shift_up`/exact `scipy.stats.t.ppf(0.975, df)` と欠損 seed 保護を追加、`set_scope()` 先頭で `model.train()` を呼ぶよう整理。
  3. torch 2.1.2 互換書き換え: 0 件（全 5 種 + TeCNO が `use_deterministic_algorithms(True)` 下で動作）。
- 検査結果（`experiments/analysis/qwen4_answers_into_ptower/task_a_checks.json`）:
  - a: 全 hash 一致、陽性対照（1 バイト改変）で不一致検出。
  - b: `phase_six_answers.py` diff 20 行、`phase_six_iface.py` diff 445 行、同一ファイル diff 0 行。
  - c: NN 4 種 × 3 scope（12 通り）すべて学習前 `max_abs_diff == 0.0`、陽性対照（`zero=False`）は全 4 種で > 0。`branch` 追加パラメータ数 4,824（全層 bias あり、正規化なし、dropout なし）。
  - d: SPEC §2.3 例 `[0.0, 0.44, 0.44, 0.11, 0.0]` 一致、clip 境界またぎなし、shift25/50/75 は割合差 0.0・同位置フレーム 0（全 11,161 枚）、陽性対照 shift0 で同位置割合 1.0、`hint` は先頭 8 次元のみ非零（8..27 次元最大 0.0）。
  - e (smoke): `concat` W1 `empty` 差 0.0（陽性対照 `pred` 0.0103）、`film`/`branch`/`logit_corr` W1 `empty` はすべて移動。
  - 道具単体陽性対照 (g/h/j/k/l): すべて合格。

### Task B（G2 通過、2026-12-31 01:46〜02:05 JST）

- 再現性確認（`full` seed 42 を 2 回実行、`repro_check.json`）: `run1_sec=8.66s`, `run2_sec=8.01s`, `peak_alloc=302.6 MiB`, `val_abs_diff=0.0`, `max_logit_abs_diff=0.0`, epoch=5 一致。
- 並列実行の観察: GPU 0 に 6 プロセス並列は CUDA コンテキスト切替競合で 266.5s/本に遅延したため中止し、1 GPU 1 プロセスへ切替。残 20 本は 1m43s で完了。
- G2 結果（`task_b_towers.json`）:
  - `full` seed 42/123/456 の val macro Jaccard: `0.8628, 0.8404, 0.8537`（平均 `0.8523`）。記録 `0.8480` との差 `0.0043 ≤ 0.0145 (1 SD) ≤ 0.0290 (2 SD)` → **PASS**。
  - `full` 10 seed val 平均 `0.8373 ± 0.0351`。
  - `H1` 10 seed: val 平均 `0.6272`、oof 正解率平均 `0.5603`、oof mJ 平均 `0.2926`。
  - `H2` 10 seed: val 平均 `0.4822`、oof 正解率平均 `0.7488`、oof mJ 平均 `0.3817`。
  - half tower の出力動画と学習動画の重複: 全 20 本で 0 本。陽性対照（1 本混入）で 1 本を検出。

### Task C（G3 通過、2026-12-31 02:05〜03:17 JST）

- **利用者指示（逸脱記録、2026-12-31 02:22:46 JST）**: 利用者より「GPU２つとも使ってくれ」の指示あり。`make gpu-hold-stop GPUS=1` で GPU 1 の排他常駐（pid 3743600）を正規停止し、GPU 0（shard 0/2）と GPU 1（shard 1/2）の各 1 プロセス排他シャードで Task C 残りを実行（49m37s で全 16 config 完了、発散 run 0 本）。
- 全 NN run 数（S1 上）: 1,135 本（1 本あたり中央値 7.10 秒、平均 5.66 秒、範囲 0.52〜9.26 秒）。
- `empty` W1 10 seed 検証（`empty_w1_10seed.json`）: `concat_W1_noCF` は全 10 seed で tower 単独と完全一致（`max_abs_delta = 0.0`）。`film_W1_noCF`（8/10 移動、平均差 +0.0072）、`branch_W1_noCF`（6/10、+0.0077）、`branch_W1_CF`（7/10、+0.0124）、`logit_corr_W1_noCF`（4/10、+0.0021）、`logit_corr_W1_CF`（8/10、+0.0126）。
- test 未参照監査（`g3_access_audit.json`）: アクセス記録 45 件すべて `allow_test=false`、`parts=["train","val"]`、`qwen4_6q_full.csv`・`train.json`・`val.json` のみ、test 動画（04/05/07）および test フレーム参照 0 件、`S1/run_out/test/` 不在。
- GPU 状態（G4 質問直前）: GPU 0 = 16 MiB (0%)、GPU 1 = 16 MiB (0%)、compute プロセス 0 件。

### G4 利用者の回答（2026-12-31 04:37:00 JST / 2026-12-30T19:37:00Z）

G3 選択記録 commit: `717e9235db55bdfde547c2d1b0f53c650e546c25`（push 完了後に質問）。

利用者の回答（原文）:

```
進む

補足（報告に書く）: test の crop の中心を決めたものは、bengio の記録を確かめられず、不明のまま採点に進んだ。
```

### Task D・E・F（2026-12-31 04:37〜05:11 JST）

- **Task D（test 採点、GPU 0・1 の 2 並列、1m03s）**:
  - `score --all --shard 0/2` / `1/2` 完了。test 採点件数: `970` 件（16 config × 6 条件 × 10 seed = 960 ＋ tower 単独 10 seed = 10）。
  - 保存確率（`S1/run_out/test/all/*.npz`）と `handoff/phase_manifest/test.json` からの独立再計算（`task_d_recompute_check.json`）: 全 970 件で `max_mj_diff = 0.0`, `max_acc_diff = 0.0`, `max_pv_diff = 0.0`。陽性対照（1 フレーム予測反転）で `0.448334 -> 0.447299`（差 `0.001035`）の変化を確認。
  - manifest から数えた test 動画ごとの工程数: 動画 `04` = 6 工程（1,329 枚）、動画 `05` = 7 工程（1,225 枚）、動画 `07` = 7 工程（1,711 枚）、合計 4,265 枚・8 工程。
  - SPEC 5 章判定（`verdicts_all.json`・`candidates_all.json`）: **候補 0 件（なし）**、`hint が上がった` 12 件、`shift も上がった` 1 件（`concat_W1_noCF`）。`scipy.stats.t.ppf(0.975, 9)` と 4 桁丸め `2.2622` の全判定一致を確認。
- **Task E（再確認）**: 候補 0 件のため未実施（「候補なし」として記録）。
- **Task F（集計・整合チェック・pytest）**:
  - `build_report.py` により `REPORT.md`（208 行）・`test_summary_all.json`・`verdicts_all.json`・`candidates_all.json`・`end_state_check.json` を自動生成。
  - 終了時状態検証（`end_state_check.json`）: `data/`（236,179 件）・保存先既存項目・受け渡し 7 件・既存道具 3 件・`.venv` freeze hash すべて開始時と一致。repo 差分のフレーム別 CSV/npz 違反 0 件（陽性対照 CSV 1 件混入で 1 件検出）、秘匿値検出 0 件（陽性対照偽トークン 1 件混入で 1 件検出）。
  - 終了時 `pytest -q --tb=no`: `7 failed, 1068 passed, 27 warnings`（30m52s）。失敗 7 件のテスト名は開始時と完全一致。
- **PR 起票**: PR `#362`（`https://github.com/takuya3h/m2/pull/362`、`baseRefName: phase0`、`headRefName: feat/qwen4-answers-into-ptower`、`isDraft: false`、`headRefOid: 0a62a85dc7d3de783553f57c6c9d4421b245bf6e`）。
