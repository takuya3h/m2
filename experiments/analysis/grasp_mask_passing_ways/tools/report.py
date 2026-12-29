"""表を記録から作る。本体の .venv、CPU。 report.py → REPORT.md と、RESULT.md に置く表 result_tables.md

数値はすべて s0/table.json・stage1/gate.json・stage2/table.json・judgement.json・records/ から読む。手で書かない。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect as K  # noqa: E402
import gmp_common as C  # noqa: E402

Q = [("six", "6 クラス"), ("rest8", "ほかの 8 クラス"), ("AP", "mAP"), ("AP50", "AP50")]
f4 = lambda x: "—" if x is None else f"{x:+.4f}"          # noqa: E731
f5 = lambda x: f"{x:+.5f}"          # noqa: E731
JP = {True: "**満たす**", False: "満たさない"}
B = K.B
SIXF = [*C.SIX, *[k for k in K.NAMES if k not in C.SIX]]


def rd(p):
    p = C.O / p
    return C.load(p) if p.exists() else None


def cond_table(conds, name=lambda c: c):
    """条件を行、seed 3 つと平均と標準偏差を列にした表を、指標ごとに。"""
    out = []
    base = {"six": B["six"], "rest8": B["rest8"], "AP": B["AP"], "AP50": K.ap50_base()}
    for q, jp in Q:
        out += [f"**{jp}の差**（検出塔だけ {base[q]:.4f}）", "", "| 条件 | seed 42 | 123 | 456 | 平均 | 標準偏差 |", "|---|---|---|---|---|---|"]
        for c, v in conds.items():
            s = {int(k): r for k, r in v["seeds"].items()}
            out.append(f"| {name(c)} | " + " | ".join(f4(s[k][q]) if k in s else "—" for k in C.SEEDS) + f" | {f4(v[q]['mean'])} | {'—' if v[q]['sd'] is None else format(v[q]['sd'], '.4f')} |")
        out.append("")
    return out


def class_table(cols, title):
    val = {}
    for a in C.load(C.ANN / "instances_val.json")["annotations"]:
        val[a["category_id"]] = val.get(a["category_id"], 0) + 1
    ids = {c["name"]: c["id"] for c in C.load(C.ANN / "instances_val.json")["categories"]}
    out = [f"**{title}**", "", "| クラス | val の注釈 | 検出塔だけ | " + " | ".join(cols) + " |", "|---|---|---|" + "---|" * len(cols)]
    for k in SIXF:
        out.append(f"| {k} | {val.get(ids[k], 0)} | {B['per_class'][k]:.4f} | " + " | ".join(f4(v[k]) for v in cols.values()) + " |")
    return out + ["", "上の 6 つが 6 クラス。Retractor は val に注釈が無い。", ""]


def stage0():
    c = rd("s0/table.json")["conditions"]
    return ["### 段階 0（学習なし。正解の mask で学習した今の形の interface に、val の mask を入れる）", "", *cond_table(c),
            "G→P は予測の mask、G→P-sh は別のフレームの予測の mask を入れた値。P4・P4-sh・G4 は前の契約の記録（P4 は予測、P4-sh は別のフレームの予測、G4 は正解の mask で学習し、同じ種類の mask で評価）。", ""]


def stage0_class():
    c = rd("s0/table.json")["conditions"]
    return class_table({k.replace("（前の契約）", ""): v["per_class"] for k, v in c.items()}, "段階 0: クラスごとの AP の差（seed の平均）")


def stage1():
    g = rd("stage1/gate.json")
    ref = g["G4_s42"]
    out = ["### 段階 1（seed 42。正解の mask で学習し、正解の mask で評価）", "", "| 条件 | epoch | 6 クラス | ほかの 8 クラス | mAP | AP50（最後だけ） |", "|---|---|---|---|---|---|"]
    r = C.old_run("G4_s42")
    for e in r["per_epoch_eval"][1:]:
        d = K.diff(e["per_class_coco_map"], e["mAP"])
        out.append(f"| 今の形の G4（前の契約） | {e['epoch'] + 1} | {f4(d['six'])} | {f4(d['rest8'])} | {f4(d['AP'])} | {f4(ref['AP50']) if e['epoch'] == 3 else ''} |")
    for x, v in g["runs"].items():
        for e in v["epochs"][1:]:
            out.append(f"| {x} | {e['epoch']} | {f4(e['six'])} | {f4(e['rest8'])} | {f4(e['AP'])} | {f4(v['AP50']) if e['epoch'] == 4 else ''} |")
    out += ["", f"進む線は、今の形の G4 の seed 42（{f5(ref['six'])}）+ 0.003 = {f5(g['threshold_six'])}。", "", "| 条件 | 6 クラス（最後の epoch） | G4 の seed 42 との差 | 0.003 以上か | ほかの 8 クラスの、G4 との差 | mAP の、G4 との差 |", "|---|---|---|---|---|---|"]
    for x, v in g["runs"].items():
        m = v["minus_G4_s42"]
        out.append(f"| {x} | {f5(v['six'])} | {f5(m['six'])} | {JP[v['reaches']]} | {f4(m['rest8'])} | {f4(m['AP'])} |")
    sw = [f"{x}: 左右を入れ替えた mask で 6 クラス {f4(v['with_G4swap']['six'])}・mAP {f4(v['with_G4swap']['AP'])}、すべて 0 の mask で {f4(v['with_zero']['six'])}・{f4(v['with_zero']['AP'])}" for x, v in g["runs"].items() if "with_G4swap" in v and "with_zero" in v]
    out += ["", "学習した重みに、ほかの mask を入れた値（検査）: " + "。".join(sw) + "。" if sw else "", ""]
    return out


def stage1_class():
    g = rd("stage1/gate.json")
    return class_table({"今の形の G4": g["G4_s42"]["per_class"], **{x: v["per_class"] for x, v in g["runs"].items()}, **{f"{x} − G4": v["minus_G4_s42"]["per_class"] for x, v in g["runs"].items()}}, "段階 1: クラスごとの AP の差（seed 42、最後の epoch）")


def stage2():
    t = rd("stage2/table.json")
    if t is None:
        return ["### 段階 2", "", "行っていない（段階 1 で、A も B も進む条件を満たさなかった）。", ""]
    c = t["conditions"]
    return ["### 段階 2（予測の mask で学習し、予測の mask で評価。4 epoch、最後の epoch）", "", *cond_table(c, lambda k: k + ("（前の契約）" if c[k].get("previous_contract") else "")), "sh は別のフレームの予測の mask。", ""]


def stage2_class():
    t = rd("stage2/table.json")
    return [] if t is None else class_table({k: v["per_class"] for k, v in t["conditions"].items()}, "段階 2: クラスごとの AP の差（seed の平均）")


def judgement():
    j = rd("judgement.json")
    out = ["| 名前 | 対象 | 値 | 結果 |", "|---|---|---|---|"]
    for x, v in j["上限が上がった"].items():
        out.append(f"| 上限が上がった | {x} | 6 クラス {f5(v['six'])}。今の形の G4 の seed 42 との差 {f5(v['minus_G4_s42'])}（条件 0.003 以上） | {JP[v['ok']]} |")
    three = lambda d: "、".join(f5(x) for x in d["by_seed"])          # noqa: E731
    for x in ("G→P", "A-P", "B-P"):
        v = j[x]
        if isinstance(v, str):
            out.append(f"| 成果が出た・今の形より良い | {x} | {v} | — |")
            continue
        a, b, c, n = (v[k] for k in ("1_検出塔だけより0.010以上", "2_別のフレームより0.003以上で3つとも正", "3_ほかの8クラス", "P4との差"))
        res = "**成果が出た**" if v["成果が出た"] else "届かない（満たさない条件: " + "、".join(v["満たさない条件"]) + "）"
        out.append(f"| 成果が出た | {x} | (1) 検出塔だけとの差 {f5(a['mean'])}（{three(a)}）。(2) 別のフレームとの差 {f5(b['mean'])}（{three(b)}）。(3) ほかの 8 クラス {f5(c['mean'])} | {res} |")
        out.append(f"| 今の形より良い | {x} | P4 との差 {f5(n['mean'])}（{three(n)}） | {JP[n['ok']]} |")
    return out + ["", "かっこの中は seed 42、123、456 の順。", ""]


def cost():
    out = ["### 作り、時間、GPU の記憶", "", "| 渡し方 | 層 | 正規化 | 活性化 | 足した parameter の数 |", "|---|---|---|---|---|"]
    n = {x: rd(f"records/unit_{x}.json")["n_params"] for x in "ABC"}
    out += [f"| 今の形 | 5 枚（うち 1 枚は常に 0）→ 1×1（bias なし、零初期化）→ C5 | なし | なし | {5 * 2048:,} |",
            f"| A | 4 枚 → 3×3（stride 2、幅 64、bias なし）を 2 層 → 1×1（bias なし、零初期化）→ C5 | なし | ReLU | {n['A']:,} |",
            f"| B | A と同じ 2 層 → 1×1（256、bias なし）+ 位置の符号 → token の列。decoder の 6 層それぞれに、query の LayerNorm と MultiheadAttention（256、8 head、出力の射影は零初期化） | 2 層にはなし。query に LayerNorm | ReLU | {n['B']:,} |",
            f"| C | 32 枚 → 1×1（bias なし、零初期化）→ C5 | なし | なし | {n['C']:,} |", ""]
    ck = rd("records/run_checks.json")
    if ck:
        out += ["| run | 始め（UTC） | 終わり（UTC） | epoch ごとの分（学習と val の採点） | GPU の記憶（確保の最大、予約の最大。MiB） |", "|---|---|---|---|---|"]
        for r, o in ck.items():
            m = dict(x.split("=") for x in o["gpu_memory"].split() if "=" in x)
            out.append(f"| {r} | {o['start'][:16]} | {o['end'][:16]} | {'、'.join(map(str, o['minutes_per_epoch_with_eval']))} | {int(m['gpu_max_memory_allocated_MiB']):,}、{int(m['reserved_MiB']):,} |")
        out.append("")
    return out


if __name__ == "__main__":
    parts = {"judgement": judgement(), "stage0": stage0(), "stage0_class": stage0_class(), "stage1": stage1(), "stage1_class": stage1_class(), "stage2": stage2(), "stage2_class": stage2_class(), "cost": cost()}
    head = ["# REPORT — 手と把持の mask を検出塔へ渡す方法を 3 つ足して比べる", "", f"task_id: {C.TASK}。この文書は `tools/report.py` が記録から作る。差はすべて「検出塔だけ」との差で、val（動画 09・10、1,515 枚）の値である。", "",
            "6 クラスは Syringe、Bipolar Forceps、Scalpel、Scissors、Raspatory、Gauze。同じ val の過去の結果を見て決められたので、値は高めに出うる。", "",
            "C の正解の mask は、術具の位置とクラスを含む。C-G の値から分かるのは「この渡し方でクラスの情報が検出塔へ伝わるか」までで、予測の mask で届く値の見込みではない。", "", "## 判定（SPEC 5 章）", ""]
    (C.O / "REPORT.md").write_text("\n".join([*head, *parts["judgement"], "## 実測", "", *[x for k, v in parts.items() if k != "judgement" for x in v]]).rstrip() + "\n")
    C.write_json(C.S / "logs/result_parts.json", parts)
    print((C.O / "REPORT.md").read_text())
