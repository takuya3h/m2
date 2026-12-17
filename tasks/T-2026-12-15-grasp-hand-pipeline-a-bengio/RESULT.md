# RESULT — T-2026-12-15-grasp-hand-pipeline-a-bengio

ホスト bengio（RTX A6000 × 2、Ryzen 9 3900X）、分岐 `feat/grasp-hand-pipeline-a-bengio`（起点 `origin/phase0` `8eb7a132`）、Fold A の val だけ（test 04・05・07 は読んでいない）。時刻は JST。
命令と出力は `audit.md`（`audit.md:L`）、全構成の表は `experiments/analysis/grasp_hand_pipeline_a/REPORT.md`（`tools/report.py` が `aggregate.json` から書く。手転記 0）。
run・信号・写した材料は版管理の外 `$O` = `/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_pipeline_a/`（run は `$O/runs/phase1/`、ExperimentManager、W&B は offline で手元だけ）。

解決された参照（手順書 3）: `contract.inject_verbatim` の 6 節（prohibitions・issuer_cautions・folds・crossfit・symmetry・det_groups）は `context/conventions.md`（`2d946b07` = `conventions_rev`）の原文を適用した。
`meta.created_from` と `conventions_rev` は起点で測り直して変化なし（書き換えていない。audit.md:13-18）。denominator・frozen_source・sigma_policy は無い。
Fold A は `docs/stage0/A1_fold_table.md` から読んだ。既存の `common.fold_a()` が表との照合で `data/splits/ego_test.txt`（動画番号 3 行）も読む（12-07 と同じ。test の画像・注釈・塔の出力は読んでいない。audit.md:22-24）。

## 1. 判定

- status: **pass**。計画した run 499 本が全て完了（run 569 本、失敗 0。計画外の 70 本は二倍の回し直しの前の run・先回り・確かめ。audit.md:345-356）。G1・G2 とも pass
- G1 pass（audit.md:98-102）: 材料 47 件が全て在り（27 件は andrew から写した）、hash が andrew の元と一致、Fold A の train 9,657・val 1,515 と集合差が両方向 0。
  compute は開始時に hold4.py の 6 本が在り、利用者の指示で GPU の直前に止めた後は 0 件（audit.md:26-39・190-202）
- G2 pass（audit.md:219-221）: 完了判定 b〜g の対照が両方向で働いた（3.4 節の点数で c・d・f を取り直した。audit.md:262-263・294-295）

## 2. 完了判定

| # | 実測 | 空振りでないことの確認（実測） |
|---|---|---|
| a | 材料 47 件が在り hash 一致、件数を数えた 31 件が Fold A の集合と一致、集合差 両方向 0（audit.md:66-69） | 実在する動画 ≥ 1（31/31）、動画番号 99 で 0（31/31）。1 バイト変えた写しで hash が外れる |
| b | 既存の経路 18 鍵（TC・TO・D1-L1・D2・D3-L2・LC・GR・W2・MultiReceiver）の val の確率・ロジットの差 0.0。変更の直後と最後に 2 回（audit.md:112-119・340-342） | 新しい引数（extra_types=True）を付けた MultiReceiver は差 0.186・0.178 |
| c | 158 件（2 学習範囲 × 全群の全腕・G の段数・ALL の 16 組）で学習前の出力と時間ヘッド単独の差 0.0。3.4 節の点数でも同じ（audit.md:205-210・263） | 零初期化の層を乱数にすると入力のある腕は全て変わる |
| d | 入れ替えの値の集まりの hash が元と一致、変わった割合 train 1.0・val 0.9987。持つ手だけ入れ替えは HS の 3 slot の最大 = D0r（点数は元のまま）、変わったフレーム HS 0.998・0.991（audit.md:166-177・262） | 恒等の並べ替えで変わった割合 0.0 |
| e | a = 0 の overall mAP 0.7273450248398429 が検出塔の元の値と一致、クラス別も一致（audit.md:186-188） | a = 1 で 0.0204、a = 0.125 で 0.7118 |
| f | SPLIT の前後の最大 = D0r、HS のその他用 = SPLIT の後半（train・val、元と 3.4 節の点数の両方。audit.md:178-181・263） | 持つ手の状態を 1 件書き換えると後者が外れる。前者は状態に依らない形なので点数を 1 件 0 にして外れることを示した |
| g | 表を作った枠の動画 ⊆ 学習の動画（全体 = train 10 本、H1・H2 はそれぞれの半分だけ）。s = 0 の R-Hb と同じ重みの R-E の出力の差 0.0（audit.md:182-185） | val の枠を 1 つ混ぜると「学習の外の動画 ['09']」で落ちる。s = 0.5 で差 4.06 |
| h | 信号・写した材料の npz 101 件と工程の run の val の確率 1,034 件の動画 = Fold A の train ＋ val の 12 本、test 0（audit.md:358-360） | 一覧に 04 を混ぜると落ちる |
| i | 計画 499 = 完了 499、未完了 0（audit.md:353、REPORT の最後の節） | 記録を一件外した写しで未完了 1 |
| j | 保存した値から 6 章をやり直すと同じ（R-E、W2 T3M2、全体 T1M2）（audit.md:351） | 選んだ値を 1 下げると R-Ha・T4M2・T3M2 に変わる |
| k | 既存の置き場の sha256 15,490 行のうち違うのは `T-2026-11-06-grasp-pilot-d-rerun/logs/gpu_watch.csv` の 1 件だけ（本契約より前から動く gpu_watch.sh の追記。開始時の中身は先頭に一致）。andrew では sha256sum と rsync の送り出しだけ。forbidden-check pass・違反 0（audit.md:299-304・361-363・369-371） | permitted 37 件が全て本契約の出力先 `experiments/analysis/grasp_hand_pipeline_a/` として名指された |
| l | phase0 向けの PR #340（OPEN、Draft でない）。push の後の HEAD = 遠隔の先頭（audit.md:375-382） | UNKNOWN（PR の無い分岐で task-release の前提の照会を回していない） |

