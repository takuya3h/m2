"""Task D: 集計（SPEC §7、完了判定 g〔学習後〕・h・i・j）。本体の .venv。記録から道具で作る（手で写さない）。

    aggregate.py --out $OUT/aggregate.json --report $OUT/REPORT.md

- 値は各 run の val の確率（群 1 は val_probs_best.npz = 4 epoch 目、群 2〜4 は val_probs_ep<E>.npz）から測り直し、
  記録（metrics_ep<E>.json、群 1 は metrics.json と per_class_ap.json）と全桁で一致することを確かめてから使う
- 6 工程 = val の正解に現れる 7 工程の工程別 Jaccard の平均から dressing を除いたもの。±0.015 の中の差は「読めない」
- 群 3 は元の契約（T-2026-11-21-grasp-hand-graph-t2p-match の SPEC §5.3）と同じ読み方: A0（空）は s1（N10L1）の値を 4 設定に使い、
  辺の無い腕（D・DG・DH）は L=1 の値を L=2 の設定に使う
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import oa_common as A
import yaml
from stage2pilot import common as C

from egosurgery.metrics.phase import PhaseEvaluator

BAND = 0.015
DRESSING = "dressing"
KEYS = ("six", "acc", "seven")
PLAN = A.O / "plan"


def val_labels():
    return {v: y for v, _, y in C.phase_sequences(C.fold_a()["val"])}


def from_probs(path, ys, names, present):
    with np.load(path) as d:
        probs = {k: d[k] for k in d.files}
    assert set(probs) == set(ys), (path, sorted(probs))
    ev = PhaseEvaluator(num_classes=len(names), class_names=names)
    for v in C.fold_a()["val"]:
        ev.update(probs[v].argmax(1), ys[v], video_id=v)
    r = ev.compute()
    pc = r["phase_per_class_jaccard"]
    return {"six": float(np.mean([pc[n] for n in present if n != DRESSING])), "acc": r["phase_accuracy"],
            "seven": r["phase_jaccard"], "per_class": {n: pc[n] for n in present}}


def recorded(run_dir, epoch):
    return A.orig_metrics(run_dir, epoch)


def probs_path(run_dir, g, epoch):
    d = Path(run_dir) / "predictions"
    return d / ("val_probs_best.npz" if g == "1" else f"val_probs_ep{epoch}.npz")


def epochs_of(g):
    return [4] if g == "1" else [4, 8, 12, 16]


def measure(run_dir, g, epoch, ys, names, present):
    v = from_probs(probs_path(run_dir, g, epoch), ys, names, present)
    rec = recorded(run_dir, epoch)
    match = {"seven": rec["phase_jaccard"] == v["seven"], "acc": rec["phase_accuracy"] == v["acc"],
             "per_class": all(rec["phase_per_class_jaccard"][n] == v["per_class"][n] for n in present)}
    shifted = rec["phase_jaccard"] + 1e-6
    return v, match, shifted == v["seven"]


def setting(k):
    return None if k["N"] is None else f"N{k['N']}L{k['L']}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", required=True)
    a = ap.parse_args()
    names, ys = C.phase_names(), val_labels()
    allg = np.concatenate([ys[v] for v in sorted(ys)])
    present = [names[c] for c in range(len(names)) if (allg == c).any()]
    sets = A.collect()
    plan = json.loads((PLAN / "plan.json").read_text())
    runs = [json.loads(ln) for ln in (PLAN / "runs.jsonl").read_text().splitlines() if ln.strip()]
    done = {r["orig"]: r for r in runs if r["rc"] == 0 and r["new"] and (A.PHASE1 / r["new"] / "metrics.json").exists()}
    # h: 計画と完了の集合の差
    h = {}
    for g in sorted(A.GROUPS):
        planned = set(plan["groups"].get(g, []))
        completed = planned & set(done)
        h[g] = {"planned": len(planned), "completed": len(completed), "missing": sorted(planned - completed),
                "omitted_unmeasured": plan["omitted"].get(g, []),
                "positive_nonexistent_name_matches": len({"__no_such_run__"} & set(done)),
                "positive_one_removed_diff": len(planned - (completed - {sorted(completed)[0]})) if completed else None}
    to42 = json.loads((A.OUT / "b_head.json").read_text())["c"]["to42_alone"]
    to42_v = {"six": float(np.mean([to42["per_class"][n] for n in present if n != DRESSING])), "acc": to42["phase_accuracy"],
              "seven": to42["phase_jaccard"]}
    # 各腕の値（本契約と元）
    rows, recheck, shift_detect, g_post, videos = {}, [], [], {}, set()
    index = {}
    for g, rs in sets.items():
        for r in rs:
            if r["exp_id"] not in done:
                continue
            new_dir = A.PHASE1 / done[r["exp_id"]]["new"]
            k = A.arm_key(r["argv"])
            ncfg = yaml.safe_load((new_dir / "config.yaml").read_text())
            ocfg = yaml.safe_load((Path(r["dir"]) / "config.yaml").read_text())
            g_post[r["exp_id"]] = all([f["sha256"] for f in ncfg[p]] == [f["sha256"] for f in ocfg[p]]
                                      for p in ("signals_train", "signals_val"))
            videos |= set(ncfg["videos"]["train"]) | set(ncfg["videos"]["val"])
            for e in epochs_of(g):
                nv, nm, ns = measure(new_dir, g, e, ys, names, present)
                ov, om, os_ = measure(r["dir"], g, e, ys, names, present)
                recheck += [all(nm.values()), all(om.values())]
                shift_detect += [not ns, not os_]
                key = (g, k["type"], k["arm"], setting(k), k["inst_variant"], k["scope"], e)
                rows[key] = {"orig": r["exp_id"], "new": new_dir.name, "new_v": nv, "orig_v": ov,
                             "d": {m: nv[m] - ov[m] for m in KEYS},
                             "d_per_class": {n: nv["per_class"][n] - ov["per_class"][n] for n in present}}
                index[key] = rows[key]

    def val(src, g, t, arm, s, iv, w, e):
        key = (g, t, arm, s, iv, w, e)
        if key not in index and g == "3" and s is not None:
            if arm == "empty":
                key = (g, t, arm, "N10L1", iv, w, e)
            elif arm.split("-")[0] in ("D", "DG", "DH") and not arm.startswith("DGH"):
                key = (g, t, arm, s[:-1] + "1", iv, w, e)
        r = index.get(key)
        return None if r is None else r[src + "_v"]

    def diff(g, t, a1, a2, s, iv, w, e, label):
        out = {"group": g, "type": t, "setting": s, "inst_variant": iv, "scope": w, "epoch": e, "label": label}
        for src in ("new", "orig"):
            v1, v2 = val(src, g, t, a1, s, iv, w, e), val(src, g, t, a2, s, iv, w, e)
            if v1 is None or v2 is None:
                out[src] = None
                continue
            out[src] = {m: v1[m] - v2[m] for m in KEYS} | {"per_class": {n: v1["per_class"][n] - v2["per_class"][n]
                                                                       for n in present}}
        return out

    main_diffs = []
    W = ("W1", "W2", "W3")
    for e in epochs_of("1"):
        for a1, a2 in (("pred_noCF", "shuffle"), ("pred_noCF", "empty"), ("gt", "empty")):
            main_diffs.append(diff("1", "GA", a1, a2, None, None, "W1", e, f"{a1} − {a2}"))
    for t in ("D1-L2", "D2", "D3-L2"):
        for w in W:
            for e in epochs_of("2"):
                for x in ("ko", "otsu", "hei"):
                    main_diffs.append(diff("2", t, f"vlm_{x}", f"vlm_{x}_shuf", None, None, w, e, f"vlm_{x} − vlm_{x}_shuf"))
                    main_diffs.append(diff("2", t, f"vlm_{x}", "empty", None, None, w, e, f"vlm_{x} − empty"))
    for w in W:
        for s in ("N10L1", "N10L2", "N30L1", "N30L2"):
            for e in epochs_of("3"):
                for c in ("D", "DG", "DH", "DGH", "DGH-U"):
                    main_diffs.append(diff("3", "GR", f"{c}-noCF", f"{c}-S", s, None, w, e, f"{c}-noCF − {c}-S"))
                main_diffs.append(diff("3", "GR", "DG-noCF", "D-noCF", s, None, w, e, "DG-noCF − D-noCF"))
                main_diffs.append(diff("3", "GR", "DGH-noCF", "empty", s, None, w, e, "DGH-noCF − A0"))
                main_diffs.append(diff("3", "GR", "DGH-GT", "empty", s, None, w, e, "DGH-GT − A0"))
    for t in ("D1-L1", "D1-L2", "D2", "D3-L2"):
        iv = "uq" if t == "D3-L2" else None
        for w in W:
            for e in epochs_of("4"):
                main_diffs.append(diff("4", t, "pred_noCF", "shuffle", None, iv, w, e, "pred_noCF − shuffle"))
                main_diffs.append(diff("4", t, "pred_noCF", "empty", None, iv, w, e, "pred_noCF − empty"))
    w1_minus_to42 = [{"key": list(k), "new": r["new"], **{m: r["new_v"][m] - to42_v[m] for m in KEYS}}
                     for k, r in rows.items() if k[5] == "W1"]
    # 指標がちょうど同じになった差の数（群・W・epoch ごと、主な差）
    ties = {}
    for d in main_diffs:
        for src in ("new", "orig"):
            if d[src] is None:
                continue
            tk = f"g{d['group']}:{d['scope']}:ep{d['epoch']}:{src}"
            ties.setdefault(tk, {"n": 0, **{m: 0 for m in KEYS}})
            ties[tk]["n"] += 1
            for m in KEYS:
                ties[tk][m] += int(d[src][m] == 0.0)
    # 予測（§7.1）
    p1 = [d for d in main_diffs if d["group"] == "4" and d["epoch"] == 4 and d["label"] == "pred_noCF − shuffle"]
    p1_n = sum(d["new"]["six"] < d["orig"]["six"] for d in p1 if d["new"] and d["orig"])
    p2 = [d for d in main_diffs if d["group"] == "2" and d["epoch"] == 4 and "_shuf" in d["label"]]
    p2m = [d for d in p2 if d["new"]]
    p3 = [d for d in main_diffs if d["group"] == "3" and d["epoch"] == 4 and d["label"].endswith("-S")
          and not (d["label"].split("-noCF")[0] in ("D", "DG", "DH") and d["setting"].endswith("L2"))]
    p3_new = sum(abs(d["new"]["six"]) > BAND for d in p3 if d["new"])
    p3_orig = sum(abs(d["orig"]["six"]) > BAND for d in p3 if d["orig"])
    p4 = [d for d in main_diffs if d["group"] == "1" and d["label"] == "pred_noCF − shuffle"]
    preds = {
        "1": {"text": "群 4 の 4 epoch 目の 6 工程の 予測-noCF − 入れ替え は、型 × W の 12 組のうち 8 組以上で元より小さい",
              "n_pairs": len(p1), "n_smaller": p1_n, "hit": p1_n >= 8 if len(p1) == 12 else None},
        "2": {"text": "群 2 の 4 epoch 目の 6 工程の 予測-x − 入替-x は 27 組すべてで ±0.015 の中",
              "n_planned": len(p2), "n_measured": len(p2m), "n_inside": sum(abs(d["new"]["six"]) <= BAND for d in p2m),
              "hit_on_measured": all(abs(d["new"]["six"]) <= BAND for d in p2m) if p2m else None,
              "hit": None if len(p2m) < 27 else all(abs(d["new"]["six"]) <= BAND for d in p2m)},
        "3": {"text": "群 3 の 4 epoch 目の 6 工程の c-noCF − c-S が ±0.015 の外になる組の数は、元の同じ数以下",
              "n_pairs": len(p3), "n_outside_new": p3_new, "n_outside_orig": p3_orig, "hit": p3_new <= p3_orig},
        "4": {"text": "群 1 の 6 工程の 予測-noCF − 入れ替え の絶対値は 0.005 未満",
              "value": p4[0]["new"]["six"] if p4 and p4[0]["new"] else None,
              "hit": (abs(p4[0]["new"]["six"]) < 0.005) if p4 and p4[0]["new"] else None},
    }
    j = {"videos": sorted(videos), "test_common": sorted(videos & A.TEST_VIDEOS),
         "positive_with_04": len((videos | {"04"}) & A.TEST_VIDEOS)}
    out = {"task_id": A.TASK_ID, "present_phases": present, "band": BAND, "to42_alone": to42_v,
           "h": h, "i_recompute_equals_record": all(recheck), "i_n_checked": len(recheck),
           "i_positive_shift_detected": all(shift_detect), "g_post_all_equal": all(g_post.values()), "g_post_n": len(g_post),
           "j": j, "ties": ties, "predictions": preds,
           "rows": [{"key": list(k), **v} for k, v in rows.items()], "main_diffs": main_diffs, "w1_minus_to42": w1_minus_to42}
    A.write_json(a.out, out)
    Path(a.report).write_text(report(out, present))
    print(json.dumps({"h": {g: (v["planned"], v["completed"], len(v["missing"]), len(v["omitted_unmeasured"])) for g, v in h.items()},
                      "i": (out["i_recompute_equals_record"], out["i_n_checked"], out["i_positive_shift_detected"]),
                      "g_post": (out["g_post_all_equal"], out["g_post_n"]), "j": j["test_common"],
                      "preds": {k: v["hit"] for k, v in preds.items()}}, ensure_ascii=False))


def f4(x):
    return "—" if x is None else f"{x:+.4f}"


def v4(x):
    return "—" if x is None else f"{x:.4f}"


def report(o, present):
    L = ["# 受け取り手を offline の時間ヘッドに替えた回し直し（非公式 T-2026-12-08-offline-redo-aux-arms-bengio）", "",
         "`tools/aggregate.py` が記録から作った。値は各 run の val の確率から測り直し、記録と全桁で一致することを確かめた"
         f"（{o['i_n_checked']} 件: {o['i_recompute_equals_record']}）。",
         "6 工程 = val の正解に現れる 7 工程（" + "・".join(present) + "）の工程別 Jaccard の平均から dressing を除いたもの。"
         f"差の ±{o['band']} の中は「読めない」（符号で解釈しない）。採否・順位は書かない。", "",
         f"TO42 単独（offline の受け取り手、W1 の基準）: 6 工程 {v4(o['to42_alone']['six'])}・frame acc {v4(o['to42_alone']['acc'])}・"
         f"7 工程 {v4(o['to42_alone']['seven'])}", "",
         "## 1. 群ごとの完了", "", "| 群 | 計画 | 完了 | 差 | 未測定（省いた run） |", "|---|---|---|---|---|"]
    for g, v in o["h"].items():
        L.append(f"| {g} {A.GROUPS[g]['name']} | {v['planned']} | {v['completed']} | {len(v['missing'])} | {len(v['omitted_unmeasured'])} |")
    L += ["", "## 2. 元の契約の主な差（本契約 = offline の受け取り手 ／ 元 = 因果の受け取り手）", "",
          "読めるか: 本契約の 6 工程の差が ±0.015 の外なら「外」、中なら「読めない」。— は値が無い（省いた run）。", ""]
    for g in sorted(A.GROUPS):
        ds = [d for d in o["main_diffs"] if d["group"] == g]
        L += [f"### 群 {g} {A.GROUPS[g]['name']}", "",
              "| 差 | 型 | W | 設定 | epoch | 6工程 本契約 | 6工程 元 | acc 本契約 | acc 元 | 7工程 本契約 | 7工程 元 | 6工程 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for d in ds:
            n, r = d["new"] or {}, d["orig"] or {}
            readable = "—" if not n else ("外" if abs(n["six"]) > o["band"] else "読めない")
            L.append(f"| {d['label']} | {d['type']} | {d['scope']} | {d['setting'] or '—'} | {d['epoch']} | {f4(n.get('six'))} | "
                     f"{f4(r.get('six'))} | {f4(n.get('acc'))} | {f4(r.get('acc'))} | {f4(n.get('seven'))} | {f4(r.get('seven'))} | {readable} |")
        L.append("")
    L += ["## 3. 主な差の工程別（本契約 / 元）", "", "| 群 | 差 | 型 | W | 設定 | epoch | " + " | ".join(present) + " |",
          "|---" * (6 + len(present)) + "|"]
    for d in o["main_diffs"]:
        if not d["new"] or not d["orig"]:
            continue
        cells = [f"{d['new']['per_class'][p]:+.4f} / {d['orig']['per_class'][p]:+.4f}" for p in present]
        L.append(f"| {d['group']} | {d['label']} | {d['type']} | {d['scope']} | {d['setting'] or '—'} | {d['epoch']} | " + " | ".join(cells) + " |")
    L += ["", "## 4. 各腕の値（本契約、元、本契約 − 元）", "",
          "| 群 | 型 | 腕 | W | 設定 | epoch | 6工程 本契約 | 6工程 元 | 差 | acc 本契約 | acc 元 | 差 | 7工程 本契約 | 7工程 元 | 差 | 工程別の差（本契約 − 元） |",
          "|---" * 16 + "|"]
    for r in o["rows"]:
        g, t, arm, s, iv, w, e = r["key"]
        n, ov, d = r["new_v"], r["orig_v"], r["d"]
        pcs = " ".join(f"{p[:4]} {r['d_per_class'][p]:+.3f}" for p in present)
        L.append(f"| {g} | {t}{'-' + iv if iv else ''} | {arm} | {w} | {s or '—'} | {e} | {v4(n['six'])} | {v4(ov['six'])} | {f4(d['six'])} | "
                 f"{v4(n['acc'])} | {v4(ov['acc'])} | {f4(d['acc'])} | {v4(n['seven'])} | {v4(ov['seven'])} | {f4(d['seven'])} | {pcs} |")
    L += ["", "## 5. W1 の各腕 − TO42 単独（本契約）", "", "| 群 | 型 | 腕 | 設定 | epoch | 6工程 | acc | 7工程 |", "|---|---|---|---|---|---|---|---|"]
    for r in o["w1_minus_to42"]:
        g, t, arm, s, iv, w, e = r["key"]
        L.append(f"| {g} | {t}{'-' + iv if iv else ''} | {arm} | {s or '—'} | {e} | {f4(r['six'])} | {f4(r['acc'])} | {f4(r['seven'])} |")
    L += ["", "## 6. 指標がちょうど同じになった差の数（主な差、群・W・epoch ごと）", "", "| 群:W:epoch:値 | 差の数 | 6工程 | acc | 7工程 |", "|---|---|---|---|---|"]
    for k, v in sorted(o["ties"].items()):
        L.append(f"| {k} | {v['n']} | {v['six']} | {v['acc']} | {v['seven']} |")
    L += ["", "## 7. 予測の当たり外れ（§7.1、結果を見る前に起票者が書いたもの）", ""]
    for k, v in o["predictions"].items():
        L.append(f"- 予測 {k}: {v['text']} → " + json.dumps({x: y for x, y in v.items() if x != 'text'}, ensure_ascii=False))
    L += ["", "## 8. 照合", "",
          f"- 学習後の信号の要約値が元の run と一致: {o['g_post_all_equal']}（{o['g_post_n']} run）",
          f"- 通した動画: {', '.join(o['j']['videos'])}。test（04・05・07）との共通 {len(o['j']['test_common'])} 件（04 を混ぜると {o['j']['positive_with_04']} 件）",
          f"- 記録を 1e-6 ずらすと測り直しと一致しなくなる: {o['i_positive_shift_detected']}", ""]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
