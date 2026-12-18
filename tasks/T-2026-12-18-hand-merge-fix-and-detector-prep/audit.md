# audit — T-2026-12-18-hand-merge-fix-and-detector-prep

時刻は JST。`$P` = `/home/ubuntu/slocal2/stage2pilot_store/hand_detector_prep`、`$S` = `/home/ubuntu/slocal2/stage2pilot_store`。道具は `experiments/analysis/hand_detector_prep/tools/`、記録は同じ場所の `records/`。

## 1. 始める・読む・検証・プリフライト

- 分類: `[task-start] 分類: 通す`。無視の一覧へ足した行 0、退避 0。`[task-start] .sync-pause を作成`（この契約の目印）
- 分岐 `feat/hand-merge-fix-and-detector-prep`、起点 `e379dbf5cca0b060b3cf067195da7692215455cc`（origin/phase0）
- `make task-validate`: OK（WARN なし）。`make task-restamp`（表示だけ）: 変更なし
- `make task-preflight`: 7 PASS、0 WARN、7 SKIP（P2・P3・P4・P5・P12・P13・P14）、0 FAIL

### gpu-acquire（2026-12-18 18:41:41 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0（必要 1 枚）。待ち 0:00:00（0 秒、2026-12-18 18:41:40 JST 〜 2026-12-18 18:41:41 JST、判定 2 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: GPU0 pid 1727841（解放を確かめた（GPU0 の memory.used 16 MiB））
```

## 2. Task A: 開始状態

| 項目 | 実測 |
|---|---|
| 未追跡 | 契約のフォルダ `tasks/<task_id>/` だけ |
| `$S` の空き | 1,183,562,649,600 B |
| GPU | RTX A6000 × 2、driver 595.84 |
| compute プロセス | 1 件（GPU 1 の排他確保の常駐 pid 1727877。道具が記録したもので、数えない）。本契約以外 0 件 |
| 数え方の対照 | 存在しない実行ファイルで 0 件、実在する `/usr/bin/zsh` で 6 件 |
| 材料の sha256（1.1 節の 4 つ） | `instances_train.json` 741d79eee3f4b390、`instances_val.json` e8d885109a7c9c28、`train.json` d78ced18d38ceda9、`val.json` 2fcee1e506bfe167。4 つとも一致 |
| 試験 | 6 failed・1058 passed・5 skipped |
| 仮想環境の中身の hash | `.venv` 22a19b32f030fcfb（28,348 ファイル）、`.venv-relation-detr` 11704677cc77a46c（18,483）、`.venv-sam3` 3a9918e37b19d861（20,031）。pyvenv.cfg を変えた写しでは dd3f42be |
| tree の hash | `data/annotations` 2489d377（111 ファイル）、`data/processed` 3b831362（246）、`data/splits` d1341e9e、`third_party` b8188c6c（247）、`tools` 016a7ba7（29） |

試験の命令: `CUDA_VISIBLE_DEVICES="" PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider -rfE --continue-on-collection-errors`。
失敗の名前: `test_engines::test_mmdet_trainer_eval_recipe_in_metrics`、`test_fetch_task::test_rejects_unknown_file_name`、`test_research_logger` の 4 件（`log_run_idempotent`、`run_logging_invokes_log_run_on_finally`、`no_double_post_on_normal_exit`、`swallows_exception_in_user_block`）。

**G1: pass。** 分岐は起点から作られ、1.3 節の材料は在り、sha256 は 1.1 節と一致し、本契約以外の compute は 0 件。

## 3. Task B: 調査 1〜3

- 動画 16〜22: `hdp_survey.py`（走査。`$P/survey/`）→ `hdp_videotable.py` → `records/videos_16_22.json`
- extra: `hdp_extra.py` → `records/extra_frames.json`
- 手の正解の検査: `hdp_gtcheck.py` → `records/hand_gt_check.json`（val の 38 個を再現: True）
- ずれたファイルを読む道具と成果: `hdp_consumers.py` → `records/misaligned_consumers.json`

対照の出力（`hdp_videotable.py`・`hdp_consumers.py`）:

```
動画 01 の手（方法 2 の COCO のファイル数）: 33、動画 01（方法 1 の名前のファイル数）: 12218
動画 17〜21 の工程の CSV（方法 1 / 方法 2）: 17 2/2、18 4/4、19 12/12、20 12/12、21 10/10
動画 99: data 0/0、保存先 1/0（SAM 3 の例の画像 assets/videos/0001/99.jpg）、repo のほかの場所 0/2（script と試験の中の文字列）
build_oracle_handfeature.py が見つかる: True、存在しない名前 egosurgery_tool_hand9 の一致: 0
```

## 4. Task C・D: 併合の修正と書き出し

直した版の試験と、直す前の版（`git show e379dbf5:scripts/build_tool_hand_coco.py`、sha256 9442ee5a）に同じ試験を通したもの（`$P/logs/c_tests_{fixed,prefix}.txt`）:

```
直した版: 6 passed
直す前の版: 5 failed, 1 skipped（skip は「直す前の版を git から取り出す対照」で、写しの場所に git が無いため）
  FAILED …::test_hands_stay_on_their_frame_when_a_handless_image_is_missing
  E         {'0003': [40, 5, 20, 30]} != {'0003': [30, 5, 20, 30]}
  E         Left contains 1 more item:
  E         {'0002': [30, 5, 20, 30]}
  E         Right contains 1 more item:
  E         {'0004': [40, 5, 20, 30]}
