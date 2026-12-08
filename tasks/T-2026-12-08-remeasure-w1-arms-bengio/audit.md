# audit — T-2026-12-08-remeasure-w1-arms-bengio

ホスト bengio（`hostname` = Bengio、RTX A6000 × 2、CPU 24、記憶 125 GiB）。時刻は JST（ホストの時計は UTC）。
`$S` = `/home/ubuntu/slocal2/stage2pilot_store`、`$O` = `$S/remeasure_w1_arms_bengio`（本契約の repo の外の置き場）。

## 0. 始める

### 0-1 状態の判定（2026-12-08 06:3x）

    $ git branch --show-current → feat/vlm-frame-choice-answers-bengio
    $ git branch --list feat/remeasure-w1-arms-bengio → 無し。ls-remote → 無し。git log --all -- tasks/<id> → 無し
    $ python3 scripts/task_start_classify.py（比較先 origin/phase0 01d7cfce）
    → 追跡下の変更 0、未追跡・起点に在り中身が同じ 22（通す）、未追跡・起点に無い 49 → 分類: 止める

止めた 49 件は全て `experiments/` の下（禁止領域、計 428K、どの分岐でも追跡されていない、最終更新 2026-11-11）:
`experiments/analysis/stage2_pilot_viz/tools/*.py` 41 件、`experiments/analysis/stage2_slides_qual/tools/*.py` 8 件。

### 0-2 汚れの扱い（利用者の選択）

- 選択 1（禁止領域外の未追跡を退避して一度だけやり直す）: 退避の対象 0 件（49 件すべて禁止領域）。何も移していない。
  task-start をやり直し → 同じ 49 件で「分類: 止める」、`make: *** [Makefile:213: task-start] Error 3`。状態は変わらず
- 選択 4（利用者の選択）: 分類で「phase0 に無い」と出た 2 ディレクトリを `.git/info/exclude` の末尾に足した。作業の間も残す
  （手順書の規則で足してよい経路。戻し方は 2 行を消すだけ）

      experiments/analysis/stage2_pilot_viz/tools/
      experiments/analysis/stage2_slides_qual/tools/

  再分類 → 「分類: 通す」

### 0-3 task-start

    $ source .venv/bin/activate && source scripts/load_env.sh && make task-start TASK=T-2026-12-08-remeasure-w1-arms-bengio
    [task-start] 分類: 通す（未追跡・起点に在り中身が同じ 22 件を通す、起点に無い 0 件）
    [task-start] 分岐を作成: feat/remeasure-w1-arms-bengio（起点 origin/phase0）
    [task-start] .sync-pause を作成（報告まで終えたら make task-release TASK=T-2026-12-08-remeasure-w1-arms-bengio END=complete）
    OK   T-2026-12-08-remeasure-w1-arms-bengio
    [task-start] 完了。

目印は「作成」（この契約が置いた）。中身は `task_id=T-2026-12-08-remeasure-w1-arms-bengio`、`branch=feat/remeasure-w1-arms-bengio`。

### 0-4 検証とプリフライト

    $ make task-validate TASK=…   → OK（WARN なし）
    $ make task-preflight TASK=…  （1 回目）→ 6 PASS / 0 WARN / 7 SKIP / 1 FAIL。FAIL は P6 decisions_answered（未回答 1 件）

利用者に項目と GPU の現況を示した。GPU の現況（2026-12-08 06:3x、`nvidia-smi`）: 2 枚とも RTX A6000、使用 39 MiB・37 MiB / 49,140 MiB、
使用率 0%、compute プロセス 0 件。利用者の回答「そのプロセス切って進めていいよ」→ `meta.amendments` 1 件目に記録し、
`decisions_required` を空にした。

    $ make task-validate TASK=…   → OK
    $ make task-preflight TASK=…  （2 回目）→ 7 PASS / 0 WARN / 7 SKIP / 0 FAIL
      SKIP: P2 cuda_ext_loaded・P3 deterministic_flags（契約に記載なし）、P4・P5・P13・P14（exp のみ）、P12（解決する参照なし）

### 0-5 起点の実測（SPEC 0.3 の 6）

    $ git log -1 --format=%h -- runindex/              → 036d6a60（spec の runindex_commit 8f3c0aac と違う）
    $ git log -1 --format=%h -- context/conventions.md → 2d946b07（= conventions_rev）
    $ csv.DictReader の行数                            → index 2668・experiments 1347・verdicts 2067（spec の counts は 0・0・0）

