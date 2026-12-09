"""学習の長さの延長（契約の修正 2026-12-09。非公式 T-2026-12-09-dia-p2t-offline-test-andrew）。

    extend.py decide --type P2L [--selection selection.json] [--epochs 8] [--no-extend empty]
        4 epoch の run の選定の記録から引き金を判定し、型を延ばすかを <dest>/extend_decision.json に書く。
        引き金: 選んだ候補が学習前でなく、最後の epoch の val の overall mAP が選んだ候補と小数第四位までの丸めで同じ
        （select_epoch.trigger）。型のどれかの run が当たれば、その型の学ぶ腕の全部（全部の seed）を延ばす。
        学ぶ重みが動かない腕（--no-extend。P2L の空の腕）は延ばさない
    extend.py prefix --type P2L [--selection selection.json]
        延長の run の最初の 4 epoch（学習前を含む）の val が元の 4 epoch の run と一致するか、相方（_dup）が元と
        一致するかを <dest>/extend_prefix_check.json に書く（最初から回したことの記録。修正の (4)）
    extend.py --controls
        作り物の記録で、最後の epoch が最良なら延ばす、途中の epoch が最良・学習前が選ばれるなら延ばさない、を確かめる
        （<dest>/b_extend_controls.json）

延長の run の名前は C.run_name(型, 腕, seed, 8)（_ep8 が付く）。報告の主にする run は C.primary_name が
extend_decision.json から引く。4 epoch の run と、修正の前に採点した test の値は、動かさず消さずに残す。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
from select_epoch import choose, trigger  # noqa: E402

RULE = ("引き金: 選んだ候補が学習前でなく、最後の epoch の val の overall mAP が選んだ候補と小数第四位までの丸めで同じ run。"
        "型のどれかの run が当たれば、その型の学ぶ腕の全部（全部の seed）を延ばす。学ぶ重みが動かない腕は延ばさない")


def decide_type(recs: dict[str, dict], typ: str, epochs: int, no_extend: list[str]) -> dict:
    """recs: 4 epoch の run の選定の記録（run 名 → select_epoch.run_record の値）。"""
    runs = {}
    for a in C.ARMS:
        for s in C.SEEDS:
            n = C.run_name(typ, a, s)
            if n in recs:
                r = recs[n]
                last = max(r["candidates"], key=lambda c: c["epoch"])
                runs[n] = {"arm": a, "seed": s, "chosen_epoch": r["epoch"], "chosen_mAP": r["mAP"],
                           "last_epoch": last["epoch"], "last_mAP": last["mAP"], "trigger": trigger(r)}
    hit = sorted(n for n, v in runs.items() if v["trigger"])
    learn = [a for a in C.ARMS if a not in no_extend]
    ext = bool(hit)
    return {"extend": ext, "epochs": epochs if ext else C.EPOCHS, "arms_extended": learn if ext else [],
            "arms_not_extended": {a: "学ぶ重みが動かない腕（修正の (3)）" for a in no_extend},
            "triggered_runs": hit, "n_runs_judged": len(runs), "runs": runs}


def fake(vals: list[float]) -> dict:
    return choose([{"epoch": i - 1, "mAP": v} for i, v in enumerate(vals)])


def controls() -> dict:
    cases = {
        "last_best": ([0.7273, 0.7280, 0.7290, 0.7300, 0.7310], True),
        "mid_best": ([0.7273, 0.7280, 0.7310, 0.7300, 0.7290], False),
        "init_best": ([0.7273, 0.7270, 0.7268, 0.7265, 0.7260], False),
        "mid_best_last_ties_rounded": ([0.7273, 0.7280, 0.72871, 0.72869, 0.72866], True),
    }
    out = {}
    for k, (vals, want) in cases.items():
        got = trigger(fake(vals))
        out[k] = {"vals": vals, "chosen": fake(vals)["epoch"], "trigger": got, "expected": want, "ok": got == want}
    # 型の判定: 一本でも当たれば延ばし、どれも当たらなければ延ばさない
    def recs(vals_by_arm):
        return {C.run_name("P2L", a, s): fake(v) for a, v in vals_by_arm.items() for s in C.SEEDS}
    none = recs({"empty": cases["init_best"][0], "pred_noCF": cases["mid_best"][0], "shuffle": cases["init_best"][0]})
    one = dict(none)
    one[C.run_name("P2L", "pred_noCF", 123)] = fake(cases["last_best"][0])
    d0, d1 = decide_type(none, "P2L", 8, ["empty"]), decide_type(one, "P2L", 8, ["empty"])
    out["type_none_triggered"] = {"extend": d0["extend"], "ok": d0["extend"] is False and d0["epochs"] == 4}
    out["type_one_triggered"] = {"extend": d1["extend"], "arms_extended": d1["arms_extended"],
                                 "ok": d1["extend"] is True and d1["epochs"] == 8 and "empty" not in d1["arms_extended"]}
    out["pass"] = all(v["ok"] for v in out.values() if isinstance(v, dict))
    return out


def prefix_check(sel: dict, typ: str, epochs: int) -> dict:
    rows = {}
    for n, r in sel["runs"].items():
        if not n.startswith(f"dia_{typ}_") or not (n.endswith(f"_ep{epochs}") or n.endswith(f"_ep{epochs}_dup")):
            continue
        base = n.split(f"_ep{epochs}")[0]
        ref = sel["runs"].get(n[:-4]) if n.endswith("_dup") else sel["runs"].get(base)
        if ref is None:
            rows[n] = {"reference": None, "ok": None}
            continue
        k = len(ref["candidates"]) if not n.endswith("_dup") else len(r["candidates"])
        a = [c["mAP"] for c in r["candidates"][:k]]
        b = [c["mAP"] for c in ref["candidates"][:k]]
        rows[n] = {"reference": ref["run"], "epochs_compared": [c["epoch"] for c in r["candidates"][:k]],
                   "equal": a == b, "max_abs_diff": max(abs(x - y) for x, y in zip(a, b)),
                   "equal_rounded": [round(x, C.ROUND) for x in a] == [round(y, C.ROUND) for y in b], "ok": a == b}
    return {"rows": rows, "all_equal": all(v["ok"] for v in rows.values()), "n": len(rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", choices=("decide", "prefix"))
    ap.add_argument("--type", default="P2L")
    ap.add_argument("--selection", default=str(C.DEST / "selection.json"))
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--no-extend", action="append", default=None)
    ap.add_argument("--controls", action="store_true")
    a = ap.parse_args()
    if a.controls:
        out = controls()
        C.write_json(C.DEST / "b_extend_controls.json", out)
        print({k: v["ok"] if isinstance(v, dict) else v for k, v in out.items()})
        return
    sel = C.read_json(a.selection)
    if a.cmd == "decide":
        recs = {n: r for n, r in sel["runs"].items() if r["epochs"] == C.EPOCHS}
        no_ext = [x for x in a.no_extend if x != "none"] if a.no_extend is not None else ["empty"]
        d = decide_type(recs, a.type, a.epochs, no_ext)
        p = C.DEST / "extend_decision.json"
        rec = C.read_json(p) if p.exists() else {"task_id": C.TASK_ID, "rule": RULE, "types": {}}
        rec["types"][a.type] = {**d, "selection": C.committed_and_pushed(a.selection)}
        C.write_json(p, rec)
        print(a.type, "extend", d["extend"], "epochs", d["epochs"], "triggered", d["triggered_runs"], "judged", d["n_runs_judged"])
    else:
        out = prefix_check(sel, a.type, a.epochs)
        C.write_json(C.DEST / "extend_prefix_check.json", out)
        print("all_equal", out["all_equal"], "n", out["n"])


if __name__ == "__main__":
    main()
