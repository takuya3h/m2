"""完了判定 f・g の検査と対照（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC 完了判定 f・g）。本体の .venv。

perturb  （GPU）空振りでないこと（f）: 型ごとに W1・seed 42 で、界面の零初期化の層（DPReceiver.iface_last_params）を乱数
         （標準正規 × 0.05、生成器の種 1234。dp_train の陽性対照と同じ）にすると、入力のある腕（pred_noCF）で val の値が変わる。
         空の腕も並べる（concat の零入力とトークン 0 個では変わらず、FiLM は偏りの項で変わる見込み）
check    完了した腕の run のすべて（smoke を除く）で
         f: 学習前の val の macro Jaccard が同じ seed の工程塔単独の選んだ値と一致し、logit の差の最大が 0
         g: 学ぶ名前の集合が学習範囲の定義と一致し（scope_report の equal）、範囲の外の重みの hash が学習の前後で一致。
            空振りでないこと: 範囲の外を一つ混ぜた集合では一致しない（scope_report の equal_with_one_outside_mixed が偽）

    .venv/bin/python …/fg_controls.py perturb|check
"""
from __future__ import annotations

import argparse
import json

import arm_train as A
import dt_common as D
import select_runs as SR
import torch
import yaml


def cmd_perturb(_):
    D.seed_all(42)
    fold = D.fold()
    feats = D.load_features(D.PT_CACHE, fold["val"])
    groups = D.read_json(D.ANALYSIS / "phase_groups.json")
    ck = A.tower_ckpt(42)
    out = {"tower_ckpt": ck, "scope": "W1", "seed": 42, "perturb_scale": 0.05, "generator_seed": 1234, "rows": []}
    for t in A.TYPES:
        for arm in ("pred_noCF", "empty"):
            sig = A.Sig(t, arm, "val")
            val = A.make_data(D.sequences(fold["val"]), feats, sig)
            head, _ = A.load_head(ck, 42)
            torch.manual_seed(42)
            model = A.build(t, head, sig.dim)
            A.T.apply_scope(model, "W1")
            m0, _, l0 = A.evaluate(model, val, groups)
            names = {id(p): n for n, p in model.named_parameters()}
            last = [names[id(p)] for p in model.iface_last_params()]
            with torch.no_grad():
                g = torch.Generator().manual_seed(1234)
                for p in model.iface_last_params():
                    p.copy_((torch.randn(p.shape, generator=g) * 0.05).to(p.device))
            m1, _, l1 = A.evaluate(model, val, groups)
            diff = max(float((l1[v] - l0[v]).abs().max()) for v in l0)
            out["rows"].append({"type": t, "arm": arm, "perturbed_params": last, "identity_jaccard": m0["macro_jaccard"],
                                "perturbed_jaccard": m1["macro_jaccard"], "max_abs_logit_diff": diff,
                                "changed": diff > 0})
            print(t, arm, round(m0["macro_jaccard"], 6), round(m1["macro_jaccard"], 6), f"{diff:.3g}", flush=True)
    out["input_arms_all_changed"] = all(r["changed"] for r in out["rows"] if r["arm"] == "pred_noCF")
    D.write_json(D.ANALYSIS / "f_perturb_control.json", out)
    print(json.dumps({"input_arms_all_changed": out["input_arms_all_changed"]}))


def cmd_check(_):
    tower = D.read_json(D.ANALYSIS / "tower_selection.json")["final"]["seeds"]
    rows = []
    for r in SR.collect():
        if r["key"][0] != "arm":
            continue
        cfg = yaml.safe_load((D.Path(r["exp_dir"]) / "config.yaml").read_text())
        sc = cfg["scope_check"]
        tv = tower[str(r["seed"])]["val"]
        rows.append({"run": D.Path(r["exp_dir"]).name, "f_init_equal": r["init_val"] == tv, "f_init_diff": r["init_diff"],
                     "g_names_equal": sc["equal"], "g_mixed_equal": sc["equal_with_one_outside_mixed"],
                     "g_outside_unchanged": r["outside_unchanged"]})
    f_ok = all(x["f_init_equal"] and x["f_init_diff"] == 0.0 for x in rows)
    g_ok = all(x["g_names_equal"] and x["g_outside_unchanged"] for x in rows)
    g_ctl = not any(x["g_mixed_equal"] for x in rows)
    out = {"n_runs": len(rows), "f_all_ok": f_ok, "g_all_ok": g_ok, "g_control_mixed_never_equal": g_ctl,
           "f_fail": [x["run"] for x in rows if not (x["f_init_equal"] and x["f_init_diff"] == 0.0)],
           "g_fail": [x["run"] for x in rows if not (x["g_names_equal"] and x["g_outside_unchanged"])],
           "max_init_diff": max((x["f_init_diff"] for x in rows), default=None)}
    D.write_json(D.ANALYSIS / "fg_check.json", out)
    print(json.dumps(out, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("perturb")
    sub.add_parser("check")
    a = ap.parse_args()
    {"perturb": cmd_perturb, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    main()
