"""修正 3 の見積もりの表（$A/probe/REPORT.md）を probe_results.json と checks.json から書く。値と規則の結果だけを書き、解釈を書かない。"""
from __future__ import annotations

import json

import dt_common as D
import numpy as np

OUT = D.ANALYSIS / "probe"
SEEDS = D.SEEDS


def f(x, nd=4):
    return "—" if x is None else f"{x:.{nd}f}"


def s(x, nd=4):
    return "—" if x is None else f"{x:+.{nd}f}"


def main():
    R = json.loads((OUT / "probe_results.json").read_text())
    K = json.loads((OUT / "checks.json").read_text())
    P, S, before = R["probe"], R["scores"], R["before"]

    def row_vals(name):
        sc, pw = S[name], S[name]["powers"]
        d1 = pw["1.0"]["delta"]
        return {"dims": P[name]["dims"], "pAP": P[name]["mean_AP"], "pAUC": P[name]["mean_AUROC"], "AP": pw["1.0"]["AP"],
                "dAP": d1["AP"], "dAP50": d1["AP50"], "dT": d1["target_AP"], "dC": d1["control_AP"],
                "d05": pw["0.5"]["delta"]["AP"] if "0.5" in pw else None, "d2": pw["2.0"]["delta"]["AP"] if "2.0" in pw else None,
                "best": sc["best_power"], "bestd": None if sc["best_power_AP"] is None else sc["best_power_AP"] - before["AP"]}

    def mean_row(prefix):
        rows = [row_vals(f"{prefix}_s{sd}") for sd in SEEDS]
        return {k: (rows[0][k] if k in ("dims", "best") else (None if any(r[k] is None for r in rows) else float(np.mean([r[k] for r in rows]))))
                for k in rows[0]} | {"best": "/".join(str(r["best"]) for r in rows)}

    out = ["# P→T の学習なしの見積もり（修正 3、spec.yaml meta.amendments 2026-12-10）", "",
           f"契約 {D.TASK_ID}。tools/probe.py が書いた probe_results.json・checks.json から tools/probe_report.py が書いた（手で写していない）。",
           "Fold A の train で在否の線形の当てはめを作り、検出塔単独の保存済みの val の予測の点数を直して、記録と同じ計算で採点した。test は読んでいない。", "",
           f"直す前の val の overall mAP: {before['AP']:.7f}（記録 0.7273450）。AP50 {f(before['AP50'])}、signature class {f(before['target_AP'])}、陰性対照群 {f(before['control_AP'])}", "",
           "## 1. 入力ごとの表", "",
           "在否の当たり具合は val のクラスごとの平均適合率と AUROC の平均（val に枠の無い Retractor を除く 14 クラス）。差は直した後 − 直す前。", "",
           "| 入力 | 次元 | 在否 AP | 在否 AUROC | ×p の overall mAP | 差 | AP50 の差 | signature の差 | 陰性対照の差 | ×p^0.5 の差 | ×p^2 の差 | 最良の乗数（参考） | その差 |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]

    def line(label, v):
        out.append(f"| {label} | {v['dims'] if v['dims'] is not None else '—'} | {f(v['pAP'])} | {f(v['pAUC'])} | {f(v['AP'])} | {s(v['dAP'])} | "
                   f"{s(v['dAP50'])} | {s(v['dT'])} | {s(v['dC'])} | {s(v['d05'])} | {s(v['d2'])} | {v['best'] or '—'} | {s(v['bestd'])} |")
    for prefix, label in (("S0", "S0 8 工程の確率"), ("S1", "S1 時間ヘッドの中間"), ("S1shuf", "対照 S1 の入れ替え")):
        for sd in SEEDS:
            line(f"{label} seed {sd}", row_vals(f"{prefix}_s{sd}"))
        line(f"**{label} 平均**", mean_row(prefix))
    line("S2 backbone の特徴", row_vals("S2"))
    line("参照 正解の工程（one-hot）", row_vals("PH_onehot"))
    line("参照 正解の在否", row_vals("GT_presence"))
    dd = K["past_d_reproduced"]
    out += ["", f"正解の在否が偽の (画像, クラス) の予測を除いた場合: overall mAP {dd['removal_AP']:.7f}、差 {dd['delta']:+.5f}"
                f"（過去の値 +{dd['past_delta']:.4f}、除いた予測 {dd['removed_preds']} 件）", ""]

    rule = R["rule"]
    out += ["## 2. 規則の結果（測る前に決めた規則）", "",
            f"- 規則: {rule['rule']}",
            f"- S0 の平均 {rule['S0_mean']:.5f}、S1 の平均 {rule['S1_mean']:.5f}、S2 {rule['S2']:.5f}",
            f"- S1 − S0 = {rule['S1_minus_S0']:+.5f}（+0.005 以上: {rule['S1_meets']}）。seed ごと: "
            + "、".join(f"{k} {v:+.5f}" for k, v in rule["per_seed_S1_minus_S0"].items()),
            f"- S2 − S0 = {rule['S2_minus_S0']:+.5f}（+0.005 以上: {rule['S2_meets']}）。seed ごとの S0 との差: "
            + "、".join(f"{k} {v:+.5f}" for k, v in rule["per_seed_S2_minus_S0"].items()),
            f"- **結果: {rule['result']}**", ""]

    out += ["## 3. 確かめたこと", ""]
    b = K["before_reproduces_record"]
    out.append(f"- 直す前の採点が記録を再現: {b['before_AP']!r} = {b['record']!r} → {b['equal']}。点数の並びを逆にした写し {b['reversed_scores_AP']:.7f} → 一致しない: {b['reversed_differs']}")
    out.append(f"- 過去の (d) の再現（丸めて +{dd['past_delta']:.4f}）: {dd['delta_rounded4']:+.4f} → {dd['ok']}")
    g = K["gt_presence_times_score_equals_removal"]
    out.append(f"- 点数 × 正解の在否と、除いた場合の差: {g['abs_diff']:.2e}")
    sh = K["shuffle_not_above_S1"]
    out.append("- 入れ替えの対照が S1 を上回らない: " + str(sh["ok"]) + "（" + "、".join(
        f"seed {k} 入れ替え {v['S1shuf']:.5f} / S1 {v['S1']:.5f}" for k, v in sh["by_seed"].items()) + "）")
    fr = K["frames"]
    out.append(f"- フレームの集合: train {fr['train']}、val {fr['val']}（注釈の画像 {fr['ann_images']}）→ {fr['ok']}")
    nt = K["no_test_files_opened"]
    out.append(f"- test のファイルを開いていない: {nt['ok']}（開いたデータのファイル {len(nt['data_files_opened'])} 個、test の形の名前 {len(nt['test_like'])} 個）。{nt['note']}")
    rp = K["S0_reproduced_by_cpu_forward"]
    out.append("- S1 を取った CPU の順伝播の softmax と S0（P8）の差の最大: " + "、".join(
        f"seed {k} train {v['train']:.1e} / val {v['val']:.1e}" for k, v in rp["max_abs_diff"].items()) + f" → {rp['ok']}")
    out.append(f"- 全部: {K['all_ok']}")
    out += ["", "## 4. S0 の見積もりと、学習した腕の val の差", "",
            f"S0 の平均の差（×p）: {K['S0_estimate_vs_observed']['S0_mean_delta']:+.5f}", "",
            "| 学習した腕 | val の差 |", "|---|---|"]
    for k, v in K["observed_val_diffs"].items():
        if k.startswith("P1"):
            out.append(f"| {k}（seed {', '.join(map(str, v['seeds']))}）予測 − 検出塔単独 | {v['pred_minus_plain']:+.5f} |")
            out.append(f"| {k} 予測 − 空 | {v['pred_minus_empty']:+.5f} |")
            out.append(f"| {k} 予測 − 入れ替え | {v['pred_minus_shuffle']:+.5f} |")
        else:
            out.append(f"| {k}（{v['n']} 本）− 検出塔単独 | {v['minus_plain']:+.5f} |")
    out += ["", "学習した腕の val の値は、val で epoch を選んだ値（選定の候補の最良）である。",
            "P2L は対の契約の分岐の記録（" + next((v["source"] for v in K["observed_val_diffs"].values() if "source" in v), "—") + "）。", ""]

    names = R["class_names"]
    out += ["## 5. クラス別の AP の差（×p）", "", "| クラス | 直す前 | S0 平均 | S1 平均 | S2 | 正解の工程 | 正解の在否 | 在否 AP（S0 平均 / S1 平均 / S2） |",
            "|---|---|---|---|---|---|---|---|"]

    def pc(name, c):
        return S[name]["powers"]["1.0"]["delta"]["per_class_ap"][c]

    def pcm(prefix, c):
        v = [pc(f"{prefix}_s{sd}", c) for sd in SEEDS]
        return None if any(x != x for x in v) else float(np.mean(v))

    def pq(name, c):
        return P[name]["per_class"][c].get("AP")
    for c in names:
        b0 = before["per_class_ap"][c]
        if b0 != b0:
            out.append(f"| {c} | 評価集合に無い | | | | | | |")
            continue
        q0 = [pq(f"S0_s{sd}", c) for sd in SEEDS]
        q1 = [pq(f"S1_s{sd}", c) for sd in SEEDS]
        out.append(f"| {c} | {f(b0)} | {s(pcm('S0', c))} | {s(pcm('S1', c))} | {s(pc('S2', c))} | {s(pc('PH_onehot', c))} | "
                   f"{s(pc('GT_presence', c))} | {f(float(np.mean(q0)))} / {f(float(np.mean(q1)))} / {f(pq('S2', c))} |")
    out += ["", "## 6. 当てはめの正則化（train の中の動画単位の 5 分割で選んだ C）", "", "| 入力 | 採った C（クラス順） | 格子の端 |", "|---|---|---|"]
    for name in [k for k in P if k != "GT_presence"]:
        fit = P[name]["fit"]
        out.append(f"| {name} | {', '.join(str(x['C']) for x in fit)} | {sum(1 for x in fit if x.get('C_at_grid_edge'))} クラス |")
    sp = OUT / "sensitivity_S2_C.json"
    if sp.exists():
        SS = json.loads(sp.read_text())
        out += ["", "## 7. S2 の C を一段ずらす確かめ（利用者の指示 2026-12-10。解き方の照合が基準を満たさなかったため）", "",
                "各クラスの採った C を一段下（C/10。格子の端 1e-4 では格子の外の 1e-5）・一段上（C×10）へずらし、scikit-learn の最後の当てはめをやり直した。"
                "採った C のやり直しは陽性対照。", "",
                "| C | 在否 AP | 在否 AUROC | ×p の overall mAP | 差 | S2 − S0 の平均 | +0.005 以上 |", "|---|---|---|---|---|---|---|"]
        for v, lab in (("chosen", "採った C"), ("down", "一段下"), ("up", "一段上")):
            d = SS["variants"][v]
            out.append(f"| {lab} | {f(d['presence']['mean_AP'])} | {f(d['presence']['mean_AUROC'])} | {f(d['AP'])} | {s(d['delta'])} | {s(d['S2_minus_S0'], 5)} | {d['S2_meets']} |")
        pc = SS["positive_control"]
        out += ["", f"- 陽性対照: 採った C のやり直しの確率と run の確率の差の最大 {pc['chosen_refit_vs_run_max_abs_prob_diff']:.1e}、overall mAP の一致 {pc['ok']}",
                f"- 規則の結果が変わるか: {SS['rule_changes']}。test のファイルを開いていない: {SS['no_test_files_opened']['ok']}",
                "- 採った C の折りの外の log loss と、ほかの C の最小との差（クラス順）: "
                + "、".join(f"{m['class']} {m['next_best_gap']:.4f}" for m in SS["oof_logloss_margin"])]
    (OUT / "REPORT.md").write_text("\n".join(out) + "\n")
    print(f"wrote {OUT / 'REPORT.md'} ({len(out)} lines)")


if __name__ == "__main__":
    main()
