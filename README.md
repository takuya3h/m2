# egosurgery_multitask

EgoSurgery データセット上で、**術具検出と工程認識のあいだの方向性条件付けと相互改善**を測る
CV 研究プロジェクト。設計は**二塔・界面分離型**である。各タスクが自前の最良モデル（**塔**）を
持ち、検出塔は術具ラベルのみ、工程塔は工程ラベルのみで学習して凍結する。結合は塔と塔のあいだの
小さな学習モジュール（**界面**）だけで行い、**比較で変えるのは界面の入力だけ**にする。

相互改善は**定義 A（同時改善）**を主判定に置く。双方向腕で検出と工程の差がともに正で主判定を
満たすことである。達成できない場合は第二段（一方向のみ改善・他方は非劣化。執筆方針を変え改題を
検討）、第三段（両方向とも差が実質零。分析論文と単独の最高性能）へ移る。**各段の論文の形は
先に決めてある。**

論文の主張は先に固定しない。**競合する三つの仮説を事前登録**し、識別実験で残ったものから決める。

- **H1 方向依存** — 転移の符号はどちらの方向かで決まる
- **H2 次元選択則** — 符号と大きさは通す次元の性質で決まり、方向は二次的
- **H3 受け取り手表現依存** — 情報の価値は送り手の質ではなく受け取り手の表現に条件付けられる

**方針の全文の正本は外部の記録場所にある。** 本 README はその要点を実行者向けに写したものである。

---

## 現在の状態（2026-08-28）

**現在地は Stage 0（土台整備）の起票前である。** 段階は Stage 0 から Stage 5（拡張）まで並び、
関門は G0・G1・G1.5・G2・G3・G4 が置かれている。

**投稿先は MICCAI 2027 または IPCAI 2027。どちらを主目標にするかは未決**であり、
G0 の所要時間を実測してから決める。

**保留と未了が二件ある。**

- 中核主張の一つ（凍結源を替えると工程側の差の符号が反転したという記録）の
  **数値の出所照合が未了**である。Stage 0 の調査契約で照合する
- 手術の手アノテーション完全版の組立は**保留**（利用者の判断待ち）。手信号を使う腕はその後

2026-08-28 より前の作業記録は
[`docs/history/README_log_2026-05_to_2026-08.md`](docs/history/README_log_2026-05_to_2026-08.md)
にある。**当時の記録であり、現行方針ではない。**

---

## 設計原則

**中心にあるのは一つである。受け取り手（塔と界面の型・容量・水準・スケジュール・種）を
全腕で同一にし、変えるのは界面の入力だけにする。**

1. **受け取り手を全腕で揃え、界面の入力だけを変える** — 比較したい量以外を動かさない。
2. **塔は自前で最良にしてから凍結する** — 検出塔は術具ラベルのみ、工程塔は工程ラベルのみで学習する。
3. **方向は四腕で測る** — なし・検出から工程・工程から検出・双方向。
4. **参照入力段は四段** — 空・予測・正解・正解と予測の和。**上限として使えるのは最後の段だけである。**
5. **学習範囲は三水準** — 入力適合層のみ（W1）、末端ブロックまで（W2）、受け取り塔全体（W3）。
6. **`src/` と `configs/` と `experiments/` を絶対に分ける** — コード・設定・実験結果の混在は再現性を壊す。
7. **すべての実験に「証拠」を残す** — 6 点の必須証跡（`config.yaml` / `command.sh` / `git_commit.txt` / `metrics.json` / `per_class_ap.json` / `notes.md`）と実行ホスト `server.txt` を自動保存する。
8. **`data/` は Git 管理しない** — ただし `data/splits/` と `data/README.md` は Git 管理する。
9. **論文は最初から作る** — `paper/` は Day 1 から存在する。

**撤回された原則**（全比較対象を同一の凍結 backbone に載せる／工程側の分母を独立に最適化しない／
分母を系統ごとに複数運用する／段階実験の連番による命名とその分母追跡を中核に置く）は
[`docs/history/README_log_2026-05_to_2026-08.md`](docs/history/README_log_2026-05_to_2026-08.md)
にある当時の記録を参照。**現行の設計原則には含めない。**

**将来拡張として残している要素**: セグメンテーション、関係推論、視点外カメラ。

---

## セットアップ（軽量開発用）

```bash
# 依存関係のインストール（開発用ツールを含む）
pip install -e ".[dev]"

# W&B / Notion 認証を暗号化 .env.gpg から現在のシェルへロード
source scripts/load_env.sh
```

`uv` を用いる場合:

```bash
uv venv
uv pip install -e ".[dev]"
```

平文 `.env` は commit しない。新規ホストでの暗号化環境の準備と復旧手順は
[`docs/secrets_and_tracking.md`](docs/secrets_and_tracking.md) を参照。
GPU 本実験には、以下の「推奨セットアップ」で CUDA / mmcv / mmdet / Mamba まで導入する。
現行サーバーは **Ubuntu 24.04 / CUDA 12.9 / gcc 13** で、追加のシステム導入は要らない。

### 推奨セットアップ（uv 仮想環境 + CUDA + mm系 + Mamba）

mm 系（mmcv/mmdet）と mamba-ssm/causal-conv1d の CUDA 拡張は、**torch 2.1.2+cu118 に合わせた
prebuilt wheel** で入れる。本体 `.venv` は何もビルドしないので、システムの nvcc の版は問わない。検証済み構成:

```bash
# 仮想環境を作成して有効化
uv venv .venv --python 3.11
source .venv/bin/activate

# torch 2.1.2 + cu118（mmcv / mamba の prebuilt wheel がこの組に合わせてある）
uv pip install torch==2.1.2 torchvision==0.16.2 --index-url https://download.pytorch.org/whl/cu118

# コア依存（numpy<2 を torch 2.1 系に合わせて固定）
uv pip install "numpy<2" hydra-core omegaconf wandb timm "peft==0.13.2" \
  "transformers==4.44.2" albumentations opencv-python scikit-learn scipy pandas \
  matplotlib seaborn einops tqdm rich pycocotools pytest mmengine

# mmcv / mmdet（cu118/torch2.1 の prebuilt wheel）
uv pip install mmcv==2.1.0 --find-links https://download.openmmlab.com/mmcv/dist/cu118/torch2.1/index.html
uv pip install mmdet==3.3.0

# numpy<2 を先に pin（mmdet 等が numpy 2.x を引き込むと torch 2.1 系の C 拡張が壊れる）
uv pip install --force-reinstall "numpy<2"

# ビルドツール（setuptools<80 が必要）
uv pip install "setuptools<80" ninja packaging wheel

# mamba-ssm / causal-conv1d（GitHub の prebuilt wheel を直接導入）
# 注: mamba-ssm 2.2.2 の PyPI sdist には csrc/ ディレクトリが含まれずソースビルド不可。
#     setup.py の GitHub wheel 自動 DL も 403 を返すケースがあるため URL を明示する。
WHEEL_DIR=/tmp/egosurgery_wheels && mkdir -p "$WHEEL_DIR"
CC=causal_conv1d-1.4.0+cu118torch2.1cxx11abiFALSE-cp311-cp311-linux_x86_64.whl
MS=mamba_ssm-2.2.2+cu118torch2.1cxx11abiFALSE-cp311-cp311-linux_x86_64.whl
curl -fSL -o "$WHEEL_DIR/$CC" "https://github.com/Dao-AILab/causal-conv1d/releases/download/v1.4.0/$CC"
curl -fSL -o "$WHEEL_DIR/$MS" "https://github.com/state-spaces/mamba/releases/download/v2.2.2/$MS"
uv pip install --no-deps "$WHEEL_DIR/$CC" "$WHEEL_DIR/$MS"

# プロジェクトを editable install（egosurgery を import 可能にする。PYTHONPATH 不要）
uv pip install -e .          # 開発ツール込みなら -e ".[dev]"
```

`pyproject.toml` は src レイアウトのパッケージ発見・pytest（`pythonpath=["src"]`）・
ruff・black・coverage を定義する。`pip install -e .` 後は `PYTHONPATH=src` は不要。
torch / mmcv 系 / mamba-ssm は CUDA 依存のため `pyproject.toml` の依存には含めず、
上記の手順で個別に導入する。

検証済み: driver 595 / CUDA 12.9 のホスト（2026-10-13 andrew。旧構成は driver 535）で cu118 ランタイムが
動作し、`torch.cuda` / mmcv 2.1 / mmdet 3.3 / mamba-ssm 2.2.2 / causal-conv1d 1.4.0 がすべて GPU で動作。
`transformers` は mamba-ssm 2.2.2 が旧 generation API を参照するため 4.44.2 に固定。

### 別マシンでの環境再現（推奨）

検証済み環境を他サーバで完全再現するための再現セット（すべて Git 管理）:

```bash
bash scripts/setup_env.sh   # 本体 .venv: 作成〜全依存導入〜検証まで自動

# 検出器（Relation-DETR）側も使うとき
bash scripts/restore_relation_detr_source.sh   # third_party/Relation-DETR に main.py が無いときだけ
bash scripts/setup_env_relation_detr.sh        # .venv-relation-detr + MS-Deform-Attn のビルド検証
```

- `requirements.lock.txt` — 全 100 パッケージの厳密バージョン（`uv pip freeze`）
- `scripts/setup_env.sh` — index URL・find-links・prebuilt wheel の取得を含む再現スクリプト
- `requirements.relation_detr.lock.txt` / `scripts/setup_env_relation_detr.sh` — 検出器 venv の厳密版と構築
- `scripts/restore_relation_detr_source.sh` — 上流 clone + `third_party_snapshot/<host>/` の patch・tarball で
  ソースを復元（既定は efros の版。**どの版を正とするかは研究上の判断**）
- `docs/environment.md` — OS / driver / CUDA Toolkit 11.8 等のシステム層の記録
- `docs/reproduce_on_new_machine.md` — 別マシンの Claude Code 向け再現指示書

前提: NVIDIA driver 525 以降・uv。検出器 venv だけが CUDA Toolkit（nvcc 12.x か 11.8）を使う。
既存の venv を作り直すときは `UV_VENV_CLEAR=1` を付ける。

---

## 別マシンで完全再現する手順（クローン → 学習開始まで）

新しいサーバで本リポジトリを 0 から立ち上げる手順を順番に示す。
**`scripts/setup_env.sh` だけでは不足**で、以下のシステム準備とデータ配置が前提となる。

### 0. ハードウェア／OS 要件

| 項目 | 要件 |
|---|---|
| OS | Ubuntu 24.04 LTS（現行サーバー。旧構成の 22.04 でも通る） |
| NVIDIA driver | **535 以降推奨**（最低 525。現行サーバーは 595。`nvidia-smi` で確認）|
| GPU | **VRAM 24GB 以上 × 1 枚以上**。S0/S2 の DINO 学習は batch 4 で 23-48GB 消費。RTX A6000（49GB）×2 で検証済み |
| ディスク | データ・重み・実験結果込みで **40GB 以上空き**（EgoSurgery 約 15GB + COCO 事前学習重み 約 400MB + 実験ログ）|
| RAM | 32GB 以上推奨（DataLoader workers + mmdet で消費）|

### 1. システムパッケージのインストール（root 権限）

```bash
# uv（Python パッケージマネージャ）
curl -LsSf https://astral.sh/uv/install.sh | sh
# pyenv 経由で Python 3.11 を入手するか、uv 内蔵の Python ダウンロードに任せる
```

CUDA Toolkit は現行コンテナの 12.9（`/usr/local/cuda`）をそのまま使う。**CUDA 11.8 を足す必要はなく、
足さないこと**（nvcc 11.8 は gcc 13 を扱えない。経緯は `docs/environment.md`）。本体 `.venv` は nvcc を
使わず、検出器 venv の MS-Deform-Attn は nvcc 12.9 でビルドして凍結源の出力を bit 一致で再現する。

### 2. リポジトリのクローン

```bash
git clone git@github.com:takuya3h/m2.git egosurgery_multitask
cd egosurgery_multitask
```

`phase0` は統合幹であり、実験を直接実行しない。各ホストでは
[`docs/host_autosync_onboarding.md`](docs/host_autosync_onboarding.md) に従って、
割り当て済みの `exp/<論理ホスト名>` ブランチへ切り替えてから実験する。

### 3. Python 環境のセットアップ

```bash
bash scripts/setup_env.sh         # venv 作成〜全依存導入〜import 検証まで自動
source .venv/bin/activate
PYTHONPATH=src .venv/bin/python -m pytest tests/ -q

# 検出器（Relation-DETR）側も使うとき
bash scripts/restore_relation_detr_source.sh   # ソースが無いときだけ
bash scripts/setup_env_relation_detr.sh
```

### 4. データセットの取得と配置

**Git に含まれない要素 — 別途取得が必要**:

| 取得物 | 入手元 | 配置先 |
|---|---|---|
| EgoSurgery-Tool / Phase の動画フレーム | プロジェクトページ（公式配布、要承認） | `data/raw/ego/{train,val,test}/<vid>/<vid>_<sess>_<frame>.jpg` |
| EgoSurgery-Tool 公式 COCO 注釈 | 同上配布物 | `data/annotations/egosurgery_tool/tool/{train,val,test}.json` と `hand/{train,val,test}.json` |
| EgoSurgery-Phase 工程 CSV | 同上配布物 | `data/annotations/egosurgery_phase/<vid>_<sess>.csv` |

最終的に `data/raw/ego/` 直下に **論文準拠 split**（10/2/3 videos）で配置されている必要がある:

```
data/raw/ego/train/{01,02,03,06,08,11,12,13,14,15}/<frame>.jpg
data/raw/ego/val/{09,10}/<frame>.jpg
data/raw/ego/test/{04,05,07}/<frame>.jpg
```

`data/annotations/egosurgery_tool/{tool,hand}/{train,val,test}.json` を上記レイアウトで
配置したのち、本リポジトリ用の派生注釈を生成する:

```bash
# tool 注釈を instances_*.json に展開（公式 tool/*.json をそのままコピー）
cp data/annotations/egosurgery_tool/tool/train.json data/annotations/egosurgery_tool/instances_train.json
cp data/annotations/egosurgery_tool/tool/val.json   data/annotations/egosurgery_tool/instances_val.json
cp data/annotations/egosurgery_tool/tool/test.json  data/annotations/egosurgery_tool/instances_test.json

# tool + hand 19 クラス統合 COCO の生成（S2 で必要）
python scripts/build_tool_hand_coco.py
```

**注意**: `data/splits/ego_*.txt` は git 管理されており、論文準拠の動画 ID リストが
入っている（変更禁止）。`scripts/preprocess_ego.py` を独自実行する場合は
最後に `assert_paper_split()` が走り、論文 Table 3a と一致しない場合 `AssertionError`
で停止する（再発防止策、M2研究計画 §15.3 参照）。

### 5. 環境変数とトークン

```bash
source scripts/load_env.sh
```

標準運用では `scripts/load_env.sh` が暗号化済み `.env.gpg` を復号し、W&B と Notion の
認証情報を現在のシェルへ読み込む。平文 `.env` は秘密情報なので commit しない。
本実験前は `WANDB_API_KEY` と `NOTION_API_KEY` が読み込まれたことを確認する。
認証が無い場合、追跡処理は学習を止めず no-op になるが、本実験の正規運用ではない。
意図的に W&B を無効化するスモークでは `logging.wandb_enabled=false` を CLI override で渡せる。

#### 論理サーバー名 `SERVERNAME` の注入（各ホストで 1 回）

`resolve_server_name()` は `SERVERNAME` → `EGOSURGERY_SERVER_NAME` →
`cfg.logging.server_name` → `socket.gethostname()` の順で解決し、結果を実験フォルダの
`server.txt` へ書く。最後の砦の `gethostname()` はコンテナ環境で衝突する（ilya と philip は
いずれも `aolab` を返す）ため、**各ホストで論理名を明示する**。

```bash
bash scripts/sync/setup_host_servername.sh --dry-run bengio   # 空実行（何も書かない）
bash scripts/sync/setup_host_servername.sh bengio             # 適用（冪等）
bash scripts/sync/setup_host_servername.sh --verify           # 現在の解決結果のみ表示
```

- 論理名は小文字英数とハイフン、2〜20 文字。先頭と末尾はハイフン以外。
- 既に同じ値が宣言済みのファイルは skip する。**異なる値が宣言されていれば上書きせず終了する**
  （改名は既存の宣言を手で除いてから）。
- 書き込み先は `~/.zshenv` / `~/.profile` / `~/.bashrc` の 3 つ。標識付きブロックを追記するだけで、
  既存行は書き換えない。戻すときは `# >>> egosurgery SERVERNAME >>>` から
  `# <<< egosurgery SERVERNAME <<<` までの 3 行を削除する。

**なぜ `~/.zshenv` が主経路か。** ログインシェルは zsh であり、zsh は `~/.zshenv` を
対話・非対話・ログイン・スクリプトの全形態で無条件に読む。bash にはこれに相当する
利用者ファイルが無い（`~/.bashrc` は非対話で早期 return、`~/.profile` はログインシェル限定）。
学習が対話シェルから起動されるとは限らないため、全形態を覆える `~/.zshenv` を主経路に据える。

**既知の限界。** `env -i bash -c` のように環境を空にした非対話 bash は、どの利用者ファイルでも
覆えない（`BASH_ENV` 自体が環境変数のため clean env からは設定できない）。覆うなら
`/etc/environment`（PAM 経由・要 root・システム全体）か、起動側での明示 export が要る。

### Notion 連携（配布台帳のみ）

**CLI が Notion に触れるのは配布台帳（`task_distribution`）だけである。**
2026-08-31 に記録系を再構成した。ID レジストリ `configs/notion.yaml` は非秘密・commit 可、
token は暗号化 `.env.gpg` から `scripts/load_env.sh` が現在のシェルへ読み込む。
詳細 → [`docs/notion_integration.md`](docs/notion_integration.md)。

- **使う経路**: 契約の取り込み `make task-notion` / `make task-start`（`tools/fetch_task.py`）と、
  完了報告の送り返し `make task-report`（`tools/report_task.py`）。この二つだけ。
- **新しい面**（運用正本・現在地と現行計画・マスター・知見/決定・アーカイブ）は
  **Claude アプリの面であり CLI は読まない**。識別子は登録簿の `claude_app_surfaces` に
  人が引くために載せてあるだけで、コードから解決しない。
- **退役**: 旧データベース群（run 台帳・意思決定ログ・失敗知見・実験手順書・プロンプトライブラリ）と
  旧頁群は凍結した。自動投稿は明示的に止めてあり、呼ばれても投稿せず退役の旨を返す。
  内容は Notion ではなく repo の写しを読む（`docs/archive/notion/db/<KEY>/`）。
  読み取りの道具だった `notion_context_pack.py` は `scripts/retired/` へ移した。

### 6. 動作確認（sanity check）

```bash
# (a) 単体テスト
PYTHONPATH=src .venv/bin/python -m pytest tests/ -q

# (b) Hydra config の resolve 確認（学習しない）
PYTHONPATH=src .venv/bin/python -c "
from hydra import compose, initialize_config_dir
from pathlib import Path
with initialize_config_dir(version_base=None, config_dir=str(Path('configs').resolve())):
    cfg = compose('default', overrides=['stage=s0_tool_baseline'])
    print('step=', cfg.experiment.step, 'num_classes=', cfg.model.num_classes)
"

# (c) 内蔵 SimpleDetectionHead でのスモーク学習（1 epoch、~1 分、GPU 1 枚）
S0_EXTRA_ARGS="train.real_detector=false model.backbone=dinov2_vits14_reg \
  data.limit=16 data.img_size=224 train.epochs=1 train.freeze_backbone=true \
  data.num_workers=0 logging.wandb_enabled=false" bash scripts/run_s0.sh

# (d) データ split 整合性の自動検証
.venv/bin/python -c "
import sys; sys.path.insert(0, 'scripts'); sys.path.insert(0, 'src')
from preprocess_ego import assert_paper_split
from pathlib import Path
assert_paper_split(Path('data'), strict=True)
"
```

### 7. 本番学習の起動

```bash
# COCO 事前学習重みの自動 DL は run_s0.sh が初回実行時に行う（VFNet 132MB + DINO 263MB）
bash scripts/run_s0.sh   # S0: 6 実験、3 波 × 2 GPU、~9-13 時間
bash scripts/run_s2.sh   # S2: hand 検出、~4-8 時間
bash scripts/run_s3.sh   # S3: phase 認識、~10 分（軽量）
```

### 8. 既知の前提・落とし穴

- **`venv` の必須有効化**: `bash scripts/run_*.sh` は内部で `source .venv/bin/activate` を実行するが、対話セッションでは自分で `source` すること。pyenv グローバル python では mmcv の C 拡張が ABI 不一致で失敗する。
- **DINOv2 重み**: 初回 `torch.hub.load` でダウンロードされる（~/.cache/torch/hub/）。オフライン環境では事前キャッシュ必要。
- **ResNet50 ImageNet 重み**: S3 で初回 `tv_models.resnet50(weights=...)` が自動 DL（~/.cache/torch/hub/checkpoints/、97MB）。
- **Mask DINO / Detectron2**: S0 では mmdet の `dino-4scale_r50` で代替するため、third_party の Mask DINO は必須ではない（オプション）。
- **GPU が 1 枚しか無い場合**: `run_s0.sh` は GPU 数を自動検出し逐次実行へフォールバックするが、合計時間は約 2 倍。
- **失敗実験の保存**: `experiments/_smoke_prior/` `experiments/baselines/_wrong_split_8_2_3/` `experiments/phase0/_failed_s3_weighted/` は過去の失敗ランの証跡。**消さずに残す**（研究 integrity の物理証拠、M2研究計画 §15 参照）。
- **研究計画との整合**: M2研究計画は Notion ページ（社内）に存在。同計画 §15.4 が研究計画への波及項目を集約しているので、計画書を更新する際の参照点とする。

### 基本依存（requirements.txt）

`requirements.txt` は依存の概要一覧。厳密な再現には上記 `requirements.lock.txt` を
用いること。

```bash
pip install -r requirements.txt
```

### Mask DINO (third_party)

Mask DINO は Detectron2 ベースのため `third_party/` に fork を置いて使う
（`third_party/` は Git 管理外）。

```bash
mkdir -p third_party
git clone https://github.com/IDEA-Research/MaskDINO.git third_party/MaskDINO
pip install 'git+https://github.com/facebookresearch/detectron2.git'
cd third_party/MaskDINO && pip install -e . && cd ../..
```

Detectron2 / Mask DINO が無い環境でも、検出ヘッドのラッパーは警告を出して
`None` を返すためパイプライン自体は動作する（テスト環境対応）。

### DINOv2 の重みキャッシュ（任意）

```bash
python -c "import torch; torch.hub.load('facebookresearch/dinov2', 'dinov2_vitl14_reg')"
```

---

## ディレクトリ構造の概要

```
egosurgery_multitask/
├── configs/        # 設定（コードと完全分離）
├── data/           # データ（Git 管理外。splits/ と README.md のみ管理）
├── src/egosurgery/ # 実装コード
├── scripts/        # 実験起動・前処理・集計スクリプト
├── experiments/    # 実験結果（ExperimentManager が自動生成）
├── notebooks/      # 探索用ノートブック（本番実験はやらない）
├── outputs/        # 図表・レポート
├── docs/           # アイデアログ・実験ログ・読書ノート
├── paper/          # 論文（Day 1 から存在）
├── tests/          # テスト
└── tools/          # 補助ツール
```

### `configs/` の 4 軸

設定は Hydra の config group として **4 つの軸**に分解される。コマンドラインで部品を差し替えられる。

| 軸 | 内容 | 例 |
|----|------|----|
| `model/` | モデル部品（backbone / detection_head / temporal / phase_injection / relation / exo / object_token） | `backbone=dinov2_vitl14_reg` |
| `data/` | データセット定義 | `data=egosurgery_tool` |
| `train/` | 学習ステージ設定（stage_a0 〜 stage_d） | `train=stage_a1` |
| `stage/` | S0〜S9 のステップ定義 | `stage=s4_temporal` |

加えて `configs/experiment/`（アブレーション・ベンチマーク一式）と `configs/sweep/`（ハイパラ探索）を持つ。

### `src/egosurgery/` の構造

- `datasets/` — Ego / Exo / ペア / 時系列データセットと変換・サンプラ
- `models/` — `backbones/` `heads/` `temporal/` `object_token/` `feedback/` `relation/` `exo/` `losses/`
  - `feedback/` `relation/` `exo/` `object_token/` `temporal/` は仮説 H1〜H4 に対応するモジュール群
- `engines/` — ステージ別トレーナ（stage_a 〜 stage_d）・バリデータ・フック
- `metrics/` — 検出 / セグメンテーション / フェーズ / 関係 / Δ 評価
- `utils/` — seed 固定・チェックポイント・**実験管理（ExperimentManager）**
- `analysis/` — 埋め込み・失敗事例・注意マップ・ロングテール解析

### `ExperimentManager` が生成する `experiments/` の 6 カテゴリ

`baselines/` `phase0/` `phase1/` `ablations/` `transfer/` `final/` の 6 つ。
個別の実験フォルダは手作業で作らず、`ExperimentManager` が実行時に自動生成する。
詳細は [`experiments/README.md`](experiments/README.md) を参照。

---

## 実験の実行方法

`Makefile` 経由でステップ単位の実験を起動する。

```bash
make s0      # S0: tool 検出ベースライン
make s2      # S2: hand
make s4      # S4: temporal
make s5      # S5: object token
make s6      # S6: bidirectional
make eval    # 評価
make delta   # Δ・σ・§10.1 判定が runindex/ のどこにあるかを表示（算出はしない）
make tables  # 論文表の材料が runindex/verdicts.csv にあることを表示（書き出しはしない）
```

`make s0` は内部で `bash scripts/run_s0.sh` を呼び、`ExperimentManager` が
`experiments/baselines/s0_001_..._seed42/` を採番・生成して証拠ファイルを残す。

---

## 命名規則

実験フォルダは **自動採番**される（手作業で命名しない）。

**命名は方針 v2 の用語に合わせる。腕を区別する軸は、方向・参照入力段・学習範囲の三つである。**

- **方向** — なし / 検出から工程 / 工程から検出 / 双方向
- **参照入力段** — 空 / 予測 / 正解 / 正解と予測の和（**上限として使えるのは最後の段だけ**）
- **学習範囲** — W1（入力適合層のみ）/ W2（末端ブロックまで）/ W3（受け取り塔全体）

**塔と界面は名前の上でも分ける。** 塔は自前で学習して凍結したもの、界面は塔と塔のあいだの
小さな学習モジュールである。**比較で変えるのは界面の入力だけ**なので、名前もその軸で読めるようにする。

連番は `ExperimentManager` が `experiments/{category}/` 配下の既存フォルダを走査して
自動決定するため、命名のゆれや重複が構造的に発生しない。

**旧規則（`{step}_{seq:03d}_{description}_seed{seed}` の S0〜S9 連番と、その分母追跡を
中核に置く枠組み）は撤回されている。** 当時の記録は
[`docs/history/README_log_2026-05_to_2026-08.md`](docs/history/README_log_2026-05_to_2026-08.md)
にある。既存の実験フォルダ名は当時の規則のままである（**過去の記録は書き換えない**）。

---

## 実装状況

### フェーズ I（パイプライン骨格）— 完了

