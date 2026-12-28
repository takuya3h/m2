"""test の採点の記録（本作業の 3 本と 12 月の記録）と val の予測から、表・判定・CSV を作る。GPU は使わない。

    valrefs    12 月の val の予測を採点し直す（置き場の val_ref/ に写したもの。sha256 を 12 月の選定の記録と照合）
    tables     aggregate.json、CSV と、REPORT.md に写す表（置き場の tables.md）を書く
"""
from __future__ import annotations

import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import film_b as F  # noqa: E402

C = F.C
SIG = ("Skewer", "Bipolar Forceps", "Scalpel", "Syringe", "Raspatory")
CTL = ("Gauze", "Mouth Gag", "Suction Cannula", "Tweezers")
COLS = (("sig", "signature class"), ("ctl", "陰性対照群"), ("oth", "そのほか 6 クラス"), ("AP", "overall mAP"), ("AP50", "AP50"))
VALREF = F.STORE / "val_ref"


def mean(v):
    return sum(v) / len(v)


def slim(m: dict) -> dict:
    pc = m["per_class_ap"]
    oth = [c for c in pc if c not in SIG + CTL]
    assert len(pc) == 15 and len(oth) == 6
    bc = m["phase_mismatch"]["by_class"]
    # 評価集合に正解が無いクラス（AP が nan）は、12 月の det_metrics の群と同じく平均から除く
    out = {"missing": [c for c in pc if pc[c] != pc[c]], "sig": mean([pc[c] for c in SIG]), "ctl": mean([pc[c] for c in CTL if pc[c] == pc[c]]), "oth": mean([pc[c] for c in oth if pc[c] == pc[c]]), "AP": m["AP"],
           "AP50": m["AP50"], "sig_wo_skewer": mean([pc[c] for c in SIG if c != "Skewer"]), "per_class": pc, "per_video": m["per_video_AP"],
           "mismatch": {"sig": sum(bc.get(c, 0) for c in SIG), "ctl": sum(bc.get(c, 0) for c in CTL), "oth": sum(bc.get(c, 0) for c in oth),
                        "all": m["phase_mismatch"]["count"]}}
    assert abs(out["sig"] - m["target_AP"]) < 1e-12 and abs(out["ctl"] - m["control_AP"]) < 1e-12
    assert out["mismatch"]["sig"] + out["mismatch"]["ctl"] + out["mismatch"]["oth"] == out["mismatch"]["all"]
    return out


def _val(job):
    import metrics as MT
    key, path = job
    return key, MT.full("val", MT.load_results(path))


def cmd_valrefs():
    sb = F.show(f"{F.BR_B}/p1_w2/selection_final.json")["runs"]
    sa = F.show(f"{F.BR_A}/selection_w2_ep8.json")["runs"]
    jobs, src = [], {}

    def add(key, path, want):
        assert C.sha256(path) == want, (key, path)
        jobs.append((key, str(path)))
        src[key] = {"preds_sha256": want}
    for arm in ("empty", "pred_noCF", "shuffle"):
        lv = "d10" if arm == "empty" else "d30"
        for s in (42, 456):
            r = sb[f"dia_P1W2_{arm}_seed{s}"]
            add(f"{lv}_{arm}_{s}", VALREF / f"{r['run']}_{Path(r['val_preds']).name}", r["val_preds_sha256"])
        r = sa[f"dia_P1_{arm}_seed123_ep8_w2_dlr{lv}"]
        add(f"{lv}_{arm}_123", Path(r["val_preds"]), r["val_preds_sha256"])
    for n, r in C.read_json(F.SEL)["runs"].items():
        add(f"d10_{r['arm']}_{r['seed']}", Path(r["val_preds"]), r["val_preds_sha256"])
    r = sa["dia_P1_shuffle_seed123_ep8_w2_dlrd10"]
    add("d10_shuffle_123", Path(r["val_preds"]), r["val_preds_sha256"])
    with ProcessPoolExecutor(max_workers=10) as ex:
        got = dict(ex.map(_val, jobs))
    base = F.show(f"{F.BR_B}/p1_final/scores/val/plain.json")["metrics"]
    C.write_json(F.DEST / "scores/val.json", {"what": "選んだ epoch の val の予測の採点（参考。epoch を val で選んだ）", "sources": src,
                                              "metrics": {"baseline": base, **got}})
    print("val", {k: round(v["AP"], 7) for k, v in got.items()})


