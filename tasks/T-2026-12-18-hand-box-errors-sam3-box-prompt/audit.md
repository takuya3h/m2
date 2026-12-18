# audit — T-2026-12-18-hand-box-errors-sam3-box-prompt

ホスト andrew（`hostname` = Andrew）、repo `~/slocal2/m2`、分岐 `feat/hand-box-errors-sam3-box-prompt`。時刻は JST。
`$S` = `/home/ubuntu/slocal2/stage2pilot_store`、前の契約の出力 `$O` = `$S/grasp_hand_towers_tool15`、
本契約の大きいファイルの置き場 `$P` = `$S/hand_box_sam3_probe`（開始時に無く、本契約が作った）。
記録と道具は `experiments/analysis/hand_box_sam3_probe/`（開始時に無く、本契約が作った）。

## 0. 始める（手順書 0〜4）

- 開始時の分岐 `feat/grasp-hand-towers-rebuild-tool15`（前の契約の分岐。作業ツリーは clean）。`feat/hand-box-errors-sam3-box-prompt` は手元にも遠隔にも無く、
  `tasks/T-2026-12-18-hand-box-errors-sam3-box-prompt` の履歴も無い。`.sync-pause` は無い
- 分類器（`scripts/task_start_classify.py --auto`、比較先 origin/phase0 a712e729）: すべて 0 件 →「通す」
- `make task-start AUTO=1`: `[task-start] 自動:` の行は無い（無視の一覧に足したもの・退避したもの 0）

      [task-start] 分岐を作成: feat/hand-box-errors-sam3-box-prompt（起点 origin/phase0）
      [task-start] .sync-pause を作成（報告まで終えたら make task-release TASK=T-2026-12-18-hand-box-errors-sam3-box-prompt END=complete）
      [task-start] 完了。分岐 feat/hand-box-errors-sam3-box-prompt で契約 T-2026-12-18-hand-box-errors-sam3-box-prompt の作業を開始できます

  目印は本契約が置いた（中身は task_id と branch の 2 行）。稼働中の `~/bin/m2-sync.sh` は目印に対応済み（`grep -c sync-pause` = 5）
- `make task-validate`: `OK`（終了コード 0、WARN なし）
- `make task-restamp`（表示だけ）: runindex_commit 036d6a60 → 036d6a60、counts 同じ、conventions_rev 2d946b07 → 2d946b07、
  注入する節のうち変わったもの「なし」、`restamp: 変更なし（書き換えない）`。`meta.amendments` に足していない（SPEC §0 の測り直しは「違わない」）
- GPU: 開始時、GPU 0・1 に排他確保の常駐（`scripts/gpu_hold.py _hold`、記録 `~/.cache/m2-gpu-hold/andrew.json` の 2 本、各 47,494 MiB）が載っていた。
  手順書どおり `make gpu-acquire` が記録と実体を照合して止めた（下の道具の追記）。ほかのプロセスは止めていない
- `make task-preflight`: 7 PASS / 0 WARN / 7 SKIP / 0 FAIL。SKIP は P2 cuda_ext_loaded・P3 deterministic_flags（契約に記載なし）、
  P4・P5・P13・P14（exp のみ）、P12（解決する参照なし）

