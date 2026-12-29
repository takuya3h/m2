# audit — T-2026-12-28-grasp-map-into-detector

命令と出力、検証の出力、変更の範囲の一覧。数値の表と機械可読の記録は `experiments/analysis/grasp_map_into_detector/`（以下 `$O`）、
大きな出力は保存先 `/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-28-grasp-map-into-detector/`（以下 `$S`）に置いた。時刻は断りの無い限り JST。

## 0. 始める（2026-12-28 12:11〜12:12）

- 前の分岐は feat/gt-holder-det-rescore、汚れ 0 件、`feat/grasp-map-into-detector` は手元にも遠隔にも無し、`.sync-pause` 無し
- `python3 scripts/task_start_classify.py --auto --task-id <task_id>` → `[task-start] 分類: 通す`（全項目 0 件）
- `make task-start TASK=<task_id> AUTO=1` → `[task-start] .sync-pause を作成`、`[task-start] 完了。`（自動の無視の追加・退避は無し。起点 origin/phase0 59e05d98）
- `make task-validate` → 0 failed、WARN 無し
- `make task-restamp`（表示だけ）→ runindex 036d6a60、件数、conventions_rev 2d946b07 とも起点の値と同じ。注入する節の変化なし。書き換えていない
- 注入節（prohibitions、issuer_cautions、env_p0、folds、split、eval_recipe、crossfit、sigma）と context/env-facts.md を読んだ
- `make task-preflight` → 7 PASS / 0 WARN / 7 SKIP / 0 FAIL（SKIP: P2、P3、P4、P5、P12、P13、P14）
- 開始時の状態: `$O/start/`（git、試験の失敗の名前 6 件、材料・保存先・data・仮想環境の一覧の hash）。試験は 6 failed / 1064 passed / 5 skipped

