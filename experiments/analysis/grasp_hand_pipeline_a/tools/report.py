"""REPORT.md を集計の記録から書く（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio、SPEC §8・§11、Task E）。本体の .venv。CPU だけを使う。

読むもの: aggregate.json（aggregate.py の出力）。値は全て記録から写す。手で数値を書かない。
読み方（SPEC §8）: 差の絶対値が物差し w（seed 間の SD のプール）以下なら「中」と書き、符号で解釈しない。予測の当たり外れも同じ規則で読む。

    .venv/bin/python …/report.py
"""
from __future__ import annotations

import json

import gp_common as G
import plan as P

A = G.ANALYSIS


def f4(x, n=4):
    return "—" if x is None else f"{x:.{n}f}"


def sc(s):
    if s is None:
        return "—"
    for v, t in ((1 / 3, "×1/3"), (1.0, "×1"), (3.0, "×3")):
        if abs(s - v) < 1e-4:
            return t
    return f"×{s:g}"


def m(rows, n, k):
    r = rows.get(n)
    return None if r is None or not r.get("complete") else r[k]["mean"]


def diff(rows, a, b, k, w):
    x, y = m(rows, a, k), m(rows, b, k)
    if x is None or y is None:
        return None
    d = x - y
    return {"a": a, "b": b, "d": d, "d_over_w": d / w if w else None, "inside": abs(d) <= w if w else None}


def verdict(d):
    if d is None:
        return "UNKNOWN（未完了）"
    return "中" if d["inside"] else ("上" if d["d"] > 0 else "下")


def pairs_for(scope):
    out = []
    for g in ("T1", "T3"):
        out += [(f"{scope}/{g}/pred_D0", f"{scope}/{g}/empty"), (f"{scope}/{g}/pred_D0r", f"{scope}/{g}/empty"),
                (f"{scope}/{g}/pred_D0r", f"{scope}/{g}/shuffle_D0r"), (f"{scope}/{g}/pred_D0r", f"{scope}/{g}/pred_D0")]
    out += [(f"{scope}/T2/pred", f"{scope}/T2/empty"), (f"{scope}/T2/pred", f"{scope}/T2/shuffle")]
    out += [(f"{scope}/T4/pred_orig", f"{scope}/T4/empty"), (f"{scope}/T4/pred_resc", f"{scope}/T4/empty"),
            (f"{scope}/T4/pred_resc", f"{scope}/T4/shuffle_resc"), (f"{scope}/T4/pred_resc", f"{scope}/T4/pred_orig")]
    for g in ("M1", "M2", "M3", "M4"):
        out += [(f"{scope}/{g}/pred", f"{scope}/{g}/empty"), (f"{scope}/{g}/pred", f"{scope}/{g}/shuffle"),
                (f"{scope}/{g}/pred", f"{scope}/{g}/hs")]
    for g in ("S1", "S2"):
        out += [(f"{scope}/{g}/pred", f"{scope}/{g}/empty"), (f"{scope}/{g}/pred", f"{scope}/{g}/hs")]
    out += [(f"{scope}/M2/pred", f"{scope}/M1/pred"), (f"{scope}/M4/pred", f"{scope}/M3/pred")]
    out += [(f"{scope}/G-L1/D", f"{scope}/G-L1/empty")]
    for L in (1, 2):
        out += [(f"{scope}/G-L{L}/DGH", f"{scope}/G-L1/empty"), (f"{scope}/G-L{L}/DGH", f"{scope}/G-L{L}/DGH-S"),
                (f"{scope}/G-L{L}/DGH", f"{scope}/G-L{L}/DGH-U"), (f"{scope}/G-L{L}/DGH", f"{scope}/G-L1/D")]
    return out


