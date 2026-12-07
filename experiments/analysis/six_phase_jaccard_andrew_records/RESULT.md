# RESULT — 6 工程の Jaccard を andrew の記録から取り出す（読むだけ）

andrew。GPU・学習・推論・評価の回し直しは無し。値と表はすべて `tools/sixph.py` が記録から計算して書いた（手で写していない）。命令と出力、在否の全数は `audit.md`、全桁は `a.json`・`b.json`。
6 工程 = Fold A の val（09・10）の正解に現れる工程の工程別 Jaccard の平均から dressing を除いたもの。7 工程 = 同じ集合の平均（PhaseEvaluator と同じく工程の番号の順に float64 で平均）。

## 0. 完了判定

| # | 結果 | 空振りでないことの確認 |
|---|---|---|
| a | `per_class_ap.json` から出した 7 工程が `ptower_compare.json` の `phase_jaccard` と全桁一致 10/10 | 工程別の値を一つ 1e-6 変えた写しで不一致 10/10 |
| b | dressing だけ +0.1 した写しで 6 工程が変わった run 0/10 | hemostasis を +0.1 した写しで 6 工程が変わった run 10/10 |
| c | 平均の集合 = anesthesia・closure・design・dissection・dressing・hemostasis・incision（`grasp_hand_graph_t2p/REPORT.md` 冒頭の anesthesia・closure・design・dissection・dressing・hemostasis・incision と一致 True） | 正解に無い disinfection を足した集合で 7 工程が記録と不一致 10/10 |
| d | 在る 52 ＋ 無い 1324 = 1376（run 344 × 4 と等しい True） | 最良の回の記録を探すと 344、存在しない epoch 9999 を探すと 0 |
| e | 在った分の 7 工程（工程別の値から）が `epochs.csv` の `val_jaccard` と全桁一致 52/52（保存済みの確率から測り直した 7 工程も一致 52/52） | 同じ run の別の epoch の `val_jaccard` と突き合わせると不一致 52/52 |
| f | takuya3h/m2#330（https://github.com/takuya3h/m2/pull/330、base phase0、Draft でない） | §5 |

## 1. A — 因果（TC）と offline（TO）、各 run の最良の epoch

| seed | TC 6 工程 | TO 6 工程 | 差 6 工程（TO − TC） | TC 7 工程 | TO 7 工程 | 差 7 工程 | 最良 epoch TC / TO |
|---|---|---|---|---|---|---|---|
| 42 | 0.7774 | 0.8225 | +0.0451 | 0.7762 | 0.8479 | +0.0716 | 8 / 13 |
| 123 | 0.8040 | 0.8009 | -0.0032 | 0.6892 | 0.8055 | +0.1163 | 17 / 9 |
| 456 | 0.7914 | 0.8525 | +0.0611 | 0.7867 | 0.8679 | +0.0811 | 9 / 10 |
| 789 | 0.8090 | 0.8330 | +0.0240 | 0.6935 | 0.8450 | +0.1515 | 22 / 9 |
| 1024 | 0.7552 | 0.8453 | +0.0901 | 0.6932 | 0.8674 | +0.1742 | 9 / 13 |
| 平均 ± SD | 0.7874 ± 0.0218 | 0.8308 ± 0.0203 | +0.0434 ± 0.0355 | 0.7278 ± 0.0492 | 0.8467 ± 0.0254 | +0.1190 ± 0.0441 | |

- SD は seed 5 本の標本標準偏差（ddof=1）。差の SD は seed ごとの差の SD。6 工程で TO が上の seed 4/5
- 最良の epoch は 7 工程（val の phase_jaccard）で選ばれた回。6 工程で選び直してはいない
- 置き場 `/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda/ptower_compare/runs/phase1/<exp_id>` に 10 本とも実在した。`metrics.json` の best_epoch・phase_jaccard とも一致（`a.json`）

## 2. B — 収束規則の run の epoch 4・8・12・16

