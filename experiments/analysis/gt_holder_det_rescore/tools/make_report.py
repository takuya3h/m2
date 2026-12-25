"""記録（json）から表を作り、REPORT.md を書き、RESULT.md の雛形（result_body.md）の目印 {{名前}} を表で埋める。数値を手で写さない。

    .venv/bin/python .../make_report.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "oracle/tools")]
import ghd_common as G  # noqa: E402
import o_report as OR  # noqa: E402  (追加の測定の表)

OUT = G.OUT
J = lambda p: json.loads((OUT / p).read_text())  # noqa: E731
T = list(G.TOWERS)
MAT, REP, TAB, MATCH, EB, G2, EC, CONF, CR, IND = (J(p) for p in (
    "a/materials.json", "a/repro.json", "b/tables.json", "b/match.json", "b/eval.json", "b/g2.json", "c/eval.json", "c/confusion.json",
    "c/criterion.json", "d/independent.json"))
EV = {**EB, **EC["eval"]}
NAMES = MAT["class_names"]
ORDER = G.FOCUS + [c for c in NAMES if c not in G.FOCUS]


def f(x, sign=True):
    return "—" if x is None else (f"{x:+.4f}" if sign else f"{x:.4f}")


def md(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def diff(t, c, sc="all"):
    return EV[f"{t}|{c}"][sc]["AP"] - EV[f"{t}|base"][sc]["AP"]


def mean(v):
    return sum(v) / len(v)


def cond_values(c, sc="all"):
    if c == "K-perm":
        return [mean([diff(t, f"K-perm/{k}", sc) for k in range(5)]) for t in T]
    return [diff(t, c, sc) for t in T]


CONDS = [("R-main", "主"), ("R-01", "参考"), ("R-05", "参考"), ("R-none", "参考"), ("R-near", "参考"), ("K-zero", "対照"), ("K-swap", "対照"),
         ("K-perm", "対照（5 回の平均）"), ("K-class", "対照")]


def t_cond(sc="all", extra=False):
    base = [EV[f"{t}|base"][sc]["AP"] for t in T]
    rows = [["補正なしの mAP", ""] + [f(x, False) for x in base] + [f(mean(base), False)]]
    cs = CONDS + ([("R-main/bbox欄", "主の別の読み"), ("R-near/同じクラス", "参考の別の読み")] + [(f"K-perm/{k}", f"対照（種 {k}）") for k in range(5)] if extra else [])
    for c, k in cs:
        v = cond_values(c, sc)
        rows.append([c, k] + [f(x) for x in v] + [f(mean(v))])
    return md(["条件", "種類"] + T + ["4 本の平均"], rows)


def t_video(c="R-main"):
    return md(["動画"] + T + ["4 本の平均"], [[sc if sc != "all" else "全体"] + [f(diff(t, c, sc)) for t in T] + [f(mean([diff(t, c, sc) for t in T]))] for sc in ("09", "10", "all")])


def t_class(sc="all", c="R-main"):
    rows = []
    for n in ORDER:
        v = TAB["val"][n]
        d = [None if EV[f"{t}|{c}"][sc]["per_class"][n] is None else EV[f"{t}|{c}"][sc]["per_class"][n] - EV[f"{t}|base"][sc]["per_class"][n] for t in T]
        rows.append([n] + ([v["注釈"], f"{v['左']} / {v['右']} / {v['両手']}"] if sc == "all" else []) + [f(x) for x in d] + [f(None if None in d else mean(d))])
    return md(["クラス"] + (["val の注釈", "左 / 右 / 両手"] if sc == "all" else []) + T + ["平均"], rows)


def t_conf(t):
    b, a = CONF["towers"][t]["before"], CONF["towers"][t]["after"]
    k = [("correct", "正解"), ("confusion", "混同"), ("localization", "位置のずれ"), ("missed", "見落とし")]
    rows = [[n, b["classes"][n]["n_gt"]] + [f"{b['classes'][n][x]} → {a['classes'][n][x]}" for x, _ in k] for n in ORDER]
    rows.append(["計", sum(b["classes"][n]["n_gt"] for n in ORDER)] + [f"{b['totals'][x]} → {a['totals'][x]}" for x, _ in k])
    return md(["クラス", "注釈"] + [y for _, y in k], rows)


def t_partner(t):
    s = lambda p: "、".join(f"{n} {k}" for n, k in p[:3]) or "—"  # noqa: E731
    return md(["正解のクラス", "補正の前の相手（上位 3）", "補正の後の相手（上位 3）"],
              [[c, s(CONF["towers"][t]["before"]["partners"][c]), s(CONF["towers"][t]["after"]["partners"][c])] for c in G.FOCUS])


def t_ref():
    rows = []
    for h in ("H1", "H2", "H1+H2"):
        rows.append([h if "+" not in h else "2 本を合わせた", "、".join(G.HALVES[h]["eval"]) if h in G.HALVES else "10 本", f(EV[f"{h}|base"]["all"]["AP"], False),
                     f(diff(h, "R-main")), f(diff(h, "K-swap"))])
    return md(["塔", "評価した動画", "補正なしの mAP", "R-main の差", "K-swap の差"], rows)


def t_ref_video():
    r = sorted((v, h) for h in G.HALVES for v in G.HALVES[h]["eval"])
    return md(["動画", "塔", "補正なしの mAP", "R-main の差", "K-swap の差"],
              [[v, h, f(EV[f"{h}|base"][v]["AP"], False), f(diff(h, "R-main", v)), f(diff(h, "K-swap", v))] for v, h in r])


def t_table(tab):
    return md(["クラス", "注釈", "左", "右", "両手", "なし", "r(左)", "r(右)", "r(なし)"],
              [[n] + [tab[n][k] for k in ("注釈", "左", "右", "両手", "なし")] + [f"{tab[n][k]:.3f}" for k in ("r_左", "r_右", "r_なし")] for n in ORDER])


def t_match():
    rows = []
    for t in T:
        m = MATCH["towers"][t]
        rows.append([t, m["boxes"]] + [m["boxes_by_hand"][h] for h in ("左", "右", "両手", "なし")] + [f"{m['held_masks_without_box']} / {m['held_masks']}", IND[t]["changed_more_than_1e-12"]])
    return md(["検出塔", "bounding box の数", "左", "右", "両手", "なし", "相手が無かった正解", "score が変わった予測"], rows)


def t_match_class(t, key="boxes_by_top_class_and_hand"):
    m = MATCH["towers"][t]
    return md(["クラス（組の中で score が最大）", "左", "右", "両手", "なし", "把持の正解のうち相手なし（左 / 右 / 両手）"],
              [[n] + [m[key][n][h] for h in ("左", "右", "両手", "なし")]
               + [" / ".join(f"{m['held_by_class_side'][n][s]['相手なし']}/{m['held_by_class_side'][n][s]['mask']}" for s in G.SIDES)] for n in ORDER])


def t_guess():
    g = {"R-main": "0.0055 から 0.0086", "K-swap": "−0.042 から −0.033", "K-perm": "−0.022 から −0.015", "K-class": "0.034 から 0.036"}
    return md(["条件", "起票者の予測", "実測（4 本の最小と最大）", "4 本の平均"], [[c, e, f"{f(min(cond_values(c)))} から {f(max(cond_values(c)))}", f(mean(cond_values(c)))] for c, e in g.items()])


def t_crit():
    c = CR["R-main"]["conditions"]
    y = lambda b: "満たした" if b else "**満たさない**"  # noqa: E731
    a, b, d = c["1_mean_ge_0.006"], c["2_all_positive"], c["3_each_video_mean_positive"]
    return md(["条件", "値", "判定"], [["1. 4 本の差の平均が 0.006 以上", f"{a['value']:.7f}", y(a["ok"])],
                                  ["2. 4 本とも差が 0 より大きい", "、".join(f"{t} {f(b['value'][t])}" for t in T), y(b["ok"])],
                                  ["3. 動画 09 と 10 のそれぞれで平均が 0 より大きい", f"09 {f(d['value']['09'])}、10 {f(d['value']['10'])}", y(d["ok"])]])


def t_repro():
    return md(["塔", "補正なしの mAP", "記録", "小数第 4 位で一致", "前の契約の道具との差"],
              [[t, f"{REP[t]['AP']:.7f}", REP[t]["record"], REP[t]["equal_4dp"], "—" if REP[t]["abs_diff_old"] is None else REP[t]["abs_diff_old"]] for t in [*T, "H1", "H2", "H1+H2"]])


def t_mat():
    return md(["経路", "大きさ", "sha256（先頭 16）", "記録と一致"], [[f"`{r['path'].replace(str(G.ROOT) + '/', '')}`", r["bytes"], f"`{r['sha256'][:16]}`", "記録なし" if r["match"] is None else r["match"]] for r in MAT["materials"]])


GUESS = {"R-main": "0.0055 から 0.0086", "K-swap": "−0.042 から −0.033", "K-perm": "−0.022 から −0.015", "K-class": "0.034 から 0.036"}


def t_cond_guess():
    """条件の表に、起票者の予測の列を足したもの（RESULT 用）。"""
    L = t_cond().split("\n")
    out = [L[0] + " 起票者の予測 |", L[1] + "---|", L[2] + " |"]
    return "\n".join(out + [r + f" {GUESS.get(c, '')} |" for r, (c, _) in zip(L[3:], CONDS)])


def t_class_conf():
    """クラスごとの AP の差（4 本）と、D-now の混同の件数を並べたもの（RESULT 用）。"""
    a, b = t_class().split("\n"), t_conf("D-now").split("\n")
    out = [a[0] + b[0].split("|", 3)[3], a[1] + b[1].split("|", 3)[3]]
    for x, y in zip(a[2:], b[2:]):
        assert x.split("|")[1] == y.split("|")[1]
        out.append(x + y.split("|", 3)[3])
    return "\n".join([*out, "| 計 |" + " |" * (a[0].count("|") - 2) + b[-1].split("|", 3)[3]])


def t_ref_all():
    """参考の測定を、H1 と H2 を左右に並べて 1 つの表にしたもの（RESULT 用）。"""
    g = lambda h, sc: [f(EV[f"{h}|base"][sc]["AP"], False), f(diff(h, "R-main", sc)), f(diff(h, "K-swap", sc))]  # noqa: E731
    rows = [[a, *g("H1", a), b, *g("H2", b)] for a, b in zip(G.HALVES["H1"]["eval"], G.HALVES["H2"]["eval"])]
    rows += [["5 本", *g("H1", "all"), "5 本", *g("H2", "all")], ["H1 と H2 を合わせた 10 本", *g("H1+H2", "all"), "", "", "", ""]]
    h = ["補正なし", "R-main の差", "K-swap の差"]
    return md(["H1 の動画", *h, "H2 の動画", *h], rows)


def t_table2():
    """数え表と倍率を、2 クラスずつ 1 行に並べたもの（RESULT 用）。"""
    tab = TAB["train"]
    c = lambda n: [n, tab[n]["注釈"], " / ".join(str(tab[n][k]) for k in ("左", "右", "両手", "なし")), " / ".join(f"{tab[n][k]:.3f}" for k in ("r_左", "r_右", "r_なし"))] if n else [""] * 4  # noqa: E731
    o = [*ORDER, None]
    return md(["クラス", "注釈", "左 / 右 / 両手 / なし", "r（左 / 右 / なし）"] * 2, [c(x) + c(y) for x, y in zip(o[:8], o[8:])])


ORC = OR.load() if (OUT / "oracle/c_selection.json").exists() else None
AUDIT = (G.ROOT / "tasks" / G.TASK / "audit.md").read_text().split("\n")
TABLES = {"AUDIT": lambda: str(next(i for i, x in enumerate(AUDIT, 1) if x.startswith("## 7. 追加の測定"))), "cond_guess": t_cond_guess, "class_conf": t_class_conf, "ref_all": t_ref_all, "table2": t_table2, "o_summary": lambda: OR.t_summary(ORC), "o_a": lambda: OR.t_a(ORC, short=True), "o_teach": lambda: OR.t_teach(ORC),
          "o_44": lambda: OR.t_44(ORC), "o_b": lambda: OR.t_b2(ORC), "o_c": lambda: OR.t_c(ORC), "o_hand": lambda: OR.t_hand(ORC), "cond": t_cond, "video": lambda: t_video().rsplit("\n", 1)[0], "class": t_class, "conf": lambda: t_conf("D-now"), "partner": lambda: t_partner("D-now"), "ref": t_ref, "ref_video": t_ref_video,
          "table": lambda: t_table(TAB["train"]), "match": t_match, "guess": t_guess, "crit": t_crit, "SEND": lambda: (OUT / "send.md").read_text().strip()}


def report():
    L = ["# 正解の持つ手で検出のクラスの score を直したときの mAP の差（全部の表）", "",
         f"task_id: `{G.TASK}`。保存済みの予測と注釈だけを使う。GPU・学習・推論を使っていない。採否・解釈は書かない。4 本の検出塔を並べるだけで、塔の優劣を書かない。",
         "この表は `tools/make_report.py` が記録の json から作る。差は丸める前の値で計算し、小数第 4 位まで書く。val の mAP は Retractor（val に注釈なし）を除く 14 クラスの平均。",
         "当て方と強さ 0.25 は、起票者が同じ val の動画を使って選んだ（SPEC 2.3 節）。そのため、R-main の値は高めに出うる。", ""]

    def sec(t, *body):
        L.extend([f"## {t}", ""])
        for b in body:
            L.extend([b, ""])
    sec("1. 材料と再現", t_mat(), t_repro())
    sec("2. 基準（SPEC 5 章）", f"**{CR['R-main']['verdict']}**", t_crit(), "把持の正解の長方形に、mask を囲む長方形の代わりに注釈の `bbox` の欄（全部の mask で最大 1 画素違う）を使った版の判定: " + CR["R-main/bbox欄"]["verdict"]
        + f"（4 本の平均 {CR['R-main/bbox欄']['conditions']['1_mean_ge_0.006']['value']:.7f}）")
    sec("3. 条件ごとの mAP の差（val の 2 本の動画）", t_cond(extra=True), "動画 09 だけ", t_cond("09"), "動画 10 だけ（その動画に注釈の無いクラスは除く: " + "、".join(EV["D-now|base"]["10"]["missing"]) + "。動画 09 では " + "、".join(EV["D-now|base"]["09"]["missing"]) + "）", t_cond("10"))
    sec("4. R-main のクラスごとの AP の差", "全体", t_class(), "動画 09", t_class("09"), "動画 10", t_class("10"))
    sec("5. 数え表と倍率", "train の 10 本（val の評価に使う）。左・右・なしは 1 を足す前の数、倍率は足した後の割合から計算", t_table(TAB["train"]), "val の件数（倍率には使わない）",
        md(["クラス", "注釈", "左", "右", "両手", "なし"], [[n] + [TAB["val"][n][k] for k in ("注釈", "左", "右", "両手", "なし")] for n in ORDER]),
        *[x for h, v in TAB["halves"].items() for x in (f"参考の測定の {h}（数えた動画 {'、'.join(v['table_videos'])}、評価した動画 {'、'.join(v['eval_videos'])}）", t_table(v["table"]))])
    sec("6. 持つ手の対応づけ", t_match(), *[x for t in T for x in (f"{t}: bounding box の数（組の中で score が最大のクラスごと）", t_match_class(t))],
        *[x for t in T for x in (f"{t}: 上のうち、最大の score が 0.05 以上のもの", t_match_class(t, "boxes_by_top_class_and_hand_top_score_ge_0.05"))])
    sec("7. 混同の件数（score 0.05 以上、IoU 0.5。前の契約の読み 1）", *[x for t in T for x in (f"{t}（補正の前 → 後）", t_conf(t), t_partner(t))])
    sec("8. 参考の測定（train の動画。基準の判定に使わない）", t_ref(), t_ref_video())
    sec("9. 起票者の予測との違い", t_guess())
    for t, body in OR.sections(ORC) if ORC else []:
        sec(t, *body)
    (OUT / "REPORT.md").write_text("\n".join(L).rstrip() + "\n")


def result():
    src = OUT / "result_body.md"
    if not src.exists():
        return
    s = re.sub(r"\{\{(\w+)\}\}", lambda m: TABLES[m[1]](), src.read_text())
    (G.ROOT / "tasks" / G.TASK / "RESULT.md").write_text(s)
    print("RESULT.md", s.count("\n"), "行")


report()
result()
