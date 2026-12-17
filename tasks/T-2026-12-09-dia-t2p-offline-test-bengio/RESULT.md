# RESULT — T-2026-12-09-dia-t2p-offline-test-bengio

ホスト bengio（NVIDIA RTX A6000 49140 MiB × 2、a_materials.json の gpu）、分岐 `feat/dia-t2p-offline-test-bengio`（起点 `origin/phase0` 8eb7a132、audit:10-12）。時刻は JST。
`audit:L` は audit.md の行（793 行の版）。全構成の表は `experiments/analysis/dia_t2p_offline_test/REPORT.md`（tools/report.py が記録から書いた）。
`$O` = `/home/ubuntu/slocal2/stage2pilot_store/dia_t2p_offline_test`（repo の外）、`$A` = 本契約の出力先。
解決された参照: inject_verbatim の 6 節は規約 2d946b07 の原文を適用（task-restamp で変化なし、audit:15-19）。denominator・frozen_source・sigma_policy は無い。

## 1. 判定

- status: pass。完了判定 a〜o を満たした（2 節）。W2 の test は三つの seed の選定の記録と w の記録の push の後に採点した（audit:750-790）
- G1 pass（audit:36-48）: train 9,657・val 1,515・test 4,265 が SPEC と一致。半分の backbone の特徴 H1・H2 は andrew から写し sha256 一致（各 91,923,736 バイト）
- G2 pass（audit:59-76、148-150）: 完了判定 b〜k の対照が両方向で働いた（2 節の表の右の列）
- G3 pass（audit:52-57）: 工程の群の一覧の commit 6e81951e（12-09 04:23 JST）は最初の学習（hold3.py を止めた 04:32 JST の後、audit:86-111）より前。push の時刻は audit に無い（UNKNOWN）

## 2. 完了判定

| # | 実測 | 空振りでないことの確認（実測） |
|---|---|---|
| a | フレーム数 9,657・1,515・4,265 が SPEC と一致、材料の一覧に在りか・バイト数・hash（a_materials.json、audit:42-48） | 実在の動画で ≥ 1 件、動画 99 で 0 件（audit:43） |
| b | 出力 8、損失に入る disinfection 0 件（全 11 件）、列の長さは外す前と同じ（b_teacher_check.json） | 九工程を残した写しで出力 9・disinfection 11 件、検査が落ちる（同） |
| c | 作り物 3 件が手計算と一致。12-08 の 6 run の val で PhaseEvaluator との差 0.0（c_metrics_check.json、audit:66-69） | 一フレーム書き換えた写しで macro Jaccard と accuracy が変わる（6/6） |
| d | 数えた動画が train の 10 本と一致、9,657 枚（audit:53）。commit 6e81951e が学習より前（1 節 G3） | val の 09 を混ぜた一覧で subset_of_train false（audit:57） |
| e | T→P: 48 構成で五水準、端の 18 構成に外側（arm_selection.json、audit:188-196）。P1 W1 は修正 4 で探索を打ち切り（audit:404-412）。P1 W2 は 4 腕とも外側 1/30 倍を足した（audit:712-716） | 作り物 7 件（端 → 外側を足す等）が期待どおり（audit:70-71、201）。P1 の作り物 12 件（audit:279-281） |
| f | 342 run で学習前の val = 塔単独、差の最大 0.0（fg_check.json、audit:184、197）。P1 W2 は学習前 0.7273450248398429 と完全一致（audit:458-459）。W2 の seed 123 の空の腕（学習前）の test は塔単独と全桁一致（audit:771） | 界面の零初期化の層を乱数にすると予測の腕は 4 型とも変わる。空の腕は D2 だけ bias で変わる（f_perturb_control.json、audit:148-150） |
| g | 342 run で学ぶ名前が定義と一致、範囲の外の hash 不変（fg_check.json）。P1 W1 9 本は界面だけ（p1_final/checks.json）、W2 26 本は 30 個が定義と一致（p1_w2/checks.json、audit:752-753） | 範囲の外の名前を一つ混ぜた集合は 342 run すべてで不一致（fg_check.json）。W2 でも不一致（p1_w2/checks.json） |
| h | 値の集まり一致、対応が変わった割合 train 1.0・val 0.99868・test 0.99977（e_shuffle_mapping.json、audit:137-139） | 恒等の並べ替えで 0.0（e_shuffle_mapping.json identity_control） |
| i | seed 42・123・456 とも ok（i_crossfit_check.json、audit:140-141） | 確定の塔の信号を交差適合として渡すと工程側・検出側とも落ちる（同） |
| j | T→P: 選定の commit 12-09 07:00:42 < 最初の test の採点 10:16:10、147 件（jk_order_check.json）。P1 W1: 選定 274b2f52 12:49 < 13:10:44（p1_final/order_check.json）。W2: 選定 076b2b92 12-12 10:02:27 < 最初の採点 10:02:42、8 本とも一度（p1_w2/order_check.json、audit:782-784） | 選定や w を逆にした作り物、二度の採点、祖先でない commit で落ちる（audit:72-73、782-784） |
| k | T→P: w の commit 10:21:33 < 予測・入れ替えの最初の採点 10:21:58。P1 W1: w a0c85032 14:13 < 14:33:25。W2: w a350f51b 12-12 10:13:06 < 予測・入れ替え・正解の最初の採点 10:13:24（同） | w を逆にした作り物・w なしの正解の腕で k が落ちる（audit:73、782-784） |
| l | T→P: 計画 342 = 完了 342、差 0（l_plan_check.json）。P1 W1: 15 本、差は空（p1_e8/plan_diff_all.json、audit:299）。W2: 26 本、plan_minus_done・done_minus_plan とも空（p1_w2/checks.json、audit:752-753） | 記録を一件外すと完了 341・missing 1（audit:200） |
| m | 出した印 34 項目（handoff.json。選定の記録・w の記録を含む、audit:742-744、774-775）。verify --tamper で 34 件すべて一致。受け取った道具 18 本が印 9623474f と一致（p1/tools_received.json、audit:173-174） | 一バイト変えた写しは一致しない（audit:775、tools_received.json の tamper_control_equal false） |
| n | make forbidden-check TASK=…: status pass、変更 295 件で違反 0（audit:791-792） | TASK を付けないと status fail・違反 290 件（本契約の出力先が禁止領域として出る、audit:792） |
| o | PR 338（https://github.com/takuya3h/m2/pull/338）、base phase0、Draft でない | gh pr view の応答で baseRefName phase0・isDraft false（audit:794-795） |

