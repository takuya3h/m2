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
    add [--dry-run]           seed 42 の選定から、外側の水準と残りの seed の run を計画に足す（commit・push してから待ち行列を回す）
    final                     採った水準の run を $O/p1_final に集め、対の select_epoch.py で選定し、印・検査・計画の差分を書く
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
MULT = {"0.1": 0.1, "0.333": 1 / 3, "1": 1.0, "3": 3.0, "10": 10.0, "30": 30.0, "100": 100.0, "1r": 1.0}
FILL = "1r"  # 波を三本にそろえる埋めの run（1 倍の回し直し。置き場は $O/p1_lr/m1r）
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


def members(b) -> list[dict]:
    """波の run の一覧。最初の計画の波（一つの水準の三つの腕）と、足した波（run ごとに水準と seed が違う）の両方を読む。"""
    if "members" in b:
        return b["members"]
    return [{"run": r, "arm": a, "seed": b["seed"], "level": b["level"], "film_lr": b["film_lr"], "store": b["store"]}
            for r, a in zip(b["runs"], b["arms"])]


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
    env = {**p1.env(), "DIA_DEST": str(DEST), "DIA_SIG_DIR": str(E.STORE4 / "signals"), "CUDA_VISIBLE_DEVICES": str(a.gpu)}
    procs = [subprocess.Popen(["bash", str(RUNNER), "P1", m["arm"], str(m["seed"])],
                              env={**env, "DIA_STORE": m["store"], "DIA_FILM_LR": repr(m["film_lr"])}) for m in members(b)]
    rcs = [p.wait() for p in procs]
    print(f"[p1_lr] {now()} batch {b['id']} gpu {a.gpu} rc {rcs} "
          + " ".join(f"m{m['level']}:{m['run']}:{state(m['level'], m['run'])}" for m in members(b)), flush=True)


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
                   and all(not run_dir(m["level"], m["run"]).exists() for m in members(b))]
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
            lrs = "、".join(f"m{m['level']}:{m['run'].removeprefix('dia_P1_')}" for m in members(b))
            print(f"[queue] {now()} gpu {g} batch {b['id']}（{lrs}）を始めた", flush=True)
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
    suspect = set()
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
                # 包む道具は学習の前に準備（環境の確認など）をするので、立ち上がりは学習のプロセスが見えない。二回続けて見えないときだけ異常
                if alive(tag, run):
                    suspect.discard(key)
                elif key in suspect:
                    bad.append(f"{key} 学習のプロセスが二回続けて（{a.interval} 秒あけて）見えないのに exit_code.txt が無い")
                else:
                    suspect.add(key)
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

def level_table() -> dict:
    """腕ごとの seed 42 の水準の値と選定（計画に在る seed 42 の水準と 1 倍。埋めの run は入れない）。"""
    plan = D.read_json(DEST / "plan.json")
    tags = sorted({r["level"] for r in plan["runs"] if r["seed"] == 42 and r["level"] != FILL} | {"1"}, key=lambda t: MULT[t])
    arms = {}
    for arm in p1.ARMS:
        vals = {t: level_value(t, arm, 42) for t in tags}
        lr_ok = {t: lr_matches(v["film_lr_recorded"], t) for t, v in vals.items() if "film_lr_recorded" in v}
        arms[arm] = {"levels": vals, "lr_recorded_equals_plan": lr_ok, **decide({t: v["value"] for t, v in vals.items()})}
    return arms


def cmd_levels(_):
    arms = level_table()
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


# ---- 足す（seed 42 の選定の後）----

SEEDS_REST = (123, 456)


def member(tag, arm, seed, role) -> dict:
    return {"run": p1.run_name(arm, seed), "arm": arm, "seed": seed, "level": tag, "mult": MULT[tag],
            "film_lr": lr_of(tag), "store": str(store_of(tag)), "role": role}


def unfinished(plan) -> list:
    return [(r["level"], r["run"], st) for r in plan["runs"] if (st := state(r["level"], r["run"])) not in ("完了", "発散")]


def needed(dec: dict, have: set) -> tuple[list, list]:
    """選定 {腕: decide の結果} と計画済みの (水準, run) → (足す run, 先回りの対の一覧)。

    端の腕は外側の水準（seed 42）を足す（(4)）。採った水準が 1 倍でない腕は seed 123・456 を足す（(5)）。
    端の腕の seed 123・456 は、端の水準と外側の水準のどちらが採られても間に合うよう先回りの候補にする（端の水準の対を先に）。
    """
    required, edge_pairs, outer_pairs = [], [], []
    for arm in p1.ARMS:
        d = dec[arm]
        if d["status"] == "外側を足す":
            required.append(member(d["extra"], arm, 42, "外側の水準（修正 2 の (4)）"))
            edge_pairs.append([member(d["chosen_first"], arm, s, f"先回り（{d['chosen_first']} 倍が採られたときだけ使う）")
                               for s in SEEDS_REST])
            outer_pairs.append([member(d["extra"], arm, s, f"先回り（{d['extra']} 倍が採られたときだけ使う）") for s in SEEDS_REST])
        elif d["chosen"] != "1":
            required += [member(d["chosen"], arm, s, "採った水準の残りの seed（修正 2 の (5)）") for s in SEEDS_REST]

    def fresh(ms):
        return [m for m in ms if (m["level"], m["run"]) not in have]
    return fresh(required), [fresh(p) for p in edge_pairs + outer_pairs if fresh(p)]


