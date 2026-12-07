# audit — T-2026-12-08-remeasure-vlm-reread-joint-arms-folda

命令と出力の記録。時刻は JST（ホストの時計は UTC）。ホストは andrew（`hostname` = Andrew、RTX A6000 × 2）。repo は `/home/ubuntu/slocal2/m2`。
RESULT.md はこのファイルを行番号で指す。`$A` = `experiments/analysis/remeasure_vlm_reread_joint_arms_folda`、
`$O` = `/home/ubuntu/slocal2/stage2pilot_store/remeasure_vlm_reread_joint_arms_folda`（本契約の置き場、repo の外）、
`$P` = `/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda`（前の契約の置き場、読むだけ）。

## 0. 開始（「0. 始める」から preflight まで、2026-12-08 06:2x〜06:4x）

    $ git branch --show-current                                         → feat/reclass1-offline-ptower-folda
    $ git status --porcelain --untracked-files=all                      → （空）
    $ git branch --list feat/remeasure-vlm-reread-joint-arms-folda      → （空）
    $ git ls-remote --heads origin refs/heads/feat/remeasure-vlm-reread-joint-arms-folda → （空）
    $ git log --all --oneline -1 -- tasks/T-2026-12-08-remeasure-vlm-reread-joint-arms-folda → （空）
    $ cat .sync-pause                                                   → No such file
    $ git fetch origin && python3 scripts/task_start_classify.py        → 全分類 0 件、分類: 通す（比較先 origin/phase0 01d7cfce）
    $ source .venv/bin/activate && source scripts/load_env.sh && make task-start TASK=…
    [task-start] 分岐を作成: feat/remeasure-vlm-reread-joint-arms-folda（起点 origin/phase0）
    [task-start] .sync-pause を作成（報告まで終えたら make task-release TASK=… END=complete）
    OK   T-2026-12-08-remeasure-vlm-reread-joint-arms-folda
    [task-start] 完了。

- 目印は本契約が「作成」した（中身 task_id・branch の 2 行）
- `make task-validate` → OK、0 failed、WARN なし
- `make task-restamp`（表示）→ runindex_commit 8f3c0aac → 036d6a60、件数 0/0/0 → 2668/1347/2067、conventions_rev 2d946b07 → 2d946b07、
  注入する 6 節の変更なし。利用者の了承「書き込む」→ `make task-restamp WRITE=1`（amendments 1 件目）
- decisions_required の 2 件は P6 が必ず FAIL する作り（`tools/preflight_task.py` の check_decisions）なので、preflight の前に選択式で示した。
  示す前に測った事実: andrew の原文は動画 12 の 20 ファイルだけ、全 12 動画は bengio。`ssh -o BatchMode=yes -o StrictHostKeyChecking=yes bengio`
  で一覧を読めた（`ssh-keygen -F bengio` は該当なしだが接続は通った = 別名で既知。StrictHostKeyChecking=yes なので known_hosts は変わらない）。
  GPU の compute の処理 0 件。回答と spec.yaml の変更は amendments 2 件目
- `make task-preflight`（1 回目、decisions_required を空にし忘れ）→ 6 PASS / 0 WARN / 7 SKIP / 1 FAIL（P6）。空にして
- `make task-preflight`（2 回目）→ **7 PASS / 0 WARN / 7 SKIP / 0 FAIL**。SKIP: P2 cuda_ext_loaded・P3 deterministic_flags（plan.env.preflight に記載なし）、
  P4・P5・P13・P14（kind=analysis で対象外）、P12 refs_resolved（解決前提の参照なし）

## A. 材料の実在と記録の読み取り（Task A、G1）

### A-0 VLM の出力の原文の写し（利用者の決定 (1)、bengio は読むだけ）

    $ ssh … bengio 'cd …/vlm_frame_choice_answers/raw/generate-976c9b20eb12a2fa && du -sh . && …'   → 7.8M、動画ごとの part 数 01:32 02:17 03:43 06:46 08:50 09:21 10:39 11:28 12:20 13:27 14:59 15:15
    $ rsync -a -e "ssh -o BatchMode=yes -o StrictHostKeyChecking=yes …" bengio:…/generate-976c9b20eb12a2fa/<動画>/ $O/vlm_raw/generate-976c9b20eb12a2fa/<動画>/   （12 動画）
    $ rsync … generation.json prompt.txt → 同じ置き場
    $ （bengio と写しの両方で）find 01 … 15 generation.json prompt.txt -type f | sort | xargs sha256sum   → 399 行ずつ、cmp で一致
      一覧は $O/vlm_raw/sha256_copy.txt（sha256 3b5dbc11…）。generation.json 22994fd3…、prompt.txt 976c9b20…（= プロンプトの hash）

