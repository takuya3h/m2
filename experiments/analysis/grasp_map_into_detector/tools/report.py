"""REPORT.md の表を、記録の json から作る。本体の .venv。 report.py → REPORT.md（手で書く章は report_head.md があれば先頭に置く）"""
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402

CONDS = ["P4", "P4-sh", "P-hand", "P-merge", "G4", "G-tool"]
WHAT = {"P4": "予測の 4 種類", "P4-sh": "別のフレームの予測の 4 種類", "P-hand": "予測の手の 2 種類だけ", "P-merge": "予測の左右をまとめた 2 種類", "G4": "正解の 4 種類（両手を外す）", "G-tool": "正解の術具だけ、左右をまとめて 1 枚"}
out = []
W = out.append


def f(x, n=4, s=True):
    return "—" if x is None else (f"{x:+.{n}f}" if s else f"{x:.{n}f}")


def table(head, rows):
    W("| " + " | ".join(head) + " |")
    W("|" + "|".join("---" for _ in head) + "|")
    for r in rows:
        W("| " + " | ".join(str(x) for x in r) + " |")
    W("")


def j(p):
    q = C.O / p
    return C.load(q) if q.exists() else None


def maps():
    m = j("records/map_check.json")
    W("## 地図の検査\n")
    prev = m["previous_tower_iou_val"]
    table(["種類", "IoU（val）", "前の把持塔（val。両手の label を別の種類にした塔）", "IoU（train。把持塔が学習した動画）"],
          [[{"tool_L": "左手が持つ術具", "tool_R": "右手が持つ術具", "hand_L": "自分の左手", "hand_R": "自分の右手"}[k], f(m["parts"]["val"]["iou"][k], 3, False), prev[k], f(m["parts"]["train"]["iou"][k], 3, False)] for k in ("tool_L", "tool_R", "hand_L", "hand_R")])
    W("左右の向き（予測の地図 × 正解の mask の面積の和。大きい方が正しい側か）\n")
    table(["部分", "種類", "正解の左手と", "正解の右手と", "正しい側", "種類を入れ替えた写し"],
          [[p, k, f"{d['overlap_with_hand_L']:.0f}", f"{d['overlap_with_hand_R']:.0f}", "はい" if d["ok_hand"] else "いいえ", "正しい側" if v["control_swapped_ok"][k] else "逆を指す"] for p, v in m["parts"].items() for k, d in v["direction"].items()])
    s = j("records/shuffle.json")["seeds"]
    W("P4-sh の対応（元と同じフレームの数）: " + "、".join(f"seed {k} は train {v['train']['frames_mapped_to_itself']}・val {v['val']['frames_mapped_to_itself']}" for k, v in s.items()) + "\n")


def stage0():
    a, b, v, c = j("s0/s0a.json"), j("s0/s0b_select.json"), j("s0/s0b_val.json"), j("s0/s0c.json")
    W("## 段階 0\n")
    table(["0a（前の interface の重み、seed 42）", "6 クラスの差", "ほかの 8 クラス", "mAP", "目安", "届いたか"], [[{"P4": "新しい予測の地図", "G4": "両手を外した正解の地図"}[k], f(a[k]["six"]), f(a[k]["rest8"]), f(a[k]["AP"]), a[k]["threshold"], "はい" if a[k]["reached"] else "いいえ"] for k in ("P4", "G4")])
    u = b["eval"]["H1+H2"]
    n = {"lr": "左手と右手の両方を直す", "r": "右手だけを直す"}
    table(["0b（train の交差適合の予測、持つ手は把持の正解）", "6 クラスの差", "ほかの 8 クラス", "ほかの 9 クラス（Retractor を含む）", "mAP"], [[n[w], *(f(u[f"{w}/excl"][q]) for q in ("six", "rest8", "rest9", "AP"))] for w in n])
    W(f"選んだ当て方: **{n[b['chosen']]}**（{b['decision']['excl/rest8']['why']}）\n")
    table(["0b を val に当てる（持つ手は今の把持塔の予測）", "D-now", "D-42", "D-123", "D-456", "4 本の平均", "ほかの 8 クラス（4 本の平均）"], [[n[w] + ("（選んだ方）" if w == b["chosen"] else "（参考）"), *(f(v["towers"][t][w]["six"]) for t in v["towers"]), f(v["mean"][w]["six"]), f(v["mean"][w]["rest8"])] for w in n])
    W(f"読み: {v['label']}（{v['rule']}）\n")
    if c:
        r = c["val"]
        lab = {"all": "全部", "detector_correct": "検出塔が正しいもの", "detector_wrong": "検出塔が間違えたもの", "no_detector_box": "検出塔の bounding box が無いもの"}
        table(["0c（術具のクラスの正答率、val）", "件数", "把持塔の特徴", "検出塔の embedding（在るものだけ）", "教師を入れ替え"],
              [[lab.get(g, g), r["grasp"][g]["n"], f(r["grasp"][g]["acc"], 3, False), f(r["det"][g]["acc"], 3, False) + f"（{r['det'][g]['n']}）", f(r["shuffled"][g]["acc"], 3, False)] for g in r["grasp"]])
        W(f"読み: {c['label']}（{c['rule']}）。大きさと長さ（train の動画を 1 本ずつ外した正答率で選んだ）: {c['chosen']}\n")


