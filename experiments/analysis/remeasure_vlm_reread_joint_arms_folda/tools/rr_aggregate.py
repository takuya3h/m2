"""Task E: 集計と選定（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda、SPEC Task E・§7・§8、完了判定 h・i）。本体の .venv。

    .venv/bin/python …/rr_aggregate.py --out experiments/analysis/remeasure_vlm_reread_joint_arms_folda/aggregate.json

- 完了した run（O/runs/phase1、rr_plan.table）から、構成ごとに採った学習率の水準（rr_plan.choose）と seed ごとの値を集める。
  計算し直しの腕（R-E・R-H・R-C・R-HC）は前の契約で採った水準のまま（plan_inventory.json の rc1_recompute_scales）
- 工程の値は保存した val の確率から前の契約と同じ定義で計算し直し（前の契約の aggregate.phase_from_probs）、run の記録と一致するかも書く
- 検出の値は run の記録（前の契約の rc1_eval の pycocotools の値）
- 揺れの幅は二つ（plan_inventory.json の rules_written_before_results）。(1) Task A の 3（a_materials.json の wobble の除いた後）、
  (2) 本契約の同じ構成の seed 間の散らばり（全ての seed の値が全桁で同じ構成の組は一つに数える）
- 選定と予測の当たり外れは、測る前に書いた規則（SPEC §7・§8、前の契約の SPEC §9）で、値から機械で決める
- 完了判定 h: 始めた群の計画した run と完了した run の差。対照は記録を一件外した写し
- 完了判定 i: 上限の判定の記録（O/sched/decisions.jsonl）と、上限を一分にした写しでの判定し直し（rr_plan.replay）
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

import numpy as np
import rr_common as RR
import rr_plan as P

import aggregate as PA  # 前の契約の集計（phase_from_probs・stats・select_rc1。読むだけ）
import plan as PP       # 前の契約の計画（TO 単独の run の表。読むだけ）

SCHED = RR.O / "sched"
EMPTY_REF = {"vlm": "vlm_empty", "all-L1": "all-L1_empty", "d3": "d3_empty", "gr-L1": "gr-L1_empty", "gr-L2": "gr-L1_empty"}
SHUFFLE_REF = {"vlm_pred": "vlm_shuffle", "d3_pred": "d3_shuffle", "gr-L1_DGH": "gr-L1_DGH-S", "gr-L2_DGH": "gr-L2_DGH-S"}
EXCLUDE_SUFFIX = ("_empty", "_shuffle", "_DGH-S")


def stats(vals):
    return PA.stats(list(vals))


def table(epochs=RR.L_DEFAULT):
    """rr_plan.table のうち記録の揃った run だけ（走っている run と落ちた run の metrics.json は空の {}）。"""
    return {k: {sk: r for sk, r in cell.items() if r["metrics"]} for k, cell in P.table(epochs).items()}


def jst(t):
    return None if t is None else time.strftime("%Y-%m-%d %H:%M:%S JST", time.gmtime(t + 9 * 3600))


def jsonl(path):
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def prefix(name):
    return name.split("_", 1)[0]


def process_rows(t):
    rows = {}
    for gid, g in P.GROUPS.items():
        for c in g["configs"]:
            name = P.name_of(*c)
            cell = t.get(("joint", name), {})
            s = P.choose(cell)
            lr = {}
            for sc in P.SCALES:
                r = cell.get((P.scale_key(sc), 42))
                lr[str(P.scale_key(sc))] = None if r is None else {
                    "exp_id": r["exp_id"], "jaccard": r["metrics"]["phase_jaccard"], "best_epoch": r["metrics"]["best_epoch"],
                    "mark": P.marked(r["metrics"])}
            row = {"name": name, "group_id": gid, "n_signals": P.n_signals(c[0], c[1]), "lr_search_seed42": lr,
                   "chosen_scale": s, "runs": {}}
            if s is not None:
                for seed in P.P_SEEDS:
                    r = cell.get((P.scale_key(s), seed))
                    if r is None:
                        continue
                    pf = Path(r["dir"]) / "predictions/val_probs_best.npz"
                    m = PA.phase_from_probs(pf)
                    row["runs"][str(seed)] = {
                        "exp_id": r["exp_id"], "jaccard": m["phase_jaccard"], "jaccard_record": r["metrics"]["phase_jaccard"],
                        "record_matches": m["phase_jaccard"] == r["metrics"]["phase_jaccard"], "accuracy": m["phase_accuracy"],
                        "best_epoch": r["metrics"]["best_epoch"], "epochs": r["metrics"]["epochs"], "mark": P.marked(r["metrics"]),
                        "last_jaccard": r["metrics"]["last"]["phase_jaccard"], "init_jaccard": r["metrics"]["init_phase_jaccard"],
                        "init_max_abs_logit_diff_vs_head": r["metrics"]["init_max_abs_logit_diff_vs_head"],
                        "elapsed_seconds": r["metrics"]["elapsed_seconds"]}
            for k in ("jaccard", "accuracy"):
                row[k] = stats(v[k] for v in row["runs"].values())
            row["complete"] = len(row["runs"]) == len(P.P_SEEDS)
            row["unconverged_mark"] = any(v["mark"] for v in row["runs"].values())
            rows[name] = row
    return rows


def to_alone():
    prev = json.loads((RR.PREV_ANALYSIS / "aggregate.json").read_text())["process"]["TO 単独"]
    cell = PP.table().get(("head", "TO"), {})
    return prev, cell


def probs(path):
    with np.load(path) as d:
        return {k: d[k] for k in d.files}


def empty_vs_to(proc, to_cell):
    """SPEC Task D: 空の腕と TO 単独の、同じ seed で同じ水準の値（一致は求めない。差を書く）。"""
    out = []
    t = table()
    for name, row in proc.items():
        if not name.endswith("_empty"):
            continue
        for (sc, seed), r in sorted(t.get(("joint", name), {}).items()):
            h = to_cell.get((PP.scale_key(sc), seed))
            if h is None:
                continue
            pa, pb = probs(Path(r["dir"]) / "predictions/val_probs_best.npz"), probs(Path(h["dir"]) / "predictions/val_probs_best.npz")
            out.append({"empty": name, "scale": sc, "seed": seed, "empty_run": r["exp_id"], "to_run": h["exp_id"],
                        "empty_jaccard": r["metrics"]["phase_jaccard"], "to_jaccard": h["metrics"]["phase_jaccard"],
                        "diff": r["metrics"]["phase_jaccard"] - h["metrics"]["phase_jaccard"],
                        "empty_best_epoch": r["metrics"]["best_epoch"], "to_best_epoch": h["metrics"]["best_epoch"],
                        "val_probs_equal": set(pa) == set(pb) and all(np.array_equal(pa[k], pb[k]) for k in pa)})
    return out


def detection_rows(t, prev_det, recompute_scales):
    rows = {}
    for arm in P.RC1_RECOMPUTE + P.RC1_VLM:
        cell = t.get(("rc1", arm), {})
        s = recompute_scales[arm] if arm in P.RC1_RECOMPUTE else P.choose(cell)
        lr = {str(P.scale_key(sc)): (None if cell.get((P.scale_key(sc), 42)) is None else
                                     {"exp_id": cell[(P.scale_key(sc), 42)]["exp_id"], "mAP": cell[(P.scale_key(sc), 42)]["metrics"]["mAP"],
                                      "best_a": cell[(P.scale_key(sc), 42)]["metrics"]["best_a"]}) for sc in P.SCALES}
        pv = prev_det.get(arm, {})
        row = {"name": arm, "n_parts": P.RC1_PARTS[arm], "scale_rule": "前の契約で採った水準" if arm in P.RC1_RECOMPUTE else "三水準から選ぶ",
               "lr_search_seed42": lr, "chosen_scale": s, "runs": {},
               "prev": {"chosen_scale": pv.get("chosen_scale"), "mAP_mean": (pv.get("mAP") or {}).get("mean"),
                        "runs": {sd: {"mAP": x["mAP"], "best_a": x["best_a"], "best_epoch": x["best_epoch"]}
                                 for sd, x in (pv.get("runs") or {}).items()}}}
        if s is not None:
            for seed in P.D_SEEDS:
                r = cell.get((P.scale_key(s), seed))
                if r is None:
                    continue
                m = r["metrics"]
                row["runs"][str(seed)] = {"exp_id": r["exp_id"], "mAP": m["mAP"], "target_AP": m["target_AP"], "negctl_AP": m["negctl_AP"],
                                          "confusions": m["confusions"], "best_a": m["best_a"], "best_epoch": m["best_epoch"],
                                          "a_is_grid_min": m["best_a_is_grid_min"], "mark": P.marked(m),
                                          "train_seconds": m["train_seconds"], "elapsed_seconds": m["elapsed_seconds"],
                                          "per_class_AP": m["per_class_AP"]}
        for k in ("mAP", "target_AP", "negctl_AP", "confusions"):
            row[k] = stats(v[k] for v in row["runs"].values())
        row["complete"] = len(row["runs"]) == len(P.D_SEEDS)
        row["a_min_mark"] = any(v["a_is_grid_min"] for v in row["runs"].values())
        row["unconverged_mark"] = any(v["mark"] for v in row["runs"].values())
        row["diff_vs_prev"] = (None if row["mAP"]["mean"] is None or row["prev"]["mAP_mean"] is None
                               else row["mAP"]["mean"] - row["prev"]["mAP_mean"])
        rows[arm] = row
    return rows


def yardstick(rows, key, need):
    """seed が揃った構成の標本標準偏差の二乗平均の平方根。全ての seed の値が全桁で同じ構成の組は一つに数える。"""
    seen, sds, dup = {}, [], {}
    for n, r in rows.items():
        st = r[key]
        if not r.get("complete") or st.get("n") != need or st.get("sd") is None:
            continue
        sig = tuple(st["values"])
        if sig in seen:
            dup.setdefault(seen[sig], []).append(n)
            continue
        seen[sig] = n
        sds.append(st["sd"])
    return {"w": float(np.sqrt(np.mean(np.square(sds)))) if sds else None, "configs": len(sds), "duplicates": dup}


def compare(a_mean, b_mean, ws):
    if a_mean is None or b_mean is None:
        return {"diff": None, "status": "未測定"}
    d = a_mean - b_mean
    out = {"diff": d}
    for k, w in ws.items():
        out[k] = {"w": w, "inside": None if w is None else abs(d) <= w, "diff_over_w": None if not w else d / w}
    return out


def select_process(proc, to_mean):
    """SPEC §8。候補は前の契約の TO 単独と、空と入れ替えを除く本契約の腕（seed が揃ったもの）。"""
    cands = [("TO 単独", to_mean, 0)] + [(n, r["jaccard"]["mean"], r["n_signals"]) for n, r in proc.items()
                                          if r["complete"] and not n.endswith(EXCLUDE_SUFFIX)]
    best = max(round(v, 4) for _, v, _ in cands)
    tied = [c for c in cands if round(c[1], 4) == best]
    return sorted(tied, key=lambda c: (c[0] != "TO 単独", c[2], c[0]))[0][0], [c[0] for c in cands]


def predictions(reread, proc, det, prev_det, to_mean, ws_p, ws_d):
    pm = {n: r["jaccard"]["mean"] for n, r in proc.items() if r["complete"]}
    dm = {n: r["mAP"]["mean"] for n, r in det.items() if r["complete"]}
    out = {"1": {"text": "読み直しで読めるようになる件数は 1,895 件", "value": reread["newly_readable"],
                 "hit": reread["newly_readable"] == 1895}}
    out["2"] = {"text": "空の腕の主指標の平均は TO 単独の平均と揺れの幅の中で同じ",
                "pairs": {n: compare(pm.get(n), to_mean, ws_p) for n in ("vlm_empty", "all-L1_empty", "d3_empty", "gr-L1_empty")}}
    out["3"] = {"text": "VLM の予測と入れ替えの差は、工程塔でも再判定 1 でも揺れの幅の中",
                "pairs": {"vlm_pred - vlm_shuffle": compare(pm.get("vlm_pred"), pm.get("vlm_shuffle"), ws_p),
                          "R-V - R-Vs": compare(dm.get("R-V"), dm.get("R-Vs"), ws_d)}}
    out["4"] = {"text": "D3-L2 の予測と入れ替えの差、グラフの型の DGH と入れ替えの差は、どちらも揺れの幅の中",
                "pairs": {"d3_pred - d3_shuffle": compare(pm.get("d3_pred"), pm.get("d3_shuffle"), ws_p),
                          "gr-L1_DGH - gr-L1_DGH-S": compare(pm.get("gr-L1_DGH"), pm.get("gr-L1_DGH-S"), ws_p),
                          "gr-L2_DGH - gr-L2_DGH-S": compare(pm.get("gr-L2_DGH"), pm.get("gr-L2_DGH-S"), ws_p)}}
    out["5"] = {"text": "全部の予測と空の差は揺れの幅の中",
                "pairs": {"all-L1_pred-rescored - all-L1_empty": compare(pm.get("all-L1_pred-rescored"), pm.get("all-L1_empty"), ws_p)}}
    hc = det.get("R-HC", {})
    a_vals = [v["best_a"] for v in hc.get("runs", {}).values()]
    prev_hc = (prev_det.get("R-HC") or {}).get("mAP", {}).get("mean")
    out["6"] = {"text": "R-HC で選ばれる a は 0.25 より小さく、R-HC の mAP は前の契約の値以上",
                "best_a": a_vals, "a_below_0.25": (all(a < 0.25 for a in a_vals) if hc.get("complete") else None),
                "mAP_mean": hc.get("mAP", {}).get("mean"), "prev_mAP_mean": prev_hc,
                "mAP_at_least_prev": (hc["mAP"]["mean"] >= prev_hc if hc.get("complete") else None)}
    out["6"]["hit"] = (None if out["6"]["a_below_0.25"] is None else out["6"]["a_below_0.25"] and out["6"]["mAP_at_least_prev"])
    for k in ("2", "3", "4", "5"):   # 「揺れの幅の中」の予測。揺れの幅ごとに、測れた対が全て中なら当たり
        res = {}
        for wk in list(ws_p):
            got = [c[wk]["inside"] for c in out[k]["pairs"].values() if c.get("diff") is not None and wk in c]
            res[wk] = None if not got else all(got)
        out[k]["hit_by_yardstick"] = res
        out[k]["unmeasured"] = [n for n, c in out[k]["pairs"].items() if c.get("diff") is None]
    return out


def planned_vs_done(t, proc, det, started):
    planned, done = set(), set()
    for key, cell in t.items():
        for (sc, seed), _ in cell.items():
            done.add((key[0], key[1], sc, seed))
    for gid in started:
        for c in P.GROUPS[gid]["configs"]:
            n = P.name_of(*c)
            for sc in P.SCALES:
                planned.add(("joint", n, P.scale_key(sc), 42))
            s = proc[n]["chosen_scale"]
            if s is not None:
                for seed in P.P_SEEDS[1:]:
                    planned.add(("joint", n, P.scale_key(s), seed))
    for arm, r in det.items():
        if arm in P.RC1_VLM:
            for sc in P.SCALES:
                planned.add(("rc1", arm, P.scale_key(sc), 42))
            if r["chosen_scale"] is not None:
                planned.add(("rc1", arm, P.scale_key(r["chosen_scale"]), 123))
        else:
            for seed in P.D_SEEDS:
                planned.add(("rc1", arm, P.scale_key(r["chosen_scale"]), seed))
    return planned, done


def predictions_index(*tables):
    """SPEC §2: 全 run の、選んだ epoch の val の予測と epoch ごとの val の指標の経路と hash（repo の外）。"""
    from rr_common import C
    out = {}
    for t in tables:
        for key, cell in t.items():
            for (sc, seed), r in sorted(cell.items()):
                d, m = Path(r["dir"]), r["metrics"]
                pred = d / ("predictions/val_probs_best.npz" if key[0] == "joint" else "predictions/val_q_best.npy")
                hist = d / "logs/history.json"
                out[r["exp_id"]] = {"config": key[1], "scale": sc, "seed": seed, "epochs": m["epochs"], "dir": str(d),
                                    "val_pred_best": str(pred),
                                    "val_pred_best_sha256": m.get("val_probs_best_sha256") or m.get("val_q_best_sha256"),
                                    "val_pred_best_sha256_matches": C.sha256(pred) == (m.get("val_probs_best_sha256") or m.get("val_q_best_sha256")),
                                    "history": str(hist), "history_sha256": C.sha256(hist)}
    return {"task_id": RR.TASK_ID, "n_runs": len(out), "all_hashes_match": all(v["val_pred_best_sha256_matches"] for v in out.values()),
            "runs": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    inv = json.loads((RR.ANALYSIS / "plan_inventory.json").read_text())
    wob = json.loads((RR.ANALYSIS / "a_materials.json").read_text())["wobble"]
    reread = json.loads((RR.ANALYSIS / "b_vlm_reread.json").read_text())
    prev = json.loads((RR.PREV_ANALYSIS / "aggregate.json").read_text())
    t = table()
    proc = process_rows(t)
    to_prev, to_cell = to_alone()
    to_mean = to_prev["jaccard"]["mean"]
    det = detection_rows(t, prev["detection"], inv["rc1_recompute_scales"])
    y_p, y_d = yardstick(proc, "jaccard", 3), yardstick(det, "mAP", 2)
    ws_p = {"w_taskA3": wob["process"]["w_after"], "w_this": y_p["w"]}
    ws_d = {"w_taskA3": wob["detection"]["w_after"], "w_this": y_d["w"]}
    # 差: TO 単独・空の腕・入れ替えの腕
    for n, r in proc.items():
        m = r["jaccard"]["mean"] if r["complete"] else None
        acc = r["accuracy"]["mean"] if r["complete"] else None
        r["vs_to"] = compare(m, to_mean, ws_p)
        r["vs_to_accuracy"] = None if acc is None else acc - to_prev["accuracy"]["mean"]
        er = EMPTY_REF.get(prefix(n))
        r["vs_empty"] = None if er is None or er == n else {"ref": er, **compare(m, proc[er]["jaccard"]["mean"] if proc[er]["complete"] else None, ws_p)}
        sr = SHUFFLE_REF.get(n)
        r["vs_shuffle"] = None if sr is None else {"ref": sr, **compare(m, proc[sr]["jaccard"]["mean"] if proc[sr]["complete"] else None, ws_p)}
    sel_p, cands_p = select_process(proc, to_mean)
    rc1_values = {n: {"mAP": r["mAP"]["mean"], "complete": r["complete"]} for n, r in det.items() if r["mAP"]["mean"] is not None}
    # 候補（§9）のうち一つでも seed が揃っていなければ、揃った腕だけで選ぶと結果が変わりうるので「未定」とする
    rc1_incomplete = [n for n in PA.RC1_CANDIDATES if n in det and not det[n]["complete"]]
    sel_d = "未定" if rc1_incomplete else PA.select_rc1(rc1_values)
    sel_row = proc.get(sel_p)
    co_primary = None
    if sel_row is not None:
        co_primary = {"jaccard_vs_to": sel_row["vs_to"]["diff"], "accuracy_vs_to": sel_row["vs_to_accuracy"],
                      "opposite": (sel_row["vs_to"]["diff"] or 0) * (sel_row["vs_to_accuracy"] or 0) < 0}
    dec = jsonl(SCHED / "decisions.jsonl")
    ev = jsonl(SCHED / "events.jsonl")
    started = sorted({r["group_id"] for r in dec if r["kind"] == "group" and r.get("start")})
    not_started = [{"group_id": g, "name": P.GROUPS[g]["name"], "configs": [P.name_of(*c) for c in P.GROUPS[g]["configs"]],
                    "status": "未測定"} for g in P.GROUPS if g not in started]
    planned, done = planned_vs_done(t, proc, det, started)
    h = {"planned": len(planned), "done_matching": len(planned & done), "planned_not_done": sorted(map(list, planned - done)),
         "done_not_planned": sorted(map(list, done - planned)), "not_started_groups": not_started}
    h["pass"] = not (planned - done) and all(g in started or any(x["group_id"] == g for x in not_started) for g in P.GROUPS)
    if planned & done:
        drop = sorted(planned & done)[0]
        h["control"] = {"removed": list(drop), "planned_not_done": len(planned - (done - {drop}))}
    t0 = next((r["t0"] for r in dec if r["kind"] == "group" and r.get("t0")), None)
    starts = [e for e in ev if e["kind"] == "start"]
    t0 = t0 or (min(e["t"] for e in starts) if starts else None)
    # 最初の群の判定は T0（最初の run の起動）より前に記録したので t0 が空。判定し直しには実際の T0 を入れる
    dec_t0 = [{**r, "t0": r.get("t0") or t0} for r in dec]
    d_end = max((e["t"] for e in ev if e["kind"] == "end" and e["task"] == "D"), default=None)
    c_end = max((e["t"] for e in ev if e["kind"] == "end" and e["task"] == "C"), default=None)
    i = {"decisions": [r for r in dec if r["kind"] in ("group", "x2", "x2_group", "marks", "x2_result")],
         "t0": t0, "t0_jst": jst(t0), "deadline_jst": jst(t0 + P.CAP_SECONDS) if t0 else None,
         "task_d_last_end_jst": jst(d_end), "task_c_last_end_jst": jst(c_end),
         "task_d_over_cap_seconds": None if d_end is None or t0 is None else max(0.0, d_end - (t0 + P.CAP_SECONDS)),
         "replay_cap": P.replay(dec_t0, P.CAP_SECONDS), "replay_1min": P.replay(dec_t0, 60)}
    i["pass"] = all(r.get("first") or (r.get("estimate_seconds") is not None and r.get("basis_seconds")) or r.get("reason")
                    for r in dec if r["kind"] == "group")
    i["replay_matches_record"] = [x["start"] for x in i["replay_cap"]] == [r["start"] for r in dec if r["kind"] == "group"]
    i["control_1min_stops_from_group2"] = all(not x["start"] for x in i["replay_1min"][1:]) and i["replay_1min"][0]["start"]
    dur = {"D": [e["seconds"] for e in ev if e["kind"] == "end" and e["task"] == "D" and e["rc"] == 0],
           "C": [e["seconds"] for e in ev if e["kind"] == "end" and e["task"] == "C" and e["rc"] == 0]}
    failed = [e for e in ev if e["kind"] == "end" and e["rc"] != 0]
    t2 = table(2 * RR.L_DEFAULT)
    x2_runs = [{"config": k[1], "scale": sc, "seed": seed, "exp_id": r["exp_id"], "jaccard": r["metrics"]["phase_jaccard"],
                "best_epoch": r["metrics"]["best_epoch"], "mark": P.marked(r["metrics"])}
               for k, cell in t2.items() for (sc, seed), r in sorted(cell.items())]
    res = {"task_id": RR.TASK_ID, "reread": {k: reread[k] for k in ("rows", "failures_v0", "failures_v1", "newly_readable",
                                                                     "newly_readable_by_old_reason", "newly_readable_tower",
                                                                     "newly_failing")},
           "yardstick": {"process": {**y_p, "w_taskA3": ws_p["w_taskA3"], "w_taskA3_before": wob["process"]["w_before"]},
                         "detection": {**y_d, "w_taskA3": ws_d["w_taskA3"]}},
           "to_alone": {"mean": to_mean, "sd": to_prev["jaccard"]["sd"], "accuracy_mean": to_prev["accuracy"]["mean"],
                        "chosen_scale": to_prev["chosen_scale"], "runs": to_prev["runs"], "lr_search_seed42": to_prev["lr_search_seed42"]},
           "process": proc, "empty_vs_to_same_seed_scale": empty_vs_to(proc, to_cell),
           "detection": det, "r0": prev["detection"]["R0"]["mAP"]["mean"],
           "selection": {"process": sel_p, "process_candidates": cands_p, "process_co_primary": co_primary, "rc1": sel_d, "rc1_incomplete_candidates": rc1_incomplete,
                         "rc1_prev": prev["selection"]["rc1"],
                         "r_all_beats_r_hc": (None if not (det["R-all"]["complete"] and det["R-HC"]["complete"])
                                              else det["R-all"]["mAP"]["mean"] > det["R-HC"]["mAP"]["mean"])},
           "predictions": predictions(reread, proc, det, prev["detection"], to_mean, ws_p, ws_d),
           "unconverged": {"process": [n for n, r in proc.items() if r["unconverged_mark"]],
                           "detection": [n for n, r in det.items() if r["unconverged_mark"]], "x2_runs": x2_runs},
           "a_min_marks": [n for n, r in det.items() if r["a_min_mark"]],
           "h": h, "i": i, "started_groups": started,
           "durations": {k: {"n": len(v), "median": statistics.median(v) if v else None, "min": min(v, default=None),
                             "max": max(v, default=None)} for k, v in dur.items()},
           "failed_runs": failed}
    RR.write_json(a.out, res)
    RR.write_json(Path(a.out).parent / "predictions_index.json", predictions_index(t, t2))
    print("selection", res["selection"])
    print("yardstick", ws_p, ws_d, y_p["duplicates"], y_d["duplicates"])
    for n, r in proc.items():
        print(f"{n:<24} s={r['chosen_scale']} n={r['jaccard']['n']} mean={r['jaccard']['mean']} sd={r['jaccard']['sd']} mark={r['unconverged_mark']}")
    for n, r in det.items():
        print(f"{n:<6} s={r['chosen_scale']} mAP={r['mAP']['mean']} prev={r['prev']['mAP_mean']} a={[v['best_a'] for v in r['runs'].values()]}")
    print("h", {k: h[k] for k in ("planned", "done_matching", "pass")}, "i", i["pass"], i["control_1min_stops_from_group2"])


if __name__ == "__main__":
    main()