def main():
    ag = json.loads((A / "aggregate.json").read_text())
    proc, det, y = ag["process"], ag["detection"], ag["yardstick"]
    wp, wd = y["process_w"], y["detection_w"]
    sel = ag["selection"]
    lines = []
    w = lines.append
    w("# REPORT — T-2026-12-15-grasp-hand-pipeline-a-bengio（非公式）")
    w("")
    w("`tools/report.py` が `aggregate.json`（`tools/aggregate.py` の出力）から書いた表。数値は全て run の記録から写した。"
      "ホスト bengio（RTX A6000 × 2）、Fold A の val。test（04・05・07）は読んでいない。")
    w("")
    w("## 物差し（seed 間の SD のプール、12-07 と同じ計算）")
    w("")
    w("| 側 | 本契約（bengio） | プールした構成の数 | 12-07（andrew） |")
    w("|---|---|---|---|")
    w(f"| 工程 macro Jaccard（3 seed） | {f4(wp)} | {y['process_configs']} | {f4(y['12-07_process_w'])} |")
    w(f"| 検出 overall mAP（2 seed） | {f4(wd)} | {y['detection_configs']} | {f4(y['12-07_detection_w'])} |")
    w("")
    pu = y.get("process_unique") or {}
    if pu.get("duplicates"):
        w(f"seed ごとの値の組が全桁で同じ構成の集まり（物差しには構成ごとに数えた。一つに数えると工程 {f4(pu['w'])}、{pu['configs']} 構成。記述だけ）:")
        w("")
        for grp in pu["duplicates"]:
            w("- " + "・".join(grp))
        w("")
        w("同じ計算になる空の腕（学習範囲ごとに concat・attn の空）のほか、×1/3 で最良 epoch 1 の W2 の腕は、保存した確率は違っても argmax が同じで値が全桁で同じになる（確かめは audit.md）。")
        w("")
    w("## 再判定 1（SPEC §3）")
    w("")
    if "rc1:det" in ag["x2_decisions"]:
        w("未収束の印で群を二倍の長さで回し直した（x2_decisions.json の rc1:det）。下の表・選定・交差適合は **100 epoch** の run。50 epoch の run は表の後に参考で置く。")
    else:
        w("長さ 50 epoch。")
    w("")
    w("| 実験条件 | 採った水準 | seed 42 の ×1/3 / ×1 / ×3 | mAP 平均 | SD | d(R0) | 標的群 AP | 陰性対照群 AP | a（seed ごと） | s（seed ごと） | 最良 epoch | 印 |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|")
    r0 = m(det, "R0", "mAP")
    for n in ("R0", "R-E", "R-Ha", "R-Has", "R-Hb", "R-Hbs", "R-Hab"):
        r = det.get(n)
        if r is None:
            w(f"| {n} | UNKNOWN（未完了） |  |  |  |  |  |  |  |  |  |  |")
            continue
        if n == "R0":
            w(f"| R0 | — | — | {f4(r['mAP']['mean'])} | — | — | {f4(r['target_AP']['mean'])} | {f4(r['negctl_AP']['mean'])} | — | — | — | — |")
            continue
        lr = " / ".join(f4(r["lr_search_seed42"][str(s)]) for s in P.SCALES)
        runs = r["runs"]
        dd = None if r["mAP"]["mean"] is None else r["mAP"]["mean"] - r0
        w(f"| {n} | {sc(r['chosen_scale'])} | {lr} | {f4(r['mAP']['mean'])} | {f4(r['mAP']['sd'])} | {f4(dd)} | "
          f"{f4(r['target_AP']['mean'])} | {f4(r['negctl_AP']['mean'])} | {', '.join(str(v['best_a']) for v in runs.values())} | "
          f"{', '.join(f4(v['best_s'], 3) if v['best_s'] is not None else '—' for v in runs.values())} | "
          f"{', '.join(str(v['best_epoch']) for v in runs.values())} | {'印' if r['unconverged_mark'] else ''} |")
    w("")
    w("| 比べるもの | 差 | 差 / w | 読み |")
    w("|---|---|---|---|")
    for a, b, t in (("R-E", "R0", "学び直しただけ"), ("R-Ha", "R-E", "持つ手を入力に足す"), ("R-Ha", "R-Has", "持つ手の中身（入力）"),
                    ("R-Hb", "R-E", "事前の偏り"), ("R-Hb", "R-Hbs", "持つ手の中身（偏り）"), ("R-Hab", "R-E", "両方")):
        d = diff(det, a, b, "mAP", wd)
        w(f"| {t}: {a} − {b} | {f4(None if d is None else d['d'])} | {f4(None if d is None else d['d_over_w'], 2)} | {verdict(d)} |")
    w("")
    ref = ag.get("detection_1x_reference") or {}
    if ref:
        w("参考: 50 epoch の run（選定に使わない）")
        w("")
        w("| 実験条件 | 採った水準 | seed 42 の ×1/3 / ×1 / ×3 | mAP 平均 | SD | 最良 epoch | 印 |")
        w("|---|---|---|---|---|---|---|")
        for n in ("R-E", "R-Ha", "R-Has", "R-Hb", "R-Hbs", "R-Hab"):
            r = ref.get(n)
            if r is None:
                continue
            lr = " / ".join(f4(r["lr_search_seed42"][str(s)]) for s in P.SCALES)
            w(f"| {n} | {sc(r['chosen_scale'])} | {lr} | {f4(r['mAP']['mean'])} | {f4(r['mAP']['sd'])} | "
              f"{', '.join(str(v['best_epoch']) for v in r['runs'].values())} | {'印' if r['unconverged_mark'] else ''} |")
        w("")
    w(f"3.4 節の点数に選んだ実験条件（6 章の規則）: **{sel['rc1']}**。選び直し（完了判定 j）: {ag['j']['reselect_same']}、対照 {ag['j']['control'].get('rc1')}")
    w("")
    if ag["crossfit"]:
        w("交差適合の run（3.4）:")
        w("")
        w("| run | 腕 | 学んだ半分 | 点数を出した半分 | 枠 | 水準 | 記録の val mAP | 最良 epoch・a |")
        w("|---|---|---|---|---|---|---|---|")
        for k, v in sorted(ag["crossfit"].items()):
            w(f"| `{k}` | {v['arm']} | {v['half']} | {v['other_half']} | {v['rows_other_half']} | {sc(v['scale'])} | {f4(v['mAP_val_record'])} | "
              f"{v['best_epoch']}・{v['best_a']} |")
        w("")
    w("## 工程塔")
    w("")
    to = proc.get("TO")
    if to:
        lr = " / ".join(f4(to["lr_search_seed42"][str(s)]) for s in P.SCALES)
        d = None if to["jaccard"]["mean"] is None else to["jaccard"]["mean"] - ag["andrew_TO"]
        w(f"TO 単独（bengio）: 採った水準 {sc(to['chosen_scale'])}、seed 42 の ×1/3 / ×1 / ×3 = {lr}、"
          f"seed ごと {', '.join(f4(v['jaccard']) for v in to['runs'].values())}、平均 {f4(to['jaccard']['mean'])}（SD {f4(to['jaccard']['sd'])}）、"
          f"frame accuracy {f4(to['accuracy']['mean'])}。12-07（andrew）の {ag['andrew_TO']} との差 {f4(d)}"
          f"（差 / w = {f4(None if d is None or not wp else d / wp, 2)}）")
        w("")
    for scope in P.SCOPES:
        w(f"### 学習範囲 {scope}")
        w("")
        x2g = sorted(k.split(":")[0] for k in ag["x2_decisions"] if k.endswith(":" + scope))
        if x2g:
            w(f"未収束の印で二倍の長さ（100 epoch）で回し直した群: {'、'.join(x2g)}（x2_decisions.json）。表のその群の値は 100 epoch の run（L の列）。"
              "50 epoch の run は差の表の後に参考で置く。")
            w("")
        w("| 構成 | L | 採った水準 | seed 42 の ×1/3 / ×1 / ×3 | Jaccard 平均 | SD | frame acc | d(同じ群の空) | d(TO) | 最良 epoch | 印 |")
        w("|---|---|---|---|---|---|---|---|---|---|---|")
        names = sorted([n for n in proc if n.startswith(scope + "/")], key=lambda n: (n.split("/")[1], n))
        for n in names:
            r = proc[n]
            gname = n.split("/")[1]
            emp = f"{scope}/{'G-L1' if gname.startswith('G-') else gname}/empty"
            de = diff(proc, n, emp, "jaccard", wp)
            dt = diff(proc, n, "TO", "jaccard", wp)
            lr = " / ".join(f4(r["lr_search_seed42"][str(s)]) for s in P.SCALES)
            ep = "・".join(sorted({str(v["epochs"]) for v in r["runs"].values()})) or "—"
            w(f"| {n} | {ep} | {sc(r['chosen_scale'])} | {lr} | {f4(r['jaccard']['mean'])} | {f4(r['jaccard']['sd'])} | {f4(r['accuracy']['mean'])} | "
              f"{'—' if n == emp or de is None else f4(de['d'])} | {f4(None if dt is None else dt['d'])} | "
              f"{', '.join(str(v['best_epoch']) for v in r['runs'].values())} | {'印' if r['unconverged_mark'] else ''} |")
        w("")
        w("| 比べるもの | 差（Jaccard） | 差 / w | 読み | 差（frame acc） |")
        w("|---|---|---|---|---|")
        for a, b in pairs_for(scope):
            d = diff(proc, a, b, "jaccard", wp)
            da = diff(proc, a, b, "accuracy", wp)
            w(f"| {a} − {b} | {f4(None if d is None else d['d'])} | {f4(None if d is None else d['d_over_w'], 2)} | {verdict(d)} | "
              f"{f4(None if da is None else da['d'])} |")
        allc = sel["all"].get(scope)
        if allc:
            d = diff(proc, f"{scope}/ALL-{allc}/pred", f"{scope}/ALL-{allc}/empty", "jaccard", wp)
            da = diff(proc, f"{scope}/ALL-{allc}/pred", f"{scope}/ALL-{allc}/empty", "accuracy", wp)
            w(f"| {scope}/ALL-{allc}/pred − 空 | {f4(None if d is None else d['d'])} | {f4(None if d is None else d['d_over_w'], 2)} | "
              f"{verdict(d)} | {f4(None if da is None else da['d'])} |")
        w("")
        ref1 = {n: r for n, r in (ag.get("process_1x_reference") or {}).items() if n.startswith(scope + "/")}
        if ref1:
            w("参考: 回し直す前の 50 epoch の run（集計と選定に使わない）")
            w("")
            w("| 構成 | 採った水準 | seed 42 の ×1/3 / ×1 / ×3 | Jaccard 平均 | SD | 最良 epoch | 印 |")
            w("|---|---|---|---|---|---|---|")
            for n, r in sorted(ref1.items()):
                lr = " / ".join(f4(r["lr_search_seed42"][str(s)]) for s in P.SCALES)
                w(f"| {n} | {sc(r['chosen_scale'])} | {lr} | {f4(r['jaccard']['mean'])} | {f4(r['jaccard']['sd'])} | "
                  f"{', '.join(str(v['best_epoch']) for v in r['runs'].values())} | {'印' if r['unconverged_mark'] else ''} |")
            w("")
        w(f"ALL の組（6 章の規則）: **{allc}**")
        w("")
    # 全体の空と TO 単独（SPEC §5.2）
    w("### 「全体」の空と TO 単独（同じ水準・seed の run の値）")
    w("")
    w("| 構成 | 水準 | seed ごとの値 | TO 単独の同じ水準・seed | 一致 |")
    w("|---|---|---|---|---|")
    for n, r in sorted(proc.items()):
        if not n.startswith("full/") or not n.endswith("/empty") or r["chosen_scale"] is None:
            continue
        vals = {s: v["jaccard"] for s, v in r["runs"].items()}
        same_scale = to is not None and to["chosen_scale"] is not None and abs(r["chosen_scale"] - to["chosen_scale"]) < 1e-6
        tv = {s: v["jaccard"] for s, v in to["runs"].items()} if same_scale else {}
        eq = [vals[s] == tv.get(s) for s in vals] if tv else []
        w(f"| {n} | {sc(r['chosen_scale'])} | {', '.join(f4(v, 6) for v in vals.values())} | "
          f"{', '.join(f4(v, 6) for v in tv.values()) if tv else '水準が違う'} | {('全て一致' if all(eq) else '不一致あり') if eq else '—'} |")
    w("")
    # 予測（SPEC §8）
    w("## 予測の当たり外れ（SPEC §8。差の絶対値が w 以下を「中」と読む）")
    w("")
    p1 = [diff(det, "R-Ha", "R-Has", "mAP", wd), diff(det, "R-Hb", "R-Hbs", "mAP", wd)]
    w(f"1. R-Ha − R-Has = {f4(None if p1[0] is None else p1[0]['d'])}、R-Hb − R-Hbs = {f4(None if p1[1] is None else p1[1]['d'])}（w = {f4(wd)}）→ "
      f"{'UNKNOWN' if None in p1 else ('当たり' if all(d['inside'] for d in p1) else '外れ')}")
    preds2 = [n for n in proc if n.startswith("W2/") and (n.split("/")[2].startswith("pred") or n.split("/")[2] in ("D", "DGH-U", "DGH"))]
    d2 = [diff(proc, n, "TO", "jaccard", wp) for n in sorted(preds2)]
    over = [d for d in d2 if d is not None and d["d"] > wp]
    w(f"2. W2 の予測 {len(d2)} 構成のうち TO 単独を w より大きく上回るもの {len(over)} 件"
      f"{'（' + '、'.join(d['a'] for d in over) + '）' if over else ''} → {'UNKNOWN' if None in d2 or not d2 else ('当たり' if not over else '外れ')}")
    d3 = [diff(proc, f"full/{g}/{a}", f"full/{g}/empty", "jaccard", wp) for g, a in
          (("T1", "pred_D0"), ("T1", "pred_D0r"), ("T2", "pred"), ("T3", "pred_D0"), ("T3", "pred_D0r"), ("T4", "pred_orig"), ("T4", "pred_resc"))]
    w(f"3. 全体の T の予測 − 空: {', '.join(f4(None if d is None else d['d']) for d in d3)} → "
      f"{'UNKNOWN' if None in d3 else ('当たり' if all(d['inside'] for d in d3) else '外れ')}")
    d4 = [diff(proc, f"{s}/{g}/pred", f"{s}/{g}/hs", "jaccard", wp) for s in P.SCOPES for g in ("M1", "M2", "M3", "M4", "S1", "S2")]
    w(f"4. M・S の予測 − 持つ手だけ入れ替え（W2・全体）: {', '.join(f4(None if d is None else d['d']) for d in d4)} → "
      f"{'UNKNOWN' if None in d4 else ('当たり' if all(d['inside'] for d in d4) else '外れ')}")
    d5 = [diff(proc, f"{s}/{a}/pred", f"{s}/{b}/pred", "jaccard", wp) for s in P.SCOPES for a, b in (("M2", "M1"), ("M4", "M3"))]
    w(f"5. 出力の後 − 入力（M2 − M1、M4 − M3、W2・全体）: {', '.join(f4(None if d is None else d['d']) for d in d5)} → "
      f"{'UNKNOWN' if None in d5 else ('当たり' if all(d['inside'] for d in d5) else '外れ')}")
    w("")
    w("## 選んだ構成の co-primary（SPEC §8）")
    w("")
    for scope in P.SCOPES:
        allc = sel["all"].get(scope)
        if allc:
            da = diff(proc, f"{scope}/ALL-{allc}/pred", f"{scope}/ALL-{allc}/empty", "accuracy", wp)
            w(f"- {scope} の ALL（{allc}）: frame accuracy の差（予測 − 空）{f4(None if da is None else da['d'])}"
              f"{' **印: baseline より低い**' if da is not None and da['d'] < 0 else ''}")
    if sel["rc1"]:
        dt = diff(det, sel["rc1"], "R0", "target_AP", wd)
        w(f"- 3.4 の点数（{sel['rc1']}）: 標的群 AP の差（− R0）{f4(None if dt is None else dt['d'])}"
          f"{' **印: baseline より低い**' if dt is not None and dt['d'] < 0 else ''}")
    w("")
    w("## 未収束の印と二倍の長さ")
    w("")
    if ag["x2_decisions"]:
        w("群ごとの回し直し（x2_decisions.json。決めた時点で二倍の群の値は見ていない）:")
        w("")
        w("| 群 | 印の付いた構成（水準・seed）: 一倍 → 二倍 | 決めたこと |")
        w("|---|---|---|")
        for k, v in ag["x2_decisions"].items():
            tr = "; ".join(f"{x['config']} {sc(x['scale'])} seed {x['seed']}: {f4(x['1x'], 6)}（{x['1x_best_epoch']}）→ {f4(x['2x'], 6)}（{x['2x_best_epoch']}）"
                           for x in v["trigger"])
            w(f"| {k}: {v['group']} | {tr} | {v['decision']} |")
    else:
        w("群ごとの回し直し: なし")
    w("")
    if ag["x2_runs"]:
        w("| 構成 | 水準 | seed | 一倍 | 一倍の最良 epoch | 二倍 | 二倍の最良 epoch | 二倍が上回る |")
        w("|---|---|---|---|---|---|---|---|")
        for x in ag["x2_runs"]:
            w(f"| {x['config']} | {sc(x['scale'])} | {x['seed']} | {f4(x['1x'])} | {x['1x_best_epoch']} | {f4(x['2x'])} | {x['2x_best_epoch']} | {x['2x_better']} |")
        w("")
    w("## 計画と完了（完了判定 i）")
    w("")
    i = ag["i"]
    w(f"計画 {i['planned']} 本、計画どおり完了 {i['done_matching']} 本、計画にあって未完了 {len(i['planned_not_done'])} 本、"
      f"計画に無い完了 {len(i['done_not_planned'])} 本。対照（記録を一件外す）: {i.get('control')}")
    if i["done_not_planned"]:
        w("")
        w("計画に無い完了: " + "、".join(f"{x[0]} {sc(x[1])} seed {x[2]} L{x[3]}" for x in i["done_not_planned"]))
    (A / "REPORT.md").write_text("\n".join(lines) + "\n")
    print(f"REPORT.md {len(lines)} 行")


if __name__ == "__main__":
    main()
