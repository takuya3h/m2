"""plan.json の波の run を、GPU の空きに随時起こす（T-2026-12-09-dia-p2t-offline-test-andrew）。

    run_fill.py --waves 9 [--max-per-gpu 5] [--min-free-mib 13000] [--settle 300] [--every 60] [--any-gpu]

利用者の決定（2026-12-10）: 波を待たずに詰める。run は計画の順に、計画の gpu の番号で起こす。その GPU で走っている
学習（train_t1b.py の本体）が max-per-gpu 本未満で、空きのメモリが min-free-mib 以上で、その GPU で最後に起こしてから
settle 秒が経っているときだけ、一本起こす（起こした run のメモリが載り切るのを待つ）。
run は別のセッションで起こし（この道具が止まっても学習は続く）、終わりを待たない。全て起こしたら終わる。
出力先が既に在る run は起こさない（二度起こさない）。行は JST の時刻つきで標準出力へ出す。
--any-gpu: 計画の GPU が条件を満たさず、ほかの GPU が満たせば、そちらで起こす（GPU は同じ型。起こした GPU を行に書く）。
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

JST = dt.timezone(dt.timedelta(hours=9))


def say(msg: str) -> None:
    print(f"[run_fill] {dt.datetime.now(JST):%Y-%m-%d %H:%M:%S} JST {msg}", flush=True)


def smi(query: str, kind: str = "gpu") -> list[list[str]]:
    out = subprocess.run(["nvidia-smi", f"--query-{kind}={query}", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, check=True).stdout
    return [[x.strip() for x in line.split(",")] for line in out.splitlines() if line.strip()]


def gpu_state() -> dict[int, dict]:
    """GPU の番号 → 空きのメモリ（MiB）と、載っている学習の run の名前。"""
    gpus = {int(i): {"uuid": u, "free": int(t) - int(m), "runs": set()}
            for i, u, t, m in smi("index,uuid,memory.total,memory.used")}
    by_uuid = {g["uuid"]: i for i, g in gpus.items()}
    for pid, uuid in smi("pid,gpu_uuid", "compute-apps"):
        try:
            cmd = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")
        except OSError:
            continue
        if any(c.endswith(b"train_t1b.py") for c in cmd) and b"--run-name" in cmd and uuid in by_uuid:
            gpus[by_uuid[uuid]]["runs"].add(cmd[cmd.index(b"--run-name") + 1].decode())
    return gpus


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--waves", required=True)
    ap.add_argument("--max-per-gpu", type=int, default=5)
    ap.add_argument("--min-free-mib", type=int, default=13000)
    ap.add_argument("--settle", type=int, default=300)
    ap.add_argument("--every", type=int, default=60)
    ap.add_argument("--any-gpu", action="store_true")
    a = ap.parse_args()
    plan = C.read_json(C.DEST / "plan.json")
    want = {int(w) for w in a.waves.split(",")}
    queue = [r for r in plan["runs"] if r["wave"] in want]
    tool = Path(__file__).resolve().parent / "run_arm.sh"
    last: dict[int, float] = {}
    launched: dict[str, int] = {}
    say(f"waves {sorted(want)} queue {[r['run'] for r in queue]} max_per_gpu {a.max_per_gpu} "
        f"min_free_mib {a.min_free_mib} settle {a.settle}s")
    while queue:
        st = gpu_state()
        def ok(g):
            # 起こしたばかりでまだ GPU に見えない run は、settle の間は起こさないことで数えない
            return (len(st[g]["runs"]) < a.max_per_gpu and st[g]["free"] >= a.min_free_mib
                    and time.time() - last.get(g, 0) >= a.settle)

        for r in list(queue):
            if (C.STORE / "runs" / r["run"]).exists():
                say(f"skip {r['run']}（出力先が既に在る）")
                queue.remove(r)
                continue
            planned = g = r["gpu"]
            if not ok(g):
                alt = [h for h in sorted(st) if h != g and ok(h)] if a.any_gpu else []
                if not alt:
                    continue
                g = alt[0]
            n = len(st[g]["runs"])
            env = dict(os.environ, CUDA_VISIBLE_DEVICES=str(g), DIA_EPOCHS=str(r.get("epochs", C.EPOCHS)),
                       DIA_LR=r.get("lr", "x1"), DIA_TRAINABLE=r.get("trainable", "film"), DIA_DET_LR=r.get("det_lr", "x1"))
            mode = [r["mode"]] if r.get("mode") else []
            p = subprocess.Popen(["bash", str(tool), r["type"], r["arm"], str(r["seed"])] + mode, env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, start_new_session=True)
            moved = "" if g == planned else f"（計画は GPU {planned}）"
            say(f"wave {r['wave']} start {r['run']} gpu {g}{moved} pid {p.pid}（載っている学習 {n} 本、空き {st[g]['free']} MiB）")
            launched[r["run"]] = g
            last[g] = time.time()
            queue.remove(r)
        if queue:
            time.sleep(a.every)
    say("全て起こした")


if __name__ == "__main__":
    main()
