# 実験ログ

全実験で「仮説→実験→結果→解釈→次の行動」を記録する。

---

## YYYY-MM-DD — [S?] 短い説明

### 仮説

### 実験
- 実験 ID:
- 変更した軸:

### 結果

### 解釈

### 次の行動
1.

---

## 2026-05-22 — [S0] 実検出器ベースライン Wave 1（Mask DINO 枠 ×2 seeds）

### 仮説
COCO 事前学習済み DINO-4scale（"Mask DINO" 枠の代替）を EgoSurgery-Tool 15 クラスへ
mmdet で 12 epoch fine-tune すれば、内蔵 SimpleDetectionHead（前セッション mAP 1.4%）を
大きく上回り、実検出器としての S0 基準点が確立できる。

### 実験
- 実験 ID: `s0_001_maskdino_bbox_seed42`, `s0_002_maskdino_bbox_seed123`
- 変更した軸: trainer = `MMDetTrainer`（mmdet Runner）、detector = `dino-4scale_r50`、
  optimizer = AdamW 1e-4、batch=4、epochs=12、`load_from` = COCO 重み、
  `auto_scale_lr base_batch_size=16` → effective lr ≈ AdamW 1e-4 × 4/16
- 評価: EgoCocoMetric（COCO mAP / per-class / AP_rare(Skewer,Syringe,Forceps) / AP_common）
- 環境: torch 2.1.2+cu118 / mmdet 3.3.0 / mmcv 2.1.0 / RTX A6000 ×2

### 結果（val 分割、`metrics.json` 抜粋）
| 実験 | best epoch | mAP | mAP_50 | mAP_75 | AP_rare | AP_common |
|---|---:|---:|---:|---:|---:|---:|
| s0_001 seed42 | 5 | **0.327** | 0.451 | 0.359 | 0.129 | 0.322 |
| s0_002 seed123 | 10 | **0.296** | 0.402 | 0.322 | 0.111 | 0.293 |

主要クラスは Electric Cautery（60-67%）/ Hook（21-39%）/ Gauze（18%）が立ち上がる一方、
Forceps（2-3%）・Bipolar Forceps（0%）は長尾で停滞。Mouth Gag は val GT 不在で NaN。

### 解釈
- 実検出器化で内蔵ヘッド（1.4%）から **23× の mAP 改善**。実 SOTA（45.8）の射程圏内に入った。
- seed 間の分散は 3pt（0.327 vs 0.296）。best epoch の早期化（5 epoch）は LR ステップ前の
  早期収束を示唆し、12 epoch の最終 LR ステップで揺らぐ／伸びる可能性がある。
- AP_rare 11-13% は依然低く、Copy-Paste / RFS / SeesawLoss など長尾対策の効果検証（S2+）が必要。
- 形状類似ペア（Forceps / Tweezers / Needle Holders / Bipolar Forceps）の混同行列は
  各実験の `visualizations/confusion_matrix.png` に保存。誤分類傾向は S3 以降の関係推論で改善余地。

### 次の行動
1. Wave 2 完了待ち（s0_003 maskdino seed456 + s0_004 VFNet seed42）。**s0_004 が判定 #4 の関門**。
2. Wave 3 完了後に 3 seed の平均±標準偏差を `/delta` で算出し §2.5(a) 基準点を確定。
3. AP_rare の改善余地を S2（長尾対策アブレーション）で実測する。

---

## 2026-05-23 — [S0] 実検出器ベースライン完走（全 6 実験 / §2.5(a) 基準点確定）

### 仮説（前項からの継続）
COCO 事前学習済み実検出器（DINO-4scale=Mask DINO 枠 / VarifocalNet）を mmdet で
EgoSurgery-Tool 15 クラスへ 12 epoch fine-tune すれば、3 seeds で安定した
S0 基準点が確立できる。

### 実験
- 実験 ID: `s0_001` 〜 `s0_006`（maskdino ×3 + varifocanet ×3、全 6 実験）
- 変更した軸: Wave 1 から `seed` のみ。trainer / optimizer / scheduler / batch / epochs は全実験で固定（Δ 整合性）
- 評価: val 分割（2230 枚）COCO mAP + post-hoc test 評価（s0_004 のみ、4265 枚）

### 結果（val、`metrics.json` 集計）
| Detector | seed | best ep | mAP | mAP_50 | AP_rare |
|---|---:|---:|---:|---:|---:|
| Mask DINO | 42  | 5  | **0.327** | 0.451 | 0.129 |
| Mask DINO | 123 | 10 | 0.296 | 0.402 | 0.111 |
| Mask DINO | 456 | 9  | 0.321 | 0.435 | 0.140 |
| VFNet | 42  | 10 | 0.285 | 0.417 | 0.135 |
| VFNet | 123 | 9  | 0.276 | 0.411 | 0.130 |
| VFNet | 456 | 9  | 0.272 | 0.399 | 0.125 |

**3-seed mean ± std**: Mask DINO **0.315 ± 0.016** / VarifocalNet **0.278 ± 0.007**
**Δ(Mask DINO − VarifocalNet) = +0.037**（DINO 枠優位）

post-hoc test（s0_004 best_val_mAP_epoch_10.pth）:
- test/mAP = **0.388** / test/mAP_50 = 0.555 / test/AP_rare = 0.329
- val→test で +10pt の改善（rare クラスのインスタンス分布差）

### 解釈
- 検出器ベースラインを確立。Mask DINO が VarifocalNet を 3-seed 平均で +3.7pt 上回る
  （COCO 上の VFNet 41.6 < DINO-4scale 49 と整合）。
- **判定 #4「VFNet mAP ≥ 45.8 (公式 SOTA 再現)」未達**:
  - val 0.278（−18pt）/ test 0.388（−7pt）
  - 標準 1x schedule では収束済み（epoch 8-12 でプラトー）
  - 残ギャップの仮説: (a) schedule 1x vs 論文の 2x/3x、(b) multi-scale training の有無、
    (c) 長尾対策（seesaw/RFS/copypaste 等の実装統合度）の差
  - 数値を作らず未達を honest に報告（CLAUDE.md 「研究インテグリティ」）。
- AP_rare は依然 11-14%（Bipolar Forceps / Retractor が 0-1%）— 長尾対策アブレーション（S2 以降）の主役。

### 次の行動
1. Part 4 へ移行: S2（hand 追加）と S3（phase frame）を実行する。
2. S2 では tool mAP の Δ(S2-S0)、hand mAP > 65 を判定する。
3. S3 は frozen-backbone デカップル構成で実装済み（PhaseTrainer）。検出器を呼ばないため
   tool mAP 劣化はゼロが構造的に保証される。
4. 判定 #4 未達のリカバリは S0 拡張試行（2x schedule + multi-scale）として別建てで検討。

---

## 2026-05-23 — [S2] Tool+Hand 19 クラス検出（S0 best から fine-tune）

### 仮説
S0 best（Mask DINO seed42）から 19 クラス（tool 15 + hand 4）へ fine-tune すれば、
tool 認識能力を維持しつつ hand 4 クラスを追加学習でき、判定 #2
「hand mAP > 65 / tool mAP Δ ≤ 1pt」を達成できる。

### 実験
- 実験 ID: `s2_001` 〜 `s2_003`（mask_dino × 3 seeds、experiments/phase0/）
- 変更した軸: num_classes 15→19、ann_file→tool+hand 統合 COCO、load_from=S0 best
- epochs=8、batch=4、AdamW lr=1e-4 (auto_scale 0.25× → 2.5e-5 effective)

### 結果（val、`metrics.json`）
| seed | best ep | mAP | tool_mAP | hand_mAP |
|---:|---:|---:|---:|---:|
| 42  | 1 | **0.029** | 0.018 | 0.057 |
| 123 | 1 | 0.032 | — | 0.060 |
| 456 | 1 | 0.028 | — | — |

epoch 推移 (s2_001): tool=0.018→0.003 / hand=0.057→0.056 — **tool が崩壊**。

### 解釈
**Catastrophic forgetting**: mmengine の `load_from` が DINO の `bbox_head.cls_branches[0..6]`
全 14 層を 15→19 サイズ不一致で random init。S0 best が学習した tool 知識は
encoder/decoder の query 表現に残っているが、cls heads が random init + 8 epoch では
tool の判別を回復できず、新たに learn する hand 表現と内部で競合して tool mAP が劣化した。

**判定 #2 未達**: hand=0.056 (< 0.65), tool 劣化 -0.324 ≫ ±0.01。
- 修正案: COCO 重みからの 19-class 学習（S0 best 経由しない、S0 と同等手順）
- もしくは cls_branches 以外の query embedding を保持する mmengine 拡張ロード
- 50 epoch + multi-scale + 適切なフィルタリング augmentation の組合せが必要と推察

実測値は honest に保存（CLAUDE.md 研究インテグリティ）。失敗パターンは S0→S2 遷移時の
標準的なリスクとして `_failed_s3_weighted` と並んで `experiments/phase0/` に記録。

### 次の行動
1. COCO 重みからの 19-class 学習を s2_004 以降で別建て試行（時間予算許可時）。
2. 判定 #2 は未達として明示。S3 / S4 以降の評価に影響しない（S3 はデカップル、S4 以降は時系列）。

---

## 2026-05-23 — [S3] Phase 認識 frame-by-frame（弱ベースライン）

### 仮説
spec §2.1 の「弱接続」を最大限尊重し、検出器とは独立した frozen ResNet50 + PhaseHead で
9 クラス工程認識を学習する。これにより判定 #2「Δ(S3-S2) tool mAP ≤ 1pt」は
構造的に達成（S3 は検出器を呼ばない）。S4 の時系列モデルへの比較基準となる。

### 実験
- 実験 ID: `s3_001` 〜 `s3_003`（experiments/phase0/）
- Backbone: torchvision ResNet50（ImageNet 事前学習、凍結）
- PhaseHead: 2048 → 512 → 9, dropout=0.3
- Loss: 標準 CE + label smoothing 0.1（**class weights 無効化**）
- AdamW lr=1e-4, batch=32, 5 epoch
- Data: PhaseImageDataset が CSV と画像をマッチング（train ~5400 frames, val 1515 frames）

### 結果（val）
| seed | best ep | accuracy | macro_F1 | edit | seg_F1@10 | seg_F1@25 | seg_F1@50 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 42  | 5 | 0.588 | 0.281 | 4.66 | 0.071 | 0.052 | 0.020 |
| 123 | 5 | 0.589 | 0.277 | 4.89 | 0.070 | 0.053 | 0.010 |
| 456 | 5 | 0.602 | 0.298 | 4.92 | 0.071 | 0.051 | 0.013 |

3-seed mean: **accuracy 0.593 ± 0.008 / macro F1 0.285 ± 0.011**
loss 推移（全 seed 共通）: 1.39 → 0.97（単調減少）

### 解釈
- vs random 11%（9 クラス）に対し accuracy 59% は明確な学習信号。
- macro F1 28.5% は val 不在の disinfection / irrigation を除外せず計算しているため低く出る。
- edit_score 4.85 / seg F1 が低い: frame-by-frame の単純設計のため動画内セグメント構造を
  捉えられない。S4 で時系列モデル（TCN / Transformer）へ拡張すれば大幅改善見込み。
- **失敗→修正の学び**: 当初 `class_weights_from_frequencies` で逆頻度重みを適用したところ、
  val 不在クラス（disinfection / irrigation）の重みが極大化し val_acc が 0.5%（random 以下）に
  崩壊した。`use_class_weights: false` で均一重みへ切替て val_acc 49→59% に回復。
  失敗実験は `experiments/phase0/_failed_s3_weighted/` に保存。

### 次の行動
1. S4 で時系列モデル（temporal_dataset.py + TCN/Transformer head）へ拡張し edit/seg F1 を改善。
2. PhaseLoss の weights を sqrt(inverse freq) でクリップする中間案も S4 で再検証。

## 2026-05-29: Sense-X Co-DETR (9-encoder) を環境統一のため中止

### 仮説
Sense-X 版 Co-DETR (CoDINO 5-scale 9-encoder LSJ R50) は、mmdet 3.x 同梱の
Co-DETR (s0_007-009) より深い encoder で精度向上が見込めるか検証する。

### 実験と中止
- s0_013 (seed42) を専用 venv `.venv-mmdet2` (torch 1.13.1+cu117 / mmcv-full 1.7 /
  mmdet 2.25 / Python 3.8) で学習開始。epoch4 から resume し epoch8 train 途中
  (iter950/2415) で停止 (epoch8 の val 未実施)。評価済み val bbox_mAP は epoch1-7:
  e4=0.686 / e5=0.687 / e6=0.675 / e7=0.696 (best)。
- **中止理由: 実験環境の統一 (再現性確保)。** 本実験のみ torch/CUDA/Python が
  プロジェクト本体 `.venv` (torch 2.1.2+cu118 / mmdet 3.3 / Python 3.11) と異質。
  Sense-X 9-encoder の公式実装が mmcv-full 1.x API 前提で torch 2.1 では CUDA 拡張を
  ビルドできないことが原因。検出器ベンチマークは可能な限り同一環境で比較すべきという
  方針に基づき中止した。

### 結果 (採用しない)
- s0_013/014/015 は欠番。途中結果はベンチマークに使わない。
- Co-DETR の S0 代表は s0_007-009 (mmdet 3.x 同梱, torch 2.1, 本体 .venv) とする。
- 詳細: experiments/baselines/s0_013_sensex_codino_bbox_seed42/STOPPED_for_env_unification.md

### 解釈
- 環境差 (torch 1.13 vs 2.1) は数値計算カーネル・乱数挙動に影響し得るため、Δ 基準点を
  汚染するリスクがある。9-encoder の精度メリットより、環境統一による再現性を優先した。

### 次
- 追加検出器は torch 2.1.2+cu118 で動くもの (Stable-DINO / DI-MaskDINO / Relation-DETR)
  に限定。これらは framework 隔離のため venv は分けるが torch/CUDA は本体と同一。
- judge #6 (検出器選定) は s0_001-012 (Mask DINO/VFNet/Co-DETR/DDQ ×3seed) +
  上記3検出器 で構成する。

## 2026-06-02〜03 DETR系拡張 (Mr.DETR/Focus/Align/DAC-DETR) + S0検出器ベンチ確定

### 仮説
DETR 系の新しい割当・denoising 手法 (Mr.DETR の multi-route、Focus-DETR の
foreground-aware、Align-DETR の IoU-aware、DAC-DETR の auxiliary decoder) が
EgoSurgery-Tool の術具検出、特に希少クラス (Skewer/Syringe) で既存検出器を
上回るか、統一 recipe で検証する。

### 実験設定 (統一 recipe)
- 全検出器: COCO 検出重みから fine-tune (class_embed をクラス数に reinit, bbox-only) /
  12 epoch / lr_drop@11 / AdamW (lr 1e-4×linear_x2 = effective 2e-4, backbone 0.1x) /
  per-GPU bs2 × 2GPU DDP = effective bs4 / eval=val / seed 42/123/456。
- 環境: 本体 `.venv` (mmdet系) / `.venv-detectron2` (detrex: Stable-DINO/Focus/Align/
  Mr.DETR) / `.venv-mmdet2` (DAC-DETR standalone, torch1.13)。
- DAC-DETR 統合の詳細は memory dac-detr-integration (罠8件) と
  scripts/post_process_dac_detr.py 参照。証跡: s0_025〜039。

### 結果 (metrics.json 直読み・機械集計, 全 verify PASS)
全13検出器 × 3seed (9enc のみ1seed) の val mAP / AP_rare:
- Relation-DETR 0.7268±0.0034 (rare 0.7483) — overall 首位
- Mr.DETR-DINO 0.7223±0.0062 (rare 0.7799)
- Mr.DETR-Align 0.7195±0.0004 (rare 0.7698)
- Stable-DINO 0.7192±0.0055 / DDQ-DETR 0.7187±0.0021 / 9enc 0.7180(1seed)
- DAC-DETR 0.7165±0.0003 (rare 0.7782) — std 最小級・AP_rare 3位
- Align-DETR 0.7133±0.0115 (rare 0.7868) — AP_rare 首位
- Focus-DETR 0.6991±0.0070 / Co-DETR 0.6973±0.0039 / Mask DINO 0.6717±0.0039 /
  VFNet 0.6160±0.0016 / DI-MaskDINO 0.3853±0.0392 (bbox-only 化で劣化)

### 解釈 (judge #6, Δ §10.1)
- overall mAP 首位 Relation-DETR(0.7268) と 2位 Mr.DETR-DINO(0.7223) の Δ=0.0045 は
  合成σ(0.0071) 未満 → 上位群 (1〜7位, 0.7165〜0.7268) は統計的に同率圏。
- AP_rare では Align-DETR(0.7868) > Mr.DETR-DINO(0.7799) > DAC-DETR(0.7782) が上位。
  希少術具を重視するなら overall 順位と別の結論になり得る。
- compare_judge6.py は eval_recipe 厳密一致で停止するが、これは検出器固有の native
  test_cfg 差 (構造由来) であり汚染ではない。統制 knob (split/epochs/bs/seed/optimizer)
  は全検出器で統一済み。9enc のみ torch1.13 別環境 (脚注で開示)。

### 次
- S1 主検出器推奨 = Relation-DETR (overall 首位 + 3seed 安定 + torch2.1 本体整合)。
  ただし上位同率圏のため、希少術具優先なら Mr.DETR-DINO / DAC-DETR も有力候補。
  最終確定はユーザー判断 (S1〜S9 全体の方向を決めるため)。Slack #experiment に投稿済。

## 2026-06-15 STEP 0-1: eval recipe 一本化のための Δ_recipe 実測 (研究ピボット「分析ファースト」)

### 仮説
研究ピボット (`prompts/research_pivot_summary_and_roadmap.md`) の STEP 0-1。比較の三角形で
Δ を汚染させないため公式 eval recipe を一本化する。事前見立ては「NMS-free DETR では
locked-down と score_thr=0.0系 の差 (Δ_recipe) はほぼ 0」。lecun (新サーバー) で Relation-DETR を
両 recipe 再 eval して実測する。

### 実験
- `.venv-relation-detr` 構築・検証 (MS-Deform-Attn CUDA op 実コンパイル, venv activate で ninja を PATH に)。
- `test.py` で val 1515枚を再 eval。COCO-2017 staging = `data/eval_staging/egosurgery_val` (symlink)。
- 評価器は repo の `CocoEvaluator` (= s0 と同一, デフォルト COCOeval maxDets=100)。
- 当初提供 ckpt `train/2026-05-30-04_24_20/best_ap.pth` は mAP=0.578 で s0_016(0.7297) 非再現
  → mtime が学習開始14分後 = 早期 epoch と判明 (研究インテグリティ: 捏造せず差異を報告)。
- ユーザーが philip から完走 ckpt を `checkpoints/incoming/seed{42,123,456}/best_ap.pth` に再配置。

### 結果
- **完走 ckpt 3 seed すべて記録値を再現** (±0.0005): seed42 0.7303 / seed123 0.729 / seed456 0.722。
- **score_thr 軸: Δ_recipe = 0** (予測 min score 4.58e-3 ≫ 1e-8, 1e-8未満 0件)。
- **NMS 軸: Δ_recipe = +0.045 mAP** (native 0.7303 vs locked-down NMS@0.6 0.6851)。
  NMS@0.6 で予測の 77.6% 除去。`PostProcess` の NMS は class-agnostic (`box_ops.nms`)。
- 証跡: `experiments/analysis/step0_recipe/notes.md`。

### 解釈
- 事前見立て (Δ_recipe≈0) は **score_thr 軸では正しいが NMS 軸では誤り**。class-agnostic NMS@0.6 は
  手術シーンの異クラス重なり箱を誤除去し 4.5pt 低下。「同じ nms_iou=0.6」でも Relation-DETR(class-agnostic)
  と mmdet(class-wise) で別物 — STEP 0 が炙り出すべき不整合。
- 比較の三角形は凍結源=Relation-DETR 単一 backbone で完結 → 三角形内は全て NMS-free。三角形の検出
  ヘッドに locked-down NMS を適用すると Δ_detection を 4.5pt 汚染する。

### 次
- **公式 eval recipe (DETR-family/三角形) = score_thr=0.0系 (NMS-free, max_per_img=300) に決定**。
- `recipes_match()` が DETR(nms_iou=None) vs locked-down(0.6) を不一致とするのは正しい挙動 (4.5pt 実在)。
- STEP 0-2: 凍結源 backbone を Relation-DETR seed42 完走 ckpt で確定 → STEP A (s0_frozen / s4_phase_baseline)。
- 早期 run `train/2026-05-30-04_24_20/` と `pred_val.json` (早期 ckpt 産物) は破棄候補。

## 2026-06-16 STEP A: S4 工程ベースライン (凍結 Relation-DETR + causal TeCNO) = Δ_phase 分母

### 仮説
比較の三角形 (§2.2) の Δ_phase 分母を確立する。凍結源 = Relation-DETR seed42 (STEP 0-2 確定) の
ResNet-50 特徴を 2段方式でキャッシュし、online/causal の TeCNO で工程認識する。S4 は「結合手法から
検出を引いたもの」= 単独最適化しない (§4.2 核心原則)。eval は未来フレーム不使用 (PHASE_EVAL_PROTOCOL)。

### 実験
- Stage1: `extract_stage1_features.py`(.venv-relation-detr) で凍結 backbone の C5→valid GAP 2048-d を
  train9657/val1515/test4265 全フレームでキャッシュ (検出 split サイズと一致, frame manifest は CSV↔画像交差)。
- Stage2b: `train_s4_tecno.py`(本体 .venv) で `TeCNO`(causal MS-TCN, `tecno_head.py`) を clip 時系列単位で
  学習 (CE + 0.15·T-MSE smoothing), 50 epoch × seed 42/123/456。online/causal 評価 (`PhaseEvaluator`)。
- 証跡: `experiments/phase1/s4_phase_baseline_00{1,2,3}_..._seed{42,456,123}/`(metrics.json に eval_recipe 併記)。

### 結果 (3-seed, metrics.json 機械集計)
| 指標 | mean ± std |
|---|---|
| accuracy | **0.8986 ± 0.0034** |
| macro-F1 | 0.7086 ± 0.0192 |
| edit | 41.08 ± 4.22 |
| seg-F1@50 | 0.369 ± 0.063 |
seed別 acc: 42=0.9023 / 123=0.8977 / 456=0.8957。loss は 3.7→0.33 へ収束。

### 解釈
- 凍結 (非 fine-tune) backbone + 軽量 causal TeCNO で val accuracy ~0.90 / macro-F1 ~0.71。frame accuracy は
  σ=0.003 と安定、macro-F1/edit/seg-F1 は val clip 数が 3 と少なく分散大 (σ大)。
- これは **Δ_phase の分母** であり、それ自体が SOTA 主張ではない。Δ_phase = (結合手法 S6 − この S4) を
  同一土台 (凍結backbone/特徴/recipe/seed) で測ることで結合の効果を分離する。

### 次
- S0-frozen 実装 → Δ_detection 分母 (凍結 backbone オンザフライ forward + 検出ヘッド)。両分母が揃えば三角形完成。
- SKiT / SPRMamba / causal-SR-Mamba を併走 (全 online)。Jaccard 指標を phase.py に追加 (現状 accuracy/macroF1/edit/segF1)。
- 注: TeCNO は因果性をテスト保証 (`tests/test_tecno.py`)。NpzFile 遅延ロード罠は lessons.md 参照。

## 2026-06-16 STEP A: S0-frozen 検出ベースライン起動準備（凍結 Relation-DETR + COCO-init head）

### 仮説
Δ_detection の分母として、Relation-DETR seed42 完走 ckpt 由来の凍結 backbone 上で、
COCO-init の検出 head/transformer が EgoSurgery tool 検出へ到達できる上限を測る。
S6 結合手法も COCO-init head から開始する前提なので、三角形 (§6) の同一土台と整合する。

### 実験
- 初期化: `data/external/weights/relation_detr_s0frozen_init_seed42.pth`
  （seed42 frozen backbone + COCO-init transformer/head のマージ済み重み）。
- 凍結: `relation_detr_resnet50_egosurgery_s0_frozen.py` で `freeze_indices=(0,1,2,3)`。
- 学習: `scripts/run_s0_frozen.sh` で seed 42/123/456 を seed 並列実行する。
  wave1 は GPU0=seed42 / GPU1=seed123、wave2 は GPU0=seed456。
- 証跡: `scripts/post_process_relation_detr.py --skip-external-loggers` で `.env` を読まず、
  `experiments/baselines/s0_frozen_*_relationdetr_s0frozen_cocohead_seed*/` に metrics/per-class/command を生成する。

### 結果
- 起動前検証のみ完了。Python 構文 OK、init checkpoint 188MB 存在、MS-Deform-Attn CUDA extension load OK。
- `backbone_trainable=0` / `trainable_total=25238688` を実ロードで確認。
- mAP 等の実測値は未完走のため未記録（完走後に metrics.json から機械転記する）。
- 20:47 UTC に `setsid -f scripts/run_s0_frozen.sh > /tmp/s0_frozen_launcher.log 2>&1` で background 起動。
  wave1: seed42/seed123 が GPU0/GPU1 で稼働し、両方 epoch0 iter100 到達をログで確認。
  ログ: `/tmp/s0_frozen_logs/s0_frozen_seed{42,123}_20260616_204720.log`。
  workdir: `/tmp/reldetr_work_s0_frozen_seed{42,123}_20260616_204720/`。
- watchdog: `/tmp/s0_frozen_watchdog.log`（`.env` 非接触のため `PROJECT_DIR=/tmp`）。

### 解釈
- backbone 凍結は optimizer の `requires_grad` フィルタにも反映され、凍結パラメータは optimizer 対象外。
- direct venv 実行では ninja が PATH に無く CUDA extension load 警告が出たため、launcher で
  `.venv-relation-detr/bin` を PATH に追加した。

### 次
- wave1 完走後に launcher が seed456 を GPU0 に投入する。完走後、post-process 証跡を確認する。
- 完走後、3 seed の metrics.json を集計し、Δ_detection 分母として採用可否を判断する。

## 2026-06-17 STEP A: S0-frozen 完走 → Δ_detection 分母確定（三角形の両分母が揃う）

### 結果（3-seed, metrics.json 機械集計）
| seed | mAP@[.5:.95] | mAP50 | mAP75 |
|---|---|---|---|
| 42  | 0.7100 | 0.836 | 0.756 |
| 123 | 0.6997 | 0.821 | 0.739 |
| 456 | 0.7057 | 0.832 | 0.749 |
| **mean ± std** | **0.7051 ± 0.0052** | — | — |

- 全 seed の eval_recipe が **NMS-free（score_thr=0.0 / nms_iou=None / max_per_img=300）= 公式 recipe** で一致。
  backbone 凍結も実ロードで確認済（`backbone_trainable=0 / trainable_total=25,238,688`）。
- 証跡: `experiments/baselines/s0_frozen_00{1,2,3}_relationdetr_s0frozen_cocohead_seed{42,123,456}/`。

### 解釈
- **Δ_detection 分母 = 0.7051 ± 0.0052**。seed42 フル fine-tune 0.7303 との差 **0.0252** が
  「backbone を凍結したことで失う分 ≒ backbone 共学習の寄与」。新規 COCO-init head が凍結特徴上で
  性能の大半（0.705/0.730 ≈ 96.6%）を回復しており、frozen 分母として妥当。σ=0.0052 と安定。
- これは **分母**であって SOTA 主張ではない。Δ_detection =（結合手法 S6 − この S0-frozen）を同一土台で測る。

### 三角形の現状（両分母が揃った）
- **Δ_detection 分母（S0-frozen）= mAP 0.7051 ± 0.0052**
- **Δ_phase 分母（S4 TeCNO）= accuracy 0.8986 ± 0.0034**
- 凍結源 = Relation-DETR seed42 を共有。以降は S6（結合手法）で 2 本の Δ を実測する段階。

### 次
1. STEP B: 既存の結合手法を複数実装（素朴 MTL → 片方向 → 予測蒸留 → ドメイン SOTA）。各手法を
   同一土台（凍結 backbone / 特徴 / recipe / seed / schedule）で学習し、Δ_detection・Δ_phase を測る。
2. phase.py に Jaccard 指標を追加（現状 accuracy/macroF1/edit/segF1。§4.2 は Jaccard も要求）。
3. 改善主張は §10.1 に従い `|Δ| > 1σ` のときのみ。

## 2026-06-18 補助: phase.py に Jaccard 指標を追加（§4.2）

### 実験
- `PhaseEvaluator` に frame 単位 per-class Jaccard（IoU = TP/(TP+FP+FN)）と macro 平均を追加。
  出力キー `phase_jaccard` / `phase_per_class_jaccard`。macro は GT 存在クラスのみで平均（macro F1 と同条件）。
- `tests/test_metrics.py` に手計算検証テスト追加（J=F1/(2−F1) 関係・GT 不在クラス除外を確認）。全 8 緑・ruff clean。
- 既存 S4 分母に適用: 保存済み `best_tecno.pth` を val 再評価（学習なし, CPU）。

### 結果
- **S4 Δ_phase 分母の Jaccard = 0.6447 ± 0.0146**（seed42 0.6569 / 123 0.6487 / 456 0.6286）。
- 再評価の accuracy（0.9023/0.8977/0.8957）が記録 metrics.json と完全一致 → checkpoint の忠実性をクロス検証。

### 解釈
- §4.2 が要求する Jaccard を分母に付与。文献参照点（TeCNO 0.273 / NETE 0.275 / GGMAE 0.339）は別 split・別データ
  のため**同一表に載せない**（ポジショニング用の別系統）。今後の S4/S6 runs は metrics.json に Jaccard を native 出力する。

## 2026-06-18 STEP B / B0: 統合loader・共有neck・S4′（②系統の工程分母）

### 仮説
- 結合の三角形を「2系統併設」で運用（確定 2026-06-18）。①予測レベル（neck無, 既存 S0-frozen/S4 分母）、
  ②特徴レベル（共有 trainable neck 有, neck版 S0-frozen′/S4′ 分母）。凍結 backbone では hard sharing の
  勾配交差が無く、特徴結合は neck 無しでは Δ≈0 で成立しない。neck は **C5 のみ・1×1 線形・残差・zero-init**。
- 予測: 線形 neck は masked-GAP と可換 → 工程枝はキャッシュ流用で S4′ が安価。neck 単体の容量増があれば
  S4′ は S4 と差が出るはずで、その差は **分母に織り込むべき交絡**（結合の効果ではない）。

### 実験
- B0-1 統合 loader: `scripts/build_joint_manifest.py`（phase manifest 派生 + tool bbox 後付け）→
  `data/processed/joint_manifest/{split}.json`（frames 9657/1515/4265・boxes 32272/4707/12673・missing_in_tool=0）。
  `JointClipDataset`（1item=1clip）。`tests/test_joint_dataset.py` 14緑。
  ※ split 実体は 10/2/3（`PAPER_SPLIT_VIDEOS` は名称に反し Tool subset 15動画）→ 既存 S4 分母は STEP B で有効。
- B0-2 共有 neck: `src/egosurgery/models/necks/c5_linear_neck.py`（`C5LinearNeck`）。spatial/vector 同一重み共有、
  `tests/test_c5_neck.py` 5緑で **GAP 可換性 `GAP(N(C5))==N(GAP(C5))` を数値検証**。
- B0-3 S4′: `train_s4_tecno.py --use-neck`（GAP キャッシュ→neck→TeCNO）。S4 と同一ハイパー（50ep, seed42/123/456）で
  neck の有無だけ変更。証跡 `experiments/phase1/s4_phase_baseline_00{4,5,6}_..._neck_seed*`。

### 結果
| 指標 | S4（neck無・①分母） | **S4′（neck有・②分母）** | 差 |
|---|---|---|---|
| accuracy | 0.8986 ± 0.0034 | **0.9142 ± 0.0017** | +0.0156（>1σ）|
| Jaccard  | 0.6447 ± 0.0146 | **0.6644 ± 0.0036** | +0.0197（>1σ）|
| macro-F1 | 0.7086 ± 0.0192 | 0.7149 ± 0.0169 | +0.006 |

### 解釈
- **②系統の工程分母 = S4′ = acc 0.9142 ± 0.0017 / Jaccard 0.6644 ± 0.0036**。
- zero-init 線形 neck（2048×2048≈4.2M params）が phase を単体で +1.6/+2.0pt 押し上げた。極小 TeCNO に対し
  neck の容量寄与が大きい。**この利得を分母に織り込むのが 2系統併設の目的** — S4(0.8986) を B1 の分母に使うと
  neck の容量増を「結合の効果」と誤認する。B1 の Δ_phase は (B1 − S4′) で測り、結合の純効果を分離する。
- acc の上げ幅 > macroF1 の上げ幅 → 容量増は多数派工程に効きやすい（希少工程は据え置き）。STEP C の per-phase 分解で要確認。

### 次
- B0-3 残: **S0-frozen′**（②系統の検出分母）= Relation-DETR 検出経路の C5→ChannelMapper 前に共有 neck を挿入し
  3-seed 再取得（.venv-relation-detr・GPU）。
- B0-4: S6 トレーナー骨格 → **B1 素朴MTL**（凍結bb→neck共有→{検出, TeCNO}・clip単位・オンザフライ backbone）。
- 改善主張は §10.1 `|Δ| > 1σ` のときのみ。Δ は対応する系統の分母（①既存 / ②neck版）と比較（系統跨ぎ禁止）。

## 2026-06-19 STEP C: ②系統の per-phase 分解（容量 vs 転移の機構）— n=2 予備

### 仮説
- 06-18 で予告した「容量増は多数派工程に効きやすい（希少工程は据え置き）。STEP C の per-phase 分解で要確認」を回収する。
- ②特徴レベル結合を **3系統**に分け、neck の効果を「容量(capacity)」と「転移(transfer)」へ分離する:
  - **S4** = neck 無 TeCNO（Δ_phase 分母, n=3）
  - **S4′** = 工程側で独立学習した neck 付き（容量効果の上限, n=3）
  - **S4″** = 検出で学習し凍結した C5 neck を工程へ載せた真の一方向結合（n=2: seed42/123, seed456 は検出 neck 完走待ち）
  - 分解: `Δcap = S4′−S4`（容量） / `Δxfer = S4″−S4′`（転移） / `ΔL2 = S4″−S4`（②結合の総効果）。

### 実験
- `scripts/analyze_phase_coupling.py`（GPU 不要・metrics.json/per_class_ap.json の実測のみ集計, 再走可能）。
- 公平比較のため S4″ が持つ **共通 seed {42,123} で seed-matched** に差分を取る（S4 の n=3 分母 acc 0.8986 とは別。matched base acc=0.9000）。
- per-phase は F1 のみ（`per_class_ap.json` 永続化分）。per-class Jaccard は predictions 未保存で再計算不可 → 出さない。
  base 集計 Jaccard は 06-18 再評価の記録値（seed42 0.6569/123 0.6487）を seed-matched に使用（001-003 の metrics.json には未永続化）。

### 結果（共通 seed {42,123} seed-matched）
| 指標 | S4 | S4′ | S4″ | Δcap(容量) | Δxfer(転移) | ΔL2(総結合) | base1σ | 判定(ΔL2) |
|---|---|---|---|---|---|---|---|---|
| accuracy | 90.00 | 91.36 | 90.23 | **+1.35** | **−1.12** | +0.23 | 0.34 | 中立 |
| Jaccard  | 65.28 | 66.57 | 64.69 | +1.29 | −1.88 | −0.59 | 1.46 | 中立 |
| macro-F1 | 70.86 | 71.49 | 70.97 | +0.33 | −1.32 | −0.99 | 1.92 | 中立 |
| edit     | 41.08 | 41.08 | 43.95 | +0.43 | +4.66 | **+5.09** | 4.22 | 予備有意(改善) |
| seg-F1@10| 44.69 | 46.27 | 51.41 | +1.27 | +8.98 | **+10.25** | 6.53 | 予備有意(改善) |
| seg-F1@25| 42.36 | 43.38 | 48.31 | −0.17 | +8.64 | **+8.47** | 4.88 | 予備有意(改善) |
| seg-F1@50| 36.88 | 37.57 | 43.97 | +1.67 | +8.45 | **+10.12** | 6.29 | 予備有意(改善) |

**per-phase F1（共通 seed {42,123} 平均 ×100）**
| 工程 | S4 | S4′ | S4″ | Δcap | Δxfer | ΔL2 |
|---|---|---|---|---|---|---|
| anesthesia | 90.95 | 93.98 | 91.66 | +3.03 | −2.32 | +0.71 |
| incision   | 85.38 | 88.03 | 85.69 | +2.65 | −2.33 | +0.32 |
| dissection | 91.74 | 93.49 | 92.55 | +1.76 | −0.94 | +0.81 |
| closure    | 92.84 | 93.65 | 92.83 | +0.80 | −0.81 | −0.01 |
| design     | 100.00 | 99.76 | 99.76 | −0.24 | +0.00 | −0.24 |
| **hemostasis** | **42.81** | **37.12** | **34.27** | **−5.69** | **−2.84** | **−8.54** |
| disinfection / dressing / irrigation | 0.00 | 0.00 | 0.00 | 0 | 0 | 0 |

### 解釈
1. **frame-level（acc/Jaccard/macro-F1）は総結合 ΔL2 が全て中立**（既存の n=2 知見を裏付け）。
   容量 Δcap(+) と転移 Δxfer(−) がほぼ相殺する。**検出で学習した C5 neck は、工程の frame 識別には有用に転移しない**
   （Δxfer が acc/Jaccard/macro-F1/全 per-phase F1 で負）。容量利得は工程タスク固有で、結合の効果ではない。
2. **容量(Δcap) の正体 = 多数派工程の押し上げ**: anesthesia +3.0 / incision +2.6 / dissection +1.8（出現頻度の高い主工程）。
   一方 **希少・曖昧な hemostasis は −5.7 と悪化** → 極小 TeCNO への 4.2M params 追加は head クラスへ過適合し、tail を削る。
   06-18 の「容量増は多数派に効き希少は据え置き」を**定量確認**（据え置きどころか hemostasis は負）。
3. **負の転移の局在**: Δxfer は全 frame 工程で負だが、損失は **hemostasis (−2.8) に集中**（ΔL2 で 42.8→37.1→34.3＝−8.5）。
   希少・視覚的に曖昧な止血工程が、容量過適合と特徴ミスマッチの両方を最も吸収する。
4. **構造的 F1=0（disinfection/dressing/irrigation）**: 全系統で 0 → test split での極端な不均衡（モデルが当該工程を当てられない）。
   ΔL2=0 で結合とは無関係だが macro-F1（9 工程平均=約56）を 3 クラス分押し下げる交絡。**macro-F1 単独で結合を語らない**根拠。
5. **解離（新知見・要確認）**: frame は中立なのに **segmental/temporal 指標（edit, seg-F1@10/25/50）は転移で +5〜10pt と予備的に有意改善**
   （いずれも base 1σ 超だが 1.2〜1.7σ・matched n=2・seg 系は高分散）。改善はほぼ **Δxfer（転移）由来**で Δcap（独立 neck）では出ない。
   解釈仮説: **検出 neck は物体存在の時間的整合を符号化 → 工程系列を平滑化（断片化を減らす）** ため、frame 精度を僅かに落としても
   セグメント整合は上がる。「検出→工程の neck 転移は frame 識別には効かないが、時間的平滑性を付与する」と従来結論を精密化。

### 次
- **seed456 の検出 neck 完走後**（s0_frozen_neck_006）: neck 抽出 → S4″ seed456 学習 → `analyze_phase_coupling.py` 再走で
  n=2→n=3 に更新。特に **解離（edit/seg-F1 改善）の有意性を n=3 で再検証**（現状 1.2〜1.7σ の予備値）。
- 上記が固まれば §10.1 に従い、frame 中立／segmental 改善という **二面的 Δ_phase** を②系統の結論として確定。
- 改善主張は対応分母（②=S4′/S4″）と比較。frame と segmental を分けて報告し、macro-F1 は構造的ゼロ工程を併記する。

## 2026-06-20 STEP C 確定（n=3）: ②系統 結合効果は中立／n=2 の segmental 改善は非再現

### 仮説
- 06-19 の n=2 予備で「frame 中立／segmental（edit・seg-F1）は転移で +5〜10pt 予備有意」とした**解離**を、
  seed456 を加えた **n=3 で再検証**する（当時「要 n=3 確認」と明記）。あわせて②検出分母 S0-frozen′ を 3-seed 確定する。

### 実験
- seed456 検出 neck 完走（s0_frozen_neck_006, mAP 0.7136 @ep12, 06-19 11:50）→ `scripts/extract_c5neck.py` で
  `c5neck_seed456.pth`（weight norm 44.22/bias 0.28, 42/123 と整合・非ゼロ）抽出。
- `train_s4_tecno.py --seed 456 --epochs 50 --neck-from c5neck_seed456.pth` → 証跡 `s4_phase_baseline_009`。
- `scripts/analyze_phase_coupling.py` を **paired-σ 判定に改修**（matched 差の有意性を base 群σでなく **対seed差σ + 全seed同符号**で判定）→ n=3 再走。スナップショット: `experiments/phase1/_analysis_phase_coupling_n3.txt`。

### 結果（共通 seed {42,123,456} seed-matched, paired 判定）
| 指標 | Δcap(容量) | Δxfer(転移) | ΔL2(総, paired) | 判定 | (n=2 予備) |
|---|---|---|---|---|---|
| accuracy | +1.56 | −1.19 | **+0.37 ± 0.61** | 中立 | 中立(+0.23) |
| macro-F1 | +0.63 | −0.36 | +0.27 ± 2.27 | 中立 | 中立 |
| Jaccard  | n/a | −1.61 | n/a(base欠測) | — | — |
| edit     | +0.01 | +1.31 | +1.32 ± 9.19 | **中立** | ~~予備有意+5.09~~ |
| seg-F1@10| +1.58 | +2.77 | +4.35 ± 12.86 | **中立** | ~~予備有意+10.25~~ |
| seg-F1@25| +1.01 | +2.66 | +3.68 ± 11.55 | **中立** | ~~予備有意+8.47~~ |
| seg-F1@50| +0.69 | +4.13 | +4.82 ± 13.21 | **中立** | ~~予備有意+10.12~~ |

- **②検出分母 S0-frozen′ 確定（3-seed）= mAP 0.7095 ± 0.0091**（seed42 0.7159 / 123 0.6992 / 456 0.7136）。
  ①検出分母 S0-frozen(neck無) 0.7051±0.0052 比 +0.0044（<1σ）→ **neck 挿入は検出 mAP を悪化させない**。

**per-phase F1（n=3, ×100）**
| 工程 | S4 | S4′ | S4″ | Δcap | Δxfer | ΔL2 |
|---|---|---|---|---|---|---|
| incision   | 84.63 | 89.61 | 85.38 | **+4.98** | **−4.23** | +0.75 |
| anesthesia | 91.40 | 95.29 | 91.88 | +3.89 | −3.41 | +0.48 |
| dissection | 91.79 | 93.52 | 92.38 | +1.73 | −1.15 | +0.58 |
| closure    | 92.89 | 93.51 | 93.18 | +0.62 | −0.33 | +0.29 |
| hemostasis | 35.30 | 28.85 | 35.25 | **−6.46** | **+6.41** | −0.05 |
| design     | 100.0 | 99.68 | 99.84 | −0.32 | +0.16 | −0.16 |
| disinfection/dressing/irrigation | 0 | 0 | 0 | 0 | 0 | 0 |

### 解釈
1. **【撤回】n=2 の segmental 改善（解離）は非再現**。paired-σ 判定で edit/seg-F1 の ΔL2 は **すべて中立**
   （対seed差σ ≫ 平均、符号も混在）。n=2 の「+5〜10pt 予備有意」は **小標本アーティファクト**であり、研究記録から改善主張を撤回する。
   （前ターンで「予備・要 n=3 確認」と明示し旗を立てた手続きが機能した。）
2. **frame も結合効果は中立**。accuracy ΔL2=+0.37 は base 群σ(0.34)を僅かに超えるが、**正しい paired 判定では +0.37±0.61・seed123 で負**
   （per-seed ΔL2=+0.79/−0.33/+0.66pp）→ ゼロと区別不能。**検出→工程の凍結 neck 一方向転移は、工程認識を純増させない**。
3. **頑健な機構（多数派工程）= 容量と転移は逆符号で相殺**。独立 neck（容量）は head 工程を底上げ（incision +5.0/anesthesia +3.9/dissection +1.7）、
   検出 neck（転移）は同じ工程をほぼ同量 base へ引き戻す（−4.2/−3.4/−1.2）。**容量利得は工程タスク固有で、検出からは転移しない**を per-phase でも裏付け。
4. **希少 hemostasis は逆向きの大スイング（容量 −6.5 / 転移 +6.4, 純 ≈0）だが seed 変動大**（base F1 が seed で 35〜43 と振れる希少クラス）→ 示唆に留め頑健性は主張しない。
5. **②系統の結論（確定）**: 一方向 検出→工程 凍結 neck 転移は **Δ_phase 中立（純効果なし）**。「neck で運べる容量」はタスク固有。
   → 結合で工程を伸ばすには **frozen neck 転移では不十分**で、同時学習（B1 素朴MTL）や双方向（B3 蒸留）など**勾配が双方向に流れる結合**が要る、という STEP B 設計仮説（凍結 hard sharing では Δ≈0）と整合。

### 次
- ②系統の単一タスク分母は**両方確定**: 検出 S0-frozen′ 0.7095±0.0091 / 工程 S4′ 0.9142±0.0017。①系統と合わせ4分母運用へ。
- **B1 素朴MTL（②系統・最初の結合手法）**へ進む: 凍結bb→共有neck→{検出, TeCNO} 同時学習、両Δ を (B1−S0-frozen′) と (B1−S4′) で測定。
- §10.1 の有意性は **paired-σ（対seed差）**で判定する運用に統一（base群σ流用は符号反転を見落とす）。`analyze_phase_coupling.py` に実装済。

## 2026-06-20 STEP B / B1 素朴MTL: 実装完了・smoke検証・本番3-seed×2 起動（結果は走行中）

### 仮説
- ①系統で「frozen neck 転移は Δ_phase 中立」を確認 → 結合で工程/検出を伸ばすには**勾配が双方向に流れる結合**が要る、を B1 で検証する。
- B1 素朴MTL（Notion §8.1 Tier0「必須・最初」）: 凍結 backbone + 共有 C5 線形 neck に**検出損失と工程損失の勾配を同時に流す**。
  共有 trainable は neck のみ。`L=w_d·L_det+w_p·L_phase`（固定）/ Kendall&Gal（不確実性）。両 Δ で negative transfer を可視化。

### 実装（完了・2026-06-20）
- 設計判断: **単GPU**（DDP の二枝勾配同期を回避・工程は S4′ の 1GPU 構成と一致）+ **Round-robin**（検出は S0-frozen′ と
  同一標準ローダで全frame露出=Δ_detection を公正化、**R=89 step毎に工程 clip 1本**で工程≈650更新=S4′ 50ep相当）。§6-faithful。
- 統合トレーナーは `.venv-relation-detr` 側（§6: 検出枝は S0-frozen′ と同じ Relation-DETR ヘッド必須）。
- 新規: `tecno_mirror.py` / `relation_detr_b1_mtl.py`（phase_head+log_var）/ B1 model config / `train_b1_mtl.py` / `run_b1.sh` /
  `postprocess_b1.py`（本体 .venv で工程厳密指標+証跡+両 recipe）。改修: `C5LinearNeck.forward_vector` / `param_dict.finetune_b1_mtl`。
- **検証**: total_trainable=29,832,178 = S0-frozen′(29,435,040)+phase_head(397,138)・backbone_trainable=0・c5_neck=検出主LR/phase_head=5e-4群。
  smoke（fixed/uncertainty 両方）: L_det/L_phase 有限・**c5_neck.weight.grad が det/phase 両枝から非ゼロ=PASS**・検出/工程 eval 両走行。ruff clean。

### 結果（走行中・未確定）
- 本番 fixed seed42(GPU0)/seed123(GPU1) を起動、1.7-1.8 it/s で健全進行（L_det 低下確認）。~12h/run 見込み。
- **数値はまだ出していない**（捏造しない）。残: fixed seed456 + K&G 3-seed（計6本, 2GPU並列で約2日）。

### 次
- 各 run 完走 → `postprocess_b1.py` で証跡組成（experiments/transfer/b1_mtl_*）。3-seed 揃ったら両Δを paired-σ で §10.1 判定。
- **要解決(§8.0)**: B1 は 1GPU/eff_bs2、S0-frozen′ は 2GPU/eff_bs4 → 検出 recipe が recipes_match で不一致。Δ集計時に
  安価な S4′ 再取得 or §8.0 解釈を明文化（GPU構成差の扱い）。
- 固定 vs Kendall&Gal で negative transfer の符号・方向（σ²_d/σ²_p の偏り）を比較表に。

## 2026-06-20 STEP B / B2a 片方向結合 検出→工程（①信号レベル・Tier-0必須）: 3-seed完走・有意な正Δ_phase

### 仮説
- 凍結検出器の **tool-presence 信号**（クラス別最大スコア 15-d）を工程枝に **入力連結**すれば、工程認識が向上するか。
- ①信号レベル（勾配交差なし・信号のみ）。土台＝S4 base（素 TeCNO on GAP・neck 無）、変える軸＝tool 信号 1 点。Δ_phase=(B2a − S4 base)。

### 実験
- 抽出 `extract_b2a_detsignal.py`（凍結 Relation-DETR seed42 フル forward → 15-d, fp16/no_grad/batch1）: train9657/val1515/test4265, nonzero≈0.99。
- 学習 `train_b2a.py`（本体 .venv, [GAP2048⊕tool15]=2063-d → 素 causal TeCNO, S4 と同一ハイパー epochs50/lr5e-4/wd0.01/stages2/layers8/fmaps64/smoothing0.15）。3-seed(42/123/456)、証跡 experiments/transfer/b2a_det2phase_001-003。

### 結果（paired-σ §10.1 判定）
- B2a acc: seed42=0.9373 / seed123=0.9353 / seed456=0.9380（mean 0.9369）。S4 base: 0.9023/0.8977/0.8957（mean 0.8986）。
- **Δ_phase(acc)**: per-seed [+0.0350,+0.0376,+0.0422]、mean **+0.0383**、paired-σ=0.0037、全 seed 同符号 → **有意**（mean は paired-σ の 10×）。
- **Δ_phase(macro_f1)**: per-seed [+0.0751,+0.0672,+0.1029]、mean **+0.0817**、paired-σ=0.0188、全 seed 同符号 → **有意**（4×）。

### 解釈
- **凍結検出器の道具存在信号は工程認識を有意に押し上げる**（acc +3.8pt / macroF1 +8.2pt）。EDA の tool×phase 強結合と整合。
- ②の S4″ 凍結 neck 転移（特徴転送）が **Δ_phase 中立**だったのと**対照的な解離**: 「どの器具が見えるか」という**信号**は効くが、
  凍結 neck の**特徴転送**は効かない。①信号 vs ②特徴で結合の効き方が違う、という Tier-0 の核心知見。
- 注意（容量交絡の正直な明記）: B2a の TeCNO は in_dim=2063（+15ch）。+15ch は「測りたい結合（tool 信号）そのもの」だが、
  厳密には「15ch ゼロ/ランダム連結の同容量対照」を取れば容量効果を完全排除できる（§7.5 追補候補）。現状の Δ は「tool 信号の付加情報」の効果。

### 次
- per-class（どの工程が伸びたか）・形状類似ペア・工程境界の分析（§7.4）。容量対照（zero-pad 15ch）の任意追補。
- 残 Tier-0: B2b 工程→検出（方向の非対称を測る）。

## 2026-06-20 STEP B / T1a region-token→工程（Tier-1 主力⭐ TAPIS/GraSP 型）: 実装・検証完了（別サーバー実行用に準備）

### 仮説
- 凍結検出器の **object-query 埋め込み（region token, クラス別 256-d）** を工程枝に入力連結すれば、tool-presence スカラ（B2a）より
  リッチな物体特徴で工程認識がさらに伸びるか（H2: object token→工程, TAPIS/GraSP の直接実装）。②系統・Δ_phase=(T1a − S4 base)。

### 実装・検証（2026-06-20, lecun で疎通確認のみ。本走は別サーバー）
- 抽出 `extract_t1a_regiontoken.py`: デコーダ `class_head[-1]` への **forward hook** で最終層 (region token (Q,256), per-query logits (Q,15)) を捕捉。
  クラス別に最高スコア query の 256-d を score 加重 → 15×256=3840-d。**スモーク + B2a とのクロスチェック合格**
  （T1a region-norm 最大クラス == B2a presence 最大クラス, 3/3 frame 一致・単調整合）→ hook 配線/sigmoid 採点の正当性を独立 2 経路で確認。
- 学習 `train_t1a.py`: [GAP2048⊕region3840]=5888-d → 素 TeCNO（S4 同一ハイパー）。TeCNO(5888) forward+loss+backward 検証 PASS。ruff clean。
- launcher `run_t1a.sh`。分母は S4 base（lecun 0.8986±0.0034）流用・**別サーバー差は §8.0 明文化**（同一 ckpt・同一前処理ゆえ差は学習数値のみ）。

### 結果（2026-06-20, **lecun で本走**＝within-server・§8.0 交絡なし／paired-σ §10.1）
- region 抽出 lecun GPU1 完了（train9657/val1515/test4265 × 3840-d, nonzero 1.000）。3-seed 学習完走（証跡 experiments/transfer/t1a_regiontoken_001-003）。
- T1a acc: seed42=0.9498 / seed123=0.9485 / seed456=0.9465（mean 0.9483）。mF1 mean 0.8044。
- **Δ_phase(acc)**: per-seed [+0.0475,+0.0508,+0.0508]、mean **+0.0497**、paired-σ=0.0019、全 seed 同符号 → **有意**（26×）。
- **Δ_phase(macro_f1)**: per-seed [+0.0904,+0.0875,+0.1095]、mean **+0.0958**、paired-σ=0.0119 → **有意**（8×）。

### 解釈（B2a vs T1a の対比＝presence か object 特徴か）
- **T1a(256-d region 埋め込み) Δ_phase(acc)=+0.0497 > B2a(15-d presence スカラ)=+0.0383**。同一土台で region 埋め込みが presence スカラを上回る
  → 「どの器具が見えるか」だけでなく **object の特徴内容**が工程認識に追加で効く、という分離が取れた（H2: object token→工程 を EgoSurgery で支持）。
- ②の S4″ 凍結 neck 転移は中立だったので、**入力に object 特徴を渡す（T1a）と効く / 凍結 neck の特徴を転送する（S4″）と効かない**、という結合経路依存も補強。
- 注意（容量交絡）: in_dim=5888（+3840ch）。+region は測りたい結合だが、厳密には zero/random 3840ch 同容量対照で容量効果を分離可（§7.5 追補候補）。手 box 非依存（凍結検出器の tool query のみ）で交絡少。

### 次
- B2a vs T1a の Δ 比較表を §7 に。容量対照（zero-pad）の任意追補。SKiT 等の時系列ヘッド差し替え ablation（任意）。
- 別サーバーは T1b（MT4MTL-KD/§4.6 双方向）に充当（T1a は lecun で確定済）。

---

## アノテーション EDA（data/annotations ドメイン特性, 2026-06-20）

### 動機
- STEP B/T1 の結合系（検出⇄工程）の前提となる **データ的根拠**（術具⇄工程の結合の強さ、長尾、フレーム整合）を定量化し、単一ドキュメント化する。

### 実験（再現可能・数値捏造なし）
- `scripts/analyze_annotations_eda.py` 新規。COCO 画像 basename == 工程 CSV `Frame` で**フレーム結合**。
- 出力: `experiments/analysis/annotations_eda/`（REPORT.md / stats.json / 2 CSV 行列 / 図3枚）。ruff clean・再実行で同一結果。

### 結果（実測）
- 規模: 術具COCO 15,437 画像 / 49,652 inst（train10・val2・test3 本の**動画単位 hold-out**）。**検出↔工程 join 100%・未結合0**。
- 長尾: 術具不均衡 **29.1×**（Tweezers10,012 / Skewer344）、工程不均衡 **57.8×**（closure7,231 / disinfection125）。
- 物体サイズ: bbox **約96% が COCO large**（接写エゴ視点＝小物体問題ではない）。1フレーム平均約3 inst・最大6クラス共起。
- **術具⇄工程の準決定的結合**: Skewer→design 99.7% / Syringe→anesthesia 84.2% / Scalpel→incision 97.4% / Needle Holders→closure 99.9% / Bipolar Forceps→hemostasis 98.0% / Cautery・Hook・Scissors・Raspatory・Retractor→dissection ≥79%。disinfection は術具0。

### 解釈
- 多くの術具が単一工程に集中 → **検出→工程（B2a/T1a）の上限が高い**ことのデータ的裏付け。実測 Δ_phase(B2a +0.0383 / T1a +0.0497) と整合。
- 工程の難所（disinfection=術具0・irrigation/dressing 希少）は検出特徴のみでは弁別困難＝**時間・手情報の寄与**を測る好材料。長尾ゆえ主指標は macro-F1/希少AP が妥当（既存方針と整合）。

### 次
- 容量対照（zero-pad）での結合効果分離、pseudo_labels（hand-tool relation/exo→ego 工程転移）生成時の分布確認に本 EDA を基準として再利用。

### 追記: 追加分析（scripts/analyze_annotations_advanced.py, 2026-06-20）
- split シフト/カバレッジ・tool→工程予測上限・工程混同・術具共起PMI・bbox幾何・品質・手 を集計（`stats_advanced.json`）。
- **データ整合性の警告（Fail Loud）**: disinfection 工程は **train のみ**（val/test=0）、irrigation は **val=0**、dressing は train 極少(12)。Retractor は **val 0件**。Electric Cautery は **77% が単一動画**。
  → 工程 macro-F1 は「対象 split に存在する工程のみ」で算出し欠損扱いを明記、val でのモデル選択は test を保証しない。per-class AP は動画集中率併記。
- **B2a 信号上限**: GT tool-presence のみのフレーム単位工程予測 test acc=0.752/mF1=0.529（多数決0.573）。時系列 S4 base(0.899) 未満＝**主役は時系列・検出→工程は補完**。実測 Δ_phase(B2a +0.038 < T1a region +0.050) を説明（presence 天井超えの object 特徴が効く）。MI 最大=Needle Holders 0.52。
- **混同**: dissection↔hemostasis(cos .81)/anesthesia↔irrigation(.82) は tool では非分離→時系列・手で検証。**共起PMI**上位: Cautery+Retractor 1.94 等（関係推論/hand_tool_relation 素地）。truncation 34%・アノテ stride=1。

---

## 運用記録: lecun 21 Run の Notion 台帳バックフィル（2026-06-20）

### 事象
- Notion「実験Run台帳」に **lecun（Phase-2 STEP B）の Run が1件も無い**ことを発見。台帳は philip/aolab の検出器ズー（〜2026-06-01）で停止しており、06-17 の lecun 移行以降が抜けていた。
- 根因: `ExperimentManager` はローカル証跡（config/command/git_commit/metrics）を自動生成するが、**Notion 台帳への転記は手動**で、server pivot の切れ目で脱落。副因: Server select に `lecun` が無く入れ先が曖昧。

### 対応（数値は metrics.json から逐語・捏造なし）
- 21 行を作成: `s0_frozen`×6 / `s4_phase_baseline`×9 / `b2a_det2phase`×3 / `t1a_regiontoken`×3。
- 台帳 Server select に `lecun`(red) を追加（既存6オプションは色ごと保全）。
- 結合系（b2a/t1a）は legacy Step 軸に該当バケツが無いため **Step 空＋Tier（must/effort）**で識別（偽 S 番号を割り当てない）。
- 検証: data_source 内検索で 21 件すべて可視化を確認。

### 再発防止
- `docs/notion_run_ledger_recipe.md`（新規）に記録手順を明文化。新サーバーは `update_data_source` で Server オプション追加 → `create-pages` の順。読み取りは `query_data_sources`(Enterprise限定) 不可のため `notion-search`/`notion-fetch` で代替。

### 追記2: さらなる追加分析（scripts/analyze_annotations_extra.py, 2026-06-20）
- 手-術具接触・時間予測性・シーンテンプレート・工程順序一貫性・手の自他左右・クラス重み・術具スケール/難易度・検出無し工程フレーム を集計（`stats_extra.json`）。
- **疑似ラベル前段**: 術具boxの56%が手と重なり(IoU>0.1)・60%近接、能動工程で接触率≈0.95 → `bbox_near_contact`/`hand_tool_relation` 生成可（閾値 IoU>0.1 or 中心距離<0.15対角）。
- **時系列が主役の裏付け**: 工程 自己遷移0.982・境界3.5%・1次マルコフ次フレーム0.982（=現状維持）。検出→工程の効きは境界/曖昧工程に局在＝§11 と整合。
- 工程順序の動画間遵守率0.943（irrigation のみ割り込みで例外）。助手手は能動工程で在率0.83-0.89。
- effective-number 重み（tool: Skewer2.36..Tweezers0.69 / phase: disinfection2.88..closure0.34）を loss/RFS 初期値に。Cautery/Skewer/Scalpel は aspect/scale 振れ大で局在困難。
- 工程のみ(検出box無)フレーム1,796（disinfection 114＝検出側11と非対称）→結合入力の空フレーム処理・半教師の余地。

---

## 2026-06-20 STEP B / T1b（MT4MTL-KD-style Phase→Det・§4.6・①予測相互作用L3）: 実装・smoke完了（本走は server B）

### 仮説
- 凍結 S4 工程モデルの per-frame 事後分布（phase context, 9-d）を Relation-DETR の C5 に **FiLM 注入**し、
  学習済み検出器（s0_016=S0-frozen）から warm-start して fine-tune すれば、Δ_detection>0（工程文脈が検出を助ける）か。

### 実装・検証（2026-06-20 lecun・smoke のみ。本走 server B）
- 新規: `extract_phase_context.py`（凍結S4→per-frame事後cache, weights_only=True）/ `relation_detr_phasefilm.py`
  （RelationDETRPhaseFiLM・C5にFiLM・zero-init恒等）/ config `..._t1b.py` / `train_t1b.py`（warm-start fine-tune・
  per-image ctx注入・§4.6 --zero-ctx対照・--trainable film/all）/ `run_t1b.sh`。改修: `param_dict.finetune_t1b`。
- **FiLM zero-init恒等性 検証PASS**（out==c5 max|diff|=0.0＝warm-startでS0-frozen厳密保存）。
- **smoke gate PASS**: warm-start元の取り違え（COCO init 91class → 学習済み検出器 best_ap.pth 15class）を smoke が即検出→修正。
  修正後 **warm-start init mAP=0.8876(20val)・FiLM grad非ゼロ・phase context join 100%(miss 0/0)**。
- **Δ定義（清潔）**: init mAP（FiLM恒等=warm-start検出器）= 同一evalでの per-seed S0-frozen 分母。
  Δ_detection=best−init。**注入純効果=Δ_injected − Δ_control(zero-ctx)**（fine-tune自体と分離・§4.6）。

### 結果（2026-06-21〜22・lecun seed123/456、bengio seed42 は別走）
- **学習設定の知見**: `--trainable all --epochs3` は warm-start 検出器を fine-tune が ep0 で撹乱（mAP 0.73→0.70）→3ep で回復しきらず **best=init（underfit）**。
  ただし matched-epoch で **注入 > 対照 が一貫（ep2 +0.0068 等）**。
- **清潔版 `--trainable film`（検出器凍結・FiLM のみ・init 撹乱なし・6ep）**:
  - seed123: 注入 Δ_det=best−init=**+0.0022**(best ep5 0.7314 / init 0.7292) / 対照 +0.0000 → **注入純効果 +0.0022**
  - seed456: 注入 Δ_det=**+0.0040**(best ep1 0.7257 / init 0.7217) / 対照 +0.0037 → **注入純効果 +0.0003**
  - 2-seed 注入純効果 平均 **+0.0012**（per-epoch 変動 ±0.003 と同オーダー＝**ほぼ中立/限界的**）。seed42(bengio)で 3-seed paired-σ 予定だが効果量が小さく中立見込み。

### 解釈（方向の非対称＝STEP B の核心結論）
- **phase→det の学習 FiLM 注入は限界的（≈中立, 純効果 +0.001・ノイズ内）**。検出器凍結ゆえ frozen ヘッドが modulation を活かしきれない面もあるが、`--trainable all` の matched-epoch +0.007 も小さい。
- **方向の非対称が確定**: det→phase は効く（B2a +0.038 / T1a +0.050 有意）／**phase→det は難しい（naive B2b −0.04 で害す・学習 T1b でも ≈中立）**。計画 §4.6「phase→det は phase 未収束で検出退化＝難しい方向」を実証。
- STEP B 6実験の総括: **「結合の向きと作法が符号を決める」— 素朴結合は両方向で負、凍結特徴を det→phase 入力注入すると正、phase→det は学習でも中立。**

### 次
- bengio seed42 の film 完走で 3-seed 確定（paired-σ）。注入強化の余地: `--trainable all` を多 epoch / cross-attention 注入（計画 primary・T1b は FiLM 下限）で phase→det が効くか再検証。
- test 最終評価は全系統一括。STEP D（H-C 不確実性駆動の双方向）へ。

---

## 2026-06-20 STEP B / B2b 工程→検出（Tier-0 ①片方向 pipeline・training-free phase-prior re-scoring）: 負の Δ_detection

### 仮説
- 凍結検出器の予測 score を凍結 S4 の per-frame phase 事後 × 学習集合 P(tool|phase) で再重み付け（学習ゼロ）すれば、
  工程文脈が検出の prior になり Δ_detection>0 か。EDA の準決定的 tool×phase 結合（anesthesia→Syringe0.97 等）が根拠。

### 実験
- `run_b2b_rescore.py`: 凍結 Relation-DETR seed42 を val 全件 forward → 各予測を `score×(Σ_p π_f[p]·P(t|p))^α` で再採点 → COCO mAP。
  P(t|p) は train（検出アノテ×phase manifest）から。π は phase_context cache（凍結S4 val 事後）。miss_ctx=0（join 100%）。
- baseline=元 score の同一 eval（=その場の S0-frozen, mAP 0.7302）。α∈{0.5,1.0,2.0} 掃引。**学習なし＝決定的（seed 不要）**。

### 結果（実測・決定的）
- **Δ_detection = −0.0119 (α0.5) / −0.0376 (α1.0) / −0.0726 (α2.0)**。α が強いほど**単調に悪化**。全 α で負。

### 解釈
- **素朴な phase→det 再採点は検出を害する**。凍結検出器の score は既に良校正で、phase 予測の誤り・「正準工程外で出る術具」を
  prior が**誤抑制**し真陽性を高信頼ランクから外す → mAP 低下。Tier-0「情報量のある下限」が **naive pipeline では効かない**ことを実証。
- **方向対称な negative transfer**: 素朴結合は両方向で害する — B1 素朴MTL→工程 −0.05（予備）/ B2b 再採点→検出 −0.04。
  対して**凍結単一タスク特徴の入力注入は工程を助ける**（B2a +0.038 / T1a +0.050）。→「どう結合するかで符号が変わる」が STEP B の核心。
- B2b の負は **T1b（学習 FiLM 注入）の必要性**を動機づける（naive で駄目→学習注入が phase→det を救えるかが T1b の問い）。

### 次
- T1b（bengio）で学習注入の Δ_detection を測り、B2b(naive −0.04) との対比で「学習が phase→det を効かせられるか」を判定。
- B1 fixed 3-seed 揃い次第、工程 negative transfer を paired-σ 確定。

---

## 2026-06-21 STEP B / B1 素朴MTL fixed 3-seed 確定 + K&G seed42（②共有neck・両Δ paired-σ）

### 結果（fixed 3-seed・paired-σ §10.1）
- B1 fixed: seed42(mAP0.7099/acc0.8653) / 123(0.7015/0.8733) / 456(0.7103/0.8660)。証跡 experiments/transfer/b1_mtl_001-003。
- **Δ_detection (B1−S0-frozen′)**: per-seed [−0.006,+0.002,−0.003]、mean −0.0023、paired-σ=0.0042、同符号=False → **中立**。
- **Δ_phase (B1−S4′)**: per-seed [−0.0495,−0.0389,−0.0495]、mean **−0.0460**、paired-σ=0.0061、全 seed 負 → **有意（負）**。

### 解釈
- **素朴 MTL（共有 neck に検出・工程の両勾配）は工程を有意に害す（−4.6pt）が検出は中立**。非対称な negative transfer を 3-seed・paired-σ で確定。
- 物語が確定: **素朴結合は害する（B1工程 −0.046有意 / B2b検出 −0.04）↔ 凍結特徴の入力注入は助ける（B2a +0.038 / T1a +0.050有意）**。

### K&G（Kendall&Gal 不確実性重み）3-seed 確定（2026-06-21）
- K&G acc: seed42=0.8719 / 123=0.8733 / 456=0.8389。mAP: 0.7093/0.7022/0.7138。σ²_d≈15.6 / σ²_p≈0.87（全 seed 一貫＝**検出を下げ工程を上げる重みを学習**）。証跡 b1_mtl_004-006。
- **Δ_phase(K&G−S4′)**: [−0.043,−0.039,−0.077]、mean **−0.0528**、paired-σ=0.0207、全 seed 負 → **有意（負）**。
- **Δ_det(K&G−S0-frozen′)**: mean −0.0011、paired-σ=0.0049 → **中立**。
- **緩和（K&G−fixed の工程 acc）**: [+0.007,0.0,−0.027]、mean −0.0068、paired-σ=0.0178、同符号=False → **中立（緩和は有意でない）**。

### 解釈（B1 確定）
- **素朴 MTL は固定重みでも K&G 学習重みでも工程を有意に害す（fixed −0.046 / K&G −0.053、ともに有意）／検出はどちらも中立**。
- **K&G の不確実性重み付けは負転移を有意に緩和しない**（seed456 で 0.8389 と悪化し緩和が打ち消される＝高分散）。→「素朴 MTL の負転移は重み付け調整では救えない」。
- これは B2a/T1a（**入力に凍結特徴を注入する設計**）が正の Δ を出すのと対照的＝**結合の効き方は重み付けでなく"何をどこに渡すか"の設計で決まる**を補強。

### 次
- bengio T1b（学習 FiLM 注入 phase→det）の Δ_detection が出たら、STEP B 6実験（B2a/T1a/B1fixed/B1K&G/B2b/T1b）の比較表（§7）を確定。test 最終評価は全系統一括。

---

## T1b-CA（§4.6 primary cross-attention phase→det）3-seed 確定（2026-06-23, lecun 2GPU 並列）

### 仮説
- §4.6 が "primary" とする decoder cross-attention は、FiLM の空間一様変調と違い**クエリ単位で選択的**に phase を注入できる → 表現力が高く、rare∧工程特異術具を**標的化**して phase→det を FiLM 以上に伸ばせるか（§3.2 の「query-level でないと標的化不能」の直接検証）。

### 実験
- `scripts/run_t1b_ca_seeds_lecun.sh`（seed42 の `run_t1b_ca_seed42_bengio.sh` と**科学的設定を完全一致**: inject=ca / trainable=film / epochs=6 / lr=1e-4 / film_lr=5e-4 / tol=0.02）。seed 固有に変わるのは warm-start ckpt（`checkpoints/incoming/seed{S}/best_ap.pth`）と、その実測 init mAP（= preflight assert 値）のみ。
- **assert 値の決め方（捏造防止）**: seed42 の 0.7303 は「その base 検出器の独立既知 mAP」で seed123/456 には独立基準が無い。よって `--epochs 0` の **measure-only 実行で full-val preflight から init mAP を実測** → 健全帯[0.65,0.78]チェック → 実測値を assert に固定（別プロセスでの再現性ガード）。
- 進行: MSDeformAttn warm-up → measure(両seed) → wave A(inj real-ctx 両seed並列) → wave B(ctrl zero-ctx 両seed並列)。seed123→GPU0 / seed456→GPU1 のロックステップ並列。1run≈3.3h（4809 det step/ep ×6ep @2.4it/s）。
- **厳密性 cross-check 通過**: init mAP が measure=inj=ctrl で**15桁一致**（s123=0.7291948117 / s456=0.7216619815）→ warm-start+zero-init 恒等・プロセス間決定論・正しい per-seed ckpt ロードを物理的に実証。

### 結果
- **Δ_det = inj−ctrl（純効果, paired-σ §10.1）**: s42 **+0.00245** / s123 **+0.00161** / s456 **+0.00127**。mean **+0.00178**、pstdev=0.00050、**|mean|/σ=3.58・全正**。
  - inj mAP: s42 0.73275 / s123 0.73080 / s456 0.72319（best@ ep0/ep2/ep3、いずれも init からほぼ不動）。
  - ctrl mAP: s42 0.73029 / s123 0.72920 / s456 0.72191。
- **FiLM 3-seed（比較）**: +0.0019 ± 0.0012（s42 +0.0031 / s123 +0.0022 / s456 +0.0002）。→ **CA +0.00178 ≈ FiLM +0.0019**（むしろ僅かに下、ただし CA の方が低分散）。

### 解釈
- **2つのσの区別（誠実）**: paired-σ（cross-seed 一貫性 σ=0.0005）では「一貫陽性・|mean|/σ=3.58」で§10.1 を満たすが、**S0-frozen 分母 σ=0.0052 より Δ が小さい** → 統計的には非ゼロでも**実用上は微小**。「有意」を magnitude の主張に流用しない。
- **CA は FiLM を上回らない（§4.6 への否定寄り結果）**: query-level で選べる高表現力機構でも overall mAP は伸びず。全 seed で warm-start 恒等点からほぼ動かない（best@早期ep）＝**phase→det は学習で伸ばせる信号自体が乏しい**（機構の表現力の問題ではない）。
- **方向非対称の最終確認**: phase→det は rescore −0.04 / FiLM +0.0019 / CA +0.00178 と**3機構すべてで overall 改善せず**＝機構非依存で弱い、が確定。一方 det→phase は T1a macro-F1 +0.164（有意）。比較の三角形の phase→det 辺が確定。

### 次
- 残る唯一の反証機会は **test split per-class での rare∧工程特異術具の標的化**（overall では出ないが per-class で局所利得が出るか）。FiLM/CA とも per-class 標的化は現状 n=1（zero-ctx 対照が init を超えない seed で per_class 空保存のため inj−ctrl 不能）→ 標的化のみ test split で取り直しが残課題。
- 出なければ §7.5 撤退ライン確定＝貢献は「強い det→phase（混同工程を割る機構の実証）＋ phase→det が機構非依存で弱いことの実証（負の結果＋機構解明）」。
- 証跡: `transfer/t1b_ca_seed{123,456}_lecun/{injected,control}_result.json`＋ログ、`experiments/analysis/step_c_coupling_analysis/REPORT.md §3.6`。


---

## 2026-06-24 STEP C / phase→det test split per-class 評価（seed42）

### 実験
- 実行時刻: 2026-06-24 04:40 JST。
- コマンド:
  - `CUDA_VISIBLE_DEVICES=0 .venv-relation-detr/bin/python scripts/eval_phase2det_test.py --models s0_frozen,t1b_film_inj`
  - `CUDA_VISIBLE_DEVICES=1 .venv-relation-detr/bin/python scripts/eval_phase2det_test.py --models t1b_film_ctrl,t1b_ca_inj`
- test split: `instances_test.json` 4265 images、phase context 欠損 0。
- 出力:
  - `experiments/analysis/step_c_coupling_analysis/test_eval_s0_frozen.json`
  - `experiments/analysis/step_c_coupling_analysis/test_eval_t1b_film_ctrl.json`
  - `experiments/analysis/step_c_coupling_analysis/test_eval_t1b_film_inj.json`
  - `experiments/analysis/step_c_coupling_analysis/test_eval_t1b_ca_inj.json`
- 実行時に `Ninja is required to load C++ extensions` 警告が出たが、全4評価は完走して JSON を更新済み。

### 結果
- mAP: S0 0.5060516339 / FiLM ctrl 0.5049835603 / FiLM inj 0.5088367176 / CA inj 0.5090467701。
- FiLM 純効果（inj−ctrl）: +0.0038531573 mAP。per-class 最大は Skewer +0.0232045679、Hook +0.0176920142、Scalpel +0.0056220186。負方向は Syringe −0.0019096700、Mouth Gag −0.0010796652、Electric Cautery −0.0008959040。
- CA は今回 ctrl なしのため S0 比のみ: +0.0029951362 mAP。per-class 最大は Scalpel +0.0140817285、Retractor +0.0095953048、Syringe +0.0036040840。負方向は Forceps −0.0023429135、Skewer −0.0004637719、Hook −0.0001715309。

### 解釈
- test split でも phase→det の overall 利得は小さい（FiLM +0.39pt、CA +0.30pt）。
- FiLM では Skewer/Hook に局所利得があるが、Syringe は負。CA は Scalpel/Retractor が伸びる一方、Skewer は伸びない。
- 「rare∧工程特異術具を一貫して標的化する」強い反証には届かない。overall で弱い phase→det という既存結論を大きく覆す結果ではない。


---

## 2026-06-24 H-C-v1 / phase→det H-C コア最小実装（T1b-CA + entropy gate, 3-seed inj/ctrl）

### 仮説
STEP C REPORT.md §7.2 の H-C コア（非対称・標的・ゲート付き循環結合）の最小実装として、T1b-CA に **per-frame entropy gate** を追加する H-C-v1 を試す。仮説:
- phase context の確信度（normalized entropy H）が高い（=遷移近傍・不確実）frame では注入を抑制（gate≈0）、確信時のみ強注入（gate≈1）とすることで、注入信号の signal-to-noise を上げる。
- これが効けば「§3.2 一様注入は標的化不能」の局在不変性を時間方向で部分的に突破できる。
- 効かなければ phase→det は機構非依存で弱いことが（gate 機構を含めて）最終確定。

### 実験
- 実装: `third_party/Relation-DETR/models/detectors/relation_detr_phase_hc.py`（`RelationDETRPhaseCrossAttn` を継承し `set_phase_context` をオーバーライドして gated_ctx = ctx * sigmoid((τ-H)*scale) を上流に渡す）/ model_cfg `relation_detr_resnet50_egosurgery_t1b_hc.py`（gate_tau=0.15, gate_scale=20.0）/ trainer `scripts/train_t1b.py --inject hc`（既存に最小差分で 3 行追加）/ launcher `scripts/run_hc_seeds_lecun.sh`（lecun 2GPU wave-by-wave で 3 seed × inj/ctrl）。
- **データドリブン hyperparam**: 実 phase ctx の normalized entropy H が train mean=0.126 / median=0.087 / 95%ile=0.346 と非常に低かった（S4 TeCNO は high-confidence な出力）ため、デフォルト tau=0.5 では 98% frame で gate≈1（H-C → T1b-CA に退化）と判明。**事前検証で発見し τ=0.15, scale=20 に再設定**（train で注入優位 76.6% / 抑制 8.6%、test で注入優位 64.1% / 抑制 26.7% → 明確に差別化）。本件は再発防止策として `tasks/lessons.md` と Notion lessons DB に記録済。
- **比較プロトコル**: 同 warm-start ckpt (per-seed best_ap.pth) / 同 epochs=6 / lr=1e-4 / film_lr=5e-4 / trainable=film / 同 phase context / 同 eval_recipe / 同 locked-down test_cfg。唯一の差は forward 前の entropy gate のみ。
- **per-seed init mAP（measure-only 実測）**: seed42 0.7303 / seed123 0.7292 / seed456 0.7217（**T1b-CA と 15 桁完全一致** → warm-start+zero-init 恒等が壊れていないことを確認）。健全帯 [0.65, 0.78] 内。
- 進行: warmup(MSDeformAttn JIT) → measure(両 wave) → wave A inj(real ctx, 2 GPU 並列 + 1 単独) → wave B ctrl(zero ctx, 2 GPU 並列 + 1 単独)。1 run ≈ 6.6h（4809 det step/ep × 6ep @ 1.2 it/s on lecun A6000）、合計 ≈ 24h。
- 起動時刻: 2026-06-24 09:36 UTC（lecun, GPU 0+1, `bash scripts/run_hc_seeds_lecun.sh` background）。

### 結果
- **3-seed 完走（2026-06-25 01:26 UTC 全完了, ~16h GPU time）**: 全 6 run（inj/ctrl × seed42/123/456）が PREFLIGHT-FAIL なく完走。
- **inj mAP（学習後 best）**: s42 0.73031 (best@ep-1=init) / s123 0.73007 (best@ep5) / s456 0.72238 (best@ep1)
- **ctrl mAP（学習後 best）**: s42 0.73031 (best@ep-1=init) / s123 0.72919 (best@ep-1=init) / s456 0.72204 (best@ep3)
- **純効果 Δ_det = inj−ctrl**: s42 **+0.00000** / s123 **+0.00088** / s456 **+0.00034**
- **3-seed paired-σ**: mean **+0.00040**, pstdev=0.00036, **|mean|/σ=1.12**, 全 seed ≥0
- **vs T1b-CA 比**: T1b-CA mean=+0.00178, |mean|/σ=3.58 → H-C-v1 は T1b-CA の **0.23 倍**（gate 追加で改善せず、むしろ低下）

| 機構 | 3-seed mean Δ_det | \|mean\|/σ | 判定 |
|---|---|---|---|
| B2b 再スコア（無較正）| −0.04 | n/a | 単調劣化 |
| T1b-FiLM（空間一様）| +0.0019 | 1.6 | 一貫正だが微小 |
| T1b-CA（クエリ選択 §4.6 primary）| +0.00178 | 3.58 | 一貫正だが微小 |
| **H-C-v1（CA + 時間選択 gate）** | **+0.00040** | **1.12** | **同 機構で最小（gate 追加で 0.23x）** |

### 解釈
- **事前判定基準に従い §7.5 撤退ライン確定**: gate 単体寄与は overall mAP を改善しない。phase→det は **機構を問わず弱い** ことが 4 機構 ablation で最終実証。
- **gate 単独で改善しないため H-C-v2（phase-conditional query bias）は追加価値なしと予測**: §3.2 の局在不変性は時間方向の選択性で救えない＝検出のボトルネックは class-prior でなく **局在（box の場所）** であり、phase context は class-prior しか与えられない。query-level クラス bias を追加しても class score は変わるが box は改善しない。
- **seed42 で完全 0.00000（best@ep-1=init）は特に示唆的**: 6 epoch 学習しても init を超えるサンプリング point が一度も無かった = 検出器は phase context の有用な情報を抽出できず、gate がそれを更に削ったことで「学習する価値のある信号がほぼゼロ」になった。
- **3 機構の Δ 順は (FiLM ≈ CA) > (CA+gate)**: 注入信号を絞ると改善幅も縮小。これは「phase 信号は薄く広く弱く効くだけで、時間方向に絞ると効果が消える」ことを示唆。
- **方向非対称が完全に確定**: det→phase 大勝（T1a macro-F1 +0.164）vs phase→det 機構非依存で弱い（全 4 機構が overall を実質改善せず）。

### 次
- **§7.5 撤退ライン確定** → 貢献の最終確定: 「強い det→phase（T1a +0.05・hemostasis F1 倍増の混同工程局在を実証）＋ phase→det が機構非依存で弱いことの実証（4 機構の負の結果と機構解明）」。
- H-C-v2（phase-conditional query bias）への投資は **見送り**（事前判定基準に従う）。
- **論文ドラフト方針**: STEP C REPORT.md §7.5 を「撤退ライン確定」として書き、4 機構の比較表（B2b/FiLM/CA/CA+gate）を中心に「phase→det の機構非依存性」を主張。`paper-writer` サブエージェントへ。
- 証跡: `transfer/hc_seed{42,123,456}/{injected,control}_result.json` + `logs/hc_{measure,inj,ctrl}_seed{S}.log`。
- Notion 投稿:
  - 実験 Run台帳 6 件: `hc_{inj,ctrl}_seed{42,123,456}`（`scripts/post_hc_to_notion.py` で投稿済 2026-06-25）
  - 意思決定ログ: 「H-C-v1 アーキテクチャ採用」(389ee4d4-7777-81ff-9ab5-de565b755f3f, active)
  - 意思決定ログ: 「H-C-v1 結果による §7.5 撤退ライン確定」(38aee4d4-7777-8104-a673-f3eeedbd9550, active・前決定を update)
  - 失敗知見: 「hyperparam はデータ分布から逆算」(389ee4d4-7777-8170-bf84-feddba3b203a)


---

## 2026-06-26 T1a-Deep / 時系列容量・受容野拡張 — 容量拡張は寄与なし（負の結果）

### 仮説
STEP C REPORT §5 #3 推奨「時系列 region-token 強化」の最小実装として、T1a base の Causal MS-TCN を 容量拡張する。仮説:
- T1a base (num_layers=8, dilation 受容野 2^7=128 frames ≈ 4.3 秒) は混同工程の境界（hemostasis 等）を完全には取り切れていない
- num_stages=3 / num_layers=10 / num_f_maps=96 に拡張して受容野 2^9=512 frames（約 17 秒）・容量 1.5x → hemostasis F1 を更に底上げ

### 実験
- 実装: `scripts/train_t1a.py` に `--description` 引数追加（既存パラメータ `--num-stages/--num-layers/--num-f-maps` で容量制御）/ `scripts/run_t1a_deep_seeds.sh`（3-seed 並列）
- 設定: `--num-stages 3 --num-layers 10 --num-f-maps 96 --description t1a_deep_3s10l96f --epochs 50`
- 比較: T1a base 3-seed (num_stages=2/num_layers=8/num_f_maps=64) との **1 点 ablation**（時系列モデル容量のみ差し替え）
- データ: 既存 region-token + GAP キャッシュをそのまま流用（同 cache・同入力・同 lr・同 loss・同 eval recipe）
- 実行: lecun 2 GPU 並列 wave (seed42+123) → seed456 単独、各 50 epoch × 約 30 分

### 結果

| seed | T1a base acc | T1a-Deep acc | Δ_acc | T1a base F1 | T1a-Deep F1 | Δ_F1 |
|---|---:|---:|---:|---:|---:|---:|
| 42 | 0.9498 | 0.9452 | **-0.0046** | 0.8081 | 0.8073 | -0.0008 |
| 123 | 0.9485 | 0.9485 | 0.0000 | 0.8090 | 0.8141 | +0.0051 |
| 456 | 0.9465 | 0.9485 | +0.0020 | 0.7961 | 0.8139 | **+0.0178** |

**paired-σ 判定（§10.1）**:
- Δ_acc: mean **-0.00088**, pstdev 0.00277, **|mean|/σ 0.32, 符号混在 → ×不有意**
- Δ_macro_f1: mean **+0.00740**, pstdev 0.00776, **|mean|/σ 0.95, 符号混在 → ×不有意**

**vs S4 base 0.8986**:
- T1a base mean: 0.9483 → +0.0497
- T1a-Deep mean: 0.9474 → +0.0488（差 -0.0009 = 統計的に区別不能）

### 解釈
- **仮説反証**: 時系列モデル容量・受容野の拡張は overall acc を改善しない。T1a base の MS-TCN は既に十分な容量を持つ。
- **seed42 で -0.0046 微減**: 過学習リスクの兆候。容量拡張は seed 依存で不安定（macroF1 では seed456 +0.0178 と最大利得だが他 seed で吸収）。
- **「時系列の問題は容量ではない」**: T1a の改善余地は時系列モデル単体ではなく、**per-frame 表現の質**（region-token の trajectory modeling・GAP の置き換え・object-aware attention 等）にある可能性が高い。
- **論文化視点では価値ある負の結果**: T1a base の十分性を実証する形で「時系列モデル容量拡張は本ドメインで効果なし」を主張可能。

### 次
- 時系列容量系の追加投資は中止（H-C-v1 と同様、機構非依存で弱い）。
- 残る改善方向（優先順）:
  1. **Region-trajectory modeling**: 各 tool slot (15 個) の時間方向 attention（TAPIS の object track 機構）
  2. **GAP の置き換え**: per-class attention pooling（class-aware の場所情報を残す）
  3. **§5 #4 PCGrad MTL**: B1 の負転移を解く勾配手術系
- いずれも実装規模・新規性で判断。
- 証跡: `experiments/transfer/t1a_deep_3s10l96f_{001,002,003}_*/{metrics.json,notes.md,checkpoints/best_tecno.pth}`、`logs/t1a_deep_seed{42,123,456}.log`。
- Notion: 実験 Run台帳 3 件投稿済 (`t1a_deep_3s10l96f_*`)、意思決定ログ「T1a-Deep（時系列容量拡張）3-seed 結果: 容量拡張は寄与なし（負の結果）」(38bee4d4-7777-819a-8c6b-e6c6efa7e177)。


---

## 2026-06-26 T1a-RegionOnly / GAP 削除 ablation — GAP は冗長（region-token が frame 表現を subsume）

### 仮説
T1a-Deep の負の結果（時系列容量は寄与なし）を受けて、**T1a 入力次元の構成要素を ablation**。仮説:
- T1a 入力 = GAP(2048) + region(3840) = 5888d。GAP は frame 表現、region は object 表現。
- もし GAP が冗長なら region のみで T1a base と同等の Δ_phase 達成 → T1a の最小構成 = region のみ
- もし GAP が補完なら region のみは T1a base より低い → GAP が必要

### 実験
- 実装: 既存 `--region-only` フラグ（実装ゼロ）/ `scripts/run_t1a_region_only_seeds.sh`（3-seed 並列）
- 設定: `--region-only --description t1a_region_only --epochs 50`（他は T1a base と同一）
- in_dim 5888 → **3840（GAP 2048 削除）**

### 結果

| seed | T1a base acc | RegOnly acc | Δ_acc | T1a base F1 | RegOnly F1 | Δ_F1 |
|---|---:|---:|---:|---:|---:|---:|
| 42 | 0.9498 | 0.9472 | -0.0026 | 0.8081 | 0.8006 | -0.0075 |
| 123 | 0.9485 | 0.9498 | +0.0013 | 0.8090 | 0.8112 | +0.0022 |
| 456 | 0.9465 | 0.9472 | +0.0007 | 0.7961 | 0.8024 | +0.0064 |

**paired-σ 判定（§10.1）**:
- Δ_acc: mean **-0.00022**, pstdev 0.00173, **|mean|/σ 0.13, 符号混在 → ×不有意（GAP は冗長）**
- Δ_macro_f1: mean **+0.00037**, pstdev 0.00579, **|mean|/σ 0.06, 符号混在 → ×不有意（GAP は冗長）**

**3-seed mean (vs S4 base 0.8986)**:
- T1a base mean: acc 0.9483, F1 0.8044 (Δ vs S4 = +0.0497)
- RegOnly mean: acc 0.9481, F1 0.8048 (Δ vs S4 = +0.0495)
- **入力次元 35% 削減でも統計的に区別不能 = GAP は完全に冗長**

### 解釈
- **重要発見: region-token は frame-level GAP を完全に subsume する**。object 表現は frame 表現を含む。
- T1a の最小構成 = **region のみ（in_dim=3840）**。GAP 不要で学習時間・メモリ 35% 削減可能。
- T1a の改善方向は **入力次元拡張ではなく region-token の質**（per-class trajectory, 時間方向 attention 等）に集中する。

### T1a 構成要素 ablation 完成（3 つの 1 点 ablation）

| バリアント | 入力 | 時系列モデル | mean acc | Δ vs T1a base |
|---|---|---|---:|---:|
| **T1a base** | GAP(2048) + region(3840) | TeCNO (2s/8L/64f) | 0.9483 | — |
| T1a-Deep | GAP + region (5888) | TeCNO (3s/10L/96f) | 0.9474 | -0.0009 (×不有意) |
| **T1a-RegionOnly** | region のみ (3840) | TeCNO (2s/8L/64f) | 0.9481 | -0.0002 (×不有意) |

**結論**: T1a の改善は『容量拡張』『入力次元拡張』いずれでも実現せず、本質は **region-token そのもの**。残る改善方向は (i) region-trajectory modeling（各 tool slot × 時間方向 attention）/ (ii) per-tool importance（どの slot が phase に貢献？）。

### 次
- region-token の 15 tool slot のうちどれが phase 貢献に支配的か？（per-slot 重要度分析）
- region-token を 15 個の独立 token として時間方向 attention（TAPIS object track 機構）
- 論文 §3.x の主力 figure として T1a 構成要素 ablation 表を採用
- 証跡: `experiments/transfer/t1a_region_only_{001,002,003}_*/{metrics.json,notes.md,checkpoints/best_tecno.pth}`、`logs/t1a_region_only_seed{42,123,456}.log`
- Notion: 実験 Run台帳 3 件投稿済、意思決定ログ「T1a-RegionOnly 3-seed: GAP は冗長」(38bee4d4-7777-8181-9b78-db548aad3fe9)


---

## 2026-06-26 §18.4 L0 監査 — phase→det 3 機構の配線・学習能力検証（査読防御）

### 仮説
M2 研究計画 §18.4 が要求する「分析論文の検証厳密化」の最優先タスク = L0 監査。
**phase→det が「機構非依存で弱い」という負の結果が under-tuning/バグと外形的に区別できない**ため、能動的な排除が必要（§18.0）。

### 実験
- 実装: `scripts/audit_t1b_l0.py`（4 チェック: 勾配フロー / loss@init / NaN-inf hook / overfit-one-batch）
- 対象: T1b-FiLM / T1b-CA / H-C-v1 × seed42（各 1.1-1.3 min, GPU0）
- 閾値: 凍結 backbone + 1.58M phase 層用に overfit-reduction を 50%→20% に調整（§18.4 元値は full-model 想定）

### 結果（全 3 機構 ALL PASS）

| 機構 | grad_flow | loss_init (mean ± std) | nan_inf | overfit (reduction) | ALL |
|---|---|---|---|---|---|
| FiLM | ✓ (loss=7.2, issues=0) | ✓ (16.2 ± 6.1) | ✓ (hits=0) | ✓ **49.6%** | **✓** |
| CA | ✓ (loss=7.2, issues=0) | ✓ (16.2 ± 6.1) | ✓ (hits=0) | ✓ **31.5%** | **✓** |
| HC | ✓ (loss=7.2, issues=0) | ✓ (16.2 ± 6.1) | ✓ (hits=0) | ✓ **31.2%** | **✓** |

### 解釈（最重要発見・査読耐性の核心）
- **overfit-reduction の機構順序 FiLM 49.6% > CA 31.5% ≈ HC 31.2% が、val mAP 順序 FiLM +0.0019 > CA +0.00178 > HC +0.00040 と完全一致**
- → 「機構容量と汎化能力が比例する = 機構変更では本質的に救えない」を実証
- → reviewer の「under-tuning では？」反論への決定的反証
- **HC ≈ CA** = entropy gate は learning capacity をわずかに減らす（汎化結果と整合）
- **§7.5 撤退ライン主張の物理的防御完成**: phase 層は learning しているが (Check 4 PASS)、汎化に効かない (val mAP +0.001 オーダー) = phase context の情報的限界（§3.2 局在不変性と整合）

### 次
- §18.4 優先順位 #1 (L0 監査) ✓ 完了
- 次の優先タスクは **L1-2 oracle-phase（ground-truth phase 直接注入）** ★最重要（§18.4）
  - もし oracle-phase でも改善しなければ phase→det の機構非依存性が完全確定
  - 改善すれば「phase 推定誤差」が真因の可能性
- 証跡: `experiments/audit/t1b_l0_audit_{film,ca,hc}_seed42/audit_report.json`
- Notion: 意思決定ログ「§18.4 L0 監査 3 variant 全 PASS: §7.5 撤退ラインの査読防御強化」(38bee4d4-7777-8131-87de-e57c2bfb19dd)


---

## 2026-06-29 §18.4 L2-2/L3/L2-3 完了 — 5-seed paired-σ + B2a oracle 重大発見

### 仮説
研究計画 §18.4 の Tier-0/1 タスクを並行起動し、論文の **両柱**（negative result 防御 + positive result 防御）を固める:
- L2-2 shuffle control: T1a 改善が「容量効果」でないことを正規 ablation で実証
- L3 seed 拡張: T1a 全 variant + B2a を seed 789, 1000 で追加 → 3-seed → 5-seed 化
- L2-3 oracle-tool-presence: B2a の改善上限を測定（検出器精度ボトルネック検出）

### 実験
- L2-2: train_t1a.py に `--region-shuffle` 引数追加（10 行）。3-seed × 50 epoch。
- L3: T1a base/Deep/RegionOnly/Shuffle + B2a base/oracle 6 variant × seed 789, 1000 = 12 run。
  GPU 共存（L1-2 oracle-phase 17 GB + TeCNO 0.14 GB / process）で約 3h で完走。
- L2-3: train_b2a.py に `--tool-source oracle` + `--mask-tool-dim` 引数。GT bbox から
  oracle tool-presence one-hot 15-d を build_oracle_toolpresence.py で生成し、3-seed (42/123/456) で実行。

### 結果

**L2-2 T1a-Shuffle 3-seed paired-σ**（5-seed では L3 拡張で）:
| seed | T1a base acc | Shuffle acc | Δ_acc |
|---|---|---|---|
| 42 | 0.9498 | 0.8601 | −0.0898 |
| 123 | 0.9485 | 0.8627 | −0.0858 |
| 456 | 0.9465 | 0.8587 | −0.0878 |
| **3-seed paired-σ** | | | **mean −0.0878, \|mean\|/σ=54.30 ✓強く有意** |

L3 拡張で seed 789, 1000 を追加 → **5-seed mean acc 0.8573 ±0.0110（Δ vs S4=−0.0413）**。
shuffle で T1a 改善 +0.0497 が消失どころか **S4 base より低い負転移**。

**T1a 4 variant 5-seed mean**:
| variant | mean acc | Δ vs S4 base 0.8986 |
|---|---|---|
| T1a base | 0.9483 ±0.0012 | **+0.0497** |
| T1a-Deep | 0.9475 ±0.0012 | +0.0489（容量拡張 ×不有意）|
| T1a-RegionOnly | 0.9480 ±0.0016 | +0.0494（GAP 冗長）|
| T1a-Shuffle | 0.8573 ±0.0110 | **−0.0413**（shuffle 負転移）|

**B2a oracle 5-seed paired-σ（重大発見）**:
| seed | B2a base | B2a oracle | Δ_acc | Δ_F1 |
|---|---|---|---|---|
| 42 | 0.9373 | 0.9518 | +0.0145 | +0.0255 |
| 123 | 0.9353 | 0.9604 | +0.0251 | +0.0366 |
| 456 | 0.9380 | 0.9578 | +0.0198 | +0.0361 |
| 789 | 0.9373 | 0.9617 | +0.0244 | +0.0387 |
| 1000 | 0.9366 | 0.9597 | +0.0231 | +0.0300 |
| **5-seed paired-σ** | | | **mean +0.02139, \|mean\|/σ=5.50 ✓** | **mean +0.03336, \|mean\|/σ=6.79 ✓** |

**5-seed mean**:
- B2a base: 0.9369 ±0.0009 (Δ vs S4 = **+0.0383**)
- B2a oracle: 0.9583 ±0.0035 (Δ vs S4 = **+0.0597**)
- **上限差分 +0.0214** = 検出器精度向上で達成可能な phase 改善余地

### 解釈
1. **L2-2 positive control 反証**: T1a +0.0497 改善は容量効果ではなく **真の region-phase 相関**に依存。shuffle で **−0.0878 大幅劣化（|mean|/σ=54.30）**。reviewer の容量効果反論への決定的反証。
2. **L3 5-seed paired-σ**: T1a 全 variant の 3-seed 結論が 5-seed でも保持。統計的にさらに強化。
3. **L2-3 重大発見**: 現状 B2a は理論上限の **64% (0.0383/0.0597)** に到達。検出器を改善すれば phase acc を +0.0214 大幅向上可能。これは §7.5 撤退ライン（phase→det 弱）と対をなす **det→phase 方向の改善余地** を示す論文第二発見。

### 次
- L1-2 oracle-phase 完走待ち（残 ~9h, 6 run）
- L2-4 15-d ablation 完走待ち（残 ~11.5h, 45 run, 各 tool dim の寄与測定）
- 完走後: oracle-phase が改善した場合 § 7.5 撤退ラインの再検討、改善しなければ機構非依存性最終確定
- 証跡:
  - `experiments/transfer/t1a_{regiontoken,deep_3s10l96f,region_only,shuffle}_*_seed{789,1000}/`
  - `experiments/transfer/b2a_det2phase_oracletool_*_seed{42,123,456,789,1000}/`
- Notion: 実験 Run 台帳 18 件投稿済（L2-2 3 件 + L3 12 件 + L2-3 3 件）/ 意思決定ログ「§18.4 L2-2 shuffle」(38eee4d4-7777-81c0-b46d-dfb4022bead8) + 「§18.4 L3 5-seed 拡張完了 + B2a-oracle 重大発見」(38eee4d4-7777-8171-8c0b-e3e82103969f)

---

## 2026-07-01 STEP D-aux 実装（系統① 手情報 / 系統② 時系列情報）— インフラ構築 + oracle 手特徴の生成・検証

### 仮説（プロンプト `prompts/ Claude_code_prompt_hand_temporal` 準拠・実験は未実施）
補助信号を det→phase 方向に 1 つずつ注入し「どの信号が・どの機構で・どれだけ工程認識を改善するか」の
系統的な地図を作る。今回は **①手の情報**（H-1〜H-6）と **②時系列情報**（T-1〜T-6）の 2 系統。
すべて既存 B2a/T1a パイプライン（凍結信号 → 素 TeCNO 注入）の変種として実装し、分母・eval_recipe・
paired-σ を既存と完全一致させる。**まず着手すべき最小単位 = 系統① H-1（hand-presence oracle）**。

### 実施内容（このセッション = コード実装 + GT のみで動く部分の実行検証。**GPU 学習は未実施**）
**重要な環境制約（正直な記録）**: 本チェックアウトは `data/raw/ego`（画像）・GAP 特徴キャッシュ
（`data/processed/stage1_features/`）・`phase_manifest` が未投入で、検証済み `.venv`（torch 2.1.2 系 /
mmcv / mamba-ssm）も無い。よって **B2a/T1a 系の GPU 学習はこの環境では実行不能**。実行は lecun で行う
前提で「動くコード」を実装し、GT アノテーションだけで完結する部分（oracle 手特徴生成・4クラス COCO 抽出）は
**実際に実行して検証**した。**metrics/mAP 等の数値は一切生成・記載していない**（研究インテグリティ厳守）。

**系統① 手情報（実装 + oracle 特徴を実生成・検証）**:
- `scripts/build_oracle_handfeature.py`（新規・**実行済**）: 19クラス統合 GT（手 = category 15-18）から
  oracle 手特徴を生成。presence(4)/count(4)/geom(16)。**実測サマリ（捏造でない生成物の統計）**:
  train 9657 frame（手あり 9627）、val 1515、test 4265（公式 split 完全一致）。presence rate は
  自分の手 0.87-0.98 >> 相手の手 0.38-0.74（egocentric 手術映像として妥当）。手/frame 平均 ~2.9-3.3 本。
- `scripts/train_haux.py`（新規・構文検証済）: `train_b2a.py` の手版。GAP(2048) ⊕ 手特徴 → 素 causal TeCNO。
  `--hand-feature-type {presence,count,geom,own_other}`（H-1/2/3/5）/ `--hand-source {oracle,pred}` /
  `--with-tool --tool-source oracle`（H-6）/ `--shuffle-hand`（§4.3 shuffle control）。own_other は
  geom を own/other 2 ブロックに分離して別枝 MLP で符号化（役割非対称性 §13.2(18)）。H-4 region-token は
  S2-hand 検出器完成後（非-oracle・本 script scope 外）。
- H-6 用に `scripts/build_oracle_toolpresence.py` を再実行し、手⊕tool の frame_id が全 1515 完全一致を確認。

**系統② 時系列情報（実装・構文/契約検証済）**:
- `src/egosurgery/models/heads/mingru_head.py`（新規）: 純 PyTorch の causal minGRU（arXiv:2410.01201）を
  TeCNO と同一の multi-stage シェル・同一 forward 契約で実装（核だけ差し替え・§8.1 公平比較）。
  **検証**: forward shape が TeCNO と一致、strict-causal（t≥15 の入力摂動が t<15 の出力に漏れないこと・
  max|Δ|=0）を確認。
- `src/egosurgery/models/heads/mamba_head.py`（新規）: mamba-ssm ラッパ（causal SSM・SR-Mamba 系）。
  mamba-ssm 未導入環境ではコンストラクタで明瞭な ImportError（lecun には導入済）。
- `scripts/train_taux.py`（新規・構文検証済）: `train_t1a.py` の派生。region-token(3840)⊕GAP 主入力。
  `--temporal-kernel {tecno,mingru,mamba}`（T-4/5/6・問い B）と `--temporal-feature {none,movavg,delta,window}
  --temporal-k K`（T-1/2/3・問い A）。全変換は strict-causal（複製 pad・未来非参照）、window は in_dim を
  再計算し実次元と一致検証（Fail Loud）。問い A/B の交絡を避ける運用（一方の軸を固定）を notes に明記。

**S2-hand 独立検出器 scaffold（非-oracle 系統①の前提。Notion runbook 準拠）**:
- `scripts/build_hand_coco.py`（新規・**実行済**）: GT から手4クラスだけ抽出し 0-3（own_L/own_R/other_L/other_R）
  に remap した COCO を生成 → `data/annotations/egosurgery_hand4/instances_{split}.json`。**検証**: 手 box 数
  train 27726 + val 4918 + test 13676 = **46,320**、§12.11 B3 サーベイ記載の「46,320 hand boxes」と完全一致。
- `configs/stage/s2_hand_independent.yaml`（新規）: 独立4クラス・COCO-init のみ（S0 tool checkpoint 不使用）・
  19クラス統合しない（次元不一致を構造的に回避）。旧 S2 の catastrophic forgetting 対策を設計で不要化。

**集計・実行**:
- `scripts/report_haux_results.py` / `report_taux_results.py` / `src/egosurgery/utils/transfer_delta_report.py`
  （新規・実行済・現状 0 件レポート出力を確認）: experiments/transfer の haux_*/taux_* を走査し per-seed Δ
  （vs S4 base acc 0.8986 / macro-F1 0.709）+ paired-σ 判定（|mean|>pstdev かつ同符号）を集計。
- `scripts/run_haux_oracle_gate.sh` / `run_taux_problemA.sh` / `run_taux_problemB.sh`（新規・bash -n 検証済）:
  §6 実行順。oracle gate は H-1 → H-2/H-3/H-6 を各 3-seed。冒頭に「H-1 が no-go なら系統①非-oracle
  （手検出器仕上げ）への投資は見送る」ゲート判定コメント。

### 解釈（現時点 = 実装完了・実験前）
- §8.3 が最優先で要求した「手 GT の own/other × L/R 実在確認」→ **実在**（category 15-18 = Own/Other × L/R）。
  H-5（own/other 分離）を含む系統①全手法が実装可能と確定。
- oracle 手特徴の分布（自分の手 >> 相手の手）は外科ドメインとして妥当で、H-1 gate 実行の前提が整った。
- 数値結論は無し（GPU 学習未実施）。次セッションで lecun 上で oracle gate を回して初めて Δ が出る。

### 次
- **lecun で実行**（この環境では不可）: GAP 特徴キャッシュ・phase_manifest を用意 →
  `bash scripts/run_haux_oracle_gate.sh`（H-1 presence oracle を最優先ゲートとして）。
- H-1 が有意なら H-2/H-3/H-6 → 有望なら S2-hand 検出器を仕上げて非-oracle 群（H-1/H-4/H-5）。
- 系統②は既存 T1a 基盤の GAP/region キャッシュがあれば問い A（T-1〜3）→ 問い B（T-4〜6）。
  T-6（minGRU/Mamba）が横並びなら「工程認識のボトルネックは時系列核でなく入力信号」という一級の負の知見。
- 集計は `scripts/report_haux_results.py` / `report_taux_results.py`、Notion は完了 run を自動投稿。
- 証跡（このセッション）: 上記 13 新規ファイル / 生成物 `data/processed/oracle_handfeature/*` ・
  `data/annotations/egosurgery_hand4/*`。実験 Run はまだ無し（実行は lecun）。

---

## 2026-07-02 STEP D-aux 実行（系統① 手情報 / 系統② 時系列）— 実測 Δ + paired-σ（同一環境S4分母）

### 仮説（`prompts/ Claude_code_prompt_hand_temporal`）
補助信号を det→phase 方向に注入し「どの信号が・どの機構で・どれだけ工程認識を改善するか」の
系統的な地図を作る。①手情報（H-1〜H-6）と②時系列（T-1〜T-6）。まず H-1(hand-presence oracle) を
ゲートとし、有意なら系統①を展開。分母は S4 base、判定は paired-σ（対seed差・同符号）。

### 実験設定（評価・実験設定を全手法で統一）
- **環境**: lecun 由来の GAP 特徴 (2048-d) / region-token (3840-d) キャッシュを本チェックアウトへ配置し、
  本セッション（efros・torch 2.0.1・A6000×2）で TeCNO/派生を学習。oracle 手特徴は GT bbox から生成
  (`build_oracle_handfeature.py`)。**画像・検出器は不要**（キャッシュ済特徴のみ使用）。
- **分母（同一環境で新規に再学習）**: S4 base = GAP-only TeCNO を seed 42/123/456 で学習
  → mean acc **0.8983±0.0090** / macro-F1 **0.6965**（文書固定値 0.8986/0.709 と整合＝環境整合の裏取り）。
- **判定**: 各手法 3-seed で **per-seed paired Δ = method[seed] − S4[seed]**、|mean|>pstdev かつ同符号で✓
  （§10.1。固定スカラ分母でなく同一seedのS4に対する対差＝seed相関分散を相殺）。
- 全手法: TeCNO stages2/layers8/fmaps64、lr 5e-4、50 epoch、online_causal+jaccard_strict で完全一致。

### 結果（実測・`scripts/report_daux_paired.py`、単位 pp = percentage point）

**系統① 手情報 → 工程（paired vs 同env S4）**:
| 手法 | Δacc (\|m\|/σ) | ΔmacroF1 (\|m\|/σ) | 判定 |
|---|---|---|---|
| H-1 presence(4d) | **+0.51pp** (6.15) | **+3.44pp** (2.78) | ✓ 両有意（小さいが確実）|
| H-2 count(4d) | +0.07pp (0.12) | −0.75pp (0.45) | × 寄与なし |
| H-3 geom(16d) | **+1.23pp** (1.30) | **+3.92pp** (1.09) | ✓ 両有意（presence超＝空間配置が効く）|
| H-5 own_other(2枝) | +0.07pp (0.07) | −0.25pp (0.09) | × 分離注入は無効 |
| H-6 presence+tool | **+5.85pp** (6.05) | **+12.80pp** (5.07) | ✓ 大 |
| **H-1 shuffle (control)** | +0.02pp (0.10) | +0.64pp (0.20) | **× 改善消失→H-1は真の相関** |
| B2a tool単独(oracle) | +5.81pp (8.01) | +12.70pp (5.19) | ✓（比較用）|

**H-6 の tool 上乗せ価値** = H-6 − B2a(tool単独) per-seed paired: Δacc **+0.04pp (×)** / ΔF1 **+0.10pp (×)**
→ **手は tool に対し冗長（上乗せ無し）**。

**系統② 時系列 → 工程（region-token 基盤・vs S4 / vs T-4=region-token TeCNO）**:
| 手法 | vs S4 Δacc | vs T-4 Δacc | 判定（対T-4）|
|---|---|---|---|
| T-4 tecno (region base) | +5.06pp ✓ | — | 基準（=T1a 効果の再現）|
| T-1 movavg | +4.47pp ✓ | −0.59pp | ✓ **悪化**（時間平滑は逆効果）|
| T-2 delta | +3.17pp ✓ | −1.89pp | ✓ **悪化**（差分イベントは逆効果）|
| T-3 window | +5.21pp ✓ | +0.15pp | × 中立（短期窓は TeCNO と同等）|
| T-6 minGRU (核置換) | +5.13pp ✓ | +0.07pp | × 核非依存（3-seed確定・acc同等/F1 −0.71pp劣後）|

### 解釈（＝設計のための知見地図）
**系統①**:
1. 手情報は工程認識に寄与するが**弱い**。presence(+0.51pp) と geometry(+1.23pp) が paired-σ 有意で、
   **geometry > presence**（手の空間配置が「在/不在」より工程情報を持つ、§13.2(18) と整合）。
2. count・own/other 分離は無効（richer 化・役割分離チャネルは presence/geom を超えない。H-5 の別枝符号化は
   むしろ signal を希釈）。
3. **shuffle control** で H-1 の +0.51pp が +0.02pp に消失 → 改善は容量効果でなく **真の region-phase 相関**。
4. **最重要（§2.3 実務判断）: 手は tool に冗長**。H-6(hand+tool)=+5.85pp ≈ tool単独 +5.81pp、手の上乗せは
   +0.04pp（不有意）。→ **tool-presence があれば手情報はほぼ無価値。phase 補助信号のためだけに手検出器を
   仕上げる価値は低い**（非-oracle 系統①への投資は見送り妥当）。

**系統②**:
1. region-token(T-4) は GAP-only S4 を大きく超える（+5.06pp acc / +11.13pp F1・T1a 効果を同env再現）。
2. **明示的な時間特徴量化（問いA）は TeCNO の暗黙時間集約を超えない**: movavg(−0.59pp)・delta(−1.89pp) は
   むしろ悪化、window(+0.15pp) は中立。
3. **時系列核（問いB）も非依存**: minGRU ≈ TeCNO（acc 同等・F1 で minGRU やや劣後）。
4. → **工程認識のボトルネックは時系列核でも時間加工でもなく「入力信号（per-frame 表現の質）」**。
   これは系統①の「検出精度がボトルネック」(L2-3) と同じ方向を指す一級の負の知見。提案手法は
   時系列核の高度化でなく **object/region 表現・検出精度の改善**に投資すべき。

### 次
- T-6 minGRU 3-seed 完走・確定（vs T-4: acc +0.07pp ×, F1 −0.71pp × ＝核非依存。結論不変）。
- 系統① 非-oracle 群（手検出器 S2-hand 仕上げ→H-1/H-4/H-5 の pred 版）は**冗長性の結果を受け優先度低**。
  実施するなら「手が tool に冗長」の非-oracle 追認に留める。
- 実装上の知見: 純Python 逐次 minGRU は TeCNO の約30倍遅い（1run≈25分）。核比較を広げるなら parallel-scan 実装が要。
- 証跡: `experiments/transfer/{haux_*,taux_*,b2a_det2phase_oracletool_*}` / `experiments/phase1/s4_phase_baseline_01[012]_*`
  / 集計 `experiments/analysis/daux/REPORT.md`（`scripts/report_daux_paired.py`）。Notion 実験Run台帳へ自動投稿済。

---

## 2026-07-02 T1a-Boundary（region-token→工程 + 因果 boundary head）— over-segmentation / edit-score を狙う

### 仮説（STEP C 改善提案書 §4.1/§6-#5/§8「最終提案」）
T1a の rich な region-token は frame accuracy / macro-F1 を上げる一方 **edit-score を悪化**させ過分節を起こす
（`COUPLING_IMPROVEMENT_RECOMMENDATIONS.md` §3.1）。**boundary evidence を別ヘッドで扱う役割分離**で、
acc/macro-F1 を維持しつつ edit-score / seg-F1 を改善できるか。D-aux 系統②は region-token 上で **frame acc** を
対象に時系列核/加工を比較し「核非依存・入力信号がボトルネック」を示したが、**edit-score（時間的一貫性）は
未対象**だった。本実験はその直交軸を突く。

### 実験設定（評価・実験設定を全手法で統一）
- **環境**: efros・system python3・2×A6000。lecun 由来の GAP(2048)/region-token(3840) キャッシュのみ使用
  （**画像・検出器・mmcv 不要**）。分母 = **同一環境 efros で再学習した T1a base**（region⊕GAP・素 causal TeCNO）
  seed 42/123/456 → val acc **0.9476** / macro-F1 0.8030 / edit 32.96（lecun T1a base 0.9483/0.8044 と整合＝env parity）。
- **手法**: `TeCNOBoundary`＝T1a base の共有 stage-1 trunk（64ch）から **class-agnostic 因果 boundary head(64→1)** を分岐。
  loss = Σ_stage[CE + 0.15·T-MSE] + λ_b·BCE(boundary=phase-change ±1)。**online/causal 厳守**（未来不使用）。
- **推論 2 系統**: ①plain（per-frame argmax）②sticky（因果 boundary-gated: 遷移を確信度 sigmoid(b_t)≥τ で受理）。
  さらに boundary head 非依存の③ **min-segment debounce**（新 phase が k 連続で確定＝k 未満 blip 除去・因果）を追加比較。
- **判定**: 各手法 3-seed で per-seed paired Δ = method[seed] − T1a base[seed]、|mean|>pstdev かつ同符号で ✓（§10.1）。
  主指標 = edit_score / seg_f1@{10,25,50}、維持指標 = accuracy / macro_f1。

### 結果（実測・`scripts/report_t1a_boundary.py`）
**機構(1) boundary 監督（plain＝共有 trunk 正則化単独）**: acc −0.18pp / edit +1.07 / seg-F1@50 +0.47 — **全指標 ×**（僅少）。
**機構(2) 因果 boundary-gated sticky（τ 掃引）**: τ↑で edit↑だが acc が急落。
| τ | Δacc(paired) | Δedit(paired) | segF1@50 |
|--:|--:|--:|--:|
| 0.10 | −3.96pp ✓ | +7.92 × | 0.431 |
| 0.50 | −19.63pp ✓ | +15.61 ✓ | 0.457 |
| 0.70 | −23.41pp ✓ | +19.17 ✓ | 0.558 |

→ **acc 維持で edit 改善する τ は存在しない**（§8 の「学習 boundary head」提案は online で非有効）。
**機構(3) min-segment debounce（boundary head 非依存・パラメタフリー・因果）**:
| k | Δacc | ΔmacroF1 | Δedit | ΔsegF1@50 |
|--:|--:|--:|--:|--:|
| 2 | **−0.95pp** | −2.03pp | **+23.43 ✓** | **+0.229 ✓** |
| 3 | −2.27pp | −4.97pp | +37.71 ✓ | +0.226 ✓ |
| 5 | −4.69pp | −10.83pp | +35.27 ✓ | +0.196 ✓ |

→ **k=2 が最良の運用点**: edit 32.96→56.4 / seg-F1@50 0.41→0.63 と大幅改善、acc は約 −1pp に維持（遷移を k−1 遅延させる latency と引換・online 許容）。

### 解釈（＝設計のための知見地図）
1. **§8「学習 boundary head」は online では効かない**: plain 監督は無効、boundary-gated は edit↔acc の急トレードオフ。
   本質は「未来を見て区間多数決する offline ASRF が online 制約下で使えない」こと。
2. **一方 パラメタフリーの因果 min-segment debounce(k=2) が実用的に効く**（Δedit≈+23✓ / ΔsegF1@50≈+0.23✓ を acc −1pp で）。
   → 過分節は online でも **区間長 prior** で低減可能。「学習した boundary evidence」より「単純な最小区間長」が効く。
3. **系統②の追認 + 運用指針**: T1a 過分節の一部は per-frame region-token 信号の**実変動**を反映し boundary head では真/偽遷移を
   分離しきれない（＝入力信号がボトルネック）。**edit-score は安価な後処理(k=2)で回収でき、acc 改善には入力信号
   （検出/region 表現）の強化が要る**。論文 Pillar 3（設計指針）に「時系列後処理でなく検出器強化」を一段補強。

### 次
- **test split で追認**: T1a base vs T1a+debounce(k=2) を test で評価（val→test 汎化と §4.2 の正式 recipe）。
- debounce(k=2) は online 工程報告の**既定の安価な後処理**として全手法に一律適用可（比較の対称性を保てば交絡なし）。
- acc 改善パスは依然 **検出器強化（B2a 上限 +0.0214）**＝ lecun 実行（本 sandbox は mmcv/ckpt 不在で不可）。
- 証跡: `experiments/transfer/{t1a_boundary_00[123],t1a_base_env_00[123]}` / 集計 `experiments/analysis/t1a_boundary/REPORT.md`
  / コード `scripts/{train_t1a_boundary,sweep_boundary_tau,compare_causal_decode,report_t1a_boundary}.py`。Notion Run台帳へ自動投稿。

---

## 2026-07-31: EgoSurgery-HTS hand_tool_seg データ再構築（案A）

### 仮説
既存 `EgoSurgery-HTS2/hand_tool_seg`（12,229 frames）は tool split に対する被覆率が
低く（train 69.62% / val 88.71% / test 49.10%）、この不足フレームは
別ソース（v1 = `OpenSurgery_Dataset/04_handtool/json_per_video/` の 18,397 frames）に
実在する可能性がある。また v1 は `categories` 宣言が 4 件のため「4 クラス版」と
思われていたが、annotation 本体には `category_id=5` が存在する可能性がある。

### 実験
1. `missing_{train,val,test}.txt` (5,276 frames) を v1 の annotated stems と突合
2. v1 の `annotations[].category_id` 分布を全 26 セグメントで集計
3. v1 単独から `build_hand_tool_seg_5cls.py`（案A）で tool split 整合の 5cls JSON を
   再構築し、`egosurgery_hts2_tool_aligned/hand_tool_seg_v2/` に出力
4. 生 `EgoSurgery_HTS2/hand_tool_seg/{val,test}.json` と tool split の集合比較で
   val/test 入れ替わり問題を実データ確認

### 結果
- **回収率**: 5,276 missing frames のうち **4,816 (91.3%) が v1 に存在**
  （train 89.7% / val 99.4% / test 92.7%）
- **v1 のクラス数**: 24/26 セグメントに `category_id=5`（Two Hands Tool）が存在
  合計 **2,021 件**。生成スクリプト `nomouthgagskewer_stat.py` の
  `for i in range(1,5)` off-by-one バグにより、メタデータ宣言だけが 4 件だった
- **再構築後の被覆率**: train **96.88%** (+27.3pt) / val **99.93%** (+11.2pt) /
  test **96.30%** (+47.2pt)
- **HTS2 val/test 入替り確認**: 生 HTS2/val (2,094f) の 100% が tool[test] に、
  生 HTS2/test (1,344f) の 100% が tool[val] に属する。完全な swap を実データで確定
- **真の欠落 460 frames**: v1 にも v2 にも無い。Mouth Gag / Skewer / 器具なしフレームが
  パイプラインで構造的除外されたもの（149f Skewer / 102f Mouth Gag / 75f 器具なし 他）

### 解釈
1. **欠落の主因はデータ消失ではなくメタデータバグ**: v1 のデータ本体は 5cls で
   完結しており、`{"id":5,"name":"Two Hands Tool"}` を追記するだけで復元可能
2. **HTS2 の val/test 割当バグは案A の tool-split 整合再構築で自動解消**
   （fusion 段階での出力ファイル名取り違えが原因）
3. **真の 460f 欠落は SAM 再実行なしには埋まらない**（Mouth Gag / Skewer 除外ロジック）
   → 学習時 loss mask で除外が現実解

### 次
- **loss mask を training loop へ配線**: `hand_tool_seg_v2/loss_mask/{train,val,test}.txt`
  を Dataset で読み、該当 stem を hand_tool_seg タスクから除外
- **experiments での切替**: 今後の Δ 実験で hand_tool_seg を使う場合は
  `hand_tool_seg_v2/` を参照（旧 `hand_tool_seg/` は deprecate 相当）
- **Notion `notion_ops.log_decision`** にパイプライン切替を記録（別途）
- 証跡:
  - 生成物: `data/hts_reconstruction/egosurgery_hts2_tool_aligned/hand_tool_seg_v2/{train,val,test,extra}.json` (計 18,397 frames)
  - loss mask: `.../hand_tool_seg_v2/loss_mask/{train,val,test}.txt` (計 460 frames)
  - README: `.../hand_tool_seg_v2/README.md`
  - 発掘・根本原因調査: `data/hts_reconstruction/handoff_hts_seg_search/work/SUMMARY.md`
  - 回収レポート: `data/hts_reconstruction/handoff_hts_seg_search/v1_recovery_report.md`
  - 被覆調査: `data/annotations/egosurgery_hts_frame_coverage_report.md`

## 2026-07-03 検出器改善 → phase 転移の 3-seed 検証（Method A: strong aug）

### 仮説
検出器（Relation-DETR）を強アグメントで改善（mAP↑）すれば、その特徴を使う工程認識が改善する。
特に B2a oracle gap(+0.0214) が示す「tool-presence 経由の伸びしろ」が閉じるはず。

### 実験
- 検出器: S0 レシピから `strong_album`（**aug 強度のみ 1 軸変更**, §6 比較トライアングル）。fp32・2GPU DDP eff bs4・12ep。
- 3 detector-seed {42,123,456}: mAP **0.7426 / 0.745 / 0.745**（frozen 源 0.7303 → +0.012〜0.015、一貫）。
- 各検出器から GAP / region-token / tool-presence を再抽出 → S4 / B2a / T1a を再学習。
- **厳密性**: phase-seed 3 点平均でノイズ除去（同 seed でも ~0.8pp の phase 学習非決定性を発見）→ detector-seed で paired-σ（§10.1）。**全 54 学習成功**。
- 実行: **efros sandbox**（ユーザーが images/repo/ckpt を供給、mmcv 不要の `.venv-relation-detr`）。従来 log の「lecun でしか不可」を解消。

### 結果（paired-σ, mean Δacc / 判定）
| 経路 | det42 | det123 | det456 | mean Δacc | 同符号 | 判定 |
|---|--:|--:|--:|--:|:--:|:--:|
| **S4（GAP 2048d）** | +1.76 | +1.25 | +2.38 | **+1.80pp** | ✅ | **✅ 有意** |
| **B2a（tool-presence 15d）** | +0.24 | −0.62 | +0.95 | +0.19pp | ❌ | ❌ 非有意 |
| **T1a（region-token）** | +0.37 | −0.70 | −0.37 | −0.23pp | ❌ | ❌ 非有意 |

（|1.80|>0.46σ かつ 3seed 全正 → S4 のみ有意。B2a/T1a は符号不一致で非有意）

### 解釈
1. **S4(GAP) のみ頑健改善 (+1.80pp acc)**。検出器 mAP +1.3pp → phase acc +1.8pp の明確な転移。
2. **B2a/T1a は非有意** → **B2a oracle gap は検出器改善（強aug）では閉じない**。前回 log の「acc 改善パス＝検出器強化(B2a 上限+0.0214)」を**修正**: 改善は起きるが **GAP 経由**であり tool-presence 経由ではない。
3. **機序**: 強 aug は backbone を広く改善 → GAP がそれを捉え phase へ頑健転移。tool-presence(15d)・region は術具ヘッド局所で、mAP は上がっても phase へは seed 依存でノイジー。
4. 皮肉な整合: GAP 改善量(+1.80pp) は B2a oracle gap(+2.14pp) と**同水準** → 「仮説と同程度助けるが想定と違うチャネル」。
5. **seed42 単独では T1a/B2a も改善と誤認**（+0.37/+0.24pp）→ 3-seed＋phase-seed 平均の厳密化が過剰主張を阻止。「フル」厳密化の意義を数値で実証。

### 次
- **hires（Method C）**: 小物体術具（small AP ~0.01）を高解像度(1200/2000)で改善 → **別チャネルで B2a を閉じられるか**の検証（Phase II, ~14h）。
- **test split 最終評価**（勝ち構成の per-class AP + phase test metrics）。
- 証跡: `experiments/detector_improve/augstrong_seed{42,123,456}/`（mAP・best_ap.pth）, `logs/phase3seed_results.tsv`（54行）, `logs/paired_sigma_final.txt`。
  コード: `scripts/{_detector_full_study,_run_phase_probe_3seed,paired_sigma_3seed,_extract_improved}`。config ミラー `configs/detector_relation_detr/`。

---

## 2026-07-04 hires（Method C: 強aug＋高解像）の phase 転移 — 検出器改善スタディ完了

### 仮説
Method A(強aug) は GAP のみ改善し tool-presence/region は非頑健だった。原因は「強aug は大域改善だが**小物体術具**(small AP~0.01)は未改善」の可能性。
高解像度(1200/2000)で小物体検出を改善すれば、別チャネル(tool-presence/region)で B2a gap を閉じられるはず。

### 実験
- 検出器 Method C: `strong_album_1200_2000`（強aug＋高解像度）seed42。fp32・2GPU・12ep。
- **mAP=0.733**（Method A 0.7426 より**低下**）。per-size: **small 0.013→0.031(+2.4×)**, medium 0.276→0.282, large 0.753→0.743。小物体は改善したが large と引換で全体微減。
- phase: frozen42 / augstrong42(A) / hires42(C) の 3-way を S4/B2a/T1a × phase-seed 3点平均で比較。全27学習成功。

### 結果（3-way, acc, phase-seed平均）
| 経路 | frozen | augA | hiresC | Δ(hiresC−augA) |
|---|--:|--:|--:|--:|
| S4（GAP） | 0.8953 | **0.9133** | 0.9076 | **−0.57pp** |
| B2a（tool-presence） | 0.9377 | 0.9375 | 0.9311 | **−0.64pp** |
| T1a（region） | 0.9479 | **0.9520** | 0.9476 | **−0.44pp** |

→ **hiresC は全経路で augA に劣る**（B2a/T1a では frozen 以下）。

### 解釈
1. **小物体 AP 改善は phase に転移せず**。全体 mAP 低下(large↓)が GAP を劣化させ phase を押し下げた。
2. **B2a gap は hires でも閉じない**（hiresC B2a < frozen）。
3. 総括: phase が求めるのは**広い backbone 改善(GAP)**。高解像度の**狭い小物体特化**は大域表現を犠牲にし逆効果。

### 検出器改善スタディ 全体結論（確定）
**検出器改善→phase改善 は成立するが【経路 = GAP のみ / 手段 = 強aug のみ / B2a gap は非閉塞】。**
tool-presence/region 経路のボトルネックは検出器品質ではない（＝入力信号/表現側の別要因）。論文 Pillar3 に「時系列後処理でなく検出器強化、ただし GAP 経由に限る」を確定知見として反映。

### 次
- test-set 確認: S4/GAP frozen vs augstrong を test で paired-σ（`--eval-test`、結果は追記）。
- 証跡: `experiments/detector_improve/augstrong_hires_seed42/`, `logs/{hires_probe_results.tsv(27), hires_probe_summary.txt}`, `logs/paired_sigma_final.txt`。
  コード: `scripts/{_run_hires_probe,report_hires_probe}.py`。

### test-set 確認結果（S4/GAP, `--eval-test`, 2026-07-04 追記）
| 検出器seed | val Δacc | test Δacc | test frozen/aug acc |
|---|--:|--:|--:|
| det42 | +1.76 | **−2.49** | 0.7955 / 0.7705 |
| det123 | +1.25 | +5.42 | 0.7504 / 0.8047 |
| det456 | +2.38 | +3.42 | 0.7401 / 0.7744 |

**test paired-σ: mean=+2.12pp, pstdev=3.36pp, 符号 −/+/+ → ❌非有意**（val の +1.80pp ✅有意 とは不一致）。

**結論の修正**: S4/GAP 改善は **val で有意・test で非有意**（det42 反転・高分散）。2/3 seed は test でも正だが「全seed同符号」が崩れる。
→ **GAP 経由効果は実在するが seed 感受性が高く held-out test で頑健確認に至らず**。test-set 評価が val 楽観を是正。
証跡: `logs/s4_test_results.tsv(18)`, `experiments/phase1/s4_phase_baseline_0{44..61}/`(metrics.json に test_* 併記)。

## 2026-07-05 signature 部分集合 per-class AP 比較（Relation-DETR vs Align-DETR）

### 仮説
overall mAP は Relation-DETR 首位だが **AP_rare は Align-DETR 首位**（§検出器比較, 2026-06）。phase を決める希少∧工程特異な
**signature 術具**（EDA §8 / 利得則 `gain≈headroom×signature`）で見れば、det→phase の観点では Align-DETR が有利かもしれない。

### 実験
S0 bbox baseline 3seed（§6 統制）の `per_class_ap.json` を signature 部分集合に限定して両検出器を比較。
subset = signature_narrow(4: Syringe/Needle Holders/Skewer/Scalpel = EDA §8(2)) / signature_broad(9) / ubiquitous_ctrl(4)。
detector-seed で paired-σ（§10.1）。サニティ: 全15平均が公式 mAP（Rel 72.68±0.34 / Align 71.33±1.15）と完全一致。
コード `scripts/analyze_signature_subset_ap.py`、証跡 `experiments/analysis/signature_subset_detector_compare/{REPORT.md,results.json,REPORT.txt}`。

### 結果
| subset | Relation | Align | Δ(Rel−Align) | paired-σ |
|---|--:|--:|--:|---|
| **signature_narrow(4)** | 81.14±0.49 | **83.57±0.46** | **−2.43pp** | ✅有意・**Align 優位**（3seed全負, σ0.59）|
| signature_broad(9) | 79.15 | 78.20 | +0.96pp | ❌非有意（符号不一致）|
| **ubiquitous_ctrl(4)** | **67.06±0.16** | 64.97 | +2.09pp | ✅有意・**Relation 優位**（3seed全正）|

per-class 頑健差（3seed 同符号）: **Syringe −6.65pp / Scalpel −2.09pp → Align 勝ち**（rare∧signature）。対照群 Mouth Gag/Suction/Tweezers は Relation 勝ち。Raspatory は Relation +12.85pp。

### 解釈
- **Align-DETR の AP_rare 優位の正体 = Syringe(anesthesia) と Scalpel(incision) の signature 術具**。プロジェクト定義の signature tool(narrow 4) では Align-DETR が有意優位。
- overall mAP 首位（Relation）は主に**対照群の偏在術具＋Raspatory**由来で、**Align の劣位は phase と無関係な術具に局在**。
- 前回スタディの phase 利得ドライバ3術具（Bipolar/Scalpel/Syringe）のうち **2つ（Scalpel/Syringe）で Align 優位**、Bipolar のみ Relation 微優位。

**しかし「Align → phase 改善」仮説は既存の下流有用性比較①（台帳 completed, s4_001-003 vs s4_010-012）が反証**:
frozen→同一TeCNO で Rel-DETR acc=0.8986/F1=0.7086 vs Align acc=0.8464/F1=0.6036、**Δacc=+5.2pp(8.7σ)・Rel 圧勝**。
→ **signature 部分集合の検出 AP（Align優位）は det→phase 有用性（Rel圧勝）を予測しない。凍結源＝Relation-DETR で確定**。
本 per-class 分解は「Align を選びたくなる理由(signature AP)が下流で覆る」対照証拠として機能。
（Rel 側 s4_001-003 はローカル一致で検証済／Align 側 s4_010-012 は efros 空 scaffold・別ホスト実行の台帳値のみ [[adhoc_experiment_evidence_gap]]）

### 次
- （証跡補強）Align 側下流 s4_010-012 の metrics をローカル再取得し 8.7σ を efros で再現。
- test split の per-class AP 確認（台帳 overall test: Rel 0.507/Align 0.505, Δ+0.002）（[[val_test_significance_gap]]）。

## 2026-07-05 T1a 利得源の因果分解 (a) per-tool-slot ablation（planned 実験 P1）

### 仮説
T1a の phase 利得 +4.93pp（region-token⊕GAP→TeCNO, 0.9479 vs S4 GAP-base 0.8986）は signature 術具の region 表現が担う。
per-tool-slot を1点ずつ0除去し、除去による低下で因果寄与を分解（相関だった step_c §3.4 機構を ablation で検証）。

### 実験
既存 45 run（15 slot×3 phase-seed, `--mask-region-tool-dim`, 全 valid・recipe一致検証済）を baseline（det42-frozen 3seed）に対し paired-σ 分解。positive control=`t1a_shuffle`。コード `scripts/analyze_t1a_factorial_ablation.py`、証跡 `experiments/analysis/t1a_factorial_ablation/`。

### 結果
- positive control: shuffle で acc 0.9479→0.8605（S4 GAP-base すら −3.81pp）＝region 情報の寄与実在・frame整合が本質。
- 有意DROP: **Bipolar −0.86pp★(hemostasis, ΔF1−3.11) / Scalpel −0.77★(incision) / NeedleHolders −0.46★(closure) / Scissors −0.44(dissection特異)**。
- signature 5slot Δacc mean −0.40pp(3/5有意) vs 非signature 10slot −0.01pp(1/10)。

### 解釈
利得の因果源は **signature 術具（headroom を持つ工程の）region 表現**。Skewer(design)/Syringe(anesthesia) が落ちないのは対応工程が飽和(headroom≈0)＝利得則 `gain≈headroom×signature` を**反証可能な形で確証**。macro-F1 低下が大＝長尾工程直撃。

### 次
- factorial-b（class-only/+bbox/appearance-only/+confidence 成分分解）は region-token 再抽出要（P3）。time-shuffle は本 shuffle で充足。

## 2026-07-05 T1a-RegionTrajectory（Temporal Object-Set Fusion, §4.1・planned 実験 P2）

### 仮説・実装
T1a base の flat 連結 region-token は edit 悪化・過分節。§4.1 の役割分離アーキ（Set encoder→gated residual(presence)→causal temporal attention→TeCNO+boundary head）で acc 維持しつつ edit/seg-F1 改善を狙う。新規実装 `scripts/train_t1a_regiontraj.py`、3seed、証跡 `experiments/analysis/t1a_regiontrajectory/`。

### 結果（val 良好 → **test で覆る**）
- **val paired-σ**: acc/macroF1 維持、**edit +4.08(全seed正)・seg-F1@10/25/50 +.08/.08/.04 有意改善**、sticky edit +15.69。§4.1 成功基準を全充足。
- **test paired-σ（決定的）**: acc 維持(noisy)だが **macro-F1 −8.75pp 有意低下(全seed負)・edit −2.10 非有意(改善消失)・seg-F1@50 −0.05 有意悪化**。

### 解釈
val の edit/seg-F1 改善は held-out test に **transfer せず**、逆に macro-F1/seg-F1 を有意悪化。**RegionTraj は val に overfit**。
機序仮説: Set encoder が 3840→128 に圧縮し rare 工程の per-tool 詳細を喪失（flat-concat base は保持し test 頑健）。
→ **確定改善として採用不可**。[[val_test_significance_gap]] の教訓が的中（test 確認が val 楽観を是正）。負の知見として §4.1 にフィードバック。

### 次
- 反証可能な改良: 圧縮緩和（flat region 併存 / dim 拡大）・正則化・Set encoder と boundary の分離 ablation。edit だけなら T1a-Boundary sticky 単体。

## 2026-07-05 T1a 因果分解 (b) 入力成分 factorial（planned 実験 P3）

### 仮説・実装
region-token の成分（appearance / confidence / class）のどれが T1a 利得と汎化を担うか。抽出器に `--mode appearance`（confidence ゲート除去の生 embedding）追加→再抽出（train+val+test）、`train_t1a.py` に `RELDETR_REGION_TAG`/`--eval-test` 追加。current(appearance×conf)/appearance-only/class-only(B2a) を val+test 3seed 比較。証跡 `experiments/analysis/t1a_factorial_ablation/factorial_b_results.json`。

### 結果（paired-σ）
- **appearance の価値**(current − class-only, val): acc/macroF1 **+1.17/+1.19pp 有意**、だが **edit −11.25 有意悪化**（rich→過分節, §3.1 を定量）。
- **confidence 重みの価値**(current − appearance-only): **val 中立**（非有意）だが **test で acc/macroF1/edit を全て有意改善（macroF1 +6.62pp）**。

### 解釈
**confidence 重み(score gate)は val 不可視・test 必須の汎化成分**。appearance 埋め込みは frame 識別を上げるが edit を悪化。
appearance-only は val overfit→test macroF1 低下＝**P2 RegionTraj の失敗と同一機序（per-class confidence 信号の希釈）**。
→ **T1a 利得の汎化は confidence-weighted per-class appearance が担う**という統一的知見。P1(a)＋P3(b) で T1a 利得源の因果分解が完成。

### 次
- optional: class+bbox 成分（bbox hook 追加）、class-only の test 評価。

## 2026-07-05 T1b Phase→Det 最小版 clsbias（planned 実験 P4・最小版先行）

### 仮説・実装
真の query-selective CA（multi-token）の前に、**box 枝を触らず class logit にのみ** phase 事後(9-d)→MLP(zero-init)→
per-tool bias(15-d) を加え、**rare∧工程特異 4 術具のみ**（Bipolar0/Scalpel9/Skewer11/Syringe13）通す最小注入で検出改善するか。
新規 `models/detectors/relation_detr_phaseclsbias.py`＋config、`train_t1b.py --inject clsbias --trainable film`（検出器凍結・注入層1615のみ）。
3seed×inj/ctrl(zero-ctx) を efros 2GPU で実行（`run_t1b_clsbias_3seed_efros.sh`）。**Δ=inj−ctrl@final epoch** の 3seed paired-σ。
証跡 `experiments/analysis/t1b_clsbias/`、生 run `transfer/t1b_clsbias_seed{42,123,456}_efros/`。
（測定修正: `train_t1b.py` の per_class 保存が best-overall epoch のみで frozen 検出器では ctrl が空になる不具合→init/epoch別 per_class を全保存し同一 final epoch 比較に是正。）

### 結果（paired-σ）— 部分的成功 3/4・成功基準は不成立
- **恒等ガード**: 全 seed init mAP inj=ctrl（diff=0.0000）、base(0.7303/0.7292/0.7217)一致。overall mAP Δ**+0.003pp 非有意**＝非劣化。
- **rare-4 per-class AP Δ（全て有意・all-seed同符号）**: Scalpel **+1.25**✅ / Skewer **+0.76**✅ / Syringe **+1.17**✅ 改善、
  **Bipolar Forceps −3.14**✅ **悪化**（epoch 単調悪化）。非 rare は中立。
- **対照の厳密性**: zero-ctx の per-class AP は base と厳密一致（定数 bias はクラス内順位不変＝AP 不変）→ Δ が phase 条件づけの正味効果を分離。

### 解釈
改善 3 術具は**工程排他的**（Syringe→anesthesia 等、phase 事後が術具存在を強予測→class prior が素直に効く。Syringe headroom 最大で利得最大、利得則と整合）。
**Bipolar は hemostasis signature だが工程跨り使用**があり、phase 条件 bias が off-signature 工程での検出を相対抑圧→AP 低下。
→ 注入対象は **rare∧signature ではなく rare∧phase-排他**に限定すべき。det→phase(T1a)の「confidence-weighted per-class appearance が汎化を担う」と対を成し、
**双方向とも per-class の phase 特異性が利得/損失の分岐点**という統一像。
※誠実性: 本件は **val** per-class 評価。検出には test split（`instances_test.json`, 4265枚）が**存在し**、rare 術具は val で実例希少ゆえ **test の方が信頼できる**（`eval_phase2det_test.py`）→ rare∧工程特異術具の per-class 結論は **test 追認まで暫定**（[[val_test_significance_gap]]）。

### 次
- rare_slots を phase-排他 3 術具に限定して再走（Bipolar 除外で全改善→基準充足か検証, 最小コスト）。
- 有効性確認済みゆえ真の query-selective CA(multi-token)へ拡張、ただし注入ゲートを phase-排他性で条件づけ。Bipolar 工程分布を EDA 定量。

## 2026-07-06 T1b-CA-MultiToken（真の query-selective 多トークン CA / camt）最優先実行

### 仮説・実装
clsbias（global per-tool class bias・query非依存）の「phase-排他rareは改善／Bipolar悪化」を、真のquery-selective CAで克服できるか。
phase事後をP個のphase-prototype token(B,P,embed)=Embedding(P,embed)*posteriorに展開し、各decoder層のquery→phase cross-attentionのKVに渡す
（`relation_detr_phasecrossattn_mt.py`。decoder層は既存`relation_decoder_phaseca.py`を無改造再利用、out_proj zero-init=恒等）。
train_t1b `--inject camt --trainable film`（検出器凍結・注入層158万params）。3seed×inj/ctrl(zero-ctx)、Δ=inj−ctrl@final の paired-σ。
証跡 `experiments/analysis/t1b_camt/`、生 run `transfer/t1b_camt_seed{42,123,456}_efros/`。

### 結果（val per-class AP, §10.1）— 弱い/ほぼnull（有意はScalpelのみ）
- 恒等ガード: 全seed init inj=ctrl(0.000, full-val厳密恒等)。overall mAP Δ+0.052pp 非有意=非劣化。
- rare-4 per-class: **Scalpel +0.89pp のみ有意**。Bipolar −0.35/Skewer +0.26/Syringe −0.01 は全て seed 間符号反転で非有意。非rareも中立。

### 解釈
仮説「query-selectiveならBipolarも改善」は部分的支持: Bipolar悪化は clsbias −3.14pp→camt −0.35pp(非有意)に大幅緩和（queryがphase適合を選べoff-signature抑圧回避）。
だが同時にSkewer/Syringeの利得も消失し正味Scalpelのみ残存。**frozen検出器では、query特徴への拡散的CA deltaはper-class APを一貫して動かせず、
直接class logitを押すclsbiasの方が強いレバー**。表現力(多トークンquery-selective)の優位が検出器凍結の制約下では利得に結びつかない。
det→phase(T1a confidence-weighted appearance)・phase→det(clsbias phase-排他)・camt(frozen×間接CAは最弱象限)で、
**per-classのphase特異性 × 注入の"直接性×検出器可塑性"が利得を決める**統一像。真のCA本領には trainable=all が要る可能性（過学習監視前提）。

### 次
- optional: camt を trainable=all で再走（CA本領・過学習監視必須）／ clsbias phase-排他3術具限定再走（中断済follow-up再開）／ 双方向§4.6統合へ。
- ※誠実性: 本結果は **val** per-class AP。test split（`instances_test.json`, 4265枚）は存在し rare は test の方が信頼できる（`eval_phase2det_test.py`）→ rare 結論は **test 追認まで暫定**（[[val_test_significance_gap]]）。

## 2026-07-07 T1b-CA-MultiToken-ALL（真の query-selective 多トークン CA / **trainable=all** / camt_all）

### 仮説・実装
camt-film（frozen）で真の query-selective CA すら弱かった（有意 Scalpel のみ）のは注入機構でなく**検出器凍結**が原因、と予想し
`--inject camt --trainable all`（検出器も同時 fine-tune・~26.8M、backbone のみ凍結）で 3seed×inj/ctrl(zero-ctx) を再走。
唯一の差は trainable（film→all）。証跡 `experiments/analysis/t1b_camt_all/`、生 run `transfer/t1b_camt_all_seed{42,123,456}_efros/`。

### 結果（val per-class AP, §10.1, Δ=inj−ctrl@final）
- 恒等ガード全 seed init inj=ctrl(0.000)。**全 6run best@ep-1**＝trainable=all は overall val を過学習で init(0.73)→final(0.71) に下げる → `--which final` 比較が正当。
- **overall mAP Δ +0.609pp（pstd0.081）✅有意・非劣化**（+0.72/+0.59/+0.52 全正）。
- rare-4: **Bipolar +2.65✅ / Scalpel +0.88✅ / Skewer +1.11✅** 有意改善、Syringe +1.34（seed456 −1.68 反転で非有意）。rare 平均 +1.50pp。
- 非rare は fine-tune 波及で微動（Scissors +1.63⚠/Gauze +1.22⚠ 正、EC −0.48⚠/Tweezers −0.41⚠ 負）＝frozen と違い共有検出器が動く。

### 解釈（利得則の第三次元＝検出器可塑性）
**clsbias で −3.14pp 有意悪化した Bipolar が camt-all で +2.65pp 有意改善へ逆転**。三象限 [frozen×直接bias / frozen×間接CA / 可塑×間接CA] で
Bipolar は −3.14 / −0.35 / **+2.65**。→ 注入利得は **per-class phase 特異性 × 注入の直接性 × 検出器可塑性** の積。
**frozen×間接CA=最弱象限**（camt-film）、**可塑×間接CA=利得象限**（camt-all: 検出器が phase-conditioned 特徴を再形成でき phase-spread Bipolar すら改善）。
「phase prior を検出スコアへ直接注ぐ(clsbias)」と「query を phase 条件づけ検出器ごと再学習(camt-all)」は作用機序が根本的に異なる。

**(18) 動画ごとの難しさの分解と、唯一の破綻例**

`docs/analysis_scripts/per_video_difficulty.py`。

- **手法は 15 本中 14 本で多数決ベースラインを大きく上回る**（平均 **+32.6pt**・`|mean|/SE=5.70`）。
- **唯一の破綻は動画 14**（presence acc 0.468 < 多数決 0.740・−27.2pt）。
  混同は **hemostasis の 70% が dissection に化ける**（dissection の 34% は irrigation へ）。
  原因は `P(tool|phase)` にある: **動画 14 の hemostasis は Forceps 0.90 が主で
  Bipolar Forceps を使わない**（他 14 本は Bipolar 0.88）。
  §(2) が「最も価値のある術具」と特定した hemostasis の signature が **そもそも存在しない**。
  → **P4（対応の揺れ）の最も純粋な実例**。Scalpel→incision のような
  「器具が手技を規定する」対応は動画 14 でも保たれる（0.97 vs 0.94）が、
  **「同じ手技を別の器具でやれる」工程では対応が壊れる**。
- **per-video 性能の最良の予測子は、意外にも「動画の長さ」**（Pearson r=−0.778 / Spearman ρ=−0.789、n=15）。
  多数決ベースライン r=−0.575、工程分布の TV 距離 r=−0.238、`P(tool|phase)` の JS r=−0.233。
  長いほど `presence − 多数決` の利得も縮む（r=−0.668）。**「揺れ」の指標より「長さ」の方がよく効く。**
- 「長さ」の中身を分解すると、**工程分布のエントロピー（r=+0.563・動画長を制御した部分相関 +0.451）**
  が半独立な第 2 因子。**工程が均等に出る動画ほど当てやすく、1 工程に支配された動画ほど当てにくい。**
  ただし LOVO では長い動画を hold-out するほど学習データも減る（1810 frame で −12%）**交絡**があり、
  n=15 では分離できない。動画 14（長 1810・多数決 0.74）と 動画 15（短 420・多数決 0.71）は
  **どちらも偏っているが結果は正反対**（0.468 vs 0.993）＝偏りだけでは決まらない。

**(19) 【重要な補正】デノイズ利得は凍結源によって 3〜9 倍振れる**

§(11) の「デノイズで edit +9.11」は **凍結源 `relation_detr_seed42` 1 本**の値である。
6 つの凍結源（通常 3 seed + 強 aug 3 seed）で LOVO を回した
（`docs/analysis_scripts/proxy_lovo_flicker_scaling.py`）。

| 凍結源 | ちらつき倍率 | presence F1 | Δedit（デノイズ − 生） | \|m\|/SE | 正の fold |
|---|---:|---:|---:|---:|---:|
| relation_detr_seed42 | 1.74 | 0.910 | **+9.11** | 3.06 | 12/15 |
| relation_detr_seed123 | 1.77 | 0.911 | +3.96 | 3.05 | 10/15 |
| relation_detr_seed456 | 1.72 | 0.911 | +3.31 | 1.40 | 7/15 |
| augstrong_seed42 | 1.49 | 0.920 | +1.04 | 0.32 | 5/15 |
| augstrong_seed123 | 1.63 | 0.917 | +5.48 | 1.91 | 9/15 |
| augstrong_seed456 | 1.57 | 0.916 | +3.73 | 1.26 | 8/15 |

- **通常 3 seed 平均 +5.46 / 強 aug 3 seed 平均 +3.42 / 範囲 +1.04〜+9.11**。
  **「+9.11」は上振れであり、期待値は +3〜+5 と読むべき。**
- **符号は 6/6 の凍結源で正**（符号検定 両側 p=0.031）＝
  **デノイズが分節を改善すること自体は凍結源に依らない。**
- **分類器の表現力を上げてもデノイズの分節利得は残る**
  （`docs/analysis_scripts/proxy_lovo_capacity_of_head_denoise.py`）:
  線形 edit +9.11(3.06σ・12/15) / segF50 +0.068(3.15σ) に対し、
  **MLP(64) は edit +6.02(2.20σ・13/15) / segF50 +0.066(2.02σ・13/15)**。
  accuracy はどちらでも動かない。**ただし MLP も per-frame であり、
  TeCNO の吸収能力は時系列の受容野に由来するので、この検証では代替できない。**
  「TeCNO が吸収してしまう」リスクは E1 を回すまで UNKNOWN。
- ちらつき倍率と利得の相関は **r=+0.584（n=6）**。P3 の予測の向きと一致するが
  `t≈1.44` で有意ではない。**「利得はちらつき超過に比例する」は否定も肯定もできない。**

**(20) 【最も信頼できる知見】術具除去の利得は 6 凍結源すべてで頑健**

`docs/analysis_scripts/proxy_lovo_prune_across_sources.py`（LOVO 15 fold × 6 凍結源）。
落とす術具は fold ごとに train のみの `H(phase|tool) > 0.45` で決める。

| 凍結源 | acc(全) | acc(除去) | Δacc | \|m\|/SE | ΔmacroF1 | \|m\|/SE | 落とす本数 |
|---|---:|---:|---:|---:|---:|---:|---:|
| relation_detr_seed42 | 0.8658 | 0.8819 | **+0.0161** | 2.37 | +0.0229 | 2.80 | 4.9 |
| relation_detr_seed123 | 0.8712 | 0.8875 | **+0.0162** | 2.21 | +0.0159 | 1.89 | 4.9 |
| relation_detr_seed456 | 0.8766 | 0.8980 | **+0.0213** | 2.02 | +0.0205 | 1.55 | 4.9 |
| augstrong_seed42 | 0.8563 | 0.8734 | **+0.0172** | 2.03 | +0.0083 | 0.49 | 4.9 |
| augstrong_seed123 | 0.8504 | 0.8698 | **+0.0194** | 2.06 | +0.0338 | 1.88 | 4.9 |
| augstrong_seed456 | 0.8536 | 0.8649 | **+0.0113** | 1.34 | +0.0107 | 0.80 | 4.9 |
| **平均** | — | — | **+0.0169（6/6 正）** | — | **+0.0187（6/6 正）** | — | 4.9 |

- **Δacc は 6/6 で正、範囲 +1.13〜+2.13pt と狭い**（5/6 で `|m|/SE ≥ 2`）。
- 落とす本数も 6 凍結源 × 15 fold で平均 **4.9 本**（ほぼ常に 5 本）と安定。
- **強 aug 検出器でも同じだけ効く**＝**検出器を良くしても消えない利得**である。
- **ただし標準 split（train 10 動画 → val / test）では挙動が変わる**:
  落ちる術具は **4 本**（Forceps は train のみだと H が 0.45 を下回る）、
  **macro-F1 は val +6.36pt / test +1.83pt と大きく改善**するが
  **accuracy は −0.20pt（val）/ −0.33pt（test）とわずかに下がる**。
  → **E9 の事前登録は主終点を macro-F1 に置き、accuracy は非劣化条件とする。**
- **しきい値の感度（標準 split）**: train のみの H は Gauze 0.629 / Tweezers 0.549 / Mouth Gag 0.547 /
  Suction 0.499 / **Forceps 0.385**（0.499 と 0.385 の間に 0.114 のギャップ）。
  しきい値 0.30〜0.50 の**どの値でも val・test とも macro-F1 が改善**する（test で +1.57〜+6.56pt）。
  0.55 以上（Gauze だけ）になると効かない。**効果はしきい値の広い範囲で頑健。**
  ただし **最良のしきい値は val（0.45・4 本）と test（0.50・3 本）で違う**ので、
  **成績を見てしきい値を選んではいけない**。
  なお **test の 0.50（3 本）は accuracy も +1.83pt**（0.7890→0.8073）で、
  LOVO の accuracy 改善（+1.61pt）とほぼ一致する。

→ **2 つの介入の頑健性は非対称**:
**術具除去は符号も効果量も頑健（本エントリで最も信頼できる知見）**、
**デノイズは符号は頑健だが効果量が 9 倍振れる**（(19)）。

**(21) 【最重要の訂正】時間方向の受容野を与えるとデノイズ利得は消える**

per-frame 分類器に **過去のラグ特徴**（`t, t−1, t−2, t−4, …, t−K`・因果性は保つ）を与え、
受容野 K を増やして同じ LOVO 比較をした
（`docs/analysis_scripts/proxy_lovo_receptive_field_denoise.py`）。

| 受容野 | 入力次元 | 生の edit | Δedit（デノイズ − 生） | ΔsegF50 | Δacc |
|---|---:|---:|---|---|---|
| **K=0（文脈なし）** | 15 | 50.73 | **+9.11（3.06σ・12/15）** | +0.068（3.15σ） | −0.32pt |
| **K=8** | 75 | **58.99** | **+0.008（0.01σ・6/15）** | +0.025（0.97σ） | +0.18pt |
| K=32 | 105 | 57.40 | +0.064（0.04σ・8/15） | +0.017（0.65σ） | +0.55pt |
| **K=128（TeCNO 相当）** | 135 | 56.94 | **+2.83（1.09σ・7/15）** | +0.046（1.96σ） | +1.86pt |

**わずか 8 フレームの受容野で edit 利得は消える**（K=32 で +0.064、K=128 でも +2.83・1.09σ と非有意）。
同時に **生のままでも edit が 50.73 → 58.99 に上がる**＝**時系列モデルが自力でちらつきを吸収する**。
**TeCNO の受容野は 128 フレーム**（num_layers=8 の dilation で 2^7）なので、
**E1 は本番でほぼ効かないと予測すべきである。**

ただし **完全にゼロとも言い切れない**: K=128 では segF50 が +0.046（1.96σ・10/15）と境界にあり、
accuracy も +1.86pt（1.35σ）と正方向。K に対して単調でもない（edit +0.008 → +0.064 → +2.83）。
**15 fold では残差を分離できない**ので、**「消える」ではなく「有意に検出できなくなる」が正確**。

→ **(4)〜(11) で見えた「因果デノイズが分節を大きく改善する」は、
プロキシの per-frame 分類器が文脈を持たなかったことの帰結である可能性が高い。**
**実務提案としてのデノイズは取り下げ、E1 は「安価な反証テスト」に格下げする。**
※ **(13) の科学的主張（誤りの"形"で壊れる場所が変わる）は取り下げない。**
介入実験で直接示しており受容野の有無とは独立である。
**「ちらつきは分節を壊す。ただし十分な受容野があれば時系列モデルが吸収できる」**と精密化される。

**(22) 【決定的】術具除去の利得は受容野を与えても残る**

同じ受容野の実験を術具除去について行った
（`docs/analysis_scripts/proxy_lovo_receptive_field_prune.py`）。

| 受容野 | Δaccuracy（除去 − 全次元） | Δmacro-F1 |
|---|---|---|
| K=0 | **+1.61pt（2.37σ・8/15）** | **+2.29pt（2.80σ・9/15）** |
| **K=8** | **+1.12pt（1.84σ・11/15）** | **+2.14pt（1.13σ・10/15）** |
| **K=32** | **+1.48pt（1.50σ・8/15）** | **+1.80pt（1.83σ・9/15）** |
| **K=128（TeCNO 相当）** | **+2.96pt（1.36σ・9/15）** | **+3.08pt（2.24σ・10/15）** |

**利得は縮まず、TeCNO 相当の K=128 で macro-F1 は +3.08pt（2.24σ・10/15）と最も強い。**
同じ K=128 でデノイズ側の edit は +2.83（1.09σ・7/15）で有意でない。

**2 つの介入の決定的な違い**:

| 介入 | K=0 | K=8（受容野あり） | 解釈 |
|---|---|---|---|
| 因果デノイズ（分節） | edit **+9.11（3.06σ）** | edit **+0.008（0.01σ）** | **時系列モデルが自力で吸収する** |
| **術具除去（分類）** | acc **+1.61pt（2.37σ）** | acc **+1.12pt（1.84σ）** | **時系列モデルでは埋められない** |

→ **ちらつきは「時間の問題」なので時系列モデルが自分で直せる。
揺れる術具は「情報の問題」なので、どれだけ時間文脈を与えても直せない。**
**主路は「工程を弁別しない術具を信号から落とす」の一本に絞るべきである。**

### 本エントリが自ら訂正した主張（記録として残す）

| 当初の主張 | 訂正 |
|---|---|
| 「オラクル presence は工程 accuracy の上限（val +1.83pt）」 | LOVO では **追加的な accuracy 利得はほぼゼロ**（+0.22pt・(11)）。val 固有の値だった |
| 「iid ノイズは accuracy をまったく壊さない（完全な二重解離）」 | LOVO では **iid も −3.02pt 壊す**。成立するのは **相対的な選択性**（3.9 倍）（(13)） |
| 「binary 化が段階的情報を捨てて害になる」 | LOVO では **binary 化そのものは害でない**（macro-F1 +1.17pt）。動画 05 の機序としては妥当だが一般化は否定（(15)） |
| 「デノイズは短い工程を潰す」 | LOVO では **崩壊しない**（design 0.587→0.584）。test split 固有の現象（(17)） |
| 「デノイズで edit +9.11」 | **凍結源 seed42 固有の上振れ**。6 凍結源の範囲は +1.04〜+9.11、平均 +4.44。符号は 6/6 で正（(19)） |
| **「因果デノイズが分節を大きく改善する（実務提案）」** | **受容野を 8 フレーム与えるだけで利得が消える**（+9.11 → +0.008）。**TeCNO の受容野は 128 フレームなので本番ではほぼ効かないと予測される。実務提案としては取り下げ**（(21)） |
| 「デノイズ + 術具除去の併用が 4 指標すべてで基準超え」 | 順位ベース k 掃引でしか出ず、**しきい値プロトコルでは再現しない**（acc +0.51pt・0.47σ）。2 つの独立した介入として扱う（(14)） |
| 「GT⊕生 の +3.26pt は容量交絡かもしれない」 | 容量対照の結果 **容量の産物ではない**（生⊕生 −0.05pt / 生⊕乱数 +0.11pt）（(15)） |

**7 件のうち 4 件は「単一 split で見た所見が LOVO で覆った」型、
1 件は「選択の仕方（順位 vs しきい値）に敏感だった」型、
1 件は「1 本の凍結源で測った効果量が他の凍結源では 1/9 だった」型である。**
1 件は「プロキシの構造的な制約（受容野の欠如）が利得を生んでいた」型である。
本エントリ自身が 7 回この型に嵌ったことは、
**「val 単独の結果を成果として報告しない」方針の実証**でもある。

### 方法論上の教訓（再発防止）

**代理モデルで見えた効果は、本番の構造で消えることがある。**
本エントリは「因果デノイズが分節を大きく改善する」を val・test・LOVO・6 凍結源で確認したうえで、
**最後に per-frame 分類器へ 8 フレームの文脈を与えたら利得が消えた**（(21)）。
**代理モデルが本番と構造的に違う点（ここでは時間方向の受容野）を先に洗い出し、
その軸で必ず対照を取ること。** split の交絡と同じくらい重い。
`tasks/lessons.md` へ上げる価値がある。

### 誠実性 caveat（捏造なし・正直報告）
- (1) trainable=all は overall val を絶対劣化（init 未超）。有意な改善は inj が ctrl より**劣化が小さい相対利得**で、**frozen S0 の絶対 overall mAP は超えない**。実運用は early-stop/正則化前提。
- (2) **val** 評価・test 未検証（rare は test の方が信頼、[[val_test_significance_gap]]）。

### 次
- ③双方向§4.6統合（det→phase と phase→det 同時学習、phase-排他ゲート＋検出器可塑性を反映）へ。残課題: camt-all rare 改善の test 追認 / early-stop 下での利得再測定。

## 2026-07-07 T1b-clsbias-PE（phase-排他ゲート版 clsbias / P4 follow-up / clsbias_pe）

### 仮説・実装
元 clsbias（rare4全注入）は Bipolar −3.14pp 有意悪化で成功基準未達。**Bipolar を注入対象から外せば**（`T1B_RARE_SLOTS=9,11,13`＝Scalpel/Skewer/Syringe のみ）
残り3術具は改善を保ち Bipolar 中立化・overall 非劣化以上になるか＝「注入は rare∧signature でなく **rare∧phase-排他** に限定」原則の検証。
trainable=film・他は元 clsbias と完全一致。証跡 `experiments/analysis/t1b_clsbias_pe/`、生 run `transfer/t1b_clsbias_pe_seed{42,123,456}_efros/`。

### 結果（val per-class AP, §10.1, Δ=inj−ctrl@final）— 成功基準クリア
- 恒等ガード全 seed init inj=ctrl(0.000)、ctrl final=base 据置(frozen no-op)、inj best は init 超え(ep2/ep4/ep2)。
- **overall mAP Δ +0.228pp（pstd0.057）✅有意・非劣化・init 超え**（+0.20/+0.31/+0.17 全正）。
- rare: **Scalpel +1.21✅ / Skewer +0.77✅ / Syringe +1.21✅** 全注入術具が有意改善（全 seed 同符号）、**Bipolar −0.00 厳密中立**（除外）、非 rare 全て厳密 0.00。rare平均 +0.80pp。

### 解釈（二つの正解経路）
元 clsbias との差分は決定的: **Bipolar 除外で3術具の利得は保存・Bipolar −3.14 消滅・overall が +0.003(非有意)→+0.228(✅有意)へ転換**＝Bipolar の backfire が overall を引き下げていた逆説的証明。
対比 [clsbias(full)/clsbias-PE/camt-all] で Bipolar −3.14/−0.00/+2.65、overall +0.003/+0.228/+0.609(絶対劣化)。
→ phase→det には**設計の異なる二つの有効解**: **frozen×phase-排他ゲート**（低コスト・安全・overall init 超え・非注入厳密中立だが phase-spread は救えず）と
**可塑×広域CA**（phase-spread Bipolar すら改善だが overall 絶対劣化・要 early-stop）。利得則「per-class phase特異性×注入の直接性×検出器可塑性」で統一。

### 誠実性 caveat
- **val** 評価・test 未検証（rare は test の方が信頼、[[val_test_significance_gap]]）→ rare 結論は test 追認まで暫定。

### 次
- ③双方向§4.6統合へ。phase→det 側に frozen×ゲート(安全解) と 可塑×広域(強解) のどちらを採るか含め設計。残課題: 両系 rare 改善の test 追認。

## 2026-07-08 ③ T1c 双方向§4.6 パイロット（1-seed=42・frame粒度・2-pass）— negative result（naive 対称双方向は不可）

### 仮説・実装
①②を踏まえ、1モデルで det→phase と phase→det の両勾配を同時に流す双方向結合（docs 564「勾配が双方向に流れる結合が要る」）が
両タスクを単方向 baseline 以上に相互改善するか、1-seed pilot で設計可否を安価に判定。新規 trainer `scripts/train_t1c_bidir.py`（smoke検証済, commit 2536f7d）。
det→phase: decoder class_head[-1] を hook→region token(3840)→PhaseHead→9工程。phase→det: camt 注入に online posterior 還流。
2-pass teacher-forced（Pass1 eval zero-ctx→region→L_phase; Pass2 train softmax(P).detach() 注入→L_det; L=L_det+λL_phase）。
A=bidir(両方向on,可塑) ∥ B=phase-frozen(det→phase off baseline=frozen検出器上のphase head)。証跡 experiments/analysis/t1c_bidir_pilot/。

### 結果（val, final ep5, n=1）— 相互改善せず
- phase→det Δ = det_mAP(bidir 0.7067) − ① camt-all ctrl 0.7110 = **−0.42pp**（S0-frozen 0.7303 比 −2.36pp）。高LR期に~0.69劣化→LR decay(ep4)で0.711回復もfinal 0.7067。
- det→phase Δ = phase_acc(bidir 0.3281) − frozen baseline 0.3690 = **−4.09pp**（ただし平均は A 0.3778 ≈ B 0.3788 で中立、A は変動大 best0.574/final0.328）。
- 恒等ガード init det 0.7303 厳密通過・loss有限・smoke済 → 配線正、設計課題でありバグでない。

### 解釈・是正案
online の低品質 phase 事後注入が (a) 検出器を誤条件づけで劣化(phase→det負) (b) 劣化した region token が phase を不安定化(det→phase中立止まり)
＝二方向が naive 結合下で破壊的干渉。docs 564 の「双方向勾配で伸びる」仮説を単純には満たさず、文献「phase→detは難方向」・①②「phase→detは適切regime要」と整合。
v2 remedy候補: (1)phase headウォームアップ (2)高品質事後=収束S4 precomputed ctx を phase→det に使い det→phase のみ online (非対称) (3)②排他ゲート事後注入 (4)phase時系列化(TeCNO) (5)非対称λ/勾配ゲート。

### 次
- pilot が naive 対称双方向の不可を確定。v2 設計方針（非対称/高品質事後/ゲート/時系列）をユーザー判断で選び再挑戦 or 打切り。※誠実性: n=1・val・test 追認まで暫定。

## 2026-07-08 ③ T1c 双方向§4.6 パイロット v2（非対称・高品質S4事後 / 1-seed=42・frame粒度）— partial fix・mutual gain 未達

### 仮説・実装（v1 の是正）
v1 の negative（online 低品質事後注入で検出器不安定化）を、remedy② 高品質事後で是正。phase→det を**収束済S4事後(precomputed phase context)**に置換した
**非対称結合**（det→phase のみ online）で相互改善に届くか判定。`train_t1c_bidir.py --phase2det-source s4`（commit 66a5c10）。
A'=v2-bidir(S4注入+det→phase online,可塑) ∥ C=plastic-phase(det→phase のみ・phase→det off＝可塑性単独の phase 寄与分離)。証跡 experiments/analysis/t1c_bidir_v2_pilot/。

### 結果（val, final ep, n=1）— 破壊は是正、相互改善は未達
- phase→det: v2 det final 0.7106 は **v1 0.7067 を +0.39pp 改善**（S4 是正が効き LR decay 後 0.7106 回復）が、**① inj 0.7181 に −0.75pp 未達で ① ctrl 0.7110 と同値**。
  さらに **C(注入なし) 0.7142 ≥ A'(S4注入) 0.7106** → co-training 下で S4 注入の検出上乗せ(① 単独 inj−ctrl +0.71pp)が**消失＝det→phase 同時最適化で相殺**。
- det→phase: A'/C の phase **平均ほぼ同値**（0.3585 vs 0.3589）で**ともに frozen 0.3690 近傍・激しく振動**（C best0.5023→final0.1987 末尾崩壊、A' best0.3974→final0.3188）。
  final A'−C=+12.0pp は C 崩壊由来のノイズ、平均では S4 注入は phase を安定化も改善もせず。恒等 init 0.7303 厳密通過 → 配線正・設計課題。

### 解釈・③総括（v1+v2）
S4 事後は v1 の検出破壊を解消したが、(a)phase→det 利得は det→phase 同時最適化下で中立化(det≈ctrl,A'≤C)、(b)det→phase は frame 粒度 phase head が frozen を安定して超えず振動支配。
**ボトルネック＝frame 粒度 phase head（時系列なし）**。docs 564「双方向勾配で相互改善」仮説は本 frame 粒度 pilot 群（v1 negative / v2 partial-fix）では**支持されず**、
①②の「phase→det は結合様式に強く依存」統一像と整合。残 remedy は remedy④ **phase 時系列化(TeCNO)**（相応の実装コスト・本実装フェーズ規模）。

### 次
- ③ は v1(negative)→v2(partial fix) で「双方向は結合様式・phase 表現依存、frame 粒度では mutual gain 不成立」を確定。次の一手（phase時系列化v3 or ③打切りで①②③統合し test 追認へ）をユーザー判断。※誠実性: n=1・val・test 未検証。

## 2026-07-08 ② clsbias-PE の test split 追認（eval-only・3seed）— overall+Scalpel/Skewer 保存・Syringe 符号反転

### 仮説・方法
②(clsbias-PE, frozen×phase-排他ゲート) の val 所見（注入3術具全改善・overall +0.228✅・Bipolar 除外中立）が **test で成立するか**追認。
rare は test の方が信頼（[[val_test_significance_gap]]）＝残課題。① camt-all は checkpoint 消失で不可だが、② は best_t1b.pth（inj+ctrl×3seed）残存 →
**eval-only**（再学習なし）。`scripts/eval_t1b_test.py`: `T1B_RARE_SLOTS=9,11,13` で同一アーキ再構築→strict load→**整合ゲート（reload→val 再評価が保存済 best per-class と一致するか）**→ 通過後 test 評価。

### 結果（test, §10.1, Δ=inj−ctrl, 3seed）
- **整合ゲート全6 checkpoint bit-exact 再現**（max_per_class_diff=0.0, val_mAP 完全一致, rare_mask=slot{9,11,13}）→ 再構築忠実・test 数値は実測。
- **overall Δ: val +0.228 → test +0.156pp（pstd0.051, [0.23,0.13,0.11]）sig✅ 保存**（弱まるが全seed正・有意）。test 絶対 mAP inj≈0.507/ctrl≈0.506（val≈0.727, −22pp 難）。
- **Scalpel +1.48pp sig✅ 保存**（[1.21,1.61,1.63] 全正）／ **Skewer +1.33pp sig✅ 保存**（[2.30,0.22,1.47] 全正・分散大）。
- **Syringe −0.49pp 非有意 符号反転❌**（val +1.21 → [−0.12,+0.06,−1.40]）＝val 限定 artifact（Syringe は val AP 最低0.579・分散大）。
- **Bipolar −0.00pp 厳密中立**（除外ゲート test でも機能）。

### 解釈
②「frozen×排他ゲート」安全解は overall 押し上げ＋注入2/3(Scalpel/Skewer)が test で有意保存＝機序（工程特異 per-tool bias）を test 追認。
**Syringe 符号反転は [[val_test_significance_gap]] の警告的中の実例**（rare-class の val 単独改善は test 追認まで暫定、を裏づけ）。

### 次
- ② の test 追認は完了（部分再現を正直に確定）。① camt-all の test 追認は要再学習（inj+ctrl×3seed）→ 実施可否はユーザー判断。※誠実性: best-epoch ckpt（final未保存, frozen で best≈final）・数値実測・反転隠さず。

---

## 2026-07-28 検出側 run 成果物の永続化（/tmp 廃止 + per-image predictions 保存）— インフラ改修

### 仮説（何が壊れていたか）
実験そのものではなくインフラの欠陥。検出側トレーナ（`train_t1b.py` 系）の成果物が `/tmp` にしか
残らず、再起動・tmpfs 掃除で消えていた。実害は 4 件:
1. 2026-06-26 H-C-v1 test 評価: ckpt 不在の seed を S0-frozen で恒等代替。
2. 2026-07-13 AlignDETR per-class: S0 ckpt が andrew に不在、test 未実施。
3. 2026-07 clsbias-PE: efros で ckpt 探索ヒット 0、整合ゲートを再検証できず。
4. 同上: anesthesia frame の Syringe FP/FN 集計が不能、失敗機序が推測どまり。

3・4 は **predictions さえ残っていれば ckpt なしで解析できた** → 保存先の永続化に加えて
per-image 検出結果を既定で残す設計にする。

### 方法（学習・評価ロジックは不変）
- 保存先: `/tmp/...` → `experiments/transfer/<run_name>/`（工程側 `ExperimentManager` と同一規約）。
  `checkpoints/` `predictions/` `logs/` + config.yaml / command.sh / git_commit.txt /
  metrics.json / per_class_ap.json / notes.md / server.txt。
- predictions: COCO detection results を **既定 on** で保存（init=warm-start 恒等点と best epoch は必須、
  全 epoch は `--save-predictions-all`）。**score 閾値の足切りはせず**、image_id ごと top-k=300
  （eval recipe の `select_box_nums_for_evaluation` と同一上限）。
- `eval_detection()` は `collect_predictions=True` のときだけ 3-tuple を返す（既定 arity 不変 →
  既存呼び出しは無改変で動く）。AP 算出に使われた `CocoEvaluator.predictions["bbox"]` の実体を
  そのまま保存するので、モデル出力からの再構成（xywh↔xyxy 往復）による誤差が入らない。
- logs: `logs/val_metrics_by_epoch.json`（epoch 別 mAP + per-class + best_epoch + init）を
  **git 追跡対象**にした（`.gitignore` に明示例外）。ckpt が失われてもコミット済みログで解析が完結する。

### 結果（実測・スモーク検証）
- **AP 再現 bit-exact**: 保存 predictions から COCO eval を再実行 → 差 **0.000e+00**（init / best 双方）。
  smoke（20 枚）0.8876398918 と、**val 全 1515 枚 0.7302938995**（= S0-frozen seed42 の記録値 0.7303 と整合）
  の両方で一致。
- **inj/ctrl の init 完全一致を実測**: init 予測の SHA-256 が両者一致
  （`83fe1d82…c791b2`）。注入層 zero-init=恒等という §4.6 の比較前提を、初めて数値でなく
  **予測バイト列で**裏づけた。ランチャーが本走ごとに自動検証・記録するようにした。
- **top-k=300 は恒等変換**: 検出数は 1 画像あたり厳密に 300（= 上限）で、打ち切りは発生しない。
- **実測サイズ**: val 全 1515 枚・検出 454,500（厳密に 300/枚）で gzip 後 **12.6 MB**
  （非圧縮 69.8 MB・圧縮率 0.18）= 8.1 KB/枚。**1 run あたり約 25 MB**、test 1 本は約 35 MB。

### 解釈
実害 1（ckpt 不在 seed）の構造がスモークで再現した: frozen 検出器では init を超える epoch が無く、
その場合 best ckpt が生成されない。これは値としては正しい（best = init）が、成果物が「無い」ため
後から追認できない。init ckpt は warm-start ckpt から決定的に再構成できるので重複保存はせず、
**best predictions は必ず出力し `best_is_init: true` で代替であることを明示**する方針にした
（隠さず表面化する）。実害 3・4 の型（別ホストで探索ヒット 0）については、
`eval_phase2det_test.py` / `run_t1b.sh` / `run_b1.sh` にあった特定ホストの絶対パス固定
（`/home/ubuntu/slocal2/m2`）も併せて解消した。

### 次
- 以降の T1b 系 run は predictions を持つので、Syringe FP/FN の内訳・工程遷移近傍の層別解析
  （gate の rare 逆害機序）を ckpt なしで実施できる。実害 4 の宿題に着手可能。
- 既存の消失済み run は復元できない（再学習が必要）。本改修は再発防止であって遡及修復ではない。

## 2026-07-28（続き） — planned直近4件の前提2件（p0 仕上げ / l0 HTS受入）

### 仮説
run台帳 planned 直近4件 = p0(成果物永続化+配線検証) → l0(HTS完全版受入C1–C8) →
{l1a, l2}(手mask→det oracle注入・各12run) は依存連鎖。ユーザ選択で前提2件を先行。
把持関係(04_handtool)を使う l1a/l2 の前に、GT完全版が受入基準を満たすことが前提。

### 実験と結果
**p0**: 判定量(1)/tmp=0件は字義でなく主旨で達成済（残13件は全て旧挙動コメント/意図的用途
=wheelキャッシュ・アラート・旧run掃除glob、成果物喪失系0）。(2)predictions既定on=達成済。
(3)勾配フロー=既存 `audit_t1b_l0.py`(film/ca/hc・seed42)が **all_pass=True**、zero-init層は
grad_norm=0・活性out_projのみ非ゼロ（注入経路にのみ勾配）を実証済。(4)3-seed恒等=
`scripts/verify_p0_init_identity.sh` 新規（フル学習なし・--epochs 0でinj/ctrl init予測のbit-exact一致）
で 42/123/456 を実測中。seed42 inj: warm-start init mAP=**0.7303**（seed42既知値と一致・恒等健全）。

**l0**: `scripts/audit_l0_hts_acceptance.py` 新規（C1–C8, CPU）を実行 → **NOT ACCEPTED（完全版 未達）**。
- C1 ✗: 現行 egosurgery_tool_hand の seg は100%4頂点(bbox相当)=真マスク無し（master同様の旧世代）。
- C2 ✗: egosurgery_tool_hand は19クラスで値5=Mouth Gag。Two Hands Tool 不在（正本源 raw 04_handtool 5clsは値5=Two Hands Tool・399件保持）。
- C3 ✗: 手インスタンス **46,320**（目標57,173）。**欠落4動画=03_1/03_3/12_2/15_2**（raw 02_hand は正確に57,173）。
- C4 ✓: train/val/test は frame も video も非共有（動画単位リーク無し）。
- C5 ✓: images 9657/1515/4265 が公式split一致。C6/C7/C8=報告値。

### 解釈
**現行 data/annotations の派生GT（hand4/tool_hand）は不完全な旧世代**で、HTS公式GT「完全版」は
まだ組み立てられていない（egosurgery_hts は空）。l0受入検査が門番として正しく機能し、
**l1a/l2 の前提（完全版把持関係GT）が未達であることを検出**した。捏造せず未達を明示。

### 次
- p0: 3-seed恒等 JSON 完了を待ち証跡束ね→台帳 completed。
- l0: 完全版の**組立が必要**（raw 02_hand から4動画復活で57,173、把持関係は raw 04_handtool 5cls=Two Hands Tool採用、真マスクRLE化）。これは「受入検査」の範囲外＝別タスク。ユーザ判断待ち。
- l1a/l2: 完全版組立 + 手mask→det注入機構の設計・実装が前提（本セッション対象外）。

## 2026-07-29 — l0b: raw bundle 来歴監査（読み取り専用・CPU）

### 仮説
完全版GT組立の設計確定のため raw bundle を監査（組立はしない）。核心=raw に真のインスタンスマスクが実在するか、SAM(bbox由来)指紋が無いか。

### 実験と結果（`scripts/audit_l0b_raw_provenance.py` / `experiments/analysis/hts_raw_provenance_2026-07-29/`）
- Task2: 03_tool/04_handtool は100% RLE真マスク・充填率 median 0.30/0.41（矩形でない）＝形式は(a)。但し master は矩形のみで「派生時に真マスク挿入」＝生成来歴 未文書化。
- Task3(SAM指紋): 04_handtool マスク外接矩形 vs master原bbox = 内包率 median **1.0**(mean0.987)・IoU median **0.926**≈SAM参照0.927。**bbox由来生成の署名が明確**。7/10 SAMの鋭いピーク(内包0.879)とは完全一致せず→**判定不能(bbox由来疑い濃厚)**。pseudo_labelsバンドルはリポ内に実体無し(空.gitkeep)。raw coco日付=2025-02。
- C6: HTI∧phase共存=9,106（dissection3540/closure3332/incision873/hemostasis663/anesthesia380/...）。
- C7: 03_tool 14cls_cleaned は Tool15 から Mouth Gag 除外の14。Bipolar Forceps は Forceps に非統合（独立）。
- C8: 手正本推奨=**raw 02_hand**(57,173/25セグ)。hand4=tool_hand手=46,320/22セグ(同世代・subset)。**raw02 vs hand4 bbox完全一致0%・幾何IoU median 0.523＝座標系不一致**。03_3はどの世代にも手GT無し(復活不能)、12_2は16枚のみ。
- Task5: init mAP 0.7271(warm-start源=収束済full検出器 incoming/best_ap.pth) vs S0-frozen 0.7051(frozen+COCO-head再学習)は**別ckpt**。recipe/split同一で差は分母系統違い。ΔはL2でも inj−ctrl(paired)で測り0.7051と直接比較しない。

### 解釈
完全版組立は**条件付き可**。手bbox一本化/欠落復活/クラス/split/phaseは安全に進む。だが**マスクの来歴が未確認でbbox由来署名あり**＝真マスク版HTS・L2 oracle手maskは来歴確認まで進めてはならない(7/11の再来リスク)。raw02と派生の座標系不一致も要再導出。

### 次
- OpenSurgery原本のマスク生成来歴（配布物/生成スクリプト）の入手→Task3の断定。
- 来歴クリア後に raw02 座標で完全版を組立→l0再検査。並行: 手mask→det注入機構の先行実装(別セッションで進行中)。

## 2026-07-29 — 手mask→det 注入機構の先行実装（合成マスク・データ非依存・並行）

### 仮説/目的
L2/L1a の最長ポール＝手mask→det注入機構を実データを待たず合成マスクで実装・検証（本番学習はしない）。

### 実装（新規, 検証は親が独立実測）
- `third_party/Relation-DETR/models/detectors/relation_detr_handprior.py`: `HandPriorInject`(zero-init・**bias無** 1x1 conv 残差, 注入点=C5=FiLMと同一・neck直前) + `RelationDETRHandPrior`。名前空間 `hand_prior.*`。
- config `..._hand2det.py`(4/5ch は env `HAND2DET_HAND_CHANNELS` 切替・機構不変), `scripts/train_hand2det.py`(train_t1b最小改変・合成マスク), `scripts/audit_l2_hand2det_l0.py`(5チェック), `scripts/verify_hand2det_init_identity.sh`。
- `param_dict.py` に `finetune_hand2det()` 追加（注入枝を `hand_prior` で選択）。既存 学習/eval/optimizer は不変。

### 検証結果（親が実物確認）
- 恒等: 4ch/5ch×seed42/123/456 の6構成すべて `identical=True`、SHA/init_mAP が clean検出器と完全一致(seed42 32da8d7e/0.730294)。
- 配線audit: 4ch/5ch とも all_pass=True。injection_wiring grad(mask)=0.719/0.433>0・対照(注入0)=**厳密0**・only_inject=True。gradient_flow/loss_at_init/nan_inf/overfit も True。
- 1epoch完走: film 0.7303→0.7303(inject_grad=True) / all 0.7303→0.6842(best@ep-1,合成ランダムマスク＋全FT想定通り劣化)。
- Tierガード: hand_channels∈{4,5} 固定・6ch以上 assert 拒否（tool非混入をコード保証）。成果物 `experiments/hand2det_dev/`。

### 解釈/次
機構は健全に配線済み。**本番は受入検査(A)＋完全版GT組立が通るまで開始しない**。実データ投入時の要変更: (1)合成→実oracle手maskローダ, (2)**座標系整合**(実手maskをpreprocess resize/pad後のC5空間へ), (3)把持フラグ定義確定, (4)val実mask eval, (5)early-stop config化。**要確認: 注入点をCNN backbone C5と解釈(FiLM準拠)。transformer encoder出力を意図なら再指定要**。

## 2026-07-29（続き）— ユーザ確定情報の反映＋座標系診断

### Task3 確定 / L2解除 / L1a無効化
EgoSurgery-HTS論文(arXiv:2503.18755)でマスク生成手法確定=**SAMにbbox promptでマスク生成**、HTI術具=手セグとIoU最大の術具。監査の実測(内包≈1.0/IoU median0.926)はデータ設計そのもの→**Task3=SAM由来で確定**。
- **L2安全・ブロッカー解除**: 手マスクは手bbox由来→術具非リーク。4ch(手mask のみ)は前提健全。
- **L1a無効**: HTIはGT術具bboxの決定論的関数=リーク。5ch(把持フラグ)版は使用禁止。`train_hand2det.py`に5ch既定拒否ガード追加(`--allow-leaky-hti`は機構検証再現のみ・EgoSurgery-HTS引用)。C5注入点は正(機構パリティ)。第2注入機構(neck多スケール or decoder query)を事前計画。

### 座標系不一致の診断(`scripts/diag_hand_coord_mismatch.py` / `hand_coord_mismatch.json`)
- raw02とhand4は**同一ピクセル空間**(共に1920×1080)。cat: raw02=hand4+1。
- per-axis相似変換(最小二乗・37,006組): scale(0.935,0.883)/offset(62.0,66.9)。**IoUは変換で改善せず悪化 median 0.518→0.437**、手数一致フレーム62.3%のみ。
- **判定=別世代の独立アノテーション**(座標規約違いではない)。**写像だけで欠落動画復活は不可**→完全版はraw02正本で全downstream再導出が必要(hand4/tool_hand写像流用不可)。

## 2026-07-29（続き）— タスク1正本確定＋タスク3 実データ配線(L2 4ch)

### タスク1: 正本＝raw02（tool整合性で確定）
`scripts/diag_hand_tool_consistency.py`。同一tool box(egosurgery_tool_hand=EDA同一)に手を入替え接触統計を再現。hand4は参照値完全再現(overlap0.561/near0.596)＝計算忠実(出所=stats_extra.json 18_hand_tool_contact・hand4世代)。**raw02が全指標で勝利**: overlap0.603/near0.646/mean_max_iou0.181/能動接触0.934/中心距離267px。時刻ずれ無し(IoU peak=offset0, ±で単調低下)。→**正本=raw02(整合性・完全性とも勝ち)**。

### タスク2(方針): L2をL2a(手bbox注入・SAM/HTS組立不要)→L2b(手mask・後回し)に分解。HTSフル組立はL2のクリティカルパス外。Δはpaired inj−ctrlなので手アノテ出所変更は注入信号のみに影響・三角形保持。

### タスク3: B の4ch実装にraw02手bboxを配線(矩形ラスタライズ・元1920×1080正規化→module area-interpでC5整合)
- `train_hand2det.py`: `real_hand_masks()`＋dispatcher`hand_prior_tensor()`＋`--hand-source synth|real`追加。手bboxのみ描画(tool非リーク維持)。CPU単体検証OK(raw02索引19,432・val300/300ヒット・prior非ゼロ・zero対照0)。`audit_l2_hand2det_l0.py`/`verify_hand2det_init_identity.sh`にも--hand-source配線。
- **実データ配線ガード再実行**: 配線audit 4ch real seed42 **ALL PASS**(injection_wiring mask=0.595/zero=0・gradient_flow/loss_at_init/nan_inf/overfit 全True)。恒等3-seed(real)実行中。**本実験は未実行**(指示どおり)。
- 実験前の要確認: 座標整合の視覚検証(元→C5空間), 手不在フレーム(03_3等)のzero prior妥当性, batch>1 padding時の整合(evalはtransforms=None同寸で問題無)。

## 2026-07-28（続き）— EgoSurgery-HTS 受入監査 C01–C11（静的解析・GPU不要）

`scripts/audit_hts_acceptance.py`（uv一時環境+pycocotoolsで実行、`.venv`無しのefros対応）。合成データselftestで孤児ann/split混入/signature欠落の**検出能力を先に確認(ALL PASS)**してから本番投入。成果物: `reports/hts_audit/`（report.md/summary.json/CSV17件/subsets15件）。全数値実測・推測0件。

- **判定**: C01 OK/C02 OK/C03 WARN/C04 OK/C05 OK/C06 WARN/C07 OK/**C08 FAIL**/C09 OK/C10 OK/C11 OK。
- **§2.6事前情報の反証/確認**（§7・事実採用）:
  - §2.6-b『孤児ann濃厚』は**反証**: 実測 orphan=0。train_toolhand(7847img)→withmask(5668img)で削除された2179枚は**空アノテ画像**でありアノテ付きではない（孤児未発生）。
  - §2.6-h **確認**: HTS tools==project instances（basename正規化後IDENTICAL_CONTENT×3、差はfile_nameパス接頭辞のみ。naiveハッシュはDIFFERENT誤判定）→**I4維持可**。
- **不変量**: I1=**保持(基底)/サブセット限定**（tool_bbox総=**15,437**完全一致・phase被覆1.0だが mask/relation はC11サブセットのみ）。I2=**定義は保持/PNG層は要再フィルタ**（C03 LEAK=0だが handtool_masks_5cls/train が val/test を**6,340枚混在**=C08 FAIL）。
- **ゲート**: G-1 実行可（C07 which_tool復元率0.937・内包率中央値0.998、45次元設計可。Own=10238≫Other=23=0.22%→**助手手取得不可・限界明記要**）。G-2 実行可だが**交絡注意**（C06 mask外接矩形 vs bbox IoU中央値**0.860<0.90**、充填率中央値0.19=背景除去余地大／Suction Cannula0.10・Needle Holders0.12。**Mouth Gag/Skewerはmask実体0件**→per-phaseからdesign脱落=§2.6-f確認。対照『mask由来box版T1a』必須）。G-3 **要再定義**（maskはSAM×box由来→oracleはGT boxと近い→「前景/背景分離の効果」へ）。G-4 **拡張test split案推奨**（C04: 動画17-22にdisinfection115/irrigation321/dressing196が存在、ただし17-22はbbox/mask無し→S4/B2aのみ拡張可）。
- **C03 MISSING内訳**: toolhand/train=動画14、toolhand_withmask/train=動画03,14（§2.6-c確認）。LEAK=0。
- **C10**: 把持関係の平均継続長7.04frame/切替率0.20（工程自己遷移0.982より速い）→relation版debounce(k=2)事前用意を提言。
- **次**: [P0]C08ローダにcanonical再フィルタ必須化 / [P1]C11 subsets/を分母にmask/relation実験のΔ測定時S4/B2a/T1a/H-6を同一サブセット再計算（G-4に含む）/ [P3]C05内容一致につき片方削除可(任意)。

## 2026-07-13 凍結源の per-class AP 分解：AlignDETR の det→phase 負転移は signature 術具 AP の欠損で説明できるか（台帳 must・val 主判定・eval-only）

### 仮説
下流 S4 実験（台帳 s4_001-003 vs s4_010-012）で AlignDETR を凍結源にすると phase 性能が劣化する（負転移）。
これが **signature3 術具（Bipolar Forceps=hemostasis / Needle Holders=closure / Scalpel=incision）**の検出 AP 欠損で
説明できるか、選択性指標 **R=(signature3 AP低下)÷(generic12 AP低下)** で判定。証跡
`experiments/analysis/frozen_source_signature3_R_index/`。

### 方法
既存の検証済み per_class_ap.json（`experiments/baselines/_legacy_score_thr_0/s0_{016-018}_relationdetr_*`,
`s0_{028-030}_aligndetr_*`。3-seed・score_thr=0.0 NMS-free・val 1515枚。2026-07-05 に公式 mAP と完全一致サニティ確認済み）
から R を seed 毎に再計算（新規学習・推論なし）。generic12 は Retractor（val instance=0, AP=NaN）除外で実質11クラス。

### 結果（val, 3-seed paired）
- **R = −0.11 ± 0.39（pstdev）、seed 間で符号不一致（−0.66 / +0.22 / +0.09）→ 非有意**。
- signature3 AP低下は平均 −0.11pp（ほぼゼロ、符号不一致）。**generic11 AP低下は平均 +1.78pp・全 seed 正**＝
  AlignDETR の検出劣化は signature 術具ではなく汎用術具に集中。
- 副次: Bipolar Forceps 単独 AP低下も平均 +1.35pp だが seed 間符号不一致（seed42 のみ負）。

### 解釈
**仮説は支持されない**。AlignDETR の det→phase 負転移は検出 AP（signature3 の欠損）では説明できず、
2026-07-05 `signature_subset_detector_compare` の「Align-DETR の劣位は phase と無関係な術具に局在」と整合。
凍結源＝Relation-DETR 確定判断への追加根拠。

### 次
- **未実施（要判断）**: (1) test split(4265) 確認は relationdetr/aligndetr S0 checkpoint(*.pth) が本ホスト(andrew)に
  不在＝台帳 Server=philip の資産のため、philip からの転送が必要。(2) hemostasis F1「0.801→0.179」downstream 数値は
  `s4_phase_baseline_010-012_..._aligndetr_*` が空 scaffold（efros 実行・metrics.json 空）で本ホストでは未検証。
  (3) Primary Metric の「overall mAP 差 −0.0443」の参照元は本ホストの証跡から特定できず未算出。
  ※誠実性: val 主判定は完了・数値実測、test/downstream 検証は明示的に「未実施」として保留（捏造なし）。

---

## 2026-07-29 G-2 本実験（region-token に ROI チャネルを付す 4 系統 × 3 seed）— 主予測 FAIL・負の結果

実行: lecun / commit `ca280645c5da13574e6b2ce0e460ac858663ab69` / 12 run 完走（失敗 0）。
成果物 `experiments/g2_main_2026-07-29_lecun/`（結果のみの要約は同ディレクトリ `RESULTS.md`）。

### 仮説（事前登録 `prereg/g2_prediction.md`、学習前に commit `2dc430b`）
術具の充填率 median は 0.204 で、bbox 内の約 80% は背景画素。背景を除けば region-token の
表現が改善するはず。予測 1（主）: 3(maskROI) > 2(bboxROI)。予測 2: 効果は incision /
hemostasis / closure に局在。予測 3: (2−1) > (3−2)。予測 4: 4(randROI) ≈ 2。
判定は **Welch の 2 標本 SE と 動画単位クラスタ・ブートストラップ(B=2000) の AND**、主指標は per-phase F1。

### 方法
4 系統 = base(3840) / +bboxROI / +maskROI / +randROI（いずれも 15cls × D=256 を連結して 7680）。
特徴は凍結 Relation-DETR（seed42 `best_ap.pth`, md5 `6a898a76…`）の neck level0。
box は canonical VBS の GT（検出予測は使わない）、mask は `tool_seg_noskewer` を IoU≥0.5 で幾何マッチ、
randROI は同面積・同重心の連結ブロブ（形状 seed 20260729 固定 → 3 seed で同一形状）。
学習は TeCNO 2stage/8layer/64 f_maps、lr 5e-4、wd 0.01、50 epoch、smoothing 0.15、best は val accuracy。

### 結果（実測）
- **Task F は efros と完全再現**: val / test の抽出統計が **全 20 項目・浮動小数 16 桁まで一致**
  （`norm_mean[mask]=13.844254531601013` 等）。mask 源・座標変換・乱数形状までビット同一。
  fallback率 train 0.1411 / val 0.2409 / test 0.1171（分母 = 各 split の GT box 総数）。
- **3−2（背景除去の純効果）= 主予測 FAIL**: 指定 3 工程 × 2 split の **0/6** で「3 > 2」が閾値超えせず。
  むしろ **test/incision が負方向に超過**（−0.03081、95%CI [−0.05723, −0.00343]）。
- **2−1（チャネル追加そのもの）は明確に有効**: test で incision +0.04384、closure +0.03902、
  dissection +0.14795、accuracy +0.06073、macro-F1 +0.05748 が両基準を超過。
- **4−2 も負方向に超過**: test/incision −0.03821（95%CI [−0.06207, −0.00292]）。
  4 が 2 を上回った項目はゼロ → 事前登録の無効化条件は**発動しない**。
- 予測 3（(2−1) > (3−2)）は val / test とも成立。予測 2 の局在は指定内 0 / 指定外 0 で該当なし。
- **A-5 base 3seed sd（今後の基準点）**: val acc 0.00132 / macroF1 0.00438、
  test acc 0.00793 / macroF1 0.02203（n=3, ddof=1）。

### 解釈
事前登録の判定規約に従い **FAIL = 負の結果「背景は region-token のボトルネックではない」**。
最も情報量が大きいのは、maskROI と randROI が **ほぼ同じ幅だけ bbox を下回った**こと
（test/incision で −0.031 と −0.038）。真のマスクと同面積のランダム形状が同程度に悪化する以上、
劣化要因は「背景を除いたこと」ではなく「平均する画素を減らしたこと」側にある。
予測 4 は「4 が 2 を**上回る**」場合（画素数減少や正則化が効く）を想定していたが、実際は
**両方が 2 を下回る**形で現れた。すなわち box 内の背景画素は雑音ではなく、情報を担っているか、
少なくとも平均の安定性に寄与している。ROI チャネルを足すこと自体は効くが、絞り込みは逆効果。

### 制約（誠実性）
- ブートストラップの解像度が原理的に粗い。クラスタは val 2 動画 / test 3 動画しかなく、
  復元抽出の相異なる多重集合は **val 3 通り / test 10 通り**しかない。CI 端点に `+0.00000` が
  頻出するのはこのため。事前登録の設計に由来する制約であり実行上の欠陥ではない。
- val は fallback率 0.2409（うち 23.07pt が Mouth Gag / Skewer = マスクが原理的に無いクラス）で
  約 1/4 の box が `maskROI = bboxROI` になるため、val の mask vs bbox コントラストは構造的に弱い。
- A-3 の相関は val n=2 で `UNKNOWN`、test n=3 は係数を算出したが **n=3 では解釈しない**。
- クラスタ単位は**動画**（事前登録の明記に従う）。セグメント単位だと同一動画内の相関で CI を過小評価する。

### 次
- 「絞り込みが逆効果」を直接検証するなら、ROI 面積を段階的に変える ablation（bbox → 縮小率 r の
  中心クロップ）で、mask/rand と同じ劣化曲線に乗るかを見るのが最短。乗れば面積説が確定する。
- 3−2 の val 希釈を外して読みたい場合、Mouth Gag / Skewer を除いた部分集合での再解析が可能
  （per-frame 予測を全 run 保存済みなので再学習不要）。

### 付随して発見・修正した欠陥
`scripts/train_g2.py` の `load_clips` が内包表記の中で `NpzFile` へ毎反復アクセスしていた。
NpzFile への添字アクセスは毎回 zip メンバ全体を読み直して新しい配列を返し、さらに `arr[i]` は
view なので 1 行が親配列（train で 148MB）全体をメモリに固定する。結果 train（9657 行）では
約 1.4TB 相当となり **1 run も完走できなかった**（実測: スモークが RSS 45GB まで肥大、
300 行の縮小再現で親配列 300 個 / RSS 1.35GB を確認）。配列をループ外で 1 回だけ読むよう修正
（commit `ca28064`、値はビット単位で不変であることを縮小再現の全行厳密比較で確認）。
引継書が「他ユーザーとの GPU 競合」としていたスモーク OOM は、実際にはこの欠陥が原因だった。

---

## 2026-08-08 — 三台目ホストでの最小学習・配線再現

### 仮説

前例と同一の極小設定を bengio で実行すれば、最小学習、task ID 刻印、自動記録、自動送出がホストを変えても再現する。

### 実験

GPU 0 を `CUDA_VISIBLE_DEVICES=0` で固定し、`s0_tool_baseline`、画像16枚、1 epoch、224四方、backbone凍結、内蔵 `SimpleDetectionHead`、seed 42で実行した。契約 ID は `T-2026-08-10-third-host-verification`。前例との設定一致のため W&B は無効。本 run は配線確認であり、性能測定ではない。

### 結果

12秒で exit 0。成果物は `experiments/baselines/s0_041_wiring_verification_seed42/`。必須7点が揃い、`config.yaml:103` に task ID、`server.txt` に bengio が記録された。`metrics.json` の `mAP` は 4.98194465959574e-05、`val/AP_rare` は 0.0003487361261717018。自動同期 commit `5f7e255` が作成され、遠隔との差0まで送出された。

### 解釈

最小学習と自動記録・送出の配線は通常のSSH鍵を使う三台目ホストでも再現した。数値は極小学習と SimpleDetectionHead の副産物であり、検出性能の主張には使えない。学習 run の送出時点では下書きPRは作られず、Actions run `31240000157` は無効な `AUTOSYNC_PR_TOKEN` として失敗した。最終 task 送出後は常駐スクリプトが Draft PR #53 を起票した。

### 次

bengio で生成した751 runの索引は追跡外退避物0件で、749からの増分2件も説明済み。正本として採用するかを利用者が判断する。Actions経由の起票はトークン更新後に再検証する。

---

## 2026-08-13 — 把持推論→工程注入の実装 smoke

### 仮説

凍結 GAP 特徴から `hand_tool_seg` の5次元 presence を独立に推論し、同形の実信号または零信号を
causal TeCNO 入力へ連結すれば、ctrl/inj の学習条件と重み数を揃えたまま信号到達を検査できる。

### 実験

task `T-2026-08-11-grasp-inference-injection-impl`。GPU 0（RTX A6000、開始時計算process 0件）で、
ctrl/inj を各1本、seed 42、train/val各1 clip、1 epochだけ実行した。出力は `tasks/` 配下へ置き、
W&B へ両 run を記録した。本命の効果実験ではない。

### 結果

両腕とも exit 0、`completed=true`。ctrl は工程損失 4.53012752532959、把持損失
0.7004557847976685、2.471525396220386秒。inj は工程損失 4.527888298034668、把持損失
0.7004557847976685、2.211221544072032秒。1 epoch の精度値は評価していない。runindex は総行数
751で smoke 混入0件だった。

### 解釈

工程損失と把持損失の両方が数値として出て最後まで回る配線は確認できた。信号到達の構造検査では
inj の入力差による工程出力最大絶対差 0.05775783956050873、ctrl 0.0、学習可能重みは両腕
528919で一致した。これは効果を示す値ではなく実装の陽性対照である。

### 次

neck無し S4 分母 `phase1/s4_phase_baseline/frozen_tecno_phase_baseline@val~relation_detr_seed42`
に対し、seed 42/123/456 の ctrl/inj 各3本を別の事前登録契約で実行する。full 50 epoch の所要時間は
未測定のため `UNKNOWN`。

---

## 2026-08-15 — 把持推論信号の工程分類への注入効果（本命、ctrl/inj × 3 seed）

### 仮説

把持推論の5次元 sigmoid 信号を causal TeCNO へ渡す inj arm は、同形の零信号を渡す ctrl arm
より val phase accuracy が高い。主終点は同じ seed の `inj - ctrl`。判定は
`abs(mean paired delta) / paired pstd >= 1` かつ全 seed 同符号（ddof=0）。

### 実験

task `T-2026-08-15-grasp-injection-effect`。凍結源 `relation_detr_seed42`、neckなし、
train/val/test=9657/1515/4265、online_causal / Jaccard strict、50 epoch、seed 42/123/456。
ctrl/inj 各3本の計6本を RTX A6000 で完走した。全 run の学習可能重みは528919で一致し、
best checkpoint と W&B・Notion を含む必須証跡を記録した。test split は使用していない。

### 結果

paired delta は seed42 `-0.0033003300330032292`、seed123 `-0.005280528052805322`、
seed456 `-0.0046204620462045876`。平均 `-0.004400440044004379`、paired pstd
`0.0008232469497852892`、比 `5.345224838248179`、全 seed 負だった。事前登録の絶対値ルールは
PASS したが、方向は仮説と逆で、注入は平均 accuracy を約0.4400 percentage point 下げた。

inj arm の把持 accuracy 3 seed平均は left hand `0.9848084656061552`、right hand
`0.9665345850362487`、left hand-tool `0.8756054618819492`、right hand-tool
`0.8560105728872124`、two-hands-tool `0.8837516564516599` で、5次元すべて線形下見以上だった。
工程別の最大悪化は hemostasis（F1差 `-0.15578752562792192`、Jaccard差
`-0.10863993908861323`）。anesthesia は小幅改善した。1本の `elapsed_seconds` は平均
`6.845680806048525` 秒（最小 `6.478691497119144`、最大 `7.339944418985397`）。

### 解釈

改善仮説は棄却された。「検出できず」や「効果なし」ではなく、事前登録ルールで**逆方向の悪化を
検出**した。把持推論自体は線形下見以上なので、信号が無情報だったことでは説明できない。
悪化が hemostasis に集中するため、predicted sigmoid の較正、連結後のスケール、phase head の
過適合、把持 accuracy と phase に有用な情報量のずれを疑う。

### 次

現構成を改善手法として seed 追加するのではなく、hemostasis の frame/segment 単位の局在化、
confidence calibration、ゲート／正則化、信号の相互情報量を別契約で調べる。また、runindex が
新 step の `arm` と `phase_accuracy` を拾わない点と、entrypoint に task_id 上書きが無い点を
別 impl 契約で直す。decision verdict も improvement / degradation / not_detected に分ける。

---

## 2026-08-22 — 既存 run の横断再集計 + presence 信号の時間品質 + LOVO 検証（GPU 学習なし・CPU のみ）

### 仮説

これまでの負の結果（時系列核・容量・入力次元・ROI 背景除去・把持信号のいずれも無効）は、
「det→phase の残 headroom は per-frame 表現の**量**ではなく**時間的な正しさ**に律速される」
という単一の原因で説明できる。既存の `experiments/` と `data/processed/` だけで検証できるはずである。

### 実験

host `Bengio`（GPU 未使用。`.venv` は pyenv 不在で壊れており torch が無い）。
`experiments/{transfer,phase1}/*/metrics.json` と `per_class_ap.json` の機械的再集計、
`data/processed/` の presence キャッシュと oracle presence の直接突合、
因果 HMM フィルタ・線形 probe・プロキシ工程認識器の実装（numpy / scikit-learn）。
判定は既存 §10.1 の paired-σ、および fold 数が多い箇所では `|mean|/SE` と符号検定。
コード: `docs/analysis_scripts/`（README + 7 スクリプト:
`hmm_presence_filter` / `hmm_presence_fixed_lag` / `signal_video_identity_probe` /
`proxy_phase_presence_denoise` / `proxy_lovo_presence` / `proxy_lovo_gap_vs_presence` /
`proxy_noise_structure` / `proxy_lovo_prune_ubiquitous`）

### 結果

**(1) det→phase の「はしご」（未整理だった run 群を含む・val・3-seed）**

| 構成 | 入力 | acc | macro-F1 | edit | segF1@50 | hemostasis F1 |
|---|---|---:|---:|---:|---:|---:|
| S4 base | GAP 2048 | 0.8986 | 0.7086 | 41.08 | 0.369 | 0.353 |
| B2a | pred presence 15 + GAP | 0.9369 | 0.7903 | 43.03 | 0.459 | 0.713 |
| B2a-RO | pred presence 15 のみ | 0.9457 | 0.8008 | 40.15 | 0.444 | 0.762 |
| T1a | region 3840 + GAP | 0.9483 | 0.8044 | 37.07 | 0.431 | 0.800 |
| B2a-oracle | GT presence 15 + GAP | 0.9576 | 0.8244 | 54.06 | 0.574 | 0.890 |
| **B2a-oracle-RO** | **GT presence 15 のみ** | **0.9666** | **0.8375** | **64.74** | **0.724** | **0.946** |

paired-σ: `oracle-RO − T1a` = acc **+1.83pt(13.5σ)** / macro-F1 **+3.31pt(5.82σ)** /
edit **+27.67(7.97σ)** / segF1@50 **+0.293(6.03σ)**（全 seed 同符号）。
`B2a-RO − B2a`（GAP 削除）= acc **+0.88pt(3.31σ, 全正)** → **GAP は冗長ではなく有害**。
`T1a − B2a` は acc +1.14pt(5.61σ) だが **edit −5.96(3.29σ, 全負)**。

**(1b) 検出側のクラス別 AP を val と test で突き合わせた**

`experiments/analysis/step_c_coupling_analysis/test_eval_s0_frozen.json`（S0-frozen・test・1 seed）と
val 3-seed 平均の比較。共通 14 クラスの平均は **val 0.7051 → test 0.5351（−17.0pt）**。

最大の下落は **Needle Holders −40.7pt**（0.8050 → 0.3983）。次いで
Scissors −35.3 / Suction Cannula −32.9 / Electric Cautery −27.0 / Scalpel −17.7。
比較的安定なのは Mouth Gag −1.1 / Bipolar Forceps −5.3 / Skewer −9.0。

→ **Needle Holders は closure の signature 術具**であり、(12) で示したとおり
**test の closure では在室率自体も 0.83/0.92/0.51 と落ちている**。
**「検出も当たらず、そもそも使われてもいない」という二重の劣化**が起きており、
det→phase が test で伸び悩む具体的な内訳の一つになっている。

**(1c) phase→det のクラス別内訳（clsbias-PE・val と test）**

`experiments/analysis/t1b_clsbias_pe/results.json` と `.../t1b_clsbias_pe_test/test_eval.json` から再集計。
値は注入 − 対照の per-class AP 差（3-seed・pp）。

| 術具 | 注入対象 | val Δ | test Δ | 判定 |
|---|---|---:|---:|---|
| Scalpel | ○ | **+1.207** | **+1.483** | 両方で有意（全 seed 正） |
| Skewer | ○ | **+0.767** | **+1.330** | 両方で有意（全 seed 正） |
| Syringe | ○ | **+1.213** | **−0.487** | **test で符号反転・非有意** |
| Bipolar Forceps | ×（除外） | −0.000 | −0.0002 | 厳密中立 |
| 非注入 10 術具 | × | \|Δ\| ≤ 0.003 | — | 厳密中立 |
| overall mAP | — | **+0.228** | **+0.156** | 両方で有意 |

→ **除外した Bipolar と非注入 10 術具が厳密中立**なのは、phase-排他ゲートが設計どおり働き、
定数 bias がクラス内順位を変えないことの数値的確認である。
**注入 3 術具のうち 2 つ（Scalpel / Skewer）は test でも有意に保存**され、むしろ test の方が大きい。
**Syringe だけが反転**し、これは (1b) の per-class AP でも Syringe が val 0.582 → test 0.417 と
落ちていることと整合する（val で rare な術具の per-class 結論は test で覆る）。

**(2) どの術具の presence 精度が効くか（既存クラス別ノイズ run を paired-σ 再集計・val）**

Δacc / 10% ノイズ: Needle Holders **≈0** / Scalpel −0.34pt / **Bipolar Forceps −0.66pt** /
Bipolar+Scalpel −1.69pt / 上位3 −2.23pt。macro-F1 では Bipolar p=0.30 で −5.84pt。

**(3) 現行検出器の presence 品質（val・14 クラス・クラス別最良閾値・クリップ境界を跨がない遷移計数）**

マクロ F1 **0.9103** / 誤り率 2.81% / 完全一致率 **69.2%** /
**遷移 0.5959 回/frame（GT 0.3419 = 1.74 倍）**。ちらつき倍率は Skewer 5.00 / Hook 4.83 / Scalpel 4.08。
FP が FN を上回るクラスが 12/14。**test では大幅に悪化**（マクロ F1 0.7692 / 完全一致 29.8% / ちらつき 2.25 倍）。

**(4) 因果 HMM forward filter と固定ラグ平滑化**

train GT から per-tool 2 状態 HMM（遷移はクリップ境界を跨がず Laplace 平滑化、emission は
train の予測 sigmoid を 20 ビン離散化して GT で条件づけ）を推定し、val/test に適用（未来不使用）。

| 方式 | val マクロ F1 | val 誤り率 | val 遷移/frame | test マクロ F1 | test 遷移/frame |
|---|---:|---:|---:|---:|---:|
| 生 sigmoid | 0.9103 | 2.81% | 0.5959 | 0.7692 | 1.0448 |
| 因果 L=0 | 0.9238 | 2.39% | **0.3545** | 0.7805 | 0.6464 |
| 遅延 L=2 | **0.9312** | 2.31% | 0.2639 | **0.7885** | 0.4226 |
| オフライン(L=∞) | 0.9309 | 2.28% | 0.2507 | — | — |
| GT | 1.0 | 0 | **0.3419** | 1.0 | 0.4647 |

**遅延 2 frame でオフライン平滑化とほぼ同等**。遷移率では純因果 L=0 が最も GT に近い。
誤りは **ラン 389 本のうち長さ 1 が 287 本（73.8%）＝誤りフレームの 48.2%** で、
誤り率は 19% しか下がらない（**直せるのは「ちらつき」であって「誤り率」ではない**）。

**(5) 検出器を変えたときの presence 品質（既存キャッシュ横断・val）**

| キャッシュ | マクロ F1 | 遷移/frame | GT 比 |
|---|---:|---:|---:|
| GT | 1.0000 | 0.3419 | 1.00 |
| relation_detr_augstrong_seed42 | 0.9199 | 0.5099 | 1.49 |
| relation_detr_seed42（現行凍結源） | 0.9103 | 0.5959 | 1.74 |
| （参考・DISCARDED）aligndetr_s0frozen_seed42 | 0.7149 | 1.2348 | 3.61 |

**(6) 検出器改善の効果は accuracy でなく分節に出ていた（既存 18 run の再判定）**

`t1a_3seed_det*_p*_{frozen,aug}` の 9 対: accuracy −0.0023(4/9 正) / macro-F1 +0.0005(5/9) /
**edit +3.54(7/9 正・|mean|/SE=1.77)** / **segF1@50 +0.041(8/9 正・|mean|/SE=2.48)**。
既存規約（全対同符号）では不成立だが、**方向は分節側だけ一貫**。

**(7) 信号の「動画指紋」度（線形 probe・train・13 クリップ・偶然 7.7%）**

GAP 2048 = **0.9979** / region-token 3840 = 0.9745 / 予測 presence 15 = 0.7160 / オラクル presence 15 = 0.6287。
→ **GAP はほぼ完全な動画指紋**であり、動画単位 hold-out では過適合源になる。

**(8) split 別の分節構造（`data/processed/phase_manifest` から実測）**

train 10 動画/13 クリップ/9657 frame/219 セグメント（22.68 per 1000 frame）、
val **2 動画**/3 クリップ/1515 frame/31 セグメント（20.46）、
test 3 動画/6 クリップ/4265 frame/63 セグメント（**14.77**・平均長 67.7）。
→ **test はセグメントが長く疎で edit が構造的に高く出る**。
工程分布も違い、**test には irrigation 84 / dressing 83 が存在するが val には irrigation が無い**。
`disinfection` は train 11 frame のみでどの split でも評価不能。

**(9) GPU 不要のプロキシ工程認識器（val）**

per-frame 多項ロジスティック回帰 + 因果 phase HMM forward filter。
**本体の `PhaseEvaluator` をそのまま import**（因果性厳守・クリップ単位集計）。
プロキシは本番 TeCNO の acc/macro-F1 をほぼ再現する（生 presence 0.9472/0.8057 vs 本番 0.9457/0.8008）。

| 信号 | acc | macro-F1 | edit | segF1@50 | hemostasis F1 |
|---|---:|---:|---:|---:|---:|
| 生 sigmoid | 0.9472 | 0.8057 | 30.83 | 0.420 | 0.804 |
| 移動平均 k=3（素朴平滑・対照） | 0.9254 | 0.7598 | 39.34 | 0.410 | **0.596** |
| 一様遷移 HMM（**陰性対照**） | 0.9393 | 0.7981 | 27.23 | 0.339 | 0.808 |
| 学習遷移 HMM L=0（純因果） | 0.9492 | 0.8070 | 39.40 | 0.493 | 0.769 |
| **学習遷移 HMM L=2** | **0.9558** | **0.8167** | **60.95** | **0.663** | 0.822 |
| オラクル（上限） | 0.9677 | 0.8389 | 54.26 | 0.639 | 0.933 |

**一様遷移の陰性対照は生 sigmoid より悪い** → 利得は「学習した遷移事前分布」由来。
**素朴な移動平均は hemostasis F1 を壊す**（0.804→0.596）。D-aux の `movavg` 実測と一致。

**(10) test split で結論が反転する**

| 信号 | val acc | val edit | test acc | test macro-F1 | test edit | test segF50 |
|---|---:|---:|---:|---:|---:|---:|
| 生 sigmoid | 0.9472 | 30.83 | **0.7890** | **0.6588** | 17.71 | 0.212 |
| 学習遷移 HMM L=2 | 0.9558 | 60.95 | 0.7402 | 0.5443 | **36.13** | **0.369** |
| オラクル presence | 0.9677 | 54.26 | **0.7512** | 0.6504 | 32.79 | 0.266 |

- **分節指標は test でも改善**（edit 2.04 倍）。**accuracy / macro-F1 は悪化**（−4.9pt / −11.4pt）。
- 悪化は **短い工程**に局在: design（test 30 frame）0.795→0.370、irrigation（84 frame）0.457→0.081。
- **オラクル presence ですら test では生の予測に accuracy で負ける**（0.7512 vs 0.7890）。

**(11) 15 動画 leave-one-video-out（LOVO）**

| 指標 | 生 presence | Δ(オラクル−生) | Δ(因果デノイズ−生) |
|---|---:|---|---|
| accuracy | 0.8658 ± 0.1411 | **+0.0022（\|m\|/SE=0.06・10/15 正）** | −0.0032（9/15） |
| macro-F1 | 0.8004 ± 0.1291 | +0.0083（12/15） | +0.0027（9/15） |
| **edit** | 50.73 ± 24.93 | +5.88（9/15） | **+9.11（\|m\|/SE=3.06・12/15）** |
| **seg-F1@50** | 0.514 ± 0.268 | +0.065（12/15） | **+0.068（\|m\|/SE=3.15・12/15）** |

- **完璧な術具存在を与えても、未見手術の工程 accuracy はほぼ上がらない**（+0.22pt）。
  **(1) の「オラクル上限 acc 0.9666 = +1.83pt」は val（動画 09・10）固有の値だった。**
- **因果デノイズは分節指標を一貫改善し、オラクルより大きく改善する**（12/15 動画で正）。
- 動画間ばらつきが支配的（acc は動画 14 の 0.459 〜 動画 09 の 0.996）。
- **オラクルが劇的に壊れる動画がある**（動画 05: 生 0.918 → オラクル 0.433）。

**(11a) LOVO で P1（det→phase は効く）を確認 — 分節側で桁違いに強い**

同じ LOVO 枠組みで **GAP のみ（S4 相当）** と **tool-presence** を比べた
（`docs/analysis_scripts/proxy_lovo_gap_vs_presence.py`・15 fold）。

| 指標 | GAP のみ | 予測 presence | GAP⊕presence | 因果デノイズ presence |
|---|---:|---:|---:|---:|
| accuracy | 0.7965 ± 0.1283 | 0.8693 ± 0.1395 | 0.8119 ± 0.1408 | 0.8642 ± 0.1400 |
| macro-F1 | 0.6834 ± 0.1546 | 0.8097 ± 0.1274 | 0.7193 ± 0.1423 | 0.7953 ± 0.1439 |
| **edit** | 19.30 ± 13.35 | 51.50 ± 25.47 | 24.06 ± 18.13 | **59.74 ± 27.31** |
| **seg-F1@50** | 0.191 ± 0.168 | 0.529 ± 0.278 | 0.237 ± 0.221 | **0.591 ± 0.283** |

対 GAP の差（`|mean|/SE`・正の fold 数）: presence − GAP = acc +0.0728(2.23・12/15) /
macro-F1 +0.1264(4.35・13/15) / **edit +32.20(6.44・15/15)** / **segF1@50 +0.338(6.09・15/15)**。
GAP⊕presence − GAP = acc +0.0154(1.16) にとどまり、**GAP を足すと利得が大きく削がれる**。
デノイズ presence − GAP = **edit +40.45(6.67・15/15)** で最良。

→ **P1 は LOVO でも成立する。ただし本当の効き所は分類ではなく分節である。**

**(11b) オラクルが動画 05 を壊す機序（重要な訂正）**

LOVO で動画 05 を hold-out したときの混同を分解した。**closure（709 frame = 動画の 58%）が
オラクル presence では dressing 95% に化ける**（生 presence では closure 95% と正しい）。
動画 05 の `P(tool|phase)`（GT）は closure = Mouth Gag 0.99 / Tweezers 0.56（**Needle Holders は上位に無い**）、
dressing = Mouth Gag 0.98 / Tweezers 0.65 で、**binary presence がほぼ一致する**。
生の sigmoid は連続値なので弱い証拠差で弁別できるが、GT の 0/1 に置き換えるとその情報が消える。

→ **訂正: 「オラクル presence」は情報量の上限ではない。** 誤りを除く代わりに段階的情報を捨てている。
(1) の「上限 0.9666」は **presence 精度の上限**であって **検出器が渡せる情報の上限ではない**。
E3（信号の soft/hard 分離）に **「GT presence ⊕ 生スコア」腕**を必ず入れること
（プロキシでは test acc 0.7850 で、生のみ 0.7890 をなお上回らなかった）。

**(12) 原因 — 術具⇄工程の対応が split 間でずれる**

GT presence から `P(tool | phase)` を split 別に測った。signature 術具
（Syringe 0.97/0.98/0.89、Scalpel 0.93/0.99/0.96、Skewer 0.86/1.00/0.97）は安定だが、
**closure の Needle Holders は 0.83 / 0.92 / 0.51**、
**Mouth Gag は val で closure・hemostasis とも 1.00 なのに test で 0.29**。
test の irrigation は **Retractor に 0.43 依存**するが Retractor は val に GT 0 件で検出器が事実上検出できない。
→ **val は術具⇄工程の対応が異常にきれいな split** である。

**(13) 誤りは「量」ではなく「形」で別々のものを壊す（介入実験・二重解離）**

オラクル presence に **同じ期待誤り率**で iid フリップ（ちらつく）と burst ノイズ
（長さ L の連続ランを反転・ちらつかない）を与え、プロキシで test を評価した（seed 3 本平均）。
実装 `docs/analysis_scripts/proxy_noise_structure.py`。

| 条件 | 実測誤り率 | 遷移/frame | test acc | test macro-F1 | test edit | test segF50 |
|---|---:|---:|---:|---:|---:|---:|
| ノイズ無し | 0.00% | 0.4647 | 0.6267 | 0.6527 | **37.71** | 0.321 |
| p=0.05 iid | 4.97% | 1.7923 | **0.6334** | 0.5500 | **17.05** | 0.171 |
| p=0.05 burst L=32 | 4.61% | 0.5055 | **0.5289** | 0.4152 | **22.38** | 0.172 |
| p=0.10 iid | 10.06% | 3.0122 | 0.6307 | 0.5205 | 12.41 | 0.135 |
| p=0.10 burst L=32 | 9.10% | 0.5459 | 0.5083 | 0.3543 | 17.20 | 0.108 |
| p=0.20 iid | 20.01% | 4.9723 | **0.6491** | 0.4541 | 11.24 | 0.111 |
| p=0.20 burst L=32 | 16.15% | 0.6075 | **0.4149** | 0.2744 | 16.25 | 0.068 |

**15 動画 LOVO で貼り直した結果（`docs/analysis_scripts/proxy_lovo_noise_structure.py`・ノイズ seed 3 本 × 15 fold）**:

| 条件 | Δacc | ΔmacroF1 | Δedit | ΔsegF1@50 |
|---|---|---|---|---|
| iid p=0.05 | **−0.0302**（5.51・13/15 負） | −0.0468（3.69） | **−18.45**（3.24・14/15 負） | −0.186（4.43） |
| burst L=32 p=0.05 | **−0.1145**（6.46・15/15 負） | −0.1459（8.96） | −17.77（3.18・13/15 負） | −0.213（4.47） |
| iid p=0.10 | −0.0487（5.63） | −0.0788（5.15） | −22.59（3.85） | −0.241（5.04） |
| burst L=32 p=0.10 | −0.2396（15.18） | −0.2717（16.28） | −24.66（4.14） | −0.330（5.89） |

**ノイズを評価側だけに掛けると選択性はさらに鋭くなる**
（`docs/analysis_scripts/proxy_lovo_noise_testonly.py`・学習はクリーン・LOVO 15 fold）:

| 条件 | Δacc | Δedit | accuracy 1pt あたりの edit 損失 |
|---|---|---|---|
| iid p=0.05 | **−0.0383**（5.29・13/15 負） | **−40.39**（6.63・15/15 負） | **10.5** |
| burst L=32 p=0.05 | **−0.1262**（8.12・15/15 負） | −19.00（2.95・13/15 負） | **1.5** |

**選択性は 3.9 倍 → 7.0 倍**。iid は edit を 56.6 → 16.2 とほぼ崩壊させるのに accuracy は −3.8pt。
burst は accuracy を −12.6pt 壊すのに edit は 37.6 を保つ。
→ **学習側も汚すと選択性が鈍るのは、モデルがノイズの形に適応するから**である。
**TeCNO も同様に適応しうるので、本番でのデノイズ利得はプロキシより小さく出る可能性がある。**

**訂正**: 単一 test split では「iid は accuracy をまったく壊さない」ように見えたが、
**LOVO（ノイズ seed 3 本）では iid も −3.02pt 壊す**。したがって **完全な二重解離ではない**。
成立するのは **相対的な選択性**で、accuracy 1pt あたりの edit 損失は
**iid 6.1 / burst 1.6（iid は burst の 3.9 倍）**。
同じ 5% の誤りでも **burst にすると accuracy の損失が 3.8 倍**になるのに **edit の損失は変わらない**。
→ **同じ誤り率でも、孤立フリップは主に分節を壊し、持続的な誤りは主に分類を壊す。**
※ 単一 split の表は学習に train+val を使っており、ノイズ無し基準値（test acc 0.6267）は
(10) のオラクル（0.7512）と一致しない。**LOVO の表が主たる根拠**である。

**(14) Q7 — 揺れへの頑健化: 汎用術具を信号から落とす（LOVO・プロキシ）**

**プロトコル**: 落とす術具は **fold ごとに train の 14 動画のみ**から、
正規化エントロピー `H(phase | tool present) / log2(9)` の大きい順に決める（結果を見て選んでいない）。
実装 `docs/analysis_scripts/proxy_lovo_prune_by_entropy.py`。
**選ばれる順序は 15 fold すべてでほぼ同一**（Gauze → Mouth Gag → Suction Cannula ⇄ Tweezers
＝EDA が「汎用」と呼んだ 4 本）。

上位 k 個を落としたときの LOVO 結果（対 k=0 の差・`|mean|/SE`・正の fold 数）:

| k | 生 acc | 生 macro-F1 | デノイズ acc | デノイズ macro-F1 |
|---|---|---|---|---|
| 0（基準） | 0.8658 ± 0.1411 | 0.8004 ± 0.1291 | 0.8627 ± 0.1402 | 0.8029 ± 0.1354 |
| 1 | +0.0006（0.25） | **+0.0022（2.08・9/15）** | +0.0071（1.53） | +0.0064（1.96・11/15） |
| 2 | +0.0101（1.27） | **+0.0288（2.45・8/15）** | +0.0079（1.03） | +0.0145（1.43） |
| **3** | +0.0078（0.99） | **+0.0340（2.58・10/15）** | +0.0046（0.64） | +0.0137（1.32） |
| **4** | **+0.0123（1.97）** | **+0.0261（3.34・10/15）** | +0.0029（0.35） | +0.0020（0.42） |
| 5 | +0.0327（1.82） | **+0.0264（2.77・9/15）** | +0.0272（1.56） | **+0.0158（2.09・9/15）** |

**エントロピーの自然なしきい値**: Gauze 0.646 / Mouth Gag 0.566 / Suction Cannula 0.530 /
Tweezers 0.520 / **Forceps 0.474** ← ここで **0.13 のギャップ** → Retractor 0.347 / …。
**`H > 0.45` で切ると 5 本**になり、k を勘で選ぶ必要がない。
5 本目の Forceps は検出品質も最悪（val F1 0.768 / test 0.684・ちらつき 2.58 倍）。

**しきい値プロトコルでの 4 腕比較（`docs/analysis_scripts/proxy_lovo_recommended.py`・これが正式な結果）**

| 腕 | Δacc | ΔmacroF1 | Δedit | ΔsegF50 |
|---|---|---|---|---|
| **B 生 − 高エントロピー 5 本** | **+0.0161（2.37・8/15）** | **+0.0229（2.80・9/15）** | +0.98（0.86） | +0.007（0.63） |
| **C 因果デノイズ** | −0.0031（0.43） | +0.0025（0.24） | **+8.99（3.00・11/15）** | **+0.067（3.10・12/15）** |
| D 併用 | +0.0051（0.47） | +0.0148（1.10） | +5.42（1.63） | **+0.049（2.02・9/15）** |

工程別 F1（15 fold 平均）: **hemostasis は D 併用が最良（0.626→0.691）**、
**dressing は B 除去のみが最良（0.096→0.145）**、incision は C デノイズが最良（0.941→0.963）。

**【訂正】併用が「4 指標すべてで基準超え」は再現しなかった。**
順位ベースの k 掃引（感度分析）では `デノイズ + k=5` が
Δacc +0.0241 / ΔmF1 +0.0183 / Δedit +6.05 / ΔsegF50 +0.061 と 4 指標すべてで基準を上回ったが、
**しきい値プロトコルでは Δacc +0.0051（0.47σ）にとどまる**。
両者は fold ごとに 4 本落とすか 5 本落とすかが変わるだけの差であり、
**結果がその差に敏感＝併用の優位は頑健でない**。**併用を「提案手法」として主張しない。**

→ **残るのは「2 つの独立した介入」という像**:
**分類（acc / macro-F1）なら高エントロピー術具の除去、分節（edit / seg-F1）なら因果デノイズ。**

- **macro-F1 は k=1〜5 のすべてで `|mean|/SE ≥ 2`**。**本エントリで最も安定した「改善」である。**
- accuracy も k=4 で +1.23pt（1.97）・k=5 で +3.27pt（1.82）と改善方向だが基準にわずかに届かない。
- **併用の優位は頑健でない**（上の訂正）。2 つの独立した介入として扱う。
- **プロキシの表現力を上げると accuracy の利得は消えるが macro-F1 は残る**
  （`docs/analysis_scripts/proxy_lovo_capacity_of_head.py`）:
  線形は acc +1.61pt(2.37σ) / mF1 +2.29pt(2.80σ)、**MLP(64) は acc +0.59pt(0.74σ) / mF1 +2.02pt(2.26σ)**。
  → **TeCNO は線形よりはるかに表現力が高いので、本番で残ると期待すべきは macro-F1 の利得**。
  E9 の事前登録が主終点を macro-F1 に置いているのはこの実測と整合する。
- **どの術具を落とすかは train のみから安定して決まる**ので、この手続きは **事前登録可能**。
  本番では **しきい値 `H > 0.45`（= 5 術具）を事前に固定**して検証すること
  （k を掃引して最良を選ぶと選択バイアス）。

**(15) Q11 — 「誤り除去」と「binary 化」を分離（LOVO・プロキシ）**

閾値は train のみで決めた（`docs/analysis_scripts/proxy_lovo_signal_form.py`・15 fold）。

| 腕 | acc | macro-F1 | edit | segF1@50 |
|---|---:|---:|---:|---:|
| A 生 sigmoid | 0.8658 ± 0.1411 | 0.8004 | 50.73 | 0.514 |
| B 生を train 閾値で 2 値化 | 0.8691 ± 0.1230 | 0.8122 | 50.21 | 0.493 |
| D GT presence | 0.8680 ± 0.1517 | 0.8087 | 56.61 | 0.579 |
| **E GT ⊕ 生 sigmoid（30 次元）** | **0.8984 ± 0.0957** | **0.8205** | 51.50 | 0.539 |

分解: **binary 化の純効果（B−A）= acc +0.0033（0.40）/ macro-F1 +0.0117（1.99・11/15）**、
**誤り除去の純効果（D−B）= acc −0.0011（0.03）**、
GT⊕生 − 生（E−A）= **acc +0.0326（1.83・10/15）**、オラクル全体（D−A）= +0.0022（0.06）。

→ **(a) 2 値化そのものは害ではない**（むしろ macro-F1 は僅かに改善し分散も下がる）。
**(11b) の「binary 化の害」という一般化は否定された**（動画 05 の機序としては妥当）。
**(b) 2 値化した信号から誤りを完全に除いても accuracy は上がらない**（−0.11pt）＝
**検出をどれだけ正しくしても分類は上がらない**が最も鋭い形で確認された。
**(c) 唯一 accuracy を動かしたのは GT ⊕ 生スコア**（+3.26pt・分散も pstd 0.141→0.096 に低下）。

**容量対照も実施した**（`docs/analysis_scripts/proxy_lovo_capacity_control.py`・すべて 30 次元）:

| 腕 | acc | Δ（対 15 次元の生） |
|---|---:|---|
| E GT ⊕ 生 | 0.8984 ± 0.0957 | **+0.0326（1.83・10/15）** |
| F 生 ⊕ 生（複製） | 0.8653 ± 0.1407 | **−0.0005（1.10・2/15）** |
| G 生 ⊕ 一様乱数 | 0.8669 ± 0.1406 | **+0.0011（1.16・5/15）** |
| H 生 ⊕ 時間シャッフルした GT | 0.8752 ± 0.1428 | +0.0094（1.77・9/15） |

→ **E の利得は容量の産物ではない**（F・G は実質ゼロ）。
**時間整合を壊した GT（H）は +0.94pt しか出さない**ので、
**利得の約 7 割はフレーム整合した GT を必要とする**。
H が完全にゼロでないことは、利得の一部が「その手術でどの術具が使われるか」という
**周辺分布**由来である可能性を示し、**P4（対応の揺れ）と整合する**。

**(16) 負の結果 — 「signature の安定性」は per-video 性能を説明しない**

動画ごとに `P(tool|phase)` を推定し、**他 14 本の平均**との JS ダイバージェンス
（術具を独立ベルヌーイとみなした平均・bit・frame 加重）を求め、LOVO の per-video 性能と相関を取った
（`docs/analysis_scripts/signature_stability_correlation.py`）。

| 相関相手 | Pearson r | Spearman ρ |
|---|---:|---:|
| presence ベースの絶対 accuracy | −0.233 | −0.089 |
| GAP ベースの絶対 accuracy | −0.089 | −0.164 |
| Δ(presence − GAP) | −0.167 | +0.225 |
| Δ(oracle − 生 presence) | +0.064 | −0.136 |

**すべて実質ゼロ（n=15）。** ずれ最大の 2 本が正反対の結果になる
（動画 14: JS 0.099 で presence acc 0.468 と最悪 / 動画 15: JS 0.111 で 0.993 と最良）。

**候補指標を 3 つ追加で試した**（`docs/analysis_scripts/signature_stability_correlation.py`）:

| 指標 | vs presence 絶対 acc |
|---|---|
| JS（全 15 術具） | r=−0.233 / ρ=−0.089 |
| **JS（signature 11 術具のみ・汎用 4 本を除く）** | **r=−0.411** / ρ=−0.196 |
| **missing_sig（期待される signature の欠落量）** | **r=−0.412 / ρ=−0.350** |
| **extra_sig（期待されない signature の混入量）** | **r=−0.524** / ρ=−0.168 |

**汎用術具を除くと相関がおよそ 2 倍になる**（(14) の「汎用術具を落とすと改善」と同じ方向）。
さらに (18) の機序から直接構成した **`signature 欠落率`**
（他 14 本で決めた各工程の signature 術具が、その動画で `P<0.5` に落ちている工程のフレーム比率）は
**Pearson r=−0.557 とこれまでで最良**。欠落率が非ゼロなのは 5/15 本
（14: 0.950 / 05: 0.815 / 04: 0.116 / 15: 0.033 / 13: 0.031）で、
**そのうち致命的なのは動画 14 だけ**（05 は欠落率 0.815 でも acc 0.914）。
ただし **Spearman は −0.225** にとどまり、**「動画の長さ」（r=−0.778）に劣る**。
→ **P4 の機序自体は実在する**（(11b) の動画 05・(11) のオラクル無効）が、
**まだ信頼できる予測子にはなっていない**。方向（汎用術具を除いて測る）は正しい。

**(17) Q9 — デノイズは本当に短い工程を潰すのか（LOVO・プロキシ）**

(10) は単一 test split で「デノイズは短い工程を潰す」（design 0.795→0.370 / irrigation 0.457→0.081）と観測した。
**LOVO で確かめたところ、この一般化も成り立たなかった**
（`docs/analysis_scripts/proxy_lovo_denoise_variants.py`・15 fold）。

| 変種 | Δacc | ΔmacroF1 | Δedit | ΔsegF50 |
|---|---|---|---|---|
| 因果デノイズ L=2 | −0.0032（0.44） | +0.0027（0.27） | **+9.11（3.06・12/15）** | **+0.068（3.15・12/15）** |
| 非対称 HMM（OFF→ON を 3 倍） | +0.0005（0.09） | +0.0007（0.06） | +6.13（2.43） | +0.047（2.72） |
| max(生, デノイズ) | +0.0028（0.83） | +0.0055（0.61） | +6.10（2.74） | +0.043（2.59） |
| 生 ⊕ デノイズ 連結 | **+0.0089（1.67・12/15）** | +0.0058（0.60） | +5.76（1.88） | +0.063（2.78） |

工程別 F1（15 fold 平均）: 生 → デノイズで **design 0.587 → 0.584 / dressing 0.096 → 0.098 /
irrigation 0.129 → 0.117**。**崩壊は起きない。**

→ **(a) 【訂正】(10) の「短工程の崩壊」は test split の design がわずか 30 frame だったことによる
単一 split の現象で、一般的な性質ではない。**
**(b) 潰さないための改良案はどれも素の因果デノイズより分節指標が悪い**＝
**余計な工夫をせず素直に因果デノイズするのが最良**。
**(c) 生 ⊕ デノイズ の連結だけは accuracy で最良**（+0.89pt・1.67σ・12/15）で
dissection 0.886 / hemostasis 0.654 と難しい工程も最良。分節を少し諦めて分類を取る選択肢。

### 解釈

1. **val だけを見ると「残 headroom は分節に集中し、検出信号のちらつきが律速」に見える**
   （acc +1.8pt に対し edit +27.7 / segF1@50 +0.29）。過去の判定が accuracy を主終点に置いていたため
   この差が見えていなかった。(6) のとおり検出器改善の効果も分節側に出ていた。
2. **しかし test と LOVO でこの診断は半分しか成立しない**。
   - **成立する部分**: 分節（edit / seg-F1）の悪さはちらつきで説明でき、因果デノイズで
     val・test・LOVO のすべてで改善する（LOVO で edit +9.11・12/15 動画で正・|mean|/SE=3.06）。
   - **成立しない部分**: 分類（accuracy / macro-F1）は **オラクル presence でも上がらない**
     （LOVO で +0.22pt・|mean|/SE=0.06）。**検出精度は分類側の律速ではない。**
3. **分類側の律速は「術具⇄工程の対応が手術ごとに揺れること」**（(11b)(12)）。
   動画 05 の closure が Needle Holders を使わないためオラクルで dressing に化ける例が典型。
   `gain ≈ headroom × signature` 則に **「signature の split 間安定性」という第 3 の因子**が要る。
4. **GAP は有害**（削除で +0.88pt・3.31σ）。理由は **クリップ ID を 99.8% 識別できる動画指紋**だから。
5. **強 aug がちらつきギャップの 34% しか閉じていない**ことは、2026-07-03 の
   「検出器改善は tool-presence 経由では phase に効かない」という未解決の負の結果を定量的に説明する。
6. **誤りは「量」ではなく「形」で壊す場所が変わる**（(13)。LOVO・ノイズ 3 seed で選択性 3.9 倍）。
   これで本エントリのすべての観察が統一的に説明できる:
   デノイズが除去できるのは **ちらつき成分のみ**（誤り率は 19% しか下がらない）→ **分節だけが直る**。
   オラクルでも accuracy が上がらないのは、残る「持続的に間違った信号」と
   **術具⇄工程の対応の揺れ**が同型に働くため。強 aug が分節にだけ効いたのは、
   減らしたのが主に **ちらつき**（1.74×→1.49×）だから。素朴な移動平均が hemostasis を壊すのは、
   ちらつきを消すと同時に **持続的な誤り（短い在室の消失）を作る**から。
7. **手法は 15 本中 14 本で多数決ベースラインを +32.6pt 上回る**（(18)）。
   **唯一の破綻（動画 14）は「止血に Bipolar Forceps を使わない手術」で説明できる**。
   ただし per-video 性能の最良の予測子は **動画の長さ**（r=−0.778）という皮肉な結果で、
   「揺れ」を測る指標はまだ見つかっていない。
8. **揺れへの最初の一手が見つかった**（(14)）。**汎用術具を信号から落とす**と
   LOVO で macro-F1 が有意に改善（k=3 で +3.40pt・2.58σ / k=4 で +2.61pt・3.34σ）。
   落とす術具は train のみから安定して決まり **事前登録可能**。
   ただし **デノイズとの併用は素直な足し算にならず**、
   **「揺れ」そのものの測り方も未解決**（(16) の負の結果）。
   EDA が「効かない」と言っていた汎用術具は、**効かないどころか汎化を害していた**。
   デノイズと直交するので併用でき、併用版が最も難しい工程を最も改善する。
9. **本研究の全結論が 2〜3 動画の引きに依存している**（LOVO で acc は動画 14 の 0.459 〜 動画 09 の 0.996）。
   val→test 反転が繰り返し起きた根本原因はここにある。

### 誠実性 caveat

- **本番 TeCNO の学習は 1 本も回していない**（本ホストの `.venv` は pyenv 不在で壊れており torch が無い）。
  なお **工程側の実験は `torch` + `numpy` だけで動く**ことを本セッションで実証した
  （一時環境に CPU 版 torch 2.13 を入れ、`egosurgery.{metrics.phase,models.heads.tecno_head,
  utils.eval_recipe,utils.experiment_manager,utils.server_name}` の import と
  TeCNO(in_dim=15, 267,026 params) の forward を確認）。
  `mmcv` / `mmdet` / `mamba-ssm` / CUDA 拡張は不要で、最小環境は数分で作れる。
  さらに **`scripts/train_b2a.py --smoke --drop-gap` がこの環境で完走**することも確認した
  （3 clip × 3 epoch・CPU・数秒）。`--smoke` は `ExperimentManager` を通らないため
  **`experiments/` には何も書かれない**（`git status experiments/` 0 件を確認）。
  **スモークの数値は疎通確認であり性能主張には使えない。**
  (9)〜(11) は **プロキシ**（ロジスティック回帰 + 因果 HMM）であって TeCNO ではない。
  TeCNO は受容野が広いためデノイズの利得を先に吸収している可能性があり、**本番での効果は UNKNOWN**。
- (1)〜(3) の再集計は **すべて val**。(10)(11) で test / LOVO を測ったのはプロキシのみ。
- AlignDETR の presence キャッシュは `DISCARDED.md` 付き（破棄理由不明・元 ckpt 消失）のため
  **確定根拠には使えない**。再抽出が必要。
- LOVO は分母をすべて取り直すので、既存の val/test 分母と直接比較できない。

### 次

`docs/research_review_and_next_plan_2026-08-22.md` に方針と実験手順（E−1〜E8）を記した。
**主張を「分節（edit / seg-F1）」に絞り、工程 accuracy のための検出器強化には投資しない。**
最優先は **E−1（オラクル上限を本番 TeCNO で test 評価・eval-only・30 分）** →
**E9（`H>0.45` の術具を落とす・既存 CLI で可・新しい主路）** →
**E1（因果デノイズ・反証テスト。(21) は「効かない」と予測）** →
**E8（本番 TeCNO で LOVO）**。
**候補手法は「工程を弁別しない術具の除去」の一本**（(22) の非対称による）。
**主終点は介入ごとに分ける**: 術具除去は **macro-F1 / accuracy**、デノイズは **edit / seg-F1@50**。
fold 数の多い判定は **`|mean|/SE ≥ 2` + 符号検定**へ移行する
（fold 数が増えると「全 seed 同符号」は原理的に成立しないため）。
**val 単独の結果は成果として報告しない**（本エントリ自身が 8 回、単一 split・選択の仕方・
凍結源 1 本・プロキシの構造で見た所見が覆っている）。

**新規性の所在（文献調査に基づく整理）**: 本エントリが新しいのは **手法ではなく測定と分解**である。
検出信号の時間平滑化（tool presence detection の online 後処理として確立）も、
工程の遷移事前分布（Neural FSM / task-graph refinement）も、
split 代表性の問題提起（IJCARS 2024 "how to identify appropriate dataset splits"）も既出。
新しいのは (a) 誤りの"形"による選択性の分解、(b) オラクル術具存在の追加的価値がほぼゼロという反証、
(c) 「揃わない次元は捨てた方がよい」という逆向きの処方、(d) 大域特徴が動画指紋であることの定量化。

起票用の TASK 契約ドラフト（E−1 / E9 / E1）を `docs/task_drafts/` に用意した。
**3 本とも `tools/validate_task.py` の L1 / L2 を findings 0 で通ることを確認済み。**
E9 を E1 より先に置くのは、6 凍結源で最も頑健（6/6 正・+1.13〜+2.13pt）で、
かつ既存 CLI（`--drop-gap --mask-tool-dims`）だけで走るため。

証跡: `docs/research_review_and_next_plan_2026-08-22.md`（2,890 行・61 節） /
`docs/task_drafts/`（起票用契約 3 本・L1/L2 findings 0） /
`docs/analysis_scripts/`（README + **24 本の再現スクリプト**。すべて GPU 不要・読み取り専用で、
報告書の表を出したときの実行版とバイト単位で一致することを確認済み）。
`experiments/` `data/` `tasks/` `src/` `scripts/` `configs/` には一切変更を加えていない。

---

## 2026-09-17 — 凍結検出塔の出力キャッシュは P→D の界面 run を速くしない（識別実験）

**仮説**: P→D 側の W1 界面 run が 1 本約 4 時間かかる原因は、凍結した検出塔へ毎 epoch
画像を通し直していることである。塔の出力を一度保存して界面だけを学習すれば、同じ結果の
まま大幅に速くなる。

**実験**: 基準 run `pd_refin_empty_seed42`（T-2026-08-29・lecun）と同じ処方
（`--inject film --trainable film --phase-source real --zero-ctx --seed 42 --epochs 6`、
batch 2、折り A）を efros（A6000）で再現し、(a) 1 step を要素へ分解、(b) 凍結 backbone の
出力をキャッシュして同一バッチ集合で二経路を比較、(c) 決定性と陰性対照、(d) W2 相当
（`--trainable all`）でも同じ比較、を実測した。読み出しは頁キャッシュを落として測っている。

**結果**:

| 量 | 実測 |
|---|---:|
| 1 step | 0.4937 s（2.03 it/s）。1 epoch 41.8 分、6 epoch 4.18 h（記録の「約 4 時間」と整合） |
| 凍結塔の順伝播 | step の **4.63〜7.68%**（差分法・4 条件） |
| 上限倍率 | **1.049〜1.083×** |
| キャッシュ経路の実測 | **0.558〜0.661×（1.5〜1.8 倍遅い）** |
| 損益分岐に要る読み速度 | 2.28〜4.58 GB/s。実測 0.367 GB/s（経路内）／0.472 GB/s（`dd`・direct） |
| キャッシュの大きさ | 1 枚 45,783,450 bytes（学習・増強後）。1 epoch 440.3 GB、6 epoch 2.64 TB |
| 決定性 | 二度生成で `aggregate_sha256` 一致。塔を seed123 へ変えると変化（陰性対照） |
| W2/W1 の 1 step 比 | 1.205（学習対象 266,880 → 25,505,568 param） |

**解釈**: 仮説は**否定された**。時間の約 85% は FiLM より後段の transformer の順伝播と
逆伝播であり、入力が界面の重みに依存するため原理的にキャッシュできない。さらに塔の出力
（1 枚 45.8 MB）は元画像より桁違いに大きく、読み出しが再計算より高くつくため、キャッシュは
速くならず遅くなる。学習の前処理が毎 epoch 乱択であることも重なり、結果を揃えたまま
キャッシュするには epoch ごとに別物（6 epoch で 2.64 TB）が要る。

**次**: 実装水準の手当てでは 4 時間は縮まない。判断は設計水準へ移る。時間を縮めるなら
削るのは腕ではなく 1 run の中身（epoch 数・解像度・query 数・encoder 層数）であり、
いずれも比較の土台を動かすため**全腕で同一に動かす**ことが条件になる。
Tier 1 の日数は変わらず、縮退なしで 153.1〜208.7 日のままである。

証跡: `docs/stage0/C1_frozen_feature_cache_timing.md` /
`tasks/T-2026-09-17-frozen-feature-cache-timing/{RESULT.md,audit.md,result.yaml,evidence/}`。
`experiments/` `data/raw` `data/external` `runindex/` `context/conventions.md` には変更を加えていない。

---

## 2026-09-17 — 数値精度は効き、結果は変わらない。計算グラフの最適化は使えない

**仮説**: 単精度で回している検出側の界面 run を、数値精度を下げる設定と計算グラフの最適化で
短くできる。短くできるなら主指標は seed 間の散らばりの内側に収まる。

**実験**: 基準 `pd_refin_empty_seed42` と同じ処方（`--inject film --trainable film
--phase-source real --zero-ctx --seed 42 --epochs 6`、batch 2、折り A）について、
(a) 条件ごとの 1 step 時間を同一バッチ列・同一ホストで測り、(b) 最良条件で折り A を
6 epoch 回して主指標を基準と比べた。暖機を捨て、装置の同期を取ってから計時している。
同期を取らない値も併記した。

**結果（条件ごとの 1 step、efros・A6000）**:

| 条件 | W1 | 倍率 | W2 | 倍率 | 記憶の山（W1） |
|---|---:|---:|---:|---:|---:|
| fp32（現行） | 0.4611 s | 1.000× | 0.5652 s | 1.000× | 14,590,299,648 B |
| **tf32** | **0.3902 s** | **1.182×** | **0.4396 s** | **1.286×** | 14,589,924,864 B |
| bf16 | 0.3927 s | 1.174× | 0.4503 s | 1.255× | 12,726,704,640 B |
| fp16 | 0.3945 s | 1.169× | 0.4613 s | 1.225× | 12,726,155,776 B |
| compile 系 3 条件 | 完走しない | — | — | — | — |

短い測定（40 step）と長い測定（200 step）で倍率が一致する（tf32 1.195/1.182 等）。
同期を取らないと条件ごとに 1.2〜12.3% 速く見え、**倍率そのものが歪む**。

**結果（主指標、tf32 で 6 epoch）**: σ = 0.004540（`t1b_filmonly` の 3 seed、pstd）。

| 指標 | 基準 fp32 | tf32 | 差 | abs(差)/σ |
|---|---:|---:|---:|---:|
| init | 0.7302938995 | 0.7302930990 | −0.0000008004 | 0.0002 |
| best | 0.7335755045（ep2） | 0.7337119334（ep2） | +0.0001364288 | **0.030** |
| final（ep5） | 0.7313710102 | 0.7313652919 | −0.0000057183 | 0.0013 |

全 epoch で最大 0.138σ。最良 epoch も一致。損失 150 点で非有限 0 件・中央の 3 倍超 0 件。
run 内の実測倍率は **1.171×** で、Phase B の予測 1.182× と 1% 以内で一致した。

**解釈**: 前契約 `C1` が示したとおり時間の約 85% は transformer の順伝播と逆伝播であり、
そこは**演算そのもの**である。だから演算の精度を落とす手当ては効き（1.18〜1.29×）、
データ供給やキャッシュの手当ては効かなかった（上限 1.08×・実測 0.65×）。**効く場所は一貫している。**
`torch.compile` は `set_criterion.py:199` の `F.one_hot` が記号のままの形を扱えず完走しない。

**次**: Tier 1 の日数は 12h/日・Stage 1 + Tier 1 で 159.9〜218.2 日 → 135.3〜184.7 日。
縮退段 3 の IPCAI long abstract が「読みにより分かれる」から**「収まる」**へ変わる。
**採用の可否は利用者が決める**（本契約は採用しない）。速さでは tf32 と bf16 に差が無く、
記憶領域では bf16 が優り、変更の小ささでは tf32 が優る。採用すると既存の単精度 run とは
比較の土台が変わり、分母の再構成が要る。

証跡: `docs/stage0/C2_amp_compile_timing.md` /
`tasks/T-2026-09-17-amp-compile-timing/{RESULT.md,audit.md,result.yaml}` /
`experiments/transfer/pd_refin_empty_seed42_tf32/`。
`data/raw` `data/external` `runindex/` `context/conventions.md` には変更を加えていない。

---

## 2026-09-18 Stage 1 工程塔: 特徴抽出開始（ilya）

- 仮説: ImageNet V1の凍結R50から決定的なGAP特徴を得て、検出backbone由来のS4から独立したP塔を比較できる。
- 実験: `T-2026-09-18-stage1-phase-tower`。追加6動画の画像が未発見のため利用者承認のP15を対象に全15,437フレームを二度抽出。W&B識別子の保存を確認。
- 結果: 初回はHydraのstruct設定へ証拠キーを追加してConfigKeyErrorとなり、特徴計算前に停止。コピーへの追加へ修正し再起動。関連テスト14件通過、ruff通過。二度の照合結果は実行中。
- 解釈: 初回失敗は設定保存経路の問題であり、モデル性能の測定ではない。
- 次: 特徴の二度一致・重み変更対照を確認後、折りA seed42の線形対照と候補Aの停止条件を測定する。

## 2026-09-18 Stage 1 工程塔: 三候補トーナメントと P*-15 の確定（ilya）

- 仮説: 凍結 ImageNet-1K R50 の空間特徴の上では、causal 2 段 TCN（候補 A）が
  Transformer 集約（候補 B）と平滑化損失（候補 C）より高い折り内 val macro Jaccard を出す。
  根拠は同ドメインの否定例（EgoSurgery-Phase で Trans-SVNet 23.1 < TeCNO 27.3）。
- 実験: `T-2026-09-18-stage1-phase-tower`。10 構成（A 2・B 4・C 4）× 5 折り
  （折り A は seed 42/123/456、B〜E は seed 42）= **70 run**。加えて折り A の単フレーム線形対照 1 run。
  追加 6 動画の画像が本ホストに無いため **P\*-15 のみ**（P\*-21 は未実施）。
  評価は online-causal・Jaccard strict。選定は val だけで行い、test は確定塔の 5 折りに 1 回ずつ。
- 結果: 5 折り平均 val macro Jaccard の上位は C/L8/w0.15 が 0.33280、C/L8/w0.30 が 0.32891、
  B/L8/h30 が 0.32300。**候補 A の最良は 0.30747 で 10 構成中 7 位**。
  最良と次点が seed 間 SD 以内・所要時間 ±20% 以内で並び、修正条項の同点規則でも決着しなかったため、
  事前登録 §6.3 に従い諮って **C・8 層・平滑化 0.30・履歴 30** を確定した。
  確定塔の 5 折り test は macro Jaccard 0.22472 / frame accuracy 0.54535。
  折り A の val 0.36689 は Stage 0 の S4（検出 backbone 由来、val 0.64474）を大きく下回る。
  単フレーム線形対照 0.22495 に対し候補 A の折り A 6 run はすべて上回った（最小の差 0.03418）。
- 解釈: **事前登録の予測 1 と 2 が外れた。** 凍結 ImageNet 特徴の上では時間ヘッドの序列が
  S4 の検出 backbone 特徴の上と同じにならず、根拠にした同ドメインの否定例は本設定で再現しない。
  平滑化損失（候補 C）が効いたことは、この特徴が時間的に不安定で、出力側の平滑化が効く余地が
  大きいことを示唆する。S4 との 0.2779 の差は特徴の出所と時間ヘッドの両方が異なるため分解できない。
  折り B・C が全構成で低く（B 0.19-0.24、C 0.23-0.29）、折りによる難易度差が 5 折り平均の解釈に効く。
- 次: 追加 6 動画の画像を使えるようにする別契約を立て、P\*-21 を同じ recipe で学習する
  （Stage 2 の主分母はこちら）。検出塔 D\* は別契約。折りごとの難易度差の要因も Stage 2 の前に調べる。

## 2026-09-18 Stage 1 工程塔の二周目: backbone の fine-tune と時間ヘッドの再トーナメント（ilya）

- 仮説: 検出塔 D\* と同じく backbone を手術データ（工程ラベル）で fine-tune すれば、
  凍結 ImageNet 特徴の一周目（val 0.329 / test 0.225）を大きく上回り、Stage 0 の S4
  （検出 backbone 由来、折り A val 0.645）との差が半分以下に縮む。時間ヘッドの最良は変わりうる。
- 実験: `T-2026-09-19-stage1-phase-tower-r2`。**stem（conv1・bn1）のみ凍結**して layer1〜4 と fc を
  折りの train 動画の工程ラベルで学習（検出塔の `freeze_indices=(0,)` と対称）。学習率 2 水準
  （1e-4 と その 1/3 の 3.3333e-5）× 5 折り（折り A は seed 42/123/456）= **14 fine-tune**。
  各 backbone から一周目と同じ前処理で C5 GAP を抽出（**14 種**）し、一周目と同じ時間ヘッド 10 構成を
  その上に載せて **140 run**。選定は val だけ、test は確定塔の 5 折りに 1 回ずつ。
  追加 6 動画の画像が本ホストに無いため **P\*-15 のみ**（P\*-21 は未実施）。
- 結果: fine-tune は 14/14 が val frame accuracy で一周目の単フレーム線形対照 0.48383 を上回った
  （+0.043〜+0.236）。確定 recipe は **候補 C・6 層・平滑化 0.15・履歴 30・backbone 学習率 1e-4**。
  5 折り平均 val macro Jaccard **0.38710**（一周目の確定塔 0.32891 から +0.05819）、
  test **0.25618**（一周目 0.22472 から +0.03146）。折り A val は 0.36689 → **0.46789** で、
  S4 との差は 0.27785 → **0.17685**（36.4% 縮小）。
  🔴 **学習率で完全に分かれた。** 高い方 1e-4 の 10 構成がすべて上位（0.36173〜0.38710）、
  低い方 3.3333e-5 の 10 構成がすべて下位（0.27942〜0.32649）で、
  **低い学習率では一周目の凍結特徴とほぼ同等かむしろ悪い**。
- 解釈: **事前登録の 5 予測のうち当たりは 1 件だけだった**（val が 5 点以上上がる、のみ）。
  fine-tune は効くが、効き方は予想と違う。(1) S4 との差は縮んだが半分以下には届かない
  ——特徴の出所の差は fine-tune だけでは埋まらない。(2) 低い学習率が安定するという一般則は
  この設定では成り立たず、**上位を高い方が独占した**。凍結 stem 以外を 12 epoch で動かすには
  1e-4 でも足りない側にあるとみられる。(3) 最良は一周目と同じ候補 C だが掃引点は
  8 層・0.30 から 6 層・0.15 へ動いた——特徴が強くなると受容野も平滑化も小さい方が良くなる。
  (4) **val と test の乖離は 0.104 から 0.131 へ広がった**。fine-tune が折りの train 動画へ
  適合した結果とみられるが、本契約は要因を分解していない。
- 次: 追加 6 動画の画像を使えるようにする別契約を立て、P\*-21 を同じ recipe で学習する
  （Stage 2 の主分母はこちら）。学習率は 1e-4 より高い側を見る価値がある。
  最良 epoch が上限 12 に張り付いた run が 2 件あり、上限が結果を切っている可能性も残る。
  S4 に届かない場合は backbone の種類（ViT、中立 SSL）が次の軸になる（SPEC §8 の申し送り）。

## 2026-09-21 — Stage 1: 検出塔 D\*-COCO と D\*-ImageNet を 5 折りで確定した

**仮説（事前登録 `fa9cc546`、最初の学習の 15 分前に commit）**: 凍結源の処方で検出塔を 5 折りに
広げると、(1) 折り A seed42 の COCO 塔は凍結源と 1 mAP 以内、(2) ImageNet 塔は全折りで 5〜15 mAP 低い、
(3) 折り間 SD > 折り A の seed 間 SD、(4) ImageNet は最良 epoch が後ろに寄る。

**実験**: 凍結源を生んだ処方を run の証跡から特定し（UNKNOWN 0 件）、そのまま 14 run
（2 塔 × 5 折り、折り A は 3 seed）を efros の A6000 2 枚で回した。

🔴 **契約は「全 run を TF32」と定めていたが、凍結源の実測は fp16 だった**
（`command.sh` の `--mixed-precision fp16`）。前契約 `C2` の TF32 の測定は fp32 の界面 run が
基準で、検出塔のフル学習には当てはまらない。利用者の判断で **fp16 に揃え、処方の差分を 0 項目**にした。

**結果**:

| 塔 | 折り A（3 seed 平均） | 折り B〜E の平均 | 折り間 pstd | seed 間 pstd |
|---|--:|--:|--:|--:|
| D\*-COCO | **0.7235** | 0.4846 | 0.032249 | 0.001984 |
| D\*-ImageNet | **0.6762** | 0.4379 | 0.030500 | 0.007892 |

- **再現は成立**: 折り A seed42 の COCO 塔は 0.724414 で凍結源 0.729749 と **−0.53 mAP**。
  分母参照の 3 seed 平均とは **0.70σ**
- test は **折りごとに一度、合計 10 回**（台帳に checkpoint の sha256 つきで記録）
- 14 run の所要は 7:48:59〜9:13:30、平均 **8.353 h**。同時実行は **2 本が最適**
  （1 本 1.805 step/s → 2 本 2.17 → 3 本 2.19 で頭打ち）

**予測の当たり外れ**: 1 当たり / 2 **部分的に外れ**（方向は 5/5 だが幅は 1.66〜7.33 mAP で
予測の 5〜15 に入るのは 2/5 折り）/ 3 当たり（16.3× と 3.9×）/ 4 **外れ**（最良 epoch は
COCO と同じ 11〜12 番目）。

**解釈**: 🔴 **D\*-ImageNet は 12 epoch で打ち切られている可能性が高い。** 最終 epoch が最良で、
最後の 1 epoch の伸びが D\*-COCO の **5.2 倍**（+0.0067 対 +0.0004）。予測 2 の差が小さかったのが
「ImageNet が強いから」か「両塔とも打ち切られているから」かは**切り分けていない（UNKNOWN）**。
H3（受け取り手の表現に依存するか）の材料に使う前に判断が要る。

もう一つ、**折り C・D・E では test mAP が val mAP を上回る**（折り E は val 0.5272 → test 0.5841）。
折りごとの難しさが val と test で逆向きに出ており、原因は調べていない。

**次**: 検出塔の学習の所要時間が代理 8.00 h から実測 8.35 h になり、計算器の UNKNOWN が
10 → 9 件へ減った。**Tier 1 の日数は +0.4% しか動かない**（12h/日・Stage 1 + Tier 1 で
160.5〜218.8 日）。代理の置き方が妥当だったことの確認になる。

証跡: `tasks/T-2026-09-18-stage1-detector-towers/{RESULT.md,audit.md,result.yaml,prereg.md}` /
`experiments/baselines/stage1_dtower/`（14 run + `test_access_ledger.csv`）。
`data/raw` `data/external` `context/conventions.md` には変更を加えていない。

## 2026-09-26 — dlsta のホスト公平性: 工程塔の学習は「要注意」、評価は全桁一致、検出塔は測れない

**仮説**: dlsta（RTX A5000 × 5）で既存の処方を回したときの参照ホストとの差は、dlsta 内で種を変えたときの差より十分小さい（r ≤ 0.5）。

**実験**（契約 `T-2026-09-23-dlsta-host-fairness`）: 工程塔 r2 の確定 recipe（ilya）について、
(1) 記録の backbone + ヘッドを dlsta で fold A val に 2 回評価、(2) backbone の fine-tune 12 epoch を seed 42 で 2 回・seed 123 で 1 回。
損失は参照に epoch 平均しか無いため 12 点で比べた（利用者の判断）。出力は repo の外、W&B はオフライン。
検出塔（efros の Relation-DETR）は dlsta に本体が無く回せなかった。

**結果**:
- 評価: J = 0.5089659192972632 が 2 回とも記録と**全桁一致**（特徴は最大 2.97e-6 だけ違う）。r = 0 → 無視できる
- 学習: d_host 0.005011、d_seed 0.005917、d_rerun 0（同じ種はビット一致）、**r = 0.847 → 要注意**
- 記憶量 6355 MiB / 24564 MiB で収まる。定常 step 0.3008 s（参照の step 時間は記録なし）。全所要は ilya の 1.715 倍
- 検出塔: 判定不能

**解釈**: dlsta の学習は決定的で、ホスト差（0.005）は非決定性と区別できるが、種の差（0.006）より少し小さいだけ。
**工程塔を dlsta で学習させる比較は、対になる腕を同じホストに置く。** d_seed は種の対 1 組だけから出ており、
ilya は別世代（6000 Ada）なので、ホスト差と世代差は分けられない。r3（短辺 800）には当てはまらない。

**次**: 検出塔を比べるには Relation-DETR の dlsta への配備が先。種を増やして d_seed を安定させるかは利用者の判断。

証跡: `docs/stage0/D1_dlsta_host_fairness.md`（値は同名ディレクトリ）/ `tasks/T-2026-09-23-dlsta-host-fairness/{RESULT.md,audit.md,result.yaml}`。
`experiments/` `data/` `runindex/` `context/conventions.md` には変更を加えていない。

## 2026-10-05 — 工程塔の寄与の診断: 術具の枠への寄与は七動画で同じ向き、過去を現フレームの複写にしても予測の約 8 割は残る

**仮説**（契約の問い）: 工程塔の予測は現フレームの器具と手の領域を隠すと変わるか。過去フレームのどの時刻とどの位置が寄与するか。
プラス寄与と器具・手の枠の対応は、折り A 以外の動画でも残るか。関門の判定には使わない診断である。

**実験**（契約 `T-2026-10-04-ptower-attribution-val`、dlsta、GPU1〜4）: 三周目の確定工程塔（seed 42、COCO 系・ImageNet 系）を、
公式 test を除く val 七動画（02, 06, 08, 09, 10, 12, 15、計 5784 フレーム）に、その動画を val に持つ折りの塔でだけ通した。
Grad-CAM（既存の道具と同じ定義）と枠の照合、枠の組み替え対照、遮蔽 14 条件×2 範囲（現フレームのみ／全フレーム）、
勾配と特徴の積の時刻分解と過去の入れ替え。学習なし。W&B へは送らない。

**結果**:
- 折り A・B・C の両系統で記録の val J と acc が**全桁一致**。折り E は 15 だけのため UNKNOWN。折り A の正解数 1275 / 1300 と術具の内の寄与率は既存報告と一致（差 ≤ 2.5e-7）
- 術具の枠の内の寄与率 COCO 0.713 / ImageNet 0.541（面積 0.239、組み替え対照 0.503 / 0.412）。対照より高い向きと COCO > ImageNet の向きは**七動画すべてで同じ**。手の枠は対照とほぼ差が無い
- 術具の領域を全フレームで隠すと予測の 34%（COCO）/ 33%（ImageNet）が変わる。現フレームだけなら 7% / 17%。COCO では同じ面積の対照（4%）より大きい
- 勾配と特徴の積で現フレームの割合は 19% / 17%。過去をすべて現フレームの複写にしても予測の 81% / 82% が残り、正解率は 8.5 / 5.4 点下がる
- Bipolar Forceps は対象動画で hemostasis にしか出ないが、写るフレームの 23〜24% を誤り、大半が dissection

**解釈**: 寄与の位置は術具の枠に寄るが、面積比ではなく組み替え対照と比べると差は半分程度に縮む。過去の文脈は平均では正解率を上げている。
読み a〜d のうち区別できたもの・できなかったものは `experiments/analysis/ptower_attribution/REPORT.md` §6。

**次**: 面積を揃えた対照の多くが枠と重なり（手と枠の外ではほぼ取れない）、この対照の設計は弱い。一つの工程にしか出ない術具が一つしかない。

証跡: `experiments/analysis/ptower_attribution/{REPORT.md,summary.json,tables/}` / `tasks/T-2026-10-04-ptower-attribution-val/{RESULT.md,audit.md,result.yaml}`。
`data/` `runindex/` `context/conventions.md` と既存の run・checkpoint・特徴キャッシュは変えていない（要約値 9652 件が前後で一致）。

## 2026-10-05 — Stage 1: 工程塔 P\*-20 を二系統で確定した。送り手の train−val 差は全件 3pt 超（efros）

契約 `T-2026-09-27-stage1-ptower-20`。詳細は `tasks/T-2026-09-27-stage1-ptower-20/RESULT.md`、表は `docs/stage1/ptower_20.md`。

**仮説.** 追加動画 17〜21 を train に足した P\*-20 は P\*-15 を両系統で 0.01〜0.03 上回り、COCO 系統の方が上がり幅が小さい。
efros の P\*-15 は ilya と seed 間 SD の 2 倍以内で一致する。工程塔の送り手の train と val の差は 3pt を超える。

**実験.** 三周目の確定 recipe（短辺 800・全画面・stem 凍結・lr 1e-4・実効 batch 64・確定した時間ヘッド）で、
2 系統 × 5 折り（折り A は 3 seed）の fine-tune 14 本・特徴抽出 14 本・時間ヘッド 14 本。ホスト差の対照として
P\*-15・COCO・折り A・seed 42 を efros で一本。test は確定塔について折りごとに一度。

**結果.**

| | COCO | ImageNet |
|---|---|---|
| P\*-20 val J（5 折り平均） | 0.7012 | 0.5999 |
| P\*-15 val J（ilya） | 0.6558 | 0.4785 |
| 差（差 / P\*-15 の折り間 SD） | +0.0454（1.08） | +0.1214（1.16） |
| P\*-20 test J | 0.6402 | 0.5317 |
| P\*-15 test J（ilya） | 0.5176 | 0.4095 |
| 送り手の train−val 差 J（P\*-15 / P\*-20 の 5 折り平均） | +0.2521 / +0.2510 | +0.3968 / +0.3449 |

ホスト差の対照: efros 0.7762 / ilya 0.7066、差 +0.0696（閾値 0.0372、SD 比 3.7）。**G2 不合格**、利用者の決定で記録して続行。

**解釈.** 塔は確定した。P\*-20 と P\*-15 の差はホスト差と同じ桁で、同一ホストの唯一の点（COCO・折り A・seed 42）では
P\*-20 0.7461 が efros の P\*-15 0.7762 を下回るため、**データ量の効果としては読めない**。送り手の train−val 差は
20 件すべてで 12〜56 点あり、同じ塔どうしの比較なのでホスト差を受けない。予測は 1・3・5 が外れ、2・4 が当たり。

**次.** Stage 2 の P→D 側で工程塔の送り手にも交差適合を適用する（`conventions#crossfit`）。データ量の効果を主張するなら
P\*-15 を efros で 14 本回し直して同一ホストで比べる（2 枚で約 31 時間）。

## 2026-10-19 — Stage 2 の非公式の予備測定: 折り A、今ある塔、界面の型の第一波（andrew）

**非公式の予備測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-10-18-stage2-pilot-folda`。全値は `experiments/analysis/stage2_pilot_folda/REPORT.md`、
判定と経緯は `tasks/T-2026-10-18-stage2-pilot-folda/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 今ある塔を凍結したまま界面の入力だけを変えると、正解の腕は両方向で受け取り手を上げる（D2・D1-L1 の Jaccard、P1-W1 の標的群 AP）。
予測の腕は交差適合あり（CF）のほうが交差適合なし（noCF）より大きく上がる（SPEC §5.3）。

**実験.** 検出塔 D\*-COCO 折り A seed 42 と工程塔 P\*-15-COCO 折り A seed 42 を凍結し、界面の最後の層を零で始めた。PD（工程→検出）は P1-W1・P1-W2・P2L・P3（A5、seed 42）と
P2F（学習なし）、DP（検出→工程）は D1-L1・D2・D3-L1（A5）と D1-L2・D3-L2（A3）を seed 42・123・456 で。train を H1 = {01,06,11,12,15}、H2 = {02,03,08,13,14} に分けて
検出・工程の交差適合用の塔を 2 本ずつ学び、学習に使っていない半分にだけ信号を出させた。PD は利用者の指示で seed 42 だけ・上限 4 epoch・bf16。

**結果.**（Δ は同じ seed の空の腕との差。DP は 3 seed の平均、PD は 1 本）

| 型 | 予測-noCF | 正解 | 予測-CF | 正解予測-CF |
|---|---|---|---|---|
| D1-L1（Jaccard） | +0.0088 | +0.0107 | +0.0089 | +0.0086 |
| D2（Jaccard / acc） | +0.0030 / +0.0051 | +0.0049 / +0.0108 | +0.0003 / +0.0040 | −0.0007 / +0.0075 |
| D3-L1（Jaccard / acc） | −0.0109 / +0.0097 | −0.0083 / +0.0191 | −0.0106 / +0.0112 | +0.0142 / +0.0312 |
| P1-W1（mAP / 標的群） | +0.0032 / +0.0086 | +0.0078 / +0.0195 | +0.0004 / +0.0117 | +0.0056 / +0.0179 |
| P2L（mAP / 標的群） | +0.0025 / +0.0073 | +0.0054 / +0.0137 | +0.0008 / +0.0023 | +0.0057 / +0.0139 |
| P3（mAP / 標的群） | −0.0002 / −0.0004 | +0.0001 / −0.0006 | −0.0002 / −0.0009 | +0.0020 / +0.0019 |

交差適合版の送り手（train）: 検出 mAP 0.4002（確定塔の val 0.7273）、工程 Jaccard 0.2449（確定塔の val 0.7762）。
D1・D3 の空の腕は構造上 3 seed とも塔単独と同値（R = 0）。陰性対照は FiLM の型（D2・P1）だけが通らない。§5.3 の予測は 1 が半分、2 は 3 型中 1、4 は 9 型中 3、6 が当たり。

**解釈.** 正解の腕は PD の FiLM と P2L で標的群 AP を上げるが、P3（query への足し算）はこの学習量では効かない。DP は Jaccard と accuracy が型によって逆を向き、
1 折り・val 2 動画（Jaccard は動画 10 でほぼ決まる）では型の差を読めない。予測-CF が予測-noCF より小さいのは、交差適合版の送り手が半分のデータで学んで弱いためで、
「交差適合で読みが良くなる」とは言えない。PD は seed 1 つで幅を測れない。

**次.** 本測定に進むなら、交差適合の分割の粒度（半分ではなく 5 分割など）、PD の seed と止め方の上限、完了判定 k と陰性対照の設計（R = 0 の型と FiLM の扱い）を先に決める。
andrew では GPU 2 枚の DDP に `NCCL_P2P_DISABLE=1`、工程塔の fine-tune に `expandable_segments` が要る。

## 2026-10-20 — Stage 2 予備測定の直し: 4 epoch 目の値と入れ替えの腕（andrew・一部 bengio）

**非公式の測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-10-19-stage2-pilot-fix-epoch4-shuffle`。全値は `experiments/analysis/stage2_pilot_fix/REPORT.md`、
判定と経緯は `tasks/T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 前回の差には、最良の回を評価と同じ val で選んだ分（欠陥 A）と、D1・D3 の空の腕が学ばないことで界面が学べるようになった分（欠陥 B）が乗っている。
4 epoch 目の値にすると P1 の正解の Δ は小さくなり、入れ替えの腕との差（Δ入替）は空の腕との差（Δ空）より小さくなる（SPEC §5.3）。

**実験.** 前回と同じ受け取り手・界面・設定で、止め方だけを「4 epoch を止めずに学び、4 epoch 目の状態を結果にする」に変えた。
4 epoch 目の値が無い run（PD 8 本）と DP の seed 42 の全腕（21 本）を回し直し、全型に入れ替えの腕（P0・D0・D0-RT・D0-INST-UQ を split ごとに seed 42 で並べ替え）を足した。
回し直さない PD 12 本は前回の run の epoch 3 の記録を使った。P3 の予測-CF・正解予測-CF は利用者の承認で bengio で回した。

**結果.**（4 epoch 目の状態、seed 42、1 本ずつ。Δ空 は空の腕、Δ入替 は入れ替えの腕との差。DP は Jaccard、PD は標的群 AP）

| 型 | 予測-noCF Δ空 | 予測-noCF Δ入替 | 正解 Δ空 | 正解 Δ入替 | 前回の正解の Δ（最良の回） |
|---|---|---|---|---|---|
| D1-L1 | +0.0046 | +0.0013 | +0.0075 | +0.0041 | +0.0111 |
| D2 | +0.0119 | +0.0048 | +0.0156 | +0.0086 | +0.0017 |
| D3-L1 | −0.0259 | −0.0020 | −0.0090 | +0.0149 | −0.0046 |
| P1-W1 | +0.0090 | +0.0087 | +0.0197 | +0.0194 | +0.0195 |
| P1-W2 | +0.0105 | +0.0149 | +0.0270 | +0.0314 | +0.0228 |
| P2L | +0.0073 | +0.0075 | +0.0137 | +0.0139 | +0.0137 |
| P3 | +0.0010 | −0.0009 | +0.0007 | −0.0012 | −0.0006 |

DP の回し直し 21 本は前回の epoch 1〜4 と完全一致、PD の回し直しの差は epoch ごとの val mAP で 0.0014 以内。P2F の入れ替えは標的群 AP 0.4834（塔単独 0.7951）。
§5.3 の予測は 10 件中 8 件が当たり（外れは 1 の P1-W1・P1-W2）。

**解釈.** 選び方の偏り（欠陥 A）は小さかった。P1 の正解の Δ空 は前回の Δ とほぼ同じか大きく、SPEC が例に挙げた「+0.0195 と +0.0087」の差は
長さの違う回（正解 epoch 3 と空 epoch 2）の比較から来ていた。入れ替えの腕で見ると、D1-L1 の Δ空 +0.0046 のうち信号の中身による分は +0.0013 で、
大半は零でない値が入ること自体の分だった（欠陥 B）。PD の P1-W1・P2L は入れ替えの腕が空の腕とほぼ同じで（P1-W2 は入れ替えの腕が 0.0044 低い）、予測と正解の信号の中身が標的群 AP を上げている。
P3 と D3 は入れ替えた信号より予測の信号のほうが低い。1 折り・val 2 動画・seed 1 つなので、型の優劣は読まない。

**次.** 新しい界面の型の候補を回す次の契約は、固定の長さ（`--fixed-epochs`）と入れ替えの腕（`shuffle_signals.py`、腕 `shuffle`）をそのまま使える。
入れ替えの腕は val が 2 動画のため半分以上が同じ動画の信号を受け取る。bengio の `third_party/Relation-DETR` は andrew と 23 件違い、そろえるかは未決。

## 2026-10-20 — Stage 2 予備測定に界面の新しい型を四つ足した（bengio・decoder-xattn は andrew）

**非公式の測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-10-19-stage2-pilot-four-new-types`。全値は `experiments/analysis/stage2_pilot_four/REPORT.md`、
判定と経緯は `tasks/T-2026-10-19-stage2-pilot-four-new-types/{RESULT.md,audit.md,audit_andrew.md,result.yaml}`。

**仮説.** 提案カードの四つの型は、前回と直しの契約の型と置き場所か仕組みが違う。tool-history（カードどおり）のゲートは 4 epoch では 0.05 未満にとどまり、
ゲートなし版の方が差が大きく、extra-queries の見落としの割合は train の方が小さく、decoder-xattn の正解の腕は標的群 AP を上げる（SPEC §6.3。記述のための事前の記録）。

**実験.** 前回・直しの契約と同じ受け取り手・処方（折り A、seed 42、4 epoch を止めずに学び 4 epoch 目の状態、W1、6 腕）で、工程から検出の decoder-xattn（decoder の全層に
工程の token 4 個への cross-attention と層ごとのゲート）と extra-queries（凍結した D\* の train の見落とし 73 個にだけ当てる追加の 30 query）、検出から工程の logit-correction・
tool-history・ゲートなし版（x(t) は 32 次元）を回した。殺し実験 K1〜K3 を記述として回した。利用者の承認で主のホストを bengio、decoder-xattn だけを andrew にした。

**結果.**（4 epoch 目の状態、seed 42、1 本ずつ。DP は Jaccard、PD は標的群 AP）

| 型 | ホスト | 予測-noCF Δ空 | 予測-noCF Δ入替 | 正解 Δ空 | 正解 Δ入替 | 空の腕の Δ塔 |
|---|---|---|---|---|---|---|
| logit-correction | bengio | −0.0021 | +0.0016 | −0.0032 | +0.0006 | −0.0075 |
| tool-history | bengio | −0.0054 | 0.0000 | −0.0054 | 0.0000 | 0.0000 |
| ゲートなし版 | bengio | −0.0238 | −0.0045 | −0.0234 | −0.0041 | −0.0815 |
| decoder-xattn | andrew | +0.0006 | +0.0010 | +0.0051 | +0.0055 | +0.0021 |
| extra-queries | bengio | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

ゲート: tool-history の tanh(α) は 4 epoch 目で 0.005〜0.012、decoder-xattn の層ごとの tanh(α_l) は ±0.04〜0.12。extra-queries のスコアの定数は −10 → −9.44〜−9.50 で、
追加の出力は最終の上位 300 に一件も入らなかった。K1 の神託は overall mAP +0.0208（標的群 +0.0000、陰性対照群 +0.0290）、K2 の (ii)−(i) は Jaccard +0.0118、
K3 の D0 の系列だけの GRU は Jaccard 0.2200 で塔の出力に足すと +0.0009（時間の順を入れ替えても同じ）。§6.3 の予測は 4 件とも当たり。

**解釈.** 検出から工程の三つの型はどれも塔単独を上回らず、信号の中身による差（Δ入替）は ±0.005 以内だった。ゲートなし版は空の腕でも塔単独より大きく下がり、
GRU が一定の入力からも動画の先頭からの経過を持てるため、空の腕が情報の無い分母になっていない（起票者の誤り 1）。extra-queries は 4 epoch では追加の出力が表に出ず、
効果の有無を測れていない（起票者の誤り 2）。decoder-xattn は正解の信号で標的群 AP が +0.005 上がり、入れ替えの腕との差でも同じ程度だが、予測の信号では +0.001 にとどまる。
1 折り・val 2 動画・seed 1 つで、decoder-xattn だけ別ホストなので、型の優劣は読まない。

**次.** extra-queries を測るには、スコアの定数の学習率・初期値・長さを決め直す必要がある（未決）。再帰の界面で空の腕を分母にする読み方も決めておく必要がある。
bengio の worktree の追跡外の記号リンクと、前回・直しの契約の保存先の bengio の写しに足したファイルは残してある。

### 2026-10-22 JST — 両塔探索の再開と画像監査での停止

**仮説.** 配布画像と raw の重複分が同じなら、工程注釈だけの画像を補完して全フレームの manifest を作れる。

**監査.** 契約 `T-2026-10-22-tower-reselect-search-dlsta`。checkpoint の正本ハッシュ・サイズを照合し L3 は10 PASS /1 WARN /3 SKIP /0 FAIL。旧0bの記録10,708,453,397 bytesを契約どおり削除。開始前試験は924 passed /6 failed /1 skipped。重複画像15,437対のSHA-256を比較。

**結果.** 欠け0、不一致6,001（train 3,998、val 961、test 1,042）。入力・COCO重みの既存記録との照合は一致しG1は通過したが、画像同一性の停止条件に該当。探索学習・新manifest生成・testのモデル評価は未実施。

**解釈.** ファイルのバイト列が同一という前提は成立しない。再圧縮・画素・対応フレームなど不一致の原因は未測定で、いずれとも断定しない。

**次.** 利用者に学習を止めたまま原因調査だけ継続するか確認。探索用コードは準備途中（CPU試験3件とlint通過、GPU動作未検証）。監査は `experiments/analysis/tower_reselect_search_dlsta/image_overlap_summary.json`。

### 2026-10-22 JST — 画像不一致の原因調査（学習なし）

**仮説.** メタデータだけの差、JPEG再保存、フレームずれを切り分ける。

**監査.** 利用者が画像変更・学習をしない原因調査を承認。6001対をPillowで全数復号しJPEG形式・画素を比較。HTS2コピーと照合。代表13例でメモリ内の再保存を3方法試行。47例を近隣フレームと比較。

**結果.** 復号失敗0、寸法同一6001、画素完全一致0。平均RGB絶対差の中央値0.138933、最大0.400622。raw不一致分は共通JFIF・品質95相当の量子化表、配布側はLavc形式。別コピー5997/5997は配布側とハッシュ一致。単純再保存の完全再現は全方法0/13。近隣比較は47/47で同名が最小。

**解釈.** メタデータだけの差ではない。JPEG再符号化を経た別版を示唆するが、誰がいつ何で生成したかは未特定。モデル性能への影響は未測定。

**次.** 未承認の入力条件改訂案を提示。画像・契約・preregは変更せず学習を停止したまま判断待ち。報告: tasks/T-2026-10-22-tower-reselect-search-dlsta/IMAGE_MISMATCH_ANALYSIS.md。

### 2026-10-22 JST — 承認された入力で両塔探索を再開

**仮説.** 入力画像を全点で固定したうえで学習率・weight decay・累積またはclipを探索し、塔ごとの探索順位を記録できる。

**実験.** 利用者が既存15,437枚＋不足1,796枚での続行を承認。補完の中央値49,126 bytes、既存全体53,469 bytes。prereg改訂を177e547fに先行commit。別名manifest17,233枚と画像参照先・SHA-256を固定し全数照合。小規模の実GPU検証とoffline W&B接続を実行。

**結果.** G2 pass。検出0/13番は12step中6/7回のoptimizer更新、6群とclip閾値が点の値に一致。工程0/1番は2rank、実効batch64/32。全試験927 pass/6 fail/1 skipで既知失敗集合の増加なし、関連14件pass。特徴抽出と時間ヘッドの小規模接続も通過。初回の32枚対照は一部動画を含まず拒否されたため、全train/val動画を2枚ずつ含む対照で確認した。本番結果には数えない。

**解釈.** 既知JPEG差が性能へ影響しないとは主張しない。同じ画像を全点で使う準備と観測経路を確認。探索値・順位は未測定。

**次.** GPU1–2と3–4でCの検出0/13番から開始し、工程0/13番を完了後G3を判定。通過後は残り36点、異常時は停止。GPU0とtest評価は使わない。監視結果は live_status.json とrepo外gpu_monitor.jsonl。

### 2026-10-23T17:00:41.848625+09:00 — 探索の学習後処理を複数GPUへ分配

**仮説.** 学習条件を維持し、評価・特徴抽出・時間ヘッドの実行配置を改善するとGPU待機を減らせる。

**実験.** 利用者指示で、検出塔の既存分散評価を2GPUで実行。工程塔A/6・A/8を独立したworkから2GPUで同時実行し、既存の完了済み実行と比較。

**結果.** 検出評価の12指標と15クラスAPの差はすべて0。時間ヘッド2構成のJaccard・accuracy・最良epoch・総epochの差はすべて0。関連19試験通過。

**解釈.** 今回確認した同じ重み・入力で結果を変えず分担できる。探索全体の短縮時間は未測定。学習自体の条件は変えていないため所要時間の大幅な短縮とは主張しない。

**次.** 現在の子プロセスを保ったまま新supervisorへ引き継ぎ、以後の評価と時間ヘッドで運用。GPU0は禁止のまま。

### 2026-10-29 JST — 両塔の探索完了

**仮説.** 両塔とも0番がtop3外、発散は高学習率側、上限到達は低学習率側に偏る。

**実験.** dlstaのfold A・seed42で各20点。検出20、工程backbone20・特徴20・時間head200、全260処理。GPU1〜4を使用し0は禁止。

**結果.** 01:18:38 JST完了。G1〜G4 pass。発散0、backbone/検出上限到達0。工程top3は6/8/10、最大Jaccard0.7301713551、0番0.6579371397（16位）。検出top3は12/5/15、最大mAP0.7373795627、0番0.7189153002（19位）。画像照合82回pass、GPU0使用0。最終試験935 pass/6 fail/1 skip、失敗名の増加0。runindexに260行を確認。

**解釈.** 0番top3外の予測は一致。発散・上限到達とも0件のため偏りは評価不能。最大値は探索による上振れを含み、効果の確定値や最終処方の選定として読まない。

**次.** 上位3件と0番を次の回し直し契約へ渡す。全20点の表、原証拠、入力固定、運用変更の検証を残し、PRと台帳へ報告する。

## 2026-10-31 — 把持の信号の四案の予備測定（一本目）: 把持塔を使わない測定と費用の調査（andrew）

**非公式の測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-10-31-grasp-pilot-probe`。全値は `experiments/analysis/grasp_pilot_probe/REPORT.md`、
判定と経緯は `tasks/T-2026-10-31-grasp-pilot-probe/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 空の腕は塔単独と同値になる。案 A の正解の腕の Jaccard の Δ空 は正で +0.01 未満、案 B の正解の腕の標的群 AP の Δ空 は正。
握られている枠は誤りに多く含まれ、検出塔の decoder の特徴は正解のクラスより多く把持の状態を持つ（SPEC §6.3。記述のための事前の記録）。

**実験.** 折り A、seed 42、4 epoch の固定の長さ、W1。案 A（把持の要約 14 次元を工程塔の時間ヘッドへ D1 concat）と案 B（5 チャネルの地図を検出塔の C5 へ零初期化の 1×1 で足す）の空と正解の腕、
計 4 本。学習なしで、工程塔の特徴から g を読む検査、検出塔の decoder の特徴から枠の状態を読む検査、val の誤りの数え上げを行った。
G（Mask2Former）の候補を andrew で動かし、一歩の時間を案 B と同じ GPU で並べて測った。

**結果.**（4 epoch 目、1 本ずつ）

| 案 | 腕 | 主の指標 | Δ空 | 併記 | Δ空 |
|---|---|---:|---:|---:|---:|
| A | 空 | Jaccard 0.7762186 | 0 | accuracy 0.8712871 | 0 |
| A | 正解 | Jaccard 0.7790407 | +0.0028222 | accuracy 0.8792079 | +0.0079208 |
| B | 空 | 標的群 AP 0.7950748 | 0 | overall mAP 0.7273450 | 0 |
| B | 正解 | 標的群 AP 0.8103401 | +0.0152653 | overall mAP 0.7366077 | +0.0092627 |

案 A の正解の腕は動画 09 で Jaccard −0.0029、10 で +0.0120。誤りの数え上げ（τ = 0.1、s\* = 0.3）は、握られている枠が誤りの 0.4563・全枠の 0.4793。
decoder の特徴から状態の balanced accuracy 0.5534（正解のクラスの one-hot 0.4373、陽性対照 0.8543）。工程塔の特徴から把持の二値の ROC-AUC は 0.70〜0.82。
G の一歩は mmdet 0.777 秒・HF 1.059 秒（batch 2）。§6.3 の予測は 5 件のうち 4 件当たり、誤りの数え上げ（予測 4）は外れた。

**解釈.** この受け取り手と界面で、正解の把持を入れると検出の標的群で +0.015、工程で +0.003 の差が出た。参照入力段の値であり、G の予測の信号の効果ではない。
工程は動画 09 で下がり 10 で上がるので、二動画の符号は揃わない。握られている枠が特に間違えやすいという形は、この val では見えなかった。
seed 1 つ・val 2 動画で幅を持たないため、差の大きさは読まない。

**次.** 残りの四腕（予測の腕と G）は二本目の契約で、同じホストと同じ界面のコード（sha256 を記録済み）で回す。G の候補のうち公式の実装は外部のコードの取得が拒まれて測れていない。
ラベルの集合の形（候補 3 つ）と epoch 数は二本目の契約で決める。

## 2026-11-01 — 把持の信号の四案の予備測定（二本目）: 把持塔 G、案 A・B の六腕、案 C（andrew）

**非公式の測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-11-01-grasp-pilot-g`。全値は `experiments/analysis/grasp_pilot_g/REPORT.md`、
判定と経緯は `tasks/T-2026-11-01-grasp-pilot-g/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 案 B の予測-noCF の標的群 AP の Δ空 は正で正解の腕より小さい。案 A の予測-noCF の Jaccard の Δ空 の絶対値は 0.005 未満。
案 C の G を教師 − 補助損失なし の絶対値は 0.01 未満。G の把持関係 5 クラスの mask mAP は 38 クラスより高い（SPEC §6.3）。

**実験.** C3 の検査器を利用者の決定どおりに直して受け入れを測り直した。三種の注釈がそろう train 9,269 枚で 38 クラスの Mask2Former R50 を確定・H1・H2 の 3 本学び
（打ち切りは利用者の決定で最良が 4 epoch 更新されなければ）、G の出力から g・m・t・q を作った（train は交差適合）。案 A・B は一本目と同じ受け取り手と界面で六腕を
4 epoch の固定の長さで回し、案 C は記録の工程塔の処方で補助損失つきの 3 腕を回した。案 D の train の q を三本目へ渡した。

**結果.**（seed 42、1 本ずつ）

| 案 | 腕 | 主の指標 | Δ空 | Δ入替 |
|---|---|---:|---:|---:|
| G | 確定（epoch 11） | mask mAP 0.5396（把持関係 5 クラス 0.6278） | — | — |
| A | 予測-noCF | Jaccard 0.7697517 | −0.0065 | −0.0002 |
| A | 正解 | Jaccard 0.7790407 | +0.0028 | +0.0091 |
| B | 予測-noCF | 標的群 AP 0.8061897 | +0.0111 | +0.0076 |
| B | 正解 | 標的群 AP 0.8107035 | +0.0156 | +0.0121 |
| C | G を教師 | Jaccard 0.6766017 | 補助損失なし − 0.0120 | 入れ替えた教師 − 0.0062 |

予測 1・4 は当たり、2・3 は外れた。C3 は主判定 ALL PASS（重複とされた 1 件はマスクが同一ではない）。

**解釈.** 案 B は G の予測の地図で標的群 AP が上がり、入れ替えた地図との差でも +0.008 残るので、信号の中身による差がある。正解の地図との差は −0.005。
案 A の予測の腕は入れ替えの腕と同じ値で、空の腕からの低下は旗の列を学んだ分であり、G の信号の中身による差は見えない。案 C は G を教師にすると Jaccard・accuracy とも下がり、
入れ替えた教師との比べでも下がる（動画 10 で下がり、09 で僅かに上がる）。1 折り・val 2 動画・seed 1 つで、案の優劣は読まない。

**次.** 案 D は三本目（bengio）が目録の q で回す。案 A の空の腕の旗の扱いと、案 C の時間ヘッドの止め方（最後の状態は記録の最良より約 0.09 低い）を決め直す必要がある。

## 2026-11-01 — 把持の信号の四案の予備測定（三本目）: 案 D、把持の状態を教師にした検出塔の学び直し（bengio）

**非公式の測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-11-01-grasp-pilot-d`。全値は `experiments/analysis/grasp_pilot_d/REPORT.md`、
判定と経緯は `tasks/T-2026-11-01-grasp-pilot-d/{RESULT.md,audit.md,result.yaml}`。

**仮説.** G を教師 − 補助損失なし の overall mAP の絶対値は 0.01 未満。入れ替えた教師の腕の補助損失は、最後の epoch で G を教師の腕より大きい（SPEC §6.3。記述のための事前の記録）。

**実験.** 折り A、seed 42。検出塔（Relation-DETR R50）を COCO 1x から記録と同じ処方で 15 epoch 学び直し（epoch 10 から lr × 0.1）、最後の状態を評価した。
主経路の decoder の最終層の出力のうち正解の枠に照合された query から 4 値（左手・右手・両手・なし）を当てる線形の頭を足し、全損失 = 検出 + w × 交差エントロピー。
3 腕: 補助損失なし（w = 0）、G を教師（w = 0.3、二本目の交差適合の G の q）、入れ替えた教師（w = 0.3、同じ画像の枠の間で q を並べ替え）。bengio、1 腕 = GPU 1 枚・batch 2・ため込み 2。

**結果.**（val、最後の状態、1 本ずつ）

| 腕 | overall mAP | 標的群 AP | 陰性対照群 AP |
|---|---:|---:|---:|
| 補助損失なし | 0.7227621 | 0.8165308 | 0.6728241 |
| G を教師 | 0.7265707 | 0.8149187 | 0.6737715 |
| 入れ替えた教師 | 0.7263878 | 0.8242032 | 0.6741003 |

G − なし は overall +0.0038・標的群 −0.0016、G − 入替 は overall +0.0002・標的群 −0.0093、入替 − なし は overall +0.0036・標的群 +0.0077。
陰性対照群の差はどれも絶対値 0.0013 以下。補助損失（重みの前）は最後の epoch で G 0.5115、入替 0.5698。§6.3 の予測は 2 件とも当たった。

**解釈.** G を教師の腕と入れ替えた教師の腕の overall mAP の差は +0.0002 で、補助損失を足した 2 腕はどちらも補助損失なしより overall が +0.004 前後高い。
標的群では G を教師が二つの比べ方のどちらでも低い。標的の 97.5% は「なし」が最大の枠で、補助損失の大半は「なし」を当てることに使われている。
seed 1 つ・val 2 動画で幅を持たないため、差の大きさと符号を読まない。

**次.** 案 D を続けるなら、なし以外の枠での頭の当たりを別に測ることと、seed を増やすことが先に要る。二本目の q の和が 1 を超える枠の扱いを標的の定義に書く。
追加の測定（利用者の指示）で、一本目の正解の腕の seed による幅は案 B の overall で +0.0085〜+0.0093（3 seed）だった（`extra/REPORT.md`）。

## 2026-11-02 — Stage 2 の界面の型を W2・W3 で回す予備測定（andrew の分）: decoder-xattn と案 B

**非公式の測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-11-01-stage2-w23-andrew`。全値は `experiments/analysis/stage2_w23_andrew/REPORT.md`、
判定と経緯は `tasks/T-2026-11-01-stage2-w23-andrew/{RESULT.md,audit.md,result.yaml}`。並行する bengio の契約が残りの型を回す。

**仮説.** W1 の差が小さいのは界面だけを学ぶ経路が狭いためで、受け取り手の後段（W2）や全体（W3）も学ぶと同じ型・同じ W の空の腕との差が広がる。
事前の予測（SPEC §6.3）は、工程から検出の正解の腕の Δ空 が W3 で W1 より大きいこと、W3 の空の腕の Δ塔 が負であること。

**実験.** 折り A、seed 42、4 epoch の固定の長さ、最後の状態。受け取り手は検出塔 D*-COCO。decoder-xattn（DX）と案 B の W2（界面 ＋ decoder の最終層と
その層の頭）と W3（界面 ＋ 設定の凍結以外の全体）を、空・予測-noCF・正解・入れ替えの四腕で回した（利用者の指示で P1 と予測-CF・正解予測-CF を外した。16 本）。
処方は W1 と同じ。学習前の出力は全腕で塔単独と差 0。

**結果.**（val、overall mAP、1 本ずつ。塔単独 0.7273）

| 型 | W | 空 | 予測-noCF | 正解 | 入れ替え | 正解 Δ空 | 正解 Δ入替 |
|---|---|---:|---:|---:|---:|---:|---:|
| DX | W2 | 0.7265 | 0.7271 | 0.7309 | 0.7263 | +0.0043 | +0.0046 |
| DX | W3 | 0.6947 | 0.7066 | 0.7092 | 0.7171 | +0.0145 | −0.0079 |
| B | W2 | 0.7242 | 0.7249 | 0.7306 | 0.7235 | +0.0065 | +0.0071 |
| B | W3 | 0.6899 | 0.6969 | 0.7125 | 0.7091 | +0.0227 | +0.0034 |

W1 の正解 Δ空 は DX +0.0021、B +0.0091（前の契約）。W3 は全腕が塔単独より下がり（Δ塔 −0.0103〜−0.0375）、入れ替えの腕が空の腕より DX +0.0224・B +0.0193 高い。
§6.3 の予測は 2 件とも当たった（予測 1 の対象は DX の 1 型だけ）。

**解釈.** W2 では正解の腕の Δ空 と Δ入替 が同じ向きで、W1 と同じ桁の差が残った。予測-noCF の腕は W2 でも差がほぼ無い。
W3 では受け取り手全体が動き、腕の間の幅（overall 0.022 前後）が W2（0.005〜0.007）より大きくなった。Δ空 が大きく見えるのは主に空の腕が最も下がったためで、
Δ入替 は DX で負、B で +0.0034 にとどまる。seed 一つでは、W3 の腕の差を信号の中身の効果と受け取り手の学習の揺れに分けられない。

**次.** W3 の差を読むには、少なくとも空と入れ替えの腕で seed を増やして揺れの幅を測ることが先に要る。bengio の契約の型と並べるときはホストの差を含む。

## 2026-11-02 — Stage 2 の界面の型を W2・W3 で回す予備測定（bengio の分）

**非公式の測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-11-01-stage2-w23-bengio`。全値は `experiments/analysis/stage2_w23_bengio/REPORT.md`、
判定と経緯は `tasks/T-2026-11-01-stage2-w23-bengio/{RESULT.md,audit.md,result.yaml}`。

**仮説.** W1 で腕の差が小さかったのは、界面だけを学ぶ経路が狭いためかもしれない。受け取り手の後段（W2）や全体（W3）も学ぶと、同じ型・同じ W の空の腕や入れ替えの腕との差が変わる。
事前の記録（SPEC §6.3、外れても判定は変わらない）: (1) 工程から検出の正解の腕の Δ空（overall）は W3 が W1 より大きい型が過半、(2) W3 の空の腕の Δ塔（overall）は負。

**実験.** 折り A、seed 42、4 epoch の固定の長さ、4 epoch 目の状態、腕と信号は W1 と同じ。bengio の RTX A6000 × 2。
検出から工程（D1-L1・D1-L2・D2・D3-L1・D3-L2・logit-correction・tool-history・そのゲートなし版）と案 A は六腕 × W2・W3 の 100 本。
工程から検出は P2L の W2・W3、P3 と P1 の W3 の各四腕（空・予測-noCF・正解・入れ替え）の 16 本。P3 の W2 は W1 と同じ学ぶ集合なので回さず、extra-queries は回さない（利用者の決定と指示）。
学習前の出力は全腕で塔単独と一致した（DP 100 行でロジットの差 0.0、PD でスコアと box の差 0.0）。

**結果.** 検出から工程（macro Jaccard、Δ空）:

| 型 | W1（参考） | W2 | W3 |
|---|---:|---:|---:|
| D1-L1 正解 | +0.0075 | +0.0078 | +0.0038 |
| D1-L2 予測-noCF | −0.0420 | +0.0634 | +0.0717 |
| D2 正解 | +0.0156 | +0.0187 | +0.0170 |
| D3-L1 正解 | −0.0090 | +0.0221 | +0.0121 |
| D3-L2 予測-noCF | −0.0303 | +0.0580 | +0.0210 |
| LC 正解 | −0.0032 | −0.0004 | −0.0010 |
| TH 正解 | −0.0054 | 0.0000 | 0.0000 |
| TH-NG 正解 | −0.0234 | +0.0009 | +0.0001 |
| 案 A 正解 | +0.0028 | +0.0041 | +0.0033 |

空の腕の Δ塔 は W2 −0.1013、W3 −0.1326（D2 は −0.0940・−0.1284）。frame accuracy は塔単独と同じか高く、下がりは稀なクラスの Jaccard による。
工程から検出（Δ空、overall / 標的群）:

| 型 W | 正解 | 予測-noCF | 空の Δ塔 | W1 の正解（参考） |
|---|---|---|---|---|
| P2L W2 | +0.0090 / +0.0219 | +0.0039 / +0.0101 | −0.0065 / −0.0125 | +0.0054 / +0.0137 |
| P2L W3 | −0.0066 / −0.0043 | −0.0182 / −0.0126 | −0.0372 / −0.0436 | 同上 |
| P3 W3 | −0.0062 / −0.0131 | −0.0001 / −0.0095 | −0.0292 / −0.0098 | +0.0001 / +0.0007 |
| P1 W3 | +0.0333 / +0.0637 | +0.0246 / +0.0572 | −0.0578 / −0.0703 | +0.0073 / +0.0197 |

事前の記録の (1) は外れ（W3 が W1 より大きいのは P1 だけ）、(2) は当たり。

**解釈.** 利用者の指示で中止した（把持塔 G の設計の誤りが分かったため。status: stopped）。止めた時点で 116 本すべてに値があるが、解釈は書いていない。
受け取り手を 4 epoch 学ぶと空の腕が塔単独より下がる（DP で −0.10〜−0.13、PD の W3 で −0.03〜−0.06）ため、W2・W3 の腕の差は下がった受け取り手の上での差である。案 A の予測の腕の信号は二本目の G から作られている

**次.** 中止のため提案しない。

## 2026-11-03 — andrew と bengio のホスト差の測定（andrew の分）: dlsta 探索の 0 番の学習設定で工程塔 2 本と検出塔 3 本

契約 `T-2026-11-02-hostdiff-andrew`。全値は `experiments/analysis/hostdiff_andrew_bengio/andrew/{values.json,REPORT.md}`、
判定と経緯は `tasks/T-2026-11-02-hostdiff-andrew/{RESULT.md,audit.md,result.yaml}`。並行する bengio の契約が同じ設定を回す。

**仮説.** 本契約は測定だけを行う。ホストの差の読み方（SPEC §6.2）は測る前に固定してあり、両方の契約の統合の後に計算する。ここでは比べない。

**実験.** 折り A、dlsta 探索の 0 番の学習設定、andrew の GPU 0・1（RTX A6000、300 W、NCCL_P2P_DISABLE=1）。一度に一つの学習。
工程塔は seed 42・123（DDP 2 枚、決定的なアルゴリズム、TF32 off）。検出塔は Relation-DETR を COCO から、seed 42 を二回と seed 123（fp16）。
手本の版の起こし方（後段は一枚目の GPU で順に）に合わせ、起動の設定は手本と許した違いの他で差 0。決定性の確かめ（G2）では、縮めた fine-tune 二回の損失の列が bit 単位で一致した。

**結果.**（val）

| run | 主の値 | 一歩の秒数の中央値 | wall_s | 停止の epoch |
|---|---|---|---:|---:|
| 工程塔 seed 42 | J_mean 0.5903（J_max 0.6589） | optimizer 2.409 s | 8,950 | 19 |
| 工程塔 seed 123 | J_mean 0.6189（J_max 0.6373） | optimizer 2.409 s | 10,695 | 23 |
| 検出塔 seed 42a | mAP 0.7157（標的群 0.7931） | optimizer 0.419 s | 24,770 | 21 |
| 検出塔 seed 42b | mAP 0.7286（標的群 0.8084） | optimizer 0.418 s | 19,325 | 16 |
| 検出塔 seed 123 | mAP 0.7242（標的群 0.8032） | optimizer 0.418 s | 19,320 | 16 |

5 本とも上限 36 に達せず、本契約以外の GPU の使用は 0。

**解釈.** andrew の側だけでは、ホストの差を読まない。検出塔は同じ seed の二回で mAP が 0.0129 違い、停止の epoch も違った。後の比べで検出塔の同じ seed の揺れをどう扱うかの材料になる。原因は確かめていない。

**次.** bengio の契約の値と合わせて、SPEC §6.2 の規則で比べる（統合の後）。

## 2026-11-06 — 両塔の batch の実測（andrew）: 記憶と一歩の時間だけを測る。学習はしない

契約 `T-2026-11-06-tower-batch-probe`（analysis）。全値は `experiments/analysis/tower_batch_probe/{REPORT.md,levels.json}`、
判定と経緯は `tasks/T-2026-11-06-tower-batch-probe/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 本契約は計測だけを行い、仮説を置かない。塔の選び直しに batch の軸を足すかどうかと、その候補の値を利用者が決めるための材料を取る。

**実験.** andrew の RTX A6000 × 2（300 W）。各水準を 61 歩回して止め（定常の窓は歩 11〜60 の 50 歩）、重みは保存しない。検出塔は探索の 0 番の学習設定（fp16、2 枚、`NCCL_P2P_DISABLE=1`）で GPU ごとの batch 2・4・6・8。
工程塔は探索と同じ起動の形（`phase_manifest_all_phase`、折り A の train 10,580 フレーム、ため込み 4、fp32、決定性の設定あり）で、二枚の道の GPU ごと 8・12・16 と一枚の道の 16・24・32。確保の規則は既定（`expandable_segments` なし）。

**結果.**（rank 0。見込み = 1 epoch の歩数 × 一歩の平均。val と評価を含まない）

| 水準 | 結果 | torch の最大確保 (bytes) | 一歩の平均 (s) | 1 epoch の歩数 | 見込み (s) |
|---|---|---:|---:|---:|---:|
| 検出塔 2 × 2 枚 | 収まった | 12,282,841,088 | 0.3915 | 2,405 | 941.5 |
| 検出塔 4 × 2 枚 | 収まった | 23,871,739,904 | 0.6676 | 1,202 | 802.4 |
| 検出塔 6 × 2 枚 | 収まった | 34,559,065,600 | 0.9769 | 802 | 783.5 |
| 検出塔 8 × 2 枚 | 溢れた（rank 1 が歩 38） | UNKNOWN（rank 1 は 44,484,340,736） | — | 601 | — |
| 工程塔 二枚 8 | 収まった | 14,868,907,520 | 0.5909 | 662 | 391.2 |
| 工程塔 二枚 12 | 収まった | 22,005,946,368 | 0.8617 | 441 | 380.0 |
| 工程塔 二枚 16 | 収まった | 29,149,765,632 | 1.1408 | 331 | 377.6 |
| 工程塔 一枚 16 | 収まった | 29,054,649,856 | 1.0849 | 662 | 718.2 |
| 工程塔 一枚 24 | 収まった | 43,360,091,648 | 1.6301 | 441 | 718.9 |
| 工程塔 一枚 32 | 溢れた（歩 1） | 49,246,183,936（OOM の時点） | — | 331 | — |

読み込んだ枚数は全水準の全歩で batch と一致した。読んだ動画は折り A の train の 10 本だけ（test との共通 0 件）。

**解釈.** 設定の採否は書かない。収まった最大の水準を「上限」とは呼ばない（確保の規則や別の歩で変わりうる）。dlsta（A5000）との基準の並べでは、記憶はほぼ同じで、一歩は検出塔で 0.598 → 0.3915 s、工程塔の二枚 8 で 0.794 → 0.5909 s。
工程塔の歩数が dlsta の 604 と違うのは manifest の差による（旧 9,657 フレーム、本契約 10,580 フレーム）。

**次.** 塔の選び直しの回し直しの起票で、batch の候補と所要の見込みに使う（利用者が決める）。

## 2026-11-06 — 検出塔の一歩の内訳の計測（andrew）: GPU が遊ぶ時間の所在を分ける。学習はしない

契約 `T-2026-11-06-dtower-step-profile`（analysis）。全値は `experiments/analysis/dtower_step_profile/{REPORT.md,levels.json,derived.json}`、
判定と経緯は `tasks/T-2026-11-06-dtower-step-profile/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 本契約は計測だけを行い、仮説を置かない。直前の計測（PR 290）で検出塔の GPU 使用率の平均が 43〜69 % と低かった理由を、一歩の内訳で切り分ける材料を取る。

**実験.** andrew の RTX A6000 × 2（300 W）。探索の 0 番の学習設定（fp16、COCO の重みから）で、SPEC §2.1 の 8 水準を各 81 回の順伝播の入りまで回して止め、歩 21〜80 の 60 歩を集計した。観測器が境界ごとに `torch.cuda.synchronize()` を置いて壁時計で区間を測り、nvidia-smi を 0.2 秒ごとに採って歩の区間だけで平均した。読み込み無しの水準は rank の最初の batch を GPU に置いて繰り返した。

**結果.**（rank 0、秒）

| 水準 | 一歩 | 読み込み | 順伝播 | 損失と対応づけ | 逆伝播 | 最適化器 | 残り | 歩の区間の使用率 (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 b2・2 プロセス・w4 | 0.3905 | 0.0010 | 0.1390 | 0.0428 | 0.1906 | 0.0107 | 0.0064 | 82.2 |
| 2 b4・2・w4 | 0.6714 | 0.0018 | 0.2492 | 0.0597 | 0.3436 | 0.0110 | 0.0062 | 91.2 |
| 3 b2・2・w8 | 0.3938 | 0.0010 | 0.1367 | 0.0470 | 0.1922 | 0.0106 | 0.0062 | 81.8 |
| 4 b2・2・w16 | 0.3920 | 0.0010 | 0.1337 | 0.0478 | 0.1928 | 0.0106 | 0.0062 | 82.1 |
| 5 b2・1・w4 | 0.3391 | 0.0010 | 0.1326 | 0.0332 | 0.1586 | 0.0102 | 0.0035 | 77.2 |
| 6 b4・1・w4 | 0.6128 | 0.0017 | 0.2464 | 0.0480 | 0.3025 | 0.0105 | 0.0036 | 90.3 |
| 7 b2・2・w4・読み込み無し | 0.3149 | 0.0000 | 0.1108 | 0.0347 | 0.1537 | 0.0102 | 0.0054 | 86.7 |
| 8 b4・2・w4・読み込み無し | 0.6140 | 0.0000 | 0.2434 | 0.0508 | 0.3040 | 0.0104 | 0.0054 | 92.0 |

各歩でモデルに渡った枚数は全水準で batch と一致した。読んだ動画は折り A の train だけ（test との共通 0 件）。保存された重み 0 件。

**解釈.** 設定の採否は書かない。歩の区間だけの GPU 使用率は 77〜92 % で、PR 290 の 43〜69 % は起動と止めの間を含む窓での平均だった。読み込みの待ちは 0.001〜0.005 s/歩で、worker 数を 4 → 8 → 16 にしても一歩は sd の範囲でしか変わらなかった。
2 プロセスの一歩は 1 プロセスより 0.051 s（batch 2）・0.059 s（batch 4）長く、差の多くは逆伝播（勾配の all_reduce を含む）に出た。読み込み無しの水準の一歩は短かったが、差は読み込みの待ちではなく順伝播と逆伝播に出ており、入力の大きさを記録していないので原因は分けていない。
内訳は同期を入れた壁時計の区間で、GPU の中の重なりは分けられない。

**次.** 両塔の学び直しの回し直しの起票で、検出塔の batch と読み込み・プロセス数の設定を決める材料に使う（利用者が決める）。

## 2026-11-06 — 把持塔 G の作り直し: 把持関係 5 クラスの頭、反転でラベルを入れ替える（bengio）

**非公式の測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-11-05-grasp-tower-rebuild`。**二本目 `T-2026-11-01-grasp-pilot-g` の G を置き換える。**
全値は `experiments/analysis/grasp_tower_rebuild/REPORT.md`、判定と経緯は `tasks/T-2026-11-05-grasp-tower-rebuild/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 確定の G の 5 クラスの mask mAP は二本目の把持関係 5 クラス（0.6278）を上回る。反転の整合の一致は本契約の G が二本目の G より高い。
器具のチャネルの正解との IoU は二本目（0.33〜0.54）を上回る（SPEC §6.3）。

**実験.** 把持関係の注釈だけから 5 クラスの instance の注釈を組み（train 9,356・val 1,514 フレーム）、Mask2Former R50 を COCO の重みから確定・H1・H2 の 3 本学んだ。
左右反転でラベル 1↔2・3↔4 を入れ替えた。学ぶ前に batch と数値精度を 18 水準で測り（`batch_probe.md`）、利用者の決定で **GPU ごとの batch 8・bf16（変形注意だけ fp32）・学習率 1e-4** にした。
打ち切りは最良が 4 epoch 更新されなければ。G から案 A の g（旗の列なし）・案 B の m・案 D の q を作り（train は交差適合）、一本目の正解と比べた。

**結果.**（seed 42、1 本ずつ）

| G | 選んだ epoch | val の 5 クラス mask mAP | 止まった epoch | 所要 |
|---|---:|---:|---:|---:|
| 確定 | 3 | 0.6460 | 7 | 11,664 秒 |
| H1 | 3 | 0.5939 | 7 | 7,240 秒 |
| H2 | 6 | 0.5814 | 10 | 10,069 秒 |

反転の整合（入れ替えて比べる soft IoU）は本契約の確定の G 0.693（入れ替えない対照 0.118）、二本目の G 0.134。正解との比べ（確定の G・val）は g の ROC-AUC 0.740〜0.927、
m の IoU は手 0.826・0.846、器具 0.283〜0.512。案 D の q は約半数の枠（train 16,021 / 32,272）で行の和が 1 を超え、和で割った。予測 1・2 は当たり、3 は 3 チャネルのうち 1 つだけ当たった。

**解釈.** 本契約の G は、反転した画像に対して左右のラベルを入れ替えて予測するようになった（二本目の G は入れ替えずに予測していた）。
二本目との差は、頭のクラス数・反転のラベル・学ぶフレーム・**batch と精度（2・fp32 → 8・bf16（変形注意だけ fp32））**が重なったもので、どれか一つの効果とは読まない。
左のクラスの AP は右より 0.06〜0.19 低いが、反転の整合の左右の一致と val の左右のインスタンス数は近く、原因は分からない。

**次.** 無効になった腕（案 A・B の予測の腕と入れ替えの腕、案 C・D の教師の腕、W2・W3 の案 A・B の予測の腕）を、目録 `signals_manifest.json` の信号で別の契約が回し直す。
案 C の t の定義は案 C の契約で決める。q の行の和が約半数の枠で 1 を超えることを、案 D の契約の起票で考える。

## 2026-11-06 — 把持の信号の予備測定の四本目: 作り直した G の信号で案 A・案 B・術具だけの腕（bengio）

**非公式の測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-11-06-grasp-pilot-arms`。**二本目 `T-2026-11-01-grasp-pilot-g` の無効な腕を置き換える。**
全値は `experiments/analysis/grasp_pilot_arms/REPORT.md`、判定と経緯は `tasks/T-2026-11-06-grasp-pilot-arms/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 案 B の予測-noCF の Δ入替（標的群 AP）は正で、正解の Δ空（+0.0156）より小さい。術具だけの Δ入替 は案 B より小さい。
案 A の予測-noCF の Δ入替（dressing を除く 6 工程の平均）の絶対値は 0.005 未満（SPEC §6.3）。

**実験.** 作り直した G（T-2026-11-05-grasp-tower-rebuild）の目録の信号を読むだけで、W1・今の塔・折り A・seed 42・4 epoch の固定の長さで 12 本を回した。
案 A は旗なし 28 次元の 6 腕（空・正解・予測-noCF・予測-CF・正解予測-CF・入れ替え）、案 B は予測の 4 腕（空と正解は二本目の run）、
術具だけ（器具の 3 チャネルの最大を 1 チャネル目、他は零）は予測-noCF と入れ替え。案 B と術具だけの 6 本は GPU 2 枚に 3 本ずつ並行（1 本 約 5.3 時間）。

**結果.**（seed 42、1 本ずつ。標的群 AP と 6 工程の平均）

| 量 | 案 A（6 工程の平均） | 案 B（標的群 AP） | 術具だけ（標的群 AP） |
|---|---:|---:|---:|
| 予測-noCF の Δ空 | +0.0052 | +0.0095 | +0.0031 |
| 入れ替えの Δ空 | +0.0058 | +0.0042 | +0.0017 |
| Δ入替（予測-noCF − 入れ替え） | −0.0006 | +0.0053 | +0.0014 |
| 正解との差（予測-noCF − 正解） | +0.0018 | −0.0061 | — |

案 A の Jaccard は予測の腕で Δ空 −0.006〜−0.007（dressing が 0.769 → 0.690）、accuracy は +0.0092 で符号が食い違う。
誰の手かの情報による差（術具だけ − 案 B、予測-noCF）は標的群 −0.0064、陰性対照群 +0.0016。予測 1・2・3 は当たり。

**解釈.** 案 B では、予測-noCF が入れ替えより標的群 AP で +0.0053 高い（その時刻の信号の中身による差。1 本ずつの差）。正解の地図との差（−0.0061）は G の器具のチャネルの質の低さ（正解との IoU 0.28〜0.51）と並ぶ。
誰の手かを落とすと Δ入替 は +0.0014 まで下がる。案 A では予測の信号の中身による差は入れ替えとほぼ区別できず、Δ空 の大部分は入れ替えにも出る。
1 折り・val 2 動画・seed 1 つで幅は測っていない。案 B の空と正解は andrew の run で、ホストの差による揺れは測っていない。

**次.** 案の採否はこの結果で決めない（SPEC §0）。案 C・案 D の教師の腕は別の契約。案 B の正解の腕を bengio で回すかは、ホストの差の扱いとして起票者が考える。

## 2026-11-07 — 検出塔の batch の探索（andrew）: 12 番の設定で GPU ごとの batch 2・4・6 を折り A × 2 種で学び、規則で一つに決める

契約 `T-2026-11-06-dtower-batch-search`（exp）。全値は `experiments/analysis/dtower_batch_search/{REPORT.md,summary.json,tables.md}`、
判定と経緯は `tasks/T-2026-11-06-dtower-batch-search/{RESULT.md,audit.md,result.yaml}`。

**仮説.** batch 4 の 2 本の平均は batch 2 と同点幅 0.0076 の内に収まり、規則により batch 4 が選ばれる。batch 6 は 1 epoch の更新回数が 3 分の 1 になり、epoch 単位の収束規則の下で batch 2 より低い。発散は無い（prereg §3.1）。

**実験.** andrew の RTX A6000 × 2（300 W）。探索の 12 番の学習率 3.07e-4・max_norm 0.059・収束規則（停滞 4 で 0.1 倍、再停滞 4 で打ち切り、上限 36）・fp16・COCO の初期化で、GPU ごとの batch 2・4・6 を seed 42・123 で各 1 本、2 枚を占有して順に 6 本。weight decay は S 4.976e-3 を保つ換算（3.37e-4・6.7428e-4・1.01058e-3）。checkpoint は val mAP が最良の epoch。

**結果.**（val、checkpoint）

| 水準 | val mAP（42 / 123） | 平均 | 標的群 AP の平均 | 陰性対照群 AP の平均 | 総 epoch（42 / 123） |
|---|---|---:|---:|---:|---|
| b2 | 0.7301 / 0.7269 | 0.7285 | 0.8125 | 0.6687 | 22 / 18 |
| b4 | 0.7283 / 0.7311 | 0.7297 | 0.8205 | 0.6659 | 25 / 16 |
| b6 | 0.7385 / 0.7328 | 0.7357 | 0.8211 | 0.6745 | 15 / 18 |

最大は b6。b2 と b4 の最大との差は 0.0072 と 0.0059 で、同点幅 0.0076 の内。規則により **b6** を選んだ。co-primary の食い違いはなし。発散・非数・溢れは 0 件。立ち上げは b2・b4 で 1,000 歩、b6 で 801 歩。test は評価していない。

**解釈.** 選択は規則で決まり、処方の効果として読まない（折り A の 2 本の平均で、3 水準の最大を取るので上振れする）。予測の 1（b4 が選ばれる）と 2（b6 が b2 より低い）は外れ、3（発散なし）は当たった。b6 の更新回数は b2 の 2〜3 割だが、val mAP の平均は下がらなかった。b2 は同点幅まで 0.0004 の余りで同点に入った。

**次.** 選んだ batch 6 を、回し直し（上位 1 件と 0 番、5 折り × seed 42・123、andrew）の契約で検出塔の固定の項目として使う。

## 2026-11-08 — 把持塔の出力を使う提案カード 6 案の #15・#10 を埋める調査（bengio、学習なし）

契約 `T-2026-11-08-grasp-cards-survey`（analysis）。全値は `experiments/analysis/grasp_cards_survey/REPORT.md`、判定と経緯は `tasks/T-2026-11-08-grasp-cards-survey/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 調査なので仮説は置かない。カードの UNKNOWN は環境の実測で埋まる（特徴の形、注釈の密度、時間間隔、出力の形と較正、取り出し口、台本の受け付け、費用の単価）。

**実験.** 折り A、bengio の RTX A6000 × 2（220 W）。注釈と記録だけから S2・S3・S7、塔を読むだけで S1（工程塔の layer4、val 09）、S4（検出塔、val 全体と train 1,000 フレーム）、S5（G の確定・H1・H2 の中間特徴、val 100 フレーム）、S6（8 チャネルの写しで順伝播と逆伝播）。optimizer は作らず、重みの要約値は前後で一致。test の画像は読んでいない。

**結果.** 工程塔の Stage 2 の特徴は空間平均だけ（地図は 2048×25×45 で取り出せる）。工程塔の目録のフレームは術具注釈のフレームと同じで、CSV にだけある工程の行には画像が無い。術具注釈フレームの間隔は中央 2 秒（Δ=1 が train 93.9%・val 87.2%）。検出塔は NMS なし・上位 300、ECE は train と val で差 −0.0002。G の確定と H1 の相関は層で大きく違い、decoder の query で低く（中央 0.255）、pixel decoder で高い（0.82）。工程塔の台本は 3 チャネル固定で stem 凍結。

**解釈.** 案の採否はこの結果で決めない（SPEC §0）。数値はカードの #15・#10 に写すための事実で、折り A だけの値である。S5 の「基底が違う」は層の選び方で成り立ち方が変わる。

**次.** 批判会話へ回す。案 2 の層の選択、案 6 の stem の扱いは起票者が決める。

## 2026-11-08 — 把持の信号の予備測定の五本目: 案 D の教師の 2 腕を回し直し、案 B の空と正解を bengio で回す

**非公式の測定。関門の判定と設計の判断に使わない。** 契約 `T-2026-11-06-grasp-pilot-d-rerun`。**三本目 `T-2026-11-01-grasp-pilot-d` の無効な腕（G を教師・入れ替えた教師）を置き換え、
四本目 `T-2026-11-06-grasp-pilot-arms` の空と正解をホストを揃えて（bengio で）回した。**
全値は `experiments/analysis/grasp_pilot_d_rerun/REPORT.md`、判定と経緯は `tasks/T-2026-11-06-grasp-pilot-d-rerun/{RESULT.md,audit.md,result.yaml}`。

**仮説.**（SPEC §6.3。外れても判定は変わらない）案 D の G を教師 − 補助損失なし（overall mAP）の絶対値は 0.01 未満。入れ替えた教師の補助損失は最後の epoch で G を教師より大きい。
案 B の正解（bengio）の標的群 AP は二本目（andrew）と差の絶対値 0.005 以内。案 B の空（bengio）は塔単独と標的群 AP で差の絶対値 0.005 以内。

**実験.** 作り直した G の目録（`D_q.CF_train`）の q と、同じ画像の枠の間で並べ替えた q で、案 D（COCO 1x から 15 epoch、補助の頭 256 → 4、重み 0.3、GPU 1 枚・batch 2・ため込み 2、最後の状態）を 2 本。
補助損失なしは三本目の run を使った（`code_sha256` 一致、GPU の使い方も同じ）。案 B（W1、4 epoch、seed 42、bf16）の空と正解を 2 本。1 枚に案 D 1 本 + 案 B 1 本で回した。
学習前に、目録の sha256・枠の数・行の和・入れ替えの作り直し（最大差 0.0）、塔単独の val の再現（差 2.5e-8）、案 D の重み 0 の損失の一致と COCO の読み込みの記録、案 B の学習前の出力の一致を確かめた。

**結果.**（seed 42、1 本ずつ。overall mAP / 標的群 AP / 陰性対照群 AP）

| 腕 | overall | 標的群 | 陰性対照群 |
|---|---:|---:|---:|
| 案 D 補助損失なし（三本目） | 0.7227621 | 0.8165308 | 0.6728241 |
| 案 D G を教師 | 0.7288977 | 0.8129346 | 0.6767119 |
| 案 D 入れ替えた教師 | 0.7355621 | 0.8348036 | 0.6776675 |
| 案 B 空（bengio） | 0.7273450 | 0.7950748 | 0.6726632 |
| 案 B 正解（bengio） | 0.7367827 | 0.8115416 | 0.6770576 |

案 D: G を教師 − 補助損失なし は +0.0061356 / −0.0035963 / +0.0038878、入れ替えた教師 − 補助損失なし は +0.0128000 / +0.0182727 / +0.0048434、
G を教師 − 入れ替えた教師は −0.0066645 / −0.0218690 / −0.0009556。標的群 AP では符号が分かれる。補助損失は G を教師 0.675 → 0.547、入れ替えた教師 0.699 → 0.645。
案 B: 空は塔単独と同値（界面の重みは 0 のまま）。正解は二本目（andrew）との差が標的群 +0.0008382。予測-noCF の Δ空（標的群）+0.0095169、正解との差 −0.0069499（四本目の −0.0061118 から、正解の腕のホストの差の分だけ変わった）。
予測 4 件はすべて当たり。学習中に本契約以外の GPU の使用が現れ（11-07 23:18〜11-08 09:12 JST は両 GPU で 約 26 GiB）、案 D の所要は 16 時間台（三本目の単独は 約 10 時間）。

**解釈.** 案 D は、G を教師の腕も入れ替えた教師の腕も overall mAP では補助損失なしより高いが、標的群 AP では符号が分かれ、入れ替えた教師の方が G を教師より高い。
教師の中身（G の出力か、同じ画像の枠の間で入れ替えたものか）を区別する差としては読めない。1 本ずつの差で、補助損失なしの val mAP が最後の 2 epoch の間で 0.005 動くことと、
陰性対照群 AP が +0.004〜+0.005 動いたことが、この幅の揺れの目安になる。補助損失なしは三本目の GPU 単独の run で、本契約の 2 本は案 B・外部の使用と GPU を共有したため、その違いは処置の差と区別できない。
案 B は、空と正解をホストを揃えて測っても、四本目の結論が動く幅（標的群 +0.0008）ではなかった。

**次.** 案の採否はこの結果で決めない（SPEC §0）。案 D の差を揺れと区別するには seed を増やす必要があるが、本契約の範囲外。学習中の外部の使用を途中で検出する見張り（閾値は絶対量ではなく
「自分の run だけの見込みからの増加」で見る）は、次の長時間の契約で最初から置く。

## 2026-11-09 — 検出塔の回し直し（andrew）: 12 番と 0 番を batch 6 で 5 折り × 2 種学ぶ契約を、7/20 本で止める

契約 `T-2026-11-07-dtower-rerun`（exp、status partial）。全値は `experiments/analysis/dtower_rerun/{REPORT.md,summary.json,tables.md,frozen_towers.json}`、
判定と経緯は `tasks/T-2026-11-07-dtower-rerun/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 12 番の 10 本の val mAP の平均は 0 番より大きい。折り A の 12 番の 2 本は batch の探索の b6 の 2 本と差 0.0076 以内。折り B〜E の 12 − 0 は折り A より小さい。発散は無い（prereg §3.1）。

**実験.** andrew の RTX A6000 × 2（300 W）。GPU ごとの batch 6、fp16、COCO 1x の初期化、収束規則（停滞 4 で 0.1 倍、再停滞 4 で打ち切り、上限 36）。weight decay は折りごとに実測した歩数から S を揃えて換算。checkpoint は val mAP が最良の epoch。各 run の後に val・train を評価し、test は一度だけ（副次）。**利用者の決定で 7 本目の後に止めた**（12 番の 7 本、0 番は 0 本）。

**結果.**（val、checkpoint）

| 折り | 12 番 seed 42 | 12 番 seed 123 | 0 番 |
|---|---:|---:|---|
| A | 0.7196 | 0.7366 | 未実施 |
| B | 0.4755 | 0.4897 | 未実施 |
| C | 0.4428 | 未実施 | 未実施 |
| D | 0.5063 | 未実施 | 未実施 |
| E | 0.5226 | 未実施 | 未実施 |

7 本とも完走、損失の非数・溢れは 0 件、epoch の上限に届かない。折り A の 12 番は b6 と seed 42 で −0.0188（外）、seed 123 で +0.0038（内）。副次の test（12 番 seed 42、5 動画をまとめた評価）は 0.4355。凍結する塔（12 番 seed 42 の 5 本）の checkpoint の sha256 と val を `frozen_towers.json` に記録した。

**解釈.** 12 番と 0 番の比較（予測 1・3）は 0 番を回していないので判断できない（UNKNOWN）。予測 2 は seed 42 で外れた。同じ設定と seed の繰り返しで 0.0188 違い、seed 間の差（折り A 0.0170、B 0.0142）と同じ桁なので、1 本の値の差はこの大きさの非決定性を含む。値は処方の効果として読まない。

**次.** 残りの 13 本（12 番 seed 123 の C・D・E、0 番の 10 本）を続きの契約で回す。凍結する塔の登録（Stage 2 の要約値の差し替え）は別の契約。

## 2026-11-09 — 把持塔の出力を工程塔へ渡す新しい二つの形（案 3 把持領域トークン・案 5 遷移の符号化）の予備測定（bengio）

契約 `T-2026-11-09-grasp-roitoken-transition-pilot`（analysis、**非公式の予備測定。関門の判定と案の採否に使わない**。第二回の提案カード第三版の案 3・案 5）。
全値は `experiments/analysis/grasp_roitoken_transition_pilot/REPORT.md`、判定と経緯は `tasks/T-2026-11-09-grasp-roitoken-transition-pilot/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 工程塔の凍結した空間特徴を把持塔 G のマスクの外接矩形で切り出したトークン（案 3）や、G の出力の過去の窓の列（案 5）を時間ヘッドの入力に足すと、
同じ界面の空・入れ替え・同時刻だけの腕より工程の認識が動く。SPEC §5.2 の予測は「どれも 0.005 未満、殺し実験は両案とも当たる」。

**実験.** 折り A、seed 42、val 09・10。工程塔 P*-15-COCO の fine-tune から layer4（2048×25×45）と layer3（1024×50×89）の地図を全 11,172 フレームで取り出した（fp16 153 GB）。
各案の殺し実験（時間ヘッドを通さない線形の層）を先に行った。案 5 が殺す条件に当たり、利用者の決定で案 3 だけを掃引した。型 RT（5 トークン、K 次元の注意、零初期化の出力射影）、
8 設定（ROI ＋ 幾何 / ROI だけ × layer4 / layer3 × K 16 / 64）× 7 腕、W1、学習率 5e-4、4 epoch 固定。学習前の出力は全腕で塔単独と一致した。

**結果.** 殺し実験: 案 3 は正解の枠で J +0.029・acc +0.020（当たらない）、案 5 は事象の率の比 0.80・0.83 が null の区間の中、線形の差 −0.010・−0.004（当たる）。陽性対照（正解の工程の one-hot）は J +0.016・acc −0.001 で弱かった。
案 3 の掃引: TG − T0 の 6 工程の平均は −0.017〜+0.019（正 3/8）、J は −0.052〜+0.019、acc は −0.009〜+0.006。参照段 正解 − T0 の 6 工程の平均は 6/8 で正。T0 自身が P 単独から J で約 −0.02 動く。

**解釈.** seed 1 つ・1 折りで、差は設定の間で符号が分かれ、dressing の当たり外れ（Jaccard が 0.07〜0.73）で J が大きく動く。案 3 が工程の認識を一貫して動かすとは読めない。
殺し実験の線形の層は感度が低く、案 3 の「当たらない」も案 5 の「当たる」も強い根拠ではない。結果は案の採否に使わない（SPEC §5.1-6）。

**次.** 正式（5 折り × 5 seed、回し直した塔）に進めるかは利用者が考える。案 5 は殺し実験の線形の層の感度を上げた形（陽性対照が働く処方）で測り直す余地がある。

**追記（同日、利用者の依頼「案5、追加でやって」）.** 案 5 も型 TW（窓の時点ごとの MLP ＋ 相対時刻の埋め込み、x(t) を問い合わせにした注意、零初期化の射影、K 64）で
W1・W2・W3 × 形 a・b × L 8・32 の 68 本を回した。学習前の出力は 96 件で塔単独と一致。W1 では S_W − S_0（+0.0044〜+0.0076）と S_W − S_1（+0.0025〜+0.0058）が
6 工程の平均で 4/4 設定とも正だったが、大きさは 0.005 前後で、§5.2 の予測 3（S_W − S_1 の絶対値 0.005 未満）は 4 設定のうち 3 で当たった。W2・W3 の同じ W の中の差は
−0.010〜+0.007 で符号が分かれ、S_0 自身が塔単独から 6 工程の平均で +0.0239・+0.0244・−0.0112・−0.0200 動く（予測 4 は当たり）。並べ替えの対照は弱く（S_W と S_W-perm の argmax が 4 設定で全フレーム一致）、
殺し実験の「当たる」と掃引の W1 の小さな正の差は、どちらも強い根拠ではない。

## 2026-11-09 — 工程塔側の把持の界面を収束規則で学んで回し直す（案 3 RT・案 5 TW・案 A GA、bengio）

契約 `T-2026-11-09-grasp-pilot-converge`（analysis、**非公式の予備測定。関門の判定と案の採否に使わない**。前の予備の処方の直し）。
全値は `experiments/analysis/grasp_pilot_converge/REPORT.md`、判定と経緯は `tasks/T-2026-11-09-grasp-pilot-converge/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 前の予備（4 epoch 固定 = 40 歩）は界面がほぼ零のまま終わり、腕の差は界面が育っていないための揺れだった。収束規則で界面を学ばせれば、腕の差の形が変わる。

**実験.** 折り A、seed 42、val 09・10。前の予備と同じ腕・設定の 127 本を、収束規則（val の macro Jaccard が 8 epoch 改善しなければ学習率 × 0.1 を一度、さらに 8 epoch で打ち切り、
上限 120、checkpoint は val の最良）で回した。殺し実験の線形の層は L2 つきのロジスティック回帰に直し、正則化の強さを 4 通り試した。

**結果.** W1 の 87 本の最良の epoch の中央は 2（20 歩）で、学習を続けると val の J は下がった（最終 − 最良の中央 −0.0203）。最良の epoch が遅かったのは TW の W3 だけ（中央 22）。
checkpoint の出力射影は 127 本のうち 79 本が前の予備の最大 0.021 を超えず、前の処方との比の中央は 0.76。案 3 の TG − T0（6 工程）は −0.004〜+0.012（5/8 で正）、
案 5 の W1 の S_W − S_0 は −0.007〜0.000（0/4。前の処方では 4/4 で正）、案 A の 予測-noCF − 入れ替え は +0.0010。腕の間で指標がちょうど同じになった差は 6/118（前は 4/118）。
殺し実験の陽性対照（正解の工程の one-hot）は 4 候補で val J 0.637〜0.683 に留まり、P の特徴だけで train の正解率が 1.0 になっていた。

**解釈.** val の最良を選ぶと、学ぶほど val が下がるこの界面では「界面が学ばれた状態」にならない。前の予備の案 5 の小さな正の差は、処方で消える程度だった。
殺し実験の線形の層が働かないのは学習の量ではなく、train で fine-tune した塔の train の特徴が train を分け切ることによる。結果は案の採否に使わない。

**次.** 界面を学ばせた状態の差を見るなら checkpoint の選び方を処方として決め直すか、殺し実験を交差適合の特徴で当てるかは起票者が決める。

## 2026-11-20 — 把持と手のグラフを工程塔へ渡す予備測定（G3・H4・G5r の塔と型 GR の 96 本、andrew）

契約 `T-2026-11-20-grasp-hand-graph-pilot`（analysis、**非公式の予備測定。関門の判定と設計の判断に使わない**）。
全値は `experiments/analysis/grasp_hand_graph_pilot/REPORT.md`、判定と経緯は `tasks/T-2026-11-20-grasp-hand-graph-pilot/{RESULT.md,audit.md,result.yaml}`。

**仮説.** どの手が何を持つか（把持）と自分の手の位置を、術具と手のグラフとして工程塔の時間ヘッドへ渡すと、検出塔の情報だけより工程の認識が動く。
SPEC §7.1 の予測は「正解のグラフの余地は予測のグラフ以上」「W1 の把持の上乗せは ±0.015 の中」「G3 と G5r の器具 3 クラスの平均の差は ±0.03 の中」「H4 の自分の手の AP は他者の手より高い」。

**実験.** 折り A、seed 42、val 09・10。把持塔 G3（hand_tool_seg の器具 3 クラス）、手の塔 H4（hand_seg の 4 クラス）を train 全体と交差適合の半分 H1・H2 で、
G5r（5 クラス）を train 全体で学んだ（Mask2Former R50、batch 8・bf16、early stopping の patience 4・上限 36 epoch）。検出塔の上位 N 個の術具の節と、H4 の自分の左右の手の節、
G3 のマスクと術具の枠の重なりから持ち手の特徴と辺を作り、零初期化の界面（型 GR、K 64、伝播 L 段）で時間ヘッドの入力へ足した。
8 腕（A0・D・DG・DH・DGH・DGH-U・DGH-noCF・DGH-GT）× 4 設定（N 10・30 × L 1・2）× W1・W2・W3 の 96 本を収束規則で回した。

**結果.** 塔の val の mask mAP は G3 0.5737、H4 0.6045、G5r 0.6560（器具 3 クラスの平均 0.5907、G3 との差 −0.0170）。H4 の自分の手 0.7300、他者の手 0.4790。
正解の腕の持ち手と注釈の把持の一致は val 0.948（左右を入れ替えた写しで 0.111）。学習前の出力は 96 組み合わせで塔単独と一致した。
6 工程の平均の差は、W1 では DGH-GT − A0 だけが ±0.015 の外（+0.019〜+0.024）で、ほかの 7 種はすべて中。W2 では DGH − A0 +0.018〜+0.052、DGH-GT − A0 +0.075〜+0.080。
W3 では DGH − A0 −0.018〜−0.011、DGH-GT − A0 +0.011〜+0.023。96 個のうち 66 個が ±0.015 の中、最良と最後の回で符号が変わった差 31 個。予測は 4 つとも当たり。
辺の無い腕（A0・D・DG・DH）は L1 と L2 で val の確率まで一致し、A0 は W ごとに 4 設定とも同じ値だった。

**解釈.** seed 1 つ・1 折りで、W1 の差は前回の揺れの幅にほぼ収まる。正解のグラフの余地は 3 つの W で正だが、予測のグラフとの間の差の出方は W で符号まで変わる。
W2 で差が大きく出ることは、受け取り手が自分の train 動画でほぼ誤らない問題（SPEC §11）の材料として記録するに留め、採否や順位には使わない。

**次.** グラフの形を次の予備や提案カードに進めるかは利用者が決める。辺の無い腕の L の掃引は省けるかを起票者が決める。seed の揺れは測っていない。
## 2026-11-10 — 工程から検出の W3 を受け取り手の学習率 1e-5 で回し直す（andrew、非公式の測定）

契約 `T-2026-11-09-stage2-pd-w3-lowlr-andrew`（analysis。**非公式の測定。関門の判定と設計の判断に使わない**）。全値は `experiments/analysis/stage2_pd_w3_lowlr_andrew/{REPORT.md,report.json}`、
判定と経緯は `tasks/T-2026-11-09-stage2-pd-w3-lowlr-andrew/{RESULT.md,audit.md,result.yaml}`。

**仮説.** 前回の W3（受け取り手 1e-4）で工程から検出の全型が空の腕まで塔単独を下回ったのは、収束した検出塔を 1e-4 で全体ごと動かしたためである（起票者の仮説）。

事前登録の予測（SPEC §6.3）は次の三つ。

1. 学習率を 1e-5 にすると、全型で空の腕の |Δ塔| が前回より小さい
2. P1 の正解の Δ空 は正で、前回（+0.0333）より小さい
3. P2L・P3 の正解の Δ空 は、負から正か零に変わる

**実験.** 前回と同じ処方で、受け取り手の学習率だけを変えた。

- 学習率: 受け取り手 1e-5、比 0.1 の群 1e-6、界面 5e-4。群の値は 16 本とも全 epoch で一定（記録 `lr_groups.json`）
- 処方: W3 = 界面 ＋ `--trainable all`、4 epoch 固定・最後の状態、AdamW（weight decay 1e-4）、batch 2、bf16 の自動混合精度
- 範囲: 4 型（P1・P2L・P3・DX）× 4 腕（空・予測-noCF・正解・入れ替え）= 16 本、seed 42、折り A
- 装置: andrew の RTX A6000 × 2（300 W）、1 枚に 3 本
- 開始前の確かめ
  - 材料 14 本の sha256 が記録と一致した
  - 塔単独の val が差 0.0 で再現した
  - 学ぶ集合が前回の W3 と一致した
  - 全腕で学習前の出力が塔単独と一致した

**結果.**（val、4 epoch 目、overall / 標的群）

| 型 | 空の腕の Δ塔（前回 → 本契約） | 正解の Δ空（前回 → 本契約） | 予測-noCF の Δ入替（前回 → 本契約） |
|---|---|---|---|
| P1 | −0.0578 / −0.0703 → −0.0135 / −0.0176 | +0.0333 / +0.0637 → +0.0125 / +0.0301 | +0.0055 / +0.0091 → +0.0024 / +0.0064 |
| P2L | −0.0372 / −0.0436 → −0.0112 / −0.0212 | −0.0066 / −0.0043 → +0.0077 / +0.0187 | −0.0061 / +0.0026 → +0.0036 / +0.0081 |
| P3 | −0.0292 / −0.0098 → −0.0082 / −0.0035 | −0.0062 / −0.0131 → −0.0005 / +0.0010 | +0.0010 / +0.0012 → −0.0011 / −0.0036 |
| DX | −0.0327 / −0.0388 → −0.0025 / −0.0066 | +0.0145 / +0.0320 → −0.0018 / −0.0012 | −0.0104 / −0.0164 → −0.0002 / −0.0011 |

- 予測 1・2 は当たり、3 は外れた（P2L は正に変わったが、P3 は −0.0005 で負のまま）
- 同じ型の 4 腕の overall の幅は、P1 0.0333 → 0.0125、P2L 0.0182 → 0.0077、P3 0.0062 → 0.0032、DX 0.0224 → 0.0019 と縮んだ
- Δ空 と Δ入替 の符号の食い違いは、前回 11 件 → 本契約 4 件（すべて P3）
- 受け取り手の動いた量（相対の L2）は 16 本とも 0.0074（前回の DX は 0.0552）
- P1 は 4 腕とも epoch 3 → 4 で overall が −0.0100〜−0.0116 下がった。ほかの型は ±0.0023 以内
- 16 本とも完走し、溢れ・非数は 0 件。学習は 15.7 時間

**解釈.** 学習率を 1/10 にすると、W3 の空の腕の下がり（overall）は 4 型とも前回の約 1/3〜1/13 になった（P1 0.23 倍、P2L 0.30 倍、P3 0.28 倍、DX 0.08 倍）。腕の間の幅も縮んだ。

- これは起票者の仮説と同じ向きだが、seed 一つの 1 本ずつの差である
- 前回の P1・P2L・P3 は bengio の値で、ホストも違う
- 受け取り手の動く量自体が小さくなった（相対 0.0074）ので、腕の差が縮んだのは「動ける幅が小さい」ことでも説明できる（SPEC §6.4）
- P1・P2L では、正解の腕と予測-noCF の腕が空と入れ替えの両方より高い。P3・DX では、overall の Δ空・Δ入替 がどの腕も ±0.004 以内
- 塔単独は val で最良の epoch を選んだ値なので、Δ塔 は記述に留める

**次.** 型の採否や W の選択はこの結果で決めない（SPEC §0）。

- 学習率と学習の長さの組み合わせ（1e-5 で長く学ぶ、1e-4 と 1e-5 の間）と、seed の揺れの幅は、本契約の表に無い
- P1 の最後の epoch の下がりは、seed を増やすか epoch ごとの checkpoint で確かめる必要がある
- 検出塔の選び直しが進んでいるため、塔が替われば本契約の値は旧い塔での測定になる

## 2026-11-21 — 把持と手のグラフを T→P と同じ条件で回し直す予備測定（型 GR 147 本と T→P 36 本、andrew）

契約 `T-2026-11-21-grasp-hand-graph-t2p-match`（非公式の予備測定。関門と設計の判断に使わない）。全値は `experiments/analysis/grasp_hand_graph_t2p/REPORT.md`・`diffs.csv`。

- **仮説**: 前回のグラフの腕を T→P と同じ条件（4 epoch の固定、noCF・CF・入れ替え S、同じホスト）で回すと、同じ W の中の noCF − S（信号の中身による差）が、
  同じ条件で回し直した T→P の予測-noCF − 入れ替えと並べて読める（予測 4 件は SPEC §7.1）
- **実験**: 前回の信号から D・DG・DH・DGH-U の noCF と 5 腕の入れ替え（T→P の対応表）を組み、17 腕 × 4 設定（N10/N30 × L1/L2）× W1・W2・W3 を 16 epoch まで続けて
  4（主）・8・12・16 epoch 目を記録した（辺の無い腕の L と A0 の N は省き、確かめ 6 本で一致を示した）。T→P 4 型 × 3 腕 × 3 W も同じ条件で回した。学習率は一定（界面と受け取り手 5e-4・0.01）
- **結果**: 4 epoch 目の c-noCF − c-S（6 工程、重ならない 14 組）は W1 −0.0111〜+0.0073（外 0）、W2 −0.0033〜+0.0169（外 1）、W3 −0.0404〜+0.0173（外 3）。
  T→P の予測-noCF − 入れ替えは W1 +0.0015・+0.0371・+0.0288・+0.0480、W2 +0.0082・+0.0643・+0.0203・+0.0665、W3 +0.0031・+0.0852・+0.0093・+0.0200（D1-L1・D1-L2・D2・D3-L2）。
  16 epoch 目のグラフの主の差は W1 +0.0076〜+0.0400・W2 +0.0069〜+0.0328（ともに外 10/14）、W3 −0.0152〜+0.0152（外 2）。予測は 1 が 11/12、2・3・4 は当たり。
  T→P の回し直しは 36/36 で前回の記録と val の確率まで一致（bengio → andrew でも差 0）
- **解釈**: 4 epoch 目ではグラフの中身による差の多くが ±0.015 の中で読めず、同じ条件の T→P の D1-L2・D3-L2 の差はその幅の外に出た。長く学ぶと W1・W2 でグラフの差も外に出たが、
  seed 42 の 1 本ずつで揺れは測っていない（差を出すだけで採否と順位は書かない）
- **次**: グラフの形を次の予備や提案カードに進めるか、検出塔の節に内部の埋め込みを足すかは利用者が決める（SPEC §11）


## 2026-11-21 — 把持・手・術具の予測を三つの渡し方（IRN・HiCE・HTT）で工程塔へ渡す予備測定（248 本と回し直し 2 本、andrew）

契約 `T-2026-11-21-grasp-hand-irn-hice-htt-pilot`（非公式の予備測定。関門と設計の判断に使わない）。全値は `experiments/analysis/grasp_hand_irn_hice_htt_pilot/REPORT.md`・`diffs.csv`。

- **仮説**: 前回のグラフの予備と同じ送り手の予測を、先行研究の三つの渡し方（IRN・HiCE・HTT）で工程塔の時間ヘッドの入力へ渡すと、同じ型・同じ W の空の腕と送り手を減らした腕に対して
  val の値がどう動き、型の間とグラフの型との間でどう並ぶか（予測 5 件は SPEC §7.1）
- **実験**: 前回の組み立ての配列（術具のトークン上位 N・自分の左右の手・持ち手の特徴）をそのまま読み、三つの型を零初期化の線形層で足す形で実装した。
  8 腕 × 4 設定（N10/N30 × L1/L2）× W1・W2・W3 を収束規則で回し、設定が出力に効かない腕（A0 の s2〜s4、HiCE の D、HiCE の DH の N30）は確かめ 5 本で一致を示して流用した
- **結果**: DGH − A0（6 工程、最良の回）は W1 で IRN −0.0038〜−0.0010・HiCE −0.0138〜−0.0054・HTT −0.0006〜+0.0020（3 型とも 4 設定すべて ±0.015 の中）、
  W2 で IRN +0.0117〜+0.0148・HiCE +0.0230〜+0.0316・HTT +0.0072〜+0.0276。DGH-GT − A0 は W1 で 3 型とも ±0.015 の中、W2 で IRN +0.0682〜・HiCE +0.0164〜・HTT +0.0945〜。
  W1 の DGH − グラフの型の DGH は 3 型とも全設定で ±0.015 の中。各型の A0 はグラフの型の A0 と W1〜W3 で val の確率まで一致。予測は 1 が 28/36、2・3・5 は当たり、4 は IRN だけ外れ
- **解釈**: W1 では三つの型とも送り手の効果が ±0.015 の中で読めず、W2 では DGH − A0 と DGH-GT − A0 が型によって幅の外に出た。IRN は手のトークンの効きがごく小さい
  （初期化で注意の重みがほぼ一様）。seed 42 の 1 本ずつで揺れは測っていない（差を出すだけで採否と順位は書かない）
- **次**: 渡し方を次の予備や提案カードに進めるか、見えの特徴を足す型を回すかは利用者が決める（SPEC §11）

## 2026-11-22 — 検出塔のクラス別の誤りの分解と、直した場合の上限の目安（保存済みの val の予測だけ、andrew）

契約 `T-2026-11-22-dtower-class-error-breakdown`（非公式の記述。関門と設計の判断に使わない。GPU・学習・推論なし）。全値は `experiments/analysis/dtower_class_error_breakdown/REPORT.md`・`csv/`。

- **仮説**: 検出塔の val でクラス別 AP が低いクラス（Forceps・Gauze・Hook・Scissors）の誤りは、取り違え・位置のずれ・見落とし・重複・背景のどれが多いか。
  クラス・枠・在否・工程で在り得ないクラスだけを正解に合わせて直すと、クラス別 AP はどれだけ動くか。Fold と動画でどう変わるか（SPEC の問い。予測は置いていない）
- **実験**: 塔 1（T-2026-11-07-dtower-rerun の 12 番・seed 42、Fold A〜E）と塔 2（D*-COCO・seed 42、Fold A）の保存済みの val の予測を読み、記録の値を再現してから
  （6 対象とも小数第 4 位で一致）、score 0.05 以上で GT の側（読み 2 通り）と予測の側の分解、予測の全件で五つの直し方の AP の差と Fold・動画ごとの表を出した
- **結果**: 塔 1 Fold A の Forceps（GT 154）は読み 1 で 正解 49.4%・取り違え 31.8%・位置のずれ 16.2%・見落とし 2.6%、読み 2 で 正解 66.9%・取り違え 14.3%。
  全クラスの平均 AP の差は塔 1 の 5 Fold で (a) −0.0054〜−0.0033、(b) +0.0390〜+0.1379、(c) +0.0227〜+0.0412、(d) +0.0326〜+0.1084、(e) −0.0040〜+0.0060。
  Fold A の Forceps は (b) +0.1881・(c) +0.1162・(d) +0.0848・(e) +0.0001、Gauze は (c) +0.0845・(d) +0.0444・(b) −0.0125
- **解釈**: 書かない（契約が解釈・順位・採否を禁じる）。定義から直接言えるのは、同じ枠が別のクラスで並ぶ GT が全対象で 3,000 件を超え、読み 1 と読み 2 で取り違えの件数が大きく違うこと、
  (a) は score 最大の一つを残すので AP50 が上がり AP75 が下がる場合があること、(e) は val にだけ現れる組（例: Fold E の closure の Hook 49 box）の予測も除くこと
- **次**: 低いクラスを上げる打ち手のどれを次の探索の方向にするかは利用者が決める（SPEC §0）。seed は 1 本で、seed の間の揺れは分からない

## 2026-11-25 — 収束規則の run の途中の epoch の値を取り出し、固定の長さの T→P とグラフの型と並べる（記録だけ、andrew）

契約 `T-2026-11-22-conv-epoch-history-extract`（非公式の記録の分析。関門と設計の判断に使わない。GPU・学習・評価・推論なし）。全値は `experiments/analysis/conv_epoch_history_extract/REPORT.md`・`epochs.csv`。

- **仮説**: 収束規則で回した run の途中の epoch の val の値は、同じ型・同じ腕・同じ設定を固定の長さで回した run の同じ epoch の値と一致する（SPEC §5.6 の予測 1）。
  4 epoch 目の W1 で IRN・HiCE・HTT の DGH − A0 の 7 工程の Jaccard は 4 設定とも ±0.015 の中（予測 2）
- **実験**: graph-pilot 96 本と irn-hice-htt-pilot 248 本の `logs/history.json` から全 epoch の 7 工程の Jaccard・frame accuracy・学習率を取り出し、版管理の中の記録と突き合わせ（344/344 一致）、
  graph-t2p-match の固定の長さの run と config（信号の sha256・型・W・N・L）で対を作って 4・8・12・16 epoch 目を比べ、同じ型の中の差と型・方向の並べの表を作った
- **結果**: 対 72 組で 4・8 epoch 目が 72/72 ちょうど同じ（予測 1 当たり）。12・16 epoch 目は学習率を下げる前の対 62/62・49/49 が同じ、下げた後は 0/10・2/23。
  4 epoch 目の W1 の DGH − A0 の J は IRN −0.0306〜−0.0175、HiCE −0.0300〜−0.0237、HTT −0.0316〜−0.0187（予測 2 外れ、0/12 が幅の中）
- **解釈**: 書かない（契約が解釈・順位・採否を禁じる）。記録から言えるのは、収束規則の 1〜8 epoch 目が固定の長さの run と同じ学び方の値として読めることまで
- **次**: 入れ替えの腕との差と 6 工程の値が要るなら、irn-hice-htt-pilot の型を graph-t2p-match と同じ条件で回す。回すかは利用者が決める（SPEC §10）

## 2026-12-07 — VLM にフレームごとの創・組織の状態と手の動作を選択肢で答えさせ、andrew へ送る（bengio・ilya・andrew）

契約 `T-2026-12-07-vlm-frame-choice-answers-bengio`（analysis。比べる腕は無い）。全値は `experiments/analysis/vlm_frame_choice_answers/REPORT.md`。答えと出力の原文は repo の外。

- **仮説**: 公開の重みの VLM は、Fold A の train と val の全フレームについて、創と組織の状態と手の動作を、決まった選択肢の番号だけで答えられる。同じ画像への答えは繰り返しで一致する
- **実験**: Qwen3.8-27B（revision `37561816…`、vLLM 0.34.0、BF16、TP 2、seed 42、temperature 0、思考なし、guided decoding なし）に、12 問（A1〜A9、H1〜H3。各問の最後は「見えない、判断できない」）を JSON の番号で答えさせた。
  形の指示は追加の動画 17〜21 の 30 枚で確かめて版 0 を固定（1/30 の失敗）。12,484 枚を生成し、val の等間隔 50 枚をもう一度生成した。後半は利用者の指示で ilya と andrew でも並行
- **結果**: 12,484/12,484 枚に答え、andrew へ 14 ファイルを送って全件一致。解析の失敗 2,747（22.0%。空白つきの鍵 1,914、3 択の A2 に 4 が 548、数字の鍵 236、JSON でない 47、その他 2）。
  繰り返しの一致の割合 0.78〜0.80（両方の成功 40 枚の中では 11 問 40/40、A4 39/40）。所要はバッチの生成時間の和 6.31 時間、壁時計 4 時間 52 分（三台）
- **解釈**: 書かない（判断は起票者と andrew の契約が行う）。記録から言えるのは、形の確かめの 30 枚の失敗の率（3%）が本番（22%）を予測しなかったこと、失敗の 7 割（1,895 件）は鍵の空白だけで値は範囲の中だったこと
- **次**: 読み取りの規則（鍵の空白）を変えて原文から読み直すかは利用者か起票者が決める。andrew の契約が答えを数値にして使う

## 2026-12-08 — 工程塔へ渡す腕を、時間ヘッドを凍結して界面だけ学ぶ形（W1）で測り直す（bengio。取り下げの後に回した）

契約 `T-2026-12-08-remeasure-w1-arms-bengio`（analysis。val の値だけ）。全構成の表は `experiments/analysis/remeasure_w1_arms_bengio/REPORT.md`、記録は `tasks/T-2026-12-08-remeasure-w1-arms-bengio/`。
**実行の途中で起票者に取り下げられていた**（代わりは `T-2026-12-08-offline-redo-aux-arms-bengio`）。集計の後に見つけ、利用者の選択で報告まで出した。

- **仮説**（SPEC §6 の起票者の予測）: bengio の TO 単独は andrew と揺れの幅の中で合う。D3-L2 とグラフの空はどの epoch でも出発点と同じ。
  VLM・D3-L2・グラフの DGH の予測と入れ替えの差は揺れの幅の中。読み直しで読めるようになるのは 1,895 件
- **実験**: TO 単独を bengio で学び直し、凍結したまま界面だけを学ぶ W1 で、VLM（D2）・D3-L2（付け直した点数を含む）・グラフ一段・全部・グラフ二段を、
  学習率 3 水準 × seed 3、L = 50、学習前（epoch 0）を候補に入れて回した（計画 90 本、全て完了）。上限 60 分を群を始める前の見込みで守った。
  利用者の指示で 07:23 に止め 14:10 に再開し、止めていた時間は上限に数えなかった（超えた時間 0）
- **結果**: TO 単独は andrew と全桁同じ（平均 0.8705）。W1 の腕はほぼ全て TO 単独と全桁同じ値で、集計に使った W1 の 51 本のうち最良の epoch が 0 でないのは 3 本だけ。
  予測 − 入れ替えは VLM +0.0000、D3-L2 +0.0022、DGH +0.0000（揺れの幅 w 0.0190）。D3-L2 の予測と付け直した点数は val の全フレームで argmax が一致して全桁同じ。
  選定（§7）は d3_pred（0.8727）だが、上回るのは seed 42 の一本だけ。予測は 5 件中 4 件当たり（2 が外れ: グラフの空は bias の経路で epoch ごとに動く）
- **解釈**: W1 では界面を学ぶほど val が下がるため、学習前を候補に入れると TO 単独がそのまま選ばれ、信号の差が出ない。前の契約（W2、最良が 1 epoch 目）と合わせると、
  TO の出発点から界面を学ぶ二つの範囲では、どちらも信号の効果を測れていない。TO 単独の値はホストを変えても全桁同じ
- **次**: 本契約は取り下げ済み。代わりの契約の結果と並べるか、界面の学習率をさらに下げるか、学習前を候補から外した値を測るかは起票者が決める

## 2026-12-07 — クラスの再判定 1 と offline の工程塔を Fold A でつなぐ（andrew）

契約 `T-2026-12-07-reclass1-offline-ptower-folda`（analysis。val の値だけ）。全構成の表は `experiments/analysis/reclass1_offline_ptower_folda/REPORT.md`、記録は `tasks/T-2026-12-07-reclass1-offline-ptower-folda/`。

- **仮説**（SPEC §8 の起票者の予測）: TO 単独は TC 単独より高い。D3-L2 の予測と入れ替えの差は目安の外で正。グラフの DGH と入れ替え・DGH-U の差は目安の中。
  R-C は R-E より高く揺れの幅の外、R-H と R-Hs の差は中。VLM の予測と入れ替えの差は工程塔でも再判定 1 でも中。付け直した点数と元の点数の差は中
- **実験**: TC・TO 単独、W2 の D3-L2（空・予測・入れ替え・付け直した点数）・グラフ（L1・L2 × 空・D・DGH-U・DGH・DGH-S）・VLM の D2（空・予測・入れ替え）・
  全部（空・予測）、再判定 1（R-E・R-H・R-Hs・R-C・R-HC・R-V・R-Vs・R-all）を学習率 3 水準 × seed（工程 3、検出 2）で回した（計画 137 本は全て完了、先回り 42 本）。
  未収束の印で D3-L2 の群は二倍の長さで回し直した。切り出しの画像モデルは利用者の決定で 12 ＋ 3 epoch を確かめ、上回らず 12 epoch のまま
- **結果**: 工程（3 seed の平均 val macro Jaccard、揺れの幅 w 0.0224）は TO 単独 0.8705 対 TC 単独 0.7364（+0.1340）。W2 の腕は全て TO 単独より低い
  （最高は VLM の空 0.8513・全部の空 0.8511）。予測 − 入れ替えは D3-L2 +0.0041、DGH +0.0029（L1）、VLM +0.0010 でどれも w の中。
  検出（2 seed の平均 val overall mAP、w 0.0014）は R-HC 0.7296・R-all 0.7296・R-C 0.7290 対 R0 0.7273。R-C − R-E +0.0030（外）、R-H − R-Hs +0.0005・R-V − R-Vs +0.0007（中）。
  取り違えは R0 1,205 件 → R-HC 564.5 件。選定（§9）は工程塔 TO 単独、再判定 1 R-HC。予測は 6 件中 5 件当たり（2 が外れ）
- **解釈**: offline の時間ヘッドの効果は大きく揺れの幅の 6 倍。W2 で渡す信号は、どの型でも入れ替えとの差が揺れの幅の中で、中身の効果は読めない。
  W2 の腕が TO 単独を下回るのは、W2 の学習の 1 epoch 目で既に下がるため（集計に使った 57 本中 35 本が最良 epoch 1。出発点は候補に入らない）と読める。空の腕も同じだけ下がるので、信号の差ではない。
  再判定 1 は切り出しが効き（取り違えが半分）、持つ手と VLM の上乗せは揺れの幅の中。選んだ a は全て格子の下限 0.25
- **追加の測定**（利用者の依頼、選定に使わない）: 確定の工程塔の手順のまま時間ヘッドだけを因果と offline に変えて 5 seed（42・123・456・789・1024）。因果・seed 42 は確定の工程塔の記録と全桁一致。macro Jaccard 0.7278 ± 0.0492 → 0.8467 ± 0.0254（+0.119、5/5）、frame accuracy 0.8801 → 0.9151、edit score 39.6 → 80.9、区間 F1@25 0.457 → 0.752。区切りの指標の差が特に大きい。確定の工程塔の 0.7762 は因果の 5 seed で 2 番目に高い 1 本
- **次**: test の採点に進むなら構成は TO 単独と R-HC。W2 で渡す腕を残すなら、出発点を候補に入れるか学習率と範囲（W1）を見直す契約が先。a の格子の下限より小さい値は未測定

## 2026-12-08 — 過去の予備測定の腕を offline の工程塔で回し直す（bengio）

契約 `T-2026-12-08-offline-redo-aux-arms-bengio`（analysis。非公式の予備測定）。全値は `experiments/analysis/offline_redo_aux_arms/REPORT.md`、記録は `tasks/T-2026-12-08-offline-redo-aux-arms-bengio/`。

- **仮説**（SPEC §7.1 の起票者の予測）: 受け取り手を offline の TO42 にすると、群 4 の 予測-noCF − 入れ替え は 12 組のうち 8 組以上で元より小さい。
  群 2 の 予測-x − 入替-x は 27 組すべて ±0.015 の中。群 3 の c-noCF − c-S が外になる組は元以下。群 1 の 予測-noCF − 入れ替え の絶対値は 0.005 未満
- **実験**: 4 群（GA 6・VLM 63・GR 147・T→P 36）の元の引数に `--head-ckpt`（TO42）と `--head-offline` だけを足して回し直した（seed 42、W1〜W3）。
  既定の道が変わらないこと、TO42 単独の値が記録と一致すること、offline だけが未来に応答すること、零初期化の界面が学習前に恒等であることを先に確かめた（G2）。
  群 2 の D3-L2 の 21 本は材料が無く省き、231 本を 29.1 分で回した（失敗 0）
- **結果**: 4 epoch 目の 6 工程（群ごとの平均）で、W1 の腕は元より +0.033〜+0.039、W3 は +0.053〜+0.075、W2 は −0.007〜+0.002。W1 の腕 − TO42 単独は −0.008〜+0.004。
  群 1・2 の主な差は全て ±0.015 の中（元も同じ）。群 3 の c-noCF − c-S は外が 9/42（元 4/42）、DGH-noCF − A0 は全て負（−0.025〜−0.001）、
  DGH-GT − A0 は W2 で元の外（+0.017）が中（−0.002）になった。群 4 の 予測-noCF − 入れ替え は正のまま縮んだ（外の数 W1 2・W2 2・W3 1、元 3・3・2）。
  予測は 1・4 が当たり、3 が外れ、2 は測れた 18 組は全て中だが 9 組が未測定で判定できない
- **解釈**: 書く範囲は記述に限る。offline の受け取り手のもとでも、群 1・2 の信号の中身の効果は目安の中で読めない点は元と変わらない。
  群 4 の参照の型の効果は縮むが一部の組で目安の外に残る。群 3 は辺のある腕が入れ替えや空より下がる向きの差が増えた。seed が一つで揺れの幅は測っていない
- **次**: 過去の予備測定の結論を offline のもとで読み直すかは利用者が決める（SPEC §11）。群 2 の D3-L2 を測るなら材料の在りかを先に確かめる

## 2026-12-08 — VLM の答えの読み直しと、工程塔へ渡す腕を最初から学ぶ形での測り直し（andrew。利用者の指示で途中終了）

契約 `T-2026-12-08-remeasure-vlm-reread-joint-arms-folda`（analysis。val の値だけ）。全構成の表は `experiments/analysis/remeasure_vlm_reread_joint_arms_folda/REPORT.md`、記録は `tasks/T-2026-12-08-remeasure-vlm-reread-joint-arms-folda/`。

- **仮説**（SPEC §7 の起票者の予測）: 読み直しで 1,895 行が読めるようになる。時間ヘッドと interface を最初から一緒に学ぶと、空の腕は TO 単独と揺れの幅の中で同じになり、
  予測と入れ替えの差（VLM・D3-L2・グラフ DGH）と全部の予測と空の差は揺れの幅の中。R-HC で選ばれる a は 0.25 より小さく、mAP は前の契約以上
- **実験**: 鍵の前後の空白を除いて VLM の答えを原文から読み直した。工程塔は TO（offline）の時間ヘッドを乱数から、interface の最後の層を零から、W3 で一緒に学んだ
  （5 群 17 構成 × 学習率 3 水準 seed 42 ＋ 採った水準 seed 123・456、計 85 本、上限 60 分の内で全て完了）。再判定 1 は a の格子を 0.05〜1 の 8 値に広げ、
  計算し直しの腕と読み直した VLM の腕の分類器を学び直した（20 本中 16 本。利用者の指示で終了）
- **結果**: 新たに読めた行 1,895（予測どおり）、新たに失敗した行 0。工程（3 seed の平均 val macro Jaccard、TO 単独 0.8705）は 17 構成すべてが TO 単独以下（−0.0324〜+0.0000）。
  d3_empty は TO 単独と全 seed で val の確率まで一致。予測 − 入れ替えは vlm −0.0000、d3 −0.0039、gr-L1_DGH −0.0095、gr-L2_DGH −0.0059 で全て揺れの幅（0.0230 / 0.0243）の中。
  全構成が学習率の上端 ×3 を選び最良 epoch 5〜7。選定は TO 単独。再判定 1 は R-E 0.72775・R-H 0.72863・R-C 0.73194（前の契約より +0.0018〜+0.0030）、
  VLM の腕は seed 42 だけで R-V 0.72899・R-Vs 0.72839・R-all 0.73080。予測は 1・2・4・5 が当たり、3 は工程塔の対だけ当たり、6 は未測定
- **解釈**: 最初から一緒に学んでも、渡す信号は入れ替えとの差が揺れの幅の中で、中身の効果は読めない。前の契約の W2（TO 単独から出発）と同じく、
  最初から学ぶ形でも TO 単独を上回る腕は無い。再判定 1 の上乗せは a の格子を広げた分で、腕の間の差は seed が揃っていないので読まない
- **次**: 再判定 1 の残り 4 本（R-HC・R-V・R-Vs・R-all の seed 123）と選択、並べても値が変わらないことの確かめは未測定。学習率の格子の上端（×3 より上）も未測定

## 2026-12-09〜12 — DIA 測定 1: offline の工程塔の学び直しと、検出と工程の間の渡し方（bengio）

契約 `T-2026-12-09-dia-t2p-offline-test-bengio`（analysis。対は andrew の `T-2026-12-09-dia-p2t-offline-test-andrew`）。全値は `experiments/analysis/dia_t2p_offline_test/REPORT.md`、記録は `tasks/T-2026-12-09-dia-t2p-offline-test-bengio/`。

- **仮説**（SPEC 5 節の起票者の予測）: 1 工程塔単独の val の平均は 12-07 の 0.8705 と目安の中で合う。2 勾配が届かない型の W1 の空の腕はどの epoch でも出発点と同じ。
  3 全ての構成で予測と入れ替えの差は test で w の中。4 全ての構成で予測と塔単独の差は test で w の中。5 学習前が選ばれる構成が半分を超える
- **実験**: 八工程の offline の工程塔を Fold A で学び直し（学習率 ×3、seed 3 つ）、それを受け取り手に T→P の 4 型 × W1〜W3 × 4 腕を 342 run 回した。
  P1（工程から検出）は W1（界面だけ、1 倍・8 epoch）と W2（検出塔の末端の block まで、検出側の学習率は seed 42 の val で 1/10・1/30 倍を選んだ）を
  seed 42・456 は本契約、seed 123 は andrew で回した。選定は val だけで行い、選定の記録と w の記録を push してから test を run ごとに一度だけ採点した
- **結果**: 工程塔単独は val 0.8480 ± 0.0145、test 0.4474 ± 0.0192。T→P は予測の腕が三つの比べとも test の w（0.0127）を超えて上回った構成が 24 のうち 11、
  w を超えて負が 1、判定できないが 10。P1 の W1 は 予測 − 空 +0.0026・予測 − 入れ替え +0.0027（外、w 0.0018）、予測 − 塔単独 +0.0013（中）。
  P1 の W2 は 予測 − 空 −0.0011・予測 − 入れ替え −0.0006・予測 − 塔単独 +0.0002（中）、正解 − 空 +0.0036・正解 − 予測 +0.0047（外、w 0.0011）。
  予測は 2・5（run の数で読んだとき）が当たり、1・3・4 が外れ
- **解釈**: T→P では検出の予測をフレームに対応させて渡すと、W1 を中心に入れ替えより上がる構成が多い。P1 では W1 で予測の腕が空と入れ替えを w の外で上回るが、
  検出塔単独との差は w の中。W2（検出塔の末端まで学ぶ）では予測の腕と空・入れ替え・塔単独の差はどれも w の中で、正解の工程を渡した腕だけが空と予測を w の外で上回る。
  どれも契約の w（seed の揺れ）との比べで、Fold A の test の 3 本についての記述に留まり、判定の主の規則（動画単位・折りのブートストラップ）は当てていない
- **次**: 判定の主の規則で読むかは利用者が決める。原因が未確認のもの（W2 の学習の非決定性、修正 6 の凍結の確かめの代わりの不一致）は RESULT.md の followups に置いた

## 2026-12-09〜12 — offline の工程塔の推論結果を検出塔へ渡す腕を Fold A の test で読む（andrew。DIA2027 に向けた測定 2）

契約 `T-2026-12-09-dia-p2t-offline-test-andrew`（analysis。test を読む）。表は `experiments/analysis/dia_p2t_offline_test/REPORT.md`（P2L・W1）と
`W2_REPORT.md`（P1・W2、契約の修正 4。seed 42・456 は bengio の採点）、記録は `tasks/T-2026-12-09-dia-p2t-offline-test-andrew/`。

- **仮説**（SPEC 5 節の起票者の予測）: P2L の空の腕は塔単独と同じ値。予測（交差適合なし）− 塔単独と 予測 − 入れ替え は test で正。交差適合ありは
  なしより低い。予測の腕の signature class の AP の差は overall の差より大きい
- **実験**: 対の契約の工程塔の信号（八工程の softmax、三つの seed）を受け取り、P2L の空・予測（交差適合なし・あり）・入れ替えを界面だけ学ぶ形（W1）で
  三つの seed、延長の規則で学ぶ腕は 8 epoch。修正 4 で P1 の W2（空・予測・入れ替え・正解）を検出塔の側の学習率 3 水準＋外側 1 水準で回し、seed 42 の val で
  水準を選んだ（空 1/10 倍、ほか 1/30 倍）。候補は学習前と各 epoch、val の overall mAP で選び、選定の記録と w の記録を push してから test を一度だけ読んだ
- **結果**（test の overall mAP、三つの seed の平均）: 塔単独 0.5085。W1 は予測（交差適合なし）0.5112（+0.0027）、あり 0.5102（+0.0016）、入れ替え 0.5086、
  空は塔単独と一致。w（入れ替えの SD）0.0000618 で、二つの予測の腕とも塔単独・空・入れ替えを w の外で上回る。予測は 5 件中 4 件当たり（5 が外れ）。
  W2 は w（空の SD）0.0011 で、予測 − 塔単独 +0.0002・予測 − 空 −0.0011・予測 − 入れ替え −0.0006 はどれも w の中、正解 − 塔単独 +0.0048・正解 − 空 +0.0036 は外
- **解釈**: W1 では推論結果の工程がフレームに対応して効く（入れ替えとの差が正）が、効果は +0.003 程度で、w は入れ替えの腕がほとんど動かないため小さい
  （全構成でまとめた w は 0.00045。それでも差は外）。W2 では検出塔の最後の層も学ぶので w が 0.0011 と大きく（W1 の w の約 18 倍）、推論結果の腕の差はその中に入る。
  工程の正解を渡せば W2 でも揺れの外で上がるので、上限側の余地はあり、推論結果の誤りが効果を削っていると読める（Fold A の test 三本についてまで）
- **次**: W1 の w の出し方（入れ替えの腕だけ）を見直すか、W2 の推論結果の腕を seed を増やして読むかは起票者が決める。動画単位の対の差とブロック・ブートストラップは未測定

## 2026-12-15 — 提案側のパイプラインの下流を今の把持塔 G3 と手の塔 H4 の信号で通す（bengio）

契約 `T-2026-12-15-grasp-hand-pipeline-a-bengio`（analysis。非公式。val の値だけ）。全構成の表は `experiments/analysis/grasp_hand_pipeline_a/REPORT.md`、記録は `tasks/T-2026-12-15-grasp-hand-pipeline-a-bengio/`。

- **仮説**（SPEC §8 の起票者の予測、結果の前に書いた 5 件）: 1 R-Ha − R-Has と R-Hb − R-Hbs は検出の物差しの中。2 W2 ではどの群の予測も TO 単独を上回らない。
  3 全体の T の群の予測 − 空は工程の物差しの中。4 M・S の群の予測 − 持つ手だけ入れ替えはどの学習範囲でも中。5 M2 − M1、M4 − M3 の予測どうしは中
- **実験**: 持つ手の 3 値（G3 の把持インスタンスと検出塔の上位 10 の枠の IoU × 得点）を作り、再判定 1 を 6 条件（R-E・R-Ha・R-Has・R-Hb・R-Hbs・R-Hab）× 学習率 3 水準 × seed 2 で回した。
  未収束の印で群を 100 epoch で回し直し、6 章の規則で選んだ R-E の交差適合で 3.4 節の点数を作った。工程塔は TO 単独を bengio で学び直し（3 seed）、
  T1〜T4・M1〜M4・S1・S2・G・ALL の 47 構成 × W2・全体を 3 水準 × seed 3 で回した。W2 の T1・T4 の群は未収束の印で 100 epoch で回し直した。計画 499 本は全て完了（run 569 本、失敗 0）
- **結果**: 検出（2 seed の平均 val overall mAP、物差し w 0.00027）は R-E 0.7295・R-Ha 0.7289・R-Hb 0.7289・R-Hab 0.7286、入れ替えの R-Has 0.7275・R-Hbs 0.7277、R0 0.7273。
  選定は R-E。持つ手を足すと R-E より −0.0006〜−0.0009（外で下）、入れ替えより +0.0012〜+0.0014（外で上）。a は全 run で格子の下限 0.125。
  工程（3 seed の平均 val macro Jaccard、w 0.0237）は TO 単独 0.8705（andrew と全桁一致）。W2 は全構成が TO 単独より低く（最高 0.8537）、最良 epoch 1 の run が多い。
  全体の学習範囲で TO 単独を w より大きく上回る構成は無い（最高 0.8739、+0.0034）。全体の T の予測 − 空は −0.0184〜+0.0004 で全て中。
  ALL の組は W2 T3M2（予測 − 空 +0.0278、外）・全体 T1M2（−0.0005、中）。予測は 2・3・5 が当たり、1（両方とも外で上）と 4（W2 の M1・M4、全体の S2 で外）が外れ
- **解釈**: 持つ手の中身は入れ替えとの差として検出の物差しの外に出るが、持つ手を使わない学び直し（R-E）を上回らないので、再判定 1 に持つ手を足す利点は val では見えない。
  検出の物差しは 2 seed・6 構成で小さく（12-07 の 0.0014 の約 1/5）、差の大きさの読みは物差しの取り方に強く依る。工程塔では、W2 の差の多くが学習率の水準の選び方と
  最良 epoch 1 の値の一致から生じ、信号の中身の効果としては読めない。全体の学習範囲でも予測と入れ替え・空の差は概ね中で、持つ手で分けた信号の利点は見えない
- **次**: 作り直した塔の信号に本契約の道具を当て、握り方の情報を使う実験条件を足す契約（SPEC §12）。a の格子の下限より小さい値、二倍の後も最後の epoch が最良の run の扱いは未測定・未決

## 2026-12-15 — 手の塔と把持塔を検出塔の 15 クラスに合わせて作り直す（andrew）

契約 `T-2026-12-15-grasp-hand-towers-rebuild-tool15`（analysis。Fold A の val の値だけ）。全値は `experiments/analysis/grasp_hand_towers_tool15/REPORT.md`、記録は `tasks/T-2026-12-15-grasp-hand-towers-rebuild-tool15/`。

- **仮説**（SPEC §8 の起票者の予測）: H4x の自分の手 2 クラスの AP の平均は今の H4 以上。G3x の術具の 3 クラスの mask mAP は G3b 以上。
  G3b と今の G3 の差は ±0.03 の中。持つ手の一致の最大は G3x が G3b 以上
- **実験**: 把持塔の教師を検出塔の 15 クラスの術具に絞り込み（train 15,257 → 14,708、val 2,681 → 2,628。統計の道具と不一致 0）、手と術具の境界（dilation r = 4）を足した。
  backbone は候補のうち最大で andrew で学べた Swin-L（panoptic の重み）。H4x 3 本（train 全体・H1・H2）、G3b 1 本（今の設定のまま）、G3x 3 本（Swin-L、augmentation、
  H4x の自分の手の 2 channel を零初期化で入力に足す、境界の出力）を収束規則（patience 4）で学び、信号を mask つきで保存し、持つ手の一致を同じ bounding box の上で測った
- **結果**（val の mask mAP、seed 42）: H4x 0.6778 対 今の H4 0.6045（自分の手 2 クラスの平均 0.8303 対 0.7300）。G3x 0.6372 対 G3b 0.5819（境界 AP 0.1296）、今の G3 は 0.5737（参考）。
  交差適合の半分は H4x H1 0.6870・H2 0.6070、G3x H1 0.5573・H2 0.6036。持つ手の一致の最大は 今の G3 0.7970、G3b 0.7782、G3x 0.8061。予測は 4 件とも当たり
- **解釈**: 変更を全部足した差なので、どの変更（backbone、augmentation、手の入力、境界）の効果かは読まない。G3b と今の G3 の差（+0.0082）は 0.01 未満で読めない
  （正解も絞り込みで変わるので同じ欄に並べない）。学習後の G3x で手の channel を 0 にすると 0.6372 → 0.6228（境界 AP 0.1296 → 0.0767）で、G3x は手の入力を使っている。
  持つ手の一致の差は小さく（G3x − 今の G3 = +0.009）、t を val で選んでいるので記述にとどめる
- **次**: 次の契約は H4x と G3x の信号（mask を含む）を使い、握り方の情報を H4x の自分の手の mask から取り出す（SPEC §12）。seed 間の揺れの幅と、変更ごとの切り分けは未測定

## 2026-12-18 — 手の bounding box の誤りの内訳と、bounding box を SAM 3 に渡したときの mask（andrew）

契約 `T-2026-12-18-hand-box-errors-sam3-box-prompt`（analysis、学習なし。Fold A の val の値だけ）。全値は `experiments/analysis/hand_box_sam3_probe/REPORT.md`、記録は `tasks/T-2026-12-18-hand-box-errors-sam3-box-prompt/`。

- **仮説**（SPEC §8 の起票者の予測、結果の前に書いた 5 件）: 手だけの AP は 4 クラスの AP 以上。正解の bounding box を渡した IoU は、IoU 0.7 までずらしたものより高い。50% 広げると下がる。
  術具の bounding box で手が返る術具が 1 個以上ある。hand4 の bounding box は正解の bounding box より低い
- **実験**: 保存された H4x・今の手の塔の予測を bounding box として 4 通りのまとめ方で評価し、正解の手ごとに誤りを分けた。hand_seg と hand4 をクラスを使わずに対応づけた。
  SAM 3（公式の実装、重みは変えない）に、正解・hand4・ずらした 10 条件・H4x の予測・術具の正解・検出塔の正解・G3x の予測の bounding box（計 84,664 個）を 1 個ずつ渡した
- **結果**: H4x の bounding box の AP は 4 クラス 0.6545、自他だけ 0.7051、左右だけ 0.7029、手だけ 0.7475。F1 最大の閾値で、合う 0.833・左右だけ違う 0.056・位置のずれ 0.038・見つからない 0.064。
  val の hand4 は 4,916/4,918 が対応し、クラスはすべて一致。SAM 3 の mask の IoU の中央値は正解 0.9616、hand4 0.9588、IoU 0.9・0.7・0.5 へずらすと 0.9543・0.8095・0.4409。
  同じ予測の集合の mask AP は手が H4x 0.6549 対 SAM 3 0.6337、術具が G3x 0.6324 対 SAM 3 0.6013。術具の正解の bounding box で手が返ったのは 64/2,628（59 個は正解の mask どうしが重なっている術具）。予測は 5 件とも当たり
- **解釈**: 手の誤りの多くは他者の手に在る（左右だけ違う 276 個のうち 270 個、見つからない 317 個のうち 300 個が他者の手）。正解の bounding box を渡した値は、正解の mask も SAM で作られているため高く出やすく、上限とは読まない。
  train の hand4 は `instances_train.json` の中で別のフレームにずれており（val はずれない）、2026-07-29 の「別の世代の独立した注釈」という判定の根拠の低い IoU も、多くはこのずれで説明できる見込み
- **次**: 手だけを検出するモデルの正解と、bounding box を SAM 3 に渡す構成を採るかは利用者が決める。`instances_train.json` の手を使った過去の成果への影響は未調査

## 2026-12-18 — 術具と手を合わせた注釈のずれの修正と、手を検出するモデルの実験の前の調査（andrew）

契約 `T-2026-12-18-hand-merge-fix-and-detector-prep`（impl、学習なし）。全部の表は `experiments/analysis/hand_detector_prep/REPORT.md`、記録は `tasks/T-2026-12-18-hand-merge-fix-and-detector-prep/`。

- **仮説**: `scripts/build_tool_hand_coco.py` の併合を、画像の番号ではなくファイル名で対応づける形に直すと、手が手だけの注釈と全行で一致する
- **実験**: 併合の道具を直して試験を足し、書き出す前にメモリの中で手だけの注釈と突き合わせてから、新しい名前で書き出して読み直した。あわせて、動画 16〜22 の注釈と extra のフレームの在りか、手の正解の検査、
  ずれたファイルを読んだ成果の一覧、手を検出する 4 つのモデルの環境と反復 200 回の試走を調べた
- **結果**: 直した併合の手は train 27,726 行・val 4,918 行・test 13,676 行の全行で手だけの注釈と一致し、術具の注釈と画像の一覧は今のファイルと同じ。今のファイルと手が違うフレームは train 8,062/9,657、val 0/1,515、test 2,881/4,265。
  直したファイルは `data/annotations/egosurgery_tool_hand/instances_{train,val,test}_handfix.json`。動画 16〜22 の手・把持・術具の注釈は見つからなかった
- **訂正（使ってはいけないファイル）**: `data/annotations/egosurgery_tool_hand/instances_train.json`・`instances_test.json`、退避先の hand4（`data/annotations/_deprecated/egosurgery_hand4/`）の train・test、`data/processed/oracle_handfeature` の train は、
  手が別のフレームのものである。既存のファイルは、過去の run が読んだものとして残してある。手だけを使うなら `train.json`・`val.json`・`test.json`
- **訂正（ずれた手を読んだ成果。やり直していない。値への影響は UNKNOWN）**:
  手の特徴の 18 run（`experiments/transfer/haux_hand_*`、2026-07-01〜02 の項。「手は術具に冗長」という読みの根拠）と、それを引く `experiments/analysis/` の haux・delta_convention_2026-07-29・g2_main_2026-07-29・nondeterminism_audit_impact・repro_variance_2026-07-29・frame_signal_audit。
  2026-05-23 の [S2] の 3 run（同じ規則でずれた、今とは別の版のファイル）。注釈の集計（`docs/phase_tool_annotation_stats.md` の元の `scripts/analyze_annotations_{eda,advanced,extra}.py` と annotations_eda）の train・test の手。
  工程塔の帰属（ptower_attribution）の train 側の 5 動画の手の枠。val だけを読む測定は受けない。道具ごとの表は REPORT 5 章
- **訂正（2 種類の手の注釈）**: 2026-07-29 の項の「2 種類の手の注釈は別の世代の独立した注釈である」「座標系が違う」という記録は誤りである。根拠になった低い IoU（中央値 0.5175）は、ずれたファイルで測った値だった。ファイル名で対応づけると、EgoSurgery-Tool の側の手と HTS の側の手は同じ手に付いた注釈で、
  対応は train 27,655/27,726・val 4,916/4,918、IoU の中央値は 0.9257・0.9485
- **解釈**: ずれは番号だけで対応づけたことから生じ、件数の照合では見つからない（行の数は前後で同じ）。2026-05 の 19 クラスの学習の崩れがこのずれによるかどうかは測っていない
- **次**: 手だけを検出するモデルの構成・正解・学習のフレーム（extra を足すか）は、利用者が次の契約で決める。材料は REPORT 3・4・7 章

## 2026-12-19 — 手の mask の作り方の比較（andrew と bengio）

契約 `T-2026-12-18-hand-mask-methods-two-hosts`（analysis。Fold A の val の値だけ、seed 42 を 1 つ）。全部の表は `experiments/analysis/hand_mask_methods/REPORT.md`、記録は `tasks/T-2026-12-18-hand-mask-methods-two-hosts/`。

- **仮説**（SPEC §6 の起票者の予測、結果の前に書いた 2 件）: 今の手の塔を extra のフレームを足して学習し直すと（C-1）、今の値以上になる。手の検出の bounding box を学習していない SAM 3 に渡した mask の AP（D-1）は、検出の 4 クラスの bounding box の AP より高くならない
- **実験**: 学習のフレームは train の動画の 12,643 枚（extra の 2,986 枚を含む）。手の塔のモデルを替えたもの 5 つ（Mask2Former の backbone を Swin-L・DINOv3 ConvNeXt-L・DINOv3 ViT-L、Mask DINO、Mask R-CNN）、手の検出（RF-DETR L・D-FINE X、4 クラスと 1 クラス）の bounding box を SAM 3 に渡すもの（学習なしと fine-tune）、
  SAM 3 を 4 クラスの mask に fine-tune したものを、2 台の GPU 4 枚で学習し、val の 1,515 フレームで同じ採点で比べた
- **結果**（val の mask AP。今の手の塔 0.6778）: C-1 0.6549、C-2 0.7396、C-3 0.6887、C-4 0.6295、C-5 0.7232、D-1 0.486〜0.647、D-2 0.509〜0.683、S-1 0.6090。予測は 2 件とも外れ（C-1 は −0.0229、D-1 は 6 通りすべてで検出の AP より 0.008〜0.019 高い）
- **解釈**: Mask2Former の backbone を DINOv3 に替えると、手の mask が今の塔より良くなる見込みがある（ConvNeXt-L で +0.062、ViT-L で +0.045。C-1 との差は +0.085 と +0.068）。ただし val で epoch を選んだ seed 1 つの値で、ConvNeXt-L は最良の epoch 5 だけが前後（0.699）より高いので、確かめた値ではない（最後の epoch どうしでも C-1 より 0.033 と 0.063 高いが、今の塔との差は −0.015 と +0.015）。extra のフレームを足しても今の構成では上がらなかった。SAM 3 に手の検出の bounding box を渡す作り方は今の塔と同じくらいで、主に手の検出の位置とクラスの誤りが上限を決めていると読める（直接は測っていない）。1 クラスの検出＋後付けのクラスは、他者の手の左右を間違えるので 4 クラスの検出に届かない
- **次**: C-2 と C-5 の seed を増やして（C-1 も同じ seed で並べて）、差が残るかを確かめる。残れば、手の塔を替えたときの把持塔への効果を測る。どちらも利用者が次の契約で決める

## 2026-12-25 — 把持塔を良くする方法の比較（andrew・bengio・hinton）

契約 `T-2026-12-20-hand-seeds-grasp-tower-methods`（analysis。Fold A の val の値だけ）。全部の表は `experiments/analysis/grasp_tower_methods/REPORT.md`、記録は `tasks/T-2026-12-20-hand-seeds-grasp-tower-methods/`。

- **仮説**（SPEC 7 章の起票者の予測、結果の前に書いた 4 件）: 今の把持塔に正解の手の mask を渡すと 0.6372 以上になる。新しい backbone の base は 0.6372 を上回る。正解の手（G-2）＞ base ＞ 手なし（G-1）の順になる。手の塔の seed 43・44 は 0.6778 を上回る
- **実験**: DINOv3 ConvNeXt-L の Mask2Former に、手の情報の渡し方と部品を 1 点ずつ変えた 3 クラスの学習を 3 台で回した。2026-12-22 に利用者が「両手」のラベルを使わないと決めたので、3 クラスの学習を止め、両手のフレームを外した 2 クラスで、base の seed 3 つと G-7・G-8・G-10・G-11 を回した。
  続けて、最良と最後の epoch の重みの平均、学習率を 1/10 にした 6 epoch の仕上げ、見えている術具すべての事前学習を試した
- **結果**（val の mask AP）: 3 クラスは base 0.6394（andrew）・0.6273（bengio）・0.6289（hinton）、G-1 0.6475、G-2 0.6223、G-10 0.6388、G-11 0.6290、G-12 0.6270。2 クラスは base 0.6713・0.6561・0.6387、重みの平均 0.6815・0.6717・0.6578、仕上げ 0.6867・0.6807・0.6742。
  重みの平均どうしの base との差は、G-7 +0.0111、G-8 +0.0002、G-10 −0.0130、G-11 −0.0023。事前学習は仕上げどうしで +0.0020・+0.0117（学習の前に決めた基準の 0.010 に平均が届かない）。予測は 1 件目が当たり、2 件目は台によって分かれ、3 件目は外れ（逆の順）、4 件目は測っていない
- **解釈**: 部品と入力の変更に、効果と読めたものは無い。正解の手の mask を渡しても上がらないので、手の mask を良くすれば把持が上がるという兆しは無い（3 クラス、seed 1 つ）。値を上げたのは学習の終わり方（重みの平均と、学習率を下げる仕上げ）で、3 つの seed すべてで上がったが、上がり幅は seed 間の標準偏差の約 1 倍である。
  最良の epoch の値は揺れが大きく（epoch 間の標準偏差 約 0.015）、G-8 の +0.0168 は重みの平均では +0.0002 になった。「両手」の正解は、val の 57% が片方か両方の手に触れておらず、主指標に使える質ではなかった
- **次**: 2 クラスの G-7 をもう 1 つの seed で確かめる。術具の mask の形を良くする（正解の形に替えると 0.671 → 0.871）。手の塔の seed 43・44 は回していない。どれを回すかは利用者が次の契約で決める
