"""追加 B の選定と集計（ADDENDUM 3 章）。GPU を使わない。

run は 100 epoch。学習率は一定で、評価は学習の後なので、先頭の 50 epoch だけで選んだ結果は、50 epoch の run の選んだ結果と同じである（12-15 の契約の 50 epoch の run と、1 本ごとの値で確かめる）。
選び方は 12-15 の契約と同じ: seed 42 で 3 水準、val の mAP が最良の (epoch, a)。同じ水準で seed 123。水準の選び方も同じ（最良の mAP の水準）。

    b_select.py          一覧（oracle/b/selection.json）と、次に回す run
"""
from __future__ import annotations

import json

import b_run as B
import yaml
from b_run import GP

LV = ("0.333333", "1", "3")


def best(history, L):
    b = None
    for h in history[:L]:
        for a, r in h["by_a"].items():
            if b is None or r["mAP"] > b["mAP"]:
                b = {"mAP": r["mAP"], "epoch": h["epoch"], "a": float(a), "target_AP": r["target_AP"], "negctl_AP": r["negctl_AP"]}
    return b


def main():
    runs = {}
    for ed in sorted((B.STORE / "rc1/runs/phase1").glob("ghp_rc1_*")):
        f = ed / "logs/history.json"
        if not f.exists():
            continue
        h = json.loads(f.read_text())
        c = yaml.safe_load((ed / "config.yaml").read_text())
        gt = "signals_gt" in c["data"]["train"]["path"]
        name = {("R-E", False): "R-E", ("R-Ha", True): "R-Ha-GT", ("R-Has", True): "R-Ha-GT-shuffle"}[(c["arm"], gt)]
        k = (name, f"{c['lr_scale']:g}", c["seed"])
        assert k not in runs and len(h) == 100, k
        runs[k] = {"exp_dir": ed.name, "data": c["data"], **{f"L{L}": best(h, L) for L in (50, 100)}, "a0_mAP_check": None}
    out, todo = {}, []
    for name in ("R-Ha-GT", "R-Ha-GT-shuffle"):
        out[name] = {}
        for L in ("L50", "L100"):
            v = {s: runs[(name, s, 42)][L] for s in LV if (name, s, 42) in runs}
            if len(v) < 3:
                continue
            ch = max(v, key=lambda s: v[s]["mAP"])
            r = runs.get((name, ch, 123))
            if r is None:
                todo.append((name, ch, 123))
            out[name][L] = {"levels_seed42": {s: x["mAP"] for s, x in v.items()}, "chosen": ch, "seed42": v[ch], "seed123": r and r[L], "mean": r and (v[ch]["mAP"] + r[L]["mAP"]) / 2}
    res = {"task_id": GP.TASK_ID, "runs": {"|".join(map(str, k)): v for k, v in runs.items()}, "selection": out, "todo": sorted(set(todo))}
    GP.write_json(B.OUT / "selection.json", res)
    for k, v in runs.items():
        print(k, {L: (round(v[L]["mAP"], 7), v[L]["epoch"], v[L]["a"]) for L in ("L50", "L100")})
    print(json.dumps(out, ensure_ascii=False), "todo", res["todo"])


if __name__ == "__main__":
    main()
