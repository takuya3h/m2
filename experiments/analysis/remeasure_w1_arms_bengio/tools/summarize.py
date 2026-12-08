"""Task D: 集計（非公式 T-2026-12-08-remeasure-w1-arms-bengio、SPEC §5 Task D・§6・§7、完了判定 c・d・f・g・h）。本体の .venv。

    .venv/bin/python …/summarize.py --out-dir experiments/analysis/remeasure_w1_arms_bengio

入力は記録だけ（O/plan の summary.json・runs.jsonl、各 run の metrics.json・config.yaml・history.json・保存した val の確率、
a_reread.json・b_signals.json、前の契約の aggregate.json の andrew の TO 単独の値）。aggregate.json と REPORT.md を書く。手転記はしない。

- 工程の値は保存した val の確率から計算し直し（前の契約の aggregate.phase_from_probs と同じ）、run の記録と一致するかを記録する
- 揺れの幅 w: 3 seed がそろった構成ごとの seed 間の標準偏差の二乗平均の平方根（前の契約の yardstick と同じ定義）
- 選定（§7）: 候補は TO 単独と、空と入れ替えを除く腕。seed の平均の主指標が最も高いもの。同点（小数第四位）なら TO 単独、次に渡す信号が少ない腕
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import numpy as np
import rw_common as W
import yaml

import aggregate as PA  # noqa: E402  前の契約の集計（phase_from_probs・stats・yardstick・select_process）
import run_plan as RP  # noqa: E402

C = W.C
PREV_AGG = W.ROOT / "experiments/analysis/reclass1_offline_ptower_folda/aggregate.json"
SHUFFLE_OF = {"pred": "shuffle", "rescored": "shuffle", "DGH": "DGH-S"}


def load_runs():
    recs = {}
    for line in (RP.PLAN / "runs.jsonl").read_text().splitlines():
        r = json.loads(line)
        recs.setdefault(r["key"], []).append(r)
    done = {k: v[-1] for k, v in recs.items() if v[-1]["rc"] == 0 and v[-1].get("metrics")}
    failed = {k: v[-1] for k, v in recs.items() if k not in done}
    return done, failed, sum(len(v) for v in recs.values())


def config_name(group_id, group, gr_L, arm):
    if group_id == 0:
        return "TO 単独"
    return f"{group}{'' if gr_L is None else f'-L{gr_L}'}_{arm}"


def run_row(rec):
    m = rec["metrics"]
    ed = Path(rec["exp_dir"])
    re_m = PA.phase_from_probs(ed / "predictions/val_probs_best.npz")
    hist = json.loads((ed / "logs/history.json").read_text())
    return {"name": rec["name"], "exp_dir": str(ed), "exp_id": ed.name, "jaccard": re_m["phase_jaccard"],
            "jaccard_record": m["phase_jaccard"], "record_matches": re_m["phase_jaccard"] == m["phase_jaccard"],
            "accuracy": re_m["phase_accuracy"], "no_dressing": re_m["macro_jaccard_no_dressing"],
            "per_video_mean": re_m["per_video_mean_jaccard"], "per_phase": re_m["phase_per_class_jaccard"],
            "best_epoch": m["best_epoch"], "epochs": m["epochs"], "best_in_last_tenth": RP.flagged(rec),
            "last_jaccard": m["last"]["phase_jaccard"], "wall_s": rec["wall_s"], "gpu": rec["gpu"],
            "init_jaccard": m.get("init_phase_jaccard"), "history_jaccard": [h["phase_jaccard"] for h in hist]}


def build_rows(summary, done):
    rows = {}
    for gid, g in sorted(summary["groups"].items(), key=lambda kv: int(kv[0])):
        if not g.get("started") or "selected" not in g:
            continue
        for arm, seeds in g["selected"].items():
            name = config_name(int(gid), g.get("group", "to"), g.get("gr_L"), arm)
            lr = g["chosen_lr"][arm]
            search = {}
            for lr_k in RP.LRS:
                key = (RP.job_to(42, lr_k, g["L"]) if gid == "0" else
                       RP.job_w1({"id": int(gid), "group": g["group"], "gr_L": g["gr_L"]}, arm, 42, lr_k, g["L"], ""))["key"]
                search[lr_k] = done[key]["metrics"]["phase_jaccard"] if key in done else None
            runs = {s: run_row(done[n]) for s, n in ((s, n) for s, n in seeds.items()) if n in done}
            row = {"name": name, "group_id": int(gid), "group_name": g["name"], "arm": arm, "L": g["L"], "chosen_lr": lr,
                   "lr_search_seed42": search, "n_signals": 0 if gid == "0" else (3 if g.get("group") == "all" else 1),
                   "runs": runs, "complete": len(runs) == 3}
            for k in ("jaccard", "accuracy", "no_dressing", "per_video_mean"):
                row[k] = PA.stats([r[k] for r in runs.values()])
            rows[name] = row
    return rows


def diffs(rows):
    to = rows.get("TO 単独")
    for name, row in rows.items():
        if row["group_id"] == 0:
            continue
        prefix = name.rsplit("_", 1)[0]
        refs = {"TO": to, "empty": rows.get(f"{prefix}_empty")}
        if row["arm"] in SHUFFLE_OF:
            refs["shuffle"] = rows.get(f"{prefix}_{SHUFFLE_OF[row['arm']]}")
        row["diff"] = {}
        for k, ref in refs.items():
            if ref is None or ref is row or not ref["complete"] or not row["complete"]:
                continue
            per_seed = {s: row["runs"][s]["jaccard"] - ref["runs"][s]["jaccard"] for s in row["runs"]}
            row["diff"][k] = {"vs": ref["name"], "mean_diff": row["jaccard"]["mean"] - ref["jaccard"]["mean"],
                              "acc_mean_diff": row["accuracy"]["mean"] - ref["accuracy"]["mean"], "per_seed": per_seed}


def values_for_selection(rows):
    return {n: {"complete": r["complete"], "jaccard": r["jaccard"]["mean"], "n_signals": r["n_signals"]} for n, r in rows.items()}


def check_f(rows, reread, sig):
    split = C.fold_a()
    allowed = set(split["train"]) | set(split["val"])
    vids = set(reread["videos_read"]) | set(sig["videos"]["train"]) | set(sig["videos"]["val"])
    for r in rows.values():
        for run in r["runs"].values():
            cfg = yaml.safe_load((Path(run["exp_dir"]) / "config.yaml").read_text())
            v = cfg.get("videos") or cfg.get("config", {}).get("videos")
            vids |= set(v["train"]) | set(v["val"])

    def ok(videos):
        return set(videos) <= allowed
    return {"videos_read": sorted(vids), "allowed": sorted(allowed), "pass": ok(vids),
            "control_with_04": {"videos": sorted(vids | {"04"}), "pass": ok(vids | {"04"})}}


def planned_keys(summary):
    keys = []
    for gid, g in summary["groups"].items():
        if not g.get("started") or "chosen_lr" not in g:
            continue
        arms = list(g["chosen_lr"])
        for L in sorted({50, g["L"]}):
            if L != 50 and not g.get("redo_x2"):
                continue
            chosen = g["chosen_lr"] if L == g["L"] else None
            for arm in arms:
                mk = (lambda s, lr, L=L: RP.job_to(s, lr, L)) if gid == "0" else (
                    lambda s, lr, L=L, arm=arm: RP.job_w1({"id": int(gid), "group": g["group"], "gr_L": g["gr_L"]},
                                                          arm, s, lr, L, ""))
                keys += [mk(42, lr)["key"] for lr in RP.LRS]
                if chosen:
                    keys += [mk(s, chosen[arm])["key"] for s in (123, 456)]
        for x in g.get("x2", []):
            arm, s = x["config"], x["seed"]
            lr = next(f["lr"] for f in g["flags"] if f["config"] == arm and f["seed"] == s)
            keys.append((RP.job_to(s, lr, 100) if gid == "0" else RP.job_w1(
                {"id": int(gid), "group": g["group"], "gr_L": g["gr_L"]}, arm, s, lr, 100, ""))["key"])
    return sorted(set(keys))


def check_g(summary, done):
    planned = set(planned_keys(summary))
    completed = set(done)
    dropped = sorted(completed)[0] if completed else None
    not_started = {gid: {"name": g["name"], "reason": g.get("reason")} for gid, g in summary["groups"].items() if not g.get("started")}
    omitted = {gid: g.get("arms_missing_materials") for gid, g in summary["groups"].items() if g.get("arms_missing_materials")}
    return {"planned": len(planned), "completed_of_planned": len(planned & completed), "planned_minus_completed": sorted(planned - completed),
            "completed_not_planned": sorted(completed - planned), "not_started_groups": not_started, "omitted_arms": omitted,
            "pass": not (planned - completed),
            "control_one_record_removed": {"removed": dropped, "planned_minus_completed": len(planned - (completed - {dropped}))}}


def check_h(summary):
    rec = {gid: {"name": g["name"], "started": g.get("started"), "reason": g.get("reason"),
                 **({k: g["decision"].get(k) for k in ("decided_at_jst", "est_end_jst", "limit_end_jst", "d_ref_s",
                                                         "n_finished_used", "ahead", "rounds", "start")} if g.get("decision") else {})}
           for gid, g in sorted(summary["groups"].items(), key=lambda kv: int(kv[0]))}
    path = RP.PLAN / "summary.json"
    same = RP.replay(path, summary["limit_min"])
    one = RP.replay(path, 1)
    decided = [gid for gid, g in summary["groups"].items() if g.get("decision")]
    return {"records": rec, "all_decided_groups_have_record": all("est_end_jst" in rec[g] for g in decided),
            "replay_same_limit_matches": all(same[g]["replayed_start"] == summary["groups"][g]["started"] for g in decided),
            "replay_limit_1min": one, "control_pass": all(one[g]["replayed_start"] is False for g in decided),
            "pass": bool(decided) and all("est_end_jst" in rec[g] for g in decided)}


def epoch_flat(row):
    """全ての run（三水準と seed）の各 epoch の値が出発点と同じか（予測 2）。"""
    return all(all(v == run["init_jaccard"] for v in run["history_jaccard"]) for run in row["runs"].values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    out = Path(a.out_dir)
    summary = json.loads((RP.PLAN / "summary.json").read_text())
    done, failed, n_records = load_runs()
    reread = json.loads((out / "a_reread.json").read_text())
    sig = json.loads((out / "b_signals.json").read_text())
    ctl = json.loads((out / "b_controls.json").read_text())
    rows = build_rows(summary, done)
    diffs(rows)
    w, w_n = PA.yardstick({n: {**r, "j": r["jaccard"]} for n, r in rows.items()}, "j", 3)
    andrew = json.load(open(PREV_AGG))["process"]["TO 単独"]
    to = rows.get("TO 単独")
    to_cmp = None
    if to:
        aj = {s: andrew["runs"][s]["jaccard"] for s in ("42", "123", "456")}
        to_cmp = {"andrew": {"per_seed": aj, "mean": float(np.mean(list(aj.values()))), "sd": float(np.std(list(aj.values()), ddof=1)),
                             "chosen_scale": andrew["chosen_scale"],
                             "best_epoch": {s: andrew["runs"][s]["best_epoch"] for s in aj}},
                  "bengio": {"per_seed": {s: r["jaccard"] for s, r in to["runs"].items()}, "mean": to["jaccard"]["mean"],
                             "sd": to["jaccard"]["sd"], "chosen_lr": to["chosen_lr"],
                             "best_epoch": {s: r["best_epoch"] for s, r in to["runs"].items()}}}
        to_cmp["mean_diff_bengio_minus_andrew"] = to_cmp["bengio"]["mean"] - to_cmp["andrew"]["mean"]
        to_cmp["per_seed_diff"] = {s: to_cmp["bengio"]["per_seed"][s] - aj[s] for s in aj if s in to_cmp["bengio"]["per_seed"]}
    vals = values_for_selection(rows)
    chosen = PA.select_process(vals)
    tampered = copy.deepcopy(vals)
    if chosen and len(vals) > 1:
        tampered[chosen]["jaccard"] -= 1.0
    flag = None
    if chosen and chosen != "TO 単独" and to:
        flag = rows[chosen]["accuracy"]["mean"] < to["accuracy"]["mean"]
    w1_runs = [r for r in done.values() if r["kind"] == "w1"]
    c = {"n_runs": len(w1_runs), "all_head_unchanged": all(r["metrics"]["head_unchanged"] for r in w1_runs),
         "control": {k: ctl["c"][k]["head_unchanged"] for k in ("W1", "W2")}}
    d = {"n_runs": len(w1_runs), "all_init_equals_start": all(r["metrics"]["init_equals_start_value"] for r in w1_runs),
         "max_init_logit_diff": max((r["metrics"]["init_max_abs_logit_diff_vs_TO"] for r in w1_runs), default=None),
         "control_pass": ctl["d_control_pass"]}
    measure = w if w is not None else 0.0224
    get = lambda n, k: (rows.get(n) or {}).get("diff", {}).get(k, {}).get("mean_diff")  # noqa: E731
    pred = {}
    if to_cmp:
        pred["1"] = {"value": to_cmp["mean_diff_bengio_minus_andrew"], "hit": abs(to_cmp["mean_diff_bengio_minus_andrew"]) <= measure}
    flats = {n: epoch_flat(rows[n]) for n in ("d3_empty", "gr-L1_empty") if n in rows}
    if flats:
        pred["2"] = {"value": flats, "hit": all(flats.values()) and len(flats) == 2}
    for k, names in (("3", ["vlm_pred"]), ("4", ["d3_pred", "gr-L1_DGH"])):
        v = {n: get(n, "shuffle") for n in names if get(n, "shuffle") is not None}
        if v:
            pred[k] = {"value": v, "hit": len(v) == len(names) and all(abs(x) <= measure for x in v.values())}
    pred["5"] = {"value": reread["newly_readable"], "hit": reread["newly_readable"] == 1895}
    walls = [r["wall_s"] for r in done.values()]
    agg = {
        "task_id": W.TASK_ID, "n_run_records": n_records, "n_completed": len(done), "failed": sorted(failed),
        "reread": {k: reread[k] for k in ("old_failures", "old_reasons", "new_failures", "new_reasons", "newly_readable",
                                           "newly_failing", "by_part", "manifest_sha256", "files_sha256", "a_pass", "b_pass",
                                           "b_answer_diff", "b_control_one_changed_diff")},
        "vlm_parse_failed_in_fold": {p: {"v2": sig["signals"][f"vlm/{p}"]["parse_failed"],
                                         "v1": sig["signals"][f"vlm/{p}"]["parse_failed_prev_version"]} for p in ("train", "val")},
        "yardstick": {"w": w, "n_configs": w_n, "before_w": 0.0224, "used": measure},
        "to_compare": to_cmp, "rows": rows, "selection": {"chosen": chosen, "co_primary_reversed": flag,
                                                          "redo_same": PA.select_process(vals) == chosen,
                                                          "control_tampered": PA.select_process(tampered)},
        "predictions": pred, "c": c, "d": d, "e": {"pass": sig["e_pass"], "control_pass": sig["e_control_pass"]},
        "f": check_f(rows, reread, sig), "g": check_g(summary, done), "h": check_h(summary),
        "timing": {"t0_jst": summary.get("t0_jst"), "limit_end_jst": summary.get("limit_end_jst"),
                   "last_end_jst": summary.get("last_end_jst"), "overrun_s": summary.get("overrun_s"),
                   "median_wall_s": {k: float(np.median([r["wall_s"] for r in done.values() if r["kind"] == k]))
                                     for k in ("to", "w1") if any(r["kind"] == k for r in done.values())},
                   "max_wall_s": max(walls) if walls else None},
        "groups": {gid: {k: g.get(k) for k in ("name", "started", "reason", "arms_missing_materials", "L", "chosen_lr", "flags", "x2",
                                               "redo_x2", "flags_after_x2", "error")}
                   for gid, g in sorted(summary["groups"].items(), key=lambda kv: int(kv[0]))},
    }
    best_epoch_zero = [n for n, r in rows.items() if r["group_id"] and any(x["best_epoch"] == 0 for x in r["runs"].values())]
    agg["best_epoch_zero_configs"] = best_epoch_zero
    agg["record_matches_all"] = all(x["record_matches"] for r in rows.values() for x in r["runs"].values())
    W.write_json(out / "aggregate.json", agg)
    (out / "REPORT.md").write_text(report(agg))
    print(json.dumps({k: agg[k] for k in ("n_completed", "failed", "yardstick", "selection", "predictions")}, ensure_ascii=False,
                     indent=1)[:3000])
    print("c", c["all_head_unchanged"], "d", d["all_init_equals_start"], "f", agg["f"]["pass"], "g", agg["g"]["pass"],
          "h", agg["h"]["pass"], agg["h"]["control_pass"], "record_matches_all", agg["record_matches_all"])


def f4(x):
    return "—" if x is None else f"{x:.4f}"


def sgn(x):
    return "—" if x is None else f"{x:+.4f}"


def report(agg):
    L = [f"# REPORT — {agg['task_id']}", "",
         "非公式。Fold A の val だけ（test 04・05・07 は読んでいない）。ホスト bengio（RTX A6000 × 2）。学習範囲 W1（時間ヘッドを凍結し、界面だけを学ぶ）。",
         "値は記録から `tools/summarize.py` が書いた（手転記 0）。主指標は val の macro Jaccard（保存した確率から計算し直した値）、co-primary は frame accuracy。", ""]
    rr = agg["reread"]
    L += ["## 1. 答えの読み直し", "",
          "| | 前の規則 | 新しい規則（鍵の前後の空白を除く） |", "|---|---|---|",
          f"| 解析の失敗（全 12,484 件） | {rr['old_failures']:,} | {rr['new_failures']:,} |",
          f"| 理由の内訳 | {', '.join(f'{k} {v}' for k, v in rr['old_reasons'].items())} | {', '.join(f'{k} {v}' for k, v in rr['new_reasons'].items())} |",
          f"| こちらの集合（train / val） | {agg['vlm_parse_failed_in_fold']['train']['v1']} / {agg['vlm_parse_failed_in_fold']['val']['v1']} | "
          f"{agg['vlm_parse_failed_in_fold']['train']['v2']} / {agg['vlm_parse_failed_in_fold']['val']['v2']} |", "",
          f"新しく読めた {rr['newly_readable']:,} 件、新しく失敗になった {rr['newly_failing']} 件。両方で読めたフレームの答えの差 {rr['b_answer_diff']} 件。",
          f"読み直した答えの一覧の hash（`sha256 名前` の行を名前の順に連結した sha256）: `{rr['manifest_sha256']}`", ""]
    tc = agg["to_compare"]
    if tc:
        L += ["## 2. TO 単独（bengio）と andrew", "",
              "| | seed 42 | seed 123 | seed 456 | 平均 | SD | 採った学習率 | 最良の epoch |", "|---|---|---|---|---|---|---|---|"]
        for host, x in (("bengio", tc["bengio"]), ("andrew", tc["andrew"])):
            lr = x.get("chosen_lr") or f"{x.get('chosen_scale'):g}"
            L.append(f"| {host} | " + " | ".join(f4(x["per_seed"].get(s)) for s in ("42", "123", "456")) +
                     f" | {f4(x['mean'])} | {f4(x['sd'])} | ×{lr} | " + ", ".join(str(x["best_epoch"].get(s)) for s in ("42", "123", "456")) + " |")
        L += ["", f"差（bengio − andrew）: 平均 {sgn(tc['mean_diff_bengio_minus_andrew'])}、seed ごと " +
              ", ".join(f"{s} {sgn(v)}" for s, v in tc["per_seed_diff"].items()) + "", ""]
    y = agg["yardstick"]
    L += ["## 3. 全ての腕", "",
          f"揺れの幅 w = {f4(y['w'])}（3 seed がそろった {y['n_configs']} 構成の seed 間の標準偏差の二乗平均の平方根）。差の列は平均の差（腕 − 相手）。", "",
          "| 群 | 構成 | 採った lr | L | seed 42 | seed 123 | seed 456 | 平均 | SD | 最良の epoch | frame acc 平均 | − TO | − 空 | − 入れ替え |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n, r in agg["rows"].items():
        runs = r["runs"]
        cell = lambda s: f4(runs[s]["jaccard"]) if s in runs else "—"  # noqa: E731
        dd = r.get("diff", {})
        L.append(f"| {r['group_name']} | {n} | ×{r['chosen_lr']} | {r['L']} | {cell('42')} | {cell('123')} | {cell('456')} | "
                 f"{f4(r['jaccard']['mean'])} | {f4(r['jaccard']['sd'])} | "
                 f"{', '.join(str(runs[s]['best_epoch']) for s in ('42', '123', '456') if s in runs)} | {f4(r['accuracy']['mean'])} | "
                 f"{sgn(dd.get('TO', {}).get('mean_diff'))} | {sgn(dd.get('empty', {}).get('mean_diff'))} | {sgn(dd.get('shuffle', {}).get('mean_diff'))} |")
    L += ["", "学習率の探索（seed 42、三水準の val の macro Jaccard）:", "", "| 構成 | ×1/3 | ×1 | ×3 |", "|---|---|---|---|"]
    for n, r in agg["rows"].items():
        L.append(f"| {n} | " + " | ".join(f4(r["lr_search_seed42"].get(k)) for k in ("1/3", "1", "3")) + " |")
    L += ["", f"最良の epoch が 0（学習前）の run を含む構成: {', '.join(agg['best_epoch_zero_configs']) or 'なし'}", ""]
    sel = agg["selection"]
    L += ["## 4. 選定（§7）", "",
          f"選んだ構成: **{sel['chosen']}**。co-primary の逆向き: {sel['co_primary_reversed']}。同じ値からのやり直し: {sel['redo_same']}。"
          f"選んだ構成の値を 1 下げた写し: {sel['control_tampered']}", ""]
    L += ["## 5. 予測の当たり外れ（§6、物差しは w）", "", "| # | 実測 | 当たり |", "|---|---|---|"]
    for k, p in sorted(agg["predictions"].items()):
        v = p["value"]
        vt = sgn(v) if isinstance(v, float) else (", ".join(f"{a} {sgn(b) if isinstance(b, float) else b}" for a, b in v.items())
                                                   if isinstance(v, dict) else str(v))
        L.append(f"| {k} | {vt} | {'当たり' if p['hit'] else '外れ'} |")
    t = agg["timing"]
    L += ["", "## 6. 始めなかった群・省いた組・上限の判定", "",
          f"t0 {t['t0_jst']}、上限の終わり {t['limit_end_jst']}、最後の run の終わり {t['last_end_jst']}、超えた時間 {t['overrun_s']} 秒。"
          f"一本あたりの所要の中央値（並行の混み具合を含む）: " + ", ".join(f"{k} {v:.1f} 秒" for k, v in t["median_wall_s"].items()), "",
          "| 群 | 始めたか | 判定の時刻 | 見込みの終わり | 上限の終わり | d_ref（秒） | 先に並んだ run | 回数 | 理由 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for gid, h in agg["h"]["records"].items():
        L.append(f"| {gid} {h['name']} | {h['started']} | {h.get('decided_at_jst', '—')} | {h.get('est_end_jst', '—')} | "
                 f"{h.get('limit_end_jst', '—')} | {round(h['d_ref_s'], 1) if h.get('d_ref_s') else '—'} | {h.get('ahead', '—')} | "
                 f"{h.get('rounds', '—')} | {h.get('reason') or ''} |")
    g = agg["g"]
    L += ["", f"始めなかった群: {g['not_started_groups'] or 'なし'}。材料が無く省いた腕: {g['omitted_arms'] or 'なし'}。",
          f"計画 {g['planned']} 本、完了 {g['completed_of_planned']} 本、計画 − 完了 {len(g['planned_minus_completed'])} 本、失敗の記録 {len(agg['failed'])} 件。", ""]
    for gid, gr in agg["groups"].items():
        if gr.get("flags"):
            L.append(f"- 未収束の印（群 {gid}）: {gr['flags']} → 二倍 {gr['x2']}、群の回し直し {gr['redo_x2']}")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
