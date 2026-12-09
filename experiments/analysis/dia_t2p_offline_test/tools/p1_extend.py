"""Task G の P1 の学習の長さの修正（spec.yaml meta.amendments 2026-12-09、利用者の決定）。GPU は run だけ。

引き金: 候補（学習前と各 epoch の終わり）から同点規則（対の道具 select_epoch.choose）で選んだ候補が学習前でなく、
かつ最後の epoch の val の overall mAP が、選んだ候補と小数第四位までの丸めで同じ run。
型のどれかの run が当たれば、その型の学ぶ腕の全部（全部の seed）を 8 epoch にする。P1 の空の腕も界面の bias が学ぶので延ばす。

延ばし方は最初から 8 epoch。train_t1b.py は界面の重みと epoch だけを保存し、最適化の状態（AdamW の moment）と
データの順序の状態を保存しないので、4 epoch 目の続きから同じ学習を作れない。
8 epoch の run は元の run と同じ名前で、置き場だけを分ける（$O/p1_e8、記録は $A/p1_e8）。対の道具（w_record.py、
aggregate.py）が run の名前を固定の形で引くため、名前を変えると対の道具を変えることになる。

    trigger4          4 epoch の run（$O/p1/runs）に引き金を当て、$A/p1/trigger_4ep.json を書く
    controls          引き金の判定の作り物の対照（$A/p1_e8/trigger_controls.json）
    plan              8 epoch の計画（$A/p1_e8/plan.json）を書く（回す前に commit・push する）
    run --seed S --gpu G   seed S の三つの腕を 8 epoch で一枚の GPU に同時に載せる（並べ方は 4 epoch と同じ）
    mark8             8 epoch の run に引き金を当て、印を $A/p1_e8/trigger_8ep.json に書く（それ以上は延ばさない）
    compare4          8 epoch の run の学習前と最初の 4 epoch の val を元の run と比べる（$A/p1_e8/first4_vs_4ep.json）
    plan-diff         4 epoch と 8 epoch を合わせた計画と完了の差（$A/p1_e8/plan_diff_all.json）
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys

import dt_common as D
import p1

sys.path.insert(0, str(D.ANALYSIS / "p1_tools"))
import select_epoch as SE  # noqa: E402

ROUND = 4
STORE4, DEST4 = D.O / "p1", D.ANALYSIS / "p1"
STORE8, DEST8 = D.O / "p1_e8", D.ANALYSIS / "p1_e8"
RUNNER = D.ANALYSIS / "tools/run_arm_e8.sh"
JST = dt.timezone(dt.timedelta(hours=9))


def judge(per_epoch: list[dict]) -> dict:
    """per_epoch: [{"epoch": e, "mAP": v}]（学習前 −1 を含む）→ 選んだ候補と引き金。"""
    sel = SE.choose([{"epoch": r["epoch"], "mAP": r["mAP"]} for r in per_epoch])
    last = max(per_epoch, key=lambda r: r["epoch"])
    fire = sel["epoch"] != -1 and round(last["mAP"], ROUND) == round(sel["mAP"], ROUND)
    return {"chosen_epoch": sel["epoch"], "chosen_mAP": sel["mAP"], "last_epoch": last["epoch"], "last_mAP": last["mAP"],
            "chosen_is_init": sel["epoch"] == -1, "trigger": fire,
            "per_epoch": [{"epoch": r["epoch"], "mAP": r["mAP"]} for r in sorted(per_epoch, key=lambda r: r["epoch"])]}


def run_state(store, run):
    d = store / "runs" / run
    ec = d / "exit_code.txt"
    if not ec.exists():
        return None, "走行中か未着手"
    if ec.read_text().strip() != "0":
        return None, f"exit {ec.read_text().strip()}"
    return json.loads((d / "work/t1b_result.json").read_text()), "完了"


def judge_runs(store, runs):
    out = {}
    for run in runs:
        res, state = run_state(store, run)
        out[run] = {"state": state, **({"epochs": res["epochs"], **judge(res["per_epoch_eval"])} if res else {})}
    return out


def cmd_trigger4(_):
    plan = D.read_json(DEST4 / "plan.json")
    runs = judge_runs(STORE4, [r["run"] for r in plan["runs"]])
    fired = sorted(r for r, v in runs.items() if v.get("trigger"))
    res = {"task_id": D.TASK_ID, "rule": "spec.yaml meta.amendments 2026-12-09 の (2)・(3)", "type": "P1",
           "judged_at": dt.datetime.now(JST).isoformat(timespec="seconds"), "git_head": D.git_head(),
           "runs": runs, "fired": fired, "extend_type_to_8": bool(fired),
           "not_finished": sorted(r for r, v in runs.items() if v["state"] != "完了")}
    D.write_json(DEST4 / "trigger_4ep.json", res)
    for r, v in runs.items():
        print(r, v["state"], *(() if "trigger" not in v else
                                (f"chosen ep{v['chosen_epoch']} {v['chosen_mAP']:.4f}", f"last ep{v['last_epoch']} {v['last_mAP']:.4f}",
                                 "引き金" if v["trigger"] else "")))
    print("延ばす" if fired else "延ばさない（完了した run の中では）", fired)


def cmd_controls(_):
    cases = {  # 学習前、epoch 0..3 の val mAP
        "last_best": ([0.70, 0.71, 0.72, 0.73, 0.74], True),
        "last_ties_middle_by_rounding": ([0.70, 0.71, 0.73001, 0.72, 0.73004], True),
        "middle_best": ([0.70, 0.71, 0.75, 0.72, 0.71], False),
        "init_chosen": ([0.73, 0.72, 0.725, 0.71, 0.70], False),
        "init_chosen_last_ties_init": ([0.7273, 0.72, 0.71, 0.72, 0.72731], False),
        "real_seed123_pred_noCF_shape": ([0.72735, 0.72924, 0.73091, 0.72953, 0.73431], True),
    }
    out = {}
    for name, (vals, expect) in cases.items():
        got = judge([{"epoch": i - 1, "mAP": v} for i, v in enumerate(vals)])
        out[name] = {"values": vals, "expected_extend": expect, "extend": got["trigger"], "chosen_epoch": got["chosen_epoch"],
                     "ok": got["trigger"] == expect}
    out["pass"] = all(v["ok"] for v in out.values())
    D.write_json(DEST8 / "trigger_controls.json", out)
    print({k: (v["ok"] if isinstance(v, dict) else v) for k, v in out.items()})
    if not out["pass"]:
        raise SystemExit("対照が通らない")


def cmd_plan(_):
    t4 = D.read_json(DEST4 / "trigger_4ep.json")
    if not t4["extend_type_to_8"]:
        raise SystemExit("引き金が当たっていない（4 epoch のまま進める）")
    plan4 = D.read_json(DEST4 / "plan.json")
    runs = [{**{k: r[k] for k in ("run", "type", "arm", "seed")}, "epochs": 8} for r in plan4["runs"]]
    not_run = [r["run"] for r in plan4["runs"] if t4["runs"][r["run"]]["state"] != "完了"]
    plan = {"task_id": D.TASK_ID, "type": "P1", "trainable": plan4["trainable"], "epochs": 8, "lr": plan4["lr"],
            "amendment": "spec.yaml meta.amendments 2026-12-09", "trigger_record": "p1/trigger_4ep.json", "fired": t4["fired"],
            "how": "最初から 8 epoch（train_t1b.py は最適化の状態とデータの順序の状態を保存しないので、続きからは同じ学習にならない）",
            "runner": "tools/run_arm_e8.sh（p1_tools/run_arm.sh との差は EPOCHS=8、設定を読む場所、説明の一行）",
            "store": str(STORE8), "dest": str(DEST8),
            "naming": "元の run と同じ名前で置き場だけを分ける（対の道具が run の名前を固定の形で引くため）",
            "arrangement": "RTX A6000、一枚に同時に三本（一つの seed の三つの腕を同じ GPU に載せる）。4 epoch と同じ",
            "order": "seed 123（GPU1）と seed 42（GPU0）を同時に、seed 456 は seed 42 の後に GPU0 で",
            "runs": runs,
            "replaced_4ep_not_run": [{"run": r, "reason": "引き金が型で当たったので、4 epoch では回さず 8 epoch の run で置き換えた"}
                                     for r in not_run if t4["runs"][r]["state"] == "走行中か未着手"],
            "omitted": plan4["omitted"], "git_head_at_write": D.git_head()}
    D.write_json(DEST8 / "plan.json", plan)
    print(f"wrote {DEST8 / 'plan.json'}: {len(runs)} runs; 4 epoch で回さない {plan['replaced_4ep_not_run']}")


def cmd_run(a):
    e = {**p1.env(), "DIA_STORE": str(STORE8), "DIA_DEST": str(DEST8), "DIA_SIG_DIR": str(STORE4 / "signals"),
         "CUDA_VISIBLE_DEVICES": str(a.gpu)}
    procs = [subprocess.Popen(["bash", str(RUNNER), "P1", arm, str(a.seed)], env=e) for arm in p1.ARMS]
    rcs = [p.wait() for p in procs]
    print(f"[p1_e8] seed {a.seed} gpu {a.gpu} rc {rcs}", flush=True)
    if any(rcs):
        sys.exit(1)


def cmd_mark8(_):
    plan = D.read_json(DEST8 / "plan.json")
    runs = judge_runs(STORE8, [r["run"] for r in plan["runs"]])
    res = {"task_id": D.TASK_ID, "rule": "spec.yaml meta.amendments 2026-12-09 の (6): 8 epoch でも引き金に当たる run に印を付け、それ以上延ばさない",
           "judged_at": dt.datetime.now(JST).isoformat(timespec="seconds"), "git_head": D.git_head(), "runs": runs,
           "marked": sorted(r for r, v in runs.items() if v.get("trigger")),
           "not_finished": sorted(r for r, v in runs.items() if v["state"] != "完了")}
    D.write_json(DEST8 / "trigger_8ep.json", res)
    print("印", res["marked"], "未完了", res["not_finished"])


def cmd_compare4(_):
    plan = D.read_json(DEST8 / "plan.json")
    out = {}
    for r in plan["runs"]:
        r8, s8 = run_state(STORE8, r["run"])
        r4, s4 = run_state(STORE4, r["run"])
        if r8 is None or r4 is None:
            out[r["run"]] = {"state_8ep": s8, "state_4ep": s4 if r4 is None else "完了",
                             "note": "比べる元の 4 epoch の run が無い" if s4 != "完了" else "8 epoch の run が終わっていない"}
            continue
        v8 = {e["epoch"]: e["mAP"] for e in r8["per_epoch_eval"] if e["epoch"] <= 3}
        v4 = {e["epoch"]: e["mAP"] for e in r4["per_epoch_eval"]}
        rows = [{"epoch": k, "mAP_4ep_run": v4[k], "mAP_8ep_run": v8[k], "diff": v8[k] - v4[k],
                 "equal": v8[k] == v4[k], "equal_rounded4": round(v8[k], ROUND) == round(v4[k], ROUND)} for k in sorted(v4)]
        out[r["run"]] = {"rows": rows, "all_equal": all(x["equal"] for x in rows),
                         "all_equal_rounded4": all(x["equal_rounded4"] for x in rows),
                         "max_abs_diff": max(abs(x["diff"]) for x in rows)}
    D.write_json(DEST8 / "first4_vs_4ep.json", {"task_id": D.TASK_ID, "rule": "spec.yaml meta.amendments 2026-12-09 の (4)", "runs": out})
    for k, v in out.items():
        print(k, v.get("all_equal"), v.get("all_equal_rounded4"), v.get("max_abs_diff"), v.get("note", ""))


def cmd_plan_diff(_):
    plan4, plan8 = D.read_json(DEST4 / "plan.json"), D.read_json(DEST8 / "plan.json")
    replaced = {x["run"] for x in plan8["replaced_4ep_not_run"]}
    sel8 = D.read_json(DEST8 / "selection.json")["runs"] if (DEST8 / "selection.json").exists() else {}
    t4 = D.read_json(DEST4 / "trigger_4ep.json")["runs"]
    planned = {("4ep", r["run"]) for r in plan4["runs"] if r["run"] not in replaced} | {("8ep", r["run"]) for r in plan8["runs"]}
    done = {("4ep", r) for r, v in t4.items() if v["state"] == "完了"}
    done |= {("8ep", r["run"]) for r in plan8["runs"] if run_state(STORE8, r["run"])[1] == "完了" and r["run"] in sel8}
    res = {"planned": len(planned), "completed": len(done & planned), "planned_not_completed": sorted(map(list, planned - done)),
           "completed_not_planned": sorted(map(list, done - planned)), "replaced_4ep_not_run": sorted(replaced),
           "empty": planned == done}
    D.write_json(DEST8 / "plan_diff_all.json", res)
    print(res)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("trigger4", "controls", "plan", "mark8", "compare4", "plan-diff"):
        sub.add_parser(name)
    r = sub.add_parser("run")
    r.add_argument("--seed", type=int, required=True, choices=D.SEEDS)
    r.add_argument("--gpu", type=int, required=True, choices=(0, 1))
    a = ap.parse_args()
    {"trigger4": cmd_trigger4, "controls": cmd_controls, "plan": cmd_plan, "run": cmd_run, "mark8": cmd_mark8,
     "compare4": cmd_compare4, "plan-diff": cmd_plan_diff}[a.cmd](a)


if __name__ == "__main__":
    main()
