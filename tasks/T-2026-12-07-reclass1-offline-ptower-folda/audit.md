# audit — T-2026-12-07-reclass1-offline-ptower-folda

命令と出力の記録。時刻は JST。ホストは andrew（`hostname` = Andrew）。repo は `/home/ubuntu/slocal2/m2`。
RESULT.md はこのファイルを行番号で指す。

## 0. 開始（「0. 始める」から preflight まで）

### 0-1 開始前の状態（2026-12-07 15:43 頃）

    $ git branch --show-current                                → feat/vlm-caption-signal-pilot
    $ git status --porcelain --untracked-files=all | wc -l     → 461
    $ git branch --list feat/reclass1-offline-ptower-folda     → （空）
    $ git ls-remote --heads origin refs/heads/feat/reclass1-offline-ptower-folda → （空）
    $ git log --all --oneline -1 -- tasks/T-2026-12-07-reclass1-offline-ptower-folda → （空）
    $ cat .sync-pause
    task_id=T-2026-11-26-vlm-caption-signal-pilot
    branch=feat/vlm-caption-signal-pilot

- 居た分岐は別の契約（T-2026-11-26-vlm-caption-signal-pilot）のもの。手元の分岐は遠隔より 6 commit 遅れ、その契約は PR 323 で
  phase0 に統合済み（`git merge-base --is-ancestor origin/feat/vlm-caption-signal-pilot origin/phase0` → yes）
- `.sync-pause` はその vlm 契約の目印。本契約の task-start は「実行前から存在するため触れません」と出し、目印を作っていない（0-4）

### 0-2 汚れの分類と退避（利用者の選択「1 で退避して進める」「A で進める」）

    $ git fetch origin && python3 scripts/task_start_classify.py
    [task-start] 分類（比較先 origin/phase0 8f3c0aac）
    [task-start]   追跡下の変更: 0 件
    [task-start]   未追跡・起点に在り中身が同じ: 450 件（通す）
    [task-start]   未追跡・起点に在り中身が違う: 5 件
    [task-start]   未追跡・起点に無い: 6 件
    [task-start]   止めた理由 [未追跡・起点に在り中身が違う] experiments/analysis/vlm_caption_signal_pilot/tools/run_v2t_one.sh
    [task-start]   止めた理由 [未追跡・起点に在り中身が違う] tasks/T-2026-11-26-vlm-caption-signal-pilot/{RESULT.md,SPEC.md,audit.md,spec.yaml}
    [task-start]   止めた理由 [未追跡・起点に無い] experiments/phase1/vlm_caption_signal_pilot_*/.run.lock × 6（いずれも 0 byte、2026-11-28〜29 作成）
    [task-start] 分類: 止める

中身が違う 5 件は、どれも手元が phase0 より古い版だった（例: spec.yaml は ilya への amendment を持たない）。

退避先は `~/m2-evacuated/T-2026-12-07-reclass1-offline-ptower-folda/`（経路の階層を保つ）。

| 経路 | 禁止領域 | 扱い | sha256（扱う前） |
|---|---|---|---|
| tasks/T-2026-11-26-vlm-caption-signal-pilot/RESULT.md | 外 | 移した | 退避先の `sha256_before_move.txt` |
| tasks/T-2026-11-26-vlm-caption-signal-pilot/SPEC.md | 外 | 移した | 同上 |
| tasks/T-2026-11-26-vlm-caption-signal-pilot/audit.md | 外 | 移した | 同上 |
| tasks/T-2026-11-26-vlm-caption-signal-pilot/spec.yaml | 外 | 移した | 同上 |
| experiments/analysis/vlm_caption_signal_pilot/tools/run_v2t_one.sh | 内 | 旧版を退避先へ**写し**、phase0 の版で上書き | 45071184…ee6b（旧版）→ aac40ac4…cf82（= `git show origin/phase0:<経路>`） |
| experiments/phase1/vlm_caption_signal_pilot_*/.run.lock × 6 | 内 | 動かさず `.git/info/exclude` に 6 行足した（分類で「起点に無い」と出た経路だけ） | 0 byte |

    $ (cd ~/m2-evacuated/T-2026-12-07-reclass1-offline-ptower-folda && sha256sum -c sha256_before_move.txt)  → 4 件とも OK
    $ python3 scripts/task_start_classify.py   → 未追跡・起点に在り中身が同じ 451 件、ほか 0 件、分類: 通す

戻すかどうかは、報告の後に利用者へ確かめる。

### 0-3 task-start の失敗と原因（実行権のずれ）

    $ source .venv/bin/activate && source scripts/load_env.sh && make task-start TASK=T-2026-12-07-reclass1-offline-ptower-folda
    [task-start] 分類: 通す
    [task-start] 分岐を作成: feat/reclass1-offline-ptower-folda（起点 origin/phase0）
    error: Your local changes to the following files would be overwritten by checkout:
    	experiments/analysis/vlm_caption_signal_pilot/tools/auto_w3_andrew.sh
    	experiments/analysis/vlm_caption_signal_pilot/tools/run_v2t_one_andrew.sh
    [task-start] 分岐を作成できませんでした: feat/reclass1-offline-ptower-folda      （make の rc 2）