```

書き出す前の確認（`hdp_merge_check.py memory` → `records/merge_check_memory.json`）: train・val・test とも pass。置いてある版を入れる対照は train で不一致（22,922 行）、val で一致。

**G2: pass。** 直した併合は手だけの注釈と全行で一致し、置いてある版では train で一致しない。

書き出しは `python scripts/build_tool_hand_coco.py` の 1 回。既存の 6 ファイルの sha256 は前後で同じ（`$P/logs/d_before.txt`・`d_after_existing.txt` が `cmp` で一致）。
もう一度呼ぶと `FileExistsError: 既存のファイルは上書きしない` で終わった。1 バイト変えた写しの sha256 は e8d88510 → 63bb25b6。
読み直した 3 ファイルは同じ確認を通り、メモリの中の併合と同じ中身だった（`records/merge_check_written.json`）。

注意の comment（6.5 節）は、読む側の 17 ファイルに 2 行ずつ足した。comment の行だけの変更で、動作は変わらない。`experiments/` の中の読み手（`frame_signal_audit/tools/time_alignment_check.py`、`hts_candidate_acceptance/` の 3 つ、`hand_box_sam3_probe/tools/` の 3 つ）には、2 章の禁止があるので足していない（REPORT 5.1 に一覧）。

## 5. Task E: 4 つのモデル（GPU 0 だけ）

取得したコードと重みの URL・大きさ・sha256 は `$P/logs/dl.log`（認証・同意・申請が要ったものは無い）:

```
rf-detr-large-2026.pth 135954129 0f4e20e19a99c0f8a62b5685f57f6c8b5c371c59081feda6752a0561a79ccf38
dfine_x_coco.pth 252128986 9a82252f2d0426b2c24e99905c36c33a4ea850f247c247bda76fb5f76daea123
dino-5scale_swin-l_8xb2-12e_coco_20230228_072924-a654145f.pth 877491712 a654145fe9792b3dfec43c7e64f80833d2fe566d848a03fe0cfedea4ab5bc28c
relation_detr_focalnet_large_lrf_fl4_800_1333_o365_4e.pth 923246536 abf631e9efd16b05aa0b1a14de94e1e8a6803b6ea0ae151671a2ef4eaad31fda
relation_detr_focalnet_large_lrf_fl4_1200_2000_o365_4e-coco_2x.pth 920747494 9ff33f7f4f65fa42c3827ff1d300e219a572cb81a2a52a267d5fd8881b994b8c
relation_detr_swin_l_800_1333_coco_2x.pth 876717489 bb501e195d62a44a52251013d20d92cb078a17e1b8d2fdd9db65756c2915c890
コード: rf-detr b2b16ff8、D-FINE c09540b2、DINO（本家、読むだけ）d84a491d、Relation-DETR b485955c
```

- 試走のデータ: `hdp_trial_data.py` → `records/trial_data.json`。Fold A の train の動画から 200 × batch 枚。label は 0 始まり。学習の直後に各実装が自動で回す評価は 8 枚だけにした
- 試走: `$P/logs/t.sh <モデル> --batch N [--zero]`（中身は `hdp_train.py`。公式の学習の入口を起動し、外から測る）。推論 `hdp_infer.py`、評価と対照 `hdp_eval.py` → `records/trials.json`、左右反転 `hdp_flip.py` → `records/flip_*.json`

```
rfdetr b4   反復 200 loss 有限 True 0 回の方がメモリが小さい True 左右を入れ替えると AP が下がる True（0.5767 → 0.1291）
dfine  b8   反復 200 loss 有限 True True True（0.4883 → 0.1642）
reldetr focal800 b1 反復 200 loss 有限 True True True（0.4504 → 0.2381）
dino   b2   反復 200 loss 有限 True True True（0.5908 → 0.1533）
reldetr swinl b2（追加）反復 200 loss 有限 True True True（0.4882 → 0.1492）
正解を予測に入れる AP 1.0、正解の左右を入れ替えて入れる AP 4.3e-05
モデルに通した動画と test の共通 []、04 を足すと ['04']、道具に 04 のフレームを渡すと止まる True
左右反転（01_1_0241.jpg）: 4 モデルとも 入れ替えあり [1,0,3,2] → [0,1,2,3]、なし [1,0,3,2] のまま
```

### 5.1 途中の失敗（`$P/trial/failed/` と `$P/logs/` に残した）

- D-FINE: matplotlib が無くて落ちる → `.venv-dfine` に足した。faster-coco-eval 1.8.1 に `COCO.getAnns` が無くて評価が落ちる → 1.6.6 にした
- `.venv-dfine`・`.venv-rfdetr`（cu128 の torch）は、andrew の既定の `LD_LIBRARY_PATH`（CUDA 12.9）が在ると cuBLAS が落ちる → そのプロセスからだけ外した
- 測る道具の誤り: mmengine が途中でメモリの最大値を消すので、消す前の値を残すように直し、DINO を測り直した
- Relation-DETR Focal-L は 1200×2000 で batch 2（fp32）・batch 1（fp32・fp16）、800×1333 で batch 2 が OutOfMemoryError（REPORT 7.4 に表示の全文）
- Relation-DETR は、800×1333 の Focal-L の公開の重みを見落として Swin-L を先に試走した。parameter を数えると Focal-L（229.9M）の方が Swin-L（218.8M）より大きいので、規則どおり Focal-L（800×1333）を測り直して正とし、Swin-L は追加の材料として残した

**G3: RF-DETR pass、D-FINE pass、Relation-DETR pass（Focal-L 800×1333、batch 1）、DINO pass。** 飛ばしたモデルは無い。

## 6. Task F: 訂正と終わりの状態

### 6.1 訂正（完了判定 l。`hdp_final.py docs`）

```
（起点 e379dbf5, 今）
docs/experiment_log.md                  _handfix [0, 1]  task_id [0, 2]
README.md                               _handfix [0, 3]  task_id [0, 2]
docs/hts_phase_tool_annotation_stats.md _handfix [0, 0]  task_id [0, 1]（調査 1 の追記なので、ファイルの名前は出ない）
scripts/build_tool_hand_coco.py         _handfix [0, 2]  task_id [0, 1]
```

### 6.2 変えていない（完了判定 n。`$P/end/`）

```
試験（開始時と同じ命令）: 6 failed, 1064 passed, 5 skipped。失敗の名前は開始時の 6 件と同じ。増えた 6 passed は新しい試験
仮想環境の中身の hash と package の一覧: .venv・.venv-relation-detr・.venv-sam3 とも開始時と同じ
tree の hash: data/processed・data/splits・third_party・tools は開始時と同じ。data/annotations は 111 → 114 ファイル
経路・大きさ・更新時刻の一覧（hdp_final.py stat。__pycache__ は開始時と同じく除く）:
  data        236,177 → 236,180  増えた 3（instances_{train,val,test}_handfix.json） 消えた 0 変わった 0
  experiments  49,895 →  49,895  増えた 0 消えた 0 変わった 0（本契約の置き場を除く）
  third_party     247 →     247  同 0
  $S           42,345 →  42,345  同 0（$P を除く）