def stage1():
    s = j("stage1/selection.json")
    if not s:
        return
    W("## 段階 1（予測の 4 種類、seed 42、2 epoch）\n")
    d = {"S1": "C5 だけ、5e-4", "S2": "C5 だけ、1.7e-4", "S3": "C3・C4・C5、5e-4"}
    table(["", "作り方", "epoch", "6 クラスの差", "ほかの 8 クラス", "mAP"], [[k, d[k], e["epoch"] + 1, f(e["six"]), f(e["rest8"]), f(e["AP"])] for k, r in s["runs"].items() for e in r["epochs"] if e["epoch"] >= 0])
    W("S1 との差: " + "、".join(f"{k} {f(x)}" for k, x in s["minus_S1"].items() if k != "S1") + f"。選んだもの: **{s['chosen']}**（{s['rule']}）。続ける条件（0.007 以上）: {'満たす' if s['G3']['pass'] else '満たさない'}（最大 {f(s['G3']['max'])}）\n")


def stage2():
    t = j("stage2/table.json")
    if not t:
        return
    R, M = t["runs"], t["mean"]
    W("## 段階 2（4 epoch、最後の epoch の値。検出塔だけとの差）\n")
    for q, n in (("six", "6 クラスの平均"), ("rest8", "ほかの 8 クラスの平均"), ("AP", "mAP"), ("AP50", "AP50"), ("five", "Gauze を除いた 5 クラスの平均")):
        W(f"### {n}（検出塔だけ {t['detector'][q]:.4f}）\n")
        table(["条件", "地図", "seed 42", "123", "456", "平均", "標準偏差"], [[c, WHAT[c], *(f(R[f"{c}_s{s}"][q]) if f"{c}_s{s}" in R else "—" for s in C.SEEDS), f(M[c][q]["mean"]), f(M[c][q]["sd"], 4, False)] for c in CONDS if c in M])
    W("### クラスごとの AP の差（seed の平均。G-tool は seed 42 だけ）\n")
    cs = [c for c in CONDS if c in M]
    order = C.SIX + [k for k in t["detector"]["per_class"] if k not in C.SIX]
    table(["クラス", "val の注釈", "検出塔だけ", *cs], [[k + ("（6 クラス）" if k in C.SIX else "（参考）" if k in ("Forceps", "Hook") else ""), t["val_annotations"].get(k, 0), f(t["detector"]["per_class"][k], 4, False), *(f(M[c]["per_class"][k]) for c in cs)] for k in order])
    W("### 動画ごと（6 クラスのうち、その動画に注釈が在るものの平均の差）と、把持の注釈が在り両手の label の無い 1,338 枚\n")
    table(["条件", "動画 09", "動画 10", "09 の mAP", "10 の mAP", "1,338 枚の 6 クラス"], [[c, f(M[c]["video09"]["six_present"]), f(M[c]["video10"]["six_present"]), f(M[c]["video09"]["AP"]), f(M[c]["video10"]["AP"]), f(M[c]["nob_six"])] for c in cs])
    n9, n10 = (next(iter(R.values()))[f"video{v}"]["six_n"] for v in ("09", "10"))
    W(f"6 クラスのうち注釈が在るもの: 動画 09 は {n9}、動画 10 は {n10}\n")
    W("### epoch ごとの 6 クラスの差（参考。使うのは最後の epoch）\n")
    table(["run", "1", "2", "3", "4"], [[n, *(f(e["six"]) for e in x["epochs"] if e["epoch"] >= 0)] for n, x in sorted(R.items())])
    J = j("stage2/judgement.json")
    if J:
        W("### 判定\n")
        table(["条件", "必要", "値", "seed ごと", "満たすか"], [[k, v["need"], f(v["diff"], 5), "、".join(f(x, 5) for x in v.get("by_seed", [])) or "—", "はい" if v["ok"] else "いいえ"] for k, v in J["conditions"].items()])
        W(f"成果: **{J['成果']}**。把持の効果と言ってよい: **{'はい' if J['把持の効果と言ってよい'] else 'いいえ'}**。左右の区別の効果: **{'はい' if J['左右の区別の効果'] else 'いいえ'}**\n")


