# RESULT — T-2026-11-26-vlm-caption-signal-pilot（非公式の予備測定。関門の判定と設計の判断に使わない）

ホスト ilya（RTX 6000 Ada × 2、V→T W2 と W3 一部は利用者指示・承認で andrew RTX A6000 × 2 へ分割）、分岐 `feat/vlm-caption-signal-pilot`（起点 `phase0` `8395be39`）、Fold A、seed 42。時刻は JST。
命令と出力・対照の全文は `audit.md`（`audit.md:L`）、全値・表・val 記述例 20 件は `experiments/analysis/vlm_caption_signal_pilot/REPORT.md` と `diffs.csv`（記録から `aggregate_report.py` が自動生成、手転記 0）。大出力は `$S` = `/home/ubuntu/slocal2/stage2pilot_store/vlm_caption_signal_pilot/`、重み・新規仮想環境は同期対象外 `/home/ubuntu/slocal2/vlm_caption_signal_pilot_runtime/`。

解決された参照（手順書 3）: `inject_verbatim` の 7 節は `context/conventions.md`（`2d946b07` = `conventions_rev`）の原文をそのまま適用した（audit.md:51-288）。`inputs.data.split_files` は参照しなかった（SPEC §0、使う分割は Fold A）。`meta.created_from`（`036d6a60`・2,668・1,347・2,067）と `conventions_rev` は起点の実測値と一致（audit.md:13）。

## 1. 判定

- status: **pass**。V→P 63 本＋ep4 確かめ 3 本＋既定挙動確かめ 1 本、V→T 42 本＋ep4 確かめ 1 本＝SPEC §5.2 の全 110 本を完走し、全 6 関門（G1〜G6）が pass。
- G1 pass（audit.md:5-325）: 起点に前提の道具・依存契約 6 件あり、compute 0 件、空き 3.61 TB、2 重み取得済み、重み・新規仮想環境は同期対象 5 件の外。
- G2 pass（audit.md:327-350）: 材料 9/9 一致、両塔単独 val が記録と 0.005 以内、学習設定の型間食い違い 0、形式確認 rev1 で 30/30 正常 JSON。
- G3 pass（audit.md:356-370）: 11,172/11,172 フレーム被覆、三通り（甲・乙・丙）信号 24 件作成、test 重複 0、入れ替えの値の集合・逆写像一致。
- G4 pass（audit.md:372-389）: 既定挙動一致、学習前出力が全腕（V→P 63・V→T 14）で塔単独と差 0.0、陽性対照 `N(0,0.05²)` で変化（V→P 57/63＋構造不変の D1/D3 空 6 組は同型入力腕で確認、V→T 14/14）。
- G5 pass（audit.md:391-398）: V→P 63 本＋ep4 確かめ 3 本すべて rc 0、4・8・12・16 epoch の値・確率・零初期化層 L2 完備。
- G6 pass（audit.md:400-425）: V→T 42 本＋ep4 確かめ 1 本すべて rc 0、4・8・12・16 epoch の予測・値・零初期化層 L2 完備。

## 2. 完了判定（SPEC §9）