## 3. 実測

- 材料（a_materials.json、audit:40-48）: 在ったもの = 確定の backbone の特徴、検出の信号の train・val（確定・交差適合・入れ替え）、注釈。
  写したもの = 半分の backbone の特徴 H1・H2（andrew、rsync、sha256 一致）。作ったもの = test の検出の信号 4 種（4,265 枚。val の作り直し 6 種が 10-18 の値と sha256 一致、audit:132-135）、
  test の入れ替えの対応（audit:75-76）、工程塔の信号（audit:138）、W2 の正解の信号 train・val（p1_w2/signals_gt.json）と test（p1_w2/signals_gt_test.json、audit:764-767）、修正 13 の時間ヘッドの中間の test（CPU、audit:648-650）
- P1 の道具: 対の印の commit 9623474f を repo の外の worktree に取り出して使った（audit:160-174）。W2 の test の道具は andrew の分岐 33f115a8 の版を p1_tools_w2/ に写した（audit:724-726）
- backbone の教師（audit:45、a_materials.json backbone_teacher）: stage1_ptower_20_005、九工程（disinfection を含む）、術具注釈のある train 9,657 枚。学び直していない
- 八工程の確認: b_teacher_check.json（2 節 b）。disinfection は train の動画 06 の 11 枚だけ、val に在る工程 7、test 8（audit:46）
- 一本あたりの所要: 工程塔 5 本同時で 3.9 分・8 本で 4.3 分（audit:114、119）。T→P の腕 1 本 130〜416 秒、一巡目 234 本 89.9 分・二巡目 72 本 27.3 分・三巡目 36 本 13.5 分（audit:183、191、195）。
  P1 W1 は一枚 3 本で一巡およそ 11 時間（audit:314）。P1 W2 は 1 epoch 4,809 ステップ（audit:669）、一枚 1 本 2.9・2 本 1.6・3 本 1.1 it/s（audit:661-663）。
  W2 の test の採点は一枚 1 本で 9 分、一枚 3 本で 23.6 分（audit:764、776）
- 試験（pytest、GPU を見せない）: 起点 8eb7a132・1398cee7・ddef5967 とも 12 failed・1036 passed・21 skipped、失敗の名前の集合は同じ（audit:226-236、745-748）
- 置き場: `$O`、空き 890,948,632,576 バイト（audit:48）

