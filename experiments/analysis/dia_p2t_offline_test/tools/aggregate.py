"""集計と REPORT.md（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task E）。値は記録から道具で書き、手で写さない。

読むもの: plan.json、selection.json、scores/{val,test}/*.json、w.json、order_check.json、plan_diff.json、
          extend_decision.json と extend_prefix_check.json（契約の修正 2026-12-09。在れば延ばした腕は延長の run を主にする）
書くもの: aggregate.json、REPORT.md（--type P1 --w-from empty で対の契約の P1 も同じ様式で出せる。表の様式はこのファイルが定める）

読み方の規則（SPEC 6 節。結果の前に書いた）:
- 差は三つ（予測 − 塔単独、予測 − 空、予測 − 入れ替え）。seed の平均の差で、test の値で読む。val も並べる
- 「改善した」: 予測 − 塔単独 > w。|差| ≤ w は「判定できない」（中）。差 < −w は「外（負）」
- 「フレームに対応した推論結果が効いた」: 予測 − 空 > w かつ 予測 − 入れ替え > w
- w は w.json の test の値（w の腕だけ）
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

ARM_JA = {"plain": "検出塔単独", "empty": "空", "pred_noCF": "予測（交差適合なし）", "pred_CF": "予測（交差適合あり）",
          "shuffle": "入れ替え"}
KEYS = [("AP", "overall mAP"), ("AP50", "AP50"), ("target_AP", "signature class の AP"), ("control_AP", "陰性対照群の AP")]


def f4(x):
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.4f}"


def sgn(x):
    return "—" if x is None else f"{x:+.4f}"


def load_scores(dest: Path, split: str) -> dict:
    return {p.stem: C.read_json(p) for p in sorted((dest / "scores" / split).glob("*.json"))}


def arm_stats(scores: dict, typ: str, arm: str, key: str, name=None) -> dict:
    """name(typ, arm, seed) が run の名前を返す。既定は主の run（C.primary_name。延長の判定が無ければ 4 epoch の run）。"""
    name = name or C.primary_name
    vals = {s: scores[n]["metrics"][key] for s in C.SEEDS if (n := name(typ, arm, s)) in scores
            and scores[n]["metrics"].get(key) is not None}
    v = list(vals.values())
    return {"by_seed": vals, "n": len(v), "mean": float(np.mean(v)) if v else None,
            "sd": float(np.std(v, ddof=1)) if len(v) > 1 else None}


def reading(d, w):
    if d is None or w is None:
        return "UNKNOWN"
    if abs(d) <= w:
        return "中"
    return "外（正）" if d > 0 else "外（負）"


def build(dest: Path, typ: str, w_from: str) -> dict:
    plan = C.read_json(dest / "plan.json") if (dest / "plan.json").exists() else {"runs": [], "omitted": []}
    sel = C.read_json(dest / "selection.json")["runs"] if (dest / "selection.json").exists() else {}
    wrec = C.read_json(dest / "w.json") if (dest / "w.json").exists() else None
    sc = {sp: load_scores(dest, sp) for sp in ("val", "test")}
    arms = [a for a in C.ARMS if any(r["arm"] == a for r in plan["runs"])]
    agg = {"type": typ, "w_from": w_from, "arms": arms, "splits": {}}
    for sp in ("val", "test"):
        plain = sc[sp].get("plain", {}).get("metrics")
        S = {"plain": {k: (plain[k] if plain else None) for k, _ in KEYS}, "arms": {}}
        for a in arms:
            S["arms"][a] = {k: arm_stats(sc[sp], typ, a, k, lambda t, x, s: C.primary_name(t, x, s, dest)) for k, _ in KEYS}
        diffs = {}
        def m(arm, k="AP", S=S):
            return S["arms"][arm][k]["mean"] if arm in S["arms"] else None
        for p in [a for a in arms if a.startswith("pred")]:
            pm = m(p)
            diffs[p] = {"vs_plain": None if pm is None or S["plain"]["AP"] is None else pm - S["plain"]["AP"],
                        "vs_empty": None if pm is None or m("empty") is None else pm - m("empty"),
                        "vs_shuffle": None if pm is None or m("shuffle") is None else pm - m("shuffle"),
                        "target_vs_plain": None if m(p, "target_AP") is None or S["plain"]["target_AP"] is None
                        else m(p, "target_AP") - S["plain"]["target_AP"]}
        S["diffs"] = diffs
        # 全構成でまとめた w（構成ごとの seed 間の分散を平均して平方根）
        var = {a: float(np.var(list(S["arms"][a]["AP"]["by_seed"].values()), ddof=1))
               for a in arms if S["arms"][a]["AP"]["n"] > 1}
        S["w_pooled_all_configs"] = {"w": math.sqrt(float(np.mean(list(var.values())))) if var else None,
                                     "n_configs": len(var), "var_by_config": var}
        agg["splits"][sp] = S
    w = wrec["test"]["w"] if wrec else None
    agg["w_record"] = wrec
    agg["readings"] = {}
    for p, d in agg["splits"]["test"]["diffs"].items():
        r = {k: reading(d[k], w) for k in ("vs_plain", "vs_empty", "vs_shuffle")}
        r["improved"] = r["vs_plain"] == "外（正）"
        r["frame_specific"] = r["vs_empty"] == "外（正）" and r["vs_shuffle"] == "外（正）"
        agg["readings"][p] = r
    agg["selection"] = {n: {"epoch": v["epoch"], "chosen_is_init": v["chosen_is_init"],
                            "candidates": v["candidates"], "frozen_unchanged": v["frozen_unchanged"]} for n, v in sel.items()}
    prim = {C.primary_name(typ, x, s, dest) for x in arms for s in C.SEEDS}
    agg["n_primary"] = len([n for n in sel if n in prim])
    agg["n_init_chosen"] = sum(v["chosen_is_init"] for n, v in sel.items() if n in prim)
    agg["omitted"] = plan.get("omitted", [])
    agg["extension"] = extension(dest, typ, sel, sc)
    for f in ("order_check.json", "plan_diff.json"):
        agg[f.split(".")[0]] = C.read_json(dest / f) if (dest / f).exists() else None
    agg["secondary"] = {sp: {n: secondary_row(v["metrics"]) for n, v in sc[sp].items()} for sp in ("val", "test")}
    return agg


def extension(dest: Path, typ: str, sel: dict, sc: dict) -> dict | None:
    """契約の修正（2026-12-09）の報告: 延ばしたか、選んだ epoch、印、4 epoch 時点の val と延長後の val、4 epoch の test の値。"""
    p = dest / "extend_decision.json"
    if not p.exists():
        return None
    d = C.read_json(p)["types"].get(typ)
    if d is None:
        return None
    pre = C.read_json(dest / "extend_prefix_check.json") if (dest / "extend_prefix_check.json").exists() else None
    rows = []
    for a in C.ARMS:
        for s in C.SEEDS:
            n4, nm = C.run_name(typ, a, s), C.primary_name(typ, a, s, dest)
            r4, rm = sel.get(n4), sel.get(nm)
            t4 = sc["test"].get(n4)
            rows.append({"arm": a, "seed": s, "run_4ep": n4, "run_primary": nm, "extended": nm != n4,
                         "epoch_4ep": r4 and r4["epoch"], "val_4ep": r4 and r4["mAP"],
                         "trigger_4ep": r4 and r4.get("trigger"),
                         "epoch_primary": rm and rm["epoch"], "val_primary": rm and rm["mAP"],
                         "mark_primary": (rm and rm.get("trigger")) if nm != n4 else None,
                         "test_4ep": t4 and t4["metrics"]["AP"], "test_4ep_started_at": t4 and t4["started_at"],
                         "test_4ep_order_override": bool(t4 and t4.get("order_override")),
                         "prefix_equal": (pre["rows"].get(nm, {}).get("ok") if pre and nm != n4 else None)})
    return {"decision": {k: v for k, v in d.items() if k != "runs"}, "rows": rows,
            "prefix_check": pre and {k: v for k, v in pre.items() if k != "rows"},
            "companions": {n: pre["rows"][n] for n in pre["rows"] if n.endswith("_dup")} if pre else {},
            "prefix_rows": pre["rows"] if pre else {},
            "test_4ep_mean": {a: arm_stats(sc["test"], typ, a, "AP", C.run_name) for a in C.ARMS}}


def secondary_row(m: dict) -> dict:
    return {"AP": m["AP"], "AP50": m["AP50"], "target_AP": m["target_AP"], "control_AP": m["control_AP"],
            "target_missing": m["target_missing"], "control_missing": m["control_missing"],
            "confusion_r1": m["confusion_gt_side"]["r1"]["count"], "confusion_r1_per_frame": m["confusion_gt_side"]["r1"]["per_frame"],
            "confusion_r2": m["confusion_gt_side"]["r2"]["count"], "confusion_r2_per_frame": m["confusion_gt_side"]["r2"]["per_frame"],
            "phase_mismatch": m["phase_mismatch"]["count"], "phase_mismatch_per_frame": m["phase_mismatch"]["per_frame"],
            "n_frames": m["n_frames"], "per_video_AP": m["per_video_AP"], "per_class_ap": m["per_class_ap"]}


def predictions(agg: dict, typ: str) -> list[dict]:
    """SPEC 5 節（起票者の予測。測る前に書いた）の当たり外れ。"""
    out = []
    t, v = agg["splits"]["test"], agg["splits"]["val"]

    def eq_plain(S):
        e = S["arms"].get("empty", {}).get("AP")
        if not e or not e["by_seed"] or S["plain"]["AP"] is None:
            return None, None
        diffs = [x - S["plain"]["AP"] for x in e["by_seed"].values()]
        return max(abs(d) for d in diffs), all(round(x, 4) == round(S["plain"]["AP"], 4) for x in e["by_seed"].values())
    dv, okv = eq_plain(v)
    dt_, okt = eq_plain(t)
    out.append({"n": 1, "text": f"{typ} の空の腕は val でも test でも検出塔単独と同じ値",
                "measured": f"val の最大の差 {dv}、test の最大の差 {dt_}（seed ごと）",
                "rule": "全ての seed で小数第四位までの丸めが塔単独と同じ",
                "hit": None if okv is None or okt is None else (okv and okt)})
    d = t["diffs"].get("pred_noCF", {})
    out.append({"n": 2, "text": "予測（交差適合なし）と塔単独の差は test で正", "measured": sgn(d.get("vs_plain")),
                "rule": "seed の平均の差 > 0", "hit": None if d.get("vs_plain") is None else d["vs_plain"] > 0})
    out.append({"n": 3, "text": "予測（交差適合なし）と入れ替えの差は test で正", "measured": sgn(d.get("vs_shuffle")),
                "rule": "seed の平均の差 > 0", "hit": None if d.get("vs_shuffle") is None else d["vs_shuffle"] > 0})
    a, b = t["arms"].get("pred_CF", {}).get("AP", {}).get("mean"), t["arms"].get("pred_noCF", {}).get("AP", {}).get("mean")
    out.append({"n": 4, "text": "予測（交差適合あり）の test の値は予測（交差適合なし）より低い",
                "measured": f"あり {f4(a)}、なし {f4(b)}", "rule": "seed の平均で あり < なし",
                "hit": None if a is None or b is None else a < b})
    rows = []
    for p in ("pred_noCF", "pred_CF"):
        dd = t["diffs"].get(p)
        if dd and dd["target_vs_plain"] is not None and dd["vs_plain"] is not None:
            rows.append((p, dd["target_vs_plain"], dd["vs_plain"]))
    out.append({"n": 5, "text": "予測の腕の signature class の AP の塔単独との差は、overall mAP の差より大きい",
                "measured": "; ".join(f"{ARM_JA[p]} signature {sgn(x)}、overall {sgn(y)}" for p, x, y in rows) or "UNKNOWN",
                "rule": "予測の二つの腕のそれぞれで signature の差 > overall の差（両方で成り立てば当たり）",
                "hit": None if len(rows) < 1 else all(x > y for _, x, y in rows)})
    return out


def report(agg: dict, typ: str) -> str:
    L = []
    w = L.append
    wr = agg["w_record"] or {}
    W = wr.get("test", {}).get("w")
    w(f"# REPORT — {C.TASK_ID}（{typ}、W1、Fold A）\n")
    w("値は記録（scores/、selection.json、w.json）から tools/aggregate.py が書いた。手で写していない。\n")
    w("## 1. 揺れの幅 w\n")
    w("| 側 | 腕 | seed ごとの overall mAP | w（標本 SD） |\n|---|---|---|---|")
    for sp in ("test", "val"):
        r = wr.get(sp)
        if r:
            w(f"| {sp} | {ARM_JA[wr['w_from_arm']]} | " + " / ".join(f"{s}: {f4(v)}" for s, v in r["values_by_seed"].items())
              + f" | {f4(r['w'])} |")
    for sp in ("test", "val"):
        p = agg["splits"][sp]["w_pooled_all_configs"]
        w(f"| {sp} | 全構成でまとめた（{p['n_configs']} 構成） | — | {f4(p['w'])} |")
    w("\n読み方の規則（6 節）は test の w（w の腕だけ）を使う。w は seed の揺れだけを含み、動画の違いを含まない。言えるのは Fold A の "
      "test の三本（04・05・07）についてまで。構成が一つで seed が三つなので w の推定は粗い。\n")
    for sp in ("test", "val"):
        S = agg["splits"][sp]
        w(f"## {'2' if sp == 'test' else '3'}. {sp} の値（seed ごと、平均、SD）\n")
        w("| 腕 | 指標 | 42 | 123 | 456 | 平均 | SD |\n|---|---|---|---|---|---|---|")
        for k, kj in KEYS:
            w(f"| {ARM_JA['plain']} | {kj} | — | — | — | {f4(S['plain'][k])} | — |")
        for a in agg["arms"]:
            for k, kj in KEYS:
                st = S["arms"][a][k]
                w(f"| {ARM_JA[a]} | {kj} | " + " | ".join(f4(st["by_seed"].get(s)) for s in C.SEEDS)
                  + f" | {f4(st['mean'])} | {f4(st['sd'])} |")
        w("")
        w("| 予測の腕 | 予測 − 塔単独 | 予測 − 空 | 予測 − 入れ替え | signature の 予測 − 塔単独 |\n|---|---|---|---|---|")
        for p, d in S["diffs"].items():
            rd = agg["readings"].get(p, {}) if sp == "test" else {}
            tag = {k: (f"（{rd[k]}）" if rd else "") for k in ("vs_plain", "vs_empty", "vs_shuffle")}
            w(f"| {ARM_JA[p]} | {sgn(d['vs_plain'])}{tag['vs_plain']} | {sgn(d['vs_empty'])}{tag['vs_empty']} | "
              f"{sgn(d['vs_shuffle'])}{tag['vs_shuffle']} | {sgn(d['target_vs_plain'])} |")
        if sp == "test":
            w(f"\n括弧は test の w = {f4(W)} に対する読み。入れ替えは交差適合なしの信号から作られているので、交差適合ありの "
              "予測 − 入れ替え には train の信号の作り方の違いも入る。")
            for p, r in agg["readings"].items():
                w(f"- {ARM_JA[p]}: 改善した = {r['improved']}、フレームに対応した推論結果が効いた = {r['frame_specific']}")
        else:
            w("\n腕と塔単独の val の差は、val で選んだ分を含む。効果の根拠にしない。")
        w("")
    w("## 4. 副指標（判定に使わない）\n")
    for sp in ("test", "val"):
        w(f"### {sp}\n")
        w("| 名前 | AP | AP50 | signature | 陰性対照 | 取り違え 読み1（/フレーム） | 読み2（/フレーム） | 工程に合わない検出（/フレーム） | 動画ごとの AP |")
        w("|---|---|---|---|---|---|---|---|---|")
        for n, r in agg["secondary"][sp].items():
            w(f"| {n} | {f4(r['AP'])} | {f4(r['AP50'])} | {f4(r['target_AP'])} | {f4(r['control_AP'])} | "
              f"{r['confusion_r1']}（{r['confusion_r1_per_frame']:.4f}） | {r['confusion_r2']}（{r['confusion_r2_per_frame']:.4f}） | "
              f"{r['phase_mismatch']}（{r['phase_mismatch_per_frame']:.4f}） | "
              + " / ".join(f"{v}: {f4(x)}" for v, x in r["per_video_AP"].items()) + " |")
        miss = {n: (r["target_missing"], r["control_missing"]) for n, r in agg["secondary"][sp].items()
                if r["target_missing"] or r["control_missing"]}
        w(f"\n群から除いたクラス（評価集合に現れない）: {miss or 'なし'}\n")
        names = sorted({c for r in agg["secondary"][sp].values() for c in r["per_class_ap"]})
        w("| 名前 | " + " | ".join(names) + " |\n|---|" + "---|" * len(names))
        for n, r in agg["secondary"][sp].items():
            w(f"| {n} | " + " | ".join(f4(r["per_class_ap"].get(c)) for c in names) + " |")
        w("")
    w("## 5. epoch の選定\n")
    w(f"主の run のうち学習前が選ばれた run: {agg['n_init_chosen']} / {agg['n_primary']}"
      f"（下の表は選定の記録の全 run {len(agg['selection'])} 本。延長で置き換わった 4 epoch の run と相方を含む）\n")
    last = max((x["epoch"] for s in agg["selection"].values() for x in s["candidates"]), default=3)
    w("| run | 選んだ epoch | 学習前 | " + " | ".join(f"ep{e}" for e in range(0, last + 1)) + " | 凍結部の前後一致 |\n|---|---|---|"
      + "---|" * (last + 2))
    for n, s in agg["selection"].items():
        c = {x["epoch"]: x["mAP"] for x in s["candidates"]}
        w(f"| {n} | {s['epoch']} | " + " | ".join(f4(c.get(e)) for e in range(-1, last + 1)) + f" | {s['frozen_unchanged']} |")
    ext = agg.get("extension")
    if ext:
        dd = ext["decision"]
        w("\n### 5.1 学習の長さの延長（契約の修正 2026-12-09）\n")
        w(f"- {typ}: 延ばした = {dd['extend']}、長さ {dd['epochs']} epoch、延ばした腕 {dd['arms_extended']}、"
          f"延ばさない腕 {list(dd['arms_not_extended'])}、引き金に当たった 4 epoch の run {dd['triggered_runs']}"
          f"（判定した run {dd['n_runs_judged']} 本）")
        pc = ext.get("prefix_check")
        w(f"- 延長の run は最初から回した。最初の 4 epoch（学習前を含む）の val が元の 4 epoch の run と一致: "
          f"{pc['all_equal'] if pc else 'UNKNOWN'}（{pc['n'] if pc else 0} 本、相方を含む。浮動小数の完全一致で判定）")
        if pc and not pc["all_equal"]:
            for n, r in ext["prefix_rows"].items():
                if not r["ok"]:
                    w(f"  - {n}: 基準 {r['reference']}、最大の差 {r['max_abs_diff']:.2e}、小数第四位までの丸めで一致 = {r['equal_rounded']}")
        for n, r in ext["companions"].items():
            w(f"- 相方 {n}（並べ方を一枚に二本に揃えるため。結果に使わない）: 元と全 epoch の val が一致 = {r['ok']}")
        w("\n| 腕 | seed | 延ばした | 4 epoch で選んだ epoch | 4 epoch の val | 4 epoch の引き金 | 主の選んだ epoch | 主の val | "
          "8 epoch でも引き金（印） | 最初の 4 epoch が一致 |\n|---|---|---|---|---|---|---|---|---|---|")
        for r in ext["rows"]:
            w(f"| {ARM_JA[r['arm']]} | {r['seed']} | {r['extended']} | {r['epoch_4ep']} | {f4(r['val_4ep'])} | {r['trigger_4ep']} | "
              f"{r['epoch_primary']} | {f4(r['val_primary'])} | {r['mark_primary'] if r['extended'] else '—'} | "
              f"{r['prefix_equal'] if r['extended'] else '—'} |")
        w("\n4 epoch の test の値（延ばした腕は修正の前に採点した値。主ではない。採点の開始の時刻と、順序の規則を外した印）:\n")
        w("| 腕 | seed | 4 epoch の test overall mAP | 採点の開始 | 順序を外した |\n|---|---|---|---|---|")
        for r in ext["rows"]:
            if r["test_4ep"] is not None and r["extended"]:
                w(f"| {ARM_JA[r['arm']]} | {r['seed']} | {f4(r['test_4ep'])} | {r['test_4ep_started_at']} | {r['test_4ep_order_override']} |")
    w("\n## 6. 予測の当たり外れ（SPEC 5 節）\n")
    w("| # | 予測 | 実測 | 規則 | 当たり |\n|---|---|---|---|---|")
    for p in predictions(agg, typ):
        hit = "UNKNOWN" if p["hit"] is None else ("当たり" if p["hit"] else "外れ")
        w(f"| {p['n']} | {p['text']} | {p['measured']} | {p['rule']} | {hit} |")
    w("\n## 7. 省いた組と未測定\n")
    w(f"- 省いた組: {agg['omitted'] or 'なし'}")
    pdiff = agg.get("plan_diff") or {}
    w(f"- 計画と完了の差: {pdiff.get('planned_not_completed', 'UNKNOWN')}")
    w("- val に一度も入らない動画は Fold A の test に無いので、その副次の集計は作れない（規約 folds の「val と test の重なり」）")
    w("\n## 8. 表の様式\n")
    w("この REPORT の表は tools/aggregate.py の report() が定める。対の契約は `aggregate.py --type P1 --w-from empty` で同じ様式を出す。")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--type", default="P2L")
    ap.add_argument("--w-from", default="shuffle", choices=("shuffle", "empty"))
    ap.add_argument("--dest", default=str(C.DEST))
    a = ap.parse_args()
    dest = Path(a.dest)
    agg = build(dest, a.type, a.w_from)
    C.write_json(dest / "aggregate.json", {**agg, "predictions": predictions(agg, a.type)})
    (dest / "REPORT.md").write_text(report(agg, a.type))
    print("written", dest / "REPORT.md")


if __name__ == "__main__":
    main()
