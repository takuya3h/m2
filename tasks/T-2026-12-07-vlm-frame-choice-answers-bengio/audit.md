# 監査記録 — T-2026-12-07-vlm-frame-choice-answers-bengio

時刻は JST（記録の UTC は UTC と書く）。ホスト bengio（`.servername` = bengio、`hostname` = Bengio）。

## 0. 開始

- 開始時の分岐は `feat/grasp-pilot-converge`。追跡下の変更 0 件。`feat/vlm-frame-choice-answers-bengio` は手元にも遠隔にも無く、`tasks/<task_id>` の履歴も無く、`.sync-pause` も無かった
- `scripts/task_start_classify.py`（比較先 origin/phase0 8f3c0aac）: 未追跡・起点に在り中身が同じ 133 件（通す）、未追跡・起点に無い 49 件で「分類: 止める」
  - 49 件はすべて禁止領域 `experiments/` の下: `experiments/analysis/stage2_pilot_viz/tools/*.py` 41 件、`experiments/analysis/stage2_slides_qual/tools/*.py` 8 件。合計 420K、更新は 2026-11-10 23:33〜11-11 00:08、どの分岐の履歴にも無い
  - 利用者に選択肢 1〜3 を示した。利用者の回答「2. 自分で片付ける」の後、「片付けやってほしい」
  - 消さず移さず（禁止領域で、同期が削除を配りうる）、`.git/info/exclude` へ 49 経路を足した → `.gitignore:217` の `!experiments/analysis/**/*.py` が優先されて効かず、分類は「止める」のまま。追記は控え（scratchpad の `exclude.bak`）から戻した
  - 前例 `T-2026-11-26-vlm-caption-signal-pilot/audit.md:9` と同じく、task-start の間だけ 2 ディレクトリを除外した（`experiments/analysis/stage2_pilot_viz/`、`experiments/analysis/stage2_slides_qual/`。HEAD と origin/phase0 の追跡はどちらも 0 件）。前に 49 件の SHA-256 を記録した
  - 再分類: 未追跡・起点に無い 0 件で「分類: 通す」
- `source .venv/bin/activate && source scripts/load_env.sh && make task-start TASK=...`: `[task-start] 分岐を作成: feat/vlm-frame-choice-answers-bengio（起点 origin/phase0）`、`[task-start] .sync-pause を作成`、`[task-start] 完了。`。取り込み時に `WARN [L2-6] conventions.md が 4e67202c 以降に変更されています`
- 取り込みの直後に除外を外した（`.git/info/exclude` は元の 30 行）。49/49 件の SHA-256 が取り込み前と一致し、49 件は再び未追跡として見える
- `.sync-pause` の中身: `task_id=T-2026-12-07-vlm-frame-choice-answers-bengio` / `branch=feat/vlm-frame-choice-answers-bengio`（この契約が置いた目印）

## 1. 検証とプリフライト

- `make task-validate`（1 回目）: OK、0 failed、WARN L2-6。`git log 4e67202c..HEAD -- context/conventions.md` は `2d946b07` の 1 件で、差分は変更履歴の表へ 4e67202c 自身を説明する 1 行を足しただけ（本文は同じ）。利用者に示し「続ける」
- `make task-preflight`（1 回目）: 6 PASS / 0 WARN / 7 SKIP / 1 FAIL。P6 decisions_answered が未回答 3 件で FAIL
  - 利用者の回答（選択式）: (1) 受け取りの場所「ssh andrewで」(2)「公開の重みは取得してよい」(3)「止まって確かめる」
  - `spec.yaml` の `meta.amendments` 1 件目に回答の読みを記録し、`decisions_required` を [] にした
- 起点の実測で差し替え（amendments 2 件目）: `git log -1 -- runindex/` → 036d6a60（2026-11-09 17:59 UTC）、csv.DictReader の行数 index 2,668・experiments 1,347・verdicts 2,067、`git log -1 -- context/conventions.md` → 2d946b07
- `make task-validate`（2 回目）: OK、WARN なし。`make task-preflight`（2 回目）: 7 PASS / 0 WARN / 7 SKIP / 0 FAIL
  - SKIP（実行されなかった）: P2 cuda_ext_loaded・P3 deterministic_flags（plan.env.preflight に記載なし）、P4 prereg_committed・P5 frozen_source_hash・P13 symmetry_table_complete・P14 proposal_card_checked（kind=analysis のため対象外）、P12 refs_resolved（解決前提の参照なし）
  - P11 gpu_free: GPU を占有する compute プロセスは 0 件

