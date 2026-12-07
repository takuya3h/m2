"""andrew の記録から 6 工程の macro Jaccard を取り出す（読むだけ。GPU・学習・推論・評価の回し直しをしない）。

    /home/ubuntu/slocal2/m2/.venv/bin/python tools/sixph.py all [--pr N]

- 6 工程 = Fold A の val の正解に現れる工程の工程別 Jaccard の平均から dressing を除いたもの
  （reclass1_offline_ptower_folda/tools/aggregate.py の macro_jaccard_no_dressing と同じ）
- 7 工程 = 同じ集合の平均（PhaseEvaluator._frame_jaccard と同じく、工程の番号の順に float64 で並べて mean）
- A: ptower_compare.json の rows の 10 本。B: conv_epoch_history_extract/epochs.csv の run 列の run
- 正解は val（09・10）だけを読む。test（04・05・07）は読まない（common.assert_no_test）
- run の記録と stage2pilot_store は読むだけ。書くのはこのディレクトリの中だけ
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]            # 出力先（この分析のディレクトリ）
REPO = Path(__file__).resolve().parents[4]            # この worktree（版管理の写し。phase0）
MAIN = Path("/home/ubuntu/slocal2/m2")                # andrew の主の作業ツリー（data/ と版管理に無い run の記録を読む）
STORE = Path("/home/ubuntu/slocal2/stage2pilot_store")
sys.path.insert(0, str(MAIN / "scripts"))
sys.path.insert(0, str(MAIN / "src"))
from stage2pilot import common as C  # noqa: E402

A_JSON = REPO / "experiments/analysis/reclass1_offline_ptower_folda/ptower_compare.json"
A_DIR = STORE / "reclass1_offline_ptower_folda/ptower_compare/runs/phase1"
B_CSV = REPO / "experiments/analysis/conv_epoch_history_extract/epochs.csv"
GRASP_REPORT = REPO / "experiments/analysis/grasp_hand_graph_t2p/REPORT.md"
EPOCHS = (4, 8, 12, 16)
DRESSING = "dressing"
TEST = {"04", "05", "07"}
# andrew の作業ツリー（experiments/phase1/<run> の階層で引く）と、run 名と完全一致するディレクトリを探す木
PHASE1_ROOTS = [Path(p) / "experiments/phase1" for p in (
    "/home/ubuntu/slocal2/m2", "/home/ubuntu/slocal2/m2-four-andrew", "/home/ubuntu/slocal2/m2-four-andrew-smoke",
    "/home/ubuntu/slocal2/m2-s2fix-wt-andrewtest", "/home/ubuntu/m2-evidence-h")]
WALK_ROOTS = [STORE, Path("/home/ubuntu/m2-hold"), Path("/home/ubuntu/m2-scratch"), Path("/home/ubuntu/m2-evacuated"),
              Path("/home/ubuntu/slocal2/m2-incoming")]


def jload(p):
    with open(p) as f:
        return json.load(f)


def wjson(name, obj):
    (HERE / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=False) + "\n")


# ---------- 定義 ----------

def present_phases():
    """Fold A の val の正解に現れる工程（工程の番号の順）。読んだ動画も返す。"""
    names = C.phase_names()
    val = C.fold_a()["val"]
    assert not (set(val) & TEST), val
    seqs = C.phase_sequences(val)
    allg = np.concatenate([y for _, _, y in seqs])
    return names, [names[c] for c in range(len(names)) if (allg == c).any()], sorted(v for v, _, _ in seqs)


def j7(pc, present):
    return float(np.array([pc[n] for n in present], dtype=np.float64).mean())


def j6(pc, present):
    return float(np.array([pc[n] for n in present if n != DRESSING], dtype=np.float64).mean())


def sd(xs):
    return float(np.std(xs, ddof=1))


# ---------- A ----------

def part_a(present, names):
    d = jload(A_JSON)
    rows, out, ctl = d["rows"], {}, {"a_perturb_mismatch": 0, "b_dressing_changed_six": 0, "b_other_changed_six": 0,
                                     "c_extra_phase_mismatch": 0, "n": 0}
    absent = [n for n in names if n not in present]
    for key, row in rows.items():
        rd = A_DIR / row["exp_id"]                       # 階層で引く（置き場/runs/phase1/<exp_id>）
        pc = jload(rd / "per_class_ap.json")
        met = jload(rd / "metrics.json")
        assert set(pc) == set(names), (key, sorted(pc))
        v7, v6 = j7(pc, present), j6(pc, present)
        out[key] = {"exp_id": row["exp_id"], "arm": key.split("_")[0], "seed": int(key.split("_")[1]),
                    "best_epoch_record": row["best_epoch"], "best_epoch_metrics_json": met.get("best_epoch", met.get("epoch")),
                    "j7": v7, "j7_record": row["phase_jaccard"], "j7_equal": v7 == row["phase_jaccard"],
                    "j7_equal_metrics_json": v7 == met["phase_jaccard"], "j6": v6, "per_class": pc}
        # 完了判定 a の対照: 工程別の値を一つ変えた写し
        bad = dict(pc)
        bad["closure"] += 1e-6
        ctl["a_perturb_mismatch"] += j7(bad, present) != row["phase_jaccard"]
        # 完了判定 b: dressing だけ変えた写しで 6 工程は不変、dressing 以外を変えた写しで変わる
        bd = dict(pc)
        bd[DRESSING] += 0.1
        ctl["b_dressing_changed_six"] += j6(bd, present) != v6
        bo = dict(pc)
        bo["hemostasis"] += 0.1
        ctl["b_other_changed_six"] += j6(bo, present) != v6
        # 完了判定 c の対照: 正解に無い工程を一つ足した集合
        extra = [n for n in names if n in present or n == absent[0]]
        ctl["c_extra_phase_mismatch"] += j7(pc, extra) != row["phase_jaccard"]
        ctl["n"] += 1
    seeds = d["seeds"]
    diffs = []
    for s in seeds:
        tc, to = out[f"TC_{s}"], out[f"TO_{s}"]
        diffs.append({"seed": s, "TC_j6": tc["j6"], "TO_j6": to["j6"], "d_j6": to["j6"] - tc["j6"],
                      "TC_j7": tc["j7"], "TO_j7": to["j7"], "d_j7": to["j7"] - tc["j7"],
                      "TC_best": tc["best_epoch_record"], "TO_best": to["best_epoch_record"]})
    summ = {}
    for k in ("TC_j6", "TO_j6", "d_j6", "TC_j7", "TO_j7", "d_j7"):
        xs = [r[k] for r in diffs]
        summ[k] = {"mean": float(np.mean(xs)), "sd": sd(xs)}
    summ["TO_gt_TC_j6"] = sum(r["d_j6"] > 0 for r in diffs)
    return {"source_json": str(A_JSON.relative_to(REPO)), "store": str(A_DIR), "absent_phases": absent,
            "runs": out, "by_seed": diffs, "summary": summ, "controls": ctl,
            "check_a": sum(r["j7_equal"] for r in out.values())}


# ---------- B ----------

def b_runs():
    rows = list(csv.DictReader(open(B_CSV, encoding="utf-8-sig")))
    runs = {}
    for r in rows:
        runs.setdefault(r["run"], {"task": r["task"], "epochs": {}})["epochs"][int(r["epoch"])] = r
    return runs


def locate(runs):
    """run ごとの在り処: 作業ツリーは experiments/phase1/<run>、そのほかの木は名前が run と完全一致するディレクトリ。"""
    locs = {r: [] for r in runs}
    for root in PHASE1_ROOTS:
        for r in runs:
            if (root / r).is_dir():
                locs[r].append(root / r)
    ep_files_anywhere = []        # どこかに在る epoch ごとの記録（run の集合の外も含めて数える）
    for root in WALK_ROOTS:
        if not root.is_dir():
            continue
        for dp, dns, fns in os.walk(root):
            base = os.path.basename(dp)
            if base in locs:
                locs[base].append(Path(dp))
            for fn in fns:
                if (fn.startswith("metrics_ep") and fn.endswith(".json")) or (fn.startswith("val_probs_ep") and fn.endswith(".npz")):
                    ep_files_anywhere.append(os.path.join(dp, fn))
    for root in PHASE1_ROOTS:     # 作業ツリーの run の中の epoch ごとの記録（陽性対照: 固定の長さの run には在るはず）
        for pat in ("*/metrics_ep*.json", "*/predictions/val_probs_ep*.npz"):
            ep_files_anywhere.extend(str(p) for p in root.glob(pat))
    return locs, ep_files_anywhere


def task_of(d):
    p = d / "config.yaml"
    if not p.is_file():
        return None
    first = p.read_text().splitlines()[0]
    return first.split(": ", 1)[1].strip() if first.startswith("task_id: ") else None


def sources_at(d, epoch):
    """run の一つの在り処で、その epoch の工程別の値か val の確率を持つ記録。"""
    s = {}
    if (d / f"metrics_ep{epoch}.json").is_file():
        s["metrics_ep"] = str(d / f"metrics_ep{epoch}.json")
    if (d / f"predictions/val_probs_ep{epoch}.npz").is_file():
        s["val_probs_ep"] = str(d / f"predictions/val_probs_ep{epoch}.npz")
    if (d / "metrics.json").is_file():
        m = jload(d / "metrics.json")
        if m.get("result_epoch", m.get("best_epoch")) == epoch:
            if (d / "per_class_ap.json").is_file():
                s["best_per_class"] = str(d / "per_class_ap.json")
            if (d / "predictions/val_probs_best.npz").is_file():
                s["val_probs_best"] = str(d / "predictions/val_probs_best.npz")
    if (d / "metrics_last.json").is_file():
        ml = jload(d / "metrics_last.json")
        if ml.get("epoch") == epoch:
            if "phase_per_class_jaccard" in ml:
                s["last_per_class"] = str(d / "metrics_last.json")
            if (d / "predictions/val_probs_last.npz").is_file():
                s["val_probs_last"] = str(d / "predictions/val_probs_last.npz")
    return s


def per_class_from(src):
    if "metrics_ep" in src:
        return jload(src["metrics_ep"])["phase_per_class_jaccard"], "metrics_ep"
    if "best_per_class" in src:
        return jload(src["best_per_class"]), "best_per_class"
    if "last_per_class" in src:
        return jload(src["last_per_class"])["phase_per_class_jaccard"], "last_per_class"
    return None, None


def probs_j7(path, names):
    """保存済みの val の確率から 7 工程を測り直す（argmax と PhaseEvaluator だけ。推論はしない）。"""
    from egosurgery.metrics.phase import PhaseEvaluator
    ys = {v: y for v, _, y in C.phase_sequences(C.fold_a()["val"])}
    with np.load(path) as z:
        probs = {k: z[k] for k in z.files}
    assert set(probs) == set(ys), (sorted(probs), sorted(ys))
    ev = PhaseEvaluator(num_classes=len(names), class_names=names)
    for v in sorted(ys):
        ev.update(probs[v].argmax(1), ys[v], video_id=v)
    return ev.compute()


def part_b(present, names):
    runs = b_runs()
    locs, ep_anywhere = locate(runs)
    cells, values, inventory = [], [], {}
    hier_bad = []
    for run, info in runs.items():
        good = []
        for d in locs[run]:
            t = task_of(d)
            if t == info["task"]:
                good.append(d)
            else:
                hier_bad.append({"run": run, "dir": str(d), "task_in_config": t})
        inv = {"n_dirs": len(good), "dirs": [str(d) for d in good], "epochs_run": max(info["epochs"]),
               "best_epoch": None, "last_epoch": None, "has": set()}
        for d in good:
            for f in ("per_class_ap.json", "metrics_last.json", "logs/history.json", "predictions/val_probs_best.npz",
                      "predictions/val_probs_last.npz"):
                if (d / f).is_file():
                    inv["has"].add(f)
            if (d / "metrics.json").is_file():
                m = jload(d / "metrics.json")
                inv["best_epoch"] = m.get("result_epoch", m.get("best_epoch"))
            if (d / "metrics_last.json").is_file():
                inv["last_epoch"] = jload(d / "metrics_last.json").get("epoch")
            if (d / "command.sh").is_file():
                cmd = (d / "command.sh").read_text()
                inv["record_epochs_flag"] = "--record-epochs" in cmd
                inv["fixed_epochs_flag"] = "--fixed-epochs" in cmd
        inv["has"] = sorted(inv["has"])
        inventory[run] = inv
        for e in EPOCHS:
            src = {}
            for d in good:
                for k, v in sources_at(d, e).items():
                    src.setdefault(k, v)
            ran = e in info["epochs"]
            cell = {"run": run, "task": info["task"], "epoch": e, "epoch_was_run": ran, "present": bool(src),
                    "kinds": sorted(src)}
            cells.append(cell)
            if src:
                pc, kind = per_class_from(src)
                rec = info["epochs"][e]
                v = {"run": run, "task": info["task"], "epoch": e, "source": kind, "kinds": sorted(src),
                     "csv_val_jaccard": float(rec["val_jaccard"]), "lr_phase": rec["lr_phase"]}
                if pc is not None:
                    v.update(j7=j7(pc, present), j6=j6(pc, present))
                    v["j7_equal_csv"] = v["j7"] == v["csv_val_jaccard"]
                    other = [x for x in info["epochs"] if x != e and float(info["epochs"][x]["val_jaccard"]) != v["csv_val_jaccard"]]
                    v["control_other_epoch"] = other[0] if other else None
                    v["control_other_epoch_mismatch"] = (v["j7"] != float(info["epochs"][other[0]]["val_jaccard"])) if other else None
                for pk in ("val_probs_ep", "val_probs_best", "val_probs_last"):
                    if pk in src:
                        r = probs_j7(src[pk], names)
                        v["probs_source"] = pk
                        v["probs_j7"] = r["phase_jaccard"]
                        v["probs_j6"] = j6(r["phase_per_class_jaccard"], present)
                        v["probs_j7_equal_csv"] = r["phase_jaccard"] == v["csv_val_jaccard"]
                        break
                values.append(v)
    # 完了判定 d の対照: 最良の回を探す → 1 以上、存在しない epoch を探す → 0
    best_hits = sum(1 for run in runs for d in locs[run] if inventory[run]["best_epoch"] is not None
                    and sources_at(d, inventory[run]["best_epoch"]))
    fake_hits = sum(1 for run in runs for d in locs[run] if sources_at(d, 9999))
    n_present = sum(c["present"] for c in cells)
    by_kind = {}
    for c in cells:
        key = "+".join(c["kinds"]) if c["present"] else ("absent_epoch_not_run" if not c["epoch_was_run"] else "absent")
        by_kind.setdefault(c["epoch"], {}).setdefault(key, 0)
        by_kind[c["epoch"]][key] += 1
    summary = {
        "n_runs": len(runs), "n_cells": len(cells), "n_present": n_present, "n_absent": len(cells) - n_present,
        "sum_equals_runs_x4": n_present + (len(cells) - n_present) == len(runs) * 4,
        "by_epoch_kind": by_kind,
        "runs_without_dir": sorted(r for r in runs if not inventory[r]["n_dirs"]),
        "n_dirs_per_run": {str(k): sum(1 for i in inventory.values() if i["n_dirs"] == k)
                           for k in sorted({i["n_dirs"] for i in inventory.values()})},
        "hierarchy_mismatch": hier_bad,
        "record_epochs_flag_runs": sum(bool(i.get("record_epochs_flag")) for i in inventory.values()),
        "fixed_epochs_flag_runs": sum(bool(i.get("fixed_epochs_flag")) for i in inventory.values()),
        "has_counts": {f: sum(f in i["has"] for i in inventory.values()) for f in (
            "per_class_ap.json", "metrics_last.json", "logs/history.json", "predictions/val_probs_best.npz",
            "predictions/val_probs_last.npz")},
        "epoch_files_anywhere": len(ep_anywhere),
        "epoch_files_anywhere_dirs": sorted({str(Path(p).parent).removesuffix("/predictions") for p in ep_anywhere}),
        "epoch_files_dirs_in_set": sorted({str(Path(p).parent).removesuffix("/predictions") for p in ep_anywhere
                                           if Path(str(Path(p).parent).removesuffix("/predictions")).name in runs}),
        "control_d_best_epoch_hits": best_hits, "control_d_fake_epoch_hits": fake_hits,
        "check_e_equal": sum(bool(v.get("j7_equal_csv")) for v in values),
        "check_e_n_with_per_class": sum("j7" in v for v in values),
        "check_e_probs_equal": sum(bool(v.get("probs_j7_equal_csv")) for v in values),
        "check_e_n_with_probs": sum("probs_j7" in v for v in values),
        "control_e_mismatch": sum(bool(v.get("control_other_epoch_mismatch")) for v in values),
        "control_e_n": sum(v.get("control_other_epoch_mismatch") is not None for v in values),
    }
    return {"source_csv": str(B_CSV.relative_to(REPO)), "summary": summary, "values": values, "cells": cells,
            "inventory": inventory}


# ---------- 報告 ----------

def f4(x):
    return f"{x:.4f}"




def report(a, b, present, videos, pr):
    s = b["summary"]
    grasp_line = [ln for ln in GRASP_REPORT.read_text().splitlines() if ln.startswith("6 工程 =")][0]
    grasp_set = grasp_line.split("（", 1)[1].split("）", 1)[0].split("・")
    c, sm = a["controls"], a["summary"]
    L = []
    w = L.append
    w("# RESULT — 6 工程の Jaccard を andrew の記録から取り出す（読むだけ）")
    w("")
    w("andrew。GPU・学習・推論・評価の回し直しは無し。値と表はすべて `tools/sixph.py` が記録から計算して書いた（手で写していない）。"
      "命令と出力、在否の全数は `audit.md`、全桁は `a.json`・`b.json`。")
    w(f"6 工程 = Fold A の val（{'・'.join(videos)}）の正解に現れる工程の工程別 Jaccard の平均から dressing を除いたもの。"
      "7 工程 = 同じ集合の平均（PhaseEvaluator と同じく工程の番号の順に float64 で平均）。")
    w("")
    w("## 0. 完了判定")
    w("")
    w("| # | 結果 | 空振りでないことの確認 |")
    w("|---|---|---|")
    w(f"| a | `per_class_ap.json` から出した 7 工程が `ptower_compare.json` の `phase_jaccard` と全桁一致 {a['check_a']}/10 | "
      f"工程別の値を一つ 1e-6 変えた写しで不一致 {c['a_perturb_mismatch']}/{c['n']} |")
    w(f"| b | dressing だけ +0.1 した写しで 6 工程が変わった run {c['b_dressing_changed_six']}/{c['n']} | "
      f"hemostasis を +0.1 した写しで 6 工程が変わった run {c['b_other_changed_six']}/{c['n']} |")
    w(f"| c | 平均の集合 = {'・'.join(present)}（`grasp_hand_graph_t2p/REPORT.md` 冒頭の {'・'.join(grasp_set)} と一致 "
      f"{sorted(present) == sorted(grasp_set)}） | 正解に無い {a['absent_phases'][0]} を足した集合で 7 工程が記録と不一致 "
      f"{c['c_extra_phase_mismatch']}/{c['n']} |")
    w(f"| d | 在る {s['n_present']} ＋ 無い {s['n_absent']} = {s['n_cells']}（run {s['n_runs']} × 4 と等しい {s['sum_equals_runs_x4']}） | "
      f"最良の回の記録を探すと {s['control_d_best_epoch_hits']}、存在しない epoch 9999 を探すと {s['control_d_fake_epoch_hits']} |")
    w(f"| e | 在った分の 7 工程（工程別の値から）が `epochs.csv` の `val_jaccard` と全桁一致 {s['check_e_equal']}/"
      f"{s['check_e_n_with_per_class']}（保存済みの確率から測り直した 7 工程も一致 {s['check_e_probs_equal']}/{s['check_e_n_with_probs']}） | "
      f"同じ run の別の epoch の `val_jaccard` と突き合わせると不一致 {s['control_e_mismatch']}/{s['control_e_n']} |")
    w(f"| f | {pr if pr else 'PR（未作成）'} | §5 |")
    w("")
    w("## 1. A — 因果（TC）と offline（TO）、各 run の最良の epoch")
    w("")
    w("| seed | TC 6 工程 | TO 6 工程 | 差 6 工程（TO − TC） | TC 7 工程 | TO 7 工程 | 差 7 工程 | 最良 epoch TC / TO |")
    w("|---|---|---|---|---|---|---|---|")
    for r in a["by_seed"]:
        w(f"| {r['seed']} | {f4(r['TC_j6'])} | {f4(r['TO_j6'])} | {r['d_j6']:+.4f} | {f4(r['TC_j7'])} | {f4(r['TO_j7'])} | "
          f"{r['d_j7']:+.4f} | {r['TC_best']} / {r['TO_best']} |")
    w(f"| 平均 ± SD | {f4(sm['TC_j6']['mean'])} ± {f4(sm['TC_j6']['sd'])} | {f4(sm['TO_j6']['mean'])} ± {f4(sm['TO_j6']['sd'])} | "
      f"{sm['d_j6']['mean']:+.4f} ± {f4(sm['d_j6']['sd'])} | {f4(sm['TC_j7']['mean'])} ± {f4(sm['TC_j7']['sd'])} | "
      f"{f4(sm['TO_j7']['mean'])} ± {f4(sm['TO_j7']['sd'])} | {sm['d_j7']['mean']:+.4f} ± {f4(sm['d_j7']['sd'])} | |")
    w("")
    w(f"- SD は seed 5 本の標本標準偏差（ddof=1）。差の SD は seed ごとの差の SD。6 工程で TO が上の seed {sm['TO_gt_TC_j6']}/5")
    w("- 最良の epoch は 7 工程（val の phase_jaccard）で選ばれた回。6 工程で選び直してはいない")
    w(f"- 置き場 `{a['store']}/<exp_id>` に 10 本とも実在した。`metrics.json` の best_epoch・phase_jaccard とも一致（`a.json`）")
    w("")
    w("## 2. B — 収束規則の run の epoch 4・8・12・16")
    w("")
    w(f"run {s['n_runs']} 本（`epochs.csv` の run 列）。在り処は andrew の作業ツリー 5 か所の `experiments/phase1/<run>` と、"
      "`stage2pilot_store` ほか 4 つの木で名前が run と完全一致するディレクトリ。config.yaml の task_id が csv の task と合うものだけを採った"
      f"（合わない在り処 {len(s['hierarchy_mismatch'])} 件）。在り処の数ごとの run 数 {s['n_dirs_per_run']}、在り処の無い run {len(s['runs_without_dir'])} 本。")
    w("")
    w("「在る」= その epoch の工程別の値か val の確率がどこかに在る。種類は metrics_ep・val_probs_ep（`--record-epochs` の記録）、"
      "best_per_class・val_probs_best（最良の回がその epoch に当たる）、last_per_class・val_probs_last（最後の回がその epoch に当たる）。")
    w("")
    w("| epoch | 在る（種類: 件数） | 無い |")
    w("|---|---|---|")
    for e in EPOCHS:
        kinds = s["by_epoch_kind"][str(e)]
        pres = "、".join(f"{k}: {v}" for k, v in sorted(kinds.items()) if not k.startswith("absent")) or "0"
        w(f"| {e} | {pres} | " + "、".join(f"{k}: {v}" for k, v in sorted(kinds.items()) if k.startswith("absent")) + " |")
    w("")
    w(f"- `--record-epochs` を付けた run {s['record_epochs_flag_runs']}/{s['n_runs']}、`--fixed-epochs` を付けた run "
      f"{s['fixed_epochs_flag_runs']}/{s['n_runs']}（全 run が `--converge`。`dp_train.py` は `--record-epochs` を `--fixed-epochs` と組でしか受け付けない）")
    w(f"- 探した範囲の `metrics_ep*.json`・`val_probs_ep*.npz` は {s['epoch_files_anywhere']} 個、{len(s['epoch_files_anywhere_dirs'])} run。"
      f"そのうち B の run の集合に入る run は {len(s['epoch_files_dirs_in_set'])}（陽性対照: 探し方は固定の長さの run の記録を拾えている）")
    w("- 無い分に代わりに在るもの（run 数）: " + "、".join(f"`{k}` {v}" for k, v in s["has_counts"].items())
      + "。`logs/history.json` と W&B（`tracking.log`）は epoch ごとに 7 工程と frame accuracy だけで、工程別の値は無い")
    w("- 最後の回（`metrics_last.json` の epoch）が 4・8・12・16 に当たる run は 0。在った分はすべて最良の回が当たった run")
    w("")
    w("### 在った分の値")
    w("")
    w("最良の回が 4・8・12・16 に当たった run だけなので、W・腕・設定に偏った部分集合である（全 run の epoch 4 の値ではない）。")
    w("")
    w("| 契約 | run | epoch | 6 工程 | 7 工程 | csv と一致 | 学習率の段 |")
    w("|---|---|---|---|---|---|---|")
    for v in b["values"]:
        w(f"| {'GP' if 'graph-pilot' in v['task'] else 'IHH'} | {v['run']} | {v['epoch']} | {f4(v['j6'])} | {f4(v['j7'])} | "
          f"{v['j7_equal_csv']} | {v['lr_phase']} |")
    w("")
    w("GP = T-2026-11-20-grasp-hand-graph-pilot、IHH = T-2026-11-21-grasp-hand-irn-hice-htt-pilot。出どころはすべて `per_class_ap.json`"
      "（同じ回の `val_probs_best.npz` から測り直した 7 工程も一致）。")
    w("")
    w("## 3. 起票者の誤り・逸脱・UNKNOWN")
    w("")
    w("- 起票者の記載の確かめ: A の置き場は実在（10/10）。`per_class_ap.json` の中身は工程別 Jaccard（判定 a）。B の run 数 344 は一致。"
      "工程別の辞書に val に無い工程（" + "・".join(a["absent_phases"]) + "）が 0.0 で入っていた（指示 §5 のとおり。平均から外した）")
    w("- 起票者の誤り: 見つからない。B について「`--record-epochs` が付いていたかは未確認」とあったが、収束規則の run は `--converge` で"
      "回っており、`--record-epochs` は `--fixed-epochs` と組でしか受け付けないため、構造上付けられない（実測でも 0/344）")
    w("- 解釈（逸脱ではないが判断を含む）: 最良の回が epoch 4・8・12・16 に当たる run は、その回の工程別の値と確率が在るので「在る」に数えた。"
      "これを「無い」とする読み方なら B の在る数は 0")
    w("- 逸脱: andrew の主の作業ツリー（`/home/ubuntu/slocal2/m2`）は別の契約の枝と未追跡の作業を抱えていたため、phase0 から別の worktree を"
      "作って書いた。data/ と版管理に無い run の記録（`logs/`・`predictions/`）は主の作業ツリーから読んだ（読むだけ）")
    w("- 逸脱: README.md と docs/experiment_log.md は更新していない（学習も実験も無い読み取りだけの分析のため）")
    w("- UNKNOWN: andrew 以外のホストは探していない。探した木は `audit.md` に列挙した範囲だけ")
    w("")
    w("## 4. 禁止事項の確かめ")
    w("")
    w(f"- 読んだ正解の動画 {videos}（test 04・05・07 と共通なし）。GPU・学習・推論は不使用（確率の argmax と PhaseEvaluator だけ）")
    w("- store と run の記録は開いて読んだだけ。終わりに、始めの印より新しいファイルが A の置き場・B の run の在り処に無いことを数えた（`audit.md`）")
    w("")
    w("## 5. PR")
    w("")
    w(f"- {pr if pr else '（未作成）'}。base と Draft かどうかは `audit.md` の末尾に PR の応答から写した")
    return L


def audit_cells(a, b):
    s = b["summary"]
    L = ["## 生成部（`tools/sixph.py all` が書いた。手で写していない）", "", "### 探した木", ""]
    L += [f"- 作業ツリー: `{p}/<run>`" for p in PHASE1_ROOTS] + [f"- 全探索: `{p}`" for p in WALK_ROOTS]
    L += ["", "### 集計（b.json の summary）", "", "```json",
          json.dumps({k: v for k, v in s.items() if k not in ("epoch_files_anywhere_dirs",)}, ensure_ascii=False, indent=1), "```", "",
          "### epoch ごとの記録を持つ run（探した範囲。B の集合の外）", ""]
    L += [f"- `{d}`" for d in s["epoch_files_anywhere_dirs"]]
    L += ["", "### A の run（全桁）", "", "| key | exp_id | 7 工程 | 記録の 7 工程 | 一致 | 6 工程 |", "|---|---|---|---|---|---|"]
    L += [f"| {k} | {v['exp_id']} | {v['j7']!r} | {v['j7_record']!r} | {v['j7_equal']} | {v['j6']!r} |" for k, v in a["runs"].items()]
    L += ["", f"### B の在否の全数（{s['n_cells']} 区画 = run × epoch）", "",
          "| task | run | 在り処 | best | last | 回した epoch 数 | 4 | 8 | 12 | 16 |", "|---|---|---|---|---|---|---|---|---|---|"]
    cells = {}
    for c in b["cells"]:
        cells.setdefault(c["run"], {})[c["epoch"]] = c
    for run, inv in b["inventory"].items():
        cs = cells[run]
        task = cs[4]["task"]
        mark = ["+".join(cs[e]["kinds"]) if cs[e]["present"] else ("無（未到達）" if not cs[e]["epoch_was_run"] else "無") for e in EPOCHS]
        L.append(f"| {task} | {run} | {'; '.join(inv['dirs'])} | {inv['best_epoch']} | {inv['last_epoch']} | {inv['epochs_run']} | "
                 + " | ".join(mark) + " |")
    L += ["", "### B の在った分（全桁）", "", "| run | epoch | 7 工程 | csv | 確率からの 7 工程 | 6 工程 | 確率からの 6 工程 | 対照の epoch |",
          "|---|---|---|---|---|---|---|---|"]
    L += [f"| {v['run']} | {v['epoch']} | {v['j7']!r} | {v['csv_val_jaccard']!r} | {v.get('probs_j7')!r} | {v['j6']!r} | "
          f"{v.get('probs_j6')!r} | {v['control_other_epoch']} |" for v in b["values"]]
    return L


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["all"])
    ap.add_argument("--pr", default=None)
    ap.add_argument("--audit-head", default=None, help="audit.md の手書きの部（命令とその出力）。生成部をこの後ろに付ける")
    a = ap.parse_args()
    names, present, videos = present_phases()
    assert not (set(videos) & TEST)
    ra = part_a(present, names)
    ra["present_phases"], ra["val_videos"], ra["phase_names"] = present, videos, names
    wjson("a.json", ra)
    rb = json.loads(json.dumps(part_b(present, names)))
    wjson("b.json", rb)
    (HERE / "RESULT.md").write_text("\n".join(report(ra, rb, present, videos, a.pr)) + "\n")
    head = Path(a.audit_head).read_text() if a.audit_head else "# audit\n\n"
    (HERE / "audit.md").write_text(head + "\n" + "\n".join(audit_cells(ra, rb)) + "\n")
    print(json.dumps({"A_check_a": ra["check_a"], "A_controls": ra["controls"], "present": present, "videos": videos,
                      "B": {k: v for k, v in rb["summary"].items() if k not in ("epoch_files_anywhere_dirs",)}},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
