"""Task C の進行役（非公式 T-2026-12-08-remeasure-w1-arms-bengio、SPEC §2.1・§3・§5 Task C）。本体の .venv。

順序（SPEC §3）: TO 単独を学び（seed 42 で三水準 → 採った水準で seed 123・456）、未収束の印の手続きまで終えてから、§5 の表の番号の順に群を回す。
各群は seed 42 で腕ごとに三水準 → 腕ごとに採った水準で seed 123・456 → 未収束の印の手続き。並べて回す本数は --slots（GPU に交互に割り当てる）。

上限（SPEC §3）: t0 = GPU を使う学習の run を最初に起動した時刻。上限は t0 ＋ --limit-min 分（壁時計）。群を始める前に decide() で見込みを出し、
見込みの終わりが上限を超えるなら、その群と後ろの群は始めない。見込み = 判定の時刻 ＋ 回数 × d_ref。
    d_ref = それまでに終わった run の実測の壁時計の時間の最大（並行の混み具合を含む）
    回数  = ceil((先に並んでいる未完了の run ＋ その群の seed 42 の run) / slots) ＋ ceil(その群の seed 123・456 の run / slots)
未収束の印の二倍の run と群の回し直しは見込みに入れない（起きるかどうかが前もって分からない）。超えた時間は記録する。
次の群の判定は、前の群の seed 42 の run が全て終わり seed 123・456 を並べた時点で行う。

未収束の印（SPEC §2.1、前の契約の §2.2）: 採った水準の 3 seed の run のうち最良の epoch が長さの最後の一割（切り上げ）に在るものに印を付け、
同じ構成（腕・seed・水準）を二倍の長さで一本回す。二倍の最良が一倍を上回れば、同じ群の全構成（全ての腕、三水準と seed）を二倍で回し直し、
その群の値は二倍のものにする。同じ構成（種類・群・腕・段数・seed・水準・長さ）の完了した run は回し直さずに使う。

材料: 腕の信号のファイルが無ければその腕を省き（群の腕が全て無ければ群を省き）、一覧に残す。

記録: O/plan/ の state.json（t0 など）、runs.jsonl（run ごと）、events.jsonl（判定と出来事）、logs/<名前>.log、summary.json。
途中で止まっても runs.jsonl から続けられる（完了した構成は回し直さない）。

    source .venv/bin/activate && source scripts/load_env.sh && python …/run_plan.py --slots 12
    python …/run_plan.py --replay-decisions <summary.json> --limit-min 1     （完了判定 h の対照。学習しない）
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
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

import rw_common as W

TOOLS = Path(__file__).resolve().parent
PY = W.ROOT / ".venv/bin/python"
PLAN = W.O / "plan"
LRS = {"1/3": 1 / 3, "1": 1.0, "3": 3.0}
GROUPS = [
    {"id": 1, "name": "VLM", "group": "vlm", "gr_L": None, "arms": ["empty", "pred", "shuffle"]},
    {"id": 2, "name": "検出塔", "group": "d3", "gr_L": None, "arms": ["empty", "pred", "shuffle", "rescored"]},
    {"id": 3, "name": "手と把持（一段）", "group": "gr", "gr_L": 1, "arms": ["empty", "D", "DGH-U", "DGH", "DGH-S"]},
    {"id": 4, "name": "全部", "group": "all", "gr_L": 1, "arms": ["empty", "pred"]},
    {"id": 5, "name": "手と把持（二段）", "group": "gr", "gr_L": 2, "arms": ["DGH-U", "DGH", "DGH-S"]},
]
LOCK = threading.Lock()


def now():
    return time.time()


def jst(t):
    return time.strftime("%Y-%m-%d %H:%M:%S JST", time.gmtime(t + 9 * 3600))


def append(path, rec):
    with LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def event(kind, **kw):
    rec = {"time": now(), "time_jst": jst(now()), "event": kind, **kw}
    append(PLAN / "events.jsonl", rec)
    print(json.dumps(rec, ensure_ascii=False), flush=True)


def decide(t, t0, limit_s, durations, ahead, n1, n2, slots):
    """群を始めるかの判定（純粋な関数。完了判定 h の対照も同じ関数を通る）。"""
    if not durations:
        return {"start": False, "reason": "終わった run が無く見込みを出せない"}
    d_ref = max(durations)
    rounds = math.ceil((ahead + n1) / slots) + math.ceil(n2 / slots)
    est_end = t + rounds * d_ref
    return {"start": est_end <= t0 + limit_s, "decided_at": t, "decided_at_jst": jst(t), "t0": t0, "limit_s": limit_s,
            "limit_end_jst": jst(t0 + limit_s), "d_ref_s": d_ref, "n_finished_used": len(durations), "ahead": ahead,
            "n_seed42": n1, "n_other_seeds": n2, "slots": slots, "rounds": rounds, "est_end": est_end,
            "est_end_jst": jst(est_end)}


def materials(group, arm):
    import w1_train as W1
    if group == "all":
        need = [W1.files("d3", "pred"), W1.files("gr", "DGH"), W1.files("vlm", "pred")]
    else:
        need = [W1.files(group, arm)]
    return all(Path(p).exists() for f in need for p in f.values())


class Runner:
    def __init__(self, slots, gpus):
        self.pool = ThreadPoolExecutor(max_workers=slots)
        self.gpus = {g: 0 for g in gpus}
        self.pending = 0
        self.done = {}
        if (PLAN / "runs.jsonl").exists():
            for line in (PLAN / "runs.jsonl").read_text().splitlines():
                r = json.loads(line)
                if r.get("rc") == 0 and r.get("metrics"):
                    self.done[r["key"]] = r

    def durations(self):
        with LOCK:
            return [r["wall_s"] for r in self.done.values()]

    def unfinished(self):
        with LOCK:
            return self.pending

    def submit(self, job):
        with LOCK:
            if job["key"] in self.done:
                fut = self.pool.submit(lambda: self.done[job["key"]])
                return fut
            self.pending += 1
        return self.pool.submit(self._run, job)

    def _run(self, job):
        with LOCK:
            gpu = min(self.gpus, key=lambda g: self.gpus[g])
            self.gpus[gpu] += 1
        log = PLAN / "logs" / f"{job['name']}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(gpu), "OMP_NUM_THREADS": "2", "MKL_NUM_THREADS": "2"}
        start = now()
        event("run_start", name=job["name"], gpu=gpu)
        with log.open("w") as fh:
            rc = subprocess.run(job["cmd"], stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=W.ROOT).returncode
        end = now()
        text = log.read_text()
        m = re.search(r"RC_RUN_COMPLETE (\S+)", text)
        exp_dir = m.group(1) if m else None
        metrics = json.loads((Path(exp_dir) / "metrics.json").read_text()) if exp_dir and rc == 0 else None
        rec = {**{k: v for k, v in job.items() if k != "cmd"}, "cmd": " ".join(map(str, job["cmd"])), "gpu": gpu, "rc": rc,
               "start": start, "end": end, "start_jst": jst(start), "end_jst": jst(end), "wall_s": end - start,
               "exp_dir": exp_dir, "log": str(log), "metrics": metrics}
        append(PLAN / "runs.jsonl", rec)
        with LOCK:
            self.gpus[gpu] -= 1
            self.pending -= 1
            if rc == 0 and metrics:
                self.done[job["key"]] = rec
        event("run_end", name=job["name"], rc=rc, wall_s=round(end - start, 1),
              jaccard=(metrics or {}).get("phase_jaccard"), best_epoch=(metrics or {}).get("best_epoch"))
        return rec


def job_to(seed, lr, L):
    name = f"to_s{seed}_lr{lr.replace('/', '-')}_L{L}"
    cmd = [PY, TOOLS / "to_train.py", "--seed", seed, "--lr-scale", repr(LRS[lr]), "--epochs", L]
    return {"kind": "to", "group_id": 0, "group": "to", "arm": "TO", "gr_L": None, "seed": seed, "lr": lr, "epochs": L,
            "name": name, "key": name, "cmd": [str(c) for c in cmd]}


def job_w1(g, arm, seed, lr, L, head_ckpt):
    gl = f"-L{g['gr_L']}" if g["gr_L"] else ""
    name = f"w1_{g['group']}{gl}_{arm}_s{seed}_lr{lr.replace('/', '-')}_L{L}"
    cmd = [PY, TOOLS / "w1_train.py", "--group", g["group"], "--arm", arm, "--seed", seed, "--lr-scale", repr(LRS[lr]),
           "--epochs", L, "--head-ckpt", head_ckpt]
    if g["gr_L"]:
        cmd += ["--gr-L", g["gr_L"]]
    return {"kind": "w1", "group_id": g["id"], "group": g["group"], "arm": arm, "gr_L": g["gr_L"], "seed": seed, "lr": lr,
            "epochs": L, "head_ckpt": head_ckpt, "name": name, "key": name, "cmd": [str(c) for c in cmd]}


def results(futs):
    wait(futs)
    return [f.result() for f in futs]


def choose(runs):
    """seed 42 の三水準から val の macro Jaccard が最良の水準。同値なら基準（1）。"""
    ok = [r for r in runs if r.get("metrics")]
    if not ok:
        return None
    best = max(r["metrics"]["phase_jaccard"] for r in ok)
    tied = [r["lr"] for r in ok if r["metrics"]["phase_jaccard"] == best]
    return "1" if "1" in tied else tied[0]


def flagged(rec):
    m = rec["metrics"]
    return m["best_epoch"] > rec["epochs"] - math.ceil(rec["epochs"] / 10)


class Plan:
    def __init__(self, a):
        self.a = a
        self.runner = Runner(a.slots, a.gpus)
        self.summary = {"task_id": W.TASK_ID, "slots": a.slots, "gpus": a.gpus, "limit_min": a.limit_min, "groups": {}}
        state = PLAN / "state.json"
        self.state = json.loads(state.read_text()) if state.exists() else {}

    def t0(self):
        if "t0" not in self.state:
            self.state["t0"] = now()
            self.state["t0_jst"] = jst(self.state["t0"])
            W.write_json(PLAN / "state.json", self.state)
            event("t0", t0_jst=self.state["t0_jst"])
        return self.state["t0"]

    def stage(self, make, configs, L, seeds_after):
        """configs ごとに seed 42 の三水準 → 採った水準で残りの seed。戻り値 (選んだ水準, {構成: {seed: 記録}}, 全記録)。"""
        w1 = {c: [self.runner.submit(make(c, 42, lr, L)) for lr in LRS] for c in configs}
        if self._on_first_wave:
            self._on_first_wave()
        r1 = {c: results(f) for c, f in w1.items()}
        chosen = {c: choose(r1[c]) for c in configs}
        w2 = {c: [self.runner.submit(make(c, s, chosen[c], L)) for s in seeds_after] for c in configs if chosen[c]}
        if self._on_second_wave:
            self._on_second_wave()
        r2 = {c: results(f) for c, f in w2.items()}
        sel = {}
        for c in configs:
            sel[c] = {42: next((r for r in r1[c] if r["lr"] == chosen[c]), None)}
            for r in r2.get(c, []):
                sel[c][r["seed"]] = r
        return chosen, sel, r1, r2

    def with_flags(self, name, make, configs):
        """一倍で回し、未収束の印があれば二倍の手続き。戻り値は値に使う (選んだ水準, 選んだ run, 記録)。"""
        L = W.L_DEFAULT
        chosen, sel, r1, r2 = self.stage(make, configs, L, (123, 456))
        rec = {"L": L, "chosen_lr": chosen, "flags": [], "x2": [], "redo_x2": False}
        flags = [(c, s, r) for c in configs for s, r in sel[c].items() if r and r.get("metrics") and flagged(r)]
        if flags:
            futs = [(c, s, r, self.runner.submit(make(c, s, r["lr"], 2 * L))) for c, s, r in flags]
            for c, s, r, f in futs:
                x = f.result()
                rec["flags"].append({"config": c, "seed": s, "lr": r["lr"], "best_epoch": r["metrics"]["best_epoch"],
                                     "jaccard": r["metrics"]["phase_jaccard"]})
                rec["x2"].append({"config": c, "seed": s, "x2_best_epoch": (x.get("metrics") or {}).get("best_epoch"),
                                  "x2_jaccard": (x.get("metrics") or {}).get("phase_jaccard"),
                                  "exceeds": bool(x.get("metrics")) and x["metrics"]["phase_jaccard"] > r["metrics"]["phase_jaccard"]})
            event("flags", stage=name, flags=rec["flags"], x2=rec["x2"])
            if any(x["exceeds"] for x in rec["x2"]):
                rec["redo_x2"] = True
                self._on_first_wave = self._on_second_wave = None
                chosen, sel, r1, r2 = self.stage(make, configs, 2 * L, (123, 456))
                rec.update(L=2 * L, chosen_lr=chosen)
                rec["flags_after_x2"] = [{"config": c, "seed": s, "best_epoch": r["metrics"]["best_epoch"]}
                                         for c in configs for s, r in sel[c].items() if r and r.get("metrics") and flagged(r)]
        rec["selected"] = {c: {str(s): (r or {}).get("name") for s, r in sel[c].items()} for c in configs}
        return chosen, sel, rec

    def run(self):
        self._on_first_wave = self._on_second_wave = None
        event("plan_start", slots=self.a.slots, gpus=self.a.gpus)
        self.t0()
        _, sel_to, rec_to = self.with_flags("TO", lambda c, s, lr, L: job_to(s, lr, L), ["TO"])
        self.summary["groups"]["0"] = {"name": "TO 単独", **rec_to, "started": True}
        heads = {s: str(Path(r["exp_dir"]) / "checkpoints/best.pth") for s, r in sel_to["TO"].items() if r}
        self.summary["to_heads"] = {str(s): p for s, p in heads.items()}
        W.write_json(PLAN / "summary.json", self.summary)
        threads, stop_rest = [], False
        for g in GROUPS:
            key = str(g["id"])
            arms = [a for a in g["arms"] if materials(g["group"], a)]
            missing = [a for a in g["arms"] if a not in arms]
            entry = {"name": g["name"], "group": g["group"], "gr_L": g["gr_L"], "arms_planned": g["arms"],
                     "arms_missing_materials": missing}
            if stop_rest:
                entry.update(started=False, reason="前の群の判定で始めない（上限）")
                self.summary["groups"][key] = entry
                continue
            if not arms:
                entry.update(started=False, reason="材料が無い")
                self.summary["groups"][key] = entry
                event("group_skip", group=g["id"], reason="材料が無い")
                continue
            n1, n2 = 3 * len(arms), 2 * len(arms)
            d = decide(now(), self.state["t0"], self.a.limit_min * 60, self.runner.durations(), self.runner.unfinished(),
                       n1, n2, self.a.slots)
            entry["decision"] = d
            event("group_decision", group=g["id"], **{k: d.get(k) for k in ("start", "est_end_jst", "limit_end_jst", "d_ref_s",
                                                                               "ahead", "rounds")})
            if not d["start"]:
                entry.update(started=False, reason="見込みが上限を超える")
                self.summary["groups"][key] = entry
                stop_rest = True
                continue
            entry.update(started=True, arms=arms)
            self.summary["groups"][key] = entry
            submitted = threading.Event()
            th = threading.Thread(target=self.group_thread, args=(g, arms, heads, entry, submitted), daemon=False)
            th.start()
            threads.append(th)
            submitted.wait()
            W.write_json(PLAN / "summary.json", self.summary)
        for th in threads:
            th.join()
        ends = [r["end"] for r in self.runner.done.values()]
        last_end = max(ends) if ends else None
        self.summary.update(t0=self.state["t0"], t0_jst=jst(self.state["t0"]), last_end_jst=jst(last_end) if last_end else None,
                            limit_end_jst=jst(self.state["t0"] + self.a.limit_min * 60),
                            overrun_s=(max(0.0, last_end - self.state["t0"] - self.a.limit_min * 60) if last_end else None))
        W.write_json(PLAN / "summary.json", self.summary)
        event("plan_end", overrun_s=self.summary["overrun_s"], last_end_jst=self.summary["last_end_jst"])

    def group_thread(self, g, arms, heads, entry, submitted):
        try:
            local = Plan.__new__(Plan)
            local.__dict__.update(self.__dict__)
            local._on_first_wave = None
            local._on_second_wave = submitted.set
            make = lambda arm, s, lr, L: job_w1(g, arm, s, lr, L, heads[s])  # noqa: E731
            _, _, rec = local.with_flags(f"group{g['id']}", make, arms)
            entry.update(rec)
            event("group_done", group=g["id"], L=rec["L"], chosen_lr=rec["chosen_lr"])
        except Exception as e:  # noqa: BLE001  記録して他の群は続ける
            entry["error"] = repr(e)
            event("group_error", group=g["id"], error=repr(e))
        finally:
            submitted.set()


def replay(path, limit_min):
    """記録した各群の判定の入力で、上限だけを変えて decide() をやり直す（完了判定 h の対照）。"""
    s = json.loads(Path(path).read_text())
    out = {}
    stop = False
    for key, g in sorted(s["groups"].items(), key=lambda kv: int(kv[0])):
        d = g.get("decision")
        if not d:
            out[key] = {"recorded_started": g.get("started"), "replayed_start": None if key == "0" else False}
            continue
        r = decide(d["decided_at"], d["t0"], limit_min * 60, [d["d_ref_s"]] * d["n_finished_used"], d["ahead"],
                   d["n_seed42"], d["n_other_seeds"], d["slots"])
        start = (not stop) and r["start"]
        stop = stop or not r["start"]
        out[key] = {"recorded_started": g.get("started"), "replayed_start": start, "est_end_jst": r["est_end_jst"],
                    "limit_end_jst": r["limit_end_jst"]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slots", type=int, default=12)
    ap.add_argument("--gpus", type=int, nargs="+", default=[0, 1])
    ap.add_argument("--limit-min", type=float, default=60.0)
    ap.add_argument("--replay-decisions", default=None)
    a = ap.parse_args()
    if a.replay_decisions:
        print(json.dumps(replay(a.replay_decisions, a.limit_min), ensure_ascii=False, indent=1))
        return
    Plan(a).run()


if __name__ == "__main__":
    main()
