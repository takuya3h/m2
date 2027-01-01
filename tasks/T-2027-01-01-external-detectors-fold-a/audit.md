# audit — T-2027-01-01-external-detectors-fold-a

命令と出力、検証の出力、変更の範囲の一覧。`$O` = `experiments/analysis/external_detectors_fold_a/`、`$S` = `/home/ubuntu/slocal2/stage2pilot_store/T-2027-01-01-external-detectors-fold-a/`、
`$W`（lecun）= `/home/ubuntu/slocal/edf_T-2027-01-01-external-detectors-fold-a/`。時刻は断りの無い限り JST。記録の中の `utc` は UTC。

## 0. 始める（2027-01-01 03:39〜03:41）

- `task_start_classify.py --auto` → 全項目 0 件、`分類: 通す`。`make task-start … AUTO=1` → `分岐を作成: feat/external-detectors-fold-a（起点 origin/phase0）`、`.sync-pause を作成`、`完了。`。自動で足した無視・退避は無い。起点 `d23652ff`
- `make task-validate` → `1 task(s), 0 failed`、WARN 無し。`make task-restamp`（表示だけ）→ runindex 036d6a60、件数 2668／1347／2067、conventions_rev 2d946b07 とも起点と同じ。注入する節の変化なし。書き換えていない
- 注入節（prohibitions、issuer_cautions、env_p0、folds、split、eval_recipe、det_groups、sigma）を `context/conventions.md` の原文で読んだ
- `make task-preflight` → 7 PASS / 0 WARN / 7 SKIP / 0 FAIL（SKIP: P2、P3、P4、P5、P12、P13、P14）