spec.yaml の `meta.created_from` を実測に差し替えた（`meta.amendments` 2 件目）。

## A. 材料の実在と読み直し（Task A、G1）

### A-1 SPEC 0.3 の 1（前の二つの契約の PR）

    $ git log origin/phase0 --oneline
    4331c758 Merge pull request #327 from takuya3h/feat/reclass1-offline-ptower-folda
    5120e93d Merge pull request #325 from takuya3h/feat/vlm-frame-choice-answers-bengio

どちらも phase0 に統合済みで、本契約の起点 01d7cfce に含まれる。TO の選択肢（`tecno_head.py` の `causal`）、
`dp_model.MultiReceiver`、前の契約の道具（`experiments/analysis/reclass1_offline_ptower_folda/tools/`）が在る。

### A-2 SPEC 0.3 の 2（bengio の材料）

| 材料 | bengio | 備考 |
|---|---|---|
| 工程塔の保存済みの特徴（all_gap） | 在る `$S/T-2026-10-18-stage2-pilot-folda/efros_ptower/…/all_gap.npz`（122M） | sha256 c402e214d28d32c68b396fe84bbefefffdf7577d9550c421364543af78f172da = andrew の記録（前の契約の a_materials.json）と全桁一致 |
| VLM の出力の原文と前の版の答え | 在る `$S/vlm_frame_choice_answers/`（raw・answers・DONE.json） | |
| 検出塔の上位の枠（D0-INST-UQ、確定 val・交差適合 train） | 在る `$S/T-2026-10-18-stage2-pilot-folda/signals/{final,cf}/` | |
| 入れ替えの対応表（seed 42） | 在る `$S/T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle/mapping_{train,val}.json` | |
| グラフの型の材料（`grasp_hand_graph_t2p/graph/*`） | **無い** | 群 3・4・5 が使う |
| 把持塔 G3・手の塔 H4 の信号（`grasp_hand_graph/signals/raw`） | **無い** | グラフの材料の元 |
| 付け直した点数（rescored） | **無い**（前の契約の置き場 `$S/reclass1_offline_ptower_folda` が bengio に無い） | 群 2 の追加の腕 |

### A-3 andrew から読むための接続（実行基盤の拒否）

andrew の材料の一覧を読むだけの命令（`ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no andrew 'ls …'`、
known_hosts の前後の比較つき）は、実行基盤（Claude Code の自動モードの判定器）に拒否された（理由 Unauthorized Access）。
接続は起きていない。SPEC「実行基盤が操作を拒む: 回避せず、利用者に示して許しを得てから続ける」に従い、迂回しない。
GPU の学習を始める前に利用者に諮る。

### A-4 SPEC 0.3 の 3（GPU）

0-4 の現況のとおり。compute プロセス 0 件、記憶量を確保する処理は載っていない。

### A-5 SPEC §4 の読み直し（完了判定 a・b）

    $ .venv/bin/python experiments/analysis/remeasure_w1_arms_bengio/tools/reread.py --out experiments/analysis/remeasure_w1_arms_bengio/a_reread.json

- 入力: 本番の生成の原文 `$S/vlm_frame_choice_answers/raw/generate-976c9b20eb12a2fa/<動画>/part-*.jsonl`（12 動画、12,484 行、重複 0）。
  repeat・format の原文は読まない。前の版の答え `answers/*.csv` は読むだけ
- 規則: `json.loads` の後に鍵の前後の `" \t\r\n"` を除き、VLM の契約の `common.validate` と同じ検査（十二の記号、整数、範囲）。
  改行には CR も含めた（判断。実データで除いた後に同じ鍵になったフレームは 0）
- 前の規則を原文に当てた結果は前の版の答えと 12,484 件全て一致（値と失敗の印）
- 前の規則の失敗 2,747（json 47・keys 2,152・range:A2 548）＝ 記録の 2,747。新しい規則の失敗 852（json 47・keys 238・range:A2 567）。
  新しく読めた 1,895 ＝ 予測 5 の 1,895。新しく失敗になったもの 0。train 2,370 → 793、val 377 → 59
- b: 両方で読めた 9,737 件の答えの差 0。対照: 写しの答えを一件書き換えると差 1
- a の対照（合成の出力）: 鍵の前後に空白・タブ・改行を足した出力は前の規則で keys の失敗、新しい規則で読める。
  同じ形で A2 を 99 にした出力は新しい規則で range:A2 の失敗。数字の鍵は両方で失敗
