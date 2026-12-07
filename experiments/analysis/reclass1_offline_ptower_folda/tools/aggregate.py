"""Task G: 集計と選定（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §2・§6 Task G・§8・§9、完了判定 i・j）。本体の .venv。

    .venv/bin/python …/aggregate.py --out-dir experiments/analysis/reclass1_offline_ptower_folda [--partial]

- 完了した run（O/runs/phase1）から、構成ごとに採った学習率の水準（plan.choose）と、その水準の seed ごとの値を集める
- 工程の値は保存した val の確率から SPEC §2.1 の定義で計算し直す（val の二本をまとめて一回、val の正解に在る工程だけで平均）。
  run の記録の値と一致するかも記録する。併記: frame accuracy、動画ごとの値の平均、dressing を除いた平均、工程ごとの Jaccard
- 検出の値は run の記録（rc1_eval の pycocotools の値）
- 選定（§9。結果を見てから規則を足さない）: values.json に保存した値から select_* で選ぶ。完了判定 j は同じ値から選び直して
  同じ構成になること、対照として値を一つ書き換えた写しで結果が変わること
- 完了判定 i: 計画した構成（plan_inventory.json）から作った run の集合と、完了した run の集合の差。省いた組は一覧に在ること
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import numpy as np
import plan as P
import rc_common as R
from rc_common import C

DRESSING = "dressing"
RC1_CANDIDATES = ("R-E", "R-H", "R-C", "R-HC", "R-V", "R-all")
RC1_PARTS = {"R-E": 1, "R-H": 2, "R-Hs": 2, "R-C": 2, "R-HC": 3, "R-V": 2, "R-Vs": 2, "R-all": 4}
_VAL_LABELS = None


def val_labels():
    global _VAL_LABELS
    if _VAL_LABELS is None:
        _VAL_LABELS = {v: y for v, _, y in C.phase_sequences(C.fold_a()["val"])}
    return _VAL_LABELS


def phase_from_probs(path):
    names = R.phase_names()
    with np.load(path) as d:
        probs = {k: d[k] for k in d.files}
    ys = val_labels()
    assert set(probs) == set(ys), (sorted(probs), sorted(ys))
    pred = {v: probs[v].argmax(1) for v in ys}
    m = R.phase_eval(pred, ys)
    allg = np.concatenate([ys[v] for v in sorted(ys)])
    present = [names[c] for c in range(len(names)) if (allg == c).any()]
    pc = m["phase_per_class_jaccard"]
    m["macro_jaccard_no_dressing"] = float(np.mean([pc[n] for n in present if n != DRESSING]))
    m["per_video_mean_jaccard"] = float(np.mean([m["per_video"][v]["phase_jaccard"] for v in sorted(ys)]))
    m["present_phases"] = present
    return m


def stats(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"n": 0, "mean": None, "sd": None, "range": None}
    return {"n": len(vals), "mean": float(np.mean(vals)), "sd": float(np.std(vals, ddof=1)) if len(vals) > 1 else None,
            "range": float(max(vals) - min(vals)), "values": vals}


def name_of(key):
    if key[0] == "head":
        return f"{key[1]} 単独"
    if key[0] == "w2":
        _, g, arm, L, extra = key
        return f"{g}{'' if L is None else f'-L{L}'}_{arm}{'' if extra is None else '-' + extra}"
    if key[0] == "rc1":
        return key[1] + ("" if key[2] is None else f"_{key[2]}")
    return str(key)


def n_signals(key):
    if key[0] == "head":
        return 0
    return 3 if key[1] == "all" else 1


def process_rows(t):
    rows = {}
    for key, cell in t.items():
        if key[0] not in ("head", "w2"):
            continue
        s = P.choose(cell)
        lr_search = {str(sc): (cell.get((P.scale_key(sc), 42)) or {}).get("metrics", {}).get("phase_jaccard") for sc in P.SCALES}
        row = {"name": name_of(key), "key": [str(k) for k in key], "lr_search_seed42": lr_search, "chosen_scale": s,
               "n_signals": n_signals(key), "runs": {}}
        if s is not None:
            for seed in P.P_SEEDS:
                r = cell.get((P.scale_key(s), seed))
                if r is None:
                    continue
                m = phase_from_probs(Path(r["dir"]) / "predictions/val_probs_best.npz")
                row["runs"][seed] = {"exp_id": r["exp_id"], "jaccard": m["phase_jaccard"],
                                     "jaccard_record": r["metrics"]["phase_jaccard"],
                                     "record_matches": m["phase_jaccard"] == r["metrics"]["phase_jaccard"],
                                     "accuracy": m["phase_accuracy"], "no_dressing": m["macro_jaccard_no_dressing"],
                                     "per_video_mean": m["per_video_mean_jaccard"], "per_phase": m["phase_per_class_jaccard"],
                                     "best_epoch": r["metrics"]["best_epoch"], "epochs": r["metrics"]["epochs"],
                                     "best_in_last_tenth": P.marked(r["metrics"]),
                                     "last_jaccard": r["metrics"]["last"]["phase_jaccard"]}
        for k in ("jaccard", "accuracy", "no_dressing", "per_video_mean"):
            row[k] = stats([v[k] for v in row["runs"].values()])
        row["complete"] = len(row["runs"]) == len(P.P_SEEDS)
        row["unconverged_mark"] = any(v["best_in_last_tenth"] for v in row["runs"].values())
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
        lr_search = {str(sc): (cell.get((P.scale_key(sc), 42)) or {}).get("metrics", {}).get("mAP") for sc in P.SCALES}
        row = {"name": key[1], "lr_search_seed42": lr_search, "chosen_scale": s, "n_parts": RC1_PARTS[key[1]], "runs": {}}
        if s is not None:
            for seed in P.D_SEEDS:
                r = cell.get((P.scale_key(s), seed))
                if r is None:
                    continue
                m = r["metrics"]
                row["runs"][seed] = {"exp_id": r["exp_id"], "dir": r["dir"], "mAP": m["mAP"], "target_AP": m["target_AP"],
                                     "negctl_AP": m["negctl_AP"], "confusions": m["confusions"], "best_a": m["best_a"],
                                     "best_epoch": m["best_epoch"], "best_in_last_tenth": P.marked(m),
                                     "per_class_AP": m["per_class_AP"]}
        for k in ("mAP", "target_AP", "negctl_AP", "confusions"):
            row[k] = stats([v[k] for v in row["runs"].values()])
        row["complete"] = len(row["runs"]) == len(P.D_SEEDS)
        row["unconverged_mark"] = any(v["best_in_last_tenth"] for v in row["runs"].values())
        rows[key[1]] = row
    return rows


def crop_rows(t):
    """切り出しの画像モデル（val の枠のクラス別 AP の平均）。採った水準・seed ごとの値・印（P.marked）と、延長（15 epoch）の run。"""
    cell = t.get(("rc1-crop", None), {})
    s = P.choose(cell)
    out = {"chosen_scale": s, "lr_search_seed42": {str(sc): (cell.get((P.scale_key(sc), 42)) or {}).get("metrics", {}).get(
        "val_mean_class_ap") for sc in P.SCALES}, "runs": {}, "crossfit": {}, "ext": {}}
    for (sc, seed), r in sorted(cell.items()):
        m = r["metrics"]
        rec = {"exp_id": r["exp_id"], "scale": sc, "seed": seed, "val_mean_class_ap": m["val_mean_class_ap"],
               "best_epoch": m["best_epoch"], "epochs": m["epochs"], "mark": P.marked(m)}
        out["runs"][r["exp_id"]] = rec
    for r in P.runs():
        cfg, m = r["cfg"], r["metrics"]
        if cfg.get("group") != "rc1-crop":
            continue
        rec = {"exp_id": r["exp_id"], "scale": P.scale_key(cfg["lr_scale"]), "seed": int(cfg["seed"]), "train_half": cfg.get("train_half"),
               "val_mean_class_ap": m["val_mean_class_ap"], "best_epoch": m["best_epoch"], "epochs": m["epochs"],
               "schedule": cfg.get("schedule"), "mark": P.marked(m)}
        if cfg.get("train_half"):
            out["crossfit"][r["exp_id"]] = rec
        elif int(cfg["epochs"]) == P.CROP_EXT:
            out["ext"][r["exp_id"]] = rec
    return out


def crop_ext_decision(t):
    """切り出しの画像モデルの延長（12 ＋ 3 epoch、利用者の決定）の run を、同じ水準・seed の 12 epoch の run と並べる。"""
    base_cell, out = t.get(("rc1-crop", None), {}), []
    for (sc, seed), r in sorted(P.table("ext").get(("rc1-crop", None), {}).items()):
        b = base_cell.get((sc, seed))
        if b is None:
            continue
        he = json.loads((Path(r["dir"]) / "logs/history.json").read_text())
        hb = json.loads((Path(b["dir"]) / "logs/history.json").read_text())
        he, hb = (x["history"] if isinstance(x, dict) else x for x in (he, hb))
        same = all(e["val_mean_class_ap"] == o["val_mean_class_ap"] for e, o in zip(he[:len(hb)], hb))
        me, mb = r["metrics"], b["metrics"]
        out.append({"scale": sc, "seed": seed, "base_run": b["exp_id"], "base": mb["val_mean_class_ap"], "base_epoch": mb["best_epoch"],
                    "ext_run": r["exp_id"], "ext": me["val_mean_class_ap"], "ext_epoch": me["best_epoch"],
                    "ext_better": me["val_mean_class_ap"] > mb["val_mean_class_ap"], "same_path_1_12": same,
                    "ext_tail": [e["val_mean_class_ap"] for e in he[len(hb):]]})
    return out


def select_rc1(values):
    """§9: 候補 R-E・R-H・R-C・R-HC・R-V・R-all。seed の平均の主指標が最も高い腕。同点（小数第四位まで）は部品が少ない腕、次に並びの早い腕。"""
    cands = [(a, values[a]) for a in RC1_CANDIDATES if a in values and values[a]["complete"]]
    if not cands:
        return None
    best = max(round(v, 4) for _, v in [(a, x["mAP"]) for a, x in cands])
    tied = [a for a, x in cands if round(x["mAP"], 4) == best]
    return sorted(tied, key=lambda a: (RC1_PARTS[a], RC1_CANDIDATES.index(a)))[0]


def select_process(values):
    """§9: 候補は TO 単独と、空と入れ替えを除く全ての腕。seed の平均の主指標が最も高い腕。同点は TO 単独、次に渡す信号が少ない腕。"""
    cands = [(n, x) for n, x in values.items() if x["complete"] and (n == "TO 単独" or (
        not n.startswith("TC") and not any(n.endswith(s) for s in ("_empty", "_shuffle", "_DGH-S"))))]
    if not cands:
        return None
    best = max(round(x["jaccard"], 4) for _, x in cands)
    tied = [(n, x) for n, x in cands if round(x["jaccard"], 4) == best]
    return sorted(tied, key=lambda nx: (nx[0] != "TO 単独", nx[1]["n_signals"], nx[0]))[0][0]


def yardstick(rows, key, need):
    sds = [r[key]["sd"] for r in rows.values() if r.get("complete") and r[key].get("n") == need and r[key]["sd"] is not None]
    return (float(np.sqrt(np.mean(np.square(sds)))) if sds else None), len(sds)


def all_rule(proc):
    """SPEC §5.2: 「全部」の D3-L2 の点数は付け直した点数の腕が元の点数の腕を主指標で上回った場合だけ付け直した点数。
    グラフの段数は DGH の腕の主指標が高い方。値が揃っていなければ None。"""
    v = {n: (proc.get(n) or {}).get("jaccard", {}).get("mean") for n in ("d3_pred", "d3_rescored", "gr-L1_DGH", "gr-L2_DGH")}
    if any(x is None for x in v.values()):
        return None
    return {"all_d3": "rescored" if v["d3_rescored"] > v["d3_pred"] else "pred",
            "gr_L": 1 if v["gr-L1_DGH"] > v["gr-L2_DGH"] else 2, "values": v}


def planned_vs_done(t, proc, det, rule=None):
    """計画した run の集合（採った水準が決まった構成は seed を足す）と、完了した run の集合。
    「全部」の群は計画の名前（all_empty・all_pred）を §5.2 の規則で決めた名前に読み替える。"""
    planned, done = set(), set()
    for key, cell in t.items():
        for (sc, seed), r in cell.items():
            done.add((P.name_of(key) if hasattr(P, "name_of") else name_of(key), sc, seed))
    inv = json.loads((R.ANALYSIS / "plan_inventory.json").read_text())
    for row in inv["configs"]:
        g = row["group"]
        if g in ("rc1-cf",) or not row.get("scales"):
            continue
        if g == "head":
            name, rr, seeds = f"{row['config']} 単独", proc.get(f"{row['config']} 単独"), P.P_SEEDS
        elif g.startswith("w2-"):
            name = row["config"]
            if g == "w2-all" and rule is not None:
                name = f"all-L{rule['gr_L']}_empty" if name == "all_empty" else f"all-L{rule['gr_L']}_pred-{rule['all_d3']}"
            rr, seeds = proc.get(name), P.P_SEEDS
        elif g == "rc1":
            name, rr, seeds = row["config"], det.get(row["config"]), P.D_SEEDS
        else:
            continue
        for sc in P.SCALES:
            planned.add((name, P.scale_key(sc), 42))
        if rr and rr.get("chosen_scale") is not None:
            for seed in seeds[1:]:
                planned.add((name, P.scale_key(rr["chosen_scale"]), seed))
    return planned, done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(R.ANALYSIS))
    ap.add_argument("--partial", action="store_true", help="途中の集計（値と選定の候補を書くだけ）")
    a = ap.parse_args()
    t = P.table()
    # 未収束の印で群ごと二倍の長さで回し直した群は、二倍の run で集計と選定を行う（x2_decisions.json）。一倍の値は参考に残す
    x2 = json.loads((R.ANALYSIS / "x2_decisions.json").read_text()) if (R.ANALYSIS / "x2_decisions.json").exists() else {}
    t2 = P.table(2)
    one_x = {}
    if "w2-d3" in x2:
        for key in [k for k in t if k[0] == "w2" and k[1] == "d3"]:
            one_x[name_of(key)] = t.pop(key)
        for key in [k for k in t2 if k[0] == "w2" and k[1] == "d3"]:
            t[key] = t2[key]
    # 群ごとの回し直しに至らなかった二倍の run（印の付いた seed で一本）。一倍の同じ水準・seed と並べる
    t1 = P.table()
    x2_other = []
    for key, cell in t2.items():
        if key[0] == "w2" and key[1] == "d3" and "w2-d3" in x2:
            continue
        for (s, seed), r in sorted(cell.items()):
            r1 = t1.get(key, {}).get((s, seed))
            m2, m1 = P.main_metric(r["metrics"]), (None if r1 is None else P.main_metric(r1["metrics"]))
            x2_other.append({"config": name_of(key), "scale": s, "seed": seed, "2x_run": r["exp_id"], "2x": m2,
                             "2x_best_epoch": r["metrics"]["best_epoch"], "1x_run": None if r1 is None else r1["exp_id"], "1x": m1,
                             "1x_best_epoch": None if r1 is None else r1["metrics"]["best_epoch"],
                             "2x_better": None if m1 is None else m2 > m1})
    r0 = json.loads((R.ANALYSIS / "b_rc1_controls.json").read_text())["original_saved_top300"]
    proc = process_rows(t)
    proc_1x = process_rows({k: v for k, v in P.table().items() if k[0] == "w2" and k[1] == "d3"}) if one_x else {}
    det = detection_rows(t, r0)
    w_p, n_p = yardstick(proc, "jaccard", 3)
    w_d, n_d = yardstick(det, "mAP", 2)
    values = {"process": {n: {"jaccard": r["jaccard"]["mean"], "complete": r["complete"], "n_signals": r["n_signals"]}
                          for n, r in proc.items() if r["jaccard"]["mean"] is not None},
              "detection": {n: {"mAP": r["mAP"]["mean"], "complete": r["complete"]}
                            for n, r in det.items() if r["mAP"]["mean"] is not None and n != "R0"}}
    sel = {"rc1": select_rc1(values["detection"]), "process": select_process(values["process"])}
    reselect = {"rc1": select_rc1(json.loads(json.dumps(values["detection"]))),
                "process": select_process(json.loads(json.dumps(values["process"])))}
    ctl = {}
    for side, fn, metric in (("rc1", select_rc1, "mAP"), ("process", select_process, "jaccard")):
        v = copy.deepcopy(values["detection" if side == "rc1" else "process"])
        if sel[side] is not None:
            v[sel[side]][metric] -= 1.0
            ctl[side] = {"changed_value": sel[side], "reselected": fn(v), "changes": fn(v) != sel[side]}
    out = Path(a.out_dir)
    R.write_json(out / "values.json", values)
    res = {"task_id": R.TASK_ID, "partial": a.partial, "yardstick": {"process_w": w_p, "process_configs": n_p,
                                                                       "detection_w": w_d, "detection_configs": n_d,
                                                                       "before_w_process": 0.015},
           "x2_decisions": x2, "x2_other": x2_other, "process_1x_reference": proc_1x,
           "selection": sel, "j": {"reselect_same": reselect == sel, "reselect": reselect, "control": ctl}, "crop": crop_rows(t),
           "crop_ext_decision": crop_ext_decision(t),
           "process": proc, "detection": det}
    rule = all_rule(proc)
    res["all_rule"] = rule
    planned, done = planned_vs_done(t, proc, det, rule)
    res["i"] = {"planned": len(planned), "done_matching": len(planned & done), "planned_not_done": sorted(map(list, planned - done)),
                "done_not_planned": sorted(map(list, {d for d in done if d not in planned and d[0] in
                                                      {p[0] for p in planned}}))}
    # 計画に無い完了の run は、早く終えるための先回り（seed 123・456 の選ばなかった水準）だけであることを確かめる
    chosen = {n: r.get("chosen_scale") for n, r in {**proc, **det}.items()}
    res["i"]["done_not_planned_all_speculative"] = all(
        d[2] != 42 and chosen.get(d[0]) is not None and d[1] != P.scale_key(chosen[d[0]]) for d in map(tuple, res["i"]["done_not_planned"]))
    if planned & done:
        drop = sorted(planned & done)[0]                     # 対照: 完了の記録を一件外した写しでは差が一件になる
        res["i"]["control"] = {"removed": list(drop), "planned_not_done": len(planned - (done - {drop}))}
    R.write_json(out / "aggregate.json", res)
    print("selection", sel, "j", res["j"]["reselect_same"], ctl)
    print("yardstick process", w_p, n_p, "detection", w_d, n_d)
    for n, r in sorted(proc.items()):
        j = r["jaccard"]
        print(f"{n:<22} scale={r['chosen_scale']} seeds={j['n']} mean={j['mean']} sd={j['sd']} lr42={r['lr_search_seed42']} "
              f"mark={r['unconverged_mark']}")
    for n, r in sorted(det.items()):
        print(f"{n:<8} mAP={r['mAP'].get('mean')} n={r['mAP'].get('n')} target={r['target_AP'].get('mean')} "
              f"neg={r['negctl_AP'].get('mean')} lr42={r.get('lr_search_seed42')}")
    print("i: planned", len(planned), "done", len(planned & done), "missing", len(planned - done))


if __name__ == "__main__":
    main()
