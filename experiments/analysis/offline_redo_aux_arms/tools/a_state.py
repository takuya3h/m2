"""Task A: 開始状態、回し直す run の集合、材料と offline の受け取り手の在否（SPEC §8 Task A、完了判定 a）。本体の .venv。

    a_state.py start --pytest <開始時の pytest の出力> --out …/a_state.json
    a_state.py snapshot --out …/k_snapshot_end.json      （完了判定 k の終わりの要約値。同じ関数で測る）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import oa_common as A
import yaml

DEFAULT_HEAD = Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-18-stage2-pilot-folda/efros_ptower/experiments/phase1/"
                    "stage1_ptower_20_009_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_seed42/checkpoints/best.pth")
TO42_ANDREW_SHA = "f618795e11b66a95999173ee2f3bf0722569d6730b26d3ce551c89e898edc5af"   # andrew の元（audit.md の照合）


def sh(cmd) -> str:
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, check=False).stdout.strip()


def tree_digest(root, exclude=()) -> dict:
    """(相対経路, 大きさ, mtime_ns) の並びの sha256。中身を読まずに変化を拾う（完了判定 k）。"""
    root = Path(root)
    h, n = hashlib.sha256(), 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if str(Path(dirpath) / d) not in exclude)
        for f in sorted(filenames):
            p = Path(dirpath) / f
            try:
                st = p.lstat()
            except FileNotFoundError:
                continue
            h.update(f"{p.relative_to(root)}\t{st.st_size}\t{st.st_mtime_ns}\n".encode())
            n += 1
    return {"root": str(root), "files": n, "digest": h.hexdigest(), "excluded": list(exclude)}


def compute_procs(gpu_ids=None) -> list[dict]:
    """GPU の compute プロセス（nvidia-smi）。各 PID の /proc/PID/exe を解決する。gpu_ids で GPU を絞る。"""
    uuid = {}
    for ln in sh("nvidia-smi --query-gpu=index,uuid --format=csv,noheader").splitlines():
        i, u = [x.strip() for x in ln.split(",")]
        uuid[u] = i
    out = []
    for ln in sh("nvidia-smi --query-compute-apps=gpu_uuid,pid,used_memory --format=csv,noheader").splitlines():
        if not ln.strip():
            continue
        u, pid, mem = [x.strip() for x in ln.split(",")]
        gi = uuid.get(u)
        if gi_filter(gi, gpu_ids):
            try:
                exe = os.readlink(f"/proc/{pid}/exe")
            except OSError:
                exe = None
            out.append({"gpu": gi, "pid": int(pid), "used_memory": mem, "exe": exe})
    return out


def gi_filter(gi, gpu_ids):
    return gpu_ids is None or gi in gpu_ids


def snapshot() -> dict:
    """完了判定 k の要約値（開始と終わりで同じ関数）。"""
    sets = A.collect()
    orig_dirs = sorted(r["dir"] for g in sets.values() for r in g)
    h = hashlib.sha256()
    n = 0
    for d in orig_dirs:
        dg = tree_digest(d)
        h.update(f"{Path(d).name}\t{dg['digest']}\n".encode())
        n += dg["files"]
    def freeze(v):  # uv の仮想環境は pip を持たないので uv pip freeze で読む
        return hashlib.sha256(sh(f"uv pip freeze --python {v}/bin/python 2>/dev/null").encode()).hexdigest()
    return {
        "store_existing": tree_digest(A.S, exclude=(str(A.O),)),
        "orig_runs": {"n_dirs": len(orig_dirs), "files": n, "digest": h.hexdigest()},
        "default_head_sha256": A.sha256(DEFAULT_HEAD),
        "to42_copy_sha256": A.sha256(A.TO42_CKPT),
        "to42_andrew_sha256_at_copy": TO42_ANDREW_SHA,
        "third_party": tree_digest(A.ROOT / "third_party"),
        "venvs": {v.name: {"uv_pip_freeze_sha256": freeze(v), "site_packages": tree_digest(v / "lib")}
                  for v in sorted(A.ROOT.glob(".venv*")) if (v / "bin/python").exists()},
    }


def materials(sets) -> dict:
    """各 run の config.yaml に記録された信号の要約値と、bengio で読む写しの要約値（完了判定 g の材料）。"""
    cache, rows, missing, mismatch = {}, {}, [], []
    for g, runs in sets.items():
        for r in runs:
            cfg = yaml.safe_load((Path(r["dir"]) / "config.yaml").read_text())
            entry = {"omitted": A.omitted(g, r["argv"]), "files": []}
            for part in ("signals_train", "signals_val"):
                for s in cfg[part]:
                    src = s["path"]
                    local = src
                    for k, v in A.REMAP.items():
                        if src.startswith(k + "/"):
                            local = v + src[len(k):]
                    ok = Path(local).exists()
                    got = None
                    if ok:
                        if local not in cache:
                            cache[local] = A.sha256(local)
                        got = cache[local]
                    entry["files"].append({"part": part, "recorded_path": src, "local_path": local, "recorded_sha256": s["sha256"],
                                           "local_sha256": got, "exists": ok, "match": got == s["sha256"]})
                    if not ok and not entry["omitted"]:
                        missing.append(local)
                    if ok and got != s["sha256"]:
                        mismatch.append(local)
            rows[r["exp_id"]] = entry
    return {"runs": rows, "missing_not_omitted": sorted(set(missing)), "mismatch": sorted(set(mismatch)),
            "n_files_hashed": len(cache)}


def cmd_start(a):
    sets = A.collect()
    counts = {g: len(v) for g, v in sets.items()}
    expected = {g: d["n"] for g, d in A.GROUPS.items()}
    fails = sorted(set(re.findall(r"^FAILED (\S+)", Path(a.pytest).read_text(), re.M)))
    summary = [ln for ln in Path(a.pytest).read_text().splitlines() if re.search(r"\d+ (failed|passed)", ln)]
    procs = compute_procs()
    out = {
        "task_id": A.TASK_ID, "host": sh("hostname"),
        "branch": sh("git -C %s branch --show-current" % A.ROOT), "head": sh("git -C %s rev-parse HEAD" % A.ROOT),
        "merge_base_phase0": sh("git -C %s merge-base HEAD origin/phase0" % A.ROOT),
        "untracked": sh("git -C %s status --porcelain --untracked-files=all" % A.ROOT).splitlines(),
        "compute_procs": procs,
        "compute_procs_positive_control_gpu99": compute_procs(gpu_ids={"99"}),
        "gpus": sh("nvidia-smi --query-gpu=index,name,memory.used,memory.total,power.limit,power.max_limit "
                   "--format=csv,noheader").splitlines(),
        "store_free": sh(f"df -h {A.S} | tail -1"),
        "pytest_start": {"summary": summary, "failed": fails, "n_failed": len(fails)},
        "sets": {g: [r["exp_id"] for r in v] for g, v in sets.items()}, "counts": counts, "expected_counts": expected,
        "counts_match": counts == expected,
        "positive_control_nonexistent_task_id": {g: len(v) for g, v in A.collect(task_id="T-0000-00-00-does-not-exist").items()},
        "omitted": {g: [r["exp_id"] for r in v if A.omitted(g, r["argv"])] for g, v in sets.items()},
        "omit_reasons": {f"{g}:{t}": why for (g, t), why in A.OMIT.items()},
        "to42": {"local": str(A.TO42_CKPT), "exists": A.TO42_CKPT.exists(),
                 "sha256": A.sha256(A.TO42_CKPT) if A.TO42_CKPT.exists() else None, "andrew_sha256": TO42_ANDREW_SHA,
                 "andrew_path": str(A.TO42_ANDREW / "checkpoints/best.pth")},
        "default_head": {"path": str(DEFAULT_HEAD), "exists": DEFAULT_HEAD.exists(), "sha256": A.sha256(DEFAULT_HEAD)},
        "materials": materials(sets),
        "snapshot": snapshot(),
    }
    out["to42"]["match"] = out["to42"]["sha256"] == TO42_ANDREW_SHA
    A.write_json(a.out, out)
    m = out["materials"]
    print(json.dumps({"counts": counts, "counts_match": out["counts_match"], "pos_ctrl": out["positive_control_nonexistent_task_id"],
                      "omitted": {g: len(v) for g, v in out["omitted"].items()}, "to42_match": out["to42"]["match"],
                      "missing_not_omitted": m["missing_not_omitted"], "mismatch": m["mismatch"],
                      "pytest_failed": len(fails), "procs": procs, "gpu99": out["compute_procs_positive_control_gpu99"]},
                     ensure_ascii=False))


def cmd_snapshot(a):
    A.write_json(a.out, snapshot())
    print("snapshot written", a.out)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("--pytest", required=True)
    s.add_argument("--out", required=True)
    e = sub.add_parser("snapshot")
    e.add_argument("--out", required=True)
    a = ap.parse_args()
    {"start": cmd_start, "snapshot": cmd_snapshot}[a.cmd](a)


if __name__ == "__main__":
    main()