| # | 実測 | 空振りでないことの確認（実測） |
|---|---|---|
| a | 分岐・起点 `8395be39`・前提道具/記録・未追跡 49 件・compute 0・空き 3.61 TB・同期 5 件・pytest 失敗 6+error 1・`.venv` sha256 `9c7be5c9…`・GPU 250W×2（audit.md:5-315） | 存在しない GPU 7 で rc 6、存在しない実行ファイル経路で 0 件（audit.md:297） |
| b | `Qwen3.8-27B`（`37561816…`）・`Qwen3-Embedding-0.6B`（`97b0c614…`）ともに `apache-2.0`、全ファイル sha256 と vLLM `0.34.0` を記録。配置先 `…_runtime/` は同期 5 フォルダ外（audit.md:301,319-324） | 同期対象フォルダの子経路を同一検査にかけると「同期の下」と陽性判定（audit.md:301） |
| c | 材料 9/9 一致。塔単独 val: P 6 工程 0.7774 / 7 工程 0.7762（差 0.0）、D mAP 0.7276 / target 0.7951 / ctrl 0.6728（差 ≤0.0003）。学習設定の型間食い違い 0（audit.md:329-335） | `D0_val.npz` 1 バイト反転で不一致検出。V→P/V→T の W2 lr 改変写しで不一致検出（audit.md:329,335） |
| d | 形式確認は追加動画 `17〜21`（30 枚）のみ。コードフェンス対策の形式 1 行修正前後と理由を記録し `frozen_prompt.sha256`=`3aa53904…` 固定、本番 11,172 件すべて一致（audit.md:337-349,360） | `01` 混入で `outside_allowed=["01"]` 検出。1 文字改変写しで sha256 不一致検出（audit.md:338,345） |
| e | 11,172/11,172 被覆。解析成功 11,104・失敗 68・拒否 0・重複文数・`cannot tell` 割合・属性分布・伏せ字ヒット・繰り返し 32/50・所要 1.632 s/frame 記録（audit.md:359-365、REPORT §1） | 記述 1 件削除の写しで `missing_count=1` 検出（audit.md:360） |
| f | 甲・乙・丙すべて 3128 次元（D3-L2 は 4×1024）、プロンプト 55 選択肢の甲語ヒット 0。入れ替えは逆写像・`sorted_digest` 一致、train/val 跨ぎなし（audit.md:336,366-369） | `"Scalpel"` 含む文で甲照合 1 件検出。恒等並べ替えで不動点割合 `1.0`（audit.md:336,369） |
| g | 学習前出力は全腕（V→P 63・V→T 14）で塔単独と差 0.0。既定挙動: V→P 差 0.0（確率最大差 3.58e-7）、V→T init 差 0.0・ep0 mAP 一致（step1 以降差は CUDA 非決定性と同規模）（audit.md:377-388） | `N(0,0.05²)` で V→P 57/63（空 6 組は同型入力腕で確認）・V→T 14/14 変化。`1e-6` シフトを V→P/V→T とも検出（audit.md:377-388） |
| h | V→P 63+ep4 3+既定 1、V→T 42+ep4 1 の全本 rc 0。4・8・12・16 ep の値・確率/予測・L2 完備。ep4 止め vs 16ep@4: V→P 差 0.0、V→T AP +0.000642/target +0.001052（audit.md:394-398,414-436） | 存在しない run 名で 0 件。4 vs 8 ep 比較で V→P 0.266〜0.858、V→T AP +0.005381/target +0.006853 検出（audit.md:394,417,436） |
| i | §7 の差 11 種を全型×全 W×4 ep 計 660 差分で表・CSV 出力、前回 T→P/P→T 参考列と W1 塔単独差・argmax 一致率を併記（REPORT §2〜§7、`diffs.csv`） | 再計算最大ずれ 0.0（V→P 252/252、V→T ilya 168/168・andrew 72/72）、`1e-6` ずらし 100% 検出（audit.md:431-433） |
| j | 生成・信号・V→P・V→T の全段で動画集合と `{04,05,07}` の共通 0 件（audit.md:360,437） | `04` 混入入力で共通 `["04"]` 1 件検出（audit.md:360,437） |
| k | 保護対象 239,407 件無変更、`.venv` sha256 一致、pytest 失敗 6+error 1 名一致（pass 981）。forbidden-check 本契約違反 0（許可 1,800、残り 49 は開始前未追跡）。外部 URL 0、W&B offline（audit.md:438-444） | TASK なし forbidden-check で本契約 1,800 件が違反検出。外部 URL 1 行追加写しで 1 件検出（audit.md:438,444） |
| l | 本ファイル §7（PR #323、非 Draft、base `phase0`、head `feat/vlm-caption-signal-pilot`） | `gh pr view` の出力で分岐名・base・`isDraft: false` を確認（audit.md:445-446） |

## 3. 実測

