"""学習の進みを見て、まだ始まっていない仕事を 2 台の 4 枚の GPU へ割り当て直す（利用者の指示、2026-12-20。30 分ごとに動かす）。標準ライブラリだけに依存する。
queue/USE_HINTON が在れば hinton の 3 枚も使う（利用者の指示、2026-12-21。hinton の base の seed 42 が andrew・bengio と大きく違わないとき）。
    gtm_balance.py state <台>      その台の進みを JSON で出す（andrew 以外の分は ssh で動かす）
    gtm_balance.py show            2 台の進みと、今の割り当てでの終わりの見込み
    gtm_balance.py apply           最も早く終わる割り当てを探し、15 分以上早くなるときだけ仕事の表を書き換える

変えるのは、どの台で・どの順に動かすかだけ。学習の設定、評価、止める規則、比べる相手（同じ台の base の seed 42）は変えない。
台を動かせない仕事: base（andrew の seed 42・43・44、bengio の seed 42）と、手の塔の seed 43・44（andrew。SPEC 4 章・5.5 節）。解像度を上げる G-10・G-11 は 24 GB に載らないので hinton では回さない。
手の塔の seed 43・44 は G-13 の材料ではないので、把持塔の条件の後ろに置く（G-13 を早く始めるため。SPEC 6 章の順からの変更）。"""
from __future__ import annotations

import itertools
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402
import gtm_plan as P  # noqa: E402

Q = C.GT / "queue"
SSH = {"bengio": str(C.GT / "setup/bssh"), "hinton": str(C.GT / "setup/hssh")}
GPUS = {"andrew": "01", "bengio": "01", "hinton": "012"}
BIG = {"G10", "G11"}
ROOT_B = str(C.GT / "code/m2")
RANK = {"G0": 2, "G1": 2, "G2": 2, "G10": 3, "G12": 3, "G8": 3, "G7": 3, "G9": 3, "G4": 4, "G6": 4, "G5": 4, "G11": 5, "G3": 5}
FREE = [c for c in RANK if c != "G0"]
GAIN_H = 0.25


def state(host):
    """この台の仕事ごとの状態。時刻は epoch 秒。"""
    ev = {}
    for f in sorted(Q.glob(f"{host}*.jsonl")):
        for x in map(json.loads, f.read_text().splitlines()):
            if x["event"] in ("start", "end"):
                ev.setdefault(x["id"], {"gpu": x["gpu"]})[x["event"]] = {**x, "t": C.dt.datetime.fromisoformat(x["time"]).timestamp()}
    jobs = {}
    for i, e in ev.items():
        d = {"gpu": e["gpu"], "start": e["start"]["t"], "end": e.get("end", {}).get("t"), "returncode": e.get("end", {}).get("returncode"), "training": e["start"]["training"], "est_hours": e["start"].get("est_hours")}
        h = C.RUNS / i / "logs/history.json"
        if h.exists():
            r = [x for x in C.load(h) if x["epoch"] >= 1]
            if r:
                d.update(epochs=len(r), best_epoch=max(r, key=lambda x: x["segm_mAP"])["epoch"], best=max(x["segm_mAP"] for x in r), stale=r[-1]["stale"], last=r[-1]["segm_mAP"],
                         epoch_hours=sum(x["train_seconds"] + x["infer_seconds"] + x["eval_seconds"] for x in r) / len(r) / 3600, last_epoch_at=h.stat().st_mtime)
            log = C.GT / f"logs/{i}.log"
            m = re.findall(r"ep(\d+) (\d+)/(\d+) loss=\S+ (\S+)s/update", log.read_text(errors="replace"))
            if m:
                d["now"] = [int(m[-1][0]), int(m[-1][1]), int(m[-1][2]), float(m[-1][3])]
        jobs[i] = d
    plan = C.load(Q / f"plan_{host}.json")
    return {"host": host, "at": time.time(), "jobs": jobs, "plan": [j["id"] for j in plan["jobs"]], "claimed": sorted(p.name[6:] for p in Q.glob("claim_*")), "ready": (C.SIG / "TRAIN_READY.json").exists()}


def states():
    out = {"andrew": state("andrew")}
    for h in ("bengio", "hinton") if (Q / "USE_HINTON").exists() else ("bengio",):
        r = subprocess.run([SSH[h], h, f"cd {ROOT_B} && python3 experiments/analysis/grasp_tower_methods/tools/gtm_balance.py state {h}"], capture_output=True, text=True, timeout=120)
        if r.returncode:
            raise SystemExit(f"{h} の状態が読めない: {r.stderr[-400:]}")
        out[h] = json.loads(r.stdout)
    return out


def kind(i):
    return "hand" if "_hand_" in i else "grasp"


def code(i):
    """仕事の名前 → gtm_plan.jobs に渡す呼び名"""
    if "_hand_" in i:
        v, s = re.match(r"ght15_gtm_hand_(\w+)_seed(\d+)", i).groups()
        return "hand" + (v if v != "all" else s)
    if i.startswith("signals"):
        return {"signals_H1_onH2": "sigH1", "signals_H2_onH1": "sigH2"}.get(i, "check")
    c, s = re.match(r"ght15_gtm_(G\d+)_seed(\d+)", i).groups()
    return c if s == "42" else f"{c}_s{s}"


