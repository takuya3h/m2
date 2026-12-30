"""検査、集計、判定、score を直す処理を重ねる測定。本体の .venv、CPU。差はすべて「検出塔だけ」との差で、val の値。丸める前の値で比べる。計算の式は前の契約の collect.py を読み込んで使う。

    collect.py check     学習 3 本の検査 → records/run_checks.json（完了判定 d）
    collect.py table     SPEC 3 章の 7 つの条件と、前の値 → table.json（完了判定 e）
    collect.py judge     SPEC 5 章の判定と、道具の対照 → judgement.json（完了判定 f）
    collect.py stack     SPEC 4 章 → stack/stack.json（完了判定 g）
"""
from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gho_common as C  # noqa: E402

sys.path.insert(1, str(C.O1 / "tools"))
import importlib.util  # noqa: E402

_s = importlib.util.spec_from_file_location("gmp_collect", C.O1 / "tools/collect.py")
K = importlib.util.module_from_spec(_s)
_s.loader.exec_module(K)
B, NAMES = K.B, K.NAMES


def ev(name, s):
    r = C.load(C.O / f"eval/{name}_s{s}.json")
    m = r["metrics"]
    return K.diff(m["per_class_ap"], m["AP"], m["AP50"]) | {"AP_raw": m["AP"], "weights_sha256": r["iface_state_sha256"], "mask_view": Path(r["pred_view"]).name}


def check():
    import torch
    import yaml
    out = {}
    ref = K.flat(yaml.safe_load((C.O0 / "runs/G4_s123/config.yaml").read_text()))          # andrew で学習した G4
    code0 = {x.split()[1].split("/m2/")[-1]: x.split()[0] for x in (C.O0 / "runs/G4_s123/code_sha256.txt").read_text().splitlines()}
    for s in C.SEEDS:
        run = f"Gh_s{s}"
        w, ck = C.S / "runs" / run, C.S / "ckpt" / run
        cfg, r = K.flat(yaml.safe_load((w / "config.yaml").read_text())), C.load(w / "t1b_result.json")
        place = {"task_id": C.TASK, "run_name": run, "stage2pilot.ckpt_dir": str(ck)}
        want = ref | place | {"seed": s, "stage2pilot.grasp_pred_train": str(C.S / "maps/view_Gh_train.json"), "stage2pilot.grasp_pred_val": str(C.S / "maps/view_Gh_val.json")}
        d = lambda c: {k: [want.get(k), c.get(k)] for k in sorted(set(want) | set(c)) if want.get(k) != c.get(k)}          # noqa: E731, B023
        vs = [k for k in ref if ref[k] != cfg.get(k)]
        code = {x.split()[1].split("/m2/")[-1]: x.split()[0] for x in (w / "code_sha256.txt").read_text().splitlines()}
        t = {n: torch.load(ck / f"{n}.pth", map_location="cpu") for n in ("epoch-1", "epoch3", "best_t1b")}
        o = {"config_diff_beyond_mask_seed_place": d(cfg), "keys_that_differ_from_G4_s123": vs, "control_lr_changed": list(d({**cfg, "film_lr": cfg["film_lr"] * 1.1})),
             "code_equal_to_G4": all(code[k] == v for k, v in code0.items() if k in code and not k.endswith("run_one.sh")), "code_compared": [k for k in code0 if k in code and not k.endswith("run_one.sh")],
             "init_mAP": r["init_mAP"], "init_equals_detector_only": r["init_mAP"] == C.BASE_AP, "frozen_digest_same": r["frozen_digest_before"] == r["frozen_digest_after"] == C.old_run("G4_s123")["frozen_digest_after"],
             "iface_zero_at_init": all(float(v.abs().max()) == 0 for v in t["epoch-1"]["model"].values()), "iface_changed": K.digest(t["epoch-1"]["model"]) != K.digest(t["epoch3"]["model"]), "added_parameters": sorted(t["epoch3"]["model"]),
             "best_t1b_is_last_epoch": t["best_t1b"]["epoch"] == 3 and K.digest(t["best_t1b"]["model"]) == K.digest(t["epoch3"]["model"]), "weight_abs_max_of_tool_channels": float(t["epoch3"]["model"]["phase_iface.weight"][:, :3].abs().max()),
             "start": (w / "start.txt").read_text().strip(), "end": (w / "end.txt").read_text().strip(), "exit_code": (w / "exit_code.txt").read_text().strip(), "ms_deform_attn_ext": "ms_deform_attn_ext True" in (w / "env_check.txt").read_text(),
             "gpu_memory": next((x for x in (w / "train.log").read_text(errors="ignore").splitlines() if "gpu_max_memory" in x), None),
             "epochs": [{"epoch": e["epoch"] + 1, **{k: v for k, v in K.diff(e["per_class_coco_map"], e["mAP"]).items() if k != "per_class"}} for e in r["per_epoch_eval"]], "final_mAP": r["final_mAP"], "eval_Gh_AP_equals_final": None, "weights_sha256": C.sha256(ck / "epoch3.pth")}
        f = C.O / f"eval/Gh_s{s}.json"
        if f.exists():
            o["eval_Gh_AP_equals_final"] = C.load(f)["metrics"]["AP"] == r["final_mAP"]
        o["ok"] = bool(not o["config_diff_beyond_mask_seed_place"] and o["control_lr_changed"] == ["film_lr"] and o["exit_code"] == "0" and all(o[k] for k in ("code_equal_to_G4", "init_equals_detector_only", "frozen_digest_same", "iface_zero_at_init", "iface_changed", "best_t1b_is_last_epoch", "ms_deform_attn_ext")))
        out[run] = o
        print(run, o["ok"], o["config_diff_beyond_mask_seed_place"], vs, o["start"], o["end"], o["gpu_memory"], "Gh の採点が学習の記録と同じ", o["eval_Gh_AP_equals_final"], [round(e["six"], 5) for e in o["epochs"]], o["weight_abs_max_of_tool_channels"])
    C.write_json(C.O / "records/run_checks.json", out)