- 失敗の後: 分岐は feat/vlm-caption-signal-pilot のまま、新しい分岐なし、索引の変更なし、目印は不変
- 原因: 2 件は中身が phase0 と同じ（`git hash-object` が phase0 の blob e5cb2810… と 9e3bc999… に一致）だが、手元が 755、
  phase0 の記録が 100644。分類器（`scripts/task_start_classify.py` の `same_content`）は中身だけを比べる。task-start は
  通した経路を `git add -f` で索引へ載せてから切り替える（`scripts/task_start.sh:178`）ため、索引に 100755 が入り、起点の
  100644 と食い違って git が切り替えを拒む
- 隔離した repo（scratchpad）で同じ手順（未追跡の同じ中身を add -f してから checkout -b）を組んだ: 755 で同じエラー（exit 1）、
  644 で切り替え成功（exit 0）。手元の未追跡 451 件のうち実行権が phase0 の記録とずれるのはこの 2 件だけ
- 利用者の選択「644 にして再実行」: `chmod 644` の 2 件（中身は不変）

### 0-4 task-start の成功

    $ chmod 644 experiments/analysis/vlm_caption_signal_pilot/tools/{auto_w3_andrew.sh,run_v2t_one_andrew.sh}
    $ source .venv/bin/activate && source scripts/load_env.sh && make task-start TASK=T-2026-12-07-reclass1-offline-ptower-folda
    [task-start] 分類: 通す
    [task-start] 分岐を作成: feat/reclass1-offline-ptower-folda（起点 origin/phase0）
    [task-start] .sync-pause は実行前から存在するため触れません
    OK   T-2026-12-07-reclass1-offline-ptower-folda
    WARN [L2-6] conventions.md が 4e67202c 以降に変更されています。差分を確認してください
    [task-start] 完了。分岐 feat/reclass1-offline-ptower-folda で契約 T-2026-12-07-reclass1-offline-ptower-folda の作業を開始できます

目印は vlm 契約のまま。抑止は目印の在否だけを見るので、本契約の作業中も自動同期は止まっている（利用者に説明し、続けることに同意を得た）。

### 0-5 検証・WARN・決定事項（P6）

    $ make task-validate TASK=…   → OK、0 failed、WARN [L2-6]
    $ git log --oneline 4e67202c..HEAD -- context/conventions.md   → 2d946b07 docs(conventions): 変更履歴に folds の「val と test の重なり」の行を足す
    $ git diff --stat 4e67202c HEAD -- context/conventions.md      → 1 file changed, 1 insertion(+)

差分は変更履歴の表の 1 行（4e67202c 自身の説明）だけ。注入するアンカー 6 つの本文は同じ。利用者に示し、回答「続ける」。

decisions_required の 3 件は、P6 が必ず FAIL する作り（`tools/preflight_task.py` の `check_decisions` は空でなければ FAIL）なので、
preflight の前に選択式で示した。回答と、それを受けた spec.yaml の amendment は spec.yaml の `meta.amendments` にある。

    $ make task-preflight TASK=…（1 回目、回答の記録の前）   → 6 PASS / 0 WARN / 7 SKIP / 1 FAIL（P6 未回答 3 件）
    $ make task-preflight TASK=…（2 回目、amendment の後）   → 7 PASS / 0 WARN / 7 SKIP / 0 FAIL
    SKIP: P2 cuda_ext_loaded・P3 deterministic_flags（plan.env.preflight に記載なし）、P4・P5・P13・P14（kind=analysis で対象外）、
          P12 refs_resolved（解決前提の参照なし）

### 0-6 GPU の本契約以外の処理（利用者の回答「このプロセス消して良い」）

    $ nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader
    2836250, 14882 MiB
    2836251, 14882 MiB
    $ readlink /proc/2836250/exe → /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11
    親 2836221（.venv/bin/python -u -c "import multiprocessing …"、2026-12-05 18:34 JST 起動）。子 27 本 = CPU の空回し 25 本
    （`while True: pass`）と GPU 2 本（VRAM の 29.9% を確保し、0.08 s 行列積・0.18 s 休みを繰り返す）

- 1 回目（zsh）: `kill -TERM $CH $PP` は zsh が `$CH` を語に分けず「illegal pid」。親 2836221 だけが止まり、子 27 本は親を失って残った
- 2 回目（bash）: 親が既に無く `--ppid` で子を引けず、何も止めていない
- 3 回目（bash）: PID 2836225〜2836251 を exe と命令行（`def cpu():` を含む）で確かめてから TERM。27 本とも終了

    $ nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader  → （空）
    $ nvidia-smi --query-gpu=index,utilization.gpu,memory.used --format=csv,noheader → 0, …, 16 MiB / 1, …, 16 MiB

### 0-7 起点の実測（SPEC 0.3 の 5）

    $ git log -1 --format=%h -- runindex/                 → 036d6a60
    $ git log -1 --format=%h -- context/conventions.md    → 2d946b07
    $ csv.DictReader の行数                               → index 2668・experiments 1347・verdicts 2067

spec.yaml の値を差し替えた（`meta.amendments` の 2 項目目）。

## A. 材料の実在と実装の読み取り（Task A、G1）

### A-1 材料の在りかと件数（完了判定 a）

    $ .venv/bin/python experiments/analysis/reclass1_offline_ptower_folda/tools/a_materials.py --out experiments/analysis/reclass1_offline_ptower_folda/a_materials.json
    → 36 項目とも OK（集合差 両方向 0、test の動画 0）。all_ok True。対照: 実在する動画の件数 ≥ 1（36/36）、動画番号 99 の件数 0（36/36）
    Fold A のフレームの集合（工程のマニフェストの train・val の動画）: train 9,657・val 1,515

