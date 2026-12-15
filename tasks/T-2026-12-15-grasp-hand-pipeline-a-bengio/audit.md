# audit — T-2026-12-15-grasp-hand-pipeline-a-bengio

命令と出力の記録。時刻は JST。ホストは bengio（`hostname` = Bengio、RTX A6000 × 2）。repo は `/home/ubuntu/slocal2/m2`。
`$O` = `/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_pipeline_a`（repo の外の置き場、本契約が新しく作った）、
`$A` = `experiments/analysis/grasp_hand_pipeline_a`（本契約の出力先 = allow_write）。RESULT.md はこのファイルを行番号で指す。

## 0. 開始（2026-12-15 12:19 ごろ）

    $ git branch --show-current → feat/dia-t2p-offline-test-bengio（前の契約の分岐）、作業ツリーは汚れなし
    $ git branch --list feat/grasp-hand-pipeline-a-bengio → 空、遠隔 → 空、tasks/<id> の履歴 → 空、.sync-pause → 無い
    $ git fetch origin && python3 scripts/task_start_classify.py --auto --task-id T-2026-12-15-grasp-hand-pipeline-a-bengio
      → 比較先 origin/phase0 8eb7a132、全分類 0 件、「分類: 通す」
    $ source .venv/bin/activate && source scripts/load_env.sh && make task-start TASK=T-2026-12-15-grasp-hand-pipeline-a-bengio AUTO=1
      → 分岐を作成 feat/grasp-hand-pipeline-a-bengio（起点 origin/phase0 = 8eb7a1322e5a）、「.sync-pause を作成」、取り込み OK、「[task-start] 完了。」
      → `[task-start] 自動:` の行は出なかった（無視の一覧への追加・退避は無し）
    $ make task-validate TASK=… → OK、0 failed（WARN なし）
    $ make task-restamp TASK=… → runindex_commit 036d6a60 → 036d6a60、counts 同じ、conventions_rev 2d946b07 → 2d946b07、
      注入する節の変化 なし、「変更なし（書き換えない）」→ spec.yaml は書き換えていない（amendments なし）

参照の解決（手順書 3）: `contract.inject_verbatim` の 6 節（prohibitions・issuer_cautions・folds・crossfit・symmetry・det_groups）は
`context/conventions.md`（rev 2d946b07 = `conventions_rev`）の原文を適用する。denominator・frozen_source・sigma_policy は無い。
`inputs.data.split_files` の Fold A は `docs/stage0/A1_fold_table.md`（`C.fold_a()` が公式の ego_{train,val,test}.txt と一致を確かめる）。test のファイルは参照していない。
訂正（21:2x JST に書き足した）: 上の「test のファイルは参照していない」は不正確。既存の `scripts/stage2pilot/common.py` の `fold_a()`（12-07 の道具と共通、本契約の道具 6 か所が呼ぶ）は
表との照合のために `data/splits/ego_test.txt`（中身は動画番号 04・05・07 の 3 行、9 バイト）も読む。test の動画の画像・注釈・塔の出力は読んでいない（完了判定 h）。

### 0.1 GPU とプリフライト（hold4.py）

    $ make gpu-hold-status → GPU0・GPU1 とも「埋まり」、常駐（道具の記録 ~/.cache/m2-gpu-hold/bengio.json）なし
    $ /proc/PID/exe と cmdline（nvidia-smi の compute の 6 本、12:20）:
      2607418・2607419・2607420 → uv の python3.11、`/home/ubuntu/slocal2/m2/.venv/bin/python hold4.py 0 0.17 4`（親 1、02:35 UTC 起動）
      2607421・2607422・2607423 → 同じ、`hold4.py 1 0.17 4`。GPU 使用率 100%、各 7.3〜9.1 GiB
    $ make gpu-acquire TASK=…（裏で起動、12:21:02 から待ち。scratchpad/gpu_acquire.log）
    $ make task-preflight TASK=… → 6 PASS / 0 WARN / 7 SKIP / 1 FAIL（P11 gpu_free「GPU の埋まり」、hold4.py の 6 本）
      SKIP: P2 cuda_ext_loaded・P3 deterministic_flags（plan.env.preflight に記載なし）、P4・P5・P13・P14（kind=analysis は対象外）、P12（解決前提の参照なし）

SPEC §2・§9.1・governance.escalate_if（本契約以外の compute: 止めずに利用者に伝える）に従い利用者に示した。
回答（2026-12-15 12:2x）: 「直前に止め、後で立て直す」= GPU を使う段（Task B）の直前に hold4.py の 6 本だけを止め、
GPU の実験がすべて終わったら `bash /home/ubuntu/slocal2/vram_hold/restart.sh` で立て直す。
→ GPU を使わない Task A と Task B の GPU を使わない部分を先に進める（preflight の通過の前に実行の段へ入る逸脱）。

## A. 開始状態と材料（Task A）

### A-1 開始状態

| 項目 | 実測 |
|---|---|
| 分岐・起点 | feat/grasp-hand-pipeline-a-bengio、HEAD = origin/phase0 = 8eb7a1322e5a5d0de3c197eedb58ef9b905f6b0b |
| 未追跡 | tasks/<id>/SPEC.md・spec.yaml の 2 件だけ（取り込んだ契約） |
| compute プロセス | hold4.py の 6 本（0.1）。ほかに無し |
| 置き場 | `$O` を新しく作った。空き 870,199,001,088 バイト（a_materials.json の store_free_bytes） |
| 既存の置き場の hash | `find … -type f -o -type l`（ファイル 14,579 件 ＋ symlink 933 件）の sha256 を `$O/store_manifest_start.sha256` に取った（`$O` 自身は除く。完了判定 k）。15,490 行（ディレクトリを指す symlink 22 件は sha256sum が読めず、エラーに出る）。21:1x JST に件数の書き方を直した（初版は「全 14,579 件」） |
| 試験 | `python -m pytest tests/ -q`（12:29〜12:32、HEAD 8eb7a132）→ 11 failed, 1058 passed |

開始時の試験の失敗の名前（11 件）: test_check_spec::test_teacher_detection_rate、test_engines::test_mmdet_trainer_eval_recipe_in_metrics、
test_fetch_task::test_rejects_unknown_file_name、test_research_logger の 4 件（test_log_run_idempotent・test_run_logging_invokes_log_run_on_finally・
test_run_logging_no_double_post_on_normal_exit・test_run_logging_swallows_exception_in_user_block）、
test_stage1_ptower_heads::test_existing_candidates_match_baseline の 4 件（A・B・C・linear）

### A-2 材料の在りかと写し（完了判定 a）

