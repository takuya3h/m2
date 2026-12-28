"""学習の run の検査、段階 1 の選択、段階 2 の集計と判定。本体の .venv、CPU。

    t_collect.py plan                        run の一覧を plan.txt に書く（t_slot.sh が読む）
    t_collect.py check  <run の名前...|all>   設定・学習前の値・凍結部・最後の epoch・保存物の検査 → records/run_checks.json（完了判定 g・h）
    t_collect.py stage1                      段階 1 の選択と G3 → stage1/selection.json（完了判定 f）
    t_collect.py stage2                      段階 2 の表と判定 → stage2/table.json・stage2/judgement.json（完了判定 j）
"""
from __future__ import annotations

import collections
import json
import statistics as st
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402

REF = C.M / "experiments/phase1/grasparms_B_pred_noCF_ep4_seed42"
BASE_AP = 0.7273450248398429
STAGE1 = {"S1": (5e-4, "c5"), "S2": (1.7e-4, "c5"), "S3": (5e-4, "c345")}
CONDS = ["P4", "P4-sh", "P-hand", "P-merge", "G4", "G-tool"]
CODE = ["scripts/grasppilot/pd_grasp.py", "scripts/grasppilot/pd_grasp_model.py", "scripts/grasppilot/grasp_signals.py"]
# train_t1b.py は、前の測定（7ffd6356 の版）の後に、epoch ごとの重みの保存（--save-trainable-each-epoch）だけが足された。今の版の hash と比べる
TRAIN_T1B = "c2470081f5346f70fdc50fef2ff1d41250520adff05e2c7e6ee98ddaabbf7981"


def plan():
    """run の名前 → (見取りの条件, seed, epoch, 学習率, 足す段)。段階 2 は段階 1 の選択の記録から決まる。"""
    p = {f"s1_{k}": ("P4", 42, 2, lr, lv) for k, (lr, lv) in STAGE1.items()}
    sel = C.O / "stage1/selection.json"
    if sel.exists():
        lr, lv = STAGE1[C.load(sel)["chosen"]]
        for c in CONDS:
            for s in C.SEEDS if c != "G-tool" else [42]:
                p[f"{c}_s{s}"] = (f"P4-sh{s}" if c == "P4-sh" else c, s, 4, lr, lv)
    return p


def flat(d, pre=""):
    out = {}
    for k, v in d.items():
        out.update(flat(v, pre + k + ".") if isinstance(v, dict) else {pre + k: v})
    return out


def norm(v):
    """2 台の置き場の違いを消す。"""
    if isinstance(v, str):
        for a, b in (("/home/ubuntu/slocal/gmd_T-2026-12-28/m2", "$M"), ("/home/ubuntu/slocal/gmd_T-2026-12-28/store", "$S"), (str(C.S), "$S"), (str(C.M), "$M")):
            v = v.replace(a, b)
    return v


def config_diff(cfg, run, p):
    """前の測定の設定に、この run で変えると決めたものだけを当てた期待値との違い。空なら一致。"""
    import yaml
    want = {k: norm(v) for k, v in flat(yaml.safe_load((REF / "config.yaml").read_text())).items()}
    view, seed, ep, lr, lv = p
    want |= {"task_id": C.TASK, "run_name": run, "seed": seed, "epochs": ep, "stage2pilot.max_epochs": ep, "film_lr": lr, "stage2pilot.ckpt_dir": f"$S/ckpt/{run}",
             "stage2pilot.grasp_pred_train": f"$S/maps/view_{view}_train.json", "stage2pilot.grasp_pred_val": f"$S/maps/view_{view}_val.json"}
    if lv == "c345":
        want |= {"model_cfg": "$M/experiments/analysis/grasp_map_into_detector/configs/pd_graspmap_pred5_c345.py", "stage2pilot.phase_params": 17920, "stage2pilot.total_trainable": 17920}
    have = {k: norm(v) for k, v in cfg.items()}
    return {k: [want.get(k), have.get(k)] for k in sorted(set(want) | set(have)) if want.get(k) != have.get(k)}


def code_of(p):
    return {x.split()[1].split("/m2/")[-1]: x.split()[0] for x in Path(p).read_text().splitlines()}


