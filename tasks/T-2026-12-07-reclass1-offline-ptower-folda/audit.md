# audit — T-2026-12-07-reclass1-offline-ptower-folda

命令と出力の記録。時刻は JST。ホストは andrew（`hostname` = Andrew）。repo は `/home/ubuntu/slocal2/m2`。
RESULT.md はこのファイルを行番号で指す。

## 0. 開始（「0. 始める」から preflight まで）

### 0-1 開始前の状態（2026-12-07 15:43 頃）

    $ git branch --show-current                                → feat/vlm-caption-signal-pilot
    $ git status --porcelain --untracked-files=all | wc -l     → 461
    $ git branch --list feat/reclass1-offline-ptower-folda     → （空）
    $ git ls-remote --heads origin refs/heads/feat/reclass1-offline-ptower-folda → （空）
    $ git log --all --oneline -1 -- tasks/T-2026-12-07-reclass1-offline-ptower-folda → （空）
    $ cat .sync-pause
    task_id=T-2026-11-26-vlm-caption-signal-pilot
    branch=feat/vlm-caption-signal-pilot

- 居た分岐は別の契約（T-2026-11-26-vlm-caption-signal-pilot）のもの。手元の分岐は遠隔より 6 commit 遅れ、その契約は PR 323 で
  phase0 に統合済み（`git merge-base --is-ancestor origin/feat/vlm-caption-signal-pilot origin/phase0` → yes）
- `.sync-pause` はその vlm 契約の目印。本契約の task-start は「実行前から存在するため触れません」と出し、目印を作っていない（0-4）

### 0-2 汚れの分類と退避（利用者の選択「1 で退避して進める」「A で進める」）

    $ git fetch origin && python3 scripts/task_start_classify.py
    [task-start] 分類（比較先 origin/phase0 8f3c0aac）
    [task-start]   追跡下の変更: 0 件
    [task-start]   未追跡・起点に在り中身が同じ: 450 件（通す）
    [task-start]   未追跡・起点に在り中身が違う: 5 件
    [task-start]   未追跡・起点に無い: 6 件
    [task-start]   止めた理由 [未追跡・起点に在り中身が違う] experiments/analysis/vlm_caption_signal_pilot/tools/run_v2t_one.sh
    [task-start]   止めた理由 [未追跡・起点に在り中身が違う] tasks/T-2026-11-26-vlm-caption-signal-pilot/{RESULT.md,SPEC.md,audit.md,spec.yaml}
    [task-start]   止めた理由 [未追跡・起点に無い] experiments/phase1/vlm_caption_signal_pilot_*/.run.lock × 6（いずれも 0 byte、2026-11-28〜29 作成）
    [task-start] 分類: 止める

中身が違う 5 件は、どれも手元が phase0 より古い版だった（例: spec.yaml は ilya への amendment を持たない）。

退避先は `~/m2-evacuated/T-2026-12-07-reclass1-offline-ptower-folda/`（経路の階層を保つ）。

| 経路 | 禁止領域 | 扱い | sha256（扱う前） |
|---|---|---|---|
| tasks/T-2026-11-26-vlm-caption-signal-pilot/RESULT.md | 外 | 移した | 退避先の `sha256_before_move.txt` |
| tasks/T-2026-11-26-vlm-caption-signal-pilot/SPEC.md | 外 | 移した | 同上 |
| tasks/T-2026-11-26-vlm-caption-signal-pilot/audit.md | 外 | 移した | 同上 |
| tasks/T-2026-11-26-vlm-caption-signal-pilot/spec.yaml | 外 | 移した | 同上 |
| experiments/analysis/vlm_caption_signal_pilot/tools/run_v2t_one.sh | 内 | 旧版を退避先へ**写し**、phase0 の版で上書き | 45071184…ee6b（旧版）→ aac40ac4…cf82（= `git show origin/phase0:<経路>`） |
| experiments/phase1/vlm_caption_signal_pilot_*/.run.lock × 6 | 内 | 動かさず `.git/info/exclude` に 6 行足した（分類で「起点に無い」と出た経路だけ） | 0 byte |

    $ (cd ~/m2-evacuated/T-2026-12-07-reclass1-offline-ptower-folda && sha256sum -c sha256_before_move.txt)  → 4 件とも OK
    $ python3 scripts/task_start_classify.py   → 未追跡・起点に在り中身が同じ 451 件、ほか 0 件、分類: 通す

戻すかどうかは、報告の後に利用者へ確かめる。

### 0-3 task-start の失敗と原因（実行権のずれ）

    $ source .venv/bin/activate && source scripts/load_env.sh && make task-start TASK=T-2026-12-07-reclass1-offline-ptower-folda
    [task-start] 分類: 通す
    [task-start] 分岐を作成: feat/reclass1-offline-ptower-folda（起点 origin/phase0）
    error: Your local changes to the following files would be overwritten by checkout:
    	experiments/analysis/vlm_caption_signal_pilot/tools/auto_w3_andrew.sh
    	experiments/analysis/vlm_caption_signal_pilot/tools/run_v2t_one_andrew.sh
    [task-start] 分岐を作成できませんでした: feat/reclass1-offline-ptower-folda      （make の rc 2）

