# RESULT — T-2026-12-09-dia-p2t-offline-test-andrew（andrew）

命令と出力は `audit.md`（行番号で指す）。全ての腕の表は出力先の `REPORT.md`（P2L、W1）と `W2_REPORT.md`（P1、W2。契約の修正 4）。
値は記録から道具（`tools/aggregate.py`、`tools/w2_aggregate.py`）が書いたもので、手で写していない。

## 1. 判定

- verdict: pass。関門 G1 pass（材料は全て andrew に在る。audit 38-45）、G2 pass（b〜h の対照が両方向で働く。audit 47-64）、
  G3 pass（受け取った信号 21 本の hash・フレームの集合・次元・seed が印と一致。audit 81-88）
- 契約の修正は三件を受け取った（spec.yaml の meta.amendments）: 修正 1（学習の長さの延長）、修正 2（W1 の interface の学習率の探索。修正 4 で打ち切り）、
  修正 4（P1 の W2。seed 42・456 は bengio、seed 123 は andrew）

## 2. 完了判定

| # | 実測 |
|---|---|
| a | a_materials.json: train 9,657・val 1,515・test 4,265 枚、欠け 0、動画は Fold A と一致。検出塔の sha256 30d199b1… が記録と一致。動画 04 で 1,329 件、存在しない 99 で 0 件（audit 38-41） |
| b | 足した選択肢を指定しない試走が直す前と一致。塔単独の val 0.7273450248（記録との差 +2.5e-08）。1e-6 ずらした写しは 3 指標とも不一致（audit 49-52） |
| c | P2L・P1 とも学習前の val の予測が塔単独と score・枠・ラベルで差 0。最後の層を乱数にすると P2L 0.7270508・P1 0.7289983（audit 55）。W2: andrew の 22 本で学習前の val の mAP が塔単独と一致（w2_checks.json）、予測の完全一致は波 7 の 6 本で確かめた（audit 210）。bengio の 26 本は学習前の予測が塔単独と丸めで一致（bengio の checks.json、読むだけ）。test でも学習前を選んだ W2 の空・入れ替え（seed 123）が塔単独と 3 指標とも浮動小数で一致（audit 242, 244） |
| d | W1: 学ぶ名前の集合 = phase_iface.*、検出塔の名前を一つ混ぜると不一致（audit 56）。W2（修正 4 の E）: 学ぶ集合が定義と一致（34 テンソル、1,949,139）、定義の外を一つ混ぜると不一致、定義の外の hash は全 run で前後一致（audit 198、w2_checks.json 22 本合格） |
| e | 作り物 7 件が期待どおり（学習前が最良・最後が最良・丸めの同点は早い方など。audit 57）。主の run は全て学習前と各 epoch の val から最良を選んだ |
| f | 取り違え 1・工程に合わない 1 の作り物で (1,1,1)、足切りの下を足しても (1,1,1)、どちらも無い作り物で (0,0,0)（audit 58） |
| g | 入れ替えの信号は多重集合が予測と一致、対応が変わった割合 train 1.0・val 0.99868・test 0.99977。予測そのものでは 0.0（audit 59, 85） |
| h | 21 本のバイト数と sha256、record.json 3 本、repo の項目 4 件が印と一致。一バイト変えた写しは不一致（audit 59, 83） |
| i | order_check.json: 主の採点 17 本（W1 13、W2 4）で選定の記録の commit が採点の開始より前で push 済み、各一度（each_once True）。選定の記録が無いと score.py が拒む（audit 61, 245） |
| j | 同じく j_ok True。W1 は w（入れ替えの腕）の記録が予測の腕より前、W2 は w（空の腕）の記録 6cc4dfc5 が予測・入れ替え・正解の腕より前。順序を逆にした作り物で落ちる（W2 の入れ替えの作り物を足した。audit 245）。bengio の 6 本も w の記録 a350f51b（10:13:06）の後に開始（10:13:24。audit 246） |
| k | plan_diff.json: 計画 70 本、完了 44、止めた 10・起動しない 16 は一覧に在る、計画にあって完了しない 0（empty True）。一件外すと差 1（audit 62, 245） |
| l | make forbidden-check: status pass、violations 0、permitted 112 件（本契約の出力先）。出力先に frame_ids・image_id の値は無く、200 KB を超えるファイルも無い |
| m | gh pr view の応答: number 339、baseRefName phase0、isDraft false、state OPEN |

## 3. 実測

