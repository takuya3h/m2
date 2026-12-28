"""段階 0b: 後から直す方法の「左右両方」と「右手だけ」を、train の交差適合の予測で比べて 1 つに決める（SPEC 2.3 の 0b の規則）。本体の .venv、CPU。

    s0b.py select    選ぶ → s0/s0b_select.json（val の値は開かない）
    s0b.py use       選んだ当て方を、検出塔 4 本の val の予測に当てる → s0/s0b_val.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402
import gmd_eval as E  # noqa: E402
import gmd_reads  # noqa: E402
import numpy as np  # noqa: E402

G, MS = E.G, E.MS
WAYS = {"lr": "左手と右手の両方を直す", "r": "右手だけを直す"}


def decide(d):
    """d: 当て方 → {six: 6 クラスの差, rest: ほかのクラスの差}。下がりが 0.003 を超えるものは選ばない。両方超えるなら下がりの小さい方。"""
    ok = [w for w in d if -d[w]["rest"] <= 0.003]
    if ok:
        return max(ok, key=lambda w: d[w]["six"]), "ほかのクラスの下がりが 0.003 以内のもののうち、6 クラスの平均が高い方"
    return max(d, key=lambda w: d[w]["rest"]), "どちらもほかのクラスの下がりが 0.003 を超えたので、下がりの小さい方"


def select():
    tr = G.load_ann("train")
    names, held, sid = G.class_names(tr), G.load_held("train"), MS.stems_of(tr)
    jobs, scopes, P, S = {}, {}, {}, {}
    for h, v in G.HALVES.items():
        ids = {i["id"] for i in tr["images"] if G.video_of(i["file_name"]) in v["learn"]}
        a = {**tr, "images": [i for i in tr["images"] if i["id"] in ids], "annotations": [x for x in tr["annotations"] if x["image_id"] in ids]}
        r = G.ratio(G.count_table(a, [x for x in held if x["video"] in v["learn"]], names)[0])
        T = MS.Tower(G.load_pred(G.CF_PRED[h], f"{h} の塔の、学習していない側の動画の予測"))
        P[h], S[h] = T.P, {"base": T.P["score"]}
        for b in ("excl", "keep"):
            pl = E.pool([x for x in held if x["video"] in v["eval"]], sid, b)
            for w in WAYS:
                S[h][f"{w}/{b}"], _ = E.apply(T, pl, r, w)
            S[h][f"lr/{b}/power0"], _ = E.apply(T, pl, r, "lr", 0.0)
        ev = {i["id"] for i in tr["images"] if G.video_of(i["file_name"]) in v["eval"]}
        e = {**tr, "images": [i for i in tr["images"] if i["id"] in ev], "annotations": [x for x in tr["annotations"] if x["image_id"] in ev]}
        for k, s in S[h].items():
            jobs[f"{h}|{k}"], scopes[f"{h}|{k}"] = (e, T.P, s), {"all": v["eval"]}
    U = {k: np.concatenate([P["H1"][k], P["H2"][k]]) for k in ("image_id", "category_id", "bbox", "score")}
    for k in S["H1"]:
        jobs[f"H1+H2|{k}"], scopes[f"H1+H2|{k}"] = (tr, U, np.concatenate([S["H1"][k], S["H2"][k]])), {"all": G.TRAIN_V}
    ev = E.evaluate(jobs, scopes)
    out = {"task_id": C.TASK, "power": E.POWER, "ways": WAYS, "held": "把持の正解（G3f）", "table": "半分ごと（学習した側の 5 本）", "eval": {}, "record_base_AP": G.CF_RECORD}
    for h in ("H1+H2", "H1", "H2"):
        b = ev[f"{h}|base"]["all"]
        out["eval"][h] = {"base": {k: b[k] for k in ("AP", "AP50", "six", "rest8", "rest9")}}
        for k in S["H1"]:
            if k != "base":
                x = ev[f"{h}|{k}"]["all"]
                out["eval"][h][k] = {q: (None if x[q] is None or b[q] is None else x[q] - b[q]) for q in ("AP", "AP50", "six", "rest8", "rest9")}
                out["eval"][h][k]["per_class"] = {c: (None if x["per_class"][c] is None else x["per_class"][c] - b["per_class"][c]) for c in names}
    u = out["eval"]["H1+H2"]
    out["decision"] = {}
    for b in ("excl", "keep"):
        for q in ("rest8", "rest9"):
            w, why = decide({w: {"six": u[f"{w}/{b}"]["six"], "rest": u[f"{w}/{b}"][q]} for w in WAYS})
            out["decision"][f"{b}/{q}"] = {"way": w, "why": why}
    out["chosen"] = out["decision"]["excl/rest8"]["way"]
    out["reading_used"] = "両手を対応づけの相手から除く（excl）、ほかのクラスは Retractor を除いた 8 つ（rest8）。ほかの読みの選び方は decision に並べた"
    C.write_json(C.O / "s0/s0b_select.json", out)
    for h in out["eval"]:
        for k, x in out["eval"][h].items():
            print(h, k, {q: None if x[q] is None else round(x[q], 5) for q in ("AP", "six", "rest8", "rest9")})
    print(json.dumps(out["decision"], ensure_ascii=False), out["chosen"])


def use():
    sel = C.load(C.O / "s0/s0b_select.json")
    va, r = G.load_ann("val"), E.table_train()
    sid, held = MS.stems_of(va), E.held_pred()
    jobs, n = {}, {}
    for t, p in G.TOWERS.items():
        T = MS.Tower(G.load_pred(p, f"{t} の val の予測"))
        jobs[f"{t}|base"] = (va, T.P, T.P["score"])
        for w in WAYS:
            s, lab = E.apply(T, E.pool(held, sid, "excl"), r, w)
            jobs[f"{t}|{w}"] = (va, T.P, s)
        n[t] = {h: int((lab == k).sum()) for k, h in enumerate(MS.HN)}
    ev = E.evaluate(jobs)
    out = {"task_id": C.TASK, "chosen": sel["chosen"], "held": "今の把持塔の予測（score 0.5 以上）", "held_predictions": len(held), "boxes_by_hand": n, "towers": {}, "mean": {}}
    for t in G.TOWERS:
        b = ev[f"{t}|base"]["all"]
        out["towers"][t] = {"base": {q: b[q] for q in ("AP", "AP50", "six", "rest8")}, **{w: {q: ev[f"{t}|{w}"]["all"][q] - b[q] for q in ("AP", "AP50", "six", "rest8")} for w in WAYS}}
    for w in WAYS:
        out["mean"][w] = {q: float(np.mean([out["towers"][t][w][q] for t in G.TOWERS])) for q in ("AP", "AP50", "six", "rest8")}
    m = out["mean"][sel["chosen"]]
    out["rule"] = "4 本の平均で、6 クラスの差が 0.008 以上、かつ、ほかの 8 クラスの下がりが 0.002 以内"
    out["usable"] = bool(m["six"] >= 0.008 and -m["rest8"] <= 0.002)
    out["label"] = "重ねる部品として使える" if out["usable"] else "参考"
    C.write_json(C.O / "s0/s0b_val.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    gmd_reads.install("s0b_" + sys.argv[1])
    {"select": select, "use": use}[sys.argv[1]]()