- 失敗の後: 分岐は feat/vlm-caption-signal-pilot のまま、新しい分岐なし、索引の変更なし、目印は不変
- 原因: 2 件は中身が phase0 と同じ（`git hash-object` が phase0 の blob e5cb2810… と 9e3bc999… に一致）だが、手元が 755、
  phase0 の記録が 100644。分類器（`scripts/task_start_classify.py` の `same_content`）は中身だけを比べる。task-start は
  通した経路を `git add -f` で索引へ載せてから切り替える（`scripts/task_start.sh:178`）ため、索引に 100755 が入り、起点の
  100644 と食い違って git が切り替えを拒む
- 隔離した repo（scratchpad）で同じ手順（未追跡の同じ中身を add -f してから checkout -b）を組んだ: 755 で同じエラー（exit 1）、
  644 で切り替え成功（exit 0）。手元の未追跡 451 件のうち実行権が phase0 の記録とずれるのはこの 2 件だけ
- 利用者の選択「644 にして再実行」: `chmod 644` の 2 件（中身は不変）

### 0-4 task-start の成功

    $ chmod 644 experiments/analysis/vlm_caption_signal_pilot/tools/{auto_w3_andrew.sh,run_v2t_one_andrew.sh}
    $ source .venv/bin/activate && source scripts/load_env.sh && make task-start TASK=T-2026-12-07-reclass1-offline-ptower-folda
    [task-start] 分類: 通す
    [task-start] 分岐を作成: feat/reclass1-offline-ptower-folda（起点 origin/phase0）
    [task-start] .sync-pause は実行前から存在するため触れません
    OK   T-2026-12-07-reclass1-offline-ptower-folda
    WARN [L2-6] conventions.md が 4e67202c 以降に変更されています。差分を確認してください
    [task-start] 完了。分岐 feat/reclass1-offline-ptower-folda で契約 T-2026-12-07-reclass1-offline-ptower-folda の作業を開始できます

目印は vlm 契約のまま。抑止は目印の在否だけを見るので、本契約の作業中も自動同期は止まっている（利用者に説明し、続けることに同意を得た）。

### 0-5 検証・WARN・決定事項（P6）

    $ make task-validate TASK=…   → OK、0 failed、WARN [L2-6]
    $ git log --oneline 4e67202c..HEAD -- context/conventions.md   → 2d946b07 docs(conventions): 変更履歴に folds の「val と test の重なり」の行を足す
    $ git diff --stat 4e67202c HEAD -- context/conventions.md      → 1 file changed, 1 insertion(+)

差分は変更履歴の表の 1 行（4e67202c 自身の説明）だけ。注入するアンカー 6 つの本文は同じ。利用者に示し、回答「続ける」。

decisions_required の 3 件は、P6 が必ず FAIL する作り（`tools/preflight_task.py` の `check_decisions` は空でなければ FAIL）なので、
preflight の前に選択式で示した。回答と、それを受けた spec.yaml の amendment は spec.yaml の `meta.amendments` にある。

    $ make task-preflight TASK=…（1 回目、回答の記録の前）   → 6 PASS / 0 WARN / 7 SKIP / 1 FAIL（P6 未回答 3 件）
    $ make task-preflight TASK=…（2 回目、amendment の後）   → 7 PASS / 0 WARN / 7 SKIP / 0 FAIL
    SKIP: P2 cuda_ext_loaded・P3 deterministic_flags（plan.env.preflight に記載なし）、P4・P5・P13・P14（kind=analysis で対象外）、
          P12 refs_resolved（解決前提の参照なし）

### 0-6 GPU の本契約以外の処理（利用者の回答「このプロセス消して良い」）

    $ nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader
    2836250, 14882 MiB
    2836251, 14882 MiB
    $ readlink /proc/2836250/exe → /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11
    親 2836221（.venv/bin/python -u -c "import multiprocessing …"、2026-12-05 18:34 JST 起動）。子 27 本 = CPU の空回し 25 本
    （`while True: pass`）と GPU 2 本（VRAM の 29.9% を確保し、0.08 s 行列積・0.18 s 休みを繰り返す）

- 1 回目（zsh）: `kill -TERM $CH $PP` は zsh が `$CH` を語に分けず「illegal pid」。親 2836221 だけが止まり、子 27 本は親を失って残った
- 2 回目（bash）: 親が既に無く `--ppid` で子を引けず、何も止めていない
- 3 回目（bash）: PID 2836225〜2836251 を exe と命令行（`def cpu():` を含む）で確かめてから TERM。27 本とも終了

    $ nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader  → （空）
    $ nvidia-smi --query-gpu=index,utilization.gpu,memory.used --format=csv,noheader → 0, …, 16 MiB / 1, …, 16 MiB

### 0-7 起点の実測（SPEC 0.3 の 5）

    $ git log -1 --format=%h -- runindex/                 → 036d6a60
    $ git log -1 --format=%h -- context/conventions.md    → 2d946b07
    $ csv.DictReader の行数                               → index 2668・experiments 1347・verdicts 2067

spec.yaml の値を差し替えた（`meta.amendments` の 2 項目目）。