| 材料 | 在りか（`$S` = /home/ubuntu/slocal2/stage2pilot_store） | 件数 |
|---|---|---|
| 検出塔の上位の枠（D0-INST-UQ、K 11 × 275） | 確定 `$S/T-2026-10-18-stage2-pilot-folda/signals/final/`、交差適合 `…/signals/cf/`（`cf_det_from_H1`・`H2` を合わせたもの） | val 1,515・train 9,657（H1→H2 5,582・H2→H1 4,075） |
| 検出塔の後処理後の出力（上位 300、COCO の検出結果の形） | `…/signals/final/pred_val_top300.json`、`…/cf_det_from_H{1,2}/pred_train_top300.json` | 一枚 300 件 |
| 把持塔 G3・手の塔 H4 の出力（確定 = val、交差適合 = train の半分ずつ） | `$S/grasp_hand_graph/signals/raw/{G3,H4}_{all_val,H1_train,H2_train,all_train}.npz` | val 1,515、train 5,582 + 4,075 |
| グラフの型の材料（CF の腕、t2p の契約が組んだもの） | `$S/grasp_hand_graph_t2p/graph/{D-CF,DGH-U-CF,DGH-CF,D}_{train,val}.npz` | 9,657・1,515 |
| 入れ替えの対応表（seed 42） | `$S/T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle/mapping_{train,val}.json` | 9,657・1,515 |
| 工程塔の backbone の保存済みの特徴（all_gap、2048） | `common.PT_CACHE`（sha256 c402e214…、記録の値と一致） | 9,657・1,515（test のフレームは読まない） |
| 工程塔の時間ヘッド（TC の現行の重み） | `common.PT_HEAD_CKPT`（sha256 0d76d446…） | — |
| フレームの画像（元の解像度、検出の注釈の file_name） | `data/raw/ego/{train,val}/…` | 9,657・1,515（全て 1920×1080） |
| 切り出しの画像モデルの初期化（検出塔と同じ COCO の重み） | `data/external/weights/relation_detr_resnet50_800_1333_coco_1x.pth` | — |

交差適合の二分割は検出・G3・H4 で共通: H1 = 01・06・11・12・15、H2 = 02・03・08・13・14
（`experiments/analysis/stage2_pilot_folda/crossfit/split.json` の chosen、`scripts/grasppilot/ghg_graph.py` の HALVES）。

### A-2 実装の読み取り

- 時間ヘッド（TC）: `src/egosurgery/models/heads/tecno_head.py` の TeCNO（2 段・8 層・64 チャネル・kernel 3・膨張 2^i・dropout 0.5、
  左だけ 2×膨張の pad で因果）。学習は `scripts/stage1_ptower.py` の train（確定塔の config `stage1_ptower_20_009_P15_C_L8_w0.3_h30`）:
  AdamW lr 5e-4・wd 0.01、LinearLR（0.5→1、2 epoch）の後に cosine（T_max 48）、epochs 50・patience 10、一動画が一 batch、
  各段の逆頻度の重みつき交差エントロピー ＋ 平滑化 0.3。**L = 50**（schedule の終点）
- W2 の定義: `scripts/stage2pilot/dp_train.py` の apply_scope と scope_report（契約 T-2026-11-01-stage2-w23-bengio）= 界面 ＋
  `head.refine_stages` の最後の要素の全体。受け取り手は eval（dropout なし）。起票者の読み（interface と時間ヘッドの最終段）と一致
- D3-L2: dp_train の TYPES = attn（SetAttention、d 64・4 head、零初期化の出力射影）、トークン = 15 クラスの点数・枠 4・埋め込み 256 ＋ 出所の印 1。
  D2: film（S → 64 → 2 × 2048、最後の層を零初期化）。グラフの型: graph（ToolHandGraph、K 64、N は x の先頭 N 行）
- 複数の interface の同時の受け口: 既存の実装に無い（DPReceiver は一つの界面）→ Task B で足す
- 学習率の既定: 時間ヘッド 5e-4、界面と受け取り手（dp_train の STOP・RECEIVER）5e-4、検出塔 1e-4（backbone は 0.1 倍）。
  再判定 1 の分類器は既存の経路が無い（Task B の判断を参照）
- 工程の評価器: `src/egosurgery/metrics/phase.py` の PhaseEvaluator。動画ごとに update し、compute は全動画を連結して
  クラスごとの Jaccard（TP / (TP + FP + FN)）を出し、**正解に在るクラスだけで平均**。SPEC §2.1 の定義と同じ
- 検出の評価器: pycocotools の bbox。保存済みの val の上位 300 件をそのまま評価すると 0.7273450248398429（5.9 秒）で、
  record_val.json の check_map_AP と common.DET_RECORD と一致

### A-3 VLM の答えの受け取りの場所

`/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda/vlm_answers/`（andrew、repo の外・同期の外）を作った（2026-12-07 16:01 JST）。
同期で届いた生成の側の道具（`experiments/analysis/vlm_frame_choice_answers/tools/`、契約 T-2026-12-07-vlm-frame-choice-answers-bengio。
本契約は commit しない）を読むと、生成の側は bengio の `STORE/delivery_target.txt` に書かれた andrew の経路へ `<動画>.csv`・
`questions.json`・`DONE.json` を送る。経路は利用者に知らせた。

### A-4 GPU