### gpu-acquire（2026-12-18 14:40:48 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-18 14:40:48 JST 〜 2026-12-18 14:40:48 JST、判定 2 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: GPU0 pid 1542740（解放を確かめた（GPU0 の memory.used 16 MiB）） / GPU1 pid 1542776（解放を確かめた（GPU1 の memory.used 16 MiB））
```

### 解決された参照（手順書 3）

`contract.inject_verbatim` の 5 節（prohibitions・issuer_cautions・env_p0・folds・split）は `context/conventions.md`
（`git log -1 -- context/conventions.md` = 2d946b07 = `contract.conventions_rev`）の原文を読み、要約せずに従う（本文は写さない）。
denominator・frozen_source・sigma_policy の参照は無い。`inputs.data.split_files`（`data/splits/ego_val.txt`）は SPEC §0 のとおり**参照しなかった**
（使う分割は conventions#folds の Fold A: train 01・02・03・06・08・11・12・13・14・15、val 09・10、test 04・05・07。`stage2pilot.common.fold_a()`）。

## Task A — 開始状態（G1）

記録の原本は `$P/start/`。ログの時刻のうち `date -u` の出力は UTC（JST = UTC + 9 h）。

### A-1 分岐・起点（`$P/start/a1_a2.txt`、2026-12-18 14:45 JST）

    feat/hand-box-errors-sam3-box-prompt
    HEAD = merge-base(HEAD, origin/phase0) = origin/phase0 = a712e729808535045c4536dc2522068305ef29cd（origin/phase0..HEAD は 0 件）

### A-2 開始前から在る未追跡

- 開始時の未追跡は本契約の `tasks/<task_id>/`（SPEC.md・spec.yaml・audit.md）だけ。task-start は無視の一覧に何も足していない
- 本契約の置き場は開始時に無い: `$P`、`experiments/analysis/hand_box_sam3_probe/`。repo 直下の `.venv*` は `.venv` と `.venv-relation-detr` の 2 つだけ

### A-3 compute プロセス（`$P/start/a3_procs.json`・`a3_control_*.json`、道具 `scripts/grasppilot/proc_enum.py`）

    開始時（常駐を止めた後、14:4x JST）: n_processes 67、gpu_pids []、n_compute 0
    対照: --match-exe /nonexistent/bin/python9 → count 0、--match-exe /usr/bin/zsh → count 6
    nvidia-smi: GPU 0・1 とも 16 MiB、0 %、compute の行 0 件

### A-4 保存先の空き（`$P/start/a4_df.txt`）

    df -B1 /home/ubuntu/slocal2 → Available 1,198,740,185,088 B（使用 85%）

### A-5 試験と仮想環境（`$P/start/a5_pytest_start.txt`・`a5_fail_names.txt`・`a5_pkgs_*.txt`・`a5_venv_hash.txt`・`a5_tree_*.json`）

    $ CUDA_VISIBLE_DEVICES="" PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider -rfE --continue-on-collection-errors
    6 failed, 1058 passed, 5 skipped（46.13 s）
    失敗の名前（前の契約の A-5 と同じ 6 件。diff が空）: test_engines::test_mmdet_trainer_eval_recipe_in_metrics、test_fetch_task::test_rejects_unknown_file_name、
      test_research_logger の 4 件（test_log_run_idempotent、test_run_logging_invokes_log_run_on_finally、
      test_run_logging_no_double_post_on_normal_exit、test_run_logging_swallows_exception_in_user_block）
    前の契約と同じ取り方: uv pip list --python <venv>/bin/python --format freeze | sha256sum
      .venv 9c7be5c99d6b768ab3cfa5a0c2f479520b7486cffbd866de0f3759a6682f94c0（108 行）
      .venv-relation-detr a74c9c787e79f01405b27797cf5fa9b3ff3f3858caf65e641bec1a86dad5b090（72 行）（前の契約の A-5 と一致）
    足した取り方（ファイルの中身。完了判定 f の対照が package の一覧では働かないため）: 道具 tools/hbs_hash.py tree（__pycache__ と *.pyc を除き、
      ファイルごとの sha256 と大きさ、symlink は先。その一覧の sha256）
      .venv 28,348 ファイル、6,341,470,607 B、22a19b32f030fcfbe5d5979ea13fa7a99b2568546eb8a0021e26a600d010bb2b
      .venv-relation-detr 18,483 ファイル、4,978,272,794 B、11704677cc77a46c586b7028e0836e0c5152a9b0b6208f12bf092e88b90467b3
      対照: .venv の pyvenv.cfg の中身の末尾に 1 バイト足した写し（メモリの上だけ）→ dd3f42bed5c82bc6…（元と違う）

### A-6 GPU（`$P/start/a6_gpu.csv`）

    0・1: NVIDIA RTX A6000、電力 300 W（既定 300、最大 300）、49,140 MiB、driver 595.84

### A-7 契約の版（`$P/start/a7.txt`）

- `git log -1 -- context/conventions.md` = 2d946b07、`git log -1 -- runindex/` = 036d6a60。restamp の表示と一致し、差し替えない

### A-8 材料と道具（SPEC §1.3。`$P/start/a8_materials.json`・`a8_tools.txt`、照合の元 `a8_expect.json`・`a8_expect_source.json`）

要約値は本契約で読み直して測った値。前の契約の記録（`records/remeasure_*.json`・`eval_*.json`・`signals_H4x.json` は 64 桁、`$O/start/a8_materials.txt` は先頭 16 桁）と比べた。

| 種類 | 経路 | 在否 | sha256（先頭 16 桁） | 前の契約の記録との一致 |
|---|---|---|---|---|
| 予測 | `$O/checks/preds_H4x_all.json` | 在る | 471be35a309aa548 | 一致（64 桁） |
| 予測 | `$O/checks/preds_G3x_all.json` | 在る | 4faaa2652cec8bad | 一致（64 桁） |
| 予測 | `$O/checks/preds_H4cur_all.json` | 在る | 2998104807e5f9da | 一致（64 桁） |
| val の正解 | `$O/ann/H4_val.json` | 在る | 03b2b438ac747a25 | 一致（64 桁） |
| val の正解 | `$O/ann/G3fb_val.json` | 在る | 6bca69da3b32a8f0 | 一致（64 桁） |
| 信号 | `$O/signals/H4x_all_val.npz`・`_report.json`・`_hand.u8` | 在る | f7caa9a4…・04838b75…・29d178f1… | 3 つとも一致（64 桁） |
| 注釈 | `data/annotations/egosurgery_hts/hand_seg/{train,val}.json` | 在る | 265c64d1…・d07e9cf3… | 一致（16 桁） |
| 注釈 | `data/annotations/egosurgery_hts/hand_tool_seg/{train,val}.json` | 在る | 8d36e75d…・0c61c3ea… | 一致（16 桁） |
| 術具の bounding box の注釈 | `data/processed/joint_manifest/{train,val,tool_categories}.json`、`data/annotations/egosurgery_tool_folds/A/instances_{train,val}.json` | 在る | — | 5 つとも一致（16 桁） |
| **手の注釈 hand4** | **`data/annotations/egosurgery_hand4/instances_{train,val}.json`（SPEC §1.3・§4 の経路）** | **無い** | — | 前の契約の記録に無い |
| （参考）hand4 の退避先 | `data/annotations/_deprecated/egosurgery_hand4/instances_{train,val}.json` | 在る | 3194bca05d11101c・21c87d501eebd1c3 | 比べる記録が無い |
| val の画像 | `H4_val.json` の 1,515 フレームの `file_name`（`data/raw/ego/val/{09,10}/`） | 1,515 すべて在る | — | — |
| 道具 | `ght15_tower.py`・`ght15_checks.py`・`ghg_tower.py`・`diag_hand_coord_mismatch.py`（ほか `proc_enum.py`・`common.py`・`ght15_teacher.py`） | すべて起点で追跡下、中身が起点と同じ | 1ea8b536…・053b8827…・1ba1326c…・687855cf… | — |

- hand4 は 2026-07-31 に `data/annotations/_deprecated/egosurgery_hand4/` へ退避されていた（`docs/history/README_log_2026-05_to_2026-08.md` の「2026-07-31 手アノテーション系の整理」の節:
  「`egosurgery_hand4/` を `data/annotations/_deprecated/egosurgery_hand4/` へ退避し `DEPRECATED.md` を同梱」「run 0 件」）。andrew の退避先に `DEPRECATED.md` は無い（json 3 つだけ）
- 退避先の train と val のファイルの mtime は 2026-07-01 09:43 UTC で、1.1 節の記録（`hand_coord_mismatch.json`、2026-07-29）より前。`scripts/diag_hand_coord_mismatch.py` は今も退避前の経路を指す
- 退避先の train と val の中身（読み取りだけ）: train 9,657 フレーム（動画 01・02・03・06・08・11・12・13・14・15）、手 27,726（4 クラス 8,704・8,447・6,542・4,033）。
  val 1,515 フレーム（09・10）、手 4,918（1,505・1,467・1,079・867）。クラスは id 0〜3、名前 Own hands left・Own hands right・Other hands left・Other hands right。
  hand_seg（H4）とクラスごとの手の数が train・val とも同じ（bounding box は違う。例 val の最初の手: hand_seg [298, 766, 446, 311]、hand4 [273, 758, 476, 321]）。値の判定は 4 章で行う
- **逸脱（記録）**: 退避先を見つけたとき `sha256sum data/annotations/_deprecated/egosurgery_hand4/*.json` を回し、**test の分割ファイル `instances_test.json` のバイトを要約値の計算のために読んだ**（8c8cab504686666c…）。
  中身は解析していない（JSON として読んでいない、動画・手・bounding box を見ていない）。以後の glob と要約値から test のファイルを除く

### A-9 重みの配布元への到達と認証（SPEC §1.2・§5.2。値は出さず、有無だけ）

    curl https://huggingface.co/api/models/facebook/sam3 → 200（gated: "manual"、library transformers、sha 3c879f39826c281e95690f02c7821c4de09afae7、
      ファイル: config.json・model.safetensors・sam3.pt・processor_config.json・tokenizer 類・LICENSE ほか）
    匿名で https://huggingface.co/facebook/sam3/resolve/main/config.json → 401
    andrew の認証: ~/.cache/huggingface/token 無い。load_env.sh の後も HF_TOKEN・HUGGING_FACE_HUB_TOKEN・HUGGINGFACE_TOKEN・HF_HUB_TOKEN は未設定
    コードと package の配布元: github.com/facebookresearch/sam3 → 200、pypi.org → 200、download.pytorch.org/whl/cu126 → 200

### A-10 G1（2026-12-18 14:5x JST）

- 保存先の材料（予測 3、正解 2、信号 3）は在り、要約値が前の契約の記録と一致する。注釈と術具の bounding box の注釈も一致。保存先の空き 1.20 TB。本契約以外の compute 0 件
- **SPEC §1.3 の材料のうち hand4（`data/annotations/egosurgery_hand4`）が、書かれた経路に無い**（退避先に在る）。escalate_if「材料（SPEC 1.3 節）が保存先に無い」と G1 の `on_fail: stop` に当たりうるため、**G1 で止まって利用者に諮った**
- 同時に、重みの配布元（Hugging Face の facebook/sam3、gated manual）の認証が andrew に無い（A-9）ことを伝え、andrew での login を頼んだ（escalate_if の 3 つ目。Task C の前に要る）

### A-11 G1 の再開と通過（2026-12-18 14:5x JST、利用者の返答の後）

利用者の決定（本人の文）: hand4 は `data/annotations/egosurgery_tool_hand/instances_{train,val}.json` の手の 4 クラスを使う。退避先の train と val も読み取りだけで開き、
画像ごとの bounding box とクラスが一致することを確かめて `RESULT.md` に書く。一致しなければ止まる。`data/` には何も書かず、test のファイルは開かない。
認証は利用者が andrew で済ませた（`hf auth whoami` の返りは利用者名 `takuya3h`。値は出していない）。

道具 `tools/hbs_hand4check.py` → `records/hand4_source_check.json`（読み取りだけ。train と val の 2 ファイルずつ）:

    train: フレーム 9,657 対 9,657（片方だけ 0・0）、手 27,726 対 27,726、bounding box かクラスが違うフレーム 0
    val:   フレーム 1,515 対 1,515（片方だけ 0・0）、手 4,918 対 4,918、違うフレーム 0
    対照（val・train とも）: 1 個の bounding box を 1 画素ずらす → 違うフレーム 1、1 個のクラスを変える → 違うフレーム 1
    sha256: tool_hand train 741d79ee…・val e8d88510…、退避先 train 3194bca0…・val 21c87d50…（術具の注釈を含むかどうかでファイルは違う）

→ **G1 通過。** 以後の 4 章・6.2 節の hand4 は tool_hand の手の 4 クラスを読む（読む関数は `hbs_common.load_hand4`。名前に test か extra を含むファイルを開こうとすると止まる）。

## Task B — GPU を使わない測定（G2）

道具 `tools/hbs_boxes.py`（`eval`・`breakdown`・`twoann`）、共通の部分 `tools/hbs_common.py`。ログ `$P/logs/b_*.log`、記録 `records/box_eval.json`・`box_breakdown.json`・`two_annotations.json`。
前の契約の道具は変えていない。評価は pycocotools（`.venv`）。`loadRes` は bbox の欄があると mask を bounding box で上書きするので、片方の欄だけを渡す。

### B-1 再現（完了判定 b）

    H4x   E4 の mask mAP: 測った値 0.6777540176968195 = 記録の値（差 0）
    H4cur E4 の mask mAP: 測った値 0.6044968167327793 = 記録の値（差 0）
    対照: 正解と対応する、score が最も高い予測（0.9956）の mask を空にした写し → 0.6771361629186479（変わる）

### B-2 3.2 節・3.3 節（完了判定 c）

    正解の bbox の欄と mask の外接: 1 px 以内で一致 4,918/4,918（完全に等しいものは 0。外れた手は無いので IoU の分布は空）
    予測 151,500 個のうち mask が空: H4x 81、H4cur 352（空の mask は bounding box が作れないので bbox の評価から除いた。segm の評価には入る）
    対照 1 正解を予測に入れる → 4 通り × bbox・segm の 8 つの AP がすべて 1.0
    対照 2 予測の左右を入れ替える → bbox の AP: E4 0.6545 → 0.0539、ES 0.7029 → 0.0393、EO 0.7051・E1 0.7475 は変わらない（segm も同じ形）
    対照 3 予測の bounding box を幅の 20% 横へずらす → bbox の AP75: E4 0.6550 → 0.0009 ほか 4 通りとも下がる。segm の AP は 4 通りとも変わらない

### B-3 3.4 節（完了判定 d）

1 対 1 の対応は「IoU の大きい順（同じ IoU は score の大きい順）」の貪欲。Mask2Former は同じ mask を複数のクラスで出すので IoU の同点が多く、SPEC の「IoU が最大の予測」をそのまま実装すると
同点の扱いが要る。F1 最大の s*（E1、IoU 0.5）: H4x 0.5771（F1 0.8591）、H4cur 0.7976（F1 0.8545）。区分の数の和は、すべての塔と s で正解の手の数 4,918 と一致。

    対照 4 正解を予測に入れる → 4,918 がすべて「位置もクラスも合う」、空の予測 → 4,918 がすべて「見つからない」

### B-4 4 章（完了判定 e）と、train の対応が低いことの調べ（SPEC に無い追加の測定）

    val:   対応 4,916/4,918、IoU 中央値 0.9485、クラスの一致 4,916/4,916
    train: 対応 11,043/27,726（0.3983）、IoU 中央値 0.7890、クラスの一致 0.9735（フレームは両方 9,627、hand4 だけ 30）
    対照 自身との突き合わせ: val 4,918/4,918・AP 1.0、train 27,725/27,725・AP 1.0
    対照 左右の入れ替え: クラスの一致 val 1.0 → 0.0、train 0.9735 → 0.0097、E1 の AP は変わらない（0.8833・0.1938）

- train の自身との突き合わせは、最初 27,725/27,726・AP 0.9975（E4）・0.9901（E1）で 1.0 にならなかった。hand4 に幅 0 の bounding box が 1 個ある
  （`01_1_0843` の自分の右手 [1428, 753, 0, 7]。面積 0 なので自分自身との IoU も 0）。**対照からだけ**これを除くと 1.0 になる。測定の表からは除いていない。除かない値も記録に残した
- train の対応が val（0.9996）よりずっと低い理由を調べた（`records/two_annotations.json` の `extra_order_check_train`）。**注釈の違いではなく、`instances_train.json` の手が別のフレームに付いている。**
  - `instances_train.json` は術具の側の 9,657 枚の画像の一覧を持つが、手の元（同じフォルダの `train.json`、手だけ）は 9,627 枚で、30 枚が無い（最初は 1,595 番目の `03_2_0538`）。
    `scripts/build_tool_hand_coco.py` は 2 つを画像の番号で併合し、番号の対応づけをしないので、`03_2_0538` から後ろの手は 1〜30 フレーム前にずれた画像に付く。末尾の 30 枚は手が 0 個になる
  - 名前で組むと対応 0.3983。**画像の並びの番号で組むと 0.9974**（27,655/27,726）、IoU 中央値 0.9257、クラスの一致 0.9999。`train.json` を名前で組んだ値と同一（中身も番号で一致: true）
  - 境目より前の 1,595 フレームは名前で組んで 0.9985、後の 8,032 フレームは 0.2725
  - val は 2 つの画像の一覧が同じ 1,515 枚なので、ずれない
  - 1.1 節の 2026-07-29 の記録（同じクラスの組の IoU 中央値 0.5175、判定「別の世代の独立した注釈」）も同じ `instances_*` を読んでおり、低い値の多くはこのずれで説明できる見込み。test のファイルは開いていないので、test の側は UNKNOWN
  - 本契約で hand4 を渡すのは val だけ（P-4）なので、6 章の値には影響しない

### B-5 G2（2026-12-18 15:06 JST）

保存された予測から前の契約の値が全桁で再現し、3.5 節の 4 つの対照と 4 章の 2 つの対照が両方向で働いた → **G2 通過。**

## Task C — SAM 3 の用意（G3）

### C-1 コード・重み・仮想環境（完了判定 f）

    コード   github.com/facebookresearch/sam3 の commit a922b94a49a24e442a452361d1cc661bd969d2f4（2026-12-15）。$P/inputs/sam3_code（third_party には置いていない）
             LICENSE（SAM License、2025-11-19）の sha256 4dea99bfaa016e21bc860d73f344236bd1e5c4977d1a9a8fd32f822b500ae1be
    重み     huggingface.co/facebook/sam3 の revision 3c879f39826c281e95690f02c7821c4de09afae7。$P/inputs/sam3_weights（$P/logs/c_weights_sha256.txt に全ファイル）
             使ったのは sam3.pt: 3,450,062,241 B、sha256 9999e2341ceef5e136daa386eecb55cb414446a00ac2b55eb2dfd2f7c3cf8c9e
             LICENSE の sha256 bec48f70bd37bf8280a9d1ebf01642d26086f6122ba735baa08fe03c5a6e7448（7,352 B）
             ほか model.safetensors 3,439,938,512 B（6d06f0a5…。transformers 用。使っていない）
    仮想環境 .venv-sam3（repo の直下。`git check-ignore` が効き、.stglobalignore の .venv* で同期からも除かれる）。Python 3.12.3、torch 2.10.0+cu128、CUDA 12.8。7.2 GB
    cache    uv・hf・xet・torch・matplotlib 類は $P/cache（144 MB）。~/.cache/uv と ~/.cache/huggingface/hub への書き込みは無い（印のファイルより新しいファイルの検索で、家の cache の下は 0 件）。
             家に在るのは利用者の login が置いた ~/.cache/huggingface の認証のファイルと、`hf` の命令が置いた小さな状態のファイル 3 つ（.agent_harnesses.json 9,285 B ほか空 2 つ、14:43 JST）だけ

- SPEC の「公式の実装か汎用の library か」は公式の実装にした。公式の例 `examples/sam3_for_sam1_task_example.ipynb` が、1 個の bounding box から 1 個の物体の mask を返す呼び出し（`predict_inst`）の使い方そのものを示しているため
- package で足りなかったもの: scikit-image（公式の穴埋めが使う。無いと warning を出して穴埋めを黙って飛ばす）と psutil（import に要る）。新しい仮想環境にだけ足した
- andrew の既定の `LD_LIBRARY_PATH=/usr/local/cuda/lib64`（CUDA 12.9）が在ると、torch 同梱の cuBLAS（12.8）で bfloat16 の行列積が `CUBLAS_STATUS_INVALID_VALUE` で落ちる
  （2×128 の行列の積だけの小さな再現で確かめた。外すと通る）。`tools/sam_env.sh` がこのプロセスからだけ外す。OS と既存の仮想環境は変えていない

### C-2 渡し方（SPEC 5.3）

- 呼び出しは 5.3 節の 1 つ目（`model.predict_inst(state, box=<xyxy>, multimask_output=False)`）。文の prompt は使わない。bounding box は元の画像の画素の左上と右下
- `multimask_output=False` で 1 個の bounding box に mask は 1 つ（公式の例の bounding box の箇所と同じ）。「score が最大の mask を採る」は要らない。モデル自身の score は記録する
- 画像はフレーム全体（1920×1080）を渡し、公式の前処理が 1008×1008 に縮める（縦横比は保たない）。mask の二値は logit > 0、256 画素以下の穴は公式の既定で埋める（288×288 の logit の上）。
  元の解像度へは bilinear。数値精度は公式の例と同じ bfloat16 の autocast
- bounding box は 1 個ずつ渡す（1 フレームの画像の特徴は 1 回だけ計算する）。まとめて渡すと、bfloat16 の丸めで値が一緒に渡したものに依る（試走の 123 個で、1 個ずつとの mask の IoU は最小 0.9979、score の差は最大 0.0117）
- 照合（`$P/trial/api_check.json`）: 試走の 123 個で、公開の `predict_inst` と本道具の mask・score が 123/123 で完全に一致。RLE の往復も 123/123。checkpoint の鍵 1,465 個がモデルの鍵 1,465 個に 1 対 1 で当たり、値が 1,465/1,465 で等しい

### C-3 渡し方の対照（完了判定 g。`records/trial_controls.json`）

試走のフレーム: val の 1,515 フレームを並び順に等間隔で 40（手 123 個）。装置は `NVIDIA RTX A6000`（`torch.cuda.get_device_name`、重みの装置は cuda:0）。

| 渡したもの | 手 | 正解の mask との IoU の中央値（第 1〜第 3 四分位） |
|---|---|---|
| 正解の bounding box | 123 | 0.9606（0.9360〜0.9723） |
| 重ならない場所へ動かした同じ大きさのもの（SEED 42） | 113（10 個は画像の中に重ならない場所が取れない） | 0.0000（最大 0.0） |
| 横と縦を入れ替えたもの | 123 | 0.0003（0.0〜0.0882） |
| 同じ入力の 2 回目 | 123 | 1 回目と mask・score が 123/123 で同一 |

### C-4 既存の仮想環境（完了判定 f の対照は A-5）

    .venv              ファイルの中身の sha256 22a19b32…（開始時と同じ）、package の一覧の sha256 9c7be5c9…（同じ）
    .venv-relation-detr 11704677…（同じ）、a74c9c78…（同じ）

### C-5 G3（2026-12-18 15:12 JST）

別の仮想環境でモデルが読み込め、渡し方の対照が 3 つとも働き、既存の仮想環境の hash が開始時と同じ → **G3 通過（諮る所は無かった）。**

## Task D — 手（6 章）

道具 `tools/hbs_prompts.py main`（渡す bounding box を作る。GPU なし）→ `tools/sam_env.sh run`（`hbs_sam.py`、GPU 2 枚）→ `tools/hbs_measure.py hand`。記録 `records/prompts_main.json`・`measure_hand.json`、ログ `$P/logs/d_*.log`。

- 渡した bounding box は 84,664 個（`$P/prompts/main.jsonl`、sha256 9b9d8041…）: 手の 13 条件（P-A・P-J90〜J50・P-W10〜W50・P-N10・P-N25・ずらさない対照 P-J100 が各 4,918、P-4 が 4,916）、
  P-H 8,111、T-G 7,397、T-A 2,628、T-D 2,596。1 フレームの画像の特徴は 1 回だけ計算し、そのフレームの全条件を続けて渡した
- 推論の直前の compute: `gpu_pids` は空、`n_compute` 1。1 件は列挙の出力を読むために管でつないだ自分の python（同じ形で再現して確かめた。ファイルに書く形では 0）。本契約以外の compute は 0。
  推論の最中の nvidia-smi は自分の 2 プロセスだけ（各 4,736 MiB、`.venv-sam3/bin/python`）
- 所要 203 秒・206 秒（758・757 フレーム、15:12〜15:16 JST）。GPU メモリ 割り当て 3.78 GiB・確保 4.30 GiB、画像の特徴 0.102 秒/フレーム、bounding box 0.003 秒/個。
  S の大きさ（8,111 個）は推論の時間として問題にならず、0.05 は変えていない
- 出力 `$P/sam/main_shard0.jsonl`（sha256 e03a9a10…）・`main_shard1.jsonl`（09ec0721…）。1 行に条件・フレーム・番号・モデル自身の score・mask の RLE
- 乱数でずらす条件: 目標の幅に入らなかった手 0、向きから作り直した回数 1・0・3・7・21（P-J90〜J50）。実際の IoU の分布は REPORT 5.1

対照（完了判定 h・i・j）:

    h 正解の mask を返った mask として入れる → 4,918 個の IoU がすべて 1.0、空の mask → すべて 0.0
    i ずらす道具に強さ 0 で通した bounding box（P-J100）→ 元との IoU がすべて 1.0、SAM 3 の mask の IoU が P-A と 4,918 個すべて同じ
    j H4x 自身の mask を「SAM 3 の mask」として入れる → AP は 2 つとも 0.654910339605444、4,662 個の差がすべて 0.0

## Task E — 術具（7 章）

道具 `tools/hbs_measure.py tool`。記録 `records/measure_tool.json`、ログ `$P/logs/e_measure_tool.log`。

- T-D の注釈は `data/annotations/egosurgery_tool_folds/A/instances_val.json`（sha256 db605c06…）。hand_tool_seg の bbox の欄と外接の一致 2,628/2,628
- G3x の 100 個すべてを使った術具 3 クラスの AP を測り直すと 0.6372107065351752 で、記録と全桁一致

対照（完了判定 k・l）:

    k1 術具の正解の mask を返った mask として入れる → 術具を返した 2,542、手を返した 86。**SPEC 7.4 の「すべて『術具を返した』」にならない**
    k2 持つ側の手の mask を入れる → 手を返した 2,628/2,628
    l  G3x 自身の mask を「SAM 3 の mask」として入れる → AP は 2 つとも 0.6323547793243322
    区分の数の和 T-A 2,628（術具の数）、T-D 2,596（対応した術具の数）

### E-1 k1 が全数にならない理由（SPEC に無い追加の測定。`measure_tool.json` の `extra_gt_tool_inside_hand`）

- 外れた 86 個は、**術具の正解の mask 自身の画素の 0.5 以上が、同じフレームの自分の手の正解の mask に入っている**術具と完全に一致する。除いた 2,542 個では 2,542/2,542 が「術具を返した」になる。
  道具の誤りではなく、7.2 節の定義（手の割合 0.5 未満）と、正解の mask どうしの重なりの組み合わせで起きる。定義は変えていない（SPEC の定義のままの数を表に出し、分けた数を別の表に添えた）
- 86 個の内訳: 動画 09 が 15、動画 10 が 71（左手 32・右手 46・両手 8）。うち 38 個は、術具の正解と持つ側の手の正解の IoU が 0.5 以上（2 つの正解がほぼ同じ物体を指す）
- T-A の「手を返した」64 個のうち 59 個、「どちらでもない」110 個のうち 26 個が、この 86 個に入る。それ以外の 2,542 個では 術具 2,453・手 5・どちらでもない 84
- 画像で見た例（16 個。数の根拠にはしない）: 重なっている術具には、(1) 手の正解がペンを覆っていて手を覆っていないもの（`09_1_0246`・`09_1_0261`・`09_1_0630` ほか）、(2) 術具の正解が手まで覆っているもの（動画 10 の 3 例）が在る。
  `09_1_0261` では SAM 3 は本物の手を返したが、手の正解がペンを覆っているので区分は「どちらでもない」になった。重なっていない「どちらでもない」の 4 例のうち 3 例は、
  鋏の持ち手の輪や開口器の枠で、正解が輪や枠の内側まで塗り、SAM 3 は輪や枠だけを返したもの

## Task F — 集計と終わりの状態

### F-1 test を通さない（完了判定 m。`tools/hbs_final.py videos` → `records/videos_per_stage.json`）

    10 段（hand4 の照合 train・val、測定 1、測定 2 の train・val、渡し方の対照、渡した bounding box、推論、手の測定、術具の測定）で通した動画と test（04・05・07）の共通はすべて 0
    対照: 推論の集合に 04 を足す → 共通 1

### F-2 変えていない（完了判定 n。`$P/end/`）

    材料 22 件の sha256 が開始時と 22/22 で一致（`$P/end/materials.json`）。tool_hand の train・val も照合時と同じ（741d79ee・e8d88510）
    .venv・.venv-relation-detr: ファイルの中身の sha256 と package の一覧の sha256 が開始時と同じ
    目印（.sync-pause、14:40 JST）より後に変わったファイル: data 0、third_party 0、.venv 0、.venv-relation-detr 0、experiments（本契約の置き場を除く）0、$S（$P を除く）0
    家の cache で後に変わったもの: ~/.cache/wandb/logs の小さなログ 2 つ（15:18 JST。既存の試験が作る。W&B への送信は無い）。SAM 3 の取得の cache は $P/cache だけ
    試験（開始時と同じ命令）: 6 failed, 1058 passed, 5 skipped（47.62 s）。失敗の名前は開始時の 6 件と同じ
    予測 5 件（SPEC 8 章）はすべて当たり（REPORT 7 章）

### F-3 秘匿の検査と禁止領域の検査（完了判定 n）

    秘匿の検査（tools/hbs_final.py secrets。種類とファイルと行だけを出し、値は出さない。Hugging Face・GitHub・Notion・OpenAI と Anthropic・AWS の形、秘密鍵の見出し、名前つきの代入）:
      対象 89 ファイル（本契約の置き場・契約のフォルダ・受け皿・README・docs/experiment_log.md・$P の start・logs・trial・end と推論の報告）→ 0 件
      対照: 偽の文字列を一時ファイルに置く → 1 件検出（種類 hf）。一時ファイルは検査の後に消した
      最初の版は、仮想環境のファイルの一覧（$P/start/a5_tree_venv.txt）のファイル名の途中の「sk-」に当たり偽の検出を出した。語の頭だけに当たるように直した
    make forbidden-check TASK=本契約: status pass、changed 30、permitted 22、violations 0、rejected_allowances 0
    対照 make forbidden-check（--task なし）: status fail、violations 22（本契約の新しいファイルが「禁止領域 experiments/ の内側」として出る）
    make task-validate: OK（終了コード 0）

### F-4 送出（完了判定 o）

    commit ef1d6216（30 ファイル）→ git push -u origin feat/hand-box-errors-sam3-box-prompt
    gh pr create --base phase0 → https://github.com/takuya3h/m2/pull/346
    gh pr view --json number,baseRefName,headRefName,isDraft,state,url:
    {"baseRefName":"phase0","headRefName":"feat/hand-box-errors-sam3-box-prompt","isDraft":false,"number":346,"state":"OPEN","url":"https://github.com/takuya3h/m2/pull/346"}
    make task-report（commit c59bac8a の後）: 終了コード 0
    {"task_id": "T-2026-12-18-hand-box-errors-sam3-box-prompt", "verdict": "pass", "n_issuer_defects": 3, "report_sha256": "8449b49f608f3296a3329f06df6bb6b3ef628592566542a1b26dc95f8c43d88b", "report_bytes": 14893, "replaced_blocks": 0}
