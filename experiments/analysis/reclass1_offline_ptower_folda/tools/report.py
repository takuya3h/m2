"""REPORT.md を集計の記録から書く（非公式 T-2026-12-07-reclass1-offline-ptower-folda、Task G）。本体の .venv。CPU だけを使う。

読むもの: aggregate.json（aggregate.py の出力）、x2_decisions.json、plan_inventory.json（揺れの幅の規則）。
値は全て記録から写す。手で数値を書かない。予測の当たり外れは SPEC §8 の文と plan_inventory.json の規則（d の絶対値 ≤ w を中）で読む。
選んだ構成の run の予測のファイルの経路と sha256 は predictions_index.json に書く。

    .venv/bin/python …/report.py
"""
from __future__ import annotations

import json

import rc_common as R
from rc_common import C

A = R.ANALYSIS
BEFORE_W = 0.015

P_PAIRS = [("TO 単独", "TC 単独", "時間ヘッド: offline − 因果"),
           ("d3_pred", "d3_empty", "D3-L2: 予測 − 空"), ("d3_pred", "d3_shuffle", "D3-L2: 予測 − 入れ替え"),
           ("d3_rescored", "d3_pred", "D3-L2: 付け直した点数 − 元の点数"), ("d3_rescored", "d3_empty", "D3-L2: 付け直した点数 − 空"),
           ("d3_rescored", "d3_shuffle", "D3-L2: 付け直した点数 − 入れ替え")]
for _L in (1, 2):
    P_PAIRS += [(f"gr-L{_L}_D", f"gr-L{_L}_empty", f"グラフ L{_L}: D − 空"),
                (f"gr-L{_L}_DGH", f"gr-L{_L}_empty", f"グラフ L{_L}: DGH − 空"),
                (f"gr-L{_L}_DGH", f"gr-L{_L}_DGH-S", f"グラフ L{_L}: DGH − 入れ替え"),
                (f"gr-L{_L}_DGH", f"gr-L{_L}_DGH-U", f"グラフ L{_L}: DGH − DGH-U")]
P_PAIRS += [("vlm_pred", "vlm_empty", "VLM（D2）: 予測 − 空"), ("vlm_pred", "vlm_shuffle", "VLM（D2）: 予測 − 入れ替え")]
D_PAIRS = [("R-E", "R0", "学び直し"), ("R-H", "R-E", "持つ手の上乗せ"), ("R-H", "R-Hs", "持つ手 − 入れ替え"),
           ("R-C", "R-E", "切り出しの上乗せ"), ("R-HC", "R-E", "VLM なしの全部 − E"), ("R-V", "R-E", "VLM の上乗せ"),
           ("R-V", "R-Vs", "VLM − 入れ替え"), ("R-all", "R-HC", "全部 − VLM なしの全部")]


def f4(x, n=4):
    return "—" if x is None else f"{x:.{n}f}"


def sc(s):
    if s is None:
        return "—"
    for v, t in ((1 / 3, "×1/3"), (1.0, "×1"), (3.0, "×3")):
        if abs(s - v) < 1e-4:
            return t
    return f"×{s:g}"


def mean(rows, n, k):
    r = rows.get(n)
    return None if r is None or not r.get("complete") else r[k]["mean"]


def diff_row(rows, a, b, k, w, before=None):
    x, y = mean(rows, a, k), mean(rows, b, k)
    if x is None or y is None:
        return None
    d = x - y
    return {"a": a, "b": b, "d": d, "d_over_w": d / w if w else None, "inside_w": abs(d) <= w,
            "inside_before": None if before is None else abs(d) <= before}


def read(x):
    return "中" if x else "外"


