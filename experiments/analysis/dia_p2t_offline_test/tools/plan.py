"""計画（腕と seed の一覧）と、計画と完了の差（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task D、完了判定 k）。

    plan.py write [--omit <腕>:<理由> ...]   計画を plan.json に書く（回す前に置き、commit する）
    plan.py diff                               計画と完了した run（exit 0 かつ選定の記録に在る）の差を plan_diff.json に書く
    plan.py extend                             契約の修正（2026-12-09）: extend_decision.json が延ばす腕の延長の run を計画に足す
    plan.py lr-wave --rows <腕>:<seed>:<水準>,... --per-gpu 5 [--note ...] [--rule ...]
                                               契約の修正 2: 学習率の探索の run を一つの波として計画に足す
    plan.py w2-wave --rows <腕>:<seed>:<検出塔の側の学習率の水準>,... --per-gpu 3 [--epochs 8] [--note ...] [--rule ...]
                                               契約の修正 4: P1 の W2 の run を一つの波として計画に足す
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


def add_wave(plan: dict, rows: list[dict], per_gpu: int, gpus: int = 2, note: str | None = None) -> dict:
    """契約の修正 2（2026-12-09）: 学習率の探索の run を一つの波として計画に足す。rows の各行は type、arm、seed、lr。
    長さは 8 epoch。一枚に per_gpu 本ずつ GPU0 から詰め、最後に使う GPU が per_gpu 本に満たなければ、同じ設定の相方
    （mode dup。結果に使わない）で埋める（並べ方を 1 倍の 8 epoch の run と同じ一枚に per_gpu 本に揃える。修正 2 の (9)）。"""
    assert 0 < len(rows) <= gpus * per_gpu, len(rows)
    have = {r["run"] for r in plan["runs"]}
    full = [{"run": C.run_name(r["type"], r["arm"], r["seed"], C.LR_EPOCHS, r["lr"]), "type": r["type"], "arm": r["arm"],
             "seed": r["seed"], "epochs": C.LR_EPOCHS, "lr": r["lr"], **({"why": r["why"]} if r.get("why") else {})} for r in rows]
    dup = [r["run"] for r in full if r["run"] in have]
    assert not dup, f"計画に既に在る: {dup}"
    real = list(full)
    k = (-len(full)) % per_gpu
    assert k <= len(real), "相方の元が足りない"
    for src in real[::-1][:k]:  # 相方は後ろから別々の run の複写にする（run_arm.sh の dup は一つの設定に一本だけ）
        full.append({**src, "run": src["run"] + "_dup", "mode": "dup", "role": "companion"})
    wave = max(w["wave"] for w in plan["waves"]) + 1
    runs = list(plan["runs"]) + [{**r, "wave": wave, "gpu": j // per_gpu} for j, r in enumerate(full)]
    waves = list(plan["waves"]) + [{"wave": wave, "seed": sorted({r["seed"] for r in full}), "runs": [r["run"] for r in full]}]
    a2 = dict(plan.get("amendment2_2026_12_09", {}))
    a2.setdefault("waves", {})[str(wave)] = {"per_gpu": per_gpu, **({"note": note} if note else {})}
    return {**plan, "runs": runs, "waves": waves, "amendment2_2026_12_09": a2}


def parse_rows(spec: str, typ: str = TYPE) -> list[dict]:
    """"<腕>:<seed>:<水準>,..." を行に。"""
    out = []
    for item in spec.split(","):
        arm, seed, lv = item.strip().split(":")
        assert arm in C.ARMS and int(seed) in C.SEEDS and lv in C.LR_MULT, item
        out.append({"type": typ, "arm": arm, "seed": int(seed), "lr": lv})
    return out


def diff(plan: dict, completed: set[str], stopped: dict | None = None) -> dict:
    """stopped: run 名 → 状態（stopped・not_started。契約の修正 4 の A で止めた run と起動しなかった run。stopped_runs.json）。
    これらは「止めた」「起動しない」として一覧に残し、完了を求めない。"""
    stopped = stopped or {}
    planned = {r["run"] for r in plan["runs"]}
    active = planned - set(stopped)
    return {"planned": len(planned), "completed": len(completed & active),
            "stopped": sorted(n for n, s in stopped.items() if s == "stopped"),
            "not_started": sorted(n for n, s in stopped.items() if s == "not_started"),
            "stopped_not_planned": sorted(set(stopped) - planned),
            "planned_not_completed": sorted(active - completed),
            "completed_not_planned": sorted(completed - planned),
            "empty": active == completed and not (set(stopped) - planned)}


def completed_runs(store: Path, selection: Path) -> set[str]:
    sel = C.read_json(selection)["runs"] if selection.exists() else {}
    out = set()
    for d in (store / "runs").glob("dia_*"):
        ec = d / "exit_code.txt"
        if ec.exists() and ec.read_text().strip() == "0" and d.name in sel:
            out.add(d.name)
        elif d.name in sel and sel[d.name].get("diverged"):
            out.add(d.name)  # 契約の修正 2 の (7): 損失が発散して止まった探索の run は、発散として完了に数える
    return out


def add_w2_wave(plan: dict, rows: list[dict], per_gpu: int, gpus: int = 2, note: str | None = None,
                epochs: int = C.EPOCHS, pad: bool = True) -> dict:
    """契約の修正 4（2026-12-10）: P1 の W2 の run を一つの波として計画に足す。rows の各行は arm、seed、det_lr。
    長さは 4 epoch、interface の学習率は 1 倍。一枚に per_gpu 本ずつ GPU0 から詰め、最後に使う GPU が per_gpu 本に満たなければ、
    同じ設定の相方（mode dup。結果に使わない）で埋める（同じ seed の四つの腕を同じ並べ方で回す。修正 4 の C）。
    epochs: 利用者の決定（2026-12-10）で、これから起こす W2 の run は最初から 8 epoch で回す（4 epoch の値は epoch 3 までの候補から読む）。
    pad: False なら相方で埋めない（利用者の決定 2026-12-10 で波を待たずに詰めるので、同じ並べ方を保つ相方は要らない）。"""
    assert 0 < len(rows) <= gpus * per_gpu, len(rows)
    have = {r["run"] for r in plan["runs"]}
    full = [{"run": C.run_name("P1", r["arm"], r["seed"], epochs=epochs, trainable="w2", det_lr=r["det_lr"]), "type": "P1",
             "arm": r["arm"], "seed": r["seed"], "epochs": epochs, "trainable": "w2", "det_lr": r["det_lr"],
             "det_lr_value": C.DET_LR_VALUE[r["det_lr"]]} for r in rows]
    dup = [r["run"] for r in full if r["run"] in have]
    assert not dup, f"計画に既に在る: {dup}"
    real = list(full)
    k = (-len(full)) % per_gpu if pad else 0
    assert k <= len(real), "相方の元が足りない"
    for src in real[::-1][:k]:
        full.append({**src, "run": src["run"] + "_dup", "mode": "dup", "role": "companion"})
    wave = max(w["wave"] for w in plan["waves"]) + 1
    runs = list(plan["runs"]) + [{**r, "wave": wave, "gpu": j // per_gpu} for j, r in enumerate(full)]
    waves = list(plan["waves"]) + [{"wave": wave, "seed": sorted({r["seed"] for r in full}), "runs": [r["run"] for r in full]}]
    a4 = dict(plan.get("amendment4_2026_12_10", {}))
    a4.setdefault("waves", {})[str(wave)] = {"per_gpu": per_gpu, **({"note": note} if note else {})}
    return {**plan, "runs": runs, "waves": waves, "amendment4_2026_12_10": a4}


def parse_w2_rows(spec: str) -> list[dict]:
    """"<腕>:<seed>:<検出塔の側の学習率の水準>,..." を行に。"""
    out = []
    for item in spec.split(","):
        arm, seed, lv = item.strip().split(":")
        assert arm in C.W2_ARMS and int(seed) in C.SEEDS and lv in C.DET_LR_MULT, item
        out.append({"arm": arm, "seed": int(seed), "det_lr": lv})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", choices=("write", "diff", "extend", "lr-wave", "w2-wave"))
    ap.add_argument("--rows", default=None, help="lr-wave: <腕>:<seed>:<水準>,...")
    ap.add_argument("--rule", default=None, help="lr-wave: 修正 2 の計画の規則（計画に書く。初回だけ）")
    ap.add_argument("--omit", action="append", default=[])
    ap.add_argument("--controls", action="store_true")
    ap.add_argument("--per-gpu", type=int, default=2, help="extend: 延長の run を一枚に同時に載せる本数")
    ap.add_argument("--note", default=None, help="extend: 並べ方を変えた理由（計画に書く）")
    ap.add_argument("--epochs", type=int, default=C.EPOCHS, help="w2-wave: 学習の長さ（既定 4）")
    ap.add_argument("--no-pad", action="store_true", help="w2-wave: 最後の GPU を相方（_dup）で埋めない")
    a = ap.parse_args()
    if a.controls:
        plan = make_plan({})
        done = {r["run"] for r in plan["runs"]}
        full = diff(plan, done)
        one_less = diff(plan, done - {plan["runs"][0]["run"]})
        first = plan["runs"][0]["run"]
        stopped_ok = diff(plan, done - {first}, {first: "stopped"})  # 止めた run は一覧に在れば完了を求めない（修正 4）
        stopped_bad = diff(plan, done, {"dia_X_not_in_plan": "stopped"})  # 計画に無い run を止めたと書いた作り物
        out = {"full": full, "one_less": one_less, "stopped_listed": stopped_ok, "stopped_not_planned": stopped_bad,
               "pass": full["empty"] and len(one_less["planned_not_completed"]) == 1 and not one_less["empty"]
               and stopped_ok["empty"] and stopped_ok["stopped"] == [first] and not stopped_bad["empty"]}
        C.write_json(C.DEST / "b_plan_controls.json", out)
        print(out["pass"], one_less["planned_not_completed"])
        return
    if a.cmd == "w2-wave":
        plan = C.read_json(C.DEST / "plan.json")
        if a.rule:
            plan["amendment4_2026_12_10"] = {**plan.get("amendment4_2026_12_10", {}), "rule": a.rule}
        plan = add_w2_wave(plan, parse_w2_rows(a.rows), per_gpu=a.per_gpu, note=a.note, epochs=a.epochs, pad=not a.no_pad)
        C.write_json(C.DEST / "plan.json", plan)
        for w in plan["waves"]:
            print(w)
        return
    if a.cmd == "lr-wave":
        plan = C.read_json(C.DEST / "plan.json")
        if a.rule:
            plan["amendment2_2026_12_09"] = {**plan.get("amendment2_2026_12_09", {}), "rule": a.rule}
        plan = add_wave(plan, parse_rows(a.rows), per_gpu=a.per_gpu, note=a.note)
        C.write_json(C.DEST / "plan.json", plan)
        w = plan["waves"][-1]
        for r in plan["runs"]:
            if r["wave"] == w["wave"]:
                print(r["wave"], r["gpu"], r["run"], r.get("mode", ""))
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
        sp = C.DEST / "stopped_runs.json"
        stopped = {r["run"]: r["status"] for r in C.read_json(sp)["runs"]} if sp.exists() else {}
        done = completed_runs(C.STORE, C.DEST / "selection.json") | completed_runs(C.STORE, C.DEST / "selection_w2.json") \
            | completed_runs(C.STORE, C.DEST / "selection_w2_ep8.json")
        out = diff(plan, done, stopped)
        out["omitted"] = plan["omitted"]
        C.write_json(C.DEST / "plan_diff.json", out)
        print(out)


if __name__ == "__main__":
    main()
