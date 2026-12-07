# RESULT — T-2026-12-07-vlm-frame-choice-answers-bengio

ホスト bengio（RTX A6000 × 2）。利用者の指示で生成の一部を ilya（RTX 6000 Ada × 2）と andrew（RTX A6000 × 2）でも並行して回した（逸脱 5）。
分岐 `feat/vlm-frame-choice-answers-bengio`（起点 origin/phase0 `8f3c0aac`）。時刻は UTC（JST は +9 時間）。
命令と出力は `audit.md`（`audit.md:L` で指す）、全値の表は `experiments/analysis/vlm_frame_choice_answers/REPORT.md`（記録から `tools/aggregate.py` が作る。手転記 0）。
答えと出力の原文は repo の外 `$S` = `/home/ubuntu/slocal2/stage2pilot_store/vlm_frame_choice_answers/` にだけある。

解決された参照: `inject_verbatim` の 3 節（`conventions#prohibitions`・`#issuer_cautions`・`#folds`）は `context/conventions.md`（`2d946b07` = `conventions_rev`）の原文のまま適用した。
`inputs.data.split_files`（`data/splits/ego_train.txt`・`ego_val.txt`）と test.json は参照しなかった（audit.md:65）。`meta.created_from` と `conventions_rev` は起点の実測値に差し替えた（audit.md:24）。

## 1. 判定

- verdict: **pass**。Fold A の train 10,580 枚・val 1,904 枚（計 12,484）の全フレームに答えがあり、andrew の受け取りの場所へ 14 ファイルを送って sha256 と行数が全件一致した。完了判定 a〜h はすべて満たした（h は 7 節）
- 解析の失敗が 2,747/12,484（22.0%）と多い。SPEC「想定外」のとおり、プロンプトも読み取りの規則も直さずに数えて報告する（3 節、8 節）
- G1 pass（audit.md:29-65）: 画像は 12,484/12,484 枚が実在した。重みは ilya から写し、32 ファイルの sha256 が目録と一致した。実行環境（vLLM 0.34.0）は bengio で動き、GPU の compute は 0 件だった。andrew へは ssh と rsync で届く。受け取りの場所は起動の時点で未定で、SPEC 5 節のとおり保留した
- G2 pass（audit.md:78-93）: 形の指示の版 0 で 30 枚中 29 枚が決まった形で返った。プロンプトの sha256 `976c9b20…f599` を固定した

## 2. 完了判定（SPEC の表）

| # | 実測 | 空振りでないことの確認（実測） |
|---|---|---|
| a | 乙（工程注釈のある全フレームの manifest）の Fold A: train 10,580、val 1,904。工程 CSV との集合差は両方向とも 0（audit.md:60-61） | 動画 09 は 672、存在しない 99 は 0。乙から 1 件抜くと差 1（audit.md:63） |
| b | 12,484 行。欠け・余り・重複・範囲の外・印の不整合はすべて 0。解析の失敗 2,747 に印 1（audit.md:148） | 範囲の外の番号（A1 に 5）を入れた写しで、範囲の外 1 を検出して落ちた（audit.md:148） |
| c | val の等間隔 50 枚の一致の割合: A4 0.78、ほか 11 問 0.80（audit.md:146、REPORT §3） | 二回目の一枚を全質問で書き換えた写しで 12/12 問が下がった（audit.md:146） |
| d | 読んだ動画 = Fold A の train・val 12 本と 17〜21。範囲の外 0。ilya は 13〜15、andrew は 12 だけ（audit.md:139,149） | 04 を混ぜた一覧で `["04"]` を検出（audit.md:149） |
| e | andrew に 14 件（定義 1、CSV 12、完了の印 1）。sha256 と行数が 14/14 一致。andrew の側を独立に `sha256sum` で取った照合も 14/14（audit.md:145,150） | 一行欠いた写しの sha256 は合わない（audit.md:150） |
| f | 本契約の変更と新しいファイルに画像も答えの形の行も無い。追跡下のフレームの画像 0 件（audit.md:151） | 答えの形の行を持つ試しのファイル（commit しない）と、画像の名前を拾った（audit.md:151） |
| g | 一時の作業ツリー（HEAD）で violations 0（audit.md:155）。作業ツリーのままでは他の契約の未追跡 67 件が出る（audit.md:154） | permitted に本契約の出力先 `experiments/analysis/vlm_frame_choice_answers/` が現れた（audit.md:155） |
| h | PR takuya3h/m2#325。base `phase0`、Draft でない（audit.md:156） | `gh pr view` の応答の `baseRefName`・`isDraft` で読んだ（audit.md:156） |

