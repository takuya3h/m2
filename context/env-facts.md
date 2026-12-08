# 環境の実測（2026-08-25）

**起票時に必要な行だけを引く。SPEC へ全文を写さない。**
**ホスト固有値を別ホストの契約へ定数として持ち込まない。**

## 到達性と構成

- **旧記述（2026-08-25）:** 「**直接接続は不可能。** 待ち受けを立てて外から叩いても中まで届かない」
- 外側の転送は **`50072` から内側の `22` だけ**
- **旧記述の帰結:** 「よって**中継が要る。星型。単純化の余地はない**」
- 上の二つの断定の元の測定経路（どのホストからどのホストへ外から叩いたか）は記録から特定できない。
  `T-2026-08-22-philip-hub-foundation/audit.md` Step 6 と `T-2026-08-24-syncthing-config-survey/audit.md:887-933` は
  philip 内部の局所観測であり、SSH の待受は 22、容器内部に 50072 の待受は無い。後者は外部からの到達性を UNKNOWN としており、全経路の直接接続の可否を測った記録ではない
- **別の経路の実測（2026-10-17）:** andrew から efros（192.168.196.227:50072）へ、中継なしで ssh が直接届いた。
  出所: `tasks/T-2026-10-17-tower-reselect-prereq/audit.md:150-156` と同契約 RESULT §5。
  到達性は経路ごとに実測の記録を引く。本記述の訂正のための新しい接続は行っていない
- 中心は **philip**（`192.168.196.150`）。参加する 6 台は philip / lecun / bengio / andrew / ilya / **efros**
- **efros は復旧した**（2026-09-17 実測）。**基盤のみで、中心への登録は後続の契約**。**he は未確認**
- **dlsta が七台目として加わる見込み**（2026-09-20 実測）。**基盤のみで、中心への登録・中継・起動は後続の契約**。住所は `192.168.196.54`（`scripts/sync/hosts/` の記載）だが、**容器の内側からは `172.17.0.12` しか見えず照合できない**
  - **↑ 旧記述（2026-10-21 実測で食い違い。`T-2026-10-19-dlsta-tower-feasibility`）:** dlsta では `syncthing serve`（2 件）と `keeper.sh` が動き、Syncthing の folder に `~/local/m2` を含む 6 件がある。philip への常駐の中継 `ssh -N -L 22001:127.0.0.1:22000 -p 50072 … ubuntu@192.168.196.150` と目印 `~/.tunnel_to_philip` が在る。`m2-sync.sh` は `.sync-pause` を読んで書き込みを止めた（`sync-alerts.log` の `[dlsta] 一時停止中`）。登録がどの契約で行われたかは調べていない
  - dlsta から andrew（`192.168.196.190:50072`）と philip（`192.168.196.150:50072`）へ TCP で届き、どちらも `SSH-2.0-OpenSSH_9.6p` を返す。port 1 は `Connection refused`（2026-10-21、認証なしの接続だけ。同契約）
- **パスワード認証は通る。** 一台から全台を確認できる
- 住所の一覧は全 15 台。`scripts/sync/hosts/` に保全済み

## repo の位置

- **lecun のみ** — `~/slocal/m2`
- philip / bengio / andrew / ilya / **efros** / その他 — `~/slocal2/m2`
- **dlsta のみ** — **`~/local/m2`**（2026-09-20 実測。`~/slocal/m2` も `~/slocal2/m2` も存在しない）
- **常駐処理が解決する位置は三種で、順序がある**（`keeper.sh` と `m2-sync.sh` の同一の判定。2026-09-21 `T-2026-09-21-m2dir-local`）。**判定は親ディレクトリの存在**であり、repo 本体でも版管理でもない。**外から上書きできない**（`M2DIR=$(…)` の無条件代入で `${M2DIR:-…}` ではない）
  1. `~/slocal2` が在れば `~/slocal2/m2`
  2. 無く `~/slocal` が在れば `~/slocal/m2`
  3. どちらも無く `~/local/m2` が在れば `~/local/m2`（**末尾に足した。既存の台は 1 か 2 で短絡する**）

## 実行環境

