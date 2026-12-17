# audit — T-2026-12-15-grasp-hand-towers-rebuild-tool15

ホスト andrew（`hostname` = Andrew）、repo `~/slocal2/m2`、分岐 `feat/grasp-hand-towers-rebuild-tool15`。時刻は JST。
`$S` = `/home/ubuntu/slocal2/stage2pilot_store`、本契約の保存先 `$O` = `$S/grasp_hand_towers_tool15/`（開始時に無く、本契約が作る）。

## 0. 始める（手順書 0〜4）

- 開始時の分岐 `feat/dia-p2t-offline-test-andrew`（前の契約の分岐）。`feat/grasp-hand-towers-rebuild-tool15` は手元にも遠隔にも無く、
  `tasks/T-2026-12-15-grasp-hand-towers-rebuild-tool15` の履歴も無い。`.sync-pause` は無い
- 分類器（`scripts/task_start_classify.py --auto`、比較先 origin/phase0 8eb7a132）: 追跡下の変更 0、未追跡・起点に無い 1
  （`experiments/analysis/dia_p2t_offline_test/lr_check.json`）→「自動で処理して通す」
- `make task-start AUTO=1`:

      [task-start] 自動: 無視の一覧（.git/info/exclude）に 1 行を足した（印「# task-start T-2026-12-15-grasp-hand-towers-rebuild-tool15 2026-12-15 11:06:46 JST」）: /experiments/analysis/dia_p2t_offline_test/
      [task-start] 自動: 戻すには、その印の行と下の 1 行を消す
      [task-start] 分岐を作成: feat/grasp-hand-towers-rebuild-tool15（起点 origin/phase0）
      [task-start] .sync-pause を作成（報告まで終えたら make task-release TASK=T-2026-12-15-grasp-hand-towers-rebuild-tool15 END=complete）
      [task-start] 完了。

  目印は本契約が置いた（中身は task_id と branch の 2 行）。稼働中の `~/bin/m2-sync.sh` は目印に対応済み（`grep -c sync-pause` = 5）
- `make task-validate`: `OK`（終了コード 0、WARN なし）
- `make task-restamp`（表示だけ）: runindex_commit 036d6a60 → 036d6a60、counts 同じ、conventions_rev 2d946b07 → 2d946b07、
  注入する節のうち変わったもの「なし」、`restamp: 変更なし（書き換えない）`。`meta.amendments` に足していない
- GPU: 開始時、GPU 0・1 に `~/.cache/m2-gpu-hold/busy_hold.py`（計算つきの排他確保の常駐。記録 `~/.cache/m2-gpu-hold/andrew.json` に 6 本）が
  載っていた（各 10.9〜12.3 GiB、使用率 100 %）。利用者の指示「いまの GPU 占有プロセスは消すこと」（2026-12-15）。
  6 本は記録と実体（`/proc/PID/exe` と argv）が一致する道具の常駐だったので、手順書どおり `make gpu-acquire` が止めた（下の道具の追記）。
  ほかのプロセスは止めていない
- `make task-preflight`: 7 PASS / 0 WARN / 7 SKIP / 0 FAIL。SKIP は P2 cuda_ext_loaded・P3 deterministic_flags（契約に記載なし）、
  P4・P5・P13・P14（exp のみ）、P12（解決する参照なし）

