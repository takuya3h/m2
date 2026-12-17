"""interface の学習率の水準の選定（契約の修正 2、2026-12-09。非公式 T-2026-12-09-dia-p2t-offline-test-andrew）。

    lr_select.py decide --type P2L [--selection selection.json]
        腕ごとに seed 42 の水準（1/3、1、3、10、30。端が採られたら外側の 1/10 か 100 を一度だけ足す）を比べ、
        <dest>/lr_selection.json に書く。水準の値は、その水準の 8 epoch の run の候補（学習前と各 epoch の終わり）の
        val の overall mAP の最良（選定の記録の mAP）。発散した水準は学習前の値（同じ腕と seed の 1 倍の run の epoch -1）。
        最も高い水準を採り、同点（小数第四位までの丸めが同じ）は 1 倍に近い方（|log 倍率| が小さい方）。
        1 倍からの距離も同じ同点（1/3 と 3 など）は決めない（ambiguous。利用者に諮る）。
        腕の状態: incomplete（seed 42 の水準が揃っていない）、add_outer（端が採られ、外側を足す）、ambiguous、chosen
    lr_select.py next --type P2L
        lr_selection.json から、次に回す run（外側の水準、採った水準の seed 123・456）を一覧で出す
    lr_select.py check-lr --plan plan.json
        計画の各 run の記録（work/config.yaml の film_lr）が計画の水準の値（common.LR_VALUE）と一致するかを
        <dest>/lr_check.json に書く
    lr_select.py --controls
        作り物で、端が最良なら外側を足す、同点は 1 倍に近い方、1 倍からの距離も同じ同点は決めない、足した外側が採られたら印、
        発散は学習前の値、計画と違う学習率の記録は一致しない、を確かめる（<dest>/b_lr_controls.json）
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

ARMS = {"P2L": ["pred_noCF", "pred_CF", "shuffle", "empty"], "P1": ["empty", "pred_noCF", "shuffle"]}
SEED = 42
RULE = ("水準の値 = その水準の 8 epoch の run（seed 42）の候補（学習前と各 epoch の終わり）の val の overall mAP の最良。"
        "最も高い水準を採る。同点（小数第四位までの丸め）は 1 倍に近い方（|log 倍率|）。端（1/3、30）が採られたら外側（1/10、100）を"
        "一度だけ足して選び直す。発散した水準は学習前の値")


def dist(level: str) -> float:
    return abs(math.log(C.LR_MULT[level]))


def choose(values: dict[str, float], ndigits: int = C.ROUND) -> dict:
    """values: 水準 → 値。最良（丸め）を採り、同点は 1 倍に近い方。距離も同じ同点は ambiguous。"""
    best = max(round(v, ndigits) for v in values.values())
    top = [k for k, v in values.items() if round(v, ndigits) == best]
    dmin = min(dist(k) for k in top)
    near = sorted(k for k in top if math.isclose(dist(k), dmin))
    return {"chosen": near[0] if len(near) == 1 else None, "tied": sorted(top), "ambiguous": len(near) > 1,
            "best_rounded": best}


def decide_arm(vals: dict[str, float | None], init: float | None, div: set[str]) -> dict:
    """vals: 水準 → seed 42 の値（無い水準は含めない。発散は div に入れ、値は init で埋める）。"""
    present = {k: (init if k in div else v) for k, v in vals.items()}
    missing = [k for k in C.LR_MAIN if k not in present]
    out = {"values_seed42": present, "diverged": sorted(div), "missing": missing}
    if missing or any(v is None for v in present.values()):
        return {**out, "status": "incomplete"}
    main = {k: present[k] for k in C.LR_MAIN}
    c = choose(main)
    out["first_choice"] = c
    if c["ambiguous"]:
        return {**out, "status": "ambiguous"}
    outer = C.LR_OUTER.get(c["chosen"])
    if outer and outer not in present:
        return {**out, "status": "add_outer", "add": outer}
    added = [k for k in present if k not in C.LR_MAIN]
    c2 = choose(present) if added else c
    if c2["ambiguous"]:
        return {**out, "status": "ambiguous", "second_choice": c2}
    return {**out, "status": "chosen", "chosen": c2["chosen"], "outer_added": added,
            "outer_chosen": c2["chosen"] in added, "second_choice": c2 if added else None}


def gather(sel: dict, typ: str, arm: str) -> tuple[dict, float | None, set]:
    vals, div = {}, set()
    x1 = sel.get(C.run_name(typ, arm, SEED, C.LR_EPOCHS, "x1"))
    init = next((c["mAP"] for c in x1["candidates"] if c["epoch"] == -1), None) if x1 and x1.get("candidates") else None
    for lv in C.LR_MULT:
        r = sel.get(C.run_name(typ, arm, SEED, C.LR_EPOCHS, lv))
        if r is None:
            continue
        if r.get("diverged"):
            div.add(lv)
            vals[lv] = None
        else:
            vals[lv] = r["mAP"]
    return vals, init, div


def decide(sel: dict, typ: str) -> dict:
    arms = {}
    for arm in ARMS[typ]:
        vals, init, div = gather(sel, typ, arm)
        d = decide_arm(vals, init, div)
        if d["status"] == "chosen":
            runs = [C.run_name(typ, arm, s, C.LR_EPOCHS, d["chosen"]) for s in C.SEEDS]
            d["chosen_runs"] = runs
            d["need_seeds"] = [s for s, n in zip(C.SEEDS, runs) if n not in sel]
            d["mark_last_epoch"] = {n: (sel[n].get("trigger"), sel[n]["epoch"] == max(c["epoch"] for c in sel[n]["candidates"]))
                                    for n in runs if n in sel and sel[n].get("candidates")}
            d["epoch_chosen"] = {n: sel[n]["epoch"] for n in runs if n in sel}
        else:
            d["chosen"] = None
        arms[arm] = d
    return {"arms": arms}


def next_runs(dec: dict, typ: str) -> list[dict]:
    out = []
    for arm, d in dec["arms"].items():
        if d["status"] == "add_outer":
            out.append({"type": typ, "arm": arm, "seed": SEED, "lr": d["add"], "why": "端が採られたので外側を足す（修正 2 の (4)）"})
        elif d["status"] == "chosen" and d["chosen"] != "x1":
            for s in d["need_seeds"]:
                out.append({"type": typ, "arm": arm, "seed": s, "lr": d["chosen"], "why": "採った水準の残りの seed（修正 2 の (5)）"})
    return out


def read_film_lr(run_dir: Path) -> str | None:
    p = run_dir / "work/config.yaml"
    if not p.exists():
        return None
    m = re.search(r"^film_lr:\s*(\S+)\s*$", p.read_text(), re.M)
    return m[1] if m else None


def check_lr(plan: dict, store: Path, reader=read_film_lr) -> dict:
    rows = {}
    for r in plan["runs"]:
        lv = r.get("lr", "x1")
        got = reader(store / "runs" / r["run"])
        want = C.LR_VALUE[lv]
        rows[r["run"]] = {"lr": lv, "planned": want, "recorded": got,
                          "ok": got is not None and float(got) == float(want)}
    return {"rows": rows, "all_ok": all(v["ok"] for v in rows.values()), "n": len(rows)}


def controls() -> dict:
    def sel_from(vals: dict, typ="P2L", arm="pred_noCF", diverged=()):
        sel = {}
        for lv, v in vals.items():
            n = C.run_name(typ, arm, SEED, C.LR_EPOCHS, lv)
            if lv in diverged:
                sel[n] = {"run": n, "diverged": True, "candidates": []}
            else:
                sel[n] = {"run": n, "mAP": v, "epoch": 3, "trigger": False,
                          "candidates": [{"epoch": -1, "mAP": 0.72734}, {"epoch": 3, "mAP": v}]}
        return sel

    def arm(vals, diverged=()):
        return decide(sel_from(vals, diverged=diverged), "P2L")["arms"]["pred_noCF"]
    base = {"d3": 0.7290, "x1": 0.7300, "x3": 0.7305, "x10": 0.7302, "x30": 0.7295}
    cases = {}
    d = arm({**base, "x30": 0.7320})
    cases["edge_high_adds_outer"] = {"got": (d["status"], d.get("add")), "ok": d["status"] == "add_outer" and d["add"] == "x100"}
    d = arm({**base, "d3": 0.7320})
    cases["edge_low_adds_outer"] = {"got": (d["status"], d.get("add")), "ok": d["status"] == "add_outer" and d["add"] == "d10"}
    d = arm({**base, "x3": 0.73052, "x10": 0.73048})
    cases["tie_goes_nearer_x1"] = {"got": (d["status"], d.get("chosen")), "ok": d["status"] == "chosen" and d["chosen"] == "x3"}
    d = arm({**base, "x1": 0.73051, "x3": 0.73049})
    cases["tie_with_x1_keeps_x1"] = {"got": (d["status"], d.get("chosen")), "ok": d["status"] == "chosen" and d["chosen"] == "x1"}
    d = arm({**base, "d3": 0.7310, "x3": 0.73104})
    cases["equidistant_tie_is_ambiguous"] = {"got": d["status"], "ok": d["status"] == "ambiguous"}
    d = arm({**base, "x30": 0.7320, "x100": 0.7330})
    cases["outer_chosen_marked"] = {"got": (d["status"], d.get("chosen"), d.get("outer_chosen")),
                                    "ok": d["status"] == "chosen" and d["chosen"] == "x100" and d["outer_chosen"] is True}
    d = arm({**base, "x30": 0.7320, "x100": 0.7310})
    cases["outer_not_chosen_no_second_add"] = {"got": (d["status"], d.get("chosen"), d.get("outer_chosen")),
                                               "ok": d["status"] == "chosen" and d["chosen"] == "x30" and d["outer_chosen"] is False}
    d = arm({**base, "x30": 0.0}, diverged=("x30",))
    cases["diverged_takes_init"] = {"got": (d["status"], d["values_seed42"]["x30"], d.get("chosen")),
                                    "ok": d["values_seed42"]["x30"] == 0.72734 and d["chosen"] == "x3" and d["diverged"] == ["x30"]}
    d = arm({k: v for k, v in base.items() if k != "x10"})
    cases["missing_level_incomplete"] = {"got": (d["status"], d["missing"]), "ok": d["status"] == "incomplete" and d["missing"] == ["x10"]}
    plan = {"runs": [{"run": "a", "lr": "x3"}, {"run": "b", "lr": "x1"}, {"run": "c", "lr": "d3"}]}
    rec = {"a": "0.0015", "b": "0.0005", "c": "0.00016666666666666666"}
    good = check_lr(plan, Path("/nonexistent"), reader=lambda d: rec[d.name])
    bad = check_lr(plan, Path("/nonexistent"), reader=lambda d: {**rec, "a": "0.005"}[d.name])
    cases["lr_record_matches_plan"] = {"got": good["all_ok"], "ok": good["all_ok"] is True}
    cases["lr_record_differs_fails"] = {"got": (bad["all_ok"], bad["rows"]["a"]["ok"]), "ok": bad["all_ok"] is False and not bad["rows"]["a"]["ok"]}
    cases["pass"] = all(v["ok"] for v in cases.values())
    return cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", choices=("decide", "next", "check-lr"))
    ap.add_argument("--type", default="P2L")
    ap.add_argument("--selection", default=str(C.DEST / "selection.json"))
    ap.add_argument("--plan", default=str(C.DEST / "plan.json"))
    ap.add_argument("--store", default=str(C.STORE))
    ap.add_argument("--controls", action="store_true")
    a = ap.parse_args()
    if a.controls:
        out = controls()
        C.write_json(C.DEST / "b_lr_controls.json", out)
        print({k: v["ok"] if isinstance(v, dict) else v for k, v in out.items()})
        return
    if a.cmd == "check-lr":
        out = check_lr(C.read_json(a.plan), Path(a.store))
        C.write_json(C.DEST / "lr_check.json", out)
        print("all_ok", out["all_ok"], "n", out["n"], [n for n, v in out["rows"].items() if not v["ok"]])
        return
    p = C.DEST / "lr_selection.json"
    if a.cmd == "decide":
        sel = C.read_json(a.selection)["runs"]
        d = decide(sel, a.type)
        rec = C.read_json(p) if p.exists() else {"task_id": C.TASK_ID, "rule": RULE, "levels": C.LR_VALUE, "types": {}}
        rec["types"][a.type] = {**d, "selection": C.committed_and_pushed(a.selection)}
        C.write_json(p, rec)
        for arm, v in d["arms"].items():
            print(a.type, arm, v["status"], v.get("chosen") or v.get("add") or v.get("missing"),
                  {k: (None if x is None else round(x, 4)) for k, x in v["values_seed42"].items()})
        return
    if a.cmd == "next":
        for r in next_runs(C.read_json(p)["types"][a.type], a.type):
            print(r)


if __name__ == "__main__":
    main()