def assemble(required, pairs, fills_used, slots=6) -> list:
    """二枚の GPU の一巡（六本）に収まる分だけ先回りの対を入れ、三本に満たない波を 1 倍の回し直しで埋める（一枚に三本を保つ。(9)）。"""
    runs = list(required)
    for p in pairs:
        if len(runs) + len(p) <= slots:
            runs += p
    cand = [(a, s) for s in D.SEEDS for a in p1.ARMS if p1.run_name(a, s) not in fills_used]
    while len(runs) % 3:
        a, s = cand.pop(0)
        runs.append(member(FILL, a, s, "埋め（一枚に三本の並べ方を保つ。修正 2 の (9)。元の 1 倍の run と epoch ごとの val を比べる）"))
    return runs


def cmd_add(a):
    if subprocess.run(["pgrep", "-f", "p1_lr.py queue"], capture_output=True).returncode == 0:
        raise SystemExit("待ち行列（p1_lr.py queue）が動いている。止まってから足す")
    plan = D.read_json(DEST / "plan.json")
    if (left := unfinished(plan)):
        raise SystemExit(f"計画の run が終わっていない・失敗した: {left}")
    table = level_table()
    if (wait := {arm: t["missing"] for arm, t in table.items() if t["status"] == "待ち"}):
        raise SystemExit(f"seed 42 の水準の値がそろわない: {wait}")
    have = {(r["level"], r["run"]) for r in plan["runs"]} | {("1", p1.run_name(x, s)) for s in D.SEEDS for x in p1.ARMS}
    required, pairs = needed(table, have)
    summary = {arm: (t["status"], t.get("chosen", t.get("chosen_first")), t.get("extra")) for arm, t in table.items()}
    if not required:
        print("足す run は無い（final へ進める）", summary)
        return
    runs = assemble(required, pairs, {r["run"] for r in plan["runs"] if r["level"] == FILL})
    k = len(plan.get("additions", [])) + 1
    batches = [{"id": f"add{k}_{i // 3 + 1}", "members": runs[i:i + 3]} for i in range(0, len(runs), 3)]
    print(summary)
    for b in batches:
        print(b["id"], [(f"m{m['level']}", m["run"], m["role"]) for m in b["members"]])
    if a.dry_run:
        return
    plan["batches"] += batches
    plan["runs"] += [{**m, "batch": b["id"]} for b in batches for m in b["members"]]
    plan.setdefault("additions", []).append({
        "round": k, "written_at": now(), "git_head_at_write": D.git_head(),
        "decisions_seed42": {arm: {**{x: t[x] for x in t if x not in ("levels", "lr_recorded_equals_plan")},
                                   "values": {lv: v["value"] for lv, v in t["levels"].items()}} for arm, t in table.items()},
        "rule": ("外側の水準（(4)）と採った水準の残りの seed（(5)）を足す。端の腕の残りの seed は、二枚の GPU の一巡（六本）に"
                 "収まる分だけ、端の水準、外側の水準の順に先回りして回す（採られなかった水準の run は使わない）。"
                 "三本に満たない波は 1 倍の回し直し（置き場 m1r）で埋め、一枚に三本の並べ方を保つ（(9)）"),
        "batches": [b["id"] for b in batches]})
    D.write_json(DEST / "plan.json", plan)
    print(f"plan.json に {len(runs)} 本（{len(batches)} 波）を足した。commit・push してから待ち行列と見張りを立て直す")


# ---- 最後（採った水準の run の選定）----

FINAL_STORE, FINAL = D.O / "p1_final", D.ANALYSIS / "p1_final"
SELECT = D.ANALYSIS / "p1_tools/select_epoch.py"


def best_upto(per_epoch, last) -> dict:
    """候補を学習前から epoch last までに限った選定（対の select_epoch.choose、同点は早い方）。"""
    return E.SE.choose([{"epoch": e["epoch"], "mAP": e["mAP"]} for e in per_epoch if e["epoch"] <= last])


