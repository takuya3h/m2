"""段階 3 の工程塔（SPEC 4.2）。本体の .venv。前の契約の c_run.py・arm_train.py を、変えずに読み込んで置き場だけを替える。

    s3_phase.py build now|p4                             信号の npz を作る（P4-<seed>-vec・-rt、NOW-vec・-rt は今の信号の写し）→ 保存先 phase/signals
    s3_phase.py arm --type D1-L2 --arm P4-42-rt --mult 10 --seed 42     1 本
    s3_phase.py queue --which now|p4 [--gpus 0,1 --slots 6]    今の側の 6 本 / P4 の 18 本
    s3_phase.py report                                   stage3/phase.json（完了判定 l）
"""
import os
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402
import gmd_reads  # noqa: E402

sys.path.insert(0, str(C.M / "experiments/analysis/gt_holder_det_rescore/oracle/tools"))
import c_run as CR  # noqa: E402
import numpy as np  # noqa: E402

D = CR.D
CR.SIG = C.S / "phase/signals"
D.O = C.S / "phase"
D.TASK_ID = CR.TASK = C.TASK
F18 = C.PILOT / "T-2026-10-18-stage2-pilot-folda/signals/final"
TYPES = {"D1-L2": ("rt", "D0-RT"), "D2": ("vec", "D0")}
DETS = [int(x) for x in os.environ.get("GMD_DETS", "").split(",") if x] or C.SEEDS          # 信号の揃った検出塔の seed だけを先に回すとき GMD_DETS=42,123
NOW = {"D1-L2": [0.9483359495765796, 0.8676300368322064, 0.9320660453434148], "D2": [0.9329284310769947, 0.878069195699028, 0.8940615211172577]}


def arms():
    return [(t, a, s) for t, (k, _) in TYPES.items() for a in [f"P4-{x}-{k}" for x in DETS] + [f"NOW-{k}"] for s in C.SEEDS]


def build(which):
    CR.SIG.mkdir(parents=True, exist_ok=True)
    rec = {}
    for part in ("train", "val"):
        z = {n: np.load(F18 / f"{n}_{part}.npz") for n in ("D0", "D0-RT")}
        ids = [str(f) for f in z["D0"]["frame_ids"]]
        C.no_test(ids)
        for k, n in (("vec", "D0"), ("rt", "D0-RT")):
            assert [str(f) for f in z[n]["frame_ids"]] == ids
            if which == "now":
                np.savez(CR.SIG / f"NOW-{k}_{part}.npz", frame_ids=np.asarray(ids), x=z[n]["x"])
        if which == "now":
            continue
        for s in DETS:
            ps = sorted((C.S / "phase/raw").glob(f"P4_s{s}_{part}_*of*.npz"), key=lambda p: int(p.stem.split("_")[-1].split("of")[0]))
            zs = [np.load(p) for p in ps]
            f = [str(x) for q in zs for x in q["frame_ids"]]
            assert len(f) == len(set(f)) == C.PART_N[part] and set(f) == set(ids), (s, part, len(f))
            o = {x: i for i, x in enumerate(f)}
            o = [o[x] for x in ids]
            for k, n in (("vec", "d0"), ("rt", "rt")):
                x = np.concatenate([q[n] for q in zs])[o]
                np.savez(CR.SIG / f"P4-{s}-{k}_{part}.npz", frame_ids=np.asarray(ids), x=x)
                y = z["D0" if k == "vec" else "D0-RT"]["x"]
                rec[f"P4-{s}-{k}_{part}"] = {"shape": list(x.shape), "sha256": C.sha256(CR.SIG / f"P4-{s}-{k}_{part}.npz"), "mean_abs_diff_from_now": float(np.abs(x - y).mean()), "corr_with_now": float(np.corrcoef(x.ravel(), y.ravel())[0, 1])}
    if rec:
        f = C.O / "stage3/signals.json"
        C.write_json(f, (C.load(f) if f.exists() else {}) | rec)
        print(rec)


