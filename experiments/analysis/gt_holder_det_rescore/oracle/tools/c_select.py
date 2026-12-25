"""追加 C の選定と集計（ADDENDUM 4 章・5 章）。GPU を使わない。学習率と epoch の選び方は 12-09 の契約の select_runs.py、w の式は w_calc.pooled_sd（読み込んで使う）。

    c_select.py towers     andrew で学習し直した工程塔の 3 本と、記録の照合（oracle/c_towers.json。1 つ前の epoch の値とは一致しないことも見る）
    c_select.py arms       全条件の選定、w、差（oracle/c_selection.json）
"""
from __future__ import annotations

import json
import statistics as st
import sys

import c_queue as Q
import c_run as CR
import select_runs as SR
import w_calc  # noqa: E402
from c_run import ROOT, D

A12 = ROOT / "experiments/analysis/dia_t2p_offline_test"
SEEDS = ("42", "123", "456")
NOW = {"D1-L1": "D1-L1", "D1-L2": "D1-L2", "D2": "D2", "D3-L2": "D3-L2"}


def rec_tower():
    r = D.read_json(A12 / "tower_selection.json")["final"]["seeds"]
    return {s: (r[s]["val"], r[s]["best_epoch"]) for s in SEEDS}


def towers():
    old = rec_tower()
    out = {}
    for r in SR.collect():
        if r["key"] != ("tower", "final"):
            continue
        s = str(r["seed"])
        h = {x["epoch"]: x["macro_jaccard"] for x in D.read_json(CR.Path(r["exp_dir"]) / "logs/history.json")}
        prev = h[r["best_epoch"] - 1]
        out[s] = {"ckpt": r["ckpt"], "exp_dir": r["exp_dir"], "mult": r["mult"], "val": r["val"], "best_epoch": r["best_epoch"], "recorded_val": old[s][0], "recorded_epoch": old[s][1],
                  "diff": r["val"] - old[s][0], "equal_4_decimals": round(r["val"], 4) == round(old[s][0], 4), "previous_epoch_val": prev,
                  "previous_epoch_equal": round(prev, 4) == round(old[s][0], 4)}
    assert set(out) == set(SEEDS)
    res = {"task_id": CR.TASK, "seeds": out, "reproduced": all(v["equal_4_decimals"] for v in out.values())}
    D.write_json(CR.ORACLE / "c_towers.json", res)
    print(json.dumps({s: {k: v for k, v in o.items() if k not in ("ckpt", "exp_dir")} for s, o in out.items()} | {"reproduced": res["reproduced"]}, indent=1))


def now_values():
    """「今の値」: 12-09 の契約の記録（W1、交差適合なし）。"""
    r = D.read_json(A12 / "arm_selection.json")["configs"]
    out = {}
    for c in r:
        if c["key"][2] == "W1" and c["key"][3] in ("pred_noCF", "shuffle"):
            out[f"{c['key'][1]}|{c['key'][3]}"] = {"chosen": c["chosen_tag"], "vals": [c["seeds"][s]["val"] for s in SEEDS], "epochs": [c["seeds"][s]["best_epoch"] for s in SEEDS]}
    return out


def row(runs, c):
    key = ("arm", c["type"], "W1", c["arm"])
    s = SR.summarize(runs, key)
    ok = all(x in s["seeds"] for x in SEEDS)
    g = [s["seeds"][x] for x in SEEDS] if ok else []
    acc = [D.read_json(CR.Path(x["exp_dir"]) / "metrics.json")["val"] for x in g]
    return {**c, "levels_seed42": s["levels_seed42"], "chosen": s["chosen_tag"], "marks": s["marks"], "n_runs": s["n_runs"], "done": ok, "vals": [x["val"] for x in g],
            "epochs": [x["best_epoch"] for x in g], "last_tenth": [x["last_tenth"] for x in g], "init_diff": [x["init_diff"] for x in g], "init_val": [x["init_val"] for x in g],
            "outside_unchanged": [x["outside_unchanged"] for x in g], "mean": st.mean(x["val"] for x in g) if ok else None,
            "frame_accuracy": [a["frame_accuracy"] for a in acc], "per_class": [{p: v["jaccard"] for p, v in a["per_class"].items()} for a in acc], "val_range_over_epochs": [epoch_range(x) for x in g], "exp_dirs": [CR.Path(x["exp_dir"]).name for x in g]}


def epoch_range(x):
    """1 本の中で、epoch ごとの val の値の最小（学習前を除く）と最大。"""
    v = [h["macro_jaccard"] for h in D.read_json(CR.Path(x["exp_dir"]) / "logs/history.json")][1:]
    return [min(v), max(v)]


