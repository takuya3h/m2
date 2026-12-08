"""揺れの幅 w と採点の順序の検査（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC §2.7・0.1・完了判定 j・k）。GPU を使わない。

w = sqrt(構成で平均した、構成ごとの seed 間の標本分散（ddof = 1）)（12-07 の aggregate.py の w と同じ式）。
baseline の構成（工程塔単独と空の腕）の test と val から出す。塔単独と全ての seed で値が同じ構成（W1 で値が変わらない空の腕）は
一つに数える（SPEC §2.7 の最後）。

    baseline [--write]   w_record.json（test と val の w、使った構成の数と一覧）
    order                完了判定 j・k: 選定の記録の commit 時刻 < 最初の test の採点、w の記録の commit 時刻 < 予測と入れ替えの腕の最初の採点
    order-control        順序を逆にした作り物の記録で検査が落ちることを示す
"""
from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime

import dt_common as D
import numpy as np

SCORES = D.ANALYSIS / "test_scores"


def pooled_sd(groups):
    """{構成: [seed ごとの値]} → (w, 使った構成の数)。"""
    var = [float(np.var(v, ddof=1)) for v in groups.values() if len(v) > 1]
    return (float(np.sqrt(np.mean(var))) if var else None), len(var)


def load_scores():
    out = {}
    for p in sorted(SCORES.glob("*_s*.json")):
        r = json.loads(p.read_text())
        out.setdefault(r["name"], {})[r["seed"]] = r
    return out


def baseline_groups(scores, part):
    tower = tuple(scores["tower"][s][part]["macro_jaccard"] for s in D.SEEDS)
    groups = {"tower": list(tower)}
    merged = []
    for name, by_seed in sorted(scores.items()):
        if not name.endswith("_empty"):
            continue
        vals = tuple(by_seed[s][part]["macro_jaccard"] for s in D.SEEDS)
        if vals == tower:
            merged.append(name)
            continue
        groups[name] = list(vals)
    return groups, merged


def cmd_baseline(a):
    scores = load_scores()
    need = ["tower"] + [n for n in scores if n.endswith("_empty")]
    missing = [n for n in need if set(scores.get(n, {})) != set(D.SEEDS)]
    if missing or "tower" not in scores:
        raise SystemExit(f"baseline の採点がそろっていない: {missing}")
    res = {"task_id": D.TASK_ID, "formula": "sqrt(mean over configs of sample variance (ddof=1) across seeds 42/123/456)"}
    for part in ("test", "val"):
        g, merged = baseline_groups(scores, part)
        w, n = pooled_sd(g)
        res[part] = {"w": w, "n_configs": n, "configs": sorted(g), "merged_into_tower": merged,
                     "per_config_sd": {k: float(np.std(v, ddof=1)) for k, v in g.items()},
                     "values": g}
    res["n_empty_configs_scored"] = sum(1 for n in scores if n.endswith("_empty"))
    print(json.dumps({p: {k: res[p][k] for k in ("w", "n_configs", "merged_into_tower")} for p in ("test", "val")},
                     ensure_ascii=False))
    if a.write:
        if (D.ANALYSIS / "w_record.json").exists():
            raise SystemExit("w_record.json は既に在る（書き直さない）")
        res["git_head_at_write"] = D.git_head()
        D.write_json(D.ANALYSIS / "w_record.json", res)
        print("wrote w_record.json")


def commit_time(rel):
    out = subprocess.run(["git", "-C", str(D.ROOT), "log", "--diff-filter=A", "--format=%cI", "--", rel],
                         capture_output=True, text=True).stdout.split()
    return datetime.fromisoformat(out[-1]) if out else None


def check_order(sel_time, w_time, base_times, arm_times):
    first_base = min(base_times) if base_times else None
    first_arm = min(arm_times) if arm_times else None
    j = sel_time is not None and first_base is not None and sel_time < min(base_times + arm_times)
    k = w_time is not None and (first_arm is None or w_time < first_arm) and (first_base is None or max(base_times) <= w_time)
    return {"selection_commit": str(sel_time), "first_test_scoring": str(min(base_times + arm_times)) if base_times + arm_times else None,
            "w_commit": str(w_time), "first_arm_scoring": str(first_arm), "j_ok": bool(j), "k_ok": bool(k)}


def gather():
    scores = load_scores()
    base, arm, n_files, dup = [], [], 0, 0
    for name, by_seed in scores.items():
        for s, r in by_seed.items():
            n_files += 1
            t = datetime.fromisoformat(r["scored_at"])
            (base if (name == "tower" or name.endswith("_empty")) else arm).append(t)
    sel = max(t for t in (commit_time("experiments/analysis/dia_t2p_offline_test/tower_selection.json"),
                          commit_time("experiments/analysis/dia_t2p_offline_test/arm_selection.json")) if t)
    w = commit_time("experiments/analysis/dia_t2p_offline_test/w_record.json")
    return sel, w, base, arm, n_files, dup


def cmd_order(_):
    sel, w, base, arm, n_files, _ = gather()
    res = check_order(sel, w, base, arm)
    res["n_score_files"] = n_files
    D.write_json(D.ANALYSIS / "jk_order_check.json", res)
    print(json.dumps(res, ensure_ascii=False))


def cmd_order_control(_):
    from datetime import timedelta
    t0 = datetime.fromisoformat("2026-12-09T10:00:00+09:00")
    good = check_order(t0, t0 + timedelta(hours=2), [t0 + timedelta(hours=1)], [t0 + timedelta(hours=3)])
    bad_j = check_order(t0 + timedelta(hours=5), t0 + timedelta(hours=6), [t0 + timedelta(hours=1)], [t0 + timedelta(hours=7)])
    bad_k = check_order(t0, t0 + timedelta(hours=4), [t0 + timedelta(hours=1)], [t0 + timedelta(hours=3)])
    print(json.dumps({"good": good, "reversed_selection": bad_j, "reversed_w": bad_k,
                      "controls_fail_as_expected": good["j_ok"] and good["k_ok"] and not bad_j["j_ok"] and not bad_k["k_ok"]},
                     ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("baseline")
    b.add_argument("--write", action="store_true")
    sub.add_parser("order")
    sub.add_parser("order-control")
    a = ap.parse_args()
    {"baseline": cmd_baseline, "order": cmd_order, "order-control": cmd_order_control}[a.cmd](a)


if __name__ == "__main__":
    main()
