# audit — T-2026-12-08-task-start-defaults-gpu-hold

ホスト andrew（`SERVERNAME=andrew`、`hostname` は `Andrew`）。repo `~/slocal2/m2`。時刻は JST。
一時ファイルの置き場は scratchpad（`/tmp/claude-1000/-home-ubuntu-slocal2-m2/7295aa27-63b3-418d-b8a4-6ca4bb59c746/scratchpad/`、以下 `$S`）。

## 0. 始める（2026-12-08 17:27〜17:36）

### 0.1 読み取りだけの確認（task-start の前）

```
$ git branch --show-current
feat/remeasure-vlm-reread-joint-arms-folda
$ git --no-pager status --porcelain --untracked-files=all
(空)
$ git branch --list feat/task-start-defaults-gpu-hold ; git ls-remote --heads origin refs/heads/feat/task-start-defaults-gpu-hold
(どちらも空)
$ ls -d tasks/T-2026-12-08-task-start-defaults-gpu-hold ; cat .sync-pause
ls: cannot access ... ; cat: .sync-pause: No such file or directory
$ git fetch origin && python3 scripts/task_start_classify.py
[task-start] 分類（比較先 origin/phase0 01d7cfce）
[task-start]   追跡下の変更: 0 件 ... （全分類 0 件）
[task-start] 分類: 通す
```

前の契約 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda は PR #332（base phase0、Draft でない）が
2026-12-08 17:27:56 JST に統合済み。目印は無かった（前の契約が外していた）。

### 0.2 task-start

```
$ source .venv/bin/activate && source scripts/load_env.sh && make task-start TASK=T-2026-12-08-task-start-defaults-gpu-hold
[task-start] 分類: 通す
[task-start] 分岐を作成: feat/task-start-defaults-gpu-hold（起点 origin/phase0）
[task-start] .sync-pause を作成（報告まで終えたら make task-release TASK=T-2026-12-08-task-start-defaults-gpu-hold END=complete）
OK   T-2026-12-08-task-start-defaults-gpu-hold
[task-start] 完了。分岐 feat/task-start-defaults-gpu-hold で契約 T-2026-12-08-task-start-defaults-gpu-hold の作業を開始できます
```

目印は「作成」（この契約が置いた）。分岐の起点は `01d7cfce`（task-start の時点の `origin/phase0`）。
その直後に PR #332 の統合で `origin/phase0` は進んだ（17:3x の取得で `c9990c3a`）。進んだ分（62 ファイル）は
本契約が触るファイル（SKILL.md、task_start*、task_release、preflight_task、spec.schema、env-facts、Makefile、
safe_gpu_cleanup、関係する試験）を一つも含まない（`git diff --name-only 01d7cfce origin/phase0` を grep）。統合はしない。

### 0.3 検証（L1 + L2）

```
$ make task-validate TASK=T-2026-12-08-task-start-defaults-gpu-hold
OK   T-2026-12-08-task-start-defaults-gpu-hold
1 task(s), 0 failed      （exit 0、WARN なし）
```

### 0.4 L3 プリフライト（1 回目）— P11 で FAIL、利用者の判断で 6 本を止めた

```
$ source .venv/bin/activate && make task-preflight TASK=T-2026-12-08-task-start-defaults-gpu-hold
P11 gpu_free               FAIL GPU を占有する compute プロセスが 6 件: 3494211, 12262 MiB; 3494212, 13762 MiB; 3494210, 12762 MiB; 3494213, 11662 MiB; 3494214, 17062 MiB; 3494215, 10662 MiB
RESULT: 6 PASS / 0 WARN / 7 SKIP / 1 FAIL   （exit 2）
```

6 本の実体（読み取りだけで調べた）:

| PID | GPU | 引数 | 起動 | 実体 |
|---|---|---|---|---|
| 3494210 | 0 | `gpu_hold.py 12500` | 2026-12-08 14:07:31 | `~/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11` |
| 3494211 | 0 | `gpu_hold.py 12000` | 同 | 同 |
| 3494212 | 0 | `gpu_hold.py 13500` | 同 | 同 |
| 3494213 | 1 | `gpu_hold.py 11400` | 同 | 同 |
| 3494214 | 1 | `gpu_hold.py 16800` | 同 | 同 |
| 3494215 | 1 | `gpu_hold.py 10400` | 同 | 同 |

`gpu_hold.py` は別のセッション（`a77a44a2…`）の scratchpad に在り、`torch.empty(MiB, uint8, cuda)` を確保して
`sleep(3600)` を繰り返すだけのもの。親は init（PPID 1）。手順書「4」に従い停止して利用者に示した。

**利用者の返事（2026-12-08）:「6 本を止めてよい」。** 止める直前に、6 本それぞれの起動時刻・引数・実体が
上の表と一致することを照合し（6 件とも MATCH）、PID を指定して SIGTERM で止めた（17:35:52）。
1 秒以内に 6 本とも消え、GPU0・GPU1 とも `memory.used` は 16 MiB になった。compute プロセスは 0 件。
本契約の §6.1 は「本契約の道具が記録した常駐と Task E のプロセスのほかは止めない」と定めるため、これは逸脱である
（利用者の明示の指示による。RESULT の逸脱に書く）。

### 0.5 L3 プリフライト（2 回目）

```
P1 venv_active PASS / P6 PASS / P7 PASS / P8 PASS / P9 spec_lint PASS（規則 9 件、該当なし）/ P10 PASS
P11 gpu_free               PASS GPU を占有する compute プロセスは 0 件
SKIP: P2 cuda_ext_loaded, P3 deterministic_flags（plan.env.preflight に記載なし）, P4, P5, P13, P14（kind=impl のため対象外）, P12（解決前提の参照は無い）
RESULT: 7 PASS / 0 WARN / 7 SKIP / 0 FAIL   （exit 0）
```

