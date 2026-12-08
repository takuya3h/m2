"""Task C・D の実行（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda、SPEC §3・Task C・Task D）。本体の .venv。

    .venv/bin/python …/rr_sched.py --d-slots 6 --c-slots 2 --c-procs 8 --c-procs-free 14

Task D（工程塔へ渡す腕を最初から学ぶ）: 群を Task D の表の番号の順に回す。群ごとに、seed 42 で三水準（段 A）→ 採った水準で
seed 123・456（段 B）。群を始める前に rr_plan.estimate と rr_plan.decide で上限の判定を行い、記録する（最初の群は見込みなし）。
始めた群は全ての水準と seed を終える。始めた群が全て終わった後、未収束の印の二倍の長さの run を群の順に、見込みが収まるときだけ回す。
Task C（再判定 1）: GPU の空きで並べて回す。段 C1 = VLM の腕の三水準 seed 42 と計算し直しの 8 本、段 C2 = VLM の腕の採った水準 seed 123。

記録（repo の外 O/sched/）: events.jsonl（run の始まりと終わり、GPU、命令、終了コード、実験フォルダ）、decisions.jsonl（上限の判定の入力と結果）、
logs/<番号>.log（run ごとの出力）。T0 は Task C・D の run を最初に起動した時刻（対照と試走は含めない）。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import threading
import time

import rr_common as RR
import rr_plan as P

SCHED = RR.O / "sched"
LOCK = threading.Lock()
STATE = {"t0": None, "n": 0, "d_done": False}


def jst(t):
    return time.strftime("%Y-%m-%d %H:%M:%S JST", time.gmtime(t + 9 * 3600))


def log(path, rec):
    with LOCK:
        with (SCHED / path).open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def run_batch(jobs, slots, task, group_id, stage):
    """jobs = [(タグ, 命令)]。slots = [GPU の番号, ...]（同じ番号を並べた数だけ並行）。全てを終えるまで待つ。"""
    pending = list(jobs)
    running = {}
    free = list(range(len(slots)))
    results = []
    while pending or running:
        while pending and free:
            k = free.pop(0)
            tag, cmd = pending.pop(0)
            cmd = cmd() if callable(cmd) else cmd
            with LOCK:
                STATE["n"] += 1
                n = STATE["n"]
                now = time.time()
                if STATE["t0"] is None:
                    STATE["t0"] = now
            lp = SCHED / "logs" / f"{n:03d}_{task}{group_id}{stage}_{tag}.log"
            env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(slots[k]), "WANDB_MODE": "offline"}
            fh = lp.open("w")
            proc = subprocess.Popen(cmd, shell=True, cwd=RR.ROOT, env=env, stdout=fh, stderr=subprocess.STDOUT)
            running[k] = (proc, fh, tag, cmd, now, lp, n)
            log("events.jsonl", {"kind": "start", "n": n, "task": task, "group_id": group_id, "stage": stage, "tag": tag,
                                 "gpu": slots[k], "t": now, "jst": jst(now), "cmd": cmd, "log": str(lp)})
        time.sleep(1.0)
        for k, (proc, fh, tag, cmd, t_start, lp, n) in list(running.items()):
            rc = proc.poll()
            if rc is None:
                continue
            fh.close()
            t_end = time.time()
            m = re.search(r"RC_RUN_COMPLETE (\S+)", lp.read_text())
            rec = {"kind": "end", "n": n, "task": task, "group_id": group_id, "stage": stage, "tag": tag, "gpu": slots[k],
                   "t": t_end, "jst": jst(t_end), "rc": rc, "seconds": t_end - t_start, "exp_dir": m.group(1) if m else None}
            log("events.jsonl", rec)
            results.append(rec)
            del running[k]
            free.append(k)
    return results


def durations():
    """終わった Task D の長さ L の run の所要（秒）と、その run の番号。"""
    f = SCHED / "events.jsonl"
    ev = [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []
    return [(e["seconds"], e["n"]) for e in ev if e["kind"] == "end" and e["task"] == "D" and e["rc"] == 0
            and not e["stage"].startswith("x2")]


def decision(kind, group_id, first, stage_sizes, slots, mult=1.0, extra=None):
    now = time.time()
    d = durations()
    est, med = (None, None) if first else P.estimate(stage_sizes, [s for s, _ in d], slots, mult)
    start, finish = P.decide(first, now, STATE["t0"], P.CAP_SECONDS, est)
    rec = {"kind": kind, "group_id": group_id, "first": first, "now": now, "now_jst": jst(now), "t0": STATE["t0"],
           "t0_jst": jst(STATE["t0"]) if STATE["t0"] else None, "cap_seconds": P.CAP_SECONDS,
           "deadline_jst": jst(STATE["t0"] + P.CAP_SECONDS) if STATE["t0"] else None, "stage_sizes": stage_sizes,
           "slots": slots, "mult": mult, "basis_runs": [n for _, n in d], "basis_seconds": [s for s, _ in d],
           "median_seconds": med, "estimate_seconds": est, "estimated_finish": finish,
           "estimated_finish_jst": jst(finish) if finish else None, "start": start, **(extra or {})}
    log("decisions.jsonl", rec)
    print(f"[{jst(now)}] 判定 {kind} 群 {group_id}: start={start} 見込み {est} 秒 終わり {rec['estimated_finish_jst']}", flush=True)
    return start


def stage_runs(cfgs, seeds_scales, epochs=RR.L_DEFAULT):
    return [(f"{P.name_of(g, arm, L)}_lr{s:.3g}_s{seed}{'' if epochs == RR.L_DEFAULT else f'_L{epochs}'}",
             P.joint_cmd(g, arm, L, seed, s, epochs)) for (g, arm, L), ss in zip(cfgs, seeds_scales) for s, seed in ss]


def group_stages(gid, cfgs, d_slots, epochs, tag):
    a = stage_runs(cfgs, [[(s, 42) for s in P.SCALES]] * len(cfgs), epochs)
    run_batch(a, d_slots, "D", gid, f"{tag}A")
    t = P.table(epochs)
    chosen = [P.choose(t.get(("joint", P.name_of(*c)), {})) for c in cfgs]
    if any(c is None for c in chosen):
        print(f"群 {gid}: 水準を選べない構成がある {chosen}", flush=True)
    b = stage_runs([c for c, s in zip(cfgs, chosen) if s is not None],
                   [[(s, seed) for seed in P.P_SEEDS[1:]] for s in chosen if s is not None], epochs)
    run_batch(b, d_slots, "D", gid, f"{tag}B")
    log("events.jsonl", {"kind": "group_end", "task": "D", "group_id": gid, "stage": tag, "t": time.time(), "jst": jst(time.time()),
                         "chosen": {P.name_of(*c): s for c, s in zip(cfgs, chosen)}})


def task_d(d_slots):
    started = []
    for gid, g in P.GROUPS.items():
        cfgs = g["configs"]
        sizes = [len(cfgs) * len(P.SCALES), len(cfgs) * (len(P.P_SEEDS) - 1)]
        if not decision("group", gid, gid == 1, sizes, len(d_slots)):
            for rest in [k for k in P.GROUPS if k > gid]:
                log("decisions.jsonl", {"kind": "group", "group_id": rest, "first": False, "now": time.time(), "t0": STATE["t0"],
                                        "estimate_seconds": None, "start": False, "reason": "前の群を始めなかった"})
            break
        group_stages(gid, cfgs, d_slots, RR.L_DEFAULT, "")
        started.append(gid)
    # 未収束の印（始めた群が全て終わった後、群の順に）
    t = P.table()
    for gid in started:
        cfgs = P.GROUPS[gid]["configs"]
        x2 = []
        for c in cfgs:
            cell = t.get(("joint", P.name_of(*c)), {})
            s = P.choose(cell)
            mk = [(seed, r) for (sc, seed), r in sorted(cell.items(), key=lambda kv: kv[0][1])
                  if s is not None and sc == P.scale_key(s) and P.marked(r["metrics"])]
            if mk:
                x2.append((c, s, mk[0][0]))
        log("decisions.jsonl", {"kind": "marks", "group_id": gid, "t": time.time(),
                                "marked": [{"config": P.name_of(*c), "scale": s, "seed": seed} for c, s, seed in x2]})
        if not x2:
            continue
        if not decision("x2", gid, False, [len(x2)], len(d_slots), mult=2.0,
                        extra={"configs": [P.name_of(*c) for c, _, _ in x2]}):
            continue
        run_batch([(f"{P.name_of(*c)}_lr{s:.3g}_s{seed}_L100", P.joint_cmd(*c, seed, s, 2 * RR.L_DEFAULT)) for c, s, seed in x2],
                  d_slots, "D", gid, "x2")
        t2 = P.table(2 * RR.L_DEFAULT)
        better = []
        for c, s, seed in x2:
            r2 = t2.get(("joint", P.name_of(*c)), {}).get((P.scale_key(s), seed))
            r1 = t.get(("joint", P.name_of(*c)), {}).get((P.scale_key(s), seed))
            if r2 and r1 and P.main_metric(r2["metrics"]) > P.main_metric(r1["metrics"]):
                better.append(P.name_of(*c))
        log("decisions.jsonl", {"kind": "x2_result", "group_id": gid, "t": time.time(), "better": better})
        if better and decision("x2_group", gid, False, [len(cfgs) * 3, len(cfgs) * 2], len(d_slots), mult=2.0,
                               extra={"better": better}):
            group_stages(gid, cfgs, d_slots, 2 * RR.L_DEFAULT, "x2g")


def task_c(c_slots, procs_busy, procs_free):
    while STATE["t0"] is None:
        if STATE["d_done"]:          # Task D が run を起動せずに終わった（失敗）。Task C も始めない
            return
        time.sleep(1.0)
    time.sleep(5.0)
    chosen, crop, _ = P.prev_rc1()

    def cmd(arm, s, seed):   # 評価の並列の数は起動の時点で決める（Task D の実行中は絞る。値は並列の数で変わらない）
        return lambda: P.rc1_cmd(arm, s, seed, crop, procs_free if STATE["d_done"] else procs_busy)
    c1 = [(f"{arm}_lr{s:.3g}_s42", cmd(arm, s, 42)) for arm in P.RC1_VLM for s in P.SCALES]
    c1 += [(f"{arm}_lr{chosen[arm]:.3g}_s{seed}", cmd(arm, chosen[arm], seed))
           for arm in P.RC1_RECOMPUTE for seed in P.D_SEEDS]
    run_batch(c1, c_slots, "C", 0, "C1")
    t = P.table()
    c2 = []
    for arm in P.RC1_VLM:
        s = P.choose(t.get(("rc1", arm), {}))
        if s is None:
            print(f"{arm}: 水準を選べない", flush=True)
            continue
        c2.append((f"{arm}_lr{s:.3g}_s123", cmd(arm, s, 123)))
    run_batch(c2, c_slots, "C", 0, "C2")
    log("events.jsonl", {"kind": "task_c_end", "task": "C", "t": time.time(), "jst": jst(time.time())})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--d-slots", type=int, default=6, help="Task D の GPU 1 枚あたりの並べる本数")
    ap.add_argument("--c-slots", type=int, default=2, help="Task C の並べる本数（GPU 0 と 1 に交互）")
    ap.add_argument("--c-procs", type=int, default=8, help="Task C の 1 本あたりの評価の並列の数（Task D の実行中）")
    ap.add_argument("--c-procs-free", type=int, default=14, help="同（Task D が終わった後）")
    a = ap.parse_args()
    (SCHED / "logs").mkdir(parents=True, exist_ok=True)
    for f in ("events.jsonl", "decisions.jsonl"):
        if (SCHED / f).exists():
            raise SystemExit(f"{SCHED / f} が既に在る（やり直すなら記録を退けてから）")
    d_slots = [0, 1] * a.d_slots
    c_slots = [1, 0] * math.ceil(a.c_slots / 2)
    c_slots = c_slots[:a.c_slots]
    log("decisions.jsonl", {"kind": "config", "t": time.time(), "jst": jst(time.time()), "d_slots": d_slots, "c_slots": c_slots,
                            "c_procs": a.c_procs, "c_procs_free": a.c_procs_free, "cap_seconds": P.CAP_SECONDS})
    th = threading.Thread(target=task_c, args=(c_slots, a.c_procs, a.c_procs_free))
    th.start()
    try:
        task_d(d_slots)
    finally:
        STATE["d_done"] = True
    log("events.jsonl", {"kind": "task_d_end", "task": "D", "t": time.time(), "jst": jst(time.time())})
    print(f"[{jst(time.time())}] Task D 終わり", flush=True)
    th.join()
    print(f"[{jst(time.time())}] Task C 終わり。T0 {jst(STATE['t0'])}", flush=True)


if __name__ == "__main__":
    main()