## 3. 実測

- **対象**: 12,484 枚（train 10,580 = 01:999 02:529 03:1,363 06:1,447 08:1,591 11:865 12:619 13:843 14:1,858 15:466、val 1,904 = 09:672 10:1,232）。起票者の値（甲 9,657 / 1,515）は乙に含まれる。乙と甲の差は train 923、val 389（audit.md:58-62）
- **モデルと生成**: Qwen/Qwen3.8-27B（revision `37561816…`、apache-2.0、32 ファイル 55,586,107,015 バイト）。vLLM 0.34.0、BF16、テンソル並列 2、seed 42、temperature 0、max_tokens 256、思考の出力は無効、guided decoding なし。三台の `generation.json` は同じ内容（audit.md:139）
- **所要**: バッチの生成時間の和 6.31 時間（一枚あたり平均 1.820 s）。台ごとの一枚あたりは bengio 1.913 s（8,698 枚）、ilya 1.496 s（3,167 枚）、andrew 2.171 s（619 枚）。壁時計は 07:32〜12:24 UTC（4 時間 52 分）。bengio だけなら 14:20 UTC 頃と見積もっていた（audit.md:108）
- **GPU の記憶量の最大**（GPU 1 枚あたり、容量 49,140 MiB。REPORT §4）
  - 生成の間: bengio 42,279 MiB、ilya 42,393 MiB、andrew 42,182 MiB
  - 形の確かめの間: bengio 42,553 MiB
- **解析の失敗**: 2,747/12,484（train 2,370/10,580、val 377/1,904）。理由と件数は次のとおり（audit.md:152）
  - `keys` 2,152: 空白つきの鍵（`" A1"`）で、空白を除けば 12 の記号がそろい値も範囲の中のもの 1,895、同じく値に範囲の外があるもの 19、数字の鍵 236、その他 2
  - `range:A2` 548: 3 択の A2 に 4 と答えた
  - `json` 47
  - 拒否の文は 0 件
- **「見えない、判断できない」の割合**: train で 0.000（A1・H3）〜0.058（A6）、val で 0.000〜0.091（A6）（REPORT §2）
- **繰り返しの一致**（val 50 枚、一回目は本番の答え）: 両方とも読み取れた 40 枚、一回目だけの失敗 9、二回目だけの失敗 8。分母 50 の一致の割合は 0.78〜0.80。両方の成功 40 枚の中では 11 問が 40/40、A4 が 39/40（REPORT §3）
- **送り出し**: ssh と rsync で bengio から `andrew:/home/ubuntu/slocal2/stage2pilot_store/reclass1_offline_ptower_folda/vlm_answers`（逸脱 4）へ送った。動画ごとに自動で送り、最後に DONE.json を送った（12:24:48 UTC）。保留の記録が 4 件ある（受け取りの場所が決まる前の分）。照合は 14/14 一致（audit.md:101-102,145）

## 4. 起票者の誤り

1. asserted_without_measuring — SPEC 0.3 の 2 は「前回の生成の道具は phase0 に統合されていない」と書いていたが、実測では origin/phase0 に在った（PR #323、2ee5f7bd）。土台として読んだだけで、実行に害は無かった（audit.md:37）
2. self_contradiction — SPEC 2 節は「現行の工程塔が使うフレームの集合」と言いながら、添えた件数（9,657 / 1,515）は術具注釈もある甲の集合の値だった。読みが二つに割れ、利用者は乙を選んだ。その結果、甲で書かれた andrew の契約の G3 の集合差で、余分 543 件（4 本の時点）が出て andrew が問い合わせた（audit.md:58）
3. check_does_not_check — 形の確かめは別の動画（17〜21）の 30 枚だけで行う指定だった。その 30 枚では失敗が 1/30 だったが、本番の Fold A では 2,747/12,484（22.0%）になった。確かめが対象の分布での形を検証していなかった（audit.md:85,99）

## 5. 逸脱

