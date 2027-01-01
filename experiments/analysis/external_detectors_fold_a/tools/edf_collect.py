"""採点・学習率の選び方・判定（本体の .venv、CPU）。

    edf_collect.py select <手法>      C の 3 本の共通の採点の mAP → 倍率。records/selection_<手法>.json
    edf_collect.py score              本契約の 14 本（選んだ epoch と最後の epoch）→ records/scores.json
    edf_collect.py judge              6 章の判定と対照 → records/judgement.json
採点に使う予測は、保存した EMA の重みから fp32 で推論し直したもの（edf_det.py infer）。学習中の付属の評価に渡った予測（RF-DETR は bf16）の値も並べる。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402
import edf_check as K  # noqa: E402

BAND = 0.0076
MULTS = ("third", "x1", "x3")


def info(run):
    d = K.find(run)
    if d is None or not (d / "done.json").exists():
        return None
    h = C.load(d / "history.json")
    b = max(h, key=lambda r: (r["trainer_mAP"], -r["epoch"]))
    return {"dir": d, "history": h, "best": b["epoch"], "last": h[-1]["epoch"], "best_trainer": b["trainer_mAP"], "last_trainer": h[-1]["trainer_mAP"]}


def score_runs(runs):
    import edf_eval as E
    gt, jobs, out = E.gt_val(), {}, {}
    for r in runs:
        i = info(r)
        if i is None:
            out[r] = None
            continue
        for w in ("best", "last"):
            p = C.S / f"preds/{r}_ep{i[w]:03d}.npz"
            q = i["dir"] / f"pred/ep{i[w]:03d}.npz"
            jobs[(r, w, "reinfer")] = (gt, p)
            if q.exists():
                jobs[(r, w, "trainer_preds")] = (gt, q)
    s = E.evaluate({"|".join(k): v for k, v in jobs.items()}) if jobs else {}
    for r in runs:
        i = info(r)
        if i is None:
            continue
        n = len(i["history"])
        out[r] = {"epochs": n, "best_epoch": i["best"], "last_epoch": i["last"], "underfit_suspect": i["best"] >= i["last"] + 1 - round(0.1 * (i["last"] + 1)), "trainer_mAP_best": i["best_trainer"], "trainer_mAP_last": i["last_trainer"], "best": s[f"{r}|best|reinfer"], "last": s[f"{r}|last|reinfer"],
                  "trainer_preds_mAP_best": s.get(f"{r}|best|trainer_preds", {}).get("all", {}).get("mAP"), "trainer_preds_mAP_last": s.get(f"{r}|last|trainer_preds", {}).get("all", {}).get("mAP")}
        a = out[r]
        print(r, f"best@{a['best_epoch']} {a['best']['all']['mAP']:.6f} last {a['last']['all']['mAP']:.6f} six {a['best']['all']['six']:.4f} trainer {a['trainer_mAP_best']:.6f} 疑い {a['underfit_suspect']}")
    return out


def pick(v):
    """v: 倍率の名前 → mAP。最大。同じ値なら 1 倍。"""
    m = max(v.values())
    top = [k for k, x in v.items() if x == m]
    return "x1" if "x1" in top else top[0]


def select(method):
    s = score_runs([f"{method}_{k}_s42" for k in MULTS])
    assert all(s.values()), {k: v is not None for k, v in s.items()}
    v = {k: s[f"{method}_{k}_s42"]["best"]["all"]["mAP"] for k in MULTS}
    out = {"task_id": C.TASK, "method": method, "rule": "共通の採点の val の mAP（選んだ epoch）が最も高い倍率。同じ値なら 1 倍", "mAP": v, "six": {k: s[f"{method}_{k}_s42"]["best"]["all"]["six"] for k in MULTS}, "selected": pick(v), "selected_mult": K.MULT[pick(v)], "edge": pick(v) != "x1", "control_tie_gives_x1": pick({"third": 0.7, "x1": 0.7, "x3": 0.1}) == "x1", "control_max": pick({"third": 0.7, "x1": 0.6, "x3": 0.1}) == "third"}
    C.write_json(C.O / f"records/selection_{method}.json", out)
    print(out)


def verdict(d):
    m = sum(d) / len(d)
    return "検出塔より高い" if m >= BAND and all(x > 0 for x in d) else "検出塔より低い" if m <= -BAND and all(x < 0 for x in d) else "差があると言えない"


def judge():
    s, rv = C.load(C.O / "records/scores.json"), C.load(C.O / "records/rivals.json")
    sel = {m: C.load(C.O / f"records/selection_{m}.json")["selected"] for m in ("rfdetr", "dfine", "tinyformer")}
    rows = {"RF-DETR": f"rfdetr_{sel['rfdetr']}", "D-FINE": f"dfine_{sel['dfine']}", "D-FINE（COCO だけ）": f"dfinecoco_{sel['dfine']}", "TinyFormer": f"tinyformer_{sel['tinyformer']}"}
    out = {}
    for n, b in rows.items():
        r = {q: [s[f"{b}_s{x}"]["best"]["all"][q] - rv[f"tower_s{x}"]["scores"]["all"][q] for x in (42, 123)] for q in ("mAP", "six", "rest8")}
        out[n] = {"runs": [f"{b}_s{x}" for x in (42, 123)], "values": [s[f"{b}_s{x}"]["best"]["all"]["mAP"] for x in (42, 123)], "diff": r, "diff_mean": {q: sum(v) / 2 for q, v in r.items()}, "verdict": verdict(r["mAP"])}
        print(n, out[n])
    ctl = {"mean_ok_one_seed_negative": verdict([0.03, -0.001]), "both_positive_mean_below": verdict([0.007, 0.007]), "high": verdict([0.02, 0.01]), "low": verdict([-0.02, -0.01]), "low_one_positive": verdict([-0.03, 0.001])}
    C.write_json(C.O / "records/judgement.json", {"task_id": C.TASK, "band": BAND, "rows": out, "controls": ctl})
    print(ctl)


if __name__ == "__main__":
    c = sys.argv[1]
    C.log_reads("collect_" + c)
    if c == "select":
        select(sys.argv[2])
    elif c == "score":
        C.write_json(C.O / "records/scores.json", score_runs([r[0] for r in C.load(C.O / "records/runs.json")["runs"]]))
    else:
        judge()