## Task A — 開始状態（17:37〜）

### A.1 分岐・起点・作業ツリー

- 現在の分岐 `feat/task-start-defaults-gpu-hold`（`feat/` で始まる）。HEAD = 起点 = `01d7cfce`（`git merge-base HEAD origin/phase0` も `01d7cfce`）
- 作業ツリー: 未追跡は `tasks/T-2026-12-08-task-start-defaults-gpu-hold/` の契約だけ。追跡下の変更なし
- この作業ツリー（`/home/ubuntu/slocal2/m2`）を使う別の契約は無い: 目印の所有はこの契約。
  別の契約の分岐は別の worktree（`m2-four-andrew`、`m2-wt-sixphase`、`m2-s2fix-wt-andrewtest`）に在る

### A.2 目印

開始前に `.sync-pause` は無かった。task-start は「`.sync-pause を作成`」を出した。中身は
`task_id=T-2026-12-08-task-start-defaults-gpu-hold` と `branch=feat/task-start-defaults-gpu-hold`。

### A.3 GPU の状態（17:40:26）と計数の器の対照

```
0, GPU-06de23a6-117b-46f2-427c-002409cf5a05, 16 MiB, 49140 MiB
1, GPU-07e03d7e-7920-b988-01b6-02389e69294c, 16 MiB, 49140 MiB
compute apps: (なし)
[GPU の計算のプロセス] count=0
[陽性: 自分で起こした python PID=3581982]  3581982 -> /usr/bin/python3.12   count=1
[陰性: 存在しない PID=4194999]  count=0
```

計数の器は `$S/a/count_pids.py`（PID の並びのうち `/proc/PID/exe` が解決できるものを数える）。
**andrew の空きの GPU の `memory.used` は 16 MiB**（GPU0・GPU1 とも。17:35:53 と 17:40:26 の二回）。

### A.4 起票時の値

```
$ make task-restamp TASK=T-2026-12-08-task-start-defaults-gpu-hold
  runindex_commit: 01d7cfcee1085771b5b805dc3d0ca308dd0d76db -> 036d6a60
  counts: {index: 2668, experiments: 1347, verdicts: 2067} -> {index: 2668, experiments: 1347, verdicts: 2067}
  conventions_rev: 01d7cfcee1085771b5b805dc3d0ca308dd0d76db -> 2d946b07
  注入する節（prohibitions, issuer_cautions）のうち変わったもの: なし
```

行数は同じ。違いは記録の書き方だけ（起票者は phase0 の先頭 `01d7cfce` を書き、道具はそのファイルを最後に変えた
commit を書く。`036d6a60` と `2d946b07` はどちらも `01d7cfce` の祖先で、中身は同じ）。契約 Task A の 4 の指示どおり
`make task-restamp ... WRITE=1` で差し替え、`meta.amendments` に 1 件足した。validate をやり直して exit 0。

### A.5 試験（前の値）

```
$ CUDA_VISIBLE_DEVICES="" python -m pytest tests/ -q -p no:cacheprovider -rfE --junitxml=$S/a/pytest_before.xml
6 failed, 1019 passed, 5 skipped, 26 warnings in 32.73s   （17:38:09〜17:38:44）
```

GPU を使わないよう `CUDA_VISIBLE_DEVICES=""` で回した（§6.2。後の値も同じ条件で取る）。
失敗と収集エラーの名前の集合（6 件、収集エラー 0 件）:

```
failure	tests.test_engines::test_mmdet_trainer_eval_recipe_in_metrics
failure	tests.test_fetch_task::test_rejects_unknown_file_name
failure	tests.test_research_logger::test_log_run_idempotent
failure	tests.test_research_logger::test_run_logging_invokes_log_run_on_finally
failure	tests.test_research_logger::test_run_logging_no_double_post_on_normal_exit
failure	tests.test_research_logger::test_run_logging_swallows_exception_in_user_block
```

### A.6 手順書で利用者に問う箇所（改訂の前。phase0 `01d7cfce` の `.claude/skills/task/SKILL.md`）

「問う箇所」は、手順書が利用者の返事を待って止まる箇所（選ばせる・続けてよいかを確かめる・了承を得る・停止して報告する）。
**利用者に知らせるだけで止まらない行（119 行の外し忘れの通知、390 行の状態表示の伝達）は数えない。**

**方法 1（語の検索）**: `$S/a/ask_grep.py`（正規表現 2 本。ASK=「利用者/ユーザー」と「確かめ・尋ね・諮・選・了承・返事・
判断を待つ/求める・提示・伝え」、または「続行の可否」。STOP=「停止|止まる」）。35 行が当たった（全文 `$S/a/ask_grep_before.txt`）:
15, 17, 60, 61, 62, 68, 92, 100, 101, 106, 119, 121, 123, 135, 142, 143, 149, 156, 174, 180, 186, 221, 224, 225, 235, 236,
360, 374, 375, 376, 377, 378, 379, 380, 390。

**方法 2（通読）**: 手順の段 0〜8 を順に読み、利用者の返事を待って止まる箇所を拾った。

