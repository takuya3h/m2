"""REPORT.md と RESULT.md を記録から作る。本体の .venv、CPU。 report.py <PR の番号か UNKNOWN>。数値は手で書かない。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect as X  # noqa: E402
import gho_common as C  # noqa: E402

pr = sys.argv[1]
r = lambda p: C.load(C.O / p)          # noqa: E731
T, J, ST, CK, MK, MT = r("table.json"), r("judgement.json"), r("stack/stack.json"), r("records/run_checks.json"), r("records/masks.json"), r("a/materials_start.json")
RD, FB, SE = r("records/reads_check.json"), r("records/forbidden_check.json"), r("records/secrets_check.json")
f4 = lambda x: f"{x:+.4f}"          # noqa: E731
f5 = lambda x: f"{x:+.5f}"          # noqa: E731
QS = [("six", "6 クラス"), ("rest8", "ほかの 8 クラス"), ("AP", "mAP"), ("AP50", "AP50")]
base = {**{k: X.B[k] for k in ("six", "rest8", "AP")}, "AP50": X.K.ap50_base()}
ALL = {**T["conditions"], **{k + "（前の値）": v for k, v in T["previous"].items()}}
MEANING = {"G→P": "正解の 4 種類で学習、予測の 4 種類", "Gh→Ph": "正解の手だけで学習、予測の手だけ", "Gh→Ph-sh": "正解の手だけで学習、別のフレームの予測の手", "Gh→Gh": "正解の手だけで学習、正解の手だけ",
           "G→P(手)": "正解の 4 種類で学習、予測の手だけ", "G→P(術具)": "正解の 4 種類で学習、予測の持たれた術具だけ", "G→P(左右入替)": "正解の 4 種類で学習、予測の 4 種類の左と右を入れ替えたもの",
           "P4（前の値）": "予測の 4 種類で学習、予測の 4 種類", "P-hand（前の値）": "予測の手だけで学習、予測の手だけ", "G4（前の値）": "正解の 4 種類で学習、正解の 4 種類", "G→P-sh（前の値）": "正解の 4 種類で学習、別のフレームの予測の 4 種類"}
g = J["把持の効果と言ってよい"]
three = lambda v: "、".join(f5(x) for x in v)          # noqa: E731
verdict = "**満たす**" if g["ok"] else "**届かない**（" + "、".join(([] if g["mean_ok"] else ["平均が 0.003 に届かない"]) + ([] if g["all_positive"] else ["3 つとも正ではない"])) + "）"


def compact():
    o = ["| 条件 | " + " | ".join(n for _, n in QS) + " |", "|---|" + "---|" * 4]
    for c, v in ALL.items():
        s = {int(k): x for k, x in v["seeds"].items()}
        o.append(f"| {c} | " + " | ".join("、".join(f4(s[k][q]) for k in C.SEEDS) + f" → **{f4(v[q]['mean'])}**（{v[q]['sd']:.4f}）" for q, _ in QS) + " |")
    return o


def full():
    o = []
    for q, n in QS:
        o += [f"**{n}の差**（検出塔だけ {base[q]:.4f}）", "", "| 条件 | 学習の mask、評価の mask | seed 42 | 123 | 456 | 平均 | 標準偏差 |", "|---|---|---|---|---|---|---|"]
        for c, v in ALL.items():
            s = {int(k): x for k, x in v["seeds"].items()}
            o.append(f"| {c} | {MEANING[c]} | " + " | ".join(f5(s[k][q]) for k in C.SEEDS) + f" | {f5(v[q]['mean'])} | {v[q]['sd']:.5f} |")
        o.append("")
    return o


def classes(conds):
    an, val = C.load(C.ANN / "instances_val.json"), {}
    for a in an["annotations"]:
        val[a["category_id"]] = val.get(a["category_id"], 0) + 1
    ids = {c["name"]: c["id"] for c in an["categories"]}
    o = ["| クラス | val の注釈 | 検出塔だけ | " + " | ".join(conds) + " |", "|---|---|---|" + "---|" * len(conds)]
    for k in [*C.SIX, *[n for n in X.NAMES if n not in C.SIX]]:
        o.append(f"| {k} | {val.get(ids[k], 0)} | {X.B['per_class'][k]:.4f} | " + " | ".join(f4(ALL[c]["per_class"][k]) for c in conds) + " |")
    return [*o, "", "上の 6 つが 6 クラス。Retractor は val に注釈が無い。", ""]


def epochs():
    o = ["| run | 6 クラス（epoch 1、2、3、**4**） | ほかの 8 クラス | mAP | 学習の時間（分） | GPU の記憶（確保、予約の最大。MiB） |", "|---|---|---|---|---|---|"]
    from datetime import datetime as D
    for n, c in CK.items():
        e = c["epochs"][1:]
        w = lambda q: "、".join(f4(x[q]) for x in e[:-1]) + f"、**{f4(e[-1][q])}**"          # noqa: E731, B023
        a, b = (D.strptime(c[k], "%Y-%m-%d %H:%M:%S UTC") for k in ("start", "end"))
        m = dict(x.split("=") for x in c["gpu_memory"].split() if "=" in x)
        o.append(f"| {n} | {w('six')} | {w('rest8')} | {w('AP')} | {(b - a).total_seconds() / 60:.0f} | {int(m['gpu_max_memory_allocated_MiB']):,}、{int(m['reserved_MiB']):,} |")
    return o


def stacked():
    o = ["| 予測 | 6 クラス 前 → 後 | ほかの 8 クラス 前 → 後 | mAP 前 → 後 | 後の、重ねた検出塔だけとの差（6 クラス、mAP） |", "|---|---|---|---|---|"]
    rows = [("検出塔だけ", ST["runs"]["detector"])]
    for n, c in (("P", "G→P"), ("Ph", "Gh→Ph")):
        rows += [(f"{c}（3 本の平均）", ST["mean"][n]), *[(f"{c} seed {s}", ST["runs"][f"{n}_s{s}"]) for s in C.SEEDS]]
    for n, x in rows:
        o.append(f"| {n} | " + " | ".join(f"{f4(x['before'][q])} → {f4(x['after'][q])}" for q in ("six", "rest8", "AP")) + " | " + ("—" if n == "検出塔だけ" else "、".join(f4(x["after_minus_stacked_detector"][q]) for q in ("six", "AP"))) + " |")
    return o


NOTE = "6 クラスは、同じ val の過去の結果を見て決められた。val を繰り返し使っているので、値は高めに出うる"
CL = ["G→P", "Gh→Ph", "G→P(手)", "G→P(術具)", "G→P(左右入替)"]
rep = ["# REPORT — 上がった分が把持の情報によるかを、手の mask だけの対照で確かめる", "", f"task_id: {C.TASK}。この文書は `tools/report.py` が記録から作る。差はすべて「検出塔だけ」との差で、val（動画 09・10、1,515 枚）の値である。{NOTE}。", "",
       "## 判定（SPEC 5 章）", "", f"「把持の効果と言ってよい」: {verdict}。G→P と Gh→Ph の 6 クラスの差は {f5(g['mean'])}（seed 42、123、456: {three(g['by_seed'])}）。", "",
       "## 3 章の 7 つの条件と、前の値", "", *full(), "## クラスごとの AP の差（seed の平均）", "", *classes([*CL, "Gh→Gh", "Gh→Ph-sh"]), "## Gh の学習（学習と同じ種類の正解の手の mask での val の値）", "", *epochs(), "",
       "## score を直す処理を重ねる（SPEC 4 章。参考。左手と右手の両方、0.25 乗）", "", *stacked()]
(C.O / "REPORT.md").write_text("\n".join(rep) + "\n")

c = T["conditions"]
six = lambda k: c[k]["six"]["mean"]          # noqa: E731
sw = [v["swap_minus"] for v in T["reproduction_G→P"].values()]
rp = [v["AP_minus_record"] for v in T["reproduction_G→P"].values()]
det = ST["detector_after_minus_record"]
inr = lambda x, a, b: "範囲の中" if a <= x <= b else ("範囲より上" if x > b else "範囲より下")          # noqa: E731
res = f"""# RESULT — {C.TASK}