## 4. 結果（全体は REPORT.md）

- 工程塔単独（REPORT 1 節）: 水準 3 倍。val 0.8596・0.8317・0.8528（epoch 5・7・8）、平均 0.8480 ± 0.0145。test 0.4286・0.4466・0.4670、平均 0.4474 ± 0.0192。
  12-07 の val 平均 0.8705 との差 −0.0224（12-07 は九工程の出力）
- w（w_record.json、audit:241）: test 0.012718・val 0.016906（baseline 6 構成）
- T→P の三つの差（予測 − 塔単独 / 予測 − 空 / 予測 − 入れ替え、test、seed の平均。REPORT 2.1 節）
  - 「改善した。フレームに対応した推論結果が効いた」11 構成: D1-L1 W1 noCF +0.0661/+0.0661/+0.0620、D1-L2 W1 noCF +0.1142（三つとも）、D1-L2 W1 CF +0.0360（三つとも）、
    D1-L2 W2 noCF +0.1148/+0.1034/+0.1148、D1-L2 W3 noCF +0.0463（三つとも）、D2 W1 noCF +0.1081/+0.1009/+0.1001、D2 W2 noCF +0.0429/+0.0303/+0.0300、
    D2 W3 noCF +0.0424（三つとも）、D3-L2 W1 noCF +0.0585/+0.0585/+0.0473、D3-L2 W1 CF +0.1004/+0.1004/+0.0893、D3-L2 W2 noCF +0.0728/+0.0614/+0.0728
  - 「改善した」だけ: D2 W2 CF +0.0133/+0.0007/+0.0004、D3-L2 W2 CF +0.0145/+0.0031/+0.0145。w を超えて負: D1-L2 W3 CF −0.0150（三つとも）。残りの 10 構成は「判定できない」
  - CF の入れ替えとの差には train の信号の作り方の違いも入る。言えるのは Fold A の test の 3 本（04・05・07）について、w は seed の揺れだけ
- 予測（SPEC 5 節）の当たり外れ（REPORT 9 節）: 1 外れ（−0.0224、val の w 0.0169）、2 当たり、3 外れ（外 13/24）、4 外れ（外 14/24）、5 当たり（run で 92/144。構成で読むと 20/48、5 節の誤り 2）
- P1 の W1（REPORT 6 節）: test の overall mAP は検出塔単独 0.5085、空 0.5082・0.5050・0.5082、予測 0.5115・0.5080・0.5098、入れ替え 0.5080・0.5048・0.5084（seed 42・123・456）。
  w = 0.0018。予測 − 単独 +0.0013（中）、予測 − 空 +0.0026（外）、予測 − 入れ替え +0.0027（外）。val は +0.0056・+0.0035・+0.0036
- P1 の W2（REPORT 7 節）: 水準は空 1/10 倍、予測・入れ替え・正解 1/30 倍（seed 42 の val、andrew と同じ）。test の overall mAP（seed 42・123・456）は
  空 0.5107・0.5085・0.5100、予測 0.5065・0.5080・0.5115、入れ替え 0.5101・0.5085・0.5093、正解 0.5163・0.5112・0.5125（seed 123 は andrew の採点）。
  w = 0.0011（p1_w2/w.json）。予測 − 空 −0.0011（中）、予測 − 入れ替え −0.0006（中）、予測 − 単独 +0.0002（中）、正解 − 空 +0.0036（外）、正解 − 予測 +0.0047（外）、空 − 単独 +0.0012（外）。
  signature class AP は 単独 0.6513、空 0.6533、予測 0.6584、入れ替え 0.6518、正解 0.6665（平均。判定には使わない）
- 学習なしの確かめ（REPORT 8 節）: 修正 3「進まない」（probe/REPORT.md 2 節）。修正 11 は規則 2・3「差が出る」（2b − 2a 最大 +0.0046、絞る +0.0059）、規則 1 は 1b・1d とも「無い」
  （1b は保留。probe2/REPORT.md 1〜3 節）。修正 12「上がらない」（最高 +0.0021、5.3 節）。修正 13 の test（検出塔単独 0.5085 との差、6.2 節）:
  2a 予測の平均 +0.0039、2b +0.0033、3_sig +0.0008、枠 19 次元 +0.0020・275 次元 +0.0023（seed 42 だけ）。test に規則は置かれていない

## 5. 起票者の誤り

