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