def expected(st):
    """種類ごとの、回す epoch の数の見込み。終わった学習が 2 本以上あれば、その平均を使う。"""
    out = dict(P.EPOCHS)
    for k in out:
        n = [j["epochs"] for s in st.values() for i, j in s["jobs"].items() if j["training"] and j["end"] and j["returncode"] == 0 and kind(i) == k and "_hand_H" not in i]
        if len(n) >= 2:
            out[k] = sum(n) / len(n)
    return out


def remaining(i, j, n, now):
    """動いている仕事の残りの時間。"""
    if not j["training"] or "epochs" not in j:
        return max(0.05, (j["est_hours"] or 0.1) - (now - j["start"]) / 3600)
    total = max(j["best_epoch"] + 4, n)                         # 早くても最良の 4 epoch 後に止まる。それより先は、まだ始まっていない仕事と同じ見込みを使う
    return max(0.05, (total - j["epochs"]) * j["epoch_hours"] - (now - j["last_epoch_at"]) / 3600)


def scale(st):
    """台ごとの、実際の 1 epoch の時間 ÷ 試走からの見積もり（把持塔の学習が 1 epoch でも済んでいれば）。"""
    out = {}
    for h, s in st.items():
        r = [j["epoch_hours"] / (j["est_hours"] / P.EPOCHS[kind(i)]) for i, j in s["jobs"].items() if j["training"] and "epochs" in j and j["est_hours"]]
        out[h] = sum(r) / len(r) if r else 1.0
    return out


def hours_of(job, host, n, sc):
    k = kind(job["id"])
    return job["est_hours"] * (n[k] / P.EPOCHS[k] * sc[host] if job.get("training") else 1.0)


def simulate(st, order, n, sc):
    """order = {台: [仕事]}。返すのは、仕事ごとの (台, GPU, 始まり, 終わり)（今からの時間）。"""
    now = {h: s["at"] for h, s in st.items()}
    log, sig = [], {}
    free = {}
    for h, s in st.items():
        for g in GPUS[h]:
            run = [(i, j) for i, j in s["jobs"].items() if g in j["gpu"].split(",") and not j["end"]]
            t = remaining(*run[0], n[kind(run[0][0])], now[h]) if run else 0.0
            free[h, g] = t
            if run:
                log.append((run[0][0], h, g, 0.0, t))
                sig[run[0][0]] = t
        sig.update({i: 0.0 for i, j in s["jobs"].items() if j["end"] and j["returncode"] == 0})
    ready = 0.0 if st["andrew"]["ready"] else None
    left = {h: list(v) for h, v in order.items()}

    def when(j, h):
        if j["id"].startswith("signals_check"):
            t = [sig.get("signals_H1_onH2"), sig.get("signals_H2_onH1")]
        elif j["id"].startswith("signals"):
            t = [sig.get(f"ght15_gtm_hand_{j['id'].split('_')[1]}_seed42")]
        elif j.get("needs"):
            t = [None if ready is None else ready + (0.1 if h == "andrew" and ready else 0)]
        else:
            t = [0.0]
        return None if None in t else max(t)
    while any(left.values()):
        best = None
        for (h, g), t in free.items():
            for k, j in enumerate(left[h]):
                w = when(j, h)
                if w is None:
                    continue
                s0 = max(t, w)
                if best is None or (s0, k) < best[0]:
                    best = ((s0, k), h, g, j)
                if w <= t:
                    break
        if best is None:
            raise RuntimeError("動かせる仕事が無い")
        (s0, _), h, g, j = best
        e = s0 + hours_of(j, h, n, sc)
        log.append((j["id"], h, g, s0, e))
        sig[j["id"]] = e
        if j["id"].startswith("signals_check"):
            ready = e
        free[h, g] = e
        left[h].remove(j)
    return log


def ends(log):
    g = max((x[4] for x in log if "_hand_all" not in x[0]), default=0.0)
    return g, max(x[4] for x in log)


def pending(st):
    """まだ始まっていない仕事の呼び名を、台ごとに。"""
    return {h: [code(i) for i in s["plan"] if i not in s["claimed"] and "_G13" not in i] for h, s in st.items()}


def arrange(host, codes, late=()):
    """台の中の順: 信号 → 優先の順（late に入れたものは最後）→ 手の塔の seed。"""
    key = {c: k for k, c in enumerate(["handH1", "handH2", "sigH1", "sigH2", "check"])}

    def rank(c):
        if c in key:
            return (0, key[c], "")
        if c.startswith("hand"):
            return (9, 0, c)
        b, _, s = c.partition("_s")
        r = RANK[b] if not s else 5
        return (1 if c in late else r, 0 if c == "G0" else 1, c)
    return sorted(codes, key=rank)


