"""計画した構成の一覧と、段ごとの命令の生成（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio、SPEC §3.3・§5・§6、完了判定 i・j）。本体の .venv。

    inventory          計画した構成の一覧を書く（--out）。測る前に書く。結果を見て構成を足さない
    results            完了した run の一覧（O/runs/phase1 の config.yaml と metrics.json）を書く（--out）
    cmds <段>          段の命令を一行ずつ出す（待ち行列 run_queue.sh に渡す）。学習率の水準の選定は完了した run から行う

段:
    rc1_search・rc1_seeds    再判定 1 の 6 腕（seed 42 で 3 水準、採った水準で seed 123）
    rc1_cf                   3.4 の交差適合（選んだ腕・採った水準・seed 42 で H1・H2。--arm で腕を渡す）
    head_search・head_seeds  TO 単独（seed 42 で 3 水準、採った水準で seed 123・456）
    ph_search・ph_seeds      5.3 の群（--scopes・--groups で絞る。ALL は --all W2:T?M? full:T?M? で組を渡す）
    x2                       未収束の印の付いた構成を、二倍の長さで印の付いた seed で一本
    x2_group                 二倍が上回った群（--x2-groups 群:学習範囲）の全構成を二倍の長さで回し直す（3 水準 × seed 42、採った水準で 123・456）
学習率の水準（12-07 の SPEC §2.2）: 各経路の既定値を基準に 1/3 倍・1 倍・3 倍。seed 42 で 3 水準を回し、val の主指標が最良の水準を採る。
同値なら基準の 1 倍。採った水準で残りの seed を回す（工程は 42・123・456、検出は 42・123）。
"""
from __future__ import annotations

import argparse
import json
import math
import sys

import gp_common as G
import yaml

TOOLS = G.TOOLS
PY = str(G.ROOT / ".venv/bin/python")
SCALES = (1 / 3, 1.0, 3.0)
P_SEEDS = (42, 123, 456)
D_SEEDS = (42, 123)
RC1_ARMS = ("R-E", "R-Ha", "R-Has", "R-Hb", "R-Hbs", "R-Hab")
GROUP_ARMS = {"T1": ("empty", "pred_D0", "pred_D0r", "shuffle_D0r"), "T2": ("empty", "pred", "shuffle"),
              "T3": ("empty", "pred_D0", "pred_D0r", "shuffle_D0r"), "T4": ("empty", "pred_orig", "pred_resc", "shuffle_resc"),
              **{m: ("empty", "pred", "shuffle", "hs") for m in ("M1", "M2", "M3", "M4")},
              "S1": ("empty", "pred", "hs"), "S2": ("empty", "pred", "hs")}
SCOPES = ("W2", "full")
NEEDS_RESCORE = {"T1": ("pred_D0r", "shuffle_D0r"), "T3": ("pred_D0r", "shuffle_D0r"), "T4": ("pred_resc", "shuffle_resc"),
                 **{g: GROUP_ARMS[g] for g in ("M1", "M2", "M3", "M4", "S1", "S2")},
                 "G": ("empty", "D", "DGH-U", "DGH", "DGH-S")}      # 空の腕も形を 3.4 の点数の信号のファイルから取る


def ph_configs():
    """(群, 腕, 段数) の一覧。G は空と D を段数 1 だけ、DGH-U・DGH・DGH-S を 1 と 2。ALL は空と予測（組は 6 章の規則で後で決まる）。"""
    out = [(g, arm, None) for g, arms in GROUP_ARMS.items() for arm in arms]
    out += [("G", arm, 1) for arm in ("empty", "D", "DGH-U", "DGH", "DGH-S")] + [("G", arm, 2) for arm in ("DGH-U", "DGH", "DGH-S")]
    out += [("ALL", arm, None) for arm in ("empty", "pred")]
    return out


def scale_key(s):
    return round(float(s), 6)


