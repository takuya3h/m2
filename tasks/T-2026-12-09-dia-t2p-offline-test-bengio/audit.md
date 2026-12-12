# audit — T-2026-12-09-dia-t2p-offline-test-bengio

ホスト bengio。時刻は JST。`$O` = `/home/ubuntu/slocal2/stage2pilot_store/dia_t2p_offline_test`（repo の外の置き場）、
`$A` = `experiments/analysis/dia_t2p_offline_test`（本契約の出力先）。

## 0. 開始（2026-12-08 19:00 ごろ）

    $ git branch --show-current → feat/remeasure-w1-arms-bengio、作業ツリーは汚れなし、feat/dia-t2p-offline-test-bengio は手元にも遠隔にも無い、tasks/<id> の履歴なし、.sync-pause なし
    $ git fetch origin && python3 scripts/task_start_classify.py --auto --task-id T-2026-12-09-dia-t2p-offline-test-bengio
      → 比較先 origin/phase0 8eb7a132、全分類 0 件、「分類: 通す」
    $ source .venv/bin/activate && source scripts/load_env.sh && make task-start TASK=T-2026-12-09-dia-t2p-offline-test-bengio AUTO=1
      → 分岐を作成 feat/dia-t2p-offline-test-bengio（起点 origin/phase0）、「.sync-pause を作成」、契約の取り込み OK、「[task-start] 完了。」
      → [task-start] 自動: の行は出なかった（無視の一覧への追加・退避は無し）
    $ make task-validate TASK=… → OK、0 failed（WARN なし）
    $ make task-restamp TASK=… → runindex_commit 036d6a60 → 036d6a60、counts 同じ、conventions_rev 2d946b07 → 2d946b07、注入する節の変化 なし、「変更なし（書き換えない）」

参照の解決（手順書 3）: `contract.inject_verbatim` の 6 節（prohibitions・issuer_cautions・folds・crossfit・symmetry・det_groups）は
`context/conventions.md`（rev 2d946b07 = `conventions_rev`）の原文を適用する（本文は写さない）。denominator・frozen_source・sigma_policy は無い。
`inputs.data.split_files` の Fold A は `docs/stage0/A1_fold_table.md`（`C.fold_a()` が公式の ego_{train,val,test}.txt と一致を確かめる）。

### 0.1 GPU とプリフライト

    $ make gpu-hold-status → GPU0・GPU1 とも「埋まり」、常駐（道具の記録）なし。埋めていたのは /home/ubuntu/slocal2/vram_hold/hold3.py の 6 本
      （GPU0: pid 921719 frac 0.26625・921864 0.51619・922001 0.79992、GPU1: pid 922160 0.25507・922312 0.53219・922458 0.79430、
       約 13 時間前に起動、計 39 GB/枚。cwd /home/ubuntu/slocal2/vram_hold）
    $ make gpu-acquire TASK=…（裏で起動、空くまで待つ）
    $ make task-preflight TASK=… → 6 PASS / 0 WARN / 7 SKIP / 1 FAIL（P11 gpu_free「GPU の埋まり」）。SKIP: P2 P3 P4 P5 P12 P13 P14

SPEC「想定外」（記憶量を確保する処理: 止めずに利用者に示して回答に従う）に従い利用者に示した。
回答（2026-12-08 19:10 ごろ）: 「GPU が必要になったら、実験開始する直前にあなたがこの３つのプロセスを kill してください。
GPU を使用する実験が全て終了したら、再び同じように VRAM 36% 程度を使うプロセスを 2 つ、各 GPU で立ち上げてください」。
→ GPU を使わない Task A〜C を先に進める（preflight の通過の前に実行の段へ入る逸脱）。GPU の直前に 6 本を止める。

## A. 材料と道具の実在（Task A）

SSH: `ssh -p 50072 … ubuntu@192.168.196.190` は `Permission denied (publickey,password)`。別名 `andrew`
（`ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ConnectTimeout=15 andrew`、12-08 の契約と同じ設定）は通った。
known_hosts の md5 は前後で c54426ac41398600437d8d3a6c807dd1（変わらない）。

    $ rsync -L -t -e "ssh <同じ設定>" andrew:$S/T-2026-10-18-stage2-pilot-folda/cf_ptower/{H1,H2}/all_gap.{npz,json} $O/inputs/cf_ptower/{H1,H2}/
      → andrew の sha256 H1 682538b4…、H2 eb28aeaa…。写した後も同じ（記録 record_phase_from_H*.json の cache_sha256 と一致）。各 91,923,736 バイト
    $ .venv/bin/python $A/tools/a_materials.py → $A/a_materials.json
      → fold_frames train 9657・val 1515・test 4265（SPEC と一致）、all_ok true、実在の動画で ≥1 件 true、動画 99 で 0 件 true
      → 検出塔 sha 30d199b1…（C.DET_SHA256 と一致）、半分の backbone H1 4e02b7fa…・H2 ed40ee35…（all_gap.json の記録と一致）
      → backbone（stage1_ptower_20_005）の教師: マニフェスト（術具注釈のあるフレーム、train 9,657）、九工程（disinfection を含む）
      → disinfection は train の動画 06 に 11 枚だけ。val に在る工程 7、test に在る工程 8
      → PR 331 の分岐の先端 dfb491ec は origin/phase0 に含まれる（取り込み不要）
      → 置き場の空き 890,948,632,576 バイト

## C. 工程の群（Task C）

    $ .venv/bin/python $A/tools/groups.py → $A/phase_groups.json
      → 数えた動画 01・02・03・06・08・11・12・13・14・15（train と一致）、9,657 枚
      → signature: anesthesia（Syringe、偏り 0.968）、closure（Needle Holders、0.830）、design（Skewer、0.857）、dissection（Electric Cautery・Hook・
        Retractor・Scissors、0.839）、hemostasis（Bipolar Forceps、0.539）、incision（Scalpel、0.933）
      → 陰性対照群: dressing（専属なし、0.0）、irrigation（専属なし、0.0）。disinfection はどちらにも入れない
    $ .venv/bin/python $A/tools/groups.py --check → subset_of_train true。陽性対照: val の 09 を混ぜた一覧では subset_of_train false

## B. 道具と対照（Task B、GPU を使わない部分）

道具は `$A/tools/`。test を読む経路は dt_common.sequences / load_features の allow_test（"material" は正解を読まない、採点は鍵）だけで開く。
`scripts/stage2pilot/extract_det_signals.py` に `--allow-test`・`--task-id` を足した（渡さなければ従来どおり test を拒む。--check-map とは併用不可）。

    $ python $A/tools/b_controls.py b → 出力 8、損失に入る disinfection 0 件（全 11 件）、列の長さは外す前と同じ → ok
      陽性対照（九工程の恒等の対応）: 出力 9、disinfection 11 件 → ok false（落ちる）。$A/b_teacher_check.json
    $ python $A/tools/b_controls.py c → 作り物 3 件（全て当たり・全て外れ・区間を一つずらす）が手計算と一致。
      「全て外れ」の Edit は初めの手計算で 0 と書いたが誤りで、区間の並び [1,2,0,1] と [0,1,2,0] の編集距離 2 → 50（道具の値を手で確かめ直した）
      実際の予測（12-08 の bengio の run 6 本の val）で PhaseEvaluator と macro Jaccard・accuracy・Edit・F1@10/25/50・工程別 Jaccard の差 0.0
      一フレーム書き換えた写しで macro Jaccard と accuracy が変わる（6/6）。$A/c_metrics_check.json
    $ python $A/tools/select_runs.py rule-control → 作り物 7 件が期待どおり（端 1/3 → 1/10 を足す、端 30 → 100 を足す、内側 → 採る、
      同点 → 一倍に近い方、足した水準が勝つ・負ける、水準の欠け → 欠けを回す）
    $ python $A/tools/score_test.py refuse-control → 選定の記録の無い場所を指すと採点を拒む。鍵なしで test のマニフェストを読むと止まる
    $ python $A/tools/w_calc.py order-control → 正しい順で j・k とも ok、選定を逆にすると j が落ち、w を逆にすると k が落ちる
    $ python $A/tools/handoff.py verify --tamper → 印と実体が一致、一バイト変えた写しは一致しない
    $ python $A/tools/ptower_signals.py mapping → train・val の対応を同じ規則（make_mapping、seed 42）で作り直すと fix 契約の対応表と一致。
      test の対応を作った（4,265、対応が変わった割合 0.99977、全単射）。恒等の並べ替えで変わった割合 0.0。$A/e_shuffle_mapping.json