- **`.venv/bin/python`** は uv 管理の実体を指す。**`uv venv --clear` は 6.3 GB を捨てる。使わない**
- 壊れ方はホストによる。消えた pyenv を指す dangling symlink なら**貼り直しで足りる**が、**efros は `.venv/bin/python` が 1 件も無く、作り直しが要った**（2026-09-17 実測）
- uv の実体の場所は**ホストによる**。efros には五台と同じ場所が無く、作り直して初めて `~/.local/share/uv/python/cpython-3.11-linux-x86_64-gnu/bin/python3.11`（**patch 番号を含まない名前**）が生えた
- **dlsta には両方の名前が在り**、`.venv/bin/python` は **patch 番号を含む方**（`cpython-3.11.16-linux-x86_64-gnu`）を指す（2026-09-20 実測）
- `~/.gitconfig` は失われることがある。commit 前に設定（**dlsta では残っていた**。local は空で global が効く。2026-09-20 実測）
- `remote.origin.pushurl` が SSH のまま残る。**`--push` を別に指定して HTTPS へ**（**dlsta は pushurl 未設定で `url` が既に HTTPS**。対処不要。2026-09-20 実測）
- `jsonschema` は環境の作り直し後に追加導入が要る
- **`libGL.so.1`** は `libgl1` の導入で解消（**7 台で完了**。efros は 2026-09-17、**dlsta は 2026-09-20**）。**`sudo` はパスワードを要求する**。**導入されたかは申告ではなく実測で確かめる**（`find` / `ldconfig -p` / `dpkg -l` / `apt` の履歴。dlsta では一度目の完了申告時に 4 系統とも未導入であった）

## 装置

- **dlsta** — **RTX A5000 × 5**（各 24564 MiB）、driver 595.84、torch 2.1.2+cu118、cuDNN 8700、nvcc 12.9。**NVLink は GPU1–GPU2 と GPU3–GPU4 の 2 対**（NV4）、GPU0 は単独。NUMA 0 が GPU0–2、NUMA 1 が GPU3–4。容器内で OS のホスト名は英数の識別子（`dlsta` ではない）。**`third_party/Relation-DETR` の本体が無い**（2026-09-26 実測。`T-2026-09-23-dlsta-host-fairness`）
  - **↑ 本体が無いは旧記述（2026-10-21）。** `bash scripts/restore_relation_detr_source.sh efros/2026-10-17` で復元し、写しの要約値 39/39 一致。`scripts/setup_env_relation_detr.sh` で `.venv-relation-detr`（5.0 GB）を作り、MS-Deform-Attn を nvcc 12.9 でビルドして読み込めた。収束規則の試験 9/9。外への到達は github（上流）と pypi.org・download.pytorch.org で足りた（`T-2026-10-19-dlsta-tower-feasibility`）
  - **装置と組の再実測（2026-10-21、同契約）:** 型・容量・NVLink・NUMA は上の行と同じ。driver 595.84、nvcc 12.9.86、gcc 13.3.0。**GPU0 は compute プロセスが見えないのに 99 MiB 確保されている**（ほかは 22 MiB。自分のプロセスは容器内の `nvidia-smi` に見えるので、容器の外の確保）。2026-10-05 には GPU0 に他の利用者の処理（4397 MiB、100%）が載っていた。GPU0 を特別に扱わない。どの GPU も同じ規則で判定し、ほかのプロセスが居れば止めず・聞かずに空くまで待つ（利用者の決定 2026-12-08、`T-2026-12-08-task-start-defaults-gpu-hold` §2.1。判定は `scripts/gpu_hold.py`、待ちは `make gpu-acquire`）。本契約では途中から利用者の許可で使った
  - **検出塔の 2 プロセスの学習に通信の設定は要らない**（`NCCL_P2P_DISABLE` なしで NVLink の組も NVLink の無い組も動いた。andrew では要った）
  - **検出塔の処方そのまま（GPU ごとの batch 2、fp16）:** GPU ごとの torch の最大確保 12,285,587,968 / 11,599,943,168 bytes、nvidia-smi 12,563 / 12,145 MiB。定常の一歩 0.598 s（NVLink の組 GPU1–2）、0.606 s（GPU1+GPU3、SYS）、0.600 s（GPU0+GPU1、NODE）。二つの NVLink の組で 2 本同時に回しても 0.596 / 0.586 s で遅くならない。GPU ごとの batch 3 は 300 歩まで収まり、4 は OOM（`expandable_segments:True` なら 300 歩は通るが最大確保は容量の 96%）
  - **既存の設定の既定値は andrew の位置を指す:** `configs/train_config_egosurgery_seed42.py` の `EGO_ROOT` と `resume_from_checkpoint` の既定は `/home/ubuntu/slocal2/m2/...`。dlsta では環境変数 `EGO_ROOT` と `RELDETR_COCO_CKPT` を与えないと、COCO の重みを**読まずに**学習が進む（`main.py` はファイルでなければ読み込みを飛ばす）。`scripts/eval_relation_detr_map.py` は `third_party/Relation-DETR` へ `chdir` するので、checkpoint は**絶対経路**で渡す（相対経路は読み込みを飛ばして AP 0 を返す）
  - **工程塔三周目の処方（物理 batch 16、800×1422）は A5000 一枚に収まらない**（最初の forward で OOM）。一枚の最大は batch 13（torch の最大確保 23,689,911,808 bytes）、14 は OOM。特徴の取り出し（batch 16、15,437 フレーム）は最大確保 4.1 GB で 400.7 s、時間ヘッドは 0.1 GB
  - **工程塔三周目の処方を二枚で（2026-10-21、`T-2026-10-21-ptower-multigpu-syncbn`）:** `torchrun --nproc_per_node=2` で `scripts/stage1_ptower_r3.py` を起こすと DDP と SyncBatchNorm（layer1〜4）の道に入る。GPU ごと batch 8・累積 4・800×1422・fp32・決定性の設定ありで溢れない。rank ごとの torch の最大確保 14,873,543,680 bytes（SYS の組は 14,868,907,008）、予約 16,315,842,560 bytes、nvidia-smi 最大 16,167 MiB。一歩（micro-step、読み込みの待ちを含む 60 歩の平均、最初の 8 を除く）は 0.794 s（NVLink の組 GPU1–2）、0.791 s（NVLink の組 GPU3–4）、0.801 s（GPU1+GPU3、SYS）。GPU0+GPU1（NODE）は利用者の指示で GPU0 を使わず未測定。二つの NVLink の組で二本同時は 0.822 s（GPU1–2）と 0.806 s（GPU3–4）。一 epoch 604 歩で、学習だけの計算値は約 480 s（val を含まない）。決定性の設定のもとで SyncBatchNorm と NCCL の集計は止まらなかった。版: git 2.43.0、NCCL 2.18.6（torch 同梱）、論理 CPU 96
  - **GPU1 にも容器の外の使用が断続的に出る（2026-10-21、同契約）:** 442〜737 MiB・利用率 0〜96% が数分おきに現れては消える。GPU0 は同日 99〜813 MiB・最大 96%。利用者は GPU0 を使わないよう指示し、GPU1–2 と GPU3–4 は使ってよいとした
  - **ホストをまたぐ評価:** 工程塔三周目 005 の折り A の val は記録（ilya）と 7 指標全桁一致、取り出した特徴は記録と bit 一致。検出塔二周目 D\*-COCO 折り A seed 42 の val は記録（andrew）と全桁一致せず、AP の差 −2.31e−07、標的群 AP の差 −7.59e−07（seed 間の標準偏差 0.0053）