ダミーモデル・ダミーデータで学習〜評価〜証拠保存の骨格を 1 周通せる状態。
実モデル（Mask DINO / DINOv2 等）は未実装で、配線の検証が目的。

実装済みファイル:

以下の `§15.x` 表記は README 内の節ではなく、Notion 上の「M2研究計画」を指す。

| ファイル | 役割 |
|---|---|
| `src/egosurgery/utils/seed.py` | 全乱数生成器の seed 固定 |
| `src/egosurgery/utils/git_utils.py` | git commit hash の取得・保存 |
| `src/egosurgery/utils/experiment_id.py` | 連番付き実験 ID の採番 |
| `src/egosurgery/utils/experiment_manager.py` | 実験フォルダ・必須証跡の生成と終了処理（`server.txt`、eval recipe、証跡限定 auto-sync） |
| `src/egosurgery/utils/git_autosync.py` | `exp/*` 上の証跡だけを安全検査して commit / deploy key push（秘密・5 MiB 超・対象外パスを拒否） |
| `src/egosurgery/utils/eval_recipe.py` | locked-down test_cfg / 論文公式 split サイズ / `build_eval_recipe()`（§15.3 G1） |
| `src/egosurgery/utils/server_name.py` | 実行サーバー名の単一情報源（環境変数 → cfg → hostname の優先順位） |
| `src/egosurgery/utils/logging.py` | `ExperimentLogger` — W&B + ローカルの二重ロギング（W&B 不在時はフォールバック） |
| `src/egosurgery/utils/checkpoint.py` | `CheckpointManager` — top-k 保持 + best 管理 |
| `src/egosurgery/metrics/delta.py` | `DeltaCalculator` — Δ 計算 + eval recipe の整合性検証（不一致なら `InconsistentRecipeError`、§15.4 B / §15.6） |
| `src/egosurgery/engines/trainer.py` | `Trainer` — ダミーモデルで学習・評価ループを回す汎用トレーナー |
| `src/egosurgery/train.py` | Hydra エントリーポイント |
| `configs/default.yaml` / `configs/stage/s0_tool_baseline.yaml` | グローバル設定・S0 ステージ設定 |
| `tests/test_pipeline.py` / `tests/test_delta.py` | パイプライン統合テスト + Δ 整合性検証テスト |

研究計画 §15 反映の patch（2026/05/24 適用）: §15.1 のデータ split 取り違え事故と §15.2 の `score_thr` 不一致事故を踏まえ、`DeltaCalculator` が異なる eval recipe 間の Δ 計算を `InconsistentRecipeError` で拒否する機構と、各実験フォルダへの `server.txt` 記録を追加した。詳細は `prompts/phase1_patch_eval_recipe.md`。

動作確認:

```bash
# 統合テスト
PYTHONPATH=src .venv/bin/python -m pytest tests/test_pipeline.py -v

# ダミー学習の実行 — experiments/baselines/s0_001_tool_baseline_seed42/ を自動生成
PYTHONPATH=src .venv/bin/python -m egosurgery.train \
    stage=s0_tool_baseline seed=42 train.epochs=2 logging.wandb_enabled=false
```

学習後、実験フォルダには `config.yaml` / `command.sh` / `git_commit.txt` /
`metrics.json`（per-class AP の集約・Δ 計算枠を含む）/ `per_class_ap.json`（15 クラス）/
`notes.md` と `logs/` `checkpoints/` `predictions/` `visualizations/` が自動保存される。
さらに実行ホストを `server.txt` に保存する。
同一ステップで再実行すると連番が `s0_002_...` と自動で進む。

学習終了時の `ExperimentManager.finalize()` は、この実験ディレクトリと
`docs/experiment_log.md` だけを commit 対象にする。実 push は `exp/*` ブランチかつ
ホスト別 deploy key がある場合に限られ、秘密らしい内容、5 MiB 超の単一ファイル、
対象外パスを検出すると安全側に停止する。`EGOSURGERY_AUTOSYNC=0` で無効化でき、
同期失敗は学習結果を失敗扱いにせず `~/claude-sync/sync-alerts.log` に残す。
`scripts/train_t1b.py` も非スモーク実行の終了時に同等の auto-sync を行う。

### フェーズ II Part 1（データパイプライン）— 完了

EgoSurgery データの前処理・データセット・augmentation・サンプラを実装。

| ファイル | 役割 |
|---|---|
| `src/egosurgery/datasets/constants.py` | 術具15 / 手4 / 工程9 クラス定義の単一情報源 |
| `src/egosurgery/datasets/ego_dataset.py` | `EgoSurgeryToolDataset` — COCO 形式 bbox データセット |
| `src/egosurgery/datasets/transforms.py` | albumentations による train/val 変換 |
| `src/egosurgery/datasets/copypaste.py` | `BBoxCopyPaste` — 稀少クラス優先 Copy-Paste |
| `src/egosurgery/datasets/samplers.py` | `RepeatFactorSampler` — LVIS 準拠 RFS |
| `src/egosurgery/datasets/datamodule.py` | `EgoSurgeryDataModule` — train/val/test ローダ統合 |
| `scripts/preprocess_ego.py` | EgoSurgery → COCO 形式への前処理 CLI |
| `scripts/generate_copypaste_bank.py` | 稀少クラス crop バンク生成 CLI |
| `scripts/audit_tool_class_distribution.py` | `egosurgery_tool` の split × クラス分布監査 CLI（`report.json` + CSV を生成） |
| `tests/test_datasets.py` | データパイプライン統合テスト（6 ケース） |

### フェーズ II Part 2（Backbone・検出ヘッド・損失）— 完了

DINOv2 backbone・ViT-Adapter・PEFT・検出ヘッド・長尾損失を実装。

| ファイル | 役割 |
|---|---|
| `src/egosurgery/models/backbones/dinov2_registry.py` | `DINOv2Backbone` — DINOv2 ViT/14+registers ラッパー |
| `src/egosurgery/models/backbones/vit_adapter.py` | `ViTAdapter` — 等解像度特徴 → stride 4/8/16/32 |
| `src/egosurgery/models/backbones/peft.py` | `apply_peft` — LoRA / DoRA / QLoRA 適用 |
| `src/egosurgery/models/heads/mask_dino_head.py` | `MaskDINOHead` — Mask DINO ラッパー（依存欠落時は無効化） |
| `src/egosurgery/models/heads/varifocanet_head.py` | `VarifocalNetHead` — mmdet VarifocalNet ラッパー |
| `src/egosurgery/models/build.py` | `build_model` — config からモデルを組み立てるファクトリ |
| `src/egosurgery/models/losses/detection.py` | Seesaw / Focal / GIoU / `DetectionLoss` |
| `src/egosurgery/models/losses/logit_adjust.py` | `LogitAdjustment` — post-hoc logit 補正 |
| `configs/model/backbone/`, `configs/model/detection_head/` | backbone / 検出ヘッド設定 YAML |
| `tests/test_models.py` | モデル統合テスト（6 ケース） |

動作確認:

```bash
pip install -r requirements.txt          # 依存（GPU 環境推奨）
PYTHONPATH=src pytest tests/test_datasets.py tests/test_models.py -v
```

Detectron2 / Mask DINO が無い環境でも検出ヘッドのラッパーは警告を出して
`None` を返すため、パイプラインとテストは動作する。mmdet は導入済み。

### フェーズ II Part 3（S0 評価指標・Stage A トレーナー・実行スクリプト）— 実装完了

S0（術具検出ベースライン）の評価指標・トレーナー・実行スクリプトを実装。

| ファイル | 役割 |
|---|---|
| `src/egosurgery/metrics/detection.py` | `DetectionEvaluator` — COCO mAP / per-class AP / AP_rare/common / 混同行列 |
| `src/egosurgery/metrics/confusion_matrix.py` | 形状類似ペアの混同行列の計算と heatmap 保存 |
| `src/egosurgery/engines/stage_a_trainer.py` | `StageATrainer` + 内蔵 `SimpleDetectionHead`（FCOS 風・スモーク/パイプライン検証用） |
| `src/egosurgery/engines/mmdet_trainer.py` | `MMDetTrainer` — mmdet で実 VarifocalNet/DINO を COCO 重みから fine-tune（S0 基準点の本命） |
| `src/egosurgery/engines/mmdet_components.py` | `EgoCocoMetric`（COCO mAP + AP_rare/common + 15 クラス per-class AP）/ `EgoWandbHook`（train/val 指標を W&B・JSONL へ記録） |
| `src/egosurgery/train.py` | トレーナールーティング（s0/s1/s2 × `train.real_detector` → MMDetTrainer、それ以外 → StageATrainer） |
| `configs/stage/s0_tool_baseline.yaml` | S0 設定（`real_detector=true`・12 epoch・長尾対策・data 契約） |
| `scripts/run_s0.sh` | 実検出器 6 実験（maskdino/varifocanet × 3 seed）を 2 GPU・3 波で実行（`.venv` 自動有効化） |
| `tests/test_metrics.py` / `tests/test_pipeline.py` | 評価指標 8 件 + StageATrainer 10 件のテスト（2026-08-11 実測） |

実 EgoSurgery COCO アノテーションから `data/annotations/egosurgery_tool/instances_*.json`
（train 7427 / val 2230 / test 4265 枚、val は train から 2 動画を hold-out）と
`data/splits/ego_*.txt` を生成済み。`datasets/constants.py` は実データの
正しい 15 クラスへ更新済み。
この 2230 枚は当時の hold-out split で、後続の T1b 評価に使う公式 val 1515 枚とは
評価集合が異なるため、両者の数値は直接比較しない。

```bash
PYTHONPATH=src pytest tests/ -v          # 当時の全 23 テストがパス
# S0 6 実験（実検出器・GPU 実学習）— mmdet で COCO 重みから fine-tune:
bash scripts/run_s0.sh
# スモーク（内蔵 SimpleDetectionHead・小データ・1 epoch）:
S0_EXTRA_ARGS="train.real_detector=false model.backbone=dinov2_vits14_reg \
  data.limit=16 data.img_size=224 train.epochs=1 train.freeze_backbone=true \
  data.num_workers=0 logging.wandb_enabled=false" bash scripts/run_s0.sh
```

**S0 実行アプローチ（実検出器 via mmdet）**: 完了判定 #4「VarifocalNet
mAP ≥ 45.8（公式 SOTA 再現）」は内蔵 `SimpleDetectionHead`（トイ実装）では
到達不能なため、`MMDetTrainer` で mmdet 3.3.0 の実検出器を COCO 事前学習重みから
EgoSurgery-Tool（15 クラス）へ fine-tune する。VarifocalNet は `vfnet_r50_fpn_1x`、
"Mask DINO" 枠は mmdet が Mask DINO 本体を同梱しないため bbox-only S0 で最も近い
実検出器 `dino-4scale_r50` を使用（逸脱は各 notes.md に明記）。3 seeds × 2 detector
= 6 実験を 2 GPU・3 波で実行し、`experiments/baselines/s0_001`〜`s0_006` へ
証拠ファイル（config / metrics / per_class_ap(15クラス) / notes /
visualizations/confusion_matrix.npy）を生成する。

評価は `EgoCocoMetric`（pycocotools COCOeval ベース、`classwise=True` で
per-class AP、稀少 3 クラスから `AP_rare`、残りから `AP_common` を算出）。
学習・検証指標は `EgoWandbHook` が W&B へ送信（`train/*` ロスは iter 軸、
`val/*` 指標と `val_per_class/*` per-class AP は epoch 軸、学習後に混同行列画像と
per-class AP テーブルも記録）。検出の座標系は mmdet 標準パイプラインが内部処理。

**S0 実行結果（実検出器 6 実験完走、cu118 torch + RTX A6000 ×2）**:

| Detector | seed | best epoch | val/mAP | val/mAP_50 | val/AP_rare |
|---|---:|---:|---:|---:|---:|
| Mask DINO (DINO-4scale) | 42  | 5  | **0.327** | 0.451 | 0.129 |
| Mask DINO               | 123 | 10 | 0.296 | 0.402 | 0.111 |
| Mask DINO               | 456 | 9  | 0.321 | 0.435 | 0.140 |
| VarifocalNet            | 42  | 10 | 0.285 | 0.417 | 0.135 |
| VarifocalNet            | 123 | 9  | 0.276 | 0.411 | 0.130 |
| VarifocalNet            | 456 | 9  | 0.272 | 0.399 | 0.125 |

3-seed 平均±標準偏差: **Mask DINO 0.315 ± 0.016 / VarifocalNet 0.278 ± 0.007**（val 分割）。
VFNet seed42 を test split で post-hoc 評価: **test mAP 0.388 / test AP_rare 0.329**。

**完了判定 #4「VarifocalNet mAP ≥ 45.8（公式 SOTA 再現）」は未達**。
- val 0.278 / test 0.388（target 0.458 まで val で 18pt, test で 7pt の差）
- 残ギャップの主因は (1) 標準 1x schedule (12 ep)・固定スケール入力 vs 論文の 2x/multi-scale
  recipe、(2) 長尾対策の差。標準レシピでは収束済み（epoch 8-12 でプラトー）。
- 数値捏造はせず実測値で記録（CLAUDE.md「研究インテグリティ」厳守）。
- 他 8 判定は達成: #1 完走 / #2 命名通り存在 / #3 証拠ファイル一式 / #5 Mask DINO 計測
  / #6 15 クラス per-class AP / #7 3 seed 統計算出可能 / #8 W&B 記録（1500+ uploads/run）
  / #9 当時の pytest 28/28 パス。

### フェーズ II Part 4（S2 手検出 + S3 工程認識）— 実装完了 / 一部判定未達

S2（tool 15 + hand 4 = 19 クラス検出）と S3（frame-by-frame phase 認識・弱ベースライン）を実装。
新規ファイル: `datasets/phase_dataset.py`（CSV→画像インデックス）、`engines/phase_trainer.py`
（frozen ResNet50 + PhaseHead）、`models/heads/phase_head.py` / `models/losses/phase.py` /
`metrics/phase.py`、`scripts/build_tool_hand_coco.py`（tool+hand 19クラス COCO 統合）。

**S2 結果（mask_dino 19-cls × 3 seeds × 8 epoch、S0 best から fine-tune）**:

| seed | best epoch | val/mAP | val/tool_mAP | val/hand_mAP |
|---:|---:|---:|---:|---:|
| 42  | 1 | 0.029 | 0.018 | 0.057 |
| 123 | 1 | 0.032 | — | 0.060 |
| 456 | 1 | 0.028 | — | — |

**判定 #2「hand mAP > 65 & tool mAP Δ(S2-S0) ≤ 1pt」は未達**。
原因: mmengine の `load_from` が DINO の `bbox_head.cls_branches.{0..6}.weight/bias` 全 14 層を
15→19 サイズ不一致で random init し、tool 知識が encoder/decoder の表現と乖離して
catastrophic forgetting（tool mAP 0.327→0.003）。残ギャップを埋めるには COCO 重みからの
19-class 学習（S0 best 経由しない）か、cls_branches 以外の denoising / query embedding の
適切な転移処理が必要。本実装の状況は誠実な実測値として `experiments/phase0/s2_00*` に保存。

**S3 結果（frozen ResNet50 + PhaseHead × 3 seeds × 5 epoch）**:

| seed | best epoch | phase_accuracy | macro_F1 | edit_score | seg_F1@10 |
|---:|---:|---:|---:|---:|---:|
| 42  | 5 | 0.588 | 0.281 | 4.66 | 0.071 |
| 123 | 5 | 0.589 | 0.277 | 4.89 | 0.070 |
| 456 | 5 | 0.602 | 0.298 | 4.92 | 0.071 |

3-seed mean: **accuracy 0.593 ± 0.008 / macro F1 0.285 ± 0.011**（vs random 11%、明確に学習）。
frame-by-frame で時系列を扱わないため edit / seg F1 は低い（S4 の時系列拡張で改善見込み）。
S3 は検出器とデカップル設計のため判定 #2 後半「tool mAP の Δ(S3-S2) ≤ 1pt」は構造的に
**達成**（S3 は検出器を呼ばないため不変）。

**Part 4 判定（5 項目中 4 項目達成）**:
- #1 S2 3 experiments saved → ✓
- #2 hand mAP>65 & tool mAP S0±1pt → ✗（上記）
- #3 S3 3 experiments saved → ✓
- #4 Phase 指標 metrics.json 記録 + loss 減少 → ✓（loss 1.39→0.97 全 seed）
- #5 当時の `pytest tests/ -v` 28/28 → ✓

### 未実装（フェーズ II Part 5 以降）

`models/temporal/`（Part 5）、`models/feedback/`・`relation/`・`exo/`（フェーズ III/IV）。

### 時系列ログ（2026-05 〜 2026-08）

2026-06 から 2026-08 の作業記録は
[`docs/history/README_log_2026-05_to_2026-08.md`](docs/history/README_log_2026-05_to_2026-08.md)
へ移した。**当時の記録であり、現行方針ではない。** そこに書かれた判定規則・分母の運用・
段階実験の枠組みは 2026-08-28 の方針改訂で撤回されている。**現行方針は本 README の冒頭にある。**

---

## Claude Code 連携（`.claude/`）

本リポジトリには Claude Code でのプロジェクト運用を効率化する設定一式を同梱:

- **スラッシュコマンド**: `/run-stage`（ステージ実験の起動・監視）、`/verify-phase`
  （`prompts/` の完了判定検証）、`/delta`（Δ と 1σ 有意性の集計）、`/exp-report`
  （実験フォルダ要約）、`/new-hypothesis`（notes.md 仮説欄の記入）、`/env-check`
  （依存・CUDA の健全性確認）
- **サブエージェント**: `experiment-runner`（GPU 実験の実行・監視）、`delta-analyst`
  （Δ 分析）、`trace-debugger`（学習異常の診断）、`paper-writer`（論文節の起草）
- **スキル**: `run-experiment`、`add-model-component`
- **フック**: `src/`・`tests/` の Python 編集時に ruff で軽量チェック
- **設定**: `settings.json`（権限・フック・共有 env。Git 管理）と
  `settings.local.json`（`PYTHONPATH` 等のマシン固有設定。Git 管理外）

`settings.json` の権限・フック・env を有効化するには Claude Code の再起動が必要。

---

## サーバー間同期（m2-sync: git + Syncthing）

研究サーバー 11 台（he / adam / hinton / lecun / efros / bengio / ian / andrew /
dlsta / ilya / philip）でこのリポジトリは **2 層で自動同期**されている。
日常運用、状態確認、停止条件、復旧の正本は [`OPERATION.md`](OPERATION.md)、
新規ホストの設定は [`docs/host_autosync_onboarding.md`](docs/host_autosync_onboarding.md) を参照。

### 層1: git 管理ファイル（コード・設定・ドキュメント）

通常のライフサイクルは次のとおり。

1. trainer 終了時に `ExperimentManager.finalize()` が必須証跡を限定 commit / push する。
2. 常駐 `keeper` の `m2-sync.sh` または GitHub Actions が、`exp/*` から `phase0` への
   Draft PR を既存 PR と重複しないよう作成する。
3. 人が差分を確認して Draft を解除し、その PR の auto-merge を有効にする。
4. 必須チェックと保護規則を満たすと、GitHub が **merge commit** 方式で `phase0` へ統合する
   （squash merge は使わない）。リポジトリの auto-merge 機能は設定済み。
5. 各サーバーの `keeper` が約 30 分ごとに fetch し、追跡対象が clean、未追跡 blocker なし、
   `origin/phase0` より behind の場合に限って作業ブランチへ自動 merge する。
   conflict 時は merge を abort してログへ残し、自動解決しない。既存の ahead commit は
   現在ブランチが remote 登録済みなら自動 push する。

安全境界:

- trainer 側 auto-sync は `exp/*` とホスト別 deploy key が前提で、実験ディレクトリと
  `docs/experiment_log.md` 以外を stage しない。force-push は行わない。
- keeper は通常変更を新規 commit せず、削除・force-push・conflict の自動解決を行わない。
  ただし手元で作った commit は自動 push の対象になり得るため、WIP を安易に commit しない。
- fetch は GitHub の SSH remote、各ホストからの push は各ホスト専用 deploy key を使う。
  サーバー共通 PAT と Mac の agent forwarding は使わない。
- GitHub Actions の Draft PR 作成だけは repository secret `AUTOSYNC_PR_TOKEN` を使う。
- 同期異常は `~/claude-sync/sync-alerts.log` と `journalctl --user -u keeper` で確認する。
- `runindex/` は追跡外 run が 0 件のホストだけが手動更新し、その後は同じ PR / auto-merge 経路で全台へ配る。

運用は **1 サーバー = 1 定位置ブランチ**（`exp/<論理ホスト名>`）、統合の幹は `phase0`。
論理ホスト名は小文字英数とハイフンのみ、2〜20文字で、日付と `wip` を含めない。
対応は `lecun` / `efros` / `philip` / `andrew` / `ilya` / `bengio` / `he` /
`adam` / `hinton` / `ian` / `dlsta`。既存分岐からの移行手順と旧名は
[`migration_plan.md`](tasks/T-2026-08-10-branch-naming-and-canonical-index/migration_plan.md) を参照する。

### サーバー名の解決（`$(hostname)` を直接使わない）

`hostname` はコンテナ由来で実サーバー名と一致しない。**philip と ilya はどちらも
`hostname=aolab`** を返す。しかも hostname 自体はコンテナ内から変更できない
（`sethostname(2)` に CAP_SYS_ADMIN が要るが、バウンディングセットから落ちているため
root でも不可）。そのため論理サーバー名を明示的に設定する。

- Python: `egosurgery.utils.server_name.resolve_server_name()`
  （`SERVERNAME` → `EGOSURGERY_SERVER_NAME` → Hydra `logging.server_name` → hostname）
- `m2-sync.sh`: `SERVERNAME` → リポジトリ直下 `.servername` → hostname
- 新規ホストでは login shell と systemd の両方で解決できるよう、`.profile` / `.zshenv` と
  `.servername` を設定する。`SERVER_NAME`（アンダースコア有）は別変数なので注意。

同期アラート（`~/claude-sync/sync-alerts.log`）の発信元表記もこの規則に従う。

### 層2: gitignore された実験成果物（Syncthing・星型トポロジ）

サーバー間で開いているポートが SSH のみのため、各ノードから中心への SSH トンネルを使う
**星型**で接続する。正本の `keeper.sh` は `.tunnel_to_中心名` を辞書順で一つ選び、
1 行目の秘密鍵パスと任意の 2 行目の住所から接続先を導出する。2 行目が無い旧形式では
中心名を SSH 別名として使い、目印が無い中心自身はトンネルを張らない。正本の配置と
稼働プロセスの再起動は別契約であり、現時点の稼働版は従来の中心設定のままである。

**同期される（= どのサーバーで生成しても全台に現れる）:**

| 対象 | パターン |
|---|---|
| 実験成果物 | `experiments/**/` の `checkpoints` `logs` `predictions` `visualizations` `tf_log` `training*.log` `last_checkpoint` `*.npy` `*.pt` `*.pth` `*.py` タイムスタンプ付きフォルダ |
| モデル重み全般 | `*.pth` `*.pt` `*.ckpt` `*.onnx` `*.safetensors` |
| 出力・ログ | `outputs/` `logs/` |
| 加工済みデータ | `data/processed/` |
| アノテーション | `data/annotations/pseudo_labels` `data/annotations/egosurgery_hts` `data/annotations/**/*.json` |
| HTS 整形前バックアップ | `data/annotations/egosurgery_hts_bak/`（`.json.bak` を含む） |
| Notion 同期状態 | `.notion_sync.json` |

**同期されない:**

- `.git`・`.claude`・git 追跡ファイル全般（→ 層1 の git 経由で同期）。上の表の場所の中でも、`.gitignore` が
  追跡へ戻すファイル（`experiments/analysis/**/*.py`、`config.yaml`・`metrics.json` などの証跡、
  `logs/val_metrics_by_epoch.json`・`logs/eval_meta_*.json`、g2 の予測）は同期しない（2026-12-07 から）
- 秘密情報（`.env*` `*.key` `*passphrase*`）・`venv` / `.venv` / `__pycache__` 等の環境依存物
- `data/raw`・`data/external`（巨大な生データ。各サーバーで個別配置）
- `third_party`（入れ子 `.git` を含むため。各サーバーで clone）
- `wandb/`（クラウドに記録済み）
- 退避フォルダ `experiments/baselines/_*`・`experiments/phase0/_*`（ローカル証跡）

**ルールの変更方法:** リポジトリ直下の `.stglobalignore` を作業ブランチで編集・commit し、
通常の PR / auto-merge 経路で `phase0` へ統合する。各サーバーの keeper が 30 分以内に
`$M2DIR/.stignore` へ自動反映する（`.stignore` 自体は編集しない。先にマッチした行が勝つ構文に注意）。

**2026-10-07 更新:** HTS の `hand_seg`・`tool_seg`・`hand_tool_seg` の JSON を
内容を変えずに整形し、整形前の12ファイルを `data/annotations/egosurgery_hts_bak/` へ
同じサブフォルダ構成で退避した。退避先は Git 管理から除外し、Syncthing で同期する。
設定配布には `phase0` の取得と keeper の反映が必要で、転送完了は各同期先で別途確認する。

**2026-12-07 更新（同期と git の重なり・古い同期停止の目印・L2-6）:**
契約を始めるたびに出ていた git まわりの異常を、原因から直した。

- **同期と git の重なり**: `.stglobalignore` が `experiments/**/*.py`・`logs`・`predictions` を同期する一方、
  `.gitignore` はその中の一部を追跡へ戻していた。別の台で統合前の契約の道具や証跡が全台へ未追跡（`??`）として
  届き、task-start の分類と forbidden-check を止めていた（bengio 70 件・ilya 81 件。`.git/info/exclude` の一時除外で
  回避した契約が 16〜22 件）。規則を 3 段に並べ替え、git が追跡へ戻すファイルを同期から外した。
  回帰試験 `tests/test_stglobalignore_git_overlap.py` が「同期対象は git が無視する」を検査する。
  git が追跡するのに同期も運ぶファイルは 598 → 0 件。git も同期も運ばなくなるのは、`.gitignore` が名指しで無視する
  試しの実行の記録 4 件（`experiments/transfer/_smoke_*/logs/`）だけである。
- **古い同期停止の目印**: 前の契約が外し忘れた `.sync-pause` は、task-release が所有者違いで外さないため、
  andrew の自動同期を 2026-11-26 から 11 日止めていた。task-start は、統合済みの契約の目印を引き継ぎ
  （`previous_task_id=` を残す）、統合されていない契約の目印では止まる。`m2-sync.sh` の記録に所有者・経過日数・
  「古い目印の疑い」を添え、停止中も fetch だけは行う（規則と道具が停止中の台にも届く）。ただし効くのは
  新しい `m2-sync.sh` が届いた後の停止からで、今止まっている台（andrew）には統合の後に一度だけ手で fetch する。
- **L2-6**: 契約が注入する節が変わったときだけ警告する（変更履歴の表だけの変更では出ない。WARN の契約 154 → 52）。
- **起票時の値の測り直し**: `make task-restamp TASK=<id> [WRITE=1]` が `meta.created_from` と `conventions_rev` を
  分岐の起点で測り、amendment を足す（手で測っていた 27 契約の作業を道具にした）。