- 出力 `$O/vlm_answers_v2_keystrip/`（12 本の CSV・questions.json の写し・REREAD.json）。一覧の hash（`sha256 名前` の行を名前の順に連結した sha256）
  **89ea694c140e402809353ee042053fcf842603c1236340dd5c7185d411f37b57**。ファイルごとの sha256 は `a_reread.json` の files_sha256

### G1

工程塔のフレーム特徴（sha256 が andrew の記録と一致、Fold A の train 9,657・val 1,515 に欠け 0）と VLM の出力の原文が bengio に在る → **pass**

## B. 実装と対照（Task B、G2）

### B-1 足したもの（既定の挙動は変えない。src/・scripts/ は変えていない）

| 道具（`experiments/analysis/remeasure_w1_arms_bengio/tools/`） | 中身 |
|---|---|
| `rw_common.py` | 置き場 `$O`、task_id、run の作成（前の契約の rc_common.new_run と同じで、置き場と task_id だけ本契約）。前の契約の rc_common の関数を読む |
| `reread.py` | §4 の読み直し |
| `signals.py` | D3-L2 の入れ替え、読み直した答えの数値化と入れ替え（前の契約の b_signals・vlm_signals build と同じ作り方）、完了判定 e |
| `to_train.py` | TO 単独。前の契約の `head_train.py` の main をそのまま呼び、run の置き場と task_id だけ差し替える |
| `w1_train.py` | 渡す腕（W1）。前の契約の `w2_train.py` の部品（Sig・build・evaluate）を使い、信号の置き場の表だけ差し替える。界面だけを学び、学習前（epoch 0）を候補に入れ、時間ヘッドの hash を前後で記録する |
| `b_controls.py` | 完了判定 c・d の対照（CPU） |

W1 の値: 学ぶ集合は `dp_train.apply_scope(model, "W1")`（受け取り手は学ばない）と `scope_report(model, "W1")` で照合。
学習率は界面の既定値 `dp_train.STOP` の 5e-4 × 倍率、wd 0.01、一定。平滑化 0.3。時間ヘッドは eval。「最後の一割」は切り上げ（L 50 で 5）。

### B-2 対照

| # | 命令 | 結果 | 逆向きの対照 |
|---|---|---|---|
| a | `reread.py` | A-5 のとおり | 合成の出力（A-5） |
| b | 同上 | 差 0 | 一件書き換えると差 1 |
| c | `b_controls.py`（CPU） | VLM の予測の腕を W1 で一 epoch 学ぶと時間ヘッドの hash は前後で一致、学ぶ集合は W1 の定義と一致 | 同じ腕・同じ学習率で W2 で一 epoch 学ぶと hash が変わる |
| d | 同上 | VLM・D3-L2 の 6 腕で、零初期化の学習前のロジットと受け取り手単独の差の最大 0.0、val の macro Jaccard も一致（0.512127） | 最後の層を乱数にすると入力のある腕でロジットが変わる（0.081〜0.177）。D3-L2 の空の腕はトークン 0 個で変わらない（0.0） |
| e | `signals.py` | D3-L2・VLM の入れ替え（train・val）: 値の集まりの hash が元と一致、対応表どおり、対応が変わった割合 train 1.0・val 0.9987 | 恒等の並べ替えでは 0.0 |

- c・d の受け取り手は確定の工程塔の時間ヘッドの重みを TO の構造で読んだもの（本番の値ではない。0.512 は対照のためだけの値）。
  本番の d は各 run の `init_equals_start_value` と `init_max_abs_logit_diff_vs_TO`、c は `head_unchanged` で全 run を測る
- e の D3-L2 の元の信号と対応表の sha256 は、前の契約の b_signals.json の記録と一致（same_inputs_as_prev_contract）
- VLM の数値化は 58 次元（選択肢 57 ＋ 失敗の印 1）。こちらの集合での解析の失敗は読み直しで train 1,959 → 468、val 272 → 18
  （前の版の数え方は前の契約の vlm_build.json と一致）

### G2

a〜e の対照が両方向で働いた → **pass**（グラフの型と「全部」は材料が無く未測定。材料が届いたら同じ道具で回す）

### A-6 andrew からの写し（B の後に行った。利用者の許可、2026-12-08 06:5x）