data/annotations/egosurgery_tool_hand の既存の 6 ファイルの sha256 は、書き出しの前の記録（$P/logs/d_before.txt）と同じ
```

凍結した塔と既存の checkpoint は `experiments/` か `$S` の下に在り、上の一覧に入っている。

家の cache に出来た小さいファイル: `~/.cache/wandb/logs` のログ（既存の試験が作る。W&B への送信は無い）と `~/.cache/matplotlib/fontlist-v3.11.0.json`（38,177 B、18:59 JST。cache を `$P` に向ける前の動作の確認が作った）。取得した重み・コード・package の cache は `$P` の下だけ。

### 6.3 秘匿の検査と禁止領域の検査（完了判定 n。`$P/end/`）

```
秘匿の検査（hdp_final.py secrets。種類とファイルと行だけを出し、値は出さない）: 322 ファイルで 0 件
  対照: 偽の文字列を一時ファイルに置く → 1 件検出（種類 hf）。一時ファイルは検査の後に消した
make forbidden-check TASK=本契約: status pass、changed 62、permitted 34、violations 0、rejected_allowances 0
対照 make forbidden-check（task なし）: status fail、violations 34（本契約の新しいファイルが「禁止領域 experiments/ の内側」として出る）
make task-validate: OK（終了コード 0）
ruff: 新しいファイルと併合の script は指摘 0。comment を足した既存の script に残る 5 件は、起点の版と同じ指摘（直していない）
```

### 6.4 送出（完了判定 o）

```
commit d20a50ae（62 ファイル）→ git push -u origin feat/hand-merge-fix-and-detector-prep
gh pr create --base phase0 → https://github.com/takuya3h/m2/pull/348
gh pr view --json number,baseRefName,headRefName,isDraft,state,url:
{"baseRefName":"phase0","headRefName":"feat/hand-merge-fix-and-detector-prep","isDraft":false,"number":348,"state":"OPEN","url":"https://github.com/takuya3h/m2/pull/348"}
make task-report（commit e437e471 の後）: 終了コード 0
{"task_id": "T-2026-12-18-hand-merge-fix-and-detector-prep", "verdict": "pass", "n_issuer_defects": 3, "report_sha256": "06a0f2a2c4af5040b171e3a04a34117f0673da984bbffe1b56177613e2519c70", "report_bytes": 13707, "replaced_blocks": 0}
```
