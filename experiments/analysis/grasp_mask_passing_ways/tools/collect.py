"""段階 0・1・2 の検査、進む条件、集計、判定。本体の .venv、CPU。差はすべて「検出塔だけ」との差で、val の値。丸める前の値で比べる。

    collect.py g1                    G1 と対照の記録 → a/g1.json（完了判定 b）
    collect.py stage0                段階 0 の表 → s0/table.json（完了判定 c）
    collect.py check <run...|all>    設定・学習前の値・凍結部・最後の epoch の検査 → records/run_checks.json（完了判定 d・g）
    collect.py stage1                段階 1 の表と、段階 2 へ進む条件 → stage1/gate.json（完了判定 f、G2）
    collect.py stage2                段階 2 の表 → stage2/table.json
    collect.py judge                 SPEC 5 章の判定と、道具の対照 → judgement.json（完了判定 h）
"""
from __future__ import annotations

import hashlib
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmp_common as C  # noqa: E402

B = C.base()
NAMES = [k for k, v in B["per_class"].items() if v == v and v is not None]
OLD_CONDS = ["P4", "P4-sh", "G4"]
PARAMS = {}


def diff(per_class, ap, ap50=None):
    g = C.groups(per_class)
    d = {"six": g["six"] - B["six"], "rest8": g["rest8"] - B["rest8"], "AP": ap - B["AP"], "per_class": {k: per_class[k] - B["per_class"][k] for k in NAMES}}
    if ap50 is not None:
        d["AP50"] = ap50 - ap50_base()
    return d


def ap50_base():
    return C.load(C.O / "a/zero_now.json")["metrics"]["AP50"]


def ev(name):
    m = C.load(C.O / f"{name}.json")["metrics"]
    return diff(m["per_class_ap"], m["AP"], m["AP50"]) | {"AP_raw": m["AP"]}


def mean(rows):
    """seed ごとの差の並び → 平均と標準偏差（n-1）。"""
    o = {q: {"mean": st.mean(r[q] for r in rows), "sd": st.stdev([r[q] for r in rows]) if len(rows) > 1 else None} for q in ("six", "rest8", "AP", "AP50") if all(q in r for r in rows)}
    return o | {"n": len(rows), "per_class": {k: st.mean(r["per_class"][k] for r in rows) for k in NAMES}}


def old(cond):
    """前の契約の条件の、seed ごとの差（前の契約の記録から。AP50 は前の契約の stage2/table.json）。"""
    t = C.load(C.O0 / "stage2/table.json")["runs"]
    out = {}
    for s in C.SEEDS:
        r = C.old_run(f"{cond}_s{s}")
        out[s] = diff(r["final_per_class_coco_map"], r["final_mAP"]) | {"AP50": t[f"{cond}_s{s}"]["AP50"]}
    return out