| ID | 箇所 | 行 | 方法 1 | 方法 2 | §1 の五件 | §2.5 |
|---|---|---|---|---|---|---|
| S1 | 分岐の重複 → 停止して伝える | 59-60 | 60 | ○ | | 残す |
| S2 | detached HEAD → 停止して伝える | 61 | 61 | ○ | | 残す |
| S3 | 汚れ（分類: 止める）→ 三択を示し返事を待つ。追跡下の変更と禁止領域は利用者の判断を待つ | 62-63, 92-100 | 17, 62, 92, 100 | ○ | **1** | 残す（§2.3 で止める分類だけ） |
| S4 | task-start の失敗 → 出力を示して停止 | 68-69 | 68 | ○ | | 残す |
| S5 | 退避したファイルを戻すか → 報告の後に確かめる | 101 | 101 | ○ | **5** | 外す |
| S6 | 実行前から在る目印 → 伝え、続けるかを確かめる | 120-121 | 121 | ○ | **4** | 外す |
| S7 | 別の契約の目印（続いている可能性）→ 確かめる | 122-123 | 123 | ○ | | 残す |
| S8 | 「1. 読む」の取り込みの失敗 → 停止して報告 | 135 | 135 | ○ | | 表に名が無い。取り込みの失敗として S4 の行に対応させる |
| S9 | L1・L2 の検証の失敗 → 停止して報告 | 142 | 142 | ○ | | 残す |
| S10 | L2 の WARN → 続行の可否を尋ねる（L2-6 は差分を示す） | 143-146 | 143 | ○ | **3** | 外す |
| S11 | 起票時の値の測り直し → 了承を得てから書く | 149-156 | 149, 156 | ○ | **3** | 外す |
| S12 | L3 の FAIL → 停止して報告（P11 の GPU の埋まりを含む） | 174 | 174 | ○ | **2** | GPU の埋まりだけ外す。ほかは残す |
| S13 | P6 の未回答 → 提示して停止 | 186 | 186 | ○ | | 残す |
| S14 | gate の `stop` / `skip` → 停止（飛ばして）報告 | 235, 237 | 235 のみ | ○ | | 表に名が無い。契約が定める停止として gate・escalate_if の行に対応させる |
| S15 | gate の `ask` → 判断を求める | 236 | 236 | ○ | | 残す |
| S16 | 終える段: 前提を満たせない・目印を外せない（PREREQ_MISSING/UNKNOWN、OWNER_UNREADABLE の実行前から、OWNER_MISMATCH の了承、POSITION_MISMATCH、RELEASE_FAILED、USAGE） | 360, 374-380 | 360, 374-380 | ○ | | 残す |

突き合わせ: 方法 2 の 16 箇所はすべて方法 1 の当たりを含む。ただし S14 の `skip`（237 行）は語を含まず方法 1 に当たらない。
方法 1 の当たりのうち箇所でないもの: 15・180（停止の語の説明）、106（分類の説明）、221・224・225（同期の一時停止）、
119・390（知らせるだけで止まらない）、17（S3 の前置き）。
**陽性対照: §1 の五件（汚れの三択、GPU、WARN と測り直し、実行前の目印、退避を戻すか）はすべて含まれる**（S3・S12・S10/S11・S6・S5）。
GPU については `context/env-facts.md` 50 行の「GPU0 を使うかは利用者に確かめる」も §1 の出所に挙がる（手順書の外）。
契約の `governance.escalate_if` は手順書に書かれていない（§2.5 は「5. 実行する」を出所に挙げる）。

### A.7 既存の全契約の L1・L2 検証（前の値）

```
$ python tools/validate_task.py --level l2 > $S/a/validate_before.txt 2>&1
193 task(s), 0 failed   （exit 0。OK 193 行、WARN 121 行、SKIP inbox.d 1 行、除外（旧様式）1 行）
```

全文は `$S/a/validate_before.txt`。比べるときは行を並べ替えた集合で比べる（WARN は標準エラーへ出て OK 行と
順が混ざるため）。

### 関門 G1 — PASS（17:45）

分岐 `feat/task-start-defaults-gpu-hold`、起点 `01d7cfce`（task-start 時の `origin/phase0`）、作業ツリーは契約の未追跡だけ、
この作業ツリーを使う別の契約なし（目印の所有はこの契約）、GPU の計算のプロセス 0 件（A.3）。

## 設計の決定（Task B〜D の前）

**B. 汚れの自動処理**

- 自動の処理は **`task_start.sh --auto`（make では `AUTO=1`）と分類器の `--auto` を付けたときだけ**行う。付けなければ今と同じ
  （既存の試験 `test_row1_tracked_change_stops`・`test_row4_…`・`test_row7_control_…`・`test_exit_codes_unchanged[dirty]` は
  旧来の止まり方を前提にしており、契約は既存の試験を変えずに通すことを求める）。手順書は常に `AUTO=1` で呼ぶ
- 分類は分類器一か所のまま。`--auto` のとき、追跡下の変更を禁止領域（`experiments/`・`data/`・`runindex/`）の下とそれ以外に分け、
  禁止領域の下・中身の違う未追跡・中身の違う無視されたものが一件でもあれば、自動の処理を一切せずに止める
- 起点に無い未追跡の無視の行は分類器が決める。行は**直近の親フォルダ単位**（`/a/b/`）。そのフォルダの下に起点の経路が在るとき
  （と最上位のファイル）はファイル単位の行（`/a/b/f`）に落とし、足した後の分類のやり直しで効いたかを確かめる（効かなければ戻して止める）。
  行の範囲に起点の経路と `tasks/<task_id>/` を含めない。取り込みの後に契約の `outputs.destination` と `contract.allow_write` が
  行の範囲に入っていないかを確かめ、入っていれば巻き戻して止める（取り込む前は契約の中身が分からないため）
- 追跡下の変更（禁止領域の外）は `git stash push`（未追跡を含めない）。印に識別子を入れ、stash の commit を控えて巻き戻しでは
  `git stash apply --index <commit>` の後に、その項目だけを落とす。無視の一覧は控えから戻す
- 行には `# task-start <task_id> …` の注釈を付ける

**C. GPU の判定と待ち**

- 判定: GPU ごとに「記録した常駐と、明示した本契約の PID（`--own-pid`）を除く計算のプロセスが一件でもある」か
  「`memory.used` − 見えている計算のプロセスの使用量の和 が閾値を超える（容器の外の使用）」なら埋まり。使用率は取得しない