0-6 の処理を止めた後、`nvidia-smi --query-compute-apps` 0 件。preflight P11 gpu_free PASS。

### G1

材料は全て在り、件数は Fold A の train と val の集合と合う（A-1）。→ **pass**

## B. 実装と対照（Task B、G2）

### B-1 足したもの（既定の挙動は変えない）

| 経路 | 足したもの |
|---|---|
| `src/egosurgery/models/heads/tecno_head.py` | `causal` 引数（既定 True）。False で pad を (膨張, 膨張) の両側にする（TO）。重みの名前と形は同じ |
| `scripts/stage2pilot/dp_model.py` | `MultiReceiver`（film・attn・graph を束ね、各界面が足す分の和を特徴に足す）。既存のクラスは不変 |
| `experiments/analysis/reclass1_offline_ptower_folda/tools/` | 時間ヘッド単独（head_train）、W2 の腕（w2_train）、再判定 1（rc1_data・rc1_crops・rc1_cropnet・rc1_train・rc1_eval・rc1_rescore）、VLM の答え（vlm_signals）、入れ替え（b_signals）、計画と集計（plan・aggregate・run_queue） |

dp_train.py は変えていない（新しい手続きは道具の側に置き、dp_train の Signals・apply_scope・scope_report を読むだけ）。

### B-2 対照（状態を変えない対照は commit の前に取った）

| # | 命令 | 結果 | 逆向きの対照 |
|---|---|---|---|
| b | `b_default_path.py snapshot`（変更前、8f3c0aac）→ `compare`（変更後） | 既定の 4 経路（TC の時間ヘッド、dp_train の D3-L2・D2・GR）の val の確率・ロジットの差が全て 0.0 | 同じ重みを TO で読むと差 0.861・0.903（一致しない） |
| c | `b_head_controls.py` | t0 より後の特徴だけを変えると TO の t0 の出力が 0.0218・0.0525 変わり、TC は 0.0 | t0 より前を変えると TC 0.0224・0.0209、TO 0.0205・0.0083 で両方とも変わる |
| d | 同上 | 学習対象の数 TC 397,138 = TO 397,138、名前と形も同じ | 層を 1 減らした TO は 364,114 |
| e | `b_iface_controls.py --synthetic-vlm` | 20 件（D3-L2 3 腕、グラフ L1・L2 × 5 腕、D2 3 腕、全部 L1・L2 × 2 腕）全てで学習前の出力と TO 単独の差 0.0 | 零初期化の層を乱数にすると、入力のある腕は全て変わる（0.077〜1.156）。VLM と全部は合成の信号（形の確認だけ）。本物の答えで G3 の後に回し直す |
| f | `b_signals.py` | D3-L2 と DGH の入れ替え（train・val）: 値の集まりの要約値が元と一致、対応表どおり、値が変わった割合 train 1.0・val 0.9987 | 恒等の並べ替えでは値が変わった割合 0.0 |
| g | `b_rc1_controls.py` | a = 0（付け直した点数は乱数）で overall mAP 0.7273450248398429、クラス別まで元と一致（= common.DET_RECORD） | a = 1 で 0.0204、a = 0.5 で 0.5748（変わる） |

再判定 1 の評価の対応づけ（rc1_data の val_dets_check）: 上位 300 件 454,500 件のうち上位 10 個の枠から出た件 123,985。
枠の位置の差の最大 8.5e-8、点数の差の最大 0.0、対応のつかない枠 0。

### G2

b〜g の対照が両方向で働いた。→ **pass**（e の VLM と全部は合成の信号での確認。本物の答えで回し直す）

## G3 の判定のしかた（利用者の決定、2026-12-07）

VLM の答えの最初の 4 本（01・02・09・10、questions.json と各 CSV、DONE.json はまだ無い）を、こちらの集合と突き合わせた（読むだけ）:

| 動画 | 答えの行 | こちらの集合 | こちらに無い（余分） | 答えに無い | こちらの集合での解析の失敗 |
|---|---|---|---|---|---|
| 01 | 999 | 913 | 86 | 0 | 158 |
| 02 | 529 | 461 | 68 | 0 | 203 |
| 09 | 672 | 518 | 154 | 0 | 169 |
| 10 | 1,232 | 997 | 235 | 0 | 103 |

SPEC §4 の「集合差」の読みを利用者に示し、決定は「含めば通す。ただし条件を残す」（spec.yaml の meta.amendments の 3 項目目）。
`vlm_signals.py check` の判定を直した（以前は余分が 0 件でないと通らなかった）。直した後、届いた 4 本の写しと生成の側と同じ形の仮の完了の印
（scratchpad）で回し、余分の件数が動画ごと（09: 154、10: 235、01: 86、02: 68）に利用者の示した値と一致し、val の余分 389 が一致し、
こちらの集合の 8,283 件が無いので終了コード 3（通らない）になることを確かめた。本番の G3 は、全部が届いて DONE.json が来てから回す。

## C・D・E. GPU の学習（VLM なし）

run の証拠（ExperimentManager の実験フォルダ）は repo の外 `/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda/runs/phase1/`
（以下 `$R`）。待ち行列の命令と出力は `…/queues/<段>/`（cmds.txt・events.log・<番号>.log）。W&B は offline（`…/wandb/`）。
run の一覧は `experiments/analysis/reclass1_offline_ptower_folda/runs_index.json`、途中の集計は `aggregate.json`・`values.json`。
試走（`_smoke`・`_verify`、長さ 2・3）は集計に入れていない。失敗した run は 0。