def check_one(run):
    import hashlib

    import torch
    import yaml
    p, w = plan()[run], C.S / "runs" / run
    cfg = flat(yaml.safe_load((w / "config.yaml").read_text()))
    r = C.load(w / "t1b_result.json")
    d = config_diff(cfg, run, p)
    ctl = config_diff({**cfg, "film_lr": cfg["film_lr"] * 1.1}, run, p)
    ref, have = code_of(REF / "code_sha256.txt"), code_of(w / "code_sha256.txt")
    ck = C.S / "ckpt" / run
    dig = {}
    for e in (-1, p[2] - 1):
        m = torch.load(ck / f"epoch{e}.pth", map_location="cpu")["model"]
        assert all("phase_iface" in k for k in m), sorted(m)
        dig[e] = hashlib.sha256(b"".join(k.encode() + m[k].contiguous().numpy().tobytes() for k in sorted(m))).hexdigest()
        if e == -1:
            zero = all(float(v.abs().max()) == 0 for v in m.values())
    last = torch.load(ck / "best_t1b.pth", map_location="cpu")
    log = (w / "train.log").read_text(errors="ignore")
    o = {"config_diff": d, "control_lr_changed_detected": bool(ctl) and set(ctl) - set(d) == {"film_lr"}, "code_equal": {**{c: ref.get(c) == have.get(c) for c in CODE}, "scripts/train_t1b.py": have.get("scripts/train_t1b.py") == TRAIN_T1B},
         "init_mAP": r["init_mAP"], "init_equals_detector_only": r["init_mAP"] == BASE_AP, "frozen_digest_same": r["frozen_digest_before"] == r["frozen_digest_after"], "frozen_digest": r["frozen_digest_after"],
         "iface_zero_at_init": zero, "iface_changed": dig[-1] != dig[p[2] - 1], "final_epoch": r["final_epoch"], "final_is_last": r["final_epoch"] == p[2] - 1 == r["best_epoch"] == last["epoch"],
         "saved_state_is_last_epoch": hashlib.sha256(b"".join(k.encode() + last["model"][k].contiguous().numpy().tobytes() for k in sorted(last["model"]))).hexdigest() == dig[p[2] - 1],
         "exit_code": (w / "exit_code.txt").read_text().strip(), "host": (w / "host.txt").read_text().strip(), "start": (w / "start.txt").read_text().strip(), "end": (w / "end.txt").read_text().strip(),
         "gpu_memory": next((x for x in log.splitlines() if "gpu_max_memory" in x), None), "ms_deform_attn_ext": "ms_deform_attn_ext True" in (w / "env_check.txt").read_text(),
         "view_sha256": (w / "view_sha256.txt").read_text().split()[::2], "preds_sha256": C.sha256(w / "predictions/val_inj_best.json.gz"), "iface_sha256": C.sha256(ck / "best_t1b.pth")}
    o["ok"] = bool(not d and all(o["code_equal"].values()) and o["control_lr_changed_detected"] and o["init_equals_detector_only"] and o["frozen_digest_same"] and zero and o["iface_changed"] and o["final_is_last"]
                   and o["saved_state_is_last_epoch"] and o["exit_code"] == "0" and o["ms_deform_attn_ext"])
    return o


def check(names):
    f = C.O / "records/run_checks.json"
    old = C.load(f) if f.exists() else {}
    for n in [x for x in plan() if (C.S / "runs" / x / "end.txt").exists()] if names == ["all"] else names:
        old[n] = check_one(n)
        print(n, old[n]["ok"], old[n]["config_diff"] or "", old[n]["host"], old[n]["start"], old[n]["end"], old[n]["gpu_memory"])
    C.write_json(f, old)


def base():
    r = C.load(C.S / "runs/s1_S1/t1b_result.json")
    return C.groups(r["init_per_class_coco_map"]) | {"AP": r["init_mAP"], "per_class": r["init_per_class_coco_map"]}


def select(six):
    """six: S1・S2・S3 の 6 クラスの差（在るものだけ）。S1 が既定で、S1 より 0.002 以上高いときだけ替える。両方なら高い方。"""
    up = {k: six[k] - six["S1"] for k in ("S2", "S3") if k in six and six[k] - six["S1"] >= 0.002 - 1e-12}
    return max(up, key=lambda k: up[k]) if up else "S1"