## 3. 実測

- 材料の在りか: audit.md:72-90 の表（bengio の既存 `F18` 等と、写し `$O/inputs/<andrew と同じ相対経路>`）。信号は `$O/signals`（環境変数 `GHP_SIGNALS` で替えられる。SPEC §12）
- 道具（`experiments/analysis/grasp_hand_pipeline_a/tools/`、本体の `.venv`。12-07 の道具を import して使い、変えない。audit.md:129-144）:
  `sig_build.py rc1data|signals --scores orig|rescored --hands sideonly|full|shuffle|rescore`、`rc1g_train.py --arm --lr-scale --seed [--cf-half H1|H2] [--batch-eval N] [--epochs]`、
  `ph_train.py --group --arm --scope W2|full --seed --lr-scale [--head-ckpt] [--epochs] [--gr-L] [--all-t --all-m]`、`plan.py cmds <段>`、`run_queue.sh <命令> <GPU> <並行> <記録>`、`aggregate.py`・`report.py`
- D0 の集め方（audit.md:164-166）: 後処理後の上位 300 件のクラスごとの最大。4.1 節の信号は同じ 300 件を使い、上位 10 の外の枠の持つ手を「なし」にした。持つ手が「なし」の枠は上位 10 の train 1.8%・val 5.7%（audit.md:155）
- 1 本あたりの所要（中央値、並行の混み具合を含む）: 工程塔 50 epoch 4.6〜5.4 分（GPU 1 枚に 6〜7 本）、W2 の 100 epoch 約 10.5 分、TO 単独 1.6〜2.4 分、
  再判定 1 の 50 epoch 約 23 分（4 並行、評価は CPU が律速）・100 epoch 59〜67 分（6〜9 並行）
- seed 間の標準偏差のプール（物差し w、12-07 と同じ計算）: 工程 0.0237（95 構成。同じ値の組を一つに数えると 0.0231・70 構成）、検出 0.00027（6 構成。12-07 は 0.0014）

## 4. 結果

| 側 | 構成 | 主指標（seed の平均） | 備考 |
|---|---|---|---|
| 検出 | R-E（6 章で選定） | 0.7295 | R0 0.7273（+0.0021、w の外）。取り違え 1,205 → 833 件。標的群 AP 0.8016（R0 0.7951） |
| 検出 | R-Ha / R-Hb / R-Hab | 0.7289 / 0.7289 / 0.7286 | R-E との差 −0.0006・−0.0006・−0.0009（どれも外で下） |
| 検出 | R-Ha − R-Has / R-Hb − R-Hbs | +0.0014 / +0.0012 | どちらも外で上（入れ替え 0.7275・0.7277） |
| 工程 | TO 単独（bengio） | 0.8705 | 12-07（andrew）と 3 seed とも全桁一致 |
| 工程 | W2 の最高（T1 予測(D0)） | 0.8537 | W2 の 47 構成は全て TO 単独より低い。最良 epoch 1 の run が多い |
| 工程 | 全体の最高（M4 持つ手だけ入れ替え） | 0.8739 | TO 単独 +0.0034（中）。TO 単独を w より大きく上回る構成は無い |
| 工程 | ALL W2 T3M2 / 全体 T1M2 の予測 − 空 | +0.0278 / −0.0005 | W2 は外で上（frame accuracy +0.0222）、全体は中 |

- 再判定 1 は未収束の印（R-Ha ×3 seed 42・R-Hab ×1/3 seed 123）で 6 条件の群を 100 epoch で回し直した（audit.md:265-267）。選んだ a は全 run で格子の下限 0.125
- 工程塔は W2 の T1・T4 の群を 100 epoch で回し直した。M1・G の確かめは上回らず 50 epoch のまま（audit.md:311-312・321-327）
- 全体の空と TO 単独: T1・T2・T4・M1・M3・S1・S2 の空は 3 seed とも全桁一致。T3（FiLM）・M2・M4（出力の後）・G・ALL（M2 を含む）の空は一致しない（REPORT「全体の空と TO 単独」）
- 予測（SPEC §8）は 5 件中 3 件当たり。1 は外れ（両方とも w の外で上）、2・3・5 は当たり、4 は外れ（W2 M1 +0.0296・W2 M4 −0.0354・全体 S2 +0.0244 が w の外）
- 選んだ構成の co-primary は baseline より低くない（印なし）