### D. 時間ヘッド単独（head_train.py、L = 50）

| 段 | 待ち行列 | 本数 | 時刻（JST） |
|---|---|---|---|
| 学習率の探索（TC・TO × 1/3・1・3、seed 42） | head_search | 6 | 16:25〜16:30 |
| seed 123・456（採った水準） | head_seeds_w2_search の 001〜004 | 4 | 16:34〜 |

採った水準: TC ×1（0.7225）、TO ×3（0.8520）。3 seed の平均 TC 0.7364（SD 0.0507）、TO 0.8705（SD 0.0194）。未収束の印なし。

### E. 工程塔へ渡す腕（w2_train.py、W2、受け取り手 = 同じ seed の TO の選んだ checkpoint）

| 段 | 待ち行列 | 本数 |
|---|---|---|
| 学習率の探索（D3-L2 空・予測・入れ替え、グラフ L1・L2 × 空・D・DGH-U・DGH・DGH-S、seed 42） | head_seeds_w2_search の 005〜043 | 39 |
| seed 123・456 | w2_seeds | 26 |
| 未収束の印（グラフの空 L1・L2、seed 123 の最良 epoch 49）の二倍 | x2_w2 | 2 |
| 付け直した点数（D3-L2 rescored）3 水準 × 3 seed | chain_rescore/w2_gpu{0,1} | 9 |
| 未収束の印（rescored、seed 123 の最良 epoch 47）の二倍 | x2_d3 | 1 |
| D3-L2 の群の二倍の長さの回し直し | x2_d3_group/gpu{0,1} | 35 |

- 学習前の出力と TO 単独の差は全 run で 0.0（config の init_max_abs_logit_diff_vs_TO）。学ぶ集合は W2 の定義と一致（scope_check）
- グラフの空の腕と D の腕は L1 と L2 で値が全く同じ。手の節が無いと辺の重みが 0 で伝播の段数が効かない（仕組みどおり）
- グラフの空の腕の二倍（seed 123）: 一倍と同じ 0.8319（epoch 49）→ 上回らないので群は一倍のまま
- rescored の二倍（seed 123）: 0.8484（epoch 52）> 一倍 0.8254（epoch 47）→ D3-L2 の群の全構成を二倍の長さで回し直した（`x2_decisions.json`）。
  早く終えるため 3 水準 × 3 seed を同時に回した。seed 123・456 の選ばなかった水準の run は先回りで、選定に使わない（plan.choose は seed 42 の三水準だけで選ぶ）。
  二倍の中で未収束の印なし。学習率一定なので、最良の epoch が 50 以内の run は一倍と同じ値になる（d3_pred は全 seed で一倍と同じ）
- rescored の lr ×1/3・×1 の値が予測の腕と全桁で同じだったので確かめた: 信号のファイルは違い（sha256 0f8e6180… と 3a090681…）、確率も違う（最大差 0.00037・0.0052）が、
  最良の epoch 2 のフレームごとの argmax が全て同じ

### C. 再判定 1（VLM なし）

| 段 | 待ち行列 | 本数 |
|---|---|---|
| 切り出しの画像（rc1_crops.py、CPU 20 並列） | — | train 96,570・val 15,150 枚 |
| 切り出しの画像モデルの学習率の探索（seed 42） | crop_search | 3 |
| 同 seed 123 | crop_seeds | 1 |
| 分類器の学習率の探索（R-E・R-H・R-Hs、seed 42） | rc1_search_EH | 9 |
| 同 seed 123 | rc1_seeds_EH | 3 |
| 分類器の学習率の探索（R-C・R-HC、seed 42） | rc1_search_C | 6 |
| 同 seed 123 | rc1_seeds_C | 2 |
| 3.3 の交差適合の切り出しの画像モデル（H1・H2、lr ×3、seed 42） | crop_cf | 2 |
| 3.3 の交差適合の分類器（R-HC、H1・H2） | chain_rescore/cf_H{1,2} | 2 |

- 切り出しの画像モデル: 採った水準 ×3（val の枠のクラス別 AP の平均 0.6720、seed 123 0.6833）。未収束の印なし
- 9 節の規則で **R-HC** を選んだ（2 seed の平均 overall mAP 0.7296、R0 0.7273。検出の側の揺れの幅 w 0.0014）
- 全 run で最良の (epoch, a) は a 0.25（格子の下限）、epoch はほぼ 1
- 交差適合の切り出しの画像モデル（H1・H2）は選定の前に先に回した（C を含まない腕が選ばれていれば使わない予定だった）
- 付け直した点数（rc1_rescore.py）: a 0.25（R-HC の seed 42 の run が val で選んだ値）、枠と埋め込みは元のまま、
  点数の変化の平均 train 0.00825・val 0.0072
- 速さの工夫（利用者の指示「計算資源を余すことなく使い、早めに終わる工夫」、2026-12-07 18:4x）: rc1_train.py に `--batch-eval`
  （全 epoch を学んでから (epoch, a) を 24 並列で評価）を足した。3 epoch の試走で、epoch ごとの評価の run（rc1_cls_006）と損失・全指標が全桁で一致。
  交差適合の 2 本と以後の分類器に使った。連結の道具 chain_rescore.sh で、交差適合 → 付け直した点数 → rescored の腕を待ちなしでつないだ

### G3（2026-12-07 19:39 JST 時点）

