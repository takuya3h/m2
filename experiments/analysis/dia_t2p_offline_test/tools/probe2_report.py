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


SRC_NAMES = {"pred_s42": "予測 seed 42", "pred_s123": "予測 seed 123", "pred_s456": "予測 seed 456", "shuf_s42": "入れ替え seed 42",
             "shuf_s123": "入れ替え seed 123", "shuf_s456": "入れ替え seed 456", "gt": "正解の工程", "-": "—"}
VAR_NAMES = {"2a": "表引き・足すだけ（2a）", "2b": "表引き・内部の出やすさを引いて足す（2b）", "3_sig": "表引き・signature 5 クラスだけ（3_sig）"}
BOX_ADD = {"det": "特徴だけ", "1a": "工程の確率", "1b": "時間ヘッドの中間", "1e": "入れ替え（時間ヘッドの中間）", "gtph": "正解の工程"}


def _d(v, k="AP"):
    return f"{v['delta'][k]:+.4f}" if v["delta"].get(k) is not None else "—"


def _table_block(rows, summ, setting_keys, title_of):
    L = ["| 設定 | 腕 | overall | 単独との差 | signature の差 | 陰性対照の差 |", "|---|---|---|---|---|---|"]
    for (var, w) in setting_keys:
        keys = [k for k in rows if k.split("|")[0] == var and k.split("|")[2] == str(w)]
        by = {k.split("|")[1]: rows[k] for k in keys}
        for src in ("pred_s42", "pred_s123", "pred_s456"):
            if src in by:
                v = by[src]
                L.append(f"| {title_of(var, w)} | {SRC_NAMES[src]} | {v['AP']:.4f} | {_d(v)} | {_d(v, 'target_AP')} | {_d(v, 'control_AP')} |")
        sm = summ.get(f"{var}|{w}", {}).get("table", {})
        if "pred_mean" in sm:
            m = sm["pred_mean"]
            L.append(f"| {title_of(var, w)} | **予測 三つの seed の平均** | {m['AP']:.4f} | **{m['delta_AP']:+.4f}** | | |")
        for src in ("shuf_s42", "shuf_s123", "shuf_s456"):
            if src in by:
                v = by[src]
                L.append(f"| {title_of(var, w)} | {SRC_NAMES[src]} | {v['AP']:.4f} | {_d(v)} | {_d(v, 'target_AP')} | {_d(v, 'control_AP')} |")
        if "shuf_mean" in sm:
            m = sm["shuf_mean"]
            L.append(f"| {title_of(var, w)} | 入れ替え 三つの seed の平均 | {m['AP']:.4f} | {m['delta_AP']:+.4f} | | |")
        if "gt" in by:
            v = by["gt"]
            L.append(f"| {title_of(var, w)} | 正解の工程 | {v['AP']:.4f} | {_d(v)} | {_d(v, 'target_AP')} | {_d(v, 'control_AP')} |")
        ps = sm.get("pred_minus_shuf", {})
        if ps:
            L.append(f"| {title_of(var, w)} | 予測 − 入れ替え | " + "、".join(f"seed {k} {v:+.4f}" for k, v in ps.items() if k != "mean")
                     + (f"、**平均 {ps['mean']:+.4f}**" if "mean" in ps else "") + " | | | |")
    return L


def _box_block(rows, summ, dims_methods, adds):
    L = ["| 設定 | 腕 | overall | 単独との差 | signature の差 | 陰性対照の差 |", "|---|---|---|---|---|---|"]
    for dv, mth in dims_methods:
        for add in adds:
            for k, v in rows.items():
                p = k.split("|")
                if p[0] == "box" and p[1] == str(dv) and p[2] == add and p[4] == mth:
                    L.append(f"| {dv} 次元・{mth} | {BOX_ADD[add]}（{SRC_NAMES[p[3]]}） | {v['AP']:.4f} | {_d(v)} | {_d(v, 'target_AP')} | {_d(v, 'control_AP')} |")
        sm = summ.get(f"box|{dv}|{mth}", {})
        if "1b_minus_1e" in sm:
            L.append(f"| {dv} 次元・{mth} | 予測 − 入れ替え（時間ヘッドの中間 seed 42） | **{sm['1b_minus_1e']:+.4f}** | | | |")
        if "pred_mean" in sm.get("1a", {}):
            m = sm["1a"]["pred_mean"]
            L.append(f"| {dv} 次元・{mth} | 工程の確率 三つの seed の平均 | {m['AP']:.4f} | {m['delta_AP']:+.4f} | | |")
    return L


