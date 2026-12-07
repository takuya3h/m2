"""Task C の残りと、並べても値が変わらないことの確かめ（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda）。本体の .venv。

利用者の指示（2026-12-08 08:3x JST「GPU が空いているので並行して今すぐ進める」）で、rr_sched.py の Task C の残りを、前の段の終わりを
待たずに並べる。rr_sched.py は一時停止（SIGSTOP）してあり、走っている run は止めない。

1. rr_sched.py が起動して終わっていない run を引き継ぐ（プロセスが消えるまで待ち、終わりの行を events.jsonl に書く。
   終了コードは親が止まっているので読めない。出力の RC_RUN_COMPLETE と metrics.json から 0 / -1 を推す: rc_inferred）
2. 工程の単独の run（並べて回した run と同じ命令 ＋ --label _solo）を GPU 1 で今すぐ回す。GPU で学ぶほかの run は無い
3. 引き継いだ run と工程の単独の run が終わったら、rr_sched.py を終わらせ（SIGKILL）、再判定 1 の単独の run を GPU 1 で起動し、
   その学習（GPU を使う部分）が終わる時間（--solo-head 秒）を置いてから、残りの Task C（C1 の残りと C2）を GPU 0 で並べて起動する
   （評価の並列の数 --procs。CPU 32 個を使い切る数）。C2 の水準は rr_plan.choose（seed 42 の三水準は揃っている）

    .venv/bin/python …/rr_sched_rest.py --driver-pid <pid> --procs 6
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import signal
import subprocess
import time
from pathlib import Path

import rr_common as RR
import rr_plan as P
import rr_sched as S


def ev():
    return [json.loads(x) for x in (S.SCHED / "events.jsonl").read_text().splitlines()]


def find_pid(cmd):
    """rr_sched.py が Popen(shell=True) で起動した /bin/sh -c <cmd> の子の python。"""
    want = ["/bin/sh", "-c", cmd]
    for p in Path("/proc").glob("[0-9]*"):
        try:
            if (p / "cmdline").read_bytes().split(b"\0")[:-1] == [w.encode() for w in want]:
                for c in Path("/proc").glob("[0-9]*"):
                    try:
                        st = (c / "stat").read_text().rsplit(")", 1)[1].split()
                        if int(st[1]) == int(p.name) and (c / "cmdline").read_bytes().split(b"\0")[:-1] == [
                                w.encode() for w in shlex.split(cmd)]:
                            return int(c.name)
                    except (FileNotFoundError, ProcessLookupError, IndexError):
                        continue
        except (FileNotFoundError, ProcessLookupError):
            continue
    return None


def alive(pid):
    try:
        return (Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]) != "Z"
    except FileNotFoundError:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--driver-pid", type=int, required=True)
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--solo-head", type=float, default=90.0)
    ap.add_argument("--solo-joint-n", type=int, default=6, help="工程の単独の run の元（events.jsonl の n）")
    ap.add_argument("--solo-rc1-n", type=int, default=10, help="再判定 1 の単独の run の元（events.jsonl の n）")
    a = ap.parse_args()
    e = ev()
    st = {x["n"]: x for x in e if x["kind"] == "start"}
    en = {x["n"] for x in e if x["kind"] == "end"}
    S.STATE["n"] = max(st)
    S.STATE["t0"] = min(x["t"] for x in st.values())
    adopt = []
    for n, x in sorted(st.items()):
        if n in en:
            continue
        pid = find_pid(x["cmd"])
        adopt.append((n, x, pid))
    S.log("decisions.jsonl", {"kind": "reschedule", "t": time.time(), "jst": S.jst(time.time()), "driver_pid": a.driver_pid,
                              "driver_state": "stopped (SIGSTOP)", "adopted": [{"n": n, "tag": x["tag"], "pid": pid} for n, x, pid in adopt],
                              "procs": a.procs, "reason": "利用者の指示で、Task C の残りを前の段の終わりを待たずに並べる（08:3x JST）"})
    print(f"[{S.jst(time.time())}] 引き継ぐ run {[(n, x['tag'], pid) for n, x, pid in adopt]}", flush=True)
    sj, sr = st[a.solo_joint_n], st[a.solo_rc1_n]
    env = {**os.environ, "WANDB_MODE": "offline"}

    def launch(tag, cmd, gpu, task, stage):
        S.STATE["n"] += 1
        n = S.STATE["n"]
        lp = S.SCHED / "logs" / f"{n:03d}_{task}0{stage}_{tag}.log"
        fh = lp.open("w")
        t = time.time()
        proc = subprocess.Popen(cmd, shell=True, cwd=RR.ROOT, env={**env, "CUDA_VISIBLE_DEVICES": str(gpu)}, stdout=fh,
                                stderr=subprocess.STDOUT)
        S.log("events.jsonl", {"kind": "start", "n": n, "task": task, "group_id": 0, "stage": stage, "tag": tag, "gpu": gpu, "t": t,
                               "jst": S.jst(t), "cmd": cmd, "log": str(lp), "launched_by": "rr_sched_rest"})
        return {"n": n, "proc": proc, "fh": fh, "tag": tag, "gpu": gpu, "task": task, "stage": stage, "t": t, "log": lp}

    def finish(r):
        r["fh"].close()
        t = time.time()
        m = __import__("re").search(r"RC_RUN_COMPLETE (\S+)", r["log"].read_text())
        S.log("events.jsonl", {"kind": "end", "n": r["n"], "task": r["task"], "group_id": 0, "stage": r["stage"], "tag": r["tag"],
                               "gpu": r["gpu"], "t": t, "jst": S.jst(t), "rc": r["proc"].returncode, "seconds": t - r["t"],
                               "exp_dir": m.group(1) if m else None, "launched_by": "rr_sched_rest"})
        print(f"[{S.jst(t)}] 終わり {r['task']} {r['tag']} rc={r['proc'].returncode}", flush=True)

    running = [launch(sj["tag"] + "_solo", sj["cmd"] + " --label _solo", 1, "P", "solo")]
    pending_adopt = list(adopt)
    while pending_adopt or running:
        time.sleep(2.0)
        for item in list(pending_adopt):
            n, x, pid = item
            if pid is None or not alive(pid):
                t = time.time()
                txt = Path(x["log"]).read_text()
                m = __import__("re").search(r"RC_RUN_COMPLETE (\S+)", txt)
                ok = bool(m) and bool(json.loads((Path(m.group(1)) / "metrics.json").read_text()))
                S.log("events.jsonl", {"kind": "end", "n": n, "task": x["task"], "group_id": x["group_id"], "stage": x["stage"],
                                       "tag": x["tag"], "gpu": x["gpu"], "t": t, "jst": S.jst(t), "rc": 0 if ok else -1,
                                       "rc_inferred": True, "seconds": t - x["t"], "exp_dir": m.group(1) if m else None,
                                       "recorded_by": "rr_sched_rest（親の rr_sched.py は一時停止中。終わりの時刻は 2 秒おきの見回りで測った）"})
                print(f"[{S.jst(t)}] 引き継いだ run の終わり {x['tag']} rc_inferred={0 if ok else -1}", flush=True)
                pending_adopt.remove(item)
        for r in list(running):
            if r["proc"].poll() is not None:
                finish(r)
                running.remove(r)
    os.kill(a.driver_pid, signal.SIGKILL)
    S.log("decisions.jsonl", {"kind": "driver_killed", "t": time.time(), "jst": S.jst(time.time()), "driver_pid": a.driver_pid})
    print(f"[{S.jst(time.time())}] rr_sched.py を終わらせた", flush=True)
    # 再判定 1 の単独の run を先に起動し、その学習が終わる時間を置いてから残りを並べる
    running = [launch(sr["tag"] + "_solo", sr["cmd"] + " --label _solo", 1, "P", "solo")]
    time.sleep(a.solo_head)
    chosen, crop, _ = P.prev_rc1()
    jobs = [(f"R-HC_lr{chosen['R-HC']:.3g}_s123", P.rc1_cmd("R-HC", chosen["R-HC"], 123, crop, a.procs), "C1")]
    t = P.table()
    for arm in P.RC1_VLM:
        s = P.choose(t.get(("rc1", arm), {}))
        jobs.append((f"{arm}_lr{s:.3g}_s123", P.rc1_cmd(arm, s, 123, crop, a.procs), "C2"))
    S.log("decisions.jsonl", {"kind": "task_c_rest", "t": time.time(), "jst": S.jst(time.time()),
                              "jobs": [j[0] for j in jobs], "procs": a.procs})
    for tag, cmd, stage in jobs:
        running.append(launch(tag, cmd, 0, "C", stage))
    while running:
        time.sleep(2.0)
        for r in list(running):
            if r["proc"].poll() is not None:
                finish(r)
                running.remove(r)
    S.log("events.jsonl", {"kind": "task_c_end", "task": "C", "t": time.time(), "jst": S.jst(time.time())})
    print(f"[{S.jst(time.time())}] Task C 終わり", flush=True)


def main_batch():
    """--mode batch（08:38 JST の切り替え）: rr_sched_rest.py の 1 回目（solo を先に置く段取り）も一時停止し、
    終わっていない run を全て引き継いで、Task C の残り（C1 の R-HC seed 123、C2 の 3 本）を今すぐ GPU 0 で並べる。
    単独の run は最後に別に回す（--mode solo）。止めた道具は、引き継いだ run が終わった後に SIGKILL する。"""
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["batch"])
    ap.add_argument("--kill-pids", type=int, nargs="+", required=True)
    ap.add_argument("--procs", type=int, default=8)
    a = ap.parse_args()
    e = ev()
    st = {x["n"]: x for x in e if x["kind"] == "start"}
    en = {x["n"] for x in e if x["kind"] == "end"}
    S.STATE["n"] = max(st)
    adopt = [(n, x, find_pid(x["cmd"])) for n, x in sorted(st.items()) if n not in en]
    env = {**os.environ, "WANDB_MODE": "offline"}
    chosen, crop, _ = P.prev_rc1()
    jobs = [(f"R-HC_lr{chosen['R-HC']:.3g}_s123", P.rc1_cmd("R-HC", chosen["R-HC"], 123, crop, a.procs), "C1")]
    t = P.table()
    for arm in P.RC1_VLM:
        s = P.choose(t.get(("rc1", arm), {}))
        jobs.append((f"{arm}_lr{s:.3g}_s123", P.rc1_cmd(arm, s, 123, crop, a.procs), "C2"))
    S.log("decisions.jsonl", {"kind": "reschedule", "t": time.time(), "jst": S.jst(time.time()), "stopped_pids": a.kill_pids,
                              "adopted": [{"n": n, "tag": x["tag"], "pid": pid} for n, x, pid in adopt], "jobs": [j[0] for j in jobs],
                              "procs": a.procs, "reason": "工程の単独の run が変更前の版の試験の GPU の作業者と重なって遅れ、Task C の残りの起動が待たされたため、"
                                                          "残りを今すぐ並べ、単独の run は最後に何も載っていない GPU で回す（08:38 JST）"})
    running = []
    for tag, cmd, stage in jobs:
        S.STATE["n"] += 1
        n = S.STATE["n"]
        lp = S.SCHED / "logs" / f"{n:03d}_C0{stage}_{tag}.log"
        fh = lp.open("w")
        t0 = time.time()
        proc = subprocess.Popen(cmd, shell=True, cwd=RR.ROOT, env={**env, "CUDA_VISIBLE_DEVICES": "0"}, stdout=fh, stderr=subprocess.STDOUT)
        S.log("events.jsonl", {"kind": "start", "n": n, "task": "C", "group_id": 0, "stage": stage, "tag": tag, "gpu": 0, "t": t0,
                               "jst": S.jst(t0), "cmd": cmd, "log": str(lp), "launched_by": "rr_sched_rest --mode batch"})
        running.append({"n": n, "proc": proc, "fh": fh, "tag": tag, "stage": stage, "t": t0, "log": lp})
    print(f"[{S.jst(time.time())}] 起動 {[j[0] for j in jobs]}、引き継ぐ {[(n, x['tag'], pid) for n, x, pid in adopt]}", flush=True)
    import re
    while adopt or running:
        time.sleep(2.0)
        for item in list(adopt):
            n, x, pid = item
            if pid is None or not alive(pid):
                tt = time.time()
                m = re.search(r"RC_RUN_COMPLETE (\S+)", Path(x["log"]).read_text())
                ok = bool(m) and bool(json.loads((Path(m.group(1)) / "metrics.json").read_text()))
                S.log("events.jsonl", {"kind": "end", "n": n, "task": x["task"], "group_id": x["group_id"], "stage": x["stage"],
                                       "tag": x["tag"], "gpu": x["gpu"], "t": tt, "jst": S.jst(tt), "rc": 0 if ok else -1, "rc_inferred": True,
                                       "seconds": tt - x["t"], "exp_dir": m.group(1) if m else None,
                                       "recorded_by": "rr_sched_rest --mode batch（親は一時停止中。終わりの時刻は 2 秒おきの見回り）"})
                print(f"[{S.jst(tt)}] 引き継いだ run の終わり {x['tag']} rc_inferred={0 if ok else -1}", flush=True)
                adopt.remove(item)
                if not adopt:
                    for pid_k in a.kill_pids:
                        try:
                            os.kill(pid_k, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    S.log("decisions.jsonl", {"kind": "driver_killed", "t": time.time(), "jst": S.jst(time.time()), "pids": a.kill_pids})
                    print(f"[{S.jst(time.time())}] 止めた道具を終わらせた {a.kill_pids}", flush=True)
        for r in list(running):
            if r["proc"].poll() is not None:
                r["fh"].close()
                tt = time.time()
                m = re.search(r"RC_RUN_COMPLETE (\S+)", r["log"].read_text())
                S.log("events.jsonl", {"kind": "end", "n": r["n"], "task": "C", "group_id": 0, "stage": r["stage"], "tag": r["tag"], "gpu": 0,
                                       "t": tt, "jst": S.jst(tt), "rc": r["proc"].returncode, "seconds": tt - r["t"],
                                       "exp_dir": m.group(1) if m else None, "launched_by": "rr_sched_rest --mode batch"})
                print(f"[{S.jst(tt)}] 終わり C {r['tag']} rc={r['proc'].returncode}", flush=True)
                running.remove(r)
    S.log("events.jsonl", {"kind": "task_c_end", "task": "C", "t": time.time(), "jst": S.jst(time.time())})
    print(f"[{S.jst(time.time())}] Task C 終わり", flush=True)


if __name__ == "__main__":
    import sys
    main_batch() if "--mode" in sys.argv else main()
