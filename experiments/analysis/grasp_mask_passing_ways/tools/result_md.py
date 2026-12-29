"""RESULT.md を作る。表と値は記録から取り、文は この道具に書いたもの。本体の .venv、CPU。 result_md.py <PR の番号か UNKNOWN>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect as K  # noqa: E402
import gmp_common as C  # noqa: E402
import report as R  # noqa: E402

pr = sys.argv[1]
g, s0, j, ck, g1, cm, rc = (C.load(C.O / p) for p in ("stage1/gate.json", "s0/table.json", "judgement.json", "records/run_checks.json", "a/g1.json", "records/c_maps.json", "records/reads_check.json"))
at, fb, sec = (C.load(C.O / f"records/{n}.json") for n in ("attn_B", "forbidden_check", "secrets_check"))
f4, f5 = R.f4, R.f5
t = []
p = t.append
runs = g["runs"]
swap = {s: v["control_minus"] for s, v in g1["G4_with_gt_mask"].items()}


def seeds(v, q):
    s = {int(k): r for k, r in v["seeds"].items()}
    return "、".join(f4(s[k][q]) for k in C.SEEDS) + f" → **{f4(v[q]['mean'])}**（{v[q]['sd']:.4f}）"


p(f"""# RESULT — {C.TASK}

手と把持の mask を凍結した検出塔（Relation-DETR R50、Fold A、seed 42）へ渡す方法を 3 つ足して、今の形（C5 に 1×1 の畳み込みで足す）と比べた。
host andrew、分岐 `feat/grasp-mask-passing-ways`（起点 7c92ce4d）。test の動画は読んでいない。差はすべて「検出塔だけ」との差で、val の値である。
全部の表は `experiments/analysis/grasp_mask_passing_ways/REPORT.md`、命令と出力は `audit.md`。

## 1 判定

**verdict pass**（測定は契約どおりに終わった）。G1 は満たした。**G2 は A も B も進む条件を満たさず、契約の定めにより段階 2 を行わなかった。**
""")
t += R.judgement()
p("""- **6 クラスは、同じ val の過去の結果を見て決められた。** val を繰り返し使っているので、値は高めに出うる
- **C の正解の mask は、術具の位置とクラスを含む。** C-G の値から分かるのは「この渡し方でクラスの情報が検出塔へ伝わるか」までで、予測の mask で届く値の見込みではない
- 手の mask だけの条件が無いので、「把持の効果」は判定していない

## 2 完了判定