- 統合の後に、各台にすでに届いた写しを repo の外（`~/m2-evacuated/2026-12-07-sync-overlap/`）へ退避する
  （消さない。規則が全台に効いたことを確かめてから）。

---

## 検出側 run の成果物（experiments/transfer/&lt;run_name&gt;/）

**2026-07-28 変更**: 検出側トレーナ（`train_t1b.py` 系）の成果物は `/tmp` ではなく
`experiments/transfer/<run_name>/` に永続化される。あわせて **per-image の検出結果
（predictions）を既定で保存**する。

背景: 従来 `/tmp` に出していたため再起動で消え、eval-only の追認が反復的に実行不能に
なっていた（ckpt 不在 seed の恒等代替 / test 未実施 / FP・FN 集計不能で失敗機序が推測どまり）。
predictions さえ残っていれば ckpt が無くても解析できるため、オプトインではなく既定 on にした。

### レイアウト（工程側 `ExperimentManager` と同一規約）

```
experiments/transfer/<run_name>/
├── checkpoints/best_t1b.pth
├── predictions/{split}_{inj|ctrl}_ep-1.json.gz   # init（warm-start 恒等点）
│                {split}_{inj|ctrl}_best.json.gz  # best epoch
├── logs/val_metrics_by_epoch.json                # epoch 別 mAP + per-class + best_epoch
│       eval_meta_{split}.json                    # 評価対象 image_id 等
├── config.yaml  command.sh  git_commit.txt  server.txt
└── metrics.json  per_class_ap.json  t1b_result.json  notes.md
```

- `logs/val_metrics_by_epoch.json` と `logs/eval_meta_*.json` は **git 追跡対象**
  （`.gitignore` に明示例外）。ckpt や predictions が失われてもコミット済みログだけで
  init 比較・絶対値検証を完遂できる状態を担保する。
- `checkpoints/` `predictions/` は容量のため git 追跡外（層2 の Syncthing 側で同期）。

### predictions

- 形式は COCO detection results（`[{"image_id", "category_id", "bbox":[x,y,w,h], "score"}, …]`）。
- **score 閾値での足切りはしない**（eval recipe が `score_thr=0.0` 系のため、足切りすると
  AP が再現不能になる）。容量対策は image_id ごと **top-k=300**（= `select_box_nums_for_evaluation`
  と同一上限）で、実測では常に恒等変換。
- **実測サイズ**（seed42・val 全 1515 枚・検出 454,500 = 厳密に 300/枚）:
  gzip 後 **12.6 MB**（非圧縮 69.8 MB、圧縮率 0.18）= 8.1 KB/枚。
  → **1 run あたり約 25 MB**（init + best の val 2 本）。test（4265 枚）は約 35 MB/本。

### 関連フラグ

| フラグ | 意味 |
| --- | --- |
| `--run-name NAME` | 保存先 `experiments/transfer/NAME/`（環境変数 `T1B_RUN_NAME` でも可） |
| `--no-save-predictions` | predictions を保存しない（measure run 等） |
| `--save-predictions-all` | 全 epoch の predictions を保存（既定は init と best のみ） |
| `--predictions-no-gzip` | 素の `.json` で保存 |
| `T1B_WORK_DIR` | 保存先の明示 override（後方互換。相対パスはリポジトリ root 基準） |

### 検証コマンド

```bash
# predictions から COCO eval を再実行し、記録 mAP と bit-exact 一致するか検証
.venv-relation-detr/bin/python scripts/verify_predictions_ap.py --run <run_name> --split val --epoch -1

# inj / ctrl の init 予測が完全一致するか（注入層 zero-init=恒等の実測確認）
.venv-relation-detr/bin/python scripts/run_artifacts.py --verify-init-identity <run_inj> <run_ctrl>
```

`run_*_3seed_*.sh` 系ランチャーは本走のたびに init 恒等性を自動検証し、
`logs/<tag>_init_identity*.json` に記録する。

### `best_is_init`

frozen 検出器では init を超える epoch が無いことがあり、その場合 `checkpoints/best_t1b.pth` は
生成されない（過去に「ckpt 不在 seed を S0-frozen で恒等代替」が必要になった原因）。
その状況は `metrics.json` / `logs/val_metrics_by_epoch.json` の `best_is_init: true` で明示し、
best predictions は init の複製として必ず出力する（init ckpt 自体は warm-start ckpt から
決定的に再構成できるため重複保存しない）。

---

## 主要ドキュメント

- [`OPERATION.md`](OPERATION.md) — 実験証跡の自動同期、Draft PR、auto-merge、keeper の運用正本
- [`docs/host_autosync_onboarding.md`](docs/host_autosync_onboarding.md) — 新規ホストの auto-sync 導入手順
- [`runindex/README.md`](runindex/README.md) — `ilya` を単一 writer とする実験 run index の規約
- [`docs/experiment_log.md`](docs/experiment_log.md) — 全実験の「仮説→実験→結果→解釈→次」記録
- [`docs/idea_log.md`](docs/idea_log.md) — アイデアログ
- [`docs/decision_log.md`](docs/decision_log.md) — 設計判断の記録
- [`docs/TODO.md`](docs/TODO.md) — TODO
- [`docs/notion_integration.md`](docs/notion_integration.md) — Notion 5 DB 連携の仕組み（REST + MCP ハイブリッド）
- [`docs/secrets_and_tracking.md`](docs/secrets_and_tracking.md) — `.env.gpg` 暗号化運用 + W&B / Notion 認証
- [`experiments/analysis/step_c_coupling_analysis/REPORT.md`](experiments/analysis/step_c_coupling_analysis/REPORT.md) — STEP C 本編（val・27 §）: 結合機構の解明・実証・最良結合法の設計
- [`experiments/analysis/step_c_coupling_analysis/TEST_EVAL_REPORT.md`](experiments/analysis/step_c_coupling_analysis/TEST_EVAL_REPORT.md) — STEP C test split 確証: 方向非対称は本番データで保たれるか
- [`docs/research_review_and_next_plan_2026-08-22.md`](docs/research_review_and_next_plan_2026-08-22.md) — **研究レビューと今後の方針（2026-08-22）**: 全実験の横断再集計（全体・クラス別）、val でのオラクル上限とその **test / LOVO での反転**、presence 信号の時間品質と因果デノイズ、GAP の「動画指紋」性、関連研究調査、次の実験計画 E−1〜E8
- [`docs/task_drafts/README.md`](docs/task_drafts/README.md) — 次の 3 実験（E−1 / E9 / E1）の **起票用 TASK 契約ドラフト**（`tasks/` へそのまま置ける様式）
- [`docs/analysis_scripts/README.md`](docs/analysis_scripts/README.md) — GPU 不要の分析スクリプト一式（依存・前提キャッシュ・所要時間・注意）
- [`docs/analysis_scripts/hmm_presence_filter.py`](docs/analysis_scripts/hmm_presence_filter.py) — 因果 HMM forward filter による tool-presence デノイズの検証（CPU・numpy のみ・読み取り専用）
- [`docs/analysis_scripts/proxy_phase_presence_denoise.py`](docs/analysis_scripts/proxy_phase_presence_denoise.py) — GPU 不要のプロキシ工程認識器（本体 `PhaseEvaluator` を使用）で presence デノイズの工程側効果を先測り
- [`docs/analysis_scripts/proxy_lovo_presence.py`](docs/analysis_scripts/proxy_lovo_presence.py) — 15 動画 leave-one-video-out（GPU 不要）。結論が 2〜3 動画の引きに依存していないかを検査する
- [`docs/analysis_scripts/proxy_noise_structure.py`](docs/analysis_scripts/proxy_noise_structure.py) / [`proxy_lovo_noise_structure.py`](docs/analysis_scripts/proxy_lovo_noise_structure.py) — 同じ誤り率で iid ノイズと burst ノイズを比べる介入実験（誤りの「形」の選択性。後者は 15 動画 LOVO）
- [`docs/analysis_scripts/proxy_lovo_gap_vs_presence.py`](docs/analysis_scripts/proxy_lovo_gap_vs_presence.py) / [`proxy_lovo_recommended.py`](docs/analysis_scripts/proxy_lovo_recommended.py) / [`proxy_lovo_flicker_scaling.py`](docs/analysis_scripts/proxy_lovo_flicker_scaling.py) — LOVO で P1 を確認 / 推奨構成の 4 腕比較 / 6 凍結源での再現性
- [`docs/analysis_scripts/hmm_presence_fixed_lag.py`](docs/analysis_scripts/hmm_presence_fixed_lag.py) — 固定ラグ平滑化の品質/遅延曲線（遅延 2 frame でオフライン平滑化と同等）
- [`docs/analysis_scripts/signal_video_identity_probe.py`](docs/analysis_scripts/signal_video_identity_probe.py) — 各信号が動画 ID をどれだけ符号化しているかの線形 probe（GAP 0.998 / region 0.975 / 予測 presence 0.716 / オラクル presence 0.629）
- [`docs/phase_tool_annotation_stats.md`](docs/phase_tool_annotation_stats.md) — **注釈の EDA（動画 01〜15：術具・工程・手）**。旧 `experiments/analysis/annotations_eda/` と `dataset_eda/` の REPORT を統合し、全値を注釈から再計算（手は raw02）。動画 17〜21 の工程 CSV は [`docs/phase_annotation_stats_videos17-21.md`](docs/phase_annotation_stats_videos17-21.md)。生成は `docs/analysis_scripts/phase_tool_annotation_stats.py`
- [`docs/hts_phase_tool_annotation_stats.md`](docs/hts_phase_tool_annotation_stats.md) — **EgoSurgery-HTS 注釈の EDA**（hand_seg・tool_seg・hand_tool_seg と工程・術具 bbox の関係、動画 01〜15）。把持は box の重なりで決まること、未注釈フレームの正体、把持 × 工程。生成は `docs/analysis_scripts/hts_phase_tool_annotation_stats.py`

## runindex と context の再生成

実験証跡から横断インデックス `runindex/` を作り、そこから外部の面（Claude アプリの
プロジェクト知識）向けの軽量ビュー `context/auto/` を作る、2 段階の再生成パイプライン。

```bash
make runindex   # experiments/ から runindex/ を再生成（正本の更新）
make context    # runindex/ から context/auto/ を再生成。make runindex の直後に実行する
```

`context/auto/` は `runindex/` 単体だと大きすぎて外部の面に載らないための縮尺図であり、
判断・解釈・評価は含まない（詳細は [`context/README.md`](context/README.md)）。
`make context-check` で手編集・再生成漏れを検出できる。

## TASK 契約システム

Claude アプリ、CLI、人が起票した作業依頼を、会話だけでなく
`tasks/<task_id>/spec.yaml` という**機械検証可能な契約**で受け渡す仕組み。
実装・実験・解析の目的、入力、禁止事項、実行順、成果物、受入基準、
人に判断を戻す条件を実行前に固定し、指示と結果を `task_id` で追跡する。
運用の正本は [`tasks/README.md`](tasks/README.md) を参照。

### 何を防ぐ仕組みか

- 分母、split、sigma 規約などを会話へ転記して古くする
- 同名 run や複数ブランチ間で参照先を取り違える
- 結果を見た後で仮説・判定基準を書き換える
- agent が未回答の研究判断を推測して GPU 実験を開始する
- 指示から逸脱したのに、結果報告へ記録が残らない

このため、数値の直書きではなく `exp:<group>/<experiment_id>`、
凍結源は `run:<group>/<run_name>`、規約は `conventions#<anchor>` で参照する。
commit 後の契約は上書きせず、変更理由を `meta.amendments` へ追記する。

### ディレクトリと task 種別

```text
tasks/<task_id>/
├── spec.yaml   # 機械可読の契約。validator の入力
├── SPEC.md     # 人が読む背景・手順・完了判定
├── prereg.md   # kind=exp のみ。学習開始前に commit
└── RESULT.md   # 解決結果、成果物、受入判定、逸脱、申し送り
```

`task_id` は `T-YYYY-MM-DD-<slug>`。slug は英小文字・数字・ハイフンのみで
3〜60文字とし、並行ブランチで衝突する連番は使わない。

| `meta.kind` | 用途 | 追加契約・完了条件 |
|---|---|---|
| `impl` | コード・ツール・文書の実装 | `outputs.acceptance` を満たし、テストと commit が完了 |
| `exp` | GPU 学習・評価 | `prereg`、分母、expected runs、task_id stamp が必須。runindex に task_id 付きで現れるまで |
| `analysis` | 集計・レポート作成 | 指定先にレポートがあり、すべての数値を実測へ遡れるまで |

起票元は [`tasks/_templates/`](tasks/_templates/) の `impl` / `exp` / `analysis`。
各テンプレートには `spec.yaml`、`SPEC.md`、`RESULT.md` がある。`kind: exp` は
これらに加えて `prereg.md` を起票時に作り、学習開始前に commit する。
現行の `tasks/_templates/exp/` には `prereg.md` が未同梱なので、コピー後に別途作成が必要。
機械判定の正本は `spec.yaml` の `prereg`、`prereg.md` は同内容を人が確認するための文書とし、
両者を一致させる。現行 validator は両者の一致を自動検査しない。

### `spec.yaml` の構成

Schema は JSON Schema Draft 2020-12 の
[`tasks/_schema/spec.schema.json`](tasks/_schema/spec.schema.json)。
未定義キーは拒否され、トップレベルでは次を契約する。

| セクション | 内容 |
|---|---|
| `meta` | task_id、kind、起票元、起票時刻、runindex commit・行数、依存・改訂履歴 |
| `intent` | 答える問い、判断対象、仮説、関連する決定・教訓・backlog |
| `inputs` | 分母、sigma policy、凍結源、split、cache、実行 entrypoint |
| `contract` | 逐語注入する規約、規約 revision、禁止事項、数値直書き禁止 |
| `plan` | phase、gate、venv、preflight、GPU資源、並列 wave |
| `prereg` | `exp` の事前予測、primary endpoint、判定規則、停止条件、事前 commit |
| `outputs` | 必須成果物、保存先、run 数、task_id stamp、受入基準、報告先 |
| `governance` | 人が答える判断、逸脱記録、研究 integrity、escalation 条件 |

`contract.inject_verbatim` の供給源は
[`context/conventions.md`](context/conventions.md)。split、評価 recipe、凍結源、
sigma、禁止事項、venv、命名規則をアンカー単位で実行直前に読み、要約せず注入する。
spec が `inputs.sigma_policy` を省略した場合は同文書の `conventions#sigma` を継承する。

### L1 / L2 / L3 検証

| 層 | 実行主体 | 主な検査 | 失敗時 |
|---|---|---|---|
| L1 | `tools/validate_task.py` | Schema、task_id とディレクトリ名、半角パイプ、名前空間、禁止された数値直書き、完了判定の陽性対照の欄（L1-9、様式の版 2 以降） | `FAIL`、exit 1 |
| L2 | `tools/validate_task.py` | `refs/remotes/origin` 間での task_id 重複、規約アンカー、split・entrypoint・cache の実在、runindex 分母、seed 数、sigma 整合 | `FAIL`、exit 1 |
| L3 | `/task` を実行する Claude CLI、または同手順を実施する agent / 人 | venv、CUDA 拡張、決定性、prereg の時系列、未回答判断、出力先権限、契約の静的検査（P9、**警告**） | 1件でも赤なら GPU 実行前に停止 |

L2 では、起票後に `context/conventions.md` が変わった場合を `L2-6`、
runindex の母集団件数が動いた場合を `L2-8` として `WARN` する。
WARN 単独では validator の exit code は 0 だが、`/task` 実行時は内容を提示して
続行可否を人に確認する。手動実行でも同じで、WARN は人の明示判断まで停止する。
現在の Python validator が自動化するのは L1/L2 までで、
L3、凍結 checkpoint の SHA-256 照合、実行、`RESULT.md` 記入は `/task` 手順の責務。
エージェント向け文書のシェル命令は `make agent-check` で検査し、仮想環境や資格情報の
読み込みと後続操作が別命令へ分かれていないことを確認する。
`make docs-check` は `.gitignore` で無視される経路（`.claude/settings.local.json` など
ホストの手元にだけ在るファイル）を、在っても無くても対象外にする。結果がホストで変わらず、
追跡下の経路が実在しない場合は従来どおり検出する（2026-10-08、`T-2026-10-08-doc-checks-clean-and-defect-log`。
この時点で二つの検査は手元と新しく取得した作業ツリーの両方で合格）。

### 起票者の誤りの検出（`make spec-check`）

起票者の検査が検証対象を検証していない誤りが 20 task 連続で起きた。手順書の注意項目は
守られず、**文言による自制は働かなかったため機械にした。** 正解データは
`tasks/*/result.yaml` の `issuer_defects` に型つきで残った 39 件である。

`tools/check_spec.py` は契約の `SPEC.md` と `spec.yaml` を走査し、8 規則で該当を出す。
検出可能性で 3 分類した結果は `syntactic` 3 件・`structural` 13 件・`semantic` 23 件で、
検査の対象は前 2 者の 16 件、うち **11 件を検出する**（実測）。
`semantic` は意味論であり構文でも構造でも捕まらない。**捕まえられない型が明示されている
こと自体が成果である。**

    make spec-check TASK=<task_id>    # 契約 1 件（TASK を付けて使う）

各規則は `issuer_defects` の実例を裏付けに持つ。**裏付けの無い規則を足すと分母が動き、
検出率が意味を失う。** 命令の取り出しは `tools/check_agent_docs.py`、生成物の解決は
`tools/check_forbidden.py` へ委譲し、判定を複製しない。
4 層の設計と分類の理由は [`tasks/README.md`](tasks/README.md) と
[`tasks/T-2026-08-11-issuer-defect-detector/defects.md`](tasks/T-2026-08-11-issuer-defect-detector/defects.md)。

### 標準ライフサイクル

1. 作業種別に合う `tasks/_templates/<kind>/` を
   `tasks/T-YYYY-MM-DD-<slug>/` へコピーする。
2. `spec.yaml` と `SPEC.md` を埋める。起票時点の runindex commit と3 CSVの行数を
   `meta.created_from` に記録し、参照には必ず名前空間を付ける。
3. `kind: exp` は予測・primary endpoint・判定規則・停止条件を `prereg` /
   `prereg.md` に書き、**学習開始前に commit** する。
4. L1、続いて L2 を実行する。FAIL は推測で直さず、契約の起票者へ戻す。
5. Claude CLI では `/task T-YYYY-MM-DD-slug` を使う。他の agent は
   `.claude/skills/task/SKILL.md` と `tasks/README.md` の同じ順序を手動で守る。
6. phase を順番に実行し、各 gate の `stop` / `ask` / `skip` に従う。
   `governance.decisions_required` が未回答なら agent は自分で決めない。
7. 成果物へ `outputs.stamp.task_id_in` の task_id を刻み、指示書と run を結ぶ。
8. `RESULT.md` に参照解決、gate、成果物、受入判定、未解決事項、数値の出所を記録する。
   `deviations` は必須で、逸脱が無い場合も「なし」と明記して commit する。

### 検証コマンド

```bash
# 例: impl task を起票（TASK_ID は実際の値へ置き換える）
TASK_ID=T-2026-08-05-example-task
cp -R tasks/_templates/impl "tasks/$TASK_ID"

# 全 task を L2 まで検証（既定）
make task-validate

# 1 task のみ
make task-validate TASK=T-2026-08-03-task-contract-bootstrap

# 起票直後の L1 のみ
make task-validate TASK=T-2026-08-03-task-contract-bootstrap LEVEL=l1

# validator 自体の回帰テスト
.venv/bin/python -m pytest tests/test_validate_task.py -q
```

validator は `tasks/` 直下の `_` で始まらないディレクトリを対象とし、
`spec.yaml` が無いものは `SKIP` する。最終行の `N task(s), M failed` と
プロセスの exit code を両方確認する。現行 validator は `SPEC.md` / `prereg.md` /
`RESULT.md` の存在自体は検査しないため、実行者がライフサイクル上で確認する。
`RESULT.md` の判定欄は現行テンプレート上 `PASS` / `FAIL` / `PARTIAL` だが、
その選択自体も validator は判定しない。上記 kind 別の完了条件と全受入基準を満たす場合だけ
`PASS` とし、未達があれば `PARTIAL` または `FAIL` の理由を本文に残す。

### 現在の実装状態と既知の制約（2026-08-05）

自己契約 [`T-2026-08-03-task-contract-bootstrap`](tasks/T-2026-08-03-task-contract-bootstrap/)
は、現在の専用テストで **11 passed**、L1/L2 で **1 task、0 failed**。
一方、同 task の [`RESULT.md`](tasks/T-2026-08-03-task-contract-bootstrap/RESULT.md) は
ブートストラップ時点の全回帰テスト失敗と既存未追跡成果物を明示して `PARTIAL` 判定のまま残す。
これは履歴証跡なので成功へ書き換えない。

また、`context/conventions.md` では Relation-DETR 凍結源 checkpoint の正本 SHA-256 と
`select_box_nums_for_evaluation` の転記元が `UNKNOWN`。該当する `exp` task は
実行時に実ファイルから SHA-256 を記録し、未確定値を推測で補完してはならない。

### TASK 報告道具の境界処理（2026-08-12）

`tools/report_task.py` の送信前検査は、資格情報名に続く代入値を大小文字および `_` / `-`
区切りを吸収して検出する。裸の 40 桁 hex は履歴識別子として許可し、環境にある資格情報値の
直接照合は維持する。Notion `rich_text` は受け側と同じ UTF-16 単位で 2,000 以下に分割し、
基本多言語面外の文字も壊さず連結できる。`host_mismatch` はホスト名の大小文字を区別せず、
別ホストの宣言は引き続き警告する。回帰試験はこれらの通過・停止を両方向で固定している。

### bengio canary の現在状態（2026-08-13）

`T-2026-08-13-bengio-canary-lecun-cutover` で、状態probe、固定SSH中心probe、
Syncthing granular REST経路切替、keeper起動、rollbackの契約専用補助器を追加し、
ruffと各self-testを通した。ただし bengio にSSH非依存の復旧経路がないため G1 で停止し、
keeper、marker、SSH中継、Syncthing device addressは変更していない。再開には
local console、リモートKVM、親ホストconsoleなど、現在のSSH経路に依存しない復旧手段が必要である。

`T-2026-08-13-bengio-lecun-deadman-cutover` では、選択肢2のdead-man方式で再開する前に
transactionの祖先を `/proc` から再測定した。Codexはzmx配下でPID 1へ再親化され、対話session
sshdは別processだったため、契約の「transaction実行元がsession sshd配下」というG1条件を満たさず
変更前停止した。keeper、marker、SSH中継、Syncthing device addressは未変更。再開にはsession sshd
子孫からの起動経路、またはzmxを安全な独立性として扱う契約amendmentが必要である。

`T-2026-08-13-bengio-lecun-zmx-deadman-cutover` ではzmx再親化を許可する厳密なtopology probeを
追加したが、host全体に同一binaryのzmxを4件検出し、一意なverified_zmxというG1条件を満たさず
変更前停止した。keeper、marker、SSH中継、Syncthing device addressは未変更。再開にはzmx一意性の
scope、または既存zmxを扱う許可を別契約で定義する必要がある。

### Andrew→lecun同期切替（2026-08-13）

`T-2026-08-13-andrew-lecun-sync-cutover` でAndrewを旧philip中心からlecun中心へ切り替えた。
Syncthingを再起動せず、localhost routeをlecun deviceへ一件だけ移し、marker・動的keeper・SSH中継を
lecunへ揃えた。双方向probeと1805秒超の観測でbytes/SHA-256、process identity、route、接続を確認した。
backupとprobeは保持し、guardの適用限界と二回の安全停止・修正履歴はtaskのRESULTへ記録している。

### Tier 1 の総量の試算器（2026-09-16）

`T-2026-09-17-tier1-cost-estimate` で `tools/estimate_tier_cost.py` と
`tests/test_estimate_tier_cost.py` を追加し、`docs/stage0/B1_tier1_cost_estimate.md` を作った。
Stage 0 の実測した所要時間から Stage 1・Tier 1〜3 の GPU 時間と壁時計時間を積み、
縮退順を一段ずつ当てた総量と、設計変更一回分の費用と、締切への収まりを出す。

所要時間の実測が無い run 型（検出塔のフル学習、検出側 W2 の界面 run）には、利用者の承認を得て
t1b の実測（1 run 約 4 時間 / 6 epoch）を代理に置いた。**いずれも逆伝播の範囲が t1b より
広いため下界である**ことを `RunType.measured` が型として持ち、`--unknown` の一覧に出る。
装置の前提は本ホストの A6000 2 枚（`nvidia-smi` の実測）で、`--devices` で動かせる。

文書の数表はすべて計算器の出力そのものを `<!-- estimate:begin ... -->` で囲って埋めてあり、
`--check-doc` が再計算との差 0 件を確かめる。`--check-sources` は出所の無い所要時間の行を、
`--check-coverage` は run に対応づかない M の項目を数える。**いずれも壊した入力で
1 件を返すことまで試験で確かめている**（陽性対照）。

## Stage 1 工程塔の実行準備（2026-09-18）

`T-2026-09-18-stage1-phase-tower` 用に `scripts/stage1_ptower.py` と
`configs/stage1_ptower.yaml` を追加。Hydra の `action=extract/train` で ImageNet V1
凍結R50のGAP特徴と、折り別のA/C/単フレーム線形対照を実行する。
二度の全特徴抽出の一致・重み変更対照・キャッシュSHA-256照合を行い、
W&B接続失敗時は実験を開始しない。学習はval Jaccardで選択しtestは評価しない。
追加6動画の画像が未発見のため、利用者承認によりP*-15を先行する。
現時点で候補B・全トーナメント・選定後testは未実装/未実施。
進捗と実測は当該タスクのRESULT.md・audit.mdを参照。

## Stage 1 工程塔 P\*-15 の確定（2026-09-18）

`T-2026-09-18-stage1-phase-tower` を完走した。上の「実行準備」の節にある
「候補 B・全トーナメント・選定後 test は未実装/未実施」は解消している。

`scripts/run_stage1_ptower.py`（2 並列で格子を回し、完走済みの設定を証跡から見つけて飛ばす）と
`scripts/select_stage1_ptower.py`（val だけで選定し、確定塔の test を折りごとに一度だけ評価する）を追加。
test は台帳 `experiments/phase1/stage1_ptower/test_access_{A..E}.json` を `open("x")` で先に作るため、
中断しても黙って再評価されない。

**確定した P\*-15 の recipe は、候補 C（truncated MSE の平滑化損失）・8 層（受容野 1021 フレーム）・
平滑化重み 0.30・履歴 30。** 5 折り平均 val macro Jaccard 0.32891、test 0.22472。
選定は 70 run の val だけで行い、最良と次点が同点になったため事前登録 §6.3 に従い諮って決めた。
同点規則「同一候補・同一受容野で残る同点は折り A の seed 間 pstd が小さい方」を `select()` に追加した。

**P\*-21 は UNKNOWN。** 追加 6 動画（17〜22）の注釈は実在するが画像が本ホストに無く、
学習も test も行っていない。Stage 2 の主分母は P\*-21 であるため、画像を使えるようにする別契約が要る。

数値・逸脱・起票者の誤り・陽性対照は当該タスクの `RESULT.md`・`result.yaml`・`audit.md` を参照。