写したのは Fold A の train と val の 12 動画と設定 2 件だけ（format-*（動画 17〜21）と repeat-* は写していない）。

### A-1 材料・PR・記録（`rr_a_materials.py`）

    $ .venv/bin/python $A/tools/rr_a_materials.py --out $A/a_materials.json   → G1 True

| 項目 | 実測 |
|---|---|
| 0.3-1 PR | 327 MERGED（4331c758）、325 MERGED（5120e93d）。両方とも merge commit が origin/phase0 の祖先 |
| 0.3-2 原文 | andrew の元の置き場は動画 12 の 20 part・619 行だけ。全 12 動画は bengio。本契約の写し 397 part・12,484 行 |
| 0.3-3 材料 | 信号 22 項目（D3-L2 の予測・入れ替え・付け直した点数、グラフ D・DGH-U・DGH・DGH-S、VLM v1・その入れ替え、再判定 1 のデータ、工程塔の特徴）が train 9,657・val 1,515 と集合差 両方向 0、test 0。対照: 実在の動画 01・09 で 913・518、動画 99 で 0。切り出しの特徴（rc1_crop_003 seed 42・rc1_crop_004 seed 123）は train 96,570 × 2048・val 15,150 × 2048。前の契約の run（再判定 1 の 7 腕 × 2 seed、TO 単独 3 seed、W2 の 19 構成 × 3 seed）の記録が全て在る |
| 0.3-4 学び直し | 分類器の run 44 本の保存物は val_q_best.npy（最良の epoch だけ）と交差適合の train の点数だけ。history の a は 0.25・0.5・0.75・1 だけ → epoch ごとの点数が無いので、a を足した (epoch, a) の選び直しには分類器の学び直しが要る |

### A-2 前の契約の W2 の出発点

- 全 W2 の run 159 本（seed 42: 71、123: 45、456: 43）の受け取り手は、同じ seed の TO 単独 ×3 の選んだ checkpoint だけ:
  seed 42 rc1_head_006（epoch 7、0.8520094518539515）、seed 123 rc1_head_009（epoch 5、0.8687740548223621）、seed 456 rc1_head_010（epoch 6、0.8906514896917457）
- 起票者の疑い: TO 単独 ×1/3 seed 42 = 0.8361407240389502、W2 の空の腕 ×1/3 seed 42 = 0.836097335526163（d3・gr-L1・gr-L2・vlm・all-L1 の空で全桁同じ）。
  小数第 4 位までは同じ（0.8361）、全桁では違う。出発点は ×1/3 の checkpoint ではない（上の表）

### A-3 揺れの幅の計算し直し（重複 = 全ての seed の値が全桁で同じ構成の組）

| 側 | 除く前 | 重複 | 除いた後 |
|---|---|---|---|
| 工程 | w 0.022370404946455057（21 構成、記録と一致） | gr-L2_empty = gr-L1_empty、gr-L2_D = gr-L1_D | w 0.022960836741995（19 構成） |
| 検出 | w 0.001397368223965376（8 構成） | なし | 同じ |

### A-4 GPU

    $ nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader   → （空）
    $ nvidia-smi --query-gpu=index,utilization.gpu,memory.used --format=csv,noheader → 0, 0 %, 16 MiB / 1, 0 %, 16 MiB

### G1

材料の在りかと件数が測れた（A-0〜A-4）。→ **pass**

## B. 読み直し、実装、対照（Task B、G2）

### B-1 答えの読み直し（`rr_vlm_reread.py`、SPEC §4、完了判定 a・b）

    $ .venv/bin/python $A/tools/rr_vlm_reread.py reread --out $A/b_vlm_reread.json
    $ .venv/bin/python $A/tools/rr_vlm_reread.py build --out $A/b_vlm_build.json