def inventory():
    rows = [{"task": "C", "group": "rc1", "config": "R0", "scales": [], "seeds": [], "note": "学習しない（元の値）"}]
    for arm in RC1_ARMS:
        rows.append({"task": "C", "group": "rc1", "config": arm, "scales": list(SCALES), "seeds": list(D_SEEDS),
                     "a_grid": [0.125, 0.25, 0.5, 0.75, 1.0]})
    rows.append({"task": "C", "group": "rc1-cf", "config": "3.4 の交差適合（選んだ腕）", "halves": ["H1", "H2"],
                 "note": "選んだ腕の採った水準・seed 42 で、train の半分ずつ学び、学んでいない側の枠に点数を出す"})
    rows.append({"task": "D", "group": "head", "config": "TO", "scope": "full", "scales": list(SCALES), "seeds": list(P_SEEDS)})
    for scope in SCOPES:
        for g, arm, L in ph_configs():
            rows.append({"task": "D", "group": g, "scope": scope, "config": f"{g}{'' if L is None else f'-L{L}'}_{arm}",
                         "scales": list(SCALES), "seeds": list(P_SEEDS),
                         "note": "組は 6 章の規則で学習範囲ごとに決める" if g == "ALL" else None})
    return rows


def runs():
    out = []
    root = G.O / "runs/phase1"
    for d in sorted(root.glob("*/")) if root.exists() else []:
        m, c = d / "metrics.json", d / "config.yaml"
        if not m.exists() or not c.exists():
            continue
        metrics = json.loads(m.read_text())
        if not any(k in metrics for k in ("phase_jaccard", "mAP")):
            continue
        out.append({"dir": str(d), "exp_id": d.name, "cfg": yaml.safe_load(c.read_text()), "metrics": metrics})
    return out


def key_of(cfg):
    g = cfg.get("group")
    if g == "rc1":
        return ("rc1", cfg["arm"], cfg.get("cf_half"))
    if g == "TO":
        return ("head", "TO")
    return ("ph", cfg["scope"], g, cfg["arm"], cfg.get("gr_L"),
            f"{cfg['all_t']}{cfg['all_m']}" if g == "ALL" else None)


def main_metric(m):
    for k in ("phase_jaccard", "mAP"):
        if k in m:
            return m[k]
    raise KeyError("主指標が無い")


def marked(m):
    """未収束の印: 最良の epoch が長さ L の最後の一割（epoch > L − ceil(L/10)）。"""
    return m["best_epoch"] > m["epochs"] - math.ceil(m["epochs"] / 10)


def table(mult=1):
    t = {}
    for r in runs():
        cfg = r["cfg"]
        if int(cfg.get("epochs", -1)) != G.L_DEFAULT * mult:
            continue
        t.setdefault(key_of(cfg), {})[(scale_key(cfg["lr_scale"]), int(cfg["seed"]))] = r
    return t


def choose(cell):
    """seed 42 の 3 水準から val の主指標が最良の水準。同値なら基準の 1 倍。3 水準が揃わなければ None。"""
    got = {s: cell.get((scale_key(s), 42)) for s in SCALES}
    if any(v is None for v in got.values()):
        return None
    score = {s: main_metric(got[s]["metrics"]) for s in SCALES}
    best = max(score.values())
    if score[1.0] == best:
        return 1.0
    return max((s for s in SCALES if score[s] == best), key=lambda s: -abs(s - 1.0))


def x2_decisions():
    f = G.ANALYSIS / "x2_decisions.json"
    return json.loads(f.read_text()) if f.exists() else {}


def head_ckpt(t, seed):
    cell = t.get(("head", "TO"), {})
    s = choose(cell)
    if s is None:
        return None
    r = cell.get((scale_key(s), seed))
    return None if r is None else r["metrics"]["ckpt"]


def ph_cmd(scope, g, arm, L, allc, seed, s, t, epochs=None):
    extra = f" --gr-L {L}" if g == "G" else ""
    if g == "ALL":
        extra += f" --all-t {allc[:2]} --all-m {allc[2:]}"
    if scope == "W2":
        ck = head_ckpt(t, seed)
        if ck is None:
            sys.exit(f"TO の seed {seed} の選んだ checkpoint が無い")
        extra += f" --head-ckpt {ck}"
    ep = f" --epochs {epochs}" if epochs else ""
    return f"{PY} {TOOLS}/ph_train.py --group {g} --arm {arm} --scope {scope} --seed {seed} --lr-scale {s!r}{extra}{ep}"


