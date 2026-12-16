"""REPORT.md の表を記録から作る（T-2026-12-15-grasp-hand-towers-rebuild-tool15、SPEC §9.2、Task F）。手で写さない。

    .venv/bin/python …/ght15_report.py --out experiments/analysis/grasp_hand_towers_tool15/REPORT.md --check <json>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

PROJ = Path(__file__).resolve().parents[4]
O = Path("/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_towers_tool15")  # noqa: E741
RUNS = PROJ / "experiments/phase1"
TASK = "T-2026-12-15-grasp-hand-towers-rebuild-tool15"
CUR = {"H4": RUNS / "grasp_hand_graph_tower_H4_all_seed42", "G3": RUNS / "grasp_hand_graph_tower_G3_all_seed42"}
H4N = ["First Person's Left Hand", "First Person's Right Hand", "Other Person's Left Hand", "Other Person's Right Hand"]
G3N = ["Left Hand Tool", "Right Hand Tool", "Two Hands Tool"]


def js(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def f4(x):
    return "—" if x is None else f"{x:.4f}"


def run(name):
    d = RUNS / name
    m, c, h = js(d / "metrics.json"), js(d / "config.json"), js(d / "logs/history.json")
    return {"dir": d, "metrics": m, "config": c, "history": h}


def own_mean(per):
    v = [per.get(H4N[0]), per.get(H4N[1])]
    return None if None in v else sum(v) / 2


def hist_table(r, names, aux=False):
    rows = ["| epoch | val mAP | " + " | ".join(names) + (" | 境界 AP |" if aux else " |") + " train の時間 | 評価の時間 |",
            "|" + "---|" * (len(names) + (5 if aux else 4))]
    for e in r["history"] or []:
        per = e.get("per_class_ap", {})
        rows.append(f"| {e['epoch']} | {f4(e.get('segm_mAP'))} | " + " | ".join(f4(per.get(n)) for n in names)
                    + (f" | {f4(e.get('aux_mAP'))}" if aux else "") + f" | {e.get('train_seconds', 0):.0f} s | "
                    f"{e.get('infer_seconds', 0) + e.get('eval_seconds', 0):.0f} s |")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--check", required=True)
    ap.add_argument("--holder", default=str(O / "holder/holder.json"))
    a = ap.parse_args()
    L = [f"# REPORT — {TASK}", "",
         "表はすべて記録（run の metrics.json・config.json・logs/history.json、`$O` の JSON）から `tools/ght15_report.py` が作った。手で写していない。",
         "`$O` = `/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_towers_tool15`。seed は 42 の一つで、seed 間の標準偏差は測っていない（SPEC §8）。", ""]
    check = {"task_id": TASK, "values": {}}

    # 表 1
    cur_h4 = {"metrics": js(CUR["H4"] / "metrics.json"), "per": js(CUR["H4"] / "per_class_ap.json")}
    h4x = run("ght15_H4x_all_seed42")
    L += ["## 表 1 手の塔（val、4 クラスの mask mAP）", "",
          "| 塔 | 4 クラス mAP | " + " | ".join(H4N) + " | 自分の手 2 クラスの平均 | 選んだ回 | 所要 | backbone |", "|" + "---|" * 10]
    m = cur_h4["metrics"]
    L.append(f"| 今の H4（記録） | {f4(m['best_segm_mAP'])} | " + " | ".join(f4(cur_h4['per'][n]) for n in H4N)
             + f" | {f4(own_mean(cur_h4['per']))} | {m['best_epoch']} | {m['elapsed_seconds'] / 3600:.2f} h | ResNet-50 |")
    check["values"]["H4_current"] = m["best_segm_mAP"]
    if h4x["metrics"]:
        m = h4x["metrics"]
        per = m["best_per_class_ap"]
        L.append(f"| H4x | {f4(m['best_segm_mAP'])} | " + " | ".join(f4(per[n]) for n in H4N)
                 + f" | {f4(own_mean(per))} | {m['best_epoch']} | {m['elapsed_seconds'] / 3600:.2f} h | Swin-L |")
        check["values"]["H4x_all"] = m["best_segm_mAP"]
    else:
        L.append("| H4x | 未完了 |" + " |" * 8)
    L.append("")

    # 表 2
    cur_g3 = {"metrics": js(CUR["G3"] / "metrics.json"), "per": js(CUR["G3"] / "per_class_ap.json")}
    L += ["## 表 2 把持塔（val、術具の 3 クラスの mask mAP。§3.1 で絞り込んだ正解）", "",
          "| 塔 | 3 クラス mAP | " + " | ".join(G3N) + " | 境界 AP | 選んだ回 | 所要 | backbone |", "|" + "---|" * 9]
    for name, label, bb in (("ght15_G3b_all_seed42", "G3b（baseline の構成）", "ResNet-50"), ("ght15_G3x_all_seed42", "G3x（すべて足した構成）", "Swin-L")):
        r = run(name)
        if r["metrics"]:
            m = r["metrics"]
            per = m["best_per_class_ap"]
            L.append(f"| {label} | {f4(m['best_segm_mAP'])} | " + " | ".join(f4(per.get(n)) for n in G3N)
                     + f" | {f4(m.get('best_aux_mAP'))} | {m['best_epoch']} | {m['elapsed_seconds'] / 3600:.2f} h | {bb} |")
            check["values"][name] = m["best_segm_mAP"]
        else:
            L.append(f"| {label} | 未完了 |" + " |" * 7)
    m = cur_g3["metrics"]
    L += ["", "参考（教師が違うので上と同じ欄に並べない。正解は絞り込む前の 3 クラス）: 今の G3 の val の mask mAP "
          f"{f4(m['best_segm_mAP'])}（" + "、".join(f"{n} {f4(cur_g3['per'][n])}" for n in G3N) + f"）、選んだ回 {m['best_epoch']}、"
          f"所要 {m['elapsed_seconds'] / 3600:.2f} h、ResNet-50", ""]

    # 表 3
    L += ["## 表 3 交差適合の半分の塔（val の値。打ち切りの判定も同じ val）", "", "| 塔 | 学ぶ動画 | val mAP | 選んだ回 | 止まった回 | 所要 |", "|---|---|---|---|---|---|"]
    for t in ("H4x", "G3x"):
        for h in ("H1", "H2"):
            r = run(f"ght15_{t}_{h}_seed42")
            if r["metrics"]:
                m = r["metrics"]
                L.append(f"| {t} | {h}（{', '.join(r['config']['train_videos'])}） | {f4(m['best_segm_mAP'])} | {m['best_epoch']} | "
                         f"{m['early_stopped_epoch']} | {m['elapsed_seconds'] / 3600:.2f} h |")
                check["values"][f"{t}_{h}"] = m["best_segm_mAP"]
            else:
                L.append(f"| {t} | {h} | 未完了 | | | |")
    L.append("")

    # 表 4
    g3f = js(O / "ann/G3f_summary.json")
    rad = js(O / "teacher/radius.json")
    g3fb = js(O / "ann/G3fb_summary.json")
    L += ["## 表 4 教師（§3.1 の絞り込みと §3.2 の境界）", ""]
    if g3f:
        stages = ["tool_seg", "bbox", "master", "none"]
        groups = sorted({g for p in g3f["parts"].values() for g in p["by_group"]})
        L += ["| part | 術具の mask | 残す | 除く | " + " | ".join(f"段 {s}" for s in stages) + " | 除いた mask を含むフレーム | 絞り込みで術具が 0 になったフレーム | 術具の無いフレーム（後） |",
              "|" + "---|" * (len(stages) + 7)]
        for part, p in g3f["parts"].items():
            L.append(f"| {part} | {p['tool_masks_total']:,} | {p['kept']:,} | {p['removed']:,} | " + " | ".join(f"{p['by_stage'].get(s, 0):,}" for s in stages)
                     + f" | {p['frames_with_removed_mask']:,} | {p['frames_emptied_by_filter']:,} | {p['frames_without_tool_after']:,} |")
        L += ["", "| 群 | train | val | 扱い |", "|---|---|---|---|"]
        for gname in groups:
            keep = "残す" if gname in g3f["t15"] else "除く"
            L.append(f"| {gname} | {g3f['parts']['train']['by_group'].get(gname, 0):,} | {g3f['parts']['val']['by_group'].get(gname, 0):,} | {keep} |")
    if rad:
        L += ["", f"境界の dilation の大きさ r（train、手の mask が在る術具 {rad['tools_hand_present']:,}、無い術具 {rad['tools_hand_absent']:,} は割合に入れない）。"
              f"採った r = {rad['chosen_r']}（割合が {rad['target']} 以上になる最小の値）", "",
              "| r | " + " | ".join(str(r) for r in rad["candidates"]) + " |", "|" + "---|" * (len(rad["candidates"]) + 1),
              "| 境界が空でない割合 | " + " | ".join(f"{rad['fraction_nonempty'][str(r)]:.4f}" for r in rad["candidates"]) + " |"]
    if g3fb:
        L += ["", "| part | 術具 | 境界の instance | 境界が空（うち手の mask が無い） | 空の割合 |", "|---|---|---|---|---|"]
        for part, p in g3fb["parts"].items():
            L.append(f"| {part} | {p['tool_masks']:,} | {p['boundary_instances']:,} | {p['tools_without_boundary']:,}（{p['of_which_hand_absent']:,}） | {p['empty_fraction']:.4f} |")
    L.append("")

    # 表 5
    ho = js(a.holder)
    L += ["## 表 5 持つ手の一致（val、検出塔の上位 10 の bounding box、§7）", ""]
    if ho:
        L += [f"フレーム {ho['frames_used']:,}、bounding box {ho['boxes']:,}。参照のラベルの数: " + "、".join(f"{k} {v:,}" for k, v in ho["ref_label_counts"].items())
              + f"。対照: 参照どうし {ho['control_ref_vs_ref']:.4f}、左右を入れ替えた参照 {ho['control_ref_vs_lr_swapped_ref']:.4f}。"
              "t を val で選ぶので値は上側に偏る（3 つの塔で同じ扱い）。記述であり、塔の選び方には使わない。", "",
              "| 塔 | 最大の一致 | その t | t = 0 | t = 0.1 | t = 0.3 | t = 0.5 |", "|---|---|---|---|---|---|---|"]
        ts = ho["thresholds"]
        for n, t in ho["towers"].items():
            cur = t["agreement_by_t"]
            L.append(f"| {n} | {t['best_agreement']:.4f} | {t['best_t']} | " + " | ".join(f"{cur[ts.index(x)]:.4f}" for x in (0.0, 0.1, 0.3, 0.5)) + " |")
            check["values"][f"holder_{n}"] = t["best_agreement"]
        lab = ["左手", "右手", "両手", "なし"]
        for n, t in ho["towers"].items():
            L += ["", f"{n} の混同の表（t = {t['best_t']}。行 = 参照、列 = 予測）", "", "| 参照 ＼ 予測 | " + " | ".join(lab) + " |", "|---|---|---|---|---|"]
            L += [f"| {lab[i]} | " + " | ".join(f"{v:,}" for v in row) + " |" for i, row in enumerate(t["confusion_at_best_t"])]
        L += ["", "t ごとの一致の割合（全体）は付録にある。"]
    L.append("")

    # 表 6
    L += ["## 表 6 予測の当たり外れ（SPEC §8。結果を見る前に起票者が書いた予測）", "", "| # | 予測 | 値 | 結果 |", "|---|---|---|---|"]
    v = check["values"]
    pred = []
    if h4x["metrics"]:
        a1, b1 = own_mean(h4x["metrics"]["best_per_class_ap"]), own_mean(cur_h4["per"])
        pred.append((1, "H4x の自分の手 2 クラスの AP の平均 ≥ 今の H4 の同じ平均", f"{a1:.4f} 対 {b1:.4f}（差 {a1 - b1:+.4f}）",
                     ("当たり" if a1 >= b1 else "外れ") + ("（差が 0.01 未満で読めない）" if abs(a1 - b1) < 0.01 else "")))
    if "ght15_G3x_all_seed42" in v and "ght15_G3b_all_seed42" in v:
        a2, b2 = v["ght15_G3x_all_seed42"], v["ght15_G3b_all_seed42"]
        pred.append((2, "G3x の 3 クラスの mask mAP ≥ G3b", f"{a2:.4f} 対 {b2:.4f}（差 {a2 - b2:+.4f}）",
                     ("当たり" if a2 >= b2 else "外れ") + ("（差が 0.01 未満で読めない）" if abs(a2 - b2) < 0.01 else "")))
    if "ght15_G3b_all_seed42" in v:
        d3 = v["ght15_G3b_all_seed42"] - cur_g3["metrics"]["best_segm_mAP"]
        pred.append((3, "G3b と今の G3 の差が ±0.03 の中", f"{v['ght15_G3b_all_seed42']:.4f} − {cur_g3['metrics']['best_segm_mAP']:.4f} = {d3:+.4f}",
                     "当たり" if abs(d3) <= 0.03 else "外れ"))
    if ho and "G3x" in ho["towers"] and "G3b" in ho["towers"]:
        a4, b4 = ho["towers"]["G3x"]["best_agreement"], ho["towers"]["G3b"]["best_agreement"]
        pred.append((4, "持つ手の一致の最大は G3x ≥ G3b", f"{a4:.4f} 対 {b4:.4f}（差 {a4 - b4:+.4f}）", "当たり" if a4 >= b4 else "外れ"))
    for p in pred:
        L.append(f"| {p[0]} | {p[1]} | {p[2]} | {p[3]} |")
    L += ["", "差が mask mAP で 0.01 未満のもの（起票者の目安）は「読めない」。変更をすべて一度に足したので、G3x と G3b、H4x と今の H4 の差をどの変更の効果とも読まない。", ""]

    # 付録: epoch ごと
    L += ["## 付録 epoch ごとの val の値（完了判定 e）", ""]
    for name, names, aux in (("ght15_H4x_all_seed42", H4N, False), ("ght15_H4x_H1_seed42", H4N, False), ("ght15_H4x_H2_seed42", H4N, False),
                             ("ght15_G3b_all_seed42", G3N, False), ("ght15_G3x_all_seed42", G3N, True), ("ght15_G3x_H1_seed42", G3N, True),
                             ("ght15_G3x_H2_seed42", G3N, True)):
        r = run(name)
        L += [f"### {name}", ""]
        if r["history"]:
            m = r["metrics"] or {}
            L += [f"選んだ回 {m.get('best_epoch')}、止まった回 {m.get('early_stopped_epoch')}、上限に届いた {m.get('reached_epoch_cap')}、"
                  f"所要 {m.get('elapsed_seconds', 0) / 3600:.2f} h、最大の GPU メモリ {m.get('peak_alloc_bytes', 0):,} B", ""]
            L += hist_table(r, names, aux)
        else:
            L.append("未完了")
        L.append("")
    if ho:
        names = list(ho["towers"])
        L += ["## 付録 t ごとの持つ手の一致の割合（表 5、§7）", "", "| t | " + " | ".join(names) + " |", "|" + "---|" * (len(names) + 1)]
        for i, t in enumerate(ho["thresholds"]):
            L.append(f"| {t} | " + " | ".join(f"{ho['towers'][n]['agreement_by_t'][i]:.4f}" for n in names) + " |")
        L.append("")
    Path(a.out).write_text("\n".join(L) + "\n")
    Path(a.check).write_text(json.dumps(check, ensure_ascii=False, indent=1))
    print("REPORT", a.out, len(L), "lines")


if __name__ == "__main__":
    main()
