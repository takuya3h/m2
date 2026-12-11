"""Task H: 記録から REPORT.md と集計の値（report_values.json）を書く（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC Task H・5 節・6 節）。
GPU を使わない。値は記録（選定・採点・w・対照の JSON）から道具で書き、手で写さない。無い記録は「未測定」と書く。

    .venv/bin/python …/report.py [--out-dir DIR]   （--out-dir は試しの書き出し先。既定は出力先）
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import dt_common as D
import numpy as np
import w_calc as W

A = D.ANALYSIS
P1 = A / "p1_final"  # 修正 2 の水準の選定の後の P1（選定・採点・w）
P1_4 = A / "p1"  # 最初の計画（4 epoch）
PAIR = "origin/feat/dia-p2t-offline-test-andrew"
PAIR_DEST = "experiments/analysis/dia_p2t_offline_test"
REF_1207 = D.ROOT / "experiments/analysis/reclass1_offline_ptower_folda/aggregate.json"
PRED_ARMS = ("pred_noCF", "pred_CF")
MISSING = "未測定"


def rj(path):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else None


def ms(vals):
    v = [x for x in vals if x is not None]
    if not v:
        return None, None
    return float(np.mean(v)), (float(np.std(v, ddof=1)) if len(v) > 1 else None)


def f(x, nd=4):
    if x is None:
        return MISSING
    if isinstance(x, float) and math.isnan(x):
        return "nan"
    return f"{x:.{nd}f}"


def sgn(x, nd=4):
    return MISSING if x is None else f"{x:+.{nd}f}"


def inout(d, w):
    if d is None or w is None:
        return MISSING
    return "中" if abs(d) <= w else "外"


def n(x):
    return len(x) if isinstance(x, (list, dict)) else x


def pair_json(rel):
    r = subprocess.run(["git", "-C", str(D.ROOT), "show", f"{PAIR}:{rel}"], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def pooled(groups):
    var = [float(np.var(v, ddof=1)) for v in groups.values() if len(v) > 1]
    return (float(math.sqrt(np.mean(var))) if var else None), len(var)


class Data:
    def __init__(self):
        self.tsel = rj(A / "tower_selection.json")
        self.asel = rj(A / "arm_selection.json")
        self.plan = rj(A / "plan_arms.json")
        self.w = rj(A / "w_record.json")
        self.scores = W.load_scores() if W.SCORES.exists() else {}
        self.groups = rj(A / "phase_groups.json")
        self.ref = rj(REF_1207)
        self.rows = {tuple(r["key"][1:]): r for r in (self.asel or {}).get("configs", [])}

    def configs(self):
        return [("tower",)] + [(c["type"], c["scope"], c["arm"]) for c in self.plan["configs"]]

    @staticmethod
    def name(cfg):
        return "tower" if cfg == ("tower",) else "_".join(cfg)

    def vals(self, cfg, part, key="macro_jaccard"):
        by = self.scores.get(self.name(cfg), {})
        return [by[s][part][key] if s in by else None for s in D.SEEDS]

    def metric(self, cfg, part, getter):
        by = self.scores.get(self.name(cfg), {})
        return [getter(by[s][part]) if s in by else None for s in D.SEEDS]


def sec_tower(d, out, vals):
    fin = d.tsel["final"]
    ref = d.ref["process"]["TO 単独"]
    rv = [ref["runs"][str(s)]["jaccard"] for s in D.SEEDS]
    tv, te = d.vals(("tower",), "val"), d.vals(("tower",), "test")
    out += ["## 1. 工程塔単独（八工程、offline、L = 50）", "",
            f"学習率は seed 42 の五水準で選んだ（{', '.join(f'×{k} {f(v)}' for k, v in fin['levels_seed42'].items())}）。"
            f"採った水準 ×{fin['chosen_tag']}（端の印: {fin['marks'].get('edge')}）。12-07 は九工程の出力で、seed 42 の三水準で ×3 を採った。", "",
            "| seed | 最良の epoch | 最後の一割 | val macro Jaccard | test macro Jaccard | 12-07 の val（九工程） |", "|---|---|---|---|---|---|"]
    for i, s in enumerate(D.SEEDS):
        r = fin["seeds"][str(s)]
        out.append(f"| {s} | {r['best_epoch']} | {r['last_tenth']} | {f(tv[i])} | {f(te[i])} | {f(rv[i])} |")
    mv, sv = ms(tv)
    mt, st = ms(te)
    mr, sr = ms(rv)
    out += [f"| 平均 ± SD | | | {f(mv)} ± {f(sv)} | {f(mt)} ± {f(st)} | {f(mr)} ± {f(sr)} |", ""]
    dv = None if mv is None else mv - mr
    w_val = (d.w or {}).get("val", {}).get("w")
    out += [f"val の平均の差（本契約 − 12-07）: {sgn(dv)}。本契約の val の w {f(w_val)} で「{inout(dv, w_val)}」、"
            f"12-07 の w {f(d.ref['yardstick']['process_w'])} で「{inout(dv, d.ref['yardstick']['process_w'])}」。"
            "12-07 は九工程の出力（disinfection を含む教師）で、本契約は八工程。", ""]
    vals["tower"] = {"val": tv, "test": te, "val_mean": mv, "val_sd": sv, "test_mean": mt, "test_sd": st,
                     "ref_1207_val": rv, "ref_1207_mean": mr, "d_val_vs_1207": dv, "chosen": fin["chosen_tag"],
                     "levels_seed42": fin["levels_seed42"]}


def marks_of(d, cfg):
    r = d.rows.get(cfg)
    if r is None:
        return MISSING, None
    m = r["marks"]
    tags = []
    if m.get("nograd_w1_empty"):
        tags.append("勾配なしの空")
    if m.get("edge"):
        tags.append(f"端→×{D.mult_tag(m['extra_level'])}{'（採用）' if m.get('extra_chosen') else ''}" if m.get("extra_level") else "端")
    lt = sum(bool(s["last_tenth"]) for s in r["seeds"].values())
    ini = sum(s["best_epoch"] == 0 for s in r["seeds"].values())
    if lt:
        tags.append(f"最後の一割 {lt}/3")
    if ini:
        tags.append(f"学習前 {ini}/3")
    return "・".join(tags) or "—", r


def sec_configs(d, out, vals):
    w_t = (d.w or {}).get("test", {}).get("w")
    w_v = (d.w or {}).get("val", {}).get("w")
    out += ["## 2. 全ての構成（val と test の macro Jaccard、seed 42 / 123 / 456）", "",
            "| 型 | 範囲 | 腕 | 水準 | 最良の epoch | 印 | val（seed ごと） | val 平均 ± SD | test（seed ごと） | test 平均 ± SD |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    cfgvals = {}
    for cfg in d.configs():
        tv, te = d.vals(cfg, "val"), d.vals(cfg, "test")
        mv, sv = ms(tv)
        mt, st = ms(te)
        if cfg == ("tower",):
            r = d.tsel["final"]
            lv, ep, mk = r["chosen_tag"], " / ".join(str(r["seeds"][str(s)]["best_epoch"]) for s in D.SEEDS), "—"
            label = ("工程塔単独", "", "")
        else:
            mk, row = marks_of(d, cfg)
            lv = MISSING if row is None else row["chosen_tag"]
            ep = MISSING if row is None else " / ".join(str(row["seeds"][str(s)]["best_epoch"]) if str(s) in row["seeds"] else MISSING
                                                         for s in D.SEEDS)
            label = cfg
        out.append(f"| {label[0]} | {label[1]} | {label[2]} | ×{lv} | {ep} | {mk} | {' / '.join(f(x) for x in tv)} | "
                   f"{f(mv)} ± {f(sv)} | {' / '.join(f(x) for x in te)} | {f(mt)} ± {f(st)} |")
        cfgvals[d.name(cfg)] = {"val": tv, "test": te, "val_mean": mv, "val_sd": sv, "test_mean": mt, "test_sd": st,
                                "chosen": lv, "marks": mk}
    vals["configs"] = cfgvals
    out += ["", "### 2.1 三つの差（seed の平均の差。test で読む。val は並べるだけ）", "",
            f"物差し: test の w = {f(w_t)}、val の w = {f(w_v)}（baseline の構成から。4 節）。「中」は差の絶対値が w 以下。", "",
            "| 型 | 範囲 | 予測の腕 | 予測 − 塔単独（test） | 予測 − 空（test） | 予測 − 入れ替え（test） | 読み | "
            "予測 − 塔単独（val） | 予測 − 空（val） | 予測 − 入れ替え（val） |", "|---|---|---|---|---|---|---|---|---|---|"]
    tower = cfgvals["tower"]
    diffs = {}
    for t in d.plan["types"]:
        for sc in d.plan["scopes"]:
            for pa in PRED_ARMS:
                p = cfgvals.get(f"{t}_{sc}_{pa}", {})
                e = cfgvals.get(f"{t}_{sc}_empty", {})
                s = cfgvals.get(f"{t}_{sc}_shuffle", {})

                def dd(x, y, part):
                    a, b = x.get(f"{part}_mean"), y.get(f"{part}_mean")
                    return None if a is None or b is None else a - b
                r = {part: {"tower": dd(p, tower, part), "empty": dd(p, e, part), "shuffle": dd(p, s, part)} for part in ("test", "val")}
                rt = r["test"]
                if None in rt.values() or w_t is None:
                    read = MISSING
                else:
                    read = ("改善した" if rt["tower"] > w_t else "判定できない" if abs(rt["tower"]) <= w_t else "w を超えて負")
                    if rt["empty"] > w_t and rt["shuffle"] > w_t:
                        read += "。フレームに対応した推論結果が効いた"
                if pa == "pred_CF":
                    read += "（入れ替えとの差には train の信号の作り方の違いも入る）"
                diffs[f"{t}_{sc}_{pa}"] = {**r, "reading": read}
                out.append(f"| {t} | {sc} | {pa} | {sgn(rt['tower'])}（{inout(rt['tower'], w_t)}） | {sgn(rt['empty'])}（{inout(rt['empty'], w_t)}） | "
                           f"{sgn(rt['shuffle'])}（{inout(rt['shuffle'], w_t)}） | {read} | {sgn(r['val']['tower'])} | "
                           f"{sgn(r['val']['empty'])} | {sgn(r['val']['shuffle'])} |")
    vals["diffs"] = diffs
    out += ["", "腕と塔単独の val の差は、val で選んだ分を含む（効果の根拠にしない）。本契約は構成を選ばない。", ""]


def sec_metrics(d, out):
    cols = [("frame acc", lambda m: m["frame_accuracy"]), ("macro P", lambda m: m["macro_precision"]),
            ("macro R", lambda m: m["macro_recall"]), ("P 零の工程", lambda m: m["n_precision_zero_no_prediction"]),
            ("Edit", lambda m: m["edit"]), ("F1@10", lambda m: m["f1_10"]), ("F1@25", lambda m: m["f1_25"]),
            ("F1@50", lambda m: m["f1_50"]),
            ("動画平均 macro J", lambda m: float(np.mean([v["macro_jaccard"] for v in m["per_video"].values()]))),
            ("signature の J", lambda m: m["groups"]["signature_mean_jaccard"]),
            ("陰性対照の recall", lambda m: m["groups"]["negative_mean_recall"])]
    names = D.phase8()
    for part in ("test", "val"):
        out += [f"## 3{'a' if part == 'test' else 'b'}. 2.2 節の指標（{part}、seed の平均）", "",
                "| 構成 | " + " | ".join(c for c, _ in cols) + " |", "|---|" + "---|" * len(cols)]
        for cfg in d.configs():
            row = [f(ms(d.metric(cfg, part, g))[0], 2) for _, g in cols]
            out.append(f"| {d.name(cfg)} | " + " | ".join(row) + " |")
        out += ["", f"工程別の Jaccard（{part}、seed の平均。正解に無い工程は空欄）", "",
                "| 構成 | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
        for cfg in d.configs():
            row = []
            for p in names:
                m, _ = ms(d.metric(cfg, part, lambda x, p=p: x["per_class"][p]["jaccard"] if x["per_class"][p]["present"] else None))
                row.append("" if m is None else f(m))
            out.append(f"| {d.name(cfg)} | " + " | ".join(row) + " |")
        vids = D.fold()[part]
        out += ["", f"動画ごとの macro Jaccard（{part}、seed の平均）", "", "| 構成 | " + " | ".join(vids) + " |", "|---|" + "---|" * len(vids)]
        for cfg in d.configs():
            row = [f(ms(d.metric(cfg, part, lambda x, v=v: x["per_video"][v]["macro_jaccard"]))[0]) for v in vids]
            out.append(f"| {d.name(cfg)} | " + " | ".join(row) + " |")
        out.append("")
    g = d.groups
    out += [f"工程の群（2.3 節、train だけで数えて学習の前に固定）: signature = {', '.join(g['signature'])}、"
            f"陰性対照群 = {', '.join(g['negative_control'])}。群の値は並べるだけで判定に使わない。", ""]


def sec_w(d, out, vals):
    allg = {}
    for part in ("test", "val"):
        tower = tuple(d.vals(("tower",), part))
        groups, merged = {"tower": list(tower)}, []
        for cfg in d.configs()[1:]:
            v = tuple(d.vals(cfg, part))
            if None in v:
                continue
            if v == tower:
                merged.append(d.name(cfg))
            else:
                groups[d.name(cfg)] = list(v)
        w_all, n_all = pooled(groups) if None not in tower else (None, 0)
        allg[part] = {"w": w_all, "n_configs": n_all, "merged_into_tower": merged}
    vals["w_all_configs"] = allg
    w = d.w or {}
    out += ["## 4. 揺れの幅 w", "", "w = sqrt(構成で平均した、構成ごとの seed 間の標本分散（ddof = 1）)。塔単独と全ての seed で値が同じ構成は一つに数える。", "",
            "| 範囲 | split | w | 使った構成の数 | 塔単独と同じで一つに数えた構成 |", "|---|---|---|---|---|"]
    for part in ("test", "val"):
        b = w.get(part, {})
        out.append(f"| baseline（塔単独と空の腕。判定の物差し） | {part} | {f(b.get('w'))} | {b.get('n_configs', MISSING)} | "
                   f"{', '.join(b.get('merged_into_tower', [])) or '—'} |")
    for part in ("test", "val"):
        a = allg[part]
        out.append(f"| 全ての構成 | {part} | {f(a['w'])} | {a['n_configs']} | {', '.join(a['merged_into_tower']) or '—'} |")
    out += ["", "w は seed の揺れだけを含み、動画の違いを含まない。言えるのは Fold A の test の三本（04、05、07）についてまでである。", ""]


def sec_marks(d, out, vals):
    rows = list(d.rows.values())
    runs = [(r["key"], s) for r in rows for s in r["seeds"].values()]
    n_init = sum(s["best_epoch"] == 0 for _, s in runs)
    cfg_all = sum(all(s["best_epoch"] == 0 for s in r["seeds"].values()) for r in rows)
    cfg_major = sum(sum(s["best_epoch"] == 0 for s in r["seeds"].values()) >= 2 for r in rows)
    edge = [("_".join(r["key"][1:]), r["marks"]) for r in rows if r["marks"].get("edge")]
    lt = [("_".join(r["key"][1:]), s) for r in rows for s, x in r["seeds"].items() if x["last_tenth"]]
    nograd = [("_".join(r["key"][1:]), all(s["all_epochs_equal_start"] and not s["inside_changed"] for s in r["seeds"].values()))
              for r in rows if r["marks"].get("nograd_w1_empty")]
    vals["marks"] = {"runs": len(runs), "runs_init_chosen": n_init, "configs": len(rows), "configs_all_seeds_init": cfg_all,
                     "configs_majority_init": cfg_major, "edge": edge, "last_tenth": lt, "nograd_flat": nograd}
    out += ["## 5. 学習前の選択と印", "",
            f"- 選んだ run（構成 × seed）{len(runs)} 本のうち、学習前（epoch 0）が選ばれた run: {n_init} 本",
            f"- 構成 {len(rows)} のうち、三つの seed とも学習前: {cfg_all}、二つ以上の seed で学習前: {cfg_major}",
            f"- 端の印（{len(edge)} 構成）: " + ("、".join(f"{k}（端 ×{D.mult_tag(m['edge_level'])} → 足した ×{D.mult_tag(m['extra_level'])}、"
                                                  f"{'足した水準を採った' if m.get('extra_chosen') else '元の水準のまま'}）" for k, m in edge) or "なし"),
            "- 最後の一割の印（run）: " + ("、".join(f"{k} seed {s}" for k, s in lt) or "なし"),
            "- 勾配が届かない W1 の空の腕（どの epoch でも出発点と同じ値・学ぶ重みが不変）: " + "、".join(f"{k} {ok}" for k, ok in nograd), ""]


LV_ORDER = ("0.1", "0.333", "1", "3", "10", "30", "100")
LV_NAME = {"0.1": "1/10", "0.333": "1/3", "1": "1", "3": "3", "10": "10", "30": "30", "100": "100"}


def sec_p1_amend(out, vals):
    """修正 1（学習の長さ）と修正 2・4 の A（界面の学習率。探索は途中で打ち切り、1 倍の 8 epoch で確定）の記録。"""
    t4, t8, c4 = rj(P1_4 / "trigger_4ep.json"), rj(A / "p1_e8/trigger_8ep.json"), rj(A / "p1_e8/first4_vs_4ep.json")
    sm, ck, pd = rj(P1 / "summary.json"), rj(P1 / "checks.json"), rj(A / "p1_e8/plan_diff_all.json")
    out += ["### 学習の長さと界面の学習率（spec.yaml meta.amendments の修正 1・2・4 の A）", "",
            "修正 1・2 を受け取った時点（12-09 12:28 JST と 17:09 JST）で、P1 の test は一本も採点していない。", ""]
    if t4:
        out.append(f"- 修正 1: 4 epoch で引き金に当たった run: {'、'.join(t4['fired']) or 'なし'}"
                   f" → 型として 8 epoch: {'はい' if t4['extend_type_to_8'] else 'いいえ'}")
    if t8:
        out.append(f"- 8 epoch でも引き金に当たる run（1 倍）: {'、'.join(t8['marked']) or 'なし'}")
    if c4:
        rows = [(r, v) for r, v in c4["runs"].items() if "all_equal" in v]
        out.append("- 8 epoch の run の最初の 4 epoch と元の 4 epoch の run の一致（完全 / 4 桁の丸め / 差の絶対値の最大）: "
                   + "、".join(f"{r.removeprefix('dia_P1_')} {v['all_equal']} / {v['all_equal_rounded4']} / {v['max_abs_diff']:.5f}" for r, v in rows)
                   + "。seed 456 は元の 4 epoch の run が無い")
    out.append("")
    if sm is None:
        out += [f"{MISSING}（W1 の最終の記録 p1_final/summary.json が無い）", ""]
        vals["p1_lr"] = None
        return
    ref = sm["lr_search_aborted_reference_seed42"]
    tags = [t for t in LV_ORDER if any(t in v for v in ref.values())]
    out += [f"修正 4 の A: {sm['lr_search_note']}。各水準の最良（学習前を含む）と状態。参考で、選定には使わない:", "",
            "| 腕 | " + " | ".join(f"×{LV_NAME[t]}" for t in tags) + " |", "|---|" + "---|" * len(tags)]
    for arm, lv in ref.items():
        cells = []
        for t in tags:
            x = lv.get(t)
            if x is None:
                cells.append("—")
                continue
            b = (x.get("best_so_far") or {})
            ep = x.get("epochs_completed")
            if b.get("mAP") is None:
                cells.append(f"—（{x['state']}）")
                continue
            cells.append(f"{f(b.get('mAP'))}（{x['state']}" + (f"、{ep} epoch" if ep is not None and not x["state"].startswith("完了") else "") + "）")
        out.append(f"| {arm} | " + " | ".join(cells) + " |")
    out += ["", "W1 は 1 倍の 8 epoch の run で確定した（修正 4 の A）。run ごとの val の overall mAP:", "",
            "| 腕 | seed | 選んだ epoch | val | 最後の epoch の val | 4 epoch の val | 印（最良が最後の epoch） |", "|---|---|---|---|---|---|---|"]
    for run, v in sm["runs"].items():
        out.append(f"| {v['arm']} | {v['seed']} | {v['chosen_epoch']} | {f(v['val_chosen'])} | {f(v['last_epoch_mAP'])} | {f(v['val_4ep'])}"
                   + ("※" if v["val_4ep_source"] != "4 epoch の run" else "") + f" | {'印' if v['mark_best_at_last_epoch'] else ''} |")
    out += ["", "※ 4 epoch の run が無い（seed 456 は最初から 8 epoch）。8 epoch の run の学習前〜epoch 3 から選んだ値", ""]
    if ck:
        out.append("- 検査（全ての採った run）: 学習率が計画の値と一致 {lr_all}、凍結部の要約値が前後で一致 {frozen_all}、"
                   "学ぶ重みが界面（phase_iface.）だけ {iface_only_all}、学ぶ重みの名前が全 run で同じ {iface_keys_same_all}、"
                   "全 run が 8 epoch {epochs_all_8}".format(**ck["ok"]))
    if pd:
        out.append(f"- 計画と完了の差（4 epoch と 8 epoch の run）: 計画 {pd['planned']} 本、完了 {pd['completed']} 本、"
                   f"計画にあって完了していない {n(pd['planned_not_completed'])} 本、完了したが計画に無い {n(pd['completed_not_planned'])} 本 → 空: {pd['empty']}")
    out.append("")
    vals["p1_lr"] = {"aborted_reference_seed42": ref, "runs": sm["runs"], "checks_ok": (ck or {}).get("ok"), "plan_diff_empty": (pd or {}).get("empty")}


def sec_p1(d, out, vals):
    out += ["## 6. 工程塔から検出塔へ渡す P1 の腕（Task G、bengio）", ""]
    sec_p1_amend(out, vals)
    sel = rj(P1 / "selection.json")
    if sel is None:
        out += [f"{MISSING}（P1 の選定の記録が無い）", ""]
        vals["p1"] = None
        return
    w1 = rj(P1 / "w.json")
    keys = [("AP", "overall mAP"), ("target_AP", "標的群 AP"), ("control_AP", "陰性対照群 AP"), ("AP50", "AP50")]
    arms = ("empty", "pred_noCF", "shuffle")
    res = {}
    for part in ("val", "test"):
        out += [f"### {part}", "", "| 腕 | seed | epoch | " + " | ".join(k[1] for k in keys) + " | 取り違え（読み 1） | 工程に合わない検出 |",
                "|---|---|---|" + "---|" * (len(keys) + 2)]
        plain = rj(P1 / f"scores/{part}/plain.json")
        if plain:
            m = plain["metrics"]
            out.append("| 検出塔単独 | — | — | " + " | ".join(f(m[k]) for k, _ in keys) +
                       f" | {m['confusion_gt_side']['r1']['count']} | {m['phase_mismatch']['count']} |")
        res[part] = {"plain": None if not plain else {k: plain["metrics"][k] for k, _ in keys}}
        for arm in arms:
            v = []
            for s in D.SEEDS:
                rec = rj(P1 / f"scores/{part}/dia_P1_{arm}_seed{s}.json")
                if rec is None:
                    out.append(f"| {arm} | {s} | {MISSING} |" + f" {MISSING} |" * (len(keys) + 2))
                    v.append(None)
                    continue
                m = rec["metrics"]
                v.append({k: m[k] for k, _ in keys})
                out.append(f"| {arm} | {s} | {rec['epoch']} | " + " | ".join(f(m[k]) for k, _ in keys) +
                           f" | {m['confusion_gt_side']['r1']['count']} | {m['phase_mismatch']['count']} |")
            means = {k: ms([x[k] if x else None for x in v]) for k, _ in keys}
            out.append(f"| {arm} 平均 ± SD | | | " + " | ".join(f"{f(means[k][0])} ± {f(means[k][1])}" for k, _ in keys) + " | | |")
            res[part][arm] = {"by_seed": v, "mean_sd": means}
        out.append("")
    w_t = (w1 or {}).get("test", {}).get("w")
    out += [f"w（空の腕の seed 間の SD）: test {f(w_t)}、val {f((w1 or {}).get('val', {}).get('w'))}。"
            f"入れ替えの腕の SD: test {f(res['test'].get('shuffle', {}).get('mean_sd', {}).get('AP', (None, None))[1])}。", "",
            "| 差（overall mAP、seed の平均） | test | 読み | val |", "|---|---|---|---|"]

    def mean_of(part, arm):
        if arm == "plain":
            return (res[part]["plain"] or {}).get("AP")
        return res[part].get(arm, {}).get("mean_sd", {}).get("AP", (None, None))[0]
    for other in ("plain", "empty", "shuffle"):
        dt_ = None if mean_of("test", "pred_noCF") is None or mean_of("test", other) is None else mean_of("test", "pred_noCF") - mean_of("test", other)
        dv = None if mean_of("val", "pred_noCF") is None or mean_of("val", other) is None else mean_of("val", "pred_noCF") - mean_of("val", other)
        out.append(f"| 予測 − {'検出塔単独' if other == 'plain' else other} | {sgn(dt_)} | {inout(dt_, w_t)} | {sgn(dv)} |")
    pv, pt = pair_json(f"{PAIR_DEST}/scores/val/plain.json"), pair_json(f"{PAIR_DEST}/scores/test/plain.json")
    out += ["", "対照（検出塔単独を両ホストで採点）:", "", "| split | bengio | andrew（対の契約の分岐の記録） | 差 |", "|---|---|---|---|"]
    for part, pj in (("val", pv), ("test", pt)):
        b = (res[part]["plain"] or {}).get("AP")
        a = None if pj is None else pj["metrics"]["AP"]
        out.append(f"| {part} | {f(b, 7)} | {f(a, 7)} | {MISSING if a is None or b is None else f'{b - a:+.2e}'} |")
    out += ["", "P1 と P2L はホストが違うので、型どうしの差を処置の差として読まない。", ""]
    vals["p1"] = {"scores": res, "w": w1, "andrew_plain_val": None if pv is None else pv["metrics"]["AP"],
                  "andrew_plain_test": None if pt is None else pt["metrics"]["AP"]}


P1W2 = A / "p1_w2"
W2_TAGS = ("1", "0.333", "0.1", "0.0333")
W2_NAME = {"1": "x1", "0.333": "d3", "0.1": "d10", "0.0333": "d30"}
W2_ARMS = ("empty", "pred_noCF", "shuffle", "gt")
W2_SEEDS = (42, 123, 456)


def w2_test(arm, seed, sel):
    """W2 の test の採点の記録。seed 123 は andrew の分岐の記録（本契約の置き場に在ればそれ）。"""
    if seed == 123:
        a = (sel or {}).get("seed123_andrew", {})
        name = f"dia_P1_{arm}_seed123_ep8_w2_dlr{a.get('levels_andrew_names', {}).get(arm, '')}"
        return rj(P1W2 / f"scores/test/{name}.json") or pair_json(f"{PAIR_DEST}/scores/test/{name}.json"), name
    name = f"dia_P1W2_{arm}_seed{seed}"
    return rj(P1W2 / f"scores/test/{name}.json"), name


def w2_val(arm, seed, sel):
    if sel is None:
        return None
    if seed == 123:
        r = sel["seed123_andrew"]["runs"].get(arm)
        return None if r is None else r["mAP"]
    r = sel["runs"].get(f"dia_P1W2_{arm}_seed{seed}")
    return None if r is None else r["mAP"]


def sec_p1_w2(out, vals):
    out += ["## 7. P1 の W2（検出塔の末端の block まで学ぶ。契約の修正 4〜10）", ""]
    plan, ck, sel = rj(P1W2 / "plan.json"), rj(P1W2 / "checks.json"), rj(P1W2 / "selection_final.json")
    if plan is None or "selection_final_seed42" not in plan:
        out += [f"{MISSING}（W2 の最後の選定の記録が無い）", ""]
        vals["p1_w2"] = None
        return
    fin = plan["selection_final_seed42"]
    out += ["### 水準の選定（seed 42、val の overall mAP。学習前と 8 つの epoch の終わりの最良。括弧は選んだ epoch）", "",
            "水準は検出塔の側の学習率 1e-4 に掛ける倍率（x1 = 1 倍、d3 = 1/3、d10 = 1/10、d30 = 1/30。対の契約の名前）。"
            "界面の学習率は 5e-4 で変えない。d30 は端の d10 が採られた腕に一度だけ足した外側。", "",
            "| 腕 | " + " | ".join(W2_NAME[t] for t in W2_TAGS) + " | 最初に採った水準 | 採った水準 |", "|---|" + "---|" * (len(W2_TAGS) + 2)]
    for arm in W2_ARMS:
        v = fin[arm]
        cells = []
        for t in W2_TAGS:
            x = v["values"].get(t)
            cells.append(MISSING if x is None else f"{f(x['mAP'])}（{'学習前' if x['chosen_epoch'] == -1 else x['chosen_epoch']}）")
        out.append(f"| {arm} | " + " | ".join(cells) + f" | {W2_NAME[v['first']]} | {W2_NAME[v['chosen']]} |")
    trig = dict((ck or {}).get("level_trigger") or {})
    outer = {v["values"]["0.0333"].get("level_trigger") for v in fin.values() if "0.0333" in v["values"]} - {None}
    if outer:
        trig["0.0333"] = "・".join(sorted(outer))  # 外側の水準の引き金は最後の選定の記録（selection_final_seed42）にある
    out += ["", "- 水準の引き金（修正 9、p1_w2.level_trigger。p1_w2/checks.json を書いた時点）: "
            + ("、".join(f"{W2_NAME.get(k, k)} {v}" for k, v in trig.items()) if trig else MISSING),
            "- 腕と水準ごと・epoch ごとの val の表は p1_w2/w2_table.md（対の契約の w2_table.md と同じ様式）", ""]
    if sel is None:
        out += [f"{MISSING}（三つの seed の選定の記録 p1_w2/selection_final.json が無い）", ""]
        vals["p1_w2"] = {"levels": {a: fin[a]["chosen"] for a in W2_ARMS}}
        return
    out += ["### 三つの seed の選定（val。seed 42・456 は本契約、seed 123 は対の契約の selection_w2_ep8.json）", "",
            "| 腕 | 水準 | seed 42 | seed 123 | seed 456 |", "|---|---|---|---|---|"]
    for arm in W2_ARMS:
        cells = []
        for sd in W2_SEEDS:
            if sd == 123:
                r = sel["seed123_andrew"]["runs"].get(arm)
            else:
                r = sel["runs"].get(f"dia_P1W2_{arm}_seed{sd}")
            cells.append(MISSING if r is None else f"{f(r['mAP'])}（epoch {r['epoch']}）")
        out.append(f"| {arm} | {W2_NAME[sel['levels'][arm]]} | " + " | ".join(cells) + " |")
    out.append("")
    if ck:
        rs = ck.get("runs", {})
        out += ["### 確かめ（修正 4 の E）", "",
                f"- run ごとの確かめ（{len(rs)} 本）: 学ぶ重みの集合が W2 の定義と一致 {all(v.get('trainable_equals_W2') for v in rs.values())}、"
                f"一つ外の重みを足した集合とは一致しない {all(v.get('with_one_outside_weight_equals') is False for v in rs.values())}、"
                f"凍結部の要約値が前後で一致 {all(v.get('frozen_digest_unchanged') for v in rs.values())}、"
                f"検出塔の側の学習率が計画どおり {all(v.get('det_lr_ok') for v in rs.values())}、界面の学習率が計画どおり {all(v.get('film_lr_ok') for v in rs.values())}"
                f" → 全 run {ck.get('all_runs_ok')}",
                "- 正解の工程の信号が工程の正解と一致し、一フレームを書き換えた写しでは一致しない: "
                + "、".join(f"{k} {v.get('matches_phase_gt')} / {v.get('one_frame_changed_copy_matches')}" for k, v in (ck.get("gt_signal") or {}).items()),
                f"- 計画と完了の差: 計画にあって終わっていない {len(ck.get('plan_minus_done', []))} 本、計画に無い {len(ck.get('done_minus_plan', []))} 本 → 空 {ck.get('plan_diff_empty')}。"
                f"W1 の学習率の探索で止めた run {len(ck.get('lr_search_stopped_listed', []))} 本と起動しなかった run {len(ck.get('lr_search_not_started_listed', []))} 本は一覧に在る", ""]
    sp = [rj(P1W2 / f"scorepath_check_gpu{g}.json") for g in (0, 1)]
    if all(sp):
        out += ["- 採点の経路の陽性対照（score.score_test を val で走らせ、学習中の val の予測と比べる。test は読まない）: "
                + "、".join(f"{k.removeprefix('dia_P1W2_')} 一致 {v['match']}・一つ前の epoch と一致 {v.get('control_other_epoch', {}).get('match')}"
                           for x in sp for k, v in x["runs"].items()) + f" → pass {all(x['pass'] for x in sp)}", ""]
    gtt = rj(P1W2 / "signals_gt_test.json")
    if gtt:
        out += [f"- 正解の腕の test の信号: 工程の正解と一致 {gtt['matches_phase_gt']}、一フレームを書き換えた写しは一致しない "
                f"{not gtt['one_frame_changed_copy_matches']}（{gtt['frames']} フレーム）", ""]
    keys = [("AP", "overall mAP"), ("target_AP", "signature class AP"), ("control_AP", "陰性対照群 AP")]
    plain = rj(P1 / "scores/test/plain.json")
    wr = rj(P1W2 / "w.json")
    out += ["### test（三つの seed の選定の記録を push した後に採点）", "",
            "| 腕 | seed | " + " | ".join(k[1] for k in keys) + " | 採点した記録 |", "|---|---|" + "---|" * (len(keys) + 1)]
    if plain:
        out.append("| 検出塔単独 | — | " + " | ".join(f(plain["metrics"][k]) for k, _ in keys) + " | p1_final/scores/test/plain.json |")
    res = {}
    for arm in W2_ARMS:
        per = []
        for sd in W2_SEEDS:
            rec, name = w2_test(arm, sd, sel)
            if rec is None:
                out.append(f"| {arm} | {sd} | " + " | ".join(MISSING for _ in keys) + f" | {name}（無い） |")
                per.append(None)
                continue
            per.append({k: rec["metrics"][k] for k, _ in keys})
            out.append(f"| {arm} | {sd} | " + " | ".join(f(rec["metrics"][k]) for k, _ in keys) + f" | {name}"
                       + ("（対の契約の記録）" if sd == 123 else "") + " |")
        # 三つの seed が揃わなければ平均を出さない（欠けた seed を黙って落とした平均で差を読まない）
        means = {k: ms([x[k] for x in per]) if None not in per else (None, None) for k, _ in keys}
        out.append(f"| {arm} 平均 ± SD | | " + " | ".join(f"{f(means[k][0])} ± {f(means[k][1])}" for k, _ in keys) + " | |")
        res[arm] = {"by_seed": per, "mean_sd": means}
    w_t = (wr or {}).get("test", {}).get("w")
    out += ["", f"w（空の腕の三つの seed の test の SD、p1_w2/w.json）: {f(w_t)}。差の絶対値が w 以下なら「中」、超えたら「外」。", "",
            "| 差（overall mAP、seed の平均） | test | 読み | val |", "|---|---|---|---|"]

    def mt(arm):
        if arm == "plain":
            return (plain or {}).get("metrics", {}).get("AP")
        return res[arm]["mean_sd"]["AP"][0]

    def mv(arm):
        if arm == "plain":
            return (rj(P1 / "scores/val/plain.json") or {}).get("metrics", {}).get("AP")
        x = [w2_val(arm, sd, sel) for sd in W2_SEEDS]
        return None if None in x else float(np.mean(x))
    diffs = {}
    for a, b in (("pred_noCF", "empty"), ("pred_noCF", "shuffle"), ("gt", "empty"), ("gt", "pred_noCF"), ("pred_noCF", "plain"), ("empty", "plain")):
        dt_ = None if mt(a) is None or mt(b) is None else mt(a) - mt(b)
        dv = None if mv(a) is None or mv(b) is None else mv(a) - mv(b)
        diffs[f"{a}_minus_{b}"] = {"test": dt_, "val": dv}
        out.append(f"| {a} − {'検出塔単独' if b == 'plain' else b} | {sgn(dt_)} | {inout(dt_, w_t)} | {sgn(dv)} |")
    out.append("")
    oc = rj(P1W2 / "order_check.json")
    if oc:
        out += [f"- 順序の確かめ（p1_w2/order_check.json）: 選定の記録の push の後に採点 {oc.get('i_ok')}、w の記録の push の後に予測・入れ替え・正解の腕 {oc.get('j_ok')}、"
                f"run ごとに一度 {oc.get('each_once')}", ""]
    vals["p1_w2"] = {"levels": {a: fin[a]["chosen"] for a in W2_ARMS}, "test": res, "w": wr, "diffs": diffs}


def sec_probes(out):
    out += ["## 8. 学習なしの見積もりと確かめ（契約の修正 3・11・12・13）", "",
            "表と規則の結果は次に置いた（それぞれ出た時点で利用者に示した）。この文書には写さない。", ""]
    for rel, what in (("probe/REPORT.md", "修正 3（P→T の学習なしの見積もり。S0〜S2 と上限の参照）"),
                      ("probe2/REPORT.md", "修正 11（上乗せの情報・足し方・窓）、修正 12（枠ごとの付け直しの val）、修正 13（学習なしの形の test）")):
        out.append(f"- {what}: {rel}" + ("" if (A / rel).exists() else f"（{MISSING}: 無い）"))
    out.append("")


def sec_predictions(d, out, vals):
    w_t = (d.w or {}).get("test", {}).get("w")
    w_v = (d.w or {}).get("val", {}).get("w")
    tw = vals["tower"]
    p1 = None if tw["d_val_vs_1207"] is None or w_v is None else abs(tw["d_val_vs_1207"]) <= w_v
    p2 = all(ok for _, ok in vals["marks"]["nograd_flat"]) if vals["marks"]["nograd_flat"] else None
    dif = vals["diffs"]
    shuf = [x["test"]["shuffle"] for x in dif.values()]
    tow = [x["test"]["tower"] for x in dif.values()]
    p3 = None if w_t is None or None in shuf else all(abs(x) <= w_t for x in shuf)
    p4 = None if w_t is None or None in tow else all(abs(x) <= w_t for x in tow)
    mk = vals["marks"]
    p5 = mk["runs_init_chosen"] > mk["runs"] / 2 if mk["runs"] else None
    rows = [("1", "工程塔単独の val の seed の平均は 12-07 の 0.8705 と目安の中で合う", p1,
             f"差 {sgn(tw['d_val_vs_1207'])}、val の w {f(w_v)}（test の w {f(w_t)}、12-07 の目安 0.0224）"),
            ("2", "勾配が届かない型の W1 の空の腕は、どの epoch でも出発点と同じ値", p2, "5 節の最後の行"),
            ("3", "全ての構成で、予測と入れ替えの差は test で w の中", p3,
             f"外の構成 {sum(abs(x) > w_t for x in shuf) if p3 is not None else MISSING} / {len(shuf)}"),
            ("4", "全ての構成で、予測と塔単独の差は test で w の中", p4,
             f"外の構成 {sum(abs(x) > w_t for x in tow) if p4 is not None else MISSING} / {len(tow)}"),
            ("5", "学習前が選ばれる構成が半分を超える（run の数で読む。12-08 は 51 本中 48 本）", p5,
             f"{mk['runs_init_chosen']} / {mk['runs']} 本（構成で三 seed とも: {mk['configs_all_seeds_init']} / {mk['configs']}）")]
    out += ["## 9. 予測（5 節）の当たり外れ", "", "| # | 予測 | 当たり | 根拠 |", "|---|---|---|---|"]
    for n, txt, ok, why in rows:
        out.append(f"| {n} | {txt} | {MISSING if ok is None else ('当たり' if ok else '外れ')} | {why} |")
    out.append("")
    vals["predictions"] = {n: ok for n, _, ok, _ in rows}


def sec_omitted(d, out):
    p1plan = rj(P1_4 / "plan.json")
    out += ["## 10. 省いた組と未測定", "",
            f"- 腕の計画の省いた組: {d.plan['omitted'] or 'なし'}（W1 の勾配が届かない空の腕 3 構成は SPEC 2.5 節の規則で 1 倍の一本だけ。残りの水準は省いた）",
            f"- P1: {', '.join(o['arm'] + '（' + o['reason'] + '）' for o in (p1plan or {}).get('omitted', [])) or 'なし'}"]
    miss = [d.name(c) for c in d.configs() if None in d.vals(c, "test")]
    out += [f"- test の採点が欠けた構成: {', '.join(miss) or 'なし'}", "",
            "## 11. 注記", "",
            "- Fold A の test の三本（04、05、07）は、ほかの Fold の val に現れる（規約 folds の「val と test の重なり」）。"
            "val に一度も入らない動画は Fold A の test に無いので、その副次の集計は作れない",
            "- 副指標と工程の群の値は並べるだけで、判定に使わない。結果を見てから規則を足していない", ""]


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(A))
    a = ap.parse_args()
    od = Path(a.out_dir)
    d = Data()
    vals = {"task_id": D.TASK_ID}
    out = ["# DIA 測定 1: offline の工程塔の学び直しと、検出塔から工程塔へ渡す四つの型（Fold A の test、bengio）", "",
           f"契約 {D.TASK_ID}。この文書は tools/report.py が記録から書いた（手で写していない）。値は macro Jaccard（工程）と overall mAP（検出）。", ""]
    sec_tower(d, out, vals)
    sec_configs(d, out, vals)
    sec_metrics(d, out)
    sec_w(d, out, vals)
    sec_marks(d, out, vals)
    sec_p1(d, out, vals)
    sec_p1_w2(out, vals)
    sec_probes(out)
    sec_predictions(d, out, vals)
    sec_omitted(d, out)
    (od / "REPORT.md").write_text("\n".join(out) + "\n")
    D.write_json(od / "report_values.json", vals)
    print(f"wrote REPORT.md ({len(out)} lines) and report_values.json")


if __name__ == "__main__":
    main()