- 閾値は andrew の空きの GPU の値（16 MiB）から決める（Task E で常駐ありの差も測る）
- 待ちと常駐の停止は新しい道具 `make gpu-acquire TASK=…`（必要な枚数が空くまで聞かずに待ち、空いた後に必要な枚数だけ常駐を止める）。
  待った時間・埋めていたプロセスを出力し、`tasks/<task_id>/audit.md` に追記する。preflight は環境を変えない検査なので待ちも停止も置かない
- P11 は同じ判定に合わせる（必要な枚数が「埋まりなし・常駐なし」なら PASS）。nvidia-smi の失敗の FAIL は変えない。
  手順書は P11 が GPU の埋まりで FAIL したら `gpu-acquire` へ戻る（問わない）

**検証の前の値の取り直し（advisor の指摘）**: 1 回目は契約の測り直し（WRITE=1）の最中に走っていたため、書き換えの後に
取り直した（2026-12-09 00:18〜00:21）。`193 task(s), 0 failed`、exit 0、並べ替えた行は 1 回目と一致。
**正の前の値は `$S/a/validate_before2.txt`。** 完了判定 i の比較は既存の 192 契約で行い、本契約の行は別に見る。

**D. 常駐の道具**（`scripts/gpu_hold.py`、`make gpu-hold-start / gpu-hold-stop / gpu-hold-status`）

- 対象のホストの一覧は `configs/gpu_hold.yaml`（andrew、bengio）。論理名は `m2-sync.sh` と同じ順（`SERVERNAME` → `$M2DIR/.servername` → `hostname`）
- GPU ごとに 1 プロセス。メモリを確保して眠るだけ。切り離しは `start_new_session`
- 記録は repo と同期の外（`~/.cache/m2-gpu-hold/<論理名>.json`）。PID、`/proc/PID/exe`、引数、起動時刻（`/proc/PID/stat` の starttime と boot_id）、GPU の番号と UUID
- 停止は記録と実体（exe・引数・starttime・boot_id）が一致するものだけ。止めた後にメモリの解放を確かめる
- `configs/gpu_hold.yaml` の `hosts` は**全台で共有する対象の一覧**であり、ホストごとの値ではない（Task D の 3「repo の中の一か所」）。
  同期で全台に同じものが届き、対象でないホストでは `start` が一行で何もしないと出す

### 関門 G2 — PASS（2026-12-09 00:25）

- `tests/test_task_start_auto.py` 19 件が通る。§2.3 の各行に陽性と陰性の対照を置いた。巻き戻しは無視の一覧・stash・作業ツリー・分岐・目印を
  中身で比べる。巻き戻しを空にした写し（`unauto` を `true` に差し替え）で巻き戻しの試験が落ちることを、試験の中の対照で確かめる
  （`test_rollback_without_unauto_is_detected`）
- 既存の `tests/test_task_start_classify.py`・`tests/test_task_start_pause_owner.py` は変えずに通る
- 全体: `6 failed, 1038 passed, 5 skipped`（前の値 `6 failed, 1019 passed`）。失敗の名前の集合は前の値と同じ（`$S/a/fail_set_g2.txt`）

## Task C・D — GPU の待ちと常駐の道具（試験と確認 2026-12-09 00:31〜00:42）

```
$ CUDA_VISIBLE_DEVICES="" python -m pytest tests/test_gpu_hold.py -q -p no:cacheprovider
20 passed in 9.88s
```

本物の GPU は使わない（差し替えの nvidia-smi と、torch を使わずに眠る偽の常駐）。回した後に `~/.cache/m2-gpu-hold` は無く、
`gpu_hold.py` のプロセスも残っていない。

途中で直した 2 件（どちらも試験の側の誤り）:

1. 容器の外の使用の境界。説明できない使用は `memory.used − 見えているプロセスの和` で、空きの GPU の値（andrew で 16 MiB）も含む。
   したがって境界は `outside_use_mib` そのもの（64 MiB で空き、65 MiB で埋まり）。試験が「16 + 64」で空きと仮定していた。
   andrew では、プロセスの見えない使用が 48 MiB を超えると埋まりになる（Task E で常駐ありの差も測る）
2. 差し替えの nvidia-smi は、終わったプロセスを一覧から外していたが、`memory.used` は減らしていなかった。そのため他人が去った後も説明できない使用が
   516 MiB 残り、待ちが終わらなかった（試験の時間切れ）。終わった PID の使用量を引くようにした（実物ではプロセスが終わるとメモリが解放される）

**誤りを入れた確認**（写しの上で行った。repo の本体は変えない。`$S/c/mutate.py`）:

| 入れた誤り（`scripts/gpu_hold.py`） | 落ちた試験 |
|---|---|
| M1 停止の前の照合を外す | `test_stop_refuses_forged_start_time`、`test_stop_refuses_pid_pointing_to_another_process` |
| M2 容器の外の使用を見ない | `test_outside_container_use_is_busy`、`test_start_does_not_contend_with_others` |
| M3 常駐を埋まりから除かない | `test_acquire_stops_holds_only_after_others_leave`、`test_p11_held_gpu_is_not_passed_until_stopped` |
| M4 本契約の PID を除かない | `test_own_process_only_is_free_and_counts_without_own_pid` |
| M5 待たずに終える | 待ちの 3 件（`test_acquire_waits_…`、`test_acquire_keeps_waiting_…`、`test_acquire_stops_holds_…`） |
| M6 埋まった GPU も選ぶ（他人が居る間に常駐を止める） | 待ちの 3 件（同上） |

**止める操作の箇所**（`scripts/gpu_hold.py`）は 3 か所。

- 291 行 `proc.terminate()`: その呼び出しが今起こし、確保を確かめられなかった常駐だけ
- 309 行 SIGTERM と 317 行 SIGKILL: `stop_one` の中にある。記録と実体（boot_id・starttime・exe・argv）の照合を通したものだけで、
  SIGKILL の直前にもう一度照合する