正解の mask で学習した interface に予測の mask を入れる形（G→P）を、手の mask だけで学習し手の mask だけを入れる形（Gh→Ph）と比べた。検出塔は凍結した Relation-DETR R50、Fold A、seed 42。
host andrew、分岐 `feat/grasp-hand-only-control`（起点 a241343f）。test の動画は読んでいない。差はすべて「検出塔だけ」との差で、val の値である。
桁の多い表は `experiments/analysis/grasp_hand_only_control/REPORT.md`、命令と出力は `audit.md`。

## 1 判定

**verdict pass**（測定は契約どおりに終わった）。G1 は満たした。

| 名前 | 条件 | 値（平均。seed 42、123、456） | 結果 |
|---|---|---|---|
| **把持の効果と言ってよい** | G→P が Gh→Ph より 0.003 以上高く、3 つとも正 | {f5(g['mean'])}（{three(g['by_seed'])}） | {verdict} |

- 6 クラスの差は、G→P が {f5(six('G→P'))}、Gh→Ph が {f5(six('Gh→Ph'))}
- **{NOTE}**

## 2 完了判定

| # | 判定 | 実測 | 空振りでないことの確認 |
|---|---|---|---|
| a | 済 | 材料 {len(MT['materials'])} 件はすべて在り、記録の在るものは hash が一致。別のフレームの対応 6 つの hash も記録と同じ（`a/materials_start.json`） | 1 バイト変えた写しは、すべて違う hash |
| b | 済 | すべて 0 の mask で mAP {r('a/zero.json')['metrics']['AP']}（記録と差 {r('a/zero.json')['metrics']['AP'] - C.BASE_AP}）。G→P は seed 3 つとも記録と差 {max(map(abs, rp))} | 左右を入れ替えると mAP が {'、'.join(f4(x) for x in sw)} 変わる |
| c | 済 | 手の 2 枚は元の mask と全部の画素で一致（違い train {MK['masks']['gt_hand_train']['pixels_kept_differ_from_source']}・val {MK['masks']['gt_hand_val']['pixels_kept_differ_from_source']}）。術具の枚の 0 でない画素は train {MK['masks']['gt_hand_train']['nonzero_pixels_in_zeroed']}・val {MK['masks']['gt_hand_val']['nonzero_pixels_in_zeroed']} | 術具の枚を戻した写しでは train {MK['masks']['gt_hand_train']['control_restored_nonzero_pixels']:,}・val {MK['masks']['gt_hand_val']['control_restored_nonzero_pixels']:,}（270×480 の画素） |
| d | {'済' if all(x['ok'] for x in CK.values()) else '**未**'} | 3 本とも、学習の前の mAP が検出塔だけと全桁一致、凍結した部分の hash が前後で同じ、設定の G4 との差は mask・seed・置き場だけ（`records/run_checks.json`） | interface の重みの hash は 3 本とも前後で違う。学習率を 1.1 倍にした写しで違いが 1 つ出た |
| e | 済 | 7 つの条件の値が seed ごとに在る（3 節）。使った重みは、G4 も Gh も最後の epoch（`best_t1b.pth` と同じ中身） | 入れ替えていない対応では、Gh→Ph-sh が Gh→Ph と全部のクラスで{'同じ値' if T['control_identity_mapping_equals_Ph'] else '**違う値**'}（seed 42） |
| f | 済 | 1 節（`judgement.json`） | 平均は足りて 1 つの seed だけ負の作り物は「届かない」。差 0.0029 は「届かない」、ちょうど 0.003 は「満たす」 |
| g | 済 | 3 節の重ねる表。検出塔だけに重ねた値と元の記録の差は、6 クラス {det['six']:.1e}・ほかの 8 クラス {det['rest8']:.1e}・mAP {det['AP']:.1e} | 強さ 0 では、7 つの予測とも重ねる前との差が {ST['power0_max_abs']} |
| h | 済 | 読んだ画像 {RD['images']:,} 件の動画は {'、'.join(RD['images_by_video'])}。04・05・07 と test の材料は {len(RD['test_hits'])} 件 | test のフレームを 1 つ混ぜると、検査は {RD['control_one_test_frame_added']} 件を返した |
| i | 済 | 材料の hash と、`data/`・保存先・仮想環境・`scripts/` など 15 か所の一覧は開始時と同じ。通らない試験の名前は開始時と同じ 7 件（6 節）。秘匿の値は {SE['files']} ファイルで {len(SE['hits'])} 件 | `make forbidden-check` は本契約の {FB['permitted']} 件を許可された変更として数え、違反 {FB['violations']} 件。秘匿の検査は偽の文字列を {SE['control_fake_detected']} 件検出した |
| j | {'未' if pr == 'UNKNOWN' else '済'} | takuya3h/m2#{pr} | PR の応答の base、head、Draft の欄（`audit.md` の E） |

