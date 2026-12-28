"""段階 3 の「重ねる」（SPEC 4.1、完了判定 k）。後から直す方法（0b で選んだ当て方）を、検出塔だけの予測と、学習した検出塔の val の予測に当てる。本体の .venv、CPU。

    s3_stack.py <run の名前...>        → stage3/stack.json（run は P4・P4-sh の seed 3 つずつ。G3 を満たさないときは s1_S1・s1_S2・s1_S3）
持つ手は今の把持塔の予測（score 0.5 以上）、対応づけは IoU 0.5 以上、数え表は train の 10 本。対照: 強さ 0、持つ手を件数を変えずに val の術具の注釈へ無作為に割り当てたもの（seed 5 つ）
"""
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402
import gmd_eval as E  # noqa: E402
import gmd_reads  # noqa: E402
import numpy as np  # noqa: E402

G, MS = E.G, E.MS
Q = ("AP", "AP50", "six", "rest8", "five")


def main(runs):
    way = C.load(C.O / "s0/s0b_select.json")["chosen"]
    va, r, held = G.load_ann("val"), E.table_train(), E.held_pred()
    names, sid = G.class_names(va), MS.stems_of(va)
    pl = E.pool(held, sid, "excl")
    sides = np.array([G.SIDE_ID[h["side"]] for h in held])
    nann = len(va["annotations"])
    perm = {}
    for k in range(5):                                   # 前の契約の K-perm と同じ作り方
        rng = np.random.default_rng(k)
        lab = [None] * nann
        pick, s = rng.choice(nann, min(len(sides), nann), replace=False), rng.permutation(sides)
        for a, x in zip(pick, s):
            lab[a] = int(x)
        perm[k] = (G.pool_from_anns(va, lab), len(pick))
    jobs, chk = {}, {}
    for n in ["detector", *runs]:
        T = MS.Tower(G.load_pred(C.S / ("preds/zero_val.json.gz" if n == "detector" else f"runs/{n}/predictions/val_inj_best.json.gz"), n))
        jobs[f"{n}|before"] = (va, T.P, T.P["score"])
        s, lab = E.apply(T, pl, r, way)
        jobs[f"{n}|after"] = (va, T.P, s)
        z, _ = E.apply(T, pl, r, way, 0.0)
        chk[n] = {**MS.rescore_check(T, s, lab), "boxes_by_hand": {h: int((lab == k).sum()) for k, h in enumerate(MS.HN)}, "power0_max_abs_diff": float(np.abs(z - T.P["score"]).max())}
        jobs[f"{n}|power0"] = (va, T.P, z)
        if n.startswith(("P4_", "s1_")):
            for k, (p, m) in perm.items():
                jobs[f"{n}|perm{k}"] = (va, T.P, E.apply(T, p, r, way)[0])
    ev = E.evaluate(jobs, workers=16)
    v = {k: ev[k]["all"] for k in jobs}
    d0 = v["detector|before"]
    out = {"task_id": C.TASK, "way": way, "power": E.POWER, "held_predictions": len(held), "held_by_side": {s: sum(h["side"] == s for h in held) for s in G.SIDES}, "permuted": {k: m for k, (_, m) in perm.items()}, "check": chk, "runs": {}, "summary": {}}
    for n in ["detector", *runs]:
        b, a = v[f"{n}|before"], v[f"{n}|after"]
        o = {"before_minus_detector": {q: b[q] - d0[q] for q in Q}, "after_minus_detector": {q: a[q] - d0[q] for q in Q}, "after_minus_before": {q: a[q] - b[q] for q in Q},
             "power0_minus_before": {q: v[f"{n}|power0"][q] - b[q] for q in Q}, "after_minus_before_per_class": {c: None if a["per_class"][c] is None else a["per_class"][c] - b["per_class"][c] for c in names}}
        if f"{n}|perm0" in v:
            o["perm_minus_before"] = {q: [v[f"{n}|perm{k}"][q] - b[q] for k in perm] for q in Q}
        o["after_minus_stacked_detector"] = {q: a[q] - v["detector|after"][q] for q in Q}
        out["runs"][n] = o
    for c in sorted({n.rsplit("_s", 1)[0] for n in runs if not n.startswith("s1_")}):
        rs = [out["runs"][n] for n in runs if n.rsplit("_s", 1)[0] == c]
        out["summary"][c] = {w: {q: st.mean(x[w][q] for x in rs) for q in Q} for w in ("before_minus_detector", "after_minus_detector", "after_minus_before", "after_minus_stacked_detector")}
        if "perm_minus_before" in rs[0]:
            out["summary"][c]["perm_minus_before"] = {q: st.mean(st.mean(x["perm_minus_before"][q]) for x in rs) for q in Q}
    out["summary"]["detector"] = {"after_minus_detector": out["runs"]["detector"]["after_minus_detector"]}
    C.write_json(C.O / "stage3/stack.json", out)
    for k, x in out["summary"].items():
        print(k, {w: {q: round(y, 5) for q, y in z.items()} for w, z in x.items()})
    print("強さ 0 の差の最大", max(abs(y) for x in out["runs"].values() for y in x["power0_minus_before"].values()), "score の差", max(x["power0_max_abs_diff"] for x in chk.values()))


if __name__ == "__main__":
    gmd_reads.install("s3_stack")
    main(sys.argv[1:])