- 材料は全て andrew の既存の置き場（bengio から写したのは工程塔の信号 21 本と印だけ。audit 83）。検出塔は
  `experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth`（sha256 30d199b1…）。置き場は `/home/ubuntu/slocal2/stage2pilot_store/dia_p2t_offline_test`
- 道具に足した選択肢（指定しなければ従来どおり）: train_t1b.py `--save-trainable-each-epoch`（audit 49）、run_arm.sh の DIA_EPOCHS・DIA_TRAINABLE・
  DIA_DET_LR・腕 gt（audit 196）、score.py `--order-override`（audit 113）と MS-Deform-Attn の拡張が無ければ採点しない検査（audit 212）
- 装置: RTX A6000 × 2（49,140 MiB）、torch 2.1.2+cu118、MS-Deform-Attn の CUDA 拡張あり。一 epoch 4,809 step
- 所要: W1 は一枚に二本で 2.9〜3.0 it/s、4 epoch の run 一本 2 時間 11〜13 分（audit 104-106）。W1 の 8 epoch の延長と W2 は一枚に最大五本（利用者の決定）
- W2 の学習は非決定的（同じ設定の試走どうしでも epoch 0 の重みが 34 個中 5 個しか一致しない。audit 228-229、w2_determinism.json）。W1 は決定的
  （8 epoch の run の epoch −1〜3 の val が 4 epoch の run と全桁一致。audit 177, 220）

## 4. 結果

**P2L・W1（REPORT.md）**。test の overall mAP（三つの seed の平均）: 塔単独 0.508521、空 0.508521（三つの seed とも塔単独と一致）、
予測（交差適合なし）0.511226、予測（交差適合あり）0.510162、入れ替え 0.508636。w（入れ替えの腕の標本 SD、test）= 0.0000618。

| 予測の腕 | − 塔単独 | − 空 | − 入れ替え | signature の − 塔単独 |
|---|---|---|---|---|
| 交差適合なし | +0.002705（外（正）） | +0.002705（外（正）） | +0.002590（外（正）） | +0.002650 |
| 交差適合あり | +0.001640（外（正）） | +0.001640（外（正）） | +0.001526（外（正）） | +0.003636 |

- 読み（SPEC 6 節）: 二つの予測の腕とも「改善した」「フレームに対応した推論結果が効いた」。ただし w は 0.0000618 と小さく、全構成でまとめた w（test）は
  0.000451（§5 の起票者の誤り 1）。この w でも上の差は全て w を超える
- 主の run 12 本のうち学習前が選ばれたのは 3 本（空の三つの seed）。予測の当たり外れ（SPEC 5 節）: 1〜4 当たり、5 外れ（交差適合なしで signature の差
  +0.002650 が overall の差 +0.002705 より小さい）

**P1・W2（W2_REPORT.md。修正 4）**。水準（seed 42 の val で選んだ。audit 238）: 空 1/10 倍、予測・入れ替え・正解 1/30 倍（四つとも端の 1/10 倍から外側を一度足した）。
test の overall mAP（三つの seed の平均。seed 123 は andrew、42・456 は bengio の採点）: 塔単独 0.508521、空 0.509738、予測（交差適合なし）0.508683、
入れ替え 0.509313、正解 0.513352。w（空の腕の三つの seed の標本 SD、test）= 0.0010971。bengio が独立に書いた w と全桁一致（audit 243）。

| 差 | test overall mAP（読み） | test signature の差 |
|---|---|---|
| 予測 − 塔単独 | +0.000162（中） | +0.007035 |
| 予測 − 空 | −0.001055（中） | +0.005112 |
| 予測 − 入れ替え | −0.000630（中） | +0.006605 |
| 正解 − 塔単独 | +0.004831（外（正）） | +0.015132 |
| 正解 − 空 | +0.003614（外（正）） | +0.013209 |
| 正解 − 予測 | +0.004669（外（正）） | +0.008097 |

- 読み: W2 の予測の腕は「判定できない」（三つの差とも |差| ≤ w）。正解の腕は塔単独と空を w を超えて上回る。signature class の AP は予測の腕でも
  三つの差が正（副指標。判定に使わない）
- W2 の空の腕は seed 123 で学習前（= 塔単独）、seed 42・456 で学習後（epoch 1・0）が選ばれ、w には「学習前を選んだか」の違いも入る

## 5. 起票者の誤り

1. asserted_without_measuring: SPEC 2.4 節は「w は学ぶ対照の腕（入れ替え）から出す」とし、入れ替えの腕が seed の揺れを代表すると測らずに置いた。
   実測では入れ替えの腕は塔単独からほとんど動かず SD 0.0000618、予測（交差適合なし）の SD 0.000885 の約 1/14。指示どおりでは w が小さく、全ての差が「外」になる