### gpu-acquire（2026-12-28 12:12:13 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-28 12:12:12 JST 〜 2026-12-28 12:12:13 JST、判定 2 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: GPU0 pid 2990660（解放を確かめた（GPU0 の memory.used 16 MiB）） / GPU1 pid 2990696（解放を確かめた（GPU1 の memory.used 16 MiB））
```

## A. 開始状態と検出塔だけの値の再現

- `.venv/bin/python $O/tools/a_materials.py start` → `$O/a/materials_start.json`。材料はすべて在り、記録の在るものは hash が一致。1 バイト変えた写しはすべて違う hash
- `$O/tools/a_g1.sh zero`（GPU 0）→ `$O/a/g1_zero.json`: mAP 0.7273450248398429（記録 0.7273450248398429）、AP50 0.851807431425236
- 対照 `$O/tools/a_g1.sh control`（GPU 1。右手の術具の地図を 1 で埋め、畳み込みの重みを N(0, 0.05²) にした）→ `$O/a/g1_control.json`: mAP 0.7267050499884987
- **G1: 満たす**

### 途中の利用者の指示（2026-12-28 12:27 ごろ）

「いまlecunってserverのGPU空いてるからandrewと並行して使って良い」。契約 6 章の「ssh をしない」と `resources.server: andrew` を、lecun について利用者が替えた（bengio と hinton は使わない）。

- lecun: RTX A6000 2 枚（48 GB、電力の上限 250 W）、compute のプロセス 0 件。lecun の repo（`~/slocal/m2`、phase0 の古い版）は読むだけで、書き込みは repo の外の新しいフォルダ `/home/ubuntu/slocal/gmd_T-2026-12-28/`（以下 `$L`）だけ
- lecun の `.venv-relation-detr` は python の実体が無く動かないので、andrew の `.venv-relation-detr` と uv の python を `$L` へ写した（既存の環境は変えていない。外部からの取得なし）
- 画像 11,172 枚の sha256 の一覧、Fold A の注釈 2 つ、検出塔の重みは、2 台で同じ

## B. 地図と段階 0

- `CUDA_VISIBLE_DEVICES=… GTM_LABELS=lr .venv/bin/python $O/tools/b_infer.py --part train --shard i/4`（4 本）、`--part val --rle`。試走 12 枚の score と一番上の mask は、保存済みの epoch 6 の予測（preds_ep06.json）と同じ（差 0.0）
- 0b: `.venv/bin/python $O/tools/s0b.py select` → `$O/s0/s0b_select.json`。H1+H2 の 6 クラスの差は左右両方 +0.00516・右手だけ +0.00093、ほかの 8 クラスの差は −0.00648・−0.00880。
  どちらも下がりが 0.003 を超えたので、規則により下がりの小さい「**左手と右手の両方を直す**」を選んだ。両手を相手に残す読みと除く読みで、左右の label が違う box は 0 個で、値も同じ（`$O/records/s0b_both_reading.json`）
- 把持塔の推論の照合: `.venv/bin/python $O/tools/b_verify.py` → `$O/records/infer_check.json`。保存済みの epoch 6 の予測（1,338 枚、133,800 件）と、score の差の最大 1.8e-6、クラスは全部同じ、mask の RLE は 133,774 件が同じ
- 0b を val に当てる: `s0b.py use` → `$O/s0/s0b_val.json`。検出塔 4 本の平均で、選んだ「左右両方」は 6 クラス +0.01552・ほかの 8 クラス −0.00420。下がりが 0.002 を超えるので「参考」。選ばなかった「右手だけ」は +0.00967・+0.00272（並べるだけで、選び直さない）
- 0a: `python $O/tools/s0a.py --mode pred --pred-view … --iface-state <前の interface の重み>`（lecun）→ `$O/s0/s0a_{P4,G4}.json`、`s0a_report.py` → `$O/s0/s0a.json`。予測の地図 +0.01253（6 クラス。目安 0.006）、正解の地図 +0.01707（目安 0.014）。どちらも届いた。同じ重みに零の地図を入れると、検出塔だけと同じ 0.7273450248398429
- lecun の道具の確かめ: 学習の短い試走 2 本（C5 と C3〜C5）が最後まで通った。始めの 2 本は、ssh の既定の文字コードが ascii で記録の書き出しだけが落ちた（`tools/lecun_env.sh` で UTF-8 にして回し直した。試走の値は使わない）。
  `s3_signals.py --plain --part val --limit 200` は、andrew で作った今の信号 D0・D0-RT と全部同じ値（差 0.0）
- 地図: `b_maps.py gt|pred|views|check`（`$S/logs/chain_b.sh`）→ `$O/records/{gt_maps_*,pred_maps_*,shuffle,map_check}.json`。**G2 満たす**: train 9,657・val 1,515 を全部覆う。左右の向きは 4 種類とも正しい側（種類を入れ替えた写しは 4 種類とも逆を指す）。
  正解の術具の画素は G3f の左手と右手の和集合と一致し、両手だけの画素は 0（両手を足した写しは val 356,778・train 2,815,381 セル。270×480 の格子）
- 把持の注釈が無いフレーム（正解の術具の地図は 0）: train 301、val 1。手の信号が無いフレーム（予測の手の地図も把持塔への手の入力も 0）: train 301、val 0
- 0c: `s0c.py data`、`s0c.py fit` → `$O/s0/s0c.json`。検出塔が正しいもの 0.924（2,634 件）、間違えたもの 0.467（150 件）→ 0.95 に届かず「候補にしない」。教師を入れ替えると 0.033
- 工程塔の今の値: `source scripts/load_env.sh`、W&B は offline（手元の記録だけ。送信なし）で `s3_phase.py queue --which now`。6 本とも記録の値と差 0.0（完了判定 l の対照）。今の側の最後の 10 epoch の平均が andrew に無かったため 6 本を回した

## C. 段階 1

- 2026-12-28 12:50 JST に開始: `t_slot.sh 0 s1_S1`、`t_slot.sh 1 s1_S2`（andrew）、`t_slot.sh 0 s1_S3`（lecun）。計画は `$O/plan.txt`
- 地図 8 ファイル（正解 4 種類・予測 4 種類・手だけ・左右まとめの train と val）の sha256 は 2 台で同じ（`$O/records/maps_sha256.txt`）
- 学習前の val の mAP は S1・S2（andrew）、S3（lecun）とも 0.7273（log の表示。丸め前の照合は `t_collect.py check`）
- 速さと GPU メモリ（GPU 1 枚に 1 本、最初の 500 step）: andrew 毎秒 3.5 step・7,442 MiB、lecun 毎秒 3.7 step・7,325 MiB（S3）。1 epoch（4,809 step）の学習は約 21 分
- 終わり: S1 13:43 JST、S2 13:44 JST（andrew）、S3 13:40 JST（lecun）。3 本とも 1 回で終わった（rc 0）。2 epoch と 3 回の採点で 50〜54 分。GPU メモリの予約は 7,650〜7,768 MiB
- `t_collect.py check s1_S1 s1_S2 s1_S3` → `$O/records/run_checks.json`。3 本とも通った（学習率などの設定の照合、学習前の値＝検出塔だけ、凍結部の hash、最後の epoch の値）
- `t_collect.py stage1` → `$O/stage1/selection.json`。最後の epoch の 6 クラスの差は S1 +0.01065、S2 +0.00610、S3 +0.00717。**S1 を使う**（S2 は S1 より −0.00455、S3 は −0.00347）。**G3 満たす**（最大 0.01065 ≥ 0.007）
- 段階 2 の見積もり: 1 本 4 epoch で約 1 時間 45 分。先の 3 本を GPU 1 枚に 1 本ずつ、残りの 13 本を GPU 4 枚に 3〜4 本ずつ載せて、合わせて 4 時間ほど

## D. 段階 2

- 計画 `$O/plan.txt`（16 本、`t_collect.py plan` が選択から作った）。先に P4・P4-sh の seed 42 を andrew の GPU 0・1、G4 の seed 42 を lecun の GPU 0 で回す
- 同じ seed で比べる P4・P4-sh・P-hand・P-merge は同じ機械に置く（seed 42・123 は andrew、456 は lecun）。G4 と G-tool は lecun
- 先の 3 本は 1 回で終わった: G4 15:22 JST（lecun、97 分）、P4 15:40 JST（andrew、115 分）、P4-sh 15:42 JST（andrew、117 分）。検査は 3 本とも通った
- 値の向き（seed 42、最後の epoch、6 クラスの差）: P4 +0.01004、P4-sh +0.00256、G4 +0.01792。P4 > P4-sh、G4 > P4 で、道具の誤りを疑う向きではない。残りの 13 本へ進む
- 残りの 13 本を 15:43 JST に開始（andrew に 6 本 = GPU ごとに 3 本、lecun に 7 本 = GPU 0 に 4 本・GPU 1 に 3 本）。学習前の mAP は 13 本とも 0.7273（log の表示）
- 相乗りの速さ（最初の 1,000 step）: andrew は 1 本あたり毎秒 1.2 step、3 本の合計で 3.6 step。単独は 3.4〜3.5 step で、**相乗りで合計はほとんど増えない**（GPU の使用率 98〜100%、270〜290 W）。前の契約の「3 本で 1.24 倍」とは合わない。見積もりを直す: andrew は 20:45 JST ごろ、lecun の GPU 0 は 22 時 JST ごろに終わる
- 16:40 JST: lecun の合計が毎秒 2.4 step と遅かったので、`tools/turns.sh` で自分の run を一時停止（SIGSTOP）し、GPU ごとに 1 本ずつにした。それでも 500 step に 453 秒（GPU 0）・364 秒（GPU 1）かかり、単独の毎秒 3.8 step に戻らなかった
- 16:51 JST: **lecun の GPU 2 枚を、この容器の外の誰かが使っている**と分かった。`nvidia-smi` の使用メモリから自分のプロセスの分を引くと、GPU 0 に 9,421 MiB、GPU 1 に 12,035 MiB の説明できない使用が在る（16:04 JST には無かった）。自分の 7 本（35 プロセス）を全部一時停止しても、2 枚とも使用率 75〜100%・約 248 W のままだった。相手のプロセスは見えない。触れていない
- lecun の 7 本は一時停止のまま（途中の状態は保たれている。GPU のメモリは合わせて約 57 GB を持ったまま）。andrew の 6 本は続いている
- 17:53 JST: lecun の GPU 0 が空いた（使用率 0%、使用メモリ 33,221 MiB のうち自分の 4 本の分が 33,188 MiB で、説明できない使用なし）。GPU 1 はまだ使われている（使用率 90〜100%、説明できない使用 13,255 MiB）。自分の 7 本は、利用者の返事を待って一時停止のまま（再開も終了もしていない）
- 17:54 JST: andrew の 6 本は 2 epoch 目の 3,500／4,809 step（毎秒 1.2 step）。21 時 JST ごろに終わる見込み
- 18:22 JST: lecun の GPU 1 も空いた。2 枚とも使用率 0%、使用メモリ（33,221・24,404 MiB）は自分の 7 本の分（33,188・24,376 MiB）だけ。自分の 7 本は、利用者の返事を待って一時停止のまま
- 19:50 JST: 利用者の「lecun動かしてるよね」を受け、2 枚とも使用率 0%・説明できない使用なしを確かめてから、lecun の自分の 7 本（35 プロセス）を SIGCONT で途中から再開した。再開の 75 秒後に使用率 100%・99%、243 W・240 W。一時停止は 16:51〜19:50 JST の約 3 時間
- andrew の 6 本は 1 回で終わった（rc 0）: P4_s123 20:37、P4-sh_s123 20:42、P-hand_s42 20:37、P-hand_s123 20:38、P-merge_s42 20:42、P-merge_s123 20:42 JST。3 本ずつの相乗りで 1 本 約 4 時間 55 分（単独は 115〜117 分）。GPU メモリの予約は 8,024〜8,216 MiB
- `t_collect.py check` は 6 本とも通った。`t_collect.py stage2`（9 本。seed 456 と G4 の 2 本・G-tool は未完なので、判定は出さない）→ `$O/stage2/table.json`。6 クラスの差（seed 42・123）: P4 +0.01004・+0.00858、P4-sh +0.00256・+0.00366、P-hand +0.00670・+0.00466、P-merge +0.00415・+0.00647
- 20:44 JST: `s3_signals.py`（P4_s42 は andrew の GPU 0、P4_s123 は GPU 1。val 1 本と train 3 本に分ける）を開始。始める前の andrew の GPU は 2 枚とも compute のプロセス 0 件
- 21:00 JST: P4_s42・P4_s123 の信号ができた（8 本とも rc 0、train 988〜1,005 秒・val 540〜548 秒）

## E. 段階 3

- 信号の照合 `python $O/tools/s3_sigcheck.py P4_s42`（`P4_s123` も）: train 9,657・val 1,515 枚が 1 回ずつ在り、04・05・07 は 0 件。信号を作った推論の val の mAP は、学習の記録と差 0.0（2 本とも）。今の信号との相関は val で D0 0.998・D0-RT 0.995
- 信号の揃った検出塔 2 本の分だけ先に進めるため、`tools/s3_phase.py` に環境変数 `GMD_DETS`（検出塔の seed の指定。無ければ 3 本）を足した。学習の中身は変えていない
- `GMD_DETS=42,123 s3_phase.py build p4` → `$O/stage3/signals.json`。21:02 JST に `queue --which p4 --gpus 0,1 --slots 6`（12 本、W&B は offline）を開始
- 重ねる測定の途中の値（`s3_stack.py P4_s42 P4_s123 P4-sh_s42 P4-sh_s123`。seed 456 が揃ったら作り直す）: 強さ 0 では差 0.0
- 21:06 JST: 12 本とも rc 0（165〜262 秒）。`s3_phase.py report` → `$O/stage3/phase.json`（seed 456 の 6 本は未完）。D1-L2 は今 0.9160 に対し P4 0.8799（6 本とも同じ seed の今の値より低い。差 −0.0099〜−0.0516）、D2 は 0.9017 に対し 0.9028。最後の 10 epoch の平均は D1-L2 0.8167 → 0.7855、D2 0.8735 → 0.8699
- 値の中身: D1-L2 の今の側の一番良い epoch の値（0.948・0.868・0.932）は、2 番目の epoch（0.909・0.834・0.887）から離れた 1 epoch だけの値である。epoch 1〜50 の平均では D1-L2 は今 0.7903、P4 0.7872（差 −0.0031）、D2 は今 0.8657、P4 0.8647（差 −0.0010）
- D1-L2 が下がったので、道具の誤りでないかを見る対照として、地図も interface も入れない検出塔の信号を同じ道具で全フレーム作る（`s3_signals.py --plain`、7 本）。今の信号と同じになるはず（学習はしない）
- 21:16 JST: 対照の結果 `python $O/tools/s3_plaincmp.py`: 地図なしで作り直した信号は、今の信号と train 9,657・val 1,515 枚の全部で同じ値（D0・D0-RT とも差の最大 0.0）。`NOW-*` の写しも元と同じ。信号を作る道具とフレームの並びの誤りではない。工程塔の側は、今の信号の 6 本が記録と差 0.0 で再現している（B）。D1-L2 の値はこのまま使う
- 21:21 JST: 利用者の指示「lecunは切りの良いところで使用をやめて」。学習は optimizer の状態を保存しておらず途中から移せないので、「切りの良いところ」は各 run の終わりとする。今の 7 本が終わったら lecun で新しい計算を始めない（落ちた run の回し直しと残りの測定は andrew）。進み（4 epoch のうち）: P4_s456 36%、P4-sh_s456・P-hand_s456・G-tool_s42 32%、P-merge_s456 45%、G4_s123・G4_s456 42%
- 22:11 JST: 利用者の返事「3 本を移す」。lecun の G-tool_s42（2 epoch 目の 4,000 step）、G4_s123・G4_s456（3 epoch 目の 1,000 step）を、t_slot.sh・run_one.sh・t_run.py と子の process group ごと SIGTERM で終了した（21 プロセス、残り 0）。lecun の途中の run と重みのフォルダは `<run>.moved` に名前を替えて残し、引き取らない（`fetch.sh` で除く）。途中の値は使わない
- 22:11 JST: 3 本を andrew で最初から開始（始める前の compute のプロセス 0 件）: `t_slot.sh 0 G4_s123 G-tool_s42`、`t_slot.sh 1 G4_s456`。lecun に残したのは seed 456 の 4 本（GPU 0 に P4・P4-sh・P-hand、GPU 1 に P-merge）で、これが終わったら lecun の使用を終える。G4 は seed 42 が lecun、123 と 456 が andrew になった
- 22:53 JST: lecun の P-merge_s456 が終わった（rc の照合は引き取りの後）
- 23:04 JST: 利用者の「andrew一旦止めれる？」を受け、andrew の自分の 2 本（G4_s123・G4_s456。2 epoch 目の 4,500 step 台）を、親の t_slot.sh ごと SIGSTOP で一時停止した。使用率は 2 枚とも 0%、GPU のメモリ 8,358・8,562 MiB は持ったまま
- 23:04 JST: lecun の GPU 2 枚を、ほかの誰かがまた使っている（説明できない使用 GPU 0 に 9,457 MiB、GPU 1 に 36,383 MiB）。23:05 JST に自分の残りの 3 本（P4_s456 が 3 epoch 目の 2,000 step 台、P4-sh_s456・P-hand_s456 が 1,000 step 台）を一時停止した。止めた後も 2 枚とも使用率 71〜100%
- **見張りの誤り**: 19:52 JST から動かしていた「ほかの誰かが使い始めたか」の見張りは、lecun の zsh で `echo ==` が失敗し、毎回の照会が失敗のまま黙って続いていた（一度も値を見ていない）。22:12 JST の手での確認では説明できない使用は無く、3 epoch 目の始め（22:16 JST ごろ）から速さが 1 本あたり毎秒 0.5〜0.8 step に落ちていたので、重なっていたのは最長で約 50 分と見られる。直した見張りは、始めに 1 回値を出し、照会の失敗が続けば止まる
- 23:07 JST: 利用者の返事「空いたら再開」。`tools/lecun_guard.sh P4_s456 P4-sh_s456 P-hand_s456` を andrew で動かす（20 秒ごと。lecun の GPU 0 の説明できない使用が 1,500 MiB 未満・使用率 10% 未満で 6 回続いたら自分の 3 本を SIGCONT、1,500 MiB 以上が 2 回続いたら SIGSTOP。相手は自分の 3 本の process group だけ）。始める前に 1 回動かし、今の値（9,457 MiB、74%、3 本とも T）が出ることと、名前の違う run には当たらないことを確かめた。記録は `$S/logs/lecun_guard.log`。andrew の 2 本は止めたまま
- 2026-12-29 00:28 JST: 利用者の「lecun停止して」を受け、`lecun_guard.sh` を止めた（空いても再開しない）。23:08 JST からここまで GPU 0 は空かず、自分の 3 本は一度も再開していない（記録に CONT なし）。3 本（21 プロセス）は一時停止のまま。GPU 0 のメモリ 26,034 MiB は持ったまま（終了するかは利用者に確認）
- 00:29 JST: 利用者の返事「終了して空ける」。lecun の P4_s456（3 epoch 目の 2,000 step 台）、P4-sh_s456・P-hand_s456（1,000 step 台）を process group ごと終了した（21 プロセス、残り 0、lecun に本契約のプロセスなし、見えている compute 0 件）。途中のフォルダは `<run>.moved` に替えて残し、値は使わない。3 本は andrew で最初から回し直す。**lecun の使用はこれで終わり**
- lecun で終わった P-merge_s456（22:53 JST、rc 0）を引き取り、`t_collect.py check` は通った。lecun で終わった 3 本（s1_S3、G4_s42、P-merge_s456）の run と重みは、2 台の sha256 が全部同じ（`$S/logs/lecun/sha256.txt`）
- P-merge の 6 クラスの差は seed 42・123・456 で +0.00415・+0.00647・+0.00586（平均 +0.00549）。seed 456 は、P-merge が lecun、P4・P4-sh・P-hand が andrew になる（同じ seed の比べる組を同じ機械に置くという割り当ては崩れる）
- 2026-12-29 04:04 JST: 利用者の「andrew再開して」「lecunも再開して」。始める前の状態: lecun は 2 枚とも空き（11 MiB、0%）。**andrew には本契約以外の compute プロセスが在る**（03:58・03:59 JST に始まった `vlm_tower5/tower5.py --action finetune` の F1・F2。GPU 0・1 に 1 本ずつ、33,014 MiB。同じ uid の別の仕事）。触れていない
- 04:05 JST: andrew の G4_s123・G4_s456 を SIGCONT で続きから再開した（利用者の明示の指示。相手と GPU を分け合うので両方が遅くなる。メモリは一時停止中から持っていた分のまま、GPU の合計 41,379・41,583 MiB）。メモリが足りなくなるので andrew で新しい学習は始めない。次に G-tool を始める予定だった親の枠（t_slot.sh、pid 3304267）だけを終えた
- 04:07 JST: lecun で 4 本を最初から開始: `t_slot.sh 0 P4_s456 P-hand_s456`、`t_slot.sh 1 P4-sh_s456 G-tool_s42`（GPU 1 枚に 1 本ずつ）。これで seed 456 の比べる 4 本は、全部 lecun になる
- `tools/lecun_guard.sh` を GPU ごと・枠ごとに書き直した（ほかの誰かの使用が 1,500 MiB 以上なら自分の枠だけを SIGSTOP、空いたら SIGCONT）。始める前に、照会の値が出ること、STOP で T・CONT で S になること、引数の違う枠には当たらないこと（none）を確かめた。記録は `$S/logs/lecun_guard{0,1}.log`
- 04:24 JST: 利用者の返事「VLM が終わるまで止める」。andrew の G4_s123（3 epoch 目の 1,000 step 台）・G4_s456（500 step 台）を SIGSTOP で一時停止した（重なっていたのは 04:05〜04:24 JST）。VLM の仕事は `run_fold.sh 0|1 F1〜F5` と、その後に GPU 0 を使う `after.sh`（読んだだけで、触れていない）
- `tools/andrew_guard.sh <GPU> <process group> <run>` を 2 本動かす。その GPU にほかの compute が無く、VLM の台本（GPU 0 は after.sh も）も終わっている状態が 6 回（2 分）続いたら SIGCONT。始める前に 1 回動かし、今の値（ほかの compute 1 件・台本 2 本と 1 本・状態 T）が出ることと、組が違うと「相手が無い」で止まることを確かめた。記録は `$S/logs/andrew_guard{0,1}.log`
- lecun の 4 本は 1 回で終わった（rc 0）: P4_s456 05:46、P4-sh_s456 05:49、P-hand_s456 07:25、G-tool_s42 07:31 JST（GPU 1 枚に 1 本ずつで 98〜102 分）。見張りの記録に STOP なし（ほかの誰かの使用なし）。引き取りの sha256 は 108 ファイル全部同じ（`$S/logs/lecun/sha256_b.txt`）。`t_collect.py check` は 4 本とも通った
- **判定（5 章）** `t_collect.py stage2` → `$O/stage2/judgement.json`: **届かない**。満たさない条件は 1（P4 が検出塔だけより 0.010 以上。値 +0.00862、seed 42・123・456 で +0.01004・+0.00858・+0.00724）。条件 2 は満たす（P4−P4-sh +0.00422、seed ごとに +0.00748・+0.00492・+0.00026）。条件 3 は満たす（ほかの 8 クラス +0.00070）。「把持の効果」は、条件 1 と、P4−P-hand（+0.00281 で 0.003 に届かない。seed ごとに +0.00334・+0.00392・+0.00116）を満たさない。「左右の区別の効果」は満たす（P4−P-merge +0.00313、seed ごとに +0.00589・+0.00211・+0.00138）。対照（j）は、3 つとも正で「成果が出た」、1 つだけ負で「届かない」
- 判定に使う 12 本は揃った。残りの学習は参考の G4_s123・G4_s456（andrew で一時停止中）
- `s3_stack.py` を P4・P4-sh の 6 本で作り直した → `$O/stage3/stack.json`。6 クラスの差は P4 +0.00862 → 重ねた後 +0.02105、P4-sh +0.00440 → +0.01780、検出塔だけ 0 → +0.01616。重ねた P4 − 重ねた検出塔だけ +0.00490。強さ 0 の差 0.0、無作為の持つ手では P4 が −0.01597
- 07:35 JST: P4_s456 の信号を、空いている lecun で作り始めた（`s3_signals.py`。道具は 2 台で同じ hash。andrew は VLM の学習中のため）。工程塔の残り 6 本は本体の .venv が要るので、andrew の GPU が空いてから回す
- 07:44 JST: P4_s456 の信号ができた（lecun。6 本とも rc 0、421〜562 秒）。引き取りの sha256 は 7 ファイルとも同じ。`s3_sigcheck.py P4_s456`: train 9,657・val 1,515 枚、04・05・07 は 0 件、val の mAP は学習の記録と差 0.0。`GMD_DETS=456 s3_phase.py build p4` で `$O/stage3/signals.json` に足した（12 ファイル揃った）
- 2026-12-29 11:57 JST: VLM の F1〜F5 が終わり、11:59 に `andrew_guard.sh` が GPU 1 の G4_s456 を続きから再開した。GPU 0 では VLM の続き（after.sh の 15 本）が動いているので、G4_s123 は止まったまま
- 12:00 JST: 空いた GPU 1 で工程塔の残り 6 本（`GMD_DETS=456 s3_phase.py queue --which p4 --gpus 1 --slots 6`）。6 本とも rc 0（280〜283 秒）。`andrew_guard.sh` は自分の 6 本も「ほかの compute」と数えたため、G4_s456 をその間（12:00〜12:05）止めた（終われば再開する）
- `s3_phase.py report` → `$O/stage3/phase.json`（18 本、欠けなし）: D1-L2 は今 0.9160 → P4 0.8806（−0.0354。9 本とも同じ seed の今の値より低い）、D2 は 0.9017 → 0.9011（−0.0006）。最後の 10 epoch の平均は 0.8167 → 0.7889、0.8735 → 0.8684。今の側 6 本は記録と差 0.0
- 12:10 JST: VLM が全部終わり、`andrew_guard.sh` が G4_s123 を再開した。G4_s456 は 12:53、G4_s123 は 12:57 JST に終わった（rc 0）。`t_collect.py check` は 2 本とも通り、段階 1・2 の 19 本が全部通った。`t_collect.py stage2` を 16 本で作り直した（判定は変わらない）。G4 の 6 クラスの差は +0.01792・+0.01796・+0.01567

## F. 終わりの検査（2026-12-29 12:57〜）

- `$O/tools/snapshot.sh $O/end/snapshot_end.txt`: 15 か所のうち 14 か所は開始時と同じ。保存先だけ違い、増えた 159 ファイルは全部 `thesis_p2t_film_test/`（2026-12-28 23:12〜23:40 JST に別の仕事が作った）。それを除いた hash は開始時と同じ（`$O/end/snapshot_store_without_other_job.txt`）
- `python -m pytest -q -p no:cacheprovider tests` → 6 failed / 1068 passed / 1 skipped。失敗の名前は開始時と同じ 6 件（`$O/end/`）。開始時の 5 skipped のうち 4 件は、今回は通った
- `a_materials.py end` → 材料はすべて在り、hash は開始時と同じ
- `gmd_checks.py reads` → 読んだ画像 22,344 件に 04・05・07 は 0 件。経路に test の語が在る 2 件（`data/splits/ego_test.txt` は動画の番号 3 行だけ、`dia_t2p_offline_test/phase_groups.json` は工程の分け方）は、中身を見て test の材料ではないと確かめ、別の欄に出した
- `gmd_checks.py secrets` → 381 ファイルで 0 件、偽の文字列は 1 件検出
- `make forbidden-check TASK=<task_id>` → pass、違反 0 件（許可された変更 378 件）
- `RESULT.md` の完了判定 m・n は、上の記録から `tools/result_md.py` が書く
- PR: `gh pr create --base phase0` → rc 0、takuya3h/m2#356（OPEN、Draft でない。応答は `$O/records/pr.json`）。この後に、台帳への報告、抑止の解除、排他確保の常駐の起動を行う（結果は最後の応答に書く。解除の後は git の状態を変えないため、ここには残らない）