def stage3():
    s = j("stage3/stack.json")
    if s:
        W("## 段階 3: 後から直す方法を重ねる（val。検出塔だけとの差）\n")
        rows = []
        for n, r in s["runs"].items():
            p = r.get("perm_minus_before")
            rows.append([n, *(f"{f(r['before_minus_detector'][q])} → {f(r['after_minus_detector'][q])}" for q in ("six", "rest8", "AP")), f(r["after_minus_stacked_detector"]["six"]), f(st.mean(p["six"])) if p else "—"])
        for n, r in s["summary"].items():
            if n != "detector":
                rows.append([f"**{n} の平均**", *(f"{f(r['before_minus_detector'][q])} → {f(r['after_minus_detector'][q])}" for q in ("six", "rest8", "AP")), f(r["after_minus_stacked_detector"]["six"]), f(r["perm_minus_before"]["six"]) if "perm_minus_before" in r else "—"])
        table(["予測", "6 クラス 前 → 後", "ほかの 8 クラス 前 → 後", "mAP 前 → 後", "重ねた検出塔だけとの 6 クラスの差", "無作為の持つ手にしたときの 6 クラスの変化"], rows)
    p = j("stage3/phase.json")
    if p and p["types"]["D2"]["mean"]["p4"] is not None:
        W("## 段階 3: 工程塔へ流す（参考。val の macro Jaccard）\n")
        table(["interface", "今の検出塔", "P4（9 本の平均）", "差", "P4 seed 42", "123", "456", "最後の 10 epoch の平均: 今", "P4", "差"],
              [[t, f(x["mean"]["now"], 4, False), f(x["mean"]["p4"], 4, False), f(x["mean"]["p4"] - x["mean"]["now"]), *(f(x["mean"]["p4_by_detector_seed"][str(s)], 4, False) for s in C.SEEDS), f(x["mean"]["now_last10"], 4, False), f(x["mean"]["p4_last10"], 4, False), f(x["mean"]["p4_last10"] - x["mean"]["now_last10"])] for t, x in p["types"].items()])
        ph = list(p["types"]["D2"]["per_phase"])
        table(["工程（Jaccard）", *(f"{t} {w}" for t in p["types"] for w in ("今", "P4", "差"))], [[k, *(y for t in p["types"] for v in [p["types"][t]["per_phase"][k]] for y in (f(v["now"], 4, False), f(v["p4"], 4, False), f(v["p4"] - v["now"])))] for k in ph])


if __name__ == "__main__":
    h = C.O / "report_head.md"
    W(h.read_text() if h.exists() else f"# {C.TASK}\n")
    for g in (maps, stage0, stage1, stage2, stage3):
        g()
    (C.O / "REPORT.md").write_text("\n".join(out))
    print((C.O / "REPORT.md").read_text()[:200], len(out))