- **重みの版と置き場**（audit.md:319-324）: `Qwen/Qwen3.8-27B`（rev `37561816e66b5b9153b1b64c10968c18c1e6f4a0`, `apache-2.0`）と `Qwen/Qwen3-Embedding-0.6B`（rev `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`, `apache-2.0`）を `/home/ubuntu/slocal2/vlm_caption_signal_pilot_runtime/models/` へ配置。推論は `vllm==0.34.0`（BF16, TP=2, `enable_thinking=False`, greedy temp=0, max_tokens=768）。
- **生成の所要・記憶量・統計**（audit.md:339-365、REPORT §1）: 11,172 枚で壁時計 5.09 時間（1.632 s/frame）、GPU 0/1 ピーク 41,631 MiB、前処理 `grid_thw=[1,68,120]`（2,040 image tokens）。解析成功 11,104/11,172（失敗 68: `depth` 49 / `top-level keys` 17 / `action` 2）、拒否 0。伏せ字ヒット数: 甲 `wound 2,969 / tissue_action 715 / surface 3,807`、乙 `3,637 / 1,912 / 3,824`＋属性寄せ 52、丙 `2,969 / 715 / 3,807`。繰り返し一致（val 50 枚）32/50（0.6400）。
- **写した学習設定と出所・学習率予定**（audit.md:332-335）: V→P は `stage2fix_dp_*`（W1）・`w23b_dp_W2/W3_*`（W2・W3）より界面・受け取り手とも AdamW 別群 lr `5e-4`/wd `0.01`・`smoothing_weight=0.3`。V→T は `stage2fix_pd_*`・`w23b_pd_*`・`w3lra_pd_*` より `film_lr=5e-4`・受け取り手 lr W1/W2 `1e-4`・W3 `1e-5`（0.1 倍群 `1e-6`）・`amp=bf16`・`tf32=False`。**両方向とも `--fixed-epochs` 経路は学習率一定（scheduler なし、長さに依らない）** のため 16 epoch まで継続し 4・8・12・16 を記録。
- **入れ替え対応表と割合**（audit.md:369）: 既存の `mapping_{train,val}.json`（seed 42、train `c62727fa…` 9,657 件 / val `ad9dec09…` 1,515 件）を再利用。元と同じフレーム割合 train `0.00000` / val `0.00132`、同じ動画割合 train `0.11536` / val `0.55644`。
- **§7 主な差の要約（4 epoch 目・主、予測-x − 入替-x）**（REPORT §2.1・§3.1。V→P は 6 工程 Jaccard、±0.015 内は「読めない」; V→T は標的群 AP、揺れ幅未測定）:

| 方向 | W | 型 | 予測-甲 − 入替-甲 | 予測-乙 − 入替-乙 | 予測-丙 − 入替-丙 | 予測-甲 − 空 | 参考（前回 ep4） |
|---|---|---|---|---|---|---|---|
| V→P | W1 | D1-L2 / D2 / D3-L2 | +0.0004 / +0.0026 / +0.0089（全読めない） | −0.0005 / +0.0055 / +0.0101（全読めない） | +0.0034 / +0.0011 / +0.0068（全読めない） | +0.0072 / +0.0057 / +0.0114 | +0.0371 / +0.0288 / +0.0480 |
| V→P | W2 | D1-L2 / D2 / D3-L2 | +0.0028 / +0.0017 / +0.0047（全読めない） | +0.0028 / −0.0020 / +0.0047（全読めない） | +0.0006 / +0.0061 / +0.0016（全読めない） | +0.0120 / +0.0010 / +0.0137 | +0.0643 / +0.0203 / +0.0665 |
| V→P | W3 | D1-L2 / D2 / D3-L2 | −0.0053 / −0.0014 / +0.0012（全読めない） | −0.0044 / +0.0015 / +0.0007（全読めない） | +0.0008 / −0.0021 / +0.0035（全読めない） | −0.0006 / +0.0016 / +0.0099 | +0.0852 / +0.0093 / +0.0200 |
| V→T | W1 | P1 / P2L | −0.0012 / +0.0044 | −0.0012 / +0.0045 | −0.0006 / +0.0042 | +0.0003 / +0.0025 | +0.0087 / +0.0075 |
| V→T | W2 | P1 / P2L | +0.0023 / −0.0007 | +0.0010 / +0.0019 | −0.0024 / +0.0022 | +0.0017 / +0.0010 | — |
| V→T | W3 | P1 / P2L | −0.0019 / +0.0069 | −0.0037 / +0.0034 | −0.0071 / +0.0023 | +0.0080 / +0.0042 | — |

- 副次（8・12・16 ep）の `予測-甲−入替-甲`: V→P で ±0.015 外に出たのは ep12 W2 D3-L2（+0.0289）と ep16 W1 D2（+0.0212）の 2/27 組のみ。V→T の最大は ep8 W3 P2L（+0.0109）・ep16 W2 P1（+0.0108）。V→P の指標完全一致差は 396 差分中 5 件（W1/W2 ep4 各 2、W2 ep16 1）、argmax 一致率中央は 0.9637〜0.9960（REPORT §2.6）。
- **零初期化層の重み L2 要約**（ep4→ep16 中央、REPORT §5）: V→P W1 2.25〜2.69 → 5.70〜6.55、W2 2.11〜2.55 → 5.46〜6.23、W3 0.88〜1.31 → 2.52〜2.80（最小 0.0 は入力のない D1/D3 空腕）。V→T P1 W1 7.17→15.81・W2 5.73→12.16・W3 4.72→8.39、P2L W1〜W3 6.95〜6.99 → 16.39〜17.07（最小 0.08〜0.18 は空腕）。
- **§7.1 予測（4 ep 目）**: 4/4 当たり — 1) 5/9（過半）、2) 5/9（過半）、3) 3/3、4) 2/2（REPORT §4）。
- **所要**: VLM 生成 5.09 時間（11,172 枚）、V→P 66 本 約 7 分（GPU 2×4 並列）、V→T 43 本 壁時計 61.11 時間（2 ホスト × GPU 2×2 並列、run 所要和 444.37 時間）。