def table():
    out = {"task_id": C.TASK, "detector_only": {k: B[k] for k in ("AP", "six", "rest8")} | {"AP50": K.ap50_base()}, "conditions": {}, "previous": {}}
    for c, (w, n) in C.CONDS.items():
        rows = {s: ev(n, s) for s in C.SEEDS}
        assert all(("Gh" if w == "Gh" else "G4") in C.load(C.O / f"eval/{n}_s{s}.json")["iface_state"] for s in C.SEEDS)
        out["conditions"][c] = {"weights": "Gh の最後の epoch（best_t1b.pth と同じ）" if w == "Gh" else "G4 の best_t1b.pth（最後の epoch と同じ）", "seeds": rows, **K.mean(list(rows.values()))}
    for c in ("P4", "P-hand", "G4"):
        rows = K.old(c)
        out["previous"][c] = {"seeds": rows, **K.mean(list(rows.values()))}
    out["previous"]["G→P-sh"] = C.load(C.O1 / "s0/table.json")["conditions"]["G→P-sh"]
    p1 = C.load(C.O1 / "s0/table.json")["conditions"]["G→P"]["seeds"]
    out["reproduction_G→P"] = {s: {"AP_minus_record": out["conditions"]["G→P"]["seeds"][s]["AP_raw"] - p1[str(s)]["AP_raw"], "swap_minus": out["conditions"]["G→P(左右入替)"]["seeds"][s]["AP_raw"] - p1[str(s)]["AP_raw"]} for s in C.SEEDS}
    a, b = C.load(C.O / "eval/Phid_s42.json")["metrics"], C.load(C.O / "eval/Ph_s42.json")["metrics"]
    out["control_identity_mapping_equals_Ph"] = a["AP"] == b["AP"] and all(a["per_class_ap"][k] == b["per_class_ap"][k] for k in NAMES)
    C.write_json(C.O / "table.json", out)
    for g in ("conditions", "previous"):
        for c, v in out[g].items():
            print(c, {q: round(v[q]["mean"], 5) for q in ("six", "rest8", "AP", "AP50")}, {s: round(r["six"], 5) for s, r in v["seeds"].items()})
    print(out["reproduction_G→P"], out["control_identity_mapping_equals_Ph"])


def judge_one(a, b):
    """a・b: seed → 6 クラスの値。SPEC 5 章: 平均の差が 0.003 以上（ちょうどは満たす）、かつ、同じ seed どうしの差が 3 つとも正。"""
    d = [a[s] - b[s] for s in C.SEEDS]
    return {"mean": st.mean(d), "by_seed": d, "mean_ok": bool(st.mean(d) >= 0.003 - C.EPS), "all_positive": all(x > 0 for x in d), "ok": bool(st.mean(d) >= 0.003 - C.EPS and all(x > 0 for x in d))}