- **andrew の GPU の空きの値と排他確保の常駐（2026-12-09 実測、`T-2026-12-08-task-start-defaults-gpu-hold`）:** RTX A6000 × 2（各 49140 MiB）。空きの GPU の `memory.used` は 16 MiB（GPU0・GPU1。計算のプロセスなし）。常駐（`scripts/gpu_hold.py`。メモリだけを確保して眠る）は予備 `reserve_mib` 1024 MiB で一つの塊 47231 MiB を確保し、プロセスの使用 47494 MiB、`memory.used` 47518 MiB、残りの空き 1622 MiB（CUDA の文脈を含めて 326 MiB の小さなプロセスは置けるが、学習は置けない）。見えている計算のプロセスで説明できない使用（`memory.used − 和`）は空きで 16、常駐ありで 24、常駐と小さなプロセスで 29 MiB。容器の外の使用の閾値 `outside_use_mib` 64 MiB はこれを上回り、dlsta の容器の外の使用（99〜813 MiB）を下回る（値は `configs/gpu_hold.yaml`）。常駐の記録は `~/.cache/m2-gpu-hold/<論理名>.json`、ログは同じ場所の `<論理名>-gpu<番号>.log`（repo と同期の外。論理名は `SERVERNAME` → `$M2DIR/.servername` → `hostname` の順）。切り離した起動（新しいセッション）は andrew の実行基盤に拒まれなかった。bengio は未測定

## シェル

**対話シェルは zsh。**