1. asserted_without_measuring: SPEC 0.3 の 3 は PR 331 の分岐（dfb491ec）が phase0 に統合されていないと書いたが、origin/phase0 に含まれていた（audit:47）。Task A の 5 の取り込みは要らなかった
2. self_contradiction: SPEC 5 節の予測 5 は「構成が半分を超える」と書き、根拠は run の数（51 本中 48 本）。構成で読むと 20/48 で外れ、run で読むと 92/144 で当たり（REPORT 5・9 節）
3. asymmetric_comparison: 修正 12 は上限を記録の +0.034 と並べよとしたが、+0.034 は予測の全件のクラスを書き換える直し方で、対象と直し方が違う（audit:620-621）
4. asserted_without_measuring: 修正 13 は時間ヘッドの中間の test が在る前提で、作り直しも持ち込みも認めていなかったが、どこにも保存されていなかった（audit:640-641）。利用者に諮って CPU で作った（audit:648）
5. self_contradiction: 修正 6 の問いは水準単位だが、利用者の条件の文は 1 倍の三本だけを数えた（audit:473）。字面どおりでは同じ水準の入れ替えの腕だけが 8 epoch まで回る（結果として止めた run は無い、audit:539）

## 6. 逸脱

- （判断）preflight を通る前に GPU を使わない Task A〜C を進めた（GPU の埋まり、利用者の回答、audit:21-32）。hold3.py 6 本は利用者の指示で止め（audit:86-98）、GPU の実験が全て終わった 12-12 10:37 に各 GPU 2 本（約 36% ずつ）を立て直した（audit:779-781）
- （環境）IP 直指定の SSH は拒まれ、別名 andrew で通った。known_hosts は変わらない（audit:36-38）。試しの ZeroDivisionError、W&B の資格の読み忘れ、.venv-relation-detr の未有効化は値の出る前に止まった（audit:110-112、130-131）
- （判断）extract_det_signals.py（scripts/、allow_write の外）に --allow-test・--task-id を足し、test では正解の枠を読まないようにした（audit:62、127-128）
- （判断）T→P の test の一回目は決定論の設定なしで採点（seed 123 の val 0.8322 対 記録 0.8317）。道具を直して採点し直し、一回目 39 件は repo の外へ移した。一回目の値は見えている（audit:211-224）
- （判断）pytest を始める前に測り忘れ、起点 8eb7a132 と 1398cee7 を worktree に取り出して後から測った（audit:226-236）。終わりは ddef5967 で測った（audit:745-748）
- （判断）計画の todo が W1 の勾配の届かない空の腕を二重に数えた（237 → 234、audit:153-155）。collect の KeyError を直した（audit:186-187）。c の手計算 Edit を 0 → 50 に直した（audit:67）
- （判断）修正 1 の延ばし方: 最初から 8 epoch、seed 456 は 4 epoch を回さない、同じ名前で置き場を分けた（audit:256-264）。最初の 4 epoch は元の run と一致しない（差の最大 0.00027〜0.00131、audit:296-298）
- （判断）修正 2 の同点・順序・先回り・埋め（audit:275、286、311-321）。見張りの誤検知を直した（audit:308-310、460）
- （判断）修正 3 の S1 の定義・seed の平均・test を読まない手段・GPU0 の使用（audit:335-354、363-372）。照合の基準 1e-2 を S1・S2 で満たさず（audit:376-378）、C を一段ずらす確かめを足した（audit:381-383）
- （判断）修正 4 の A は待ち行列を止め、配下の 6 本が一緒に終わった（audit:407-411）。W2 の学習範囲と学習率の基準は実装から決めた（audit:414-425）
- （判断）修正 6 の対象に入れ替えの腕（1 倍・1/10 倍）を含めた（audit:473）。凍結の確かめの代わりは学習前でも一致の割合 0.708（原因 UNKNOWN）で使わず、修正 6 の (3) の文を測った事実に直した（audit:481-490）
- （判断）修正 7 の (2)(3) は実行者の判断で、修正 8 で取り消した。回した run は無い（audit:494-496、505-506）
- （判断）修正 9 で一枚 5 本まで詰める pack に替えた（audit:516-527）
- （環境）W2 の学習は bengio で決定的でない。同じ設定の 4 epoch と 8 epoch の run の 1 epoch 目の val の差は最大 0.0012。原因は未確認（audit:532-536）
- （判断・誤り）見込みと速さの誤報: 16:04 の 2 時間のずれ（audit:453）、22:28 の速さの過大（audit:521、528-530）、seed 456 を 4 epoch とみて約 5 時間早すぎ（audit:555-558）、
  SAT_N（audit:627-629）、一本の速さ min(合計/本数, 2.9)（audit:661-665）。12-12 09:42 に入れ替えの腕 seed 456 は学習前が選ばれる見込みと書いたが ep0 が選ばれた（学習の記録の一行から推した、audit:759-761）