### gpu-acquire（2026-12-09 04:32:20 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:30:02（1802 秒、2026-12-09 04:02:18 JST 〜 2026-12-09 04:32:20 JST、判定 31 回）
[gpu-acquire] 埋めていたもの: GPU0 pid 921719 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 13036 MiB / GPU0 pid 921864 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 12278 MiB / GPU0 pid 922001 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 13936 MiB / GPU1 pid 922160 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 12490 MiB / GPU1 pid 922312 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 13576 MiB / GPU1 pid 922458 /home/ubuntu/.local/share/uv/python/cpython-3.11.16-linux-x86_64-gnu/bin/python3.11 12910 MiB
[gpu-acquire] 止めた常駐: なし
```

### hold3.py の停止（利用者の指示による。2026-12-09 04:32 JST 頃）

利用者の指示「GPUが必要になったら、実験開始する直前にあなたがこの３つのプロセスをkillしてください」に従い、
GPU ごとに 3 本の `hold3.py`（道具が記録した常駐ではない）を止めた。止める前に各 PID の
`/proc/PID/exe`（uv の python3.11）・`/proc/PID/cwd`（/home/ubuntu/slocal2/vram_hold）・引数の 2 語目 `hold3.py` が
一致することを確かめ、一致したものだけに TERM を送った。

    921719 hold3.py 0 0.26625 / 921864 hold3.py 0 0.51619 / 922001 hold3.py 0 0.79992
    922160 hold3.py 1 0.25507 / 922312 hold3.py 1 0.53219 / 922458 hold3.py 1 0.79430
    → 6 本とも 5 秒以内に終了。止めた後の使用量 GPU0 39 MiB・GPU1 37 MiB
    → 裏で待っていた make gpu-acquire がこれで空きを見て終わった（上の結果の行）

GPU の実験がすべて終わったら、同じく hold3.py を GPU ごとに 2 本（各 VRAM の約 36%）立て直す（利用者の指示）。

### プリフライト（hold3.py を止めた後）

    $ make task-preflight TASK=T-2026-12-09-dia-t2p-offline-test-bengio → exit 0
      RESULT: 7 PASS / 0 WARN / 7 SKIP / 0 FAIL（P11 gpu_free PASS: GPU0, GPU1）
      SKIP: P2 cuda_ext_loaded・P3 deterministic_flags（契約に記載なし）、P4・P5・P13・P14（kind=analysis は対象外）、P12（解決前提の参照なし）

## D. 工程塔の学び直し（Task D）

試し実行（名前に _smoke、選定の集計から外す）:

    $ to_train.py --mult 1 --seed 42 --epochs 2 --label _smoke → ZeroDivisionError（cosine の T_max = L − 2 = 0。試しの長さだけで起きる。L = 50 では T_max 48）
    $ to_train.py --mult 1 --seed 42 --epochs 4 --label _smoke → 完走（dt_tower_003、1.6 秒、学習前の val 0.0097、損失から外した disinfection 11 枚）
    （初めの一回は W&B の資格情報を読み込まずに呼び、記録の開始で止まった。実験は走っていない。以後は scripts/load_env.sh を同じ命令で読み込む）

seed 42 の五水準（run_queue、GPU0、同時 5 本、3.9 分）:

    1/3 → 0.8525（epoch 15） / 1 → 0.8542（6） / 3 → 0.8596（5） / 10 → 0.7770（3） / 30 → 0.8513（4）
    → select_runs.py tower: 採る水準 3（端でない。足す水準なし）

採った水準 3 で seed 123・456 と、交差適合用の半分の塔（H1・H2 × 3 seed）（GPU0、同時 8 本、4.3 分）:

    確定の塔 val: 42 0.8596（epoch 5）、123 0.8317（7）、456 0.8528（8）。最後の一割（46〜50）に入った seed なし
    H1 の塔 val: 0.6032（8）、0.6613（7）、0.6111（10） / H2 の塔 val: 0.5044（8）、0.4986（7）、0.4817（11）
    $ select_runs.py tower --write → $A/tower_selection.json（todo なし、git_head_at_write 510611af）

## E. 材料の作成（test の検出の信号、入れ替え、工程塔の信号）

`scripts/stage2pilot/extract_det_signals.py` の `--allow-test` を直した: test では正解の枠を読まず、D-GT・D-GT-INST を作らず、
記録の gt_boxes_total・gt_present_total を null にする（SPEC 0.2「test の材料（特徴と信号）を作ることは選定の前に行ってよい」の範囲に留めるため）。

    初めの一回は .venv-relation-detr を有効化せずに呼び、ninja が PATH に無く MS-Deform-Attn の拡張が読めずに止まった（道具が止める。
    信号は作られていない。log は $O/logs/det_signals_fail1.log）。conventions#env_p0 のとおり有効化して呼び直した
    $ （GPU1）extract_det_signals.py --part test --allow-test --videos 04,05,07 --k 11 --out-dir $O/signals/det/final
      → ms_deform_attn_ext=True、4,265 枚。D0・D0-RT・D0-INST・D0-INST-UQ の test（D-GT は作らない）
    $ （GPU1）extract_det_signals.py --part val --videos 09,10 --k 11 --out-dir $O/signals/det/val_regen
      → 10-18 の val の信号と 6 種（D0・D-GT・D0-RT・D0-INST・D0-INST-UQ・D-GT-INST）すべて sha256 が一致
    $ ptower_signals.py det-check → all_ok true。陽性対照（D0 の作り直しと D0-RT の元を比べる）は一致しない。$A/e_det_test_signals.json
    $ ptower_signals.py det-shuffle → D0・D0-RT・D0-INST-UQ の test: 値の集まり一致、対応が変わった割合 0.99977。$A/e_det_shuffle_test.json
    $ ptower_signals.py phase → seed ごとに P8_{train,val,test}（9,657・1,515・4,265 行）、P8cf_train、P8shuf_{train,val,test}
      入れ替え: 値の集まり一致、対応が変わった割合 train 1.0・val 0.99868・test 0.99977（seed 42）。$A/e_phase_signals.json
    $ ptower_signals.py crossfit-check → seed 42・123・456 とも ok。陽性対照（確定の塔の信号を交差適合として渡す）は工程側・検出側とも落ちる。
      $A/i_crossfit_check.json

## F. 検出塔から工程塔へ渡す腕（Task F）

試し実行（2 epoch、名前に _smoke）: D1-L1 W3 pred_CF・D1-L2 W2 shuffle・D2 W1 empty・D3-L2 W1 pred_noCF の 4 本が完走。
学習前の val は 4 本とも 0.8596477121884004（seed 42 の塔単独の選んだ値と同じ）、logit の差の最大 0.0、範囲の外の hash 不変、一 epoch 約 1.4 秒。

    $ fg_controls.py perturb（GPU0）→ 界面の零初期化の層を乱数（×0.05、種 1234）にすると、pred_noCF は 4 型とも値が変わる
      （D1-L1 0.8596→0.8674、D1-L2 →0.7543、D2 →0.8635、D3-L2 →0.8611）。空の腕は D1-L1・D1-L2・D3-L2 で変わらず、D2（FiLM）は偏りの項で変わる（→0.8598）。
      $A/f_perturb_control.json
    $ select_runs.py plan --write → $A/plan_arms.json（48 構成、水準 1/3・1・3・10・30、seed 42・123・456、最少 324 本・最多 369 本、
      勾配が届かない W1 の空の腕 3 構成は seed ごとに 1 倍の一本）。腕を回す前に commit・push する
    $ select_runs.py arms --todo-out → 初めは 237 本と出た。勾配が届かない W1 の空の腕 3 構成で seed 42 の 1 倍が二重に計画されていた
      （summarize の nograd の枝が todo に 1 倍を足し、seed の段も seed 42 を足す）。nograd の枝の todo を空にして 234 本（225 + 3 × 3）に直した。
      計画（plan_arms.json）の数え方（最少 324）は元から重複なし
    $ run_queue.py --jobs $O/logs/jobs_arms_r1.json --gpus 0,1 --slots 6（一巡目 234 本: 45 構成 × seed 42 の五水準、nograd 3 構成 × 3 seed）

## G. 工程塔から検出塔へ渡す P1 の腕（Task G、準備）

対の契約の分岐 origin/feat/dia-p2t-offline-test-andrew の道具の印（handoff/tools.json）は commit 9623474f を指す。
印の使い方は「この印の commit を git worktree などで取り出して使う。道具は変えない」。

- 本体（DIA_BODY）: `git worktree add --detach /home/ubuntu/slocal2/m2-p2t-body-9623474f 9623474f`（repo の外。分岐は作らない）。
  本分岐と違うのは scripts/train_t1b.py だけ（印の版は epoch ごとの界面の重みを保存する）。追跡外の材料はリンク:
  .venv-relation-detr、third_party/Relation-DETR、data/raw/ego、data/annotations/egosurgery_tool_folds、data/processed/phase_manifest・phase_context。
  data/raw/ego は追跡下の空の置き場（.gitkeep 3 件）が在り、初めのリンクが data/raw/raw に作られた。そのリンクを外し、
  空の置き場は消さずに data/raw/ego.placeholder_9623474f へ名前を変えて、data/raw/ego を画像の置き場へのリンクにした
- 解析の道具: 印の commit から $A/p1_tools/ へ写した（道具は自分の場所から 4 つ上を repo の根とみなし、選定と w の記録が
  その根の HEAD に在り push 済みかを確かめる。本分岐で確かめるため、本分岐の同じ深さに置く）
- 信号: $O/p1/signals/seed<seed>/{pred,cf,shuffle}_*.npz を本契約の工程塔の信号（八次元）へのリンクで置いた
- train_t1b.py の完了時の自動 commit・push（git_autosync）は、作業の置き場が repo の外なので働かない（skip の条件）。念のため EGOSURGERY_AUTOSYNC=0 も渡す

    $ handoff.py received → 受け取った 18 本（写し 12、本体側 6）の sha256 が印と全て一致。作業ツリーの HEAD = 印の commit。
      一バイト変えた写しは一致しない。$A/p1/tools_received.json
    $ run_arm.sh P1 pred_noCF 42 smoke（GPU1）→ rc 0、拡張 True、学習前の val mAP 0.8917（20 枚）、注入層に勾配 → PASS
    $ pd_eval.py --cfg plain（本体の作業ツリー、GPU1）→ val の overall mAP 0.7273450248398429（andrew の scores/val/plain.json と同じ値）
    $ score.py --split val --plain → AP 0.727345、標的群 0.7950748008550897、陰性対照群 0.6726631817581498（andrew と同じ）。$A/p1/scores/val/plain.json
    $ p1.py plan → $A/p1/plan.json（9 本。波 1 = seed 42・GPU0、波 2 = seed 123・GPU1 を同時に、波 3 = seed 456・GPU0。一枚に同時に三本）
      Task F の腕が GPU を使い終えてから回す（並べ方をそろえるため）

### F の続き（一巡目の結果と二巡目）

    → 一巡目 234 本: 完了 234、失敗 0、89.9 分（2026-12-09 04:48〜06:18 JST、1 本 130〜416 秒、GPU 2 枚 × 6 本）
    → 全 234 run で学習前（epoch 0）の val の値と工程塔単独の val の差 0.0。勾配が届かない W1 の空の腕 9 本（D1-L1・D1-L2・D3-L2 × 3 seed）は
      どの epoch も出発点と同じ値で、学ぶ重みも不変。学習前が選ばれた run 170/234。最後の一割の印 3 run
    道具の直し: select_runs.collect は、走っている run の空の metrics.json（ExperimentManager が始めに置く）で KeyError になった。
      指標の無い run は未完了として飛ばす（走っている最中に途中の数を数えるためだけの直し。終わった run の読みは変わらない）
    $ select_runs.py arms --todo-out → 二巡目 72 本: 端に当たった 18 構成の seed 42 に足す水準（1/10 が 14、100 が 4）、
      端でない 27 構成の seed 123・456 を採った水準で 54。終わった構成 3（勾配の届かない空の腕）
    $ run_queue.py --jobs $O/logs/jobs_arms_r2.json --gpus 0,1 --slots 6（一巡目と同じ並べ方。名前の重なり 0）
    → 二巡目 72 本: 完了 72、失敗 0、27.3 分
    $ select_runs.py arms --todo-out → 三巡目 36 本: 端に当たった 18 構成の seed 123・456（足した水準を採った構成 11: 1/10 が 10、100 が 1。
      元の端の水準のままの構成 7: 1/3 が 4、30 が 3）。終わった構成 30
    $ run_queue.py --jobs $O/logs/jobs_arms_r3.json --gpus 0,1 --slots 6（同じ並べ方。前の巡との名前の重なり 0）
    → 三巡目 36 本: 完了 36、失敗 0、13.5 分。腕の run は計 342 本（234 + 72 + 36。計画の最少 324・最多 369 の内）
    $ select_runs.py arms --write → $A/arm_selection.json（48 構成、todo 0。勾配が届かない空の腕の守りを通過）
    $ fg_controls.py check → 342 run で f（学習前の val = 塔単独、logit の差の最大 0.0）・g（学ぶ名前の一致、範囲の外の hash 不変）とも ok。
      陽性対照（範囲の外の名前を一つ混ぜた集合）は全 run で一致しない。$A/fg_check.json
    $ select_runs.py plan-check → 計画 342・完了 342、missing 0・not_in_plan 0・省いた組 0、empty_diff true。$A/l_plan_check.json
    $ select_runs.py plan-check --drop-one → 完了 341、missing 1（D1-L1 W1 empty ×1 seed 42）、empty_diff false（記録には書かない）
    $ select_runs.py rule-control → 作り物 7 件すべて期待どおり（all_as_expected true）
    → 選定の記録を commit・push してから test を採点する（2.7 節の 1）

## G の続き（P1 の本番）

    $ p1.py run --wave 1（seed 42、GPU0）と p1.py run --wave 2（seed 123、GPU1）を同時に（2026-12-09 07:01 JST ごろ）。腕の選定の push（1398cee7）の後。
      各波は三つの腕（empty・pred_noCF・shuffle）を一枚の GPU に同時に三本

## H. test の採点

### 一回目の採点（決定論の設定なし。採点の記録には使わない）

    $ （GPU1）score_test.py baseline → 塔単独と空の腕 12 構成 × 3 seed の 39 件を採点。鍵は通った（選定の記録 2 件が追跡下・変更なし・push 済み）
      → seed 123 の全 13 件で、採点の道具が測り直した val 0.8322 が選定の記録 0.8317 と一致しなかった（seed 42・456 の 26 件は全桁一致）
    原因: 学習の道具（to_train.py・arm_train.py）は D.seed_all → stage1_ptower.deterministic（TF32 を切る・cuDNN の決定論）を呼ぶが、
      score_test.py は呼んでいなかった（cuDNN の既定の TF32 で計算していた）
    確かめ（val だけ。test は読まない。GPU1）: 塔単独の選んだ checkpoint を両方の設定で val に通す
      seed 42: 既定 0.8596477121884004 / 決定論 0.8596477121884004 / 記録 0.8596477121884004、argmax の入れ替わり 0 枚、logit の差の最大 2.24e-4
      seed 123: 既定 0.8321711633591672 / 決定論 0.8317350322535069 / 記録 0.8317350322535069、入れ替わり 1 枚（1,515 枚中）、差の最大 1.94e-4
      seed 456: 既定 0.8527531024815616 / 決定論 0.8527531024815616 / 記録 0.8527531024815616、入れ替わり 0 枚、差の最大 1.70e-4
    処置（判断。逸脱として報告する）: 記録ではなく道具を直す。score_test.py の score_tower・score_arm の始めで D.seed_all(seed) を呼ぶ。
      一回目の 39 件（未 commit）は消さずに repo の外 $O/firstpass_nondet/{test_scores,test_preds}/ へ移した。版管理に残る採点は直した後の一回だけ。
      一回目の test の値は見えている（塔単独の test の macro Jaccard は 0.43〜0.47）。選定は push 済み（1398cee7）で、test の値は選定にも w にも使っていない
      一回目の採点と確かめは P1 の波 2 と同じ GPU1 で動いた（決定論の値は変わらない。所要の時間だけに効く）

### 試験（始める前に測っていなかったので、始点の commit で後から測った）

始める前の pytest を測り忘れた。始点 origin/phase0 8eb7a132（分岐の起点）と今の HEAD 1398cee7 を repo の外（scratchpad の
wt_before・wt_after、git worktree --detach）に取り出し、追跡外の材料（third_party/Relation-DETR、.venv-relation-detr、
data/annotations/egosurgery_tool_folds、data/processed/phase_manifest・phase_context）へのリンクを置いて、同じ条件で回した。
P1 の並べ方を乱さないため GPU は見せない（CUDA_VISIBLE_DEVICES=""）。一回目はリンクが無く集める段で止まった（両方とも同じ一件）。

    $ pytest -q -p no:cacheprovider --continue-on-collection-errors（PYTHONPATH=src、本体の .venv）
      始点: 12 failed, 1036 passed, 21 skipped（95.5 秒） / 今: 12 failed, 1036 passed, 21 skipped（95.6 秒）
      失敗の名前の集合は同じ（test_check_spec 1、test_engines 1、test_fetch_task 1、test_research_logger 4、
      test_stage1_ptower_heads 4、test_stage1_ptower_r3 1）。本契約が変えた追跡下のコード（scripts/stage2pilot/extract_det_signals.py）を参照する試験は無い

### H の続き（二回目の採点、決定論の設定で）

    10:17 JST〜 塔単独と空の腕 39 件（GPU1、P1 の波と並べて）。val の再計算は 39 件すべて記録と一致
    w_calc.py baseline --write: test の w 0.012718（6 構成）、val の w 0.016906（6 構成）。004f1af4 で push
    予測と入れ替えの腕 108 件。val の再計算は 147 件すべて一致。w_calc.py order: j・k とも通る。c8f928cd で push

### G の修正（2026-12-09 12:28 JST に受け取った。spec.yaml meta.amendments の 2026-12-09）

利用者の決定。P→T の学習の長さを 4 epoch 固定から「引き金に当たれば型の学ぶ腕の全部を 8 epoch」に変える。受け取った時点で
P1 の test は一本も採点していない（4 epoch の値として残す test は無い）。spec.yaml に足して make task-validate → OK。

    引き金の道具: tools/p1_extend.py（選び方は対の道具 select_epoch.choose をそのまま呼ぶ）
    対照（p1_e8/trigger_controls.json）: 最後が最良 → 延ばす、最後が途中の最良と丸めで同点 → 延ばす、途中が最良 → 延ばさない、
      学習前が選ばれる → 延ばさない（最後が学習前と丸めで同点でも）。6 件とも期待どおり
    4 epoch の 6 本（p1/trigger_4ep.json）:
      seed 42  : 空 ep1 0.7298（最後 0.7264）、予測 ep1 0.7318（最後 0.7304）、入れ替え ep1 0.7293（最後 0.7261） → 当たらない
      seed 123 : 空 ep3 0.7293、予測 ep3 0.7343、入れ替え ep3 0.7289（三本とも最後が最良） → 当たる
      → P1 は型として 8 epoch。P1 の空の腕は界面の bias が学ぶ（seed 42 で 0.7273 → 0.7298）ので延ばす腕に入る
    延ばし方（判断）: 最初から 8 epoch。train_t1b.py は epoch ごとに界面の重みと epoch 番号だけを保存し（torch.save の 494 行）、
      AdamW の状態とデータの順序の状態を保存しないので、4 epoch 目の続きからは同じ学習にならない。修正の (4) の後段に従い、
      最初の 4 epoch の val を元の run と比べて p1_e8/first4_vs_4ep.json に記録する
    包む道具: tools/run_arm_e8.sh。p1_tools/run_arm.sh との差は EPOCHS=8、設定を読む TOOLS を p1_tools に向けた行、説明の一行の三つ
    名前と置き場（判断）: 元の run と同じ名前で、置き場を $O/p1_e8、記録を $A/p1_e8 に分ける。対の道具（w_record.py、aggregate.py）は
      run の名前を固定の形（dia_P1_<腕>_seed<seed>）で引くため、名前に印を足すと対の道具を変えることになる。4 epoch の run は $O/p1 に残す
    seed 456（判断）: 4 epoch では回さず、最初から 8 epoch で回す。修正の (1) が止めずに終えるのは回っていた run だけで、(3) は全 seed を
      8 epoch にする。4 epoch 時点の val は 8 epoch の run の epoch 3 から読む（元の run が無い旨を記録する）
    計画: p1_e8/plan.json（9 本、4 epoch で回さない三本を replaced_4ep_not_run に記録）。回す前に commit・push する
    並べ方: 4 epoch と同じ（RTX A6000 一枚に一つの seed の三つの腕）。seed 42（GPU0）と seed 123（GPU1）を同時に、seed 456 は seed 42 の後に GPU0
    待ち受けの道具（busi3pdnm）が exit 1 で終わったのは zsh の glob の不一致による。6 本の exit_code はすべて 0

### G の修正 2（2026-12-09 17:09 JST に受け取った。spec.yaml meta.amendments の二件目）

利用者の決定。P1 の界面の学習率を五水準（1/3、1、3、10、30 倍）から seed 42 の val で選ぶ。修正 1 は有効のまま。
受け取った時点で P1 の test は一本も採点していない。修正 1 の 8 epoch の run は学習中（seed 42・123 は epoch 2〜3、seed 456 は未着手）。
spec.yaml に足して make task-validate → OK。

    基準: train_t1b.py の --film-lr の既定値 5e-4（691 行）。水準の学習率 1/3: 1.6667e-4、3: 1.5e-3、10: 5e-3、30: 1.5e-2、外側 1/10: 5e-5、100: 5e-2
    同点の定義（判断）: T→P の select_runs.py と同じ（倍率の対数の絶対値が小さい方。1/3 と 3 が同点なら 1/3）。浮動小数でも |log(1/3)| = log 3 を確かめた
    道具: tools/p1_lr.py（plan、run、queue、watch、levels、controls）。包む道具 tools/run_arm_lr.sh（run_arm_e8.sh との差は、説明の行、
      DIA_FILM_LR を必ず受け取る行、args.txt に film_lr を書く行、train_t1b.py に --film-lr を渡す行の四つ）。
      走っている run_arm_e8.sh は書き換えない（bash は走りながらファイルを読むため）
    対照（p1_lr/controls.json）: 端が最良 → 外側を足す（1/3 → 1/10、30 → 100）、途中が最良 → 足さない、同点 → 1 倍、
      1/3 と 3 の同点 → 1/3（端なので外側を足す）、全部が学習前の値 → 1 倍、足した水準が勝つ → 採って印、負ける・同点 → 元の端。
      学習率の検査は計画の値で一致、違う値の作り物で不一致。12 件とも期待どおり（一件は対照の期待値の誤りを直した）
    発散の見分け: train_t1b.py は損失が数でなくなると「[t1b] loss not finite, stop」を出して exit 1 する。その run を「発散」と数え、
      水準の値を同じ腕・seed の学習前の値（1 倍の run の epoch −1）にする
    置き場（判断）: 水準ごとに $O/p1_lr/m<倍率>/runs/<正準の名前>。1 倍は $O/p1_e8 をそのまま使う
    並べ方: 1 倍の 8 epoch の run と同じ（RTX A6000 一枚に同時に三本）。一つの水準の三つの腕を一つの GPU に載せる
    順序（判断）: 30 倍 → 1/3 → 3 → 10 倍（30 倍を先にして発散の有無を早く知る）。待ち行列（p1_lr.py queue）が空いた GPU から回す。
      GPU1 は 1 倍の seed 123 の後、GPU0 は 1 倍の seed 456 の後（修正 1 の順序は変えない）。GPU が二回続けて空き（60 秒おき）、
      計画が commit・push 済みのときだけ始める
    見張り: 10 分ごとの見張りを p1_lr.py watch に移す（1 倍と探索の全部の run。発散は異常と分けて知らせる）

### G の修正 1 の結び（2026-12-10 10:27 JST、1 倍の 8 epoch の 9 本が終わった）

    9 本とも exit 0（seed 123 は 12-09 23:00、seed 42 は 23:35、seed 456 は 12-10 10:27 JST に終わった）
    8 epoch でも引き金に当たる run（p1_e8/trigger_8ep.json）: なし。選ばれる epoch は seed 42 が三本とも 1、seed 123 が三本とも 3、
      seed 456 が空と入れ替えで 0、予測で 3。どれも最後の epoch（7）ではない
    最初の 4 epoch の一致（p1_e8/first4_vs_4ep.json）: seed 42・123 の 6 本とも、元の 4 epoch の run と完全には一致せず、
      4 桁の丸めでも一致しない（差の絶対値の最大は 0.00027〜0.00131）。決定論の設定を入れていない（cuDNN の非決定な演算を許す）ため。
      seed 456 は元の 4 epoch の run が無い
    計画の差分（p1_e8/plan_diff_all.json）: 4 epoch の 6 本と 8 epoch の 9 本の計 15 本がすべて終わり、計画に無い run は無い（空）。
      p1_extend.py の plan-diff は 8 epoch の run を選定の記録（p1_e8/selection.json）まで求めていたが、修正 2 で選定は水準の選定
      （p1_lr.py）へ移ったので、終わったことだけを求めるように直した。選定まで含めた差分は修正 2 の最後に出す
    seed 42 の 1 倍と 30 倍（水準の値は学習前を含む 8 epoch の val の最良）: 空 0.7293 / 0.7296、予測 0.7321 / 0.7301、入れ替え 0.7297 / 0.7290。
      30 倍は三本とも発散しなかった（12-09 23:01〜12-10 09:25 JST、GPU1）
    待ち行列: 1/3 倍を 12-10 09:26 に GPU1、3 倍を 10:28 に GPU0 で始めた

### G の修正 2 の続き（2026-12-10 10:30 JST〜、seed 42 の探索の間に道具を足す）

    見張りの誤検知（10:30 JST、exit 1）: 「m3/dia_P1_empty_seed42 学習のプロセスが無いのに exit_code.txt が無い」。3 倍の波は 10:28 に始まり、
      三本とも学習は動いていた（その後の確認で train_t1b.py が 3 倍の三本と 1/3 倍の三本の計六本）。包む道具は学習の前に準備（環境の確認など）を
      するので、立ち上がりの間は学習のプロセスが見えない。30 秒おいた見直しでは足りなかった。→ 10 分あけた二回続けて見えないときだけ異常に直し、立て直した
    足す命令（p1_lr.py add、判断）: 計画の全 run が終わってから、seed 42 の選定で
      端の腕 → 外側の水準を seed 42 で足す（(4)）、採った水準が 1 倍でない腕 → seed 123・456 を足す（(5)）。
      先回り（判断）: 端の腕の seed 123・456 を、端の水準と外側の水準の両方で、二枚の GPU の一巡（六本）に収まる分だけ、端の水準、外側の
        水準の順に同じ巡で回す。外側の水準が勝っても負けても次の巡を待たずに済む（一巡はおよそ 11 時間）。採られなかった水準の run は使わず、
        選定にも使わない（選定は seed 42 だけ）。使ったかどうかは p1_final/summary.json の speculative に書く
      埋め（判断）: 波が三本に満たないときは、1 倍の run の回し直し（置き場 $O/p1_lr/m1r）で埋め、一枚に三本の並べ方を保つ（(9) の並べ方を
        変えない）。埋めの run は元の 1 倍の run と epoch ごとの val を比べて記録する（同じ並べ方での再現の幅。選定には使わない）
      作り物の選定で確かめた（書き込まない）: 空だけ端 → 外側 1 本 + 先回り 4 本 + 埋め 1 本 = 二波、外側の勝ち負けのどちらでも二巡目は無し。
        空が端・入れ替えが 3 倍 → 外側 1 + 残りの seed 2 + 先回り 2 + 埋め 1。三つとも端 → 外側 3 + 先回り 2 + 埋め 1（残りは二巡目）。
        端なし・一つが 3 倍 → 残りの seed 2 + 埋め 1。全部 1 倍 → 足さない
      足した波は run ごとに水準と seed を持つ（members）。動いている待ち行列（古い版）は新しい形を読めないので、待ち行列が動いている間は足さない
    最後の命令（p1_lr.py final）: 腕ごとに採った水準の三つの seed の run を $O/p1_final/runs へリンクで集め、対の select_epoch.py
      （--plan $A/p1_final/plan.json --store $O/p1_final）で選ぶ。検査（学習率が計画の値と一致、凍結部の要約値が前後で一致、学ぶ重みが
      phase_iface. だけ、名前が全 run で同じ）、印（(8) 採った水準の run で最良が最後の epoch。修正 1 と同じ判定（学習前でなく、最後の epoch が
      選んだ候補と 4 桁の丸めで同じ）、(4) 外側を採った）、計画の差分（4 epoch・1 倍の 8 epoch・探索の全 run。回す前の試し _smoke は別の欄）。
      作業用の置き場で 1 倍の 9 本をリンクで集めて対の select_epoch.py を回し、9 本とも読めることを確かめた（記録は作業用の場所だけ）
    報告: report.py の P1 の節を p1_final から読むように直し、修正 1・2 の小節（水準ごとの val、採った水準、印、選んだ epoch、
      4 epoch・1 倍の 8 epoch・採った水準の val、検査、計画の差分、先回りと埋め）を足した

### 修正 3（2026-12-10 11 時台 JST に受け取った。spec.yaml meta.amendments の三件目。P→T の学習なしの見積もり）

利用者の決定。修正 1・2 は有効のまま、回っている学習（seed 42 の 1/3 倍と 3 倍）は止めない。spec.yaml に足して make task-validate → OK。
受け取った時点で P→T の test は一本も採点していない。結果を見る前に、道具（tools/probe.py）と次の判断をこの commit に置く。

    S1（判断）: 時間ヘッド（TeCNO、二段）の最後の段の出力層（refine_stages[-1].conv_out、1×1 の畳み込み）の入力。64 次元。
      確定の塔（tower_selection.json の final、seed ごと）を CPU で順伝播し、前向きの hook で取る。同じ順伝播の softmax が P8（S0）を
      再現することを確かめる（P8 は GPU で cuDNN の TF32 を許して作ったので、差の最大 1e-2 未満を同じ塔とみなす）
    S2: 工程塔の backbone の特徴（D.PT_CACHE、2048 次元）。三つの seed の確定の塔は同じ特徴を入力にしたので S2 は一つ
    test を読まない（判断）: 特徴のファイルは train・val・test が一つの非圧縮の npz（15,437 行）。名前の列（frame_ids）だけを読み、
      train・val の行だけを位置で読む（memmap、大きさの整合を確かめる）。開いたファイルを sys.addaudithook の open で記録し、
      test の注釈・予測・信号の名前の形のファイルが無いことを確かめる（probe/checks.json）
    当てはめ（判断）: クラスごとに独立の L2 のロジスティック回帰（標準化してから）。C は 1e-4〜1e2 の 7 点。train の 10 動画を
      動画単位の 5 分割（GroupKFold）にし、折りの外の予測をまとめた log loss が最小の C を採る（点数に確率を掛けるので、確率の当たり方を
      測る指標で選ぶ）。val は選定に使わない。train で一定のクラスは無い（15 クラスとも train に在る）。val に枠が無い Retractor は当たり具合から除く
    正解の工程（one-hot）は九工程（disinfection を含む）。正解の在否は当てはめをせず、そのまま確率（0 か 1）とする
    点数の直し: 主は点数 × 確率、0.5 乗と 2 乗を併記。「val で最も良かった乗数」（参考）は 0.25、0.5、1、2、4 乗の中の最良（判断）
    採点: 記録と同じ scripts/stage2pilot/det_metrics.summary（score.py の plain の val と同じ計算）。直す前の値が 0.7273450248398429 に
      一致することは事前に確かめた。陽性対照は点数の並びを逆にした写し
    過去の (d) の再現: 正解の在否が偽の (画像, クラス) の予測を除く（dtower_class_error_breakdown/tools/c_fix.py の (d) と同じ規則）。
      差を小数第四位に丸めて +0.0276 と一致するかを見る。点数 × 正解の在否（0 か 1）が除いた場合と同じ値になるかも並べる
    規則の seed の扱い（判断）: 修正の文は書いていないので、S0 と S1 は三つの seed の平均で比べる（S2 は一つ）。seed ごとの差も並べる
    比べる値: P1 は記録（4 epoch と 1 倍の 8 epoch）の val の予測の腕と検出塔単独・空の腕・入れ替えの腕の差。P2L は対の契約の分岐の
      selection.json（origin/feat/dia-p2t-offline-test-andrew、749f632d）の予測の腕（交差適合なし・あり）と検出塔単独の差（読むだけ）
    並列: BLAS と torch のスレッドを 4 本、nice 10。フレームごとの値（S1、val の確率）は $O/probe に置き、repo には集計だけを置く

## 修正 3 の速め（2026-12-10 11:15〜11:55 JST、利用者の指示「見積もり優先してほしい」「GPU 使っていい…片方だけ」）

    一本・4 スレッドの初めの実行（11:00〜）は、S2（2048 次元）の当てはめに入って 8 分ほどで止めた（結果は書いていない）
    11:19: クラスと C の組を 16 本の作業のプロセス（一本一スレッド、nice 10）に分けて回し直した。計算の中身は同じ。
      作業のプロセスが開いたファイルも集めて、test のファイルを開いていないことの確かめに含める。fold の関数が
      data/splits/ego_*.txt（動画の番号の一覧。ego_test.txt は 04・05・07 の三行）を開くことを確かめの記録に載せる
    11:25: GPU を使ってよいとの指示で、二本目も S2 の当てはめの途中で止めた（結果は書いていない）
    GPU の使い方（判断）: GPU0 だけを使う（学習が回っているまま。学習は止めていない）。GPU は S2 の C の選定（train の中の
      5 分割 × 7 つの C）だけに使う。5 分割 × 15 クラスの独立な問題を列にまとめ、C ごとに一度の LBFGS で解く。目的は
      scikit-learn と同じ（学習の行の log loss の平均 + 0.5/(C n)‖w‖²、標準化は折りごと、切片は罰しない）。止める基準も
      scikit-learn の lbfgs と同じ勾配の最大 1e-4、反復の上限 5000。大きな行列の積だけ float32、損失の和・係数・LBFGS は float64
    選んだ C での最後の当てはめ（S2 の val の確率）は、ほかの入力と同じ scikit-learn で CPU の上で行う
    照合（判断）: S0 seed 42 と S1 seed 42 では、scikit-learn の道と GPU の道の両方で C を選び、採る C が全クラスで同じか、
      折りの外の log loss の差、最後の当てはめの val の確率の差を並べる。S2 では GPU の最後の当てはめと scikit-learn の
      最後の当てはめの val の確率の差を並べる（probe/checks.json の solver_cross_check）
    試し（S0 seed 42、書き込まない）: 採る C は 15 クラスとも同じ。折りの外の log loss の差の最大 0.011。最後の当てはめの
      確率の差の最大 4.3e-3。GPU は学習と分け合っていて、1 反復 40 ms ほどかかる
    （上の見出しの時刻の訂正: 三本目の実行は 11:36 に始まり 11:58 に終わった。S2 の C の選定は GPU0 で 11:37〜11:47、7 つの C で計 635 秒）
    結果（probe/REPORT.md）: 規則の結果は「進まない」。確かめのうち二つが満たされなかった。
      入れ替えの対照が S1 を上回らない: 満たさない（三つの seed とも入れ替えのほうが高い）
      解き方の照合: 採る C は S0 seed 42・S1 seed 42 とも 15 クラスすべてで一致。最後の当てはめの確率の差の最大は
        S0 seed 42 4.3e-3、S1 seed 42 4.7e-2、S2 3.2e-2（基準 1e-2 未満を満たさない）。S2 の C=1e-4 の GPU の当てはめは
        勾配の最大 2.1e-4 で止まった（基準 1e-4 に届かない）。S2 は 8 クラスで格子の端（1e-4）を採った
      S0 の見積もり（-0.0166）と学習した腕の val の差（P1 +0.0056、P2L +0.0034〜+0.0038）は符号が違う
      採点の途中で作業のプロセスが一つ止まった旨の警告（loky）が一度出た。56 件の採点はすべて返った
    12:02〜12:04 S2 の C を一段ずらす確かめ（利用者の指示「確かめて」、probe.py sens、CPU 16 並列、GPU なし）:
      一段下 S2 − S0 = -0.0222、一段上 -0.0484、採った C -0.0353。どれも +0.005 に届かず、規則の結果は変わらない。
      陽性対照（採った C のやり直し）は run の確率と 3.0e-08 以内、overall mAP は一致（probe/sensitivity_S2_C.json）

## 修正 3 の続きの確かめ（2026-12-10 12 時台 JST、利用者の指示。学習なし、val と保存済みの予測だけ、test は読まない）

    1. 検出塔自身の在否: 検出塔単独の val の予測（一枚 300 個）から、フレームごと・クラスごとの最大の点数（予測の無いクラスは 0）を
       在否の予測とし、run と同じ指標（val、Retractor を除く 14 クラスの平均適合率と AUROC）。S0・S1・S2 の値と並べる
    2. 足し合わせ: (i) 最大の点数 15 個、(ii) (i)+S0（seed ごと）、(iii) (i)+S2。val の動画は 09（518 フレーム）と 10（997 フレーム）。
       片方で当てはめ、もう片方で測る（二つの向き）。当てはめは run と同じ（標準化 + L2 のロジスティック回帰、同じ 7 点の格子、
       折りの外の log loss で C を選ぶ）
    判断（結果の前に置く）:
      C の選定の分割: 当てはめる動画が一本なので、時間の順に 5 つの連続した塊に分ける（GroupKFold）
      クラスの扱い: 当てはめる動画で一定のクラスは当てはめられない（09 では Bipolar Forceps・Mouth Gag・Needle Holders・
        Raspatory・Suction Cannula・Retractor が無い。10 では Hook・Retractor が無い）。その動画の平均を予測とし、三つの入力で同じ
      主の値: 当てはめられ、測れる（測る動画に在と不在の両方がある）(向き, クラス) の組の平均適合率の平均。S0 は三つの seed の
        平均で比べ、seed ごと・向きごとも並べる。参考に、最大の点数そのもの（当てはめなし）を同じ組で測る
      「上回ったか」は主の値の差が正かどうか
    結果（12:06〜12:07、CPU 16 並列、GPU なし。probe/stack.json、REPORT.md の 8 節）:
      検出塔の最大の点数の在否 平均適合率 0.9350 / AUROC 0.9861（S0 平均 0.6273、S1 平均 0.6295、S2 0.7643）
      足し合わせの主の値: (i) 0.5399、(ii) 平均 0.5912（+0.0513）、(iii) 0.6068（+0.0668）。(ii)・(iii) とも (i) を上回った。
      主の値のクラスは両向きとも 8 個（16 組）。参考の最大の点数そのものは同じ組で 0.8133

## 修正 4（2026-12-10 12:2x JST 受け取り、利用者の決定）

    spec.yaml meta.amendments に四つ目として記録（task-validate OK）。修正 1 は有効、修正 2 は打ち切り、修正 3 は出ている分で終わり
    A 止めたもの: 12:25 JST、見張り（p1_lr.py watch）と待ち行列（p1_lr.py queue）を止めた。待ち行列の配下の束
      s42_m0.333（GPU1、film_lr 1.6667e-4）と s42_m3（GPU0、film_lr 1.5e-3）の学習の六本（空・予測・入れ替えの seed 42）も一緒に終わった。
      止める前に ps で、二つの束が p1_lr.py run --batch s42_m0.333 / s42_m3 とその配下の train_t1b.py（--run-name dia_P1_{arm}_seed42、
      --film-lr が水準の値）だけであることを確かめた。ほかの処理には触れていない。s42_m10 は未起動のまま起動しない。
      出力と epoch ごとの val の予測は消していない。一覧は $A/p1_lr/stopped.json（p1_w2.py stopped。保存済みの val の予測を記録と同じ計算で採点）
    B W1 の確定（判断）: p1_w2.py w1final。1 倍・8 epoch の run（$O/p1_e8、三つの腕 × 三つの seed、全部完了）を $O/p1_final/runs へリンクし、
      select_epoch.py で選ぶ（選び方は変えない）。8 epoch の run が無い腕は無い。test の採点は W2 の起動の後
    C P1 の W2（判断）:
      学習範囲: train_t1b.py --trainable w2（scripts/stage2pilot/pd_model.w2_parameter_names。decoder の最後の層とその層のクラスと枠のヘッド）
      検出塔の側の学習率の基準: train_t1b.py の --lr の既定値 1e-4（param_dict.finetune_t1b の群ごとの倍率 0.1 はそのまま）。1/3 倍 3.33e-5、1/10 倍 1e-5
      interface の学習率: 5e-4（--film-lr の既定値、W1 の 1 倍と同じ）
      正解の信号: 工程の正解（dt_common.sequences、工程塔の学習と同じ出所）を八工程の one-hot に、disinfection は零。
        $O/p1_w2/signals_gt/gt_{train,val}.npz（hash と確かめは $A/p1_w2/signals_gt.json。train の零の行 11、val 0）
      並べ方: 一枚の GPU に同時に三本。束は w1_l0.333（空・予測・正解の 1/3 倍）、w1_l0.1（同 1/10 倍）、w2_l1（同 1 倍）、
        w2_shuffle（入れ替えの 1/3・1/10・1 倍）。最初の波は w1 の二束を GPU0・GPU1 に同時に
      起動の殻: tools/run_arm_w2.sh（run_arm_lr.sh との差は殻の冒頭に記した六つだけ）。道具: tools/p1_w2.py
      試走（12:30 JST 頃、GPU0、正解の腕の 1/10 倍、1 epoch・6 step・val 20 枚）: rc 0。学ぶ重みは W2 の定義（30 個）と一致、
        定義の外の重みを一つ混ぜた集合とは一致しない、凍結の hash は前後で同じ、検出塔の側の学習率 1e-05・interface 5e-4 が計画と一致
        （$A/p1_w2/smoke_checks.json）
    起動（12:35・12:37 JST）: p1_w2.py queue が w1_l0.333 を GPU0、w1_l0.1 を GPU1 に載せた。六本とも学習前の val 0.7273。見張り（p1_w2.py watch、10 分ごと）を同時に起動
    止めた run の一覧（$A/p1_lr/stopped.json、12:48 JST）: 保存済みの val の予測を det_metrics.summary で採点し、train.log の 4 桁の値と
      t1b_result.json（完了の 30 倍）に一致することを確かめた。1/3 倍の三本は 2 epoch を終えて 3 epoch 目の 500 step、3 倍の三本は 1 epoch を終えて
      2 epoch 目の 1000 step で止めた。10 倍の三本は未起動
    W1 の確定（p1_w2.py w1final）: 九本とも 1 倍・8 epoch の run（選んだ epoch はどれも 0〜3。最後の epoch が最良の run は無い）。
      検査（界面の学習率が計画の値、凍結の hash が前後で同じ、学ぶ重みが界面だけで全 run で同じ、8 epoch）は全部通った。
      選定と参考の表（打ち切った水準の途中までの val）は $A/p1_final。test の採点はこの記録の push の後に、GPU の空きで行う
    W1 の test の一段目（p1_score.py stage1 --gpu 1、12:51〜14:12 JST、W2 の学習と同じ GPU の空きで）: test は検出塔単独と空の腕の三つの seed、
      val は検出塔単独と九本（保存済みの予測から）。val の採点と選定の値の差の最大 0.0。w（空の腕の test の seed 間の SD）= 0.0018178。
      記録は $A/p1_final/{scores,w.json,val_vs_selection.json}。対の道具（印の commit のまま）は記録の task_id に対の契約の識別子を書く（p1_tools/common.py の
      TASK_ID）。道具は変えずにそのまま使い、置き場が本契約の出力先であることで区別する

## 修正 5（2026-12-10 14:3x JST、利用者の決定。15 分ごとの確認と終わりの短縮の指示を受けて）

    問い: W2 の長さの扱い（未起動だけ 8 epoch で始める / 最初の波も 8 epoch で起動し直す / 計画どおり）→ 回答「未起動だけ 8ep 始め」
    根拠に使った事実: run_arm_w2.sh は --fixed-epochs を渡す（train_t1b.py は sched = None、学習率は一定）。データの順序は torch.manual_seed(seed) だけで決まる。
      W1 の 8 epoch の run の最初の 4 epoch は 4 epoch の run と値が一致しない（$A/p1_e8/first4_vs_4ep.json、差は ±0.001 の程度。GPU の非決定性）。
      したがって「同じ手続き」であって「同じ値」ではない。spec.yaml meta.amendments の五つ目に記録（task-validate OK）
    計画の改訂（$A/p1_w2/plan.json rev 2）: 最初の波は変えない。w2_shuffle（入れ替えの三水準、8 epoch）を w2_l1（1 倍の三つの腕、8 epoch）より先に。
      条件つきの束 c_l0.333_e8・c_l0.1_e8（空・予測・正解を最初から 8 epoch）を、その水準の引き金が当たった時点で待ち行列に入れる
    道具（p1_w2.py）: 待ち行列は計画を毎回読み直し、push 済みのときだけ載せる（条件つきの束は自動で入る）。引き金は 4 epoch の run は自身の候補、
      8 epoch の走行中の run は 5 epoch 目の学習が始まった後に保存済みの val の予測を det_metrics.summary で採点して判定する（$O/p1_w2/cache）。
      見張り（monitor）は 60 秒ごとに異常と状態の変化を一行出し、15 分ごとに状態と終わりの見込みを出す。前の待ち行列（pid 1485557）と見張り（pid 1486687）は
      PID を指定して止める（束の処理は別のセッションなので止まらない。TaskStop は配下まで止めるので使わない）
    W1 の test の二段目（p1_score.py stage2 --gpu 0、14:13〜16:2x JST、W2 の学習と同じ GPU の空きで）: 入れ替えと予測の腕の六本。
      順序の検査（order_check.py）: n_scores 10、each_once・i_ok・j_ok・test_preds_match_scores すべて True。最初の test の採点は 13:10:44 JST
      （選定の push 274b2f52 の後、w の push a0c85032 は入れ替えと予測の採点の前）
    見張りの見込みの計算: epoch の始め（step 0）の速さを除いた（評価の直後で遅く出て、見込みが 2 時間ずれて見えた。16:04 JST）
    最初の波の終わり: 1/10 倍 18:17〜18:18 JST、1/3 倍 18:48 JST。待ち行列は w2_shuffle を GPU1（18:18）、w2_l1 を GPU0（18:48）に載せた
      水準 1/3 倍の引き金が当たった（正解の腕: 4 epoch 目が最良）→ 条件つきの束 c_l0.333_e8 が待ち行列に入った（GPU が空いた時点で載る）
      1/10 倍は三つの腕とも当たらない。水準としては入れ替えの腕（8 epoch の run の最初の 4 epoch）が出るまで未定
    最初の波の表（$A/p1_w2/table_wave1.{json,md}）と、終わった六本の修正 4 の E の確かめ（$A/p1_w2/checks.json）: 六本とも全部通った
      （学ぶ重みが W2 の定義と一致・外の重みを一つ混ぜた集合とは一致しない・凍結の hash が前後で同じ・学習率が計画の値・学習前の val が 0.7273450248398429 と
      完全一致・学習前の val の予測が検出塔単独の予測と一致）
    見張りの直し: 起動の直後（約 1 分、拡張の読み込み）をプロセスが無いと誤って出した（18:19 JST）→ 5 分続けて無いときだけ出す。
      確かめの計画と完了の差を、4 epoch と 8 epoch の同名の run で区別するよう直した

## 修正 6（利用者の決定 2026-12-10 19 時台 JST）: 外れた水準の 8 epoch の run を 4 epoch で止める

- 問い「外れた水準の 8 epoch の束は、4 epoch の時点で止めますか」への回答「1。ただし条件付き」。条件: (1) 4 epoch 目の val の記録と引き金の判定の後で止める、
  (2) 回し直しの危険を受け入れる（seed 123・456 が当たれば止めた run は最初から回し直し）、(3) 失う凍結の確かめの代わりを実装を読んで判断し、
  できなければ「未確認」と書く、(4) 止めた run を一覧に載せ、修正として契約に追記する
- 実装を読んだ判断（条件 3）: epoch ごとの保存（`--save-trainable-each-epoch`）と best の保存（`--save-trainable-only`）は学ぶ重みと `phase*` だけ
  （train_t1b.py の trainable_state、320〜325 行）。凍結の hash の前後は学習の終わりの t1b_result.json にだけ書かれる（364・595 行）。
  よって止めた run の hash の比較は不可。代わり: 検出塔の重み（sha256 照合）に `ckpt/epoch3.pth` を重ねて val を作り直し、学習中の
  `val_*_ep3.json.gz` と比べる（$A/tools/w2_proxy.py）。凍結した重みや buffer が学習中に変わっていれば一致しない。作り直した模型の
  凍結の hash が終わった run の「前」の hash（972cb1bd…）と同じことも記録する
- 対象（実行者の判断）: 利用者の条件の文は 1 倍の三本を数えているが、問いは水準単位なので、同じ規則に当たる入れ替えの腕（1 倍、1/10 倍）も含めた
- 仕組み: `p1_w2.py stopper`（60 秒ごと）。条件 = 計画に修正 6（plan.json rev 3 の early_stop）が在り push 済み、run が 8 epoch で条件つきでない、
  その水準の `level_trigger` が「外れ」、ログに `[t1b][ep4 ` があり 4 epoch 目の予測と `ckpt/epoch3.pth` が在る。止める相手は引数の
  `--run-name`・`--lr`・`--epochs`・`--ckpt-dir` と環境の `CUDA_VISIBLE_DEVICES` で一つに定めた学習の本体（DataLoader の worker は除く）。
  送る前に `$A/p1_w2/stopped.json` に判定の写しと最初の 4 epoch の val と止めた位置とプロセスの引数を書き、SIGTERM を送る。止めた後に、
  学習が続いている GPU で proxy を走らせる（待ち行列が空いた GPU に次の束を載せるのを塞がない）
- 試し: いまの 8 epoch の六本はそれぞれ学習の本体のプロセス一つに定まった。条件はどれも満たしていない（1/3 倍は当たり、1/10 倍と 1 倍は未定）
- 見込みの計算も直した: 外れた水準の 8 epoch の run は 4 epoch で止まるとみる（最短の見込みでは未定の水準も外れるとみる）
- **凍結の確かめの代わりの試し（19:07〜19:51 JST）と、rev 3 の文の訂正**:
  - 最初の試し（終わった run の 1/10 倍の正解の腕、4 epoch 目）: 作り直しは学習中の予測と 5 桁の丸めで一致しなかった（mAP 0.7343407 対 記録 0.7343390）。
    対照に使ったずらし方（decoder の 0 層目の注意の重みの全要素に 0.01）は、softmax の前の一定のずれになり出力をほとんど変えなかった（ΔmAP 2e-10）。対照として無効
  - やり直し（道具を、差を量で出し、対照を要素ごとに独立な 1% の揺れに替えた版）: 予測の一致の割合と score の差の平均は、学習前の作り直し 0.708・5.8e-6、
    4 epoch 目の作り直し 0.726・6.2e-6、4 epoch 目の凍結した重みに 1% の揺れ 0.008・4.4e-5。学習前の重み（凍結した重みは変わりようがない）でも約 3 割が
    一致しないので、作り直しの手順と学習中の評価のあいだに違いがある。作り直し同士は mAP が 16 桁まで同じ（揺れではない）。評価の関数・データ・仮想環境は
    学習と同じ（eval_detection、EGO_ROOT と EGO_ANN_DIR、.venv-relation-detr は同じ実体）。原因は UNKNOWN
  - 判断: 作り直しを確かめに使わない。止めた run の凍結した重みは、利用者の条件 3 のとおり「未確認」と報告に書き、作り直しの差は参考の値として
    $A/p1_w2/frozen_proxy.json に残す。rev 3 と契約の修正 6 の (3) の「終わった run ではそのまま一致し、ずらすと一致しない」は測ると違ったので、
    契約の文と plan.json（rev 4）を測った事実に合わせて直した。止める規則は変えない

## 修正 7（利用者の決定 2026-12-10 21 時台 JST）: 1/10 倍を 8 epoch の水準にする

- 指示「bengio の seed 42 の d10 の空・予測・正解も 8 epoch で回しなおして」。「d10」は 1/10 倍の水準と読んだ
- 実行者の判断: 入れ替えの 1/10 倍（8 epoch で走行中）は修正 6 で止めず 8 epoch まで回す。1/10 倍の候補は 8 つの epoch の終わりまで（引き金が当たった水準と
  同じ扱い）。4 epoch の三本（束 w1_l0.1）は記録として残し、選び方に使わない。1/10 倍の引き金は判定して記録だけする
- 道具: `p1_w2.py` に `forced8`（plan.json の forced_8_levels）を足し、条件つきの束の起動・止める判定・見込み・候補・確かめの計画と完了の差に当てた。
  `p1_w2.py plan7` で plan.json rev 5。試し: c_l0.1_e8 が待ち行列の候補に入り、入れ替えの 1/10 倍は「修正 7 で 8 epoch（止めない）」、1 倍の四本は
  引き金が未定のまま（外れなら 4 epoch で止める）
- 待ち行列と止める見張りは古いコードを読み込んだまま走っているので、push の後に入れ替える（待ち行列はそのプロセスだけを pid で止める。束は別の
  session で走っているので止まらない）

## 修正 8（利用者の決定 2026-12-10 21 時台 JST）: 修正 7 の取り消し

- 修正 7 の扱いの問いに「最初の 4 epoch だけ使う」。続く問いに「回し直しをやめる (推奨)」。1/10 倍は修正 5・6 の扱いに戻した
- `p1_w2.py plan8` で plan.json rev 6（forced_8_levels を外し withdrawn_forced_8_levels に写した）。c_l0.1_e8 は起動前だったので、回した run は無い
- 待ち行列と止める見張りは毎回計画を読み直すので入れ替えない。試し: 待ち行列の候補は c_l0.333_e8 だけ、入れ替えの 1/10 倍は「水準 0.1 の引き金が 未定」
  （外れなら 4 epoch で止める）

## 修正 9（andrew の知らせ 2026-12-10 21 時台 JST、利用者が渡した）: 他の seed の引き金と、一枚 5 本までの並べ方

- 知らせ: andrew の seed 123 の d10 の予測と正解が引き金に当たった。seed 42 の d3・d10 の空・予測・正解（8 epoch、6 本）をできるだけ早く起こしてほしい
  （本数と並べ方は bengio に任せる。andrew では一枚 5 本、1 本約 9 GB）
- 確かめ（読むだけ）: andrew の分岐の commit e37392e8 の w2_table.md・selection_w2.json。d10（det_lr_value 1e-05）の予測 0.7273/0.7276/0.7304/0.7296/0.7321、
  正解 0.7273/0.7300/0.7335/0.7341/0.7361（最後が最良で引き金）、空は学習前が最良。d3 の予測と正解も引き金
- 道具: `level_trigger` が plan.json の external_triggers を数える。`pack`（run を一本ずつ、一枚 5 本まで、本契約以外のプロセスが居ない GPU に、空き 10000 MiB
  以上で載せる。一本載せたら 120 秒待つ）。`run --only`。見込みは GPU ごとの合計の速さが一定とみる目安（forecast_packed）
- 試し: 1/10 倍と 1/3 倍は当たり、c_l0.333_e8 と c_l0.1_e8 が待ち行列の候補、入れ替えの 1/10 倍は「当たり」で止めない、1 倍は未定（外れなら 4 epoch で止める）。
  GPU の本数は 3 と 3、空きは 23547 と 22323 MiB
- 待ち行列（queue）を pack に、止める見張りを新しいコードに入れ替える（push の後）
- 2026-12-10 22:28 JST の実測: 一枚 5 本で、一枚の合計の速さは GPU0 約 4.0 it/s（3 本のときの約 3.3 から増えた）、GPU1 約 4.4 it/s。メモリは一枚約 40 GB
- 見込み（forecast_packed）を、run が GPU の合計の速さを分け合う 1 分刻みの計算に直した（待ち行列と同じく、空いた GPU に起動から 11 分後に載せる。
  3 本未満でも一本の速さは 合計/3 を超えないとみる）。初めの式（残りの合計 ÷ 合計の速さ）は、遅れて載る run が一本の速さで縛られることを数えず早すぎた
- 見込みで、4 epoch で止める run が水準の判定まで走り続けること（止める見張りと同じ）を数えた。すると残りの 2 本は 1 倍の判定（01:40 頃）で二枚同時に
  空き、本数の少ない GPU0 に 2 本とも載る見込みで、GPU0 が 12/11 13:51、GPU1 が 08:45 と偏った。1 本ずつ分けると 11:26 と 11:58（終わりが約 2 時間早い）
- pack と見込みの載せ方を直した: 二枚とも載せられるときは、それぞれへ載せた見込みを最後まで計算して、早く終わる方へ載せる。pack を pid だけ止めて起動し直す
  （起動済みの 4 本は別のセッションで走るので止まらない）
- 23:02 JST: 学習の道具の速さ（train_t1b.py の rate）は epoch の始めからの平均で、一枚の本数が途中で 3 → 5 に変わった run では今の速さより高く出る。
  22:28 の「一枚の合計の速さが約 4.0・4.4 it/s に上がった」はこの平均を足したもので、過大だった。一枚 5 本の中で始まった epoch の速さは一本 0.6〜0.7 it/s
  （合計約 3.0〜3.5 it/s。3 本のときの約 3.3〜3.6 とほぼ同じ）。詰めた効果は、主に空きを作らずに早く始めることと、二枚の終わりを揃えることにある
- progress の速さを、ログの最後の行の step とログの更新時刻の記録（保存先 logs/progress_samples.json）から、同じ epoch の直近の二つの記録で測る形に直した
- 2026-12-11 00:35 JST: W2 の学習は bengio では決定的でない。同じ設定・同じ seed の 8 epoch の run と 4 epoch の run（引数の差は epochs だけ。学習率の
  段は epochs−2 なので最初の 2 epoch は同じ）の 1 epoch 目の val が一致しない: 1/3 倍 空 0.7264 → 0.7270、予測 0.7303 → 0.7297、正解 0.7316 → 0.7328、
  1/10 倍 空 0.7267 → 0.7269（差は最大 0.0012）。andrew の「8 epoch の run の epoch −1〜3 は 4 epoch の run と完全に一致（W1 の 9 本）」は W2 には
  当てはまらない。原因は未確認（仮説: W2 は末端ブロックまで学習するので、勾配が MS-Deform-Attn の CUDA の逆伝播（atomicAdd）を通る。一枚の本数は
  数値の決め方を変えないはずだが、これも測っていない）。8 epoch の run の候補は 8 epoch の run 自身の val で選ぶので、選び方の手続きは変わらない
- 2026-12-11 02:08 JST: 1 倍の引き金は当たり（seed 42 の正解の腕。val 学習前 0.7273、epoch 0〜3 = 0.7323、0.7283、0.7269、0.7334。最後の epoch 3 が最良）。
  空 0.7263/0.7214/0.7149/0.7212（学習前が最良）、予測 0.7304/0.7250/0.7230/0.7284（epoch 0 が最良）、入れ替え 0.7257/0.7208/0.7158/0.7215（学習前が最良）。
  これで三つの水準すべてが当たりになり、修正 6 の止める対象は残らなかった。止める見張りは何も止めずに終わった（止めた run は無い。stopped.json も無い）。
  1 倍の 4 本は 8 epoch まで続ける。残りの 2 本（1/10 倍の予測・正解）は、走っている run が終わって一枚 5 本未満になったら載る

## 2026-12-11 09 時台 JST: 入れ替えの腕の水準の選定と外側の水準（修正 4 の C）

- 入れ替えの三水準（seed 42、8 epoch。三水準とも引き金が当たりなので、候補は学習前と 8 つの epoch の終わり）が 09:03 JST までに全部終わった。
  選んだ候補の val: 1 倍 0.7273（学習前）、1/3 倍 0.7273（学習前）、1/10 倍 0.7281（epoch 1）。三水準の最高を採る規則で 1/10 倍。
  端なので外側の 1/30 倍（det_lr 3.33e-6）を seed 42 で足す。三本とも exit 0、凍結した重みの hash は学習の前後で一致
- 道具: `p1_w2.py outer`。三水準の候補が確定した腕だけ選び、plan.json の selection_seed42 に写しを置く。端なら外側の run を束 o_l0.0333_<腕> として足す
  （rev 8）。ほかの三つの腕はまだ確定していない
- 外側の run の長さ: 修正 5 の (2) の「未起動の run は最初から 8 epoch」は対象の run を列挙していて、外側の run を含まない。よって修正 4 の C の
  素の規則で足した（4 epoch。水準の引き金が当たれば、条件つきの束 c_l0.0333_e8 で最初から 8 epoch で回し直す）。plan.json の epochs 欄の
  「ほかは 8」は修正 5 の列挙より広く書いていた（計画の書き方の誤り）。最初から 8 epoch にするかは利用者に問うた（返事があれば計画を直す）
- 待ち行列: 一枚だけ載せられるとき（いまは GPU1 が 4 本）、もう一枚が空くのを待って載せる方が見込みで 10 分より早く終わるなら待つ。
  いま GPU1 に載せると seed 42 の束の終わりの見込みは 21:59。GPU0 の 1 倍の 3 本が終わるのを待って載せると 20:53
  （GPU1 の 1/10 倍の予測・正解と、GPU の合計の速さを分け合わないため）。見込みの表示も同じ選び方にした
- 見込みの誤り: 全体の見込みの早い方は seed 456 を 4 epoch とみていた。修正 5 で未起動の run は 8 epoch で、三水準とも当たったので seed 456 は 8 epoch。
  早い方は約 5 時間早すぎた（例: 08:56 の報告の「12/12 5:25 頃」は、正しい式で約 10:45 頃）。式を次のとおり直した
  - 早い方 = seed 42 の束の終わり + 8 epoch + test と報告
  - 遅い方 = max(回し直しの最悪, 束の終わり + まだ選んでいない腕の外側) + 8 epoch + test と報告
- 最悪の見込みでは、引き金が未定の水準の回し直しを、同じ腕の条件つきでない run の後に続けて回すとみるようにした
  （引き金は条件つきでない run が終わるまで決まらないため）。以前は、いますぐ並べて回すとみていた
- 修正 10（利用者の決定 2026-12-11 10:2x JST、問い「外側の水準の run を最初から 8 epoch で回しますか？」への回答「最初から 8 epoch」）:
  入れ替えの 1/30 倍（起動前）を 4 epoch から 8 epoch に直し、条件つきの束 c_l0.0333_e8 を外した（plan.json rev 9）。`outer` の既定の長さを 8 にした。
  外側の水準の run は修正 6 の止める対象でないので、見込み（planned_epochs）でも 8 epoch まで走るとみる。計画を書き換えてから push するまで、
  待ち行列は「push されていない」で起動しなかった（10:34 JST）
- 10:42 JST: 待ち行列が、外側の 1/30 倍（8 epoch）を GPU0 の空きを待たずに GPU1（5 本目）に載せた。原因は見込みの GPU の合計の速さの式。
  合計を走行中の run の速さの実測の和にしていたので、GPU0 の 1 倍の 3 本が終わった直後は、残る 2 本の速さ（5 本で分け合っていた時の 0.66 it/s）の和
  1.33 it/s が GPU0 の合計に見えた（GPU0 に載せると 12/12 13:20 に終わる見込みになり、GPU1 を選んだ）。速さが測れていない起動直後の run は
  RATE_REF を合計に足していた（GPU1 を速く見せた）。直した: 合計 = max(実測の和, 3 × RATE_REF)、速さが測れていない run は足さない。
  直した式で、GPU1 のままなら seed 42 の束の終わりは 22:25、GPU0 に載せ直すと 21:33（GPU1 は 20:34）
- 載せ直し: 起動のたびに MS-Deform-Attn の拡張を共有の場所（~/.cache/torch_extensions/py311_cu118/MultiScaleDeformableAttention、錠 lock）で
  組み立て直している（build.ninja をプロセスごとに書くため）。組み立ての途中で止めると錠が残り、後の run が待ち続けるので、錠が無く組み立ての
  プロセスが居ないことを確かめてから、その run のプロセスの組（pack が start_new_session で起こした組 1783158）だけに SIGTERM を送った。
  run の出力先（起動直後で学習の step は無い）は消さずに $O/p1_w2/aborted/ へ移し、待ち行列を直したコードで起こし直した

## 修正 11（学習なしの確かめを三つ。2026-12-11 12 時台 JST に受け取った）

- 利用者の決定。本文は spec.yaml meta.amendments の 2026-12-11 の二件目にそのまま写した（make task-validate は通った）。
  受け取った時点で W2 の seed 42 の 7 本が走行中。本修正は GPU を使わず、それらを止めない
- 道具: `tools/probe2.py`（12-10 の probe.py を import して同じ読み方・監査の仕組みを使う）。CUDA を見えなくしてから torch を読む。
  作業のプロセスは 6 本（12-10 の 16 本から絞った）、一本一スレッド、nice 19。出力は $A/probe2/（表と規則）、フレームごとの値は $O/probe2/
- 材料（どれも bengio に在った。andrew から持ってきたものは無い）
  - B と点数を直す元: 検出塔単独の保存済みの val の予測（$O/p1/plain/plain_val_preds.json.gz。12-10 と同じ）
  - 1a・1b・1c・1e: 12-10 が train で当てはめた val の確率（$O/probe/probs_{S0_s42,S1_s42,S2,S1shuf_s42}.npz）をそのまま使う。
    当てはめは工程塔の出力だけを入力にし、C は train の中の動画単位の 5 分割で選んでいて、修正 11 の指定と同じ。hash は p1.json に記録。
    S2 の C は 12-10 に GPU の解き方で選んだ（本修正では GPU を使っていない。12-10 の scikit-learn の当てはめ直しとの差 3.0e-08）
  - 2b の交差適合用の検出塔の train の予測: 10-18 の契約の signals/cf/D0_train.npz（H1・H2 の検出塔、i_crossfit_check.json で担保）
  - 枠ごとの特徴: 10-18 の契約の signals/final/D0-INST_{train,val}.npz と signals/cf/D0-INST_train.npz が在る（検出塔の上位 11 個の
    15 クラスの点数・枠・埋め込み 256）。保存済みなので枠ごとの比べは行う（順伝播で作り直さない）
- 実装で決めたこと（測る前。probe2.py の冒頭に同じ文）
  - 確かめ 1 の主の直し方（規則に使う）は logit(s') = logit(s) + w·ℓ。参考に 12-10 の s × p^w（w = 1 が 12-10 と同じ計算）、
    補足に在否の合成そのもので直す logit(s) + logit(B) + w·ℓ を並べる。修正の文の「対数の領域での和」と「点数 × 確率」を区別するため、
    前者を logit（対数オッズ）の領域と読んだ
  - 1d の窓は同じ動画の注釈フレームの並びで前後 k 個（自身を含まない）。動画全体は自身を除く
  - 確かめ 2 の表は八工程（P8 と同じ）× 15 クラスの在る割合 (在る数 + 0.5) / (フレーム数 + 1)。予測の工程は確率で割合を混ぜてから logit。
    disinfection（train の動画 06 の 11 フレームだけ）は除く
  - 確かめ 3 の「さらに」は、全クラスに当てる版と signature の 5 クラスに当てる版の両方で、確率の最大値で絞った
- 結果（12:27 確かめ 2・3、12:40 確かめ 1）: 共通の基準は三つとも通った。規則 2・3 は差が出る、規則 1 は 1b・1d とも無い（重み 1 で 1e が 1b を
  上回ったので 1b の読みは保留）。値は probe2/REPORT.md。確かめ 2・3 の初回は交差適合の D0 の並び（H1 の動画、H2 の動画の順）を
  train の並びと同じとみて assert で止まった。名前で並べ直して回し直した（値の出る前に止まったので、値は一度だけ出ている）
- 1d の動画全体の平均は自身を除くので、同じ動画の中では自身の点数が高いほど小さい（単独の在否 AP 0.2348）。窓の定義の性質として報告に書く
- 枠ごとの比べの C の格子: 最初の格子 (1e-2, 1e-1, 1) で十本とも端の 1e-2 を選んだ。下へ 1e-3・1e-4 を足して回し直した
  （選び方は同じ train の中の動画単位の 5 分割の log loss。最初の格子の値は probe2/box_first_grid.json に残す）。格子を決める時に下の端を
  12-10 の格子（1e-4 から）より狭くしたのは私の誤り
- 枠ごとの比べの判断: 枠は D0-INST ではなく D0-INST-UQ を使った（D0-INST は後処理の上位を順に取るので、同じ query がクラスを変えて並ぶ。
  val の最初のフレームでは上位 3 行が同じ枠だった）。1c の backbone の特徴（2048）は train で PCA 64 次元に縮めた（枠 10 万 6 千 × 多クラスの
  当てはめの重さを抑えるため。1b と同じ次元）。広げた格子では十本とも C が格子の内側（1e-4 の log loss は 1e-3 より大きい）
- 回し直しの log の loky の resource_tracker の Traceback（共有メモリの片付けの数え違い）は終了コード 0 で、値は書けていた。無害とみた。
  scikit-learn の「y_prob が 1 に和しない」警告 30 件は、折りの train に無いクラスの列が 0 で、log loss の前に 1e-7 で切るため。
  C の選定の log loss にだけ効き、すべての C と特徴の組に同じようにかかる
- 空の腕の三水準（seed 42、8 epoch。三水準とも引き金が当たり）が 13:45 JST に揃った。選んだ候補の val: 1 倍 0.7273（学習前）、1/3 倍 0.7273
  （学習前）、1/10 倍 0.7289（epoch 1）。三水準の最高で 1/10 倍。端なので外側の 1/30 倍（det_lr 3.33e-6、8 epoch）を seed 42 で足した
  （`p1_w2.py outer`、束 o_l0.0333_empty）。二本とも exit 0

## 修正 12（枠ごとの当てはめで検出の点数を付け直す。2026-12-11 13 時台 JST、「最優先で」）

- 利用者の決定。本文は spec.yaml meta.amendments の 2026-12-11 の三件目（make task-validate は通った）。W2 の 4 本は走行中のまま
- 道具: `tools/probe2_rescore.py`（probe2 の当てはめと採点の関数を使う）。CPU だけ、作業のプロセス 6 本、nice 19
- 付け直す対象の対応: 予測 454500 件のうち 130277 件（0.287）が修正 11 の枠（D0-INST-UQ の 16665 個）から出ていた。
  枠の一致（差の最大 1e-4 未満、二番目に近い枠は 3.5e-4 以上離れている）で取り、点数がその枠のそのクラスの確率と完全に一致（差 0）
- 上限は二通り（背景の枠も下げる A と、正解の枠に重なる枠だけを直す B）。記録の +0.034 は塔 2 Fold A の Δ(b)−(a)（予測の全件のクラスを
  書き換えて重複を除く直し方）で、付け直しの対象と直し方が違う
- 取り違えの件数は記録の SPEC §4.4 の足切り（score 0.05）と取り違えの定義（クラスを問わず IoU が最大の正解の枠のクラスが違う）を
  五クラスの間に絞って数えた。直す前は 3895 件
- 修正 11 の確かめ 2・3 の最高を、利用者の挙げた +0.0050（予測の工程の最高、3_sig・重み 0.5）と、正解の工程の最高 +0.0080 の両方で並べる
- 待ちの道具の誤り: 終わりを待つ until の pgrep -f が自分自身の命令の行に一致して終わらなかった（修正 11 の確かめ 2・3 と修正 12 の二度）。
  値には影響しない。[p] の形で探すように直した
- 14:19 JST: 一枚 2 本になった GPU の速さが 1.6 it/s ずつ（合計 3.2）と出た。見込みの式は一本の速さを 合計 / max(本数, 3) としていて、
  2 本のときに 1.1 it/s とみていた（見込みが遅すぎた。seed 42 の束の終わり 12/12 00:28 → 直した式で 12/11 21:06、全体 12/12 14:37 〜 12/13 01:16
  → 12/12 11:14 〜 21:53）。頭打ちの本数を 2 にした（SAT_N）。1 本だけのときの速さは測っていないので、2 本のときと同じとみる（遅めの見込み）

## 修正 13（修正 11・12 の学習なしの形を test で採点する。2026-12-11 15 時台 JST、「修正13、最優先で」）

- 利用者の決定。本文は spec.yaml meta.amendments の 2026-12-11 の四件目（make task-validate は通った）。W2 の 4 本は走行中のまま。CPU だけ、作業のプロセス 6 本、nice 19
- 主の値（修正 13 の本文で test を見る前に固定）: 2a 重み 0.25、2b 重み 0.5、3_sig 重み 0.5、枠ごとの付け直し 19 次元・275 次元の時間ヘッドの中間・logit・重み 0.25。
  test の値で設定を選び直さない。test に規則は置かれていないので、規則の判定は書かない
- 材料はすべて bengio に在る（andrew から持ってこない）: 検出塔単独の test の予測 `$O/p1_final/test_preds/plain.json.gz`、
  工程塔の test の確率と入れ替え `$O/signals/phase/s{42,123,456}/P8_test.npz`・`P8shuf_test.npz`、test の入れ替えの対応 `$O/signals/shuffle_map/mapping_test.json`、
  test の枠ごとの特徴 `$O/signals/det/final/D0-INST-UQ_test.npz`（本契約の E で作った。val の作り直しは 10-18 の契約の val と一致）
- test の読み方: 正解の工程は `dt_common.sequences(..., allow_test=TEST_KEY)`（採点の経路）。test に disinfection の フレームは無い（0 件）
- 足りない材料: 時間ヘッドの中間（S1）の test は保存されていない（修正 11 の 12-10 の道具が train・val だけ作った）。作るには工程塔の CPU の順伝播が要る。
  修正 13 の「順伝播で作り直さない」は枠ごとの特徴の文に付くが、S1 は andrew から持ってきてよい材料の一覧にも無い。利用者に諮る（下に結果を書く）
- 表と当てはめ: 出やすさの表は修正 11 と同じ関数で train から作り直し（決定的）、val の値が p23.json と一致することを確かめる。
  枠ごとの当てはめは保存していなかったので、修正 11・12 と同じ材料・同じ C で当て直し（決定的、C の選び直しはしない）、val の枠の平均適合率と付け直しの val の値が box.json・p12.json と一致することを確かめる
- seed: 表引きは三つの seed の P8 で引く。「その平均」は三つの seed の値の平均。枠ごとの当てはめは seed 42 の入力で当てたものなので、
  時間ヘッドの中間（seed ごとに表現の空間が違う）の腕は seed 42 だけ。工程の確率の腕（参考）は確率の意味が seed で揃うので三つの seed に当てる
- 参考: 修正 11 の確かめ 2・3 の表（2a・2b・3_sig・3_gate・3_gate_sig、重み 3 つ）と修正 12 の表（4 つの付け直し方）。上限（正解のクラスを与える）と確かめ 1（在否の当てはめ。test の材料が無い）は入れない
- 学習した P2L の test の記録（対の契約の分岐）は 4 epoch の版（名前に _ep8 が無い。pred_noCF・pred_CF・shuffle の seed 456 が無い）と 8 epoch の版（_ep8。empty は 4 epoch の版だけ）がある。両方を名前のとおり並べる
- 諮った結果（2026-12-11 15 時台 JST、AskUserQuestion）: 時間ヘッドの中間の test は「CPU で作ってよい」。枠ごとの付け直しの seed は「seed 42 だけ」。
  作り方は 12-10 の道具の tower_reprs（確定の工程塔 seed 42、CPU、保存済みの backbone の特徴）。val を作り直して保存値と一致すること、
  test の softmax が保存済みの P8_test と 1e-2 未満で合うことを確かめる（`$O/probe2/S1_s42_test.json`）
- 採点の順: main（主の値。時間ヘッドの中間の腕を除く）→ s1（S1 の test）→ s1box（main で当てた当てはめを保存して使い、時間ヘッドの腕の主の値）→ ref（参考）
- 15:56 JST: 参考の値（216 件）が出た。主の値（15:17、時間ヘッドの腕 15:21）と分けて probe2/REPORT.md の 6.4 節に置いた。参考の値から設定を選び直していない。
  採点の間（15:05〜15:56）の W2 の速さは 1.51〜1.6 it/s（採点の前と同じ帯）

## W2 の seed 42: 予測の腕と正解の工程の腕の水準（2026-12-11 18:30 JST）

- 1/10 倍の 2 本（pred_noCF・gt、8 epoch）が 18:30 に exit 0。`p1_w2.py outer`（修正 10 で外側は 8 epoch）で選んだ
- 予測の腕（pred_noCF）: 1 倍 0.7304、1/3 倍 0.7308、1/10 倍 0.7320 → 1/10 倍（端）。外側の 1/30 倍を seed 42・8 epoch で足す（束 o_l0.0333_pred_noCF）
- 正解の工程の腕（gt）: 1 倍 0.7335、1/3 倍 0.7344、1/10 倍 0.7355 → 1/10 倍（端）。外側の 1/30 倍を seed 42・8 epoch で足す（束 o_l0.0333_gt）
- 四つの腕すべてで 1/10 倍が選ばれ、すべてに 1/30 倍の外側の run が付いた。andrew の seed 123 にも 1/30 倍が要るかは、外側の値が出てから決まる
- 18:31〜18:34 JST: 待ち行列が外側の 2 本を GPU0（工程の予測の腕、3 本目）と GPU1（正解の工程の腕、1 本目）に載せた。18:31 の時点では GPU1 が
  載せられる状態に無かった（終わった 2 本の後始末の間）と読む。GPU1 に一本だけ載った run の速さが 2.9 it/s と出た（二本で 1.6 ずつ、三本で 1.1 ずつ）。
  見込みの式は一本だけのときも 二本のときの速さ（合計 / 2）とみていた（14:19 の直し）。一本の速さを min(合計 / 本数, 2.9) に直した。
  直した式で seed 42 の束の終わりは 12/12 00:13（GPU1 は 12/11 22:41）、全体 12/12 14:22。工程の予測の腕を GPU1 へ載せ直すと二本で分け合って
  01:35 頃になり遅いので、載せ直さない。待ち行列は直したコードで起こし直す（走行中の run は別のセッションなので止まらない）
- **18:45 JST、私の誤り: 走っていた W2 の 4 本を止めてしまった。** 待ち行列を直したコードで起こし直すため、待ち行列を回していた裏の命令を
  実行基盤の TaskStop で止めた。待ち行列が起こした学習の run は start_new_session で別のセッションにしてあり、止まらないと考えていたが、
  TaskStop はその命令から起きたプロセスを全部止めた（4 本とも exit_code.txt を書かずに消えた。GPU は空になった）。
  止まった run: 入れ替えの腕 1/30 倍（8 epoch 中 7 epoch を終え、最後の epoch の 1500/4809）、空の腕 1/30 倍（5 epoch を終え、6 epoch 目の 500）、
  工程の予測の腕 1/30 倍と正解の工程の腕 1/30 倍（起動直後、epoch 1 の途中）。学習の道具（scripts/train_t1b.py）に再開の仕組みは無く
  （最適化の状態を保存しない）、途中から続けると他の run と学習の手順が変わるので、4 本とも最初から回し直す。
  出力先は消さずに `$O/p1_w2/aborted/l0.0333_e8__<run>__killed_20261211_1845` へ移した。組み立ての錠（MS-Deform-Attn）は残っていない
- 待ち行列は直したコードで起こし直した（18:46）。待ち行列を起こし直すときは、待ち行列が起こした run が走っていないときだけ行う。
  止めるなら待ち行列の python のプロセスだけを PID で止める（TaskStop を使わない）
- 18:47 JST、待ち行列を実行基盤の外へ出した。先に試した（scratchpad の試し）: 裏の命令の親だけを PID で止めても、start_new_session の子は
  init の下へ移って残る。実行基盤が子をまとめて止めるのは TaskStop のときだけ。そこで実行基盤の下で起こし直した待ち行列（pid 1889944）だけを
  PID で止め（そのとき走っていた入れ替えの腕の run pid 1890006 は残った。ほかに起動は無かった）、`setsid nohup python p1_w2.py pack`
  で起こし直した（pid 1891120、出力 `$O/p1_w2/logs/pack_daemon.log`、PID は `pack_daemon.pid`）。監視（monitor と出力の追いかけ）は
  run を起こさないので、実行基盤の下のままにする
- 20:0x JST、外側の 4 本が終わってからすぐ次へ進めるよう、`p1_w2.py final` を足した（学習の run には触れない）。端を採った腕は、外側の候補が
  確定したら三水準と外側の値から同じ規則（choose_level）で選び直し（外側は一度だけ）、四つの腕が確定したら seed 456 の四つの腕を
  腕ごとに採った水準・8 epoch で計画に足す（束 s456_<腕>、波 6）。試し（書かない）: 外側の候補を作り物にして、予測の腕で外側が上なら外側、
  入れ替えの腕で小数第四位の丸めが同点なら 1/10 倍、ほかは 1/10 倍を採り、seed 456 の学習率と置き場が採った水準のものになることを確かめた。
  いまの候補では四つとも「未確定」で何も足さない。見込みの seed 456 の長さを、一枚に三本の速さ（1.1 it/s）から二本ずつの実測（1.6 it/s）に直した

## W2 の外側の水準 1/30 倍の引き金（2026-12-11 22:36 JST）

- 当たり。正解の工程の腕（gt@1/30、8 epoch）の最初の 4 epoch の候補で、最良が最後の epoch（3）で 0.7358（学習前 0.7273、epoch 0〜2 は
  0.7325・0.7339・…）。修正 10 の (2) により、1/30 倍の run は 8 つの epoch の終わりを候補にする（外側の 4 本が終わる 12/12 02:10 頃に最後の選定）
- 予測の腕の 1/30 倍の最初の 4 epoch は最良が epoch 0 の 0.7311（引き金に当たらない）。空と入れ替えの腕は判定の時点で 4 epoch 目の val が未着
- 正解の工程の腕の最後の選定は、残りの epoch の値によらず 1/30 倍になる（1/30 倍の候補の最高は 0.73575 以上で、1/10 倍の 0.73546 と
  小数第四位の丸めで並ばない）。よって andrew の seed 123 にも正解の工程の腕の 1/30 倍（8 epoch）の run が要る。利用者に知らせた
- 22:50 JST、空と入れ替えの腕の 1/30 倍の最初の 4 epoch も出た（学習前・epoch 0〜3）: 空 0.7273・0.7276・0.7282・0.7243・0.7263、
  入れ替え 0.7273・0.7261・0.7286・0.7242・0.7263。入れ替えの腕も 1/30 倍の候補の最高が 0.7286 以上で、1/10 倍の 0.7281 を丸めで上回るので、
  最後の選定は 1/30 倍に決まる（andrew の seed 123 にも入れ替えの腕の 1/30 倍が要る）。空（1/10 倍 0.7289）と予測（1/10 倍 0.7320）は残りの epoch 次第
- **23:40 JST、22:50 の記録の誤りを直す。** 22:50 に書いた空と入れ替えの腕の 1/30 倍の最初の 4 epoch の値は、18:45 に止めた前の run のものだった。
  走行中の 8 epoch の run の候補は、保存した val の予測を採点して `$O/p1_w2/cache/<置き場>__<run>.json` に写しを置き、次からはその写しを読む
  （first4）。写しの名前は置き場と run の名前だけなので、同じ名前で回し直した run でも前の run の写し（空 17:54、入れ替え 15:40 に作ったもの）を
  読んだ。正解の工程と予測の腕は、前の run が 4 epoch に届く前に止まっていて写しが無く、今の run の値だった。
  直した: 写しが今の run の起動（start.txt）より古ければ使わずに作り直す。前の run の写し 2 件は消さずに `$O/p1_w2/aborted/cache_killed_20261211_1845/` へ移した。
  作り直した今の run の値（学習前・epoch 0〜3、train.log の val と一致）: 空 0.7273・0.7272・0.7277・0.7249・0.7261、
  入れ替え 0.7273・0.7276・0.7290・0.7241・0.7257。引き金は当たりのまま（正解の工程の腕）。入れ替えの腕は今の run でも 0.7290 が
  1/10 倍の 0.7281 を丸めで上回るので、1/30 倍に決まる結論は変わらない。空の腕は 0.7277（1/10 倍 0.7289）で残りの epoch 次第。
  最後の選定（終わった run）は写しではなく t1b_result.json の値を使うので、この誤りの影響は受けない
- 01:20 JST、予測の腕の 1/30 倍の epoch 6 の val が 0.7323（train.log）。1/10 倍の 0.7320 を小数第四位の丸めで上回るので、予測の腕も
  最後の選定は 1/30 倍に決まる（andrew の seed 123 にも予測の腕の 1/30 倍が要る。利用者に知らせた）。空の腕は epoch 5 まで最高 0.7277（1/10 倍 0.7289）

## W2 の最後の選定（seed 42）と seed 456 の計画（2026-12-12 02:19 JST）

- 外側の 1/30 倍の 4 本（8 epoch）が全部 exit 0（GPU1 の 2 本 02:03、GPU0 の 2 本 02:18）。`p1_w2.py final` で選んだ（val の overall mAP、
  候補の最良。1/30 倍は引き金が当たったので 8 つの epoch の終わりを候補にした）:
  - 空: 1 倍 0.7273・1/3 倍 0.7273・1/10 倍 0.7289・1/30 倍 0.7277 → 1/10 倍
  - 予測（pred_noCF）: 0.7304・0.7308・0.7320・0.7323（epoch 6）→ 1/30 倍（外側を採った。印）
  - 入れ替え: 0.7273・0.7273・0.7281・0.7290（epoch 1）→ 1/30 倍（外側を採った。印）
  - 正解の工程: 0.7335・0.7344・0.7355・0.7368（epoch 5）→ 1/30 倍（外側を採った。印）
- 外側は一度だけなので、1/30 倍を採った腕にさらに外（1/100 倍）は足さない
- seed 456 の四つの腕を、採った水準・8 epoch で計画に足した（束 s456_<腕>、波 6。空は 1/10 倍、ほかは 1/30 倍）。push の後に待ち行列が載せる
- andrew の seed 123 は、予測・入れ替え・正解の工程の 1/30 倍（8 epoch）が要る（空は 1/10 倍で、andrew の d10 の run がある）。利用者に知らせた
- 03:0x JST、私の誤りを直す: 22:36〜02:19 に「andrew の seed 123 にも 1/30 倍の run が要る（手配を）」と利用者に伝えたが、andrew の分岐を
  読むと（読むだけ、33f115a8）、andrew は seed 123 の d30（1/30 倍）の四つの腕を先回りで回し終えていた（入れ替えは利用者の決定 12-11 10:4x、
  空・予測・正解は波 13・14。いずれも exit_code 0、選定の記録 selection_w2_ep8.json）。andrew の w2.py level も 02:26 に同じ水準
  （空 d10、予測・入れ替え・正解 d30）を確定している。seed 456 は andrew では回さない（andrew の audit、二重に回さないため）。
  確かめずに「要る」と伝えたのは、andrew の分岐を読まずに推した誤り
- 03:0x JST、W2 の test の道具（seed 456 の学習の待ちのあいだ。test はまだ一枚も読んでいない）: 対の契約の採点の道具の新しい版
  （andrew の分岐 33f115a8 の score.py・common.py・metrics.py。読むだけ）を p1_tools_w2/ に写した（要約値は p1_tools_w2/SOURCE.json。
  古い写し p1_tools/ は変えない）。tools/p1_w2_test.py（選定の記録・正解の腕の test の信号・採点・w）と tools/p1_w2_score1.py（検出器の
  仮想環境で score.score_test を呼ぶ）を足した。順序は対の score.py の guard_test と同じ意味（選定の記録が push 済み → run ごとに一度 →
  空の腕が先、w の記録が push 済みになってから予測・入れ替え・正解の腕）。andrew の seed 123 の水準は andrew の w2_level.json から読み、
  本契約の最後の選定と違えば止まる
- 03:0x JST、採点の経路の陽性対照（val だけ）を GPU0・1 で回し始めた（seed 42 の選んだ 4 本。作業用の置き場 $O/p1_w2/scorepath_check で、
  test の名前の場所に val の注釈と信号を置く。test の注釈・信号は読まない）。学習中の 2 本ずつと GPU を分け合うので、seed 456 の学習が数分遅れる
- 03:2x JST、採点の経路の陽性対照（val だけ）: 4 本とも pass（p1_w2/scorepath_check_gpu0.json・gpu1.json）。score.score_test（写した対の道具）を
  val で走らせた予測が学習中の val の予測と完全に一致（score・枠の差の最大 0、クラスの不一致 0）し、一つ前の epoch の予測とは一致しない。
  空 seed 42（epoch 1、信号は零）、予測（epoch 6、pred）、入れ替え（epoch 1、shuffle）、正解（epoch 5、gt）。背景の命令の終了コード 1 は
  最後の確かめの表示（zsh の tail -4 に二つのファイル）の誤りで、二つの検査はどちらも exit 0
- 03:2x JST、対の契約と同じ様式の W2 の val の表（p1_w2/w2_table.md・json、p1_w2_test.py table。test は読まない）を seed 42 の完了した run で作った
  （38 行、完了していない 4 本 = seed 456 は表に入れない。選んだ epoch と学習前の AP は記録と一致）。seed 456 が終われば作り直す。
  CPU で 6 分（24 コア中およそ 8）。学習の速さは 1.53〜1.54 it/s（03:11 の監視）に少し下がった
- 03:3x JST、時刻の書き違いを直す（RESULT の下書きで見つけた）: 6 行目の「開始（2026-12-08 19:00 ごろ）」と 30 行目の「回答（2026-12-08 19:10 ごろ）」は
  UTC で、JST では 2026-12-09 04:00 ごろと 04:10 ごろ（spec.yaml の created_at 2026-12-08T15:30Z = 12-09 00:30 JST、gpu-acquire の待ちの始まり
  04:02:18 JST、最初の commit 6e81951e 12-09 04:23 JST と辻褄が合うのはこちら）。元の行は書き換えない
- 03:4x JST、受け渡しの印（handoff/handoff.json）に SPEC §3 の二行目の「選定の記録、w の記録」が入っていなかったので足した（handoff.py add）:
  arm_selection（1398cee7）、w_record（004f1af4）、P1 の W1 の selection（274b2f52）と w（a0c85032）。W2 の選定と w は出たら足す。
  handoff.py verify --tamper: 32 件すべて印と実体が一致、一バイト変えた写し（phase_groups）は一致しない
- 03:4x JST、終わりの試験（始点と同じ条件。HEAD ddef5967 を scratchpad の worktree に取り出し、追跡外の材料へのリンクを置き、GPU は見せない）:
  12 failed, 1036 passed, 21 skipped（72.6 秒）。失敗の名前の集合は始点と同じ 12 件（test_check_spec 1、test_engines 1、test_fetch_task 1、
  test_research_logger 4、test_stage1_ptower_heads 4、test_stage1_ptower_r3 1）。この後の commit は出力先の記録と文書だけで、試験の対象のコードは変えない。
  worktree は消した

### P1 W2 の選定（2026-12-12 10:0x JST。seed 456 の 4 本が 09:42〜09:57 に終わった後）

- seed 456 の 4 本は 4 本とも exit 0（入れ替え 09:41、正解 09:42、空 09:57、予測 09:57 JST）。p1_w2.py check（10:01 JST）:
  all_runs_ok True、plan_diff_empty True（plan_minus_done・done_minus_plan とも空）、stopped_at_4_listed 空
- p1_w2_test.py select（09:57〜10:01 JST、val だけを読む。test は読まない）。選んだ epoch と val の overall mAP:
  空（0.1）seed42 ep1 0.7289・seed456 ep0 0.7307 / 予測（0.0333）seed42 ep6 0.7323・seed456 ep5 0.7319 /
  入れ替え（0.0333）seed42 ep1 0.7290・seed456 ep0 0.7285 / 正解（0.0333）seed42 ep5 0.7368・seed456 ep5 0.7355。
  選んだ epoch の val の予測を採点し直した値と選定の値の差の最大 0.0（8 本）。andrew の seed 123（読むだけ、33f115a8）:
  空 ep-1 0.7273、予測 ep3 0.7324、入れ替え ep-1 0.7273、正解 ep3 0.7371。andrew の水準（w2_level.json）は四つの腕とも本契約と同じ
- 私の報告の誤り: 09:42 に利用者へ「入れ替えの腕（seed 456）は val がどの epoch でも学習前を上回らず、学習前が選ばれる見込み」と書いた。
  学習の記録の最後の行（[t1b] DONE best@ep7 mAP=0.7228）を読んだ推測で、候補の値を見ていなかった。実際は ep0 が 0.7285 で学習前の
  0.7273 を上回り、ep0 が選ばれた。t1b の「best@」の行は本契約の選定の規則（学習前を含む九つの候補の最良）ではない。選定は道具の値だけによる
- seed 123 の test の採点の置き場所（利用者への問い。答えはまだ無い）: 予告どおり推奨の A（各ホストが自分の seed を採点する。seed 123 は andrew）で進める。
  B（bengio が andrew の seed 123 の重みを写して採点）に変わったら、その時点の記録とともに書き直さずに追記する
- 10:02:39 JST、test を初めて読んだ（W2）。直前の GPU の使用 GPU0 39 MiB・GPU1 37 MiB（計算のプロセスなし）。選定の記録の push（076b2b92、10:02:27 JST）の後。
  空の腕の test の採点（p1_w2_test.py score、対の score.score_test の写し）: seed42（ep1）0.510652、seed456（ep0）0.510042（4265 枚、10:02:42〜10:11:58 JST）。
  検出塔単独の test 0.508521（p1_final/scores/test/plain.json、W1 で採点済み）。同時に正解の腕の test の信号（gt_test.npz、sha256 2c070d4e…）を作った:
  matches_phase_gt True、一フレーム変えた写しは一致しない、選定の記録は push 済み
- p1_w2_test.py table（val の表）: 46 行、完了していない 0、選んだ epoch と学習前の AP が記録と一致
- andrew の分岐（読むだけ）: 0b00c2a9〜c73824b9（10:00〜10:04 JST）で seed 123 の空の腕の test の採点を始めている。w の記録は andrew 側でも
  seed 42・456 を本契約の push 済みの採点から読む形（w_record.py --w2）
- 10:12:47 JST、andrew の seed 123 の空の腕の test の採点（eb08c5df、10:04:25〜10:12:01 JST、選んだ epoch は学習前の ep-1）が届いた: 0.508521（検出塔単独の test と一致。
  学習前は界面が零の文脈で恒等なので一致するのが正しい）。p1_w2_test.py w --seed123-from andrew で w の記録（p1_w2/w.json）を書いた。
  予測・入れ替え・正解の腕の test はまだ採点していない（scores/test は空の腕の 2 本だけ）
- 10:1x JST、受け渡しの印に W2 の選定の記録（p1_w2_selection、076b2b92）と w の記録（p1_w2_w、a350f51b）を足した（handoff.py add）。
  handoff.py verify --tamper: 34 件すべて印と実体が一致、一バイト変えた写し（phase_groups）は一致しない
- 10:13:19〜10:36:54 JST、予測・入れ替え・正解の腕の test を採点した（w の記録の push a350f51b、10:13:08 JST の後。GPU ごとに 3 本を並べた。直前の GPU の使用 39・37 MiB）:
  予測 seed42 0.506524・seed456 0.511512 / 入れ替え seed42 0.510089・seed456 0.509329 / 正解 seed42 0.516280・seed456 0.512526。6 本とも exit 0。
  これで本契約の GPU を使う実験は全て終わった（10:36:54 JST）
- 10:37 JST、利用者の指示（GPU の実験が全て終わったら、VRAM 約 36% を使うプロセスを各 GPU に 2 本）どおり hold3.py を立て直した
  （/home/ubuntu/slocal2/vram_hold、本体の .venv の python、累積の目標 0.36 と 0.72）: GPU0 pid 2089937・2090119、GPU1 pid 2090294・2090469。
  READY の後の使用 GPU0・GPU1 とも 35368 / 49140 MiB。道具の常駐（make gpu-hold-start）は終わりに呼ぶが、ほかのプロセスが居る GPU には起動しない（二重に確保しない）
- 10:4x JST、p1_w2_test.py order（p1_w2/order_check.json）: 8 本、run ごとに一度 True、選定の記録の push の後に採点 True（i）、
  w の記録の push の後に予測・入れ替え・正解の腕 True（j）、test の予測の要約値が採点の記録と一致 True。作り物の陽性対照 6 件
  （選定が test の後・w が正解の腕の後・w なしの正解の腕・二度の採点・祖先でない commit で落ち、正しい順序だけが通る）が期待どおり。
  andrew の w の記録（6cc4dfc5、10:13 JST）は本契約の w と同じ値（andrew の commit の文言による）。andrew の seed 123 の予測・入れ替え・正解の腕の
  test はまだ届いていない（届いたら REPORT.md の W2 の表を作り直す）
- 10:38:01 JST、andrew の seed 123 の予測・入れ替え・正解の腕の W2 の test（36cfe78e、10:14:04〜10:28:16 JST、w の記録 6cc4dfc5 の後）が届いた:
  予測 ep3 0.508013、入れ替え ep-1 0.508521、正解 ep3 0.511250。tools/report.py で REPORT.md（639 行）と report_values.json を書いた。
  W2 の test の三つの seed の平均の差（overall mAP、w 0.0011）: 予測 − 空 −0.0011（中）、予測 − 入れ替え −0.0006（中）、正解 − 空 +0.0036（外）、
  正解 − 予測 +0.0047（外）、予測 − 検出塔単独 +0.0002（中）、空 − 検出塔単独 +0.0012（外）
- 10:4x JST、make forbidden-check TASK=T-2026-12-09-dia-t2p-offline-test-bengio: status pass、変更 295 件を調べ違反 0（許した場所 experiments/analysis/dia_t2p_offline_test/）。
  陽性対照として TASK を付けずに回すと status fail、違反 290 件（本契約の出力先が「禁止領域 experiments/ の内側」として出る）、exit 2
- 10:5x JST、README.md に本契約の節を、docs/experiment_log.md に「仮説→実験→結果→解釈→次」を足した
- 10:5x JST、PR を作った: https://github.com/takuya3h/m2/pull/338（gh pr create、base phase0）。gh pr view の応答で baseRefName phase0、isDraft false、
  headRefOid 455b822a。この session に結びついている（ccd_pr get_status）。result.yaml の pr と完了判定 o の陽性対照を埋めた
- 11:0x JST、make task-report（HEAD 0865649a、push 済み）: exit 0、verdict pass、n_issuer_defects 5、report_sha256 9f4fe307…、20,245 バイト、replaced_blocks 0。
  出力の冒頭を読もうとして同じ命令をもう一度呼び、二回送った（二回目は同じ要約値で replaced_blocks 1、台帳の前の版を置き換えた）。私の不注意で、中身は同じ
