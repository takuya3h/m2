"""GPU 1 枚ぶんの順番待ち。割り当て表（保存先の queue/plan_<台>.json）の仕事を上から順に動かす（SPEC 6 章）。標準ライブラリだけで動く。

    gtm_queue.py --host andrew --gpu 0 --root <repo の根>

- 同じ台の 2 枚の GPU が同じ表を読み、先に空いた側が、次の仕事を 1 度だけ取る（queue/claim_<仕事> を作れた側が動かす）
- `needs` のファイルがまだ無い仕事は飛ばして、次に動かせる仕事を取る。動かせる仕事が無ければ 30 秒ごとに見直す
- 表は取るたびに読み直す（後から仕事を足せる）。表の `closed` が true で、残りの仕事が無ければ終わる
- 失敗しても次の仕事へ進む。開始・終了・終了コードは queue/<台><GPU>.jsonl に書く。時間の上限は無く、走っている学習は止めない"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import time
from pathlib import Path

P = Path("/home/ubuntu/slocal2/stage2pilot_store/grasp_tower_methods")
JST = dt.timezone(dt.timedelta(hours=9))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--gpu", required=True)
    ap.add_argument("--root", required=True)
    a = ap.parse_args()
    q = P / "queue"

    def note(**k):
        with (q / f"{a.host}{a.gpu}.jsonl").open("a") as f:
            f.write(json.dumps({"time": dt.datetime.now(JST).isoformat(timespec="seconds"), "host": a.host, "gpu": a.gpu, **k}, ensure_ascii=False) + "\n")

    def take():
        """次に動かせる仕事。(仕事, 残りが在るか)"""
        plan = json.loads((q / f"plan_{a.host}.json").read_text())
        left = False
        for j in plan["jobs"]:
            c = q / f"claim_{j['id']}"
            if c.exists() or str(j.get("gpu", a.gpu)) != a.gpu:
                continue
            left = True
            if all(Path(f).exists() for f in j.get("needs", [])):
                try:
                    c.mkdir()
                except FileExistsError:
                    continue
                return j, True
        return None, left or not plan.get("closed")

    note(event="lane_start", pid=os.getpid())
    while True:
        j, more = take()
        if j is None:
            if not more:
                break
            time.sleep(30)
            continue
        log = P / f"logs/{j['id']}.log"
        env = {**os.environ, "CUDA_VISIBLE_DEVICES": a.gpu, "R": a.root, "P": str(P), "PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True", "PY": os.environ.get("GTM_PY", "/home/ubuntu/slocal2/m2/.venv/bin/python"),
               "T": "experiments/analysis/grasp_tower_methods/tools"}
        t0 = time.time()
        with log.open("a") as f:
            p = subprocess.Popen(["bash", "-c", j["cmd"]], cwd=a.root, env=env, stdout=f, stderr=subprocess.STDOUT)
            note(event="start", id=j["id"], pid=p.pid, training=bool(j.get("training")), est_hours=j.get("est_hours"), log=str(log))
            rc = p.wait()
        note(event="end", id=j["id"], returncode=rc, hours=(time.time() - t0) / 3600)
    note(event="lane_end")


if __name__ == "__main__":
    main()