def rescored_ready():
    return (G.SIG / "rescored/D0r_val.npz").exists() and (G.SIG / "rescored/shuffle/D0r_val.npz").exists()


def ph_list(scopes, groups, all_pairs):
    out = []
    for scope in scopes:
        for g, arm, L in ph_configs():
            if groups and g not in groups:
                continue
            if g == "ALL":
                if scope not in all_pairs:
                    continue
                out.append((scope, g, arm, None, all_pairs[scope]))
            else:
                out.append((scope, g, arm, L, None))
    return out


def cmds(a):
    stage = a.stage
    t = table()
    lines = []
    all_pairs = dict(x.split(":") for x in (a.all or []))
    if stage in ("rc1_search", "rc1_seeds"):
        for arm in RC1_ARMS:
            cell = t.get(("rc1", arm, None), {})
            if stage == "rc1_search":
                todo = [(s, 42) for s in SCALES]
            else:
                s = choose(cell)
                if s is None:
                    sys.exit(f"{arm} の水準が選べない")
                todo = [(s, seed) for seed in D_SEEDS[1:]]
            for s, seed in todo:
                if (scale_key(s), seed) not in cell:
                    lines.append(f"{PY} {TOOLS}/rc1g_train.py --arm {arm} --lr-scale {s!r} --seed {seed} --batch-eval 4")
    elif stage == "rc1_cf":
        x2 = "rc1:det" in x2_decisions()          # 再判定 1 の群を二倍で回し直したときは、二倍の run の水準と長さで交差適合を学ぶ
        tt = table(2) if x2 else t
        s = choose(tt.get(("rc1", a.arm, None), {}))
        if s is None:
            sys.exit(f"{a.arm} の水準が選べない")
        ep = f" --epochs {2 * G.L_DEFAULT}" if x2 else ""
        for h in ("H1", "H2"):
            if (scale_key(s), 42) not in tt.get(("rc1", a.arm, h), {}):
                lines.append(f"{PY} {TOOLS}/rc1g_train.py --arm {a.arm} --lr-scale {s!r} --seed 42 --cf-half {h} --batch-eval 4{ep}")
    elif stage == "head_search":
        for s in SCALES:
            if (scale_key(s), 42) not in t.get(("head", "TO"), {}):
                lines.append(f"{PY} {TOOLS}/ph_train.py --group TO --scope full --seed 42 --lr-scale {s!r}")
    elif stage == "head_seeds":
        s = choose(t.get(("head", "TO"), {}))
        if s is None:
            sys.exit("TO の水準が選べない")
        for seed in P_SEEDS[1:]:
            if (scale_key(s), seed) not in t.get(("head", "TO"), {}):
                lines.append(f"{PY} {TOOLS}/ph_train.py --group TO --scope full --seed {seed} --lr-scale {s!r}")
    elif stage in ("ph_search", "ph_seeds"):
        for scope, g, arm, L, allc in ph_list(a.scopes or SCOPES, a.groups, all_pairs):
            if arm in NEEDS_RESCORE.get(g, ()) or g == "ALL":
                if not rescored_ready():
                    print(f"skip {scope} {g} {arm}: 3.4 の点数の信号がまだ無い", file=sys.stderr)
                    continue
            cell = t.get(("ph", scope, g, arm, L, allc), {})
            if stage == "ph_search":
                todo = [(s, 42) for s in SCALES]
            else:
                s = choose(cell)
                if s is None:
                    sys.exit(f"{scope} {g} {arm} L{L} の水準が選べない")
                todo = [(s, seed) for seed in P_SEEDS[1:]]
            for s, seed in todo:
                if (scale_key(s), seed) not in cell:
                    lines.append(ph_cmd(scope, g, arm, L, allc, seed, s, t))
    elif stage == "x2":
        t2 = table(2)
        for key, cell in t.items():
            if key[0] == "rc1" and key[2] is not None:
                continue
            s = choose(cell)
            if s is None:
                continue
            mk = sorted([(seed, r) for (sc, seed), r in cell.items() if sc == scale_key(s) and marked(r["metrics"])])
            if not mk:
                continue
            seed, r = mk[0]
            if (scale_key(s), seed) in t2.get(key, {}):
                continue
            cfg = r["cfg"]
            if key[0] == "rc1":
                lines.append(f"{PY} {TOOLS}/rc1g_train.py --arm {cfg['arm']} --lr-scale {s!r} --seed {seed} --batch-eval 4 "
                             f"--epochs {2 * G.L_DEFAULT}")
            elif key[0] == "head":
                lines.append(f"{PY} {TOOLS}/ph_train.py --group TO --scope full --seed {seed} --lr-scale {s!r} --epochs {2 * G.L_DEFAULT}")
            else:
                _, scope, g, arm, L, allc = key
                lines.append(ph_cmd(scope, g, arm, L, allc, seed, s, t, 2 * G.L_DEFAULT))
    elif stage == "x2_group":
        t2 = table(2)
        for spec in a.x2_groups or []:
            g, scope = spec.split(":")
            if g == "rc1":                        # 再判定 1 の群（3 章の学習する 6 条件）。3 水準を seed 42 で、採った水準で seed 123
                for arm in RC1_ARMS:
                    cell = t2.get(("rc1", arm, None), {})
                    s2 = choose(cell)
                    todo = [(s, 42) for s in SCALES] if s2 is None else [(s2, seed) for seed in D_SEEDS[1:]]
                    for s, seed in todo:
                        if (scale_key(s), seed) not in cell:
                            lines.append(f"{PY} {TOOLS}/rc1g_train.py --arm {arm} --lr-scale {s!r} --seed {seed} --batch-eval 4 "
                                         f"--epochs {2 * G.L_DEFAULT}")
                continue
            for sc, gg, arm, L, allc in ph_list([scope], [g], all_pairs):
                cell = t2.get(("ph", sc, gg, arm, L, allc), {})
                s2 = choose(cell)
                todo = [(s, 42) for s in SCALES] if s2 is None else [(s2, seed) for seed in P_SEEDS[1:]]
                for s, seed in todo:
                    if (scale_key(s), seed) not in cell:
                        lines.append(ph_cmd(sc, gg, arm, L, allc, seed, s, t, 2 * G.L_DEFAULT))
    else:
        sys.exit(f"段 {stage} は未実装")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["inventory", "results", "cmds"])
    ap.add_argument("stage", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--groups", nargs="*")
    ap.add_argument("--scopes", nargs="*")
    ap.add_argument("--all", nargs="*", help="ALL の組: W2:T4M1 full:T2M3")
    ap.add_argument("--arm")
    ap.add_argument("--x2-groups", nargs="*", help="群:学習範囲（例 T4:W2）")
    a = ap.parse_args()
    if a.cmd == "inventory":
        G.write_json(a.out, {"task_id": G.TASK_ID, "written_before_runs": True, "L": G.L_DEFAULT, "scales": list(SCALES),
                             "process_seeds": list(P_SEEDS), "detection_seeds": list(D_SEEDS), "configs": inventory()})
        print(f"{len(inventory())} 構成")
    elif a.cmd == "results":
        rs = runs()
        G.write_json(a.out, [{"exp_id": r["exp_id"], "key": list(map(str, key_of(r["cfg"]))), "lr_scale": r["cfg"].get("lr_scale"),
                              "seed": r["cfg"].get("seed"), "epochs": r["cfg"].get("epochs"), "main": main_metric(r["metrics"]),
                              "best_epoch": r["metrics"].get("best_epoch")} for r in rs])
        print(f"{len(rs)} run")
    else:
        for line in cmds(a):
            print(line)


if __name__ == "__main__":
    main()
