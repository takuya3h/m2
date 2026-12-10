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
    """修正 1（学習の長さ）と修正 2（界面の学習率）の記録。"""
    t4, t8, c4 = rj(P1_4 / "trigger_4ep.json"), rj(A / "p1_e8/trigger_8ep.json"), rj(A / "p1_e8/first4_vs_4ep.json")
    sm, ck, pd = rj(P1 / "summary.json"), rj(P1 / "checks.json"), rj(P1 / "plan_diff_all.json")
    out += ["### 学習の長さと界面の学習率（spec.yaml meta.amendments の修正 1・2、利用者の決定 2026-12-09）", "",
            "修正を受け取った時点（12:28 JST と 17:09 JST）で、P1 の test は一本も採点していない。", ""]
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
        out += [f"{MISSING}（修正 2 の水準の選定の記録 p1_final/summary.json が無い）", ""]
        vals["p1_lr"] = None
        return
    lv = sm["levels"]
    tags = [t for t in LV_ORDER if any(t in v["values_seed42"] for v in lv.values())]
    out += ["seed 42 の水準ごとの val の overall mAP（学習前と 8 つの epoch の終わりの最良。発散した水準は学習前の値）:", "",
            "| 腕 | " + " | ".join(f"×{LV_NAME[t]}" for t in tags) + " | 最初に採った水準 | 足した外側 | 採った水準 | 印（外側を採った） |",
            "|---|" + "---|" * (len(tags) + 4)]
    for arm, v in lv.items():
        cells = [f(v["values_seed42"].get(t)) + ("（発散）" if v["states_seed42"].get(t) == "発散" else "") for t in tags]
        out.append(f"| {arm} | " + " | ".join(cells) + f" | ×{LV_NAME[v['chosen_first']]} | "
                   + (f"×{LV_NAME[v['extra']]}" if v["extra"] else "なし") + f" | ×{LV_NAME[v['chosen']]} | {'印' if v['extra_chosen'] else ''} |")
    out += ["", "run ごとの val の overall mAP（4 epoch、1 倍の 8 epoch、採った水準。epoch は採った水準の run で選んだもの）:", "",
            "| 腕 | seed | 採った水準 | epoch | 4 epoch | 1 倍の 8 epoch | 採った水準 | 印（最良が最後の epoch） |", "|---|---|---|---|---|---|---|---|"]
    for run, v in sm["runs"].items():
        out.append(f"| {v['arm']} | {v['seed']} | ×{LV_NAME[v['level']]} | {v['chosen_epoch']} | {f(v['val_4ep'])}"
                   + ("※" if v["val_4ep_source"] != "4 epoch の run" else "") + f" | {f(v['val_1x_8ep'])} | {f(v['val_chosen_level'])} | "
                   + ("印" if v["mark_best_at_last_epoch"] else "") + " |")
    out += ["", "※ 4 epoch の run が無い（seed 456 は最初から 8 epoch）。1 倍の 8 epoch の run の学習前〜epoch 3 から選んだ値", ""]
    if ck:
        out.append("- 検査（全ての採った run）: 学習率が計画の値と一致 {lr_all}、凍結部の要約値が前後で一致 {frozen_all}、"
                   "学ぶ重みが界面（phase_iface.）だけ {iface_only_all}、学ぶ重みの名前が全 run で同じ {iface_keys_same_all}".format(**ck["ok"]))
    if pd:
        out.append(f"- 計画と完了の差（4 epoch・1 倍の 8 epoch・水準の探索の全 run）: 計画 {pd['planned']} 本、終わった {pd['ended']} 本、"
                   f"計画に無い run {len(pd['present_not_planned'])} 本、発散 {len(pd['diverged'])} 本 → 空: {pd['empty']}")
    spec = sm.get("speculative", [])
    if spec:
        out.append("- 先回りの run（採られなかった水準のものは使わない）: " + "、".join(
            f"×{LV_NAME[x['level']]} {x['run'].removeprefix('dia_P1_')}（{'使った' if x['used'] else '使わない'}）" for x in spec))
    for run, v in sm.get("fills_vs_1x", {}).items():
        out.append(f"- 埋めの run（1 倍の回し直し）{run.removeprefix('dia_P1_')}: 元の run と epoch ごとの val が完全に一致 {v['all_equal']}、"
                   f"4 桁の丸めで一致 {v['all_equal_rounded4']}、差の絶対値の最大 {v['max_abs_diff']:.5f}")
    out.append("")
    vals["p1_lr"] = {"levels": lv, "runs": sm["runs"], "checks_ok": (ck or {}).get("ok"), "plan_diff_empty": (pd or {}).get("empty")}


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
    out += ["## 7. 予測（5 節）の当たり外れ", "", "| # | 予測 | 当たり | 根拠 |", "|---|---|---|---|"]
    for n, txt, ok, why in rows:
        out.append(f"| {n} | {txt} | {MISSING if ok is None else ('当たり' if ok else '外れ')} | {why} |")
    out.append("")
    vals["predictions"] = {n: ok for n, _, ok, _ in rows}


def sec_omitted(d, out):
    p1plan = rj(P1_4 / "plan.json")
    out += ["## 8. 省いた組と未測定", "",
            f"- 腕の計画の省いた組: {d.plan['omitted'] or 'なし'}（W1 の勾配が届かない空の腕 3 構成は SPEC 2.5 節の規則で 1 倍の一本だけ。残りの水準は省いた）",
            f"- P1: {', '.join(o['arm'] + '（' + o['reason'] + '）' for o in (p1plan or {}).get('omitted', [])) or 'なし'}"]
    miss = [d.name(c) for c in d.configs() if None in d.vals(c, "test")]
    out += [f"- test の採点が欠けた構成: {', '.join(miss) or 'なし'}", "",
            "## 9. 注記", "",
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
    sec_predictions(d, out, vals)
    sec_omitted(d, out)
    (od / "REPORT.md").write_text("\n".join(out) + "\n")
    D.write_json(od / "report_values.json", vals)
    print(f"wrote REPORT.md ({len(out)} lines) and report_values.json")


if __name__ == "__main__":
    main()