def main():
    ag = json.loads((A / "aggregate.json").read_text())
    proc, det, yd = ag["process"], ag["detection"], ag["yardstick"]
    w_p, w_d = yd["process_w"], yd["detection_w"]
    rule = ag.get("all_rule") or {}
    all_pred = f"all-L{rule.get('gr_L')}_pred-{rule.get('all_d3')}"
    all_empty = f"all-L{rule.get('gr_L')}_empty"
    p_pairs = P_PAIRS + [(all_pred, all_empty, "全部: 予測 − 空")]
    sel = ag["selection"]
    L = []
    w = L.append
    w("# REPORT — クラスの再判定 1 と offline の工程塔を Fold A でつなぐ（val だけ）")
    w("")
    w(f"契約 {R.TASK_ID}。値は全て Fold A の val（09・10）。test（04・05・07）は読んでいない。"
      "本書の数値は `tools/report.py` が `aggregate.json` から写したもの。")
    w("")
    w("## 0. 選んだ構成（SPEC §9）")
    w("")
    w(f"- 再判定 1: **{sel['rc1']}**（2 seed の平均 overall mAP {f4(mean(det, sel['rc1'], 'mAP'))}、R0 {f4(det['R0']['mAP']['mean'])}）")
    w(f"- 工程塔: **{sel['process']}**（3 seed の平均 macro Jaccard {f4(mean(proc, sel['process'], 'jaccard'))}）")
    w(f"- 保存した値から §9 の規則をやり直すと同じ構成（完了判定 j: {ag['j']['reselect_same']}）。"
      f"対照: 選んだ構成の値を 1 下げた写しでは再判定 1 が {ag['j']['control']['rc1']['reselected']}、"
      f"工程塔が {ag['j']['control']['process']['reselected']} に変わる")
    rc1_sel = sel["rc1"]
    t_sel, t_r0 = mean(det, rc1_sel, "target_AP"), det["R0"]["target_AP"]["mean"]
    w(f"- co-primary の確認: 再判定 1 の {rc1_sel} の標的群 AP {f4(t_sel)}、R0 {f4(t_r0)} → "
      + ("baseline より低い。**食い違いの印**（選定は変えない。採否は利用者）" if t_sel < t_r0 else "baseline 以上（食い違いなし）"))
    if sel["process"] == "TO 単独":
        w("- co-primary の確認: 工程塔は TO 単独が選ばれた（baseline そのもの）。W2 のどの腕も TO 単独を上回らなかった")
    else:
        a1, a0 = mean(proc, sel["process"], "accuracy"), mean(proc, "TO 単独", "accuracy")
        w(f"- co-primary の確認: 工程塔の {sel['process']} の frame accuracy {f4(a1)}、TO 単独 {f4(a0)} → "
          + ("baseline より低い。**食い違いの印**" if a1 < a0 else "baseline 以上（食い違いなし）"))
    w("")
    w("## 1. 物差し（揺れの幅 w。規則は結果の前に plan_inventory.json に書いた）")
    w("")
    w("| 側 | w（プールした seed 内の SD） | 使った構成の数 | 結果の前の目安 |")
    w("|---|---|---|---|")
    w(f"| 工程（macro Jaccard、3 seed） | {f4(w_p)} | {yd['process_configs']} | ±{BEFORE_W} |")
    w(f"| 検出（overall mAP、2 seed） | {f4(w_d)} | {yd['detection_configs']} | — |")
    w("")
    w("二つの構成の seed の平均の差 d について、d の絶対値 ≤ w を「中」、> w を「外」と読む。工程の側は目安 ±0.015 での読みも併記する。")
    w("")
    w("")
    w("## 2. 工程塔（val の macro Jaccard。3 seed）")
    w("")
    w("D3-L2 の群は未収束の印（§2.2）で二倍の長さ（100 epoch）の run を使う（7 節）。ほかは 50 epoch。d(TO) は TO 単独との差。")
    w("")
    w("| 構成 | 採った水準 | seed 42 の ×1/3 / ×1 / ×3 | 平均 | SD | 範囲 | d(TO) | frame acc | dressing 除き | 動画平均 | 印 |")
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    to = mean(proc, "TO 単独", "jaccard")
    order = ["TC 単独", "TO 単独", "d3_empty", "d3_pred", "d3_shuffle", "d3_rescored"] + \
        [f"gr-L{L_}_{a}" for L_ in (1, 2) for a in ("empty", "D", "DGH-U", "DGH", "DGH-S")] + \
        ["vlm_empty", "vlm_pred", "vlm_shuffle", all_empty, all_pred]
    order += sorted(n for n in proc if n not in order)
    for n in order:
        r = proc.get(n)
        if r is None:
            w(f"| {n} | 未完了 | | | | | | | | | |")
            continue
        j = r["jaccard"]
        ls = " / ".join(f4(r["lr_search_seed42"].get(str(s))) for s in (1 / 3, 1.0, 3.0))
        dto = None if j["mean"] is None or to is None else j["mean"] - to
        w(f"| {n} | {sc(r['chosen_scale'])} | {ls} | {f4(j['mean'])} | {f4(j['sd'])} | {f4(j['range'])} | "
          f"{'—' if n == 'TO 単独' else f4(dto)} | {f4(r['accuracy']['mean'])} | {f4(r['no_dressing']['mean'])} | "
          f"{f4(r['per_video_mean']['mean'])} | {'印' if r['unconverged_mark'] else ''}"
          f"{'' if r['complete'] else ' seed ' + str(len(r['runs'])) + '/3'} |")
    w("")
    w("## 3. 工程塔の差（baseline と入れ替え）")
    w("")
    w("| 比べたもの | d | d / w | w での読み | 目安 ±0.015 での読み |")
    w("|---|---|---|---|---|")
    pd = {}
    for a, b, lab in p_pairs:
        dr = diff_row(proc, a, b, "jaccard", w_p, BEFORE_W)
        pd[(a, b)] = dr
        if dr is None:
            w(f"| {lab} | 未完了 | | | |")
            continue
        w(f"| {lab} | {dr['d']:+.4f} | {dr['d_over_w']:+.2f} | {read(dr['inside_w'])} | {read(dr['inside_before'])} |")
    w("")
    w("## 4. 再判定 1（val の overall mAP。2 seed）")
    w("")
    w("a は 0.25・0.5・0.75・1 から val で選んだ値（seed ごと）。取り違えは、正解と IoU 0.5 以上で重なる枠で上位のクラスが正解と違う件数。")
    w("")
    w("| 腕 | 採った水準 | seed 42 の ×1/3 / ×1 / ×3 | mAP 平均 | SD | 範囲 | d(R0) | 標的群 AP | 陰性対照群 AP | 取り違え | a（seed 42, 123） | 最良の epoch | 印 |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    r0 = det["R0"]
    w(f"| R0 | — | — | {f4(r0['mAP']['mean'])} | — | — | — | {f4(r0['target_AP']['mean'])} | {f4(r0['negctl_AP']['mean'])} | "
      f"{r0['confusions']['mean']} | — | — | |")
    for n in ("R-E", "R-H", "R-Hs", "R-C", "R-HC", "R-V", "R-Vs", "R-all"):
        r = det.get(n)
        if r is None:
            w(f"| {n} | 未完了 | | | | | | | | | | | |")
            continue
        m = r["mAP"]
        ls = " / ".join(f4(r["lr_search_seed42"].get(str(s))) for s in (1 / 3, 1.0, 3.0))
        runs = r["runs"]
        aa = ", ".join(str(runs[s]["best_a"]) for s in sorted(runs, key=int))
        ep = ", ".join(str(runs[s]["best_epoch"]) for s in sorted(runs, key=int))
        w(f"| {n} | {sc(r['chosen_scale'])} | {ls} | {f4(m['mean'])} | {f4(m['sd'])} | {f4(m['range'])} | "
          f"{f4(None if m['mean'] is None else m['mean'] - r0['mAP']['mean'])} | {f4(r['target_AP']['mean'])} | "
          f"{f4(r['negctl_AP']['mean'])} | {f4(r['confusions']['mean'], 1)} | {aa} | {ep} | {'印' if r['unconverged_mark'] else ''}"
          f"{'' if r['complete'] else ' seed ' + str(len(runs)) + '/2'} |")
    a_all = [v["best_a"] for n in det if n != "R0" for v in det[n].get("runs", {}).values()]
    if a_all and all(x == 0.25 for x in a_all):
        w("")
        w(f"集計に使った run（{len(a_all)} 本）の選んだ a は全て 0.25（SPEC の格子の下限）。格子は SPEC の値のまま広げていない。")
    w("")
    cr = ag.get("crop") or {}
    if cr:
        w("### 4.1 切り出しの画像モデル（val の枠のクラス別 AP の平均。12 epoch、学習率を下げる位置 10）")
        w("")
        w(f"採った水準 {sc(cr['chosen_scale'])}。印は利用者の決定（2026-12-07）の読みで、最良の epoch が最後の一割（12 epoch では 11・12 epoch 目）。")
        w("")
        w("| run | 水準 | seed | 半分 | 長さ | 最良の epoch | 値 | 印 |")
        w("|---|---|---|---|---|---|---|---|")
        for grp in ("runs", "crossfit", "ext"):
            for r in cr.get(grp, {}).values():
                w(f"| {r['exp_id']} | {sc(r['scale'])} | {r['seed']} | {r.get('train_half') or '—'} | {r['epochs']} | "
                  f"{r['best_epoch']} | {f4(r['val_mean_class_ap'])} | {'印' if r['mark'] else ''} |")
        w("")
    w("## 5. 再判定 1 の差")
    w("")
    w("| 比べたもの | d | d / w | w での読み |")
    w("|---|---|---|---|")
    dd = {}
    for a, b, lab in D_PAIRS:
        if b == "R0":
            x = mean(det, a, "mAP")
            dr = None if x is None else {"d": x - r0["mAP"]["mean"], "d_over_w": (x - r0["mAP"]["mean"]) / w_d,
                                         "inside_w": abs(x - r0["mAP"]["mean"]) <= w_d}
        else:
            dr = diff_row(det, a, b, "mAP", w_d)
        dd[(a, b)] = dr
        if dr is None:
            w(f"| {lab}（{a} − {b}） | 未完了 | | |")
            continue
        w(f"| {lab}（{a} − {b}） | {dr['d']:+.4f} | {dr['d_over_w']:+.2f} | {read(dr['inside_w'])} |")
    w("")
    w("## 6. 予測の当たり外れ（SPEC §8。起票者が測る前に書いた予測）")
    w("")
    w("| # | 予測 | 測った差 | 読み | 当たり |")
    w("|---|---|---|---|---|")

    def hit_row(k, text, items, ok):
        meas = "; ".join(f"{lab} {x['d']:+.4f}（w で{read(x['inside_w'])}"
                         + ("" if x.get("inside_before") is None else f"、目安で{read(x['inside_before'])}") + "）"
                         for lab, x in items if x is not None)
        if any(x is None for _, x in items):
            w(f"| {k} | {text} | {meas or '未完了'} | 一部未完了 | UNKNOWN |")
        else:
            w(f"| {k} | {text} | {meas} | {ok[1]} | {'当たり' if ok[0] else '外れ'} |")

    x = pd[("TO 単独", "TC 単独")]
    hit_row(1, "TO 単独の主指標は TC 単独より高い", [("TO − TC", x)], (x is not None and x["d"] > 0, "d > 0 で読む"))
    x = pd[("d3_pred", "d3_shuffle")]
    hit_row(2, "D3-L2 の予測と入れ替えの差は目安の外で正", [("予測 − 入れ替え", x)],
            (x is not None and x["d"] > w_p, "d > w で読む"))
    items = [(f"L{L_} DGH − {o}", pd[(f"gr-L{L_}_DGH", f"gr-L{L_}_{o}")]) for L_ in (1, 2) for o in ("DGH-S", "DGH-U")]
    hit_row(3, "グラフの DGH と入れ替え、DGH と DGH-U の差はどちらも目安の中", items,
            (all(v is not None and v["inside_w"] for _, v in items), "d の絶対値 ≤ w を L1・L2 の両方で読む"))
    a1, a2 = dd[("R-C", "R-E")], dd[("R-H", "R-Hs")]
    hit_row(4, "R-C の mAP は R-E より高く差は揺れの幅の外。R-H と R-Hs の差は揺れの幅の中", [("R-C − R-E", a1), ("R-H − R-Hs", a2)],
            (a1 is not None and a2 is not None and a1["d"] > w_d and a2["inside_w"], "R-C − R-E > w、かつ R-H − R-Hs の絶対値 ≤ w"))
    v1, v2 = pd[("vlm_pred", "vlm_shuffle")], dd[("R-V", "R-Vs")]
    hit_row(5, "VLM の予測と入れ替えの差は工程塔でも再判定 1 でも揺れの幅の中", [("工程塔", v1), ("再判定 1", v2)],
            (v1 is not None and v2 is not None and v1["inside_w"] and v2["inside_w"], "両方で d の絶対値 ≤ w"))
    x = pd[("d3_rescored", "d3_pred")]
    hit_row(6, "付け直した点数を渡す腕と元の点数を渡す腕の差は目安の中", [("付け直し − 元", x)],
            (x is not None and x["inside_w"], "d の絶対値 ≤ w で読む"))
    w("")
    w("当たりは w での読み。目安 ±0.015 での読みは「測った差」の列に併記した。")
    w("")
    w("## 7. 未収束の印と二倍の長さ（SPEC §2.2）")
    w("")
    marked = [(n, r) for n, r in list(proc.items()) + list(det.items()) if r.get("unconverged_mark")]
    cmk = [r["exp_id"] for g in ("runs", "crossfit") for r in (ag.get("crop") or {}).get(g, {}).values() if r["mark"]]
    w(f"選定に使った run の中の印: {', '.join(n for n, _ in marked) if marked else 'なし'}。"
      f"切り出しの画像モデル: {', '.join(cmk) if cmk else 'なし'}。")
    for g, d in ag.get("x2_decisions", {}).items():
        t = d["trigger"]
        w(f"- {g}: 印 {t['config']}（seed {t['seed']}、×{t['scale']:g}）の一倍 {t['1x']:.4f}（epoch {t['1x_best_epoch']}）、"
          f"二倍 {t['2x']:.4f}（epoch {t['2x_best_epoch']}）→ {d['decision']}")
    for o in ag.get("crop_ext_decision", []):
        w(f"- 切り出しの画像モデル（{sc(o['scale'])}、seed {o['seed']}）: 12 epoch の最良 {f4(o['base'])}（epoch {o['base_epoch']}、{o['base_run']}）、"
          f"12 ＋ 3 epoch の最良 {f4(o['ext'])}（epoch {o['ext_epoch']}、{o['ext_run']}）→ "
          + ("延長が上回った。群を延長の長さで回し直す" if o["ext_better"] else "延長が上回らないので群は 12 epoch のまま")
          + f"。1〜12 epoch の値は元の run と{'全て一致' if o['same_path_1_12'] else '一致しない'}")
    for o in ag.get("x2_other", []):
        w(f"- {o['config']}（seed {o['seed']}、{sc(o['scale'])}）: 一倍 {f4(o['1x'])}（epoch {o['1x_best_epoch']}、{o['1x_run']}）、"
          f"二倍 {f4(o['2x'])}（epoch {o['2x_best_epoch']}、{o['2x_run']}）→ "
          + ("二倍が上回った" if o["2x_better"] else "二倍が上回らないので群は一倍のまま"))
    w("")
    be = {}
    for n, r in proc.items():
        if n.endswith("単独"):
            continue
        for v in r["runs"].values():
            be[v["best_epoch"]] = be.get(v["best_epoch"], 0) + 1
    if be:
        w(f"W2 の腕の集計に使った run（{sum(be.values())} 本）の最良の epoch: "
          + "、".join(f"epoch {k} が {v} 本" for k, v in sorted(be.items())) + "。"
          "受け取り手の出発点（同じ seed の TO 単独の選んだ checkpoint）は epoch 0 にあたり、選定の候補に入らない（2.2 の手続きは epoch ごとの評価から選ぶ）。")
    w("")
    w("## 8. 計画と完了（完了判定 i）")
    w("")
    i = ag["i"]
    w(f"計画した run {i['planned']}、うち完了 {i['done_matching']}、計画にあって完了していない {len(i['planned_not_done'])}。"
      f"計画に無い完了の run {len(i['done_not_planned'])} は全て先回り（seed 123・456 の選ばなかった水準。選定に使わない）: "
      f"{i['done_not_planned_all_speculative']}。")
    if i.get("control"):
        w(f"対照: 完了の記録を一件（{i['control']['removed']}）外した写しでは、計画にあって完了していないものが "
          f"{i['control']['planned_not_done']} 件になる。")
    w(f"「全部」の群の構成（§5.2 の規則）: D3-L2 の点数 {rule.get('all_d3')}、グラフの段数 L{rule.get('gr_L')}"
      f"（{json.dumps(rule.get('values'), ensure_ascii=False)}）。省いた組は無い。")
    w("")
    w("## 9. 保存の置き場")
    w("")
    w(f"run の実験フォルダ: `{R.O}/runs/phase1/`（ExperimentManager。config.yaml・command.sh・git_commit.txt・metrics.json・"
      "per_class_ap.json・notes.md）。全 run の一覧は `runs_index.json`。集計に使った run の選んだ epoch の予測の経路と sha256 は "
      "`predictions_index.json`（工程: val のフレームごとの確率 `val_probs_best.npz`、再判定 1: 上位 10 個の枠の付け直した点数 "
      "`val_q_best.npy`。検出結果は q と選んだ a と rc1_data の対応から作り直せる）。")
    w("")
    pc = A / "ptower_compare.json"
    if pc.exists():
        q = json.loads(pc.read_text())
        lab = {"phase_jaccard": "macro Jaccard", "phase_accuracy": "frame accuracy", "phase_macro_f1": "macro F1",
               "phase_edit_score": "edit score", "phase_seg_f1_10": "区間 F1@10", "phase_seg_f1_25": "区間 F1@25",
               "phase_seg_f1_50": "区間 F1@50"}
        w("## 10. 追加の測定: 確定の工程塔の手順のまま因果と offline を比べる（利用者の依頼。選定と計画には使わない）")
        w("")
        w("確定の工程塔の時間ヘッド（`stage1_ptower_20_009_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_seed42`）の config.yaml のまま "
          "`scripts/stage1_ptower.py` の train を呼び、時間ヘッドの畳み込みの参照範囲だけを変えた（`tools/ptower_compare.py`）。"
          "手順（patience 10 の早期打ち切り、学習率 5e-4、評価の関数）は確定の工程塔と同じで、本書の 2 節（50 epoch 固定、学習率 3 水準）とは違う。"
          f"seed は回す前に {', '.join(map(str, q['seeds']))} と決めた。")
        w("")
        w(f"因果・seed 42 は確定の工程塔の記録と全指標・最良 epoch・打ち切りの epoch が全桁で一致: {all(q['tc42_reproduces_reference'].values())}。")
        w("")
        w("| 指標 | 因果（今までの工程塔の手順） | offline | 差（offline − 因果）の平均 | 差の SD | offline が上の seed |")
        w("|---|---|---|---|---|---|")
        for k, t in lab.items():
            n = 2 if k == "phase_edit_score" else 4
            c, o, d = q["summary"]["TC"][k], q["summary"]["TO"][k], q["to_minus_tc"][k]
            w(f"| {t} | {c['mean']:.{n}f} ± {c['sd']:.{n}f} | {o['mean']:.{n}f} ± {o['sd']:.{n}f} | {d['mean']:+.{n}f} | "
              f"{d['sd']:.{n}f} | {d['to_higher']}/{len(q['seeds'])} |")
        w("")
        w("| seed | 因果の macro Jaccard | offline の macro Jaccard | 因果の最良 / 打ち切り epoch | offline の最良 / 打ち切り epoch |")
        w("|---|---|---|---|---|")
        for sd in q["seeds"]:
            c, o = q["rows"][f"TC_{sd}"], q["rows"][f"TO_{sd}"]
            w(f"| {sd} | {c['phase_jaccard']:.4f}{'（確定の工程塔）' if sd == 42 else ''} | {o['phase_jaccard']:.4f} | "
              f"{c['best_epoch']} / {c['epochs_completed']} | {o['best_epoch']} / {o['epochs_completed']} |")
        w("")
        w(f"run は `{R.O}/ptower_compare/runs/phase1/`（ExperimentManager、W&B は offline）。集計は `ptower_compare.json`。")
        w("")
    (A / "REPORT.md").write_text("\n".join(L) + "\n")
    idx = {}
    for n, r in proc.items():
        for s, v in r["runs"].items():
            p = R.O / "runs/phase1" / v["exp_id"] / "predictions/val_probs_best.npz"
            idx[v["exp_id"]] = {"config": n, "seed": s, "path": str(p), "sha256": C.sha256(p)}
    for n, r in det.items():
        for s, v in r.get("runs", {}).items():
            p = R.O / "runs/phase1" / v["exp_id"] / "predictions/val_q_best.npy"
            idx[v["exp_id"]] = {"config": n, "seed": s, "path": str(p), "sha256": C.sha256(p)}
    R.write_json(A / "predictions_index.json", idx)
    print(f"REPORT.md {len(L)} 行、予測 {len(idx)} 件")


if __name__ == "__main__":
    main()