def stage1():
    b, out = base(), {}
    for k in STAGE1:
        r = C.load(C.S / f"runs/s1_{k}/t1b_result.json")
        ep = [{"epoch": e["epoch"], "AP": e["mAP"] - b["AP"], **{q: C.groups(e["per_class_coco_map"])[q] - b[q] for q in ("six", "rest8")}} for e in r["per_epoch_eval"]]
        out[k] = {"lr": STAGE1[k][0], "levels": STAGE1[k][1], "epochs": ep, "last": ep[-1], "per_class_diff": {c: v - b["per_class"][c] for c, v in r["final_per_class_coco_map"].items()}}
        assert ep[-1]["epoch"] == 1
    six = {k: v["last"]["six"] for k, v in out.items()}
    x = six["S1"]
    res = {"task_id": C.TASK, "base": {k: b[k] for k in ("AP", "six", "rest8")}, "runs": out, "six_diff": six, "minus_S1": {k: six[k] - x for k in six}, "chosen": select(six),
           "rule": "S1 が既定。S2 か S3 の 6 クラスの平均が S1 より 0.002 以上高いときだけ替える。両方なら高い方",
           "controls": {"diff_0.0019": select({"S1": 0.010, "S2": 0.0119, "S3": 0.010}), "diff_0.002": select({"S1": 0.010, "S2": 0.012, "S3": 0.010}), "both": select({"S1": 0.010, "S2": 0.0125, "S3": 0.013}), "expected": ["S1", "S2", "S3"]},
           "G3": {"rule": "3 本のうち少なくとも 1 本で 0.007 以上", "max": max(six.values()), "pass": bool(max(six.values()) >= 0.007)}}
    C.write_json(C.O / "stage1/selection.json", res)
    print(json.dumps({k: res[k] for k in ("six_diff", "minus_S1", "chosen", "controls", "G3")}, ensure_ascii=False, indent=1))
    for k in out:
        print(k, [{q: round(v, 5) for q, v in e.items()} for e in out[k]["epochs"]])


def judge(v):
    """v: 条件 → {seed: {six, rest8}}（検出塔だけとの差）。SPEC 5 章。丸める前の値で比べ、ちょうどは満たす。"""
    m = lambda c, q: st.mean(v[c][s][q] for s in C.SEEDS)          # noqa: E731
    e = 1e-12

    def pair(a, b):
        d = [v[a][s]["six"] - v[b][s]["six"] for s in C.SEEDS]
        return {"diff": m(a, "six") - m(b, "six"), "by_seed": d, "need": "平均が 0.003 以上、かつ、seed 3 つとも正", "ok": bool(m(a, "six") - m(b, "six") >= 0.003 - e and all(x > 0 for x in d))}
    c = {"1_P4_minus_detector": {"diff": m("P4", "six"), "need": "0.010 以上", "ok": bool(m("P4", "six") >= 0.010 - e)}, "2_P4_minus_P4-sh": pair("P4", "P4-sh"),
         "3_rest8": {"diff": m("P4", "rest8"), "need": "下がりが 0.003 以内", "ok": bool(m("P4", "rest8") >= -0.003 - e)}, "4_P4_minus_P-hand": pair("P4", "P-hand"), "5_P4_minus_P-merge": pair("P4", "P-merge")}
    ok = [k for k in ("1_P4_minus_detector", "2_P4_minus_P4-sh", "3_rest8") if not c[k]["ok"]]
    return {"conditions": c, "成果が出た": not ok, "成果": "成果が出た" if not ok else "届かない", "満たさない条件": ok, "把持の効果と言ってよい": not ok and c["4_P4_minus_P-hand"]["ok"], "左右の区別の効果": c["5_P4_minus_P-merge"]["ok"]}