利用者に A-3 の拒否と材料を示し、選択「1（読むだけで写すことを許可）」を受けた。

    $ ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ConnectTimeout=15 andrew 'ls -la …; sha256sum …'   （読むだけ）
    $ rsync -L -t -e "ssh <同じ設定>" andrew:$S/grasp_hand_graph_t2p/graph/{D-CF,DGH-U-CF,DGH-CF}_{train,val}.npz $O/inputs/grasp_hand_graph_t2p/graph/
    $ rsync -L -t -e "ssh <同じ設定>" andrew:$S/reclass1_offline_ptower_folda/signals/d3/rescored_{train,val}.npz $O/inputs/rescored/
    → rc 0。8 ファイルの sha256 が andrew の側と 8/8 一致。known_hosts は接続の前後で同じ（cmp）

| ファイル | sha256（先頭 12 桁） | 備考 |
|---|---|---|
| D-CF_train / D-CF_val | 91b29184e3b9 / 95a6cd20197d | andrew では grasp_hand_graph/graph/D_* への記号リンク（-L でリンク先を写した） |
| DGH-U-CF_train / _val | 1cf2d53c45b5 / 67f1ae0e97c3 | 同上 DGH-U_* |
| DGH-CF_train / _val | 2911d85a47b7 / 5743b11465fa | 同上 DGH_*。前の契約の b_signals.json の source_sha256 と一致 |
| rescored_train / _val | 21ea9449a315 / 0f8e618006f4 | val は前の契約の audit（E 節）の記録 0f8e6180… と一致 |

写した後に `signals.py` を回し直し、DGH の入れ替え（DGH-CFS）を作った（e: 値の集まりの hash 一致、対応が変わった割合 train 1.0・val 0.9987、恒等で 0）。
`b_controls.py` を回し直し、D3-L2 の付け直した点数、グラフ L1（空・D・DGH-U・DGH・DGH-S）、グラフ L2（DGH-U・DGH・DGH-S）、全部（空・予測）を含む
17 腕で d の学習前の差 0.0、乱数にすると入力のある腕は全て変わる（グラフと全部の空も bias で変わる、D3-L2 の空だけ 0.0）。c も同じ結果。

## C. 学習（Task C）

### C-1 試走と t0

- t0 = **2026-12-08 06:56:58 JST**（試走の起動。上限の始まりを厳密に読み、試走も GPU を使う学習の run として数えた。`$O/plan/state.json`）
- 試走（`_smoke`、集計に入れない）: `to_train.py --epochs 2` は cosine の T_max が 0 になり ZeroDivisionError（試走の長さの選び方の誤り、道具の不具合ではない）。
  長さ 3 で通った（rw_to_003）。w1_train を長さ 3 で「全部」（予測）・グラフ L2 の DGH-S・D3-L2 の空で通した。三本とも学習前の値 = 出発点の値、
  ロジットの差 0.0、時間ヘッドの hash は不変。D3-L2 の空は 30 step 全てで勾配なし（最良の epoch 0）
- 一本あたり長さ 3 で約 1.5 秒（学習の部分）

### C-2 進行役（`run_plan.py --slots 12`、GPU 0・1 に交互）

    $ source .venv/bin/activate && source scripts/load_env.sh && python experiments/analysis/remeasure_w1_arms_bengio/tools/run_plan.py --slots 12
    （裏で実行。記録は $O/plan/{state.json,runs.jsonl,events.jsonl,summary.json,logs/}）

- 順序: TO 単独（seed 42 の三水準 → 採った水準で 123・456 → 未収束の印の手続き）を終えてから群 1〜5 を §5 の表の順に始める
- 群を始める前の判定（`decide`）: 見込みの終わり = 判定の時刻 ＋ 回数 × d_ref。d_ref は終わった run の実測の壁時計の時間の最大、
  回数 = ceil((先に並んでいる未完了の run ＋ その群の seed 42 の run) / 12) ＋ ceil(その群の seed 123・456 の run / 12)。
  見込みの終わり > t0 ＋ 60 分ならその群と後ろの群は始めない。次の群の判定は前の群の seed 123・456 を並べた時点
- 未収束の印（最良の epoch > L − ceil(L/10)）の二倍の run と群の回し直しは見込みに入れない
- 材料のファイルが無い腕は省く（今回は全ての腕の材料が在る）
- ruff: 本契約の道具に import の並び（I001）の指摘が 4 件。rw_common が前の契約の道具の経路を通すので、並べ替えると壊れる。意図した順として直していない

