"""run を GPU に並べて回す（T-2026-12-09-dia-t2p-offline-test-bengio）。本体の .venv。

入力は JSON の一覧 [{"name": …, "cmd": [...]}, …]。GPU ごとに --slots 本ずつ同時に回し、終わった順に次を入れる。
各 run の標準出力は $O/logs/<name>.log、始まり・終わり・終了コードは $O/logs/queue.jsonl に一行ずつ書く。失敗しても止めない。

    .venv/bin/python …/run_queue.py --jobs <json> --gpus 0,1 --slots 6
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

import dt_common as D


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--gpus", default="0,1")
    ap.add_argument("--slots", type=int, default=6)
    a = ap.parse_args()
    jobs = json.loads(Path(a.jobs).read_text())
    logs = D.O / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    qlog = logs / "queue.jsonl"
    slots = [g for g in a.gpus.split(",") for _ in range(a.slots)]
    free = list(slots)
    running = {}
    pending = list(jobs)
    done = failed = 0
    env0 = {**os.environ, "OMP_NUM_THREADS": "2", "MKL_NUM_THREADS": "2", "PYTHONUNBUFFERED": "1"}
    t0 = time.time()
    print(f"[queue] {len(jobs)} 本、GPU {a.gpus}、各 {a.slots} 本", flush=True)
    while pending or running:
        while pending and free:
            job = pending.pop(0)
            g = free.pop(0)
            env = {**env0, "CUDA_VISIBLE_DEVICES": g, "CUDA_DEVICE_ORDER": "PCI_BUS_ID"}
            fh = open(logs / f"{job['name']}.log", "w")
            p = subprocess.Popen(job["cmd"], stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=str(D.ANALYSIS / "tools"))
            running[p.pid] = (p, job, g, fh, time.time())
            with qlog.open("a") as q:
                q.write(json.dumps({"event": "start", "name": job["name"], "gpu": g, "pid": p.pid, "t": time.time()}) + "\n")
        time.sleep(2)
        for pid, (p, job, g, fh, ts) in list(running.items()):
            rc = p.poll()
            if rc is None:
                continue
            fh.close()
            free.append(g)
            del running[pid]
            done += 1
            failed += rc != 0
            with qlog.open("a") as q:
                q.write(json.dumps({"event": "end", "name": job["name"], "gpu": g, "rc": rc, "seconds": time.time() - ts,
                                    "t": time.time()}) + "\n")
            print(f"[queue] {done}/{len(jobs)} rc={rc} {job['name']} {time.time() - ts:.0f}s（経過 {(time.time() - t0) / 60:.1f} 分）",
                  flush=True)
    print(f"[queue] 終わり 完了 {done}、失敗 {failed}、{(time.time() - t0) / 60:.1f} 分", flush=True)


if __name__ == "__main__":
    main()
