# audit — T-2026-12-29-grasp-mask-passing-ways

命令と出力、検証の出力、変更の範囲の一覧。記録は `experiments/analysis/grasp_mask_passing_ways/`（以下 `$O`）、大きな出力は保存先
`/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-29-grasp-mask-passing-ways/`（以下 `$S`）に置いた。前の契約の置き場は `$S0`。時刻は断りの無い限り JST。

## 0. 始める（2026-12-29 20:53〜21:11）

- 1 回目の `make task-start … AUTO=1`（20:54 ごろ）は L2-7 の FAIL 5 件で止まり、道具が実行前の状態へ巻き戻した。`inputs.code.entrypoints` の 5 本が phase0 に無かった（前の契約の PR takuya3h/m2#356 が未統合）。
  停止して利用者に伝え、利用者が #356 を統合した（21:07、merge commit 7c92ce4d）
- 2 回目: 分類は「通す」（全項目 0 件）。`[task-start] 分岐を作成: feat/grasp-mask-passing-ways（起点 origin/phase0）`、`[task-start] .sync-pause を作成`、`[task-start] 完了。`。自動の無視の追加・退避は無し。起点 7c92ce4d
- `make task-validate` → `1 task(s), 0 failed`、WARN 無し
- `make task-restamp`（表示だけ）→ runindex 036d6a60、件数 2668／1347／2067、conventions_rev 2d946b07 とも起点の値と同じ。注入する節の変化なし。書き換えていない
- 注入節（prohibitions、issuer_cautions、env_p0、folds、split、eval_recipe、sigma）を `context/conventions.md` の原文で読んだ
- `make task-preflight` → 7 PASS / 0 WARN / 7 SKIP / 0 FAIL（SKIP: P2、P3、P4、P5、P12、P13、P14）


### gpu-acquire（2026-12-29 21:10:46 JST、道具が追記）

```
[gpu-acquire] 結果: 使う GPU 0,1（必要 2 枚）。待ち 0:00:00（0 秒、2026-12-29 21:10:45 JST 〜 2026-12-29 21:10:46 JST、判定 2 回）
[gpu-acquire] 埋めていたもの: なし
[gpu-acquire] 止めた常駐: GPU0 pid 3535504（解放を確かめた（GPU0 の memory.used 16 MiB）） / GPU1 pid 3535540（解放を確かめた（GPU1 の memory.used 16 MiB））
```

## A. 開始状態と再現

- `$O/start/`: 起点、GPU、保存先の空き（759 GB）、触れてはいけない場所 15 か所の一覧の hash（`$O/tools/snapshot.sh`）、試験の失敗の名前
- 試験（開始時）: 7 failed / 1068 passed（9 分 57 秒）。前の契約の 6 件に加えて `test_stage1_ptower_r3_dist.py::test_two_gpus_give_the_one_gpu_gradient_over_an_uneven_tail` が落ちた。GPU 2 枚を使う試験で、GPU が空いている時だけ走る
  （前の契約の開始時は 5 skipped）。変更の前の状態での失敗である
- `python $O/tools/a_materials.py start` → `$O/a/materials_start.json`。材料 39 件はすべて在り、記録の在るものは hash が一致。1 バイト変えた写しはすべて違う hash。別のフレームの対応 6 つの `mapping_sha256` は前の契約の `records/shuffle.json` と同じ
- **G4 の seed 42 の重みは andrew に在った**（`$S0/ckpt/G4_s42/best_t1b.pth`。hash は前の契約の `records/run_checks.json` の `iface_sha256` と同じ）。lecun には触れていない
- `$O/tools/b_eval.sh`（`scripts/grasppilot/pd_grasp_eval.py` を変えずに動かす `gmp_eval.py`）→ `$O/a/{zero_now,G4_s*_gt,G4_s*_swap}.json`、`collect.py g1` → `$O/a/g1.json`。
  すべて 0 の mask で mAP 0.7273450248398429（記録と差 0.0）。G4 の重みに正解の mask で 0.7364067467498943・0.7359163719348931・0.7355392434441634（3 つとも記録と差 0.0）。左右の mask を入れ替えると −0.0116・−0.0086・−0.0081 変わる。**G1: 満たす**

## B. 段階 0

- `$O/tools/b_queue.sh`（10 本。GPU 1 枚に 5 本ずつ並べた。学習なし）→ `$O/s0/*.json`、`collect.py stage0` → `$O/s0/table.json`
- 6 クラスの差（seed 42・123・456、平均）: G→P +0.01325・+0.01347・+0.01226、+0.01299。G→P-sh +0.00072・+0.00565・+0.00117、+0.00251。入れ替えていない対応の view（`view_P4id_val.json`）は、G→P と全部のクラスで同じ値

## C. 三つの渡し方と段階 1

- 作り: `$O/tools/gmp_model.py`（A と B）、設定 `$O/configs/gmp_{A,B,C}.py`（`configs/stage2pilot/pd_graspmap_pred5.py` の写しで、違いは検出器と decoder の層のクラスか、枚数だけ）
- 学習の前の検査 `$O/tools/c_unit.py {A,B,C}` → `$O/records/unit_*.json`。検出塔の重みは元と同じ、足した parameter の名前はすべて phase で始まる、勾配は足した部分だけに流れる、最後の層を乱数にすると mask の有り無しと左右の入れ替えで出力が変わる
- すべて 0 の mask（学習の前）→ `$O/a/zero_{A,B,C}.json`。3 つとも mAP の差 0.0、予測の score と bounding box の差の最大も 0.0
- クラス別の正解の mask `$O/tools/c_maps.py` → `$O/records/c_maps.json`、`$S/maps/cls_{train,val}.npy`（在る枚だけを並べて持つ。読むときに 32 枚へ戻す）。クラスが引けなかった mask は 0 件（train 14,708・val 2,628 件の全部が引けた）。
  持つ手ごとの和集合は前の契約の正解の mask と全セル同じ（1080×1920 で和を取り、同じ縮め方をした値）。両手だけに在る画素は 0。両手を足した写しでは val 5,238,911・train 42,103,314 画素