def g1():
    z = C.load(C.O / "a/zero_now.json")["metrics"]["AP"]
    out = {"task_id": C.TASK, "zero_mask": {"AP": z, "record": C.BASE_AP, "diff": z - C.BASE_AP}, "G4_with_gt_mask": {}}
    for s in C.SEEDS:
        a, r, w = C.load(C.O / f"a/G4_s{s}_gt.json"), C.old_run(f"G4_s{s}")["final_mAP"], C.load(C.O / f"a/G4_s{s}_swap.json")["metrics"]["AP"]
        out["G4_with_gt_mask"][s] = {"AP": a["metrics"]["AP"], "record": r, "diff": a["metrics"]["AP"] - r, "iface_state_sha256": a["iface_state_sha256"], "control_left_right_swapped_AP": w, "control_minus": w - a["metrics"]["AP"]}
    ok = lambda d: abs(d) < 5e-7          # noqa: E731
    out["zero_mask_by_form"] = {x: {"AP": C.load(p)["metrics"]["AP"], "diff": C.load(p)["metrics"]["AP"] - C.BASE_AP, "trainable_equal": C.load(p)["trainable"]["equal"], "max_output_diff_vs_now": C.load(p).get("diff_vs_ref")} for x in "ABC" if (p := C.O / f"a/zero_{x}.json").exists()}
    out["G1"] = bool(ok(out["zero_mask"]["diff"]) and all(ok(v["diff"]) and abs(v["control_minus"]) > 5e-7 for v in out["G4_with_gt_mask"].values()))
    out["zero_by_form_ok"] = len(out["zero_mask_by_form"]) == 3 and all(ok(v["diff"]) and v["trainable_equal"] for v in out["zero_mask_by_form"].values())
    C.write_json(C.O / "a/g1.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


def stage0():
    out = {"task_id": C.TASK, "detector_only": {k: B[k] for k in ("AP", "six", "rest8")} | {"AP50": ap50_base()}, "conditions": {}}
    for c, f in (("G→P", "P"), ("G→P-sh", "Psh")):
        rows = {s: ev(f"s0/{f}_s{s}") for s in C.SEEDS}
        out["conditions"][c] = {"seeds": rows, **mean(list(rows.values()))}
    for c in OLD_CONDS:
        rows = old(c)
        out["conditions"][c + "（前の契約）"] = {"seeds": rows, **mean(list(rows.values()))}
    a, b = C.load(C.O / "s0/Pid_s42.json")["metrics"], C.load(C.O / "s0/P_s42.json")["metrics"]
    out["control_identity_mapping_equals_P"] = {"AP_identity": a["AP"], "AP_P": b["AP"], "same": a["per_class_ap"] == b["per_class_ap"] or all(a["per_class_ap"][k] == b["per_class_ap"][k] for k in NAMES)}
    C.write_json(C.O / "s0/table.json", out)
    for c, v in out["conditions"].items():
        print(c, {q: round(v[q]["mean"], 5) for q in ("six", "rest8", "AP", "AP50")}, {s: round(r["six"], 5) for s, r in v["seeds"].items()})
    print(out["control_identity_mapping_equals_P"])


def flat(d, pre=""):
    out = {}
    for k, v in d.items():
        out.update(flat(v, pre + k + ".") if isinstance(v, dict) else {pre + k: v})
    return out


def plan():
    return {x.split()[0]: x.split()[1:] for x in (C.O / "plan.txt").read_text().splitlines()}


def config_diff(cfg, run):
    """前の契約の P4_s42 の設定に、この run で変えると決めたもの（渡し方、mask、seed、置き場）だけを当てた期待値との違い。空なら一致。"""
    import yaml
    form, view, seed = plan()[run]
    vd = (C.S if view == "C" else C.S0) / "maps"
    want = flat(yaml.safe_load((C.O0 / "runs/P4_s42/config.yaml").read_text())) | {
        "task_id": C.TASK, "run_name": run, "seed": int(seed), "model_cfg": str(C.O / f"configs/gmp_{form}.py"), "stage2pilot.ckpt_dir": str(C.S / "ckpt" / run),
        "stage2pilot.grasp_pred_train": str(vd / f"view_{view}_train.json"), "stage2pilot.grasp_pred_val": str(vd / f"view_{view}_val.json")}
    n = C.load(C.O / f"records/unit_{form}.json")["n_params"]
    want |= {"stage2pilot.phase_params": n, "stage2pilot.total_trainable": n}
    return {k: [want.get(k), cfg.get(k)] for k in sorted(set(want) | set(cfg)) if want.get(k) != cfg.get(k)}


def digest(m):
    return hashlib.sha256(b"".join(k.encode() + m[k].contiguous().numpy().tobytes() for k in sorted(m))).hexdigest()


def check_one(run):
    import torch
    import yaml
    form, view, seed = plan()[run]
    w, ck = C.S / "runs" / run, C.S / "ckpt" / run
    cfg = flat(yaml.safe_load((w / "config.yaml").read_text()))
    r = C.load(w / "t1b_result.json")
    d, ctl = config_diff(cfg, run), config_diff({**cfg, "film_lr": cfg["film_lr"] * 1.1}, run)
    old_code = {x.split()[1].split("/m2/")[-1]: x.split()[0] for x in (C.O0 / "runs/P4_s42/code_sha256.txt").read_text().splitlines()}
    code = {x.split()[1].split("/m2/")[-1]: x.split()[0] for x in (w / "code_sha256.txt").read_text().splitlines()}
    st0, st1, best = (torch.load(ck / f"{n}.pth", map_location="cpu") for n in ("epoch-1", "epoch3", "best_t1b"))
    last_layer = [k for k in st0["model"] if k == "phase_iface.weight" or "attn.out_proj" in k]
    ep = lambda a, b: ((ck / f"epoch{b}.pth").stat().st_mtime - (ck / f"epoch{a}.pth").stat().st_mtime) / 60          # noqa: E731
    log = (w / "train.log").read_text(errors="ignore")
    start = {x: C.load(C.O / "a/materials_start.json")["materials"] for x in ("m",)}["m"]
    vs = {Path(m["path"]).name: m["sha256"] for m in start}
    o = {"form": form, "view": view, "seed": int(seed), "config_diff": d, "control_lr_changed_detected": set(ctl) - set(d) == {"film_lr"},
         "shared_code_equal_to_previous": all(code[k] == v for k, v in old_code.items() if k.startswith("scripts/") or k.endswith("t_run.py")), "own_code": {k.split("/")[-1]: v for k, v in code.items() if "passing_ways" in k},
         "init_mAP": r["init_mAP"], "init_equals_detector_only": r["init_mAP"] == C.BASE_AP, "frozen_digest_same": r["frozen_digest_before"] == r["frozen_digest_after"] == C.old_run("P4_s42")["frozen_digest_after"],
         "all_names_start_with_phase": all(k.startswith("phase") for k in st0["model"]), "last_layer_zero_at_init": bool(last_layer) and all(float(st0["model"][k].abs().max()) == 0 for k in last_layer), "last_layer": last_layer,
         "added_part_changed": digest(st0["model"]) != digest(st1["model"]), "every_added_param_changed": all(not torch.equal(st0["model"][k], st1["model"][k]) for k in st0["model"]),
         "final_is_last": r["final_epoch"] == 3 == r["best_epoch"] == best["epoch"], "saved_state_is_last_epoch": digest(best["model"]) == digest(st1["model"]), "exit_code": (w / "exit_code.txt").read_text().strip(),
         "host": (w / "host.txt").read_text().strip(), "start": (w / "start.txt").read_text().strip(), "end": (w / "end.txt").read_text().strip(), "minutes_per_epoch_with_eval": [round(ep(a, b), 1) for a, b in ((-1, 0), (0, 1), (1, 2), (2, 3))],
         "gpu_memory": next((x for x in log.splitlines() if "gpu_max_memory" in x), None), "ms_deform_attn_ext": "ms_deform_attn_ext True" in (w / "env_check.txt").read_text(),
         "view_unchanged": view == "C" or (w / "view_sha256.txt").read_text().split()[::2] == [vs[f"view_{view}_{p}.json"] for p in ("train", "val")],
         "preds_sha256": C.sha256(w / "predictions/val_inj_best.json.gz"), "weights_sha256": C.sha256(ck / "best_t1b.pth")}
    o["ok"] = bool(not d and o["exit_code"] == "0" and all(o[k] for k in ("control_lr_changed_detected", "shared_code_equal_to_previous", "init_equals_detector_only", "frozen_digest_same", "all_names_start_with_phase", "last_layer_zero_at_init", "added_part_changed", "final_is_last", "saved_state_is_last_epoch", "ms_deform_attn_ext", "view_unchanged")))
    return o


def done(run):
    p = C.S / "runs" / run / "exit_code.txt"
    return p.exists() and p.read_text().strip() == "0"


def check(names):
    f = C.O / "records/run_checks.json"
    out = C.load(f) if f.exists() else {}
    for n in [x for x in plan() if done(x)] if names == ["all"] else names:
        out[n] = check_one(n)
        print(n, out[n]["ok"], out[n]["config_diff"] or "", out[n]["start"], out[n]["end"], out[n]["minutes_per_epoch_with_eval"], out[n]["gpu_memory"], "全部の重みが動いた", out[n]["every_added_param_changed"])
    own = [o["own_code"] for n, o in out.items()]
    for form in "ABC":
        q = [{k: v for k, v in o["own_code"].items() if not k.startswith("gmp_") or k in ("gmp_run.py", "gmp_model.py", "gmp_view.py", f"gmp_{form}.py")} for o in out.values() if o["form"] == form]
        print(form, "同じ渡し方の run で道具が同じ", all(x == q[0] for x in q), len(q))
    print("全部の run で共通の道具が同じ", all({k: v for k, v in x.items() if k not in ("gmp_A.py", "gmp_B.py", "gmp_C.py")} == {k: v for k, v in own[0].items() if k not in ("gmp_A.py", "gmp_B.py", "gmp_C.py")} for x in own))
    C.write_json(f, out)


def run_values(run):
    """最後の epoch の値と、epoch ごとの値。AP50 は、保存した予測を同じ COCOeval で採点して出す（mAP が記録と同じことを確かめる）。"""
    import gzip

    sys.path.insert(0, str(C.M / "scripts"))
    from stage2pilot import det_metrics as M
    r = C.load(C.S / f"runs/{run}/t1b_result.json")
    with gzip.open(C.S / f"runs/{run}/predictions/val_inj_best.json.gz", "rt") as f:
        p = json.load(f)
    m = M.summary(C.ANN / "instances_val.json", p["results"] if isinstance(p, dict) else p)
    assert abs(m["AP"] - r["final_mAP"]) < 1e-12, (run, m["AP"], r["final_mAP"])
    assert r["final_epoch"] == 3
    return diff(r["final_per_class_coco_map"], r["final_mAP"], m["AP50"]) | {"AP_raw": r["final_mAP"], "epochs": [{"epoch": e["epoch"] + 1, **{k: v for k, v in diff(e["per_class_coco_map"], e["mAP"]).items() if k != "per_class"}} for e in r["per_epoch_eval"]]}


def reaches(x, ref):
    """3.3 節の進む条件・5 章の「上限が上がった」: 今の形の G4 の seed 42 より 0.003 以上高い（ちょうどは満たす）。"""
    return bool(x - ref >= 0.003 - C.EPS)


def stage1():
    ref = old("G4")[42]
    out = {"task_id": C.TASK, "rule": "6 クラスの差が、今の形の G4 の seed 42 より 0.003 以上高い（丸める前の値。ちょうどは満たす）", "G4_s42": ref, "threshold_six": ref["six"] + 0.003, "runs": {}}
    for x in "ABC":
        if done(f"{x}-G_s42"):
            v = run_values(f"{x}-G_s42")
            out["runs"][f"{x}-G"] = v | {"minus_G4_s42": {q: v[q] - ref[q] for q in ("six", "rest8", "AP", "AP50")} | {"per_class": {k: v["per_class"][k] - ref["per_class"][k] for k in NAMES}}, "reaches": reaches(v["six"], ref["six"])}
            for q in ("G4swap", "zero"):
                f = C.O / f"stage1/{x}-G_{q}.json"
                if f.exists():
                    m = C.load(f)["metrics"]
                    out["runs"][f"{x}-G"]["with_" + q] = {k: z for k, z in diff(m["per_class_ap"], m["AP"], m["AP50"]).items() if k != "per_class"} | {"changed": m["AP"] != v["AP_raw"]}
    out["advance"] = [x for x in "AB" if out["runs"].get(f"{x}-G", {}).get("reaches")]
    out["G2"] = bool(out["advance"])
    out["controls"] = {"diff_0.0029": reaches(0.0179 + 0.0029, 0.0179), "diff_0.003": reaches(0.0179 + 0.003, 0.0179), "expected": [False, True]}
    C.write_json(C.O / "stage1/gate.json", out)
    print("今の形 G4 seed 42", {q: round(ref[q], 5) for q in ("six", "rest8", "AP", "AP50")}, "進む線", round(out["threshold_six"], 5))
    for k, v in out["runs"].items():
        print(k, {q: round(v[q], 5) for q in ("six", "rest8", "AP", "AP50")}, "G4 との差", round(v["minus_G4_s42"]["six"], 5), v["reaches"], [round(e["six"], 5) for e in v["epochs"]], v.get("with_G4swap"), v.get("with_zero"))
    print("進む", out["advance"], out["controls"])


def stage2():
    out = {"task_id": C.TASK, "detector_only": {k: B[k] for k in ("AP", "six", "rest8")} | {"AP50": ap50_base(), "per_class": B["per_class"]}, "conditions": {}}
    for x in "AB":
        for c in ("P", "sh"):
            rows = {s: run_values(f"{x}-{c}_s{s}") for s in C.SEEDS if done(f"{x}-{c}_s{s}")}
            if rows:
                out["conditions"][f"{x}-{c}"] = {"seeds": rows, **mean(list(rows.values()))}
    for c in OLD_CONDS:
        rows = old(c)
        out["conditions"][c] = {"previous_contract": True, "seeds": rows, **mean(list(rows.values()))}
    C.write_json(C.O / "stage2/table.json", out)
    for c, v in out["conditions"].items():
        print(c, v["n"], {q: (round(v[q]["mean"], 5), v[q]["sd"] and round(v[q]["sd"], 5)) for q in ("six", "rest8", "AP", "AP50")}, {s: round(r["six"], 5) for s, r in v["seeds"].items()})


def judge_one(p, sh, p4):
    """p・sh・p4: seed → {six, rest8}（検出塔だけとの差）。SPEC 5 章の「成果が出た」と「今の形より良い」。"""
    m = lambda v, q: st.mean(v[s][q] for s in C.SEEDS)          # noqa: E731

    def pair(a, b):
        d = [a[s]["six"] - b[s]["six"] for s in C.SEEDS]
        return {"mean": st.mean(d), "by_seed": d, "ok": bool(st.mean(d) >= 0.003 - C.EPS and all(x > 0 for x in d))}
    c1 = {"mean": m(p, "six"), "by_seed": [p[s]["six"] for s in C.SEEDS], "ok": bool(m(p, "six") >= 0.010 - C.EPS)}
    c2, c3 = pair(p, sh), {"mean": m(p, "rest8"), "by_seed": [p[s]["rest8"] for s in C.SEEDS], "ok": bool(m(p, "rest8") >= -0.003 - C.EPS)}
    now = pair(p, p4)
    fail = [k for k, c in (("1", c1), ("2", c2), ("3", c3)) if not c["ok"]]
    return {"成果が出た": not fail, "満たさない条件": fail, "1_検出塔だけより0.010以上": c1, "2_別のフレームより0.003以上で3つとも正": c2, "3_ほかの8クラス": c3, "今の形より良い": now["ok"], "P4との差": now}


def judge():
    s0, g, s2f = C.load(C.O / "s0/table.json")["conditions"], C.load(C.O / "stage1/gate.json"), C.O / "stage2/table.json"
    k = lambda d: {int(s): v for s, v in d["seeds"].items()}          # noqa: E731
    p4 = old("P4")
    out = {"task_id": C.TASK, "上限が上がった": {x: {"six": v["six"], "minus_G4_s42": v["minus_G4_s42"]["six"], "ok": v["reaches"]} for x, v in g["runs"].items()}, "G→P": judge_one(k(s0["G→P"]), k(s0["G→P-sh"]), p4)}
    s2 = C.load(s2f)["conditions"] if s2f.exists() else {}
    for x in "AB":
        a, b = s2.get(f"{x}-P"), s2.get(f"{x}-sh")
        if x not in g["advance"]:
            out[f"{x}-P"] = "測っていない（段階 1 で進む条件を満たさなかった）"
        elif not a or not b or a["n"] < 3 or b["n"] < 3:
            out[f"{x}-P"] = "判定しない（seed 3 つの値が揃っていない）"
        else:
            out[f"{x}-P"] = judge_one(k(a), k(b), p4)
    f = lambda v: {s: {"six": x, "rest8": 0.0} for s, x in zip(C.SEEDS, v)}          # noqa: E731
    good, one_neg = judge_one(f([.02, .02, .02]), f([.01, .01, .01]), f([.01, .01, .01])), judge_one(f([.02, .02, .02]), f([.005, .005, .0201]), f([.005, .005, .0201]))
    edge = judge_one(f([.010, .010, .010]), f([.007, .007, .007]), f([.007, .007, .007]))
    out["controls"] = {"all_positive": [good["成果が出た"], good["今の形より良い"]], "mean_enough_but_one_seed_negative": [one_neg["成果が出た"], one_neg["今の形より良い"]], "its_mean_diff": one_neg["2_別のフレームより0.003以上で3つとも正"]["mean"],
                       "exactly_on_the_line": [edge["成果が出た"], edge["今の形より良い"]], "expected": [[True, True], [False, False], [True, True]]}
    C.write_json(C.O / "judgement.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    c = sys.argv[1]
    check(sys.argv[2:]) if c == "check" else {"g1": g1, "stage0": stage0, "stage1": stage1, "stage2": stage2, "judge": judge}[c]()
