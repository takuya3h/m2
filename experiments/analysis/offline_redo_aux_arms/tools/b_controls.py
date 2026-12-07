"""Task B: 口の対照（SPEC §4、§9 の完了判定 b〜g）。本体の .venv。G2 の材料。

    b_controls.py default  --out $OUT/b_default.json      b: 既定（因果）の道で各群の元の run を一本ずつ回し直し、4 epoch 目の値を記録と比べる
    b_controls.py head     --out $OUT/b_head.json         c: TO42 単独の val の値、d: 未来への応答
    b_controls.py arms     --out $OUT/b_arms.json         e: 恒等性と射影の乱数化、f: 学ぶパラメータ、g: 読む信号の要約値（全腕・全 run）
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import oa_common as A
import torch
import yaml
from stage2pilot import common as C
from stage2pilot import dp_train as T

DRESSING = "dressing"
# §4 の既定の道の確かめの run（群ごとに一本）
DEFAULT_PICK = {
    "1": {"type": "GA", "arm": "empty", "scope": "W1"},
    "2": {"type": "D2", "arm": "vlm_ko", "scope": "W1"},
    "3": {"type": "GR", "arm": "DGH-noCF", "scope": "W1", "N": "10", "L": "1"},
    "4": {"type": "D1-L1", "arm": "pred_noCF", "scope": "W1"},
}


def six(per_class, present):
    return float(np.mean([per_class[n] for n in present if n != DRESSING]))


def present_phases():
    names = C.phase_names()
    ys = np.concatenate([y for _, _, y in C.phase_sequences(C.fold_a()["val"])])
    return [names[c] for c in range(len(names)) if (ys == c).any()]


def three(m, present):
    return {"six": six(m["phase_per_class_jaccard"], present), "seven": m["phase_jaccard"], "acc": m["phase_accuracy"]}


def pick(sets, g):
    want = DEFAULT_PICK[g]
    hits = [r for r in sets[g] if all(A.arm_key(r["argv"])[k] == v for k, v in want.items())]
    assert len(hits) == 1, (g, [h["exp_id"] for h in hits])
    return hits[0]


def run_dp(argv, gpu, log):
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(gpu), "WANDB_MODE": "offline", "PYTHONPATH": str(A.ROOT / "src")}
    with open(log, "w") as f:
        return subprocess.Popen([sys.executable, str(A.DP_TRAIN), *argv], cwd=A.ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)


def exp_dir_from_log(log):
    for ln in Path(log).read_text().splitlines():
        if ln.startswith("DP_RUN_COMPLETE "):
            return Path(ln.split()[1])
    return None


def cmd_default(a):
    sets = A.collect()
    present = present_phases()
    logs = A.O / "b_default/logs"
    logs.mkdir(parents=True, exist_ok=True)
    procs = {}
    for i, g in enumerate(sorted(DEFAULT_PICK)):
        r = pick(sets, g)
        argv = A.new_argv(r["argv"], prefix_tag="b_", head="default")
        procs[g] = (r, argv, time.time(), run_dp(argv, i % 2, logs / f"g{g}.log"))
    out = {"present_phases": present, "groups": {}}
    for g, (r, argv, t0, p) in procs.items():
        rc = p.wait()
        wall = time.time() - t0
        d = exp_dir_from_log(logs / f"g{g}.log")
        row = {"orig": r["exp_id"], "argv": argv, "rc": rc, "wall_seconds": wall, "new": None if d is None else d.name}
        if d is not None:
            new = json.loads((d / "metrics_ep4.json").read_text()) if (d / "metrics_ep4.json").exists() else None
            if new is None:                                   # 群 1 は --fixed-epochs 4（記録は metrics.json）
                new = A.orig_metrics(d, 4)
            old = A.orig_metrics(r["dir"], 4)
            nv, ov = three(new, present), three(old, present)
            row.update(new_values=nv, orig_values=ov, equal={k: nv[k] == ov[k] for k in nv})
            shifted = {k: v + 1e-6 for k, v in ov.items()}
            row["positive_control_shifted_1e-6_equal"] = {k: nv[k] == shifted[k] for k in nv}
            nm, om = json.loads((d / "metrics.json").read_text()), json.loads((Path(r["dir"]) / "metrics.json").read_text())
            row.update(new_elapsed_seconds=nm["elapsed_seconds"], orig_elapsed_seconds=om["elapsed_seconds"],
                       time_ratio=nm["elapsed_seconds"] / om["elapsed_seconds"],
                       eval_protocol=nm.get("eval_recipe", {}).get("test_cfg", {}).get("inference_protocol"))
        out["groups"][g] = row
    out["all_equal"] = all(all(v["equal"].values()) for v in out["groups"].values() if "equal" in v)
    out["positive_detects"] = all(not any(v["positive_control_shifted_1e-6_equal"].values())
                                  for v in out["groups"].values() if "equal" in v)
    A.write_json(a.out, out)
    print(json.dumps({g: (v.get("equal"), v.get("time_ratio"), v["rc"]) for g, v in out["groups"].items()}, ensure_ascii=False),
          out["all_equal"], out["positive_detects"])


@torch.no_grad()
def head_eval(head, names):
    from egosurgery.metrics.phase import PhaseEvaluator
    feats = C.load_features()
    ev = PhaseEvaluator(num_classes=len(names), class_names=names)
    for video, frames, labels in C.phase_sequences(C.fold_a()["val"]):
        x = torch.from_numpy(np.stack([feats[f] for f in frames])).cuda()
        ev.update(head(x.T[None])[-1][0].argmax(0).cpu().numpy(), labels, video_id=video)
    return ev.compute()


def load_head(ckpt, offline):
    T.HEAD.update(ckpt=None if ckpt is None else str(ckpt), offline=offline)
    h = T.load_receiver_head("cuda")
    T.HEAD.update(ckpt=None, offline=False)
    return h


def cmd_head(a):
    torch.backends.cudnn.deterministic = True
    names = C.phase_names()
    rec = json.loads(A.PTOWER_COMPARE.read_text())["rows"]["TO_42"]
    rec_pc = json.loads((A.TO42_RUN / "per_class_ap.json").read_text())
    rec_m = json.loads((A.TO42_RUN / "metrics.json").read_text())
    off = load_head(A.TO42_CKPT, True)
    r_off = head_eval(off, names)
    r_causal_form = head_eval(load_head(A.TO42_CKPT, False), names)
    base = load_head(None, False)
    r_base = head_eval(base, names)
    c = {"to42_alone": {"phase_jaccard": r_off["phase_jaccard"], "phase_accuracy": r_off["phase_accuracy"],
                        "per_class": r_off["phase_per_class_jaccard"]},
         "record_ptower_compare_TO_42": {"phase_jaccard": rec["phase_jaccard"], "phase_accuracy": rec["phase_accuracy"]},
         "record_to42_run_metrics": {"phase_jaccard": rec_m.get("phase_jaccard"), "phase_accuracy": rec_m.get("phase_accuracy")},
         "record_per_class": rec_pc,
         "jaccard_equal": r_off["phase_jaccard"] == rec["phase_jaccard"],
         "accuracy_equal": r_off["phase_accuracy"] == rec["phase_accuracy"],
         "per_class_equal": {k: r_off["phase_per_class_jaccard"][k] == rec_pc[k] for k in rec_pc},
         "positive_to42_weights_causal_form": {"phase_jaccard": r_causal_form["phase_jaccard"],
                                               "differs": r_causal_form["phase_jaccard"] != rec["phase_jaccard"]},
         "positive_default_head": {"phase_jaccard": r_base["phase_jaccard"],
                                   "equals_0.7762185528074379": r_base["phase_jaccard"] == 0.7762185528074379}}
    # d: 未来への応答。val の動画 09 の特徴列で、t0 より後だけ／前だけを変える
    feats = C.load_features()
    video, frames, _ = C.phase_sequences(["09"])[0]
    x = torch.from_numpy(np.stack([feats[f] for f in frames])).cuda()
    t0 = len(frames) // 2
    g = torch.Generator(device="cpu").manual_seed(0)
    noise = torch.randn(x.shape, generator=g).cuda()
    xf, xp = x.clone(), x.clone()
    xf[t0 + 1:] += noise[t0 + 1:]
    xp[:t0] += noise[:t0]
    heads = {"offline_TO42": off, "causal_default": base, "causal_form_TO42": load_head(A.TO42_CKPT, False)}
    d = {"video": video, "T": len(frames), "t0": t0}
    with torch.no_grad():
        for n, h in heads.items():
            o = h(x.T[None])[-1][0, :, t0]
            d[n] = {"after_t0_changed_max_abs": float((h(xf.T[None])[-1][0, :, t0] - o).abs().max()),
                    "before_t0_changed_max_abs": float((h(xp.T[None])[-1][0, :, t0] - o).abs().max())}
    d["offline_responds_to_future"] = d["offline_TO42"]["after_t0_changed_max_abs"] > 0
    d["causal_ignores_future"] = d["causal_default"]["after_t0_changed_max_abs"] == 0.0 and \
        d["causal_form_TO42"]["after_t0_changed_max_abs"] == 0.0
    d["both_respond_to_past"] = all(d[n]["before_t0_changed_max_abs"] > 0 for n in heads)
    out = {"c": c, "d": d}
    A.write_json(a.out, out)
    print(json.dumps({"c_jaccard": (r_off["phase_jaccard"], rec["phase_jaccard"], c["jaccard_equal"]),
                      "c_per_class_all_equal": all(c["per_class_equal"].values()),
                      "c_pos": (c["positive_to42_weights_causal_form"], c["positive_default_head"]), "d": d}, ensure_ascii=False))


def set_globals(argv):
    """dp_train の main と同じ大域の値を、本契約の run の引数から置く。"""
    T.GRASP_DIR = A.opt(argv, "--grasp-signal-dir")
    T.GRASP_PRED_DIR = A.opt(argv, "--grasp-pred-dir")
    T.GRASP_NO_FLAG = "--grasp-no-flag" in argv
    T.VLM_DIR = A.opt(argv, "--vlm-dir")
    T.GR.update(dir=A.opt(argv, "--gr-dir"), N=None if A.opt(argv, "--gr-N") is None else int(A.opt(argv, "--gr-N")),
                L=None if A.opt(argv, "--gr-L") is None else int(A.opt(argv, "--gr-L")))
    T.HEAD.update(ckpt=A.opt(argv, "--head-ckpt"), offline="--head-offline" in argv)


def orig_trainable(cfg):
    """元の run の学ぶパラメータの名前の集合と数（W2・W3 は scope_check、W1 は optim_groups か trainable）。"""
    if "scope_check" in cfg:
        names = cfg["scope_check"]["trainable_names"]
    elif "optim_groups" in cfg:
        names = [n for grp in cfg["optim_groups"] for n in grp["names"]]
    elif "trainable" in cfg:
        names = cfg["trainable"]["trainable_names"]
    else:
        return None, None
    n_params = sum(grp["n_params"] for grp in cfg["optim_groups"]) if "optim_groups" in cfg else None
    return sorted(names), n_params


def cmd_arms(a):
    torch.backends.cudnn.deterministic = True
    sets = A.collect()
    names = C.phase_names()
    split = C.fold_a()
    feats = C.load_features()
    to42 = load_head(A.TO42_CKPT, True)
    combos, out_e, out_f, out_g = {}, {}, {}, {}
    for g, runs in sets.items():
        for r in runs:
            if A.omitted(g, r["argv"]):
                continue
            k = A.arm_key(r["argv"])
            combos.setdefault((g, k["type"], k["arm"], k["N"], k["L"], k["inst_variant"]), []).append(r)
    pert_file = None
    for (g, t, arm, n, L, iv), runs in sorted(combos.items(), key=lambda kv: str(kv[0])):
        argv = A.new_argv(runs[0]["argv"])
        set_globals(argv)
        variant = iv or "literal"
        sig_va = T.Signals(t, arm, "val", variant)
        sig_tr = T.Signals(t, arm, "train", variant)
        key = f"g{g}:{t}:{arm}" + (f":N{n}L{L}" if n else "") + (f":{iv}" if iv else "")
        # e: 恒等性（学習前の出力 = TO42 単独）と、零初期化の層を N(0, 0.05²) にしたときの変化
        torch.manual_seed(0)
        model = T.DPReceiver(to42, T.TYPES[t][0], sig_va.dim, **sig_va.model_kwargs()).cuda()
        data = T.build_data(split["val"], sig_va, feats, "cuda")
        ident = T.max_logit_diff(model, to42, data)
        res, _ = T.evaluate(model, data, names)
        zero_input = all(float(s.abs().max()) == 0.0 if s.numel() else True for _, _, s, _, _ in data)
        pm = copy.deepcopy(model)
        with torch.no_grad():
            gen = torch.Generator().manual_seed(1234)
            for p in pm.iface_last_params():
                p.copy_((torch.randn(p.shape, generator=gen) * 0.05).to(p.device))
        pert = T.max_logit_diff(pm, to42, data)
        out_e[key] = {"identity_max_abs_logit_diff": ident, "identity_jaccard": res["phase_jaccard"],
                      "perturbed_max_abs_logit_diff": pert, "input_all_zero": zero_input,
                      "perturbed_params": [nm for nm, p in pm.named_parameters() if any(p is q for q in pm.iface_last_params())]}
        # g: 読む信号の要約値（dp_train の Signals が本契約の引数で開くファイル）と、元の run の config の記録
        files_new = {"signals_train": sig_tr.files(), "signals_val": sig_va.files()}
        for r in runs:
            cfg = yaml.safe_load((Path(r["dir"]) / "config.yaml").read_text())
            same = all([f["sha256"] for f in files_new[p]] == [f["sha256"] for f in cfg[p]] for p in files_new)
            out_g[r["exp_id"]] = {"equal": same, "n_files": sum(len(cfg[p]) for p in files_new),
                                  "new": {p: [f["sha256"] for f in files_new[p]] for p in files_new}}
            if pert_file is None and files_new["signals_val"]:
                pert_file = files_new["signals_val"][0]["path"]
            # f: 学習範囲ごとの受け取り手の側の学ぶパラメータ（名前の集合と数）
            sc = A.arm_key(r["argv"])["scope"]
            torch.manual_seed(0)
            fm = T.DPReceiver(copy.deepcopy(to42), T.TYPES[t][0], sig_tr.dim, **sig_tr.model_kwargs())
            T.apply_scope(fm, sc)
            rep = T.scope_report(fm, sc)
            names_new = rep["trainable_names"]
            n_new = int(sum(p.numel() for p in fm.parameters() if p.requires_grad))
            names_old, n_old = orig_trainable(cfg)
            dropped = [x for x in names_new if not x.endswith(".bias")][:1]
            out_f[r["exp_id"]] = {"scope": sc, "n_names_new": len(names_new), "n_names_orig": None if names_old is None else len(names_old),
                                  "names_equal": names_old == names_new, "n_params_new": n_new, "n_params_orig": n_old,
                                  "n_params_equal": None if n_old is None else n_old == n_new,
                                  "receiver_trainable_new": rep["n_receiver_trainable"],
                                  "positive_one_dropped_equal": names_old == sorted(set(names_new) - set(dropped))}
        del sig_va, sig_tr
    # g の陽性対照: 1 バイト変えた写しの要約値は記録と一致しない
    scratch = A.O / "b_arms_scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    src = Path(pert_file)
    dst = scratch / ("onebyte_" + src.name)
    b = bytearray(src.read_bytes())
    b[len(b) // 2] ^= 0x01
    dst.write_bytes(bytes(b))
    pos_g = {"file": str(src), "orig_sha256": A.sha256(src), "flipped_sha256": A.sha256(dst)}
    pos_g["detected"] = pos_g["orig_sha256"] != pos_g["flipped_sha256"]
    dst.unlink()
    out = {"e": out_e, "f": out_f, "g": out_g, "g_positive": pos_g,
           "summary": {"n_combos": len(out_e), "n_runs": len(out_f),
                       "e_identity_all_zero": all(v["identity_max_abs_logit_diff"] == 0.0 for v in out_e.values()),
                       "e_perturb_changes_with_input": all(v["perturbed_max_abs_logit_diff"] > 0 for v in out_e.values()
                                                           if not v["input_all_zero"]),
                       "e_zero_input_arms": {k: v["perturbed_max_abs_logit_diff"] for k, v in out_e.items() if v["input_all_zero"]},
                       "f_names_all_equal": all(v["names_equal"] for v in out_f.values()),
                       "f_n_params_all_equal": all(v["n_params_equal"] in (True, None) for v in out_f.values()),
                       "f_n_params_compared": sum(v["n_params_equal"] is not None for v in out_f.values()),
                       "f_positive_detects": all(not v["positive_one_dropped_equal"] for v in out_f.values()),
                       "g_all_equal": all(v["equal"] for v in out_g.values()), "g_positive_detects": pos_g["detected"]}}
    A.write_json(a.out, out)
    print(json.dumps(out["summary"], ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["default", "head", "arms"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    {"default": cmd_default, "head": cmd_head, "arms": cmd_arms}[a.cmd](a)


if __name__ == "__main__":
    main()
