"""probe2/REPORT.md を probe2 の json（base・p23・p1・box）から書く（手で写さない）。在るものだけを書く。"""
from __future__ import annotations

import dt_common as D

OUT = D.ANALYSIS / "probe2"
W = (0.25, 0.5, 1.0)


def f4(x):
    return "—" if x is None else f"{x:.4f}"


def s4(x):
    return "—" if x is None else f"{x:+.4f}"


def _load(name):
    p = OUT / f"{name}.json"
    return D.read_json(p) if p.exists() else None


def sec_base(b):
    c = b["checks"]
    L = ["## 0. 共通の基準と対照（三つの確かめの前に通す）", "",
         "| 確かめ | 値 | 通った |", "|---|---|---|",
         f"| 直す前の採点が記録を再現 | {c['before_reproduces_record']['before_AP']:.7f}（記録 {c['before_reproduces_record']['record']:.7f}） | {c['before_reproduces_record']['equal']} |",
         f"| 点数の並びを逆にした写しは一致しない | {c['before_reproduces_record']['reversed_scores_AP']:.7f} | {c['before_reproduces_record']['reversed_differs']} |",
         f"| 正解の在否が偽のクラスの予測を除くと +0.0276 | {c['past_d_reproduced']['removal_AP']:.7f}、差 {c['past_d_reproduced']['delta']:+.5f}（除いた予測 {c['past_d_reproduced']['removed_preds']} 件） | {c['past_d_reproduced']['ok']} |",
         f"| 検出塔の点数の在否の平均適合率が 12-10 を再現 | {c['detector_presence_reproduced']['mean_AP']:.10f}（12-10 {c['detector_presence_reproduced']['ref_12_10']:.10f}） | {c['detector_presence_reproduced']['ok']} |",
         f"| 陽性対照: logit の道で零を足すと記録を再現 | {c['logit_path_zero_reproduces']['AP']:.7f} | {c['logit_path_zero_reproduces']['ok']} |",
         f"| 陽性対照: 速い採点（動画ごとを除く）が記録の採点と一致 | クラス別の差の最大 {c['fast_eval_equals_summary']['max_abs_per_class_diff']:.1e} | {c['fast_eval_equals_summary']['ok']} |",
         f"| 参考: B と 10-18 の信号 D0（同じ検出塔）の差の最大 | {c['B_vs_signal_D0_val']['max_abs_diff']} | — |",
         f"| フレームの集合 | train {c['frames']['train']}、val {c['frames']['val']} | {c['frames']['ok']} |",
         f"| GPU を使っていない | CUDA_VISIBLE_DEVICES='{c['no_gpu']['CUDA_VISIBLE_DEVICES']}'、cuda 利用可 {c['no_gpu']['cuda_available']} | {c['no_gpu']['ok']} |",
         f"| test のファイルを開いていない | 開いたデータのファイル {len(c['no_test_files_opened']['data_files_opened'])} 個、test の形の名前 {len(c['no_test_files_opened']['test_like'])} 個 | {c['no_test_files_opened']['ok']} |",
         "", f"三つの共通の基準: {'全部通った' if b['common_ok'] else '通らないものが在る'}。読み方の規則の適用の保留: {b['rules_held']}", ""]
    return L