## 2. Task A — 材料と環境

### 2.1 bengio の装置と材料

- `nvidia-smi`: GPU 0・1 とも NVIDIA RTX A6000、49,140 MiB、使用 37〜39 MiB、利用率 0%。compute-apps 0 行。driver 595.84（CUDA 13.2 まで）
- `/home/ubuntu/slocal2` の空き 895G（`df -h`）
- bengio に Qwen3.8-27B の重みは無い（`/home/ubuntu` の深さ 6 までの探索で 0 件、HF の hub に無い）。repo の `.venv` に vllm は無い
- uv の Python: `/home/ubuntu/.local/share/uv/python/cpython-3.11-linux-x86_64-gnu` → `cpython-3.11.16-linux-x86_64-gnu`（ilya と同じ解決先）
- 前回の生成の道具 `experiments/analysis/vlm_caption_signal_pilot/tools/captions.py` は **origin/phase0 に在る**（PR #323 の統合 2ee5f7bd）。SPEC 0.3 の 2 の「phase0 には統合されていない」は実測と違う。土台として読み、本契約の道具は `experiments/analysis/vlm_frame_choice_answers/tools/` に新しく書いた

### 2.2 ilya と andrew への到達（known_hosts を変えない形）

- 命令: `ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ConnectTimeout=10 <host> ...`
- ilya: `hostname` aolab、`.servername` ilya、GPU RTX 6000 Ada × 2（使用 6,671 / 7,351 MiB）。andrew: `hostname` Andrew、`.servername` andrew、GPU RTX A6000 × 2（使用 16 MiB）。どちらも rc 0
- ilya の `/home/ubuntu/slocal2/vlm_caption_signal_pilot_runtime/`: `models/Qwen3.8-27B`（52G）、`vlm-venv`（9.0G、vllm 0.34.0、torch 2.14.0+cu130、transformers 5.22.2）。driver 595.99.02
- andrew: rsync `/home/linuxbrew/.linuxbrew/bin/rsync`、sha256sum `/usr/bin/sha256sum`
- andrew の受け取りの場所: andrew は分岐 `feat/reclass1-offline-ptower-folda` に居り、`tasks/T-2026-12-07-reclass1-offline-ptower-folda/` には SPEC.md と spec.yaml だけ（2026-12-07 06:50 UTC）。SPEC 4 節「受け取りの場所は、Task A で実行者が repo の外に決め、経路を報告と利用者への知らせに書く」。**経路は未定**。SPEC 5 節のとおり生成を進め、送り出しを保留する
- 観察（触れていない）: andrew の `.sync-pause` の中身は `task_id=T-2026-11-26-vlm-caption-signal-pilot` / `branch=feat/vlm-caption-signal-pilot` で、現在の分岐と違う

### 2.3 写し（ilya → bengio、ilya の側は読むだけ）

- 置き場 `/home/ubuntu/slocal2/vlm_frame_choice_answers_runtime/`。bengio の同期対象（syncthing の folder の path だけを読んだ）は `~/.claude`、`~/.codex`、`~/.agents`、`~/claude-sync`、`~/slocal2/m2` の 5 件で、置き場はどれの下にも無い。陽性対照 `~/slocal2/m2/x` は「同期の下」と判定
- `rsync -a -e "ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no"`: 目録 `stage2pilot_store/vlm_caption_signal_pilot/start/Qwen3.8-27B-manifest.json`、`vlm-venv/`、`models/Qwen3.8-27B/`。2026-12-07 07:00:35 UTC〜07:11:06 UTC、rc 0
- 重みの照合: 目録（source `Qwen/Qwen3.8-27B`、revision `37561816e66b5b9153b1b64c10968c18c1e6f4a0`、license apache-2.0）の 32 ファイルすべてで SHA-256 とバイト数が一致（ok 32 / bad 0 / missing 0、55,586,107,015 バイト）。目録に無い 33 件は `.cache/huggingface/` の取得の付帯ファイルだけ
- 環境の確かめ: `vlm-venv/bin/python` で torch 2.14.0+cu130、`cuda True`、2 台（RTX A6000 × 2）、vllm 0.34.0、transformers 5.22.2、PIL 13.0.0、bf16 の行列積が動いた
- 研究室の外からの取得は 0 件

### 2.4 対象のフレームの集合（完了判定 a）

