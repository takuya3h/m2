"""Task G の P1 の界面の学習率の探索（spec.yaml meta.amendments 2026-12-09 の修正 2、利用者の決定）。GPU は run だけ。

倍率は 1/3、1、3、10、30（基準は train_t1b.py の --film-lr の既定値）。長さは全部 8 epoch、候補は学習前と 8 つの epoch の終わり。
1 倍は修正 1 の 8 epoch の run（$O/p1_e8）をそのまま使う。腕ごとに seed 42 で五水準を比べ、水準の値は候補の中の val の
overall mAP の最良。最も高い水準を採り、同点（小数第四位までの丸め）は 1 倍に近い方（倍率の対数の絶対値が小さい方。1/3 と 3 が
同点ならさらに小さい倍率。T→P の select_runs.py と同じ定義）。端（1/3 か 30）が採られたら外側（1/10 か 100）を一度だけ足す。
発散（train_t1b.py が「loss not finite」で exit 1）した水準は、学習前の値をその水準の値とする。

run の名前は正準のまま（dia_P1_<腕>_seed<seed>）で、置き場を水準ごとに分ける（$O/p1_lr/m<倍率>/runs）。

    plan                      計画（$A/p1_lr/plan.json）を書く（回す前に commit・push する）
    run --batch ID --gpu G    計画の波（一つの水準の三本）を一枚の GPU に同時に載せる
    queue                     計画の波を、空いた GPU から順に回す（GPU ごとの関門を待つ。計画が push 済みであることを確かめる）
    watch                     10 分ごとに見る。異常（exit 1）、新しい発散（exit 2）、全部の終わり（exit 0）で止まる
    levels                    seed 42 の水準の値と選定（$A/p1_lr/level_selection.json）
    controls                  水準の選び方と学習率の検査の作り物の対照（$A/p1_lr/controls.json）
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import dt_common as D
import p1
import p1_extend as E

DEST = D.ANALYSIS / "p1_lr"
STORE_LR = D.O / "p1_lr"
RUNNER = D.ANALYSIS / "tools/run_arm_lr.sh"
TRAIN = Path(p1.BODY) / "scripts/train_t1b.py"
MULT = {"0.1": 0.1, "0.333": 1 / 3, "1": 1.0, "3": 3.0, "10": 10.0, "30": 30.0, "100": 100.0}
LEVELS = ("0.333", "1", "3", "10", "30")
OUTER = {"0.333": "0.1", "30": "100"}
FIRST_ORDER = ("30", "0.333", "3", "10")  # 30 倍を先に（発散の有無が早く分かる）
GATES = {0: [p1.run_name(a, 456) for a in p1.ARMS], 1: [p1.run_name(a, 123) for a in p1.ARMS]}  # 1 倍の 8 epoch の後に使う
BRANCH = "refs/remotes/origin/feat/dia-t2p-offline-test-bengio"
JST = dt.timezone(dt.timedelta(hours=9))
LOGS = STORE_LR / "logs"


def now():
    return dt.datetime.now(JST).strftime("%m-%d %H:%M JST")


def base_film_lr() -> float:
    m = re.search(r'"--film-lr", type=float, default=([0-9.eE+-]+)\)', TRAIN.read_text())
    return float(m.group(1))


def lr_of(tag: str) -> float:
    return base_film_lr() * MULT[tag]


def lr_matches(recorded: float, tag: str) -> bool:
    """run の記録の界面の学習率（t1b_result.json の film_lr）が計画の値と一致するか。"""
    return recorded == lr_of(tag)


def store_of(tag: str):
    return E.STORE8 if tag == "1" else STORE_LR / f"m{tag}"


def run_dir(tag, run):
    return store_of(tag) / "runs" / run


def state(tag, run) -> str:
    d = run_dir(tag, run)
    if not d.exists():
        return "未着手"
    ec = d / "exit_code.txt"
    if not ec.exists():
        return "走行中"
    rc = ec.read_text().strip()
    if rc == "0":
        return "完了"
    if rc == "1" and "[t1b] loss not finite, stop" in (d / "train.log").read_text(errors="replace"):
        return "発散"
    return f"失敗（exit {rc}）"


def choose(values: dict) -> str:
    """{倍率の名: 値} → 採る水準。丸めて最大、同点は (|log 倍率|, 倍率) の小さい方。"""
    top = max(round(v, 4) for v in values.values())
    return sorted((t for t, v in values.items() if round(v, 4) == top), key=lambda t: (abs(math.log(MULT[t])), MULT[t]))[0]


def decide(values: dict) -> dict:
    """seed 42 の水準の値 {名: 値か None} → 選定の状態。"""
    if any(values.get(t) is None for t in LEVELS):
        return {"status": "待ち", "missing": [t for t in LEVELS if values.get(t) is None]}
    base = {t: values[t] for t in LEVELS}
    first = choose(base)
    if first not in OUTER:
        return {"status": "決定", "chosen_first": first, "extra": None, "chosen": first, "extra_chosen": False}
    out = OUTER[first]
    if values.get(out) is None:
        return {"status": "外側を足す", "chosen_first": first, "extra": out}
    ch = choose({**base, out: values[out]})
    return {"status": "決定", "chosen_first": first, "extra": out, "chosen": ch, "extra_chosen": ch == out}


def init_value(arm, seed):
    res, _ = E.run_state(E.STORE8, p1.run_name(arm, seed))
    return None if res is None else next(e["mAP"] for e in res["per_epoch_eval"] if e["epoch"] == -1)


def level_value(tag, arm, seed) -> dict:
    run = p1.run_name(arm, seed)
    st = state(tag, run)
    if st == "完了":
        res = json.loads((run_dir(tag, run) / "work/t1b_result.json").read_text())
        pe = [{"epoch": e["epoch"], "mAP": e["mAP"]} for e in res["per_epoch_eval"]]
        best = max(pe, key=lambda e: e["mAP"])
        return {"state": st, "value": best["mAP"], "best_epoch_raw": best["epoch"], "per_epoch": pe,
                "film_lr_recorded": res["film_lr"], "epochs": res["epochs"]}
    if st == "発散":
        log = (run_dir(tag, run) / "train.log").read_text(errors="replace")
        return {"state": st, "value": init_value(arm, seed), "diverged": True,
                "epochs_evaluated_before_divergence": re.findall(r"\[ep(\d+)\] val mAP=([0-9.]+)", log)}
    return {"state": st, "value": None}


# ---- 計画 ----

def batch(tag, seed, arms=p1.ARMS, bid=None):
    return {"id": bid or f"s{seed}_m{tag}", "level": tag, "seed": seed, "runs": [p1.run_name(a, seed) for a in arms],
            "arms": list(arms), "film_lr": lr_of(tag), "store": str(store_of(tag))}


def cmd_plan(_):
    if (DEST / "plan.json").exists():
        raise SystemExit("plan.json は既に在る（足すときは別の命令で）")
    base = base_film_lr()
    batches = [batch(t, 42) for t in FIRST_ORDER]
    runs = [{"run": r, "arm": a, "seed": b["seed"], "level": b["level"], "mult": MULT[b["level"]], "film_lr": b["film_lr"],
             "store": b["store"], "batch": b["id"]} for b in batches for r, a in zip(b["runs"], b["arms"])]
    plan = {"task_id": D.TASK_ID, "type": "P1", "amendment": "spec.yaml meta.amendments 2026-12-09 の修正 2",
            "base_film_lr": base, "base_source": f"{TRAIN.relative_to(p1.BODY)} の --film-lr の既定値（sha256 {D.sha256(TRAIN)}）",
            "levels": [{"tag": t, "mult": MULT[t], "film_lr": lr_of(t)} for t in LEVELS],
            "outer": {k: {"tag": v, "mult": MULT[v], "film_lr": lr_of(v)} for k, v in OUTER.items()},
            "arms": list(p1.ARMS), "epochs": 8,
            "value_rule": "水準の値はその水準の候補（学習前と 8 つの epoch の終わり）の val の overall mAP の最良。最も高い水準を採る",
            "tie_rule": "小数第四位までの丸めが同じなら 1 倍に近い方（倍率の対数の絶対値が小さい方。1/3 と 3 が同点なら 1/3）",
            "divergence_rule": "train_t1b.py が loss not finite で exit 1 した水準は、学習前の値をその水準の値とし、発散を記録する",
            "reused_1x": {"store": str(E.STORE8), "plan": "p1_e8/plan.json", "runs": [p1.run_name(a, s) for s in D.SEEDS for a in p1.ARMS]},
            "arrangement": "RTX A6000、一枚に同時に三本（1 倍の 8 epoch の run と同じ）。一つの水準の三つの腕を同じ GPU に載せる",
            "gates": {str(g): {"wait_for_exit_of": [str(E.STORE8 / "runs" / r) for r in rs]} for g, rs in GATES.items()},
            "order": "波は batches の順に、空いた GPU から。GPU1 は 1 倍の seed 123 の後、GPU0 は 1 倍の seed 456 の後",
            "later": ("端の外側の水準（seed 42）と、採った水準が 1 倍でない腕の seed 123・456 は、seed 42 の選定の後に計画へ足し、"
                      "commit・push してから回す。三本に満たない波は、規則 (9) に従い並べ方を変えた旨と 1 倍の run 一本の"
                      "同じ並べ方での回し直しを計画に書くか、同じ並べ方を保つ埋め方を計画に書いてから回す"),
            "batches": batches, "runs": runs, "git_head_at_write": D.git_head()}
    D.write_json(DEST / "plan.json", plan)
    for b in batches:
        print(b["id"], f"{b['film_lr']:.6g}", b["runs"])


def cmd_run(a):
    plan = D.read_json(DEST / "plan.json")
    b = next(x for x in plan["batches"] if x["id"] == a.batch)
    env = {**p1.env(), "DIA_STORE": b["store"], "DIA_DEST": str(DEST), "DIA_SIG_DIR": str(E.STORE4 / "signals"),
           "DIA_FILM_LR": repr(b["film_lr"]), "CUDA_VISIBLE_DEVICES": str(a.gpu)}
    procs = [subprocess.Popen(["bash", str(RUNNER), "P1", arm, str(b["seed"])], env=env) for arm in b["arms"]]
    rcs = [p.wait() for p in procs]
    print(f"[p1_lr] {now()} batch {b['id']} gpu {a.gpu} rc {rcs} "
          + " ".join(f"{r}:{state(b['level'], r)}" for r in b["runs"]), flush=True)


# ---- 待ち行列 ----

def gpu_uuid(g):
    return subprocess.run(["nvidia-smi", "-i", str(g), "--query-gpu=uuid", "--format=csv,noheader"],
                          capture_output=True, text=True).stdout.strip()


def gpu_busy(g) -> bool:
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            cmd = open(f"/proc/{pid}/cmdline", "rb").read()
            if b"train_t1b.py" in cmd and f"CUDA_VISIBLE_DEVICES={g}".encode() in open(f"/proc/{pid}/environ", "rb").read().split(b"\0"):
                return True
        except OSError:
            continue
    apps = subprocess.run(["nvidia-smi", "--query-compute-apps=gpu_uuid", "--format=csv,noheader"],
                          capture_output=True, text=True).stdout
    return gpu_uuid(g) in apps


def gate_ok(g) -> bool:
    return all((E.STORE8 / "runs" / r / "exit_code.txt").exists() for r in GATES[g])


def plan_pushed() -> bool:
    rel = str((DEST / "plan.json").relative_to(D.ROOT))
    clean = subprocess.run(["git", "-C", str(D.ROOT), "diff", "--quiet", "HEAD", "--", rel]).returncode == 0
    c = subprocess.run(["git", "-C", str(D.ROOT), "log", "-1", "--format=%H", "--", rel], capture_output=True, text=True).stdout.strip()
    pushed = bool(c) and subprocess.run(["git", "-C", str(D.ROOT), "merge-base", "--is-ancestor", c, BRANCH]).returncode == 0
    return clean and pushed


def cmd_queue(_):
    LOGS.mkdir(parents=True, exist_ok=True)
    launched, started, streak = {}, set(), {0: 0, 1: 0}
    print(f"[queue] {now()} 開始", flush=True)
    while True:
        plan = D.read_json(DEST / "plan.json")
        pending = [b for b in plan["batches"] if b["id"] not in started
                   and all(not run_dir(b["level"], r).exists() for r in b["runs"])]
        for g in (0, 1):
            if g in launched:
                p, bid = launched[g]
                if p.poll() is None:
                    continue
                print(f"[queue] {now()} gpu {g} batch {bid} 終わり（rc {p.returncode}）", flush=True)
                del launched[g]
            if not pending or not gate_ok(g):
                continue
            if gpu_busy(g):
                streak[g] = 0
                continue
            streak[g] += 1
            if streak[g] < 2:  # 二回続けて空いているとき（60 秒おき）だけ使う
                continue
            if not plan_pushed():
                print(f"[queue] {now()} 計画が commit・push されていないので待つ", flush=True)
                continue
            b = pending.pop(0)
            started.add(b["id"])
            log = open(LOGS / f"{b['id']}.out", "a")
            p = subprocess.Popen([sys.executable, __file__, "run", "--batch", b["id"], "--gpu", str(g)],
                                 stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            launched[g] = (p, b["id"])
            streak[g] = 0
            print(f"[queue] {now()} gpu {g} batch {b['id']}（film_lr {b['film_lr']:.6g}）を始めた", flush=True)
        if not pending and not launched:
            print(f"[queue] {now()} 計画の波を全て回し終えた", flush=True)
            return
        time.sleep(60)


# ---- 見張り ----

def planned_runs():
    out = [("1", r["run"]) for r in D.read_json(E.DEST8 / "plan.json")["runs"]]
    if (DEST / "plan.json").exists():
        out += [(r["level"], r["run"]) for r in D.read_json(DEST / "plan.json")["runs"]]
    return out


def alive(tag, run) -> bool:
    pat = f"--ckpt-dir {run_dir(tag, run)}/ckpt"
    return subprocess.run(["pgrep", "-f", "--", pat], capture_output=True).returncode == 0


def cmd_watch(a):
    LOGS.mkdir(parents=True, exist_ok=True)
    seen_p = LOGS / "watch_seen_divergence.json"
    seen = set(json.loads(seen_p.read_text())) if seen_p.exists() else set()
    while True:
        bad, new_div, line, n_end, runs = [], [], [now()], 0, planned_runs()
        for tag, run in runs:
            st, key, d = state(tag, run), f"m{tag}/{run}", run_dir(tag, run)
            short = f"m{tag}:{run.removeprefix('dia_P1_')}"
            if st in ("完了", "発散"):
                n_end += 1
                if st == "発散" and key not in seen:
                    new_div.append(key)
                line.append(f"{short} {st}")
                continue
            if st.startswith("失敗"):
                bad.append(f"{key} {st}")
                continue
            if st == "走行中":
                log = (d / "train.log").read_text(errors="replace") if (d / "train.log").exists() else ""
                m = re.search(r"Traceback|CUDA out of memory|Killed", log)
                if m:
                    bad.append(f"{key} 学習の記録に {m.group(0)}")
                if not alive(tag, run):
                    time.sleep(30)
                    if not (d / "exit_code.txt").exists() and not alive(tag, run):
                        bad.append(f"{key} 学習のプロセスが無いのに exit_code.txt が無い")
                ep = re.findall(r"\[ep(\d+)\] val mAP=([0-9.]+)", log)
                line.append(f"{short} " + (f"ep{ep[-1][0]} {ep[-1][1]}" if ep else "学習前の評価の後"))
            else:
                line.append(f"{short} 未着手")
        if any(state(t, r) == "未着手" for t, r in runs) and not any(
                subprocess.run(["pgrep", "-f", pat], capture_output=True).returncode == 0
                for pat in ("p1_lr.py queue", "p1_extend.py run")):
            bad.append("未着手の run が計画に在るのに、回す側（p1_lr.py queue か p1_extend.py run）が居ない")
        with open(LOGS / "watch.log", "a") as f:
            f.write(" | ".join(line) + "\n")
        if bad:
            print(f"[異常] {now()}", *bad, sep="\n  ")
            sys.exit(1)
        if new_div:
            seen_p.write_text(json.dumps(sorted(seen | set(new_div)), ensure_ascii=False))
            print(f"[発散] {now()}", *new_div, sep="\n  ")
            sys.exit(2)
        if n_end == len(runs):
            print(f"[終わり] {now()} 計画の {n_end} 本が全て終わった（完了か発散）")
            sys.exit(0)
        time.sleep(a.interval)


# ---- 選定と対照 ----

def cmd_levels(_):
    plan = D.read_json(DEST / "plan.json")
    tags = sorted({r["level"] for r in plan["runs"] if r["seed"] == 42} | {"1"}, key=lambda t: MULT[t])
    arms = {}
    for arm in p1.ARMS:
        vals = {t: level_value(t, arm, 42) for t in tags}
        lr_ok = {t: lr_matches(v["film_lr_recorded"], t) for t, v in vals.items() if "film_lr_recorded" in v}
        arms[arm] = {"levels": vals, "lr_recorded_equals_plan": lr_ok, **decide({t: v["value"] for t, v in vals.items()})}
    res = {"task_id": D.TASK_ID, "rule": "spec.yaml meta.amendments 2026-12-09 の修正 2 の (3)・(4)・(7)", "seed": 42,
           "judged_at": now(), "git_head": D.git_head(), "arms": arms}
    D.write_json(DEST / "level_selection.json", res)
    for arm, v in arms.items():
        print(arm, {t: (None if x["value"] is None else round(x["value"], 4), x["state"]) for t, x in v["levels"].items()},
              v["status"], v.get("chosen"), "外側:" + str(v.get("extra")), "lr 一致:" + str(all(v["lr_recorded_equals_plan"].values())))


def cmd_controls(_):
    cases = {
        "edge_low_adds_0.1": ({"0.333": 0.74, "1": 0.73, "3": 0.72, "10": 0.71, "30": 0.70}, ("外側を足す", "0.1")),
        "edge_high_adds_100": ({"0.333": 0.70, "1": 0.71, "3": 0.72, "10": 0.73, "30": 0.74}, ("外側を足す", "100")),
        "middle_no_extra": ({"0.333": 0.70, "1": 0.71, "3": 0.74, "10": 0.73, "30": 0.72}, ("決定", "3")),
        "tie_prefers_1x": ({"0.333": 0.70, "1": 0.73001, "3": 0.73004, "10": 0.72, "30": 0.71}, ("決定", "1")),
        "tie_third_vs_3_prefers_third": ({"0.333": 0.73001, "1": 0.72, "3": 0.73004, "10": 0.72, "30": 0.71}, ("外側を足す", "0.1")),
        "all_init_prefers_1x": ({t: 0.7273450248398429 for t in LEVELS}, ("決定", "1")),
        "extra_wins_marked": ({"0.333": 0.70, "1": 0.71, "3": 0.72, "10": 0.73, "30": 0.74, "100": 0.75}, ("決定", "100")),
        "extra_loses": ({"0.333": 0.70, "1": 0.71, "3": 0.72, "10": 0.73, "30": 0.74, "100": 0.60}, ("決定", "30")),
        "extra_ties_keeps_30": ({"0.333": 0.70, "1": 0.71, "3": 0.72, "10": 0.73, "30": 0.74001, "100": 0.74004}, ("決定", "30")),
    }
    out = {}
    for name, (vals, (st, tag)) in cases.items():
        got = decide(vals)
        got_tag = got.get("chosen") if got["status"] == "決定" else got.get("extra")
        out[name] = {"values": vals, "expected": [st, tag], "got": got, "ok": got["status"] == st and got_tag == tag}
    out["extra_wins_marked"]["ok"] &= out["extra_wins_marked"]["got"].get("extra_chosen") is True
    out["tie_third_vs_3_prefers_third"]["ok"] &= out["tie_third_vs_3_prefers_third"]["got"].get("chosen_first") == "0.333"
    # 学習率の検査: 計画の値と一致する記録は通り、違う値の作り物は通らない
    out["lr_check_true"] = {"recorded": lr_of("3"), "planned": lr_of("3"), "ok": lr_matches(lr_of("3"), "3")}
    out["lr_check_fake"] = {"recorded": base_film_lr(), "planned": lr_of("3"), "ok": not lr_matches(base_film_lr(), "3")}
    out["base_film_lr"] = {"value": base_film_lr(), "ok": base_film_lr() == 5e-4}
    out["pass"] = all(v["ok"] for v in out.values())
    D.write_json(DEST / "controls.json", out)
    print({k: (v["ok"] if isinstance(v, dict) else v) for k, v in out.items()})
    if not out["pass"]:
        raise SystemExit("対照が通らない")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "queue", "levels", "controls"):
        sub.add_parser(name)
    r = sub.add_parser("run")
    r.add_argument("--batch", required=True)
    r.add_argument("--gpu", type=int, required=True, choices=(0, 1))
    w = sub.add_parser("watch")
    w.add_argument("--interval", type=int, default=600)
    a = ap.parse_args()
    {"plan": cmd_plan, "run": cmd_run, "queue": cmd_queue, "watch": cmd_watch, "levels": cmd_levels,
     "controls": cmd_controls}[a.cmd](a)


if __name__ == "__main__":
    main()
