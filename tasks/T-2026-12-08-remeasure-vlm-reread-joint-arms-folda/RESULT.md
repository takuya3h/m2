# RESULT — T-2026-12-08-remeasure-vlm-reread-joint-arms-folda

ホスト andrew（RTX A6000 × 2）、分岐 `feat/remeasure-vlm-reread-joint-arms-folda`（起点 `origin/phase0` `01d7cfce`）、Fold A の train と val だけ（test 04・05・07 は読んでいない）。時刻は JST。
命令と出力は `audit.md`（節の名前で指す）、全構成の表は `experiments/analysis/remeasure_vlm_reread_joint_arms_folda/REPORT.md`（`tools/rr_report.py` が `aggregate.json` から書く。手転記 0）。
run の証拠は版管理の外 `$O` = `/home/ubuntu/slocal2/stage2pilot_store/remeasure_vlm_reread_joint_arms_folda/`（`runs/phase1/`、実行の記録 `sched/`。W&B は offline で手元だけ）。前の契約の置き場は読むだけ。

解決された参照（手順書 3）: `contract.inject_verbatim` の節は `context/conventions.md`（`conventions_rev` `2d946b07`、起点で測り直して変わらず）の原文を適用した。
`meta.created_from` は利用者の了承で測り直した（spec.yaml の amendments 1）。denominator・frozen_source は無い。

## 1. 判定

- status: **partial**。利用者の指示「ここで終了していいよ。契約の報告もやって、すぐに。」（08:42 JST）で、走っていた 5 本を止めて報告した
- G1 pass（audit.md「A」）: 材料の在りかと件数が測れた。VLM の出力の原文は利用者の決定で bengio から写し、両側の sha256 399 行が一致
- G2 pass（audit.md「B-3」「G2」）: 完了判定 a〜f がそれぞれの対照とともに通った
- 工程塔の腕（Task D、5 群 17 構成 85 本）は**全て完了**（上限 60 分の内、最後の run の終わり 07:32:10）。再判定 1（Task C）は **20 本中 16 本**。
  R-HC・R-V・R-Vs・R-all の seed 123 が未測定なので、再判定 1 の選択は**未定**。並べても値が変わらないことの確かめ（SPEC §3）は**未測定**

## 2. 完了判定

| # | 実測 | 空振りでないことの確認（実測） |
|---|---|---|
| a | 読み直しで新たに読めた行 1,895（全て前の版の理由が keys）、新たに失敗した行 0。前の版の読みは原文の記録・前の答えのファイルと全 12,484 行で一致 | 鍵の前後にスペース・タブ・改行を付けた合成の入力は v0 で keys、v1 で読める。範囲の外（A2 = 4）は v1 でも range:A2 |
| b | 両方の版で読めた 9,737 行で答えの差 0 | 一行（01_1_0004 の A1）を書き換えると差 1 |
| c | 17 腕すべてで、零で初期化した interface を足した学習前の出力と時間ヘッドだけの出力の差の最大 0.0 | interface の最後の層を乱数にすると、入力のある腕は全て差が出る（0.0046〜0.0224） |
| d | 既定の経路の写しが前の契約の run と val の確率で全て一致（vlm_pred rc1_w2_120 0.8299430363506625、gr-L1_DGH rc1_w2_021 0.8386919528528506、TO 単独 rc1_head_006 0.8520094518539515） | 最初から学ぶ経路と W2 の経路は一致しない |
| e | VLM v1・D3-L2・DGH の入れ替えは値の集まりの hash が元と同じ、行が対応表どおり。値が変わった割合 vlm_v1 train 0.984・val 0.955 | 恒等の並べ替えでは値が変わった割合 0 |
| f | 混ぜる重み a = 0 の検出の値 0.7273450248398429 が元の保存値・記録の AP とクラス別まで一致 | a = 0.05 で 0.729705400468416 |
| g | run の config 117・解析の JSON 10・答えのファイル 12 から集めた動画は 01・02・03・06・08・09・10・11・12・13・14・15 だけ（`g_videos.json`） | 一覧に 04 を混ぜた写しで同じ検査が落ちる |
| h | **未達**。始めた群と Task C の計画 105 本のうち完了 101 本。完了していない 4 本は利用者の指示で止めた再判定 1 の seed 123。始めなかった群は無い | 記録を一件外した写しで未完了が 5 本になる |
| i | 上限の判定 5 回は全て実測の所要の中央値から見込みを出した（群 2〜5: 390.1・310.1・579.2・476.2 秒）。記録から判定し直すと同じ | 上限を 1 分にした写しでは群 2 以降を全て始めない |
| j | `make forbidden-check` status pass、violations 0（8 節） | permitted 26 件が全て本契約の出力先 |
| k | PR #332、base phase0、OPEN（8 節） | `gh pr view 332` の応答で baseRefName phase0・isDraft false を読んだ |

