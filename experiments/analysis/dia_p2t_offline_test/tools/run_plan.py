"""plan.json の波を順に回す（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task D）。

    run_plan.py [--waves 1,2,3]

波ごとに、その波の run を plan.json の gpu の番号で run_arm.sh に渡して同時に起こし、全てが終わるのを待つ。
一本でも exit が 0 でなければ、次の波へ進まずに止まる（回し直さない。利用者に示す）。
ただし学習率の探索の run（計画の行に lr が在り x1 でない。契約の修正 2）が損失の発散（train.log の
"[t1b] loss not finite, stop"）で止まったものは、発散として記録して続ける（修正 2 の (7)。値は学習前の値）。
行は JST の時刻つきで標準出力へ出す。
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

JST = dt.timezone(dt.timedelta(hours=9))


def say(msg: str) -> None:
    print(f"[run_plan] {dt.datetime.now(JST):%Y-%m-%d %H:%M:%S} JST {msg}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--waves", default=None)
    a = ap.parse_args()
    plan = C.read_json(C.DEST / "plan.json")
    want = {int(w) for w in a.waves.split(",")} if a.waves else {w["wave"] for w in plan["waves"]}
    tool = Path(__file__).resolve().parent / "run_arm.sh"
    for w in plan["waves"]:
        if w["wave"] not in want:
            continue
        rows = [r for r in plan["runs"] if r["wave"] == w["wave"]]
        procs = []
        for r in rows:
            env = dict(os.environ, CUDA_VISIBLE_DEVICES=str(r["gpu"]), DIA_EPOCHS=str(r.get("epochs", C.EPOCHS)),
                       DIA_LR=r.get("lr", "x1"), DIA_TRAINABLE=r.get("trainable", "film"), DIA_DET_LR=r.get("det_lr", "x1"))
            mode = [r["mode"]] if r.get("mode") else []
            p = subprocess.Popen(["bash", str(tool), r["type"], r["arm"], str(r["seed"])] + mode, env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
            procs.append((r, p))
            say(f"wave {w['wave']} start {r['run']} gpu {r['gpu']} pid {p.pid}")
        rcs = {}
        for r, p in procs:
            rcs[r["run"]] = p.wait()
            say(f"wave {w['wave']} end {r['run']} rc {rcs[r['run']]}")
        for r in rows:
            log = C.STORE / "runs" / r["run"] / "train.log"
            if (rcs[r["run"]] and r.get("lr", "x1") != "x1" and log.exists()
                    and "[t1b] loss not finite, stop" in log.read_text(errors="replace")):
                say(f"wave {w['wave']} {r['run']} は損失が発散して止まった（修正 2 の (7)。続ける）")
                rcs[r["run"]] = 0
        if any(rcs.values()):
            say(f"wave {w['wave']} に失敗がある。止まる: {rcs}")
            sys.exit(1)
    say("done")


if __name__ == "__main__":
    main()
