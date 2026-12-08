"""REPORT.md を記録から書く（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda、SPEC Task E）。本体の .venv。

    .venv/bin/python …/rr_report.py --out experiments/analysis/remeasure_vlm_reread_joint_arms_folda/REPORT.md

値は aggregate.json（rr_aggregate.py）と解析の置き場の JSON から書く。手で写さない。表の小数は読むために丸める（全桁は JSON）。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import rr_common as RR
import rr_plan as P

A = RR.ANALYSIS


def load(name):
    p = A / name
    return json.loads(p.read_text()) if p.exists() else None


def f(x, n=4, sign=False):
    if x is None:
        return "未測定"
    return f"{x:+.{n}f}" if sign else f"{x:.{n}f}"


def inside(c, n=4):
    """差と、二つの揺れの幅（Task A の 3 / 本契約）の中か外か。"""
    if c is None or c.get("diff") is None:
        return "未測定"
    marks = []
    for k in ("w_taskA3", "w_this"):
        v = c.get(k, {}).get("inside")
        marks.append("—" if v is None else ("中" if v else "外"))
    return f"{f(c['diff'], n, True)}（{'/'.join(marks)}）"


def hit(v):
    return "未測定" if v is None else ("当たり" if v else "外れ")


def sec1(g, L):
    r = g["reread"]
    v0, v1 = r["failures_v0"], r["failures_v1"]
    L += ["## 1. 読み直しの前後の失敗の件数", "",
          f"入力は前の契約が保存した VLM の出力の原文 {r['rows']:,} 件。規則 v1 は鍵の前後の空白（スペース、タブ、改行）を除いてから前の版と同じ検査を行う。", "",
          "| 範囲 | v0（前の版） | v1（読み直し） |", "|---|---|---|"]
    for k, lab in (("all", "全体"), ("train", "train の動画"), ("val", "val の動画"), ("tower", "本契約のフレームの集合の中"),
                   ("tower_train", "　集合の中の train"), ("tower_val", "　集合の中の val")):
        L.append(f"| {lab} | {v0[k]:,} | {v1[k]:,} |")
    L += ["", "| 理由 | v0 全体 | v1 全体 | v0 集合の中 | v1 集合の中 |", "|---|---|---|---|---|"]
    for k in sorted(set(v0["reasons"]) | set(v1["reasons"])):
        L.append(f"| {k} | {v0['reasons'].get(k, 0):,} | {v1['reasons'].get(k, 0):,} | {v0['reasons_tower'].get(k, 0):,} | "
                 f"{v1['reasons_tower'].get(k, 0):,} |")
    L += ["", f"新たに読めた行 {r['newly_readable']:,}（前の版の理由: "
          + "、".join(f"{k} {v:,}" for k, v in r["newly_readable_by_old_reason"].items())
          + f"。本契約の集合の中 {r['newly_readable_tower']:,}）。新たに失敗した行 {r['newly_failing']}。"
          "range:A2 が増えたのは、鍵が読めて値の範囲の検査まで進んだ行である。", ""]


def sec2(g, L):
    det = g["detection"]
    L += ["## 2. 再判定 1（検出の枠のクラスの付け直し）", "",
          f"付け直さない検出塔の val の overall mAP（R0）は {f(g['r0'], 5)}。a の候補は {', '.join(str(x) for x in P.A_GRID)} の八つ。"
          "計算し直しの腕（R-E・R-H・R-C・R-HC）の学習率は前の契約で採った水準のまま。VLM の腕（R-V・R-Vs・R-all）は読み直した答え v1 で三水準を試した。", "",
          "| 腕 | 学習率 | seed 42（a, epoch） | seed 123（a, epoch） | 平均 | 標的群 AP | 陰性対照群 AP | 前の契約 | 前との差 | 印 |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for n, r in det.items():
        cells = []
        for sd in ("42", "123"):
            x = r["runs"].get(sd)
            cells.append("未測定" if x is None else f"{f(x['mAP'], 5)}（{x['best_a']}, {x['best_epoch']}）")
        marks = [m for m, on in (("a 下限", r["a_min_mark"]), ("未収束", r["unconverged_mark"])) if on]
        # seed が揃わない腕は平均と差を書かない（seed 42 の一本は表の左の列にある）
        ok = r["complete"]
        L.append(f"| {n} | ×{f(r['chosen_scale'], 3) if r['chosen_scale'] is not None else '未定'} | {cells[0]} | {cells[1]} | "
                 f"{f(r['mAP']['mean'], 5) if ok else '未測定'} | {f(r['target_AP']['mean'], 5) if ok else '未測定'} | "
                 f"{f(r['negctl_AP']['mean'], 5) if ok else '未測定'} | "
                 f"{f(r['prev']['mAP_mean'], 5)} | {f(r['diff_vs_prev'], 5, True) if ok else '未測定'} | {'、'.join(marks) or '—'} |")
    L += ["", "VLM の腕の学習率の探索（seed 42、overall mAP と選ばれた a）:", "", "| 腕 | ×1/3 | ×1 | ×3 |", "|---|---|---|---|"]
    for n in P.RC1_VLM:
        r = det[n]
        L.append(f"| {n} | " + " | ".join("未測定" if r["lr_search_seed42"][k] is None else
                                          f"{f(r['lr_search_seed42'][k]['mAP'], 5)}（{r['lr_search_seed42'][k]['best_a']}）"
                                          for k in r["lr_search_seed42"]) + " |")
    s = g["selection"]
    L += ["", f"選んだ腕（前の契約の SPEC §9 の規則）: **{s['rc1'] or '未定'}**（前の契約では {s['rc1_prev']}）。",
          f"R-all が R-HC を上回ったか: {hit(s['r_all_beats_r_hc']).replace('当たり', 'はい').replace('外れ', 'いいえ')}。"
          "Task D は前の契約の R-HC の付け直した点数を使った（作り直していない）。",
          f"選ばれた a が下限 0.05 だった腕: {'、'.join(g['a_min_marks']) or 'なし'}。", ""]


def sec3(g, L):
    proc, to = g["process"], g["to_alone"]
    L += ["## 3. 工程塔の腕（時間ヘッドと interface を最初から一緒に学ぶ）", "",
          f"参照は前の契約の TO 単独（×{to['chosen_scale']:g}）: seed 42・123・456 = "
          + "、".join(f"{f(to['runs'][s]['jaccard'])}" for s in ("42", "123", "456"))
          + f"、平均 {f(to['mean'])}、SD {f(to['sd'])}、frame accuracy の平均 {f(to['accuracy_mean'])}。", "",
          "差の後の括弧は、揺れの幅（Task A の 3 / 本契約の seed 間）の中か外か。",  "",
          "| 群 | 構成 | 学習率 | seed 42 | seed 123 | seed 456 | 平均 | SD | 最良 epoch | frame acc | TO 単独との差 | 空との差 | 入れ替えとの差 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n, r in proc.items():
        runs = r["runs"]
        vals = [f(runs[s]["jaccard"]) if s in runs else "未測定" for s in ("42", "123", "456")]
        ep = "/".join(str(runs[s]["best_epoch"]) for s in ("42", "123", "456") if s in runs) or "—"
        ve = "—" if r.get("vs_empty") is None else inside(r["vs_empty"])
        vs = "—" if r.get("vs_shuffle") is None else inside(r["vs_shuffle"])
        L.append(f"| {r['group_id']} | {n}{' ※' if r['unconverged_mark'] else ''} | "
                 f"{'×' + f(r['chosen_scale'], 3) if r['chosen_scale'] is not None else '未定'} | {' | '.join(vals)} | "
                 f"{f(r['jaccard']['mean'])} | {f(r['jaccard']['sd'])} | {ep} | {f(r['accuracy']['mean'])} | "
                 f"{inside(r['vs_to'])} | {ve} | {vs} |")
    L += ["", "※ = 未収束の印（最良の epoch が最後の一割）。始めなかった群の構成は全て「未測定」。", "",
          "学習率の探索（seed 42、val の macro Jaccard と最良の epoch）:", "", "| 構成 | ×1/3 | ×1 | ×3 |", "|---|---|---|---|"]
    for n, r in proc.items():
        if all(v is None for v in r["lr_search_seed42"].values()):
            continue
        L.append(f"| {n} | " + " | ".join("未測定" if v is None else f"{f(v['jaccard'])}（{v['best_epoch']}）"
                                          for v in r["lr_search_seed42"].values()) + " |")
    L += ["", "空の腕と TO 単独の、同じ seed で同じ水準の値（一致は求めない）:", "",
          "| 空の腕 | 水準 | seed | 空 | TO 単独 | 差 | 最良 epoch（空 / TO） | val の確率が全て一致 |", "|---|---|---|---|---|---|---|---|"]
    for x in g["empty_vs_to_same_seed_scale"]:
        L.append(f"| {x['empty']} | ×{x['scale']:g} | {x['seed']} | {f(x['empty_jaccard'])} | {f(x['to_jaccard'])} | "
                 f"{f(x['diff'], 4, True)} | {x['empty_best_epoch']} / {x['to_best_epoch']} | {'はい' if x['val_probs_equal'] else 'いいえ'} |")
    s = g["selection"]
    cp = s["process_co_primary"]
    L += ["", f"選んだ構成（SPEC §8）: **{s['process']}**（候補 {len(s['process_candidates'])}: {'、'.join(s['process_candidates'])}）。"]
    if cp is not None:
        L.append(f"TO 単独との差: macro Jaccard {f(cp['jaccard_vs_to'], 4, True)}、frame accuracy {f(cp['accuracy_vs_to'], 4, True)}"
                 f"{'。co-primary が逆向き（印）' if cp['opposite'] else ''}。")
    u = g["unconverged"]
    L += [f"未収束の印: 工程 {'、'.join(u['process']) or 'なし'}、検出 {'、'.join(u['detection']) or 'なし'}。", ""]
    if u["x2_runs"]:
        L += ["二倍の長さの run:", "", "| 構成 | 水準 | seed | macro Jaccard | 最良 epoch |", "|---|---|---|---|---|"]
        L += [f"| {x['config']} | ×{x['scale']:g} | {x['seed']} | {f(x['jaccard'])} | {x['best_epoch']} |" for x in u["x2_runs"]]
        L.append("")
    for d in g["i"]["decisions"]:
        if d["kind"] in ("marks", "x2", "x2_result", "x2_group"):
            L.append(f"- 群 {d['group_id']} の {d['kind']}: " + json.dumps({k: d[k] for k in d if k in (
                "marked", "start", "estimate_seconds", "estimated_finish_jst", "better", "configs")}, ensure_ascii=False))
    L.append("")


def sec4(g, L):
    y = g["yardstick"]
    L += ["## 4. 揺れの幅", "", "| 側 | Task A の 3（前の契約、重複を除いた後） | 本契約の seed 間（構成の数） | 本契約で全桁同じだった組 |", "|---|---|---|---|",
          f"| 工程 | {f(y['process']['w_taskA3'])}（除く前 {f(y['process']['w_taskA3_before'])}） | {f(y['process']['w'])}（{y['process']['configs']}） | "
          f"{json.dumps(y['process']['duplicates'], ensure_ascii=False) if y['process']['duplicates'] else 'なし'} |",
          f"| 検出 | {f(y['detection']['w_taskA3'], 5)} | {f(y['detection']['w'], 5)}（{y['detection']['configs']}） | "
          f"{json.dumps(y['detection']['duplicates'], ensure_ascii=False) if y['detection']['duplicates'] else 'なし'} |", ""]


def sec5(g, L):
    p = g["predictions"]
    L += ["## 5. 予測（SPEC §7、起票者が測る前に書いた）の当たり外れ", "",
          "「揺れの幅の中」の予測は、揺れの幅ごとに、測れた対が全て中なら当たり。", "",
          "| 番号 | 予測 | 値 | Task A の 3 の幅で | 本契約の幅で |", "|---|---|---|---|---|",
          f"| 1 | {p['1']['text']} | {p['1']['value']:,} | {hit(p['1']['hit'])} | {hit(p['1']['hit'])} |"]
    for k in ("2", "3", "4", "5"):
        x = p[k]
        val = "; ".join(f"{n} {inside(c, 5 if n.startswith('R-') else 4)}" for n, c in x["pairs"].items())
        part = "（測れた対だけ。一部未測定）" if x.get("unmeasured") else ""
        L.append(f"| {k} | {x['text']} | {val} | {hit(x['hit_by_yardstick'].get('w_taskA3'))}{part} | {hit(x['hit_by_yardstick'].get('w_this'))}{part} |")
    x = p["6"]
    val = f"a {x['best_a']}、mAP {f(x['mAP_mean'], 5)}（前 {f(x['prev_mAP_mean'], 5)}）"
    L += [f"| 6 | {x['text']} | {val} | {hit(x['hit'])} | {hit(x['hit'])} |", ""]
    um = sorted({n for k in ("2", "3", "4", "5") for n in p[k]["unmeasured"]})
    if um:
        L += [f"測れなかった対（構成の run が揃っていない。始めなかった群は 6 節）: {'、'.join(um)}。", ""]


def sec6(g, L, par):
    i, h = g["i"], g["h"]
    L += ["## 6. 始めなかった群と省いた組、上限の判定の記録", "",
          f"T0 {i['t0_jst']}、上限 60 分の締め切り {i['deadline_jst']}。Task D の最後の run の終わり {i['task_d_last_end_jst'] or '未測定'}"
          f"（上限を超えた時間 {f(i['task_d_over_cap_seconds'], 0)} 秒）。Task C の最後の run の終わり {i['task_c_last_end_jst'] or '未測定'}"
          "（Task C は空いている GPU で並べて回した。上限の判定は Task D の群に掛かる）。", "",
          "| 群 | 判定の時刻 | 使った実測（本数） | 所要の中央値（秒） | 見込み（秒） | 見込みの終わり | 始めたか |", "|---|---|---|---|---|---|---|"]
    for d in i["decisions"]:
        if d["kind"] != "group":
            continue
        L.append(f"| {d['group_id']} | {d.get('now_jst') or '—'} | {len(d.get('basis_seconds') or [])} | {f(d.get('median_seconds'), 1)} | "
                 f"{f(d.get('estimate_seconds'), 1)} | {d.get('estimated_finish_jst') or ('最初の群は見込みを出さない' if d.get('first') else '—')} | "
                 f"{'始めた' if d['start'] else '始めない' + ('（' + d['reason'] + '）' if d.get('reason') else '')} |")
    ns = h["not_started_groups"]
    L += ["", "始めなかった群（未測定。値を推し量らない）: " + ("なし" if not ns else "、".join(
        f"群 {x['group_id']} {x['name']}（{'・'.join(x['configs'])}）" for x in ns)) + "。",
          f"計画した run（始めた群と Task C）{h['planned']} 本のうち完了 {h['done_matching']} 本。計画にあって完了していない組: "
          f"{h['planned_not_done'] or 'なし'}。省いた組: "
          f"{'なし（Task A で材料が全て在った）' if load('a_materials.json')['materials_all_ok'] else 'a_materials.json を見よ'}。",
          f"上限の判定し直し: 記録した判定と同じ {i['replay_matches_record']}。上限を一分にした写しでは二つ目以降の群が全て始めない判定 "
          f"{i['control_1min_stops_from_group2']}。", ""]
    d = g["durations"]
    L += [f"一本あたりの所要（秒、並べて回した壁時計）: Task D {d['D']['n']} 本 中央値 {f(d['D']['median'], 1)}（{f(d['D']['min'], 1)}〜{f(d['D']['max'], 1)}）、"
          f"Task C {d['C']['n']} 本 中央値 {f(d['C']['median'], 1)}（{f(d['C']['min'], 1)}〜{f(d['C']['max'], 1)}）。"
          f"落ちた run: {len(g['failed_runs'])} 本（うち利用者の指示で止めた run "
          f"{sum(1 for e in g['failed_runs'] if e.get('stopped_by_user'))} 本: "
          f"{'、'.join(e['tag'] for e in g['failed_runs'] if e.get('stopped_by_user')) or 'なし'}）。", ""]
    if par:
        L += ["並べて回す本数: Task D は GPU 1 枚あたり 6 本（計 12）、Task C は 2 本。並べても値が変わらないことの確かめ"
              "（同じ run を一本だけで回した値との一致、val の予測の全要素）:", "",
              "| 対 | 一致 | 並べた run | 一本だけの run | 値 |", "|---|---|---|---|---|"]
        for r in par["pairs"]:
            L.append(f"| {r['name']} | {'はい' if r['equal'] else 'いいえ'} | {r['x'].split('/')[-1]} | {r['y'].split('/')[-1]} | "
                     f"{r.get('x_value')} / {r.get('y_value')} |")
        L.append("")


def sec7(L):
    g_ = load("g_videos.json")
    rows = [("a", "b_vlm_reread.json", "a_v0_failures_match", "a_newly_matches_prediction_1"),
            ("b", "b_vlm_reread.json", "b_answer_diff", None), ("c", "b_iface_controls.json", "c_pass", "c_control_pass"),
            ("e", "b_signals.json", "e_pass", "e_control_pass"), ("f", "b_rc1_controls.json", "f_pass", "f_control_pass")]
    L += ["## 7. 完了判定の記録", "", "| 判定 | 記録 | 値 |", "|---|---|---|"]
    for k, fn, a1, a2 in rows:
        x = load(fn)
        L.append(f"| {k} | {fn} | {a1} = {x.get(a1)}" + (f"、{a2} = {x.get(a2)}" if a2 else "") + " |")
    dp = load("b_default_path.json")
    L.append("| d | b_default_path.json | " + "、".join(f"{r['name']} 一致 {r['equal']}" for r in dp["pairs"]) + " |")
    if g_:
        L.append(f"| g | g_videos.json | g_pass = {g_['g_pass']}（{', '.join(g_['videos_read'])}）、対照 04 を混ぜると落ちる "
                 f"{g_['control']['fails_as_expected']} |")
    L += ["| h・i | aggregate.json | 6 節 |", ""]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--agg", default=str(A / "aggregate.json"))
    a = ap.parse_args()
    g = json.loads(Path(a.agg).read_text())
    par = load("b_parallel.json")
    pi_path = Path(a.agg).parent / "predictions_index.json"
    pi = json.loads(pi_path.read_text()) if pi_path.exists() else None
    L = ["# VLM の答えの読み直しと、工程塔へ渡す腕を最初から学ぶ形での測り直し（非公式）", "",
         f"task_id {RR.TASK_ID}。前の契約 {RR.PREV_TASK_ID}。andrew（RTX A6000 × 2）、Fold A の train と val だけ（test の動画は読んでいない）。",
         "値は記録（aggregate.json ほか）から rr_report.py が書いた。表の小数は読むために丸めた（全桁は JSON）。", ""]
    sec1(g, L)
    sec2(g, L)
    sec3(g, L)
    sec4(g, L)
    sec5(g, L)
    sec6(g, L, par)
    sec7(L)
    if pi:
        L += ["## 8. 保存場所", "", f"全 {pi['n_runs']} 本の run の、選んだ epoch の val の予測と epoch ごとの val の指標の経路と hash は "
              f"predictions_index.json（記録の hash と一致 {pi['all_hashes_match']}）。run の証拠は {RR.O / 'runs/phase1'}、"
              f"実行の記録は {RR.O / 'sched'}（repo の外）。", ""]
    Path(a.out).write_text("\n".join(L) + "\n")
    print(f"{len(L)} 行")


if __name__ == "__main__":
    main()