def search(st, n, sc):
    pe = pending(st)
    cond = [c for h in pe for c in pe[h] if c in FREE]
    fixed = {h: [c for c in pe[h] if c not in FREE] for h in pe}
    best = None
    late = {tuple(c for c in f if c in cond) for f in ((), ("G11",), ("G10",), ("G10", "G11"))}
    for asg in itertools.product(*([h for h in pe if h != "hinton" or c not in BIG] for c in cond)):
        for first in late:
            od = {h: arrange(h, fixed[h] + [c for c, a in zip(cond, asg) if a == h], first) for h in pe}
            log = simulate(st, {h: [JOB[h, c] for c in od[h]] for h in od}, n, sc)
            g, a = ends(log)
            moved = sum(c not in pe[h] for h in od for c in od[h])
            v = (round(g, 1), round(a, 1), len(first), moved)
            if best is None or v < best[0]:
                best = (v, od, log)
    return best


JOB = {}


def prepare(st):
    for h in st:
        for c in {*FREE, *pending(st)[h]}:
            JOB[h, c] = P.jobs(h, [c])[0]


def put(host, codes):
    """仕事の表を書き換える（別名で書いてから名前を替える）。始まった仕事の行は残す。"""
    cur = C.load(Q / f"plan_{host}.json") if host == "andrew" else json.loads(subprocess.run([SSH[host], host, f"cat {Q}/plan_{host}.json"], capture_output=True, text=True, check=True).stdout)
    keep = {code(j["id"]): j for j in cur["jobs"]}
    cur["jobs"] = [j for j in cur["jobs"] if j["id"] in CLAIMED[host]] + [keep.get(c) or JOB[host, c] for c in codes]
    tmp = Q / f"plan_{host}.json.new"
    C.write_json(tmp, cur)
    if host == "andrew":
        os.replace(tmp, Q / "plan_andrew.json")
    else:
        subprocess.run(["rsync", "-a", "-e", SSH[host], str(tmp), f"{host}:{Q}/"], check=True)
        subprocess.run([SSH[host], host, f"mv {Q}/plan_{host}.json.new {Q}/plan_{host}.json"], check=True)


CLAIMED = {}


def report(st, n, sc, log, title):
    print(f"== {title}  {C.now()}  epoch の見込み {({k: round(v, 1) for k, v in n.items()})}  実際の時間÷見積もり {({k: round(v, 2) for k, v in sc.items()})}")
    for h, s in st.items():
        for i, j in s["jobs"].items():
            if not j["end"] or j["returncode"]:
                p = f"epoch {j['epochs']} 済み（最良 {j['best']:.4f} @ {j['best_epoch']}、最後 {j['last']:.4f}、更新なし {j['stale']}）" if "epochs" in j else "1 epoch 目"
                print(f"  {h}{j['gpu']} {i}: {'失敗 rc=' + str(j['returncode']) if j['end'] else p if j['training'] else '動作中'}  {j.get('now', '')}")
    for x in sorted(log, key=lambda x: (x[1], x[2], x[3])):
        print(f"    {x[1]}{x[2]} {x[3]:5.1f} → {x[4]:5.1f} h  {x[0]}")
    g, a = ends(log)
    print(f"  把持塔の条件が揃うまで {g:.1f} 時間、手の塔の seed まで {a:.1f} 時間")
    return g, a


def main(cmd):
    st = states()
    n, sc = expected(st), scale(st)
    prepare(st)
    pe = pending(st)
    now_log = simulate(st, {h: [JOB[h, c] for c in pe[h]] for h in pe}, n, sc)
    g0, a0 = report(st, n, sc, now_log, "今の割り当て")
    if any("_G13" in i for s in st.values() for i in s["plan"]):
        return                                                    # G-13 を置いた後は、割り当て直さない
    if cmd == "show" or not any(c in FREE or c.startswith("hand") for v in pe.values() for c in v):
        return
    v, od, log = search(st, n, sc)
    g1, a1 = ends(log)
    if g0 - g1 < GAIN_H and a0 - a1 < GAIN_H or g1 > g0 + 0.05:
        print(f"  最も早い割り当てでも {g0 - g1:.2f} 時間しか縮まらないので、変えない")
        return
    report(st, n, sc, log, "組み直した割り当て")
    CLAIMED.update({h: set(s["claimed"]) for h, s in st.items()})
    for h in st:                                                 # 先に、別の台へ移る仕事を元の表から抜く
        put(h, [c for c in pe[h] if c in od[h]])
    time.sleep(5)
    after = states()
    for h in st:
        started = {code(i) for i in set(after[h]["claimed"]) - CLAIMED[h]}
        od = {x: [c for c in cs if c not in started] for x, cs in od.items()}
        CLAIMED[h] = set(after[h]["claimed"])
    for h in st:
        put(h, od[h])
    with (Q / "balance.jsonl").open("a") as f:
        f.write(json.dumps({"time": C.now(), "before": pe, "after": od, "hours_grasp": [round(g0, 2), round(g1, 2)], "hours_all": [round(a0, 2), round(a1, 2)]}, ensure_ascii=False) + "\n")
    print("  仕事の表を書き換えた")


if __name__ == "__main__":
    if sys.argv[1] == "state":
        print(json.dumps(state(sys.argv[2]), ensure_ascii=False))
    else:
        main(sys.argv[1])
