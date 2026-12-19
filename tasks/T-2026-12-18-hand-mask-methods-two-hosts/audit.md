
### gpu-acquire（2026-12-18 23:48:30 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-18 23:48:30 JST 〜 2026-12-18 23:48:30 JST、判定 2 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: GPU0 pid 1809556（解放を確かめた（GPU0 の memory.used 16 MiB）） / GPU1 pid 1727877（解放を確かめた（GPU1 の memory.used 16 MiB））
```

## 段 A の記録（開始時。2026-12-18 23:40 〜 2026-12-19 01:10 JST）

### 始めるとき

- 分類: 通す（汚れ 0、退避 0、無視の追加 0）。`[task-start] .sync-pause を作成`（この契約の目印）
- `make task-validate`: OK、WARN なし。`make task-restamp`（表示だけ）: 変更なし
- `make task-preflight`: 7 PASS / 0 WARN / 7 SKIP（P2・P3・P4・P5・P12・P13・P14）/ 0 FAIL

### 開始状態（完了判定 a）

| 項目 | andrew | bengio |
|---|---|---|
| HEAD | 5ffeafd0（起点 origin/phase0） | 5ffeafd0（分岐 feat/grasp-hand-pipeline-a-bengio） |
| 未追跡・変更 | 契約フォルダだけ | 0 |
| 保存先の空き | 1,145,706,778,624 B | 865,522,913,280 B |
| compute プロセス | 0（常駐 2 本は gpu-acquire が止めた） | 2（hold4.py。利用者が、使う直前に止めてよいと指示） |
| 数え方の対照 | 無い実行ファイル 0、zsh 7、bash 7 | 無い実行ファイル 0、zsh 9、bash 8 |
| 仮想環境と入力の hash | `$P/start/`（.venv 22a19b32、.venv-relation-detr 11704677、.venv-dfine 4d808d5a、.venv-rfdetr 44ebf44e、.venv-sam3 3a9918e3、data/annotations 1fb5f958、data/processed 3b831362、data/splits d1341e9e、third_party b8188c6c、tools 016a7ba7） | `$P/start/`（.venv c15645a0、.venv-relation-detr bdb10780、data/annotations 2489d377、data/processed 3b831362、data/splits d1341e9e、third_party 05686d88、tools 016a7ba7） |
| 配布元の認証（在るか無いか） | 在る。DINOv3 2 つと SAM 3 の重みに届く | 在る。同じ |

- 開始時の試験（andrew）: 6 failed・1064 passed・5 skipped（失敗の名前は `$P/logs/tests_start.txt`）
- 学習と評価に使う画像 14,158 枚の sha256 の一覧は、二台で一致（aa2361ae…）。注釈 5 ファイルも一致（aadd458d…）

### G1（段 A の後）: 通過

- 保存された予測から、今の手の塔の mask の AP は 0.6777540176968195。記録との差 0.0
- 対照: 予測の mask を 1 個空にすると 0.6771361629186479
- bengio は、既に在る ssh の設定と鍵で届く。known_hosts は変えていない

### 用意したものの検査（`experiments/analysis/hand_mask_methods/records/`）

- DINOv3 の重みの写し（dino_check.json）: transformers の出力との相対差は最大 2.0e-5。対照（1 つの倍率を 1.5 倍）は 0.056 以上
- C-3・C-4 のデータの取り出し（d2_parity.json）: 今の塔の取り出しとの不一致 0、色の変換の画素の差 0.0
- C-3 の変形注意（拡張を build したもの）と PyTorch だけの計算の差 1.8e-7。対照 0.128
- 学習のフレーム（data.json）: 12,643 枚、動画は train の 10 本だけ。val・test との共通 0、04 を足すと共通 1

### 試走で直したこと

- SAM 3 の公式のコードは、作った時に自動混合精度の文脈に入ったままになる。そのままだと、更新の後も変換済みの重みの控えが使われるので、D-2 の学習の前に文脈を出る
- SAM 3 の画像の encoder に、勾配を切る推論専用の計算が 1 か所在り、学習が止まる。保存先の写しだけを 1 行直した（tools/sam3_train.patch）

## G2（段 B の後）: 通過

`records/plan.json`（見積もり、4 枚への割り当て、残す候補）と `records/settings.json`（候補ごとの設定）に書いた。学習の前の時刻が `written_at` に在る。見積もりの時点で残す候補は無い。

## bengio で行った操作（学習を始めるまで）

- 2026-12-19 01:03:29 JST: 利用者の指示で、GPU を占有していた hold4.py の 2 つ（pid 3178806・3178807、`.venv/bin/python hold4.py <gpu> 0.51 12`、作業場所 `~/slocal2/vram_hold`）を、命令と作業場所を照合してから TERM で止めた。直後に hold4.py は 0 件、GPU の使用は 39・37 MiB。ほかの compute プロセスは無かった
- 新しく作ったもの: repo の直下の `.venv-d2` と `.venv-sam3tr`、保存先の `hand_mask_methods/`（コードの写し `code/m2` は commit c6515daf。その中の `data/raw` は、bengio の repo の `data/raw` への symlink）
- 変形注意の照合（bengio の `.venv-d2`）: 相対差 1.78e-7、対照 0.403
- 学習を始めた後も、bengio の repo の `git status` は空のまま

## 学習の開始

2026-12-19 01:06:46 JST に、4 枚の GPU で C-1・C-2（andrew）、C-3・C-4（bengio）を同時に始めた（`records/clock.json`）。24 時間の期限は 2026-12-20 01:06:46 JST。

## 段 C〜E の進行（時刻は JST、2026-12-19）

仕事ごとの開始・終了・終了コードは `records/time.json`（REPORT 5 章）。落ちた仕事は 無い。

- 車線は `tools/hmm_queue.py` が割り当て表の順に動かした。どの学習も、途中で止めたり設定を変えたりしていない
- 14:36 に利用者から「精度に影響が出ない範囲で、なるべく早く終わるように並列で」と指示を受けた。測ったことと、したこと:
  - 4 枚とも学習中で使用率 89〜100%。残りの候補で動いていないのは S-1 だけで、14:38 に C-4 が終わった GPU（bengio 1）で自動で始まった
  - C-5 を 2 枚に分ける、やり直す、停止規則を短くする、S-1 の batch を増やす、は値が変わるのでしていない（C-5 の保存物に optimizer の状態は無く、続きから始められない）
  - bengio の GPU の電力の上限は 220 W（既定は 300 W。andrew は 300 W）。変えていない
  - 学習の後の推論だけを、空いた GPU に分けた。C-5 の最後の epoch の評価を andrew 0（`$P/setup/par_c5.sh`）、S-1 の epoch ごとの推論を bengio 0（`$P/setup/par_s1.sh`）。車線も同じ評価をするので、2 つの結果を比べた: 一致した。S-1 は epoch 1・2 の予測のファイルの sha256 が同じ（552e677b…、4d589ec7…）。C-5 の最後の epoch も同じ（df48cb01…。mask の AP 0.6931684200506281）

## G3（段 E の後、候補ごと）

評価の対照は、全候補が同じ採点の道具（`tools/hmm_eval.py`）を通るので 1 度だけ取った（`records/controls.json`、REPORT 8 章）。

| 候補 | 学習 | 判定 |
|---|---|---|
| C-1 | 終了コード 0。6 epoch、停止規則 | 通過 |
| C-2 | 終了コード 0。9 epoch、停止規則 | 通過 |
| C-3 | 終了コード 0。6 epoch、停止規則 | 通過 |
| C-4 | 終了コード 0。8 epoch、停止規則 | 通過 |
| C-5 | 終了コード 0。12 epoch、停止規則 | 通過 |
| D-1 | 検出 4 本と P1・P2 は終了コード 0、検出はすべて停止規則。SAM 3 は学習なし | 通過 |
| D-2 | 終了コード 0。5 epoch（上限）。選んだ epoch は最後の 5（人の bounding box を渡した val の平均 IoU が、学習の前 0.9368 → 0.9533） | 通過 |
| S-1 | 終了コード 0。2 epoch（置いた長さ）。選んだ epoch は最後の 2（val の mask の AP 0.6040 → 0.6090） | 通過 |

## 途中の検査で見つけて直したこと（2026-12-19 15:00 ごろ）

- 終わりの検査を予行した。開始時の一覧との比較は、2 台の仮想環境・`data/`・`third_party`・`tools`・andrew の保存先で変わりなし
- bengio の保存先で変わっていたのは 1 つだけ: `T-2026-11-06-grasp-pilot-d-rerun/logs/gpu_watch.csv`。別の契約の監視（`gpu_watch.sh`、pid 1505649、本契約の前から動いている）が書き足し続けている。本契約は触れていない
- **SAM 3 の公式の学習の道具は、環境変数をすべて log に書く。** andrew の S-1 の試走の log 4 つ（`$P/trials/s1/` の下）に、この作業のセッションの通信用の token（`CLAUDE_CODE_MESSAGING_TOKEN`）が写り込んでいた。値を表示せずに、その行と `SSH_AUTH_SOCK` の行を `[伏せた]` に置き換えた。
  保存先と repo の本契約のファイル 47,066 個（重みと cache を除く）に同じ値は残っていない。bengio の S-1 の log に秘匿の名前は無い（`WANDB_API_KEY` は文字列 offline）
- 検査に残る 1 件（`trials/tower/preds_cnxl.json` の種類 hf）は、mask を圧縮した文字列の偶然の一致である

## 段 F の記録（時刻は JST）

### bengio の終了状態（2026-12-19 22:25。S-1 の推論が終わり、本契約のプロセスが無くなった後）

- 開始時の一覧との比較（`hmm_final.py compare $P/start $P/end`）: `data/` 262,076・保存先 24,592・`experiments/` 48,449 の既存のファイルに、増えた・消えたものは無い。大きさか更新時刻が変わったのは、上に書いた別の契約の `gpu_watch.csv` の 1 つだけ
- 中身の hash: `.venv`・`.venv-relation-detr`・`data/annotations`・`data/processed`・`data/splits`・`third_party`・`tools` は開始時と同じ
- repo: 分岐 feat/grasp-hand-pipeline-a-bengio、HEAD 5ffeafd0、`git status` は空（開始時と同じ）。compute プロセス 0（`hold4.py` は再起動していない）。数え方の対照は、無い実行ファイル 0、zsh 9、bash 8
- 対照（完了判定 j）: 保存先のファイルを数えて 79,340、1 つ足して 79,341、消して 79,340
- S-1 の log に出る秘匿の名前は `WANDB_API_KEY`（値は文字列 offline）だけ

### bengio に残したもの（消していない）

| 場所 | 中身 | 大きさ |
|---|---|---|
| `~/slocal2/m2/.venv-d2` | C-3・C-4 の仮想環境（detectron2） | 7.4 GB |
| `~/slocal2/m2/.venv-sam3tr` | S-1 の仮想環境（SAM 3 の学習） | 7.5 GB |
| `$P/runs`、`$P/ckpt` | C-3・C-4・S-1 の学習の記録、重み、予測 | 30 GB、3.0 GB |
| `$P/trials` | 試走の出力（成果に使っていない） | 21 GB |
| `$P/weights`、`$P/cache`、`$P/inputs` | 公開の重み、取得の cache、前の契約の材料の写し（検出と SAM 3 の重み、コード、手の注釈） | 8.6 GB、7.6 GB、8.1 GB |
| `$P/code/m2`、`$P/src`、`$P/build` | コードの写し（commit c6515daf）、公式のコード、拡張の build | 871 MB、189 MB、108 MB |
| `$P/ann`、`$P/checks`、`$P/{start,mid,end}`、`$P/{logs,queue,setup,wandb}` | 注釈の写し、検査、状態の一覧、log | 計 約 0.6 GB |

- `$P/weights/*.part` の 3 つ（計 2.3 GB）は、取得をやり直したときの残り物で、使っていない
- 保存先の空きは 865,522,913,280 B → 764,269,998,080 B

### andrew の終了状態（2026-12-20 05:43。C-5 が 05:37:48 に終わり、本契約のプロセスが無くなった後）

- 開始時の一覧との比較（`hmm_final.py compare $P/start $P/end`）: `data/` 262,081・保存先 75,250・`experiments/` 49,857 の既存のファイルに、増えた・消えた・変わったものは無い。`experiments/` に増えたのは本契約の出力 39 個だけ
- 中身の hash: `.venv`・`.venv-relation-detr`・`.venv-dfine`・`.venv-rfdetr`・`.venv-sam3`・`data/annotations`・`data/processed`・`data/splits`・`third_party`・`tools` の 10 個は開始時と同じ
- compute プロセス 0。数え方の対照は、無い実行ファイル 0、zsh 5、bash 7。保存先の空きは 1,145,706,778,624 B → 1,049,041,485,824 B
- 新しく作った仮想環境は `.venv-d2` と `.venv-sam3tr`（どちらも repo の直下。git と同期の対象外）

### 終了時の試験（andrew）

- 6 failed・1064 passed・5 skipped（50.68 秒、`$P/logs/tests_end.txt`）。失敗の 6 件の名前は開始時と同じ

### 秘匿の検査

- repo の本契約の出力 47 個（報告、記録、道具、README、実験の記録）: 検出 0 件。対照の偽の文字列 1 件は検出し、消した
- 保存先の log・学習の記録・車線・設定・W&B の手元の記録・S-1 の試走の 250 個: 検出 2 件（S-1 の epoch 1 の予測のファイル 2 つ、種類 hf）。どちらも mask を圧縮した文字列（`counts` の値）の中の偶然の一致である
- この作業の環境に在る秘匿の値そのものとの照合: 356 個のファイルで 0 件

### 変更の範囲

- `make forbidden-check`（task を渡す）: pass、違反 0。対照として task を渡さないと fail、違反 39 件（すべて `experiments/analysis/hand_mask_methods/` の下）
- 変えたもの: `experiments/analysis/hand_mask_methods/`（新規）、`tasks/T-2026-12-18-hand-mask-methods-two-hosts/`、`tasks/inbox.d/T-2026-12-18-hand-mask-methods-two-hosts.md`、`README.md` と `docs/experiment_log.md` の末尾への追記