run 344 本（`epochs.csv` の run 列）。在り処は andrew の作業ツリー 5 か所の `experiments/phase1/<run>` と、`stage2pilot_store` ほか 4 つの木で名前が run と完全一致するディレクトリ。config.yaml の task_id が csv の task と合うものだけを採った（合わない在り処 0 件）。在り処の数ごとの run 数 {'1': 344}、在り処の無い run 0 本。

「在る」= その epoch の工程別の値か val の確率がどこかに在る。種類は metrics_ep・val_probs_ep（`--record-epochs` の記録）、best_per_class・val_probs_best（最良の回がその epoch に当たる）、last_per_class・val_probs_last（最後の回がその epoch に当たる）。

| epoch | 在る（種類: 件数） | 無い |
|---|---|---|
| 4 | best_per_class+val_probs_best: 31 | absent: 313 |
| 8 | best_per_class+val_probs_best: 15 | absent: 329 |
| 12 | best_per_class+val_probs_best: 3 | absent: 341 |
| 16 | best_per_class+val_probs_best: 3 | absent: 341 |

- `--record-epochs` を付けた run 0/344、`--fixed-epochs` を付けた run 0/344（全 run が `--converge`。`dp_train.py` は `--record-epochs` を `--fixed-epochs` と組でしか受け付けない）
- 探した範囲の `metrics_ep*.json`・`val_probs_ep*.npz` は 1988 個、256 run。そのうち B の run の集合に入る run は 0（陽性対照: 探し方は固定の長さの run の記録を拾えている）
- 無い分に代わりに在るもの（run 数）: `per_class_ap.json` 344、`metrics_last.json` 344、`logs/history.json` 344、`predictions/val_probs_best.npz` 344、`predictions/val_probs_last.npz` 344。`logs/history.json` と W&B（`tracking.log`）は epoch ごとに 7 工程と frame accuracy だけで、工程別の値は無い
- 最後の回（`metrics_last.json` の epoch）が 4・8・12・16 に当たる run は 0。在った分はすべて最良の回が当たった run

### 在った分の値

最良の回が 4・8・12・16 に当たった run だけなので、W・腕・設定に偏った部分集合である（全 run の epoch 4 の値ではない）。

