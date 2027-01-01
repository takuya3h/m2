"""報告の表を記録から作る（標準ライブラリだけ）→ $O/tables.md、$O/REPORT.md の epoch ごとの表。手で写さない。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402
import edf_collect as X  # noqa: E402
import edf_check as K  # noqa: E402

J = lambda n: C.load(C.O / f"records/{n}.json") if (C.O / f"records/{n}.json").exists() else None          # noqa: E731
f = lambda v, n=4: "—" if v is None else f"{v:.{n}f}"          # noqa: E731
sg = lambda v, n=4: "—" if v is None else f"{v:+.{n}f}".replace("-", "−")          # noqa: E731
mean = lambda v: sum(v) / len(v)          # noqa: E731
MN = {"third": "1/3 倍", "x1": "1 倍", "x3": "3 倍"}


def rows():
    """(行の名前, run ごとの採点, seed, 学習の前, 入力, 探索, 時間の記録)"""
    s, rv = J("scores"), J("rivals")
    sel = {m: (J(f"selection_{m}") or {}).get("selected") for m in ("rfdetr", "dfine", "tinyformer")}
    R = lambda ks: [rv[k]["scores"] for k in ks]          # noqa: E731
    own = lambda b: [(s[f"{b}_s{x}"] or {}).get("best") for x in (42, 123)]          # noqa: E731
    return [("検出塔（学習率 1e-4）", R(["tower_s42", "tower_s123"]), "42・123", "ImageNet、COCO", "1333×750 前後", "無し", "tower"),
            ("検出塔 seed 456（参考）", R(["tower_s456"]), "456", "ImageNet、COCO", "1333×750 前後", "無し", None),
            ("学習設定を探索した検出塔", R(["search_b6_s42", "search_b6_s123"]), "42・123", "ImageNet、COCO", "1333×750 前後", "20 点", None),
            ("同（回し直し）", R(["search_rerun_s42", "search_rerun_s123"]), "42・123", "ImageNet、COCO", "1333×750 前後", "20 点", None),
            ("手と把持を足した形", R([f"handgrasp_s{x}" for x in (42, 123, 456)]), "42・123・456（足した部分の seed）", "検出塔 seed 42", "1333×750 前後", "無し", None),
            ("RF-DETR L", own(f"rfdetr_{sel['rfdetr']}"), "42・123", "DINOv2、Objects365、COCO", "704×704", "3 点", "rfdetr"),
            ("D-FINE L", own(f"dfine_{sel['dfine']}"), "42・123", "Objects365、COCO", "640×640", "3 点", "dfine"),
            ("D-FINE L（COCO だけ）", own(f"dfinecoco_{sel['dfine']}"), "42・123", "COCO", "640×640", "D-FINE L で選んだ倍率", "dfine"),
            ("TinyFormer L", own(f"tinyformer_{sel['tinyformer']}"), "42・123", "DINOv3、COCO", "640×640", "3 点", "tinyformer")], sel


def cell(v, k, scope="all", n=4):
    x = [None if r is None else r[scope][k] for r in v]
    return "・".join(f(a, n) for a in x) + ("" if len(x) == 1 or None in x else f"（{f(mean(x), n)}）")


def main():
    R, sel = rows()
    L = ["<!-- tools/edf_report.py が records/ から作る。手で直さない -->", "## T1 主な表（val、共通の採点。seed ごとの値と、括弧に平均）", "", "| 行 | seed | mAP | AP50 | AP75 | 6 クラス | ほかの 8 クラス | 学習の前のデータ | 入力 | 探索 | parameter | 1 枚（ms、中央値） |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n, v, sd, pre, inp, srch, t in R:
        tm = J(f"time_{t}") if t else None
        L.append(f"| {n} | {sd} | " + " | ".join(cell(v, k) for k in ("mAP", "AP50", "AP75", "six", "rest8")) + f" | {pre} | {inp} | {srch} | {'—' if tm is None else format(tm['parameters'] / 1e6, '.2f') + 'M'} | {'—' if tm is None else format(tm['median_ms'], '.1f')} |")
    L += ["", "## T2 判定（SPEC 6 章。相手は検出塔、同じ seed どうし）", "", "| 行 | mAP の差 seed 42 | seed 123 | 平均 | 書き方 | 6 クラスの差（42・123・平均） |", "|---|---|---|---|---|---|"]
    for n, r in ((J("judgement") or {}).get("rows") or {}).items():
        d, q = r["diff"]["mAP"], r["diff"]["six"]
        L.append(f"| {n} | {sg(d[0])} | {sg(d[1])} | {sg(r['diff_mean']['mAP'])} | {r['verdict']} | {sg(q[0])}・{sg(q[1])}・{sg(r['diff_mean']['six'])} |")
    gt = C.load(C.ANN0 / "instances_val.json")
    nm = {c["id"]: c["name"] for c in gt["categories"]}
    cnt = {v: sum(nm[a["category_id"]] == v for a in gt["annotations"]) for v in nm.values()}
    order = C.SIX + [c for c in nm.values() if c not in C.SIX]
    main_rows = [r for r in R if "456" not in r[2] or "手と把持" in r[0]]
    L += ["", "## T3 クラスごとの AP（seed の平均）", "", "| クラス | 組 | val の数 | " + " | ".join(r[0] for r in main_rows) + " |", "|---|---|---|" + "---|" * len(main_rows)]
    for c in order:
        L.append(f"| {'**' + c + '**' if c in ('Forceps', 'Hook') else c} | {'6 クラス' if c in C.SIX else '除く' if c == C.MISSING else '8 クラス'} | {cnt[c]} | " + " | ".join(f(None if None in [None if x is None else x['all']['per_class'][c] for x in r[1]] else mean([x['all']['per_class'][c] for x in r[1]])) for r in main_rows) + " |")
    L += ["", "## T4 動画ごとの mAP と、大きさの区分ごとの AP", "", "| 行 | 動画 09 | 動画 10 | small | medium | large | 標的群 5 クラス | 陰性対照群 4 クラス |", "|---|---|---|---|---|---|---|---|"]
    for n, v, *_ in R:
        L.append(f"| {n} | {cell(v, 'mAP', '09')} | {cell(v, 'mAP', '10')} | " + " | ".join(cell(v, k) for k in ("AP_small", "AP_medium", "AP_large", "target5", "neg4")) + " |")
    s = J("scores")
    L += ["", "## T5 run ごとの値（共通の採点）", "", "| run | 倍率 | seed | 選んだ epoch（0 始まり） | 選んだ epoch の mAP | 6 クラス | 最後の epoch の mAP | 付属の評価（選んだ epoch） | 付属 − 共通 | 学習が足りない疑い | 台 | 時間（h） | GPU の記憶の最大（割り当て／確保 GiB） |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r, m, sd, _w in J("runs")["runs"]:
        a = s.get(r)
        if a is None:
            L.append(f"| {r} | | {sd} | UNKNOWN | | | | | | | | | |")
            continue
        h = X.info(r)["history"]
        L.append(f"| {r} | {m:.3g} | {sd} | {a['best_epoch']} / {a['last_epoch']} | {a['best']['all']['mAP']:.6f} | {f(a['best']['all']['six'])} | {a['last']['all']['mAP']:.6f} | {a['trainer_mAP_best']:.6f} | {sg(a['trainer_mAP_best'] - a['best']['all']['mAP'], 5)} | {'印' if a['underfit_suspect'] else ''} | {C.load(K.find(r) / 'command.json').get('host')} | {sum(q['seconds_with_eval'] for q in h) / 3600:.1f} | {max(q['peak_alloc_gib'] for q in h):.1f}／{max(q['peak_reserved_gib'] for q in h):.1f} |")
    L += ["", "## T6 学習率の選び方（seed 42、共通の採点の val の mAP）", "", "| 手法 | 1/3 倍 | 1 倍 | 3 倍 | 選んだ倍率 | 端か |", "|---|---|---|---|---|---|"]
    for m, n in (("rfdetr", "RF-DETR"), ("dfine", "D-FINE"), ("tinyformer", "TinyFormer")):
        q = J(f"selection_{m}")
        if q:
            L.append(f"| {n} | " + " | ".join(f"{q['mAP'][k]:.6f}" for k in X.MULTS) + f" | {MN[q['selected']]} | {'端' if q['edge'] else ''} |")
    c = J("coco_check")
    L += ["", "## T7 公開の重みの COCO の val", "", "| 重み | AP | 公式の表 | 差（点） | parameter |", "|---|---|---|---|---|"]
    L += [f"| {k} | {v['AP'] * 100:.3f} | {'—' if v['official_table_AP'] is None else v['official_table_AP']} | {sg(v['diff_points'], 3)} | {v['parameters']:,} |" for k, v in c.items()]
    L += ["", "## T8 選んだ epoch の重み", "", "| run | 経路（andrew） | sha256 |", "|---|---|---|"]
    for r, *_ in J("runs")["runs"]:
        if s.get(r):
            p = K.find(r) / f"ema/ep{s[r]['best_epoch']:03d}.pth"
            L.append(f"| {r} | `{p}` | `{C.sha256(p) if p.exists() else 'UNKNOWN'}` |")
    L += ["", "## T9 D-FINE の、EMA を掛ける前の重みの val の mAP（付属の評価。記録だけ）", "", "| run | 選んだ epoch: EMA | 同: 掛ける前 | 掛ける前の最大 | 最後の epoch: EMA | 同: 掛ける前 |", "|---|---|---|---|---|---|"]
    for r, *_ in J("runs")["runs"]:
        i = X.info(r) if r.startswith("dfine") else None
        if i:
            h = i["history"]
            b = next(q for q in h if q["epoch"] == i["best"])
            L.append(f"| {r} | {f(b['trainer_mAP'])}@{i['best']} | {f(b['raw_mAP'])} | {f(max(q['raw_mAP'] for q in h))} | {f(h[-1]['trainer_mAP'])} | {f(h[-1]['raw_mAP'])} |")
    L += ["", "## T10 epoch ごとの val の mAP（付属の評価）", ""]
    for r, *_ in J("runs")["runs"]:
        i = X.info(r)
        if i:
            L.append(f"- {r}: " + " ".join(f"{q['trainer_mAP']:.4f}" for q in i["history"]))
    (C.O / "tables.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[:60]))


if __name__ == "__main__":
    main()