### 凍結検出塔の出力キャッシュの識別実験（2026-09-17）

`T-2026-09-17-frozen-feature-cache-timing` で `scripts/profile_t1b_step.py` と
`scripts/t1b_backbone_cache.py` を追加し、`docs/stage0/C1_frozen_feature_cache_timing.md`
を作った。**P→D 側の界面 run が 1 本約 4 時間かかる原因が「凍結した塔へ毎 epoch 画像を
通し直していること」かを、キャッシュを本実装する前に測って判定する**ための道具である。

- `profile_t1b_step.py` — `train_t1b.py` の構築関数をそのまま再利用して 1 step を
  データ供給・順伝播・backbone・逆伝播・最適化へ分解する。**hook の中で同期するため
  backbone へ過大に帰属する**ことが実測で分かっており、結論には使わない（下記）。
- `t1b_backbone_cache.py` — `build` は決定的な前処理（val）で backbone 出力を保存し、
  塔の識別子と凍結源の要約値を含む鍵と `aggregate_sha256` を記録する。`bench` は
  **同一のバッチ集合**について「塔を計算する経路」と「キャッシュを読む経路」を同一過程内で
  比較する。読み出しは `posix_fadvise(POSIX_FADV_DONTNEED)` で頁キャッシュを落として測る。
  `--swap` で順序を入れ替えられ、`--trainable all` で W2 相当も測れる。

**結果（efros・A6000・実測）**: 凍結 backbone の順伝播は 1 step の 4.63〜7.68% にすぎず、
無料になっても上限は 1.049〜1.083 倍。キャッシュ経路は実測 0.558〜0.661 倍で**遅くなる**
（1 step で読む 91,566,899 bytes を塔の順伝播の時間内に読むには 2.28〜4.58 GB/s が要るが、
実測は 0.367〜0.472 GB/s）。**`configs/stage/s0_frozen.yaml` の `stage1_feature_cache` の
骨組みは P→D の界面学習には使えない。**

`scripts/train_t1b.py` は 1 行も変えていない。キャッシュを読む口は計測用の道具の側にあり、
既存の学習経路は構成上壊れない。

### 数値精度と計算グラフの最適化の実測（2026-09-17）

`T-2026-09-17-amp-compile-timing` で `scripts/bench_t1b_precision.py` を追加し、
`scripts/train_t1b.py` に `--tf32` と `--amp {no,bf16,fp16}` を足した。
`docs/stage0/C2_amp_compile_timing.md` に結果を置いた。

🔴 **既定は従来と同一である。** `--tf32` を付けなければ `torch.backends.cuda.matmul.allow_tf32`
には**触れない**（既定値の再確認すらしない。将来 torch の既定が変わったときに挙動を固定しないため）。
`--amp no`（既定）では autocast を張らず `GradScaler` も作らないため、経路は分岐する前と同じである。

- `bench_t1b_precision.py` — 条件（fp32 / tf32 / bf16 / fp16 / compile 系）ごとに 1 step を測る。
  バッチは最初に一度だけ取り出して保持し、**全条件へ同じ列を与えて**形の列の要約値で同一性を示す。
  暖機を捨て、**同期を取ってから**計時する（同期なしの値も併記する。取らないと速く見える）。
  `--trainable all` で W2 相当、`--dynamo-suppress-errors` で dynamo の eager 退避を測れる。

**結果（efros・A6000・実測）**: 行列積の TF32 を許すだけで W1 が **1.182×**、W2 が **1.286×**。
bf16 / fp16 はほぼ同じ倍率で、記憶領域が W1 で 12.8%・W2 で 27.1% 減る。
非有限の損失と跳ねは全条件で 0 件。**`torch.compile` は完走しない**
（`set_criterion.py:199` の `F.one_hot` が記号のままの形を扱えず、eager へ退避させると
Hungarian matcher の費用行列に非数が入る）。利用者の判断で実装は改変せず除外した。

`tools/estimate_tier_cost.py` の `det_iface_w2` を 4.00 h → **4.82 h** に直した
（前契約の実測比 1.205 から導いた。`measured` は False のまま）。
`docs/stage0/B1_tier1_cost_estimate.md` の 8 区画を再生成し `--check-doc` は差 0 件。

## Stage 1 工程塔の二周目: backbone の fine-tune（2026-09-18）

一周目（`T-2026-09-18-stage1-phase-tower`）は backbone を凍結したままだった。検出塔 D\* が
backbone を手術データで fine-tune しているのに工程塔 P\* を凍結のままにするのは不公平で、
近年の工程認識研究にも例が無い（利用者の指摘）。二周目
`T-2026-09-19-stage1-phase-tower-r2` は backbone を折りごとに工程ラベルで fine-tune し、
D\* と対称にする。

追加した道具:

- `scripts/stage1_ptower_r2.py` — Hydra の `action=finetune/extract/train`。`finetune` は
  **stem（conv1・bn1）だけを凍結**して layer1〜4 と fc を学習する（検出塔の
  `freeze_indices=(0,)` と揃えた）。折りの train 動画だけを使い、val が最良 epoch を選び、
  **test は読まない**。`extract` は fine-tune 後の backbone から、一周目と同じ前処理で
  C5 GAP を書き出す（差が backbone の重みだけになるようにするため）。`train` は一周目の
  `stage1_ptower.train` をそのまま呼ぶ
- `scripts/run_stage1_ptower_r2.py` — FT（14 本）・EX（14 本）・HEAD（140 run）の格子を
  2 並列で回す。証跡のある設定は飛ばすため、中断しても続きから再開できる
- `scripts/select_stage1_ptower_r2.py` — val だけで選定し、確定塔の test を折りごとに一度
  評価する。**判定規則は一周目の `select_stage1_ptower.select` を import してそのまま使う**
  （同点規則とその試験を共有するため）。学習率は表を広げるだけで同点規則には入らない

既存スクリプトへの変更は後方互換のみ。`stage1_ptower.py` の 5 箇所を `cfg.get(...)` へ変え
（`step` / `data_setting` / `desc_suffix` / `backbone_tag`）、`run_stage1_ptower.py` の
`completed()` に `task` 引数を足した。**既定値はすべて一周目の値**であり、一周目の試験 8 件は
そのまま通る。

実測・確定 recipe・一周目との差は当該タスクの `RESULT.md`・`audit.md` を参照。

### Stage 1 検出塔の 5 折り確定（2026-09-21）

`T-2026-09-18-stage1-detector-towers` で `scripts/make_fold_annotations.py` /
`run_stage1_dtower.sh` / `stage1_dtower_queue.sh` / `eval_stage1_dtower.sh` /
`write_stage1_dtower_evidence.py` を追加し、`scripts/eval_relation_detr_map.py` に `--split` を足した
（**既定は従来どおり** config の `test_dataset` を使う）。

- `make_fold_annotations.py` — `conventions#folds` の 5 折りへ COCO 注釈を動画単位で組み替える。
  🔴 **公式 3 ファイルの ID は 0 始まりで衝突する**（image 4,265 件・annotation 12,673 件）ため
  プールして振り直す。**折り A は公式分割そのものなので複製して使い、ID を振り直さない**
  （再現の忠実さのため。sha256 一致を検査する）。陰性対照つき
- `stage1_dtower_queue.sh` — **常に 2 本だけ**同時に走らせる。2 本が最適であることは実測で決めた
  （1 本 1.805 step/s → 2 本 2.17 → 3 本 2.19 で頭打ち。GPU 使用率は 2 本で 91〜96%）
- `write_stage1_dtower_evidence.py` — `main.py` は `metrics.json` も `per_class_ap.json` も
  書かないため、評価の出力からのみ証跡を作る（**手で数値を書かない**）

**検出塔のフル学習の入口は `third_party/Relation-DETR/main.py`（accelerate）であり、
`scripts/train_t1b.py` ではない**（後者は P→D 界面の学習器）。数値精度は凍結源と同じ **fp16**。

`tools/estimate_tier_cost.py` の `det_tower_train` を 8.00 h（代理）→ **8.35 h（実測・`measured: True`）**
にした。計算器の UNKNOWN は 10 → 9 件。

### L3 P13 を完了済み契約で SKIP にした（2026-09-21）

`T-2026-09-19-symmetry-gate` が入れた P13 `symmetry_table_complete` は、**完了済みの
exp 契約 13 件すべてを FAIL にしていた**（prereg に対称性の表が無い）。関門の意図は
これから起票する契約に効かせるものであり、過去の契約の再現や追試を妨げない。

`tools/preflight_task.py` に `completed_verdicts(task_id)` を足し、
`check_symmetry_table` の冒頭で完了済みを見る。

| 入力 | P13 |
|---|---|
| `result.yaml` の `gates[].verdict` に空でない値がある | **SKIP**（理由に「完了済み」） |
| `result.yaml` が無い／`gates` が無い／verdict が空／壊れた YAML | 従来どおり検査する |
| `kind != exp` | 従来どおり SKIP（`EXP_ONLY`） |

🔴 **`verdict` は `result.yaml` の最上位の項目ではない。** 様式が持つのは
`gates[].verdict` であり、最上位は `status` である。**判定に使うのは `result.yaml` の
実在と verdict の有無だけ**で、名前の部分一致・日付・配布台帳は使わない。
部分一致にすると無関係な契約を完了済みと誤認する。

実測: 変更前は exp 13 件が 13/13 FAIL、変更後は 13/13 SKIP。未完了に対する挙動は
対照 11 件で不変であることを確認した（`tests/test_symmetry_gate.py`、42 件）。

### 起票者の誤りの型が 6 種になった（2026-09-21）

`tasks/_schema/result.schema.json` の `issuer_defects[].type` の列挙に
`asymmetric_comparison`（比較対象の処方を読まずに候補を設計した）と
`rule_read_narrowly`（規則の字面を狭く読み、その読みを既定にした）を足した。
`docs/issuer-defects.md` の「`result.yaml` の enum には未追加」の注記は消えている。

`tools/build_taskindex.py` の `DEFECT_TYPES` も同じ 6 種へ揃えた。**片方だけ増やすと
新しい型の欠陥が `context/auto/followups.md` の集計表から黙って落ちる。**
一致は試験で縛ってある。

### 手順書に契約の始め方と終え方を入れた（2026-10-07、philip）

`T-2026-10-07-skill-task-start-and-release`（GPU 不使用）。

- `.claude/skills/task/SKILL.md` に `### 0. 始める` と `### 8. 終える` を足した（既存の 1〜7 の番号は不変）。
  始める段は、読み取りだけの命令で状態を判定してから task-start を呼ぶ（再開・分岐の重複・detached・汚れ・清浄・失敗）。
  終える段は、`make task-release` の状態表示で扱いを決める
- 利用者は `/task <task_id>` を一行送るだけでよい。汚れがあるときだけ、分類した一覧から選ぶ
- 目印を手で置く・外す指示は、条件つきの 2 か所だけにした。`tasks/README.md` と `scripts/task_start.sh` の案内文も合わせた
- 構造は `tests/test_skill_task_doc.py` で縛る（段の位置、状態の一覧の一致、手作業の指示の位置）

### 抑止の所有の記録と解除の道具、会話の抽出物の置き場の移動（2026-10-07、philip）

`T-2026-10-07-pause-release-tool-digest-relocate`（GPU 不使用）。

- `scripts/task_start.sh` — 新たに置く `.sync-pause` の中身に所有の記録（`task_id=` と `branch=`）を書く。終了コードと巻き戻しは変えていない
- `scripts/task_release.py`（`make task-release TASK=<id> END=complete|abort [REASON=...]`）— その契約が置いた目印だけを、前提を確かめてから外す。状態は一行で表示する（`task-release: RELEASED` など）
- `tools/session_digest.py` — 抽出物の出力先を `~/claude-sync/session-digest/<ホスト名>/` へ移した。旧い置き場 `docs/sessions/digest/` は `.gitignore` に載せた（追跡済みの 48 件は追跡のまま）。2026-08-09 の「抽出物は版管理へ記録する」は撤回した
- 文書: `tasks/README.md`、`docs/sessions/README.md`、`OPERATION.md`、`context/env-facts.md`

### 生成物の自動 PR の自動の統合（2026-10-07、philip）

`T-2026-10-07-auto-merge-regen-pr`（GPU 不使用）。

- `regen-projections.yml` に統合の段を足した。三条件（作成元が `auto/regen-projections`、基点が phase0 の先頭、差分が生成物だけ）を統合の直前に読み直す。満たせば `GITHUB_TOKEN` で merge commit を作る。満たさなければ統合せず、失敗で終える
- 差分が無いときは、開いたままの自動 PR を閉じる。PAT の失敗は「未設定」と「無効」で文言を分ける
- **人の操作は不要になる見込み。** ただし `GITHUB_TOKEN` で実際に統合できるかは、統合後の実測で判定する（`tasks/T-2026-10-07-auto-merge-regen-pr/RESULT.md` §4）

### 生成物の自動の作り直し（2026-10-07、philip）

`T-2026-10-07-auto-regen-projections`（GPU 不使用）。

- `.github/workflows/regen-projections.yml` — phase0 への push で `make taskindex` と `make inbox` を走らせる。
  生成物（`context/auto/` の 3 つと `tasks/inbox.md`）に差分があれば `auto/regen-projections` へ push し、phase0 への PR を作る
- phase0 は PR が必須（承認 0 件、enforce_admins）のため、直接 push はしない。**統合は人手で行う。**
  PR の作成には `auto-draft-pr.yml` と同じ `AUTOSYNC_PR_TOKEN` を使う
- 統合後に動作を確かめる手順は `tasks/T-2026-10-07-auto-regen-projections/RESULT.md` §4

### 追加動画 17〜21 の工程の注釈の追跡（2026-10-07、efros）

`T-2026-10-07-track-extra-phase-annotations`（GPU 不使用）。

- `data/annotations/egosurgery_phase/` の追加動画 17〜21 の CSV 20 件（210618 バイト）を今の場所のまま版管理に入れた。
  動画 22 は含まない。一覧・要約値と、同じ経路に未追跡の写しを持つホストでの手順は `docs/stage1/extra_phase_annotations.md`
- `scripts/analysis/a1_fold_table.py` — `load_phase` に `videos` を足し、`main` が公式分割の 15 動画を渡す。
  20 件が在っても止まらず、表の要約値は折り表の契約の記録と一致する
- このディレクトリを丸ごと読む 7 月の監査と EDA の 8 本は変えていない。再実行すると 17〜21 が入り値が変わる（同文書の表）

### 設計に使う val 動画の部分集合の全数列挙（2026-10-07、efros）

`T-2026-10-07-design-val-subset-balance`（GPU 不使用）。ラベルの統計だけを読み、モデルの出力と評価値は読まない。

- `scripts/analysis/design_val_subsets.py` — 折り表の val 10 本の空でない部分集合 1023 通りについて、設計側 S と
  清浄側 C（15 動画から S を除く）の欠落・均衡指標 d・折りごとの清浄本数・非劣の印を出す。注釈の読み込みと d は
  生成器 `a1_fold_table.py` の関数をそのまま使い、工程は折り表の 15 動画に絞る。`--write` で
  `docs/stage1/design_val_subsets.{csv,md}` を書く。集合は選ばない
- 注意: `data/annotations/egosurgery_phase/` に追加動画（17〜21）の CSV が置かれたホストでは、
  `a1_fold_table.load_phase` がそれも読むため、生成器 `a1_fold_table.py` 自体は 20 動画で分け方が 0 通りになり止まる
  （`T-2026-10-07-track-extra-phase-annotations` で解消）

### 工程塔の寄与の診断（2026-10-05、dlsta）

`T-2026-10-04-ptower-attribution-val`。学習なし、推論と勾配のみ。W&B へは送らない（契約の禁止事項）。

- `scripts/ptower_attribution.py` — 三周目の確定工程塔（seed 42、COCO 系・ImageNet 系）を、公式 test を除く val 七動画に
  その動画を val に持つ折りの塔でだけ通す。基準の再現（`baseline`）、現フレームの Grad-CAM・遮蔽 14 条件×2 範囲・
  過去フレームの寄与（`run`）、規則で選んだ過去フレームの地図（`positional`）。特徴キャッシュは対象の行だけを memmap で読む。
  全件の出力は repo の外（既定 `/home/ubuntu/local/ptower_attribution_20261005/`、環境変数 `PTOWER_ATTR_OUT`）
- `scripts/ptower_attribution_summary.py` — 集計。小さい表と報告は `experiments/analysis/ptower_attribution/`
- `tests/test_ptower_attribution.py` — 対象集合、読み込みの記録、四領域、人工の地図、面積を揃えた対照、memmap の行読み、過去フレームの選定規則

### Stage 2 の準備: 標的群・交差適合の規約化と日数の出し直し（2026-10-02）

`T-2026-09-27-stage2-prep`（GPU 不使用）。

- `context/conventions.md` に `det_groups` 節（標的群 5 クラス・陰性対照群 4 クラス）と `crossfit` 節（閾値 3pt）を追加。
  既存の節の本文は不変
- `scripts/build_stage1_group_ap.py` — 群を規約の表から読み、既存の `eval_{val,test}.json` の per-class AP から
  標的群 AP と陰性対照群 AP を計算する（**再評価しない**）。評価集合に出現しないクラスは除き 0 で埋めない。
  NaN と注釈の欠落の一致を照合する。出力は `docs/stage1/D_group_ap.md` と
  `experiments/baselines/stage1_dtower_r2/group_ap.json`
- `docs/proposals/2026-09-27-ptower-20.md` — P\*-20 の提案カード（`check_proposal.py` 検出 0 件）
- `tools/estimate_tier_cost.py` — 交差適合の送り手の学び直し二行（`t1_crossfit_det`・`t1_crossfit_phase`）、
  過去の前提を再現する `Assumptions.hours_override`、節 `history`（9/17 と 9/27 の差の分解）と `crossfit`
  （Tier 1 の 4 通りと締切）、`--doc-sections`（節の一部だけを載せる文書の照合）を追加。
  **TF32 は計算器に一度も入っていない**（9/17 の 74.0〜98.7 日は計算器の外で 1/1.182 を当てた値）。
  新しい文書は `docs/stage1/B2_tier1_cost_with_crossfit.md`

### data/README.md の全面更新（2026-10-05）

`data/README.md` を aolab の実測（2026-10-05）に合わせて書き直した。旧版（2026-07-01）は `raw/exo/`・擬似ラベル・
外部データセットを前提にしていたが、いずれも空のまま使われていない。新版は各ディレクトリの規模・内容・生成スクリプト、
追加動画 17〜21 のフレーム（`raw/ego/other(17~21)/`）、5 折りの注釈、`processed/` の成果物、Git 管理の範囲を記す。
🔴 `data/eval_staging/` の 2 リンクは絶対パスで Git 管理されており、経路の違うホストでは切れる。

2026-10-05 追記: `data/README.md` §2.1 に動画単位 5 折りの詳細（折り表、折りごとの画像数・box 数・欠けるクラス、
工程のフレーム数、生成と検証、`file_name` が公式分割のディレクトリ名を保持する点、使い方と規律）を足した。

### Stage 1 工程塔 P\*-20 の確定と送り手の train−val 差（2026-10-05）

`T-2026-09-27-stage1-ptower-20`（efros、GPU 2 枚、fine-tune 90.0 GPU 時間）。三周目の確定 recipe のまま、
追加動画 17〜21 を各折りの train にだけ足した P\*-20 を二系統で確定した。動画 22 はフレームが無いので使わない。

- `scripts/build_phase_manifest_p20.py` — 15 動画の manifest を写し、追加 20 clip を `train.json` にだけ足す。
  **全画像をデコードし、注釈と画像のフレーム集合の一致を要求する**（数だけでは途中で切れた画像を通す。動画 19 の
  1,932 枚が実際に通った）。出力は `data/processed/stage1_features/p20_manifest/`
- `scripts/stage1_ptower_20.py` — 三周目の `finetune` / `extract` / `train` をそのまま呼び、`data_setting=P20` のとき
  折り表の train に 17〜21 を足すだけの入口。`data_setting=P15` は三周目そのもの（ホスト差の対照）
- `scripts/run_stage1_ptower_20.py` — GPU ごとの待ち行列。走行中の同一設定と使用中の GPU を避ける
- `scripts/select_stage1_ptower_20.py` — `table`（P\*-15 と並置）/ `test`（確定塔を折りごとに一度）/
  `gap`（送り手の train と val の差）
- `scripts/stage1_ptower_r3.py` は `data_setting` と `pin_memory` を設定から読む（既定は三周目のまま）。
  **efros（cgroup 上限 52 GiB）で 2 本並べるときは `pin_memory: false`**。PyTorch 2.1 の pinned メモリの
  キャッシュが val 1 回で約 24 GiB まで積もり返らず、OOM になった。数値は同一（logits の要約値で確認）

現状: P\*-20 の val macro Jaccard は COCO 0.7012 / ImageNet 0.5999、test は 0.6402 / 0.5317。
**P\*-15（ilya）との差はホスト差と分離できない**（efros の対照が ilya より +0.0696、閾値 0.0372）。
送り手の train と val の差は 4 塔 × 5 折りの 20 件すべてで 3pt を超え（最小 +0.1254）、工程塔の送り手にも
交差適合が要る。表は `docs/stage1/ptower_20.md`。

### 現行サーバー構成（Ubuntu 24.04 / CUDA 12.9 / gcc 13）への追従（2026-10-13、andrew）

サーバーが文書作成時の構成（Ubuntu 22.04 / nvcc 11.8）から移ったため、環境構築の前提を実測で引き直した。
**torch 2.1.2+cu118 と 2 本の lock は変えていない**（受け取り手を揃える規約のため）。変えたのはホスト側の前提だけである。

- `scripts/setup_env.sh` — nvcc 11.8 の必須検査を外した。全依存が prebuilt wheel で入り、何もビルドしないため。
  それまで efros / dlsta / lecun は `SKIP_CUDA_CHECK=1` で飛ばしていた（受信箱の 2026-09-17・09-20 の指摘）
- `scripts/setup_env_relation_detr.sh` — nvcc 12.x を受け入れ、**MS-Deform-Attn のビルドとロードまで検証する**
  手順 5 を足した。上流は失敗を warning に落として先へ進むので、これまでは初回の forward まで気づけなかった。
  ソースの有無は `main.py` で見る（checkpoints だけのホストを通さない）
- `scripts/restore_relation_detr_source.sh` — 新設。上流 `b485955` + snapshot の patch・tarball でソースを復元する
- `docs/environment.md` / `docs/reproduce_on_new_machine.md` / `CLAUDE.md` — 構成表と手順を現行へ直した
- **`scripts/` の `CUDA_HOME` の既定を `/usr/local/cuda-11.8` から `/usr/local/cuda` へ一括で置き換えた**（24 ファイル）。
  現行サーバーに `/usr/local/cuda-11.8` は無く、拡張の再ビルドが要る場面で失敗していたため。内訳は
  `export CUDA_HOME="${CUDA_HOME:-...}"` の 15 本（`run_t1b*.sh` / `run_t1c_*` / `run_hc_seeds_lecun.sh` /
  `run_l1_2_oracle_phase_lecun.sh` / `verify_*_init_identity.sh`）、固定値の 3 本（`_detector_full_study.sh` /
  `_extract_improved.sh` / `_hand2det_gpu1_chain.sh`）、使い方コメントの 6 か所（`extract_t1a_regiontoken.py` /
  `train_t1b.py` / `train_hand2det.py` / `audit_t1b_l0.py` / `audit_l2_hand2det_l0.py` / `run_t1a.sh`）。
  ホスト名つきの過去スクリプトも含むが、変えたのはこの 1 行だけで、旧構成のホストで流すときは
  `CUDA_HOME=/usr/local/cuda-11.8` を渡せば元どおりになる（固定値の 3 本は該当行を戻す）。
  `docs/` と `tasks/` の過去の記録にある `cuda-11.8` は当時の事実なので書き換えていない

実測（andrew）: 既定値のまま `setup_env_relation_detr.sh` が最後まで通り、凍結源 seed42 で val 先頭 8 フレームを
forward した region token が既存の `t1a_regiontoken/relation_detr_seed42` と **bit 一致**した。本体 `.venv` は
既存のもので mamba の GPU forward と mmcv の GPU 演算（nms / MS-Deform-Attn）を確かめた。

未検証・残り:

- `setup_env.sh` は修正後に頭から流していない（検証済みの `.venv` を作り直さないため）。変えたのは検査の削除だけである
- 検出塔の学習（`main.py`）と逆伝播は andrew では流していない。順伝播の一致だけを見た
- ~~snapshot は 2026-08-02 時点で、それ以降に efros で足した実装を含まない~~ → **2026-10-17 に解消**（`T-2026-10-17-tower-reselect-prereq`）。efros の実体から snapshot を取り直し
  `third_party_snapshot/efros/2026-10-17/Relation-DETR/` に置いた。andrew へ `util/convergence.py`・`main.py`・
  Stage 1 の ImageNet 用 config 3 件を戻し、`tests/test_stage1_dtower_convergence.py` は 9 件収集・9 件 PASS。
  2026-08-02 の snapshot は変えていない（既定の版も efros の 2026-08-02 のまま）
- テスト: 上の 1 ファイルを除き 793 passed / 6 failed。失敗は既知の 5 件と
  `test_fetch_task.py::test_rejects_unknown_file_name`（エラー文言の食い違い。今回の変更とは無関係）
- CUDA 11.8 を足す経路も試し、gcc 11 の追加と `CPATH` の解除で動くことは確かめたが、12.9 のままで足りるので採らない

### Stage 2 の前提の実測: フレームと注釈の対応・送り手信号の時刻（2026-10-14、andrew）

契約 `T-2026-10-14-frame-signal-audit`（analysis。装置も推論も使わない）。結果は `experiments/analysis/frame_signal_audit/REPORT.md`、
道具は同 `tools/`（`audit_frames.py` が注釈・manifest・画像を直接読む方法 A、`count_shell.sh` がシェルで辿る方法 B、
`time_alignment_check.py` が送り手信号の時刻の判定と陽性対照）。既存のスクリプトは変えていない。

- 術具注釈 = 工程塔の manifest（15 動画）= `data/raw/ego/` の画像 = 15,437 で完全一致。工程注釈だけの 1,796 枚は
  `data/raw/OpenSurgery_Dataset/01_frames/initial_videos/` に全数在り復号できる（区間 03_3 の 168 枚を含む）
- 番号は区間ごとの抽出の通し番号で、区間が変わると振り直される。0.5 fps は文書の記載で、番号→秒の対応は配布物に無い（仮定として扱う）
- Stage 1 の工程塔は動画の区間を連結した 1 本の列を見る（履歴は区間の境界をまたぐ）。Jaccard と accuracy は全フレーム合算
- 既存の送り手信号 6 経路はすべて同時刻 t。「一つ前の時刻まで」の規則は実装にも repo の文書にも無い

### 両塔の学び直しの前提: 検出器の収束規則の復元・評価時の入力の大きさ・規約（2026-10-17、andrew）

契約 `T-2026-10-17-tower-reselect-prereq`（impl。装置は使わない）。記録は `tasks/T-2026-10-17-tower-reselect-prereq/`。