def plan_diff_all(plan) -> dict:
    plan4, plan8 = D.read_json(E.DEST4 / "plan.json"), D.read_json(E.DEST8 / "plan.json")
    replaced = {x["run"] for x in plan8["replaced_4ep_not_run"]}
    planned = ({("4ep", r["run"]) for r in plan4["runs"] if r["run"] not in replaced}
               | {("m1", r["run"]) for r in plan8["runs"]} | {(f"m{r['level']}", r["run"]) for r in plan["runs"]})
    ended = {("4ep", r) for (k, r) in planned if k == "4ep" and E.run_state(E.STORE4, r)[1] == "完了"}
    ended |= {(k, r) for (k, r) in planned if k != "4ep" and state(k[1:], r) in ("完了", "発散")}
    present = {("4ep", d.name) for d in (E.STORE4 / "runs").iterdir()} | {("m1", d.name) for d in (E.STORE8 / "runs").iterdir()}
    present |= {(s.name, d.name) for s in STORE_LR.glob("m*") for d in (s / "runs").iterdir()}
    smoke = {x for x in present if x[1].endswith("_smoke")}  # 回す前の試し（名前に _smoke。audit.md に記録）
    present -= smoke
    return {"planned": len(planned), "ended": len(ended & planned), "planned_not_ended": sorted(map(list, planned - ended)),
            "present_not_planned": sorted(map(list, present - planned)), "smoke_not_counted": sorted(map(list, smoke)),
            "replaced_4ep_not_run": sorted(replaced),
            "diverged": sorted([k, r] for (k, r) in planned if k != "4ep" and state(k[1:], r) == "発散"),
            "empty": planned == ended and present <= planned}