- 鍵に含まれる空白の文字は半角スペースだけ（22,968 個。タブ・改行は 0）。規則は `str.strip(" \t\n")`
- 前の版の読み（生成の側の validate）は、原文の行に記録された読みと全 12,484 行で一致し、前の版の答えのファイル（$P/vlm_answers）とも全行で一致
- v1 の答えは $O/vlm_answers_v1/<動画>.csv（前の版と同じ列）。前の版のファイルは読むだけ
- 数値化の対照: 同じ数値化を前の版の答えに当てると、前の契約の vec_train・vec_val・入れ替えと全て一致（frame の並びも同じ）
- 失敗の件数（全 12,484 行）: v0 2,747（train 2,370・val 377。理由 json 47・keys 2,152・range:A2 548）→ v1 852（train 793・val 59。json 47・keys 238・range:A2 567）。
  本契約のフレームの集合の中: v0 2,231（train 1,959・val 272）→ v1 486（train 468・val 18）
- 新たに読めた 1,895 件は全て前の版の理由が keys（予測 1 と一致）。新たに失敗した行 0。range:A2 が 19 件増えたのは、鍵が読めて値の範囲の検査まで進んだ行（前の版では keys で止まっていた）
- 完了判定 a の対照: 鍵の前後にスペース、タブと改行を付けた合成の入力は v0 で keys、v1 で読める。範囲の外（A2 = 4）は v1 で range:A2、除いた後に鍵が重なる入力は v1 でも keys
- 完了判定 b: 両方の版で読めた 9,737 件で答えの差 0。対照: 一件（01_1_0004 の A1）を書き換えると差 1

### B-2 「最初から学ぶ」の選択肢（`rr_joint_train.py --from-scratch`）

- 時間ヘッドは `seed_all(seed)` の後に `TeCNO(**PT_ARCH, causal=False)` を乱数で作る（TO 単独の checkpoint を読まない）。interface の最後の層は零で初期化。学習対象は W3（時間ヘッド全体と interface）
- 学習設定は TO 単独と同じ: AdamW（lr 5e-4 × 倍率、wd 0.01、interface と時間ヘッドに同じ倍率）、LinearLR(0.5→1, 2 epoch) の後に cosine（T_max = L − 2）、epoch ごとに評価の後で step、長さ 50・早期打ち切りなし、損失は CE ＋ 0.3 × 平滑化。学習中は時間ヘッドを train()（dropout を効かせる。TO 単独と同じ）
- 既定（`--from-scratch` を渡さない）は前の契約の W2 の経路のまま（完了判定 d）

### B-3 完了判定 c・d・e・f の対照（`rr_b_controls.py`、`rr_prev_head_train.py`）

| 判定 | 結果 | 対照（壊れるはずの入力） |
|---|---|---|
| c | 群 1〜5 の 17 腕すべてで、学習前の出力と同じ重みの時間ヘッドだけの出力の差の最大 0.0（`b_iface_controls.json`） | interface の最後の層を乱数にすると、入力のある腕は全て差が出る（0.0046〜0.0224）。空の腕は d3_empty 0.0、vlm_empty 0.0024 など |
| d | 既定の経路の写しが前の契約の run と val の確率で全て一致: vlm_pred（rc1_w2_120、0.8299430363506625、epoch 1）、gr-L1_DGH（rc1_w2_021、0.8386919528528506、epoch 2）、TO 単独の経路（rc1_head_006、0.8520094518539515、epoch 7）。2 本ずつ GPU に並べて回した（並べても値が変わらない証拠を兼ねる） | 「最初から学ぶ」と既定の W2 を比べると違う（差の最大 0.45998、0.8330484067659906 epoch 31 と 0.8299430363506625 epoch 1） |
| e | VLM v1・D3-L2・グラフ DGH の入れ替えは、値の集まりの hash が元と同じ、行が対応表どおり。値が変わった割合: vlm_v1 train 0.984・val 0.955、d3 1.0・0.9987、DGH 1.0・0.9987（`b_signals.json`） | 恒等の並べ替えでは値が変わった割合 0 |
| f | a = 0 の検出の値 0.7273450248398429 が元の保存値と記録の AP に一致（クラス別まで）（`b_rc1_controls.json`） | a = 0.05 で 0.729705400468416（前の契約の R-HC seed 42 の点数） |

- 再判定 1 の分類器の学び直し（`rr_rc1_train.py`、R-E seed 42、長さ 3 の試走）は、共通の a で前の契約の history と全桁で一致
- 前の契約の置き場の run の数は 220 のまま（書いていない）

