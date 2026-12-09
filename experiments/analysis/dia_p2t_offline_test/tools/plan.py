"""計画（腕と seed の一覧）と、計画と完了の差（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task D、完了判定 k）。

    plan.py write [--omit <腕>:<理由> ...]   計画を plan.json に書く（回す前に置き、commit する）
    plan.py diff                               計画と完了した run（exit 0 かつ選定の記録に在る）の差を plan_diff.json に書く
    plan.py extend                             契約の修正（2026-12-09）: extend_decision.json が延ばす腕の延長の run を計画に足す
    plan.py --controls                         記録を一件外した写しで差が一件になることを示す

並べ方: 一枚の GPU（RTX A6000）に同時に二本。三つの波で、波ごとに一つの seed の四つの腕を GPU0 と GPU1 に二本ずつ載せる。
全ての腕が同じ並べ方（同じ GPU の型、一枚に同時に二本）で回る。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

TYPE = "P2L"


def make_plan(omit: dict[str, str]) -> dict:
    runs, waves = [], []
    arms = [a for a in C.ARMS if a not in omit]
    for w, seed in enumerate(C.SEEDS):
        order = arms if w % 2 == 0 else arms[len(arms) // 2:] + arms[:len(arms) // 2]
        slots = []
        for i, arm in enumerate(order):
            gpu = 0 if i < (len(order) + 1) // 2 else 1
            r = {"run": C.run_name(TYPE, arm, seed), "type": TYPE, "arm": arm, "seed": seed, "wave": w + 1, "gpu": gpu}
            runs.append(r)
            slots.append(r["run"])
        waves.append({"wave": w + 1, "seed": seed, "runs": slots})
    return {"task_id": C.TASK_ID, "type": TYPE, "trainable": "W1（界面だけ）", "epochs": C.EPOCHS,
            "arrangement": "RTX A6000、一枚に同時に二本（波ごとに GPU0 と GPU1 へ二本ずつ）", "runs": runs, "waves": waves,
            "omitted": [{"arm": a, "seeds": list(C.SEEDS), "reason": r} for a, r in omit.items()],
            "empty_arm_seeds_note": "空の腕は SPEC 2.3 節で seed 42 の一本だが、P2L の空の腕は bias が学ぶ（Task B で確かめた）ので三つの seed を回す"}


def extend_plan(plan: dict, decision: dict, gpus: int = 2, per_gpu: int = 2, note: str | None = None) -> dict:
    """契約の修正（2026-12-09）: 延ばす型の学ぶ腕の全部を延長の run として計画に足す。並べ方は一枚に per_gpu 本。
    最後の波が一枚に per_gpu 本に満たないときは、同じ設定の相方（mode dup。結果に使わない）を同じ GPU に載せて本数を揃える。
    すでに足した延長の行（epochs が 4 でない行）は外してから足し直す（並べ方を変えて計画を書き直すため）。"""
    t = decision["types"][TYPE]
    if not t["extend"]:
        return plan
    plan = {**plan, "runs": [r for r in plan["runs"] if r.get("epochs", C.EPOCHS) == C.EPOCHS]}
    keep = {r["wave"] for r in plan["runs"]}
    plan["waves"] = [w for w in plan["waves"] if w["wave"] in keep]
    rows = [{"run": C.run_name(TYPE, a, s, t["epochs"]), "type": TYPE, "arm": a, "seed": s, "epochs": t["epochs"]}
            for s in C.SEEDS for a in t["arms_extended"]]
    w0, slots = max(w["wave"] for w in plan["waves"]), gpus * per_gpu
    runs, waves = list(plan["runs"]), list(plan["waves"])
    for i in range(0, len(rows), slots):
        chunk, wave = rows[i:i + slots], w0 + 1 + i // slots
        if len(chunk) % per_gpu:
            last = chunk[-1]
            chunk = chunk + [{**last, "run": last["run"] + "_dup", "mode": "dup", "role": "companion"}]
        for j, r in enumerate(chunk):
            runs.append({**r, "wave": wave, "gpu": j // per_gpu})
        waves.append({"wave": wave, "seed": sorted({r["seed"] for r in chunk}), "runs": [r["run"] for r in chunk]})
    return {**plan, "runs": runs, "waves": waves,
            "amendment_2026_12_09": {"extend": True, "epochs": t["epochs"], "arms_extended": t["arms_extended"],
                                     "triggered_runs": t["triggered_runs"],
                                     "per_gpu": per_gpu,
                                     "note": "延長の run は最初から 8 epoch で回す（4 epoch の重みには最適化の状態と乱数の状態が無い）。"
                                             f"_dup は並べ方（一枚に {per_gpu} 本）を揃えるための相方で、結果に使わない",
                                     **({"arrangement_note": note} if note else {})}}


def diff(plan: dict, completed: set[str]) -> dict:
    planned = {r["run"] for r in plan["runs"]}
    return {"planned": len(planned), "completed": len(completed & planned), "planned_not_completed": sorted(planned - completed),
            "completed_not_planned": sorted(completed - planned), "empty": planned == completed}


def completed_runs(store: Path, selection: Path) -> set[str]:
    sel = C.read_json(selection)["runs"] if selection.exists() else {}
    out = set()
    for d in (store / "runs").glob("dia_*"):
        ec = d / "exit_code.txt"
        if ec.exists() and ec.read_text().strip() == "0" and d.name in sel:
            out.add(d.name)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", choices=("write", "diff", "extend"))
    ap.add_argument("--omit", action="append", default=[])
    ap.add_argument("--controls", action="store_true")
    ap.add_argument("--per-gpu", type=int, default=2, help="extend: 延長の run を一枚に同時に載せる本数")
    ap.add_argument("--note", default=None, help="extend: 並べ方を変えた理由（計画に書く）")
    a = ap.parse_args()
    if a.controls:
        plan = make_plan({})
        done = {r["run"] for r in plan["runs"]}
        full = diff(plan, done)
        one_less = diff(plan, done - {plan["runs"][0]["run"]})
        out = {"full": full, "one_less": one_less,
               "pass": full["empty"] and len(one_less["planned_not_completed"]) == 1 and not one_less["empty"]}
        C.write_json(C.DEST / "b_plan_controls.json", out)
        print(out["pass"], one_less["planned_not_completed"])
        return
    if a.cmd == "extend":
        plan = extend_plan(C.read_json(C.DEST / "plan.json"), C.read_json(C.DEST / "extend_decision.json"),
                           per_gpu=a.per_gpu, note=a.note)
        C.write_json(C.DEST / "plan.json", plan)
        for w in plan["waves"]:
            print(w)
        return
    if a.cmd == "write":
        omit = dict(o.split(":", 1) for o in a.omit)
        plan = make_plan(omit)
        C.write_json(C.DEST / "plan.json", plan)
        for w in plan["waves"]:
            print(w)
    else:
        plan = C.read_json(C.DEST / "plan.json")
        out = diff(plan, completed_runs(C.STORE, C.DEST / "selection.json"))
        out["omitted"] = plan["omitted"]
        C.write_json(C.DEST / "plan_diff.json", out)
        print(out)


if __name__ == "__main__":
    main()