- **新しい snapshot** `third_party_snapshot/efros/2026-10-17/Relation-DETR/`。二周目の D\*-COCO を学習した efros の実体を
  読むだけで取り寄せた。`util/convergence.py` は二周目の写しと sha256 一致、`main.py` は写しの抜粋 23 + 61 行が行番号ごと一致。
  2026-08-02 版との差は追加 4（`util/convergence.py`、`train_config_egosurgery_stage1_imagenet_seed{42,123,456}.py`）と変更 1（`main.py`）。
  復元スクリプトを変えずに `bash scripts/restore_relation_detr_source.sh efros/2026-10-17 <dest>` で指定できる
- **andrew の検出器**（`third_party/Relation-DETR/`）へ上の 5 件を置いた。上書きは `main.py` の 1 件で、前の版は
  `~/m2-evacuated/T-2026-10-17-tower-reselect-prereq/` に退避した。拡張の生成物・checkpoints・凍結源・COCO 初期化の重みは前後で sha256 一致。
  `main.py` は `--convergence-schedule` `--plateau-patience` `--plateau-factor` `--max-epochs` を受け付け、二周目の設定を解釈できる（学習はしていない）
- **検出塔の評価時の入力の大きさ（実測）**: 原寸 1920×1080 → 縮小後 **1333×749**、pad 後 **1344×768**（W×H）。
  これまでの計算値 1333×750 は丸めの違いで、実装は `(orig * r).to(int)` で切り捨てる（`base_detector.py:49-50`）。
  前処理だけを装置なしで動かして測った。学習時の多尺度の変換 `presets.detr` は評価の経路に入らない
- **規約**: `conventions#symmetry` の「意図的に変える」の理由に 3「各塔の構造の標準の処方」を足した（使える比較・行・条件と使えない行）。
  `conventions#frame_sets` を新設し、塔と界面が学習・評価に使うフレームの集合を置いた

### Stage 2 の非公式の予備測定（折り A、今ある塔、界面の型の第一波）（2026-10-18、andrew）

契約 `T-2026-10-18-stage2-pilot-folda`（analysis。**非公式の予備測定。関門の判定と設計の判断に使わない**）。
結果は `experiments/analysis/stage2_pilot_folda/REPORT.md`、記録は `tasks/T-2026-10-18-stage2-pilot-folda/`。

- 今ある検出塔（D\*-COCO 折り A seed 42）と工程塔（efros の P\*-15-COCO 折り A seed 42）を凍結し、界面だけを学んで、
  折り A の val で両方向・型ごと・腕ごとの Δ を測った。PD（工程→検出）は P1-W1・P1-W2・P2L・P2F・P3（seed 42 だけ）、
  DP（検出→工程）は D1-L1・D1-L2・D2・D3-L1・D3-L2（seed 42・123・456）。DP 63 本、PD 22 本、交差適合用の塔 4 本。
  正解の腕で PD の標的群 AP は P1 +0.020〜+0.023、P2L +0.014、P3 はほぼ零。DP は D1-L1 の全腕で Jaccard が約 +0.009、D1-L2・D3 は Jaccard と accuracy が逆向き。
  交差適合版の送り手は確定塔の val より大きく弱い（検出 train mAP 0.40、工程 train Jaccard 0.24）。D1・D3 の空の腕は構造上 3 seed で同一（R = 0）
- **`scripts/train_t1b.py` に引数を足した（既定の経路は変えていない。`tests/test_train_t1b_stage2pilot_defaults.py` で固定）**:
  `--det-ckpt`、`--signal-train/--signal-val`（次元は信号から決まる）、`--fixed-table`、`--eval-only`、`--patience`（学習率一定・停滞で停止）、
  `--best-excludes-init`、`--ckpt-dir`、`--save-trainable-only`、`--trainable w2`（decoder の最終層とその層のヘッド）。信号が欠けたフレームがあれば止まる
- **新しい道具 `scripts/stage2pilot/`**: 信号の保存（`extract_det_signals.py`、`phase_signals.py`）、時刻の確認（`time_check.py`）、
  PD の界面（`pd_model.py`、設定 `configs/stage2pilot/pd_*`）、DP の受け取り手と学習器（`dp_model.py`、`dp_train.py`）、
  交差適合（`crossfit_split.py`、`make_cf_annotations.py`、`run_cf_dtower.sh`、`cf_ptower.py`）、集計（`aggregate.py`）、test 不使用の検査（`test_audit.py`）
- **andrew の GPU 2 枚の DDP は `NCCL_P2P_DISABLE=1` が要る**（IOMMU が有効で、P2P の all_reduce が無言で止まる）。andrew で検出塔の学習が動くことを初めて確かめた
- 大きな生成物（信号・checkpoint・交差適合用の検出塔）は版管理と同期の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-18-stage2-pilot-folda/` に置いた

### 証拠地図の照合器と様式の検査、契約の追加ファイルの宣言（2026-10-19、bengio）

契約 `T-2026-10-18-evidence-verify-place`（impl。装置は使わない）。記録は `tasks/T-2026-10-18-evidence-verify-place/`、置き場の説明は `docs/evidence/README.md`。

- **照合器** `tools/verify_evidence_ids.py`（`make evidence-verify MAP=<地図>`）。地図の DOI と arXiv ID を抜き出し、ID ごとに
  実在・書誌一致 / 実在・書誌に差 / 実在・照合不能 / 不在 / 到達不能 に分ける。DOI の実在は doi.org の handle で確かめ（登録機関によらない）、
  書誌は登録機関（Crossref・DataCite）の API、arXiv は API に一つの地図の ID をまとめて引く。問い合わせに連絡先を入れない。
  結果は `docs/evidence/verification/<地図>.json` と `.md`
- **様式の検査** `tools/check_evidence_map.py`（`make evidence-check`）。雛形 `docs/evidence/_template.md` の「検査が見る項目」を見る。
  禁止語は `context/conventions.md` から `tools/check_proposal.py` の関数で読む
- **spec の schema** に `inputs.bundle_extras` を足した（`tools/fetch_task.py` の `extras_from_spec` と同じ制約）。これまでは宣言つきの契約が
  取り込みの最後の L1-1 で落ちて巻き戻っていた。全 147 契約（本契約を含む）の `make task-validate` の成否は変更の前後で同じ
- **置いたもの**: 地図 C v2・B v2・N v1 と雛形を `docs/evidence/`、元の報告五件を `docs/evidence/reports/`（中身は手を加えていない）。
  旧地図 B（2026-09-16）の冒頭に v1 であることと後継を明記した。旧地図 A は変えていない
- **照合の結果**（2026-10-19）: 地図 C 29 ID（一致 27・差 1・照合不能 1）、B 34 ID（一致 29・差 5）、N 36 ID（一致 16・差 2・照合不能 18）。
  不在と到達不能は 0。様式の検査は三つとも違反 0。地図の本文は書き換えていない（差をどう反映するかは起票者が決める）
- 試験: `tests/test_verify_evidence_ids.py`（HTTP は差し替え、通信の口を塞いで実行）・`tests/test_check_evidence_map.py`・`tests/test_bundle_extras_schema.py`

### Stage 2 予備測定の直し: 4 epoch 目の値と入れ替えの腕（2026-10-19、andrew・一部 bengio）

契約 `T-2026-10-19-stage2-pilot-fix-epoch4-shuffle`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。
結果は `experiments/analysis/stage2_pilot_fix/REPORT.md`、記録は `tasks/T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/`。

- 前回の予備測定（`T-2026-10-18-stage2-pilot-folda`）の値を、学習を 4 epoch 終えた時点の状態（最良の回を選ばない）で出し直し、
  全型に**入れ替えの腕**（予測-noCF と同じ値の集まりで、フレームとの対応だけを seed 42 の並べ替えで壊した腕）を足した。
  DP 26 本（seed 42 の回し直し 21、入れ替え 5）、PD 12 本（回し直し 8、入れ替え 4）と P2F の入れ替えの評価 1 本。DP の回し直しは前回の epoch 1〜4 と完全一致した。
  予測-noCF の Δ入替（信号の中身による差）は D1-L1 で Jaccard +0.0013（Δ空 +0.0046 の大半は入れ替えた信号でも出る）、P1-W1・P1-W2・P2L で標的群 AP +0.0087・+0.0149・+0.0075、
  D3 と P3 は負。選び方による差は小さかった。P3 の予測-CF・正解予測-CF は利用者の承認で bengio で回した
- **`scripts/train_t1b.py` に `--fixed-epochs` を足した**（`--epochs` の回数を止めずに学び、最後の epoch の状態を結果にする。学習率一定。
  metrics.json・per_class_ap.json・best_t1b.pth・best の予測がその状態になり、`result_selection: final_epoch` を残す）
- **`scripts/stage2pilot/dp_train.py` に `--fixed-epochs N`・`--task-id`・`--exp-prefix`・`--smoke`・腕 `shuffle`・`identity --arm` を足した**。
  どちらも既定の経路は変えていない（`tests/test_train_t1b_stage2pilot_defaults.py`、`tests/test_stage2pilot_dp_train_defaults.py` で固定）
- 新しい道具 `scripts/stage2pilot/`: 入れ替えた信号（`shuffle_signals.py`）、起動（`run_pd_fix.sh`・`run_dp_fix.sh`。`run_pd_fix.sh` は
  `S2FIX_BODY`・`S2FIX_CODE` で別ホストの worktree から回せる）、後処理（`pd_fix_finalize.py`）、集計（`aggregate_fix.py`）、
  前回の材料の照合（`material_check.py`）、test 不使用の検査（`test_audit_fix.py`）、別ホストの入力の照合（`input_digest.py`。Relation-DETR の未 commit の変更を中身で比べる）
- GPU 1 枚に PD を 3 本載せても合計の速さは伸びない（andrew の実測で 3% と 0）。bengio の `third_party/Relation-DETR` は andrew と 23 件違い、
  検出器の仮想環境も壊れていた（この契約では andrew の中身を別の場所に置いて参照させ、仮想環境を uv の 3.11.16 に向け直して回した）
- 大きな生成物（入れ替えた信号・重み）は版管理と同期の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/` に置いた

### Stage 2 予備測定に界面の新しい型を四つ足す（2026-10-20、bengio・decoder-xattn は andrew）

契約 `T-2026-10-19-stage2-pilot-four-new-types`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。
結果は `experiments/analysis/stage2_pilot_four/REPORT.md`（実行中は `INTERIM.md`）、記録は `tasks/T-2026-10-19-stage2-pilot-four-new-types/`。

- 前回と直しの契約と同じ条件（折り A、seed 42、4 epoch 目の状態、6 腕）で、利用者が送った界面の提案カードのうち四つの型を回す:
  工程から検出の **decoder-xattn**（decoder の全層の FFN の後に工程の token 4 個への cross-attention とゲート tanh(α_l)）と **extra-queries**
  （元の 900 query を変えずに追加の 30 query を足し、凍結した D\* の見落としにだけ当てる）、検出から工程の **logit-correction**
  （最後の段のロジットに零初期化の補正）と **tool-history**（検出の系列を GRU でまとめて最後の段の特徴に足す。カードどおりのゲートつきとゲートなし版）
- 利用者の承認で直しの契約の終了を待たずに bengio の worktree から始めた。主のホストは bengio で、decoder-xattn の 6 本は andrew（`handoff_andrew.md`）。
  逸脱は `spec.yaml` の `meta.amendments`
- **`scripts/train_t1b.py` に `--missed-set`（extra-queries の train の見落としの印）と、`gate_values` を持つ検出器のゲートの epoch ごとの記録を足した。**
  **`scripts/stage2pilot/dp_model.py`・`dp_train.py` に型 LC・TH・TH-NG と 32 次元の x(t) を足した。** どれも既定の経路と既存の型は変えていない
  （`tests/test_train_t1b_stage2pilot_defaults.py`・`tests/test_stage2pilot_dp_train_defaults.py` が通り、既存の型の恒等性と陽性対照が直しの契約の記録と全項目一致）
- 新しい道具 `scripts/stage2pilot/`: 新しい PD の型（`pd_four.py`、設定 `configs/stage2pilot/pd_{dec_xattn,extra_q}_d{9,18}.py`、生成器 `make_pd_four_configs.py`）、
  評価（`pd_four_eval.py`）、起動（`run_pd_four.sh`・`run_dp_four.sh`・`run_pd_four_identity.sh`）、後処理（`pd_four_finalize.py`）、
  見落としの集合と寄与（`xq_missed.py`）、殺し実験（`kill_four.py`）、test 不使用の検査（`test_audit_four.py`）、集計（`aggregate_four.py`）
- extra-queries は、元の query の出力を構成で塔単独と同じに保つため、元の経路を D\* のまま回し、追加の query だけを各層で元の query の入力を key・value に加えて別に回す
  （界面の重みを乱数にしても元の出力は塔単独と差 0、mask を外すと変わることを確かめた）
- 大きな生成物（D\* の train の出力、見落としの集合、界面の重み）は版管理と同期の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-19-stage2-pilot-four-new-types/` に置いた
- 結果（2026-10-20、非公式。1 折り・val 2 動画・seed 1 つの 1 本ずつの差）: 検出から工程の三つの型はどれも塔単独を上回らず、予測-noCF の Δ入替（信号の中身による差）は logit-correction +0.0016・tool-history 0.0000・ゲートなし版 −0.0045（Jaccard）。tool-history のゲートは開かず（tanh(α) ≤ 0.012）、ゲートなし版は空の腕でも −0.082。extra-queries は追加の出力が上位 300 に一件も出ず全腕が塔単独と同値（スコアの定数 −10 → −9.5）。decoder-xattn は正解の腕で標的群 AP の Δ空 +0.0051・Δ入替 +0.0055、予測-noCF で +0.0006・+0.0010。G1・G2・G3 pass、31 本すべて完了

### task-start の汚れの分類・停止して再開した契約の検査・folds の重なり（2026-10-21、andrew）

契約 `T-2026-10-21-ops-taskstart-resume-folds-val`（impl。GPU 不使用）。記録は `tasks/T-2026-10-21-ops-taskstart-resume-folds-val/`。

- **`scripts/task_start_classify.py` を足した。** 作業ツリーの汚れを `origin/phase0` の木と中身（`git cat-file --filters`）で比べて分類する（読み取りだけ）。
  起点と同じ中身の未追跡・無視されたファイルは通し、中身が違えば無視されていても止める（git は無視された未追跡を切り替えで黙って上書きする）。
  追跡下の変更と起点に無い未追跡は従来どおり止める。止めたときは分類ごとの件数と経路を出す（中身は出さない）
- **`scripts/task_start.sh`**: 取得を汚れの判定の前へ移した（巻き戻しの対象外）。通した経路は切り替えの前に索引へ載せ（書き直されない）、
  巻き戻しでは索引から外してから `read-tree -m -u` で元の木へ戻す（作業ツリーのファイルを消さない）。終了コードの意味は変えていない
- **task スキルの「0. 始める」**は同じ分類器を読む。無視の一覧に足してよいのは分類で phase0 に無いと出た経路だけ（`.codex/skills/task` はシンボリックリンクで写しは一つ）
- **`tools/preflight_task.py` の `completed_verdicts`**: 完了済みを「verdict に空でない値があり、かつ `tasks/<id>/result.yaml` が `origin/phase0` の木に在る」とした。
  停止して再開した契約で P13・P14・allow_write の規則が働く。参照が解決しないときは従来の判定へ戻り、警告を一行出す。phase0 の上の完了済みは前後 128 件・差 0 件
- **規約 `folds` に「val と test の重なり」を置いた**（利用者の決定 2026-10-19）。`docs/issuer-defects.md` に測らずに断定した例を 2 件足した
- 試験: `tests/test_task_start_classify.py`（新規）、`tests/test_symmetry_gate.py`・`tests/test_legacy_exclusions.py`・`tests/test_proposal_card_gate.py`（完了済みの新しい定義）

### 工程塔三周目を複数の GPU で回す道（2026-10-21、dlsta）

契約 `T-2026-10-21-ptower-multigpu-syncbn`（impl）。記録は `tasks/T-2026-10-21-ptower-multigpu-syncbn/`。

- **`scripts/stage1_ptower_r3_dist.py` を足した。** `torchrun` で起こしたとき（`WORLD_SIZE>1`）だけ `stage1_ptower_r3.main` が
  ここへ振り分ける。**普通の起動（一枚の道）は 1 行も変えていない**（直す前と後で重みの要約値が一致）。finetune 以外の action は二枚以上では止める
- 処方は一枚のまま: `ft_batch_size` は全 rank を合わせた物理 batch（rank の数で割り切れなければ始める前に止める）、
  layer1〜4 の BatchNorm を SyncBatchNorm にし、stem の `bn1` は BatchNorm2d のまま eval。勾配は累積の境でだけ集める（`no_sync`）。
  大域 batch を一枚と同じに切って rank に分け（末尾も残す）、末尾の不均等は損失の尺度で補う。増強の乱数は rank ごとの種。
  評価・checkpoint・証拠・W&B は rank 0 だけで、学習率の低下と打ち切りは全 rank が同じ epoch に行う。checkpoint の鍵は一枚の道と同じ
- **起動の仕方**（GPU は `CUDA_VISIBLE_DEVICES` で選ぶ。設定の `device` は二枚以上の道では使わない）:

      CUDA_VISIBLE_DEVICES=1,2 torchrun --nproc_per_node=2 --master_port=29501 scripts/stage1_ptower_r3.py action=finetune ...

  **同じホストで二本を同時に起こすときは `--master_port` を分ける**（例: GPU1–2 は 29501、GPU3–4 は 29502）
- 照合（float64）: 一枚 batch 4 と二枚 2 枚ずつの勾配の相対差 1.4e-13（SyncBatchNorm を外すと 1.5）。fp32 では一枚の道そのものが
  float64 から 1.1e-2 ずれ、二枚との差（8.4e-3）はその範囲にある。dlsta の A5000 で処方のまま（GPU ごと 8 枚）溢れず、
  一歩 0.79〜0.80 s（`context/env-facts.md` の dlsta の行）
- 試験: `tests/test_stage1_ptower_r3_dist.py`（CPU 13 件、二枚の GPU 1 件。二枚が無ければ skip）

### 両塔の探索再開（2026-10-22、dlsta）

`T-2026-10-22-tower-reselect-search-dlsta` は利用者承認により、既存15,437枚と `initial_videos/` の不足1,796枚を使う。画像は変更せず参照先とSHA-256を固定。新manifestは `phase_manifest_all_phase` に分離し17,233枚、fold Aのtrain10,580 /val1,904 /test4,749。testはモデル評価しない。

探索用起動口は元の学習処理を呼び、実optimizer群・初期化・時間・メモリ・収束を観測する。checkpoint・特徴・raw logとoffline W&Bはrepo外のscratchへ保存。小規模GPU検証と入力全数照合でG2通過、関連14試験通過、全試験927 passed /6 failed /1 skipped（失敗名の増加0）。`scripts/run_tower_search.py` がGPU1–2 /3–4だけでC→G3→残り探索を監視実行し、異常時は停止する。GPU0は使わない。現況は `experiments/analysis/tower_reselect_search_dlsta/live_status.json`、詳細は契約の `RESULT.md`。

2026-10-23の利用者指示で探索のGPU利用を改善。検出塔の学習後評価は2GPUで分担し、工程塔の追加評価と特徴抽出は並行、時間ヘッドは構成別workから2GPUの動的キューで実行する。全点・学習条件は維持。実機で評価指標と時間ヘッド2構成の結果の一致を確認、関連19試験通過。監視の引き継ぎは `tasks/T-2026-10-22-tower-reselect-search-dlsta/handoff_supervisor.py`、稼働中の具体的な処理とGPUはlive_status.jsonに10秒ごとに記録する。

GPUの投入判定は、対象ペアに計算プロセスがなく、使用率0かつ各GPUの空きが22000MiB以上であること。少量のメモリ使用表示だけで待機させない。GPU0・計算中・空き不足を拒否する対照を含め関連20試験通過。

2026-10-29 01:18 JST、両塔の全40設定・260処理が完了。発散0・上限36到達0。探索top3は工程6/8/10（Jaccard 0.730171/0.721449/0.720918）、検出12/5/15（mAP 0.737380/0.735090/0.734821）。選定は行わない。全試験935 pass/6 fail/1 skipで既知失敗集合の増加0。索引に全260行、回帰全項目pass。詳細と収穫器のメタデータ制約は契約RESULT.mdとfinal_verification.json。

### 候補 5 の時間ヘッド四案（2026-10-23、andrew）

契約 `T-2026-10-23-ptower-cand5-heads-impl`（impl。実験は回していない）。記録は `tasks/T-2026-10-23-ptower-cand5-heads-impl/`、
設計はカード `docs/proposals/2026-10-23-ptower-temporal-head.md`。

- **`scripts/stage1_ptower.py` の時間ヘッドの道に四案を足した。** 既存の候補（`linear`／`A`／`B`／`C`）の出力は、足す前の
  commit で取った要約値とビット一致する（`tests/test_stage1_ptower_heads.py`）。足した鍵は `configs/stage1_ptower.yaml` に書かず、
  無いときは既存の挙動になる（鍵の一覧と既定値は同じファイルの注記）
- 候補名: `ssm`（P-A。mamba-ssm の単方向の選択的 SSM、CUDA だけ）、`memory`（P-B。A の TCN に GRU と適応的な記憶）、
  `progress`（P-C。A の TCN に工程内の進捗の頭、MSE。`transition_prior` で折りの train 動画の遷移行列による復号）、
  `stabilize`（P-D。`base_candidate` の A・B・C と同じ構造に TEC の重み付き CE。`egtp` で EGTP 型の状態 ŷ_t も記録し、
  主の値は p_t の argmax のまま）
- 列の情報: `load_fold(cfg, info=True)` は動画の組に、フレームごとのクリップの順位・Δ（クリップ内のフレーム番号の差。
  クリップの先頭は `GAP_UNKNOWN` = −1 で 0 や 1 と混ぜない）・境の目印を四つ目の要素として添える。既定の呼び方の三つ組は変えていない。
  17,233 の manifest（`data/processed/phase_manifest_all_phase`）で 23 クリップ・Δ が 1 の割合 96.8%・最大 254・クリップ間の不明 8 を確かめる
- 境の扱い: `boundary_flag`（どの候補でも、入力に境の目印を 1 次元連結）、`reset_at_clip`（クリップごとに模型を走らせ、状態と記憶を
  初期化）、`gap_input`（`flag` は不明の目印、`delta` は log Δ と不明の目印）、`egtp_reset_at_clip`
- 試験: `tests/test_stage1_ptower_heads.py`（基準値、因果性と双方向の模型の陽性対照、境、進捗の教師、遷移行列、TEC、EGTP、
  四案と A の 2 epoch の煙試験。SSM の試験は GPU が無ければ skip）

### EGTP を原典の形に直した（2026-10-23、bengio）

契約 `T-2026-10-23-egtp-original-form`（impl。実験は回していない）。記録は `tasks/T-2026-10-23-egtp-original-form/`。

- **`egtp` を StableSPR（arXiv 2605.16387 §2.2）の式 3〜6 に合わせた。** δ(c) = log p(c) − log p(ŷ)、
  E(c) = max(0, E(c) + δ(c))、Z(c) = E/(√n·σ)、Z の最大が `egtp_k` を超えたら遷移し、遷移の後に E・n・σ を 0 に戻す。
  確率は変えず、呼び口（`egtp(prob, k, starts)` → `(prob, state)`）と `decoders` との接続は前のまま
- 原典が書いていない箇所の決め方: n(c) と σ(c) は E(c) が最後に 0 だった後に積んだ δ(c) の個数と標本標準偏差（Welford）。
  n < 2 の間は Z = 0。σ の下限 `EGTP_SIGMA_FLOOR` = 1e-3（一定の δ でも Z が有限）、log の前の p の下限 `EGTP_P_FLOOR` = 1e-12。
  各時刻の (状態, E, n, σ, Z) は `egtp_steps` で読める
- ほかの候補の出力と設定の既定値は変えていない（変更前と後の要約値が bengio でビット一致。ssm は CUDA が要るため出力は測らず、
  関数単位のソースの一致で示した）。前の契約の基準値（`BASELINE`）は bengio では変更前から一致しない（ホストによる差）

### 把持の信号の四案の予備測定（一本目）（2026-10-31、andrew）

契約 `T-2026-10-31-grasp-pilot-probe`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。
結果は `experiments/analysis/grasp_pilot_probe/REPORT.md`（中間は `INTERIM.md`）、記録は `tasks/T-2026-10-31-grasp-pilot-probe/`。

- 把持の信号の四案（A 要約 g(t) を工程へ、B 地図 m(t) を検出の C5 へ、C 工程塔の補助の標的、D 検出の枠ごとの把持の状態）のうち、
  把持塔 G を使わずに測れるもの（正解の把持から作る信号、空と正解の腕、読み出しの検査、誤りの数え上げ）と、G の実装と学び直しの費用の調査
- **`scripts/stage2pilot/dp_train.py` に型 `GA`（D1 concat、30 次元の x = 予測の半分 15 ＋ 正解の半分 15）と `--grasp-signal-dir` を足した。**
  **`scripts/train_t1b.py` に `--grasp-map {zero,gt}`（5 チャネルの地図を学習時の幾何の変換に従わせて読み込む）を足した。** どちらも既定の経路と既存の型は変えていない
- 新しい道具 `scripts/grasppilot/`: 注釈の同定（`ann_check.py`）、信号の関数と作成（`grasp_signals.py`・`build_signals.py`）、案 B の型と読み込み
  （`pd_grasp_model.py`・`pd_grasp.py`、設定 `configs/stage2pilot/pd_graspmap_d5.py`）、恒等性と幾何の検査（`pd_grasp_eval.py`・`geom_check.py`）、
  誤りの数え上げ（`error_count.py`）、読み出しの検査（`probe.py`・`extract_decfeat.py`）、調査の計測（`g_bench.py`・`tower_bench.py`）、集計（`aggregate.py`・`make_report.py`）。
  試験 `tests/test_grasppilot_signals.py`
- 大きな生成物（信号、decoder の特徴、案 B の界面の重み、Mask2Former の重み）は版管理と同期の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-31-grasp-pilot-probe/` に置いた
- 結果（2026-11-01、非公式。1 折り・val 2 動画・seed 1 つの 1 本ずつの差）: 案 A の正解の腕は Jaccard Δ空 +0.0028（動画 09 −0.0029・10 +0.0120）、
  案 B の正解の腕は標的群 AP Δ空 +0.0153・overall mAP +0.0093。空の腕は両案とも塔単独と同値。握られている枠が誤りに占める割合（0.456）は全枠に占める割合（0.479）を上回らない。
  decoder の特徴から把持の状態を当てる balanced accuracy 0.553（正解のクラスだけ 0.437）。G の候補は mmdet（R50）と HF（Swin-T）を測り、公式の実装は未測定。G1・G2・G3 pass

### 把持の信号の四案の予備測定（二本目）（2026-11-01、andrew）

契約 `T-2026-11-01-grasp-pilot-g`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。
結果は `experiments/analysis/grasp_pilot_g/REPORT.md`、記録は `tasks/T-2026-11-01-grasp-pilot-g/`。三本目（案 D、bengio）へ渡す標的の目録は
`experiments/analysis/grasp_pilot_g/targets/D_manifest.json`。

- **`scripts/audit_l0_hts_acceptance.py` の C3 を直した**（利用者の決定）: 手注釈が実在する 25 区間（03_3 を含まない）の被覆と集合件数 57,172。入力が無ければ止め、C1 は全件を見る。
  入出力の引数を足した（既定の入出力は従来の経路）。HTS の候補で主判定 C1〜C4 は ALL PASS
