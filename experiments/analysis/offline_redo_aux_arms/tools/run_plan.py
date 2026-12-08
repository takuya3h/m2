"""Task C: 腕の学習の進行役（SPEC §5）。本体の .venv。裏で動かし、記録は $O/plan/ に書く。

    run_plan.py --b-default $OUT/b_default.json [--slots-per-gpu 4] [--limit-min 60]

- 群の順 1 → 2 → 3 → 4。前の群の run をすべて並べ終えた時点で次の群の判定をする
- 見込みの終わり = 判定の時刻 ＋ (§4 の既定の道の確かめのその群の一本の bengio の時間 ÷ 同じ run の元の時間) × その群の元の学習時間の和
  （SPEC §1.1 の表の値）÷ 並行の数。見込みの終わり > t0 ＋ 上限 なら、その群と後ろの群は始めない。始めた群は最後まで回す
- t0 は最初の群の最初の run を始めた時刻。並行は GPU 2 枚 × slots-per-gpu 本
- 学習を始める前に GPU の compute プロセスを数え、本契約以外があれば止まる（利用者の回答「止めてよい」は人が扱う）
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import oa_common as A

JST = timezone(timedelta(hours=9))
PLAN = A.O / "plan"


def now_jst():
    return datetime.now(JST).isoformat(timespec="seconds")


def event(kind, **kw):
    rec = {"t": now_jst(), "event": kind, **kw}
    with open(PLAN / "events.jsonl", "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps(rec, ensure_ascii=False), flush=True)


def compute_procs():
    out = subprocess.run("nvidia-smi --query-compute-apps=pid --format=csv,noheader", shell=True, capture_output=True,
                         text=True, check=False).stdout.split()
    return [int(p) for p in out if p.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--b-default", required=True)
    ap.add_argument("--slots-per-gpu", type=int, default=4)
    ap.add_argument("--limit-min", type=float, default=60.0)
    a = ap.parse_args()
    PLAN.mkdir(parents=True, exist_ok=True)
    (PLAN / "logs").mkdir(exist_ok=True)
    bdef = json.loads(Path(a.b_default).read_text())["groups"]
    sets = A.collect()
    slots = [(gpu, k) for k in range(a.slots_per_gpu) for gpu in (0, 1)]
    par = len(slots)
    others = compute_procs()
    event("start", slots=par, other_compute_procs=others, limit_min=a.limit_min)
    if others:
        event("abort", reason="本契約以外の compute プロセスがある", pids=others)
        sys.exit(3)
    queue = {g: [r for r in sets[g] if not A.omitted(g, r["argv"])] for g in sorted(A.GROUPS)}
    plan = {g: [r["exp_id"] for r in q] for g, q in queue.items()}
    A.write_json(PLAN / "plan.json", {"groups": plan, "omitted": {g: [r["exp_id"] for r in sets[g] if A.omitted(g, r["argv"])]
                                                                 for g in sets}, "slots": par})
    running, t0, skipped = {}, None, []
    stop_rest = False
    for g in sorted(A.GROUPS):
        ratio = bdef[g]["time_ratio"]
        est_min = ratio * A.GROUPS[g]["orig_minutes"] / par
        decide_at = time.time()
        end = decide_at + est_min * 60
        limit = (t0 or decide_at) + a.limit_min * 60
        ok = (not stop_rest) and end <= limit
        event("decide", group=g, ratio=ratio, est_minutes=est_min, decide_at=datetime.fromtimestamp(decide_at, JST).isoformat(timespec="seconds"),
              expected_end=datetime.fromtimestamp(end, JST).isoformat(timespec="seconds"),
              limit=datetime.fromtimestamp(limit, JST).isoformat(timespec="seconds"), start=ok, n_runs=len(queue[g]))
        if not ok:
            stop_rest = True
            skipped.append({"group": g, "est_minutes": est_min, "expected_end": end, "limit": limit})
            continue
        g_start = time.time()
        pending = list(queue[g])
        while pending:
            free = [s for s in slots if s not in running]
            if not free:
                time.sleep(2)
                reap(running)
                continue
            s = free[0]
            r = pending.pop(0)
            argv = A.new_argv(r["argv"])
            log = PLAN / "logs" / f"{r['exp_id']}.log"
            env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(s[0]), "WANDB_MODE": "offline", "PYTHONPATH": str(A.ROOT / "src")}
            f = open(log, "w")
            p = subprocess.Popen([sys.executable, str(A.DP_TRAIN), *argv], cwd=A.ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
            if t0 is None:
                t0 = time.time()
                event("t0", t0=datetime.fromtimestamp(t0, JST).isoformat(timespec="seconds"))
            running[s] = {"proc": p, "file": f, "orig": r["exp_id"], "group": g, "start": time.time(), "gpu": s[0], "log": str(log)}
        event("group_dispatched", group=g, seconds_since_group_start=time.time() - g_start)
        GROUP_START[g] = g_start
    while running:
        time.sleep(2)
        reap(running)
    event("done", t0=None if t0 is None else datetime.fromtimestamp(t0, JST).isoformat(timespec="seconds"),
          minutes_since_t0=None if t0 is None else (time.time() - t0) / 60, skipped=skipped,
          group_wall_minutes={g: (GROUP_END.get(g, 0) - GROUP_START[g]) / 60 for g in GROUP_START})


GROUP_START, GROUP_END = {}, {}


def reap(running):
    for s, r in list(running.items()):
        rc = r["proc"].poll()
        if rc is None:
            continue
        r["file"].close()
        exp = None
        for ln in Path(r["log"]).read_text().splitlines():
            if ln.startswith("DP_RUN_COMPLETE "):
                exp = Path(ln.split()[1]).name
        rec = {"orig": r["orig"], "new": exp, "group": r["group"], "gpu": r["gpu"], "rc": rc,
               "start": datetime.fromtimestamp(r["start"], JST).isoformat(timespec="seconds"),
               "end": now_jst(), "wall_seconds": time.time() - r["start"]}
        with open(PLAN / "runs.jsonl", "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        GROUP_END[r["group"]] = max(GROUP_END.get(r["group"], 0), time.time())
        del running[s]
        if rc != 0:
            event("run_failed", **rec)


if __name__ == "__main__":
    main()