## 4. 起票者の誤り

なし（本契約の仕様・検査前提に起因する起票者の誤りは検出されなかった）。

## 5. 逸脱

- environment: 利用者指示（2026-11-27）により実行ホストを andrew から ilya（RTX 6000 Ada × 2）へ変更し（`spec.yaml` `amendments` 記録済み）、不足材料・`third_party/Relation-DETR`・検出用仮想環境を andrew から同期外領域へ取得した（audit.md:7,32-48,291,321）。
- judgement: 利用者より判断委任（「判断事項はまかせる。とにかく進めておいて」、2026-11-27 10:02 JST）を受領し、Gate FAIL・捏造・`allow_write` 外・他契約 compute 以外の運用判断を自律決定した（audit.md:352-354）。
- judgement: 利用者指示（2026-11-27 11:08 JST）により V→T（43 本）を 2 ホスト分割し、W1（15 本）を ilya、W2（14 本）を andrew（RTX A6000 × 2）で実行した（数値化済み `vec_*.npz` のみ転送、画像・生記述は未送信）（audit.md:400-407）。
- judgement: 利用者承認（2026-11-28 14:47 JST「同一ホストで揃えるの無視して良い」）により V→T W3（14 本）を ilya 10 本・andrew 4 本へ分割した。W3 では同一 `(型, W)` 内に ilya と andrew が混在する（REPORT 冒頭・§7 に各腕ホストを明記）（audit.md:408-411）。
- environment: 2026-11-28 に `run_v2t_one.sh` をインプレース編集した影響で稼働中だった W1 2 本（`P2L W1 vlm_otsu_shuf`, `vlm_hei_shuf`）が 16 ep 学習完了後に読込オフセットずれで `exit_code=127` 終了した。全予測・チェックポイント完備を確認し `v2t_finalize.py` を手動実行して復旧・`exit_code=0` とした（audit.md:412-413）。
- environment: 開始前から存在した他タスク由来の未追跡 49 件（`stage2_pilot_viz/tools/` 41・`stage2_slides_qual/tools/` 8）は無変更・未ステージのまま保持したため、`make forbidden-check TASK=…` の総違反数は 49 件（本契約経路の違反は 0 件、許可 1,800 件）となる（audit.md:9,442-444）。

## 6. 想定外・UNKNOWN

- **UNKNOWN（SPEC §1.2・§10 必須明記）: VLM（`Qwen/Qwen3.8-27B`）の学習データに EgoSurgery の画像が含まれているかは UNKNOWN（学習データ非公開のため本契約では測定不能）。**
- UNKNOWN: V→T 側の揺れの幅および両方向の seed 間揺れ（seed 42 の 1 本ずつのみ測定）。16 epoch より先の推移。
- UNKNOWN: V→T W3 における ilya（RTX 6000 Ada）と andrew（RTX A6000）の混在が腕間差に与える寄与（同一設定のクロスホスト対照は未実施）。
- 想定外: V→T の 4 epoch 止め vs 16 epoch 学習の 4 epoch 目（`P1 W1 予測-甲`、一定 LR `sched=None`）に微小差（`AP +0.000642`, `target_AP +0.001052`）が生じた。Task D の同一スクリプト 2 回実行（direct1 vs direct2）と同規模の CUDA backward 非決定性による揺らぎと確認し、SPEC §6.1 の規定どおり 16 epoch run の 4 epoch 目を主値として採用した（audit.md:380,414-417）。

## 7. 送出

- PR: takuya3h/m2#323（base `phase0`, head `feat/vlm-caption-signal-pilot`, `isDraft: false`, `state: OPEN`、`gh pr view` で確認、audit.md:445-446）
- `make task-report`: 終了コード 0（verdict `pass`、`report_sha256` `dc1ba14a…`、14,507 B、`replaced_blocks` 0、commit `fc5c1d15` の後に送出、audit.md:447-448）