VLM の答えは 5/12 本（09・10・01・02・03）と questions.json。DONE.json は無い → **G3 は未達**。SPEC §4 と利用者の決定（待つ）のとおり、
ここまでを commit して push し、利用者に知らせる。再開は同じ分岐で行う。

### 禁止領域の検査（途中、push の前）

    $ make forbidden-check TASK=T-2026-12-07-reclass1-offline-ptower-folda   （1 回目）
    → status fail、violations 6: 全て experiments/analysis/vlm_frame_choice_answers/tools/*.py（同期で届いた別の契約の統合前の道具。本契約は書いていない・commit しない）
    $ git ls-tree -r --name-only origin/phase0 -- experiments/analysis/vlm_frame_choice_answers | wc -l   → 0（phase0 に無い）
    → 手順書の「phase0 に無い経路は無視の一覧に足してよい（同期で届いた統合前の他の契約の出力）」に従い、.git/info/exclude に 1 行足した
    $ make forbidden-check TASK=…（2 回目）→ status pass、violations 0、permitted 33（全て本契約の出力先）

## F. VLM の答えを使う腕（Task F）

### G3（2026-12-07 21:25 JST、DONE.json の到着を裏の見張りで受けた）

    $ .venv/bin/python experiments/analysis/reclass1_offline_ptower_folda/tools/vlm_signals.py check --out experiments/analysis/reclass1_offline_ptower_folda/vlm_check.json
    → ok true、rc 0

| 条件（利用者の決定） | 実測 |
|---|---|
| (1) こちらの集合から答えへの集合差が 0 件 | こちらの集合 11,172 件のうち答えに無いもの 0（答えの行 12,484） |
| (2) 答えに test の動画が無い | test の動画 0 本。答えの動画は Fold A の train と val の 12 本だけ（集合の外の動画 0） |
| (3) 余分の件数が生成の側の記録と合う | 余分 1,312（train 923・val 389）。DONE.json の件数から引いた値と一致、利用者の示した値と一致。最初の 4 本は 09: 154、10: 235、01: 86、02: 68 で以前の値と同じ |
| (4) DONE.json の hash と件数 | 12 本の CSV の sha256 全て一致、questions.json の sha256 一致、全体の件数 12,484 一致 |
| (5) 余分は数値化で読まない | build はこちらの集合のフレームだけを読む。余分は件数だけを記録した |
| 空振りでないこと | 実在する動画 09 の行 672、存在しない動画 99 の行 0（同じ数え方） |

→ **G3 pass**。こちらの集合での解析の失敗は 2,231 件（train 1,959・val 272、約 2 割）。SPEC §4 のとおり全て零にして印を 1 にした。

    $ .venv/bin/python …/vlm_signals.py build --out …/vlm_build.json
    → 次元 58（12 問の選択肢の数の和 57 ＋ 解析の失敗の印 1）。vec_train sha256 ad1e9bae…、vec_val e02387d8…、
      vec_shuffle_train f0e83b47…、vec_shuffle_val eca3af27…

### 対照の回し直し（本物の VLM の信号で）

| # | 命令 | 結果 | 空振りでないこと |
|---|---|---|---|
| e | `b_iface_controls.py --out …/b_iface_controls.json`（受け取り手は確定の工程塔の時間ヘッドを TO で読んだ写し。G2 と同じ） | 20 件全てで学習前の出力と TO 単独の差 0.0 | 零初期化の層を乱数にすると、入力のある腕は全て変わる（VLM 予測 0.176、入れ替え 0.159、全部 L1 予測 0.397、L2 予測 0.595） |
| f | `b_signals_vlm.py --out …/b_signals_vlm.json` | VLM の入れ替え（train・val）: 値の集まりの要約値が元と一致、対応表どおり、値が変わった割合 train 0.954・val 0.931（同じ答えの並びのフレームが多い。相異なる行 train 1,277・val 250） | 恒等の並べ替えでは値が変わった割合 0.0 |
| h | `h_videos.py --out …/h_videos.json` | run の config 163 件・解析の JSON 16 件・置き場の JSON 4 件から集めた動画は 01・02・03・06・08・09・10・11・12・13・14・15 で、train と val の和に含まれる | 一覧に 04 を混ぜた写しでは同じ検査が落ちる（Task F の run を足した後に最終の集計で回し直す） |

合成の信号で測った G2 の時の e は `b_iface_controls_synthvlm.json` に残した。

### Task F の run（`$R` は C・D・E 節と同じ）

| 段 | 待ち行列 | 本数 | 時刻（JST） | 失敗 |
|---|---|---|---|---|
| 再判定 1 の R-V・R-Vs・R-all（3 水準 × seed 42・123、`--batch-eval 24`。R-all の切り出しは seed ごとの crop run） | f_rc1（GPU 0、3 並行） | 18 | 21:27〜22:42 | 0 |
| W2 の VLM（空・予測・入れ替え）と「全部」（空・予測。§5.2 の規則で D3-L2 は rescored、グラフは L1）、3 水準 × 3 seed | f_w2（GPU 1、6 並行） | 45 | 21:27〜21:58 | 0 |
| R-all の 3.3 の交差適合の分類器（H1・H2、×1/3、先回り） | f_cf_all（GPU 1、2 並行） | 2 | 22:02〜22:04 | **2（rc 137）** |

- 3 水準 × 3 seed（工程）と 3 水準 × 2 seed（再判定 1）を同時に回した。seed 123・456 の選ばなかった水準の run は先回りで、選定に使わない
- f_cf_all の 2 本は 22:04 に親の処理が SIGKILL（rc 137）で止まり、評価の子が BrokenPipe で落ちた。f_rc1 の 3 本と合わせて評価の子が 120 本あり、
  メモリの残りが少なかった（直後の `free -g` で available 23 GB）。カーネルの記録は権限が無く読めないので、OOM による停止とは断定しない。
  実験フォルダ `rc1_cls_037_R-all_H1_…`・`rc1_cls_038_R-all_H2_…` は metrics.json を持たず、集計に入らない
- W2 の VLM と「全部」の群、再判定 1 の VLM を使う腕の採った水準の run に未収束の印は無い（`plan.py cmds x2` は切り出しの画像モデルの延長の 1 行だけ）
- **R-all と R-HC**（Task F の規則「R-all が Task C で選んだ腕を主指標で上回った場合は作り直す」）: R-all 0.729600（0.72808・0.73112）、
  R-HC 0.729638（0.72790・0.73138）。R-all は上回らない（小数第 4 位まで同じで、§9 の同点の規則でも部品の少ない R-HC）→ 付け直した点数は作り直さない。
  先回りの交差適合の 2 本は不要になった

### 未収束の印の読み（利用者の決定、spec.yaml の meta.amendments の 4 項目目）

切り出しの画像モデル（L = 12）の「最後の一割」を実装は 12 epoch 目だけで数えていた。最良が 11 epoch 目の run が 3 本
（rc1_crop_003 ×3 seed 42: 10→11→12 epoch 0.6495→0.6720→0.6633、rc1_crop_004 ×3 seed 123: 0.6716→0.6833→0.6766、
rc1_crop_006 H2: 0.5604→0.5817→0.5802）。利用者の決定で 11・12 epoch 目を数え（`plan.marked`: 最良の epoch > L − ceil(L/10)）、
延長は 12 ＋ 3 = 15 epoch、学習率を下げる位置は 10 のまま（`rc1_cropnet.py --milestone 10`）。元の run は最良の重みしか保存していないので最初から回す。

    $ bash tools/run_queue.sh queues/crop_ext3/cmds.txt 1 1 queues/crop_ext3   （22:11 JST、GPU 1）
      rc1_cropnet.py train --lr-scale 3.0 --seed 42 --epochs 15 --milestone 10   → rc1_crop_007_crop_lr3_E15_seed42

`plan.py cmds x2` が出す命令と同じ。比べる値は rc1_crop_003 の最良 0.6720。

### ほかのホストの準備（利用者の決定、spec.yaml の meta.amendments の 5 項目目）

延長で良くなった場合の切り出しの画像モデルの群の回し直しに備え、lecun と bengio を使えるようにした。

    $ ssh lecun / bengio nvidia-smi   → どちらも RTX A6000 × 2、compute の処理 0 件、VRAM 使用 20〜39 MiB（22:3x JST）

- 利用者の指示で、接続の直後に GPU 4 枚それぞれで VRAM の約 8 割（37.3 GiB）を確保して眠る処理を置いた（計算はしない）。
  bengio は `~/gpu_hold/hold.py`（bengio の .venv の torch）、lecun は torch が無いので `~/gpu_hold/hold_cudart.py`（/usr/bin/python3 から
  ctypes で libcudart の cudaMalloc を呼ぶ。何もインストールしていない）。PID: lecun 141236・141237、bengio 656189・656190
- 同期の対象（syncthing の folder）は両台とも `.claude`・`.codex`・`.agents`・`claude-sync`・repo（lecun `~/slocal/m2`、bengio `~/slocal2/m2`）だけ。
  写す先 `/home/ubuntu/rc1_remote/m2`（コードと仮想環境）と `/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda/`（andrew と同じ絶対経路）は同期の外
- andrew から写したもの: .git・src・scripts・docs/stage0/A1_fold_table.md・本契約の tools・COCO の重み・pyproject.toml（commit 23d1d17b の作業ツリー）、
  `rc1/data_{train,val}.npz`・`crops_{train,val}.u8`・`crops_*.json`、`.venv`（andrew と同じもの）
- W&B は offline。資格情報は写さない。`tracking.enabled()` は WANDB_API_KEY が空でないことだけを見るので、秘密ではない仮の値を置いて記録を有効にする（送信はしない）

### 延長の確かめの結果（23:04 JST）

    rc1_crop_007_crop_lr3_E15_seed42: 1〜12 epoch の val の値が rc1_crop_003 と全て一致（決定的に再現）。13・14・15 epoch 0.6602・0.6537・0.6589。
    最良は epoch 11 の 0.6719778331836407（rc1_crop_003 と同じ値）→ 延長が上回らない → 切り出しの画像モデルの群は 12 epoch のまま（aggregate.json の crop_ext_decision）

lecun・bengio は使わずに済んだ。利用者の回答（23:1x JST）: GPU の確保は「そのまま残す」（4 本とも稼働中、VRAM 38.5 GB 前後）、写したものは「消す」。
両台で `hostname` が andrew でないことを確かめてから `/home/ubuntu/rc1_remote`（6.5 GB）と `/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda`（16 GB）を消し、
lecun で自分が作った空のフォルダ（`~/slocal2/stage2pilot_store`・`~/slocal2`）を rmdir した。bengio の既存の stage2pilot_store の他の中身と repo には触れていない。

## G. 集計と選定（Task G）

    $ .venv/bin/python …/tools/plan.py results --out …/runs_index.json      → 218 run（試走 _smoke・_verify を含む。metrics の無い rc1_cls_037・038 は入らない）
    $ .venv/bin/python …/tools/aggregate.py                                  → selection rc1 R-HC・process TO 単独、j True、i 計画 137・完了 137・未完了 0
    $ .venv/bin/python …/tools/h_videos.py --out …/h_videos.json             → run の config 220・解析の JSON 18・置き場の JSON 4、読んだ動画 12 本、h_pass True、対照（04 を混ぜる）は落ちる
    $ .venv/bin/python …/tools/report.py                                     → REPORT.md 150 行、predictions_index.json 79 件

- 揺れの幅 w: 工程 0.0224（3 seed の揃った 21 構成）、検出 0.0014（2 seed の揃った 8 構成）。規則は plan_inventory.json（結果の前、16:40 JST）。
  グラフの空・D の腕は L1 と L2 で値が全く同じで、w の平均に二度ずつ入っている（規則どおり。読みは変わらない）
- 完了判定 i: 計画に無い完了の run 42 本は全て先回り（seed 123・456 の選ばなかった水準）。対照: 記録を一件（R-C ×1/3 seed 42）外した写しで未完了 1
- 完了判定 j: 保存した値から §9 をやり直すと同じ（R-HC、TO 単独）。対照: 選んだ構成の値を 1 下げた写しで R-all・vlm_pred に変わる
- 全 run の工程の値は、保存した確率から §2.1 の定義で計算し直した値と記録の値が一致（aggregate.json の record_matches が全て True）
- W2 の腕の集計に使った 57 本のうち 35 本は最良の epoch が 1。受け取り手の出発点（TO 単独の選んだ checkpoint、学習前の出力は TO 単独と一致）は epoch 0 で選定の候補に入らない

### 禁止領域の検査（最終、commit の前）

    $ make forbidden-check TASK=T-2026-12-07-reclass1-offline-ptower-folda
    → status pass、changed 51、violations 0、permitted 43（全て experiments/analysis/reclass1_offline_ptower_folda/ の allow_write による）、excluded 0

### 試験（pytest）

    $ python -m pytest tests/ -q（作業ツリー、fcc342a0 の前の状態）                    → 7 failed, 989 passed（25 分）
    $ git worktree add --detach <scratchpad>/wt_phase0 origin/phase0（third_party・outputs・.venv-relation-detr をリンク、PYTHONPATH=<wt>/src）
      python -m pytest tests/ -q                                                       → 8 failed, 972 passed, 16 skipped（25 分）
    共通の失敗 7 件（名前まで同じ）: test_engines::test_mmdet_trainer_eval_recipe_in_metrics、test_fetch_task::test_rejects_unknown_file_name、
      test_research_logger の 4 件、test_stage1_ptower_r3_dist::test_two_gpus_give_the_one_gpu_gradient_over_an_uneven_tail
    変更前だけの失敗 test_stage1_ptower_r3::test_only_the_stem_is_frozen_in_both_chains は、作業ツリーに版管理の外の COCO の重みが無い FileNotFoundError。
    作業ツリーは測った後に git worktree remove で消した

## 追加の測定: 確定の工程塔の手順のまま因果と offline を比べる（利用者の依頼 2026-12-07 23:5x JST、選定と計画には使わない）

依頼「これまでの工程塔と近い設定で、かつオフラインで、比較の可能な数字」「契約の結果に入れられない？」。
task-release の後に同期の抑止の目印を利用者の指示で外していたので、契約の分岐で作業を再開する前に、本契約の所有の記録（task_id・branch の 2 行）で
`.sync-pause` を置き直した（手順書「5. 実行する」の task-start を経ない場合の置き方。置く前の HEAD = 遠隔の先頭 = b6555271、同期による統合は入っていない）。

    $ git commit（tools/ptower_compare.py）                                → b4b899b6
    $ ptower_compare.py run --arch {TC,TO} --seed {42,123,456,789,1024}     → ptower_cmp_001〜010（O/ptower_compare/runs/phase1、各 10〜20 秒）
    $ ptower_compare.py summarize --out …/ptower_compare.json                → TC_42 が確定の工程塔の記録と全指標・epoch 8・打ち切り 18 で全桁一致
      macro Jaccard: 因果 0.7278 ± 0.0492、offline 0.8467 ± 0.0254、差 +0.1190（5/5 seed で offline が上）

- 道具は確定の工程塔の config.yaml を読み `scripts/stage1_ptower.py` の train をそのまま呼ぶ（repo の学習の道具は変えない）。TO は TeCNO の各層の causal を False にするだけ（16 層を確かめる assert）
- 読むのは load_fold の train と val だけ（`stage1_ptower.py:579`、parts の既定 = train・val）。config の data.videos の test の一覧は分割の記録で、読んでいない
- 同じ道具を契約の外（版管理の外の置き場、非公式）で先に一度回しており、契約の道具で回し直した 10 本と全指標が全桁で一致した（決定的）。先の 10 本は使っていない
- seed は回す前に 42・123・456・789・1024 と決めた（本契約の工程の 3 seed に 2 つ足した）

    $ make forbidden-check TASK=T-2026-12-07-reclass1-offline-ptower-folda（追加の測定の後）→ status pass、changed 55、violations 0、permitted 45