## 3. 実測

- 読み直しの規則 v1: 鍵の前後の空白を `str.strip(" \t\n")` で除いてから前の版と同じ検査。実際に鍵に含まれた空白は半角スペースだけ（22,968 個）
- 最初から学ぶ腕（`rr_joint_train.py --from-scratch`）: `seed_all` の後に `TeCNO(**PT_ARCH, causal=False)` を乱数で作り、interface の最後の層は零で初期化、学習対象は W3（時間ヘッド全体と interface）。
  AdamW 5e-4 × 倍率・wd 0.01、LinearLR 0.5→1（2 epoch）の後 cosine（T_max 48）、L = 50、早期打ち切りなし、CE ＋ 0.3 × 平滑化。TO 単独と同じ学習設定
- 学習率の格子 {1/3, 1, 3}。seed 42 で選び、選んだ水準で seed 123・456（再判定 1 は 123）
- 揺れの幅 w: 工程は Task A の 3 で 0.0230（前の契約の 21 構成から全桁同じ 2 組を除いた 19 構成）、本契約の seed 間 0.0243（17 構成）。検出は 0.00140 と 0.00120（3 構成）
- 一本あたりの所要（中央値、並べた壁時計）: 工程の腕 238 秒（GPU 1 枚あたり 6 本）、再判定 1 の分類器 721 秒（CPU の COCO の評価が律速）

## 4. 結果

工程（3 seed の平均 val macro Jaccard。参照は前の契約の TO 単独 0.8705、SD 0.0194）:

- 最初から一緒に学んだ 17 構成は全て TO 単独以下。TO 単独との差は −0.0324〜+0.0000、揺れの幅の外は gr-L2_DGH-U（−0.0324、両方の幅で外）と gr-L2_DGH（−0.0240、Task A の 3 の幅で外）だけ
- d3_empty は TO 単独と全 seed・全水準で val の確率まで一致した。他の空の腕は全桁では一致しない（差 −0.0141〜+0.0046）
- 予測と入れ替えの差: vlm −0.0000、d3 −0.0039、gr-L1_DGH −0.0095、gr-L2_DGH −0.0059。全て揺れの幅の中
- 17 構成すべてが学習率の上端 ×3 を選び、最良の epoch は 5〜7。未収束の印 0
- 選定（SPEC §8）: **TO 単独**

再判定 1（val overall mAP。R0 0.72735）: 計算し直しの腕は seed 2 本の平均で R-E 0.72775・R-H 0.72863・R-C 0.73194（前の契約より +0.0018〜+0.0030。a の格子を 0.05 まで広げた効果）。
VLM の腕は seed 42 だけで R-V 0.72899・R-Vs 0.72839・R-all 0.73080（前の契約は 0.72745・0.72671・0.72960）。選ばれた a が下限 0.05 だった腕は R-E・R-H・R-Vs。

予測（SPEC §7）: 1・2・4・5 は両方の幅で当たり。3 は測れた対（工程塔）だけで当たり、再判定 1 の対は未測定。6 は未測定。

## 5. 起票者の誤り

