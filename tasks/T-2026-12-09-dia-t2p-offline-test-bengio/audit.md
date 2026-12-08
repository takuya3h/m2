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