### C-3 利用者の指示による中断（2026-12-08 07:23 JST）

- 利用者の指示「一旦学習停止して」で、進行役（裏の shell）とその子の学習 12 本を止めた。07:23:13 JST に学習の処理 0 件、GPU の compute 0 件を確かめた。
  上限の終わりを見張る処理も止めた
- 止めた時点で終わった run は 55 本（`runs.jsonl` 55 行、rc は全て 0）: TO 単独 5、群 1 の 15、群 2 の 20（4 腕 × 5）、群 3 の seed 42 の 15（5 腕 × 3 水準）。
  群 1・2 は `group_done`（採った水準は全て ×1）。最後の run_end は 07:21:18 JST
- 中断した run は 12 本: 群 3 の seed 123・456 の 10 本（5 腕とも ×1）、群 4 の seed 42 の 2 本（empty の ×1/3 と ×1）。
  群 4 の残りの seed 42 の 4 本は始まっていない。群 5 は判定の前。群 4 の判定（07:21:18）は start、見込みの終わり 07:35:11
- 中断した 12 本の実験フォルダは `$O/runs` に途中の状態で残っている（消していない）
- 進行役は `runs.jsonl` から続きができるが、t0 は `state.json` の 06:56:58 のまま。そのまま再開すると、止めていた時間も上限の 60 分に数えられる

### C-4 再開（2026-12-08 14:10 JST）

- 利用者の指示「再開して欲しい」と「今あるプロセスは `kill $(cat /home/ubuntu/slocal2/vram_hold/pids)` で消せる」に従った。
  中身を見て（`hold3.py`: GPU のメモリを確保して眠るだけ、6 本、GPU 0・1 で計約 40 GB ずつ）から、その命令で止めた。14:07:24 に GPU の compute 0 件
- 上限の数え方: **止めていた時間（07:23:13〜14:10:01、24408.6 秒）は上限に数えない**と読んだ。旧い t0 のままだと、再開の直後の群 1 の判定から
  start=false になり残りは一本も走らない（さらに summary.json の群 1・2 が「始めない」で上書きされる）ため、「再開して欲しい」はこの読みでしか成り立たない。
  利用者には二度尋ねたが、この点への答えは無かった。逸脱として記録する
- `state.json` の t0 を止めていた時間だけ後ろへずらした: t0 = 13:43:46 JST（元は 06:56:58、`t0_original` と `pause` に残した）。
  使った時間は 07:23:13 − 06:56:58 = 1574.8 秒（止めた確認の時刻まで使った側に数えた）。新しい上限の終わりは **14:43:46 JST**、再開の時点の残りは 33.75 分
- 写し: `$O/plan/{state,summary}_before_resume.json`、`events_before_resume.jsonl`（中断の前の判定の記録を残すため。再開後の summary.json は判定を作り直す）
- 再開（14:10:06）: `run_plan.py --slots 12` を同じ命令で裏で起動。終わった 55 本は runs.jsonl から飛ばされ、群 1・2 はその場で group_done（採った水準は前と同じ）。
  群 3 の判定は start（見込み 14:23:58）、seed 123・456 の 10 本が走った。群 4 の判定は start（見込み 14:23:58、d_ref 277.6 秒、ahead 10）、seed 42 の 2 本が走った。
  中断した 12 本は新しい実験フォルダで最初から回し直している（途中のフォルダは runs.jsonl に載らず、集計は runs.jsonl から引くので混ざらない）

### C-5 計画の終わり

- 14:24:47 JST に `plan_end`（rc 0、overrun_s 0.0）。runs.jsonl 90 行、rc は全て 0。再開後に回したのは 35 本（群 3 の seed 123・456 の 10、群 4 の 10、群 5 の 15）
- 群 5 の判定（14:17:06）は start、見込み 14:31:17、d_ref 283.5 秒、ahead 4。未収束の印は全ての群で 0 件（二倍の run と群の回し直しは無い）
- **群を実際に通した判定**: 群 1・2・3 は中断の前（07:00:08・07:04:00・07:12:14、元の t0 06:56:58、上限の終わり 07:56:58）、
  群 4 は中断の前（07:21:18、`events_before_resume.jsonl` だけに在る。summary_before_resume.json は群 3 までしか書かれていない）と再開後（14:10:06）の二回、
  群 5 は再開後（14:17:06）。再開後の summary.json と REPORT §6 は、再開の時点の判定（群 1〜3 は終わった run を記録から読むだけの判定）を載せる