- asserted_without_measuring: SPEC は前の契約の W2 の空の腕の出発点が ×1/3 の TO 単独だと疑い、根拠を小数第 4 位の一致（0.8361）に置いた。全桁では 0.8361407… と 0.8360973… で違い、記録の出発点は同じ seed の ×3 の選んだ checkpoint だった（audit.md「A-2」）。疑いを前提に読むと、正しい経路を誤りとして扱うことになる
- asserted_without_measuring: SPEC は上限 60 分を工程塔の群にだけ掛け、再判定 1 の所要を測らずに置いた。実際は a の格子 8 値の評価が CPU で律速し一本 12 分、20 本が 1 時間 47 分を超えても終わらず、利用者の指示で止めて 4 本が未測定になった
- asserted_without_measuring: SPEC は学習率の格子 {1/3, 1, 3} を最初から学ぶ腕にもそのまま置き、上端の扱いを書かなかった。17 構成すべてが上端 ×3 を選んだので、より大きな学習率で値が上がるかが未測定のまま、比較が格子の端で行われた

## 6. 逸脱

- 利用者の指示「アンドリューの GPU 空いてるからそれ使って並行して進めて」（08:3x）で、実行の道具 `rr_sched.py` を SIGSTOP で止め、残りを `rr_sched_rest.py` で引き継いだ。
  引き継いだ 2 本は終了コードが読めないので、出力の完了の印と metrics.json で完了を確かめ、記録に `rc_inferred: true` と書いた
- 利用者の指示で 08:43 に走っていた 5 本を止めた（4 本は再判定 1 の seed 123、1 本は並べた影響の確かめの単独の run）
- 並べても値が変わらないことの確かめ（SPEC §3）: 単独の run は変更前の版の試験の作業者と GPU で重なり、回し直しの途中で止めたので**未測定**。工程の run は GPU 1 枚に 6 本、再判定 1 は 2〜4 本並べた
- 利用者は bengio の GPU と CPU の使用も許したが、SPEC §6 の揃える表がホストと装置型を andrew に固定しているので使わなかった
- 再判定 1 の選択は、§9 の候補のうち seed の揃わない腕があれば「未定」にした（集計の道具に足した判断）
- 実行の道具の 1 回目の起動（06:55:10）は記録のファイルが無い場合を扱っておらず、run を 1 本も起動せずに落ちた。記録は退けて（消していない）直して起動し直した
- `README.md` と `docs/experiment_log.md` は allow_write の外だが、プロジェクトの規約（CLAUDE.md）が求めるので書いた（前の契約と同じ）

## 7. 想定外・UNKNOWN

- 試験: 変更前の版は分散の試験 `test_stage1_ptower_r3_dist` で 2 回とも止まった（GPU 2 枚の NCCL）。`NCCL_P2P_DISABLE=1` で前後とも回し直し、変更前 11 failed・999 passed・20 skipped、変更後 6 failed・1024 passed。変更後の 6 件（test_engines 1・test_fetch_task 1・test_research_logger 4）は変更前でも落ちる。変更前の余分の 5 件は .git の無い写しの木で回したためと見られるが確かめていない（UNKNOWN）。本契約は `src/` と `tests/` を変えていない
- 空の腕のうち d3_empty だけが TO 単独と全桁で一致し、他の空の腕（vlm・all-L1・gr-L1）は確率が全桁では一致しない。理由は調べていない（UNKNOWN）。完了判定 c は学習前の出力の一致だけを求める
- 再判定 1 の R-HC・R-V・R-Vs・R-all の seed 123、選択、R-all と R-HC の比較、予測 6 は UNKNOWN

## 8. 送出

- `make forbidden-check TASK=T-2026-12-08-remeasure-vlm-reread-joint-arms-folda`: status pass、violations 0、変更 34 件（permitted 26 件は全て本契約の出力先。残りは tasks/・README.md・docs/）
- PR #332（https://github.com/takuya3h/m2/pull/332）、base phase0、head feat/remeasure-vlm-reread-joint-arms-folda、OPEN、isDraft false（`gh pr view 332` の応答で読んだ）
