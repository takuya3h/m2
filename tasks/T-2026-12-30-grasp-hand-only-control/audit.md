# audit — T-2026-12-30-grasp-hand-only-control

命令と出力、検証の出力、変更の範囲の一覧。記録は `experiments/analysis/grasp_hand_only_control/`（以下 `$O`）、大きな出力は保存先
`/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-30-grasp-hand-only-control/`（以下 `$S`）に置いた。`$S0` は元の契約、`$S1` は前の契約の置き場。時刻は断りの無い限り JST。

## 0. 始める（2026-12-30 05:47〜05:48）

- 前の分岐は feat/grasp-mask-passing-ways、汚れ 0 件、`feat/grasp-hand-only-control` は手元にも遠隔にも無し、`.sync-pause` 無し。分類は「通す」（全項目 0 件）
- `make task-start … AUTO=1` → `[task-start] 分岐を作成: feat/grasp-hand-only-control（起点 origin/phase0）`、`[task-start] .sync-pause を作成`、`[task-start] 完了。`。自動の無視の追加・退避は無し。起点 a241343f
- `make task-validate` → 0 failed、WARN 無し。`make task-restamp`（表示だけ）→ 起点の値と同じ、注入する節の変化なし。書き換えていない
- 注入節（prohibitions、issuer_cautions、env_p0、folds、split、eval_recipe、sigma）は、同じ `conventions_rev` 2d946b07 の原文を読んだ
- 利用者の指示「gpu埋まってたらプロセスkillして」: GPU 2 枚に在ったのは、排他確保の常駐 2 つ（pid 3655267・3655303。記録と実体が一致）だけだった。`make gpu-acquire` が止めた。ほかに止めたプロセスは無い
- `make task-preflight` → 7 PASS / 0 WARN / 7 SKIP / 0 FAIL（SKIP: P2、P3、P4、P5、P12、P13、P14）

### gpu-acquire（2026-12-30 05:48:14 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-30 05:48:13 JST 〜 2026-12-30 05:48:14 JST、判定 2 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: GPU0 pid 3655267（解放を確かめた（GPU0 の memory.used 16 MiB）） / GPU1 pid 3655303（解放を確かめた（GPU1 の memory.used 16 MiB））
```

## A. 開始状態と再現

- `$O/start/`: 起点、GPU、保存先の空き（756 GB）、触れてはいけない場所 15 か所の一覧の hash（`$O/tools/snapshot.sh`）、試験
- 試験（開始時）: `tests/test_stage1_ptower_r3_dist.py` 以外は 6 failed / 1055 passed。このファイルは 13 件が通り、`test_two_gpus_…_uneven_tail` は終わらず `timeout 90` で打ち切った
- `$O/tools/materials.py start` → `$O/a/materials_start.json`。57 件はすべて在り、記録の在るものは hash が一致。G4 の 3 本とも `best_t1b.pth` は `epoch3.pth`（最後の epoch）と同じ中身で、`epoch2.pth` とは違う
- `$O/tools/eval.sh`（前の契約の `gmp_eval.py` を使う）→ `$O/a/zero.json`、`$O/eval/P_s*.json`。すべて 0 の mask で mAP 0.7273450248398429（差 0.0）。G→P は 0.7338049757938984・0.7336937873334936・0.7330145592163569 で、前の契約の記録と差 0.0、クラスごとの値も同じ。**G1: 満たす**

## B. 手だけの正解の mask と学習

- `$O/tools/masks.py` → `$O/records/masks.json`、`$S/maps/`。gt4 の手の 2 枚を写し、術具の枚を 0 にした。`pred_hand_val.npy` は元の契約の同じ名前のファイルと hash が同じ
- 05:57 に開始: `setsid nohup $O/tools/chain.sh 0`（Gh_s42 → Gh_s456 → 採点）、`chain.sh 1`（Gh_s123 → 採点 16 本）。学習は GPU 1 枚に 1 本。3 本とも 1 回で終わった（rc 0）: Gh_s42 07:42、Gh_s123 07:44、Gh_s456 09:26
- `collect.py check` → `$O/records/run_checks.json`。3 本とも通った。Gh の重みのうち、術具の枚につながるものは学習の後も全部 0。学習の終わりの val の mAP と、Gh→Gh の採点は全桁一致

## C. 評価と、score を直す処理

- `collect.py table` → `$O/table.json`、`collect.py judge` → `$O/judgement.json`
- **判定（5 章）**: G→P − Gh→Ph は +0.005168（seed 42・123・456 で +0.004555・+0.005941・+0.005007）。平均 0.003 以上で 3 つとも正 → **満たす**
- `collect.py stack`（元の契約の `gmd_eval.py` の道具と設定。`s3_stack.py` と同じ処理で、予測だけを替えた）→ `$O/stack/stack.json`。検出塔だけに重ねた値は元の記録と差 0.0、強さ 0 は重ねる前と差 0.0

## D. 終わりの検査（2026-12-30 09:35〜）

- `snapshot.sh` → 15 か所とも開始時と同じ。`materials.py end` → 57 件とも開始時と同じ hash
- 試験は開始時と同じ分け方・同じ時間の上限で走らせた。通らない 7 件の名前は開始時と同じ（`$O/end/`）
- `checks.py reads`・`checks.py secrets`、`make forbidden-check TASK=…` → `$O/records/`

## E. PR

- `git push -u origin feat/grasp-hand-only-control`、`gh pr create --base phase0` → https://github.com/takuya3h/m2/pull/360
- `gh pr view` の応答: `{"baseRefName":"phase0","headRefName":"feat/grasp-hand-only-control","isDraft":false,"number":360,"state":"OPEN"}`