- `stop_one` を呼ぶのは `cmd_stop`（379 行）と `cmd_acquire`（461 行）だけで、どちらも記録から読んだものを渡す
- 名前や引数の部分一致で探す箇所は無い

### 関門 G3 — PASS（2026-12-09 00:42）

- Task C・D の試験 20 件が通る。陽性と陰性の対照は上の表と試験の名前のとおり
- 止める対象は、記録と実体が一致した常駐だけ（上の箇所）
- 全体の試験: `6 failed, 1058 passed, 5 skipped`（00:38:28〜00:39:15）。失敗の名前の集合は前の値と同じ（`$S/a/fail_set_g3.txt`）
- 全契約の L1・L2 検証: `193 task(s), 0 failed`、exit 0（00:39:15〜00:41:56）。並べ替えた行は `$S/a/validate_before2.txt` と同じ
  （違うのは、前の値のファイルの末尾に書いた `exit=0` の 1 行だけ）

## Task E — andrew の本物の GPU での確認（2026-12-09 00:46:30〜00:48:17、GPU0 一枚、約 2 分）

記録は `$S/e/`（e1.txt・e2_start.txt・e2_check.txt・e3_busy.txt・e3_stop.txt・acquire.log・other.log・e4_*.txt・e6.txt）。
GPU を使ったのは、本契約が起こした常駐 2 本（3798922、3800407）と、記録の無い小さなプロセス 1 本（3799308）だけである。

### E1 開始時の状態（00:46:30）

```
0, GPU-06de23a6-117b-46f2-427c-002409cf5a05, 16 MiB, 49140 MiB
1, GPU-07e03d7e-7920-b988-01b6-02389e69294c, 16 MiB, 49140 MiB
compute apps: (なし)   [GPU の計算のプロセス] count=0
判定: host andrew（SERVERNAME） / 0 free unexplained 16 / 1 free unexplained 16
記録: ~/.cache/m2-gpu-hold は無い
```

Task C の判定の順（空きを先、番号の小さい順。`gpu-acquire` と同じ）で GPU0 を選んだ。

### E2 常駐の起動（00:46:35〜00:46:36）と確認（00:46:43）

```
$ make gpu-hold-start GPUS=0
[gpu-hold] GPU0: 起動した pid 3798922（47231 MiB を確保、予備 1024 MiB、記録 /home/ubuntu/.cache/m2-gpu-hold/andrew.json）
$ make gpu-hold-status
[gpu-hold]   GPU0 常駐あり: memory.used 47518/49140 MiB、常駐 [3798922]、…
[gpu-hold]   記録 GPU0 pid 3798922（2026-12-09 00:46:36 JST）: 記録と実体が一致
nvidia-smi: GPU0 47518 MiB / compute app GPU-06de… 3798922 47494 MiB
ps: 3798922 PPID 1 PGID 3798922 SID 3798922  /proc/3798922/exe → …/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11
判定: 0 held holds [3798922] others [] unexplained 24 outside False
```

- 状態の表示と nvidia-smi に現れ、Task C の判定で埋まりに数えられない（`held`）
- **確保の実測**: 予備 1024 MiB で 47231 MiB を一つの塊で確保できた（A6000、49140 MiB）。nvidia-smi のプロセスの使用は 47494 MiB、
  GPU の `memory.used` は 47518 MiB、残りの空きは 1622 MiB
- **閾値の実測**: 説明できない使用（`memory.used − 和`）は空きで 16 MiB、常駐ありで 24 MiB、常駐と小さなプロセスで 29 MiB（E3）。
  `outside_use_mib: 64` はこれらを上回り、dlsta の容器の外の使用（99〜813 MiB、env-facts）を下回る。値は変えない

### E3 記録の無いプロセスと待ち（00:46:57〜00:47:50）

本契約が起こした記録の無いプロセス: `CUDA_VISIBLE_DEVICES=<GPU0 の UUID> .venv/bin/python $S/e/other.py 900`
（torch で 64 MiB を確保して眠り、900 秒で自分で終わる）。00:46:57 に起動し、PID 3799308、starttime 970726929。

```
nvidia-smi: GPU0 47849 MiB / 3798922 47494 MiB / 3799308 326 MiB
判定: 0 busy holds [3798922] others [(3799308, …/python3.11, 326)] unexplained 29
```

常駐が残した 1622 MiB の中に、小さなプロセス（CUDA の文脈を含めて 326 MiB）は置けた。学習が要る量（GB 単位）は置けない。

00:47:10 に待ちの道具を裏で起こした（`make gpu-acquire` と同じ引数に、間隔 10 秒を足した）:
`.venv/bin/python scripts/gpu_hold.py acquire --task T-2026-12-08-task-start-defaults-gpu-hold --gpu-ids 0 --interval 10 --audit tasks/…/audit.md`

```
[gpu-acquire] 待ち 0:00:00（開始 2026-12-09 00:47:10 JST）。必要 1 枚・空き 0 枚。埋まり: GPU0: pid 3799308 …/python3.11 326 MiB
[gpu-acquire] 待ち 0:00:10（…）  [gpu-acquire] 待ち 0:00:20（…）
（00:47:30 前後の時点で 3798922 も 3799308 も /proc/PID/exe が解決できた。待つ間は常駐を止めない）
```

待ちの最中（00:47:36）、記録の無いプロセスが生きているうちに常駐を止めた:

```
$ make gpu-hold-stop GPUS=0
[gpu-hold] GPU0: 止めた pid 3798922（解放を確かめた（GPU0 の memory.used 350 MiB））
3798922 -> （解決できない）   3799308 -> …/python3.11（starttime 970726929、起動時と同じ）
nvidia-smi: GPU0 350 MiB / 3799308 326 MiB   記録 []
```