def cmd_final(_):
    plan = D.read_json(DEST / "plan.json")
    if (left := unfinished(plan)):
        raise SystemExit(f"計画の run が終わっていない・失敗した: {left}")
    table = level_table()
    if (open_ := {arm: t["status"] for arm, t in table.items() if t["status"] != "決定"}):
        raise SystemExit(f"選定が決まっていない腕（add で足す）: {open_}")
    rows = []
    for arm in p1.ARMS:
        lv = table[arm]["chosen"]
        for s in D.SEEDS:
            run = p1.run_name(arm, s)
            if (st := state(lv, run)) != "完了":
                raise SystemExit(f"採った水準 {lv} 倍の {run} が {st}（足す run が残っているなら add）")
            rows.append({"run": run, "type": "P1", "arm": arm, "seed": s, "level": lv, "mult": MULT[lv], "film_lr": lr_of(lv),
                         "source": str(run_dir(lv, run))})
    (FINAL_STORE / "runs").mkdir(parents=True, exist_ok=True)
    for r in rows:
        link = FINAL_STORE / "runs" / r["run"]
        if link.is_symlink():
            if link.resolve() != Path(r["source"]).resolve():
                raise SystemExit(f"{link} が別の run を指す: {link.resolve()}")
        else:
            link.symlink_to(r["source"])
    for name, src in (("plain", E.STORE4 / "plain"), ("signals", E.STORE4 / "signals")):
        if not (FINAL_STORE / name).is_symlink():
            (FINAL_STORE / name).symlink_to(src)
    fplan = {"task_id": D.TASK_ID, "type": "P1", "amendment": "spec.yaml meta.amendments 2026-12-09 の修正 1・2",
             "rule": "腕ごとに seed 42 で採った水準の run（三つの seed）。epoch は対の select_epoch.py（学習前を含む最良、同点は早い方）",
             "chosen_level": {arm: table[arm]["chosen"] for arm in p1.ARMS}, "runs": rows, "store": str(FINAL_STORE),
             "git_head_at_write": D.git_head()}
    D.write_json(FINAL / "plan.json", fplan)
    env = {**p1.env(), "DIA_STORE": str(FINAL_STORE), "DIA_DEST": str(FINAL), "DIA_SIG_DIR": str(E.STORE4 / "signals")}
    subprocess.run([sys.executable, str(SELECT), "--plan", str(FINAL / "plan.json"), "--store", str(FINAL_STORE),
                    "--out", str(FINAL / "selection.json")], env=env, check=True)
    sel = D.read_json(FINAL / "selection.json")["runs"]
    keys = {tuple(v["iface_keys"]) for v in sel.values()}
    checks, summary = {}, {}
    for r in rows:
        rec, run = sel[r["run"]], r["run"]
        res = json.loads((Path(r["source"]) / "work/t1b_result.json").read_text())
        j = E.judge(res["per_epoch_eval"])
        assert j["chosen_epoch"] == rec["epoch"], (run, j["chosen_epoch"], rec["epoch"])
        checks[run] = {"level": r["level"], "lr_recorded": res["film_lr"], "lr_planned": lr_of(r["level"]),
                       "lr_ok": lr_matches(res["film_lr"], r["level"]), "frozen_unchanged": rec["frozen_unchanged"],
                       "iface_keys": rec["iface_keys"], "iface_only": all(k.startswith("phase_iface.") for k in rec["iface_keys"]),
                       "trainable_flag": res["trainable"], "epochs": res["epochs"]}
        e4 = (E.run_state(E.STORE4, run)[0] or {}).get("per_epoch_eval")
        one = json.loads((run_dir("1", run) / "work/t1b_result.json").read_text())["per_epoch_eval"]
        summary[run] = {
            "arm": r["arm"], "seed": r["seed"], "level": r["level"], "chosen_epoch": rec["epoch"], "val_chosen_level": rec["mAP"],
            "mark_best_at_last_epoch": j["trigger"], "last_epoch_mAP": j["last_mAP"],
            "mark_outer_level_chosen": table[r["arm"]]["extra_chosen"],
            "val_4ep": (best_upto(e4, 3)["mAP"] if e4 else best_upto(one, 3)["mAP"]),
            "val_4ep_source": "4 epoch の run" if e4 else "4 epoch の run が無い。1 倍の 8 epoch の run の学習前〜epoch 3 から",
            "val_1x_8ep": best_upto(one, 7)["mAP"], "epoch_1x_8ep": best_upto(one, 7)["epoch"]}
    ok = {"lr_all": all(c["lr_ok"] for c in checks.values()), "frozen_all": all(c["frozen_unchanged"] for c in checks.values()),
          "iface_only_all": all(c["iface_only"] for c in checks.values()), "iface_keys_same_all": len(keys) == 1}
    diff = plan_diff_all(plan)
    levels = {arm: {"values_seed42": {lv: v["value"] for lv, v in t["levels"].items()},
                    "states_seed42": {lv: v["state"] for lv, v in t["levels"].items()},
                    **{x: t[x] for x in ("chosen_first", "extra", "chosen", "extra_chosen")}} for arm, t in table.items()}
    used = {(r["level"], r["run"]) for r in rows}
    spec = [{"level": r["level"], "run": r["run"], "role": r["role"], "used": (r["level"], r["run"]) in used}
            for r in plan["runs"] if r.get("role", "").startswith("先回り")]
    fills = {}
    for r in (x for x in plan["runs"] if x["level"] == FILL):
        a_ = {e["epoch"]: e["mAP"] for e in json.loads((run_dir(FILL, r["run"]) / "work/t1b_result.json").read_text())["per_epoch_eval"]}
        b_ = {e["epoch"]: e["mAP"] for e in json.loads((run_dir("1", r["run"]) / "work/t1b_result.json").read_text())["per_epoch_eval"]}
        fills[r["run"]] = {"all_equal": a_ == b_, "all_equal_rounded4": {k: round(v, 4) for k, v in a_.items()} == {k: round(v, 4) for k, v in b_.items()},
                           "max_abs_diff": max(abs(a_[k] - b_[k]) for k in b_), "rerun": a_, "original": b_}
    D.write_json(FINAL / "checks.json", {"task_id": D.TASK_ID, "ok": ok, "runs": checks})
    D.write_json(FINAL / "plan_diff_all.json", diff)
    D.write_json(FINAL / "summary.json", {"task_id": D.TASK_ID, "judged_at": now(), "git_head": D.git_head(),
                                          "levels": levels, "runs": summary, "speculative": spec, "fills_vs_1x": fills})
    print("検査", ok, "計画の差分が空", diff["empty"])
    for run, v in summary.items():
        print(run, f"m{v['level']}", "epoch", v["chosen_epoch"], f"{v['val_chosen_level']:.4f}", "4ep", f"{v['val_4ep']:.4f}",
              "1x8", f"{v['val_1x_8ep']:.4f}", "印(8)" if v["mark_best_at_last_epoch"] else "", "印(4)" if v["mark_outer_level_chosen"] else "")
    if not (all(ok.values()) and diff["empty"]):
        raise SystemExit("検査か計画の差分が通らない（記録は書いた。commit の前に確かめる）")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "queue", "levels", "controls", "final"):
        sub.add_parser(name)
    r = sub.add_parser("run")
    r.add_argument("--batch", required=True)
    r.add_argument("--gpu", type=int, required=True, choices=(0, 1))
    w = sub.add_parser("watch")
    w.add_argument("--interval", type=int, default=600)
    ad = sub.add_parser("add")
    ad.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    {"plan": cmd_plan, "run": cmd_run, "queue": cmd_queue, "watch": cmd_watch, "levels": cmd_levels,
     "controls": cmd_controls, "add": cmd_add, "final": cmd_final}[a.cmd](a)


if __name__ == "__main__":
    main()
