"""P1 の W2 の集計と W2_REPORT.md（T-2026-12-09-dia-p2t-offline-test-andrew、契約の修正 4）。値は記録から道具で書き、手で写さない。

読むもの: andrew の seed 123（selection_w2_ep8.json と w2_level.json で採った run、scores/test/）、bengio の seed 42・456
          （遠隔の分岐 origin/feat/dia-t2p-offline-test-bengio の p1_w2/selection_final.json と p1_w2/scores/test/。取得した commit を記録）、
          検出塔単独の test（scores/test/plain.json）、w の記録（w2_w.json）
書くもの: w2_aggregate.json、W2_REPORT.md（表の様式はこのファイルが定める。bengio は自分の出力先の下に同じ様式で置く）

読み方の規則（SPEC 6 節。修正 4 の F で変えない）:
- 差は seed の平均の差で、test の値で読む。|差| ≤ w は「中」、差 > w は「外（正）」、差 < −w は「外（負）」
- 「改善した」: 腕 − 塔単独 > w。「フレームに対応した推論結果が効いた」: 予測 − 空 > w かつ 予測 − 入れ替え > w
- w は w2_w.json の test の値（空の腕の三つの seed の標本 SD）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
from aggregate import KEYS, f4, reading, secondary_row, sgn  # noqa: E402

PAIR_REF = "refs/remotes/origin/feat/dia-t2p-offline-test-bengio"
PAIR_W2 = "experiments/analysis/dia_t2p_offline_test/p1_w2"
ARM_JA = {"plain": "検出塔単独", "empty": "空", "pred_noCF": "予測（交差適合なし）", "shuffle": "入れ替え", "gt": "正解"}
DIFFS = [("pred_noCF", "plain"), ("pred_noCF", "empty"), ("pred_noCF", "shuffle"), ("gt", "plain"), ("gt", "empty"),
         ("gt", "pred_noCF"), ("shuffle", "empty")]


def collect(dest: Path) -> dict:
    C.git("fetch", "--quiet", "origin", "feat/dia-t2p-offline-test-bengio")
    head = C.git("rev-parse", PAIR_REF)
    pair_sel = json.loads(C.git("show", f"{head}:{PAIR_W2}/selection_final.json"))["runs"]
    sel = C.read_json(dest / "selection_w2_ep8.json")["runs"]
    lv = C.read_json(dest / "w2_level.json")["arms"]
    runs = {}
    for arm in C.W2_ARMS:
        for seed in C.SEEDS:
            if seed == 123:
                name = C.w2_primary_name(arm, seed, dest)
                r, p = sel[name], dest / "scores/test" / f"{name}.json"
                test = C.read_json(p) if p.exists() else None
                src = {"host": "andrew", "file": str(p.relative_to(C.ROOT))}
                level = lv[arm]["chosen_level"]
            else:
                name = f"dia_P1W2_{arm}_seed{seed}"
                r, rel = pair_sel[name], f"{PAIR_W2}/scores/test/{name}.json"
                body = C.git("ls-tree", "--name-only", head, rel)
                test = json.loads(C.git("show", f"{head}:{rel}")) if body else None
                src = {"host": "bengio", "commit": head, "file": rel}
                level = r["level"]
            runs[(arm, seed)] = {"run": name, "level": level, "epoch": r["epoch"], "chosen_is_init": r["chosen_is_init"],
                                 "val": r["mAP"], "test": test, "source": src}
    return {"pair_head": head, "runs": runs}


def build(dest: Path) -> dict:
    got = collect(dest)
    plain = C.read_json(dest / "scores/test/plain.json")["metrics"]
    wrec = C.read_json(dest / "w2_w.json") if (dest / "w2_w.json").exists() else None
    w = wrec["test"]["w"] if wrec else None
    arms = {}
    for arm in C.W2_ARMS:
        arms[arm] = {}
        for k, _ in KEYS:
            vals = {s: got["runs"][(arm, s)]["test"]["metrics"][k] for s in C.SEEDS if got["runs"][(arm, s)]["test"]}
            v = list(vals.values())
            arms[arm][k] = {"by_seed": vals, "n": len(v), "mean": float(np.mean(v)) if len(v) == 3 else None,
                            "sd": float(np.std(v, ddof=1)) if len(v) == 3 else None}
        vv = [got["runs"][(arm, s)]["val"] for s in C.SEEDS]
        arms[arm]["val_AP"] = {"by_seed": dict(zip(C.SEEDS, vv)), "mean": float(np.mean(vv)), "sd": float(np.std(vv, ddof=1))}

    def mean(a, k="AP"):
        return plain[k] if a == "plain" else arms[a][k]["mean"]
    diffs = {}
    for a, b in DIFFS:
        d = None if mean(a) is None or mean(b) is None else mean(a) - mean(b)
        dt_ = None if mean(a, "target_AP") is None or mean(b, "target_AP") is None else mean(a, "target_AP") - mean(b, "target_AP")
        dv = arms[a]["val_AP"]["mean"] - (arms[b]["val_AP"]["mean"] if b != "plain" else arms["empty"]["val_AP"]["by_seed"][123])
        diffs[f"{a}-{b}"] = {"test_AP": d, "reading": reading(d, w), "test_target_AP": dt_, "val_AP": dv}
    rd = {k: diffs[k]["reading"] for k in diffs}
    readings = {"pred_noCF": {"improved": rd["pred_noCF-plain"] == "外（正）",
                              "frame_specific": rd["pred_noCF-empty"] == "外（正）" and rd["pred_noCF-shuffle"] == "外（正）"},
                "gt": {"improved": rd["gt-plain"] == "外（正）", "vs_empty": rd["gt-empty"]}}
    complete = all(got["runs"][(a, s)]["test"] for a in C.W2_ARMS for s in C.SEEDS)
    rows = {f"{a}/{s}": {k: v for k, v in r.items() if k != "test"} | {"test_AP": r["test"] and r["test"]["metrics"]["AP"],
                                                                         "test_started_at": r["test"] and r["test"].get("started_at")}
            for (a, s), r in got["runs"].items()}
    sec = {f"{r['run']}": secondary_row(r["test"]["metrics"]) for r in got["runs"].values() if r["test"]}
    return {"task_id": C.TASK_ID, "type": "P1", "trainable": "W2", "complete": complete, "pair_head": got["pair_head"],
            "w_record": wrec, "w": w, "plain_test": {k: plain[k] for k, _ in KEYS}, "arms": arms, "diffs": diffs,
            "readings": readings, "runs": rows, "secondary": {"plain": secondary_row(plain)} | sec}


def report(agg: dict) -> str:
    L = []
    w = L.append
    W = agg["w"]
    w(f"# W2_REPORT — {C.TASK_ID}（P1、W2、Fold A）\n")
    w("値は記録から tools/w2_aggregate.py が書いた。手で写していない。seed 123 は andrew、seed 42・456 は bengio の採点"
      f"（bengio の分岐の {agg['pair_head'][:8]} で読んだ）。\n")
    if not agg["complete"]:
        w("**test の採点がまだ揃っていない。揃っていない腕の平均と差は UNKNOWN（—）。**\n")
    wr = agg["w_record"] or {}
    w("## 1. 揺れの幅 w\n")
    w("| 腕 | seed ごとの test overall mAP | w（標本 SD） |\n|---|---|---|")
    if wr:
        w(f"| {ARM_JA[wr['w_from_arm']]}（水準 {wr['empty_level']}） | "
          + " / ".join(f"{s}: {f4(v)}" for s, v in wr["test"]["values_by_seed"].items()) + f" | {f4(W)} |")
    else:
        w("| 空 | UNKNOWN（w2_w.json が無い） | — |")
    w("\nw は seed の揺れだけを含み、動画の違いを含まない。言えるのは Fold A の test の三本（04・05・07）についてまで。\n")
    w("## 2. test の値（seed ごと、平均、SD）\n")
    w("| 腕 | 指標 | 42 | 123 | 456 | 平均 | SD |\n|---|---|---|---|---|---|---|")
    for k, kj in KEYS:
        w(f"| {ARM_JA['plain']} | {kj} | — | — | — | {f4(agg['plain_test'][k])} | — |")
    for a in C.W2_ARMS:
        for k, kj in KEYS:
            st = agg["arms"][a][k]
            w(f"| {ARM_JA[a]} | {kj} | " + " | ".join(f4(st["by_seed"].get(s)) for s in C.SEEDS) + f" | {f4(st['mean'])} | {f4(st['sd'])} |")
    w("\n## 3. 差（seed の平均の差）\n")
    w("| 差 | test overall mAP（w に対する読み） | test signature class の AP | val overall mAP |\n|---|---|---|---|")
    for key, d in agg["diffs"].items():
        a, b = key.split("-")
        w(f"| {ARM_JA[a]} − {ARM_JA[b]} | {sgn(d['test_AP'])}（{d['reading']}） | {sgn(d['test_target_AP'])} | {sgn(d['val_AP'])} |")
    r = agg["readings"]
    w(f"\n- 予測（交差適合なし）: 改善した = {r['pred_noCF']['improved']}、フレームに対応した推論結果が効いた = {r['pred_noCF']['frame_specific']}")
    w(f"- 正解: 改善した = {r['gt']['improved']}、正解 − 空 の読み = {r['gt']['vs_empty']}")
    w("\nval の差は val で選んだ分を含む。効果の根拠にしない（塔単独の val は空の腕の seed 123 の学習前の値で代える。学習前は塔単独と同じ予測）。\n")
    w("## 4. 選んだ run（水準と epoch は val だけで選んだ）\n")
    w("| 腕 | seed | ホスト | run | 水準 | 選んだ epoch | val overall mAP | test overall mAP | test の採点の開始 |\n|---|---|---|---|---|---|---|---|---|")
    for k, x in agg["runs"].items():
        a, s = k.split("/")
        w(f"| {ARM_JA[a]} | {s} | {x['source']['host']} | {x['run']} | {x['level']} | {x['epoch']} | {f4(x['val'])} | "
          f"{f4(x['test_AP'])} | {x['test_started_at'] or '—'} |")
    w("\n## 5. 副指標（判定に使わない）\n")
    w("| 名前 | AP | AP50 | signature | 陰性対照 | 工程に合わない検出（/フレーム） | 動画ごとの AP |\n|---|---|---|---|---|---|---|")
    for n, x in agg["secondary"].items():
        w(f"| {n} | {f4(x['AP'])} | {f4(x['AP50'])} | {f4(x['target_AP'])} | {f4(x['control_AP'])} | "
          f"{x['phase_mismatch']}（{x['phase_mismatch_per_frame']:.4f}） | "
          + " / ".join(f"{v}: {f4(y)}" for v, y in x["per_video_AP"].items()) + " |")
    names = sorted({c for x in agg["secondary"].values() for c in x["per_class_ap"]})
    w("\n| 名前 | " + " | ".join(names) + " |\n|---|" + "---|" * len(names))
    for n, x in agg["secondary"].items():
        w(f"| {n} | " + " | ".join(f4(x["per_class_ap"].get(c)) for c in names) + " |")
    w("\n## 6. 表の様式\n")
    w("この表は tools/w2_aggregate.py の report() が定める（契約の修正 4 の F「同じ表の様式で結果を置く」）。")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=str(C.DEST))
    a = ap.parse_args()
    dest = Path(a.dest)
    agg = build(dest)
    C.write_json(dest / "w2_aggregate.json", agg)
    (dest / "W2_REPORT.md").write_text(report(agg))
    print("written", dest / "W2_REPORT.md", "complete", agg["complete"])


if __name__ == "__main__":
    main()
