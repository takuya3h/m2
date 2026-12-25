"""追加 C の計画と、学習の順番待ち（GPU 2 枚）。本体の .venv。規則は 12-09 の契約の select_runs.py（読み込んで使う）。

構成ごとに seed 42 で 5 水準 → 採った水準が端なら外側を一度だけ足して選び直す → 採った水準で seed 123・456。
空いた所に、計画の順（C-5、C-4、C-1、C-2 と C-2e、C-3。それぞれ入れ替えを続ける）で次の run を入れる。失敗した run はやり直さずに記録する。

    c_queue.py plan                          oracle/plan.json（始める前に置く。本数と時間の見積もり）
    c_queue.py run --slots 10 [--dry]        回す（途中で止めても、終わった run は数え直して続ける）
    c_queue.py check [--drop-one]            計画と完了の差（完了判定 r）
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

import c_run as CR
import select_runs as SR  # noqa: E402  (12-09 の契約の道具。c_run が経路を通す)
from c_run import D

PLAN = CR.ORACLE / "plan.json"
VEC3 = ("HELD", "SPLIT", "HS")


def configs():
    def held(c):
        base = [("D1-L1", f"{c}-{n}") for n in VEC3] + [("D3-L2", f"{c}-tokH")]
        return base + [(t, a + "-sh") for t, a in base]
    c1 = [("D1-L1", "C1-vec"), ("D1-L2", "C1-rt"), ("D2", "C1-vec"), ("D3-L2", "C1-tok")]
    c2 = [("D1-L1", "C2-vec"), ("D2", "C2-vec"), ("D3-L2", "C2-tok")]
    out = [("C-5", x) for x in held("C5")] + [("C-4", x) for x in held("C4")]
    out += [("C-1", x) for x in c1 + [(t, a + "-sh") for t, a in c1]]
    out += [("C-2", x) for x in c2 + [(t, a + "-sh") for t, a in c2]] + [("C-2e", ("D3-L2", "C2e-tok"))]
    out += [("C-3", x) for x in held("C3")]
    return [{"part": p, "type": t, "arm": a} for p, (t, a) in out]


def plan():
    cs = configs()
    n = len(cs)
    r = {"task_id": CR.TASK, "written_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), "configs": cs, "n_configs": n, "levels": ["1/3", "1", "3", "10", "30"],
         "seeds": [42, 123, 456], "epochs": D.L,
         "extra": {"tower": 3, "tower_mult": "3", "D2_now_seed42": 1, "control_phase_onehot_seed42": "5 水準（端なら 1 本足す）"},
         "runs": {"per_config": "5 水準 × seed 42 ＋ 採った水準の seed 123・456 = 7。端が採られたら 1 本足す", "min": n * 7 + 3 + 1 + 5, "max": n * 8 + 3 + 1 + 6},
         "time_estimate": {"reference": "12-09 の契約: 234 本で GPU 2 枚 89.9 分（1 本あたり 23.1 秒、同時に 12 本）",
                           "minutes": [round((n * 7 + 5) * 23.05 / 60), round((n * 8 + 6) * 23.05 / 60)]}}
    D.write_json(PLAN, r)
    print(json.dumps({k: r[k] for k in ("n_configs", "runs", "time_estimate")}, ensure_ascii=False))


def name_of(key, mult, seed):
    return f"{key[1]}_{key[3]}_m{D.mult_tag(mult).replace('/', 'o')}_s{seed}"


def all_keys(cs, control=True):
    ks = [("arm", c["type"], "W1", c["arm"]) for c in cs]
    return ks + ([("arm", "D1-L1", "W1", "PGT")] if control else [])


def todo_of(runs, key):
    s = SR.summarize(runs, key)
    if key[3] == "PGT":                              # 対照は seed 42 だけ
        s["todo"] = [t for t in s["todo"] if t["seed"] == 42]
    return s


class Adopted:
    """前の順番待ちが起動して、まだ動いている run（順番待ちだけを替えるとき）。終わったかは pid の有無、終了コードは記録の有無で見る。"""

    def __init__(self, pid, key, mult, seed):
        self.pid, self.key, self.mult, self.seed, self.returncode = pid, key, mult, seed, None

    def poll(self):
        if self.returncode is None and not os.path.exists(f"/proc/{self.pid}/stat"):
            done = any(r["key"] == self.key and SR.same(r["mult"], self.mult) and r["seed"] == self.seed for r in SR.collect())
            self.returncode = 0 if done else 1
        return self.returncode


def adopt():
    out = {}
    for d in CR.Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            v = (d / "cmdline").read_bytes().split(b"\0")
            env = dict(x.split(b"=", 1) for x in (d / "environ").read_bytes().split(b"\0") if b"=" in x)
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            continue
        v = [x.decode() for x in v if x]
        if len(v) > 2 and v[1].endswith("oracle/tools/c_run.py") and v[2] == "arm":
            o = dict(zip(v[3::2], v[4::2]))
            k = ("arm", o["--type"], o["--scope"], o["--arm"])
            m, s = float(o["--mult"]), int(o["--seed"])
            p = Adopted(int(d.name), k, m, s)
            out[p.pid] = (k, m, s, p, env[b"CUDA_VISIBLE_DEVICES"].decode(), open(os.devnull), (d / "stat").stat().st_mtime)
    return out


def run(a):
    cs = D.read_json(PLAN)["configs"]
    keys = all_keys(cs)
    logs = CR.STORE / "logs/arms"
    logs.mkdir(parents=True, exist_ok=True)
    env0 = {**os.environ, "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1", "CUDA_DEVICE_ORDER": "PCI_BUS_ID"}
    free = [g for _ in range(a.slots) for g in a.gpus.split(",")]
    runs, active, failed = SR.collect(), adopt(), set()
    for v in active.values():
        free.remove(v[4])
    print(f"[queue] 引き継いだ run {len(active)} 本、空き {len(free)}", flush=True)
    t0, n_end = time.time(), 0
    q = open(CR.STORE / "logs/queue.jsonl", "a", buffering=1)
    while True:
        busy = {(k, D.mult_tag(m), s) for k, m, s, *_ in active.values()}
        todo = [(k, t["mult"], t["seed"]) for k in keys for t in todo_of(runs, k)["todo"]]
        todo = [t for t in todo if (t[0], D.mult_tag(t[1]), t[2]) not in busy | failed]
        if a.dry:
            print(len(todo), [name_of(*t) for t in todo[:12]])
            return
        while todo and free:
            k, m, s = todo.pop(0)
            g = free.pop(0)
            fh = open(logs / f"{name_of(k, m, s)}.log", "w")
            cmd = [sys.executable, str(CR.ORACLE / "tools/c_run.py"), "arm", "--type", k[1], "--scope", "W1", "--arm", k[3], "--mult", repr(m), "--seed", str(s)]
            p = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, env={**env0, "CUDA_VISIBLE_DEVICES": g}, cwd=str(CR.ROOT))
            active[p.pid] = (k, m, s, p, g, fh, time.time())
        if not active:
            break
        time.sleep(1)
        ended = [pid for pid, v in active.items() if v[3].poll() is not None]
        for pid in ended:
            k, m, s, p, g, fh, ts = active.pop(pid)
            fh.close()
            free.append(g)
            n_end += 1
            if p.returncode:
                failed.add((k, D.mult_tag(m), s))
            q.write(json.dumps({"name": name_of(k, m, s), "gpu": g, "rc": p.returncode, "seconds": round(time.time() - ts, 1), "t": time.time()}) + "\n")
            print(f"[queue] {n_end} rc={p.returncode} {name_of(k, m, s)} {time.time() - ts:.0f}s 経過 {(time.time() - t0) / 60:.1f} 分", flush=True)
        if ended:
            runs = SR.collect()
    print(f"[queue] 終わり 完了 {n_end}、失敗 {len(failed)}、{(time.time() - t0) / 60:.1f} 分", flush=True)


def check(a):
    p = D.read_json(PLAN)
    runs = SR.collect()
    if a.drop_one:
        runs = [r for r in runs if r is not next(x for x in runs if x["key"][-1] == "C5-HS")]
    want, have = set(), {(r["key"], D.mult_tag(r["mult"]), r["seed"]) for r in runs}
    for k in all_keys(p["configs"]):
        s = SR.summarize(SR.collect(), k)            # 計画は、記録を外す前の選び方で数える
        lv = [D.mult_tag(m) for m in D.MULTS] + ([D.mult_tag(s["marks"]["extra_level"])] if s["marks"].get("extra_level") else [])
        want |= {(k, v, 42) for v in lv} | {(k, s["chosen_tag"], x) for x in ([42] if k[3] == "PGT" else p["seeds"])}
    want |= {(("tower", "final"), "3", s) for s in p["seeds"]}
    now = {x for x in have if x[0][-1].startswith("NOW")}
    want |= now or {(("arm", "D2", "W1", "NOW-vec"), "?", 42)}
    r = {"planned": len(want), "done": len(have), "missing": sorted(map(str, want - have)), "extra": sorted(map(str, have - want)), "now_runs": len(now)}
    print(json.dumps(r, ensure_ascii=False))
    return r


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "run", "check"])
    ap.add_argument("--slots", type=int, default=10)
    ap.add_argument("--gpus", default="0,1")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--drop-one", action="store_true")
    a = ap.parse_args()
    if a.cmd == "plan":
        plan()
    elif a.cmd == "run":
        run(a)
    else:
        check(a)
