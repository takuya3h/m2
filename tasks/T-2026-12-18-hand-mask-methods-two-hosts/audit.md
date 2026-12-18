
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