def controls():
    """対照: 正解の工程の one-hot（名前に _ctl の印がある run。本数に数えない）。"""
    out = []
    for d in sorted((D.O / "runs/phase1").glob("dt_arm_*_ctl_seed*")):
        m = D.read_json(d / "metrics.json")
        if "phase_jaccard" in m:
            n = d.name.split("_")
            out.append({"name": d.name, "type": n[3], "arm": n[5], "mult": n[6][1:], "epochs": m["epochs"], "val": m["phase_jaccard"], "best_epoch": m["best_epoch"], "frame_accuracy": m["val"]["frame_accuracy"],
                        "last_train_loss": m["last"]["train_loss"]})
    return out


def judge(d, w):
    return "幅の外" if abs(d) > w else "幅の中"


def reading(rows, tower, now, now_ref):
    """w と 3 つの差。rows は row() の一覧。seed の値の組が同じ条件は 1 つに数える。"""
    groups = {}
    for r in rows:
        groups.setdefault(tuple(r["vals"]), f"{r['type']}|{r['arm']}")
    w, n = w_calc.pooled_sd({v: list(k) for k, v in groups.items()})
    by = {(r["type"], r["arm"]): r for r in rows}
    tm = st.mean(tower)
    out = []
    for r in rows:
        d = {"tower": r["mean"] - tm, "now": r["mean"] - st.mean(now[f"{r['type']}|{now_ref}"]["vals"])}
        sh = by.get((r["type"], r["arm"] + "-sh"))
        if sh:
            d["shuffle"] = r["mean"] - sh["mean"]
        j = {k: judge(v, w) for k, v in d.items()}
        up = bool(sh) and d["tower"] > w and d["shuffle"] > w
        out.append({"part": r["part"], "type": r["type"], "arm": r["arm"], "mean": r["mean"], "diff": d, "width": j, "raised": up if sh else None})
    return w, n, out


def arms():
    runs = SR.collect()
    p = D.read_json(CR.PLAN) if hasattr(CR, "PLAN") else D.read_json(Q.PLAN)
    rows = [row(runs, c) for c in p["configs"]]
    tw = D.read_json(CR.ORACLE / "c_towers.json")
    tower = [tw["seeds"][s]["val"] for s in SEEDS]
    now = now_values()
    pgt = SR.summarize(runs, ("arm", "D1-L1", "W1", "PGT"))
    re_now = [{"type": r["key"][1], "arm": r["key"][3], "mult": D.mult_tag(r["mult"]), "seed": r["seed"], "val": r["val"], "best_epoch": r["best_epoch"], "init_diff": r["init_diff"]} for r in runs if r["key"][-1].startswith("NOW")]
    allarm = [r for r in runs if r["key"][0] == "arm"]
    res = {"task_id": CR.TASK, "tower": tower, "tower_reproduced": tw["reproduced"], "now": now, "rows": rows, "now_rerun": re_now, "n_arm_runs": len(allarm),
           "init_diff_max_all_runs": max(r["init_diff"] for r in allarm), "outside_unchanged_all_runs": all(r["outside_unchanged"] for r in allarm),
           "phase_onehot_control": {"levels_seed42": pgt["levels_seed42"], "chosen": pgt["chosen_tag"], "seed42": pgt["seeds"].get("42"), "diagnostic_runs": controls()},
           "undone": [f"{r['type']}|{r['arm']}" for r in rows if not r["done"]]}
    if not res["undone"]:
        w, n, rd = reading(rows, tower, now, "pred_noCF")
        res |= {"w": w, "w_n_configs": n, "reading": rd, "max_seed42_other": max(r["vals"][0] for r in rows), "max_level_seed42_other": max(max(r["levels_seed42"].values()) for r in rows)}
    D.write_json(CR.ORACLE / "c_selection.json", res)
    print(f"済 {len(rows) - len(res['undone'])}/{len(rows)}  run {len(allarm)}  init_diff 最大 {res['init_diff_max_all_runs']}  w {res.get('w')}  one-hot {pgt['levels_seed42']}")
    rd = {(x["type"], x["arm"]): x for x in res.get("reading", [])}
    for r in rows:
        if r["done"]:
            x = rd.get((r["type"], r["arm"]))
            print(f"{r['part']:5s} {r['type']:6s} {r['arm']:13s} ×{r['chosen']:6s} {[round(v, 4) for v in r['vals']]} ep {r['epochs']} 平均 {r['mean']:.4f}",
                  "" if not x else {k: f"{v:+.4f} {x['width'][k]}" for k, v in x["diff"].items()}, "" if not x else x["raised"])


if __name__ == "__main__":
    {"towers": towers, "arms": arms}[sys.argv[1]]()
