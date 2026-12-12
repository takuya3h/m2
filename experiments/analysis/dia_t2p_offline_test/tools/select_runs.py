"""学習率の水準と epoch の選定、計画と完了の照合（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC §2.6・完了判定 e・l）。GPU を使わない。

規則（SPEC §2.6）:
- 構成ごとに seed 42 で五水準（1/3・1・3・10・30 倍）を回し、val の主指標が最良の水準を採る。採った水準で seed 123・456 を回す
- 端（1/3 か 30）が採られたら、外側に一水準（1/10 か 100）を seed 42 で足して選び直す。足すのは一度だけ。足した水準が採られたら印
- 同点は小数第四位までの丸めが同じ場合。水準の同点は一倍に近い方（倍率の対数の絶対値が小さい方。1/3 と 3 が同点ならさらに小さい倍率）
- epoch は各 run の中で選ぶ（学習前を含む候補、同点は早い方）。最良の epoch が最後の一割（切り上げ、L = 50 で 46〜50）なら印
- 入力が零で勾配が届かない型（D1-L1・D1-L2 の concat と D3-L2 のトークン 0 個）の W1 の空の腕は、seed ごとに 1 倍の一本だけを回し、
  学んでも値が変わらないこと（全 epoch の val が出発点と同じ、学ぶ重みの hash が変わらない）を示して残りの水準を省く（SPEC §2.5）

    tower  [--write]     確定の塔の水準・epoch の選定。--write で tower_selection.json（交差適合用の塔の結果も含む）
    arms   [--write]     腕の計画（次に回す run）か、全部そろえば arm_selection.json
    plan   [--write]     腕の計画（構成・水準・seed の一覧と規則）。--write で plan_arms.json（回す前に置く。SPEC Task F）
    plan-check [--drop-one]  計画と完了の差（完了判定 l）。--drop-one は完了の記録を一件外した写しで差が一件になることを示す
    rule-control         端が最良になる作り物の記録で外側を足す判定が出ること（完了判定 e の空振りでないこと）
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import dt_common as D
import yaml

NOGRAD_W1_EMPTY = {("D1-L1", "W1", "empty"), ("D1-L2", "W1", "empty"), ("D3-L2", "W1", "empty")}


def same(a, b):
    return abs(a - b) < 1e-9


def tag(m):
    return D.mult_tag(m)


def collect(runs_dir=None):
    """完了した run（metrics.json がある）の一覧。smoke と名前に印のあるものは除く。"""
    runs_dir = Path(runs_dir or D.O / "runs/phase1")
    out = []
    for ed in sorted(runs_dir.glob("dt_*")):
        if "_smoke" in ed.name or "_ctl" in ed.name or not (ed / "metrics.json").exists():
            continue
        cfg = yaml.safe_load((ed / "config.yaml").read_text())
        met = json.loads((ed / "metrics.json").read_text())
        if "phase_jaccard" not in met:  # 実行中か途中で落ちた run（ExperimentManager は始めに空の metrics.json を置く）
            continue
        if cfg.get("group") == "tower":
            key = ("tower", cfg.get("half") or "final")
        else:
            key = ("arm", cfg["type"], cfg["scope"], cfg["arm"])
        out.append({"key": key, "mult": float(cfg["mult"]), "seed": int(cfg["seed"]), "val": met["phase_jaccard"],
                    "best_epoch": met["best_epoch"], "last_tenth": met["best_in_last_tenth"], "ckpt": met["ckpt"],
                    "exp_dir": str(ed), "all_epochs_equal_start": met.get("all_epochs_equal_start"),
                    "inside_changed": met.get("inside_changed"), "init_val": met.get("init_val_macro_jaccard"),
                    "init_diff": met.get("init_max_abs_logit_diff_vs_tower"), "outside_unchanged": met.get("outside_unchanged")})
    seen = {}
    for r in out:
        k = (r["key"], tag(r["mult"]), r["seed"])
        if k in seen:
            raise SystemExit(f"同じ run が二つある: {seen[k]} と {r['exp_dir']}")
        seen[k] = r["exp_dir"]
    return out


def choose_level(vals: dict):
    """{倍率: val} から採る倍率。丸めた値の最大、同点は |log m| の小さい方、さらに同点は小さい倍率。"""
    best = max(round(v, 4) for v in vals.values())
    cands = [m for m, v in vals.items() if round(v, 4) == best]
    return sorted(cands, key=lambda m: (abs(math.log(m)), m))[0]


def level_decision(vals: dict):
    """seed 42 の値から (採る倍率 or None, 次に足す倍率の一覧, 印)。"""
    missing = [m for m in D.MULTS if not any(same(m, x) for x in vals)]
    if missing:
        return None, missing, {}
    base = {m: v for m, v in vals.items() if any(same(m, x) for x in D.MULTS)}
    first = choose_level(base)
    edge = next((e for e in D.EXTRA if same(first, e)), None)
    if edge is None:
        return first, [], {"edge": False}
    extra = D.EXTRA[edge]
    if not any(same(extra, x) for x in vals):
        return None, [extra], {"edge": True, "edge_level": first}
    final = choose_level({**base, extra: next(v for m, v in vals.items() if same(m, extra))})
    return final, [], {"edge": True, "edge_level": first, "extra_level": extra, "extra_chosen": same(final, extra)}


def summarize(runs, key, nograd=False):
    rs = [r for r in runs if r["key"] == key]
    s42 = {r["mult"]: r["val"] for r in rs if r["seed"] == 42}
    if nograd:
        # seed 42 を含む三つの seed の 1 倍は下の seed の段で計画に入る
        chosen, todo, marks = 1.0, [], {"nograd_w1_empty": True, "skipped_levels": [tag(m) for m in D.MULTS if m != 1.0]}
    else:
        chosen, todo, marks = level_decision(s42)
    plan = [{"key": key, "mult": m, "seed": 42} for m in todo]
    seeds = {}
    if chosen is not None:
        for sd in D.SEEDS:
            r = next((r for r in rs if r["seed"] == sd and same(r["mult"], chosen)), None)
            if r is None:
                plan.append({"key": key, "mult": chosen, "seed": sd})
            else:
                seeds[str(sd)] = {"val": r["val"], "best_epoch": r["best_epoch"], "last_tenth": r["last_tenth"],
                                  "ckpt": r["ckpt"], "exp_dir": r["exp_dir"], "all_epochs_equal_start": r["all_epochs_equal_start"],
                                  "init_val": r["init_val"], "init_diff": r["init_diff"], "inside_changed": r["inside_changed"],
                                  "outside_unchanged": r["outside_unchanged"]}
    done = chosen is not None and len(seeds) == len(D.SEEDS)
    return {"key": list(key), "levels_seed42": {tag(m): v for m, v in sorted(s42.items())}, "chosen_mult": chosen,
            "chosen_tag": None if chosen is None else tag(chosen), "marks": marks, "seeds": seeds, "done": done,
            "todo": [{"key": list(p["key"]), "mult": p["mult"], "seed": p["seed"]} for p in plan],
            "n_runs": len(rs)}


def arm_keys():
    import arm_train as A
    return [("arm", t, w, arm) for t in A.TYPES for w in A.SCOPES for arm in A.ARMS]


def cmd_tower(a):
    runs = collect()
    fin = summarize(runs, ("tower", "final"))
    res = {"task_id": D.TASK_ID, "final": fin, "halves": {}}
    if fin["chosen_mult"] is not None:
        for h in ("H1", "H2"):
            rs = [r for r in runs if r["key"] == ("tower", h)]
            seeds, todo = {}, []
            for sd in D.SEEDS:
                r = next((r for r in rs if r["seed"] == sd and same(r["mult"], fin["chosen_mult"])), None)
                if r is None:
                    todo.append({"key": ["tower", h], "mult": fin["chosen_mult"], "seed": sd})
                else:
                    seeds[str(sd)] = {"val": r["val"], "best_epoch": r["best_epoch"], "last_tenth": r["last_tenth"],
                                      "ckpt": r["ckpt"], "exp_dir": r["exp_dir"]}
            res["halves"][h] = {"mult": fin["chosen_mult"], "seeds": seeds, "todo": todo, "done": not todo}
    todo = fin["todo"] + [t for h in res["halves"].values() for t in h["todo"]]
    print(json.dumps({"todo": todo, "chosen": fin["chosen_tag"], "levels": fin["levels_seed42"], "marks": fin["marks"]},
                     ensure_ascii=False))
    if a.write:
        if todo:
            raise SystemExit("未完了の run があるので書かない")
        res["git_head_at_write"] = D.git_head()
        D.write_json(D.ANALYSIS / "tower_selection.json", res)
        print("wrote tower_selection.json")


def cmd_arms(a):
    runs = collect()
    rows = [summarize(runs, k, nograd=(k[1:] in NOGRAD_W1_EMPTY)) for k in arm_keys()]
    todo = [t for r in rows for t in r["todo"]]
    n_done = sum(r["done"] for r in rows)
    print(json.dumps({"configs": len(rows), "done": n_done, "todo": len(todo)}, ensure_ascii=False))
    if a.todo_out:
        D.write_json(a.todo_out, todo)
    if a.write:
        if todo:
            raise SystemExit("未完了の run があるので書かない")
        bad = [r["key"] for r in rows if r["marks"].get("nograd_w1_empty") and
               not all(s["all_epochs_equal_start"] and not s["inside_changed"] for s in r["seeds"].values())]
        if bad:
            raise SystemExit(f"勾配が届かないはずの空の腕で値か重みが変わった: {bad}（残りの水準を回す）")
        res = {"task_id": D.TASK_ID, "configs": rows, "git_head_at_write": D.git_head()}
        D.write_json(D.ANALYSIS / "arm_selection.json", res)
        print("wrote arm_selection.json")


def planned_runs(plan, rows_by_key):
    """計画が求める run の集合 {(構成, 水準, seed)}。端の構成は arm_selection の印から外側の一水準を足す。"""
    want = set()
    for c in plan["configs"]:
        key = (c["type"], c["scope"], c["arm"])
        if c["nograd_w1_empty"]:
            want |= {(key, "1", sd) for sd in plan["seeds"]}
            continue
        want |= {(key, lv, 42) for lv in plan["levels"]}
        r = rows_by_key.get(key)
        if r is None or r["chosen_tag"] is None:
            want.add((key, "UNDECIDED", 0))
            continue
        if r["marks"].get("extra_level") is not None:
            want.add((key, tag(r["marks"]["extra_level"]), 42))
        want |= {(key, r["chosen_tag"], sd) for sd in plan["seeds"]}
    return want


def cmd_plan(a):
    import arm_train as A
    configs = [{"type": t, "scope": w, "arm": arm, "nograd_w1_empty": (t, w, arm) in NOGRAD_W1_EMPTY}
               for t in A.TYPES for w in A.SCOPES for arm in A.ARMS]
    n_min = sum(len(D.SEEDS) if c["nograd_w1_empty"] else len(D.MULTS) + len(D.SEEDS) - 1 for c in configs)
    plan = {"task_id": D.TASK_ID, "types": list(A.TYPES), "scopes": list(A.SCOPES), "arms": list(A.ARMS),
            "configs": configs, "n_configs": len(configs), "levels": [tag(m) for m in D.MULTS],
            "extra_rule": {tag(k): tag(v) for k, v in D.EXTRA.items()}, "seeds": list(D.SEEDS), "epochs": D.L,
            "rule": "構成ごとに seed 42 で五水準、val の macro Jaccard（小数第四位）が最良の水準を採り、その水準で seed 123・456。"
                    "端（1/3 か 30）が採られたら外側の一水準（1/10 か 100）を seed 42 で一度だけ足して選び直す。"
                    "入力が零で勾配が届かない W1 の空の腕（nograd_w1_empty）は seed ごとに 1 倍の一本だけ（SPEC §2.5）",
            "n_runs_min": n_min, "n_runs_max": n_min + sum(not c["nograd_w1_empty"] for c in configs),
            "omitted": [], "tower_selection_commit": "0c06eea1"}
    print(json.dumps({k: plan[k] for k in ("n_configs", "levels", "seeds", "n_runs_min", "n_runs_max")}, ensure_ascii=False))
    if a.write:
        plan["git_head_at_write"] = D.git_head()
        D.write_json(D.ANALYSIS / "plan_arms.json", plan)
        print("wrote plan_arms.json")


def cmd_plan_check(a):
    plan = D.read_json(D.ANALYSIS / "plan_arms.json")
    sel = D.read_json(D.ANALYSIS / "arm_selection.json")
    rows = {tuple(r["key"][1:]): r for r in sel["configs"]}
    want = planned_runs(plan, rows)
    runs = [r for r in collect() if r["key"][0] == "arm"]
    done = {(r["key"][1:], tag(r["mult"]), r["seed"]) for r in runs}
    if a.drop_one:
        done = set(sorted(done)[1:])
    miss, extra = sorted(want - done), sorted(done - want)
    out = {"planned": len(want), "done": len(done), "missing": [list(map(str, m)) for m in miss],
           "not_in_plan": [list(map(str, m)) for m in extra], "omitted": plan["omitted"],
           "configs_planned": len(plan["configs"]), "configs_selected": len(rows), "empty_diff": not miss and not extra}
    print(json.dumps({k: (v if not isinstance(v, list) or len(v) < 6 else len(v)) for k, v in out.items()}, ensure_ascii=False))
    if not a.drop_one:
        D.write_json(D.ANALYSIS / "l_plan_check.json", out)


def cmd_rule_control(_):
    cases = {
        "edge_low_first": {1 / 3: 0.90, 1.0: 0.85, 3.0: 0.84, 10.0: 0.80, 30.0: 0.70},
        "edge_high_first": {1 / 3: 0.70, 1.0: 0.80, 3.0: 0.84, 10.0: 0.85, 30.0: 0.90},
        "interior": {1 / 3: 0.70, 1.0: 0.80, 3.0: 0.90, 10.0: 0.85, 30.0: 0.80},
        "tie_near_one": {1 / 3: 0.80, 1.0: 0.90001, 3.0: 0.90004, 10.0: 0.85, 30.0: 0.80},
        "edge_then_extra_wins": {1 / 3: 0.90, 1.0: 0.85, 3.0: 0.84, 10.0: 0.80, 30.0: 0.70, 1 / 10: 0.95},
        "edge_then_extra_loses": {1 / 3: 0.90, 1.0: 0.85, 3.0: 0.84, 10.0: 0.80, 30.0: 0.70, 1 / 10: 0.60},
        "missing_level": {1.0: 0.85, 3.0: 0.84},
    }
    out = {}
    for name, vals in cases.items():
        c, todo, marks = level_decision(vals)
        out[name] = {"chosen": None if c is None else tag(c), "todo": [tag(m) for m in todo], "marks": marks}
    print(json.dumps(out, ensure_ascii=False))
    exp = {"edge_low_first": (None, ["0.1"]), "edge_high_first": (None, ["100"]), "interior": ("3", []),
           "tie_near_one": ("1", []), "edge_then_extra_wins": ("0.1", []), "edge_then_extra_loses": ("0.333", []),
           "missing_level": (None, ["0.333", "10", "30"])}
    ok = all((out[k]["chosen"], out[k]["todo"]) == v for k, v in exp.items())
    print(json.dumps({"all_as_expected": ok}))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tower")
    t.add_argument("--write", action="store_true")
    r = sub.add_parser("arms")
    r.add_argument("--write", action="store_true")
    r.add_argument("--todo-out")
    pl = sub.add_parser("plan")
    pl.add_argument("--write", action="store_true")
    pc = sub.add_parser("plan-check")
    pc.add_argument("--drop-one", action="store_true")
    sub.add_parser("rule-control")
    a = ap.parse_args()
    {"tower": cmd_tower, "arms": cmd_arms, "plan": cmd_plan, "plan-check": cmd_plan_check,
     "rule-control": cmd_rule_control}[a.cmd](a)


if __name__ == "__main__":
    main()
