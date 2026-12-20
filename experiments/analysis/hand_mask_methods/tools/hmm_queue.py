"""GPU 1 枚ぶんの順番待ち。割り当て表（records/plan.json）の仕事を上から順に動かす（SPEC §5）。標準ライブラリだけで動く。

    hmm_queue.py --plan records/plan.json --lane andrew0 --root <repo の根> --t0 <最初の学習を始めた時刻 ISO>

- 仕事は 1 つずつ。`group` が同じ続きの仕事は、同じ GPU で同時に動かす
- `training: true` の仕事は、始める時刻＋見積もりが t0＋24 時間を超えるなら始めない（記録だけ残す）。走っている学習は止めない
- `needs` に書いたファイルが在るまで待つ（ほかの車線の出力を使う仕事。待つ間も 24 時間の判定をする）
- 失敗しても次の仕事へ進む。開始・終了・終了コードは保存先の queue/<lane>.jsonl に書く"""
from __future__ import annotations

import argparse
import datetime as dt
import itertools
import json
import os
import subprocess
import time
from pathlib import Path

P = Path("/home/ubuntu/slocal2/stage2pilot_store/hand_mask_methods")
JST = dt.timezone(dt.timedelta(hours=9))
LIMIT = 24 * 3600


def now():
    return dt.datetime.now(JST)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--lane", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--t0", required=True)
    a = ap.parse_args()
    lane = json.loads(Path(a.plan).read_text())["lanes"][a.lane]
    t0 = dt.datetime.fromisoformat(a.t0)
    q = P / "queue"
    q.mkdir(parents=True, exist_ok=True)

    def note(**k):
        with (q / f"{a.lane}.jsonl").open("a") as f:
            f.write(json.dumps({"time": now().isoformat(timespec="seconds"), "lane": a.lane, **k}, ensure_ascii=False) + "\n")

    def late(j):
        """見積もりを足すと 24 時間を超えるか。"""
        return j.get("training") and (now() - t0).total_seconds() + j["est_hours"] * 3600 > LIMIT

    note(event="lane_start", gpu=lane["gpu"], pid=os.getpid(), t0=a.t0)
    for _, js in itertools.groupby(lane["jobs"], key=lambda j: j.get("group") or j["id"]):
        run = []
        for j in js:
            miss = [f for f in j.get("needs", []) if not Path(f).exists()]
            if miss:
                note(event="wait", id=j["id"], needs=miss)
            while miss and not late(j) and (now() - t0).total_seconds() < LIMIT * 1.5:
                time.sleep(30)
                miss = [f for f in j.get("needs", []) if not Path(f).exists()]
            if miss or late(j):
                note(event="not_started", id=j["id"], reason="要るファイルが無い" if miss else "見積もりを足すと 24 時間を超える", est_hours=j.get("est_hours"), hours_since_t0=(now() - t0).total_seconds() / 3600)
                continue
            if j.get("claim"):        # 同じ台の 2 つの車線に書いた仕事は、先に空いた側が 1 度だけ動かす
                try:
                    (q / f"claim_{j['claim']}").mkdir()
                except FileExistsError:
                    note(event="claimed_elsewhere", id=j["id"])
                    continue
            log = P / f"logs/{j['id']}.log"
            env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(lane["gpu"]), "GPU": str(lane["gpu"]), "R": a.root, "P": str(P), "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True", **j.get("env", {})}
            f = log.open("a")
            p = subprocess.Popen(["bash", "-c", j["cmd"]], cwd=a.root, env=env, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
            note(event="start", id=j["id"], pid=p.pid, training=bool(j.get("training")), est_hours=j.get("est_hours"), log=str(log))
            run.append((j, p, time.time()))
        while run:
            for x in list(run):
                if x[1].poll() is not None:
                    note(event="end", id=x[0]["id"], returncode=x[1].returncode, hours=(time.time() - x[2]) / 3600)
                    run.remove(x)
            time.sleep(5)
    note(event="lane_end")


if __name__ == "__main__":
    main()