| # | 判定 | 実測 | 空振りでないことの確認 |
|---|---|---|---|""")
mats = C.load(C.O / "a/materials_start.json")
p(f"| a | 済 | 材料 {len(mats['materials'])} 件はすべて在り、記録の在るものは hash が一致。別のフレームの対応 6 つの hash も記録と同じ（`a/materials_start.json`） | 1 バイト変えた写しは、すべて違う hash |")
p(f"| b | 済 | すべて 0 の mask で mAP {g1['zero_mask']['AP']}（差 {g1['zero_mask']['diff']}）。G4 は seed 3 つとも記録と差 0.0 | 左右を入れ替えると {'、'.join(f4(x) for x in swap.values())} |")
p("| c | 済 | G→P と G→P-sh の値が seed ごとに在る（3 節） | 入れ替えていない対応では、G→P と全部のクラスで同じ値 |")
p(f"| d | 済 | 3 本とも、学習の前の mAP が検出塔だけと全桁一致し、凍結した部分の hash が前後で同じ（`records/run_checks.json`）。すべて 0 の mask でも、A・B・C とも予測の差が 0.0 | 足した部分の hash は 3 本とも前後で違う |")
q = cm["parts"]
p(f"| e | 済 | 30 枚の和集合は、前の契約の mask と全部の画素で一致（train {q['train']['frames']:,}・val {q['val']['frames']:,} 枚）。両手だけに在る画素 0。クラスが引けなかった mask は {q['train']['masks_without_class'] + q['val']['masks_without_class']} 件（{q['train']['masks_in_G3f'] + q['val']['masks_in_G3f']:,} 件中） | 両手を足した写しでは、両手だけの画素が train {q['train']['control_both_added']['pixels_both_only_in_30']:,}・val {q['val']['control_both_added']['pixels_both_only_in_30']:,} |")
p("| f | 済 | 3 本の epoch ごとの値と当てはめ（`stage1/gate.json`、commit eb35345f）。段階 2 の値は無い | 差 0.0029 の作り物は「進まない」、0.003 は「進む」 |")
p("| g | 済（段階 2 は無し） | 進む条件を満たした渡し方が無い。段階 1 の 3 本の設定の違いは、渡し方、mask、置き場だけ | 学習率を 1.1 倍にした写しで、違いが 1 つ出た |")
p("| h | 済 | 1 節 | 平均は足りて 1 つの seed だけ負の作り物は「届かない」、ちょうどの値は「満たす」 |")
p(f"| i | 済 | 読んだ画像 {rc['images']:,} 件の動画は {'、'.join(rc['images_by_video'])}。04・05・07 と test の材料は {len(rc['test_hits'])} 件 | test のフレームを 1 つ混ぜると、検査は {rc['control_one_test_frame_added']} 件を返した |")
p(f"| j | 済 | 材料の hash と、`data/`・保存先・仮想環境・`scripts/` など 15 か所の一覧は開始時と同じ。通らない試験の名前は開始時と同じ 7 件（うち 1 件は、終わらないので打ち切ったもの。6 節）。秘匿の値は {sec['files']} ファイルで {len(sec['hits'])} 件 | `make forbidden-check` は本契約の {fb['permitted']} 件を許可された変更として数え、違反 {fb['violations']} 件。秘匿の検査は偽の文字列を {sec['control_fake_detected']} 件検出した |")
p(f"| k | {'済' if pr != 'UNKNOWN' else '未'} | takuya3h/m2#{pr} | PR の応答の base、head、Draft の欄（`audit.md` の F） |")
p("""
## 3 実測

**段階 0**（学習なし。正解の mask で学習した今の形の interface に val の mask を入れる。seed 42、123、456 → **平均**（標準偏差））

| 条件 | 6 クラス | ほかの 8 クラス | mAP | AP50 |
|---|---|---|---|---|""")
for c, v in s0["conditions"].items():
    p(f"| {c} | " + " | ".join(seeds(v, k) for k in ("six", "rest8", "AP", "AP50")) + " |")
p(f"""
検出塔だけの値は、6 クラス {K.B['six']:.4f}、ほかの 8 クラス {K.B['rest8']:.4f}、mAP {K.B['AP']:.4f}、AP50 {K.ap50_base():.4f}。クラスごとの値は REPORT。

**段階 1**（seed 42。epoch 1、2、3、**4（使う値）**）

| 条件 | 6 クラス | ほかの 8 クラス | mAP | AP50 | 6 クラスの、G4 との差 |
|---|---|---|---|---|---|""")
old = [K.diff(e["per_class_coco_map"], e["mAP"]) for e in C.old_run("G4_s42")["per_epoch_eval"][1:]]
ref = g["G4_s42"]
row = lambda es, k: "、".join(f4(e[k]) for e in es[:-1]) + f"、**{f4(es[-1][k])}**"          # noqa: E731
p(f"| 今の形の G4（前の契約） | " + " | ".join(row(old, k) for k in ("six", "rest8", "AP")) + f" | {f4(ref['AP50'])} | — |")
for x, v in runs.items():
    p(f"| {x} | " + " | ".join(row(v["epochs"][1:], k) for k in ("six", "rest8", "AP")) + f" | {f4(v['AP50'])} | {f5(v['minus_G4_s42']['six'])} |")
a, b = runs["A-G"], runs["B-G"]
L = at["layers"]
p(f"""
- 進む線は {f5(ref['six'])} + 0.003 = {f5(g['threshold_six'])}。A-G は一番高い epoch 3 でも {f5(max(e['six'] for e in a['epochs']))} で、線に届かない
- 学習した重みに、左右を入れ替えた正解の mask を入れると、6 クラスは A-G {f4(a['with_G4swap']['six'])}、B-G {f5(b['with_G4swap']['six'])}（元は {f5(b['six'])}）。mAP はどちらも変わった（B-G は {f5(b['AP'])} から {f5(b['with_G4swap']['AP'])}）
- すべて 0 の mask を入れると、A-G は検出塔だけと同じ値、B-G は 6 クラス {f4(b['with_zero']['six'])}・mAP {f4(b['with_zero']['AP'])}
- B-G の attention（val の {at['frames']} 枚、score の上位 50 の query）: 参照した token と query の中心の平均の距離は、6 層で {min(x['attended_distance'] for x in L):.2f}〜{max(x['attended_distance'] for x in L):.2f}（均等に見ると {min(x['uniform_distance'] for x in L):.2f}〜{max(x['uniform_distance'] for x in L):.2f}。画像の幅と高さを 1 とする）
""")
t += R.stage1_class()
p("**段階 2**: 行っていない（G2）。\n")
t += R.cost()
p(f"""- A と B の 3×3 の畳み込みに bias を入れず、初期値は PyTorch の既定にした。C の mask は、在る枚だけを保存し、読むときに 32 枚へ戻した
- B は GPU の記憶に収まったので、token の列を C5 の大きさのまま使った