## D. 集計（Task D）

    $ source .venv/bin/activate && python experiments/analysis/remeasure_w1_arms_bengio/tools/summarize.py --out-dir experiments/analysis/remeasure_w1_arms_bengio
    → c True d True f True g True h True True record_matches_all True（aggregate.json・REPORT.md を書いた）

- c: W1 の 85 本全てで時間ヘッドの hash が前後で一致（対照 W1 一致・W2 不一致、b_controls.json）
- d: 85 本全てで学習前の値 = 出発点の値、ロジットの差の最大 0.0
- f: 読んだ動画 01・02・03・06・08・09・10・11・12・13・14・15（Fold A の train と val の和と一致）。04 を混ぜた一覧で落ちる
- g: 計画 90 = 完了 90、差は空。記録を一件（to_s123_lr3_L50）外した写しで差 1
- h: 再開後の判定は上限 60 分で再生すると記録と一致、1 分で群 1〜5 が全て start=false。
  中断の前の判定も同じく再生した（下）。上限 60 分で群 1〜3 が start=true（記録と一致）、1 分で全て start=false

      $ python …/run_plan.py --replay-decisions $O/plan/summary_before_resume.json --limit-min 60 → 1・2・3 replayed_start True（見込み 07:03:15・07:15:37・07:25:53、上限の終わり 07:56:58）
      $ python …/run_plan.py --replay-decisions $O/plan/summary_before_resume.json --limit-min 1  → 1・2・3 replayed_start False（上限の終わり 06:57:58）

- w = 0.0190（3 seed がそろった 18 構成）。選定 d3_pred（同じ値からやり直すと同じ。選んだ構成の値を 1 下げた写しで d3_rescored に変わる）
- **d3_pred と d3_rescored の値が三水準・三 seed で全桁同じ**: 入力は別のファイル（config.yaml の sha256 603a1ef9…（pred train）と 21ea9449…（rescored train））。
  形は pred が 11 枠、rescored が 10 枠で、Sig が上位 10 枠に切る（K_TOK = 10、決定「検出の枠は上位十個」）。上位 10 枠で違うのは最初の 15 列（クラスの点数）だけで、差の最大 0.249。
  seed 42・×1 の二本で、学んだ界面の重みは違う（v.weight の差の最大 0.0256 など）、val の確率も違う（差の最大 0.0095・0.0226）が、
  val の 1,515 フレーム全てで argmax が一致するので macro Jaccard が同じになる。道具の不具合ではない
- 予測 2 の外れ: D3-L2 の空は全 run・全 epoch で出発点と同じ（トークン 0 個で界面が x をそのまま返す）。グラフ一段の空は 48〜50 の epoch で出発点と違う値になる
  （最小 0.840・0.843・0.856）。零の入力でも bias の経路で出力が動く（b_controls の d の対照で見た機構と同じ）。学習前が候補に入るので選んだ値は出発点と同じ
- 最良の epoch が 0 の run を含む構成は TO 単独を除く 17 構成全て。集計に使った（採った水準の）W1 の 51 本のうち、最良の epoch が 0 でないのは
  d3_pred・d3_rescored の seed 42（13）と all-L1_pred の seed 42（2）の 3 本だけ

## E. 取り下げの発見（2026-12-08 14:4x JST、集計の後）

報告の様式を調べる途中で、同じ bengio の作業ツリーで別の契約（T-2026-12-08-offline-redo-aux-arms-bengio）が中断の間に回っていたことを見つけた。

- その SPEC §0 の 4: 「bengio に配布していた T-2026-12-08-remeasure-w1-arms-bengio は取り下げ、本契約に替える」。§2: 「取り下げた … の分岐や作業の跡が bengio にあっても触らず、在否だけを報告に書く」
- reflog: 2026-12-08 07:41:56 JST に `feat/remeasure-w1-arms-bengio` → `feat/offline-redo-aux-arms-bengio` へ切り替え。08:30〜08:31 JST にその契約の commit 3 件（PR #331）。
  いまの作業ツリーの分岐は `feat/offline-redo-aux-arms-bengio`（HEAD dfb491ec）。本契約の分岐 `feat/remeasure-w1-arms-bengio` は手元に在り 01d7cfce（commit なし）、遠隔には無い