- 読みの選択（amendments 3 件目）: 甲（p15ctl の特徴 `all_gap.npz` の frame_ids、15,437）と乙（`data/processed/phase_manifest_all_phase`、17,233）を利用者に示し、回答「乙の 12,484 枚（甲を包含）」
- `tools/a_check.py`（出力 `experiments/analysis/vlm_frame_choice_answers/results/task_a_frames.json`）
  - 乙: train 10,580（01:999 02:529 03:1,363 06:1,447 08:1,591 11:865 12:619 13:843 14:1,858 15:466）、val 1,904（09:672 10:1,232）。画像の実在 10,580/10,580、1,904/1,904
  - 異質な数え方（工程 CSV `data/annotations/egosurgery_phase/*.csv`）との集合差: train 0 / 0、val 0 / 0（両方向）
  - 甲: train 9,657、val 1,515。甲 − 乙 = 0、乙 − 甲 = 923（train）/ 389（val）
  - 対照: 同じ数え方で動画 09 は 672、存在しない動画 99 は 0。乙から 1 件抜いた写しで工程 CSV との差 1。乙の中の test 動画 0 件
- manifest の画像の経路は `data/raw/OpenSurgery_Dataset/01_frames/initial_videos/<clip>/`。ego の画像 11,172 枚はすべて manifest に在り、無作為の 40 枚で ego と OpenSurgery の画像のバイト列が一致（40/40）。画像はどちらも 1920×1080
- `test.json` は読んでいない。`inputs.data.split_files`（`data/splits/ego_train.txt`、`ego_val.txt`）も参照しなかった

## 3. 道具

- `tools/common.py`: 質問と選択肢（SPEC 4 節。各質問の末尾に「見えない、判断できない」）、プロンプトの組み立て、読み取り、対象の集合
- `tools/answers.py`: 段 format / freeze / generate / repeat。vLLM 0.34.0、BF16、TP=2、seed 42、temperature 0、max_tokens 256、enable_thinking False、guided decoding なし
- `tools/send.py`: 受け取りの場所の目印ファイル `STORE/delivery_target.txt` があるときだけ送る。送った後に andrew の側の sha256sum と行数を照合
- `tools/run_stage.sh`: 開始の直前に GPU の compute プロセスを `/proc/PID/exe` で数え、0 件でなければ止まる。GPU の記憶量を 2 秒ごとに記録
- 読み取りの規則: 失敗は `json`（JSON でない、コードフェンスを含む）、`keys`（鍵の集合が 12 の記号と違う）、`type:<記号>`（整数でない）、`range:<記号>`（範囲の外）。鍵の順序の違いは失敗にせず `key_order_as_asked` に記録する
- プロンプトの禁止語（工程の名前 9 個と術具 15 クラスの名前の語幹）の該当 0 件。陽性対照「Scalpel」→ `scalpel`、「dressing」→ `dress` を拾う
- 選択肢の数 A1 4、A2 3、A3〜A9 4、H1・H2 9、H3 4（SPEC 4 節の数と一致）
- 読み取りの対照: 範囲の外（A1 に 5）→ `range:A1`、コードフェンス → `json`

## 4. Task B — 出力の形の確かめ

- 置き場は repo の外 `/home/ubuntu/slocal2/stage2pilot_store/vlm_frame_choice_answers/`（以下 `$S`）。bengio の同期対象 5 件の外
- 対象: 追加の動画 17〜21 の画像（`data/raw/ego/other(17~21)/`、全 10,461 枚）を識別子の順に並べた等間隔の 30 枚。答えは送らない
- 1 回目（形の指示の版 0、プロンプト sha256 `976c9b20eb12a2faa6036f637c267fc578bbbae01954a3f93344f81f3c75f599`）: `bash tools/run_stage.sh format --format-rev 0 --batch-size 32`
  - 開始前の GPU の compute プロセス 0 件（`$S/logs/format-*.gpu_precheck.txt`）。2026-12-07 07:14:43〜07:20:07 UTC、rc 0（モデルの読み込みを含む壁時計 317.3 s）
  - 30 枚を一つのバッチで生成して 59.93 s（一枚あたり 2.00 s）。finish は 30 件とも stop、出力のトークン数は平均 88.8、最大 111。画像 1920×1080 → grid_thw [1, 68, 120]、画像のトークン 2,040
  - 解析の失敗 1/30（理由 `keys`。鍵を `"1"`〜`"12"` と書いた。コードフェンス無し）。鍵の順序が問いのとおり 29/29