def queue(gpus, slots, which):
    logs = C.S / "logs/phase"
    logs.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1", "CUDA_DEVICE_ORDER": "PCI_BUS_ID"}
    free, todo, act, t0 = [g for _ in range(slots) for g in gpus.split(",")], [x for x in arms() if x[1].startswith("NOW") == (which == "now")], {}, time.time()
    while todo or act:
        while todo and free:
            t, a, s = todo.pop(0)
            g = free.pop(0)
            fh = open(logs / f"{t}_{a}_s{s}.log", "w")
            act[(t, a, s)] = (subprocess.Popen([sys.executable, __file__, "arm", "--type", t, "--scope", "W1", "--arm", a, "--mult", "10", "--seed", str(s)], stdout=fh, stderr=subprocess.STDOUT, env={**env, "CUDA_VISIBLE_DEVICES": g}), g)
            time.sleep(1.5)                                  # 実験の番号の取り合いを避ける
        for k, (p, g) in list(act.items()):
            if p.poll() is not None:
                print(k, "rc", p.returncode, round(time.time() - t0), flush=True)
                free.append(g)
                del act[k]
        time.sleep(1)
    print("[phase] DONE", flush=True)


def report():
    import yaml
    R = {}
    for d in sorted((D.O / "runs/phase1").glob("dt_arm_*")):
        m, c = C.load(d / "metrics.json"), yaml.safe_load((d / "config.yaml").read_text())
        if "phase_jaccard" not in m:
            continue
        h = [x["macro_jaccard"] for x in C.load(d / "logs/history.json")]
        R[(c["type"], c["arm"], int(c["seed"]))] = {"val": m["phase_jaccard"], "best_epoch": m["best_epoch"], "last10": st.mean(h[-10:]), "epochs": len(h) - 1, "init_diff": m["init_max_abs_logit_diff_vs_tower"], "outside_unchanged": m["outside_unchanged"],
                                                    "mult": c["mult"], "per_class": {p: v["jaccard"] for p, v in m["val"]["per_class"].items()}, "frame_accuracy": m["val"]["frame_accuracy"], "name": d.name}
    miss = [k for k in arms() if k not in R]
    out = {"task_id": C.TASK, "missing": [list(k) for k in miss], "types": {}}
    for t, (k, _) in TYPES.items():
        now = [R[(t, f"NOW-{k}", s)] for s in C.SEEDS if (t, f"NOW-{k}", s) in R]
        p4 = {x: [R[(t, f"P4-{x}-{k}", s)] for s in C.SEEDS if (t, f"P4-{x}-{k}", s) in R] for x in C.SEEDS}
        al = [r for v in p4.values() for r in v]
        ph = list(now[0]["per_class"]) if now else []
        ph = sorted(ph, key=lambda p: p != "hemostasis")
        mean = lambda rs, q: st.mean(r[q] for r in rs) if rs else None          # noqa: E731
        out["types"][t] = {"now_recorded": NOW[t], "now_rerun": now, "rerun_minus_recorded": [r["val"] - v for r, v in zip(now, NOW[t])], "p4": {str(x): v for x, v in p4.items()},
                           "mean": {"now": mean(now, "val"), "p4": mean(al, "val"), "now_last10": mean(now, "last10"), "p4_last10": mean(al, "last10"), "now_acc": mean(now, "frame_accuracy"), "p4_acc": mean(al, "frame_accuracy"),
                                    "p4_by_detector_seed": {str(x): mean(v, "val") for x, v in p4.items()}},
                           "per_phase": {p: {"now": st.mean(r["per_class"][p] for r in now), "p4": st.mean(r["per_class"][p] for r in al)} for p in ph} if al else {}}
        x = out["types"][t]
        print(t, x["mean"], "再現の差", x["rerun_minus_recorded"], {p: (round(v["now"], 4), round(v["p4"], 4)) for p, v in x["per_phase"].items()})
    C.write_json(C.O / "stage3/phase.json", out)
    print("欠け", out["missing"])


if __name__ == "__main__":
    k = sys.argv.pop(1)
    gmd_reads.install(f"s3_phase_{k}")
    os.chdir(C.M)
    if k == "arm":
        import arm_train as A
        CR.patch_arm(A)
        A.main()
    elif k == "queue":
        o = dict(zip(sys.argv[1::2], sys.argv[2::2]))
        queue(o.get("--gpus", "0,1"), int(o.get("--slots", 6)), o["--which"])
    elif k == "build":
        build(sys.argv[1])
    else:
        report()