- その契約の task-start の前に、本契約の記録 4 件（SPEC.md・audit.md・spec.yaml・inbox.d）が `~/m2-evacuated/T-2026-12-08-offline-redo-aux-arms-bengio/` へ退避され（07:38:25 JST）、後で同じ経路へ戻されている（退避先は空のフォルダだけ）
- 本契約の同期の目印は、その契約のセッションが `make task-release TASK=T-2026-12-08-remeasure-w1-arms-bengio END=abort` で外した（RELEASED）。いま `.sync-pause` は無い
- C-4 の再開（14:10）と D の集計は、この取り下げを知らずに利用者の指示「再開して欲しい」で行った。学習は bengio の GPU だけを使い、その契約の学習（07:41〜08:31 頃）とは時間が重ならない

## F. 報告と送出

- 本契約の分岐へ戻した（利用者の選択「1」）: `printf 'task_id=…\nbranch=…\n' > .sync-pause`（所有の記録つき、手順書 5 の「再開で目印が無かった場合」）の後に
  `git switch feat/remeasure-w1-arms-bengio`（HEAD 01d7cfce）。切り替えの前の分岐 `feat/offline-redo-aux-arms-bengio` は手元 = 遠隔 = dfb491ec で、追跡下の変更は 0。
  常駐の同期の版は目印に対応（`grep -c sync-pause ~/bin/m2-sync.sh` → 5）
- 試験（`PYTHONPATH=src python -m pytest -q -p no:cacheprovider -rf`）: 報告の前（道具を足した後、RESULT などを置く前）11 failed・1019 passed、
  報告を置いた後 11 failed・1019 passed。失敗の名前は同じ 11 件（test_check_spec 1・test_engines 1・test_fetch_task 1・test_research_logger 4・test_stage1_ptower_heads 4）。
  同じ日の別の契約が始めに測った件数（11 failed・1019 passed）と同じ
- `make task-validate TASK=…` → OK
- `make forbidden-check TASK=…`（作業ツリーで）: status fail。violations 1 件は andrew の契約の未追跡のファイル
  `experiments/analysis/remeasure_vlm_reread_joint_arms_folda/tools/rr_common.py`（同期で届いたもの、commit に入れない）。道具は追跡外のファイルも変更に数える。
  本契約の permitted 13 件は全て `experiments/analysis/remeasure_w1_arms_bengio/` の下。commit の後に、追跡外のファイルの無い一時の作業ツリー（HEAD）で回し直す（前の契約と同じ手順）
- README.md と docs/experiment_log.md の項は、別の契約（PR #331）が書き足した位置（README の前の契約の項の直後、実験の記録の末尾）から離して入れた（統合のときに衝突させないため）
- commit 2c1de098（本契約の経路と README.md・docs/experiment_log.md だけ。andrew の契約の未追跡 1 件は入れていない）
- 一時の作業ツリー（`git worktree add --detach <scratchpad>/wt_forbidden HEAD`、HEAD 2c1de098、`git status --porcelain` 0 行）で
  `.venv/bin/python tools/check_forbidden.py --task T-2026-12-08-remeasure-w1-arms-bengio`: rc 0、status **pass**、changed 21、violations 0、permitted 13
  （全て `experiments/analysis/remeasure_w1_arms_bengio/` とその `tools/` の下）。作業ツリーは `git worktree remove` で外した
- `git push -u origin feat/remeasure-w1-arms-bengio` → 遠隔の先頭 2c1de098 = HEAD
- `gh pr create --base phase0 --head feat/remeasure-w1-arms-bengio` → https://github.com/takuya3h/m2/pull/333。
  `gh pr view … --json number,baseRefName,headRefName,isDraft,url,state` → 333、phase0、feat/remeasure-w1-arms-bengio、isDraft false、OPEN
- `source scripts/load_env.sh && make task-report TASK=T-2026-12-08-remeasure-w1-arms-bengio`（HEAD = 遠隔の先頭 = c3d5ec8a）:
  `[task-report] 配布台帳に契約が見つかりません: T-2026-12-08-remeasure-w1-arms-bengio（置き換え済みの行が 1 件あります）`、make の終了コード 2。
  `tools/fetch_task.py:482-503` の `find_ledger_row` は status が superseded の行を候補から外す。台帳の本契約の行は取り下げで置き換え済み。迂回していない（台帳の状態は変えていない）