### gpu-acquire（2027-01-01 03:40:04 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2027-01-01 03:40:04 JST 〜 2027-01-01 03:40:04 JST、判定 1 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: なし
```

## A. 環境・重み・注釈・採点

- 触れてはいけない場所 15 か所の一覧の hash（`$O/tools/snapshot.sh`。`.venv-tinyformer` を作る前）→ `$O/start/snapshot_start.txt`
- 試験（`$O/tools/run_tests.sh start/pytest`。ファイルを 10 組に分けて同時に）→ 6 failed / 1069 passed。失敗の名前は `$O/start/pytest_fail_names.txt`
- 保存先の空き: 始め 745 GB（使用 90%）
- 環境: `.venv-rfdetr`（torch 2.10.0+cu128、rfdetr 1.13.2。入っている中身は repo の写し b2b16ff8 と `diff -rq` で差なし）、`.venv-dfine`（torch 2.10.0+cu128、faster-coco-eval 1.6.6、repo c09540b2、手を加えた跡なし）、新しい `.venv-tinyformer`（公式の requirements.txt と pycocotools、matplotlib。torch 2.5.1+cu124）。package の一覧は `$S/start/freeze_*.txt`
- TinyFormer の repo は 9075d9fdf5ce989ca3c7e830a780dfc7fbbe4ec1。重みは README の「Google Drive mirror」から取った（README の表の Synology の URL は 15 秒で応答なし）

| 重み | sha256 | 取得元 |
|---|---|---|
| `rf-detr-large-2026.pth` | `0f4e20e19a99c0f8a62b5685f57f6c8b5c371c59081feda6752a0561a79ccf38` | 前の契約で取得済み（`hand_detector_prep/weights`） |
| `dfine_l_obj2coco_e25.pth` | `c913aef6dc89c327c1a8b9e4ee5cf93eeeb3a1692ffe8ab40f1aa576ee6c3611` | github.com/Peterande/storage の dfinev1.0 |
| `dfine_l_coco.pth` | `f1d76b20c06610e03fa833ac9524337635e5e74204f22f4f8721174f19303d78` | 同上 |
| `TinyFormer-L-pbm.pth` | `388cacde28f4cccd037309c1169e5ddfbf6f5c5aa6dcfa4522b3ed7ea3421e62` | README の Google Drive mirror |

- hash の対照: `dfine_l_coco.pth` の写しの 1,000,000 バイト目を 1 バイト変える → `5a9396a6…`（元は `f1d76b20…`）
- 注釈の変換 `edf_ann.py convert`、検出塔の DataLoader の画像の名前 `edf_ann.py tower`（.venv-relation-detr）、検査 `edf_ann.py check` → `$O/records/ann_check.json`。train 9,618 枚・32,272 個、val 1,515 枚・4,707 個。**検出塔の DataLoader の画像の名前と集合が一致**。category_id は 0 始まり（0〜14）。対照（クラスを 1 つずらす、bounding box を 1 画素動かす、名前を 1 つ除く）はどれも違いを出した
- 採点 `edf_eval.py start` → `$O/records/score_start.json`。検出塔 seed 42: 0.7273450248398429（記録と差 0.0）
  - 正解を予測として入れると 0.998606 で、1 にならない。**注釈の番号に 0 が在り、pycocotools は番号 0 の正解に当たった予測を「当たっていない」と数える**ため。番号を 1 ずつ足した写しでは 1.000000。同じ写しで検出塔 seed 42 は 0.728696。本契約の採点は、記録と揃えるため番号 0 のままにした（全部の行が同じ影響を受ける）
  - クラスの番号を 1 つずらす: 1.5e-07。score の並びを逆にする: 0.018307
- 相手の保存済みの予測 `edf_rivals.py` → `$O/records/rivals.json`。検出塔 seed 42・123、回し直し 2 本、手と把持を足した形 3 本の 7 本は記録と差 0.0
- COCO の val `edf_det.py coco`（公式の val の DataLoader と後処理、fp32）、`edf_eval.py coco` → `$O/records/coco_check.json`

| 重み | COCO の val の AP | 公式の表 | 差（点） |
|---|---|---|---|
| RF-DETR L | 56.533 | 56.5 | +0.033 |
| D-FINE L（Objects365 と COCO） | 57.254 | 57.3 | −0.046 |
| D-FINE L（COCO だけ） | 53.975 | 54.0 | −0.025 |
| TinyFormer L（PBM） | 56.797 | 56.8 | −0.003 |

**G1: 満たす。**

## 利用者の指示（2027-01-01 03:55 ごろ、作業の途中）

「andrew の GPU２つに加えて lecun の GPU２つとも使って良い。VRAM や CPU などの計算資源を最適化して最速で終わらせること。この最適化と状況の監視を 30 分毎に行ってください」。SPEC 7 章の「andrew だけを使う。ssh をしない」は、この指示で置き換わった。

- lecun: RTX A6000 × 2（電力の上限 250 W。andrew は 300 W）、Ryzen 9 9950X、driver 620.73.04。使い始めに compute の過程なし。`$W` だけに書く（lecun の `~/slocal/m2` は画像を読むだけ）
- 環境は andrew の仮想環境と Python をそのまま写した（`rsync`。Python の場所の書き換えだけ）。重みの sha256 は 2 台で同じ。train と val の画像 11,172 枚の sha256 は 2 台で同じ（`$S/logs/img_sha_*.txt`、`cmp` で差なし）
- 台の違いの確認: D-FINE の同じ設定（seed 42）の始めの loss は 2 台とも 92.6240。0〜100 step の平均は andrew の 3 回が 70.28・67.69・67.06、lecun が 66.82。同じ台の中の散らばりより大きい差は見えない
- 割り当て: **1 つの手法の run は全部同じ台で回す**。RF-DETR は andrew、TinyFormer と D-FINE は lecun
- 相乗り: RF-DETR を 1 枚に 2 本載せると合計 2.60 step/秒、1 本だけなら 2.54（1.02 倍）。電力の上限に当たっているので載せない。RF-DETR の読み込みの worker を 2 から 6 にしても 0.385 → 0.405 秒/step で速くならず、公式の既定の 2 に戻した

## B. 試走

- `edf_det.py train … --stop-after 1`（本番と同じ設定で 1 epoch だけ学習し、val を採点する）→ `$O/records/settings_trial.json`、`trial_score.json`
- 3 手法とも設定の照合が全部通り、学習率を 3 倍にした写しでは落ちた。読まれなかった parameter は分類の部分だけ。D-FINE と TinyFormer では、COCO と Objects365 の番号の対応で分類の部分を写す処理は途中で例外になり、写されなかった（分類の部分は乱数から）。RF-DETR は、COCO の分類の部分の先頭の 16 行が写される（公式の作り）
- 重みの読み込みの対照（`edf_ctl_weight.py`）: 重みを読まずに作ったモデルでは検査が落ちる（一致する tensor が 94／1173、1／510、95／809）。在りもしない経路では 3 手法とも FileNotFoundError

| | RF-DETR（andrew） | D-FINE（andrew） | TinyFormer（lecun） |
|---|---|---|---|
| 1 epoch（学習＋val、秒） | 237＋20 | 311＋23 | 279＋32 |
| GPU の記憶の最大（割り当て／確保、GiB） | 17.7／25.3 | 33.9／38.9 | 17.4／23.3 |
| 付属の評価の mAP | 0.618775 | 0.000007 | 0.630864 |
| 共通の採点の mAP | 0.618150 | 0.000007 | 0.630864 |

- どれも 1 枚に載る。差は 0.002 以下なので、epoch は付属の評価で選ぶ
- **D-FINE の 1 epoch の値がほぼ 0 なのは、EMA の設定による**。公式の `obj2custom.yml` は EMA の decay 0.9999、warmup 0 で、1 epoch（300 更新）では EMA の重みの 97% が学習の前の値（分類の部分は乱数）のまま残る。36 epoch の 10,800 更新でも、始めの値が 34% 残る計算である。SPEC 2.1 節のとおり設定は変えない。EMA を掛ける前の重みも epoch ごとに残し、後で測れるようにした。試走の、EMA を掛ける前の重みの mAP は 0.2259（`$O/records/trial_dfine_raw.json`）
- lecun での 1 回目の TinyFormer の試走は、val の読み込みで落ちた（ssh のシェルのファイル記述子の上限が 1,024）。`edf_run.sh` で上限を上げて回し直した

**G2: 満たす。**

## C・D. 学習

- 順番待ち `edf_slot.sh`（GPU ごと。`setsid nohup`）、様子 `edf_status.sh`、始まりは 2027-01-01 04:10
- RF-DETR 1/3 倍は 04:10 に 1 度始め、worker の数を試すために 2 回止めて 04:16 に始め直した（学習の設定は変えていない。止めた分は `$S/runs/trial_rfdetr_w{2,6}_third`）
- 利用者の決定（04:35 ごろ）: **D-FINE の全部の run で EMA の warmup を 1000 にする**（`spec.yaml` の `meta.amendments` の 2 件目）。D-FINE の本番の run は、この時点で 1 本も始まっていなかった（止めた run は無い）
  - `edf_det.py` が書く設定ファイルに `ema: warmups: 1000` を足した。EMA を掛ける前の重みの val の mAP を毎 epoch `history.json` の `raw_mAP` に書く（評価の前後で乱数の状態を戻し、学習に影響させない）。設定の照合に EMA の項目を足した
  - 動作の確認: 40 枚・batch 4・2 epoch の写しで、EMA の設定（decay 0.9999、warmups 1000）と `raw_mAP` が書かれることを見た（`$S/runs/debug_dfine_raw`。値は成果に使わない）
  - 本番と同じ設定の 1 epoch の試走 `trial_dfine_warm` は、lecun の GPU 1 で TinyFormer 1/3 倍が終わり次第行う（GPU の記憶が 38.9 GiB 要り、いま空いている GPU が無いため）。`edf_dfine_chain.sh` が、EMA の重みの mAP が 0.05 以上のときだけ本番の 3 本を始める
- 06:03 の見回り: **lecun の GPU 2 枚を、この容器の外の誰かが使い始めていた**（使用メモリから見えている過程の分を引くと、GPU 0 に 5,219 MiB、GPU 1 に 12,135 MiB。`nvidia-smi` の過程の一覧には出ない）。始まりは 05:50 すぎで、自分の学習は 100 step あたり 50 → 170〜280 秒に遅くなった
  - 前の契約（T-2026-12-28-grasp-map-into-detector）で利用者が決めた扱い「空いたら再開」に合わせ、06:04 に自分の TinyFormer 2 本だけを一時停止した（`edf_guard.sh`。GPU ごとに、ほかの誰かの使用が 1,500 MiB 以上の間は SIGSTOP、空いたら SIGCONT。記録は lecun の `queue/guard_gpu*.txt`）。相手の過程には触れていない
  - D-FINE の全部の run を lecun から andrew の GPU 1（RF-DETR 1/3 倍の後）へ移した。D-FINE は GPU の記憶が 39 GiB 要り、ほかの使用と同居できない。D-FINE の本番の run は、まだ 1 本も始まっていない
- 利用者の返事「lecun続行でよろしく」: 見張り（`edf_guard.sh`）を終え、TinyFormer 2 本を再開した。以後は、ほかの誰かが lecun を使っていても止めずに並走させる（時間の値は、並走の影響を含む）
- 09:03 の見回り: lecun の GPU 1 は 08:45 ごろに空いた（説明できない使用なし、100 step が 53 秒に戻った）。GPU 0 はまだ使われている。TinyFormer 3 倍を GPU 0 から GPU 1（1/3 倍の後）の順番待ちへ移した
- 比べる相手: 足りなかった検出塔の予測 3 本（seed 456、学習設定を探索した検出塔 seed 42・123）を `edf_tower.py`（前の契約の `eval_dump.py` を変えずに動かす）で作った。相手の 10 本とも、共通の採点の値は記録と差 0.0（`$O/records/rivals.json`）
- RF-DETR 1 倍（seed 42）は 11:16 に 1 回で終わった。採点に使うのは、保存した EMA の重みから fp32 で推論し直した予測（`edf_infer_done.sh`）。選んだ epoch（20 番目）で 0.738628、学習中の予測（bf16）の共通の採点は 0.738674、付属の評価は 0.739372
- RF-DETR 1/3 倍（seed 42）は 11:53 に 1 回で終わった。最良は 27 番目の epoch（付属の評価 0.730033）
- **D-FINE の試走 trial_dfine_warm（EMA の warmup 1000、本番と同じ設定の 1 epoch、andrew の GPU 1）**: `2027-01-01T03:00:05Z Andrew gpu1 DONE trial_dfine_warm OK 0.16433886095372668 0.16363518867928206 {'decay': 0.9999, 'warmups': 1000, 'start': 0}`。値は `$O/records/trial_dfine_warm.json`。基準（EMA の重みの mAP が 0.05 以上）を満たし、本番の 3 本が続けて始まった。設定の照合（EMA の項目を含む）も通った
- 続く利用者の指示「22GBくらいのプロセス一個立ち上げてくれれば良い」に合わせ、確保を 20 GiB（使用の表示で 20,742 MiB ＝ 約 21.7 GB）に置き直した
- 16:10 ごろ、利用者の指示「lecunのgpu1、埋めといて 計算はしなくて良い」: `edf_hold.py` を lecun の GPU 1 に置いた。記憶だけを確保して眠る（計算なし）。学習と推論のために約 4.5 GiB を残す。終わりに止める
- D-FINE 1 倍は 15:27、RF-DETR 3 倍は 18:36 ごろ、どちらも 1 回で終わった。TinyFormer 1/3 倍は 13:16
- **RF-DETR の学習率の選択**（`edf_collect.py select rfdetr` → `$O/records/selection_rfdetr.json`）: 共通の採点の mAP は 1/3 倍 0.729712、1 倍 0.738628、3 倍 0.712529 → **1 倍**（端ではない）。seed 123 を 1 倍で andrew の GPU 0 に始めた
- D-FINE 1/3 倍は 18:55、TinyFormer 3 倍は 20:02、TinyFormer 1 倍は 21:02、どれも 1 回で終わった。lecun の GPU 0 の TinyFormer 1 倍は 05:50 ごろから終わりまで、ほかの誰かの計算と並走した（1 epoch 約 1,080 秒。普段は約 340 秒）
- **TinyFormer の学習率の選択**（`$O/records/selection_tinyformer.json`）: 1/3 倍 0.749369、1 倍 0.758762、3 倍 0.759177 → **3 倍（端の水準）**。1 倍との差は 0.000415。6 クラスの平均は 1 倍 0.7250、3 倍 0.7144（選択には使わない）。SPEC 8.1 のとおりそのまま進め、seed 123 を 3 倍で lecun の GPU 1 に始めた
- 22:03: D-FINE 3 倍は 32 epoch 目の時点で最良 0.7483（付属の評価）。最良の値は後から下がらず、1 倍 0.735706・1/3 倍 0.702548 を上回ることが決まったので、終わる前に D の 3 本（3 倍の seed 123、COCO だけの重みの seed 42・123）を順番待ちに入れた。選択の記録は 3 倍が終わってから共通の採点で作る
- D-FINE 3 倍は 22:23 に 1 回で終わった。**D-FINE の学習率の選択**（`$O/records/selection_dfine.json`）: 1/3 倍 0.702548、1 倍 0.735706、3 倍 0.750199 → **3 倍（端の水準）**。C の 9 本の途中の表を `$O/INTERIM.md` に書いた
- 設定の照合 `edf_check.py settings` → `$O/records/settings_check.json`。run どうしの違いが 3 章で変えた項目だけであることも見る
- 23:35 ごろ、利用者の指示「lecun: GPU 1 の約 22 GB の確保けしてよい」: `edf_hold.py` を止めた。TinyFormer 3 倍 seed 123 は続いている
- 1 月 2 日 01:52 に D-FINE 3 倍 seed 123、01:54 に RF-DETR 1 倍 seed 123 が、どちらも 1 回で終わった。続けて D-FINE の COCO だけの重みの seed 42（GPU 1）と seed 123（GPU 0）を始めた
- 1 月 2 日 03:45、TinyFormer 3 倍 seed 123 が 1 回で終わった。lecun での学習はこれで全部（順番待ちを END で閉じた）

## E. 採点・集計・終わりの検査（2027-01-02 05:25〜）

- D-FINE の COCO だけの重みの 2 本は 05:23 と 05:24 に 1 回で終わった。14 本とも最後の epoch まで、1 回で終わった（`edf_final.py runs` → `$O/records/runs_check.json`）
- `edf_collect.py score` → `$O/records/scores.json`、`judge` → `judgement.json`、`edf_final.py controls` → `score_controls.json`、`edf_check.py settings` → `settings_check.json`（14 本とも通った）、`edf_time.py` → `time_*.json`、重みを読まない対照 → `coco_controls.json`。表は `edf_report.py` → `$O/tables.md`、`edf_docs.py` → `$O/REPORT.md`。run ごとの設定と epoch ごとの値は `$O/records/runs/`
- `edf_final.py reads` → 2 台で開いたファイル 27,793 件に動画 04・05・07 と test の材料は 0 件。test のフレームを 1 つ混ぜると 1 件
- 試験 `run_tests.sh end/pytest` → 6 failed / 1069 passed。失敗の名前は開始時と同じ（`diff` の出力なし）
- `snapshot.sh` → `$O/end/snapshot_end.txt`。開始時との違い: 新しい `.venv-tinyformer` の行と、`third_party` の hash。ほかの 13 か所は同じ
  - **`third_party/Relation-DETR/per_class_coco_map/epoch_000.json` を上書きした**（2027-01-01 11:33 JST、`edf_tower.py` が動かした公式の評価の道具。`util/engine.py` 201〜204 行が `RELDETR_EVIDENCE_DIR` の無いとき作業場所へ書く）。版管理の外の出力で、元の中身は見つからない。`edf_tower.py` に `RELDETR_EVIDENCE_DIR` を足した（足した後は動かしていない）
  - 1 回目の照合では `.venv-rfdetr` に 2 つの `.pyc`（03:45 に実行者の命令が作ったもの）が増えていた。消すと開始時と同じ hash に戻った

## F. 送出

- `make task-validate` → `OK`、0 failed。`make forbidden-check` → status pass、violations 0。秘匿の検査（`edf_final.py secrets`）→ 419 ファイルに 0 件、偽の文字列は 1 件検出
- PR: https://github.com/takuya3h/m2/pull/363 。応答は `baseRefName: phase0`、`headRefName: feat/external-detectors-fold-a`、`isDraft: false`、`state: OPEN`
- lecun と andrew に、本契約の過程は残っていない