- **把持塔 G**（mmdet の Mask2Former R50、38 クラス = 把持関係 5 ＋ 他者の手 2 ＋ 術具 31）を確定・H1・H2 の 3 本学んだ（`scripts/grasppilot/g38_build.py`・`g_train.py`、
  評価の RLE 化は GPU。打ち切りは利用者の決定で「最良が 4 epoch 更新されなければ」、`g_early_stop.py`）
- G の信号と教師の標的（`scripts/grasppilot/g_signals.py`: infer・merge・assemble・assemble-c・compare）、案 A・B の予測の腕の経路
  （`dp_train.py --grasp-pred-dir`、`train_t1b.py --grasp-map pred|gt_pred --grasp-pred-train/val`、`pd_grasp.py` の PredView、`pd_grasp_model.py` の channel_scale、
  設定 `pd_graspmap_pred5.py`・`pd_graspmap_d10.py`、起動 `run_pd_grasp2.sh`）。どれも既定の経路は変えていない
- 案 C の派生 `scripts/grasppilot/ptower_aux.py`（補助の頭 2048→48、固定の 21 epoch、最後の状態、test を開かない）。集計 `aggregate2.py`・`make_report2.py`
- 大きな生成物（38 クラスの注釈、G の重み、信号、標的、工程塔の重みと特徴）は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-01-grasp-pilot-g/`
- 結果（2026-11-02、非公式。1 折り・val 2 動画・seed 1 つの 1 本ずつの差）: G の確定は val の 38 クラスの mask mAP 0.540・把持関係 5 クラス 0.628。
  案 B の予測-noCF は標的群 AP の Δ空 +0.0111（正解 +0.0156、入れ替え +0.0035）。案 A の予測-noCF は Jaccard の Δ空 −0.0065 だが入れ替えとの差 −0.0002 で、信号の中身による差はほぼ 0。
  案 C の G を教師 − 補助損失なし は Jaccard −0.0120。G1・G2・G3 pass

### 把持の信号の四案の予備測定（三本目、案 D）（2026-11-01、bengio）

契約 `T-2026-11-01-grasp-pilot-d`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。
結果は `experiments/analysis/grasp_pilot_d/REPORT.md`（追加の測定は `extra/REPORT.md`）、記録は `tasks/T-2026-11-01-grasp-pilot-d/`。

- 案 D: 検出塔を COCO から同じ処方で学び直すときに、正解の枠ごとの把持塔 G の状態（左手・右手・両手・なし）を decoder の出力から当てる補助損失（重み 0.3）を足す。
  3 腕（補助損失なし、G を教師、同じ画像の枠の間で入れ替えた教師）を bengio で 1 腕 = GPU 1 枚・batch 2・ため込み 2 で回した
- 新しい道具 `scripts/grasppilot/`: 派生の模型とデータセット（`grasp_aux_d.py`。third_party を変えず、元の模型設定を実行した実体の型を差し替えて頭を足す）、
  設定（`d_model_config.py`・`d_train_config.py`）、起動（`run_d_arm.sh`）、確かめ（`d_check.py`）、標的の表（`d_targets.py`）、後処理と集計（`d_finalize.py`・`d_aggregate.py`・`d_extra_aggregate.py`）、
  Relation-DETR の中身の要約値（`reldetr_digest.py`）
- `scripts/grasppilot/run_pd_grasp.sh` と `pd_grasp_finalize.py` に環境変数の上書き（seed・契約・保存先・本体・接頭・epoch 数）を足した。渡さなければ従来どおり
- bengio main の `third_party/Relation-DETR` は andrew と違うため、前例の重ねの BODY（`/home/ubuntu/slocal2/s2fix-bengio-body`）を読むだけで使った
- 大きな生成物（checkpoint、最後の重み、予測、標的の写し）は版管理と同期の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-01-grasp-pilot-d/` に置いた
- 結果（非公式。1 折り・val 2 動画・seed 1 つの 1 本ずつの差。最後の状態）: overall mAP は なし 0.7227621、G を教師 0.7265707、入れ替えた教師 0.7263878。
  G − なし は overall +0.0038・標的群 −0.0016、G − 入替 は overall +0.0002・標的群 −0.0093。陰性対照群の差は絶対値 0.0013 以下。G1・G2・G3 pass
- 追加の測定（利用者の指示）: 一本目の正解の腕を seed 123・456 で回した。案 B の overall mAP の塔単独との差は 3 seed で +0.0085〜+0.0093、案 A の Jaccard は +0.0028〜+0.0058

### Stage 2 の界面の型を W2・W3 で回す予備測定（andrew の分）（2026-11-02、andrew）

契約 `T-2026-11-01-stage2-w23-andrew`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。
結果は `experiments/analysis/stage2_w23_andrew/REPORT.md`、記録は `tasks/T-2026-11-01-stage2-w23-andrew/`。並行する bengio の契約が残りの型を回す。

- これまで W1（界面だけを学ぶ）で回した decoder-xattn（工程から検出）と案 B（把持の地図を C5 に足す型）を、W2（界面 ＋ decoder の最終層とその層の
  クラスと box の頭。`train_t1b.py --trainable w2`）と W3（界面 ＋ 設定の凍結以外の検出器の全体。`--trainable all`）で回した。
  利用者の指示（2026-11-02）で P1 は回さず、腕は空・予測-noCF・正解・入れ替えの四つ（計 16 本）。W&B は手元だけ（offline）
- 新しい道具 `scripts/w23/`（既存のファイルは変えていない）: 起動 `run_pd_w23_andrew.sh`（腕と信号の対応は W1 の台本の写し。identity・perturb・
  setcheck・smoke・dryrun のモードを持つ）、学ぶ集合と恒等性の検査 `w23a_identity.py`、後処理 `w23a_finalize.py`（epoch ごとの val、学習の経路の中の
  恒等性、受け取り手の動いた量、W&B offline）、材料の照合 `w23a_material.py`、腕と信号の照合 `w23a_armcheck.py`、計測 `w23a_bench.py`、
  集計 `w23a_aggregate.py`、表 `w23a_report.py`
- 大きな生成物（W2・W3 の重み、試走、W&B の手元記録）は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-01-stage2-w23-andrew/`
- 結果（2026-11-02、非公式。1 折り・val 2 動画・seed 1 つの 1 本ずつの差）: 学習前の出力は 16 本すべてで塔単独と差 0。W2 の正解の腕は overall mAP の Δ空・Δ入替 が
  DX +0.0043・+0.0046、案 B +0.0065・+0.0071。W3 は全腕が塔単独より下がり（Δ塔 −0.010〜−0.038）、入れ替えの腕が空の腕より高い（DX +0.0224、案 B +0.0193）。
  W3 の正解の腕の Δ入替 は DX −0.0079・案 B +0.0034。G1・G2・G3 pass、16 本すべて完了（学習 13.8 時間）

### Stage 2 の界面の型を W2・W3 で回す予備測定（bengio の分）（2026-11-02、bengio）

契約 `T-2026-11-01-stage2-w23-bengio`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。
結果は `experiments/analysis/stage2_w23_bengio/REPORT.md`、記録は `tasks/T-2026-11-01-stage2-w23-bengio/`。並行する andrew の分は `T-2026-11-01-stage2-w23-andrew`。

- これまで W1（受け取り手を凍結し界面だけを学ぶ）で回した界面の型を、W2（界面 ＋ 受け取り手の後段）と W3（界面 ＋ 受け取り手の全体）で回した。
  検出から工程の 8 型と案 A は六腕 × W2・W3 の 100 本、工程から検出は P2L の W2・W3、P3 と P1 の W3 の各四腕の 16 本（利用者の決定と指示で表を変えた。`spec.yaml` の `meta.amendments`）
- `scripts/stage2pilot/dp_train.py` に `--scope {W1,W2,W3}`（train・identity）、`identity --arms`、下位命令 `scopes` を足した。
  W2 = 時間ヘッドの最後の段（refine_stages の最後）、W3 = 時間ヘッドの全体を界面と一緒に学ぶ（受け取り手の学習率 5e-4・重み減衰 0.01、時間ヘッドは eval のまま）。
  **既定の W1 は変えていない**（起点の版と identity・試走の出力が一致）
- 新しい台本 `scripts/w23/run_pd_w23_bengio.sh`（PD。既存の `train_t1b.py --trainable w2|all` と `--lr 1e-4 --film-lr 5e-4`）と `scripts/w23/run_dp_w23_bengio.sh`（DP と案 A）。
  集計・確定・確かめの道具は `experiments/analysis/stage2_w23_bengio/tools/`（`aggregate.py`・`make_report.py`・`pd_w23_finalize.py`・`pd_scopes.py`・`pd_sched.sh` ほか）
- W&B は offline（契約 §7.10 が外部への送信を task-report に限るため。利用者の決定）。PD の予測と重みは版管理と同期の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-01-stage2-w23-bengio/`
- PD の W3 は学習中 1 本 約 13.5 GiB で、RTX A6000 1 枚に 3 本まで（4 本で記憶が溢れた）
- 結果（非公式。1 折り・val 2 動画・seed 1 つの 1 本ずつの差。4 epoch 目の状態）:
  検出から工程では、空の腕の macro Jaccard が塔単独より W2 で −0.101・W3 で −0.133 下がった（受け取り手を学んだこと自体の動き）。
  空の腕との差は D1-L2・D3-L2 の予測-noCF で W2 +0.063・+0.058 と大きく、LC・TH・TH-NG はほぼ 0。
  工程から検出（overall / 標的群）: 正解の腕の Δ空 は P2L W2 +0.0090 / +0.0219、P2L W3 −0.0066 / −0.0043、P3 W3 −0.0062 / −0.0131、P1 W3 +0.0333 / +0.0637。
  W3 では空の腕も塔単独より下がった（overall で P2L −0.037、P3 −0.029、P1 −0.058）
- **status: stopped**（利用者の指示による中止。把持塔 G の設計の誤りが分かったため。止めた時点で 116 本すべてに値がある。案 A の予測の腕の信号は二本目の G から作られている）

### andrew と bengio のホスト差の測定（andrew の分）（2026-11-03、andrew）

契約 `T-2026-11-02-hostdiff-andrew`（analysis）。結果は `experiments/analysis/hostdiff_andrew_bengio/andrew/{values.json,REPORT.md}`、記録は `tasks/T-2026-11-02-hostdiff-andrew/`。
並行する bengio の契約が同じ設定を回す。**ホストの比べは両方の統合の後に行い、ここには書かない。**

- dlsta 探索の 0 番の学習設定で、工程塔 2 本（seed 42・123。fine-tune・特徴の取り出し・時間ヘッド 10 本）と検出塔 3 本（seed 42 を二回、seed 123）を andrew の GPU 0・1 で一本ずつ回し、値・一歩の秒数・壁時計・GPU の標本・本契約以外の GPU の使用を記録した。W&B は手元だけ（offline）
- `scripts/` の変更（未設定のときの挙動は変えない）: `tower_search_common.py` の識別子を `TOWER_SEARCH_TASK` で上書きでき、`TOWER_SEARCH_OBSERVER` の観測器を読み込む。`run_ptower_search.py` の公開先を `TOWER_SEARCH_PHASE_PUBLISH` で上書きできる。`train_relation_detr_search.py` の W&B に書く seed を `TOWER_SEARCH_SEED` で上書きできる。試験 `tests/test_tower_search_overrides.py`（8 件）
- 管理と検査の台本は `tasks/T-2026-11-02-hostdiff-andrew/`（`run_hostdiff.py`、`tools/` の観測器・照合・集計・検査）。checkpoint・特徴・ログは版管理の外 `~/m2-scratch/T-2026-11-02-hostdiff-andrew/`
- 結果（2026-11-03）: 工程塔の J_mean は seed 42 0.5903・seed 123 0.6189、検出塔の val mAP は 42a 0.7157・42b 0.7286・seed 123 0.7242。5 本とも収束規則で停止（上限 36 に未到達）、本契約以外の GPU の使用 0。G1・G2 pass。PR #286

### 両塔の batch の実測（2026-11-06、andrew）

契約 `T-2026-11-06-tower-batch-probe`（analysis）。**学習ではなく計測**（各水準 61 歩で止め、重みは保存しない。val・評価なし）。
結果は `experiments/analysis/tower_batch_probe/{REPORT.md,levels.json}`、記録は `tasks/T-2026-11-06-tower-batch-probe/`。設定の採否は書かない（利用者が決める）。

- 検出塔は探索の 0 番の学習設定（2 枚、fp16）で GPU ごとの batch 2・4・6・8、工程塔は二枚の道（SyncBatchNorm、fp32）で GPU ごと 8・12・16、一枚の道で 16・24・32 を測った
- 道具は `experiments/analysis/tower_batch_probe/tools/`（実行器 `run_level.py`、観測器 `observer.py` を `TOWER_SEARCH_OBSERVER` で読ませる、集計 `summarize.py`・`make_tables.py`、プロセスの列挙 `procs.py`、要約値 `digests.py`）。**既存のスクリプトと設定は変えていない。** 検出塔の batch は `train_search.py` の写し（`batch_size` の 1 行だけを環境変数にしたもの）を repo の外に置いて渡した
- 結果（RTX A6000 × 2、300 W）: 検出塔は 2・4・6 が収まり、8 は歩 38 で OOM。工程塔は二枚の道 8・12・16 と一枚の道 16・24 が収まり、一枚の道 32 は歩 1 で OOM。
  1 epoch の見込み（歩数 × 一歩の平均。val を含まない）は検出塔 941.5・802.4・783.5 s、工程塔の二枚の道 391.2・380.0・377.6 s、一枚の道 718.2・718.9 s
- 生の記録は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-06-tower-batch-probe/`

### 検出塔の一歩の内訳の計測（2026-11-06、andrew）

契約 `T-2026-11-06-dtower-step-profile`（analysis）。**学習ではなく計測**（各水準 81 回の順伝播の入りで止め、重みは保存しない。val・評価なし）。
結果は `experiments/analysis/dtower_step_profile/{REPORT.md,levels.json,tables.md,derived.json,steps/}`、記録は `tasks/T-2026-11-06-dtower-step-profile/`。設定の採否は書かない（利用者が決める）。

- 検出塔の探索の 0 番の学習設定（fp16）で、SPEC §2.1 の 8 水準（GPU ごとの batch 2・4、プロセス数 2・1、worker 数 4・8・16、読み込み有り・無し）について、一歩を読み込みの待ち・順伝播・損失と対応づけ・逆伝播・最適化器・残りに分けて測った（各境界で `torch.cuda.synchronize()`、歩 21〜80 の 60 歩）
- 道具は `experiments/analysis/dtower_step_profile/tools/`（実行器 `run_level.py`、観測器 `observer.py` を `TOWER_SEARCH_OBSERVER` で読ませる、集計 `summarize.py`・`derive.py`、`procs.py`・`digests.py` は PR 290 の写し）。**既存のスクリプト・設定・third_party は変えていない。** batch と worker 数は `train_search.py` の写し（2 行だけを環境変数にしたもの）を repo の外に置いて渡した
- 結果（RTX A6000 × 2、300 W）: batch 2 × 2 プロセスの一歩 0.3905 s のうち、読み込みの待ち 0.0010 s、順伝播 0.139 s、損失と対応づけ 0.043 s、逆伝播 0.191 s、最適化器 0.011 s、残り 0.006 s。歩の区間だけの GPU 使用率は 77〜92 %（使用率 0 の標本 0 個）。worker 数 4・8・16 の一歩は 0.3905・0.3938・0.3920 s
- 生の記録は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-06-dtower-step-profile/`

### 把持塔 G の作り直し（2026-11-06、bengio）

契約 `T-2026-11-05-grasp-tower-rebuild`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。**二本目 `T-2026-11-01-grasp-pilot-g` の G を置き換える**
（二本目の G は 38 クラスを一つの頭で分類し、左右反転でラベルを入れ替えなかった）。andrew 版は利用者の指示で中止し、bengio で一からやり直した（PR #289）。
結果は `experiments/analysis/grasp_tower_rebuild/REPORT.md`、batch と精度の計測は `batch_probe.md`、**腕の契約が写す信号と標的の目録は `signals_manifest.json`**、記録は `tasks/T-2026-11-05-grasp-tower-rebuild/`。

- 新しいスクリプト（二本目・三本目の既存スクリプトの既定の挙動は変えていない）: `scripts/grasppilot/g5_build.py`（把持関係 5 クラスの注釈）、`g5_train.py`
  （5 クラスの頭、反転で 1↔2・3↔4 を入れ替える `G5Flip`、学習の中の打ち切り、`--batch`・`--amp none|bf16`）、`g5_flip_test.py`、`g5_signals.py`（infer・merge・assemble・flipcheck・evalval）、
  `g5_batch_probe.py`（batch と数値精度の計測）
- **bf16（変形注意だけ fp32）**: mmcv 2.1.0 の `ms_deform_attn_forward_cuda` に bf16 の実装が無いので、`g5_train.patch_msda_bf16` が入力が bf16 のときだけ fp32 で計算する（仮想環境と third_party は変えない）
- 大きな生成物（5 クラスの注釈、G の重み、信号、標的、計測の記録）は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-05-grasp-tower-rebuild/`
- 結果（非公式。1 折り・val 2 動画・seed 1 つ）: G を GPU ごとの batch 8・bf16（変形注意だけ fp32）・学習率 1e-4 で学んだ（利用者の決定）。
  val の 5 クラスの mask mAP は確定 0.6460（epoch 3）・H1 0.5939・H2 0.5814（学習前 0.0060）。反転の整合（入れ替えて比べる soft IoU）0.693、入れ替えない対照 0.118（二本目の G は 0.134・0.787）。
  **二本目（batch 2・fp32）との差は、頭のクラス数・反転のラベル・学ぶフレーム・batch と精度が重なったもの**で、どれか一つの効果とは読まない。
  案 D の q は約半数の枠で行の和が 1 を超え、和で割って正規化した。案 C の t は作っていない。G1・G2・G2b・G3 pass

### 把持の信号の予備測定の四本目: 作り直した G の信号で案 A・案 B・術具だけの腕（2026-11-06、bengio）

契約 `T-2026-11-06-grasp-pilot-arms`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。**二本目 `T-2026-11-01-grasp-pilot-g` の無効な腕を置き換える**
（作り直した G の信号は `experiments/analysis/grasp_tower_rebuild/signals_manifest.json`）。結果は `experiments/analysis/grasp_pilot_arms/REPORT.md`、記録は `tasks/T-2026-11-06-grasp-pilot-arms/`。

- 変更: `scripts/stage2pilot/dp_train.py` に `--grasp-no-flag`（案 A の旗なし 28 次元。**渡さなければ旗あり 30 次元のまま**。起点の版と出力が一致することを確かめた）
- 新しいスクリプト: `scripts/grasppilot/arms_check_inputs.py`（材料の照合）、`arms_tool_only.py`（術具だけの信号）、`run_pd_grasparms.sh`（案 B の起動。二本目の台本の写しで置き場と腕だけ変えた）、
  `arms_aggregate.py`（集計・検算・test 不使用の確かめ）。案 B の学習のコード 7 件（`pd_grasp*.py`・`grasp_signals.py`・`train_t1b.py`・設定 3 本）は変えていない
- 大きな生成物（術具だけの地図、学ぶ部分の重み、記録）は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-06-grasp-pilot-arms/`
- 結果（非公式。1 折り・val 2 動画・seed 1 つ。W1、4 epoch の固定の長さ）: 12 本すべて完走。案 B の予測-noCF は標的群 AP の Δ空 +0.0095、Δ入替 +0.0053、
  二本目の正解との差 −0.0061。術具だけ（誰の手かを落とす）は Δ空 +0.0031、Δ入替 +0.0014、案 B の予測-noCF との差 −0.0064。
  案 A の予測-noCF は Δ空 が Jaccard −0.0069（dressing の当たり外れ）・accuracy +0.0092・6 工程の平均 +0.0052、Δ入替 は 6 工程の平均 −0.0006。G1・G2・G3 pass

### 検出塔の batch の探索（2026-11-06〜07、andrew）

契約 `T-2026-11-06-dtower-batch-search`（exp）。探索の 1 位（12 番。学習率 3.07e-4、max_norm 0.059、縮みの量 S 4.976e-3）の設定で、検出塔の GPU ごとの batch 2・4・6（2 枚で実効 4・8・12）を折り A・seed 42 と 123 で各 1 本、計 6 本学んだ。
結果は `experiments/analysis/dtower_batch_search/{REPORT.md,summary.json,tables.md}`、run の記録は `experiments/baselines/stage1_dtower_batch/`、記録は `tasks/T-2026-11-06-dtower-batch-search/`。

- weight decay は S を揃える換算（b2 3.37e-4、b4 6.7428e-4、b6 1.01058e-3）。同点幅 0.0076（runindex の `baselines/dcoco_foldA` の mAP_sstd の 2 倍）。どちらも学習の前の改訂（`meta.amendments`）
- 結果: val mAP の 2 本の平均は b2 0.7285、b4 0.7297、b6 0.7357。3 水準とも同点幅の内で、prereg §3 の規則（同点なら大きい batch）により **b6（GPU ごとの batch 6）** を選んだ。標的群 AP の平均の最良も b6（食い違いなし）。発散・非数・溢れは 0 件。値は処方の効果として読まない（折り A の 2 本の平均で、3 水準の最大を取るので上振れする）
- 道具は `experiments/analysis/dtower_batch_search/tools/`（実行器 `run_batch.py`、点を水準の値に差し替える包み `train_level.py`、観測器 `observer.py` を `TOWER_SEARCH_OBSERVER` で読ませる、集計 `summarize.py`、`procs.py`・`digests.py`・`make_det_config.py`・`env_capture.py` は前の契約の写し、`check_card.py`・`check_inputs.py`）。**既存のスクリプト・設定・third_party は変えていない。** batch と worker 数は `train_search.py` の写し（2 行だけを環境変数にしたもの）を repo の外に置いて渡した
- checkpoint と生の記録は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-06-dtower-batch-search/`

### 把持塔の出力を使う提案カード 6 案の調査（2026-11-08、bengio）

契約 `T-2026-11-08-grasp-cards-survey`（analysis。学習なし。**案の採否・推奨は扱わない**）。カードの #15（対称性の実測）と #10（費用）を埋めるため、環境の事実（S1〜S7）を折り A で測った。
結果は `experiments/analysis/grasp_cards_survey/REPORT.md`（`tools/make_report.py` が記録から作る）、記録は `tasks/T-2026-11-08-grasp-cards-survey/`、大きな生成物は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-08-grasp-cards-survey/`。

- S1: Stage 2 が読む工程塔の特徴（`all_gap.npz`）は (15437, 2048) で空間の軸が無い。layer4 の地図は 2048×25×45（入力 800×1422 の 1/32）、1 動画 518 フレームで fp16 2.39 GB。空間平均はキャッシュと相対 7.2e-7 で一致
- S2・S3: 工程塔の目録のフレームは術具注釈のフレームと同じ集合（train 9,657・val 1,515）。工程の CSV の全行（10,580・1,904）のうち使える把持の注釈が無いのは 11.6%・20.5%で、その行には画像が無い。術具注釈フレームの間隔はクリップの中で中央 2 秒・95% 4 秒・最大 508 秒
- S4: 検出塔は NMS なしで 900 query から上位 300。ECE（全出力、10 区間）は val 0.0185・train 1,000 フレーム 0.0183
- S5: G の確定と H1 の同じ層の対応する次元の相関の中央は、decoder の query 0.255・backbone C5 0.493・pixel decoder 0.68〜0.82（確定どうしは 1）
- S6: fine-tune の台本は入力チャネル数を受けない（RGB・3 チャネルの正規化・stem 凍結）。8 チャネルの写しで順伝播と逆伝播が通り、7 チャネルは止まる
- S7: 単価の表は REPORT §S7（工程側 W1 12〜187 秒、検出側 W1 5.3〜5.5 時間〔3 本並行〕、検出塔の学び直し 10.1〜10.4 時間〔単独〕、工程塔の fine-tune 4.47 時間〔efros〕）
- 道具は `experiments/analysis/grasp_cards_survey/tools/`。**既存のスクリプト・設定・third_party・重ねの BODY・仮想環境は変えていない**（要約値の前後一致）

### 把持の信号の予備測定の五本目: 案 D の教師の 2 腕を作り直した G の標的で回し直し、案 B の空と正解を bengio で回す（2026-11-07、bengio）

契約 `T-2026-11-06-grasp-pilot-d-rerun`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。**三本目 `T-2026-11-01-grasp-pilot-d` の無効な腕（G を教師・入れ替えた教師）を置き換え**、
**四本目 `T-2026-11-06-grasp-pilot-arms` の空と正解をホストを揃えて（bengio で）回す**。記録は `tasks/T-2026-11-06-grasp-pilot-d-rerun/`、結果は `experiments/analysis/grasp_pilot_d_rerun/REPORT.md`。

- **結果（非公式。1 折り・val 2 動画・seed 1 つ）**: 4 本（案 D の G を教師・入れ替えた教師 15 epoch、案 B の空・正解 4 epoch）すべて固定の長さで完走。G1・G2・G3 pass。
  - 案 D（overall mAP / 標的群 AP / 陰性対照群 AP）: 補助損失なし（三本目）0.7227621 / 0.8165308 / 0.6728241、G を教師 0.7288977 / 0.8129346 / 0.6767119、入れ替えた教師 0.7355621 / 0.8348036 / 0.6776675。
    G を教師 − 補助損失なし は +0.0061356 / −0.0035963 / +0.0038878、入れ替えた教師 − 補助損失なし は +0.0128000 / +0.0182727 / +0.0048434（符号が分かれる量は両方を書いた）
  - 案 B（bengio）: 空 0.7273450 / 0.7950748 / 0.6726632（塔単独と同値。界面の重みは 0 のまま）、正解 0.7367827 / 0.8115416 / 0.6770576（二本目 andrew の正解との差は標的群 +0.0008382）。
    予測-noCF の Δ空 は標的群 +0.0095169（四本目と同じ値）、正解との差は標的群 −0.0069499（四本目の −0.0061118 から、正解の腕のホストの差の分だけ変わった）
  - 事前登録の予測 4 件はすべて当たり。学習中に本契約以外の GPU の使用が断続的に現れ（11-07 23:18 JST〜11-08 09:12 JST は両 GPU で 約 26 GiB）、案 D の所要が 16 時間台に延びた。共有による数値の揺れの有無は UNKNOWN
- 新しいスクリプト（`scripts/grasppilot/`）: `run_d_arm_rerun.sh`（三本目の `run_d_arm.sh` の写し。契約の識別子・保存先・標的の経路〔目録の q〕・run の名前・腕だけ変えた）、
  `d_finalize_rerun.py`（`d_finalize.py` の写し。`TASK` だけ）、`run_pd_grasparms_rerun.sh`（四本目の台本の写し。`TASK` と正解の腕 `gt` の追加だけ）、`rerun_check_q.py`（目録の q の照合）、
  `rerun_digest.py`（禁止の場所の内容ハッシュの取得と開始時・終了時の比べ）、`rerun_aggregate.py`（集計・検算・test 不使用の確かめ）、`rerun_make_report.py`（REPORT.md を summary.json から作る）。既存のスクリプトと案 B・案 D の学習のコード
  （`grasp_aux_d.py`・`d_model_config.py`・`d_train_config.py`、`pd_grasp*.py`・`grasp_signals.py`・`train_t1b.py`・設定 3 本）は変えていない（`code_sha256` が三本目・四本目・二本目の run と一致）