2. check_does_not_check: 完了判定 j は「w の記録が予測の腕の test より前」だけを求める。修正 4 で w を空の腕から取ると、入れ替えと正解の腕の順序が
   検査されない。order_check.py を W2 では空以外の三つの腕に広げた（audit 245）

## 6. 逸脱

- 利用者の指示（12-09 10:1x「選定の記録を commit する前に読まない規則、無視して」）で途中の test を読んだ。4 epoch の予測の腕は w の前に採点（主ではない。audit 111-113）
- 初回の test 9 本は MS-Deform-Attn の拡張なし（代わりの実装）で計算されていた。利用者の決定で塔単独・空 42・123 を拡張ありで採点し直した（一度の規則から外れる。
  元の記録は scores/test_fallback/。audit 210-214）。順序の記録は「入れ替え（13:02）の後に塔単独と空（13:54）」になる
- 延長の波 4 がセッションの終わりと一緒に止まり（15:34）、最初から回し直した（出力は runs/*.killed-1534。audit 139-141）
- 並べ方: 利用者の決定で一枚に最大五本。W2 は「同じ seed は同じ並べ方」を緩め、波ごとに一枚 1〜5 本。20:38 以降の run は expandable_segments（audit 216, 224-226, 236）
- W2 の run は利用者の決定で最初から 8 epoch（audit 216）。波 7（4 epoch）は引き金の判定に使った別の実現で、主は 8 epoch の run（非決定性のため一致しない。audit 229）
- 先回りの波 12〜14（利用者の決定「先に回す」「今すぐ回す」）。波 13（seed 123 の空 d30）は空の腕が d10 に決まったので使わない（audit 233-236）
- 波 13 を計画の GPU0 で起こしてしまい、約 20 秒（学習の step の前）で止めて GPU1 で起こし直した（audit 235）
- 12-11 18:25 に「入れ替えは d30 に確定」と伝えたのは止まった run の途中の値に拠っていた。bengio の回し直しの後に取り消した（audit 237）
- seed 456 は修正 4 の C で「先に空いたホスト」とされ、先に空いたのは andrew だったが、利用者の答えが無いまま bengio が回したので andrew では回さなかった（二重の学習を避けた。audit 238）
- W2 の test の分担（andrew は seed 123、bengio は 42・456）は bengio の道具から読み取り、利用者の答えを待たずに進めた（audit 239）
- 走っている run_arm.sh を書き換えかけ、/proc の実体へ書き戻した（audit 124-125）。空のファイル tasks/T-2026-12-11-placeholder を作り repo の外へ移した（audit 231）
- 空の腕の test の一回目は相対の経路で落ちた（予測の前。何も作られていない。audit 241）
- W&B には記録しない（SPEC 1 節が外への送信を push・PR・task-report に限る。audit 105）
- 試験の件数は始めに測っておらず、始点（8eb7a132）と報告の前の HEAD の中身を同じやり方で取り出して測った（§7）

## 7. 想定外・UNKNOWN

- 省いた組: なし。修正 2 の探索の run は修正 4 の A で止めた 10 本・起動しない 16 本（stopped_runs.json）。選定に使わない
- 試験: 始点 8eb7a132 と報告の前の HEAD 6e7d6cd1 を `git archive` で取り出し、同じ命令（`pytest tests/ --continue-on-collection-errors`）で回した。
  どちらも 12 failed・1 error（収集の失敗。版管理の外のファイルが無い）・1,028 passed で、失敗の一覧も同じ。二つ GPU の DDP の試験は二つの試験を並べて
  回したため止まり、自分のプロセスとして止めた（どちらも失敗に数えた）
- 動画単位の対の差とブロック・ブートストラップは、本契約の読み方の規則（w に対する読み）に無いので測っていない
- val に一度も入らない動画は Fold A の test に無いので、その副次の集計は作れない。w は seed の揺れだけを含み、言えるのは Fold A の test の三本（04・05・07）について
- P1 と P2L はホストと学習範囲が違う。型どうしの差を処置の差として読まない（塔単独の test は andrew と bengio で同じ 0.5085214694781）

## 8. 送出

- make forbidden-check: exit 0（status pass）
- PR: https://github.com/takuya3h/m2/pull/339（base phase0、Draft でない）
- make task-report: 送った後の終了コードは最後の応答に書く（送信は commit の後に行うため、この行には書けない）