## 5. 起票者の誤り

1. asserted_without_measuring: §5.3・§8 は群ごとの空を別の baseline として置くが、concat・attn の空は学習範囲ごとに同じ計算になる（全体の 7 群の空 = TO 単独、W2 の T1・T2・T4 の空も同値）。
   指示どおり物差しを群ごとに数えると、同じ値の組が重複して入る（0.0237。一つに数えると 0.0231）
2. asserted_without_measuring: 12-07 の §2.2 を引く未収束の規則は、二倍の後も最後の epoch が最良の場合を書いていない。R-E ×3 seed 42・R-Hbs ×1・R-Hab ×3（100 epoch）で起き、二倍は一度と読んだ
3. asserted_without_measuring: §3 は a の格子に 0.125 を足したが、再判定 1 の run 52 本全て（50・100 epoch の 48 本と交差適合 4 本）が再び下限 0.125 を選んだ。格子は最適を囲んでいない
4. asserted_without_measuring: §12 は「test のファイルは参照しない」と記録させるが、Fold A を読む共通の `common.fold_a()` は照合で `ego_test.txt` を読む。字面どおりに書くと事実と違う報告になる

## 6. 逸脱

- preflight の前に実行段へ入った（GPU を使わない Task A・B を先に進めた）。G1 の compute の項は Task A の直後ではなく GPU の直前に評価した（audit.md:34-39・98-102）
- 全体の学習範囲の手続きは 12-07 の head_train と同じにした（TO 単独と同じ初期化・同じスケジュール）。R-Hbs の表は入れ替えた後の状態から作った。s は分類器と同じ AdamW の群（wd 0.01）
- G の手の node の score・box・area を 0 にした（§5.3 の「左右の区別と有無だけ」）。S2 の token は［275｜印 0｜持つ手 3］の並び
- 「同じ群」は群 × 学習範囲と読み、再判定 1 の群は 3.3 節の学習する 6 条件と読んだ。群の回し直しは 3 水準 ＋ seed（12-07 と同じ）。二倍は一度だけ。ALL の同点は全桁の一致で判定（同点は起きなかった）
- W2 の ALL の組は、二倍の判定（T1・T4 の回し直し）の後の値で決めた。印の確かめの run 2 本は採った水準・seed が同じなので群の回し直しに使った
- 先回り: R-Ha の 50 epoch の交差適合 2 本と信号（二倍の回し直しで使わず）、R-E の交差適合（選定の前に開始し、選定後に使った）。最後の 2 本だけ `--batch-eval 8`（値は変わらない）
- plan の rc1_seeds は 6 腕が揃わないと止まるので、同じ書式の命令を plan の choose で作った（audit.md:242-243）
- 道具の誤りを 2 件直した: gp_common の import の順（12-07 の同名の道具を読んでいた）、aggregate の一倍の参考の鍵。どちらも選定・集計の値は変わらない（audit.md:235-238・330-332）
- f の前者（SPLIT の前後の最大 = D0r）の対照は、状態に依らない形なので点数の書き換えで示した。試走は `$O/smoke` に置き、集計の対象外
- 物差しは群ごとに数えた値を使い、同じ値の組を一つに数えた値を記述として併記した
- k の hash は 1 件だけ違う（既存の gpu_watch.sh の追記。止めていない）

## 7. 想定外・UNKNOWN

- 開始時に bengio の GPU 2 枚を hold4.py の 6 本（計算あり）が埋めていた。利用者の決定で GPU の直前に PID を名指しで止め、契約の終わりに `restart.sh` で立て直す（audit.md:26-39・190-202）
- 既存の置き場の gpu_watch.csv に、本契約より前から動く `gpu_watch.sh`（PID 1505649、38 日）が 1 分ごとに追記している。止めるかは利用者が決める
- 全体の空が TO 単独と一致しない 5 群（T3・M2・M4・G・ALL）の出どころ: 空の入力でも最後の層の bias が残る型（film・logit_corr・graph。c の対照で空の腕が bias で変わることを測った）。M2 の空は ×1 を採った
- W2 の別の腕どうしが全桁で同じ値になる組がある。保存した確率は 0.00021〜0.0059 違い、argmax が同じ（12 対で確かめた。audit.md:364-367）。信号は界面に届いている
- UNKNOWN: a < 0.125 の値、二倍の後も最後が最良の run を三度目に延ばした値、k の検査に違反を含む写しを通した結果（回していない）
- 試験: 開始時 11 failed / 1058 passed、最後（全ての変更の後）11 failed / 1058 passed。失敗の名前は開始時と同じ（audit.md:50-57・372）

## 8. 送出

- push（終了コード 0）、PR #340（`gh pr create` の終了コード 0）
- make task-report の終了コード: この報告そのものを送るので、ここには書けない（最後の応答で伝える）