1. judgement: task-start の前の汚れ（他の契約の未追跡 49 件）は、利用者の「片付けやってほしい」を受けて処理した。task-start の間だけ 2 ディレクトリを `.git/info/exclude` で除外し、直後に戻した（49/49 の sha256 が一致）（audit.md:8-15）
2. judgement: 形の指示を 2 回直したところ、どちらも失敗が増えた（8/30、30/30）。そのため実測で最良の版 0（1/30）を固定した。読み取りの規則は緩めていない（audit.md:86-90）
3. judgement: 対象のフレームの集合は利用者の選択で乙にした（spec.yaml の amendments 3 件目、audit.md:58）
4. judgement: 受け取りの場所への利用者の回答は「`~/slocal2`」だった。その下で、andrew の契約の道具が読む `…/reclass1_offline_ptower_folda/vlm_answers` を送り先とした（直下では受け取り手が読めないため）（audit.md:100）
5. judgement（利用者の指示）: 生成の後半を ilya と andrew の GPU でも並行して回した（amendments 4・5 件目）
   - ilya と andrew には新しい置き場だけを作り、道具の写しと実行環境を送った。andrew には bengio の重みの写しも送った
   - 画像は送っていない。各台の自前の写しで、動画 11〜15 の 4,651 枚の sha256 が一致することを確かめた。ilya の重みは読むだけで使った
   - ほかの台の出力の原文は、終わった動画だけを bengio へ取り込み、bengio から送った（audit.md:105-131）
6. environment: ilya と andrew では、GPU 間の通信の初期化か、vLLM の独自の all-reduce の中で生成が止まった（GPU 間は PHB）。この二台だけ `NCCL_P2P_DISABLE=1` と `disable_custom_all_reduce` で回した。bengio は既定のまま。台と GPU の型と集計の経路が動画によって違う（audit.md:120-122,128-130）
7. judgement: andrew の 12 を無駄にしないため、bengio の generate を 11 の送り出しの後で止めた（rc 143）。その間に repeat を回し、12・13 の取り込みの後に generate を起動し直して締めた（audit.md:131,135-138）
8. judgement（実行者の誤り）: andrew への重みの送り出しで `.gitattributes` が漏れ、照合を 3 回行った。andrew の 1 回目の起動の止まりに 44 分気づかなかった。最初のバッチの確認を省いたためである（audit.md:129）
9. environment: forbidden-check は追跡外のファイルも数えるため、他の契約の未追跡 67 件で fail になった。本契約の成果を commit したうえで、一時の作業ツリーで回した（audit.md:154-155）

## 6. 想定外・UNKNOWN

- 解析の失敗の多さ（22.0%）。形の確かめの 1/30 との差の原因は確かめていない（UNKNOWN）。出力の原文は `$S/raw/` に全件ある。読み取りの規則を変えれば、生成をやり直さずに読み直せる（8 節）
- 台による答えの違い: 同じフレームを二台で生成した組は無い。台（GPU の型、集計の経路）が答えに与える影響は UNKNOWN。動画ごとの生成の台は REPORT §5 にある
- 繰り返しの一致の不一致 10 枚は、すべてどちらかの回の解析の失敗が理由である。同じ台・同じ設定でも、バッチの組み方が違えば出力が変わる
- andrew の契約の G3（`vlm_signals.py check`）は本契約では回していない。andrew の判定は andrew の契約が行う
- andrew の `.sync-pause` は別の契約（T-2026-11-26-vlm-caption-signal-pilot）の所有の記録を持つ。andrew の分岐は別で、本契約は触れていない（audit.md:46）

## 7. 送出

- PR: takuya3h/m2#325（base `phase0`、head `feat/vlm-frame-choice-answers-bengio`、`isDraft: false`、audit.md:156）
- `make task-report`: 終了コード 0（verdict `pass`、`n_issuer_defects` 3、`report_sha256` `d331b9ce…`、12,365 B、`replaced_blocks` 0、commit `eaeff83c` の後に送出、audit.md:157）

## 8. 申し送り

- 解析の失敗のうち 1,895 件は、鍵の前後の空白だけが崩れていた。空白を除けば 12 の記号がそろい、値も範囲の中である。読み取りの規則を変えて読み直すかは、利用者か起票者が決める。変えるなら版を分けた別のファイルにする
- ilya と andrew に作った置き場は残っている。ilya と andrew の `…/vlm_frame_choice_answers_runtime/` と `stage2pilot_store/vlm_frame_choice_answers/` で、andrew には重み 52 G と環境 9 G、各台の出力の原文と答えがある。消すかは利用者が決める