### G2

完了判定 a〜f がそれぞれの対照とともに通った。→ **pass**

## C・D. GPU の run

### 計画（測る前に書いた）

    $ .venv/bin/python $A/tools/rr_plan.py inventory --out $A/plan_inventory.json     # 2026-12-08 06:51 JST、24 構成

揺れの幅、選定、a の選び方、未収束の扱い、上限の規則を、結果を見る前に `plan_inventory.json` に書いた。

### 実行（`rr_sched.py`）

- 1 回目の起動（06:55:10 JST）は、最初の群の判定で記録のファイルがまだ無い場合を扱っておらず、run を 1 本も起動せずに落ちた。
  待ち続けた Task C のスレッドを kill し、記録を `$O/sched/{decisions,driver}.failed_start_0655.*` へ退けた（消していない）。直して起動し直した
- 2 回目の起動 06:55:57 JST。並べる本数: Task D は GPU 1 枚あたり 6 本（計 12）、Task C は 2 本（GPU 1 と 0）。Task C の評価の並列の数は Task D の実行中 8、後 14
- T0 = 最初の Task D の run の起動時刻（`$O/sched/events.jsonl` の n = 1）

    $ bash -c 'source .venv/bin/activate && source scripts/load_env.sh >/dev/null 2>&1; export WANDB_MODE=offline PYTHONPATH=$PWD/src; \
        cd $A/tools && exec python rr_sched.py --d-slots 6 --c-slots 2 --c-procs 8 --c-procs-free 14 > $O/sched/driver.log 2>&1'   # 背景で実行

- Task D の上限の判定（`$O/sched/decisions.jsonl`）: 群 1 06:55:57 JST（最初の群は見込みなし）、群 2 07:02:24（見込み 390.1 秒）、群 3 07:06:42（310.1 秒）、
  群 4 07:14:48（579.2 秒）、群 5 07:25:23（476.2 秒）。全て始めた。Task D の最後の run の終わり 07:32:10 JST（締め切り 07:55:57 の前）
- Task D の run 85 本（17 構成 × 三水準 seed 42 ＋ 採った水準 seed 123・456）が全て rc 0。全ての構成で ×3 を採った。未収束の印 0、二倍の run なし
- 走っている run の metrics.json は ExperimentManager が空の {} で初期化する。集計（`rr_aggregate.py`）は記録の揃った run だけを拾う（実行中の道具 rr_plan は起動した版のまま）
- 1 本目の Monitor は最後の段の cut が行ごとに書き出さず、Task C の終わりの行が届かなかった。`stdbuf -oL cut` で置き直した（記録の側には影響なし）

### 利用者の指示による並べ替え（08:33 JST〜）

- 利用者「アンドリューの GPU 空いてるからそれ使って並行して進めて今すぐに」（08:3x JST）。
  測った事実: CPU 32 個は飽和（load average 33〜35）、空きメモリ 48 GB、評価の作業者 1 つ約 2.2 GB（RSS）。残りの律速は CPU の COCO の評価で、GPU は分類器の学習の最初の約 10 秒だけ使う。
  rr_sched.py は段（C1 → C2）の終わりを待つため、08:35〜08:46 と C2 の最後の 1 本の間は 1 本だけが走り CPU が余る
- 判断: 走っている 2 本（n 100 R-C seed 123、n 101 R-HC seed 42）は止めない。rr_sched.py を一時停止し（08:33:58 `kill -STOP 3355401`）、
  残りを `rr_sched_rest.py` で引き継いだ。引き継いだ 2 本は 08:35:04・08:35:08 に終わり、出力の RC_RUN_COMPLETE と metrics.json で完了を確かめた
  （親が止まっているので終了コードは読めない。events.jsonl に rc_inferred: true で書いた）
- 並べ方: 工程の単独の run（n 6 と同じ命令 ＋ `--label _solo`）を GPU 1 → 終わったら rr_sched.py を SIGKILL → 再判定 1 の単独の run（n 10 と同じ命令 ＋ `--label _solo`）を GPU 1 →
  90 秒置いて残りの 4 本（C1 の R-HC seed 123、C2 の R-V・R-Vs・R-all seed 123）を GPU 0 で評価の並列 6 ずつ同時に起動（計 32）
