"""計画（腕と seed の一覧）と、計画と完了の差（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task D、完了判定 k）。

    plan.py write [--omit <腕>:<理由> ...]   計画を plan.json に書く（回す前に置き、commit する）
    plan.py diff                               計画と完了した run（exit 0 かつ選定の記録に在る）の差を plan_diff.json に書く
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
    ap.add_argument("cmd", nargs="?", choices=("write", "diff"))
    ap.add_argument("--omit", action="append", default=[])
    ap.add_argument("--controls", action="store_true")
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