- 補助損失なしの腕は回し直さない（三本目の `code_sha256` が本契約の案 D の経路と一致し、GPU の使い方も同じ）
- 大きな生成物は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-06-grasp-pilot-d-rerun/`

### 検出塔の回し直し（2026-11-07〜09、andrew。7/20 本で停止）

契約 `T-2026-11-07-dtower-rerun`（exp、status partial）。探索の 12 番（学習率 3.07e-4、max_norm 0.059、S 4.976e-3）と 0 番（1e-4、0.1、S 4.81e-4）を GPU ごとの batch 6 で 5 折り × seed 42・123（20 本）学ぶ契約。**利用者の決定で 7 本目（12 番 seed 123 の折り B）の後に止めた。** 完了は 12 番の 7 本（seed 42 の 5 折りと seed 123 の折り A・B）、0 番は 0 本。残り 13 本は続きの契約で回す。
結果は `experiments/analysis/dtower_rerun/{REPORT.md,summary.json,tables.md,frozen_towers.json,INTERIM.md}`、run の記録は `experiments/baselines/stage1_dtower_rerun/`、記録は `tasks/T-2026-11-07-dtower-rerun/`。

- weight decay は S ÷ (学習率 × 20 × 実測の 1 epoch の歩数) を折りごとに丸めずに使う（歩数 A 802・B 805・C 894・D 851・E 924）。0 番の折り A は 2.998753e-4（学習の前の改訂）
- 結果: 12 番の val mAP は A 0.7196 / 0.7366、B 0.4755 / 0.4897、C・D・E は seed 42 だけで 0.4428・0.5063・0.5226。12 − 0・10 本の平均・5 折りの seed 間の SD は UNKNOWN。折り A の seed 42 は batch の探索の b6（同じ設定と seed）と −0.0188 違った（同点幅 0.0076 の外）。選定は行わない
- **凍結する塔（12 番 seed 42 の 5 本）は揃った。** 経路・sha256・epoch・val は `frozen_towers.json`。checkpoint は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-07-dtower-rerun/runs/<run>/best_ap.pth`。登録は別の契約
- 道具は `experiments/analysis/dtower_rerun/tools/`（実行器 `run_rerun.py`、評価の包み `eval_dump.py`（動画ごとの値と予測を書く）、動画の集合の照合 `check_folds.py`、集計 `summarize.py`、ほかは前例の写し）。**既存のスクリプト・設定・third_party は変えていない**
- 注意: どの注釈ファイルにも `id: 0` の注釈が 1 つあり、pycocotools はそれに一致した検出を誤検出に数える。評価器の値はこの 1 注釈分を含む（全 run と前例に一様）

### 把持塔の出力を工程塔へ渡す新しい二つの形の予備測定: 案 3 把持領域トークン・案 5 遷移の符号化（2026-11-09、bengio）

契約 `T-2026-11-09-grasp-roitoken-transition-pilot`（analysis。**非公式の予備測定。関門の判定と案の採否に使わない**）。対象は**第二回の提案カード第三版の案 3（grasp-phase-roitoken）と案 5（grasp-phase-transition）**。
結果は `experiments/analysis/grasp_roitoken_transition_pilot/REPORT.md`（`tools/make_report.py` が記録から作る）、記録は `tasks/T-2026-11-09-grasp-roitoken-transition-pilot/`、
大きな生成物（工程塔の空間特徴 layer4・layer3 153 GB、枠・トークン・窓の列、界面の重み）は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-09-grasp-roitoken-transition-pilot/`。

- 変更: `scripts/stage2pilot/dp_model.py` に型 `roitoken`（`RoiTokens`）、`dp_train.py` に型 RT・腕 `geo`・`union`・引数 `--rt-dir --rt-layer --rt-content --rt-k` を**足す形**で書いた。
  **渡さなければ従来の経路のまま**（起点の版と GA 旗なし・D1-L1 の identity と試走の全記録が一致することを確かめた）
- 殺し実験（カード #9、線形の層）: **案 5 は殺す条件に当たった**（境界の前後の事象の率の比 0.80・0.83 が並べ替えの null の区間の中、窓の特徴を足した差 −0.010・−0.004）。
  **案 3 は当たらない**（正解の枠の ROI で J +0.029・acc +0.020、G の予測の枠で +0.025・+0.013）。ただし陽性対照（正解の工程を足す）が J +0.016・acc −0.001 と弱い
- 利用者の決定で案 3 だけ掃引した（8 設定 × 7 腕 = 56 本、W1、4 epoch 固定）。TG − T0 は設定で符号が分かれ、6 工程の平均で 3/8 設定が正（−0.017〜+0.019）
- その後、利用者の依頼で案 5 も掃引した（型 TW を同じく足す形で追加、K 64、W1・W2・W3 の 68 本）。W1 の S_W − S_0 は 6 工程の平均 +0.004〜+0.008（4/4 で正）、
  W2・W3 では同じ W の中の差が −0.010〜+0.007 で符号が分かれる。並べ替えの対照は弱い（TW は時点を注意で束ね、順は小さいまま育たない相対時刻の埋め込みからしか入らない）
- 道具は `experiments/analysis/grasp_roitoken_transition_pilot/tools/`。third_party・重ねの BODY・仮想環境は変えていない（要約値の前後一致）

### 工程塔側の把持の界面を収束規則で学んで回し直す予備測定（2026-11-09、bengio）

契約 `T-2026-11-09-grasp-pilot-converge`（analysis。**非公式の予備測定。関門の判定と案の採否に使わない**）。**前の予備（PR 307、4 epoch 固定 = 40 歩）の処方の直し**として、
案 3 RT・案 5 TW・案 A GA の 127 本を収束規則で回し直した。結果は `experiments/analysis/grasp_pilot_converge/REPORT.md`（`tools/make_report.py` が記録から作る）、
記録は `tasks/T-2026-11-09-grasp-pilot-converge/`、界面の重みと記録は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-09-grasp-pilot-converge/`。

- 変更: `scripts/stage2pilot/dp_train.py` に `--converge`（`ConvergeRule`: val の macro Jaccard が 8 epoch 改善しなければ学習率 × 0.1 を一度、さらに 8 epoch で打ち切り、
  上限 120、checkpoint は val の最良）を**足す形**で追加。**渡さなければ従来の経路のまま**（起点の版と、前の予備の RT・TW の run と全記録が一致することを確かめた）
- 結果: **val の最良を選ぶ規則では、W1 の界面は 1〜2 epoch で選ばれ、学ぶほど val が下がった**（最終 − 最良の中央 −0.020）。checkpoint の界面は前の予備より大きくならない run が 79/127。
  案 5 の W1 の S_W − S_0 は前の処方の 4/4 正から 0/4 に変わった。殺し実験の線形の層は、P の train の特徴だけで train が分け切れるため、正則化を変えても陽性対照が J 0.64〜0.68 で働かない
- 道具は `experiments/analysis/grasp_pilot_converge/tools/`。前の予備の材料（空間特徴・トークン・窓の列）は読むだけで作り直していない

### VLM にフレームごとの創と組織の状態と手の動作を選択肢で答えさせ、andrew へ送る（2026-12-07、bengio・ilya・andrew）

契約 `T-2026-12-07-vlm-frame-choice-answers-bengio`（analysis）。公開の重みの Qwen3.8-27B（vLLM 0.34.0、BF16、TP 2、greedy）に、Fold A の train 10,580 枚・val 1,904 枚
（工程注釈のある全フレーム）の一枚ずつについて、創と組織の状態 A1〜A9 と手の動作 H1〜H3 を選択肢の番号だけで答えさせ、動画ごとのファイルを andrew の契約
`T-2026-12-07-reclass1-offline-ptower-folda` の受け取りの場所へ送った。集計は `experiments/analysis/vlm_frame_choice_answers/REPORT.md`、記録は `tasks/T-2026-12-07-vlm-frame-choice-answers-bengio/`。
**答えと出力の原文は repo に置かない**（`/home/ubuntu/slocal2/stage2pilot_store/vlm_frame_choice_answers/`）。

- 結果: 12,484/12,484 枚に答え。andrew へ 14 ファイル（定義・CSV 12・完了の印）を送り sha256 と行数が全件一致。**解析の失敗 2,747 件（22.0%）**、うち 1,895 件は鍵の前後の空白だけの崩れ
- 繰り返し（val 50 枚）: 一致の割合 0.78〜0.80（不一致はすべてどちらかの回の解析の失敗。両方の成功 40 枚の中では 11 問 40/40、A4 39/40）
- 利用者の指示で後半を ilya（13〜15）と andrew（12）でも並行して生成した。この二台は GPU 間の直接転送と vLLM の独自の all-reduce を切らないと止まった（`NCCL_P2P_DISABLE=1`、`VLM_CHOICE_NO_CUSTOM_AR=1`）
- 道具は `experiments/analysis/vlm_frame_choice_answers/tools/`（`answers.py` の `--videos`、`run_stage.sh` の `VLM_CHOICE_REPO`、ほかの台の出力を取り込む `pull_parts.sh`）

### 収束規則の run の途中の epoch の値の取り出しと、固定の長さの run との並べ（2026-11-25、andrew）

契約 `T-2026-11-22-conv-epoch-history-extract`（analysis。**非公式の記録の分析。関門の判定と設計の判断に使わない**）。グラフの予備（GR）と IRN・HiCE・HTT の予備を
収束規則で回した 344 本の `logs/history.json` から epoch ごとの val の 7 工程の Jaccard と frame accuracy を取り出し、graph-t2p-match が固定の長さで回した
グラフの型 147 本・T→P 36 本の 4・8・12・16 epoch 目と並べた。**GPU・学習・評価・推論は使っていない。**
結果は `experiments/analysis/conv_epoch_history_extract/REPORT.md`・`epochs.csv`（`tools/ceh.py` が記録から作る）、記録は `tasks/T-2026-11-22-conv-epoch-history-extract/`。

- 一致の確かめ: config で作った 72 組の対で、4・8 epoch 目の値が 72/72 ちょうど同じ。12・16 epoch 目は学習率を下げる前の対だけが同じ（下げた後は 0/10・2/23）
- 4・8 epoch 目は 344 本すべて学習率を下げる前。12 epoch 目 80 本、16 epoch 目 145 本が下げた後
- 6 工程・工程別・動画ごとの値と、入れ替えの腕との差（グラフ以外の型）は epoch ごとの記録に無く作っていない
- 読んだ記録（3,188 ファイル）の hash は開始時と終了時で一致。既存の道具・記録・仮想環境は変えていない

### 工程塔へ渡す腕を、時間ヘッドを凍結して界面だけ学ぶ形（W1）で測り直す（2026-12-08、bengio。取り下げの後に回した）

契約 `T-2026-12-08-remeasure-w1-arms-bengio`（analysis。val の値だけ。test は読まない）。**実行の途中で起票者に取り下げられていた**（代わりは
`T-2026-12-08-offline-redo-aux-arms-bengio`）。取り下げを知らずに最後まで回し、利用者の選択で報告まで出した。前の契約の offline の時間ヘッド（TO）を bengio で学び直し、
凍結したまま界面だけを学ぶ範囲（W1）で、VLM（D2）・検出塔（D3-L2）・手と把持のグラフ（一段・二段）・全部の腕を、学習前（epoch 0）を候補に入れて比べた。
結果は `experiments/analysis/remeasure_w1_arms_bengio/REPORT.md`（`tools/summarize.py` が記録から書く）、記録は `tasks/T-2026-12-08-remeasure-w1-arms-bengio/`、
run の証拠は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/remeasure_w1_arms_bengio/runs/`。

- 変更: `src/`・`scripts/` は変えていない。道具は `experiments/analysis/remeasure_w1_arms_bengio/tools/`（前の契約の道具を読み、置き場と task_id だけ差し替える）。
  `run_plan.py` は上限 60 分の規則（群を始める前に実測の時間から終わりの見込みを出す）で 90 本を回す進行役で、`runs.jsonl` から続きができる
- 結果: bengio の TO 単独は andrew と全桁同じ（0.8520・0.8688・0.8907）。**W1 では界面を学ぶほど val が下がり、ほぼ全ての run で最良が学習前**（TO 単独と同じ値）。
  予測 − 入れ替えは VLM +0.0000、D3-L2 +0.0022、DGH +0.0000 で揺れの幅 0.0190 の中
- VLM の答えを鍵の前後の空白を除いて読み直し、解析の失敗 2,747 → 852（版を分けた別のファイル、repo の外）

### VLM の答えの読み直しと、工程塔へ渡す腕を最初から学ぶ形での測り直し（2026-12-08、andrew。利用者の指示で途中終了）

契約 `T-2026-12-08-remeasure-vlm-reread-joint-arms-folda`（analysis、val の値だけ）。全構成の表は `experiments/analysis/remeasure_vlm_reread_joint_arms_folda/REPORT.md`
（`tools/rr_report.py` が `aggregate.json` から書く）、記録は `tasks/T-2026-12-08-remeasure-vlm-reread-joint-arms-folda/`、run の証拠は版管理の外
`/home/ubuntu/slocal2/stage2pilot_store/remeasure_vlm_reread_joint_arms_folda/`。

- 変更: 道具は全て `experiments/analysis/remeasure_vlm_reread_joint_arms_folda/tools/` に置いた（`src/` は変えていない）。VLM の答えは鍵の前後の空白を除いて原文から読み直した
  （新たに読めた行 1,895、答えの中身の差 0）。工程塔の腕は `rr_joint_train.py --from-scratch` で時間ヘッドと interface を最初から一緒に学ぶ（渡さなければ前の契約の W2 の経路のまま、
  val の確率が全て一致）。再判定 1 は a の格子を 0.05〜1 の 8 値に広げて分類器を学び直した
- 結果: 工程の 17 構成（85 本）は全て TO 単独（0.8705）以下で、予測と入れ替えの差は全て揺れの幅の中。選定は TO 単独。
  再判定 1 は 20 本中 16 本で利用者の指示により終了し、選択は未定。並べても値が変わらないことの確かめは未測定
- 前の契約の置き場・記録・重みと VLM の原文は書き換えていない

### offline の工程塔の推論結果を検出塔へ渡す腕を Fold A の test で読む（2026-12-09〜12、andrew。DIA2027 に向けた測定 2）

契約 `T-2026-12-09-dia-p2t-offline-test-andrew`（analysis。test を読む）。対の契約 `T-2026-12-09-dia-t2p-offline-test-bengio` から工程塔の信号（八工程の softmax）を受け取り、
P2L（W1、界面だけを学ぶ）の腕を andrew で、契約の修正 4 の P1（W2、界面と decoder の最後の層を学ぶ）の腕を両ホストで回した（seed 123 は andrew、42・456 は bengio）。
表は `experiments/analysis/dia_p2t_offline_test/REPORT.md`（W1、`tools/aggregate.py`）と `W2_REPORT.md`（W2、`tools/w2_aggregate.py`）、記録は
`tasks/T-2026-12-09-dia-p2t-offline-test-andrew/`、run の証拠は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/dia_p2t_offline_test/`。

- 変更: `scripts/train_t1b.py` に `--save-trainable-each-epoch`（指定しなければ従来どおり。直す前と試走の値が一致）。道具は出力先の `tools/` に置いた
  （`score.py` は MS-Deform-Attn の CUDA 拡張が読み込めなければ採点しない）
- 結果（test の overall mAP、三つの seed の平均）: W1 は予測（交差適合なし）0.5112 − 塔単独 0.5085 = +0.0027（w 0.0000618 の外）。W2 は予測 − 塔単独 +0.0002 で
  w 0.0011 の中、正解（工程の正解の one-hot）− 塔単独 +0.0048 で外
- W2 の学習は非決定的（同じ設定どうしでも重みが一致しない）。W1 は決定的

### クラスの再判定 1 と offline の工程塔を Fold A でつなぐ（2026-12-07、andrew）

契約 `T-2026-12-07-reclass1-offline-ptower-folda`（analysis。val の値だけ。test は読まない）。検出塔の上位 10 個の枠のクラスを付け直す小さな分類器（再判定 1）と、
因果の制約を外した offline の時間ヘッド（TO）を作り、工程塔へ検出塔の出力・手と把持のグラフ・VLM の答えを W2 で渡す腕を、Fold A の val で比べて構成を選んだ。
結果は `experiments/analysis/reclass1_offline_ptower_folda/REPORT.md`（`tools/report.py` が集計 `aggregate.json` から書く）、記録は `tasks/T-2026-12-07-reclass1-offline-ptower-folda/`、
run の証拠は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda/runs/`。

- 変更: `src/egosurgery/models/heads/tecno_head.py` の TeCNO に `causal`（既定 True。False で畳み込みの参照範囲を両側にする TO、学習対象の数は同じ）。
  `scripts/stage2pilot/dp_model.py` に `MultiReceiver`（D3-L2・グラフ・D2 を同時に受ける）。**どちらも足す形で、既定の経路の出力は変更の前後で差 0.0**
- 選んだ構成（SPEC §9）: 工程塔は **TO 単独**（3 seed の平均 val macro Jaccard 0.8705、TC 単独 0.7364）。W2 で渡す腕はどれも TO 単独を下回る（最高は VLM の空の腕 0.8513）。
  再判定 1 は **R-HC**（持つ手と切り出し。2 seed の平均 val overall mAP 0.7296、付け直さない R0 0.7273、差は検出の揺れの幅 0.0014 の外）。R-all（VLM も足す）は 0.7296 で同点、部品の少ない R-HC
- VLM の答え（別の契約が生成）は 12 本 12,484 フレームで、こちらの集合 11,172 件を全て含む（余分 1,312 件は読まない。利用者の決定）。約 2 割が解析の失敗
- 未収束の印の「最後の一割」は利用者の決定で切り上げ（L = 12 では 11・12 epoch 目）。切り出しの画像モデルを 12 ＋ 3 epoch で確かめ、上回らないので 12 epoch のまま
- 追加の測定（利用者の依頼、選定に使わない）: 確定の工程塔の手順（`stage1_ptower.py` の候補 C、patience 10）のまま時間ヘッドだけを変えて 5 seed。因果・seed 42 は確定の工程塔の記録（0.7762）と全桁一致。macro Jaccard 因果 0.7278 ± 0.0492 → offline 0.8467 ± 0.0254（5/5 seed で上）、edit score 39.6 → 80.9（`tools/ptower_compare.py`、REPORT §10）
- 道具は `experiments/analysis/reclass1_offline_ptower_folda/tools/`（本体の `.venv`）。契約の allow_write に `experiments/phase1/` が無いので、run の実験フォルダは版管理の外に置いた

### 過去の予備測定の腕を offline の工程塔で回し直す（2026-12-08、bengio）

契約 `T-2026-12-08-offline-redo-aux-arms-bengio`（analysis。**非公式の予備測定。関門の判定と設計の判断に使わない**）。過去の phase 側の予備測定 4 群
（把持の要約 GA・VLM の記述・把持と手と術具のグラフ GR・T→P の参照の型）の腕を、受け取り手だけを因果の時間ヘッドから offline の TO42
（`ptower_cmp_002_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed42`）へ替え、元の引数のまま回し直した。全値は `experiments/analysis/offline_redo_aux_arms/REPORT.md`
（`tools/aggregate.py` が val の確率から測り直して作る）、記録は `tasks/T-2026-12-08-offline-redo-aux-arms-bengio/`、run は `experiments/phase1/offredo_*`。

- 変更: `scripts/stage2pilot/dp_train.py` に `--head-ckpt PATH` と `--head-offline`（受け取り手の時間ヘッドの重みと因果の有無を差し替える）。
  **足す形で、引数を付けない既定の道は 4 群の一本ずつで 4 epoch 目の 3 指標が全桁一致**
- 回した: 計画 252 本のうち 231 本（全て完了、29.1 分）。群 2 の D3-L2 の 21 本は材料 `tok_*` が andrew に無く未測定
- 結果（4 epoch 目の 6 工程の群ごとの平均、seed 42 だけ）: W1 の腕は元より +0.033〜+0.039 高いが、TO42 単独との差は −0.008〜+0.004 で受け取り手をほぼ動かさない。
  群 1・2 の主な差は元と同じく全て ±0.015 の中。群 3 の c-noCF − c-S は外が 9/42（元 4/42）で外れた差はほとんど負。
  群 4 の 予測-noCF − 入れ替え は正のまま縮み、12 組のうち 10 組で元より小さい
- 道具は `experiments/analysis/offline_redo_aux_arms/tools/`（本体の `.venv`）。材料と ckpt の写しは版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/offline_redo_aux_arms/`

### DIA 測定 1: offline の工程塔の学び直しと、検出と工程の間の渡し方（2026-12-09〜12、bengio）

契約 `T-2026-12-09-dia-t2p-offline-test-bengio`（analysis。対は andrew の `T-2026-12-09-dia-p2t-offline-test-andrew`）。Fold A、seed 42・123・456。
test は選定の記録を push した後に run ごとに一度だけ採点した。全値は `experiments/analysis/dia_t2p_offline_test/REPORT.md`（`tools/report.py` が記録から書く）、
記録は `tasks/T-2026-12-09-dia-t2p-offline-test-bengio/`（RESULT.md・result.yaml・audit.md）、run と大きい材料は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/dia_t2p_offline_test/`。

- 変更: `scripts/stage2pilot/extract_det_signals.py` に `--allow-test`・`--task-id` を足した（付けなければ従来どおり test を拒む。test では正解の枠を読まない）。
  道具は `experiments/analysis/dia_t2p_offline_test/tools/`。対の契約の採点の道具の写しは `p1_tools/`・`p1_tools_w2/`（中身を変えない。要約値は SOURCE.json）
- 工程塔単独（八工程、offline、L = 50、学習率 ×3）: macro Jaccard の val 0.8480 ± 0.0145、test 0.4474 ± 0.0192
- T→P（検出から工程、4 型 × W1〜W3 × 予測の腕 2、342 run）: 予測の腕が塔単独・空・入れ替えの三つとも test の w（0.0127）を超えて上回った構成は 24 のうち 11
  （交差適合なし 9、あり 2）。D1-L2 W3 の交差適合ありは三つとも −0.0150。10 構成は判定できない（REPORT 2.1 節）
- P1（工程から検出、test の overall mAP、三つの seed の平均）: W1 は 予測 − 塔単独 +0.0013（中）、予測 − 空 +0.0026・予測 − 入れ替え +0.0027（外、w 0.0018）。
  W2（検出塔の末端の block まで。検出側の学習率は空 1/10 倍、ほかは 1/30 倍を val で選んだ）は 予測 − 空 −0.0011・予測 − 入れ替え −0.0006・予測 − 塔単独 +0.0002（中）、
  正解 − 空 +0.0036・正解 − 予測 +0.0047（外、w 0.0011）（REPORT 6・7 節）
- 学習なしの見積もり（契約の修正 3・11・12・13）は `probe/REPORT.md`・`probe2/REPORT.md`
- 読む範囲: 判定の主の規則（動画単位の差と折りのブートストラップ）ではなく、契約の定めた w（seed の揺れ）との比べ。Fold A の test の 3 本（04・05・07）について言える範囲

### 提案側のパイプラインの下流を今の把持塔 G3 と手の塔 H4 の信号で通す（2026-12-15、bengio）

契約 `T-2026-12-15-grasp-hand-pipeline-a-bengio`（analysis。**非公式。val の値だけで、test は読まない。採否は決めない**）。手と術具の対応づけ（持つ手の 3 値）、
再判定 1（持つ手を入力に足す R-Ha・持つ手ごとの事前の偏りを logit に足す R-Hb・両方の R-Hab と、それぞれの持つ手の入れ替え）、
工程塔（offline の時間ヘッド TO）への界面（T1〜T4・M1〜M4・S1・S2・G・ALL × W2・全体）を Fold A の val で一度通した。
結果は `experiments/analysis/grasp_hand_pipeline_a/REPORT.md`（`tools/report.py` が集計 `aggregate.json` から書く）、記録は `tasks/T-2026-12-15-grasp-hand-pipeline-a-bengio/`、
run と信号と写した材料は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_pipeline_a/`（run 569 本、失敗 0）。

- 変更: `scripts/stage2pilot/dp_model.py` の `MultiReceiver` に `extra_types`（既定 False。True で concat と logit_corr も束ねる。ALL の群に使う）。
  **足す形で、既定の経路（時間ヘッド TC・TO、D1-L1・D2・D3-L2・LC・GR、W2、MultiReceiver）の val の確率とロジットは変更の前後で差 0.0**
- 再判定 1（2 seed の平均 val overall mAP、群を未収束の印で 100 epoch に回し直した）: R-E 0.7295・R-Ha 0.7289・R-Hb 0.7289・R-Hab 0.7286・R-Has 0.7275・R-Hbs 0.7277、R0 0.7273。
  持つ手を足した条件はどれも R-E より低く（−0.0006〜−0.0009、検出の物差し w 0.00027 の外）、入れ替えよりは高い（R-Ha − R-Has +0.0014、R-Hb − R-Hbs +0.0012）。
  6 章の規則で工程塔へ渡す点数は **R-E**。選んだ a は全 run で格子の下限 0.125
- 工程塔（3 seed の平均 val macro Jaccard、物差し w 0.0237）: TO 単独 0.8705（12-07 の andrew と 3 seed とも全桁一致）。W2 の構成は全て TO 単独より低い（最高 T1 予測(D0) 0.8537）。
  全体の学習範囲でも TO 単独を w より大きく上回る構成は無い（最高 M4 持つ手だけ入れ替え 0.8739、+0.0034）。ALL の組は W2 T3M2・全体 T1M2、予測 − 空は W2 +0.0278・全体 −0.0005
- 予測（SPEC §8）は 5 件中 3 件当たり（1 と 4 が外れ）。W2 の多くの腕は ×1/3・最良 epoch 1 で、確率は違っても argmax が同じで値が全桁で同じになる
- 道具は `experiments/analysis/grasp_hand_pipeline_a/tools/`（本体の `.venv`。12-07 の道具を import して使い、変えない）。信号の置き場は環境変数 `GHP_SIGNALS` で替えられる

### 手の塔と把持塔を検出塔の 15 クラスに合わせて作り直す（2026-12-15〜16、andrew）

