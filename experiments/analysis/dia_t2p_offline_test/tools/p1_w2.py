"""修正 4（spec.yaml meta.amendments 2026-12-10 の四つ目）の道具。P1 の W2 と、修正 2 の打ち切りの一覧。GPU は run だけ。

    stopped        修正 2 の run の一覧（完了・止めた・未起動、止めた epoch、epoch ごとの val）を $A/p1_lr/stopped.json に書く
    signals        正解の腕の信号（八工程の one-hot、disinfection は零）を $O/p1_w2/signals_gt に作り、確かめと hash を
                   $A/p1_w2/signals_gt.json に書く
    plan           $A/p1_w2/plan.json を書く（回す前に commit・push する）
    run --batch B --gpu G   束 B の三本を一枚の GPU に同時に載せて回す
    queue          計画の束を順に、空いた GPU に載せる（計画が push 済みでなければ起動しない）
    monitor        60 秒ごとに異常と状態の変化を見て一行出し、--every 秒（既定 15 分）ごとに状態と終わりの見込みを出す
    smoke          正解の腕の 1/10 倍で試走（1 epoch・6 step・val 20 枚。置き場は $O/p1_w2/smoke）
    w1final        修正 4 の B。W1 を 1 倍・8 epoch の run で確定する（$A/p1_final の plan・selection・checks・summary）
    plan6          修正 6 の規則（外れた水準の 8 epoch の run を 4 epoch で止める）を plan.json に足す（rev 3。止める前に commit・push する）
    stopper [--dry-run]   修正 6。引き金が外れた水準の 8 epoch の run を、4 epoch 目の val の記録と引き金の判定の後で止め、
                   $A/p1_w2/stopped.json に載せる。止めた後に、凍結の確かめの代わり（proxy）を走らせる
    plan7          修正 7（利用者の決定 2026-12-10 21 時台 JST）。1/10 倍を、引き金によらず全部の腕 8 epoch の水準にする（rev 5）
    plan9          修正 9（andrew の知らせ 2026-12-10 21 時台 JST）。他の seed の引き金（plan.json の external_triggers）と、一枚 5 本までの並べ方（rev 7）
    pack           修正 9 の待ち行列。計画の run を一本ずつ、学習の run が 5 本未満でメモリが空いている GPU に載せる（queue の代わり）
    plan8          修正 8（利用者の決定 2026-12-10 21 時台 JST）。修正 7 を取り消し、1/10 倍を修正 5・6 の扱いに戻す（rev 6）
    proxy --gpu G [--control]   修正 6 の (3)。止めた run の 4 epoch 目の重みで val を作り直し、学習中の予測との差を参考の値として記録する
                   （w2_proxy.py。止めた run の凍結は未確認）。--control は終わった run での対照（学習前・4 epoch 目・凍結した重みに 1% の揺れ）
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time

import dt_common as D
import numpy as np
import p1
import p1_lr as L

DEST = D.ANALYSIS / "p1_w2"
STORE = D.O / "p1_w2"
GT_DIR = STORE / "signals_gt"
SIG_DIR = D.O / "p1" / "signals"          # 予測と入れ替えの信号は W1 と同じ（変えないもの）
RUNNER = D.ANALYSIS / "tools/run_arm_w2.sh"
STOPPED = DEST / "stopped.json"           # 修正 6: 引き金が外れた水準の 8 epoch の run を 4 epoch で止めた一覧
PROXY = DEST / "frozen_proxy.json"        # 修正 6 の (3): 止めた run の凍結の確かめの代わり
PROXY_TOOL = D.ANALYSIS / "tools/w2_proxy.py"
STOP_AFTER = 4                            # 修正 6: 止めるのは 4 epoch 目の val の記録（ログの "[t1b][ep4 "）の後
ARMS = ("empty", "pred_noCF", "shuffle", "gt")
DET_LR = 1e-4                             # train_t1b.py の --lr の既定値（検出塔の側の学ぶ重みの学習率。群ごとの倍率は param_dict.finetune_t1b のまま）
FILM_LR = 5e-4                            # interface の学習率の 1 倍（train_t1b.py の --film-lr の既定値。W1 の 1 倍と同じ）
LEVELS = {"1": 1.0, "0.333": 1 / 3, "0.1": 0.1}
OUTER = {"1": ("3", 3.0), "0.1": ("0.0333", 1 / 30)}
EPOCHS = 4
SEED = 42                                 # bengio の分担（andrew は 123）
STEPS = 4809                              # 1 epoch の step 数（train.log の det_steps/ep）
# 並べ方: 一枚の GPU に同時に三本。最初の波は空・予測・正解の 1/3 倍と 1/10 倍（4 epoch）。修正 5 により未起動の束は最初から 8 epoch
# （引き金は最初の 4 epoch で判定）。入れ替えの束を先に回す（1/3 倍と 1/10 倍の回し直しが要るかを早く決めるため）
BATCHES = [
    {"id": "w1_l0.333", "wave": 1, "members": [("empty", "0.333", 4), ("pred_noCF", "0.333", 4), ("gt", "0.333", 4)]},
    {"id": "w1_l0.1", "wave": 1, "members": [("empty", "0.1", 4), ("pred_noCF", "0.1", 4), ("gt", "0.1", 4)]},
    {"id": "w2_shuffle", "wave": 2, "members": [("shuffle", "0.333", 8), ("shuffle", "0.1", 8), ("shuffle", "1", 8)]},
    {"id": "w2_l1", "wave": 2, "members": [("empty", "1", 8), ("pred_noCF", "1", 8), ("gt", "1", 8)]},
]
# 条件つきの束: その水準の引き金が当たったときだけ回す（4 epoch で回した三つの腕を最初から 8 epoch で回し直す）
CONDITIONAL = [{"id": f"c_l{t}_e8", "wave": 3, "level": t, "members": [(a, t, 8) for a in ("empty", "pred_noCF", "gt")]}
               for t in ("0.333", "0.1")]
LOGS = STORE / "logs"
JST = dt.timezone(dt.timedelta(hours=9))


def now():
    return dt.datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S JST")


def run_name(arm, seed):
    return f"dia_P1W2_{arm}_seed{seed}"


def store_of(tag, epochs=EPOCHS):
    return STORE / (f"l{tag}" if epochs == 4 else f"l{tag}_e{epochs}")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ---- 修正 2 の打ち切りの一覧 ----

def cmd_stopped(_):
    sys.path.insert(0, str(D.ROOT / "scripts"))
    from stage2pilot import det_metrics as M  # noqa: E402
    plan = D.read_json(L.DEST / "plan.json")
    ann = str(D.ROOT / "data/annotations/egosurgery_tool_folds/A/instances_val.json")
    rows = []
    for r in plan["runs"]:
        d = D.Path(r["store"]) / "runs" / r["run"]
        row = {**{k: r[k] for k in ("run", "arm", "seed", "level", "mult", "film_lr", "batch")}, "store": r["store"]}
        if not d.exists():
            row.update(state="未起動（起動しない）")
        else:
            ec = d / "exit_code.txt"
            log = (d / "train.log").read_text(errors="replace")
            done = [int(m) for m in re.findall(r"\[t1b\]\[ep(\d+)\] val mAP=", log)]
            step = re.findall(r"\[t1b\]\[ep(\d+) (\d+)/(\d+)\]", log)
            tag = "ctrl" if r["arm"] == "empty" else "inj"
            per = {}
            for e in [-1, *sorted(done)]:
                f = d / "work/predictions" / f"val_{tag}_ep{e}.json.gz"
                per[str(e)] = {"val_mAP": M.summary(ann, M.load_results(f))["AP"], "file": str(f.relative_to(D.O))}
            row.update(state="完了" if ec.exists() and ec.read_text().strip() == "0" else ("止めた" if not ec.exists() else f"exit {ec.read_text().strip()}"),
                       epochs_completed=len(done), val_by_epoch=per, outputs_kept=True,
                       stopped_in={"epoch": int(step[-1][0]) + 1, "step": int(step[-1][1]), "steps_per_epoch": int(step[-1][2])}
                       if not ec.exists() and step else None,
                       end_or_stop=(d / "end.txt").read_text().strip() if (d / "end.txt").exists() else "2026-12-10 12:25 JST に止めた（待ち行列とその配下を止めた）")
        rows.append(row)
        print(row["run"], row["level"], row["state"], row.get("epochs_completed"), row.get("stopped_in"), flush=True)
    out = {"task_id": D.TASK_ID, "amendment": "spec.yaml meta.amendments 2026-12-10（修正 4）の A", "written_at": now(), "git_head": D.git_head(),
           "note": "epoch の番号は 1 から数える（train_t1b.py の ep0 = 1 epoch 目の終わり）。val_by_epoch の -1 は学習前。値は保存済みの val の予測を記録と同じ計算（det_metrics.summary）で採点した値。"
                   "1 倍の水準は修正 1 の 8 epoch の run（$O/p1_e8）で、この一覧の外",
           "runs": rows}
    D.write_json(L.DEST / "stopped.json", out)
    print("wrote", L.DEST / "stopped.json")


# ---- 正解の信号 ----

def gt_signal(part, fids):
    lab = {f: int(v) for _, fr, labs in D.sequences(D.fold()[part]) for f, v in zip(fr, labs)}
    assert set(lab) == set(fids), (part, len(set(lab) ^ set(fids)))
    m98, p8 = D.map98(), D.phase8()
    x = np.zeros((len(fids), len(p8)), np.float32)
    for i, f in enumerate(fids):
        k = m98[lab[f]]
        if k != D.IGNORE:
            x[i, k] = 1.0
    return x, lab


def matches_gt(x, fids, lab) -> bool:
    m98 = D.map98()
    want = np.array([m98[lab[f]] for f in fids])
    keep = want != D.IGNORE
    one_hot_ok = np.all((x == 0) | (x == 1)) and np.all(x[keep].sum(1) == 1) and np.all(x[~keep] == 0)
    return bool(one_hot_ok and np.array_equal(x[keep].argmax(1), want[keep]))


def cmd_signals(_):
    GT_DIR.mkdir(parents=True, exist_ok=True)
    out = {"task_id": D.TASK_ID, "written_at": now(), "git_head": D.git_head(),
           "source": "工程の正解（data/processed/phase_manifest、dt_common.sequences。工程塔の学習と同じ出所）。九工程 → 八工程（dt_common.map98）、disinfection は零",
           "phase8": D.phase8(), "frame_order": "W1 の予測の信号（$O/p1/signals/seed42/pred_<part>.npz）の frame_ids の順", "parts": {}}
    for part in ("train", "val"):
        with np.load(SIG_DIR / "seed42" / f"pred_{part}.npz") as z:
            fids = [str(v) for v in z["frame_ids"]]
            assert z["x"].shape[1] == 8
        x, lab = gt_signal(part, fids)
        f = GT_DIR / f"gt_{part}.npz"
        np.savez(f, frame_ids=np.array(fids), x=x)
        with np.load(f) as z:
            xr, fr = z["x"], [str(v) for v in z["frame_ids"]]
        bad = xr.copy()
        i = int(np.flatnonzero(bad.sum(1) == 1)[0])
        bad[i] = np.roll(bad[i], 1)               # 一フレームを別の工程に書き換えた写し
        out["parts"][part] = {"file": str(f), "sha256": sha256(f), "frames": len(fids), "dim": int(xr.shape[1]),
                              "zero_rows_disinfection": int((xr.sum(1) == 0).sum()),
                              "matches_phase_gt": matches_gt(xr, fr, lab) and fr == fids,
                              "one_frame_changed_copy_matches": matches_gt(bad, fr, lab), "changed_frame": fr[i]}
        print(part, out["parts"][part], flush=True)
    out["ok"] = all(v["matches_phase_gt"] and not v["one_frame_changed_copy_matches"] for v in out["parts"].values())
    DEST.mkdir(parents=True, exist_ok=True)
    D.write_json(DEST / "signals_gt.json", out)


# ---- 計画 ----

def members(b):
    return [{"run": run_name(arm, SEED), "arm": arm, "seed": SEED, "level": tag, "mult": LEVELS[tag], "det_lr": DET_LR * LEVELS[tag],
             "film_lr": FILM_LR, "epochs": ep, "store": str(store_of(tag, ep))} for arm, tag, ep in b["members"]]


def key(r):
    return f"{r['run']}@{r['level']}" + ("" if r["epochs"] == 4 else f"_e{r['epochs']}")


def cmd_plan(_):
    gt = D.read_json(DEST / "signals_gt.json")
    assert gt["ok"], "正解の信号の確かめが通っていない"
    runs = [{**m, "batch": b["id"], "wave": b["wave"]} for b in BATCHES for m in members(b)]
    runs += [{**m, "batch": b["id"], "wave": b["wave"], "condition": f"水準 {b['level']} の引き金が当たったとき"} for b in CONDITIONAL for m in members(b)]
    plan = {"task_id": D.TASK_ID, "amendment": "spec.yaml meta.amendments 2026-12-10（修正 4）の C・D", "type": "P1", "trainable": "W2（--trainable w2: "
            "interface と、decoder の最後の層とその層のクラスと枠のヘッド。scripts/stage2pilot/pd_model.w2_parameter_names）",
            "arms": list(ARMS), "seed": SEED, "seed_split": "bengio が 42、andrew が 123。seed 456 は水準の選定の後に先に空いたホストで四つの腕をまとめて",
            "det_lr_base": DET_LR, "det_lr_base_source": "train_t1b.py の --lr の既定値（param_dict.finetune_t1b の群ごとの倍率はそのまま）",
            "film_lr": FILM_LR, "film_lr_source": "train_t1b.py の --film-lr の既定値（interface の 1 倍。W1 の 1 倍と同じ）",
            "levels": LEVELS, "outer": {k: {"tag": v[0], "mult": v[1]} for k, v in OUTER.items()},
            "epochs": "最初の波は 4、ほかは 8（修正 5。spec.yaml meta.amendments 2026-12-10 の五つ目）",
            "extension_rule": "修正 1 の引き金（選んだ候補が学習前でなく、最後の epoch の値が選んだ値と小数第四位までの丸めで同じ）を、4 epoch の run は"
                              "自身の候補で、8 epoch の run は学習前と最初の 4 つの epoch の終わりで判定する。水準のどれかの run が当たれば、その水準の全部の腕を"
                              " 8 epoch にする（8 epoch の run は 8 つの epoch を候補に、4 epoch の run は条件つきの束で最初から 8 epoch で回し直す）。"
                              "当たらない水準では 8 epoch の run も学習前と最初の 4 つの epoch の終わりだけを候補にする（残りは回すが使わない）",
            "candidates": "学習前と各 epoch の終わり。val の overall mAP が最良。同点は早い方（p1_tools/select_epoch.py）",
            "level_rule": "腕ごとに seed 42 の三水準の最高を採る。同点は 1 倍に近い方。端（1 倍か 1/10 倍）が採られた腕は外側（3 倍か 1/30 倍）を seed 42 で一度だけ足す",
            "signals": {"pred_noCF": "W1 と同じ（$O/p1/signals/seed42/pred_*）", "shuffle": "W1 と同じ（$O/p1/signals/seed42/shuffle_*）",
                        "empty": "W1 と同じ（--zero-ctx）", "gt": {p: {"file": v["file"], "sha256": v["sha256"]} for p, v in gt["parts"].items()}},
            "arrangement": "RTX A6000 一枚に同時に三本。束の順に、空いた GPU に載せる（最初の波の二束を GPU0・GPU1 に同時に）。"
                           "条件つきの束は、その水準の引き金が当たった時点で待ち行列に入る",
            "batches": [{"id": b["id"], "wave": b["wave"], "members": [key(m) for m in members(b)]} for b in BATCHES],
            "conditional_batches": [{"id": b["id"], "wave": b["wave"], "level": b["level"], "members": [key(m) for m in members(b)]}
                                    for b in CONDITIONAL],
            "revisions": [{"rev": 1, "commit": "36dd5652", "note": "全部 4 epoch、束の順は w2_l1・w2_shuffle"},
                          {"rev": 2, "at": now(), "note": "修正 5（利用者の決定 2026-12-10 14:3x JST）。未起動の束を 8 epoch に、入れ替えの束を先に、"
                                                         "条件つきの回し直しの束を足した。最初の波（起動済み）は変えない"}],
            "runs": runs, "unchanged": "検出塔、工程塔、予測と入れ替えの信号、増強、batch、数値精度（学習 bf16・評価 単精度）、指標、同点規則、読み方の規則",
            "git_head_at_write": D.git_head()}
    D.write_json(DEST / "plan.json", plan)
    print("wrote", DEST / "plan.json", len(runs), "runs")


# ---- 回す ----

def env_for(m, gpu):
    return {**p1.env(), "DIA_SIG_DIR": str(SIG_DIR), "DIA_GT_DIR": str(GT_DIR), "CUDA_VISIBLE_DEVICES": str(gpu), "DIA_STORE": m["store"],
            "DIA_FILM_LR": repr(m["film_lr"]), "DIA_DET_LR": repr(m["det_lr"]), "DIA_EPOCHS": str(m["epochs"])}


def run_state(m):
    d = D.Path(m["store"]) / "runs" / m["run"]
    ec = d / "exit_code.txt"
    if not d.exists():
        return "未着手"
    if not ec.exists():
        return "走行中"
    rc = ec.read_text().strip()
    if rc == "0":
        return "完了"
    return "止めた" if key(m) in stopped_runs() else f"exit {rc}"


def stopped_runs() -> dict:
    """修正 6 で止めた run（key -> 記録）。"""
    return {x["key"]: x for x in D.read_json(STOPPED)["runs"]} if STOPPED.exists() else {}


CACHE = STORE / "cache"


def first4(r):
    """run の学習前と最初の 4 つの epoch の終わりの val の overall mAP。まだ揃っていなければ None。
    完了した run は t1b_result.json から。走行中の 8 epoch の run は、5 epoch 目の学習が始まった後（予測の保存が終わった後）に、
    保存済みの val の予測を記録と同じ計算（det_metrics.summary）で採点する（結果は $O/p1_w2/cache に置く）。"""
    d = D.Path(r["store"]) / "runs" / r["run"]
    st = run_state(r)
    if st == "完了":
        res = json.loads((d / "work/t1b_result.json").read_text())
        return [{"epoch": e["epoch"], "mAP": e["mAP"]} for e in res["per_epoch_eval"] if e["epoch"] <= 3]
    if st not in ("走行中", "止めた") or r["epochs"] <= 4:
        return None
    log = (d / "train.log").read_text(errors="replace") if (d / "train.log").exists() else ""
    if "[t1b][ep4 " not in log:
        return None
    c = CACHE / (D.Path(r["store"]).name + "__" + r["run"] + ".json")
    # 同じ名前で回し直した run（前の run を止めて aborted/ へ移した後）の写しを使わない: 写しが今の run の起動（start.txt）より古ければ作り直す
    if c.exists() and c.stat().st_mtime > (d / "start.txt").stat().st_mtime:
        return D.read_json(c)["first4"]
    tag = "ctrl" if r["arm"] == "empty" else "inj"
    vals = [{"epoch": e, "mAP": _summ(d / "work/predictions" / f"val_{tag}_ep{e}.json.gz")["AP"]} for e in range(-1, 4)]
    CACHE.mkdir(parents=True, exist_ok=True)
    D.write_json(c, {"run": r["run"], "store": r["store"], "first4": vals, "scored_at": now()})
    return vals


def base_runs(plan, tag):
    """水準 tag の引き金を判定する run（腕ごとに一本: 条件つきでない run）。"""
    return [r for r in plan["runs"] if r["level"] == tag and "condition" not in r]


def level_trigger(plan, tag) -> dict:
    per = {}
    for r in base_runs(plan, tag):
        v = first4(r)
        per[key(r)] = None if v is None else L.E.judge(v)
    fired = sorted(k for k, j in per.items() if j and j["trigger"])
    # 修正 9: 他の seed（andrew の seed 123 など）の run が当たれば、その水準の全部の腕・全部の seed を 8 epoch にする（修正 4 の C）
    ext = plan.get("external_triggers", {}).get(tag)
    if ext:
        fired = fired + [f"{x}（{ext['source']}）" for x in ext["fired_runs"]]
    status = "当たり" if fired else ("外れ" if all(per.values()) else "未定")
    return {"status": status, "fired": fired, "runs": per}


def forced8(plan, tag) -> bool:
    """修正 7: 利用者の決定で、引き金によらず全部の腕を 8 epoch にする水準（その水準の 8 epoch の run は止めず、8 つの epoch を候補にする）。"""
    return tag in plan.get("forced_8_levels", {})


def active_conditionals(plan) -> list[str]:
    return [b["id"] for b in plan.get("conditional_batches", [])
            if forced8(plan, b["level"]) or level_trigger(plan, b["level"])["status"] == "当たり"]


def cmd_run(a):
    plan = D.read_json(DEST / "plan.json")
    ms = [r for r in plan["runs"] if r["batch"] == a.batch and (not a.only or r["arm"] in a.only.split(","))]
    procs = [subprocess.Popen(["bash", str(RUNNER), "P1", m["arm"], str(m["seed"])], env=env_for(m, a.gpu)) for m in ms]
    rcs = [p.wait() for p in procs]
    print(f"[p1_w2] {now()} batch {a.batch} gpu {a.gpu} rc {rcs} " + " ".join(f"{m['run']}@{m['level']}:{run_state(m)}" for m in ms), flush=True)


def plan_pushed() -> bool:
    rel = str((DEST / "plan.json").relative_to(D.ROOT))
    clean = subprocess.run(["git", "-C", str(D.ROOT), "diff", "--quiet", "HEAD", "--", rel]).returncode == 0
    c = subprocess.run(["git", "-C", str(D.ROOT), "log", "-1", "--format=%H", "--", rel], capture_output=True, text=True).stdout.strip()
    return clean and bool(c) and subprocess.run(["git", "-C", str(D.ROOT), "merge-base", "--is-ancestor", c, L.BRANCH]).returncode == 0


def pending_batches(plan, launched) -> list[str]:
    ids = [b["id"] for b in plan["batches"]] + active_conditionals(plan)
    return [i for i in ids if i not in launched and all(run_state(r) == "未着手" for r in plan["runs"] if r["batch"] == i)]


MAX_PER_GPU = 5          # 修正 9: 一枚の GPU に同時に載せる学習の run の上限（1 本約 8 GB、A6000 48 GB）
WAIT_MARGIN_MIN = 10     # 待つ方がこの分より早く終わるときだけ待つ（見込みの揺れで載せたり待ったりを繰り返さないため）
MIN_FREE_MB = 10000      # 修正 9: 載せる前に要る空きメモリ


def our_gpu_apps(g):
    """GPU g の計算のプロセスが本契約の学習（train_t1b.py --task-id 本契約）と確かめの代わり（w2_proxy.py）だけなら、その数。ほかが居れば None。"""
    uu = L.gpu_uuid(g)
    rows = subprocess.run(["nvidia-smi", "--query-compute-apps=gpu_uuid,pid", "--format=csv,noheader"], capture_output=True, text=True).stdout
    n = 0
    for line in rows.strip().splitlines():
        u, pid = [x.strip() for x in line.split(",")]
        if u != uu:
            continue
        try:
            cl = open(f"/proc/{pid}/cmdline", "rb").read()
        except OSError:
            continue
        if (b"train_t1b.py" in cl and D.TASK_ID.encode() in cl) or b"w2_proxy.py" in cl:
            n += 1
        else:
            return None
    return n


def gpu_free_mb(g) -> int:
    return int(subprocess.run(["nvidia-smi", "-i", str(g), "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True).stdout.strip())


def cmd_pack(_):
    """修正 9 の待ち行列。計画を毎回読み直し、push 済みのときだけ、未着手の run（計画の束と、引き金が当たった条件つきの束）を一本ずつ、
    本契約の学習の run が MAX_PER_GPU 本未満で、ほかのプロセスが居らず、空きメモリが MIN_FREE_MB 以上の GPU に載せる。止まらずに待つ。"""
    LOGS.mkdir(parents=True, exist_ok=True)
    launched, said, waited = {}, None, None
    while True:
        plan = D.read_json(DEST / "plan.json")
        if not plan_pushed():
            if said != "unpushed":
                print(f"[p1_w2 pack] {now()} 計画が push されていない。起動しない", flush=True)
                said = "unpushed"
            time.sleep(60)
            continue
        said = None
        ids = [b["id"] for b in plan["batches"]] + active_conditionals(plan)
        pend = [r for r in plan["runs"] if r["batch"] in ids and run_state(r) == "未着手" and key(r) not in launched]
        if pend:
            cnt = {}
            for g in (0, 1):
                n = our_gpu_apps(g)
                recent = sum(1 for k, (gg, t) in launched.items() if gg == g and time.time() - t < 300)
                cnt[g] = None if n is None else max(n, sum(1 for r in plan["runs"] if run_state(r) == "走行中" and gpu_of(r) == g)) + recent
            ok = [g for g in (0, 1) if cnt[g] is not None and cnt[g] < MAX_PER_GPU and gpu_free_mb(g) >= MIN_FREE_MB]
            if ok:
                if len(ok) > 1:   # 二枚とも載せられるときは、それぞれへ載せた見込み（forecast_packed）を比べて早く終わる方へ
                    g = min(ok, key=lambda x: (forecast_packed(plan, first=x)[1], cnt[x]))
                else:
                    g = ok[0]
                    o = 1 - g
                    if cnt[o] is not None:   # 一枚だけ載せられるときは、もう一枚が空くのを待って載せる方が早く終わるなら待つ
                        e_now, e_wait = forecast_packed(plan, first=g)[1], forecast_packed(plan, first=o)[1]
                        if e_wait + dt.timedelta(minutes=WAIT_MARGIN_MIN) < e_now:
                            if waited != (key(pend[0]), o):
                                print(f"[p1_w2 pack] {now()} {key(pend[0])} は GPU{o} が空くのを待つ（いま GPU{g} に載せると終わりの見込み "
                                      f"{hm(e_now)}、待つと {hm(e_wait)}）", flush=True)
                                waited = (key(pend[0]), o)
                            time.sleep(60)
                            continue
                r = pend[0]
                log = open(LOGS / f"pack_{r['batch']}_{r['arm']}.log", "a")
                pr = subprocess.Popen([sys.executable, str(D.Path(__file__).resolve()), "run", "--batch", r["batch"], "--gpu", str(g), "--only", r["arm"]],
                                      stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                launched[key(r)] = (g, time.time())
                print(f"[p1_w2 pack] {now()} {key(r)} を GPU{g} で起動（pid {pr.pid}、その GPU の本数 {cnt[g]} → {cnt[g] + 1}、空き {gpu_free_mb(g)} MiB）", flush=True)
                time.sleep(120)   # 重みと拡張の読み込みでメモリが埋まるのを待ってから次を見る
                continue
        time.sleep(60)


def cmd_queue(_):
    """計画を毎回読み直し、push 済みのときだけ、未着手の束（と、引き金が当たった条件つきの束）を空いた GPU に載せる。止まらずに待つ。"""
    LOGS.mkdir(parents=True, exist_ok=True)
    running, launched, said = {}, set(), None
    while True:
        for g in list(running):
            if running[g][1].poll() is not None:
                print(f"[p1_w2] {now()} 束 {running[g][0]} が GPU{g} で終わった rc {running[g][1].returncode}", flush=True)
                del running[g]
        if not plan_pushed():
            if said != "unpushed":
                print(f"[p1_w2] {now()} 計画が push されていない（変更があれば push を待つ）。起動しない", flush=True)
                said = "unpushed"
            time.sleep(60)
            continue
        said = None
        plan = D.read_json(DEST / "plan.json")
        pending = pending_batches(plan, launched)
        for g in (0, 1):
            if pending and g not in running and not L.gpu_busy(g):
                bid = pending.pop(0)
                launched.add(bid)
                lf = open(LOGS / f"{bid}.log", "a")
                pr = subprocess.Popen([sys.executable, __file__, "run", "--batch", bid, "--gpu", str(g)], stdout=lf, stderr=subprocess.STDOUT,
                                      start_new_session=True)
                running[g] = (bid, pr)
                print(f"[p1_w2] {now()} 束 {bid} を GPU{g} で起動（pid {pr.pid}）", flush=True)
                time.sleep(90)
        time.sleep(60)


VAL_MIN = 7.0          # epoch の終わりの val の評価の分（見込み。三本同時のときの目安）
RATE_REF = 1.1         # 三本同時の step の速さ（it/s。最初の波の GPU0 の実測）
RATE_SOLO = 2.9        # 一枚に一本だけのときの速さ（12-11 18:44 の実測、GPU1 の gt@1/30）。一本の速さは min(合計 / 本数, RATE_SOLO)
                       # （実測: 一本 2.9、二本で 1.6 ずつ、三本で 1.1 ずつ。合計は二本から 3.2〜3.3 で頭打ち）
RATE_PAIR = 1.6        # 一枚に二本のときの一本の速さ（12-11 19:19〜19:49 の実測 1.59〜1.7 it/s）
TEST_MIN = 150         # W2 の test の採点（三つの seed、四つの腕と塔単独。GPU 二枚で）の目安の分
REPORT_MIN = 60        # 報告と完了の手順の目安の分


def progress(r):
    """走行中の run の (epoch, step, it/s)。"""
    d = D.Path(r["store"]) / "runs" / r["run"]
    log = (d / "train.log").read_text(errors="replace") if (d / "train.log").exists() else ""
    m = re.findall(r"\[t1b\]\[ep(\d+) (\d+)/\d+\] L=\S+ ([0-9.]+)it/s", log)
    done = len(re.findall(r"\[t1b\]\[ep\d+\] val mAP=", log))
    if not m:
        return 0, 0, None, done
    e, st, _ = m[-1]
    rates = [float(x[2]) for x in m if int(x[1]) > 0]   # epoch の始め（step 0）の速さは評価の直後で当てにならないので除く
    inst = _rate_now(r, d / "train.log", int(e), int(st))
    return int(e), int(st), (inst if inst is not None else (rates[-1] if rates else None)), done


def _rate_now(r, log, e, st):
    """修正 9: いまの速さ。学習の道具の速さは epoch の始めからの平均なので、同じ GPU の本数が途中で変わると今の速さとずれる。
    そこで、ログの最後の行（step と、その行を書いた時刻 = ログの更新時刻）を呼ばれるたびに記録し、同じ epoch の中の直近の二つの
    記録のうち 300 秒以上 2 時間以内に離れた一番古いものとの step の差 ÷ 時刻の差を返す。記録は保存先の logs/progress_samples.json（repo の外）。無ければ None。"""
    f = LOGS / "progress_samples.json"
    try:
        smp = json.loads(f.read_text()) if f.exists() else {}
    except (OSError, ValueError):
        smp = {}
    k = key(r)
    mt = log.stat().st_mtime
    lst = smp.get(k, [])
    if not lst or lst[-1][1:] != [e, st]:
        lst.append([mt, e, st])
        smp[k] = lst[-20:]
        tmp = f.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(smp))
        tmp.replace(f)
    cur = lst[-1]
    # 同じ GPU のほかの run の val の間だけ遅くなるので、直近の二つではなく、同じ epoch の中で 2 時間以内の一番古い記録からの平均にする
    olds = [o for o in lst[:-1] if o[1] == cur[1] and o[2] > 0 and 300 <= cur[0] - o[0] <= 7200]
    if olds:
        return round((cur[2] - olds[0][2]) / (cur[0] - olds[0][0]), 2)
    return None


def gpu_of(r):
    d = D.Path(r["store"]) / "runs" / r["run"] / "args.txt"
    t = d.read_text() if d.exists() else ""
    m = re.search(r"CUDA_VISIBLE_DEVICES=(\d)", t)
    return int(m.group(1)) if m else None


def remaining_min(r, epochs=None):
    e, st, rate, done = progress(r)
    rate = rate if rate and rate > 0.2 else RATE_REF
    n = epochs or r["epochs"]
    steps = max(0, (n - 1 - e) * STEPS + (STEPS - st))
    return steps / rate / 60 + max(0, n - done) * VAL_MIN


def planned_epochs(plan, r, worst=False):
    """修正 6: 引き金が外れた水準の 8 epoch の run（条件つきでないもの）は 4 epoch で止まる。worst でなければ、未定の水準も外れるとみる。"""
    if "early_stop" not in plan or r["epochs"] <= STOP_AFTER or "condition" in r or forced8(plan, r["level"]) or r["level"] not in LEVELS:
        return r["epochs"]   # 外側の水準の run は修正 6 の止める対象でない（修正 10）
    stt = level_trigger(plan, r["level"])["status"]
    return STOP_AFTER if stt == "外れ" or (stt == "未定" and not worst) else r["epochs"]


def forecast(plan, worst=False):
    """GPU ごとの空く時刻と、計画の束の終わりの見込み（条件つきの束は、引き金が当たったものだけ入れる。worst なら、まだ決まっていないものも入れる）。"""
    t0 = dt.datetime.now(JST)
    free = {0: t0, 1: t0}
    by_batch = {}
    for r in plan["runs"]:
        if run_state(r) == "走行中":
            by_batch.setdefault(r["batch"], []).append(r)
    for bid, rs in by_batch.items():
        g = gpu_of(rs[0])
        if g is not None:
            free[g] = max(free[g], t0 + dt.timedelta(minutes=max(remaining_min(r, planned_epochs(plan, r, worst)) for r in rs)))
    first_free = dict(free)
    ends = {}
    extra = [b["id"] for b in plan.get("conditional_batches", [])
             if worst and not forced8(plan, b["level"]) and level_trigger(plan, b["level"])["status"] == "未定"]
    for bid in pending_batches(plan, set(by_batch)) + extra:
        ep = max(r["epochs"] for r in plan["runs"] if r["batch"] == bid)
        g = min(free, key=free.get)
        free[g] = free[g] + dt.timedelta(minutes=ep * (STEPS / RATE_REF / 60 + VAL_MIN))
        ends[bid] = (g, free[g])
    return first_free, ends, max(free.values())


START_MIN = 11.0         # 修正 9: 起動から最初の step までの実測（重みの読み込みと学習前の val。2026-12-10 21:58 起動 → 22:09）


def _simulate(jobs, pend, agg, t, end, look, first=None):
    """forecast_packed の 1 分刻みの計算。jobs と pend と end を書き換える。look なら、空いた GPU が二枚あるときに、
    それぞれへ載せた先を最後まで計算して早く終わる方を選ぶ（待ち行列の pack と同じ選び方）。first は最初の一本の GPU を決める。"""
    while (pend or any(jb["left"] > 0 or jb["grp"] is not None for jb in jobs)) and t < 7 * 24 * 60:
        for _ in range(len(pend)):
            cnt = {g: sum(1 for jb in jobs if jb["g"] == g and (jb["left"] > 0 or jb["grp"] is not None)) for g in (0, 1)}
            free = [g for g in (0, 1) if cnt[g] < MAX_PER_GPU]
            if not free:
                break
            if first is not None:
                if first not in free:
                    break   # first の GPU が空くまで待つ（pack が、いま載せるか待つかを比べるため）
                g, first = first, None
            elif len(free) > 1 and look:
                def try_g(x):
                    jj = [dict(jb) for jb in jobs] + [{"g": x, "left": pend[0], "start": t + START_MIN, "grp": None}]
                    e2 = dict(end)
                    _simulate(jj, list(pend[1:]), agg, t, e2, False)
                    return max(e2.values()), cnt[x]
                g = min(free, key=try_g)
            else:
                g = min(free, key=lambda x: cnt[x])
            jobs.append({"g": g, "left": pend.pop(0), "start": t + START_MIN, "grp": None})
        held = {jb["grp"] for jb in jobs if jb["grp"] is not None and jb["left"] > 0}
        for jb in jobs:
            if jb["grp"] is not None and jb["left"] <= 0 and jb["grp"] not in held:
                jb["grp"] = None   # 水準が決まったので止まる
        for g in (0, 1):
            act = [jb for jb in jobs if jb["g"] == g and (jb["left"] > 0 or jb["grp"] is not None) and jb["start"] <= t]
            if not act:
                continue
            per = min(agg[g] / len(act), RATE_SOLO)
            for jb in act:
                jb["left"] -= per * 60
                if jb["left"] <= 0 and jb["grp"] is None:
                    end[g] = max(end[g], t + 1)
        t += 1
    return end


def forecast_packed(plan, worst=False, first=None):
    """修正 9: GPU ごとに、run が GPU の合計の速さを分け合うとみて 1 分刻みで進める目安（_simulate）。
    合計の速さは、その GPU で走行中の run の速さの実測の和（実測が無い run は RATE_REF）。一本の速さは 合計/本数 で、
    3 本未満になっても 合計/3 を超えないとみる（少ない本数の速さは測っていないので控えめにする）。val は 1 epoch あたり
    VAL_MIN 分を、その時の一本の速さの step に直して足す。未着手の run（計画の束と、引き金が当たった条件つきの束。
    worst なら未定の条件つきの束も。引き金は同じ腕の条件つきでない run が終わるまで決まらないので、その run に続けて同じ枠で回すとみる）は、
    本数が MAX_PER_GPU 未満になった GPU に START_MIN 分後から載せる。二枚とも空いていれば、
    それぞれへ載せた先を計算して早く終わる方へ載せる。4 epoch で止める予定の run は、止める見張りと同じく、
    同じ水準の run が全部 4 epoch を終えるまで走り続ける（GPU を分け合う）とみる。first は最初の一本の GPU を決める（pack が使う）。"""
    t0 = dt.datetime.now(JST)
    val_steps = VAL_MIN * 60 * RATE_REF
    chain = {}
    if worst:
        for b in plan.get("conditional_batches", []):
            if level_trigger(plan, b["level"])["status"] == "未定":
                for r in plan["runs"]:
                    if r["batch"] == b["id"] and run_state(r) == "未着手":
                        chain[(r["arm"], r["level"])] = r["epochs"] * (STEPS + val_steps) + START_MIN * 60 * RATE_REF
    jobs, agg = [], {0: 0.0, 1: 0.0}
    for r in plan["runs"]:
        if run_state(r) != "走行中":
            continue
        g = gpu_of(r)
        if g is None:
            continue
        e, st, rt, done = progress(r)
        n = planned_epochs(plan, r, worst)
        left = max(0, (n - 1 - e) * STEPS + (STEPS - st)) + max(0, n - done) * val_steps
        left += chain.pop((r["arm"], r["level"]), 0) if "condition" not in r else 0
        jobs.append({"g": g, "left": left, "start": 0.0, "grp": r["level"] if n < r["epochs"] else None})
        agg[g] += rt if rt and rt > 0.2 else 0.0   # 速さが測れていない run（起動直後・val の最中）は足さない（下限は下で入れる）
    # 一枚の合計の速さは 3 本以上でほぼ一定（3 本で約 3.3〜3.6、5 本で約 3.4〜3.6 it/s）。run が終わって本数が減った直後は、残りの run の
    # 実測（分け合っていた時の速さ）の和が合計を小さく見せるので、3 本分の目安（3 × RATE_REF）を下限にする
    agg = {g: max(agg[g], 3 * RATE_REF) for g in (0, 1)}
    ids = [b["id"] for b in plan["batches"]] + active_conditionals(plan)
    pend = [r["epochs"] * (STEPS + val_steps) + (chain.pop((r["arm"], r["level"]), 0) if "condition" not in r else 0)
            for r in plan["runs"] if r["batch"] in ids and run_state(r) == "未着手"]
    pend += list(chain.values())   # 続ける先の run が見つからなかった分は、ほかの未着手と同じく空いた枠に載せる
    end = _simulate(jobs, pend, agg, 0.0, {0: 0.0, 1: 0.0}, True, first)
    ends = {g: t0 + dt.timedelta(minutes=end[g]) for g in (0, 1)}
    return ends, max(ends.values())


def hm(t):
    return t.strftime("%m-%d %H:%M")


def status_lines(plan):
    out = []
    for r in plan["runs"]:
        st = run_state(r)
        if st == "走行中":
            e, s_, rate, _ = progress(r)
            out.append(f"  GPU{gpu_of(r)} {key(r)} ep{e + 1}/{r['epochs']} {s_}/{STEPS} {rate}it/s")
    tags = list(LEVELS) + sorted({r["level"] for r in plan["runs"]} - set(LEVELS))   # 外側の水準を足した後はそれも
    trig = {t: level_trigger(plan, t)["status"] + ("・修正 7 で 8 epoch" if forced8(plan, t) else "") for t in tags}
    if "arrangement" in plan.get("packing", {}):
        # 待ち行列（pack）は、次の一本を載せる GPU を、いま載せるか待つかも含めて見込みの早い方にする。表示も同じに選ぶ
        ends_g, end_all = min((forecast_packed(plan, first=f) for f in (0, 1)), key=lambda x: x[1])
        _, end_worst = min((forecast_packed(plan, worst=True, first=f) for f in (0, 1)), key=lambda x: x[1])
        first_free, ends = ends_g, {}
    else:
        first_free, ends, end_all = forecast(plan)
        _, _, end_worst = forecast(plan, worst=True)
    n = {}
    for r in plan["runs"]:
        st = run_state(r)
        n[st] = n.get(st, 0) + 1
    out.append(f"  run の状態 {n}  水準の引き金 {trig}")
    out.append("  見込み: 走行中の束の終わり " + "、".join(f"GPU{g} {hm(t)}" for g, t in first_free.items())
               + "。次の束 " + ("、".join(f"{b}→GPU{g} {hm(t)}" for b, (g, t) in ends.items()) or "なし"))
    has456 = any(r["seed"] == SEED_LAST for r in plan["runs"])   # seed 456 が計画に入った後は、計画の束の終わりに含まれる
    out.append(f"  見込み: {'計画（seed 456 を含む）' if has456 else 'seed 42'} の束の終わり {hm(end_all)}（引き金が当たって回し直しが全部要る場合 {hm(end_worst)}）")
    b8 = dt.timedelta(minutes=8 * (STEPS / RATE_PAIR / 60 + VAL_MIN))   # seed 456 の四本は二枚に二本ずつ
    b4 = dt.timedelta(minutes=4 * (STEPS / RATE_REF / 60 + VAL_MIN))
    tail = dt.timedelta(minutes=TEST_MIN + REPORT_MIN)
    if has456:
        b8 = dt.timedelta(0)
    # seed 456 は 8 epoch（三水準とも引き金が当たり、未起動の run は 8 epoch）。外側の水準は、計画に足した分は end_all・end_worst に入る。
    # まだ選定していない腕が端を採れば、seed 42 の束の後に外側を足す（4 epoch で回して当たれば 8 epoch で回し直す、が最悪）
    und = [x for x in ARMS if x not in plan.get("selection_seed42", {})]
    oe = max([v.get("outer_epochs", 4) for v in plan.get("selection_seed42", {}).values()] or [4])
    late = (b8 if oe == 8 else b4 + b8) if und else dt.timedelta(0)
    out.append(f"  見込み: 全体（外側の水準・seed 456・W2 の test・報告まで。andrew の seed 123 が間に合う前提）{hm(end_all + b8 + tail)}"
               f" 〜 {hm(max(end_worst, end_all + late) + b8 + tail)}")
    sc = D.ANALYSIS / "p1_final/scores/test"
    left = 6 - len([x for x in sc.glob("dia_P1_*.json") if "_empty_" not in x.name]) if sc.exists() else 6
    if left > 0 and subprocess.run(["pgrep", "-f", "p1_score.py stage2"], capture_output=True).returncode == 0:
        out.append(f"  見込み: W1 の test の二段目 残り {left} 本、{hm(dt.datetime.now(JST) + dt.timedelta(minutes=22 * left))} 頃")
    return out


def cmd_monitor(a):
    """60 秒ごとに異常と状態の変化を見て、変化があればすぐ一行出す。a.every 秒ごとに状態をまとめて出す。"""
    last_states, last_trig, suspect, idle, last_report = {}, {}, {}, {0: 0, 1: 0}, 0.0
    w1_scores = D.ANALYSIS / "p1_final/scores/test"
    last_scores = None
    while True:
        plan = D.read_json(DEST / "plan.json")
        procs = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout.splitlines()
        events, bad = [], []
        for r in plan["runs"]:
            k, st = key(r), run_state(r)
            if last_states.get(k) not in (None, st):
                events.append(f"{k}: {last_states[k]} → {st}")
            last_states[k] = st
            if st.startswith("exit"):
                bad.append(f"{k} {st}")
            if st == "走行中":
                alive = any(f"--run-name {r['run']} " in x and f"--lr {r['det_lr']!r} " in x and f"--epochs {r['epochs']} " in x for x in procs)
                if not alive:   # 起動の直後（拡張の読み込み）はまだ学習のプロセスが無いので、5 分続けて無いときだけ異常とする
                    suspect[k] = suspect.get(k, 0) + 1
                    if suspect[k] == 5:
                        bad.append(f"{k} プロセスが無い（5 分続けて）")
                else:
                    suspect.pop(k, None)
                log = D.Path(r["store"]) / "runs" / r["run"] / "train.log"
                if log.exists() and re.search(r"L=(nan|inf)", log.read_text(errors="replace"), re.I):
                    bad.append(f"{k} 損失が nan か inf")
        for t in LEVELS:
            v = level_trigger(plan, t)["status"]
            if last_trig.get(t) not in (None, v):
                events.append(f"水準 {t} の引き金: {v}")
            last_trig[t] = v
        sc = sorted(x.name for x in w1_scores.glob("*.json")) if w1_scores.exists() else []
        if last_scores is not None and sc != last_scores:
            events.append("W1 の test の採点: " + ", ".join(sorted(set(sc) - set(last_scores))))
        last_scores = sc
        apps = subprocess.run(["nvidia-smi", "--query-compute-apps=gpu_uuid", "--format=csv,noheader"], capture_output=True, text=True).stdout
        for g in (0, 1):
            idle[g] = idle[g] + 1 if L.gpu_uuid(g) not in apps else 0
            if idle[g] == 10:   # 束の起動の直後（重みの読み込み、学習前の評価の準備）は数分 GPU に載らないので 10 分で見る
                events.append(f"GPU{g} が 10 分続けて空いている")
        if bad:
            print(f"[p1_w2 monitor] {now()} 異常: " + " / ".join(bad), flush=True)
        if events:
            print(f"[p1_w2 monitor] {now()} 変化: " + " / ".join(events), flush=True)
        if time.time() - last_report >= a.every:
            print(f"[p1_w2 monitor] {now()} 状態", flush=True)
            print("\n".join(status_lines(plan)), flush=True)
            last_report = time.time()
        time.sleep(60)


def cmd_w1final(_):
    """修正 4 の B: W1 を 1 倍・8 epoch の run（修正 1 の延長の run）で確定する。選び方は変えない（select_epoch.py、学習前も候補、同点は早い方）。"""
    from pathlib import Path
    rows = []
    for arm in p1.ARMS:
        for s in D.SEEDS:
            run = p1.run_name(arm, s)
            if (st := L.state("1", run)) != "完了":
                raise SystemExit(f"1 倍・8 epoch の {run} が {st}")
            rows.append({"run": run, "type": "P1", "arm": arm, "seed": s, "level": "1", "mult": 1.0, "film_lr": L.lr_of("1"), "epochs": 8,
                         "source": str(L.run_dir("1", run))})
    (L.FINAL_STORE / "runs").mkdir(parents=True, exist_ok=True)
    for r in rows:
        link = L.FINAL_STORE / "runs" / r["run"]
        if link.is_symlink():
            if link.resolve() != Path(r["source"]).resolve():
                raise SystemExit(f"{link} が別の run を指す: {link.resolve()}")
        else:
            link.symlink_to(r["source"])
    for name, src in (("plain", L.E.STORE4 / "plain"), ("signals", L.E.STORE4 / "signals")):
        if not (L.FINAL_STORE / name).is_symlink():
            (L.FINAL_STORE / name).symlink_to(src)
    fplan = {"task_id": D.TASK_ID, "type": "P1", "amendment": "spec.yaml meta.amendments 2026-12-10（修正 4）の B",
             "rule": "1 倍・8 epoch の run（修正 1 の延長の run、$O/p1_e8）。epoch は対の select_epoch.py（学習前を含む最良、同点は早い方）",
             "lr_search": "修正 2 の学習率の探索は途中で打ち切った（$A/p1_lr/stopped.json）。8 epoch の run が無い腕は無い（三つの腕とも三つの seed の 8 epoch の run が在る）",
             "runs": rows, "store": str(L.FINAL_STORE), "git_head_at_write": D.git_head()}
    D.write_json(L.FINAL / "plan.json", fplan)
    env = {**p1.env(), "DIA_STORE": str(L.FINAL_STORE), "DIA_DEST": str(L.FINAL), "DIA_SIG_DIR": str(L.E.STORE4 / "signals")}
    subprocess.run([sys.executable, str(L.SELECT), "--plan", str(L.FINAL / "plan.json"), "--store", str(L.FINAL_STORE),
                    "--out", str(L.FINAL / "selection.json")], env=env, check=True)
    sel = D.read_json(L.FINAL / "selection.json")["runs"]
    keys = {tuple(v["iface_keys"]) for v in sel.values()}
    checks, summary = {}, {}
    for r in rows:
        rec, run = sel[r["run"]], r["run"]
        res = json.loads((Path(r["source"]) / "work/t1b_result.json").read_text())
        j = L.E.judge(res["per_epoch_eval"])
        assert j["chosen_epoch"] == rec["epoch"], (run, j["chosen_epoch"], rec["epoch"])
        checks[run] = {"lr_recorded": res["film_lr"], "lr_planned": L.lr_of("1"), "lr_ok": res["film_lr"] == L.lr_of("1"),
                       "frozen_unchanged": rec["frozen_unchanged"], "iface_keys": rec["iface_keys"],
                       "iface_only": all(k.startswith("phase_iface.") for k in rec["iface_keys"]), "trainable_flag": res["trainable"],
                       "epochs": res["epochs"], "epochs_ok": res["epochs"] == 8}
        e4 = (L.E.run_state(L.E.STORE4, run)[0] or {}).get("per_epoch_eval")
        summary[run] = {"arm": r["arm"], "seed": r["seed"], "chosen_epoch": rec["epoch"], "val_chosen": rec["mAP"],
                        "mark_best_at_last_epoch": j["trigger"], "last_epoch_mAP": j["last_mAP"],
                        "val_4ep": L.best_upto(e4 or res["per_epoch_eval"], 3)["mAP"],
                        "val_4ep_source": "4 epoch の run" if e4 else "4 epoch の run が無い。8 epoch の run の学習前〜epoch 3 から"}
    ok = {"lr_all": all(c["lr_ok"] for c in checks.values()), "frozen_all": all(c["frozen_unchanged"] for c in checks.values()),
          "iface_only_all": all(c["iface_only"] for c in checks.values()), "iface_keys_same_all": len(keys) == 1,
          "epochs_all_8": all(c["epochs_ok"] for c in checks.values())}
    stopped = D.read_json(L.DEST / "stopped.json")
    ref = {}
    for arm in p1.ARMS:
        lv = {}
        one = json.loads((L.run_dir("1", p1.run_name(arm, 42)) / "work/t1b_result.json").read_text())["per_epoch_eval"]
        lv["1"] = {"state": "完了（8 epoch）", "val_by_epoch": {str(e["epoch"]): e["mAP"] for e in one}}
        for x in stopped["runs"]:
            if x["arm"] == arm and x["seed"] == 42:
                lv[x["level"]] = {"state": x["state"], "val_by_epoch": {k: v["val_mAP"] for k, v in x.get("val_by_epoch", {}).items()},
                                  "epochs_completed": x.get("epochs_completed")}
        for v in lv.values():
            if v["val_by_epoch"]:
                b = L.E.SE.choose([{"epoch": int(k), "mAP": m} for k, m in v["val_by_epoch"].items()])
                v["best_so_far"] = {"epoch": b["epoch"], "mAP": b["mAP"]}
        ref[arm] = dict(sorted(lv.items(), key=lambda kv: L.MULT[kv[0]]))
    D.write_json(L.FINAL / "checks.json", {"task_id": D.TASK_ID, "ok": ok, "runs": checks})
    D.write_json(L.FINAL / "summary.json", {"task_id": D.TASK_ID, "amendment": "修正 4 の B", "judged_at": now(), "git_head": D.git_head(),
                                            "runs": summary, "lr_search_aborted_reference_seed42": ref,
                                            "lr_search_note": "学習率の探索は途中で打ち切った。途中までの水準ごとの val の値（seed 42、参考）"})
    print("検査", ok)
    for run, v in summary.items():
        print(run, "epoch", v["chosen_epoch"], f"{v['val_chosen']:.4f}", "4ep", f"{v['val_4ep']:.4f}", "印(8)" if v["mark_best_at_last_epoch"] else "")
    if not all(ok.values()):
        raise SystemExit("検査が通らない（記録は書いた。commit の前に確かめる）")


RECORD_INIT = 0.7273450248398429                          # 検出塔単独の val（P1 の score.py の plain の val）
DET_CKPT = D.ROOT / "experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth"


def w2_expected(det_keys) -> set:
    """W2 の定義（scripts/stage2pilot/pd_model.w2_parameter_names と同じ接頭辞）: decoder の最後の層と、その層のクラスと枠のヘッド。"""
    last = max(int(k.split(".")[3]) for k in det_keys if k.startswith("transformer.decoder.layers."))
    pre = (f"transformer.decoder.layers.{last}.", f"transformer.decoder.class_head.{last}.", f"transformer.decoder.bbox_head.{last}.")
    return {k for k in det_keys if k.startswith(pre)}


def run_checks(d, det_keys, det_lr, smoke=False, stopped=None, proxy=None) -> dict:
    """修正 4 の E の確かめを一本の run について。"""
    import torch
    sys.path.insert(0, str(D.ROOT / "scripts"))
    from stage2pilot import det_metrics as M  # noqa: E402
    exp = w2_expected(det_keys)
    ck = torch.load(d / "ckpt/epoch-1.pth", map_location="cpu")["model"]
    keys = set(ck)
    det_side = {k for k in keys if not k.startswith("phase_")}
    outside = sorted(k for k in det_keys if k.startswith("transformer.decoder.layers.") and k not in exp)[0]
    if stopped is None:
        res = json.loads((d / "work/t1b_result.json").read_text())
    else:
        # 修正 6 で止めた run: t1b_result.json は学習の終わりにだけ書かれる。学習率は止める直前に記録したプロセスの引数から、
        # 学習前の val は保存済みの予測から（記録と同じ計算。終わった run で t1b_result の init_mAP と完全に一致することを確かめた）
        cl = stopped["cmdline"]
        tag0 = "ctrl" if "--zero-ctx" in cl or d.name.startswith("dia_P1W2_empty") else "inj"
        res = {"lr": float(cl[cl.index("--lr") + 1]), "film_lr": float(cl[cl.index("--film-lr") + 1]),
               "trainable": cl[cl.index("--trainable") + 1], "zero_ctx": tag0 == "ctrl",
               "init_mAP": _summ(d / "work/predictions" / f"val_{tag0}_ep-1.json.gz")["AP"],
               "frozen_digest_before": None, "frozen_digest_after": None}
    out = {"trainable_equals_W2": det_side == exp, "n_trainable_det_side": len(det_side), "n_W2": len(exp),
           "iface_keys": sorted(k for k in keys if k.startswith("phase_")),
           "iface_only_phase_iface": all(k.startswith("phase_iface.") for k in keys if k.startswith("phase_")),
           "with_one_outside_weight_equals": det_side == exp | {outside}, "outside_weight_used": outside,
           "frozen_digest_unchanged": (res["frozen_digest_before"] == res["frozen_digest_after"]) if stopped is None else None,
           "frozen_check": "hash" if stopped is None else "未確認（hash は不可。作り直しの差は参考）",
           "frozen_proxy_reference": None if stopped is None else {k: (proxy or {}).get(k) for k in (
               "frac_preds_equal_rounded", "score_diff_rank_aligned_mean", "score_diff_rank_aligned_max", "eval_detection_mAP")},
           "det_lr_recorded": res["lr"], "det_lr_planned": det_lr, "det_lr_ok": res["lr"] == det_lr,
           "film_lr_recorded": res["film_lr"], "film_lr_ok": res["film_lr"] == FILM_LR, "trainable_flag": res["trainable"]}
    if not smoke:
        tag = "ctrl" if res["zero_ctx"] else "inj"
        init = M.load_results(d / "work/predictions" / f"val_{tag}_ep-1.json.gz")
        plain = M.load_results(D.O / "p1/plain/plain_val_preds.json.gz")

        def norm(rs):
            return sorted((r["image_id"], r["category_id"], round(r["score"], 5), *[round(v, 2) for v in r["bbox"]]) for r in rs)
        out.update(init_mAP=res["init_mAP"], init_equals_record=res["init_mAP"] == RECORD_INIT,
                   init_preds_equal_plain_rounded=norm(init) == norm(plain), n_init_preds=len(init), n_plain_preds=len(plain))
    # 修正 6 の (3): 止めた run の凍結は「未確認」（ok には入れず、frozen_unverified で別に示す）
    out["frozen_unverified"] = stopped is not None
    frozen_ok = out["frozen_digest_unchanged"] if stopped is None else True
    out["ok"] = (out["trainable_equals_W2"] and out["iface_only_phase_iface"] and not out["with_one_outside_weight_equals"]
                 and frozen_ok and out["det_lr_ok"] and out["film_lr_ok"]
                 and (smoke or (out["init_equals_record"] and out["init_preds_equal_plain_rounded"])))
    return out


def det_keys():
    import torch
    sd = torch.load(DET_CKPT, map_location="cpu")
    return [k for k in sd if k != "_classes_"]


def cmd_check(a):
    """修正 4 の E の確かめ。--smoke で試走の run だけを見る。"""
    dk = det_keys()
    if a.smoke:
        out = run_checks(STORE / "smoke/runs" / (run_name("gt", SEED) + "_smoke"), dk, DET_LR * 0.1, smoke=True)
        print(json.dumps(out, ensure_ascii=False, indent=1))
        D.write_json(DEST / "smoke_checks.json", {"task_id": D.TASK_ID, "written_at": now(), **out})
        return
    plan = D.read_json(DEST / "plan.json")
    runs = {}
    sr = stopped_runs()
    px = D.read_json(PROXY)["runs"] if PROXY.exists() else {}
    for r in plan["runs"]:
        if run_state(r) == "完了":
            runs[key(r)] = run_checks(D.Path(r["store"]) / "runs" / r["run"], dk, r["det_lr"])
        elif run_state(r) == "止めた":
            runs[key(r)] = run_checks(D.Path(r["store"]) / "runs" / r["run"], dk, r["det_lr"], stopped=sr[key(r)], proxy=px.get(key(r)))
    gt = D.read_json(DEST / "signals_gt.json")
    trig = {t: level_trigger(plan, t)["status"] for t in LEVELS}
    # 条件つきの run は、その水準の引き金が外れたら計画から外れる（「条件に当たらず回さない」）
    def unneeded(r):
        return "condition" in r and trig[r["level"]] == "外れ" and not forced8(plan, r["level"])
    planned = {key(r) for r in plan["runs"] if not unneeded(r)}
    not_needed = sorted(key(r) for r in plan["runs"] if unneeded(r))
    done = {key(r) for r in plan["runs"] if run_state(r) in ("完了", "止めた")}
    stopped = D.read_json(L.DEST / "stopped.json")
    out = {"task_id": D.TASK_ID, "written_at": now(), "git_head": D.git_head(), "runs": runs,
           "gt_signal": {p: {k: v[k] for k in ("matches_phase_gt", "one_frame_changed_copy_matches", "sha256")} for p, v in gt["parts"].items()},
           "level_trigger": trig, "external_triggers": plan.get("external_triggers", {}), "forced_8_levels": sorted(plan.get("forced_8_levels", {})), "conditional_not_needed": not_needed,
           "plan_minus_done": sorted(planned - done), "done_minus_plan": sorted(done - planned), "plan_diff_empty": planned == done,
           "stopped_at_4_listed": sorted(sr), "frozen_unverified_runs": sorted(k for k, v in runs.items() if v.get("frozen_unverified")),
           "frozen_proxy": px,
           "lr_search_stopped_listed": sorted(f"{x['run']}@{x['level']}" for x in stopped["runs"] if x["state"] == "止めた"),
           "lr_search_not_started_listed": sorted(f"{x['run']}@{x['level']}" for x in stopped["runs"] if x["state"].startswith("未起動"))}
    out["all_runs_ok"] = bool(runs) and all(v["ok"] for v in runs.values())
    D.write_json(DEST / "checks.json", out)
    print({k: v["ok"] for k, v in runs.items()}, "計画と完了の差", out["plan_minus_done"])


def _summ(path):
    sys.path.insert(0, str(D.ROOT / "scripts"))
    from stage2pilot import det_metrics as M  # noqa: E402
    r = M.summary(str(D.ROOT / "data/annotations/egosurgery_tool_folds/A/instances_val.json"), M.load_results(path))
    return {k: r[k] for k in ("AP", "AP50", "target_AP", "control_AP")}


def candidates(plan, r):
    """選び方の候補（学習前と各 epoch の終わりの val の overall mAP）。まだ揃っていなければ None。
    修正 5 の (5): 引き金が外れた水準の 8 epoch の run は、学習前と最初の 4 つの epoch の終わりだけ（修正 6 で止めた run も同じ）。"""
    st = run_state(r)
    if r["epochs"] > STOP_AFTER and not forced8(plan, r["level"]) and level_trigger(plan, r["level"])["status"] == "外れ":
        return first4(r)
    if st != "完了":
        return None
    res = json.loads((D.Path(r["store"]) / "runs" / r["run"] / "work/t1b_result.json").read_text())
    return [{"epoch": e["epoch"], "mAP": e["mAP"]} for e in res["per_epoch_eval"]]


def cmd_table(a):
    """修正 4 の D: 波 N（0 なら全部）の、腕と水準ごとの val の値（学習前との差、予測と空の差、正解と空の差、選んだ epoch、
    signature class の AP と陰性対照群の AP）。選び方は select_epoch.choose（学習前を含む最良、同点は早い方）。"""
    from concurrent.futures import ProcessPoolExecutor
    plan = D.read_json(DEST / "plan.json")
    sel = [r for r in plan["runs"] if a.wave == 0 or r["wave"] == a.wave]
    jobs, rows = {}, {}
    for r in sel:
        key = f"{r['arm']}@{r['level']}"
        st = run_state(r)
        v = candidates(plan, r)
        if v is None:
            rows[key] = {"arm": r["arm"], "level": r["level"], "state": st}
            continue
        d = D.Path(r["store"]) / "runs" / r["run"]
        j = L.E.judge(v)
        init = next(e["mAP"] for e in v if e["epoch"] == -1)
        tag = "ctrl" if r["arm"] == "empty" else "inj"
        rows[key] = {"arm": r["arm"], "level": r["level"], "det_lr": r["det_lr"], "state": st, "epochs": r["epochs"],
                     "epochs_used": max(e["epoch"] for e in v) + 1,
                     "init_mAP": init, "chosen_epoch": j["chosen_epoch"], "chosen_mAP": j["chosen_mAP"],
                     "delta_vs_init": j["chosen_mAP"] - init, "mark_best_at_last_epoch": j["trigger"],
                     "per_epoch": {str(e["epoch"]): e["mAP"] for e in v}}
        jobs[(key, "chosen")] = d / "work/predictions" / f"val_{tag}_ep{j['chosen_epoch']}.json.gz"
        jobs[(key, "init")] = d / "work/predictions" / f"val_{tag}_ep-1.json.gz"
    with ProcessPoolExecutor(max_workers=8) as ex:
        got = dict(zip(jobs, ex.map(_summ, jobs.values())))
    for (key, which), v in got.items():
        rows[key][which] = v
    for key, v in rows.items():
        if "chosen" in v:
            v["chosen_AP_matches_recorded"] = abs(v["chosen"]["AP"] - v["chosen_mAP"]) < 1e-12
    diffs = {}
    for lv in LEVELS:
        e = rows.get(f"empty@{lv}", {})
        for arm in ("pred_noCF", "gt", "shuffle"):
            x = rows.get(f"{arm}@{lv}", {})
            if "chosen_mAP" in e and "chosen_mAP" in x:
                diffs[f"{arm}_minus_empty@{lv}"] = x["chosen_mAP"] - e["chosen_mAP"]
    out = {"task_id": D.TASK_ID, "wave": a.wave, "written_at": now(), "git_head": D.git_head(), "rows": rows, "diffs_same_level": diffs,
           "rule": "選んだ epoch は学習前と各 epoch の終わりのうち val の overall mAP が最良（同点は早い方）。印は修正 1 の引き金（最後の epoch が最良）"}
    name = f"table_wave{a.wave}" if a.wave else "table_all"
    D.write_json(DEST / f"{name}.json", out)
    md = [f"# P1 の W2、seed {SEED}、{'波 ' + str(a.wave) if a.wave else '全部'}（{now()}）", "",
          "| 腕 | 水準（検出塔の側の学習率） | 選んだ epoch | val overall mAP | 学習前との差 | signature class AP（学習前） | 陰性対照群 AP（学習前） | 最後の epoch が最良 |",
          "|---|---|---|---|---|---|---|---|"]
    for key, v in rows.items():
        if "chosen" not in v:
            md.append(f"| {v['arm']} | {v['level']} | {v['state']} | | | | | |")
            continue
        md.append(f"| {v['arm']} | {v['level']}（{v['det_lr']:.3g}） | {v['chosen_epoch']} | {v['chosen_mAP']:.4f} | {v['delta_vs_init']:+.4f} | "
                  f"{v['chosen']['target_AP']:.4f}（{v['init']['target_AP']:.4f}） | {v['chosen']['control_AP']:.4f}（{v['init']['control_AP']:.4f}） | "
                  f"{v['mark_best_at_last_epoch']} |")
    md += ["", "| 同じ水準の差 | 値 |", "|---|---|"] + [f"| {k} | {v:+.4f} |" for k, v in diffs.items()]
    (DEST / f"{name}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


def cmd_plan6(_):
    """修正 6（利用者の決定 2026-12-10 19 時台 JST）を plan.json に足す（rev 3）。何度呼んでも同じ。"""
    plan = D.read_json(DEST / "plan.json")
    plan["early_stop"] = {
        "amendment": "修正 6（spec.yaml meta.amendments 2026-12-10 の六つ目）",
        "rule": "引き金が外れた水準の 8 epoch の run（条件つきでないもの: 1 倍の四つの腕、入れ替えの三水準）は、4 epoch 目の val の記録"
                "（ログに 5 epoch 目の学習の始まり \"[t1b][ep4 \" が出て、4 epoch 目の予測と重みの保存が終わった後）と、その水準の引き金の判定"
                "（p1_w2.level_trigger が「外れ」）が終わってから止める。当たった水準の run は止めない",
        "how": "p1_w2.py stopper が 60 秒ごとに判定し、条件を満たした run の学習のプロセス（引数の --run-name・--lr・--ckpt-dir と"
               "環境の CUDA_VISIBLE_DEVICES で一つに定めたもの）だけに SIGTERM を送る。送る前に $A/p1_w2/stopped.json に、判定の写し、"
               "最初の 4 epoch の val、止めた位置、プロセスの引数を書く",
        "candidates": "止めた run の候補は学習前と最初の 4 つの epoch の終わり（修正 5 の (5) と同じ）",
        "frozen_check": "止めた run は学習の終わりの凍結の hash（t1b_result.json）を持たず、epoch ごとの保存は学ぶ重みだけ（train_t1b.py の "
                        "trainable_state）なので、hash の比較はできない。代わりに、検出塔の重みに 4 epoch 目の学ぶ重みを重ねて val を作り直し、"
                        "学習中に保存した 4 epoch 目の val の予測と比べる（w2_proxy.py。対照: 終わった run ではそのまま一致し、凍結した重みを"
                        "一つずらすと一致しない）。一致しなければ、その run は「未確認」と報告に書く",
        "risk_accepted": "引き金は水準ごとで、どれかの run（andrew の seed 123、後の seed 456 を含む）が当たれば、その水準の全部の腕を 8 epoch に"
                         "する。止めた run は途中から再開できないので、そのときは最初から 8 epoch で回し直す（節約した時間は損に変わる）。"
                         "利用者がこの危険を受け入れた"}
    revs = plan["revisions"]
    if not any(r["rev"] == 3 for r in revs):
        revs.append({"rev": 3, "at": now(), "note": "修正 6（利用者の決定 2026-12-10 19 時台 JST）。引き金が外れた水準の 8 epoch の run を、"
                                                     "4 epoch 目の val の記録と引き金の判定の後で止める。run と束は変えない"})
    D.write_json(DEST / "plan.json", plan)
    print("wrote", DEST / "plan.json", "rev", max(r["rev"] for r in revs))


def cmd_plan7(_):
    """修正 7（利用者の決定 2026-12-10 21 時台 JST「bengio の seed 42 の d10 の空・予測・正解も 8 epoch で回しなおして」）を plan.json に足す（rev 5）。
    何度呼んでも同じ。"""
    plan = D.read_json(DEST / "plan.json")
    plan["forced_8_levels"] = {"0.1": {
        "amendment": "修正 7（spec.yaml meta.amendments 2026-12-10 の七つ目）",
        "rule": "1/10 倍（検出塔の側の学習率 1e-05）は、引き金によらず全部の腕を 8 epoch にする。空・予測・正解は条件つきの束 c_l0.1_e8 で"
                "最初から 8 epoch で回し直す。入れ替えの腕（8 epoch で走行中）は修正 6 で止めず、8 epoch まで回す。候補は学習前と 8 つの epoch の終わり"
                "（引き金が当たった水準と同じ扱い）。4 epoch の run（束 w1_l0.1）は記録として残し、選び方には使わない",
        "trigger_still_recorded": "1/10 倍の引き金（最初の 4 epoch）は判定して記録するが、扱いは変えない"}}
    for b in plan["conditional_batches"]:
        if b["level"] == "0.1":
            b["forced_by"] = "修正 7（利用者の決定）。引き金によらず回す"
    for r in plan["runs"]:
        if r.get("batch") == "c_l0.1_e8":
            r["condition"] = "水準 0.1 の引き金が当たったとき。修正 7 で引き金によらず回す"
    revs = plan["revisions"]
    if not any(x["rev"] == 5 for x in revs):
        revs.append({"rev": 5, "at": now(), "note": "修正 7（利用者の決定 2026-12-10 21 時台 JST）。1/10 倍を、引き金によらず全部の腕 8 epoch の水準にした"
                                                     "（c_l0.1_e8 を回す。入れ替えの 1/10 倍は止めない）。run と束は変えない"})
    D.write_json(DEST / "plan.json", plan)
    print("wrote", DEST / "plan.json", "rev", max(x["rev"] for x in revs))


def cmd_plan8(_):
    """修正 8（利用者の決定 2026-12-10 21 時台 JST: 1/10 倍は最初の 4 epoch だけを使い、回し直しをやめる）を plan.json に足す（rev 6）。
    修正 7 の forced_8_levels を外し、条件つきの束 c_l0.1_e8 を引き金が当たったときだけ回す元の扱いに戻す。何度呼んでも同じ。"""
    plan = D.read_json(DEST / "plan.json")
    old = plan.pop("forced_8_levels", None)
    if old is not None:
        plan["withdrawn_forced_8_levels"] = {"by": "修正 8（利用者の決定）", "was": old}
    for b in plan["conditional_batches"]:
        b.pop("forced_by", None)
    for r in plan["runs"]:
        if r.get("batch") == "c_l0.1_e8":
            r["condition"] = "水準 0.1 の引き金が当たったとき"
    revs = plan["revisions"]
    if not any(x["rev"] == 6 for x in revs):
        revs.append({"rev": 6, "at": now(), "note": "修正 8（利用者の決定 2026-12-10 21 時台 JST）。修正 7 を取り消した。1/10 倍は修正 5・6 の扱い"
                                                     "（候補は学習前と最初の 4 つの epoch の終わり、c_l0.1_e8 は引き金が当たったときだけ、入れ替えの "
                                                     "1/10 倍は外れなら 4 epoch で止める）。run と束は変えない"})
    D.write_json(DEST / "plan.json", plan)
    print("wrote", DEST / "plan.json", "rev", max(x["rev"] for x in revs))


def cmd_plan9(_):
    """修正 9（andrew からの知らせ 2026-12-10 21 時台 JST、利用者が貼り付けて渡した）を plan.json に足す（rev 7）。何度呼んでも同じ。
    (1) 他の seed の引き金: andrew の seed 123 の d10（1/10 倍）と d3（1/3 倍）の予測と正解が修正 1 の引き金に当たった（andrew の分岐の
    commit e37392e8 の w2_table.md と selection_w2.json で確かめた。学習率の値は同じ）。修正 4 の C により、その水準の全部の腕・全部の seed を
    8 epoch にする。(2) 並べ方: 残りの run を一本ずつ、一枚 5 本まで詰めて載せる（pack）。"""
    plan = D.read_json(DEST / "plan.json")
    src = "andrew の seed 123（T-2026-12-09-dia-p2t-offline-test-andrew、分岐 feat/dia-p2t-offline-test-andrew の commit e37392e8 の w2_table.md・selection_w2.json）"
    plan["external_triggers"] = {
        "0.1": {"source": "andrew seed 123", "evidence": src, "det_lr_value": 1e-05,
                "fired_runs": ["dia_P1_pred_noCF_seed123_w2_dlrd10", "dia_P1_gt_seed123_w2_dlrd10"],
                "per_epoch_val": {"pred_noCF": [0.7273, 0.7276, 0.7304, 0.7296, 0.7321], "gt": [0.7273, 0.7300, 0.7335, 0.7341, 0.7361],
                                  "empty": [0.7273, 0.7257, 0.7251, 0.7258, 0.7265]},
                "checked_at": now()},
        "0.333": {"source": "andrew seed 123", "evidence": src, "det_lr_value": 1 / 3 * 1e-4,
                  "fired_runs": ["dia_P1_pred_noCF_seed123_w2_dlrd3", "dia_P1_gt_seed123_w2_dlrd3"],
                  "per_epoch_val": {"pred_noCF": [0.7273, 0.7275, 0.7301, 0.7286, 0.7308], "gt": [0.7273, 0.7312, 0.7334, 0.7332, 0.7335],
                                    "empty": [0.7273, 0.7256, 0.7262, 0.7242, 0.7214]},
                  "checked_at": now()}}
    plan["packing"] = {"arrangement": f"残りの run を一本ずつ、本契約の学習の run が {MAX_PER_GPU} 本未満でほかのプロセスが居らず、空きメモリが "
                                      f"{MIN_FREE_MB} MiB 以上の GPU に載せる（p1_w2.py pack）。それまでの束（一枚 3 本）は変えない",
                       "max_per_gpu": MAX_PER_GPU, "min_free_mb": MIN_FREE_MB,
                       "why": "同じ GPU に載せる本数は学習の数値を変えない（batch、データの順、seed、精度は同じ）。速さだけが変わる"}
    revs = plan["revisions"]
    if not any(x["rev"] == 7 for x in revs):
        revs.append({"rev": 7, "at": now(), "note": "修正 9（andrew の知らせ、利用者が渡した 2026-12-10 21 時台 JST）。andrew の seed 123 の d10 が引き金に"
                                                     "当たったので 1/10 倍も当たり（c_l0.1_e8 を回し、入れ替えの 1/10 倍は止めない）。残りの run を一枚 5 本まで"
                                                     "詰めて一本ずつ載せる。run は変えない"})
    D.write_json(DEST / "plan.json", plan)
    print("wrote", DEST / "plan.json", "rev", max(x["rev"] for x in revs))


ALL_MULT = {**LEVELS, **dict(OUTER.values())}   # 外側の水準も含めた倍率（同点規則に使う）


def level_run(plan, arm, tag):
    """腕 arm（seed 42）の水準 tag で選び方に使う run。引き金が当たった水準は 8 epoch の run、外れた水準は条件つきでない run
    （候補は candidates が決める）。引き金が未定か、run が一つに定まらなければ None。"""
    st = level_trigger(plan, tag)["status"]
    rs = [r for r in plan["runs"] if r["arm"] == arm and r["seed"] == SEED and r["level"] == tag]
    if st == "当たり" or forced8(plan, tag):
        rs = [r for r in rs if r["epochs"] == 8]
    elif st == "外れ":
        rs = [r for r in rs if "condition" not in r]
    else:
        return None
    return rs[0] if len(rs) == 1 else None


def choose_level(vals: dict) -> str:
    """{水準: val} → 採る水準。小数第四位までの丸めで最大、同点は 1 倍に近い方（|log 倍率| が小さい方、さらに同点は小さい倍率）。"""
    top = max(round(v, 4) for v in vals.values())
    return sorted((t for t, v in vals.items() if round(v, 4) == top), key=lambda t: (abs(math.log(ALL_MULT[t])), ALL_MULT[t]))[0]


def cmd_outer(a):
    """修正 4 の C: 三水準の候補が確定した腕ごとに seed 42 の水準を選び（plan の selection_seed42 に写しを置く）、端なら外側の水準の
    run（seed 42、一度だけ）を計画に足して rev を上げる。外側の run の長さは --epochs（4 なら修正 4 の C の素の規則: 4 epoch で回し、
    引き金が当たれば条件つきの束で最初から 8 epoch で回し直す）。push は人が行い、待ち行列（pack）は push の後に載せる。"""
    plan = D.read_json(DEST / "plan.json")
    sel = plan.setdefault("selection_seed42", {})
    added = []
    for arm in ARMS:
        if arm in sel:
            continue
        vals = {}
        for tag in LEVELS:
            r = level_run(plan, arm, tag)
            c = candidates(plan, r) if r else None
            if c is None:
                break
            j = L.E.judge(c)
            vals[tag] = {"run": key(r), "chosen_epoch": j["chosen_epoch"], "mAP": j["chosen_mAP"], "n_candidates": len(c)}
        else:
            first = choose_level({t: v["mAP"] for t, v in vals.items()})
            ent = {"values": vals, "first": first, "edge": first in OUTER, "decided_at": now(), "git_head": D.git_head(),
                   "rule": plan["level_rule"]}
            if first in OUTER:
                otag, mult = OUTER[first]
                ent["outer"], ent["outer_epochs"] = otag, a.epochs
                base = {"run": run_name(arm, SEED), "arm": arm, "seed": SEED, "level": otag, "mult": mult, "det_lr": DET_LR * mult,
                        "film_lr": FILM_LR}
                bid = f"o_l{otag}_{arm}"
                plan["runs"].append({**base, "epochs": a.epochs, "store": str(store_of(otag, a.epochs)), "batch": bid, "wave": 4})
                plan["batches"].append({"id": bid, "wave": 4, "members": [key(plan["runs"][-1])]})
                if a.epochs == 4:
                    cid = f"c_l{otag}_e8"
                    plan["runs"].append({**base, "epochs": 8, "store": str(store_of(otag, 8)), "batch": cid, "wave": 5,
                                         "condition": f"水準 {otag} の引き金が当たったとき"})
                    cb = next((b for b in plan["conditional_batches"] if b["id"] == cid), None)
                    if cb is None:
                        cb = {"id": cid, "wave": 5, "level": otag, "members": []}
                        plan["conditional_batches"].append(cb)
                    cb["members"].append(key(plan["runs"][-1]))
            sel[arm] = ent
            added.append(arm)
    if added:
        revs = plan["revisions"]
        revs.append({"rev": max(x["rev"] for x in revs) + 1, "at": now(),
                     "note": "修正 4 の C の水準の選定（seed 42、腕ごと、三水準の候補が確定した腕）: " + "、".join(
                         f"{x} は {sel[x]['first']}" + (f"（端なので外側の {sel[x]['outer']} を seed 42 で {a.epochs} epoch で足す）" if sel[x]["edge"] else "")
                         for x in added)})
        D.write_json(DEST / "plan.json", plan)
    for arm in ARMS:
        print(arm, json.dumps(sel.get(arm, "未確定"), ensure_ascii=False)[:600])


SEED_LAST = 456                           # 水準の選定の後に四つの腕をまとめて回す seed（plan の seed_split）


def cmd_final(a):
    """修正 4 の C の最後の選定（seed 42）。端を採って外側の run を足した腕は、外側の候補が確定したら、三水準と外側の値から同じ規則
    （choose_level）で選ぶ（外側は一度だけ。外側が採られても、さらに外へは足さない）。端でない腕は最初の選定のまま。
    四つの腕が全部確定したら、seed 456 の四つの腕を、腕ごとに採った水準・8 epoch で計画に足して rev を上げる（--dry-run なら書かない）。
    push は人が行い、待ち行列（pack）は push の後に載せる。"""
    plan = D.read_json(DEST / "plan.json")
    sel = plan.get("selection_seed42", {})
    fin = plan.setdefault("selection_final_seed42", {})
    added = []
    for arm in ARMS:
        e = sel.get(arm)
        if arm in fin or e is None:
            continue
        vals = dict(e["values"])
        if e["edge"]:
            otag = e["outer"]
            rs = [r for r in plan["runs"] if r["arm"] == arm and r["seed"] == SEED and r["level"] == otag]
            c = candidates(plan, rs[0]) if len(rs) == 1 else None
            if c is None:
                continue
            j = L.E.judge(c)
            vals[otag] = {"run": key(rs[0]), "chosen_epoch": j["chosen_epoch"], "mAP": j["chosen_mAP"], "n_candidates": len(c),
                          "level_trigger": level_trigger(plan, otag)["status"]}
        chosen = choose_level({t: v["mAP"] for t, v in vals.items()})
        fin[arm] = {"values": vals, "first": e["first"], "chosen": chosen, "outer_chosen": bool(e["edge"]) and chosen == e["outer"],
                    "decided_at": now(), "git_head": D.git_head(),
                    "rule": "端の腕は三水準と外側の値の最高を採る（choose_level。小数第四位までの丸め、同点は 1 倍に近い方）。外側は一度だけ"}
        added.append(arm)
    done = all(x in fin for x in ARMS)
    have456 = any(r["seed"] == SEED_LAST for r in plan["runs"])
    if done and not have456:
        for arm in ARMS:
            tag = fin[arm]["chosen"]
            mult = ALL_MULT[tag]
            bid = f"s{SEED_LAST}_{arm}"
            plan["runs"].append({"run": run_name(arm, SEED_LAST), "arm": arm, "seed": SEED_LAST, "level": tag, "mult": mult,
                                 "det_lr": DET_LR * mult, "film_lr": FILM_LR, "epochs": 8, "store": str(store_of(tag, 8)),
                                 "batch": bid, "wave": 6})
            plan["batches"].append({"id": bid, "wave": 6, "members": [key(plan["runs"][-1])]})
    if added or (done and not have456):
        revs = plan["revisions"]
        revs.append({"rev": max(x["rev"] for x in revs) + 1, "at": now(),
                     "note": "修正 4 の C の最後の選定（seed 42）: " + "、".join(f"{x} は {fin[x]['chosen']}" for x in added)
                             + ("。四つの腕が確定したので seed 456 の四つの腕を採った水準・8 epoch で足した" if done and not have456 else "")})
        if a.dry_run:
            print("[dry-run] 書かない")
        else:
            D.write_json(DEST / "plan.json", plan)
    for arm in ARMS:
        print(arm, json.dumps(fin.get(arm, "未確定"), ensure_ascii=False)[:700])
    print("seed 456 を計画に足した" if done and not have456 else ("seed 456 は計画に在る" if have456 else "seed 456 は未定（確定していない腕がある）"))


def find_pid(r):
    """run r の学習のプロセス（train_t1b.py）の pid。引数の --run-name・--lr・--epochs・--ckpt-dir と環境の CUDA_VISIBLE_DEVICES で
    一つに定まるときだけ返す（名前の部分一致では止めない）。"""
    d = D.Path(r["store"]) / "runs" / r["run"]
    g = str(gpu_of(r))
    hits = []
    for p in D.Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            cl = (p / "cmdline").read_bytes().split(b"\0")
            cl = [x.decode() for x in cl if x]
            if "scripts/train_t1b.py" not in cl or "--run-name" not in cl:
                continue
            env = dict(x.decode(errors="replace").split("=", 1) for x in (p / "environ").read_bytes().split(b"\0") if b"=" in x)
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        if (cl[cl.index("--run-name") + 1] == r["run"] and float(cl[cl.index("--lr") + 1]) == r["det_lr"]
                and cl[cl.index("--epochs") + 1] == str(r["epochs"]) and cl[cl.index("--ckpt-dir") + 1].startswith(str(d))
                and env.get("CUDA_VISIBLE_DEVICES") == g):
            hits.append((int(p.name), cl, int((p / "stat").read_text().rsplit(")", 1)[1].split()[1])))
    pids = {h[0] for h in hits}
    # DataLoader の worker は同じ引数と環境を持つ子なので除き、親（学習の本体）だけを返す
    return [(pid, cl) for pid, cl, ppid in hits if ppid not in pids]


def stop_ready(plan, r):
    """修正 6 の止める条件。(理由, 満たすか)。"""
    if "early_stop" not in plan:
        return "計画に修正 6 が無い", False
    if r["epochs"] <= STOP_AFTER or "condition" in r or run_state(r) != "走行中":
        return "対象でない", False
    if forced8(plan, r["level"]):
        return f"水準 {r['level']} は修正 7 で 8 epoch（止めない）", False
    trig = level_trigger(plan, r["level"])
    if trig["status"] != "外れ":
        return f"水準 {r['level']} の引き金が {trig['status']}", False
    d = D.Path(r["store"]) / "runs" / r["run"]
    log = (d / "train.log").read_text(errors="replace")
    tag = "ctrl" if r["arm"] == "empty" else "inj"
    need = [d / "work/predictions" / f"val_{tag}_ep{STOP_AFTER - 1}.json.gz", d / "ckpt" / f"epoch{STOP_AFTER - 1}.pth"]
    if f"[t1b][ep{STOP_AFTER} " not in log or not all(x.exists() for x in need):
        return "4 epoch 目の記録がまだ", False
    return "止める", True


def cmd_stopper(a):
    """修正 6。60 秒ごとに、引き金が外れた水準の 8 epoch の run を、4 epoch 目の記録と判定の後で止める。止めた後に proxy を走らせる。"""
    import signal
    said = {}
    while True:
        plan = D.read_json(DEST / "plan.json")
        if not plan_pushed():
            print(f"[p1_w2 stopper] {now()} 計画が push されていないので待つ", flush=True)
            time.sleep(60)
            continue
        stopped_now = []
        targets = [r for r in plan["runs"] if r["epochs"] > STOP_AFTER and "condition" not in r]
        for r in targets:
            why, ok = stop_ready(plan, r)
            if said.get(key(r)) != why:
                print(f"[p1_w2 stopper] {now()} {key(r)}: {why}", flush=True)
                said[key(r)] = why
            if not ok:
                continue
            hits = find_pid(r)
            if len(hits) != 1:
                print(f"[p1_w2 stopper] {now()} 異常: {key(r)} の学習のプロセスが一つに定まらない（{[h[0] for h in hits]}）。止めない", flush=True)
                continue
            pid, cl = hits[0]
            trig = level_trigger(plan, r["level"])
            e, st, rate, done = progress(r)
            rec = {"key": key(r), "run": r["run"], "level": r["level"], "det_lr": r["det_lr"], "epochs_planned": r["epochs"],
                   "batch": r["batch"], "store": r["store"], "state": "止めた", "stopped_at": now(),
                   "stopped_in": {"epoch_index": e, "step": st, "steps_per_epoch": STEPS, "val_done": done},
                   "first4": first4(r), "judge": L.E.judge(first4(r)), "level_trigger": trig,
                   "pid": pid, "cmdline": cl, "gpu": gpu_of(r), "dry_run": bool(a.dry_run)}
            if a.dry_run:
                print(f"[p1_w2 stopper] {now()} 試し: 止めるはず {key(r)} pid {pid}", json.dumps(rec, ensure_ascii=False)[:400], flush=True)
                continue
            cur = D.read_json(STOPPED) if STOPPED.exists() else {"task_id": D.TASK_ID, "amendment": "修正 6", "runs": []}
            cur["runs"] = [x for x in cur["runs"] if x["key"] != rec["key"]] + [rec]
            cur["written_at"] = now()
            D.write_json(STOPPED, cur)
            os.kill(pid, signal.SIGTERM)
            print(f"[p1_w2 stopper] {now()} 止めた {key(r)} pid {pid}（{e + 1} epoch 目の step {st}）", flush=True)
            stopped_now.append(r)
        if stopped_now and not a.dry_run:
            for r in stopped_now:   # 学習のプロセスが消え、包みの sh が終わりの記録を書くまで待つ
                ec = D.Path(r["store"]) / "runs" / r["run"] / "exit_code.txt"
                for _ in range(120):
                    if ec.exists():
                        break
                    time.sleep(5)
                print(f"[p1_w2 stopper] {now()} {key(r)}: 状態 {run_state(r)}", flush=True)
            # 待ち行列が次の束を載せる GPU（止めて空いた GPU）を塞がないよう、学習が続いている GPU で走らせる
            busy = sorted({gpu_of(r) for r in plan["runs"] if run_state(r) == "走行中"} - {None})
            g = busy[0] if busy else 0
            subprocess.run([sys.executable, str(D.Path(__file__).resolve()), "proxy", "--gpu", str(g)])
        left = [r for r in targets if run_state(r) == "走行中" and not forced8(plan, r["level"])
                and level_trigger(plan, r["level"])["status"] != "当たり"]
        if not left or a.dry_run:
            print(f"[p1_w2 stopper] {now()} 止める候補が残っていないので終わる" if not left else f"[p1_w2 stopper] {now()} 試しの終わり", flush=True)
            return
        time.sleep(60)


def cmd_proxy(a):
    """修正 6 の (3)。止めた run（--control なら終わった run 一本で対照）の、4 epoch 目の重みでの val の作り直しと学習中の予測の比較。"""
    py = f"{p1.BODY}/.venv-relation-detr/bin/python"
    env = {**p1.env(), "CUDA_VISIBLE_DEVICES": str(a.gpu)}
    cur = D.read_json(PROXY) if PROXY.exists() else {"task_id": D.TASK_ID, "amendment": "修正 6 の (3)", "runs": {}, "controls": {}}
    tmp = STORE / "proxy"
    tmp.mkdir(parents=True, exist_ok=True)
    if a.control:
        d = STORE / "l0.1/runs" / run_name("gt", SEED)   # 終わった run（凍結の hash の前後が一致している）
        for name, ep, extra in (("epm1_as_is", -1, []), ("ep3_as_is", STOP_AFTER - 1, []), ("ep3_shifted", STOP_AFTER - 1, ["--perturb"])):
            out = tmp / f"control_{name}.json"
            if not out.exists():
                subprocess.run([py, str(PROXY_TOOL), "--run-dir", str(d), "--epoch", str(ep), "--out", str(out),
                                "--save-preds", str(out) + ".gz", *extra], env=env, check=True)
            cur["controls"][name] = {**D.read_json(out), "recorded_at": now()}
    else:
        for k, rec in stopped_runs().items():
            if k in cur["runs"] or rec.get("dry_run"):
                continue
            d = D.Path(rec["store"]) / "runs" / rec["run"]
            out = tmp / (k.replace("@", "__") + ".json")
            rc = subprocess.run([py, str(PROXY_TOOL), "--run-dir", str(d), "--epoch", str(STOP_AFTER - 1), "--out", str(out),
                                 "--save-preds", str(out) + ".gz"], env=env).returncode
            cur["runs"][k] = {**(D.read_json(out) if rc == 0 else {"error_rc": rc}), "at": now()}
            print(f"[p1_w2 proxy] {now()} {k}: 参考の差 一致の割合 {cur['runs'][k].get('frac_preds_equal_rounded')}", flush=True)
    cur["note"] = ("修正 6 の (3)。止めた run の凍結した重みは「未確認」（hash は学習の終わりにだけ書かれ、epoch ごとの保存は学ぶ重みだけ）。"
                   "作り直しの差は参考の値: 作り直しの手順は学習中の評価と同じ関数・データ・仮想環境だが、終わった run の学習前の重みでも予測の約 3 割が "
                   "5 桁の丸めで一致しない（作り直し同士は mAP が 16 桁まで同じ。違いの原因は UNKNOWN）。controls は終わった run "
                   "（凍結の hash の前後が一致）の学習前・4 epoch 目と、4 epoch 目の凍結した重みに 1% の揺れを足したもの")
    cur["written_at"] = now()
    D.write_json(PROXY, cur)


def cmd_smoke(a):
    m = {"run": run_name("gt", SEED), "arm": "gt", "seed": SEED, "level": "0.1", "det_lr": DET_LR * 0.1, "film_lr": FILM_LR, "epochs": EPOCHS,
         "store": str(STORE / "smoke")}
    rc = subprocess.run(["bash", str(RUNNER), "P1", "gt", str(SEED), "smoke"], env=env_for(m, a.gpu)).returncode
    print("[p1_w2 smoke] rc", rc)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("stopped", "signals", "plan", "queue", "w1final", "plan6", "plan7", "plan8", "plan9"):
        sub.add_parser(c)
    so = sub.add_parser("stopper")
    so.add_argument("--dry-run", action="store_true")
    px = sub.add_parser("proxy")
    px.add_argument("--gpu", type=int, required=True)
    px.add_argument("--control", action="store_true")
    mo = sub.add_parser("monitor")
    mo.add_argument("--every", type=int, default=900)
    r = sub.add_parser("run")
    r.add_argument("--batch", required=True)
    r.add_argument("--gpu", type=int, required=True)
    r.add_argument("--only", default=None)
    sub.add_parser("pack")
    ou = sub.add_parser("outer")
    ou.add_argument("--epochs", type=int, choices=(4, 8), default=8)   # 修正 10: 外側の水準の run は最初から 8 epoch
    fi = sub.add_parser("final")
    fi.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("smoke")
    s.add_argument("--gpu", type=int, default=0)
    t = sub.add_parser("table")
    t.add_argument("--wave", type=int, default=1)
    c = sub.add_parser("check")
    c.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    {"stopped": cmd_stopped, "signals": cmd_signals, "plan": cmd_plan, "run": cmd_run, "queue": cmd_queue, "monitor": cmd_monitor,
     "smoke": cmd_smoke, "w1final": cmd_w1final, "check": cmd_check, "table": cmd_table, "plan6": cmd_plan6, "plan7": cmd_plan7, "plan8": cmd_plan8, "plan9": cmd_plan9, "pack": cmd_pack, "outer": cmd_outer, "final": cmd_final, "stopper": cmd_stopper,
     "proxy": cmd_proxy}[a.cmd](a)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    main()