- 気づいたこと: 工程の単独の run の起動時、変更前の版の試験（pytest）の `test_stage1_ptower_r3_dist` の作業者が GPU 0・1 に載っていた。
  GPU の使い手を 5 秒おきに `$O/sched/gpu_apps.log` に記録し、重なっていた単独の run は、試験と Task C の後に何も載っていない GPU で回し直す
- 08:38:22 JST、単独の run と並べた 4 本の起動を `rr_sched_rest.py --mode batch --kill-pids 3355401 3402362 --procs 8` に一本化した（評価の並列 8 × 4 本、GPU 0）。
  引き継いだのは工程の単独の run（n 102）。止めておいた 2 つの道具は引き継ぎの終わりに kill する作り（`$O/sched/driver_rest2.log`）

### 利用者の指示による終了（08:42 JST）

- 利用者「ここで終了していいよ。契約の報告もやって、すぐに。」（08:42 JST）
- 08:43:00 JST、`$O/sched/decisions.jsonl` に `user_stop`、`$O/sched/events.jsonl` に走っていた 5 本の終わり（rc −9、`stopped_by_user: true`）を書いてから、
  三つのプロセスグループ（`kill -KILL -3404242 -3402355 -3355394`）を止めた。止めた run: n 102 工程の単独（vlm_pred ×3 seed 42 `_solo`）、
  n 103 R-HC ×1/3 seed 123、n 104 R-V ×3 seed 123、n 105 R-Vs ×3 seed 123、n 106 R-all ×1/3 seed 123。止めた run の値は集計に入れていない（metrics.json が空）
- GPU の使い手の記録のループは `pkill -f gpu_apps.log` で止めた（同じ文字列を含む自分の命令のシェルも止まり、終了コード 144）。残ったのは変更前の版の試験の作業者だけ
- 変更前の版の試験（08:23 JST 起動）は 69% の `test_stage1_ptower_r3_dist` で 16 分止まっていた（作業者 2 つが GPU に載り R 状態）。プロセスグループごと止め、
  GPU が空いた状態で変更前と変更後を順に回し直した（`scratchpad/pytest_before2.txt`・`pytest_after2.txt`）
- 集計の道具を一か所直した: §9 の候補（R-E・R-H・R-C・R-HC・R-V・R-all）のうち seed の揃わない腕があれば、再判定 1 の選択を「未定」にする
  （揃った腕だけで選ぶと結果が変わりうるため）。報告書は seed の揃わない腕の平均と差を「未測定」と書き、一部未測定の予測に注記を付け、利用者の指示で止めた run を数え分ける

    $ PYTHONPATH=src:$T:…/reclass1_offline_ptower_folda/tools .venv/bin/python $T/rr_aggregate.py --out $A/aggregate.json   → h planned 105、done 101、pass False。i True True
    $ … rr_g_videos.py --out $A/g_videos.json   → 動画 01,02,03,06,08,09,10,11,12,13,14,15、g_pass True、04 を混ぜた対照は落ちる
    $ … rr_report.py --out $A/REPORT.md        → 193 行

- 完了: Task D 85/85 本、Task C 16/20 本。再判定 1 の選択は未定（R-HC・R-V・R-all の seed 123 が無い）。並べても値が変わらないことの確かめ（SPEC §3）は未測定

### 試験と送出（08:44〜08:52 JST）

- 変更前の版の試験（`scratchpad/phase0_tree`、起点 01d7cfce の写し）は 2 回目も 69% の分散の試験で止まった（作業者 2 つが R 状態で 3 分以上）。止めて `NCCL_P2P_DISABLE=1` で前後を順に回し直した

    $ export NCCL_P2P_DISABLE=1; cd scratchpad/phase0_tree && PYTHONPATH=src python -m pytest tests/ -q -p no:cacheprovider → 11 failed, 999 passed, 20 skipped
    $ export NCCL_P2P_DISABLE=1; PYTHONPATH=src .venv/bin/python -m pytest tests/ -q -p no:cacheprovider                  → 6 failed, 1024 passed

  変更後の 6 件は変更前でも落ちる（test_engines 1・test_fetch_task 1・test_research_logger 4）。変更前だけの 5 件は git を使う試験と stage1_ptower_r3 の stem（写しの木に .git が無い、と見られる。確かめていない）
- `make task-validate` → OK。`make forbidden-check` → status pass、violations 0、changed 34
- commit 789e0648、push、PR #332（base phase0、OPEN、isDraft false）