def stage2():
    import gmd_eval as E
    va = E.G.load_ann("val")
    names = E.G.class_names(va)
    pl = plan()
    runs = {n: (n.rsplit("_s", 1)[0], int(n.rsplit("_s", 1)[1])) for n in pl if not n.startswith("s1_") and (C.S / f"runs/{n}/end.txt").exists()}
    held = E.G.load_held("val")
    both = {h["stem"] for h in held if h["side"] == "両手"}
    g3f = {i["stem"] for i in C.load(C.GRASP_ANN / "G3f_val.json")["images"]}
    nob = [i for i in va["images"] if Path(i["file_name"]).stem in g3f - both]          # 把持の注釈が在り、両手の label の無いフレーム
    assert len(nob) == 1338, len(nob)
    keep = {i["id"] for i in nob}
    va2 = {**va, "images": nob, "annotations": [a for a in va["annotations"] if a["image_id"] in keep]}
    jobs, scopes = {}, {}
    for n in ["detector", *runs]:
        P = E.G.load_pred(C.S / ("preds/zero_val.json.gz" if n == "detector" else f"runs/{n}/predictions/val_inj_best.json.gz"), n)
        jobs[n], scopes[n] = (va, P, P["score"]), E.VAL_SC
        k = np.isin(P["image_id"], list(keep))
        Q = {q: v[k] for q, v in P.items()}
        jobs[n + "|nob"], scopes[n + "|nob"] = (va2, Q, Q["score"]), {"all": E.G.VAL_V}
    ev = E.evaluate(jobs, scopes, workers=16)
    b = ev["detector"]["all"]
    out = {"task_id": C.TASK, "detector": {q: b[q] for q in ("AP", "AP50", "six", "rest8", "five")} | {"per_class": b["per_class"], "nob": {q: ev["detector|nob"]["all"][q] for q in ("AP", "six", "rest8")}},
           "frames_without_both_label": len(nob), "val_annotations": collections.Counter(names[a["category_id"]] for a in va["annotations"]), "runs": {}, "mean": {}}
    for n, (c, s) in runs.items():
        x, r = ev[n]["all"], C.load(C.S / f"runs/{n}/t1b_result.json")
        assert abs(x["AP"] - r["final_mAP"]) < 1e-9, (n, x["AP"], r["final_mAP"])
        d = {q: x[q] - b[q] for q in ("AP", "AP50", "six", "rest8", "five")}
        d["per_class"] = {k: None if v is None else v - b["per_class"][k] for k, v in x["per_class"].items()}
        for v in ("09", "10"):
            y, z = ev[n][v]["per_class"], ev["detector"][v]["per_class"]
            d[f"video{v}"] = {"AP": ev[n][v]["AP"] - ev["detector"][v]["AP"], "per_class": {k: None if y[k] is None else y[k] - z[k] for k in y},
                              "six_present": float(np.mean([y[k] - z[k] for k in C.SIX if y[k] is not None])), "six_n": sum(y[k] is not None for k in C.SIX)}
        d["nob"] = {q: ev[n + "|nob"]["all"][q] - ev["detector|nob"]["all"][q] for q in ("AP", "six", "rest8")}
        d["epochs"] = [{"epoch": e["epoch"], "six": C.groups(e["per_class_coco_map"])["six"] - b["six"], "AP": e["mAP"] - b["AP"]} for e in r["per_epoch_eval"]]
        out["runs"][n] = {"cond": c, "seed": s, **d}
    by = collections.defaultdict(dict)
    for x in out["runs"].values():
        by[x["cond"]][x["seed"]] = x
    for c, v in by.items():
        f = lambda g: [g(v[s]) for s in sorted(v)]          # noqa: E731
        out["mean"][c] = {"n": len(v), **{q: {"mean": st.mean(f(lambda x: x[q])), "sd": st.stdev(f(lambda x: x[q])) if len(v) > 1 else None} for q in ("AP", "AP50", "six", "rest8", "five")},
                          "per_class": {k: None if b["per_class"][k] is None else st.mean(f(lambda x: x["per_class"][k])) for k in names}, "nob_six": st.mean(f(lambda x: x["nob"]["six"])),
                          **{f"video{w}": {"six_present": st.mean(f(lambda x: x[f"video{w}"]["six_present"])), "AP": st.mean(f(lambda x: x[f"video{w}"]["AP"]))} for w in ("09", "10")}}
    C.write_json(C.O / "stage2/table.json", out)
    for c, m in out["mean"].items():
        print(c, m["n"], {q: (round(m[q]["mean"], 5), None if m[q]["sd"] is None else round(m[q]["sd"], 5)) for q in ("six", "rest8", "AP", "AP50", "five")}, "nob", round(m["nob_six"], 5), {s: round(by[c][s]["six"], 5) for s in sorted(by[c])})
    if all(len(by[c]) == 3 for c in ("P4", "P4-sh", "P-hand", "P-merge")):
        J = judge(by)
        fake = {c: {s: {"six": 0.02 if c == "P4" else 0.01, "rest8": 0.0} for s in C.SEEDS} for c in ("P4", "P4-sh", "P-hand", "P-merge")}
        good = judge(fake)["成果"]
        fake["P4-sh"][456] = {"six": 0.0201, "rest8": 0.0}
        J["control"] = {"all_positive": good, "one_seed_negative": judge(fake)["成果"], "one_seed_negative_mean_diff": judge(fake)["conditions"]["2_P4_minus_P4-sh"]["diff"]}
        J["six_up_mAP_down"] = bool(out["mean"]["P4"]["six"]["mean"] > 0 > out["mean"]["P4"]["AP"]["mean"])
        C.write_json(C.O / "stage2/judgement.json", J)
        print(json.dumps(J, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "plan":
        (C.O / "plan.txt").write_text("".join(f"{n} {v} {s} {e} {lr} {lv}\n" for n, (v, s, e, lr, lv) in plan().items()))
        print((C.O / "plan.txt").read_text())
    elif c == "check":
        check(sys.argv[2:])
    else:
        {"stage1": stage1, "stage2": stage2}[c]()