def sec_p13(x):
    r, pl, c = x["rows"], x["plain_test"], x["checks"]
    L = ["## 6. 修正 13: 修正 11・12 の学習なしの形を test で採点する", "",
         "tools/probe2_test.py が書いた p13.json から書いた。test は採点にだけ使い、設定を選んでいない。主の値は修正 13 の本文で test を見る前に固定した設定。"
         "test の規則は置かれていないので、判定を書かない。決めたこと（test を見る前）:", ""]
    L += ["> " + ln for ln in x["decisions"].splitlines()]
    s1 = x.get("s1_test", {})
    L += ["", "### 6.1 先に通す基準と確かめ", "", "| 確かめ | 値 | 通った |", "|---|---|---|",
          f"| 点数を変えずに通す（確率の尺度・logit の尺度） | {c['pass_through_reproduces_test_record']['none']:.13f}・{c['pass_through_reproduces_test_record']['logit']:.13f}（記録 0.5085214694781） | {c['pass_through_reproduces_test_record']['ok']} |",
          f"| 記録の一致（本契約の p1_final と対の契約の分岐） | {c['records_agree']['local_p1_final']}・{c['records_agree']['pair_branch']} | {c['records_agree']['ok']} |",
          f"| test のフレームの集合 | {c['frames_test']['frames']} フレーム、注釈 {c['frames_test']['ann_images']} 枚 | {c['frames_test']['ok']} |",
          f"| 検出塔の予測から作った在否の点数と保存済みの D0_test | 差の最大 {c['B_test_vs_D0_test']['max_abs_diff']:.1e} | {c['B_test_vs_D0_test']['ok']} |",
          f"| 出やすさの表（val の logit の配列）が修正 11 の p23_inputs と一致 | {c['tables_reproduce_p23_inputs']['by_src']} | {c['tables_reproduce_p23_inputs']['ok']} |",
          f"| 主の設定の val の値が修正 11・12 の記録と一致 | {sum(v['equal'] for v in c['val_main_reproduces_records']['rows'].values())} / {len(c['val_main_reproduces_records']['rows'])} 行 | {c['val_main_reproduces_records']['ok']} |",
          f"| 当て直した枠ごとの当てはめの val の平均適合率が p12 と一致 | {sum(v['equal'] for v in c['box_refit_reproduces_p12']['by_model'].values())} / {len(c['box_refit_reproduces_p12']['by_model'])} 本 | {c['box_refit_reproduces_p12']['ok']} |",
          f"| 付け直す対象（test） | {c['box_mapping']['test']['targets']} / {c['box_mapping']['test']['preds']} 件（{c['box_mapping']['test']['target_frac']:.3f}）、点数の差の最大 {c['box_mapping']['test']['max_abs_score_diff']:.1e} | {c['box_mapping']['ok']} |",
          f"| 入れ替えの test が対応表を当てた予測と一致（三つの seed） | {all(v for k, v in c['shuffle_test_equals_mapping'].items() if k != 'ok')} | {c['shuffle_test_equals_mapping']['ok']} |"]
    if s1.get("exists"):
        L.append(f"| 時間ヘッドの中間の test（CPU の順伝播、利用者の決定） | val の作り直しと保存値の差の最大 {s1['val_equals_saved_S1_max_abs_diff']:.1e}、"
                 f"test の softmax と P8_test の差の最大 {s1['test_softmax_vs_P8_test_max_abs_diff']:.1e} | {s1['ok']} |")
    L += [f"| GPU を使っていない | CUDA_VISIBLE_DEVICES={c['no_gpu']['CUDA_VISIBLE_DEVICES']!r} | {c['no_gpu']['ok']} |", "",
          "開いた test のファイル（採点の材料と、並べる記録）: " + "、".join(f"`{p.replace(str(D.ROOT) + '/', '').replace(str(D.O), '$O')}`" for p in sorted(set(x.get("test_files_opened", []) + x.get("test_files_opened_s1box", []) + x.get("test_files_opened_ref", [])))), "",
          f"検出塔単独の test: overall {pl['AP']:.4f}、signature {pl['target_AP']:.4f}、陰性対照群 {pl['control_AP']:.4f}。差は付け直した後 − 検出塔単独。", "",
          "### 6.2 主の値（test）", "", "#### 表引き", ""]
    L += _table_block(r, x["summary"], [(v, w) for v, w in x["fixed_settings"]["table"]], lambda v, w: f"{VAR_NAMES[v]} 重み {w}")
    L += ["", "#### 枠ごとの付け直し（時間ヘッドの中間・logit に足す・重み 0.25。当てはめは seed 42 の入力で当てたもので、seed 42 だけ）", ""]
    L += _box_block(r, x["summary"], [(dv, m) for dv, _, m in x["fixed_settings"]["box"]], ("det", "1b", "1e", "gtph"))
    lr = x["learned_reference"]
    sm = x["summary"]

    def lmean(typ, fmt, arm):
        v = [lr[typ].get(fmt.format(arm=arm, sd=sd)) for sd in (42, 123, 456)]
        return None if None in v else float(sum(e["AP"] for e in v) / 3 - pl["AP"])
    comb = []
    for v, w in x["fixed_settings"]["table"]:
        e = sm.get(f"{v}|{w}", {}).get("table", {})
        g = r.get(f"{v}|gt|{w}")
        comb.append((f"学習なし・{VAR_NAMES[v]} 重み {w}", e.get("pred_mean", {}).get("delta_AP"), e.get("shuf_mean", {}).get("delta_AP"),
                     e.get("pred_minus_shuf", {}).get("mean"), g["delta"]["AP"] if g else None, "三つの seed の平均"))
    for dv, _, m in x["fixed_settings"]["box"]:
        b1, b2, g = (r.get(f"box|{dv}|{a_}|{s_}|{m}") for a_, s_ in (("1b", "pred_s42"), ("1e", "shuf_s42"), ("gtph", "gt")))
        comb.append((f"学習なし・枠ごとの付け直し {dv} 次元・時間ヘッドの中間・{m}", b1 and b1["delta"]["AP"], b2 and b2["delta"]["AP"],
                     (b1["AP"] - b2["AP"]) if b1 and b2 else None, g and g["delta"]["AP"], "seed 42 だけ"))
    for nm, typ, fmt, arms in (("学習した P2L（_ep8 の版）", "P2L", "dia_P2L_{arm}_seed{sd}_ep8", ("pred_noCF", "shuffle")),
                               ("学習した P2L（_ep8 の版）・交差適合の予測", "P2L", "dia_P2L_{arm}_seed{sd}_ep8", ("pred_CF", "shuffle")),
                               ("学習した P1 の W1", "P1_W1", "dia_P1_{arm}_seed{sd}", ("pred_noCF", "shuffle"))):
        pm, shm = lmean(typ, fmt, arms[0]), lmean(typ, fmt, arms[1])
        comb.append((nm, pm, shm, None if pm is None or shm is None else pm - shm, None, "三つの seed の平均（記録）"))
    fm = lambda z: "—" if z is None else f"{z:+.4f}"  # noqa: E731
    L += ["", "#### 主の値と学習した型の test を一つの表に（学習した型は参考。差は検出塔単独 0.5085 との差）", "",
          "| 形 | 予測 | 入れ替え | 予測 − 入れ替え | 正解の工程 | seed |", "|---|---|---|---|---|---|"]
    L += [f"| {a_} | {fm(p_)} | {fm(q_)} | {fm(d_)} | {fm(g_)} | {n_} |" for a_, p_, q_, d_, g_, n_ in comb]
    L += ["", "学習した型の入れ替えは同じ型の shuffle の腕。P2L の名前に _ep8 が無い版は seed 456 の予測と入れ替えが無いので、この表には三つの seed が揃う _ep8 の版を置いた（全部の記録は 6.3）。"
          "P1 と P2L はホストが違い、学習した型と学習なしの形は仕組みが違うので、差を処置の差として読まない。"]
    L += ["", "### 6.3 学習した P2L と P1 の W1 の test（参考。記録を写した）", "",
          "| 型 | 記録の名前 | epoch | overall | 単独との差 | signature | 陰性対照 |", "|---|---|---|---|---|---|---|"]
    for typ in ("P2L", "P1_W1"):
        for nm, v in lr[typ].items():
            L.append(f"| {typ} | {nm} | {v['epoch']} | {v['AP']:.4f} | {v['AP'] - pl['AP']:+.4f} | {v['target_AP']:.4f} | {v['control_AP']:.4f} |")
    L += ["", f"P2L は対の契約の分岐（{lr['pair_head'][:8]}）の scores/test、P1 は本契約の p1_final/scores/test。P2L の名前に _ep8 が付くものは対の契約の 8 epoch の計画の版（epoch の列は選ばれた epoch）。"
          "P1 と P2L はホストが違い、学習した型と学習なしの形は仕組みが違うので、差を処置の差として読まない。", ""]
    # クラス別
    cols = []
    for v, w in x["fixed_settings"]["table"]:
        cols += [(f"{v} 予測 s42", f"{v}|pred_s42|{w}"), (f"{v} 正解", f"{v}|gt|{w}")]
    for dv, _, m in x["fixed_settings"]["box"]:
        cols += [(f"枠 {dv} 中間 s42", f"box|{dv}|1b|pred_s42|{m}"), (f"枠 {dv} 正解", f"box|{dv}|gtph|gt|{m}")]
    cols = [(a, k) for a, k in cols if k in r]
    L += ["クラス別の AP の差（test、主の設定の予測 seed 42 と正解の工程）", "", "| クラス | 単独 | " + " | ".join(a for a, _ in cols) + " |",
          "|---|---|" + "---|" * len(cols)]
    for cl, v0 in pl["per_class_ap"].items():
        if v0 != v0:
            continue
        L.append(f"| {cl} | {v0:.4f} | " + " | ".join(f"{r[k]['delta']['per_class_ap'].get(cl, float('nan')):+.4f}" for _, k in cols) + " |")
    ref = x.get("ref")
    if ref:
        rr, sm = ref["rows"], ref["summary"]
        L += ["", "### 6.4 参考の値（test。修正 11・12 の表のほかの重みと版。ここから設定を選び直さない）", "",
              "| 設定 | 予測 三つの seed の平均の差 | 入れ替え 平均の差 | 正解の工程の差 | 予測 − 入れ替え（平均） |", "|---|---|---|---|---|"]
        for key in sorted(k for k in sm if not k.startswith("box|")):
            e = sm[key].get("table", {})
            var, w = key.split("|")
            g = rr.get(f"{var}|gt|{w}")
            L.append(f"| {var} 重み {w} | {e.get('pred_mean', {}).get('delta_AP', float('nan')):+.4f} | {e.get('shuf_mean', {}).get('delta_AP', float('nan')):+.4f} | "
                     f"{(g['delta']['AP'] if g else float('nan')):+.4f} | {e.get('pred_minus_shuf', {}).get('mean', float('nan')):+.4f} |")
        L += ["", "| 枠の設定 | 特徴だけ | 工程の確率 三つの seed の平均 | 時間ヘッドの中間 s42 | 入れ替え s42 | 正解の工程 |", "|---|---|---|---|---|---|"]
        for dv in (19, 275):
            for m in ("replace", "logit0.25", "logit0.5", "logit1.0"):
                allr = {**rr, **r}

                def g_(add, src, dv=dv, m=m, allr=allr):
                    v = allr.get(f"box|{dv}|{add}|{src}|{m}")
                    return f"{v['delta']['AP']:+.4f}" if v else "—"
                pm = sm.get(f"box|{dv}|{m}", {}).get("1a", {}).get("pred_mean", {}).get("delta_AP")
                L.append(f"| {dv} 次元・{m} | {g_('det', '-')} | {'—' if pm is None else f'{pm:+.4f}'} | {g_('1b', 'pred_s42')} | {g_('1e', 'shuf_s42')} | {g_('gtph', 'gt')} |")
    else:
        L += ["", "（参考の値はまだ出ていない）"]
    L.append("")
    return L


def cmd_report(_):
    b, p23, p1, box, p12, p13 = (_load(n) for n in ("base", "p23", "p1", "box", "p12", "p13"))
    L = ["# 修正 11・12・13 の学習なしの確かめ（probe2）", "",
         "契約 T-2026-12-09-dia-t2p-offline-test-bengio、spec.yaml meta.amendments 2026-12-11 の修正 11。"
         "tools/probe2.py が書いた json から tools/probe2_report.py が書いた（手で写していない）。"
         "塔も interface も学習していない。GPU を使っていない。修正 11・12 は Fold A の train と val だけを使い、test を開いていない。"
         "修正 13（6 節）は test を採点にだけ使った。"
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
    if p13:
        L += sec_p13(p13)
    (OUT / "REPORT.md").write_text("\n".join(L) + "\n")
    print("書いた", OUT / "REPORT.md")
