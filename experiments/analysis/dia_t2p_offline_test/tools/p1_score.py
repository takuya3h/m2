"""Task G の P1 の val と test の採点（修正 2 の水準の選定の後）。対の道具（$A/p1_tools の score.py・w_record.py・order_check.py）を
$A/p1_final と $O/p1_final に向けて、決まった順で呼ぶだけ。順序の前提（選定と w の記録が commit・push 済み、構成と seed ごとに一度）は
対の score.py が確かめる。test は GPU（本体の .venv-relation-detr）。

    stage1 --gpu G   test: 検出塔単独、空の腕の三つの seed。val: 検出塔単独と全 run。w の記録（空の腕）。val の採点と選定の値の照合
                     → w.json と採点を commit・push してから stage2
    stage2 --gpu G   test: 入れ替えと予測の腕。順序の検査（order_check.py）
"""
from __future__ import annotations

import argparse
import subprocess
import sys

import dt_common as D
import p1
import p1_extend as E
import p1_lr as L

PY = f"{p1.BODY}/.venv-relation-detr/bin/python"
TOOLS = D.ANALYSIS / "p1_tools"


def call(script, *args, gpu=None):
    env = {**p1.env(), "DIA_STORE": str(L.FINAL_STORE), "DIA_DEST": str(L.FINAL), "DIA_SIG_DIR": str(E.STORE4 / "signals")}
    if gpu is not None:
        env["CUDA_VISIBLE_DEVICES"] = str(gpu)
    cmd = [PY, str(TOOLS / script), *args]
    print("$", " ".join(cmd[1:]), flush=True)
    subprocess.run(cmd, env=env, check=True)


def score(split, who, gpu):
    common = ["--plan", str(L.FINAL / "plan.json"), "--selection", str(L.FINAL / "selection.json"),
              "--w-record", str(L.FINAL / "w.json"), "--w-from", "empty", "--store", str(L.FINAL_STORE), "--dest", str(L.FINAL),
              "--sig-dir", str(E.STORE4 / "signals")]
    call("score.py", "--split", split, *(["--plain"] if who == "plain" else ["--run", who]), *common, gpu=gpu)


def runs_of(arm):
    return [p1.run_name(arm, s) for s in D.SEEDS]


def cmd_stage1(a):
    for who in ["plain", *runs_of("empty")]:
        score("test", who, a.gpu)
    for who in ["plain", *[r for arm in p1.ARMS for r in runs_of(arm)]]:
        score("val", who, a.gpu)
    call("w_record.py", "--arm", "empty", "--type", "P1", "--dest", str(L.FINAL))
    sel = D.read_json(L.FINAL / "selection.json")["runs"]
    rows = {r: {"selection_mAP": v["mAP"], "val_score_AP": D.read_json(L.FINAL / f"scores/val/{r}.json")["metrics"]["AP"]}
            for r, v in sel.items()}
    for v in rows.values():
        v["abs_diff"] = abs(v["val_score_AP"] - v["selection_mAP"])
    D.write_json(L.FINAL / "val_vs_selection.json", {"task_id": D.TASK_ID, "max_abs_diff": max(v["abs_diff"] for v in rows.values()),
                                                     "runs": rows})
    print("val の採点と選定の値の差の最大", max(v["abs_diff"] for v in rows.values()))


def cmd_stage2(a):
    for arm in ("shuffle", "pred_noCF"):
        for who in runs_of(arm):
            score("test", who, a.gpu)
    call("order_check.py", "--dest", str(L.FINAL), "--store", str(L.FINAL_STORE))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("stage1", "stage2"):
        s = sub.add_parser(name)
        s.add_argument("--gpu", type=int, required=True, choices=(0, 1))
    a = ap.parse_args()
    {"stage1": cmd_stage1, "stage2": cmd_stage2}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