def load_test() -> dict:
    dec = F.december()
    out = {"baseline": F.show(dec["baseline"])}
    for n, r in F.RUNS.items():
        out[f"d10_{r['arm']}_{r['seed']}"] = C.read_json(F.SCORES / f"{n}.json")
    for s, p in dec["d10_empty"].items():
        out[f"d10_empty_{s}"] = F.show(p)
    out["d10_shuffle_123"] = F.show(dec["d10_shuffle_123_same_ckpt_as_empty"])
    for arm, k in (("pred_noCF", "d30_pred"), ("shuffle", "d30_shuffle")):
        for s, p in dec[k].items():
            out[f"d30_{arm}_{s}"] = F.show(p)
    for k, v in out.items():
        assert v["n_images_evaluated"] == 4265, k
        assert k == "baseline" or v.get("ms_deform_attn_ext") is True, k
    return {k: v["metrics"] for k, v in out.items()}


ROWS = (("d10", "pred_noCF", (42, 123)), ("d10", "shuffle", (42, 123)), ("d10", "empty", (42, 123, 456)),
        ("d30", "pred_noCF", (42, 123, 456)), ("d30", "shuffle", (42, 123, 456)))
ARM = {"pred_noCF": "予測", "shuffle": "入れ替え", "empty": "空"}
LV = {"d10": "1/10", "d30": "1/30"}


def sdiff(v):
    return f"{v:+.4f}"


def table(S: dict, md: list, rows: list, split: str):
    b = S["baseline"]
    md += ["| 水準 | 実験条件 | seed | " + " | ".join(n for _, n in COLS) + " |", "|---" * (3 + len(COLS)) + "|",
           "| — | baseline | — | " + " | ".join(f"{b[c]:.4f}" for c, _ in COLS) + " |"]
    rows.append([split, "", "baseline", ""] + [b[c] for c, _ in COLS] + [""] * len(COLS))
    for lv, arm, seeds in ROWS:
        for s in seeds:
            v = S[f"{lv}_{arm}_{s}"]
            md.append(f"| {LV[lv]} | {ARM[arm]} | {s} | " + " | ".join(f"{v[c]:.4f}（{sdiff(v[c] - b[c])}）" for c, _ in COLS) + " |")
            rows.append([split, LV[lv], ARM[arm], s] + [v[c] for c, _ in COLS] + [v[c] - b[c] for c, _ in COLS])
        for sub in ((42, 123), seeds) if len(seeds) == 3 else ((42, 123),):
            vals = {c: [S[f"{lv}_{arm}_{s}"][c] for s in sub] for c, _ in COLS}
            tag = f"平均（{len(sub)} seed）"
            md.append(f"| {LV[lv]} | {ARM[arm]} | **{tag}** | " + " | ".join(
                f"{mean(vals[c]):.4f}（{sdiff(mean(vals[c]) - b[c])}、sd {F.sstd(vals[c]):.4f}）" for c, _ in COLS) + " |")
            rows.append([split, LV[lv], ARM[arm], tag] + [mean(vals[c]) for c, _ in COLS] + [mean(vals[c]) - b[c] for c, _ in COLS])
            rows.append([split, LV[lv], ARM[arm], f"標準偏差（{len(sub)} seed）"] + [F.sstd(vals[c]) for c, _ in COLS] + [""] * len(COLS))