契約 `T-2026-12-15-grasp-hand-towers-rebuild-tool15`（analysis。Fold A の val の値だけ。test は通さない）。把持塔の教師を検出塔の 15 クラスの術具に絞り込み（BiClamp・Suture・15 クラス以外・種類なしを除く）、
手と術具の境界を 1 クラスとして足した。手の塔 H4x（Swin-L、大きさの変更と切り取り・色の augmentation）、把持塔の baseline の構成 G3b（今の G3 の設定のまま、絞り込んだ教師）、
すべて足した構成 G3x（Swin-L、augmentation、H4x の自分の手の 2 channel を入力に足す、境界の出力）を学び、信号（mask を含む）と持つ手の一致を測った。
全値は `experiments/analysis/grasp_hand_towers_tool15/REPORT.md`（`tools/ght15_report.py` が記録から作る）、検査の記録は同じ場所の `records/`、
記録は `tasks/T-2026-12-15-grasp-hand-towers-rebuild-tool15/`、run は `experiments/phase1/ght15_*`、教師・重み・信号は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_towers_tool15/`。

- 変更: 道具は `experiments/analysis/grasp_hand_towers_tool15/tools/` に足した（`ght15_tower.py` 塔の学習・評価・推論・反転と零初期化の検査、`ght15_teacher.py` 教師の絞り込みと境界、
  `ght15_holder.py` 持つ手の一致、`ght15_checks.py` 測り直し・信号の目録・test の検査、`ght15_report.py` REPORT、`run_lane.sh`・`chain_lane.sh`・`jobs.sh` GPU ごとの順番）。
  `scripts/grasppilot/` の既存の道具（ghg_tower・g_train など）は読むだけで変えていない（本契約の道具が今の G3 と今の H4 の val の記録を全桁で再現）
- 塔（val の mask mAP、seed 42）: H4x 0.6778（今の H4 0.6045）、G3b 0.5819、G3x 0.6372（境界 AP 0.1296）。参考の今の G3 は 0.5737（教師が違う）。
  交差適合の半分: H4x H1 0.6870・H2 0.6070、G3x H1 0.5573・H2 0.6036。7 本とも収束規則（patience 4）で止まった
- 持つ手の一致の最大（val、検出塔の上位 10 の bounding box 15,140 個）: 今の G3 0.7970、G3b 0.7782、G3x 0.8061
- 学習後の G3x で手の channel を 0 にすると val が 0.6372 → 0.6228 に下がる。境界の r は 4 画素
- Swin-L の重み（panoptic、sha256 82f8d28d…）は metafile の配布元から版管理の外へ取得した。third_party・注釈・既存の run・今の塔の重みと信号・仮想環境は変えていない（要約値の前後一致）

### 手の bounding box の誤りの内訳と、bounding box を SAM 3 に渡したときの mask（2026-12-18、andrew）

契約 `T-2026-12-18-hand-box-errors-sam3-box-prompt`（analysis、学習なし。Fold A の val の値だけ。test は通さない）。手の塔 H4x の予測を bounding box として見たときの誤りの内訳、2 種類の手の正解（hand_seg と hand4）のクラスの一致、
学習していない SAM 3 に bounding box を渡したときの手と持たれた術具の mask を測った。全値は `experiments/analysis/hand_box_sam3_probe/REPORT.md`（`tools/hbs_report.py` が記録から作る）、
記録は同じ場所の `records/` と `tasks/T-2026-12-18-hand-box-errors-sam3-box-prompt/`、コード・重み・返った mask は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/hand_box_sam3_probe/`。

- 変更: 道具を `experiments/analysis/hand_box_sam3_probe/tools/` に足した（`hbs_boxes.py` 評価・誤りの内訳・2 種類の正解、`hbs_prompts.py` 渡す bounding box、`hbs_sam.py`・`sam_env.sh` SAM 3 の推論、
  `hbs_measure.py` 返った mask の測定、`hbs_report.py` REPORT、`hbs_final.py`・`hbs_hash.py`・`hbs_hand4check.py` 検査）。SAM 3 用の仮想環境 `.venv-sam3` を新しく作った（git と同期の対象外）。既存の道具と仮想環境は変えていない
- H4x の bounding box の AP: 4 クラス 0.6545、左右をまとめる 0.7051、自他をまとめる 0.7029、手だけ 0.7475。F1 最大の閾値で、正解の手の 0.833 が位置もクラスも合い、0.056 が左右だけ違い、0.064 が見つからない
- SAM 3 に渡した mask の IoU の中央値: 正解の bounding box 0.9616、hand4 の bounding box 0.9588、IoU 0.7 までずらすと 0.8095。同じ予測の集合の mask AP は手が H4x 0.6549 対 SAM 3 0.6337、術具が G3x 0.6324 対 SAM 3 0.6013
- **注意**: `data/annotations/egosurgery_tool_hand/instances_{train,test}.json` の手は別のフレームに付いている（train は `03_2_0538` から後ろ。併合が画像の番号で対応づけていたため。val はずれない）。
  直した版は同じフォルダの `instances_{train,val,test}_handfix.json`、手だけなら `train.json`。この手を使った過去の成果の一覧は `experiments/analysis/hand_detector_prep/REPORT.md`（下の項）

### 術具と手を合わせた注釈のずれの修正と、手を検出するモデルの実験の前の調査（2026-12-18、andrew）

契約 `T-2026-12-18-hand-merge-fix-and-detector-prep`（impl、学習なし。モデルごとの反復 200 回の試走だけ GPU 1 枚）。全部の表は `experiments/analysis/hand_detector_prep/REPORT.md`（`tools/hdp_report.py` が記録から作る）、
記録は同じ場所の `records/` と `tasks/T-2026-12-18-hand-merge-fix-and-detector-prep/`、コード・重み・試走の出力は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/hand_detector_prep/`。

- 変更: `scripts/build_tool_hand_coco.py` が、手の画像を術具の画像に**ファイル名で**対応づける（前は画像の番号）。対応づかない画像か重複する名前が在れば何も書かずに止まる。出力の名前は `instances_{split}_handfix.json` で、既存のファイルには書き出せない。
  試験 `tests/test_build_tool_hand_coco.py`（直す前の版では落ちる）。ずれたファイルを読む道具と設定 17 個に、2 行の注意を足した（動作は変えていない）
- 直した注釈: `data/annotations/egosurgery_tool_hand/instances_{train,val,test}_handfix.json`。手は手だけの注釈と全行で一致（27,726・4,918・13,676 行）。既存のファイルは残した
- **使ってはいけないもの**: 同じフォルダの `instances_train.json`・`instances_test.json`、退避先の hand4、`data/processed/oracle_handfeature` の train。過去の測定（手の特徴の 18 run、2026-05 の 19 クラスの 3 run など）はやり直していない
- 動画 16〜22 の手・把持・術具の注釈は、`data/`・保存先・repo のどこにも見つからなかった。extra のうち train の動画は手の mask 2,986 フレーム・7,897 個で、人が描いた手の bounding box も同じフレームに在る（`data/raw/OpenSurgery_Dataset/` の `00_master_annotations/annotations_raw/`）
- 手を検出する 4 つのモデル（RF-DETR・D-FINE・Relation-DETR・DINO）は andrew で試走が回った。RF-DETR は新しい `.venv-rfdetr`、D-FINE は新しい `.venv-dfine`（どちらも `LD_LIBRARY_PATH` を外して起動する）、残る 2 つは既存の環境。
  **4 つとも、標準の左右反転は左右の label を入れ替えない。** 入れ替える変換は `tools/hdp_flip.py` に在る

### 検出塔のクラス別の誤りの分解と、直した場合の上限の目安（2026-11-22、andrew）

契約 `T-2026-11-22-dtower-class-error-breakdown`（analysis。**非公式の記述。関門の判定と設計の判断に使わない**）。凍結した検出塔（T-2026-11-07-dtower-rerun の
12 番・seed 42、Fold A〜E）と前回までの予備測定の検出塔（D*-COCO・seed 42、Fold A）の**保存済みの val の予測だけ**を読み、GT の側の分解（正解・取り違え・
位置のずれ・見落とし。読み 2 通り）、取り違えの相手、予測の側の分解（当たり・重複・取り違え・位置のずれ・背景・その他）、クラス別の AP・AP50・AP75、
五つの直し方（重複・クラス・枠・在否・工程で在り得ないクラス）の AP の差、Fold・動画ごとの表を出した。**GPU・学習・推論は使っていない。**
結果は `experiments/analysis/dtower_class_error_breakdown/REPORT.md`・`csv/`（`tools/make_report.py` が記録から作る）、記録は `tasks/T-2026-11-22-dtower-class-error-breakdown/`。

- 道具は `experiments/analysis/dtower_class_error_breakdown/tools/`（本体の `.venv`、numpy と pycocotools だけ）。既存の道具・材料・注釈・仮想環境は変えていない
- 再現: 6 対象とも overall mAP・signature class・negative control・クラス別 AP が記録と小数第 4 位で一致（塔 1 は差 0.0）
- 読み 1（IoU 最大の予測）と読み 2（同じクラスを優先）で取り違えの件数が大きく違う（例: 塔 1 Fold A の Forceps 49 → 22）。同じ枠が別のクラスで並ぶ GT が全対象で 3,000 件を超える
- (e) の工程の正解は `data/processed/phase_manifest`（前回の正解の腕と同じ出所）。Fold B〜E は利用者の判断（2026-11-22）で test.json も開き、各 Fold の test の動画の項目は使っていない

### 把持・手・術具の予測を三つの渡し方（IRN・HiCE・HTT）で工程塔へ渡す予備測定（2026-11-21、andrew）

契約 `T-2026-11-21-grasp-hand-irn-hice-htt-pilot`（analysis。**非公式の予備測定。関門の判定と設計の判断に使わない**）。前回のグラフの予備と同じ送り手の予測
（検出塔・把持塔 G3・手の塔 H4 から作った術具・自分の手のトークンと持ち手の特徴。前回の組み立ての配列をそのまま読む）を、先行研究の三つの渡し方
（IRN = 手が問い合わせ・術具が鍵、HiCE = フレームの特徴が問い合わせ・手が鍵、HTT = フレームごとの一つのトークン）で工程塔の時間ヘッドの入力へ足し、
8 腕 × 4 設定 × W1〜W3 を収束規則で回した（248 本と回し直し 2 本。塔は学ばない）。
結果は `experiments/analysis/grasp_hand_irn_hice_htt_pilot/REPORT.md` と `diffs.csv`（`tools/make_report.py` が記録から作る）、記録は `tasks/T-2026-11-21-grasp-hand-irn-hice-htt-pilot/`、
界面の重み・確かめの出力は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_irn_hice_htt/`。

- 変更: `scripts/stage2pilot/dp_model.py` に `IRNIface`・`HiCEIface`・`HTTIface`（と共通の `masked_attention`・`CrossAttention`）、`dp_train.py` に型 `IRN`・`HiCE`・`HTT`
  （入力・腕・引数は GR と同じ `--gr-dir`・`--gr-N`・`--gr-L`）を**足す形**で書いた。**渡さなければ従来の経路のまま**（前回のグラフの run 1 本と T→P の run 1 本の回し直しで記録と完全に一致）
- 三つの型とも零初期化の線形層で r_t を足す。値と注意の出力の射影は bias なし（学ぶ定数を値に入れない）。学習前の出力は 288 組み合わせで塔単独と一致
- DGH − A0（6 工程、最良の回）は W1 で 3 型とも 4 設定すべて ±0.015 の中、W2 で HiCE +0.0230〜+0.0316・HTT +0.0072〜+0.0276・IRN +0.0117〜+0.0148。
  各型の A0 はグラフの型の A0 と val の確率まで一致。IRN は手のトークンの効きがごく小さい（W1 の D と DH の確率の差 7.4e-6）
- 道具は `experiments/analysis/grasp_hand_irn_hice_htt_pilot/tools/`。前回の材料・run・third_party・注釈・仮想環境は変えていない（開始時の一覧 246,201 件と一致）

### 把持と手のグラフを T→P と同じ条件で回し直す予備測定（2026-11-21、andrew）

契約 `T-2026-11-21-grasp-hand-graph-t2p-match`（analysis。**非公式の予備測定。関門の判定と設計の判断に使わない**）。前回のグラフの腕（型 GR）を、
検出塔から工程塔へ渡す型（T→P = D1-L1・D1-L2・D2・D3-L2）と同じ条件（4 epoch の固定、交差適合なし noCF・あり CF・入れ替え S、同じホスト）で回し直し、
T→P の空・予測-noCF・入れ替えも andrew で W1〜W3 回し直して並べた（189 本、塔は学ばない）。
結果は `experiments/analysis/grasp_hand_graph_t2p/REPORT.md` と `diffs.csv`（`tools/make_report.py` が記録から作る）、記録は `tasks/T-2026-11-21-grasp-hand-graph-t2p-match/`、
グラフの材料・界面の重み・確かめの出力は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_graph_t2p/`。

- 変更: `scripts/stage2pilot/dp_train.py` に GR の腕 D・DG・DH・DGH・DGH-U の `-noCF`・`-CF`・`-S` と、引数 `--record-epochs`（`--fixed-epochs` と組。epoch ごとの val の確率・値・
  零初期化の層の大きさ・optimizer の群を保存）を**足す形**で書いた。**渡さなければ従来の経路のまま**（前回のグラフの run 1 本と T→P の run 1 本の回し直しで記録と完全に一致）
- 材料: noCF と入れ替えのグラフは前回の信号から組んだ（CF の 5 腕と DGH-noCF は前回とビットまで一致）。入れ替えは T→P の対応表（seed 42）をそのまま使った
- 主（4 epoch 目）の c-noCF − c-S（6 工程）は W1 で 14 組とも ±0.015 の中、W2 で 1 組・W3 で 3 組が外。T→P の予測-noCF − 入れ替えは D1-L2 +0.0371〜+0.0852・D3-L2 +0.0200〜+0.0665（3 W）。
  T→P の回し直しは 36/36 で前回（W1 andrew・W2/W3 bengio）と val の確率まで一致。続けた run の 4 epoch 目は 4 epoch で止めた run と 6/6 で一致
- 道具は `experiments/analysis/grasp_hand_graph_t2p/tools/`。前回の材料・run・third_party・注釈・仮想環境は変えていない（開始時の一覧 241,412 件と一致）

### 把持と手のグラフを工程塔へ渡す予備測定（2026-11-20、andrew）

契約 `T-2026-11-20-grasp-hand-graph-pilot`（analysis。**非公式の予備測定。関門の判定と設計の判断に使わない**）。把持塔を器具 3 クラスの G3 に組み直し、
自分の手を含む 4 クラスの手の塔 H4 と、同じホストの 5 クラスの対照 G5r を学んだ（Mask2Former R50、COCO の重みから、塔 7 本）。検出塔・G3・H4 の予測から
フレームごとの術具と自分の手のグラフ（辺は左・右・両手の 3 種）を作り、零初期化の界面（型 GR）で工程塔の時間ヘッドの入力へ足して、8 腕 × 4 設定 × W1・W2・W3 の 96 本を収束規則で回した。
結果は `experiments/analysis/grasp_hand_graph_pilot/REPORT.md`（`tools/make_report.py` が記録から作る）、信号とグラフの目録は同じ場所の `signals_manifest.json`、
記録は `tasks/T-2026-11-20-grasp-hand-graph-pilot/`、塔の重み・信号・グラフ・界面の重みは版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_graph/`。

- 変更: `scripts/grasppilot/ghg_tower.py`（三種の塔の注釈・反転・学習・推論）と `ghg_graph.py`（グラフの材料と組み立て）を新しく足した。
  `scripts/stage2pilot/dp_model.py` に型 `graph`（`ToolHandGraph`）、`dp_train.py` に型 GR・腕 D・DG・DH・DGH・DGH-U・DGH-noCF・DGH-GT・引数 `--gr-dir --gr-N --gr-L --ckpt-dir --save-last-probs` を**足す形**で書いた。
  **渡さなければ従来の経路のまま**（前回の run `stage2pilot_dp_009` の回し直しと、W3・収束規則の起点の版との比べで全記録一致）
- 塔: val の mask mAP は G3 0.5737（器具 3 クラス）、H4 0.6045、G5r 0.6560（5 クラス。器具 3 クラスの平均 0.5907）。学習後の反転で左右のクラスが入れ替わる
- 腕: 学習前の出力は 96 組み合わせで塔単独と一致。同じ W・同じ設定の中の差は 96 個のうち 66 個が 6 工程の平均で ±0.015 の中。DGH-GT − A0 は W1 +0.019〜+0.024、
  W2 +0.075〜+0.080、W3 +0.011〜+0.023。辺の無い腕（A0・D・DG・DH）は L1 と L2 で val の確率まで一致した
- 道具は `experiments/analysis/grasp_hand_graph_pilot/tools/`。third_party・注釈・前回の材料・仮想環境は変えていない（要約値の前後一致）
### 工程から検出の W3 を受け取り手の学習率 1e-5 で回し直す予備測定（2026-11-09〜10、andrew）

契約 `T-2026-11-09-stage2-pd-w3-lowlr-andrew`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。
結果は `experiments/analysis/stage2_pd_w3_lowlr_andrew/REPORT.md`、run の記録は `experiments/phase1/w3lra_pd_*`、記録は `tasks/T-2026-11-09-stage2-pd-w3-lowlr-andrew/`。

- 前回の W3（P1・P2L・P3 は bengio、DX は andrew。受け取り手 1e-4）と同じ処方で、**受け取り手の学習率だけ 1e-5**（比 0.1 の群は 1e-6、界面 5e-4 のまま）にして、4 型 × 空・予測-noCF・正解・入れ替えの 16 本を andrew で回した
- 道具は `experiments/analysis/stage2_pd_w3_lowlr_andrew/tools/`
  - 起動 `run_w3lra.sh`（前回の andrew の台本の写し。`--lr 1e-5 --film-lr 5e-4` を明示して渡す）
  - 群の学習率の記録の包み `w3lra_lrwrap.py`（`train_t1b.py` を変えずに optimizer の群の学習率を `lr_groups.json` に書く）
  - 後処理・恒等性・材料・腕・集合の照合（`w3lra_finalize.py`、`w3lra_identity.py`、`w3lra_material.py`、`w3lra_armcheck.py`、`w3lra_scopes.py`）
  - 集計 `w3lra_aggregate.py`、表 `w3lra_report.py`
  - **既存のスクリプト・設定・third_party は変えていない**（`train_t1b.py` の `--lr` の既定 1e-4 もそのまま）
- 大きな生成物（重み、試走、W&B の offline の記録）は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-11-09-stage2-pd-w3-lowlr-andrew/`
- 結果（非公式。1 折り・val 2 動画・seed 1 つの 1 本ずつの差。overall / 標的群）
  - 空の腕の Δ塔 は 4 型とも前回より零に近い: P1 −0.0578 → −0.0135、P2L −0.0372 → −0.0112、P3 −0.0292 → −0.0082、DX −0.0327 → −0.0025（overall）
  - 正解の腕の Δ空: P1 +0.0125 / +0.0301、P2L +0.0077 / +0.0187、P3 −0.0005 / +0.0010、DX −0.0018 / −0.0012
  - 予測-noCF の Δ入替: P1 +0.0024、P2L +0.0036、P3 −0.0011、DX −0.0002（overall）
  - 事前登録の予測は 1・2 が当たり、3 は外れ（P3 の正解の Δ空 が負のまま）
  - P1 は 4 腕とも epoch 3 → 4 で overall が約 0.01 下がった（学習率は一定。理由は未測定）
  - G1・G2 pass、16 本すべて完了（学習 15.7 時間）

### 契約の開始で利用者に問う箇所を減らす: 汚れの自動処理・GPU の待ち・排他確保の常駐（2026-12-08〜09、andrew）

契約 `T-2026-12-08-task-start-defaults-gpu-hold`（impl。GPU は確認の数分だけ）。記録は `tasks/T-2026-12-08-task-start-defaults-gpu-hold/`。

- **汚れの自動処理**（`make task-start TASK=<id> AUTO=1`、分類器の `--auto`）
  - phase0 に無い未追跡は聞かずに `.git/info/exclude` へ足す（親フォルダ単位。phase0 の経路と `tasks/<id>/` を範囲に含めない）
  - 禁止領域の外の追跡下の変更は聞かずに `git stash` で退避する
  - 禁止領域の下の追跡下の変更と、phase0 に在り中身が違うものは従来どおり止める（一件でもあれば自動の処理をしない）
  - 足した後に分類をやり直して効いたことを確かめる。取り込みの後に契約の出力先と重なれば、巻き戻して止める
  - 失敗したときは、無視の一覧・退避・作業ツリー・分岐・目印を実行前へ戻す
  - `AUTO` を付けなければ従来と同じ。既存の試験は変えていない
- **GPU の待ち**（`make gpu-acquire TASK=<id>`、`scripts/gpu_hold.py acquire`）
  - 契約が使う枚数（`plan.resources.gpu`）が空くまで聞かずに待つ。上限は無く、一定の間隔で一行の状態を出す
  - 埋まりの判定: 記録した常駐と本契約を除く計算のプロセスがあるか、説明できない使用（`memory.used − 和`）が
    `configs/gpu_hold.yaml` の `outside_use_mib`（64 MiB）を超えるか。使用率は見ない
  - 空いたら選んだ GPU の記録した常駐だけを止め、待った時間と埋めていたものを audit に追記する。**ほかのプロセスは止めない**
  - preflight の P11 は同じ判定に合わせた（必要な枚数の GPU に埋まりも常駐も無ければ PASS。nvidia-smi の失敗の FAIL は従来どおり）
- **排他確保の常駐**（`make gpu-hold-start / gpu-hold-stop / gpu-hold-status`、`GPUS=<番号,…>` で絞れる）
  - 対象は andrew と bengio（`configs/gpu_hold.yaml` の `hosts`。論理名で見分ける）。ほかのホストでは何もしない
  - GPU ごとにメモリだけを確保して眠る（予備 1024 MiB。andrew の A6000 で 47231 MiB）
  - 記録は `~/.cache/m2-gpu-hold/<論理名>.json`（PID・実体・引数・起動時刻・boot_id）
  - 止めるのは記録と実体が一致するものだけで、止めた後に解放を確かめる
  - 重ねて起動しない。ほかのプロセスが居る GPU には起動しない
- **task スキル**: 問う箇所を利用者の決定（§2.5）の 7 行に揃えた
  - 外したもの: 汚れの三択の大半、GPU、L2 の WARN、測り直しの了承、実行前の目印、退避を戻すか
  - 「4. L3 プリフライト」の前に `make gpu-acquire` を呼ぶ
  - 「8. 終える」で task-release の後に `make gpu-hold-start` を呼び、最後の応答に自動で処理したことを一行ずつ書く
  - `context/env-facts.md` の GPU0 の行を §2.1 の規則を指す文に替え、andrew の実測（空きの 16 MiB、閾値、確保量、記録の置き場）を足した
- 試験: `tests/test_task_start_auto.py`（19 件）、`tests/test_gpu_hold.py`（20 件。nvidia-smi と常駐を差し替える）
  - 本物の GPU（andrew の GPU0）で、次のことと、終わった後の GPU が開始時と同じであることを確かめた
    - 常駐は埋まりに数えない
    - 記録の無いプロセスで待ちに入り、常駐の停止では止められない
    - 起動時刻を偽った記録では止めない

### 手の mask の作り方の比較（2026-12-19、andrew と bengio）

契約 `T-2026-12-18-hand-mask-methods-two-hosts`（analysis。Fold A の val の値だけ、seed 42 を 1 つ。test は通さない）。手の mask を出す 8 通りの作り方を、今の手の塔（H4x_all、mask AP 0.6778）と同じ採点で比べた。
全部の表は `experiments/analysis/hand_mask_methods/REPORT.md`（`tools/hmm_report.py` が記録から作る）、記録は同じ場所の `records/` と `tasks/T-2026-12-18-hand-mask-methods-two-hosts/`、重み・予測・学習の記録は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/hand_mask_methods/`（2 台とも同じ名前）。

- 変更: 道具を `experiments/analysis/hand_mask_methods/tools/` に足した（`hmm_tower.py`・`hmm_backbones.py` DINOv3 を backbone にした Mask2Former、`hmm_d2.py` Mask DINO と Mask R-CNN、`hmm_det.py`・`hmm_cls.py` 手の検出と左右・自他を決める部分、
  `hmm_sam.py`・`hmm_s1.py` SAM 3 の推論と fine-tune、`hmm_eval.py` 同じ採点、`hmm_queue.py`・`hmm_launch.sh` 2 台の GPU への割り当て、`hmm_finish.sh` 集計）。新しい仮想環境は `.venv-d2` と `.venv-sam3tr`（2 台。git と同期の対象外）。既存の道具と仮想環境は変えていない
- 手の mask の AP: 今の手の塔 0.6778、C-1（同じ構成を extra 込みで学習し直し）0.6549、**C-2（DINOv3 ConvNeXt-L）0.7396**、C-3（Mask DINO）0.6887、C-4（Mask R-CNN）0.6295、C-5（DINOv3 ViT-L）0.7232、D-1（手の検出 → SAM 3、学習なし）最高 0.6472、D-2（同、fine-tune あり）最高 0.6829、S-1（SAM 3 を 4 クラスに fine-tune、2 epoch）0.6090
- 手の検出の bounding box の AP（4 クラス）: D-FINE X 0.6388、RF-DETR L 0.6207。「手」の 1 クラスだけを検出して左右と自他を後から付けると 0.468〜0.493 に下がる
- 読み方: 0.02 より小さい差は順位として読まない。DINOv3 の 2 つ（C-2・C-5）が今の塔を 0.02 以上超えたが、val で epoch を選んだ seed 1 つの値（C-2 は最良の epoch だけが前後より 0.04 高い）なので、seed を増やして確かめるまで使う塔を替えない。D と S-1 は、正解の mask も SAM で作られているので高めに出やすい可能性がある

### 把持塔を良くする方法の比較（2026-12-25、andrew・bengio・hinton）

契約 `T-2026-12-20-hand-seeds-grasp-tower-methods`（analysis。Fold A の val の値だけ。test は通さない）。把持塔（自分の手が持つ術具の mask）を DINOv3 ConvNeXt-L の Mask2Former で作り直し、手の情報の渡し方と足す部品を比べた。
途中で利用者が方針を変え、「両手」のクラスを使わない左手・右手の 2 クラスにした。status は partial（手の塔の seed 43・44、3 クラスの base の seed、G-3・G-13 は回していない）。
全部の表は `experiments/analysis/grasp_tower_methods/REPORT.md`、記録は同じ場所の `records/` と `tasks/T-2026-12-20-hand-seeds-grasp-tower-methods/`、重み・予測は版管理の外 `/home/ubuntu/slocal2/stage2pilot_store/grasp_tower_methods/`。

- 変更: 道具を `experiments/analysis/grasp_tower_methods/tools/` に足した（`gtm_model.py`・`gtm_tower.py` 部品と学習、`gtm_ddp.py` 1 本を GPU 2〜3 枚に分ける、`gtm_lr.py`・`gtm_pre.py` 2 クラスと事前学習の教師、`avg_ckpt.py` 重みの平均、`gtm_final.py` 報告の表と検査）。
  切り替えは環境変数 `GTM_LABELS=lr`（2 クラス）・`pre`（見えている術具すべて）、`GTM_INIT`・`GTM_LR_SCALE`・`GTM_MAX_EPOCHS`（続きからの学習）。既存の道具・仮想環境・データは変えていない
- 2 クラスの値（seed 42・43・44）: base 0.6713・0.6561・0.6387、重みの平均 0.6815・0.6717・0.6578、学習率を下げる仕上げまで 0.6867・0.6807・0.6742（平均 0.6805）。同じ採点の今の把持塔は 0.6622（seed 1 つ、重みの平均も仕上げもなし）
- 読み方: 部品と入力の変更（G-1・G-2・G-7・G-8・G-10・G-11・G-12）に、効果と読めたものは無い。正解の手の mask を渡しても上がらない。重みの平均と仕上げは 3 つの seed すべてで上がったが、上がり幅は seed 間の標準偏差の約 1 倍