### gpu-acquire（2026-12-15 11:07:40 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:03（3 秒、2026-12-15 11:07:37 JST 〜 2026-12-15 11:07:40 JST、判定 2 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: GPU0 pid 865359（解放を確かめた（GPU0 の memory.used 23233 MiB）） / GPU0 pid 865484（解放を確かめた（GPU0 の memory.used 11946 MiB）） / GPU0 pid 865533（解放を確かめた（GPU0 の memory.used 16 MiB）） / GPU1 pid 865585（解放を確かめた（GPU1 の memory.used 24833 MiB）） / GPU1 pid 865654（解放を確かめた（GPU1 の memory.used 12330 MiB）） / GPU1 pid 865702（解放を確かめた（GPU1 の memory.used 16 MiB））
```

### 利用者の指示（実行中に受けたもの）

- 2026-12-15 11:0x JST「いまの GPU 占有プロセスは消すこと」→ 上の gpu-acquire で止めた 6 本が該当
- 2026-12-15 11:0x JST「契約の報告から、提案カードを除いた逸脱に関する報告を外すこと」→ 読み: 提案カードを通さなかったこと
  （SPEC §0.1 の利用者の決定 2026-12-07・2026-12-15）を、RESULT.md と result.yaml の逸脱に書かない。最後の応答で読みを確かめる

### 解決された参照（手順書 3）

`contract.inject_verbatim` の 7 節（prohibitions・issuer_cautions・env_p0・folds・split・crossfit・symmetry）は `context/conventions.md`
（`git log -1 -- context/conventions.md` = 2d946b07 = `contract.conventions_rev`）の原文を読み、要約せずに従う。
denominator・frozen_source・sigma_policy の参照は無い。`inputs.data.split_files`（`data/splits/ego_val.txt`）は SPEC §0 のとおり**参照しなかった**
（使う分割は conventions#folds の Fold A: train 01・02・03・06・08・11・12・13・14・15、val 09・10、test 04・05・07。`stage2pilot.common.fold_a()`）。

## Task A — 開始状態（G1）

記録の原本は `$O/start/`・`$O/trial/`・`$O/unchanged/`。ログの時刻のうち `date` の素の出力は UTC（JST = UTC + 9 h）。

### A-1 分岐・起点（`$O/start/a1_a2.txt`、2026-12-15 11:14 JST）

    feat/grasp-hand-towers-rebuild-tool15
    HEAD = merge-base(HEAD, origin/phase0) = origin/phase0 = 8eb7a1322e5a5d0de3c197eedb58ef9b905f6b0b（origin/phase0..HEAD は 0 件）

### A-2 開始前から在る未追跡

- task-start が無視の一覧へ足した `experiments/analysis/dia_p2t_offline_test/lr_check.json`（前の契約の残り）だけ。触れていない
- 開始後の未追跡は本契約の `tasks/<task_id>/`（SPEC.md・spec.yaml・audit.md）と `tasks/inbox.d/<task_id>.md`
- 本契約の置き場は開始時に空: `experiments/phase1/ght15_*` 0 件、`experiments/analysis/grasp_hand_towers_tool15/` は無い、`$O` は無い

### A-3 compute プロセス（`$O/start/a3_procs.json`・`a3_procs_during_trial.json`、道具 `scripts/grasppilot/proc_enum.py`）

    開始時（常駐を止めた後）: n_processes 109、gpu_pids []、n_compute 0
    対照: --match-exe /nonexistent/bin/python9 → count 0、--match-exe /usr/bin/zsh → count 5
    対照（自分の試走と評価の最中、11:2x JST）: n_compute 18、gpu_pids [1303215（trial）, 1303218（evalckpt）]。compute の 18 件はすべて本契約の ght15_tower.py（親 2 と DataLoader の子）
    nvidia-smi: GPU 0・1 とも 16 MiB、0 %、compute の行 0 件（開始時。常駐 6 本は手順 0 の gpu-acquire が止めた後）

### A-4 保存先の空き（`$O/start/a4_df.txt`）

    df -B1 /home/ubuntu/slocal2 → Available 1,232,230,440,960 B（使用 84%）

### A-5 試験と仮想環境（`$O/start/a5_pytest_start.txt`・`a5_fail_names.txt`・`a5_pkgs_*.txt`・`a5_venv_hash.txt`）

    $ CUDA_VISIBLE_DEVICES="" PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider -rfE --continue-on-collection-errors
    6 failed, 1058 passed, 5 skipped（46.38 s）
    失敗の名前: test_engines::test_mmdet_trainer_eval_recipe_in_metrics、test_fetch_task::test_rejects_unknown_file_name、
      test_research_logger の 4 件（test_log_run_idempotent、test_run_logging_invokes_log_run_on_finally、
      test_run_logging_no_double_post_on_normal_exit、test_run_logging_swallows_exception_in_user_block）（T-2026-11-20 の A-5 と同じ 6 件）
    $ uv pip list --python <venv>/bin/python --format freeze | sha256sum
    .venv 9c7be5c99d6b768ab3cfa5a0c2f479520b7486cffbd866de0f3759a6682f94c0（108 行）
    .venv-relation-detr a74c9c787e79f01405b27797cf5fa9b3ff3f3858caf65e641bec1a86dad5b090（72 行）（T-2026-11-20 の A-5 と一致）

### A-6 GPU（`$O/start/a6_gpu.csv`）

    0・1: NVIDIA RTX A6000、電力 300 W（既定 300、最大 300）、49,140 MiB

### A-7 契約の版（`$O/start/a7.txt`）

- `git log -1 -- context/conventions.md` = 2d946b07、`git log -1 -- runindex/` = 036d6a60。restamp の表示と一致し、差し替えない

### A-8 道具と材料（SPEC §1.3。`$O/start/a8_materials.txt`。sha256 の先頭 16 桁）

| 種類 | 経路 | 在否と要約値 |
|---|---|---|
| 道具 | `scripts/grasppilot/ghg_tower.py`・`g_train.py`・`g_bench.py`・`g_signals.py`・`ghg_graph.py`・`g5_train.py` | すべて起点で追跡下。1ba1326c…・ed189780…・356550c8…・f70b2d73…・0be2a0af…・6ef59077… |
| 道具 | `docs/analysis_scripts/hts_phase_tool_annotation_stats.py`（と `docs/hts_phase_tool_annotation_stats.md`） | 追跡下。ec4f60e2…（90b8f6fc…） |
| 道具 | `experiments/analysis/reclass1_offline_ptower_folda/tools/rc1_data.py`（と `rc_common.py`） | 追跡下。23ea4f75…（cd34c959…） |
| 注釈 | `data/annotations/egosurgery_hts/{hand_seg,tool_seg,hand_tool_seg}/{train,val}.json`、`hand_tool_seg/loss_mask/{train,val}.txt` | 在る（a8 に要約値） |
| 術具の bounding box の注釈 | `data/processed/joint_manifest/{train,val}.json`（統計の道具が使うもの）・`tool_categories.json`、検出塔の注釈 `data/annotations/egosurgery_tool_folds/A/instances_{train,val}.json` | 在る |
| HTS の元の注釈 | `data/raw/OpenSurgery_Dataset/00_master_annotations/annotations_raw/<動画>/annotations.json` | 01〜15 が在る。本契約は train と val の動画のものだけを開く |
| COCO instance の重みの写し | `$S/grasp_hand_graph/inputs/coco/mask2former_r50_…-41b088b6.pth` | 在る。41b088b62838c986 |
| 今の G3・H4 の重み | `$S/grasp_hand_graph/ckpt/{G3,H4}_{all,H1,H2}/best.pth` | 6 件とも在る |
| 今の G3・H4 の信号 | `$S/grasp_hand_graph/signals/raw/{G3,H4}_{all_val,all_train,H1_train,H2_train}.npz` | 8 件とも在る |
| 検出塔の出力 | `$S/T-2026-10-18-stage2-pilot-folda/signals/final/{pred_val_top300.json,D0-INST-UQ_val.npz}`、`cf/D0-INST-UQ_train.npz`、`cf_det_from_H1/H2/` | 在る |
| 二分割 H1・H2 | `g_train.HALVES`（H1 = 01・06・11・12・15、H2 = 02・03・08・13・14）。今の G3・H4 の run の config の train_videos と同じ集合 | 在る |

### A-9 backbone の候補（SPEC §4.2。導入済みの mmdet 3.3.0 の `.mim/configs/mask2former/` と `metafile.yml`。parameter の数は backbone を組んで数えた）

| 順 | 設定 | backbone | backbone の parameter | 公開の重み | num_queries |
|---|---|---|---|---|---|
| 1 | `mask2former_swin-l-p4-w12-384-in21k_16xb1-lsj-100e_coco-panoptic.py` | Swin-L | 195,201,204 | panoptic だけ | 200 |
| 2 | `mask2former_swin-b-p4-w12-384-in21k_8xb2-lsj-50e_coco-panoptic.py` | Swin-B（in21k） | 86,880,376 | panoptic だけ | 100 |
| 2 | `mask2former_swin-b-p4-w12-384_8xb2-lsj-50e_coco-panoptic.py` | Swin-B | 86,880,376 | panoptic だけ | 100 |
| 4 | `mask2former_swin-s-p4-w7-224_8xb2-lsj-50e_coco{,-panoptic}.py` | Swin-S | 48,838,602 | instance と panoptic | 100 |
| 5 | `mask2former_r101_8xb2-lsj-50e_coco{,-panoptic}.py` | ResNet-101 | 42,500,160 | instance と panoptic | 100 |
| 6 | `mask2former_swin-t-p4-w7-224_8xb2-lsj-50e_coco{,-panoptic}.py` | Swin-T | 27,520,698 | instance と panoptic | 100 |
| — | `mask2former_r50_8xb2-lsj-50e_coco.py`（今の塔） | ResNet-50 | 23,508,032 | instance と panoptic | 100 |

- 手元（`$S` と仮想環境の cache）に在った Mask2Former の重みは R50 と Swin-T の instance だけ。1 位の Swin-L の重みを metafile が名指す配布元から取得した:

      $ curl -sS -L --fail -o $O/inputs/swinl/mask2former_swin-l-p4-w12-384-in21k_16xb1-lsj-100e_coco-panoptic_20220407_104949-82f8d28d.pth \
          https://download.openmmlab.com/mmdetection/v3.0/mask2former/mask2former_swin-l-p4-w12-384-in21k_16xb1-lsj-100e_coco-panoptic/mask2former_swin-l-p4-w12-384-in21k_16xb1-lsj-100e_coco-panoptic_20220407_104949-82f8d28d.pth
      curl exit=0、866,269,113 B、sha256 82f8d28d3d096dec27d0a476c30a849c95d2832b0092c72f83f34523ab5e1c0d（ファイル名の 82f8d28d と一致）
      対照（`$O/start/b_hash_control.txt`）: 1 バイト（offset 433,134,556）を変えた写し（メモリ上）の sha256 は ee2a1765…で、照合が外れる

- 試走（`$O/trial/`、道具 `ght15_tower.py trial`、bf16、§4.3 の augmentation、1 update = 8 枚）。Swin-L が 1 位で学習できたので、規則どおり Swin-L を採り、2 位以下は試していない

| 試走 | 入力 | micro × 累積 | 1 update の時間（平均・中央） | GPU メモリの最大（確保・予約） |
|---|---|---|---|---|
| swinl_m2_r2 | 5 channel、4 クラス、ratio を 2.0 に固定（1024×1024 の切り取りが毎回起きる最悪の大きさ） | 2 × 4 | 2.905 s・2.887 s | 24,154,668,032 B・24,842,862,592 B |
| swinl_m4_r2 | 同じ | 4 × 2 | 2.758 s・2.687 s | 44,350,419,968 B・46,202,355,712 B |
| swinl_m2_rand_h4 | 3 channel、H4、ratio は 0.1〜2.0 の乱数（本番と同じ） | 2 × 4 | 2.004 s・1.999 s | 24,199,095,296 B・27,659,337,728 B |

- 採ったもの（§4.2 の記録）: Swin-L、panoptic の重み（instance の重みは公開されていない）。instance の 4 クラスへ直して読み込んだ重み 647/649。
  読み込めなかった 2 つ: `panoptic_head.cls_embed.weight`・`.bias`（クラス数が違う。134 → 5）。模型に無い重み 0。
  G3x の 5 channel では `backbone.patch_embed.projection.weight`（192×3×4×4）を 192×5×4×4 へ広げ、広げた 2 channel を零にした
- 1 回の更新あたり 8 枚: GPU 1 枚に 8 枚は載らない（micro 4 で 44.4 GB）。micro 2 × gradient accumulation 4（mmengine の `accumulative_counts`）にした。
  micro 4 は 49,140 MiB に対して余裕が 5 GB 程度しか無く、手の注釈の多いフレームで溢れるおそれがあるため採らなかった（判断）
- 採った設定ファイルから写した学習設定（`$O/trial/swinl_m2_r2.json` の optim_wrapper）: AdamW、lr 1e-4、weight_decay 0.05、eps 1e-8、betas (0.9, 0.999)、
  勾配の L2 の切り 0.01、paramwise の custom_keys 35 件（backbone ×0.1、Swin の norm・位置の埋め込み・相対位置の表は decay 0、query_embed・query_feat・level_embed は decay 0）、
  norm_decay_mult 0。num_queries 200、drop_path_rate 0.3（設定の値）。学習率を下げる schedule は使わない（今の塔と同じ止め方。§4.6）
- 設定の直し方（判断）: panoptic の設定を instance へ直すとき、`mask2former_r50_8xb2-lsj-50e_coco.py` が panoptic の設定へ当てる上書きと同じ項目
  （num_stuff_classes 0、loss_cls の class_weight、test_cfg.panoptic_on False）を当てた。panoptic の設定の test の dataset は panopticapi を要するため、
  `init_detector` の palette を "random" にして dataset を組まないようにした（表示用の値で、構造と乱数に関わらない。仮想環境に package を足していない）

### A-10 既存の道具を変えていないことと、新しい道具の評価の経路（`$O/unchanged/`、本契約の識別子で 1 回ずつ）

既存の道具は変えず、本契約の置き場 `experiments/analysis/grasp_hand_towers_tool15/tools/` に道具を足した（`ght15_tower.py` が ghg_tower・g_train の部品を読む）。
G3b はこの道具の `--aug none --arch r50` の経路（ghg_tower の FlipSwap と同じ取り出し）で学ぶので、評価の経路が今の道具と同じ値を出すことを示した:

| 評価 | 記録の値（`experiments/phase1/grasp_hand_graph_tower_G3_all_seed42/logs/history.json`） | 本契約の道具 |
|---|---|---|
| 今の G3 の学習前（COCO の重み、seed 42） | 0.005017（epoch 0） | 0.005017342612940198（クラス別も 15 桁まで一致） |
| 今の G3 の重み（epoch 7 の best.pth）の val | 0.573676（epoch 7。左 0.510997105286718・右 0.6528405784704053・両手 0.5571910893698931） | 0.5736762577090055（クラス別が同じ値） |

### A-11 G1

- 材料と道具が在る（A-8）、採る backbone（Swin-L）の重みが手元に在り（取得して照合）試走が通った（A-9）、andrew に本契約以外の compute が無い（A-3）、保存先の空きが 1.23 TB（A-4）
- **G1 は通る**（2026-12-15 11:30 JST）

## Task B 教師（§3）

道具 `experiments/analysis/grasp_hand_towers_tool15/tools/ght15_teacher.py`。出力は `$O/ann/`（教師）と `$O/teacher/`（突き合わせ・r・対照）。

### B-1 統計の道具を train と val に限って回した参照（`$O/teacher/statsref.json`）

- `docs/analysis_scripts/hts_phase_tool_annotation_stats.py`（sha256 ec4f60e2…）の 1〜278 行（種類を決める節まで）を、置き換え 3 つだけ当てて実行した:
  `SPLITS = ["train", "val", "test"]` → `["train", "val"]`、`FILES = SPLITS + ["extra"]` → `SPLITS`、`X = {k: H_[k]["extra"] …}` → `X = {}`（この節までで X は使わない）。
  glob の結果から test の動画（04・05・07）を除き、test・extra のファイルを開こうとしたら止める囲いを付けた。開いたファイル 80、test・extra 0
- 動画 01・02・03・06・08・09・10・11・12・13・14・15（train と val）。持たれた術具の mask 17,938（段: tool_seg 16,173、bbox 1,539、master 130、種類なし 96）

### B-2 絞り込み（§3.1、`$O/ann/G3f_{train,val}.json`、要約 `G3f_summary.json`）

- 15 クラスの名前は検出塔の注釈のクラスの表から取った（本書から写していない）。段は統計の道具と同じ 4 段、同じ順、IoU 0.5
- train（10 動画、phase のフレーム 9,657 のうち注釈のフレーム 9,356）: 術具の mask 15,257 → 残す 14,708・除く 549（BiClamp 275、Suture, Suture Needle 93、15 クラス以外 101、種類なし 80）。
  段 tool_seg 13,812・bbox 1,270・master 95・種類なし 80。除いた mask を含むフレーム 536、絞り込みで術具が 0 になったフレーム 200、術具の無いフレーム（後）392。sha256 89d9844f…
- val（09・10、1,514 フレーム）: 2,681 → 残す 2,628・除く 53（Suture, Suture Needle 35、15 クラス以外 2、種類なし 16）。段 tool_seg 2,361・bbox 269・master 35・種類なし 16。
  除いた mask を含むフレーム 53、術具が 0 になったフレーム 7、術具の無いフレーム（後）13。sha256 4f055080…
- 除いた mask は教師から外し、領域は背景として学ぶ（損失から除かない）。loss_mask の扱いは今の道具のまま

### B-3 突き合わせ（完了判定 c、`$O/teacher/crosscheck.json`）

| 項目 | 値 |
|---|---|
| mask ごとの種類と段の不一致（17,938 個） | **0**（片方だけに在る mask 0・0） |
| 段ごと・群ごとの数（train・val） | すべて一致（`counts_all_equal` true） |
| 対照: train 03_2_0593 の注釈 5977（Suture, Suture Needle）を「残す」に書き換えた写し | 不一致 **1** |
| tool_seg と同一の mask が残る側に在る数 | 15,797 |

### B-4 境界（§3.2、`$O/teacher/radius.json`、`$O/ann/G3fb_{train,val}.json`）

- dilation は cv2.dilate、円盤（MORPH_ELLIPSE、(2r+1)×(2r+1)）、元の解像度の画素。手の mask は hand_tool_seg の自分の手（左の術具には左手、右には右手、両手には和。同じ側に複数あれば和。該当 89 個）
- 候補 0・1・2・3・4・6・8・10・12・16・20・24・32・40・48・64（実行者が決めた）。train の術具 14,708、その側の手の mask が無い術具 0

| r | 0 | 1 | 2 | 3 | **4** | 6 | 8 | 16 | 64 |
|---|---|---|---|---|---|---|---|---|---|
| 境界が空でない割合 | 0.2909 | 0.7070 | 0.9060 | 0.9434 | **0.9613** | 0.9689 | 0.9727 | 0.9817 | 0.9965 |

（全候補の値は radius.json。0.95 以上になる最小の r = **4**）
- 境界の教師（r = 4）: train 境界 14,139（空 569、割合 0.0387 = 1 − 0.9613）、val 2,570（空 58）。術具の注釈は G3f と同一（true）。sha256 train 22629baa…、val 6bca69da…
- **増強との順序（§3.2 で実行者が決める箇所）**: 境界は augmentation の前に元の解像度で作り、他の mask と同じ変換（反転・縮小・切り取り）を当てる。反転で境界の label は変わらない（swap [1,0,2,3]）
- 対照（完了判定 d、`$O/teacher/radius_control_swap.json`）: r = 0 で割合 0.2909（r = 4 の 0.9613 より下がる）。手の mask の左右を入れ替えた写し（r = 4、左右の術具 13,883）で、境界の画素が変わる術具 13,376、変わった画素の和 100,290,176

### B-5 反転の検査（データ側、完了判定 f の一部。`$O/flip/flipdata_H4x.json`）

- H4 の train から左右のあるフレーム 24（乱数 42）を、PhotoMetricDistortion を切り、ratio 0.9（切り取りが起きない大きさ）で、反転なし・ありで取り出した
- 入れ替える経路: 画像の反転 24/24、label の入れ替え 24/24。入れ替えない写し: label が変わらない 24/24（入れ替えた一致 0）
- mask: 最近傍で縮めるので、反転してから縮めたものと縮めてから反転したものは 1 画素ずれうる。判定を「互いに 1 画素の近さに収まる」にした。
  収まるフレーム 23/24。外れた 1 フレーム（14_1_1137）は 1 画素だけ（全 mask の画素 2,622,782 のうち 1）。対照の反転しない比べ方では収まるフレーム 0/24、外の画素 4,385,662。
  初めの判定（IoU 0.95 以上）では 20/24（最小の IoU 0.8828）で、小さな mask の境界のずれで外れていた。判定の定めを変えたことを記録する
- G3x（手の channel つき）の同じ検査は、手の信号ができてから行う（Task D）

### B-6 G2

- 絞り込んだ教師の件数が統計の道具（train と val に限った実行）と合う（不一致 0、対照で 1）。境界の r が定義どおり選ばれ（0.9613 ≥ 0.95）、r = 0 と左右入れ替えの対照が働く
- **G2 は通る**（2026-12-15 11:52 JST）

## Task C 前の記録: 塔の道具の版（2026-12-15 12:14 JST）

- H4x の 3 本は `ght15_tower.py` の sha256 7c73bbfd…（写し `$O/logs/ght15_tower_at_H4x_start.py`。H4x_all の config の code_sha256 と一致）で起動した
- その後、学習の経路の外を 3 か所直した（差分 `$O/logs/ght15_tower_diff_H4x_start_to_chain_launch.txt`、63 行、sha256 d2d21775…）:
  `evaluate` に `keep_results`（既定 False。学習は渡さない）、`evalckpt` に `--save-preds`（判定 i 用。numpy の型を tolist で書く）、`flipdata` の mask の比べ方（B-5）
- 差分の全体に、`cmd_train`・`build_cfg`・`build_model`・`load_trained`・`to_inputs`・`HandStore`・`AugDS`・`postprocess`・`frame_instances` の中の変更は無い。
  `evaluate` の変更は引数の追加と、それが真のときだけ結果を返す 3 行
- 直した後の版（sha256 1ea8b536…、写し `$O/logs/ght15_tower_at_chain_launch.py`）を以後変えない。H4x_H2・推論・G3b・G3x の config の code_sha256 はこの版になる見込み
- 判定の検査は別の道具 `ght15_checks.py`（remeasure・signals・testcheck）に置いた。試し（今の G3 の重み）: 保存した予測から測り直した値 0.5736762577090055 が記録と一致（差 0）、1e-6 ずらした写しを検出。
  箱の照合: 8 フレーム 800 個で画素の整数が一致、1 画素ずらした写しで 1 個の違いを検出（`$O/smoke/checks/`。試しの値で、本番の判定には使わない）
- 待ちの lane（`tools/chain_lane.sh`）: GPU 1 は H4x_H1・H2 の lane（pid 1308474）の終わりの後に inf_H4x_onH1・inf_H4x_onH2・G3b_all・inf_G3b_val、
  GPU 0 は H4x_all の lane（pid 1308473）の後に inf_H4x_val。前の lane が「done」を残したときだけ進む

## Task C 手の塔 H4x

### C-1 学習（`experiments/phase1/ght15_H4x_{all,H1,H2}_seed42/`、道具 `ght15_tower.py train --tower H4 --arch swinl --aug lsj --micro 2`）

| run | 学ぶ動画 | train のフレーム | 学習前の val | 選んだ回 | val の 4 クラスの mask mAP | 止まった回 | 上限に届いた | 所要 | GPU メモリの最大 | 道具の版 |
|---|---|---|---|---|---|---|---|---|---|---|
| H4x_all | 01・02・03・06・08・11・12・13・14・15 | 9,627 | 0.000166 | 5 | 0.6777540176968195 | 9 | false | 7.50 h | 24,174,768,640 B | 7c73bbfd… |
| H4x_H1 | 01・06・11・12・15 | 4,068 | 0.000166 | 3 | 0.6869775998891965 | 7 | false | 3.01 h | 24,174,768,640 B | 7c73bbfd… |
| H4x_H2 | 02・03・08・13・14 | 5,559 | 0.000166 | 4 | 0.6069907970993591 | 8 | false | 4.21 h | 24,174,768,640 B | 1ea8b536… |

- epoch ごとの値は各 run の `logs/history.json`（REPORT の付録に道具で並べる）。3 本とも収束規則（最良が 4 epoch 更新されない）で止まった。発散なし（train の loss は単調に近く下がった）
- H1・H2 の動画の集合は今の H4_H1・H4_H2・G3_H1・G3_H2 の config の train_videos と同じ（val は 09・10）
- H4x_H2 は H4x_H1 の lane の続きで起動し、道具の版は 1ea8b536…（「Task C 前の記録」の版。学習の経路は同じ）

### C-2 反転（完了判定 f）

- データ側（H4x）: B-5
- 模型の側（`$O/flip/flipmodel_H4x_all.json`、val の 40 フレーム、乱数 42、270×480 の P の soft IoU、両方の最大が 0.05 未満のクラスは数えない）:
  左右のある 4 クラスの平均 swap **0.7083**、入れ替えない写し **0.1105**。自分の左手 0.9235 → 0.0013、自分の右手 0.9309 → 0.0039、他者の左手 0.5246 → 0.3116、他者の右手 0.4543 → 0.1253

### C-3 信号（§6、完了判定 h の H4x の分。`$O/checks/signals_H4x.json`、道具 `ght15_checks.py signals`）

| 信号 | 当てた塔 | 動画 | フレーム | 被覆 | 今の信号との集合差（新だけ・今だけ） | 箱の照合（50 フレーム） | 手の channel のフレーム = 信号のフレーム |
|---|---|---|---|---|---|---|---|
| H4x_all_val | all | 09・10 | 1,515 | 1.0 | 0・0（H4_all_val） | 5,000 個で違い 0 | true |
| H4x_H2_onH1_train | H2 | 01・06・11・12・15 | 4,075 | 1.0 | 0・0（H4_H2_train） | 5,000 個で違い 0 | true |
| H4x_H1_onH2_train | H1 | 02・03・08・13・14 | 5,582 | 1.0 | 0・0（H4_H1_train） | 5,000 個で違い 0 | true |

- 交差適合: train の 9,657 フレームで違反 0、train の 10 動画を覆い、各フレーム 1 回。val は train 全体の塔だけ。
  対照: train 全体の塔の信号（今の H4_all_train）を 5 フレーム混ぜた写しで違反 **5**
- 箱: 戻した mask は 1080×1920。外接の bounding box と保存した箱が画素の整数で一致。対照: 1 個を 1 画素ずらした写しで違い 1
- 保存の規則: 1 フレームに上位 100（主クラスの列から選ぶ。今の信号と同じ数）、mask は元の解像度の logit > 0、COCO 圧縮 RLE。
  手の channel は自分の左手・右手の（得点 × mask の確率）の画素ごとの最大を 2×2 の平均で 540×960 へ縮め ×255 の uint8（学習・評価・信号で同じ形）
- 検査の道具の直し（判定に関わらない）: 1 回目は NpzFile を添字のたびに読み直して 25 分で終わらず、自分で止めた。配列を一度だけ読む形に直して回した（26 秒）

### C-4 G3

- 3 本とも収束規則で止まり（上限に届かない）、選んだ回の val（0.6778・0.6870・0.6070）が学習前（0.000166）を上回る。左右反転で label が入れ替わる（C-2、B-5）。信号が交差適合の規則どおり（C-3）
- **G3 は通る**（2026-12-15 20:05 JST）

## Task D 把持塔（G3b・G3x）

### D-0 学習の前の確認

- G3b は Task B の後に GPU1 で起動した（19:38 JST、`ght15_tower.py train --tower G3 --arch r50 --aug none --micro 8`、教師 G3f）。学習前の val 0.005023（今の G3 と同じ COCO の重み。正解が §3.1 で絞り込んだものなので、今の G3 の学習前 0.005017 とは違う）
- 零初期化（完了判定 g、`$O/zeroinit/zeroinit_G3x.json`、val の 6 フレーム、手の channel は H4x_all_val）: 広げた重みは `backbone.patch_embed.projection.weight` の 1 つ。
  5 channel と 3 channel の出力の差の最大は 6 フレームすべてで分類 0・mask 0（**一致**）。対照: 広げた 2 channel を乱数にした写しで 6 フレームすべてが変わる（分類 2.96〜3.85、mask 166〜333）
  - `ght15_tower.py zeroinit` は対照の乱数を CPU で作って GPU の重みに掛ける誤りで落ちた。学習の途中で塔の道具を変えないため、同じ手順で乱数を重みの装置へ置くものを `ght15_checks.py zeroinit` に置いて回した
- データ側の反転（G3x、`$O/flip/flipdata_G3x.json`、G3fb の train の 24 フレーム、手の channel は交差適合の H4x）:
  入れ替える経路で画像・mask・label・手の channel の反転と左右の入れ替えが 24/24。label を入れ替えない写し: label が変わらない 24/24。
  手の channel だけ入れ替えない写し: 反転だけされて左右が入れ替わらない 24/24（入れ替わった 0）。手の左右の channel が違うフレーム 24/24
- G3x の lane（20:05 JST 起動）: GPU0 は G3x_all → inf_G3x_val → G3x_H1 → inf_G3x_onH2。GPU1 は G3b の lane（G3b_all → inf_G3b_val）の後に G3x_H2 → inf_G3x_onH1

### D-1 学習（`experiments/phase1/ght15_{G3b_all,G3x_all,G3x_H2,G3x_H1}_seed42/`）

主指標は val（09・10）の術具の 3 クラスの mask mAP。境界のクラスの AP は別の欄。打ち切りは patience 4、上限 36。

| run | 学ぶ動画（フレーム） | 学習前 | 選んだ回 | val | 左手 | 右手 | 両手 | 境界 | 止まった回 | 上限 | 所要 | 確保の最大 | best の sha256 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| G3b_all | 10 本（9,356、術具の無い 392） | 0.005023 | 3 | 0.5818565906512241 | 0.5715 | 0.6249 | 0.5493 | — | 7 | 届かない | 2.56 h | 25,637,534,208 B | f4674001deb6b92d |
| G3x_all | 10 本（9,356、392） | 0.000213 | 10 | 0.6372107065351752 | 0.6021 | 0.6814 | 0.6282 | 0.1296 | 14 | 届かない | 11.82 h | 24,195,420,160 B | 740353cc3a7c1985 |
| G3x_H2 | 02・03・08・13・14（5,443、305） | 0.000213 | 13 | 0.603605132442943 | 0.5617 | 0.6513 | 0.5979 | 0.1142 | 17 | 届かない | 9.23 h | 24,195,340,288 B | 3df268f373910bdc |
| G3x_H1 | 01・06・11・12・15（3,913、87） | 0.000213 | 8 | 0.5572595403730296 | 0.5379 | 0.6326 | 0.5012 | 0.1237 | 12 | 届かない | 4.98 h | 24,195,340,288 B | 6669c5bf5036155c |

- G3b は COCO の R50 の重み 608/610、G3x は Swin-L の panoptic の重み 647/649 を読み込んだ。どちらも除いたのは `panoptic_head.cls_embed` の weight と bias（クラスの数が違う）。G3x の学習前が G3b より低いのは、分類の層が乱数だから
- G3x の手の channel: train は交差適合（H1 の動画は H4x_H2 の出力、H2 の動画は H4x_H1 の出力）、val は H4x_all の出力
- 学習の loss はすべての run で単調に近く下がった（G3x_all 21.9 → 15.2、G3x_H2 23.2 → 15.3、G3x_H1 23.8 → 15.8、G3b 9.0 → 7.1）。発散なし。G3x_H1 は 2026-12-16 13:13 JST に終わった
- 推論: inf_G3b_val（G3b_all を val へ、1,515 フレーム、npz e070197cd67ed931）、inf_G3x_onH1（G3x_H2 を H1 の動画へ、4,075 フレーム、npz 9811e49c41dbca66、手は H4x_H2_onH1）。信号は術具の 3 クラスだけを保存し、境界を除く（§4.5）

### D-2 学習後の検査（GPU1、`$O/logs/checks_gpu1.sh`、2026-12-16 08:01〜08:44 JST、14 本すべて rc=0）

- 反転（完了判定 f、`$O/flip/flipmodel_G3x_all.json`、val の 40 フレーム、手の channel は H4x_all_val）: 画像を反転し、手の channel も反転して左右を入れ替えた入力の予測と、元の予測の左右のクラスの soft IoU の平均は、
  label を入れ替えた一致 0.72734961461808、入れ替えない写し 0.025096748182841112
- 手の channel を全て 0（完了判定 g の後半、`$O/checks/eval_G3x_all_handzero.json`）: G3x_all の best で val の 3 クラスの mask mAP 0.6372107065351752 → 0.6228188933989277（差 −0.0143918131362475）、
  境界の AP 0.12960718271217192 → 0.07674067233159369。クラス別 左手 0.6021 → 0.5898、右手 0.6814 → 0.6680、両手 0.6282 → 0.6106
- 測り直し（完了判定 i、`$O/checks/remeasure_*.json`）: 6 本（H4x_all・H4x_H1・H4x_H2・G3b_all・G3x_all・G3x_H2）の best を評価し直して予測を保存し（`preds_*.json`）、保存した予測から pycocotools で測り直した値と metrics.json の値の差はすべて 0.0（G3x は境界の AP も 0.0）。
  対照: 1e-6 ずらした値をすべての本で「違う」と検出した。G3x_H1 は学習の後に同じ手順で回す
- G3x_H1（2026-12-16 13:20 JST、`$O/logs/checks_gpu1_H1.sh`）: 測り直した値 0.5572595403730296・境界 0.12373873063023098 が記録と差 0.0。1e-6 ずらした写しを検出

### D-3 信号（§6、完了判定 h の把持塔の分。`$O/checks/signals_G3.json`、道具 `ght15_checks.py signals`）

| 信号 | 塔（重み） | 当てた塔 | 動画 | フレーム | 被覆 | 今の信号との集合差 | 箱の照合（50 フレーム） | npz の sha256 |
|---|---|---|---|---|---|---|---|---|
| G3b_all_val | G3b_all（f4674001…） | all | 09・10 | 1,515 | 1.0 | 0・0（G3_all_val） | 5,000 個で違い 0 | e070197cd67ed931 |
| G3x_all_val | G3x_all（740353cc…） | all | 09・10 | 1,515 | 1.0 | 0・0（G3_all_val） | 5,000 個で違い 0 | d2864836ff0c4e7a |
| G3x_H2_onH1_train | G3x_H2（3df268f3…） | H2 | 01・06・11・12・15 | 4,075 | 1.0 | 0・0（G3_H2_train） | 5,000 個で違い 0 | 9811e49c41dbca66 |
| G3x_H1_onH2_train | G3x_H1（6669c5bf…） | H1 | 02・03・08・13・14 | 5,582 | 1.0 | 0・0（G3_H1_train） | 5,000 個で違い 0 | 51ccee7eaa03ef54 |

- G3x の手の channel の出どころ（report の hand_src）: val は H4x_all_val、H1 の動画は H4x_H2_onH1_train、H2 の動画は H4x_H1_onH2_train（交差適合）
- 交差適合（G3x）: train の 9,657 フレームで違反 0、train の 10 動画を覆い、各フレーム 1 回。val は G3b・G3x とも train 全体の塔だけ。
  対照: 5 フレームを train 全体の塔が当てたものに書き換えた写しで違反 **5**
- 箱: 戻した mask は 1080×1920、外接の bounding box と保存した箱が画素の整数で一致。対照: G3x_all_val の 09_1_0223 の 1 個を 1 画素ずらした写しで違い 1
- 信号は術具の 3 クラスだけ（境界を除く、§4.5）。上位 100、logit > 0、COCO 圧縮 RLE（H4x と同じ規則）

### D-4 G4

- 4 本とも収束規則で止まり上限に届かない（G3b 7、G3x_all 14、G3x_H2 17、G3x_H1 12）。選んだ回の val が学習前を上回る（G3b 0.005023 → 0.5819、G3x 0.000213 → 0.6372・0.6036・0.5573）
- 足した入力の対照: 学習前の零初期化で出力が一致し、乱数にすると変わる（D-0）。学習後に手の channel を 0 にすると val が 0.6372 → 0.6228 に変わる（D-2）。
  反転で手の channel の左右も入れ替わる（D-0 のデータ側 24/24、D-2 の模型の側 0.7273 対 0.0251）
- 補助の出力の対照: 境界の AP は学習前 0.0000039 → 選んだ回 0.1296・0.1142・0.1237。主指標は境界を除いた 3 クラスで計算した値で、保存した予測からの測り直しと一致（D-2）。
  境界の教師は r = 0 と左右の入れ替えで変わる（B-4）
- 信号が交差適合の規則どおり（D-3）
- **G4 は通る**（2026-12-16 13:36 JST）

## Task E 持つ手の一致（§7）

### E-1 測定（`$O/holder/holder.json`、道具 `ght15_holder.py`、GPU を使わない。2026-12-16 13:37 JST）

- 対象: val の検出塔の出力（`D0-INST-UQ_val.npz`、sha256 3a090681…）の先頭 10 個の bounding box。フレーム 1,515 のうち 1,514（参照の注釈が無い 1 フレームを除く）、bounding box 15,140
- 参照: G3f_val（sha256 4f055080…）の術具の mask から `ghg_graph.holder` と同じ規則で作った 3 つの値。参照のラベル 左手 3,751・右手 6,342・両手 1,010・なし 4,037
- 予測: 今の G3（G3_all_val、98060780…）、G3b（G3b_all_val、e070197c…）、G3x（G3x_all_val、d2864836…）。t は 0〜0.99 の 0.01 刻み 100 点

| 塔 | 最大の一致 | その t | t = 0 の一致 |
|---|---|---|---|
| 今の G3 | 0.7970277410832233 | 0.02 | 0.6970 |
| G3b | 0.7782034346103038 | 0.02 | 0.6643 |
| G3x | 0.8061426684280053 | 0.02 | 0.6935 |

- 対照（完了判定 j）: 参照どうしの一致 1.0、左右を入れ替えた参照との一致 0.3333553500660502。集合に test の動画は無く（[]）、04 を足した写しで 1 件
- 混同の表と t ごとの値は REPORT の表 5 と付録（holder.json から道具で並べる）
- G4 の前に同じ道具・同じ入力で試した値（`$O/holder/trial_3towers.json`）と、塔ごとの結果は同じ（JSON の比較で一致）。正式な値は G4 の後に回した holder.json

### E-2 test を通さない（完了判定 k、`$O/checks/testcheck.json`、道具 `ght15_checks.py testcheck`）

- 25 段（教師 6、統計の参照 1、run 7、信号 7、手の channel 3、持つ手 1）で通した動画の集合と test（04・05・07）の共通がすべて 0。
  run の段は config の train_videos と val_videos の和（例: G3x_H1 は 01・06・09・10・11・12・15）
- 対照: 最初の段（G3f_train）に 04 を足した集合で共通 1

## Task F 集計と報告

### F-1 表（`experiments/analysis/grasp_hand_towers_tool15/REPORT.md`、道具 `tools/ght15_report.py`、値の控え `records/report_check.json`）

- 表 1〜6 と付録（epoch ごとの値、t ごとの持つ手の一致）を、run の metrics.json・config.json・logs/history.json と `$O` の JSON から道具で作った
- 完了判定 i: 表 1〜3 の 8 つの値（今の H4、H4x 3 本、G3b、G3x 3 本）を、保存した予測から測り直した値（`records/remeasure_*.json`）と比べて差がすべて 0.0。
  今の H4 は本契約の道具で重み `$S/grasp_hand_graph/ckpt/H4_all/best.pth`（48d84115…）を評価し直し（2026-12-16 13:40 JST、GPU0、`records/eval_H4cur_all.json`）、
  記録 0.6044968167327793 と同じ値を得てから予測を保存して測り直した（差 0.0、1e-6 ずらした写しを検出）。今の G3 の値（参考の欄）は A-10 で同じ確かめをしてある
- 検査の記録の JSON（教師の要約、突き合わせ、r、反転、零初期化、評価、測り直し、信号の目録、test の検査、持つ手）は `experiments/analysis/grasp_hand_towers_tool15/records/` に写した（30 件。大きい予測と信号は `$O` に置いたまま）

### F-2 終わりの状態（完了判定 l、`$O/end/`）

    pytest（CUDA_VISIBLE_DEVICES=""、開始時と同じ命令）: 6 failed, 1058 passed, 5 skipped（46.36 s）。失敗の名前は開始時の 6 件と同じ（diff が空）
    仮想環境: .venv 9c7be5c99d6b768a…、.venv-relation-detr a74c9c787e79f014…（開始時と同じ）
    A-8 の道具と材料 41 件（道具 10、注釈と bounding box の注釈 13、COCO の重み、今の G3・H4 の重み 6、信号 8、検出塔の出力 3）の sha256 と大きさが開始時と同じ（41/41）
    開始（2026-12-15 11:06 JST）より後に変わったファイル: data/raw 0、data/external 0、data/annotations 0、third_party 0、
      experiments（本契約の置き場を除く）0、$S（$O を除く）0、.venv 0・.venv-relation-detr 0（__pycache__ を除く）
    追跡下のファイルの変更 0（git status --untracked-files=no が空）
    forbidden-check（--task 本契約）: status pass、changed 109、permitted 105、violations 0、rejected_allowances []
    対照: --task を付けない forbidden-check は status fail、violations 105（本契約の新しいファイルが「禁止領域 experiments/ の内側」として出る）

### F-3 送出

    commit 10c97ec4（113 ファイル）→ git push -u origin feat/grasp-hand-towers-rebuild-tool15
    gh pr create --base phase0 → https://github.com/takuya3h/m2/pull/341
    gh pr view 341 --json number,baseRefName,headRefName,isDraft,state,url:
    {"baseRefName":"phase0","headRefName":"feat/grasp-hand-towers-rebuild-tool15","isDraft":false,"number":341,"state":"OPEN","url":"https://github.com/takuya3h/m2/pull/341"}
    make task-report（2026-12-16 JST、commit 94cdf4d2 の後）: 終了コード 0
    {"task_id": "T-2026-12-15-grasp-hand-towers-rebuild-tool15", "verdict": "pass", "n_issuer_defects": 2, "report_sha256": "f64956cd60989f61744c80568dc145d4b6c504f8a1f89ec38d78fb4ee99dda6e", "report_bytes": 12629, "replaced_blocks": 0}