SSH は 12-09 の契約と同じ設定（`ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ConnectTimeout=15 andrew`）。
known_hosts の md5 は写す前後で c54426ac41398600437d8d3a6c807dd1（変わらない）。andrew では sha256sum と rsync の送り出しだけを行った。

    $ .venv/bin/python $A/tools/a_materials.py copy --out $A/a_copy.json   （12:31:06〜12:31:42）
      → bengio に無い 27 件を andrew の同じ経路から `$O/inputs/<相対経路>` へ rsync -L -t。全て rc 0
    $ .venv/bin/python $A/tools/a_materials.py check --out $A/a_materials.json --tamper-dir <scratchpad>/tamper
      → 47 件 all_exist・all_hash_match（andrew の元の sha256 と一致）・all_sets_equal・no_test_videos、a_pass true
      → 件数を数えた 31 件: 実在する動画の件数 ≥ 1（31/31）、動画番号 99 の件数 0（31/31）
      → 1 バイト変えた写し（cf_det_from_H1/record_train.json）: sha 58ac08b0… ≠ andrew 13aece17… → 照合が外れる（未改変の写しは一致）
      → Fold A のフレームの集合（工程のマニフェストの train・val の動画）: train 9,657・val 1,515

材料（`S` = /home/ubuntu/slocal2/stage2pilot_store、`F18` = S/T-2026-10-18-stage2-pilot-folda/signals）。全て hash が andrew の元と一致し、集合差は両方向 0:

| 材料 | 在りか（bengio） | 件数 |
|---|---|---|
| 検出塔の上位 10（D0-INST-UQ）確定 val・交差適合 train | 既存 `F18/final`・`F18/cf` | 1,515・9,657 |
| 同 交差適合の半分ずつ（H1→H2・H2→H1） | 写し `$O/inputs/…/cf_det_from_H{1,2}/D0-INST-UQ_train.npz` | 5,582・4,075 |
| 検出塔の後処理後の上位 300（COCO の検出結果） | 既存 `F18/final/pred_val_top300.json`、写し `cf_det_from_H{1,2}/pred_train_top300.json` | 一枚 300 件 |
| D0（15）・D0-RT（3840） | 既存 `F18/final/*_val`・`F18/cf/*_train` | 1,515・9,657 |
| 把持塔 G3・手の塔 H4（確定 = val、交差適合 = train の半分ずつ）と report | 写し `$O/inputs/grasp_hand_graph/signals/raw/` | 1,515、5,582 + 4,075 |
| グラフの材料（12-07 が使った D-CF・DGH-U-CF・DGH-CF。照合用） | 写し `$O/inputs/grasp_hand_graph_t2p/graph/`（andrew の symlink の中身） | 9,657・1,515 |
| 入れ替えの対応表（seed 42） | 既存 `S/T-2026-10-19-…/signals/shuffle/mapping_{train,val}.json` | 9,657・1,515 |
| 工程塔の backbone の特徴（all_gap、2048） | 既存 `…/efros_ptower/…/all_gap.npz`（sha c402e214…）、記録 all_gap.json は写し | 9,657・1,515（test 4,265 件は読まない） |
| 確定の工程塔の時間ヘッド（TC） | 既存 `…/stage1_ptower_20_009_…/checkpoints/best.pth`（sha 0d76d446…） | — |
| 12-07 の再判定 1 の入力の組み立て（照合用） | 写し `$O/inputs/reclass1_offline_ptower_folda/rc1/data_{train,val}.npz` | 9,657・1,515 |
| 検出の注釈・工程のマニフェスト・fold の表・split | bengio の repo（andrew の repo と hash 一致） | 9,657・1,515 |

除いたもの（SPEC §9 Task A）: VLM の答え、切り出しの画像と特徴、フレームの画像、COCO の重み。G3・H4 の all_train（交差適合なしの train）は読まないので写していない。

### A-3 1.2 節の項目

- bengio から andrew へ接続でき、andrew の保存先を読めた（A-2）
- bengio の仮想環境で 12-07 の契約の道具（rc_common・rc1_eval・rc1_train・head_train・w2_train・rc1_rescore・b_signals・plan・aggregate・report）は import できる。
  torch 2.1.2+cu118、CUDA 可、RTX A6000 × 2。12-07 の道具は置き場 `R.O` が andrew の経路に固定なので、本契約は `$A/tools/gp_common.py` で置き場を `$O` に替えた道具を足す（12-07 の道具は変えない）
- type D1-L1・D1-L2・D2・LC と TO・2 つの学習範囲の組: Task B で確かめる
- GPU のメモリの確保の処理: hold4.py が 6 本動いている（0.1）

### G1（Task A の後。22:3x JST に判定の記録を書き足した。判定そのものは 12:53 に行った）

材料 47 件が全て bengio に在り（27 件は写し）、andrew の元と hash が一致、件数が Fold A の train 9,657・val 1,515 と一致し集合差は両方向 0（A-2）。
compute の項: 開始時は hold4.py の 6 本（0.1）。利用者の指示で GPU を使う段の直前に止め（B-7、12:52:48）、その後は本契約以外の計算のプロセス 0 件（12:52:49・12:53:05）
→ **G1 pass**（compute の項は Task A の直後ではなく GPU の直前に評価した。逸脱として報告する）

## B. 実装と対照（Task B）

### B-1 変えたもの（既存の経路は変えない）

| 経路 | 変更 |
|---|---|
| `scripts/stage2pilot/dp_model.py` | `MultiReceiver(…, extra_types=False)` を足した。True のときだけ concat（stage1.conv_in の出力に足す）と logit_corr（最後の段のロジットを直す）を束ねる。既定の経路は不変 |

### B-2 完了判定 b（状態を変える前に前側を取った）

    $ .venv/bin/python $A/tools/b_default_path.py snapshot --snapshot $O/b/b_snapshot_before.npz   （dp_model.py の変更の前。git diff が空の状態）
      → sha256 c4223fc6…。同じ命令をもう一度回した写しも c4223fc6…（決定的）
    $ （dp_model.py を変更）
    $ .venv/bin/python $A/tools/b_default_path.py compare --snapshot $O/b/b_snapshot_before.npz --out $A/b_default_path.json
      → b_pass true: head_TC・head_TO・dp_D1L1・dp_D2・dp_D3L2・dp_LC・dp_GR・w2_D3L2（W2 で 1 回更新）・multi の 18 鍵が全て差 0.0
      → 陽性対照: MultiReceiver に新しい引数（extra_types=True で concat・logit_corr）を足すと、multi の差 0.186・0.178（一致しない）