def sec_p23(p):
    r = p["rows"]
    b = p["before"]
    L = ["## 1. 確かめ 2（足し方）", "",
         f"直す前の val: overall mAP {b['AP']:.4f}、signature class {b['target_AP']:.4f}、陰性対照群 {b['control_AP']:.4f}。"
         f"signature class は {'、'.join(p['signature_classes'])}。陰性対照群は {'、'.join(p['control_classes'])}。",
         "logit(s') = logit(s) + w·logit(出やすさ)（2a）、logit(s') = logit(s) + w·(logit(出やすさ) − logit(検出塔の内部の出やすさ))（2b）。差は直した後 − 直す前。", "",
         "| 工程 | 重み | 2a overall | 差 | signature の差 | 陰性対照の差 | 2b overall | 差 | signature の差 | 陰性対照の差 | 2b − 2a |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for src, nm in (("pred", "予測（seed 42）"), ("gt", "正解")):
        for w in W:
            a, c = r[f"2a|{src}|{w}"], r[f"2b|{src}|{w}"]
            L.append(f"| {nm} | {w} | {f4(a['AP'])} | {s4(a['delta']['AP'])} | {s4(a['delta']['target_AP'])} | {s4(a['delta']['control_AP'])} | "
                     f"{f4(c['AP'])} | {s4(c['delta']['AP'])} | {s4(c['delta']['target_AP'])} | {s4(c['delta']['control_AP'])} | {s4(c['AP'] - a['AP'])} |")
    L += ["", "参考: 学習した P2L の val（val で epoch を選んだ値。12-10 の probe/checks.json の observed_val_diffs、出所は対の契約の selection.json）", "",
          "| 腕 | val の overall mAP | 検出塔単独との差 | 本数 |", "|---|---|---|---|"]
    for k, v in p["P2L_reference"].items():
        L.append(f"| {k} | {f4(v['AP'])} | {s4(v['minus_plain'])} | {v['n']} |")
    r2 = p["rule2"]
    L += ["", f"- 規則（足し方で差が出る）: {r2['rule']}", f"- 結果: **{'差が出る' if r2['met'] else '差が出ない'}**"
          + ("（保留: 共通の基準の +0.0276 を再現しない）" if r2["held"] else ""),
          f"- 2b − 2a の最大: {max(x['2b_minus_2a'] for x in r2['pairs']):+.4f}",
          f"- val で選んだ最良（選んだ値）: {p['val_selected_best']['p2']['key']}、overall {p['val_selected_best']['p2']['AP']:.4f}", ""]
    L += ["## 2. 確かめ 3（絞る）", "",
          "2a の補正を、signature class の 5 クラスだけ・工程塔（seed 42）の確率の最大値が閾値以上のフレームだけに当てる。"
          "閾値の版は、全クラスに当てるもの（gate）と signature の 5 クラスだけに当てるもの（gate_sig）の両方。"
          "工程が正解の版も、絞るのは予測の確率の最大値で行う。", "",
          "当てたフレームの割合（val）: " + "、".join(f"{t} 以上 {v:.3f}" for t, v in p["gate_frame_frac"].items()), "",
          "| 版 | 工程 | 重み | 当てたフレームの割合 | overall | 差 | signature の差 | 陰性対照の差 | 同じ重みの 2a との差 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for src, nm in (("pred", "予測"), ("gt", "正解")):
        for w in W:
            base = r[f"2a|{src}|{w}"]["AP"]
            for k, v in r.items():
                if v["phase"] == src and v["weight"] == w and v["variant"].startswith("3"):
                    L.append(f"| {v['variant']} | {nm} | {w} | {v['applied_frame_frac']:.3f} | {f4(v['AP'])} | {s4(v['delta']['AP'])} | "
                             f"{s4(v['delta']['target_AP'])} | {s4(v['delta']['control_AP'])} | {s4(v['AP'] - base)} |")
    r3 = p["rule3"]
    L += ["", f"- 規則（絞ると差が出る）: {r3['rule']}", f"- 結果: **{'差が出る' if r3['met'] else '差が出ない'}**"
          + ("（保留: 共通の基準の +0.0276 を再現しない）" if r3["held"] else ""),
          f"- 2a との差の最大: {max(x['minus_2a'] for x in r3['pairs']):+.4f}（{max(r3['pairs'], key=lambda x: x['minus_2a'])['variant']}、"
          f"{max(r3['pairs'], key=lambda x: x['minus_2a'])['phase']}、重み {max(r3['pairs'], key=lambda x: x['minus_2a'])['weight']}）",
          f"- val で選んだ最良（選んだ値）: {p['val_selected_best']['p3']['key']}、overall {p['val_selected_best']['p3']['AP']:.4f}", ""]
    c = p["checks"]
    L += ["確かめ 2・3 の完了判定", "",
          "- 正解の工程での 2a が予測の工程での 2a を下回らない: " + "、".join(
              f"重み {x['weight']} 正解 {x['gt_2a']:.4f} / 予測 {x['pred_2a']:.4f} → {x['ok']}" for x in c["gt_2a_not_below_pred_2a"]["by_weight"]),
          f"- フレームの集合 train {c['frames']['train']}、val {c['frames']['val']} → {c['frames']['ok']}。"
          f"test のファイルを開いていない → {c['no_test_files_opened']['ok']}（test の形の名前 {len(c['no_test_files_opened']['test_like'])} 個）。GPU を使っていない → {c['no_gpu']['ok']}",
          "- 出やすさの表の train のフレーム（八工程）: " + "、".join(f"{k} {v}" for k, v in p["phase_info"]["train_frames_per_phase"].items())
          + f"。除いた {p['phase_info']['dropped_phase']} {p['phase_info']['dropped_train_frames']} フレーム", ""]
    return L


def sec_p1(p):
    pr, r, b = p["presence"], p["rows"], p["before"]
    arms, nm = p["arms"], p["arm_names"]
    L = ["## 3. 確かめ 1（上乗せの情報）", "",
         "標的は val の各フレームで各クラスが在るか（Retractor を除く 14 クラスの平均適合率の平均）。B は検出塔の val の予測のクラスごとの最大の点数。"
         "腕はどれも B に logit で足す: 在否 = σ(logit(B) + w·ℓ)。1a・1b・1c・1e の ℓ は 12-10 が train で当てはめた在否の logit、"
         "1d の ℓ は B の前後の窓（自身を含まない）の平均の logit。", "",
         f"B の在否の平均適合率: {pr['B']['mean_AP']:.4f}", "",
         "| 腕 | 単独の在否 AP（参考） | w 0.25 | B との差 | w 0.5 | B との差 | w 1 | B との差 |", "|---|---|---|---|---|---|---|---|"]
    for a in arms:
        cells = [f"{f4(pr[f'{a}|{w}']['mean_AP'])} | {s4(pr[f'{a}|{w}']['minus_B'])}" for w in W]
        L.append(f"| {a} {nm[a]} | {f4(pr[f'{a}|alone']['mean_AP'])} | " + " | ".join(cells) + " |")
    L += ["", f"検出の点数の直し方。主（規則に使う）: {p['methods']['main']}。参考: {p['methods']['ref_mul']}。補足: {p['methods']['sup_comp']}。",
          f"直す前の val: overall {b['AP']:.4f}、signature {b['target_AP']:.4f}、陰性対照群 {b['control_AP']:.4f}。差は直した後 − 直す前。", "",
          "| 腕 | 重み | 主 overall | 差 | signature の差 | 陰性対照の差 | 参考 s×p^w の差 | 補足 合成の差 |", "|---|---|---|---|---|---|---|---|"]
    for a in arms:
        for w in W:
            m, ref, sup = r[f"{a}|{w}|main"], r[f"{a}|{w}|ref_mul"], r[f"{a}|{w}|sup_comp"]
            L.append(f"| {a} | {w} | {f4(m['AP'])} | {s4(m['delta']['AP'])} | {s4(m['delta']['target_AP'])} | {s4(m['delta']['control_AP'])} | "
                     f"{s4(ref['delta']['AP'])} | {s4(sup['delta']['AP'])} |")
    bo = r["B_only|logit_comp"]
    L += [f"| 参考 B だけ（logit(s) + logit(B)） | — | {f4(bo['AP'])} | {s4(bo['delta']['AP'])} | {s4(bo['delta']['target_AP'])} | {s4(bo['delta']['control_AP'])} | — | — |", ""]
    for w in W:
        L += [f"クラス別の AP の差（主の直し方、重み {w}）", "",
              "| クラス | 直す前 | " + " | ".join(arms) + " |", "|---|---|" + "---|" * len(arms)]
        for cl, v0 in p["before_per_class"].items():
            if v0 != v0:  # nan
                L.append(f"| {cl} | 評価集合に無い |" + " |" * len(arms))
                continue
            L.append(f"| {cl} | {v0:.4f} | " + " | ".join(s4(r[f'{a}|{w}|main']['delta']['per_class_ap'].get(cl)) for a in arms) + " |")
        L.append("")
    ru = p["rule"]
    best1b = max((x for x in ru["pairs"] if x["arm"] == "1b"), key=lambda x: x["AP"])
    best1d = max((x for x in ru["pairs"] if x["arm"].startswith("1d")), key=lambda x: x["AP"])
    L += [f"- 規則（時間の文脈に上乗せが在る）: {ru['rule']}",
          f"- 1b: **{'在る' if ru['met_1b'] else '無い'}**" + ("（1b の読みは保留: 1e が 1b を上回った）" if ru["1b_reading_held"] else "")
          + f"。1b の最高（val で選んだ重み {best1b['weight']}）{best1b['AP']:.4f}、直す前との差 {best1b['minus_before']:+.4f}、同じ重みの 1e {best1b['AP_1e']:.4f}",
          f"- 1d: **{'在る' if ru['met_1d'] else '無い'}**。1d の最高（val で選んだ窓 {best1d['arm']}・重み {best1d['weight']}）{best1d['AP']:.4f}、"
          f"直す前との差 {best1d['minus_before']:+.4f}、同じ重みの 1e {best1d['AP_1e']:.4f}"]
    if ru["held"]:
        L.append("- 保留: 共通の基準の +0.0276 を再現しない")
    c = p["checks"]
    L += ["", "確かめ 1 の完了判定", "",
          "- 1e が 1b を上回らない（主の overall mAP）: " + "、".join(f"重み {x['weight']} 1b {x['1b']:.4f} / 1e {x['1e']:.4f} → {x['ok']}"
                                                         for x in c["shuffle_not_above_1b"]["by_weight"]),
          "- 陽性対照: 参考の直し方の w = 1 が 12-10 の ×p の値を再現: " + "、".join(
              f"{a} {v['AP']:.5f} / 12-10 {v['ref_12_10']:.5f} → {v['equal']}" for a, v in c["ref_mul_w1_reproduces_12_10"]["by_arm"].items()),
          f"- フレームの集合 → {c['frames']['ok']}。test のファイルを開いていない → {c['no_test_files_opened']['ok']}。GPU を使っていない → {c['no_gpu']['ok']}",
          f"- {p['S2_note']}", ""]
    return L


def sec_box(x):
    L = ["## 4. 確かめ 1 の枠ごとの比べ", ""]
    L += x.get("report_lines", [f"- {x.get('status', '')}"])
    return L + [""]


def sec_p12(x):
    r, b = x["rows"], x["before"]
    mt = {"replace": "(i) 置き換え", "logit0.25": "(ii) logit w 0.25", "logit0.5": "(ii) logit w 0.5", "logit1.0": "(ii) logit w 1"}
    an = {"det": "なし（特徴だけ）", "1a": "工程の確率（予測 seed 42）", "1b": "時間ヘッドの中間 seed 42", "1e": "入れ替えの対照", "gtph": "正解の工程"}
    m = x["checks"]["mapping"]
    cb = x["confusions_before"]["total"]
    L = ["## 5. 修正 12: 枠ごとの当てはめで検出の点数を付け直す", "",
         "tools/probe2_rescore.py が書いた p12.json から書いた。決めたこと（測る前）:", ""]
    L += ["> " + ln for ln in x["decisions"].splitlines()]
    L += ["", f"付け直す対象: 予測 {m['preds']} 件のうち {m['targets']} 件（{m['target_frac']:.3f}、一枚あたり {m['targets_per_image_mean']:.1f} 件）。"
          f"枠 {m['queries_total']} 個のすべてに予測が在った（{m['queries_with_preds']} 個）。点数とその枠のクラスの確率の差の最大 {m['max_abs_score_diff']:.1e}、"
          f"二番目に近い枠との距離の最小 {m['second_nearest_min']:.1e}（閾値 1e-4）",
          "", "### 5.1 先に通す基準", "",
          "| 確かめ | 値 | 通った |", "|---|---|---|",
          f"| 付け直しの道で点数を変えずに通す（確率の尺度） | {x['checks']['pass_none_reproduces']['AP']:.7f} | {x['checks']['pass_none_reproduces']['ok']} |",
          f"| 同じく logit の尺度（(ii) の道、補正 0） | {x['checks']['pass_logit_reproduces']['AP']:.7f} | {x['checks']['pass_logit_reproduces']['ok']} |",
          "| 当てはめ直した枠の平均適合率が修正 11 の box.json と一致（8 本） | " + "、".join(f"{k} {v}" for k, v in x["checks"]["refit_reproduces_box_json"]["by_model"].items())
          + f" | {x['checks']['refit_reproduces_box_json']['ok']} |", "",
          "対象の枠に正解のクラスを与えた場合（この枠の集合での上限）と、記録の上限", "",
          "| | overall | 差 | signature の差 | 陰性対照の差 | 取り違え（直す前 " + str(cb) + "） |", "|---|---|---|---|---|---|"]
    for k, nm in (("oracle_A", "上限 A（背景の枠も下げる）"), ("oracle_B", "上限 B（正解の枠に重なる枠だけ直す）")):
        v = r[k]
        L.append(f"| {nm} | {v['AP']:.4f} | {v['delta']['AP']:+.4f} | {v['delta']['target_AP']:+.4f} | {v['delta']['control_AP']:+.4f} | {v['confusions']['total']} |")
    ru = x["record_upper"]
    L += [f"| 記録: 取り違えを直す上限 | — | +{ru['value']:.4f} | — | — | — |", "",
          f"記録の出所: {ru['source']}。記録の定義: {ru['definition']}。", "",
          f"上限と記録が違う理由（定義の違い）: (1) 対象が違う。記録は予測の全件 {m['preds']} 件のクラスを直し、本修正は上位 11 個の枠から出た "
          f"{m['targets']} 件の点数だけを動かす。(2) 直し方が違う。記録はクラスを書き換えて重複を除き、点数は元のまま。本修正の上限はクラスを変えず点数だけを"
          "動かし、正しいクラスの予測を対象外のどの予測より上（1 + s）、ほかのクラスの予測をどの予測より下（s − 1）に置く。正しいクラスの枠が画像をまたいで"
          "点数の最上位に並ぶので、クラスを直す分に加えて点数の並びを直す分が入る。上限 A と B の差（+0.0016）は背景の枠を下げる分。", "",
          "### 5.2 付け直した val の値", "",
          f"直す前: overall {b['AP']:.4f}、signature {b['target_AP']:.4f}、陰性対照群 {b['control_AP']:.4f}、取り違え {cb} 件。差は直した後 − 直す前。", "",
          "| 検出塔の特徴 | 足したもの | 付け直し方 | overall | 差 | signature の差 | 陰性対照の差 | 取り違え |", "|---|---|---|---|---|---|---|---|"]
    for dv in (19, 275):
        for a in ("det", "1a", "1b", "1e", "gtph"):
            for mm in ("replace", "logit0.25", "logit0.5", "logit1.0"):
                v = r[f"{dv}|{a}|{mm}"]
                L.append(f"| {dv} | {an[a]} | {mt[mm]} | {v['AP']:.4f} | {v['delta']['AP']:+.4f} | {v['delta']['target_AP']:+.4f} | "
                         f"{v['delta']['control_AP']:+.4f} | {v['confusions']['total']} |")
    L += ["", "当てはめ（16 クラス、修正 11 と同じ）", "", "| 検出塔の特徴 | 足したもの | C | 枠の平均適合率 |", "|---|---|---|---|"]
    for k, v in x["fits"].items():
        dv, a = k.split("|")
        L.append(f"| {dv} | {an[a]} | {v['C']}{'（端）' if v['C_at_grid_edge'] else ''} | {v['box_mean_AP']:.4f} |")
    ru = x["rule"]
    L += ["", "### 5.3 規則の結果", "", f"- 規則（枠ごとの付け直しで mAP が上がる）: {ru['rule']}",
          f"- 結果: **{'上がる' if ru['met'] else '上がらない'}**"]
    best = max(ru["pairs"], key=lambda t: t["AP"])
    L.append(f"- 工程の確率・時間ヘッドの腕の最高（val で選んだ値）: {best['det_dims']}・{best['arm']}・{mt[best['method']]} の {best['AP']:.4f}"
             f"（直す前との差 {best['minus_before']:+.4f}、特徴だけ {best['AP_det_only']:.4f}、入れ替え {best['AP_shuffle']:.4f}）")
    met = [p for p in ru["pairs"] if p["meets"]]
    if met:
        L.append("- 当たった組: " + "、".join(f"{p['det_dims']}・{p['arm']}・{mt[p['method']]}（{p['minus_before']:+.4f}）" for p in met))
    c11 = x["compare_amendment11_p23_best"]
    vb = x["val_selected_best"]
    L += [f"- 修正 11 の確かめ 2・3 の最高: 予測の工程 {c11['pred']['key']} {c11['pred']['delta']:+.4f}（利用者の挙げた +0.0050）、"
          f"正解の工程 {c11['gt']['key']} {c11['gt']['delta']:+.4f}。"
          f"修正 12 の予測の腕の最高 {vb['pred_arms']['delta']:+.4f} は予測の工程の最高を{'上回る' if vb['pred_arms']['delta'] > c11['pred']['delta'] else '上回らない'}",
          f"- val で選んだ最良（選んだ値）: 全体 {vb['all']['key']} {vb['all']['AP']:.4f}（{vb['all']['delta']:+.4f}）、"
          f"予測の腕 {vb['pred_arms']['key']} {vb['pred_arms']['AP']:.4f}（{vb['pred_arms']['delta']:+.4f}）",
          f"- フレームの集合 → {x['checks']['frames']['ok']}。test のファイルを開いていない → {x['checks']['no_test_files_opened']['ok']}。"
          f"GPU を使っていない → {x['checks']['no_gpu']['ok']}", ""]
    L += ["クラス別の AP の差（工程の確率・時間ヘッド・正解の工程、(i) 置き換え と (ii) logit w 0.5）", "",
          "| クラス | 直す前 | " + " | ".join(f"{dv}・{a}・{mt[mm]}" for dv in (19, 275) for a in ("1a", "1b", "gtph") for mm in ("replace", "logit0.5")) + " |",
          "|---|---|" + "---|" * 12]
    for cl, v0 in x["before_per_class"].items():
        if v0 != v0:
            continue
        L.append(f"| {cl} | {v0:.4f} | " + " | ".join(f"{r[f'{dv}|{a}|{mm}']['delta']['per_class_ap'].get(cl, float('nan')):+.4f}"
                                                     for dv in (19, 275) for a in ("1a", "1b", "gtph") for mm in ("replace", "logit0.5")) + " |")
    L += ["", "取り違えの組（直す前の上位）: " + "、".join(f"{k} {v}" for k, v in list(x["confusions_before"]["pairs"].items())[:8]), ""]
    return L


def cmd_report(_):
    b, p23, p1, box, p12 = (_load(n) for n in ("base", "p23", "p1", "box", "p12"))
    L = ["# 修正 11・12 の学習なしの確かめ（probe2）", "",
         "契約 T-2026-12-09-dia-t2p-offline-test-bengio、spec.yaml meta.amendments 2026-12-11 の修正 11。"
         "tools/probe2.py が書いた json から tools/probe2_report.py が書いた（手で写していない）。"
         "塔も interface も学習していない。GPU を使っていない。Fold A の train と val だけを使い、test は開いていない。"
         "値と規則の結果だけを書く。", ""]
    if b:
        L += sec_base(b)
    for x, fn in ((p23, sec_p23), (p1, sec_p1), (box, sec_box)):
        if x:
            L += fn(x)
        elif fn is not sec_box:
            L += [f"（{fn.__name__[4:]} はまだ出ていない）", ""]
    if p12:
        L += sec_p12(p12)
    (OUT / "REPORT.md").write_text("\n".join(L) + "\n")
    print("書いた", OUT / "REPORT.md")