- 配列添字 `${PIPESTATUS[0]}` は使えない
- 単語分割は bash と同じ前提を置かない
- 山括弧はリダイレクトとして解釈される
- **一致しないグロブはコマンド自体を実行させない**
- **`${(P)var}` は zsh 固有。bash は解釈できない**
- 変数直後の記号は波括弧で境界を明示

**`ss` `netstat` `lsof` `ip` は無い。`/proc/net/tcp` から復号する。頁送りは無い。**

## 実行基盤の制約

- 認証情報への接触 — `~/.ssh/**` の一覧すら拒まれることがある（**拒まれないホストもある**）
- 家の直下への書き込み — `~/bin/**` `~/.local/state/**` が拒まれることがある（**dlsta では両方とも拒まれなかった**。2026-09-20 実測）
- `rm` が拒まれることがある。**退避は `mv`**
- **対処: 回避せず、利用者へ提示して許諾を得てから続ける**

## 秘匿情報

- 合言葉の場所は `~/.config/egosurgery/env-passphrase`。**改行を付けない**
- `.env` の変数は **5 つ**（`WANDB_API_KEY` `WANDB_PROJECT` `WANDB_ENTITY` `DATA_ROOT` `NOTION_API_KEY`）
- **`load_env.sh` は平文が暗号文と異なるとき上書きしない。** この保護が変数の喪失を防いだ
- **教訓: `rm .env` を指示して保護を迂回させ、3 変数を失った**（控えで復旧）

## 同期処理（2026-08-24 の再構築後）

- 版は **v2.1.3**。実行ファイル `e8a08fdd…`
- 設定は `~/.local/state/syncthing/`（**既定の場所**）
- 識別子は **`device-id --home ...`**（v2.1.3 実測。**`serve --device-id` は `unknown flag` で exit 80**。五台の記述と逆であった）
- **告知の既定値は有効。** 公開の探索網と公開中継を起動前に無効にする
- **自動更新は既定 12 時間。起動と同時に走る。実行権を戻す前に 0 にする**
- **起動の引き金は実行権だけ。** `keeper.sh` が周期 1800 秒で見る
- **プロセスは正常時も 2 件。** 親子関係で切り分ける
- 記録は `~/.syncthing.log`
- ノード側の相手の住所は **`tcp://127.0.0.1:22001`**（中継の出口）
- 目印は 1 行目に鍵の経路、2 行目に **`192.168.196.150`**
- **記録の衝突は上書きではなく衝突ファイル。消えない**
- 除外は **1 実効行 = 4 展開行**（`**/` が前置される）
- **除外を足しても既存は消えない**（実測。往復で確認）
- 共有フォルダは `claude-sync` と `m2`（repo 全体）。ともに `sendreceive`
- **既定値のひな型に `id=""` の folder がある。同期対象ではない。触らない**

## keeper と m2-sync

- keeper は 30 分周期。syncthing と中継の監視、`m2-sync.sh` と `.stignore` の自己更新、`m2-sync.sh` の実行
- **keeper 自身は自己更新されない。** 変更には各台で手動配置が要る
- **`m2-sync.sh` は keeper が毎ループ `origin/phase0` から自己更新する。** よって**統合前に手で置いても、次の周回で戻される**（2026-09-21 実測）。統合後は自動で配られる
- m2-sync は auto-merge / auto-push / auto-PR
- 抑止は `.sync-pause` を repo 直下に置く。**目印の存在だけを見る。移動で解ける**
- 目印の中身は所有の記録（`task_id=<識別子>` と `branch=<分岐名>` の 2 行）。`make task-start` が書き、`make task-release` が読んでその契約の目印だけを外す。m2-sync も keeper も中身を読まない（2026-10-07 実装で確認）
- 記録は `~/claude-sync/sync-alerts.log`
- 会話の抽出物の置き場は `~/claude-sync/session-digest/<ホスト名>/`（2026-10-07 から。それまでは repo の `docs/sessions/digest/`）

## 実装系

- task 手順書は **`.claude/skills/task/SKILL.md`（repo 内）。** 版管理下にあり保守で失われなかった
- Codex 側の `.codex/skills/task` も**版管理下の symlink**（`../../.claude/skills/task`、commit `19341085`）。
  **解決でき、保守で失われていない**（2026-08-25 philip 実測）。`~/claude-sync/codex/` は**存在しない**
- Codex のシェルは命令ごとに新しくなる場合がある
