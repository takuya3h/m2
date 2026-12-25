"""報告に使う表と、完了判定 c・i・k・l の検査を、学習の記録（保存先の runs と、2 台から写した report/end_configs）から作る。標準ライブラリと numpy だけ。
    gtm_final.py       records/final.json と records/final_tables.md を書く"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402
import gtm_conds as K  # noqa: E402

END, AVG = C.GT / "report/end_configs", C.GT / "report/lr_avg"
OLD = {"G0 42 andrew": "ght15_gtm_G0_seed42", "G0 42 bengio": "ght15_gtm_G0_seed42_bengio", "G0 42 hinton": "ght15_gtm_G0_seed42_hinton3g", "G0 43 andrew": "ght15_gtm_G0_seed43",
       "G1 42 andrew": "ght15_gtm_G1_seed42", "G2 42 andrew": "ght15_gtm_G2_seed42", "G4 42 bengio": "ght15_gtm_G4_seed42_bengio", "G5 42 bengio": "ght15_gtm_G5_seed42_bengio",
       "G6 42 andrew": "ght15_gtm_G6_seed42", "G7 42 hinton": "ght15_gtm_G7_seed42_hinton", "G8 42 hinton": "ght15_gtm_G8_seed42_hinton", "G9 42 hinton": "ght15_gtm_G9_seed42_hinton",
       "G10 42 andrew": "ght15_gtm_G10_seed42", "G11 42 bengio": "ght15_gtm_G11_seed42_bengio", "G12 42 bengio": "ght15_gtm_G12_seed42_bengio"}
NEW = {"G0 42 andrew": "ght15_gtmlr_G0_seed42_andrew2g", "G0 43 bengio": "ght15_gtmlr_G0_seed43_bengio2g", "G0 44 bengio": "ght15_gtmlr_G0_seed44_bengio2g",
       "G7 43 bengio": "ght15_gtmlr_G7_seed43_bengio", "G8 43 bengio": "ght15_gtmlr_G8_seed43_bengio", "G10 42 andrew": "ght15_gtmlr_G10_seed42", "G11 42 andrew": "ght15_gtmlr_G11_seed42",
       **{f"G0 {s} andrew 仕上げ": f"ght15_gtmlr_G0_seed{s}_lowlr" for s in (42, 43, 44)}, **{f"G0 {s} andrew 事前学習あり": f"ght15_gtmlr_G0_seed{s}_pre" for s in (42, 43)},
       **{f"G0 {s} andrew 事前学習ありの仕上げ": f"ght15_gtmlr_G0_seed{s}_prelowlr" for s in (42, 43)}}
PRE = "ght15_gtmpre_G0_seed42_all"
HAND = {"全体 42": C.HMM / "runs/ght15_hmm_C2_seed42", "H1 42": "ght15_gtm_hand_H1_seed42", "H2 42": "ght15_gtm_hand_H2_seed42"}


def run_dir(name):
    if isinstance(name, Path):
        return name
    for p in (END / "bengio", END / "hinton", C.RUNS):                       # 手の塔の H1・H2 は andrew にも写しが在る。学習した台の側を先に読む
        if (p / name / "logs/history.json").exists():
            return p / name
    raise FileNotFoundError(name)


def row(name):
    d = run_dir(name)
    r = [x for x in C.load(d / "logs/history.json") if x["epoch"] >= 1]
    m = np.array([x["segm_mAP"] for x in r])
    k = int(m.argmax())
    pc = list(r[k]["per_class_ap"].values())
    out = {"run": d.name, "done": (d / "metrics.json").exists(), "epochs": len(r), "best_epoch": r[k]["epoch"], "best": float(m[k]), "last": float(m[-1]), "three_point_mean": float(m[max(0, k - 1):k + 2].mean()), "history": m.tolist(),
           "per_class_best": pc, "hours": sum(x["train_seconds"] + x["infer_seconds"] + x["eval_seconds"] for x in r) / 3600, "peak_alloc_gib": max(x["peak_alloc_bytes"] for x in r) / 2**30}
    a = AVG / f"{d.name}.json"
    if a.exists():
        out["weight_average"], out["weight_average_per_class"] = C.load(a)["segm_mAP"], list(C.load(a)["per_class_ap"].values())
    elif d.name.endswith("_lowlr") and k == len(m) - 1:
        out["weight_average"], out["weight_average_per_class"] = out["best"], pc     # 最良と最後が同じ epoch なので、平均しても同じ重み
    return out


def spread(v):
    return {"n": len(v), "mean": float(np.mean(v)), "pstd": float(np.std(v)), "sstd": float(np.std(v, ddof=1))}


def flat(d, pre=""):
    out = {}
    for k, v in d.items():
        out.update(flat(v, f"{pre}{k}.") if isinstance(v, dict) else {pre + k: v})
    return out


# 台・記録の番号・GPU の番号・コードの hash（道具は途中で足した。部品の値は values に在る）は、条件の違いではない
SKIP = {"run", "host", "cuda_visible_devices", "git_commit", "init", "code_sha256", "wandb_mode", "ddp", "world"}


def cfg(name):
    c = C.load(run_dir(name) / "config.json")
    i = c["init"]
    return flat({**{k: v for k, v in c.items() if k not in SKIP}, "condition": i["gtm_condition"], "values": i["gtm_values"], "gtm_init": {k: v for k, v in i.get("gtm_init", {}).items() if k in ("lr_scale", "path")}})


def settings_diff(rows, base):
    b = cfg(rows[base])
    return {k: K.diff(b, cfg(n)) for k, n in rows.items() if k != base}


def started(name):
    d = run_dir(name)
    p = d / "condition.json"
    if p.exists() and "started_at" in C.load(p):
        return dt.datetime.fromisoformat(C.load(p)["started_at"])
    return dt.datetime.fromisoformat((d / "start.txt").read_text().strip().replace(" UTC", "+00:00"))


def frames(name):
    p = run_dir(name) / "train_frames.txt"
    c = C.load(run_dir(name) / "config.json")
    stems = p.read_text().split() if p.exists() else None                     # 手の塔（前の契約の道具）は一覧を書かないので、設定に記録された動画と枚数を使う
    v = sorted({C.video(s) for s in stems}) if stems else c["train_videos"]
    held = set(C.FOLD_A["val"] + C.FOLD_A["test"])
    return {"frames": len(stems) if stems else c["train_frames"], "videos": v, "common_with_val_test": len(set(v) & held), "control_with_04": len((set(v) | {"04"}) & held)}


def main():
    old, new, hand, pre = {k: row(n) for k, n in OLD.items()}, {k: row(n) for k, n in NEW.items()}, {k: row(n) for k, n in HAND.items()}, row(PRE)
    resc = {r["run"]: r for r in C.load(C.REC / "lr_conditions.json")["values"]}
    for k, r in old.items():
        c, s, h = k.split()
        b = old[f"G0 42 {h}"]
        r["left_right_only_best"], r["left_right_only_epochs"] = resc[r["run"]]["best"], resc[r["run"]]["epochs"]
        if c != "G0":
            r.update({"diff": r["best"] - b["best"], "diff_last": r["last"] - b["last"], "diff_three": r["three_point_mean"] - b["three_point_mean"],
                      "diff_same_epochs": r["best"] - max(b["history"][:r["epochs"]])})        # 途中で止めたものは、base の同じ epoch 数までの最良と比べる
    seeds = {q: spread([new[k][q] for k in ("G0 42 andrew", "G0 43 bengio", "G0 44 bengio")]) for q in ("best", "last", "three_point_mean", "weight_average")}
    seeds["lowlr_weight_average"] = spread([new[f"G0 {s} andrew 仕上げ"]["weight_average"] for s in (42, 43, 44)])
    for k, r in new.items():
        s = k.split()[1]
        b = new[{"42": "G0 42 andrew", "43": "G0 43 bengio", "44": "G0 44 bengio"}[s]] if "事前学習ありの仕上げ" not in k else new[f"G0 {s} andrew 仕上げ"]
        if r is not b:
            r["compared_with"] = b["run"]
            for q in ("best", "last", "three_point_mean", "weight_average"):
                r["diff_" + q] = r[q] - b[q]
            sp = seeds["lowlr_weight_average" if "事前学習ありの仕上げ" in k else "weight_average"]["pstd"]
            r["ratio_weight_average"] = r["diff_weight_average"] / sp

    # c: 設定の記録は学習の前か
    late = lambda n: started(n).astimezone(C.JST).isoformat(timespec="seconds")  # noqa: E731
    lrc = C.load(C.REC / "lr_conditions.json")
    when = {"settings.json（3 クラスの全条件）": (C.load(C.REC / "settings.json")["written_at"], [n for n in [*OLD.values(), HAND["H1 42"], HAND["H2 42"]]]), "lr_settings.json（2 クラスの base）": (C.load(C.REC / "lr_settings.json")["written_at"], [NEW[k] for k in ("G0 42 andrew", "G0 43 bengio", "G0 44 bengio")]),
            "lr_conditions.json（2 クラスの G-10・G-11）": (lrc["written_at"], [NEW["G10 42 andrew"], NEW["G11 42 andrew"]]), "lr_conditions.json（2 クラスの G-7・G-8）": (lrc["added_2026_12_23"]["written_at"], [NEW["G7 43 bengio"], NEW["G8 43 bengio"]]),
            "lr_lowlr_settings.json（仕上げ）": (C.load(C.REC / "lr_lowlr_settings.json")["written_at"], [n for k, n in NEW.items() if k.endswith(" 仕上げ")]),
            "pre_settings.json（事前学習と、その続き）": (C.load(C.REC / "pre_settings.json")["written_at"], [PRE, *[n for k, n in NEW.items() if "事前学習" in k]])}
    before = {k: {"written_at": w, "first_start": min(late(n) for n in ns), "runs": len(ns), "before": dt.datetime.fromisoformat(w) < min(started(n) for n in ns)} for k, (w, ns) in when.items()}

    # i: 学習が実際に使った設定の、base との差
    d_old = settings_diff({k: n for k, n in OLD.items()}, "G0 42 andrew")
    d_new = settings_diff({k: n for k, n in NEW.items()}, "G0 42 andrew")
    two = {**cfg(OLD["G0 42 andrew"]), "condition.hand": "none", "condition.coco": True}
    ctl = K.diff(cfg(OLD["G0 42 andrew"]), two)

    # k: 学習のフレーム
    fr = {n: frames(n) for n in [HAND["H1 42"], HAND["H2 42"], *OLD.values(), *NEW.values(), PRE]}

    # l: 4 章と 5 章の全部の学習
    want = {"H-1 seed 43": None, "H-1 seed 44": None, "H-2 H1": "H1 42", "H-2 H2": "H2 42", "G-0 seed 42 andrew": "G0 42 andrew", "G-0 seed 42 bengio": "G0 42 bengio", "G-0 seed 43 andrew": "G0 43 andrew", "G-0 seed 44 andrew": None,
            "G-1": "G1 42 andrew", "G-2": "G2 42 andrew", "G-3": None, **{f"G-{i}": next(k for k in OLD if k.startswith(f"G{i} ")) for i in range(4, 13)}, "G-13": None}
    state = {k: "回していない" if v is None else ("終わりまで回した" if {**old, **hand}[v]["done"] else f"途中で止めた（{({**old, **hand})[v]['epochs']} epoch）") for k, v in want.items()}
    n = {s: sum(v.startswith(s) for v in state.values()) for s in ("終わりまで回した", "途中で止めた", "回していない")}
    out = {"task_id": C.TASK, "written_at": C.now(), "three_class": old, "two_class": new, "pretrain": pre, "hand": hand, "two_class_base_seeds": seeds,
           "check_c_settings_before_training": before, "check_i_diff_from_base": {"3 クラス（base = G-0 seed 42 andrew）": d_old, "2 クラス（base = G-0 seed 42 andrew）": d_new, "control_two_changes": ctl},
           "check_k_train_frames": fr, "check_l_all_runs": {"state": state, "counts": n, "sum": sum(n.values()), "total": len(want)}}
    C.write_json(C.REC / "final.json", out)

    f, g = lambda x: f"{x:.4f}", lambda x: "—" if x is None else f"{x:+.4f}"  # noqa: E731
    L = ["## 3 クラス\n", "| 条件 | seed | 台 | 状態 | 最良 | epoch 最良／回した | 最後 | 3 点の平均 | 左手 | 右手 | 両手 | 差（最良） | 差（最後） | 差（3 点） | 差（同じ epoch 数まで） | 左右だけで採点した最良 | 時間 | GiB |", "|" + "---|" * 18]
    for k, r in old.items():
        c, s, h = k.split()
        L.append(f"| {c.replace('G', 'G-')} | {s} | {h} | {'終わり' if r['done'] else '途中で停止'} | {f(r['best'])} | {r['best_epoch']}／{r['epochs']} | {f(r['last'])} | {f(r['three_point_mean'])} | " + " | ".join(f"{x:.3f}" for x in r["per_class_best"][:3])
                 + f" | {g(r.get('diff'))} | {g(r.get('diff_last'))} | {g(r.get('diff_three'))} | {g(r.get('diff_same_epochs'))} | {f(r['left_right_only_best'])} | {r['hours']:.1f} | {r['peak_alloc_gib']:.1f} |")
    L += ["\n## 2 クラス\n", "| 条件 | 最良 | epoch 最良／回した | 最後 | 3 点の平均 | 重みの平均 | 左手 | 右手 | 差（最良） | 差（最後） | 差（3 点） | 差（重みの平均） | 比 | 時間 | GiB |", "|" + "---|" * 15]
    for k, r in new.items():
        pc = r["weight_average_per_class"]
        L.append(f"| {k.replace('G', 'G-', 1)} | {f(r['best'])} | {r['best_epoch']}／{r['epochs']} | {f(r['last'])} | {f(r['three_point_mean'])} | {f(r['weight_average'])} | {pc[0]:.3f} | {pc[1]:.3f} | {g(r.get('diff_best'))} | {g(r.get('diff_last'))} | "
                 f"{g(r.get('diff_three_point_mean'))} | {g(r.get('diff_weight_average'))} | {'—' if 'ratio_weight_average' not in r else format(r['ratio_weight_average'], '+.2f')} | {r['hours']:.1f} | {r['peak_alloc_gib']:.1f} |")
    L += ["\n## 手の塔\n", "| 学習の動画 | 最良 | epoch 最良／回した | 最後 | 3 点の平均 | 自左 | 自右 | 他左 | 他右 | 時間 | GiB |", "|" + "---|" * 11]
    for k, r in hand.items():
        pc = r["per_class_best"]
        L.append(f"| {k} | {f(r['best'])} | {r['best_epoch']}／{r['epochs']} | {f(r['last'])} | {f(r['three_point_mean'])} | " + " | ".join(f"{x:.3f}" for x in pc) + f" | {r['hours']:.1f} | {r['peak_alloc_gib']:.1f} |")
    L += ["\n## 見えている術具すべての事前学習（1 クラス。把持の値とは比べない）\n", f"- 最良 {f(pre['best'])} @ {pre['best_epoch']}／{pre['epochs']}、最後 {f(pre['last'])}、{pre['hours']:.1f} 時間、{pre['peak_alloc_gib']:.1f} GiB"]
    L += ["\n## 2 クラスの base の seed 間\n", *[f"- {k}: 平均 {f(v['mean'])}、pstd {f(v['pstd'])}、sstd {f(v['sstd'])}（{v['n']} つ）" for k, v in seeds.items()]]
    L += ["\n## c\n", *[f"- {k}: 記録 {v['written_at']}、最初の学習 {v['first_start']}、{'前' if v['before'] else '後'}（{v['runs']} 本）" for k, v in before.items()]]
    L += ["\n## i\n", *[f"- {t} {k}: {len(v)} {v}" for t, dd in (("3 クラス", d_old), ("2 クラス", d_new)) for k, v in dd.items()], f"- 対照（2 点を変えた写し）: {len(ctl)} {ctl}"]
    L += ["\n## k\n", *[f"- {k}: {v['frames']} 枚、動画 {len(v['videos'])}、共通 {v['common_with_val_test']}、04 を足すと {v['control_with_04']}" for k, v in fr.items()]]
    L += ["\n## l\n", *[f"- {k}: {v}" for k, v in state.items()], f"- 数: {n}、和 {sum(n.values())}、全部 {len(want)}"]
    (C.REC / "final_tables.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