- （判断・誤り）計画の epochs 欄の「ほかは 8」が修正 5 の列挙より広かった（audit:549-551）。利用者に問い、修正 10 になった（audit:561-564）
- （判断・誤り）外側の 1/30 倍を見込みの式（RATE_REF）の誤りで GPU1 の 5 本目に載せた。起動直後に止めて aborted へ移し、GPU0 に載せ直した（audit:565-573）
- （判断）修正 11 の logit の読み・窓・表・D0-INST-UQ・PCA 64（audit:589-596、604-606）。修正 12 の上限二通りと +0.0050・+0.0080 の併記（audit:620-624）
- （判断・誤り）修正 11 の初回は交差適合の D0 の並びを train と同じとみて assert で止まった。値の出る前で、名前で並べ直した（audit:597-599）
- （判断・誤り）枠ごとの比べの C の格子の下端を 12-10 より狭くし、端を選んだので 1e-3・1e-4 を足して回し直した（audit:601-603）
- （判断・誤り）待ちの道具の pgrep -f が自分の命令の行に一致して終わらなかった（二度、値に影響なし、audit:625-626）
- （判断）修正 13: 時間ヘッドの中間の test は利用者の決定で CPU の順伝播で作った。枠ごとの当てはめは保存しておらず、同じ材料・同じ C で当て直した（audit:640-650、643）
- （判断・誤り）2026-12-11 18:45 JST、待ち行列の命令を実行基盤の TaskStop で止め、W2 の外側の 4 本を一緒に止めた。最初から回し直し、待ち行列を setsid・nohup で外へ出した（audit:666-679）
- （判断・誤り）回し直した run で前の run の first4 の写しを読み、22:50 に誤った値を書いた。23:40 に直した。最後の選定は影響を受けない（audit:693-704）
- （判断・誤り）andrew の seed 123 の 1/30 倍の run を、andrew の分岐を読まずに「要る」と伝えた。既に終わっていた（audit:719-723）
- （判断）W2 の test は対の道具の新しい版で採点した。採点の経路の陽性対照で seed 456 の学習が数分遅れた（audit:724-735）
- （判断）W2 の seed 123 の test をどちらのホストで採点するかを利用者に問い、答えの無いまま予告どおり各ホストが自分の seed を採点する形で進めた（andrew は自分で採点を始めていた、audit:762-763、769-773）
- （判断）audit の冒頭の二行の時刻は UTC だった（JST で 12-09 04:00・04:10）。元の行は書き換えず注記した（audit:739-741）
- （判断）修正 1〜13 を受け取った（修正 9 は andrew の知らせを利用者が渡したもの、ほかは利用者の決定。修正 7 は修正 8 で取り消し。spec.yaml meta.amendments、audit:244-247、268-272、330-333、404-406、438-443、463-466、492-494、503-506、510-515、561、575-578、614-616、631-633）

## 7. 想定外・UNKNOWN

- 省いた組: T→P は無し（W1 の勾配が届かない空の腕 3 構成は SPEC 2.5 節の規則で 1 倍だけ）。P1 W1 の学習率の探索は修正 4 で打ち切り（10 倍は未起動、REPORT 6 節）
- UNKNOWN: 凍結の確かめの代わりの不一致の原因（audit:487）、W2 の非決定性の原因（audit:535）、G3 の push の時刻
- 修正 3 の確かめ 2 件が不成立（入れ替えの対照が S1 を上回る、解き方の照合、audit:374-378）。修正 11 の 1b は保留（audit:597-598）
- val に一度も入らない動画は Fold A の test に無く、その副次の集計は作れない（SPEC 6 節）
- 判定の主の規則（動画単位の差と折りのブートストラップ）は本契約では当てていない。差は契約の定めた w との比べだけ

## 8. 送出

PR 338（https://github.com/takuya3h/m2/pull/338、base phase0、Draft でない）。task-report と task-release の結果は版管理の外（最後の応答）に書く。