| 契約 | run | epoch | 6 工程 | 7 工程 | csv と一致 | 学習率の段 |
|---|---|---|---|---|---|---|
| GP | grasp_hand_graph_arm_009_GR-W1-N10-L1_DGH-noCF_conv_seed42 | 8 | 0.7893 | 0.7771 | True | pre |
| GP | grasp_hand_graph_arm_010_GR-W1-N10-L1_DGH-GT_conv_seed42 | 8 | 0.8068 | 0.7815 | True | pre |
| GP | grasp_hand_graph_arm_017_GR-W1-N10-L2_DGH-GT_conv_seed42 | 8 | 0.8094 | 0.7837 | True | pre |
| GP | grasp_hand_graph_arm_023_GR-W1-N30-L1_DGH-GT_conv_seed42 | 8 | 0.8052 | 0.7801 | True | pre |
| GP | grasp_hand_graph_arm_028_GR-W1-N30-L2_DGH_conv_seed42 | 8 | 0.7785 | 0.7772 | True | pre |
| GP | grasp_hand_graph_arm_029_GR-W1-N30-L2_DGH-GT_conv_seed42 | 8 | 0.8087 | 0.7831 | True | pre |
| GP | grasp_hand_graph_arm_033_GR-W1-N30-L2_DGH-U_conv_seed42 | 16 | 0.7765 | 0.7809 | True | pre |
| GP | grasp_hand_graph_arm_037_GR-W2-N10-L1_D_conv_seed42 | 4 | 0.8020 | 0.6874 | True | pre |
| GP | grasp_hand_graph_arm_040_GR-W2-N10-L1_DG_conv_seed42 | 4 | 0.8020 | 0.6874 | True | pre |
| GP | grasp_hand_graph_arm_043_GR-W2-N10-L2_D_conv_seed42 | 4 | 0.8020 | 0.6874 | True | pre |
| GP | grasp_hand_graph_arm_048_GR-W2-N10-L2_DG_conv_seed42 | 4 | 0.8020 | 0.6874 | True | pre |
| GP | grasp_hand_graph_arm_050_GR-W2-N30-L1_D_conv_seed42 | 4 | 0.8037 | 0.6889 | True | pre |
| GP | grasp_hand_graph_arm_054_GR-W2-N30-L2_D_conv_seed42 | 4 | 0.8037 | 0.6889 | True | pre |
| GP | grasp_hand_graph_arm_073_GR-W3-N10-L1_DGH-U_conv_seed42 | 8 | 0.7951 | 0.6815 | True | pre |
| GP | grasp_hand_graph_arm_086_GR-W3-N30-L1_DGH-U_conv_seed42 | 16 | 0.7996 | 0.6854 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_030_IRN-W2-N10-L2_D_conv_seed42 | 4 | 0.8035 | 0.6887 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_031_IRN-W2-N10-L1_D_conv_seed42 | 4 | 0.8024 | 0.6877 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_033_IRN-W2-N10-L2_DG_conv_seed42 | 4 | 0.8025 | 0.6878 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_035_IRN-W2-N30-L1_D_conv_seed42 | 4 | 0.8012 | 0.6867 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_037_IRN-W2-N10-L2_DH_conv_seed42 | 4 | 0.8035 | 0.6887 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_038_IRN-W2-N10-L1_DH_conv_seed42 | 4 | 0.8024 | 0.6877 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_039_IRN-W2-N10-L1_DG_conv_seed42 | 4 | 0.8024 | 0.6877 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_041_IRN-W2-N10-L2_DGH_conv_seed42 | 4 | 0.8025 | 0.6878 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_043_IRN-W2-N30-L1_DH_conv_seed42 | 4 | 0.8012 | 0.6867 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_044_IRN-W2-N10-L2_DGH-U_conv_seed42 | 4 | 0.8035 | 0.6887 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_046_IRN-W2-N10-L1_DGH-U_conv_seed42 | 4 | 0.8021 | 0.6876 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_047_IRN-W2-N10-L1_DGH_conv_seed42 | 4 | 0.8024 | 0.6877 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_048_IRN-W2-N10-L2_DGH-noCF_conv_seed42 | 4 | 0.8057 | 0.6906 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_049_IRN-W2-N30-L2_DGH-U_conv_seed42 | 4 | 0.8025 | 0.6878 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_050_IRN-W2-N30-L1_DGH-U_conv_seed42 | 4 | 0.8012 | 0.6867 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_051_IRN-W2-N30-L2_DGH-noCF_conv_seed42 | 4 | 0.8052 | 0.6902 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_054_IRN-W2-N30-L1_DGH-noCF_conv_seed42 | 4 | 0.8010 | 0.6865 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_055_IRN-W2-N10-L1_DGH-noCF_conv_seed42 | 4 | 0.8021 | 0.6876 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_092_HiCE-W1-N30-L1_DGH-U_conv_seed42 | 8 | 0.7899 | 0.7740 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_093_HiCE-W1-N30-L2_DGH_conv_seed42 | 8 | 0.7721 | 0.7717 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_094_HiCE-W1-N10-L2_DGH_conv_seed42 | 8 | 0.7805 | 0.7843 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_095_HiCE-W1-N10-L2_DGH-U_conv_seed42 | 8 | 0.7896 | 0.7706 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_096_HiCE-W1-N30-L2_DGH-U_conv_seed42 | 8 | 0.7927 | 0.7764 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_099_HiCE-W1-N30-L2_DGH-noCF_conv_seed42 | 12 | 0.7709 | 0.7751 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_101_HiCE-W1-N10-L2_DGH-GT_conv_seed42 | 12 | 0.7902 | 0.7779 | True | post |
| IHH | grasp_hand_irn_hice_htt_arm_102_HiCE-W1-N30-L1_DGH_conv_seed42 | 8 | 0.7768 | 0.7716 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_103_HiCE-W1-N30-L2_DGH-GT_conv_seed42 | 12 | 0.7902 | 0.7779 | True | post |
| IHH | grasp_hand_irn_hice_htt_arm_109_HiCE-W1-N30-L1_DGH-noCF_conv_seed42 | 8 | 0.7705 | 0.7690 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_122_HiCE-W2-N30-L1_DGH-GT_conv_seed42 | 4 | 0.8049 | 0.6899 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_125_HiCE-W2-N30-L1_DGH-noCF_conv_seed42 | 4 | 0.8043 | 0.6894 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_126_HiCE-W2-N10-L1_DH_conv_seed42 | 4 | 0.8056 | 0.6905 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_136_HiCE-W2-N30-L2_DGH-noCF_conv_seed42 | 16 | 0.8134 | 0.6972 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_145_HiCE-W2-N10-L2_DH_conv_seed42 | 4 | 0.8015 | 0.6870 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_174_HTT-W2-N10-L1_D_conv_seed42 | 4 | 0.8043 | 0.6894 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_179_HTT-W2-N10-L1_DH_conv_seed42 | 4 | 0.8061 | 0.6910 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_189_HTT-W1-N10-L2_DGH-U_conv_seed42 | 8 | 0.7898 | 0.7770 | True | pre |
| IHH | grasp_hand_irn_hice_htt_arm_203_HTT-W2-N30-L1_D_conv_seed42 | 4 | 0.8043 | 0.6894 | True | pre |