**常駐の停止は記録の無いプロセスを止めない。** その後 00:47:44 に、PID 3799308 の starttime と引数が記録と一致することを
確かめてから `kill -TERM 3799308` で終えた（裏の命令は終了コード 144 で終わった）。待ちは次の判定で進んだ（下の道具の追記）。

### gpu-acquire（2026-12-09 00:47:50 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0（必要 1 枚）。待ち 0:00:40（40 秒、2026-12-09 00:47:10 JST 〜 2026-12-09 00:47:50 JST、判定 5 回）
[gpu-acquire] 埋めていたもの: GPU0 pid 3799308 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 326 MiB
[gpu-acquire] 止めた常駐: なし
```

- 待ちの道具の出力の全文は `$S/e/acquire.log`（待ちの状態表示 4 行、`acquire exit=0`、00:47:50 に終わった）。
  常駐は先に `gpu-hold-stop` で止めたので「止めた常駐: なし」。待ちの後に常駐を止める道筋は、差し替えの試験
  `test_acquire_stops_holds_only_after_others_leave` で確かめた（本物の GPU では確かめていない）

### E4 起動時刻を書き換えた記録で止めない・元の記録で止める（00:47:58〜00:48:11）

```
$ make gpu-hold-start GPUS=0
[gpu-hold] GPU0: 起動した pid 3800407（47231 MiB を確保、予備 1024 MiB、記録 …/andrew.json）
（記録の写しを $S/e/forged/andrew.json に作り、starttime を 970733121 → 970733122 に書き換えた。本物の記録は書き換えていない）
$ M2_GPU_HOLD_STATE_DIR=$S/e/forged .venv/bin/python scripts/gpu_hold.py stop --gpu-ids 0
[gpu-hold] GPU0: 記録と実体が一致しないので止めない pid 3800407（起動時刻が記録と違う（PID の使い回し））
3800407 -> …/python3.11（実体の starttime 970733121）、GPU0 47518 MiB、写しの記録は残る
$ make gpu-hold-stop GPUS=0
[gpu-hold] GPU0: 止めた pid 3800407（解放を確かめた（GPU0 の memory.used 16 MiB））
```

### E5 切り離し

拒まれていない。二つの常駐はどちらも PPID 1、SID は自分の PID（新しいセッション）で、起動した `make` が終わった後の
別の命令の中でも生きていた（3798922 は起動の 7 秒後の確認から 60 秒後の停止まで、3800407 は 7 秒後の確認から 13 秒後の停止まで）。このセッションが終わった後の生存は確かめていない。

### E6 終わり（00:48:17）

```
本契約が起こした PID 3798922 3799308 3800407: count=0
gpu_hold.py・other.py のプロセス: なし
0, GPU-06de…, 16 MiB, 49140 MiB / 1, GPU-07e0…, 16 MiB, 49140 MiB
compute apps: (なし)   [GPU の計算のプロセス] count=0
make gpu-hold-status: GPU0・GPU1 とも空き、常駐なし。記録 ~/.cache/m2-gpu-hold/andrew.json は holds が空
```

GPU の計算のプロセスの集合は開始時（空）と同じ。`~/.cache/m2-gpu-hold/` には記録（holds が空）と常駐のログが残る
（repo の外、同期の外。消していない）。

**状態の表示の小さな直し（E の後）**: `status` の行が「ほか GPU0: なし」と GPU の番号を二度出していたので、
「埋まり なし」に直した（`scripts/gpu_hold.py` 400 行、表示だけ）。`tests/test_gpu_hold.py` 20 件をやり直して通った。

### 関門 G4 — PASS（00:48:17）

- 常駐は自分のものとして除かれた（`held`、E2）
- ほかのプロセスは埋まりに数えられ（E3 の判定、待ちの状態表示）、常駐の停止でも止められなかった（E3、`/proc/PID/exe` と starttime）
- 起動時刻を偽った記録では止めず、元の記録で止めてメモリの解放を確かめた（E4）
- 終わった後の GPU の計算のプロセスの集合は開始時と同じ（空）で、本契約のプロセスは残っていない（E6）
- 本契約が起こしていないプロセスには触れていない

## Task F — 手順書と env-facts の改訂（2026-12-09 00:49〜00:55）

### F.1 問う箇所の数え直し（Task A の 6 と同じ二つの方法）

**方法 1（語の検索）**: `$S/a/ask_grep.py` を改訂前（`01d7cfce` の版を `git --no-pager show` で写した `$S/f/SKILL_before.md`）と
改訂後に当てた。改訂前は A.6 と同じ 35 行（`$S/a/ask_grep_before.txt` と差 0）で、§1 の五件（101・121・143・149/156・174）が出る（陽性対照）。
改訂後は 37 行（`$S/f/ask_grep_after.txt`）。当たりを §2.5 の行に対応させた:

| §2.5 の行 | 改訂後の行（方法 1 の当たり） | 方法 2（通読） |
|---|---|---|
| 分岐の重複、detached HEAD | 82、83 | ○ |
| §2.3 で従来どおり止める汚れ | 84、120、128（19 は前置き） | ○ |
| 別の契約の目印 | 155 | ○ |
| task-start の失敗、L1・L2 の検証の失敗 | 94（133・143 は task-start の中の巻き戻し）、167（取り込みの失敗。A.6 の S8 の対応）、174 | ○ |
| L3 の FAIL のうち GPU の埋まり以外、P6 の未回答 | 218（GPU の待ちの道具の失敗）、225・228（228 の前半は問わずに待ちへ戻る）、239 | ○ |
| gate の `ask`、escalate_if | 288（stop）、289（ask）、291（escalate_if。新しく足した）。290 の skip は語を含まず当たらない（A.6 と同じ） | ○ |
| 終える段の前提を満たせない、目印を外せない | 416、430、431、433〜436 | ○ |

箇所でない当たり: 15・24・233（停止の語の説明）、34（問う箇所の表）、38（聞かずに進むものの一覧）、136（分類の説明）、
274・277・278（同期の一時停止）、151・446（知らせるだけ）。

**外した五件の文言が残っていないこと**（改訂前 → 改訂後の行数）: 「続行の可否」1→0、「続けるかを確かめる」1→0、「戻すかどうか」1→0、
「了承を得てから」1→0、「ユーザーに提示してから」1→0、`ACK_SECTIONS=<` 1→0。GPU は「4. L3 プリフライト」で
P11 の `GPU の埋まり` の FAIL を問わずに待ちへ戻す例外にした。

**方法 2（通読）**: 段 0〜8 を順に読み、返事を待って止まる箇所は上の表の 7 行だけだった。段 6（報告）は送信の失敗も秘匿の検査も
問わない。最後の応答は知らせるだけ。「8. 終える」の `OWNER_UNREADABLE` の「実行前から存在」は、§2.4 の 2（記録して進む・終わりに外さない）に
合わせて「外さず、最後の応答に一行で書く（問わない）」にした（A.6 では S16 の一部として数えていたが、返事を待つ理由が無い）。

### F.2 改めた箇所（`.claude/skills/task/SKILL.md`）

- 冒頭: 問うのは表の箇所だけ。新しい節「利用者に問う箇所（これ以外で問わない）」に §2.5 の 7 行と、聞かずに進むものの一覧を置いた
- 「0. 始める」: 分類器を `--auto --task-id` で呼ぶ（読み取りだけ）。最後の行が `通す` か `自動で処理して通す` なら `make task-start … AUTO=1`。
  `[task-start] 自動:` の行を audit と最後の応答に書く（戻すかは問わない）。汚れの表を §2.3 の扱いにした。
  三択は止める分類だけに残し、移したものを戻すかは問わない。実行前から在る目印は記録して進む
- 「2. 検証する」: WARN は audit と報告に載せて進む。測り直しは了承を求めない。表示の「注入する節のうち変わったもの」が `なし` なら
  `WRITE=1`、それ以外（節の名前・比較不能）は書かずに差分を audit に残す。`ACK_SECTIONS` は使わない
  - **読み方の判断（二つの読みがある。注入した注意 14 に従い列挙する）**: 契約 Task F の 2 は「測り直しのうち、注入する節の本文が
    変わったものは書き換えずに進み」「注入しない部分の測り直しは書いて記録する」。
    - 読み 1（採った）: 「注入しない部分」は `context/conventions.md` の注入しない部分（旧手順書 146 行「変更履歴の表など、注入しない部分の
      変更では出ない」と同じ語）。注入する節が変わった測り直しは全体を書かず、注入しない部分だけが変わった測り直しは書く。
      測り直しの道具の今の振る舞い（注入する節が変わっていると `ACK_SECTIONS` が無い限り何も書かない）と一致し、道具を変えない
    - 読み 2: 「注入しない部分」は spec の値のうち `meta.created_from`（runindex_commit・件数）。注入する節が変わっても
      `conventions_rev` だけを残して `created_from` は書く。道具に `created_from` だけを書く口が無いので、足す必要がある
    - 読み 1 では、注入する節が変わった契約の `created_from` が古いまま残る（L2-8 の WARN は記録して進む）。
      どちらにするかは利用者か起票者が決める（RESULT の逸脱、`tasks/inbox.d/` に置いた）
- 「4. L3 プリフライト」: preflight の前に `make gpu-acquire TASK=<id>`（GPU を使わない契約では何もしない）。
  `[gpu-acquire] 結果:` か `GPU を使わない契約` が出なければ停止して報告する。
  P11 の FAIL の詳細が `GPU の埋まり` で始まるときだけ、問わずに待ちへ戻る
- 「5. 実行する」: `governance.escalate_if` に当たったら停止して諮る、を足した
- 「7. 禁止事項」: ほかのプロセスを止めない・GPU を初期化しない。止めてよいのは道具が記録と実体を照合した常駐だけ
- 「8. 終える」: task-release の後（完了でも中止でも）に `make gpu-hold-start`。task-release を呼ばないとき（gate の `ask` など）は起動しない。
  最後の応答に自動で処理したこと（無視の一覧・退避・目印・WARN と測り直し・GPU の待ち・抑止・常駐の起動）を一行ずつ書く

`.codex/skills/task` は `../../.claude/skills/task` へのシンボリックリンクで、`SKILL.md` は同じ中身（`cmp` で一致）。

### F.3 env-facts（`context/env-facts.md`）

- 50 行（dlsta）の「GPU0 を使うかは利用者に確かめる」を、§2.1 の規則（特別に扱わない・止めず聞かずに待つ）を指す文に置き換えた。実測の記述は残した
- 装置の節に andrew の実測を一項目足した: 空きの 16 MiB、説明できない使用 16・24・29 MiB と閾値 64 MiB の根拠、
  確保量（予備 1024 MiB で 47231 MiB、残り 1622 MiB）、記録とログの置き場、切り離しが拒まれなかったこと、bengio は未測定

### F.4 `make agent-check`

```
$ make agent-check
{"errors": [], "pager_violations": [], "status": "pass", "targets": 186, "violations": []}
```

陽性対照: 改訂後の手順書の写しで、`source .venv/bin/activate && make gpu-acquire …` を二行に分け、`--no-pager` の無い `git diff` を足すと
`status: fail`（violations 1、pager_violations 1、exit 1）。本物は `pass`。

README.md の末尾に本契約の節を足した（CLAUDE.md の求め）。

## Task G — 検証と報告（2026-12-09 00:55〜）

### G.1 既存の全契約の L1・L2 検証（Task F の後）

```
$ python tools/validate_task.py --level l2 > $S/a/validate_g.txt   （00:56:05〜00:58:46）
193 task(s), 0 failed   exit=0
```

並べ替えた行は `$S/a/validate_before2.txt`（前の値。末尾の `exit=0` の行を除く）と同じ。既存の 192 契約も本契約の行も変わっていない。

### G.2 試験（Task F の後）

```
$ CUDA_VISIBLE_DEVICES="" python -m pytest tests/ -q -p no:cacheprovider -rfE --junitxml=$S/a/pytest_g.xml   （00:55:17〜00:56:05）
6 failed, 1058 passed, 5 skipped, 26 warnings in 45.82s
```

失敗と収集エラーの名前の集合（`$S/a/fail_set_g.txt`）は A.5 の前の値（`$S/a/fail_set_before.txt`）と同じ 6 件で、収集エラーは 0 件。
通った数は 1019 → 1058（足した試験 39 件 = `tests/test_task_start_auto.py` 19 件と `tests/test_gpu_hold.py` 20 件）。

### G.3 変更の一覧と禁止領域

分岐の起点 `01d7cfce` との差（report の前の時点で 14 件）:

```
変更: .claude/skills/task/SKILL.md, Makefile, README.md, context/env-facts.md, scripts/task_start.sh,
      scripts/task_start_classify.py, tools/preflight_task.py