def judge():
    t = C.load(C.O / "table.json")["conditions"]
    k = lambda c: {int(s): v["six"] for s, v in t[c]["seeds"].items()}          # noqa: E731
    f = lambda *v: dict(zip(C.SEEDS, v))          # noqa: E731
    out = {"task_id": C.TASK, "rule": "G→P が Gh→Ph より 0.003 以上高く、同じ seed どうしの差が 3 つとも正", "把持の効果と言ってよい": judge_one(k("G→P"), k("Gh→Ph")),
           "controls": {"all_positive": judge_one(f(.013, .013, .013), f(.008, .008, .008))["ok"], "mean_enough_but_one_seed_negative": judge_one(f(.013, .013, .013), f(.005, .005, .0131)), "exactly_0.003": judge_one(f(.013, .013, .013), f(.010, .010, .010))["ok"],
                        "mean_0.0029": judge_one(f(.013, .013, .013), f(.0101, .0101, .0101))["ok"], "expected": [True, False, True, False]}}
    C.write_json(C.O / "judgement.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


def stack():
    """元の契約の s3_stack.py と同じ処理（gmd_eval の道具と設定をそのまま使う）。予測だけを替える。読んだファイルの記録は本契約の置き場に書く。"""
    import gmd_eval as E
    import numpy as np
    E.G.READS = E.G.OLD.READS = C.S / "logs/reads/ghd_reads.jsonl"
    E.G.READS.parent.mkdir(parents=True, exist_ok=True)
    way = C.load(C.O0 / "s0/s0b_select.json")["chosen"]
    assert (way, E.POWER) == ("lr", 0.25)
    va, r, held = E.G.load_ann("val"), E.table_train(), E.held_pred()
    pl = E.pool(held, E.MS.stems_of(va), "excl")
    preds = {"detector": C.S / "preds/a_zero.json.gz", **{f"{n}_s{s}": C.S / f"preds/eval_{n}_s{s}.json.gz" for n in ("P", "Ph") for s in C.SEEDS}}
    jobs, chk = {}, {}
    for n, p in preds.items():
        T = E.MS.Tower(E.G.load_pred(p, n))
        s, lab = E.apply(T, pl, r, way)
        z, _ = E.apply(T, pl, r, way, 0.0)
        jobs |= {f"{n}|before": (va, T.P, T.P["score"]), f"{n}|after": (va, T.P, s), f"{n}|power0": (va, T.P, z)}
        chk[n] = {**E.MS.rescore_check(T, s, lab), "power0_max_abs_score_diff": float(np.abs(z - T.P["score"]).max())}
    ev_ = E.evaluate(jobs, scopes={j: {"all": E.G.VAL_V} for j in jobs}, workers=16)
    v = {k: ev_[k]["all"] for k in jobs}
    Q, d0 = ("six", "rest8", "AP", "AP50"), v["detector|before"]
    m = lambda x, y: {q: x[q] - y[q] for q in Q}          # noqa: E731
    out = {"task_id": C.TASK, "way": "左手と右手の両方", "power": E.POWER, "check": chk, "runs": {n: {"before": m(v[f"{n}|before"], d0), "after": m(v[f"{n}|after"], d0), "after_minus_before": m(v[f"{n}|after"], v[f"{n}|before"]), "power0_minus_before": m(v[f"{n}|power0"], v[f"{n}|before"]),
                                                                                              "after_minus_stacked_detector": m(v[f"{n}|after"], v["detector|after"])} for n in preds}}
    out["mean"] = {n: {w: {q: st.mean(out["runs"][f"{n}_s{s}"][w][q] for s in C.SEEDS) for q in Q} for w in ("before", "after", "after_minus_before", "after_minus_stacked_detector")} for n in ("P", "Ph")}
    rec = C.load(C.O0 / "stage3/stack.json")["runs"]["detector"]["after_minus_detector"]
    out["detector_after_minus_record"] = {q: out["runs"]["detector"]["after"][q] - rec[q] for q in Q}
    t = C.load(C.O / "table.json")["conditions"]
    out["before_minus_table_max"] = max(abs(out["runs"][f"{n}_s{s}"]["before"][q] - t[c]["seeds"][str(s)][q]) for n, c in (("P", "G→P"), ("Ph", "Gh→Ph")) for s in C.SEEDS for q in Q)
    out["power0_max_abs"] = max(abs(x) for o in out["runs"].values() for x in o["power0_minus_before"].values())
    C.write_json(C.O / "stack/stack.json", out)
    print(json.dumps({k: out[k] for k in ("mean", "detector_after_minus_record", "before_minus_table_max", "power0_max_abs")} | {"detector": out["runs"]["detector"]["after"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    import gmd_reads
    gmd_reads.install("collect_" + sys.argv[1])
    {"check": check, "table": table, "judge": judge, "stack": stack}[sys.argv[1]]()