def write_csv(name, header, rows):
    with (F.DEST / name).open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def cmd_tables():
    sel = C.read_json(F.SEL)
    T = {k: slim(v) for k, v in load_test().items()}
    V = {k: slim(v) for k, v in C.read_json(F.DEST / "scores/val.json")["metrics"].items()}
    b, P2 = T["baseline"], (42, 123)
    sg = sel["sigma"]["sigma"]["target_AP"]
    d = {s: {k: T[f"d10_pred_noCF_{s}"][k] - b[k] for k in ("sig", "ctl", "oth", "AP", "AP50", "sig_wo_skewer")} for s in P2}
    vs = {a: {s: T[f"d10_pred_noCF_{s}"]["sig"] - T[f"d10_{a}_{s}"]["sig"] for s in P2} for a in ("empty", "shuffle")}
    m = {"improved": mean([d[s]["sig"] for s in P2]), "vs_empty": mean(list(vs["empty"].values())), "vs_shuffle": mean(list(vs["shuffle"].values()))}
    judge = {"sigma": sg, "n_seeds": 2, "diff_vs_baseline_by_seed": d, "diff_vs_empty_by_seed": vs["empty"], "diff_vs_shuffle_by_seed": vs["shuffle"], "means": m,
             "improved": m["improved"] > sg, "content": m["vs_empty"] > sg and m["vs_shuffle"] > sg, "biased": all(d[s]["sig"] > d[s]["ctl"] for s in P2)}
    md, rows = ["## test", ""], []
    table(T, md, rows, "test")
    md += ["", "## val（参考）", ""]
    table(V, md, rows, "val")
    names = [n for _, n in COLS]
    write_csv("table_groups.csv", ["split", "検出側の学習率", "実験条件", "seed"] + names + [f"{n}の差（baseline）" for n in names], rows)

    order = list(SIG) + list(CTL) + [c for c in b["per_class"] if c not in SIG + CTL]
    n_gt = {}
    ann = C.read_json(C.ANN_DIR / "instances_test.json")
    cn = {c["id"]: c["name"] for c in ann["categories"]}
    for a in ann["annotations"]:
        n_gt[cn[a["category_id"]]] = n_gt.get(cn[a["category_id"]], 0) + 1
    md += ["", "## クラスごと（test、1/10 倍の予測）", "", "| クラス | 群 | test の正解の数 | baseline | seed 42 の差 | seed 123 の差 | 平均の差 |", "|---|---|---|---|---|---|---|"]
    rows = []
    for c in order:
        g = "signature" if c in SIG else "陰性対照" if c in CTL else "そのほか"
        v = [T[f"d10_pred_noCF_{s}"]["per_class"][c] for s in P2]
        md.append(f"| {c} | {g} | {n_gt.get(c, 0)} | {b['per_class'][c]:.4f} | " + " | ".join(sdiff(x - b["per_class"][c]) for x in v) + f" | {sdiff(mean(v) - b['per_class'][c])} |")
        rows.append([c, g, n_gt.get(c, 0), b["per_class"][c], *v, *[x - b["per_class"][c] for x in v], mean(v) - b["per_class"][c]])
    write_csv("table_per_class.csv", ["クラス", "群", "test の正解の数", "baseline", "seed42", "seed123", "差 seed42", "差 seed123", "差 平均"], rows)

    keys = [("baseline", "baseline")] + [(f"{lv}_{arm}_{s}", f"{LV[lv]} {ARM[arm]} {s}") for lv, arm, ss in ROWS for s in ss]
    md += ["", "## Skewer を除いた signature class の 4 クラスの平均（test）", "", "| run | AP | baseline との差 |", "|---|---|---|"]
    rs, rv, rm = [], [], []
    for k, n in keys:
        md.append(f"| {n} | {T[k]['sig_wo_skewer']:.4f} | {sdiff(T[k]['sig_wo_skewer'] - b['sig_wo_skewer'])} |")
        rs.append([n, T[k]["sig_wo_skewer"], T[k]["sig_wo_skewer"] - b["sig_wo_skewer"]])
    m4 = mean([T[f"d10_pred_noCF_{s}"]["sig_wo_skewer"] for s in P2])
    md.append(f"| **1/10 予測 平均（2 seed）** | {m4:.4f} | {sdiff(m4 - b['sig_wo_skewer'])} |")
    rs.append(["1/10 予測 平均（2 seed）", m4, m4 - b["sig_wo_skewer"]])
    vids = list(b["per_video"])
    md += ["", "## 動画ごとの overall mAP（test）", "", "| run | " + " | ".join(vids) + " |", "|---" * (1 + len(vids)) + "|"]
    for k, n in keys:
        md.append(f"| {n} | " + " | ".join(f"{T[k]['per_video'][x]:.4f}（{sdiff(T[k]['per_video'][x] - b['per_video'][x])}）" for x in vids) + " |")
        rv.append([n] + [T[k]["per_video"][x] for x in vids] + [T[k]["per_video"][x] - b["per_video"][x] for x in vids])
    md += ["", "## train でその工程に一度も現れない術具クラスの検出の数（test、score 0.05 以上）", "", "| run | signature class | 陰性対照群 | そのほか | 合計 |", "|---|---|---|---|---|"]
    for k, n in keys:
        x = T[k]["mismatch"]
        md.append(f"| {n} | {x['sig']} | {x['ctl']} | {x['oth']} | {x['all']} |")
        rm.append([n, x["sig"], x["ctl"], x["oth"], x["all"]])
    write_csv("table_signature_without_skewer.csv", ["run", "AP", "baseline との差"], rs)
    write_csv("table_per_video.csv", ["run"] + vids + [f"{x} の差" for x in vids], rv)
    write_csv("table_phase_mismatch.csv", ["run", "signature class", "陰性対照群", "そのほか", "合計"], rm)
    C.write_json(F.DEST / "aggregate.json", {"written_at": F.now(), "judgement": judge, "test": T, "val": V, "n_gt_test": n_gt})
    (F.STORE / "tables.md").write_text("\n".join(md) + "\n")
    print(json.dumps(judge, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    {"valrefs": cmd_valrefs, "tables": cmd_tables}[sys.argv[1]]()