### gpu-acquire（2026-12-15 12:53:05 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:32:03（1923 秒、2026-12-15 12:21:02 JST 〜 2026-12-15 12:53:05 JST、判定 33 回）
[gpu-acquire] 埋めていたもの: GPU0 pid 2607419 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 8486 MiB / GPU0 pid 2607418 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 7206 MiB / GPU0 pid 2607420 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 8742 MiB / GPU1 pid 2607422 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 8614 MiB / GPU1 pid 2607421 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 7462 MiB / GPU1 pid 2607423 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 7334 MiB / GPU0 pid 2617842 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 876 MiB
[gpu-acquire] 止めた常駐: なし
```

### B-3 足した道具（`$A/tools/`。12-07 の道具は import して使い、変えない）

| 道具 | 役目 |
|---|---|
| `sig_build.py rc1data` | 再判定 1 の入力（`$SIG/rc1/data_{train,val}.npz`）。tok・教師・持つ手 3 値（holder）・入れ替え（holder_s）・上位 300 件と枠の対応（train にも作る）・H4 の手 |
| `sig_build.py signals --scores orig\|rescored [--hands sideonly\|full]` | D0r・HS・HELD・SPLIT と持つ手だけ入れ替え（hs_*）、D3 のトークン（d3）、4.3 のトークン（s2・hs_s2）、グラフ（graph_<hands>/{D,DGH-U,DGH}） |
| `sig_build.py ctrl` | 元の点数（a = 0 と同じ）の信号を既存の信号と照合 |
| `sig_build.py shuffle --scores …` | フレームの入れ替え（12-07 と同じ対応表 mapping_{train,val}.json）。D0r・HS・HELD・d3・graph/DGH・D0-RT（train は cf） |
| `sig_build.py rescore` | 3.4 の点数（12-07 の rc1_rescore と同じ。置き場だけ `$SIG/rescore`） |
| `rc1g_train.py` | 再判定 1（R-E・R-Ha・R-Has・R-Hb・R-Hbs・R-Hab、a に 0.125 を足す、--cf-half、--batch-eval） |
| `ph_train.py` | 工程塔（TO、T1〜T4、M1〜M4、S1、S2、G、ALL × W2・full） |
| `b_controls.py c\|d\|e\|f\|g\|h` | 完了判定 c〜h の対照 |
| `plan.py` | 計画の一覧（測る前、2026-12-15 12:51 JST に `$A/plan_inventory.json`、103 構成）と段ごとの命令 |
| `run_queue.sh` | 12-07 の run_queue.sh と同じ（冒頭の注記だけ違う） |

信号の置き場 `$SIG` = `$O/signals`（環境変数 GHP_SIGNALS で替えられる。SPEC §12 の申し送り）。

### B-4 再判定 1 の入力の照合（12-07 の写しと全部一致）

    $ python $A/tools/sig_build.py rc1data --check-rc12 --report $A/b_rc1data.json      （75.9 秒）
      train: frames 9,657（10 動画）、枠 96,570、教師つき 38,546、持つ手の状態 左 45,742・右 47,353・両手 1,745・なし 1,730、
             上位 300 件 2,897,100（全フレーム 300 件）、トークンとの差 枠 9.1e-08・点数 0.0、G3・H4 の出所 H1 5,582・H2 4,075（交差適合）
             12-07 の data_train.npz と frame_ids・tok・teacher・gt_cls・max_iou・holder（H[..., :3]）・並べ替え・holder_s が全部一致
      val:   frames 1,515（09・10）、枠 15,150、教師つき 6,765、状態 左 5,968・右 8,004・両手 317・なし 861、上位 300 件 454,500、
             12-07 の data_val.npz と上の 8 項目 ＋ det_img・det_score・det_cat・det_bbox・det_slot・tok_bbox が全部一致

上位 10 の枠のうち持つ手が「なし」は train 1.8%・val 5.7%。G3 のインスタンスとわずかでも重なる枠は 3 値のどれかが 0 でなくなる（holder = IoU × 得点の最大）。

### B-5 元の点数の信号と既存の信号の照合

    $ python $A/tools/sig_build.py signals --scores orig --hands full --report $A/b_signals_orig.json
    $ python $A/tools/sig_build.py ctrl --report $A/b_sig_ctrl.json
      D0r（元の点数）= 検出塔の D0（train cf・val final）: train 9,657/9,657・val 1,515/1,515 フレームが一致、最大差 0.0。対照（1 フレームずらす）は不一致
      グラフ（手の節を全部入れたもの）= 12-07 の t2p の D-CF・DGH-CF・DGH-U-CF: train・val とも全フレーム一致、最大差 0.0
      （train はフレームの並びが違うのでフレーム名で揃えて比べた）。対照（1 フレームずらす）は不一致
    → D0 の集め方: extract_det_signals.py の D0 は、後処理後の上位 300 件（(query, クラス) の対を得点の降順）のクラスごとの最大。
      300 件は上位 10 個より多い枠（query）から出る（上位 10 の枠の件は 1 枚あたり平均 train 86.0・val 81.8 件）ので、4.1 は D0 と同じ 300 件を使い、
      上位 10 の外の枠の持つ手を「なし」にした
    $ python $A/tools/sig_build.py signals --scores orig --hands sideonly --report $A/b_signals_orig_sideonly.json
    $ python $A/tools/sig_build.py shuffle --scores orig --report $A/b_shuffle_orig.json
      D0r・HS・HELD・d3・graph/DGH・D0-RT の train・val: 値の集まりの hash が元と一致、対応表のとおりの行、変わった割合 train 1.0・val 0.9987。
      恒等の並べ替えで変わった割合 0.0（d_pass・d_control_pass true）

### B-6 GPU を使わない対照（d・e・f・g。元の点数の信号で取った。3.4 の点数の信号ができたら d・f を取り直す）

    $ CUDA_VISIBLE_DEVICES="" python $A/tools/b_controls.py d --scores orig --out $A/b_ctrl_d_orig.json
      HS・hs_HS の 3 slot の最大 = D0r、SPLIT・hs_SPLIT の前後の最大 = D0r、HELD・hs_HELD ≤ D0r、hs_s2 の先頭 275 次元 = s2（train・val とも true）
      持つ手だけ入れ替えで変わったフレームの割合: HS train 0.996・val 0.988、HELD 0.123・0.279、SPLIT 0.234・0.543、s2 の持つ手 0.9996・0.9968
      対照（恒等の並べ替えで作り直す）: HS・HELD・SPLIT の変わった割合 0.0
    $ … b_controls.py f --scores orig --out $A/b_ctrl_f_orig.json
      SPLIT の前後の最大 = D0r、HS のその他用 = SPLIT の後半（train・val とも true）
      対照: 状態を 1 件（train フレーム 17 の枠 1、val フレーム 0 の枠 9。なし → 左手）SPLIT の側だけ書き換えると後者が外れる。
            前者は状態に依らず成り立つ形なので、点数を 1 件 0 にした写しで外れることを示した
    $ … b_controls.py g --out $A/b_ctrl_g.json
      表を作った枠の動画: 全体 = Fold A の train 10 動画、H1 = 01・06・11・12・15、H2 = 02・03・08・13・14（それぞれ学習の動画に含まれる）。
      数えた枠 全体 38,546・H1 18,809・H2 19,737。対照: val の枠を 1 つ混ぜると「表を作る枠に学習の外の動画がある: ['09']」で落ちる。
      s = 0 の R-Hb と同じ重みの R-E の出力の最大差 0.0、s = 0.5 では 4.06
    $ … b_controls.py e --out $A/b_ctrl_e.json
      a = 0（q は乱数）の mAP 0.7273450248398429 = 保存済みの上位 300 件の値 = common.DET_RECORD、クラス別も一致。標的群 0.7951・陰性対照群 0.6727
      対照: a = 1 で 0.0204、a = 0.125 で 0.7118

### B-7 GPU の前（hold4.py を止めた）

利用者の指示（12:2x JST、「直前に止め、後で立て直す (Recommended)」）に従い、GPU を使う最初の対照の直前に止めた。

    確かめた中身: PID 2607418〜2607423 の 6 本。exe = uv の cpython-3.11.16、cwd = /home/ubuntu/slocal2/vram_hold、
    argv = ['/home/ubuntu/slocal2/m2/.venv/bin/python', 'hold4.py', '0'|'1', '0.17', '4']、親 1。子が 4 本ずつ（計 24 本、各 CPU 約 92%）
    nvidia-smi の計算のプロセスはこの 6 本だけ（各 7.2〜9.1 GiB）。ほかの計算のプロセスは無い（G1 の compute の項）
    12:52:48 JST  kill -TERM 2607418 2607419 2607420 2607421 2607422 2607423   （PID を名指し。名前の一致では探していない）
    12:52:49 JST  hold4.py の残り 0 本（子も終わった）。GPU0 39 MiB・GPU1 37 MiB、計算のプロセス 0
    12:53:05 JST  [gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:32:03（1923 秒、2026-12-15 12:21:02 JST 〜 12:53:05 JST、判定 33 回）
                  [gpu-acquire] 埋めていたもの: GPU0・GPU1 とも hold4.py の 3 本（上の 6 本）。[gpu-acquire] 止めた常駐: なし
    $ make task-preflight TASK=T-2026-12-15-grasp-hand-pipeline-a-bengio
      RESULT: 7 PASS / 0 WARN / 7 SKIP / 0 FAIL（exit 0）。P11 gpu_free PASS「必要 2 枚に対し、埋まりも常駐も無い GPU が 2 枚: GPU0, GPU1」
      SKIP: P2 cuda_ext_loaded・P3 deterministic_flags（plan.env.preflight に記載なし）、P4・P5・P13・P14（kind=analysis）、P12（参照なし）

### B-8 完了判定 c（零で初期化した界面、元の点数の信号で形を確かめた。3.4 の点数の信号で取り直す）

    $ CUDA_VISIBLE_DEVICES=0 python $A/tools/b_controls.py c --scores orig --out $A/b_ctrl_c_orig.json      （29.6 秒）
      158 件（W2・full × T1〜T4・M1〜M4・S1・S2 の全腕 37、G の段数 1・2 の 10、ALL の 16 の組 × 空・予測 32）で、
      学習前の val の最終段のロジットと時間ヘッド単独（W2: 確定の工程塔の時間ヘッドの重みを TO の構造で読んだ写し、full: seed 42 で作った TeCNO）の差が 0.0（c_pass true）
      対照: 零で初期化した層を乱数にすると、入力のある腕は全て変わる（c_control_pass true）。空の腕は concat・attn（入力 0 か トークン 0 個）では変わらず、
      film（T3）・logit_corr（M2・M4）・graph（G）では bias で変わる（W2 で 0.083〜0.140、full で 0.0032〜0.113）

### B-9 試走（置き場 `$O/smoke`。plan と集計の対象外）

    GHP_STORE=$O/smoke GHP_SIGNALS=$O/signals [GHP_SCORES=orig] で、rc1g_train（R-Hab、2 epoch、--batch-eval 4、43 秒）、
    ph_train（TO・T1 空・T4 空・T3 予測(D0)・T2 入れ替え・M2 持つ手だけ入れ替え（full、3 epoch）、G-L2 DGH-U・ALL T4M2 予測・S2 予測（W2、2 epoch））が完走。
    full の T1 空・T4 空の 3 epoch の値 0.448510 は TO 単独の 0.448510 と同じ。full を 2 epoch にすると cosine の T_max = 0 で止まる（L = 50 では起きない）

### G2（Task B の後）

b〜g の対照が両方向で働く: b（B-2）、c（B-8）、d（B-5 の入れ替え・B-6 の持つ手だけ入れ替え）、e・f・g（B-6）が全て pass、対照も全て期待どおりに外れた → **G2 pass**。

## C・D. 再判定 1 と工程塔（Task C・D）

    12:56:32 JST  run_queue.sh rc1_search.txt GPU0 並行 4（18 本: 6 腕 × 3 水準、seed 42）、head_search.txt GPU1 並行 3（TO 単独の 3 水準、seed 42）
    12:56:32〜12:58:58 JST  TO 単独の探索（GPU1 並行 3）: seed 42 の ×1/3 0.836141（epoch 38）・×1 0.844473（13）・×3 0.852009（7）→ ×3 を採る
    12:59:xx〜13:00:4x JST  TO 単独の残りの seed（×3）: seed 123 0.868774（5）・seed 456 0.890651（6）
                  12-07（andrew）の TO 単独の seed ごとの値 0.8520094518539515・0.8687740548223621・0.8906514896917457 と表示の桁まで同じ（全桁の比較は aggregate）
    13:00:58 JST  run_queue.sh ph_search_orig.txt GPU1 並行 6（54 本: W2・full × T1 空・予測(D0)、T2 の 3 腕、T3 空・予測(D0)、T4 空・予測(元)、3 水準、seed 42）
                  3.4 の点数を使う構成（72 行）は plan.py が「3.4 の点数の信号がまだ無い」で飛ばした
    13:00:58〜13:43:08 JST  ph_search_orig 54 本が全て rc=0。全体の空（T1・T2・T3・T4）の seed 42 の 3 水準は TO 単独と表示の桁まで同じ（0.836141・0.844473・0.852009）
                  全体の T1 予測(D0) の ×1 は 0.8444733029374463 で TO 単独と全桁が同じだった。val の確率を比べると、最良 epoch 13 の確率の差の最大 0.0316（動画 09）・0.0169（10）、
                  argmax の不一致 0 件。界面は学習で動いていて、最良 epoch のフレームの判定が偶然すべて同じだった（最後の epoch では 10 の 0.10% が違う）
    13:43:12 JST  run_queue.sh ph_seeds_orig.txt GPU1 並行 6（36 本: 上の 18 構成 × seed 123・456、採った水準）
    13:5x JST  道具の誤りを直した: gp_common が 12-07 の道具の置き場を sys.path の先頭に入れるため、本契約の道具から `import plan` すると 12-07 の plan.py が読まれていた
                  （aggregate.py の試走で `module 'plan' has no attribute 'SCOPES'` で発見）。12-07 と名前が重なるのは plan・aggregate・report・a_materials・b_default_path で、
                  これを import するのは本契約の aggregate.py と report.py だけ。学習の道具（ph_train・rc1g_train・sig_build・b_controls）は重なる名前を import しないので、
                  既に回した run の結果には影響しない。gp_common で本契約の道具を sys.path の先頭へ置き直した
    13:5x JST  aggregate.py の試走（--partial、出力は scratchpad）: TO 単独の bengio の seed ごとの値は 12-07（andrew）の値と全桁で一致（3 seed とも。`andrew_TO_runs`）。
                  工程の値を val の確率から測り直した値は 19 構成の全 run で run の記録と全桁で一致
    13:43:12〜14:1x JST  ph_seeds_orig 36 本が全て rc=0
    14:11:27 JST  run_queue.sh rc1_seeds_a.txt GPU1 並行 2（seed 42 の 3 水準が揃った 4 腕の seed 123: R-E ×3・R-Ha ×3・R-Has ×1/3・R-Hb ×3。plan.choose で採った水準。
                  plan.py の rc1_seeds は 6 腕が揃わないと止まるので、同じ書式の命令を plan の choose で作った）。CPU が律速なので、GPU0 の探索の残りと並べて回す
    14:34 JST  rc1_search 16/18。R-Hbs の seed 42 の 3 水準: ×1/3 0.727304・×1 0.726610・×3 0.727585 → ×3。run_queue.sh rc1_seeds_b.txt GPU0 並行 1（R-Hbs ×3 seed 123）
    14:56:50 JST  rc1_search 18 本が全て rc=0。seed 42 の ×1/3 / ×1 / ×3（overall mAP）:
                  R-E 0.727305 / 0.726645 / 0.728458、R-Ha 0.728373 / 0.728153 / 0.728684、R-Has 0.727458 / 0.727039 / 0.726637、
                  R-Hb 0.727355 / 0.726644 / 0.727945、R-Hbs 0.727304 / 0.726610 / 0.727585、R-Hab 0.728404 / 0.728122 / 0.727962。18 本とも選んだ a = 0.125（格子の下限）
    14:57 JST  run_queue.sh rc1_seeds_c.txt GPU0 並行 1（R-Hab ×1/3 seed 123）
    15:10:41 JST  rc1 の seed 123 の 6 本が全て rc=0: R-E 0.728991（最良 epoch 40）・R-Ha 0.728978（3）・R-Has 0.727558（1）・R-Hb 0.728338（25）・R-Hbs 0.727887（25）・R-Hab 0.728447（50）
    15:1x JST  aggregate.py --partial（出力は scratchpad）。2 seed の平均の overall mAP: R-E 0.728724・R-Ha 0.728831・R-Has 0.727508・R-Hb 0.728141・R-Hbs 0.727736・R-Hab 0.728426（R0 0.727345）
                  6 章の規則（候補 R-E・R-Ha・R-Hb・R-Hab、小数第 4 位で 0.7287・0.7288・0.7281・0.7284）→ **R-Ha**。やり直しで同じ、対照（R-Ha の値を 1 下げる）で R-E に変わる
                  検出の物差し w（6 構成）0.000229
                  未収束の印: R-Ha ×3 seed 42（最良 epoch 47 > 45）と R-Hab ×1/3 seed 123（50）。rc1 の「群」は 3 章の学習する 6 条件と読む
    15:1x JST  run_queue.sh x2_rc1.txt GPU0 並行 2（R-Ha ×3 seed 42・R-Hab ×1/3 seed 123 を 100 epoch で 1 本ずつ）
                  run_queue.sh rc1_cf.txt GPU1 並行 2（R-Ha ×3 seed 42 の H1・H2、50 epoch）。二倍が上回れば群を二倍で回し直すので、その場合は使わない先回りの run になる
    15:31:08 JST  rc1_cf 2 本が rc=0: R-Ha H1（学んだ半分 H1、点数を出す半分 H2）val 0.729530（最良 epoch 14）、H2 0.727509（5）。a はどちらも 0.125
    15:31 JST  sig_build.py rescore --full-run ghp_rc1_006_R-Ha_lr3_L50_seed42 --cf-runs ghp_rc1_025（H1）ghp_rc1_027（H2）→ b_rescore.json
                  a = 0.125（seed 42 の全体の run の best_a）。train 9,657 フレーム（H2 の枠は H1 の run、H1 の枠は H2 の run、重なり 0・欠け 0）、val 1,515 フレーム（全体の run の val_q_best）
                  点数の変化の絶対値の平均 train 0.003966・val 0.003784。q_train sha256 35a6f2a6…、q_val 2bc8e182…
    15:3x JST  sig_build.py signals --scores rescored --hands sideonly（7.6 秒）→ b_signals_rescored.json。shuffle --scores rescored（4.5 秒）→ b_shuffle_rescored.json: d_pass true・対照 true
                  （変化率 train 1.0・val 0.9987）。D0-RT の入れ替えは元の点数のときと sha256 が同じ（点数に依らない）
    15:3x JST  対照を 3.4 節の点数で取り直した。d → b_ctrl_d_rescored.json: d_hs_pass true・対照 true（持つ手だけ入れ替えで変わったフレームの割合 HS 0.998/0.991、HELD 0.124/0.284、SPLIT 0.224/0.515。恒等で 0）
                  f → b_ctrl_f_rescored.json: f_pass true・対照 true。c（GPU1、受け取り手 = TO seed 42 の選んだ checkpoint ghp_ph_003）→ b_ctrl_c_rescored.json: 158 件 c_pass true・対照 true（28.7 秒）
                  二倍の run（x2_rc1）が上回れば、これらは作り直す
    15:44:59 JST  x2_rc1 2 本が rc=0: R-Ha ×3 seed 42 の 100 epoch 0.728799（最良 epoch 86）> 50 epoch 0.728684（47）、R-Hab ×1/3 seed 123 の 100 epoch 0.728788（63）> 50 epoch 0.728447（50）
                  → 未収束の印の規則（12-07 の SPEC 2.2 節）どおり、再判定 1 の群（3.3 節の学習する 6 条件）を二倍の長さで回し直す。x2_decisions.json の "rc1:det" に記録
                  15:31 に作った 3.4 節の点数・信号・対照（一倍の R-Ha から作ったもの）は使わず、二倍の選定の後に作り直す。工程塔の 3.4 節の点数を使う構成はまだ一本も回していない
    15:4x JST  plan.py に再判定 1 の群の二倍（x2_group の "rc1:det"）と、二倍のときの交差適合（rc1_cf が x2_decisions.json を読んで 100 epoch と二倍の水準を使う）を足した
    15:5x JST  run_queue.sh x2_rc1_search_g0.txt GPU0 並行 3（9 本）・x2_rc1_search_g1.txt GPU1 並行 3（8 本）: 6 条件 × 3 水準 × seed 42 の 100 epoch のうち、済んだ R-Ha ×3 を除く 17 本
    16:44:45〜16:45:47 JST  二倍の探索の 1 回目 6 本が rc=0（約 59 分）: R-E ×1/3 0.727305（最良 epoch 1）・×1 0.727226（73）・×3 0.729799（100）、
                  R-Hb ×1 0.726999（73）・×3 0.729152（57）、R-Hbs ×1/3 0.727304（1）。R-E は ×3 を採る（seed 42 の ×3 は 100 epoch でも最良が最後の epoch で印が付く。
                  二倍は一度だけ回す規則と読み、それ以上は延ばさない。印は報告に書く）。2 回目の 6 本が 16:45 に始まった
    16:4x JST  run_queue.sh x2_rc1_seeds_a.txt GPU1 並行 1（R-E ×3 seed 123、100 epoch）
    17:50:39〜17:51:28 JST  二倍の探索の 2 回目 6 本が rc=0（約 66 分）: R-Ha ×1/3 0.728373（17）・×1 0.728153（5）→ ×3（0.728799）を採る、
                  R-Hbs ×1 0.726768（100）・×3 0.727585（10）→ ×3 を採る、R-Has ×1/3 0.727458（1）、R-Hab ×1/3 0.728404（17）。
                  最良 epoch が 50 以下の run は 50 epoch の run と値が全桁で同じ（学習率が一定なので最初の 50 epoch は同じ計算）
    17:5x JST  run_queue.sh x2_rc1_seeds_b.txt GPU0 並行 2（R-Ha ×3・R-Hbs ×3 の seed 123、100 epoch）。3 回目の 5 本は 17:50 に始まった
    17:52:52 JST  R-E ×3 seed 123（100 epoch）が rc=0: 0.729191（最良 epoch 66）
    18:57:42 JST  二倍の探索の 3 回目 5 本が rc=0（約 67 分）: R-Has ×1 0.727039（1）・×3 0.726637（15）→ ×1/3 を採る、R-Hb ×1/3 0.727355（1）→ ×3 を採る、
                  R-Hab ×1 0.728122（5）・×3 0.728269（100）→ ×1/3 を採る（seed 123 の ×1/3 は 15:44 の確かめの run ghp_rc1_028 が該当）。二倍の探索 18 本が揃った
    18:58 JST  run_queue.sh x2_rc1_seeds_c.txt GPU1 並行 2（R-Has ×1/3・R-Hb ×3 の seed 123、100 epoch）。最後の 2 本なので評価の並列を --batch-eval 8 にした
                  （評価の子の処理の数だけが違い、(epoch, a) ごとの評価は同じ計算。値は変わらない）
    18:57:49〜18:57:53 JST  R-Ha ×3 seed 123 0.728978（3）・R-Hbs ×3 seed 123 0.727887（25）（100 epoch、rc=0。どちらも最良 epoch が 50 以下で 50 epoch の run と同値）
                  この時点の 2 seed の平均: R-E 0.729495・R-Ha 0.728889・R-Hab 0.728596。R-Hb は seed 42 の 0.729152 だけ。R-Hb の seed 123 が 0.729948 以上でないと R-E が選ばれる
    18:59 JST  先回り: run_queue.sh x2_rc1_cf_RE.txt GPU0 並行 2（R-E ×3 seed 42 の H1・H2、100 epoch）。R-Hb が選ばれたら使わない（計画外の完了として報告する）
    19:27:34 JST  R-Has ×1/3 seed 123 0.727558（1）・R-Hb ×3 seed 123 0.728680（88）（100 epoch、rc=0）。再判定 1 の二倍の群 24 本が揃った
    19:2x JST  aggregate.py --partial: 2 seed の平均（100 epoch）R-E 0.729495・R-Ha 0.728888・R-Has 0.727508・R-Hb 0.728916・R-Hbs 0.727736・R-Hab 0.728596（R0 0.727345）
                  6 章の規則（小数第 4 位で R-E 0.7295・R-Ha 0.7289・R-Hb 0.7289・R-Hab 0.7286）→ **R-E**。やり直しで同じ、対照（R-E の値を 1 下げる）で R-Ha に変わる
                  検出の物差し w（6 構成、100 epoch）0.000270。先回りの R-E の交差適合（18:58 開始）をそのまま使う
    19:41:25 JST  R-E の交差適合 2 本（100 epoch、×3、seed 42）が rc=0: H1 val 0.728360（14）・H2 0.726234（1）
    19:41 JST  sig_build.py rescore --full-run ghp_rc1_034_R-E_lr3_L100_seed42 --cf-runs ghp_rc1_051（H1）ghp_rc1_052（H2）→ b_rescore.json を作り直した
                  a = 0.125。train 9,657（H2 の枠は H1 の run、H1 の枠は H2 の run）、val 1,515。点数の変化の絶対値の平均 train 0.003884・val 0.003754。
                  q_train sha256 9ea47215…、q_val 88ffb1cc…（15:31 の一倍の R-Ha の版 35a6f2a6…・2bc8e182… を置き換えた）
    19:42 JST  signals --scores rescored（sideonly）・shuffle --scores rescored を作り直し、対照を取り直した: shuffle d_pass true・対照 true、
                  d（持つ手だけ入れ替え）true・対照 true、f true・対照 true、c 158 件 true・対照 true（受け取り手は TO seed 42 の選んだ checkpoint）
    19:43 JST  run_queue.sh ph_search_resc_g0.txt GPU0 並行 7・ph_search_resc_g1.txt GPU1 並行 7（3.4 節の点数を使う 72 構成 × 3 水準 × seed 42 = 216 本、行を交互に分けた）
    19:42〜19:44 JST  終わりの試験 `python -m pytest tests/ -q -p no:cacheprovider`（dp_model.py の変更を含む作業ツリー）→ 11 failed, 1058 passed（107 秒）。
                  失敗の名前は開始時の 11 件と全て同じ
    19:45:28〜19:53:48 JST  完了判定 k: 既存の置き場（$O を除く）の sha256 を開始時と同じ命令で取り直した（xargs の並列だけ 8 → 4、nice 10）→ $O/store_manifest_end.sha256
                  15,490 行（開始時と同じ）。違うのは 1 件だけ: ./T-2026-11-06-grasp-pilot-d-rerun/logs/gpu_watch.csv（d1efdb67… → 7fee46bb…）
                  出どころ: 本契約より前から動いている `bash experiments/analysis/grasp_pilot_d_rerun/taskD/gpu_watch.sh`（PID 1505649、親 1、経過 38 日）が
                  1 分ごとに nvidia-smi の値を追記している。開始時の中身は今のファイルの先頭 110,377 行（最後の行 `2026-12-15 12:30:34,…`）と sha256 が一致し、
                  その後ろに行が足されただけ。本契約は書いていない。GPU の計算の処理ではない（bash と nvidia-smi）ので止めていない
                  sha256sum のエラー（wandb の latest-run がディレクトリ）は開始時と同じ 1,918 バイト
    19:56:56 JST  b_controls.py h を足す形で直した（読んだ動画の対照に、写した材料 $O/inputs のフレームの一覧と、工程の run の保存した val の確率の鍵を加えた）。
                  途中の試し（scratchpad）: 101 ファイル、和は 01・02・03・06・08・09・10・11・12・13・14・15、test 無し、h_pass true・対照 true。最後に取り直す
    21:04:34 / 21:05:57 JST  ph_search_resc の 2 本の待ち行列が queue done。216 本すべて rc=0（失敗 0）
                  この時点の未収束の印（plan.py cmds x2）: W2 M1 hs ×3 seed 42 の 1 件
    21:06 JST  plan.py cmds ph_seeds → 144 本（72 構成 × seed 123・456、採った水準）。行を交互に分け、run_queue.sh で GPU0・GPU1 に並行 7 ずつ
    21:09:14 JST  plan.py cmds x2 → 1 本（W2 M1 持つ手だけ入れ替え ×3 seed 42 を 100 epoch）。run_queue.sh x2_ph_a.txt GPU0 並行 1（seed の待ち行列と並べた）
    21:20:39 JST  x2_ph_a（W2 M1 持つ手だけ入れ替え ×3 seed 42、100 epoch）rc=0: 0.8449250126943301（最良 epoch 50）= 50 epoch の run と全桁で同じ（最良 epoch も 50）
                  → 上回らない。M1:W2 の群は回し直さない
    22:01:16 / 22:03:32 JST  ph_seeds_resc の 2 本の待ち行列が queue done。144 本すべて rc=0（失敗 0）
    22:04 JST  aggregate.py --partial（出力は scratchpad）: 6 章の ALL の組 → W2 は T3M2（T: T1 0.8268・T2 0.8363・T3 0.8487・T4 0.8376、M: M1 0.8520・M2 0.8527・M3 0.8286・M4 0.8172）、
                  全体は T1M2（T: T1 0.8650・T2 0.8521・T3 0.8634・T4 0.8595、M: M1 0.8655・M2 0.8700・M3 0.8646・M4 0.8694）。
                  新しい未収束の印（plan.py cmds x2）: W2 T1 予測(D0r) ×3 seed 456・W2 T4 予測(3.4) ×3 seed 123・W2 G-L1 空 ×3 seed 123
    22:04:49 JST  run_queue.sh x2_ph_b_g0.txt GPU0 並行 2（W2 T1・T4 の 2 本）・x2_ph_b_g1.txt GPU1 並行 1（W2 G-L1 空）、いずれも 100 epoch
                  W2 の ALL の組は、W2 の T1・T4 の群が二倍で回し直しになると値が替わりうるので、二倍の判定の後に回す
    22:05:08 JST  plan.py cmds ph_search --scopes full --groups ALL --all full:T1M2 → 6 本（空・予測 × 3 水準、seed 42）。run_queue.sh all_search_full.txt GPU1 並行 6
                  （全体の学習範囲には印が無いので組は替わらない）
    22:10:41 JST  x2_ph_b の 3 本と all_search_full の 6 本が全て rc=0。二倍（100 epoch）と一倍（50 epoch）:
                  W2 T1 予測(D0r) ×3 seed 456: 0.8437491124865674（最良 epoch 52）> 0.8407586354556118（49）→ 上回る
                  W2 T4 予測(3.4) ×3 seed 123: 0.8576303591877313（58）> 0.8476728595078908（49）→ 上回る
                  W2 G-L1 空 ×3 seed 123: 0.8319238934448896（49）= 一倍と全桁で同じ（49）→ 上回らない。G:W2 は回し直さない
                  （W2 は学習率が一定なので、最良 epoch が 50 以下なら二倍の run は一倍と同じ値になる）
                  全体の ALL-T1M2 の seed 42: 空 ×1/3 0.833813・×1 0.844473・×3 0.847685 → ×3、予測 ×1/3 0.838699・×1 0.844473・×3 0.852362 → ×3
    22:1x JST  x2_decisions.json に "T1:W2"・"T4:W2" を足した（決めた時点で二倍の群の値は見ていない）。M1:W2・G:W2 は上回らないので書かない（aggregate の x2_runs に残る）
    22:12 JST  plan.py cmds x2_group --x2-groups T1:W2 T4:W2 → 24 本（8 構成 × 3 水準 × seed 42、100 epoch）。run_queue.sh で GPU0・GPU1 に 12 本ずつ並行 6
                  plan.py cmds ph_seeds --scopes full --groups ALL --all full:T1M2 → 4 本（空・予測 × seed 123・456、×3）。run_queue.sh all_seeds_full.txt GPU0 並行 2
    22:2x JST  report.py に二倍の群の注記・L の列・回し直す前の 50 epoch の参考表・決定の表を足した。aggregate.py の誤りを直した:
                  工程の群の一倍の参考（process_1x_reference）を構成名で持っていたため process_rows が読み飛ばし空になっていた → 鍵を元の組のまま持つ（rc1 の側は元から組）。
                  集計と選定の値は変わらない（参考の表だけに効く）
    22:33 JST  x2_group_search の 24 本と all_seeds_full の 4 本が全て rc=0。W2 の二倍の seed 42 で採った水準: T1 空 ×3・予測(D0) ×3・予測(D0r) ×3・入れ替え ×1/3、
                  T4 空 ×3・予測(元) ×3・予測(3.4) ×3・入れ替え ×3。全体の ALL-T1M2（3 seed）: 空 0.8685・予測 0.8680、印なし
    22:33:3x JST  plan.py cmds x2_group --x2-groups T1:W2 T4:W2 → 14 本（seed 123・456。印の確かめの 2 本（T1 予測(D0r) ×3 seed 456・T4 予測(3.4) ×3 seed 123）は
                  採った水準と同じなので使う）。run_queue.sh で GPU0・GPU1 に 7 本ずつ並行 7
    22:44:29 JST  x2_group_seeds の 14 本が全て rc=0。印の付いた構成は無い（plan.py cmds x2 が空）
    22:4x JST  aggregate.py --partial: W2 の ALL の組は二倍の値でも T3M2（T: T1 予測(D0r) 0.8313・T2 0.8363・T3 0.8487・T4 予測(3.4) 0.8409、M2 0.8527）
    22:45:11 JST  plan.py cmds ph_search --scopes W2 --groups ALL --all W2:T3M2 → 6 本。run_queue.sh all_search_W2.txt GPU0 並行 6
    22:45:22 JST  完了判定 b を最後の状態で取り直した（dp_model.py の md5 801b5330…、CPU）:
                  $ python $A/tools/b_default_path.py compare --snapshot $O/b/b_snapshot_before.npz --out $A/b_default_path_end.json
                  → 18 鍵が全て差 0.0、陽性対照 multi の差 0.186・0.178（12:5x の結果と同じ）
    22:50:01 JST  all_search_W2 の 6 本が全て rc=0。W2 の ALL-T3M2 の seed 42 で採った水準: 空 ×3・予測 ×1/3
    22:50:13 JST  plan.py cmds ph_seeds --scopes W2 --groups ALL --all W2:T3M2 → 4 本。run_queue.sh all_seeds_W2.txt GPU1 並行 4
    22:53:30 JST  all_seeds_W2 の 4 本が全て rc=0。plan.py cmds x2 は空（未収束の印の残りなし）。本契約の GPU の run はこれで全て終わった。計算のプロセス 0 件
                  run の総数 569（ghp_ph 517・ghp_rc1 52。L50 501・L100 68）。失敗した run 0 件

## E. 集計と報告（Task E）

    22:53 JST  $ .venv/bin/python $A/tools/aggregate.py   （--partial なし）→ $A/values.json・$A/aggregate.json
                  選定: 3.4 の点数 R-E、ALL W2 T3M2・全体 T1M2。選び直し（j）reselect_same true。対照（選んだ値を 1 下げる）: R-E → R-Ha、W2 T3M2 → T4M2、全体 T1M2 → T3M2
                  物差し w: 工程 0.023666970606455638（95 構成）・検出 0.0002695836765357664（6 構成）。同じ値の組を一つに数えると工程 0.0231（70 構成、記述だけ）
                  i: 計画 499 = 完了 499、未完了 0、計画外 0。対照（記録を一件外す）で未完了 1
                  工程の値を val の確率から測り直した値は全 run で記録と全桁一致（record mismatch 0 件）。TO 単独は 12-07（andrew）と 3 seed とも全桁一致
                  集計に入らない run 70 本の内訳: 二倍で回し直した群の一倍の run（rc1 24・W2 の T1/T4 40、参考の表に残す）、使わなかった先回り（R-Ha の 50 epoch の交差適合 2）、
                  3.4 の交差適合（R-E の 100 epoch 2、REPORT の交差適合の表）、上回らなかった二倍の確かめ（W2 M1 持つ手だけ入れ替え・W2 G-L1 空の 2）
    22:53 JST  $ .venv/bin/python $A/tools/report.py → $A/REPORT.md（386 行）
    22:54:34 JST  完了判定 h: $ .venv/bin/python $A/tools/b_controls.py h --out $A/b_ctrl_h.json
                  信号・写した材料の npz 101 件と工程の run の val の確率 1,034 件の動画の和 = 01・02・03・06・08・09・10・11・12・13・14・15（Fold A の train ＋ val）、test 0、h_pass true。
                  対照: 04 を混ぜると ok false（h_control_pass true）
    22:54:38 JST  完了判定 k の補い: 19:45:28 の目印より新しいものを既存の置き場（$O を除く）で探した
                  $ find . -path ./grasp_hand_pipeline_a -prune -o -newer <marker> -print → ./T-2026-11-06-grasp-pilot-d-rerun/logs/gpu_watch.csv の 1 件だけ
                  件数はファイル 14,579 ＋ symlink 933 = 15,512（開始時と同じ）。gpu_watch.csv は 111,623 行、先頭 110,377 行の sha256 は開始時の d1efdb67… と一致（追記だけ）
    23:0x JST  同じ値になった別の腕の対（aggregate の yardstick.process_unique.duplicates）で、信号が界面に届いていることを保存した val の確率で確かめた（scratchpad の一回きりの命令）:
                  W2 M1 予測 vs 入れ替え・W2 S2 予測 vs 持つ手だけ入れ替え・W2 M2 予測 vs W2 T2 空・W2 T3 予測(D0r) vs W2 ALL-T3M2 予測 の各 3 seed（12 対）で、
                  確率の差の最大 0.00021〜0.0059（0 でない）、argmax の不一致 0/1,515。どれも ×1/3・最良 epoch 1。界面は学習で動いていて、最良 epoch のフレームの判定が同じだった
                  （13:5x の全体の T1 予測(D0) ×1 と同じ型の一致）
    23:1x JST  README.md・docs/experiment_log.md・tasks/inbox.d/T-2026-12-15-grasp-hand-pipeline-a-bengio.md に追記した
    23:1x JST  $ source .venv/bin/activate && make forbidden-check TASK=T-2026-12-15-grasp-hand-pipeline-a-bengio
                  → status pass、violations []、changed 45・checked 45、permitted 37 件は全て experiments/analysis/grasp_hand_pipeline_a/ の下（契約の allow_write により許可）。
                  ほかの 8 件（README.md・docs/experiment_log.md・scripts/stage2pilot/dp_model.py・tasks/<id>/ の 4 件・tasks/inbox.d/<id>.md）は禁止領域の外
    22:59:12〜23:00:39 JST  最後の試験（全ての道具の変更の後）`python -m pytest tests/ -q -p no:cacheprovider` → 11 failed, 1058 passed（83 秒）。失敗の名前は開始時の 11 件と全て同じ
    23:1x JST  report.py に同じ値の構成の集まりを足し、REPORT.md を書き直した（397 行。数値は 22:53 の aggregate.json のまま）

## 送出（完了判定 l）

    23:0x JST  $ git commit（565aa81d）→ $ git push -u origin feat/grasp-hand-pipeline-a-bengio（終了コード 0。HEAD = origin の先頭 565aa81de8c6…）
    23:0x JST  $ gh pr create --base phase0 --head feat/grasp-hand-pipeline-a-bengio …（終了コード 0）→ https://github.com/takuya3h/m2/pull/340
    $ gh pr view 340 --json number,state,isDraft,baseRefName,headRefName,url
      number=340 state=OPEN isDraft=false base=phase0 head=feat/grasp-hand-pipeline-a-bengio url=https://github.com/takuya3h/m2/pull/340
    アプリの PR 監視に #340 が結び付いていることを確かめた（mergeable MERGEABLE、CI の検査 0 件）
    PR 番号を RESULT.md・result.yaml に入れて 2 度目の commit と push を行う