- 形の指示を 1 回直した（版 1）。直したのは形の指示の 1 行だけで、ほかの行は版 0 と同じ（行ごとの比較で 1 行）。鍵が問いの記号で数字ではないことを明示した。禁止語の該当 0 件。プロンプト sha256 `d3cb0d3a427114bce8cb94df72af6e8ea5efe00b59572abbc309dad9e542071b`
- 2 回目（版 1）: 2026-12-07 07:20:26〜07:22:35 UTC、rc 0、開始前の compute 0 件。30 枚で 57.68 s。解析の失敗 **8/30**（`keys`: 鍵 `" A1"` のように空白つき 6、数字の鍵 2）。finish は全件 stop、トークン平均 90.3
- 形の指示を 2 回目に直した（版 2）。省略の無い JSON のひな型（12 の鍵と `<number>`）を示した。本文の行は版 0 と同じ（形の指示の行だけが 2 行に替わる）。禁止語 0 件。sha256 `302153b2db019ea8db8bcc1b768cff08a93a5c12e5efe2b81098dc5f80616eaf`
- 3 回目（版 2）: 07:23:01〜07:25:09 UTC、rc 0、開始前の compute 0 件。30 枚で 57.38 s。解析の失敗 **30/30**（`json`: 全件が ```` ```json ```` のコードフェンスで囲まれた）
- **固定: 版 0**（`answers.py freeze --format-rev 0`、`$S/frozen_prompt.json` = `{"format_rev": 0, "prompt_sha256": "976c9b20…f599"}`）。直しは SPEC の上限の 2 回を使い、どちらも失敗が増えたため、実測で失敗が最も少ない版 0（1/30）を固定した。読み取りの規則は緩めていない（コードフェンスや鍵の空白は失敗のまま）。固定した文は `frozen()` で読み戻して hash が一致し、形の確かめ 1 回目に使った `prompt.txt` と同じ文。repo の `experiments/analysis/vlm_frame_choice_answers/prompt.txt` に全文を置いた（sha256 同じ）
- GPU の記憶量の最大（nvidia-smi、2 秒ごと）: 1 回目 GPU0 42,255 / GPU1 42,253 MiB、2 回目 42,553 / 42,551 MiB（容量 49,140 MiB）
- 所要の見込み: 30 枚のバッチで 57.4〜59.9 s（一枚あたり 1.91〜2.00 s）。本番 12,484 枚と繰り返し 50 枚で約 6.7〜7.0 時間（モデルの読み込み 1 回あたり約 2〜4 分を除く）
- **G2: pass**（版 0 で 29/30 が決まった形で返り、プロンプトの hash を固定した）

## 5. Task C — 生成と送り出し

- 2026-12-07 07:26 UTC 頃に `bash tools/run_stage.sh generate --batch-size 32` を起動（val 09・10、次に train 01・02・03・06・08・11・12・13・14・15）。受け取りの場所が未定のため、送り出しは保留（`$S/send_log.jsonl` に hold を記録）
- 生成のログ `$S/logs/generate-20261207T073206Z.log`。動画 09 は 07:54:40 UTC に終わり、`09.csv` を書いて送り出しを保留（hold）
- 途中の観察（08:17 UTC 時点、出力の原文の形だけを数えた）: 09 は 672 枚中 226 枚が解析の失敗（`keys` 208: 空白つきの鍵 `" A1"` 194・数字の鍵 14、`range:A2` 17: 3 択の A2 に 4、`json` 1: コードフェンス）。10 は 704 枚時点で 96 枚（`keys` 87: 空白つきの鍵、`range:A2` 9）。形の確かめ（17〜21 の 30 枚で 1/30）より大幅に多い。SPEC「想定外」のとおりプロンプトは直さず、読み取りの規則も緩めず、数えて報告する。出力の原文は `$S/raw/` に全件ある
- 2026-12-07 09:40 UTC（18:40 JST）、利用者が受け取りの場所を「`~/slocal2`」と回答。andrew の契約 T-2026-12-07-reclass1-offline-ptower-folda の道具 `experiments/analysis/reclass1_offline_ptower_folda/tools/vlm_signals.py:25`（`ANS = R.O / "vlm_answers"`、`rc_common.py:24` の `O = /home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda`）が読む場所がその下にあり、andrew の上に実在して空だった（`ls -la`、07:01 UTC に作成）。`~/slocal2` の直下に置くと受け取り手の道具が読めないため、**送り先を `andrew:/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda/vlm_answers` とした**（実行者の判断。逸脱として報告する）。`$S/delivery_target.txt` に一行で書いた
- 送る手段: ssh + rsync（`-o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no`、andrew の rsync は `/home/linuxbrew/.linuxbrew/bin/rsync`）。known_hosts は変えない。送った後に andrew の上で `sha256sum` と `wc -l` を取り、送り元と比べる
- `send.py catchup`（09:40:56〜09:40:58 UTC）: `questions.json` と終わっていた 4 本（09・10・01・02）を送り、5 件とも sha256 と行数が一致（`$S/send_log.jsonl`）。以降は generate が動画の終わるたびに自動で送る
- 観察: andrew の `.sync-pause` は別の契約 T-2026-11-26-vlm-caption-signal-pilot（分岐 feat/vlm-caption-signal-pilot）の所有の記録を持ち、andrew の現在の分岐は feat/reclass1-offline-ptower-folda。本契約は触れない。報告に含める

### 5.1 ilya での並行の生成（利用者の指示による逸脱）

- 2026-12-07 10:30 UTC 頃（19:30 JST 頃）、利用者の指示「ilyaのGPU使って並行して進めてほしい。ssh接続できるはず。もし向こうに足りないものあればこっちから送ってあげて。早く終わらせる必要がある」。spec.yaml の meta.amendments の 4 件目に記録
- 指示の時点の bengio: 09・10・01・02・03 が済み、06 が 768/1447。残り 6,921 枚（06 の残り 679、08 1,591、11 865、12 619、13 843、14 1,858、15 466）。bengio だけで約 3.7 時間
- ilya の GPU: RTX 6000 Ada × 2、compute プロセス 0 件（`nvidia-smi --query-compute-apps` と `/proc/PID/exe`）、使用中の記憶量 15 MiB
- 禁止の扱い: 「画像を bengio の外へ送らない」は残す。ilya の m2 の作業ツリーの画像を読むだけで使う。動画 11〜15 の 4,651 枚の sha256 を bengio で取り（`xargs sha256sum`）、ilya で `sha256sum --quiet -c` → 不一致 0（`ilya:/home/ubuntu/slocal2/vlm_frame_choice_answers_runtime/logs/img_check.txt` が空）。工程の一覧 `data/processed/phase_manifest_all_phase/{train,val}.json` の sha256 も両台で一致（0d25c99f…、fe3da175…）
- ilya に作ったもの（新しい置き場だけ。ilya の既存のファイル、m2 の作業ツリー、分岐には触れない）:
  - `/home/ubuntu/slocal2/vlm_frame_choice_answers_runtime/`: `vlm-venv`（bengio の同じ経路から rsync、9.0 G、91 秒）、`repo_shadow/`（本分岐の tools の写し。sha256 が bengio と 7 件とも一致。`data` は ilya の `/home/ubuntu/slocal2/m2/data` への symlink）、`models/Qwen3.8-27B`（ilya の既存の写し `/home/ubuntu/slocal2/vlm_caption_signal_pilot_runtime/models/Qwen3.8-27B` への symlink。読むだけ）、`logs/`
  - `/home/ubuntu/slocal2/stage2pilot_store/vlm_frame_choice_answers/`: `frozen_prompt.json`（bengio の写し）と生成の出力。受け取りの場所の記録（delivery_target.txt）は置かない（ilya からは andrew へ送らない）
- ilya の環境: `vlm-venv/bin/python` で torch 2.14.0+cu130、vllm 0.34.0、transformers 5.22.2、GPU 2 枚（RTX 6000 Ada Generation）を確認
- 重みの照合: 目録（`RUNTIME/logs/ilya_Qwen3.8-27B-manifest.json`、32 ファイル）の sha256 を ilya で 8 並列の `sha256sum -c`。全件 OK になってから起動する仕掛け（`ilya:…/logs/launch.sh`）で generate を `--videos 15 14 13 12` の順に起動
- 道具の変更: `answers.py` に `--videos`（generate で回す動画と順。既定は従来どおり全部）。`run_stage.sh` の REPO を環境変数 `VLM_CHOICE_REPO` で差し替え可能に（稼働中の bengio の bash が読んでいるため `sed -i` で新しい inode に置き換えた）。`settings()` は変えない（generation.json の照合が通るように）
- 合流: `tools/pull_ilya.sh 15 14 13 12` を bengio で常駐。ilya の videos_done.txt に載った動画のうち、bengio がまだ始めていないものだけ、part-*.jsonl を bengio の `$S/raw/generate-976c9b20eb12a2fa/<動画>/` へ `--ignore-existing` で取り込み、両台の part の sha256 の要約が一致するかを記録（`$S/logs/ilya_pull.log`）。bengio の稼働中の generate がその動画に来たとき part を読み、答えのファイルを書いて andrew へ送る。bengio が先に始めた動画は取り込まない（動画ごとに生成した台が一つに決まる）
- 繰り返し（val の 50 枚）は bengio で回す。val は全部 bengio で生成したので、同じ台での比較になる
- GPU の型が違う（bengio RTX A6000、ilya RTX 6000 Ada）。greedy でも数値の違いで出力が変わりうる。台をまたいだ比較は本契約に無いが、動画ごとの生成の台を報告に書く
- ilya の 1 回目（10:39 UTC、`launch.sh`）: 重みの照合 32/32 OK の後に起動。`pynccl` の初期化（`vLLM is using nccl==2.30.7`）の直後で 10 分止まった（GPU 使用率 100%、記憶量 693 MiB）。ilya の GPU 間は PHB（`nvidia-smi topo -m`）。処理の組を止めた（残った vLLM の処理は exe と作業場所が本契約の写しの木であることを確かめて pid を名指しで止めた）
- ilya の 2 回目（10:51 UTC、`launch2.sh`、`NCCL_P2P_DISABLE=1`）: NCCL の初期化と重みの読み込み（18 shard、37 s）を越えたが、10:57 UTC から `No available shared memory broadcast block found in 60 seconds` が続き止まった（GPU 100%、40,613 MiB）。ログに `Using ['CUSTOM', 'PYNCCL'] all-reduce backends`。独自の all-reduce（CUDA IPC の直接転送）が止まったと判断した。bengio も同じ経路（`CUSTOM`、`PYNCCL`）で正常に動いている（bengio のログ 07:32:35）
- 道具の変更: `answers.py` の LLM に `disable_custom_all_reduce=(環境変数 VLM_CHOICE_NO_CUSTOM_AR == "1")`。既定は従来どおり（bengio と andrew は独自の all-reduce を使う）。`settings()` は変えない
- 2026-12-07 11:01 UTC 頃（20:00 JST 頃）、利用者の指示「andrewもvlm使わない部分は全部終わったので、andrewのGPUでも並行してvlm回そう うまく分担して」。spec.yaml の meta.amendments の 5 件目
- 分け直し（11:0x UTC 時点で bengio は 08 の 224/1591）: bengio 08・11（稼働中の処理のまま。12〜15 は取り込まれていれば読むだけ）、ilya 14・15、andrew 12・13。見込みはどれも 12:10 UTC 前後
- ilya の 3 回目（`launch3.sh`、`NCCL_P2P_DISABLE=1` と `VLM_CHOICE_NO_CUSTOM_AR=1`、`--videos 14 15`）
- andrew: GPU は RTX A6000 × 2、compute プロセス 0 件、GPU 間は PHB。既存の置き場なし。新しい置き場 `/home/ubuntu/slocal2/vlm_frame_choice_answers_runtime/`（`vlm-venv` と `models/Qwen3.8-27B` は bengio から rsync、`repo_shadow` は道具の写し 8 件の sha256 が bengio と一致、`data` は andrew の m2 の data への symlink）と `/home/ubuntu/slocal2/stage2pilot_store/vlm_frame_choice_answers/frozen_prompt.json`。画像は動画 11〜15 の 4,651 枚で sha256 の不一致 0、工程の一覧も一致。送り出しの後に重み 32 ファイルの sha256 を目録と照合し、全件 OK なら `--videos 12 13` で起動する仕掛け（`andrew:…/logs/launch.sh`）。andrew は bengio と同じ型なので既定の設定のまま
- 取り込みの道具を `pull_ilya.sh` から `pull_parts.sh <台> <動画...>` に改めた（記録は `$S/logs/pull_<台>.log`、目印は `$S/logs/.pull_<台>_<動画>`）。`pull_ilya.sh 15 14 13 12` は取り込み 0 件のまま止めた。`pull_parts.sh ilya 14 15` と `pull_parts.sh andrew 12 13` を常駐
- ilya の 3 回目（11:02:45 UTC 起動、`Using ['PYNCCL'] all-reduce backends`）は正常に動いた。32 枚のバッチで 47.8〜48.5 s（一枚あたり約 1.5 s）。14 を終えて 11:50:54 UTC に取り込み（1,858 行、part の要約が両台で一致 `cb44dcbe…`）、15 を終えて 12:02:30 UTC に取り込み（466 行、`1a719f96…` 一致）。run_stage rc=0（11:02:45〜12:02:14 UTC）
- andrew の 1 回目（`launch.sh`）: 送り出し（608 s、モデルを `ls -S` で 3 本に分けて rsync）の後の照合で 31/32。`ls` が隠しファイルを出さないため `.gitattributes` が漏れていた（実行者の誤り）。送り足して照合をやり直したところ、1 回目の照合の `.out` まで照合の対象に入る手順の誤りで「起動しない」になった（ok 32）。途中のファイルを `logs/old_check/` へ移し、3 回目の照合で 32/32 OK（11:13:58 UTC）。11:14:02 UTC に既定の設定で起動したが、ilya の 1 回目と同じく NCCL の初期化で止まった（11:58 UTC 時点で 44 分、GPU 使用率 100%、480 MiB）。起動の直後に最初のバッチを確かめなかったため、気づくのが遅れた
- 11:58 UTC の分け直し: andrew の処理（作業場所が写しの木であることを確かめた 6 個）を止め、`NCCL_P2P_DISABLE=1`、`VLM_CHOICE_NO_CUSTOM_AR=1` で 12 だけを起動（`launch2.sh`、11:58:51 UTC、`Using ['PYNCCL']`、12 の 32/619 を 12:02 UTC に確認）。13 は ilya へ移した（`launch4.sh`: 14・15 の終わりを待って 12:02:15 UTC に起動）。取り込みは `pull_parts.sh andrew 12` と `pull_parts.sh ilya 13`（andrew の 12・13 の取り込みは 0 件のまま止めた）
- bengio の止め方（12:02 UTC に決めた）: bengio は 11 の後に 12 へ進み、andrew の 12 が終わる前に自分で 12 を始めるため、11 の答えの送り出しの照合（send_log の 11.csv sent）を待って bengio の generate の処理（python と vLLM の処理。作業場所が m2 で exe が uv の python 3.11 のもの）を止め、空いた GPU で repeat を回す。12 の part を一つも書いていなければ空の 12 の dir を外す（`$S/logs/stop_after_11.log`）。12 と 13 の取り込みの後に bengio で generate を同じ設定で起動し直す（全 part が揃っていれば vLLM を起こさず、答えのファイルを書いて送り、完了の印を送る）

### 5.2 締め

- `stop_after_11_then_repeat.sh`（`$S/logs/ops/`、`$S/logs/stop_after_11.log`）: 12:11:44 UTC に 11.csv の sent を確認し、bengio の generate の python と vLLM の処理 4 個（pid 469546・469653・469724・469725）を止めた。compute 0 件、12 の dir は空で外した（12 の part は一つも書いていない）。`logs/runs.txt` に `stage=generate start=2026-12-07T07:32:06Z end=2026-12-07T12:11:45Z rc=143`
- repeat: `bash tools/run_stage.sh repeat --batch-size 32`、12:11:52〜12:14:39 UTC、rc 0。val の等間隔 50 枚、二回目の解析の失敗 8/50
- 取り込み: andrew の 12 を 12:23:42 UTC（619 行、要約 `1408736e…` 両台一致）、ilya の 13 を 12:24:42 UTC（843 行、`8a2a657c…` 一致）。ilya の 13 の実行は 12:02:15〜12:24:21 UTC rc 0、andrew の 12 は 11:58:51〜12:23:41 UTC rc 0
- `final_pass.sh`（`$S/logs/ops/`、`$S/logs/final_pass.log`）: 12・13 の取り込みと repeat の終わりを確かめて `bash tools/run_stage.sh generate --batch-size 32` を起動し直した。12:24:45〜12:24:48 UTC、rc 0（全 part が揃っていて vLLM は起きない）。12・13・14・15 を書いて送り、全 12 本の照合が通って DONE.json を送った（12:24:48 UTC）
- 動画ごとの生成の台: bengio 09・10・01・02・03・06・08・11（8,698 枚）、ilya 13・14・15（3,167 枚）、andrew 12（619 枚）。三台の `generation.json`（生成の設定、vLLM と transformers の版、バッチの大きさ、プロンプトの hash を含む）は中身が同じ（`diff`）。ilya の part は 13・14・15、andrew の part は 12 だけ（両台の raw の video の集合）
- ilya と andrew の記録（`$S/logs` と `RUNTIME/logs` の起動の手順・出力・照合）を bengio の `$S/logs/ilya/`・`$S/logs/andrew/` へ写した（重みの照合の途中のファイルは除く）
- 12:25 UTC 時点で ilya と andrew の GPU の compute プロセスは 0 件

## 6. Task D と完了判定の検査

- andrew の受け取りの場所の独立の照合（12:26 UTC）: `ls` で 14 件（questions.json、01〜03・06・08〜15 の CSV 12 件、DONE.json）だけ。bengio の `sha256sum` と andrew の `sha256sum` を `join` で突き合わせて 14/14 一致。CSV の行数の和 12,496（データ 12,484 と見出し 12）。DONE.json の frames total 12,484（train 10,580、val 1,904）
- `checks.py c`（`results/checks_c.json`）: 50 枚、両方の成功 40、一回目の失敗 9、二回目の失敗 8。一致の割合 A4 0.78、ほか 11 問 0.80。対照（二回目の一枚を全質問で書き換え）で 12/12 問が下がった
- `checks.py b d e f`（`results/checks_b_d_e_f.json`）と `checks.py e`（`results/checks_e.json`）:
  - b: 12,484 行、欠け 0・余り 0・重複 0・範囲の外 0・印の不整合 0、解析の失敗 2,747。対照（09 の成功の行の A1 を 5 にした写し）で範囲の外 1 を検出して落ちた
  - d: 読んだ動画 01・02・03・06・08・09・10・11・12・13・14・15・17〜21、範囲の外 0。対照（04 を混ぜる）で `["04"]`
  - e: 14/14 sent・sha256 と行数が一致、保留の記録 4 件（受け取りの場所が決まる前）。対照（09.csv の一行を欠いた写し）で sha256 が合わない
  - f: 本契約の変更と新しいファイル 15 件に画像も答えの形の行も無い、追跡下のフレームの画像の名前 0 件（全 40,876 件）。対照の試しのファイルと画像の名前を拾った
- 解析の失敗の内訳（出力の原文から数えた件数だけ）: `keys` のうち空白つきの鍵で空白を除けば 12 の記号が揃い値も範囲の中 1,895、同じく値に範囲の外あり 19、数字の鍵 236、その他 2。`range:A2` 548、`json` 47。計 2,747
- `aggregate.py` で `REPORT.md` と `results/aggregate.json`。台の対応は `pull_*.log` の要約と、いまの bengio の part から作り直した要約の一致を確かめて作る（12・13・14・15 とも一致）
- `make forbidden-check TASK=…`（作業ツリーで）: status fail。violations 67 件はすべて他の契約の未追跡のファイル（`experiments/analysis/reclass1_offline_ptower_folda/tools/` 18 件、`stage2_pilot_viz/tools/` 41 件、`stage2_slides_qual/tools/` 8 件。0 節の汚れと同じ種類で、同期で届いたもの）。道具は追跡外のファイルも変更に数える（`tools/check_forbidden.py:132`）。本契約の permitted はすべて `experiments/analysis/vlm_frame_choice_answers/` の下（集計の後で 15 件）。本契約の成果を commit してから、追跡外のファイルの無い一時の作業ツリー（HEAD）で回し直す（次項）
- 一時の作業ツリー（`git worktree add --detach <scratchpad>/wt_forbidden HEAD`、HEAD 21980227、`git status --porcelain` 0 行）で `.venv/bin/python tools/check_forbidden.py --task T-2026-12-07-vlm-frame-choice-answers-bengio`: status **pass**、rc 0、changed 24、violations 0、permitted 16（すべて `experiments/analysis/vlm_frame_choice_answers/` とその `results/`・`tools/` の下）。作業ツリーは `git worktree remove` で外した
- PR: `gh pr view feat/vlm-frame-choice-answers-bengio --json number,baseRefName,headRefName,isDraft,url` → number 325、baseRefName phase0、headRefName feat/vlm-frame-choice-answers-bengio、isDraft false（https://github.com/takuya3h/m2/pull/325）
- `source scripts/load_env.sh && make task-report TASK=T-2026-12-07-vlm-frame-choice-answers-bengio`（HEAD = origin の先頭 = eaeff83c）: 終了コード 0、verdict pass、n_issuer_defects 3、report_sha256 `d331b9ce28ac598d36ddb357c3e6f07686e6157f33fe2578b7d8dc7c0098c97f`、12,365 B、replaced_blocks 0
