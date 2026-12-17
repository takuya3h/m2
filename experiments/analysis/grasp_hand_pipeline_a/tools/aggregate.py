"""集計と選定（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio、SPEC §6・§8・§10 の i・j、Task E）。本体の .venv。CPU だけを使う。

    .venv/bin/python …/aggregate.py [--partial]

- 完了した run（O/runs/phase1）から、構成ごとに採った学習率の水準（plan.choose）と、その水準の seed ごとの値を集める
- 工程の値は保存した val の確率から計算し直す（12-07 の aggregate.phase_from_probs と同じ）。run の記録の値と一致するかも記録する
- 検出の値は run の記録（rc1_eval の pycocotools の値）。R0 は b_ctrl_e.json の元の値
- 物差し（12-07 と同じ計算）: 構成ごとの seed 間の SD（ddof 1）を、seed が揃った構成でプールした sqrt(mean(SD²))。工程は 3 seed、検出は 2 seed
- 選定（6 章。結果を見てから規則を足さない）: values.json の値から select_rc1・select_all で選ぶ。完了判定 j はやり直して同じになること、
  対照として値を一つ書き換えた写しで結果が変わること
- 完了判定 i: 計画（plan_inventory.json）から作った run の集合と、完了した run の集合の差。対照として記録を一件外した写しで差が一件になること
- 未収束の印で群を二倍で回し直したとき（x2_decisions.json）は、その群は二倍の run で集計する
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import gp_common as G
import numpy as np
import plan as P
import rc_common as R
from gp_common import C

DRESSING = "dressing"
RC1_CANDIDATES = ("R-E", "R-Ha", "R-Hb", "R-Hab")
RC1_PARTS = {"R-E": 1, "R-Ha": 2, "R-Has": 2, "R-Hb": 2, "R-Hbs": 2, "R-Hab": 3}
ALL_T = {"T1": "pred_D0r", "T2": "pred", "T3": "pred_D0r", "T4": "pred_resc"}
ALL_M = {"M1": "pred", "M2": "pred", "M3": "pred", "M4": "pred"}
ANDREW_TO = 0.8705                     # 12-07 の TO 単独（andrew、3 seed の平均）。12-07 の RESULT の値
ANDREW_AGG = G.ROOT / "experiments/analysis/reclass1_offline_ptower_folda/aggregate.json"   # 12-07 の集計（repo の写し。読むだけ）
_VAL = None


def val_labels():
    global _VAL
    if _VAL is None:
        _VAL = {v: y for v, _, y in C.phase_sequences(C.fold_a()["val"])}
    return _VAL


def phase_from_probs(path):
    names = R.phase_names()
    with np.load(path) as d:
        probs = {k: d[k] for k in d.files}
    ys = val_labels()
    assert set(probs) == set(ys), (sorted(probs), sorted(ys))
    m = R.phase_eval({v: probs[v].argmax(1) for v in ys}, ys)
    allg = np.concatenate([ys[v] for v in sorted(ys)])
    present = [names[c] for c in range(len(names)) if (allg == c).any()]
    pc = m["phase_per_class_jaccard"]
    m["macro_jaccard_no_dressing"] = float(np.mean([pc[n] for n in present if n != DRESSING]))
    m["per_video_mean_jaccard"] = float(np.mean([m["per_video"][v]["phase_jaccard"] for v in sorted(ys)]))
    return m


def stats(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"n": 0, "mean": None, "sd": None, "range": None}
    return {"n": len(vals), "mean": float(np.mean(vals)), "sd": float(np.std(vals, ddof=1)) if len(vals) > 1 else None,
            "range": float(max(vals) - min(vals)), "values": vals}


def name_of(key):
    if key[0] == "head":
        return "TO"
    if key[0] == "rc1":
        return key[1] + ("" if key[2] is None else f"_{key[2]}")
    _, scope, g, arm, L, allc = key
    return f"{scope}/{g}{'' if L is None else f'-L{L}'}{'' if allc is None else '-' + allc}/{arm}"


def process_rows(t):
    rows = {}
    for key, cell in t.items():
        if key[0] not in ("head", "ph"):
            continue
        s = P.choose(cell)
        lr = {str(sc): (cell.get((P.scale_key(sc), 42)) or {}).get("metrics", {}).get("phase_jaccard") for sc in P.SCALES}
        row = {"name": name_of(key), "key": [str(k) for k in key], "lr_search_seed42": lr, "chosen_scale": s, "runs": {}}
        if key[0] == "ph":
            row.update({"scope": key[1], "group": key[2], "arm": key[3], "L": key[4], "all": key[5]})
        if s is not None:
            for seed in P.P_SEEDS:
                r = cell.get((P.scale_key(s), seed))
                if r is None:
                    continue
                m = phase_from_probs(Path(r["dir"]) / "predictions/val_probs_best.npz")
                row["runs"][seed] = {"exp_id": r["exp_id"], "jaccard": m["phase_jaccard"], "jaccard_record": r["metrics"]["phase_jaccard"],
                                     "record_matches": m["phase_jaccard"] == r["metrics"]["phase_jaccard"],
                                     "accuracy": m["phase_accuracy"], "no_dressing": m["macro_jaccard_no_dressing"],
                                     "per_video_mean": m["per_video_mean_jaccard"], "best_epoch": r["metrics"]["best_epoch"],
                                     "epochs": r["metrics"]["epochs"], "mark": P.marked(r["metrics"]),
                                     "last_jaccard": r["metrics"]["last"]["phase_jaccard"],
                                     "init_diff": r["metrics"].get("init_max_abs_logit_diff_vs_head"),
                                     "elapsed": r["metrics"].get("elapsed_seconds")}
        for k in ("jaccard", "accuracy", "no_dressing", "per_video_mean"):
            row[k] = stats([v[k] for v in row["runs"].values()])
        row["complete"] = len(row["runs"]) == len(P.P_SEEDS)
        row["unconverged_mark"] = any(v["mark"] for v in row["runs"].values())
        rows[row["name"]] = row
    return rows


def detection_rows(t, r0):
    rows = {"R0": {"name": "R0", "complete": True, "mAP": {"n": 1, "mean": r0["mAP"]}, "target_AP": {"mean": r0["target_AP"]},
                   "negctl_AP": {"mean": r0["negctl_AP"]}, "confusions": {"mean": r0["confusions"]},
                   "per_class_AP": r0["per_class_AP"], "note": "付け直さない（検出塔の元の val の値）"}}
    for key, cell in t.items():
        if key[0] != "rc1" or key[2] is not None:
            continue
        s = P.choose(cell)
        lr = {str(sc): (cell.get((P.scale_key(sc), 42)) or {}).get("metrics", {}).get("mAP") for sc in P.SCALES}
        row = {"name": key[1], "lr_search_seed42": lr, "chosen_scale": s, "n_parts": RC1_PARTS[key[1]], "runs": {}}
        if s is not None:
            for seed in P.D_SEEDS:
                r = cell.get((P.scale_key(s), seed))
                if r is None:
                    continue
                m = r["metrics"]
                row["runs"][seed] = {"exp_id": r["exp_id"], "dir": r["dir"], "mAP": m["mAP"], "target_AP": m["target_AP"],
                                     "negctl_AP": m["negctl_AP"], "confusions": m["confusions"], "best_a": m["best_a"],
                                     "best_s": m.get("best_s"), "best_epoch": m["best_epoch"], "mark": P.marked(m),
                                     "per_class_AP": m["per_class_AP"], "elapsed": m.get("elapsed_seconds")}
        for k in ("mAP", "target_AP", "negctl_AP", "confusions"):
            row[k] = stats([v[k] for v in row["runs"].values()])
        row["complete"] = len(row["runs"]) == len(P.D_SEEDS)
        row["unconverged_mark"] = any(v["mark"] for v in row["runs"].values())
        rows[key[1]] = row
    return rows


def crossfit_rows(t):
    out = {}
    for key, cell in t.items():
        if key[0] == "rc1" and key[2] is not None:
            for (sc, seed), r in cell.items():
                m = r["metrics"]
                out[r["exp_id"]] = {"arm": key[1], "half": key[2], "scale": sc, "seed": seed, "mAP_val_record": m["mAP"],
                                    "best_a": m["best_a"], "best_epoch": m["best_epoch"], "other_half": m.get("other_half"),
                                    "rows_other_half": m.get("train_rows_other_half"), "mark": P.marked(m)}
    return out


def select_rc1(values):
    """6 章: 候補 R-E・R-Ha・R-Hb・R-Hab。seed の平均の val の mAP が最も高いもの。同点（小数第 4 位まで同じ）は足した部品が少ないもの、次に並びの早いもの。"""
    cands = [(a, values[a]) for a in RC1_CANDIDATES if a in values and values[a]["complete"]]
    if len(cands) < len(RC1_CANDIDATES):
        return None
    best = max(round(x["mAP"], 4) for _, x in cands)
    tied = [a for a, x in cands if round(x["mAP"], 4) == best]
    return sorted(tied, key=lambda a: (RC1_PARTS[a], RC1_CANDIDATES.index(a)))[0]


def select_all(values, scope):
    """6 章: 学習範囲ごとに T1〜T4 の予測（3.4 の点数を使うもの。T2 は予測）の主指標が最も高い 1 つと、M1〜M4 の予測の最も高い 1 つ。同点は記号の早いもの。"""
    def best(table):
        c = [(g, values.get(f"{scope}/{g}/{arm}")) for g, arm in table.items()]
        if any(v is None or not v["complete"] for _, v in c):
            return None
        top = max(v["jaccard"] for _, v in c)
        return sorted(g for g, v in c if v["jaccard"] == top)[0]
    t, m = best(ALL_T), best(ALL_M)
    return None if t is None or m is None else t + m


def andrew_to(proc):
    """12-07（andrew）の TO 単独の seed ごとの値と、本契約（bengio）の値を全桁で比べる（SPEC §5 の比較）。"""
    a = json.loads(ANDREW_AGG.read_text())["process"]["TO 単独"]
    mine = proc.get("TO", {}).get("runs", {})
    out = {"andrew_chosen_scale": a["chosen_scale"], "andrew_mean": a["jaccard"]["mean"], "seeds": {}}
    for seed, v in a["runs"].items():
        b = mine.get(int(seed))
        out["seeds"][seed] = {"andrew": v["jaccard"], "andrew_exp_id": v["exp_id"], "bengio": None if b is None else b["jaccard"],
                              "equal": None if b is None else b["jaccard"] == v["jaccard"]}
    return out


def yardstick(rows, key, need):
    sds = [r[key]["sd"] for r in rows.values() if r.get("complete") and r[key].get("n") == need and r[key]["sd"] is not None]
    return (float(np.sqrt(np.mean(np.square(sds)))) if sds else None), len(sds)


def yardstick_unique(rows, key, need):
    """記述だけ（物差しは yardstick のまま）: seed ごとの値の組が全桁で同じ構成（同じ計算になる空の腕など）を一つに数えた場合。"""
    seen = {}
    for n, r in rows.items():
        if r.get("complete") and r[key].get("n") == need and r[key]["sd"] is not None:
            seen.setdefault(tuple(r[key]["values"]), []).append(n)
    sds = [float(np.std(list(v), ddof=1)) for v in seen]
    return {"w": float(np.sqrt(np.mean(np.square(sds)))) if sds else None, "configs": len(sds),
            "duplicates": [names for names in seen.values() if len(names) > 1]}


def planned_runs(proc, det, all_sel, x2):
    planned = set()
    inv = json.loads((G.ANALYSIS / "plan_inventory.json").read_text())
    for row in inv["configs"]:
        g = row["group"]
        if g == "rc1-cf" or not row.get("scales"):
            continue
        if g == "rc1":
            name, rr, seeds = row["config"], det.get(row["config"]), P.D_SEEDS
            ep = 2 * G.L_DEFAULT if "rc1:det" in x2 else G.L_DEFAULT
        elif g == "head":
            name, rr, seeds, ep = "TO", proc.get("TO"), P.P_SEEDS, G.L_DEFAULT
        else:
            scope = row["scope"]
            g2, arm = row["config"].split("_", 1)
            if g == "ALL":
                if all_sel.get(scope) is None:
                    continue
                g2 = f"ALL-{all_sel[scope]}"
            name = f"{scope}/{g2}/{arm}"
            rr, seeds = proc.get(name), P.P_SEEDS
            ep = 2 * G.L_DEFAULT if f"{row['group']}:{scope}" in x2 else G.L_DEFAULT
        for s in P.SCALES:
            planned.add((name, P.scale_key(s), 42, ep))
        if rr and rr.get("chosen_scale") is not None:
            for seed in seeds[1:]:
                planned.add((name, P.scale_key(rr["chosen_scale"]), seed, ep))
    return planned


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(G.ANALYSIS))
    ap.add_argument("--partial", action="store_true")
    a = ap.parse_args()
    out = Path(a.out_dir)
    x2 = json.loads((G.ANALYSIS / "x2_decisions.json").read_text()) if (G.ANALYSIS / "x2_decisions.json").exists() else {}
    t, t2 = P.table(), P.table(2)
    one_x, one_x_rc1 = {}, {}
    for spec in x2:                               # 群:学習範囲 を二倍の run に差し替える（一倍は参考に残す）
        g, scope = spec.split(":")
        if g == "rc1":                            # 再判定 1 の群（交差適合を含む）
            for key in [k for k in t if k[0] == "rc1"]:
                one_x_rc1[key] = t.pop(key)
            for key in [k for k in t2 if k[0] == "rc1"]:
                t[key] = t2[key]
            continue
        for key in [k for k in t if k[0] == "ph" and k[1] == scope and k[2] == g]:
            one_x[key] = t.pop(key)
        for key in [k for k in t2 if k[0] == "ph" and k[1] == scope and k[2] == g]:
            t[key] = t2[key]
    x2_runs = []
    t1 = P.table()
    for key, cell in t2.items():
        for (s, seed), r in sorted(cell.items()):
            r1 = t1.get(key, {}).get((s, seed))
            m2, m1 = P.main_metric(r["metrics"]), (None if r1 is None else P.main_metric(r1["metrics"]))
            x2_runs.append({"config": name_of(key), "scale": s, "seed": seed, "2x_run": r["exp_id"], "2x": m2,
                            "2x_best_epoch": r["metrics"]["best_epoch"], "1x_run": None if r1 is None else r1["exp_id"], "1x": m1,
                            "1x_best_epoch": None if r1 is None else r1["metrics"]["best_epoch"],
                            "2x_better": None if m1 is None else m2 > m1})
    r0 = json.loads((G.ANALYSIS / "b_ctrl_e.json").read_text())["original_saved_top300"]
    proc = process_rows(t)
    det = detection_rows(t, r0)
    w_p, n_p = yardstick(proc, "jaccard", 3)
    w_d, n_d = yardstick(det, "mAP", 2)
    values = {"process": {n: {"jaccard": r["jaccard"]["mean"], "accuracy": r["accuracy"]["mean"], "complete": r["complete"]}
                          for n, r in proc.items() if r["jaccard"]["mean"] is not None},
              "detection": {n: {"mAP": r["mAP"]["mean"], "complete": r["complete"]} for n, r in det.items()
                            if r["mAP"]["mean"] is not None and n != "R0"}}
    sel = {"rc1": select_rc1(values["detection"]), "all": {s: select_all(values["process"], s) for s in P.SCOPES}}
    v2 = json.loads(json.dumps(values))
    reselect = {"rc1": select_rc1(v2["detection"]), "all": {s: select_all(v2["process"], s) for s in P.SCOPES}}
    ctl = {}
    if sel["rc1"] is not None:
        v = copy.deepcopy(values["detection"])
        v[sel["rc1"]]["mAP"] -= 1.0
        ctl["rc1"] = {"changed_value": sel["rc1"], "reselected": select_rc1(v), "changes": select_rc1(v) != sel["rc1"]}
    for s in P.SCOPES:
        if sel["all"][s] is not None:
            v = copy.deepcopy(values["process"])
            tname = f"{s}/{sel['all'][s][:2]}/{ALL_T[sel['all'][s][:2]]}"
            v[tname]["jaccard"] -= 1.0
            ctl[f"all_{s}"] = {"changed_value": tname, "reselected": select_all(v, s), "changes": select_all(v, s) != sel["all"][s]}
    G.write_json(out / "values.json", values)
    res = {"task_id": G.TASK_ID, "partial": a.partial,
           "yardstick": {"process_w": w_p, "process_configs": n_p, "detection_w": w_d, "detection_configs": n_d,
                         "12-07_process_w": 0.0224, "12-07_detection_w": 0.0014,
                         "process_unique": yardstick_unique(proc, "jaccard", 3), "detection_unique": yardstick_unique(det, "mAP", 2)},
           "andrew_TO": ANDREW_TO, "andrew_TO_runs": andrew_to(proc), "x2_decisions": x2, "x2_runs": x2_runs,
           "selection": sel, "j": {"reselect_same": reselect == sel, "reselect": reselect, "control": ctl},
           "crossfit": crossfit_rows(t), "process": proc, "detection": det,
           "process_1x_reference": process_rows(one_x) if one_x else {},
           "detection_1x_reference": detection_rows(one_x_rc1, r0) if one_x_rc1 else {},
           "crossfit_1x_reference": crossfit_rows(one_x_rc1) if one_x_rc1 else {}}
    planned = planned_runs(proc, det, sel["all"], x2)
    done = set()
    for key, cell in {**t}.items():
        if key[0] == "rc1" and key[2] is not None:
            continue
        for (s, seed), r in cell.items():
            done.add((name_of(key), s, seed, int(r["cfg"]["epochs"])))
    res["i"] = {"planned": len(planned), "done_matching": len(planned & done), "planned_not_done": sorted(map(list, planned - done)),
                "done_not_planned": sorted(map(list, done - planned))}
    if planned & done:
        drop = sorted(planned & done)[0]
        res["i"]["control"] = {"removed": list(drop), "planned_not_done": len(planned - (done - {drop}))}
    G.write_json(out / "aggregate.json", res)
    print("selection", sel, "j", res["j"]["reselect_same"], ctl)
    print("yardstick process", w_p, n_p, "detection", w_d, n_d)
    for n, r in sorted(det.items()):
        print(f"{n:<8} mAP={r['mAP'].get('mean')} n={r['mAP'].get('n')} target={r['target_AP'].get('mean')} "
              f"neg={r['negctl_AP'].get('mean')} lr42={r.get('lr_search_seed42')} scale={r.get('chosen_scale')}")
    for n, r in sorted(proc.items()):
        j = r["jaccard"]
        print(f"{n:<28} scale={r['chosen_scale']} n={j['n']} mean={j['mean']} sd={j['sd']} mark={r['unconverged_mark']}")
    print("i: planned", len(planned), "done", len(planned & done), "missing", len(planned - done), "extra", len(done - planned))


if __name__ == "__main__":
    main()