## 3 実測

**3 章の 7 つの条件と、前の値**（seed 42、123、456 → **平均**（標準偏差）。検出塔だけは 6 クラス {base['six']:.4f}、ほかの 8 クラス {base['rest8']:.4f}、mAP {base['AP']:.4f}、AP50 {base['AP50']:.4f}）

{chr(10).join(compact())}

G は正解の 4 種類、Gh は正解の手の 2 種類で学習した重み。矢印の右は入れた mask で、P は予測、Ph は予測の手だけ、sh は別のフレーム。

**クラスごとの AP の差**（seed の平均）

{chr(10).join(classes(CL))}
**Gh の学習**（正解の手の mask での val の値。seed 42、123、456）

{chr(10).join(epochs())}

**score を直す処理を重ねる**（参考。判定に使わない。左手と右手の両方、0.25 乗）

{chr(10).join(stacked())}

- 重ねた G→P と、重ねた検出塔だけの差（3 本の平均）は、6 クラス {f5(ST['mean']['P']['after_minus_stacked_detector']['six'])}、ほかの 8 クラス {f5(ST['mean']['P']['after_minus_stacked_detector']['rest8'])}、mAP {f5(ST['mean']['P']['after_minus_stacked_detector']['AP'])}

**起票者の予測との違い**