新規: configs/gpu_hold.yaml, scripts/gpu_hold.py, tests/test_gpu_hold.py, tests/test_task_start_auto.py,
      tasks/T-2026-12-08-task-start-defaults-gpu-hold/{SPEC.md, spec.yaml, audit.md}
```

`data/`・`experiments/`・`runindex/`・`transfer/`・`context/conventions.md`・`docs/proposals/`・既存の `tasks/*/` は含まない。

```
$ make forbidden-check TASK=T-2026-12-08-task-start-defaults-gpu-hold BASE=01d7cfce
{"base": "01d7cfce", "changed": 14, "checked": 14, ..., "status": "pass", "violations": []}   exit=0
$ make forbidden-check TASK=T-2026-12-08-task-start-defaults-gpu-hold          （起点を省く = origin/phase0 c9990c3a）
{"base": "origin/phase0", "changed": 75, ..., "status": "fail", "violations": [44 件]}   exit=2
```

起点を省いた形は、作業ツリーを**進んだ** `origin/phase0` と比べる（`git diff --name-only <base>`）。違反 44 件は
すべて `git --no-pager diff --name-only 01d7cfce origin/phase0` に含まれる経路で（44/44、それ以外 0）、起点の後に別の契約が phase0 へ入れた
`experiments/analysis/remeasure_vlm_reread_joint_arms_folda/…` などである。本契約の変更ではない。判定には分岐の起点で比べた形を使う。

**phase0 との併合の見込み**: 起点の後に phase0 で変わった本契約のファイルは README.md だけ。三つの版
（起点・本契約・phase0）を作業場所で `git merge-file` にかけて衝突 0（phase0 は 1935 行目への挿入、本契約は末尾）。

### 完了判定 k の GPU の時点の観測

本契約の計算のプロセスは Task E の 3 本（00:46:35〜00:48:11）だけである。試験と検証はすべて `CUDA_VISIBLE_DEVICES=""` で回した。
GPU の計算のプロセスを見た時点: 17:35:53（6 本を止めた直後、0 件）、17:40:26（A.3、0 件）、00:42:53（0 件）、
00:46:30（E1、0 件）、00:48:17（E6、0 件）、01:00:22（0 件、両 GPU 16 MiB）。**時点の観測であり、連続の監視はしていない。**
完了判定の「`/proc/PID/exe` で絞る」は、本契約の常駐も、他人の python も同じ実体（uv の python3.11）を指すので、本契約のものを見分けられない。
見分けには PID と起動時刻を使った（E の記録）。

### G.4 報告

`RESULT.md`（92 行）、`result.yaml`（版 3）、`resolved_refs.md`（注入する二つの節の原文）、`tasks/inbox.d/T-2026-12-08-task-start-defaults-gpu-hold.md`（4 行）。
`make task-validate TASK=…` は `1 task(s), 0 failed`。検証器の `validate_result` に、壊した写し（`positive_controls` を空、`issuer_defects` の note を短く、
`deviations` を空）を当てると、それぞれ 1 件の指摘が出る（本物は 0 件）。

### G.5 commit・PR・台帳

```
$ git commit … → df540733 feat(task-start): 契約の開始で問う箇所を減らす（…）
$ git merge-tree --write-tree --name-only HEAD origin/phase0 → exit 0（衝突なし）
$ git push -u origin feat/task-start-defaults-gpu-hold → [new branch]
$ gh pr create --base phase0 --head feat/task-start-defaults-gpu-hold … → https://github.com/takuya3h/m2/pull/336
$ gh pr view 336 --json … → {"baseRefName":"phase0","headRefName":"feat/task-start-defaults-gpu-hold","isDraft":false,"mergeable":"MERGEABLE","state":"OPEN"}
```

台帳への送り返し（`make task-report`）は、PR 番号を入れた commit の push の後に行う。

```
$ source scripts/load_env.sh && make task-report TASK=T-2026-12-08-task-start-defaults-gpu-hold   （88d3e154 の push の後）
{"task_id": "T-2026-12-08-task-start-defaults-gpu-hold", "verdict": "pass", "n_issuer_defects": 3,
 "report_sha256": "cc63733b2e6288aa3c7251ecf23873ae57827f831144eab616879c40185465f7", "report_bytes": 10191, "replaced_blocks": 0}   exit 0
```

この後に抑止を外し（`make task-release … END=complete`）、andrew で常駐を起動する（`make gpu-hold-start`）。
二つの結果は git の状態を変えた後に残せないので、版管理には入らない（最後の応答で伝える）。
