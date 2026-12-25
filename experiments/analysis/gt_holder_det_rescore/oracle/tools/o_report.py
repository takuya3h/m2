"""追加の測定の表（ADDENDUM 6 章の s と 7 章）。記録の json から作る。make_report.py が読み込んで、REPORT.md の 10 節から先と RESULT.md の目印を作る。

    o_report.py control      記録の値を 1 つ変えた写しで、まとめの表の値が変わること（oracle/check_summary.json）
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ORACLE = Path(__file__).resolve().parents[1]
OUT = ORACLE.parent
ROOT = OUT.parents[2]
T = ["D-now", "D-42", "D-123", "D-456"]
LR = ["seed42", "seed43", "seed44"]
A5 = ["0.125", "0.25", "0.5", "0.75", "1"]
WAY = {"HELD": "HELD", "SPLIT": "SPLIT", "HS": "HS", "tokH": "token＋手"}
NO = "測らない"


def load():
    j = lambda p: json.loads(p.read_text())  # noqa: E731
    a12 = j(ROOT / "experiments/analysis/grasp_hand_pipeline_a/aggregate.json")
    return {"base": {**j(OUT / "b/eval.json"), **j(OUT / "c/eval.json")["eval"]}, "hold": j(ORACLE / "a/holder_eval.json"), "table": j(ORACLE / "a/holder_table.json")["towers"],
            "teach": j(ORACLE / "a/teacher_eval.json"), "b": j(ORACLE / "b/selection.json"), "c": j(ORACLE / "c_selection.json"), "towers": j(ORACLE / "c_towers.json"),
            "old_b": {"L100": {k: a12["detection"][k] for k in ("R-E", "R-Ha", "R-Has")}, "L50": {k: a12["detection_1x_reference"][k] for k in ("R-E", "R-Ha", "R-Has")}},
            "fix": j(ROOT / "experiments/analysis/dtower_class_error_breakdown/c/fix_T2_A.json"), "plan": j(ORACLE / "plan.json"), "sig": j(ORACLE / "c_signals.json")["parts"]}


def mean(v):
    v = list(v)
    return sum(v) / len(v)


def f(x, sign=False, n=4):
    return "—" if x is None else (f"{x:+.{n}f}" if sign else f"{x:.{n}f}")


def md(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def ap(R, t, c, sc="all"):
    """塔 t、条件 c の mAP。c は base、A-1 など（把持塔の seed の平均）、元の測定の条件、A-4 は teach:<T1|T2>:<a>。"""
    if c.startswith("teach:"):
        _, q, a = c.split(":")
        return R["teach"]["eval"][f"{t}|{R['teach']['used'][t]}|{q}|{a}"][sc]["AP"]
    if c in ("A-1", "A-3"):
        return mean(R["hold"]["eval"][f"{t}|{c}/{s}"][sc]["AP"] for s in LR)
    if c == "K-perm":
        return mean(R["base"][f"{t}|K-perm/{k}"][sc]["AP"] for k in range(5))
    src = R["hold"]["eval"] if c.startswith("A-") else R["base"]
    return src[f"{t}|{c}"][sc]["AP"]


def ap4(R, c, sc="all"):
    return mean(ap(R, t, c, sc) for t in T)


def rowof(R, t, a):
    return next(r for r in R["c"]["rows"] if (r["type"], r["arm"]) == (t, a))


def fixes(R):
    x = R["fix"]
    out = {}
    for k in "bcd":
        v = x.get(k) or x["fixes"][k]
        out[k] = v["AP"] if "AP" in v else v["after"]["AP"]
    return out


def summary(R):
    """部分ごとの「今、正解、入れ替え」。検出は val の mAP、工程は val の macro Jaccard（seed 3 つの平均）。"""
    now = R["c"]["now"]
    pn = lambda ts: " / ".join(f(mean(now[f"{t}|pred_noCF"]["vals"])) for t in ts)  # noqa: E731
    H = [("D1-L1", "HELD"), ("D1-L1", "SPLIT"), ("D1-L1", "HS"), ("D3-L2", "tokH")]
    pc = lambda c, tag="": " / ".join(f(rowof(R, t, f"{c}-{w}{tag}")["mean"]) for t, w in H)  # noqa: E731
    C1 = [("D1-L1", "C1-vec"), ("D1-L2", "C1-rt"), ("D2", "C1-vec"), ("D3-L2", "C1-tok")]
    C2 = [("D1-L1", "C2-vec"), ("D2", "C2-vec"), ("D3-L2", "C2-tok")]
    pa = lambda cs, tag="": " / ".join(f(rowof(R, t, a + tag)["mean"]) for t, a in cs)  # noqa: E731
    b = R["b"]["selection"]
    fx = fixes(R)
    hway = "HELD / SPLIT / HS / token＋手"
    return [
        ["1 手の塔", "A-2（4 本の平均）", f(ap4(R, "A-2/G3x_pred_hand")), f(ap4(R, "A-2/G3x_gt_hand")), NO, NO, NO, NO, NO],
        ["2 把持塔", "A-1、R-main、K-perm（4 本の平均）", f(ap4(R, "A-1")), f(ap4(R, "R-main")), f(ap4(R, "K-perm")), hway, pc("C3"), pc("C4"), pc("C4", "-sh")],
        ["3 対応づけ", "A-1、A-3（4 本の平均）", f(ap4(R, "A-1")), f(ap4(R, "A-3")), NO, "部分 2 に含む", "—", "—", "—"],
        ["4 再判定 1", "R-E、A-4 の a = 0.125（D-now）", f(R["old_b"]["L100"]["R-E"]["mAP"]["mean"]), f(ap(R, "D-now", "teach:T1:0.125")), NO, "D1-L1 / D1-L2 / D2 / D3-L2", pn([t for t, _ in C1]), pa(C1), pa(C1, "-sh")],
        ["4 の入力", "R-Ha、R-Ha-GT（D-now、100 epoch）", f(R["old_b"]["L100"]["R-Ha"]["mAP"]["mean"]), f(b["R-Ha-GT"]["L100"]["mean"]), f(b["R-Ha-GT-shuffle"]["L100"]["mean"]), NO, NO, NO, NO],
        ["5 検出塔", "補正なし、クラス / box / 無いクラスを消す（D-now、既に在る値）", f(ap(R, "D-now", "base")), " / ".join(f(fx[k]) for k in "bcd"), NO, "D1-L1 / D2 / D3-L2", pn([t for t, _ in C2]), pa(C2), pa(C2, "-sh")],
        ["6 全部", "部分 4 と同じ", f(R["old_b"]["L100"]["R-E"]["mAP"]["mean"]), f(ap(R, "D-now", "teach:T1:0.125")), NO, hway, pc("C3"), pc("C5"), pc("C5", "-sh")]]


SUM_HEAD = ["部分", "検出の値の出所", "検出 今", "検出 正解", "検出 入れ替え", "工程の渡し方", "工程 今", "工程 正解", "工程 入れ替え"]


def t_summary(R):
    return md(SUM_HEAD, summary(R))


def a_rows(R):
    names = [("A-1", "A-1 予測の把持（seed 3 つの平均）"), ("R-main", "R-main 正解の把持"), ("A-2/G3x_pred_hand", "A-2 予測の手を渡した G3x"), ("A-2/G3x_gt_hand", "A-2 正解の手を渡した G3x"),
             ("A-2/G3x_pred_hand/両手を除く", "A-2 予測の手（両手の予測を相手から除く）"), ("A-2/G3x_gt_hand/両手を除く", "A-2 正解の手（同）"), ("A-3", "A-3 対応づけだけ正解（seed 3 つの平均）"), ("R-near", "R-near 把持も対応づけも正解")]
    return names


def t_a(R, sc="all", short=False):
    d = lambda c, t, s: ap(R, t, c, s) - ap(R, t, "base", s)  # noqa: E731
    rows = []
    for c, n in a_rows(R):
        if short and "除く" in c:
            continue
        v = [d(c, t, sc) for t in T]
        rows.append([n] + [f(x, True) for x in v] + [f(mean(v), True)] + ([f(mean(d(c, t, s) for t in T), True) for s in ("09", "10")] if sc == "all" else []))
    return md(["条件"] + T + ["平均"] + (["動画 09", "動画 10"] if sc == "all" else []), rows)


def t_a_seed(R):
    rows = []
    for c in ("A-1", "A-3"):
        for s in [*LR, "seed42avg"]:
            v = [R["hold"]["eval"][f"{t}|{c}/{s}"]["all"]["AP"] - ap(R, t, "base") for t in T]
            rows.append([c, s if s != "seed42avg" else "seed42（最良と最後の epoch の重みの平均。参考）"] + [f(x, True) for x in v] + [f(mean(v), True)])
    return md(["条件", "把持塔"] + T + ["平均"], rows)


def t_teach(R, full=False, sc="all"):
    rows = []
    for q, n in (("T1", "重なる box が全部 1"), ("T2", "術具ごとに IoU 最大の box だけ 1")):
        for t in (T if full else []) + ["D-now", "mean"][0 if not full else 1:]:
            rows.append([n, "4 本の平均" if t == "mean" else t] + [f(mean(ap(R, x, f"teach:{q}:{a}", sc) for x in T) if t == "mean" else ap(R, t, f"teach:{q}:{a}", sc)) for a in A5])
    return md(["教師", "検出塔"] + [f"a = {a}" for a in A5], rows)


def pc(R, t, c):
    if c.startswith("teach:"):
        _, q, a = c.split(":")
        return R["teach"]["eval"][f"{t}|{R['teach']['used'][t]}|{q}|{a}"]["all"]["per_class"]
    if c in ("A-1", "A-3"):
        v = [R["hold"]["eval"][f"{t}|{c}/{s}"]["all"]["per_class"] for s in LR]
        return {k: None if v[0][k] is None else mean(x[k] for x in v) for k in v[0]}
    return (R["hold"]["eval"] if c.startswith("A-") else R["base"])[f"{t}|{c}"]["all"]["per_class"]


def t_a_class(R):
    cs = [(c, n.split(" ")[0] + ("" if not c.startswith("A-2") else (" 予測の手" if "pred" in c else " 正解の手"))) for c, n in a_rows(R) if "除く" not in c] + [("teach:T1:0.125", "A-4 a = 0.125"), ("teach:T1:0.75", "A-4 a = 0.75")]
    rows = []
    for k in pc(R, "D-now", "base"):
        b = {t: pc(R, t, "base")[k] for t in T}
        rows.append([k] + ["—" if b["D-now"] is None else f(mean(pc(R, t, c)[k] - b[t] for t in T), True) for c, _ in cs])
    return md(["クラス"] + [n for _, n in cs], rows)


def cell(tab):
    return [" / ".join(map(str, r)) for r in tab["counts"]]


def t_44(R, t="D-now", full=False):
    cols = [("A-1/seed42", "A-1（seed 42）"), ("A-1/seed43", "A-1（seed 43）"), ("A-1/seed44", "A-1（seed 44）"), ("A-2/G3x_pred_hand", "A-2 予測の手"), ("A-2/G3x_gt_hand", "A-2 正解の手"), ("A-3/seed42", "A-3（seed 42）")]
    if full:
        cols += [("A-3/seed43", "A-3（seed 43）"), ("A-3/seed44", "A-3（seed 44）"), ("A-2/G3x_pred_hand/両手を除く", "A-2 予測の手（両手を除く）"), ("A-2/G3x_gt_hand/両手を除く", "A-2 正解の手（両手を除く）")]
    c = [cell(R["table"][t][k]) for k, _ in cols]
    rows = [[h] + [x[i] for x in c] for i, h in enumerate(("なし", "左", "右", "両手"))]
    rows.append(["一致した数"] + [f"{R['table'][t][k]['agree']} / {R['table'][t][k]['n']}" for k, _ in cols])
    return md(["正解の持つ手"] + [n for _, n in cols], rows)


def t_b(R):
    rows = []
    for L in ("L50", "L100"):
        o, s = R["old_b"][L], R["b"]["selection"]
        e, ha = o["R-E"]["mAP"]["mean"], o["R-Ha"]["mAP"]["mean"]
        sh = s["R-Ha-GT-shuffle"][L]["mean"]
        for k, n in (("R-E", "R-E（記録）"), ("R-Ha", "R-Ha（記録）"), ("R-Has", "R-Has（記録）")):
            r = o[k]["runs"]
            rows.append([L[1:], n, f(r["42"]["mAP"]), f(r["123"]["mAP"]), f(o[k]["mAP"]["mean"]), "—", "—", "—", "—"])
        for k in ("R-Ha-GT", "R-Ha-GT-shuffle"):
            r = s[k][L]
            m = r["mean"]
            rows.append([L[1:], k, f(r["seed42"]["mAP"]), f(r["seed123"]["mAP"]), f(m), f(m - e, True), f(m - ha, True), "—" if "shuffle" in k else f(m - sh, True),
                         f"×{r['chosen'][:5]}、epoch {r['seed42']['epoch']}・{r['seed123']['epoch']}、a {r['seed42']['a']:g}・{r['seed123']['a']:g}"])
    return md(["epoch", "条件", "seed 42", "seed 123", "平均", "R-E との差", "R-Ha との差", "入れ替えとの差", "学習率の倍率、選んだ epoch と a"], rows)


def t_b2(R):
    """50 epoch と 100 epoch を 1 行に並べたもの（RESULT 用）。"""
    LS, o, s = ("L50", "L100"), R["old_b"], R["b"]["selection"]
    p = lambda g: " / ".join(g(L) for L in LS)  # noqa: E731
    rows = [[f"{k}（記録）", p(lambda L: f(o[L][k]["runs"]["42"]["mAP"])), p(lambda L: f(o[L][k]["runs"]["123"]["mAP"])), p(lambda L: f(o[L][k]["mAP"]["mean"])), "—", "—", "—", "—"] for k in ("R-E", "R-Ha", "R-Has")]
    for k in ("R-Ha-GT", "R-Ha-GT-shuffle"):
        m = {L: s[k][L]["mean"] for L in LS}
        rows.append([k, p(lambda L: f(s[k][L]["seed42"]["mAP"])), p(lambda L: f(s[k][L]["seed123"]["mAP"])), p(lambda L: f(m[L])), p(lambda L: f(m[L] - o[L]["R-E"]["mAP"]["mean"], True)), p(lambda L: f(m[L] - o[L]["R-Ha"]["mAP"]["mean"], True)),
                     "—" if "shuffle" in k else p(lambda L: f(m[L] - s["R-Ha-GT-shuffle"][L]["mean"], True)), p(lambda L: f"×{s[k][L]['chosen'][:5]}（{s[k][L]['seed42']['epoch']}・{s[k][L]['seed123']['epoch']}）")])
    return md(["条件", "seed 42", "seed 123", "平均", "R-E との差", "R-Ha との差", "入れ替えとの差", "学習率の倍率（epoch）"], rows)


def mk(d, k):
    return f"{d['diff'][k]:+.4f}{'（外）' if d['width'][k] == '幅の外' else '（中）'}" if k in d["diff"] else "—"


def rd(R):
    return {(x["type"], x["arm"]): x for x in R["c"]["reading"]}


def way(r):
    a = r["arm"].replace("-sh", "")
    p, w = a.split("-", 1)
    return f"{r['type']} {WAY[w]}" if w in WAY else r["type"]


def t_c(R):
    d = rd(R)
    rows = []
    ref = {"C-5": lambda t, w: ("C-2", rowof(R, t, "C2-tok" if t == "D3-L2" else "C2-vec")["mean"]), "C-4": lambda t, w: ("C-3", rowof(R, t, f"C3-{w}")["mean"])}
    w0 = R["c"]["w"]
    for r in R["c"]["rows"]:
        if r["arm"].endswith("-sh"):
            continue
        x = d[(r["type"], r["arm"])]
        s = d.get((r["type"], r["arm"] + "-sh"))
        rows.append([r["part"], way(r), " / ".join(f(v) for v in r["vals"]), f(r["mean"]), f(s["mean"]) if s else "—", mk(x, "tower"), mk(x, "now"), mk(x, "shuffle"), {True: "上がった", False: "—", None: "—"}[x["raised"]],
                     (lambda v: "—" if v is None else f"{v[0]} と {r['mean'] - v[1]:+.4f}{'（外）' if abs(r['mean'] - v[1]) > w0 else '（中）'}")(ref[r["part"]](r["type"], r["arm"].split("-", 1)[1]) if r["part"] in ref else None),
                     f"×{r['chosen']}（{'・'.join(map(str, r['epochs']))}）"])
    return md(["記号", "渡し方", "seed 42 / 123 / 456", "平均", "入れ替えの平均", "工程塔だけとの差", "今の値との差", "入れ替えとの差", "5 章の読み", "持つ手の分", "学習率の倍率（epoch）"], rows)


def t_c_full(R):
    d = rd(R)
    rows = []
    for r in R["c"]["rows"]:
        x = d[(r["type"], r["arm"])]
        lv = r["levels_seed42"]
        rows.append([r["part"], way(r) + ("、入れ替え" if r["arm"].endswith("-sh") else ""), " / ".join(f(v) for v in r["vals"]), f(r["mean"]), " / ".join(f(v) for v in r["frame_accuracy"]), r["chosen"], " / ".join(map(str, r["epochs"])),
                     "、".join(f"{k}: {f(v)}" for k, v in lv.items()), mk(x, "tower"), mk(x, "now"), mk(x, "shuffle"), "端" if r["marks"].get("edge") else "", sum(r["last_tenth"])])
    return md(["記号", "渡し方", "macro Jaccard（seed 42 / 123 / 456）", "平均", "frame accuracy", "採った倍率", "epoch", "seed 42 の水準ごとの値", "工程塔だけとの差", "今の値との差", "入れ替えとの差", "水準の端", "最後の一割で選ばれた seed の数"], rows)


def hand_added(R):
    """持つ手を足した分: C-5 と C-2 の差、C-4 と C-3 の差（C-4 と今の値の差は t_c）。"""
    w = R["c"]["w"]
    rows = []
    for k, (t, c2) in {"HELD": ("D1-L1", "C2-vec"), "SPLIT": ("D1-L1", "C2-vec"), "HS": ("D1-L1", "C2-vec"), "tokH": ("D3-L2", "C2-tok")}.items():
        a, b = rowof(R, t, f"C5-{k}")["mean"], rowof(R, t, c2)["mean"]
        c, e = rowof(R, t, f"C4-{k}")["mean"], rowof(R, t, f"C3-{k}")["mean"]
        g = lambda x: f"{x:+.4f}{'（外）' if abs(x) > w else '（中）'}"  # noqa: E731
        now = mean(R["c"]["now"][f"{t}|pred_noCF"]["vals"])
        rows.append([f"{t} {WAY[k]}", g(a - b), g(c - now), g(c - e), g(e - now)])
    return rows


def t_hand(R):
    return md(["渡し方", "C-5 と C-2 の差（術具も正解）", "C-4 と今の値の差（正解の持つ手を足した分）", "C-4 と C-3 の差（正解と予測の持つ手）", "C-3 と今の値の差（予測の持つ手を足した分）"], hand_added(R))


def t_class(R):
    ph = list(R["c"]["rows"][0]["per_class"][0])
    rows = []
    for r in R["c"]["rows"]:
        rows.append([r["part"], way(r) + ("、入れ替え" if r["arm"].endswith("-sh") else "")] + [f(mean(s[p] for s in r["per_class"]), n=3) for p in ph])
    return md(["記号", "渡し方"] + ph, rows)


def sections(R):
    """REPORT.md の 10 節から先。[(題, [本文…])]"""
    c = R["c"]
    s = R["sig"]
    oh = c["phase_onehot_control"]
    return [
        ("10. 追加の測定のまとめ（ADDENDUM 1 章）", ["検出は val の mAP、工程は val の macro Jaccard（8 工程、W1、seed 3 つの平均）。工程塔だけは " + f(mean(c["tower"])) + "。部分 2 と 6 の工程の「今」は C-3（予測の持つ手）。持つ手を渡さない今の値は D1-L1 "
         + f(mean(c["now"]["D1-L1|pred_noCF"]["vals"])) + "、D3-L2 " + f(mean(c["now"]["D3-L2|pred_noCF"]["vals"])) + "。「正解」は上限ではない（ADDENDUM 5 章）。", t_summary(R)]),
        ("11. 追加 A: 検出、学習なし", ["補正なしとの mAP の差", t_a(R), "動画 09", t_a(R, "09"), "動画 10", t_a(R, "10"), "把持塔の seed ごと", t_a_seed(R), "クラスごとの AP の差（補正なしとの差。検出塔 4 本の平均。A-4 は、重なる box が全部 1 の教師）", t_a_class(R), "A-4: 上位 10 個の box の score に教師を混ぜたときの mAP（D-now は保存済みの token の score、ほかの 3 本は上位 300 件の score から）", t_teach(R, True),
         "A-4 の動画 09", t_teach(R, True, "09"), "A-4 の動画 10", t_teach(R, True, "10"), "a = 0 と補正なしの差: " + "、".join(f"{t} {v:g}" for t, v in R["teach"]["a0_minus_base"].items()),
         *[x for t in T for x in (f"持つ手の正しさ（{t}、上位 10 個の box。セルは、予測がなし / 左 / 右 / 両手の件数）", t_44(R, t, True))],
         "正解の持つ手を予測として入れたときの表（対角だけ）: " + "、".join(f"{t} {R['table'][t]['正解を予測として入れる']['counts']}" for t in T)]),
        ("12. 追加 B: 再判定 1 の学習", [t_b(R), "R-E の seed 42 を andrew で回し直した値: 50 epoch " + f(R["b"]["runs"]["R-E|3|42"]["L50"]["mAP"], n=7) + "（記録 " + f(R["old_b"]["L50"]["R-E"]["runs"]["42"]["mAP"], n=7) + "）、100 epoch "
         + f(R["b"]["runs"]["R-E|3|42"]["L100"]["mAP"], n=7) + "（記録 " + f(R["old_b"]["L100"]["R-E"]["runs"]["42"]["mAP"], n=7) + "）",
         md(["条件", "epoch", "seed 42 の水準ごとの mAP"], [[k, L[1:], "、".join(f"{a}: {f(b)}" for a, b in v[L]["levels_seed42"].items())] for k, v in R["b"]["selection"].items() for L in ("L50", "L100")])]),
        ("13. 追加 C: 工程", [f"w = {f(c['w'])}（seed の値の組が違う {c['w_n_configs']} 条件の標本分散の平均の平方根）。「外」は差の絶対値が w より大きい、「中」は w 以下。学習の run は {c['n_arm_runs']} 本（工程塔の 3 本を除く）。val の動画は 2 本で、学習率と epoch も同じ val で選ぶので、値は高めに出る。",
         md(["工程塔", "andrew", "記録", "epoch（andrew / 記録）", "1 つ前の epoch"], [[k, f(v["val"], n=7), f(v["recorded_val"], n=7), f"{v['best_epoch']} / {v['recorded_epoch']}", f(v["previous_epoch_val"])] for k, v in sorted(R["towers"]["seeds"].items(), key=lambda x: int(x[0]))]),
         "D2 の予測（seed 42）の回し直し: " + "、".join(f"×{r['mult']} {f(r['val'], n=7)}（記録 {f(c['now']['D2|pred_noCF']['vals'][0], n=7)}）" for r in c["now_rerun"]),
         "全条件", t_c_full(R), "持つ手を足した分", t_hand(R), "工程ごとの Jaccard（seed 3 つの平均）", t_class(R),
         "対照: 正解の工程の one-hot を D1-L1 で渡したとき（seed 42）: " + "、".join(f"×{k} {f(v)}" for k, v in oh["levels_seed42"].items()) + f"。ほかの条件の最大（seed 42、全水準）は {f(c['max_level_seed42_other'])}（D1-L2 の C-1）。D1-L1 の条件どうしでは {f(max(max(r['levels_seed42'].values()) for r in c['rows'] if r['type'] == 'D1-L1'))}",
         "上の対照の値がすべての条件より高くならなかったので、道具の間違いかを調べた run（seed 42。計画の本数に数えない。PGT-sh は同じ one-hot のフレームとの対応を入れ替えたもの）",
         md(["渡し方", "信号", "学習率の倍率", "epoch 数", "macro Jaccard", "選んだ epoch", "frame accuracy"], [[x["type"], x["arm"], f"{float(x['mult']):g}", x["epochs"], f(x["val"]), x["best_epoch"], f(x["frame_accuracy"])] for x in sorted(oh["diagnostic_runs"], key=lambda x: (x["type"], x["arm"], x["epochs"], float(x["mult"])))]),
         "epoch ごとの val の値の幅（採った水準の 3 本。学習前を除く最小と最大）",
         md(["記号", "渡し方", "seed 42", "seed 123", "seed 456"], [[r["part"], way(r) + ("、入れ替え" if r["arm"].endswith("-sh") else "")] + [f"{f(a, n=3)} から {f(b, n=3)}" for a, b in r["val_range_over_epochs"]] for r in c["rows"]]),
         f"学習前の出力と工程塔だけの出力の差の最大（全 run）: {c['init_diff_max_all_runs']:g}。",
         "把持の注釈が無いフレーム（持つ手は「なし」）: " + "、".join(f"{p} {s[p]['frames_without_grasp_annotation']['frames']} フレーム（上位 10 個の box {s[p]['frames_without_grasp_annotation']['top10_boxes']} 個、正解の術具 {s[p]['frames_without_grasp_annotation']['tools']} 個）" for p in ("train", "val"))])]


def control():
    R = load()
    a = summary(R)
    R2 = copy.deepcopy(R)
    r = rowof(R2, "D1-L1", "C5-HS")
    r["mean"] += 0.01
    R2["hold"]["eval"]["D-42|A-3/seed43"]["all"]["AP"] += 0.012
    b = summary(R2)
    ch = [[x[0], SUM_HEAD[i], x[i], y[i]] for x, y in zip(a, b) for i in range(len(x)) if x[i] != y[i]]
    json.dump({"changed_records": ["C5-HS（D1-L1）の平均 +0.01", "A-3 seed 43（D-42）の mAP +0.012"], "changed_cells": ch}, open(ORACLE / "check_summary.json", "w"), ensure_ascii=False, indent=1)
    print(json.dumps(ch, ensure_ascii=False))


if __name__ == "__main__":
    {"control": control, "show": lambda: print(t_summary(load()))}[sys.argv[1]]()