**起票者の予測との違い**

| | 予測 | 実測 |
|---|---|---|
| G→P | +0.010 から +0.013 | {f5(s0['conditions']['G→P']['six']['mean'])}（範囲の中） |
| A-G | 今の形の G4 と 0.003 以内の差 | {f5(a['minus_G4_s42']['six'])}（範囲の中） |
| B-G | 分からない | {f5(b['six'])} |
| C-G | +0.03 以上 | {f5(runs['C-G']['six'])}（範囲の中） |

## 4 起票者の誤り

- **asserted_without_measuring**: SPEC 1.1 節は、`scripts/train_t1b.py` が学習の対象に拾うのは「名前が phase で始まる parameter」と書く。実装は名前に phase を**含む**ものを拾う（`set_trainable`）。
  既存の cross attention の実装の名前は `transformer.decoder.layers.0.phase_attn…` で、phase で始まらない。2.2 節の「名前は phase で始める」に字面どおり従うと既存の層をそのまま使えないので、B の層を書き直した

## 5 逸脱

- **B の query に、bounding box の中心の位置の符号を足した**（SPEC に書かれていない）。既存の実装の query は位置を持たず、token にだけ位置の符号を足しても、query が近くの token を選べないため。余白の token は見せない
- **B に、学習した重みでの attention の検査を足した**（SPEC に無い検査）。B-G の値が低く、実装の誤りでないかを見るため。学習も選択もしていない。A-G と B-G にすべて 0 の mask を入れた値も足した
- 採点（学習なし）は、GPU 1 枚に 2〜5 本を並べた。学習は 1 枚に 1 本
- 1 回目の取り込みは、前の契約の PR #356 が未統合で止まった。利用者が統合してから始め直した
- G4 の seed 42 の重みは andrew に在ったので、lecun に触れていない
- 終わりの試験は 2 つに分けて同時に走らせた（GPU 2 枚を使う 1 ファイルと、残り）
- W&B には送っていない。README と `docs/experiment_log.md` は、6 章が出力先を限るので更新していない

## 6 想定外・UNKNOWN

- B-G が検出塔だけを上回らない理由は UNKNOWN。学習の長さや学習率を変えた測定はしていない
- 段階 1 は seed 1 つである。A-G は epoch 2、3、4 で {'、'.join(f4(e['six']) for e in a['epochs'][2:])} と、epoch の間で進む条件の 0.003 より大きく動いた。seed を替えたときの A-G と B-G の値は UNKNOWN
- 正解の mask で学習した重みに予測の mask を入れた値（G→P）が、予測の mask で学習した P4 より高い理由は UNKNOWN
- 試験 `test_two_gpus_give_the_one_gpu_gradient_over_an_uneven_tail` は、開始時（本契約の変更の前）も終了時も通らなかった。@@DIST@@

## 7 送出

- PR: takuya3h/m2#{pr}
- 終了コード: 起票 0。台帳への報告（`make task-report`）は、この版を commit した後に送るので、ここには書けない""")
dist = (C.O / "end/dist_cause.txt")
(C.M / "tasks" / C.TASK / "RESULT.md").write_text("\n".join(t).replace("@@DIST@@", dist.read_text().strip() if dist.exists() else "原因は UNKNOWN") + "\n")
print(len("\n".join(t).splitlines()), "行")