| | 予測 | 実測 |
|---|---|---|
| Gh→Ph | +0.006 から +0.009 | {f5(six('Gh→Ph'))}（{inr(six('Gh→Ph'), .006, .009)}） |
| G→P との差 | +0.004 から +0.007 | {f5(g['mean'])}（{inr(g['mean'], .004, .007)}） |
| G→P に重ねた 6 クラス | +0.022 から +0.026 | {f5(ST['mean']['P']['after']['six'])}（{inr(ST['mean']['P']['after']['six'], .022, .026)}） |

## 4 起票者の誤り

- **asserted_without_measuring**: SPEC 1.1 節は、`best_t1b.pth` を「val の mAP が最も高い epoch の重み」と書く。実装は、`--fixed-epochs`（G4 も Gh も付けている）のとき最後の epoch の重みを保存する。
  G4 の 3 本とも、`best_t1b.pth` は最後の epoch の重みと同じ中身だった。1.2 節の確かめを行い、値への影響は無かった

## 5 逸脱

- 採点（学習なし）は、GPU 1 枚に 2〜4 本を並べた。学習は 1 枚に 1 本。seed 456 の学習の間、もう 1 枚の GPU でほかの条件の採点を進めた
- GPU 2 枚を使う試験 1 件は、開始時も終了時も 90 秒で打ち切った（終わらないと分かっているため。6 節）。残りの試験と分けて走らせた
- 利用者は「GPU が埋まっていたらプロセスを kill して」と指示したが、在ったのは排他確保の常駐だけで、道具が止めた。ほかのプロセスは止めていない
- W&B には送っていない。README と `docs/experiment_log.md` は、6 章が出力先を限るので更新していない

## 6 想定外・UNKNOWN

@@UNEXPECTED@@
- 試験 `test_two_gpus_give_the_one_gpu_gradient_over_an_uneven_tail` は、開始時も終了時も、GPU 2 枚の通信が止まったまま終わらず、打ち切った（値の誤りではない。前の契約の RESULT の 6 節と同じ）。通らない 7 件に数えた

## 7 送出

- PR: takuya3h/m2#{pr}
- 終了コード: 起票 {'—' if pr == 'UNKNOWN' else 0}。台帳への報告（`make task-report`）は、この版を commit した後に送るので、ここには書けない
"""
u = C.O / "unexpected.md"
(C.M / "tasks" / C.TASK / "RESULT.md").write_text(res.replace("@@UNEXPECTED@@", u.read_text().rstrip() if u.exists() else "- （未記入）"))
print(len(res.splitlines()), "行")