GP = T-2026-11-20-grasp-hand-graph-pilot、IHH = T-2026-11-21-grasp-hand-irn-hice-htt-pilot。出どころはすべて `per_class_ap.json`（同じ回の `val_probs_best.npz` から測り直した 7 工程も一致）。

## 3. 起票者の誤り・逸脱・UNKNOWN

- 起票者の記載の確かめ: A の置き場は実在（10/10）。`per_class_ap.json` の中身は工程別 Jaccard（判定 a）。B の run 数 344 は一致。工程別の辞書に val に無い工程（disinfection・irrigation）が 0.0 で入っていた（指示 §5 のとおり。平均から外した）
- 起票者の誤り: 見つからない。B について「`--record-epochs` が付いていたかは未確認」とあったが、収束規則の run は `--converge` で回っており、`--record-epochs` は `--fixed-epochs` と組でしか受け付けないため、構造上付けられない（実測でも 0/344）
- 解釈（逸脱ではないが判断を含む）: 最良の回が epoch 4・8・12・16 に当たる run は、その回の工程別の値と確率が在るので「在る」に数えた。これを「無い」とする読み方なら B の在る数は 0
- 逸脱: andrew の主の作業ツリー（`/home/ubuntu/slocal2/m2`）は別の契約の枝と未追跡の作業を抱えていたため、phase0 から別の worktree を作って書いた。data/ と版管理に無い run の記録（`logs/`・`predictions/`）は主の作業ツリーから読んだ（読むだけ）
- 逸脱: README.md と docs/experiment_log.md は更新していない（学習も実験も無い読み取りだけの分析のため）
- UNKNOWN: andrew 以外のホストは探していない。探した木は `audit.md` に列挙した範囲だけ

## 4. 禁止事項の確かめ

- 読んだ正解の動画 ['09', '10']（test 04・05・07 と共通なし）。GPU・学習・推論は不使用（確率の argmax と PhaseEvaluator だけ）
- store と run の記録は開いて読んだだけ。終わりに、始めの印より新しいファイルが A の置き場・B の run の在り処に無いことを数えた（`audit.md`）

## 5. PR

- takuya3h/m2#330（https://github.com/takuya3h/m2/pull/330、base phase0、Draft でない）。base と Draft かどうかは PR の応答を `audit.md` §7 に写した
