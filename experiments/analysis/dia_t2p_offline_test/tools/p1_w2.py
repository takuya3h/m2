"""修正 4（spec.yaml meta.amendments 2026-12-10 の四つ目）の道具。P1 の W2 と、修正 2 の打ち切りの一覧。GPU は run だけ。

    stopped        修正 2 の run の一覧（完了・止めた・未起動、止めた epoch、epoch ごとの val）を $A/p1_lr/stopped.json に書く
    signals        正解の腕の信号（八工程の one-hot、disinfection は零）を $O/p1_w2/signals_gt に作り、確かめと hash を
                   $A/p1_w2/signals_gt.json に書く
    plan           $A/p1_w2/plan.json を書く（回す前に commit・push する）
    run --batch B --gpu G   束 B の三本を一枚の GPU に同時に載せて回す
    queue          計画の束を順に、空いた GPU に載せる（計画が push 済みでなければ起動しない）
    watch          10 分ごとに見張る（落ちた・発散 → exit 1、全部終わった → exit 0）
    smoke          正解の腕の 1/10 倍で試走（1 epoch・6 step・val 20 枚。置き場は $O/p1_w2/smoke）
    w1final        修正 4 の B。W1 を 1 倍・8 epoch の run で確定する（$A/p1_final の plan・selection・checks・summary）
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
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
ARMS = ("empty", "pred_noCF", "shuffle", "gt")
DET_LR = 1e-4                             # train_t1b.py の --lr の既定値（検出塔の側の学ぶ重みの学習率。群ごとの倍率は param_dict.finetune_t1b のまま）
FILM_LR = 5e-4                            # interface の学習率の 1 倍（train_t1b.py の --film-lr の既定値。W1 の 1 倍と同じ）
LEVELS = {"1": 1.0, "0.333": 1 / 3, "0.1": 0.1}
OUTER = {"1": ("3", 3.0), "0.1": ("0.0333", 1 / 30)}
EPOCHS = 4
SEED = 42                                 # bengio の分担（andrew は 123）
BATCHES = [  # 並べ方: 一枚の GPU に同時に三本。最初の波は空・予測・正解の 1/3 倍と 1/10 倍
    {"id": "w1_l0.333", "wave": 1, "members": [("empty", "0.333"), ("pred_noCF", "0.333"), ("gt", "0.333")]},
    {"id": "w1_l0.1", "wave": 1, "members": [("empty", "0.1"), ("pred_noCF", "0.1"), ("gt", "0.1")]},
    {"id": "w2_l1", "wave": 2, "members": [("empty", "1"), ("pred_noCF", "1"), ("gt", "1")]},
    {"id": "w2_shuffle", "wave": 2, "members": [("shuffle", "0.333"), ("shuffle", "0.1"), ("shuffle", "1")]},
]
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
             "film_lr": FILM_LR, "epochs": EPOCHS, "store": str(store_of(tag))} for arm, tag in b["members"]]


def cmd_plan(_):
    gt = D.read_json(DEST / "signals_gt.json")
    assert gt["ok"], "正解の信号の確かめが通っていない"
    runs = [{**m, "batch": b["id"], "wave": b["wave"]} for b in BATCHES for m in members(b)]
    plan = {"task_id": D.TASK_ID, "amendment": "spec.yaml meta.amendments 2026-12-10（修正 4）の C・D", "type": "P1", "trainable": "W2（--trainable w2: "
            "interface と、decoder の最後の層とその層のクラスと枠のヘッド。scripts/stage2pilot/pd_model.w2_parameter_names）",
            "arms": list(ARMS), "seed": SEED, "seed_split": "bengio が 42、andrew が 123。seed 456 は水準の選定の後に先に空いたホストで四つの腕をまとめて",
            "det_lr_base": DET_LR, "det_lr_base_source": "train_t1b.py の --lr の既定値（param_dict.finetune_t1b の群ごとの倍率はそのまま）",
            "film_lr": FILM_LR, "film_lr_source": "train_t1b.py の --film-lr の既定値（interface の 1 倍。W1 の 1 倍と同じ）",
            "levels": LEVELS, "outer": {k: {"tag": v[0], "mult": v[1]} for k, v in OUTER.items()}, "epochs": EPOCHS,
            "extension_rule": "修正 1 の引き金（選んだ epoch が学習前でなく、最後の epoch の値が選んだ値と同じ）に当たれば、その水準の全部の腕を 8 epoch で回し直す",
            "candidates": "学習前と各 epoch の終わり。val の overall mAP が最良。同点は早い方（p1_tools/select_epoch.py）",
            "level_rule": "腕ごとに seed 42 の三水準の最高を採る。同点は 1 倍に近い方。端（1 倍か 1/10 倍）が採られた腕は外側（3 倍か 1/30 倍）を seed 42 で一度だけ足す",
            "signals": {"pred_noCF": "W1 と同じ（$O/p1/signals/seed42/pred_*）", "shuffle": "W1 と同じ（$O/p1/signals/seed42/shuffle_*）",
                        "empty": "W1 と同じ（--zero-ctx）", "gt": {p: {"file": v["file"], "sha256": v["sha256"]} for p, v in gt["parts"].items()}},
            "arrangement": "RTX A6000 一枚に同時に三本。束の順に、空いた GPU に載せる（最初の波の二束を GPU0・GPU1 に同時に）",
            "batches": [{"id": b["id"], "wave": b["wave"], "members": [m["run"] + "@" + m["level"] for m in members(b)]} for b in BATCHES],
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
    return "完了" if ec.read_text().strip() == "0" else f"exit {ec.read_text().strip()}"


def cmd_run(a):
    plan = D.read_json(DEST / "plan.json")
    ms = [r for r in plan["runs"] if r["batch"] == a.batch]
    procs = [subprocess.Popen(["bash", str(RUNNER), "P1", m["arm"], str(m["seed"])], env=env_for(m, a.gpu)) for m in ms]
    rcs = [p.wait() for p in procs]
    print(f"[p1_w2] {now()} batch {a.batch} gpu {a.gpu} rc {rcs} " + " ".join(f"{m['run']}@{m['level']}:{run_state(m)}" for m in ms), flush=True)


def plan_pushed() -> bool:
    rel = str((DEST / "plan.json").relative_to(D.ROOT))
    clean = subprocess.run(["git", "-C", str(D.ROOT), "diff", "--quiet", "HEAD", "--", rel]).returncode == 0
    c = subprocess.run(["git", "-C", str(D.ROOT), "log", "-1", "--format=%H", "--", rel], capture_output=True, text=True).stdout.strip()
    return clean and bool(c) and subprocess.run(["git", "-C", str(D.ROOT), "merge-base", "--is-ancestor", c, L.BRANCH]).returncode == 0


def cmd_queue(_):
    if not plan_pushed():
        sys.exit("[p1_w2] 計画（$A/p1_w2/plan.json）が push されていない。起動しない")
    LOGS.mkdir(parents=True, exist_ok=True)
    plan = D.read_json(DEST / "plan.json")
    pending = [b["id"] for b in plan["batches"] if any(run_state(r) == "未着手" for r in plan["runs"] if r["batch"] == b["id"])]
    running = {}
    while pending or running:
        for g in (0, 1):
            if g in running and running[g][1].poll() is not None:
                print(f"[p1_w2] {now()} 束 {running[g][0]} が GPU{g} で終わった rc {running[g][1].returncode}", flush=True)
                del running[g]
            if pending and g not in running and not L.gpu_busy(g):
                bid = pending.pop(0)
                lf = open(LOGS / f"{bid}.log", "a")
                pr = subprocess.Popen([sys.executable, __file__, "run", "--batch", bid, "--gpu", str(g)], stdout=lf, stderr=subprocess.STDOUT,
                                      start_new_session=True)
                running[g] = (bid, pr)
                print(f"[p1_w2] {now()} 束 {bid} を GPU{g} で起動（pid {pr.pid}）", flush=True)
                time.sleep(90)
        time.sleep(60)
    print(f"[p1_w2] {now()} 計画の束を全部起動し、全部終わった", flush=True)


def cmd_watch(_):
    plan = D.read_json(DEST / "plan.json")
    suspect = set()
    while True:
        procs = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
        bad, states = [], {}
        for r in plan["runs"]:
            st = run_state(r)
            states[r["run"] + "@" + r["level"]] = st
            d = D.Path(r["store"]) / "runs" / r["run"]
            if st.startswith("exit"):
                bad.append(f"{r['run']}@{r['level']} {st}")
            if st == "走行中":
                alive = f"--run-name {r['run']} " in procs and f"--lr {r['det_lr']!r}" in procs
                key = r["run"] + "@" + r["level"]
                if not alive:
                    if key in suspect:
                        bad.append(f"{key} プロセスが無い（二回続けて）")
                    suspect.add(key)
                else:
                    suspect.discard(key)
                log = (d / "train.log").read_text(errors="replace") if (d / "train.log").exists() else ""
                if re.search(r"L=(nan|inf)", log, re.I):
                    bad.append(f"{key} 損失が nan か inf")
        n = {s: sum(1 for v in states.values() if v == s) for s in set(states.values())}
        print(f"[p1_w2 watch] {now()} {n}", flush=True)
        if bad:
            print("[p1_w2 watch] 異常: " + " / ".join(bad), flush=True)
            sys.exit(1)
        if all(v == "完了" for v in states.values()):
            print("[p1_w2 watch] 計画の run が全部終わった", flush=True)
            sys.exit(0)
        time.sleep(600)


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


def run_checks(d, det_keys, det_lr, smoke=False) -> dict:
    """修正 4 の E の確かめを一本の run について。"""
    import torch
    sys.path.insert(0, str(D.ROOT / "scripts"))
    from stage2pilot import det_metrics as M  # noqa: E402
    exp = w2_expected(det_keys)
    ck = torch.load(d / "ckpt/epoch-1.pth", map_location="cpu")["model"]
    keys = set(ck)
    det_side = {k for k in keys if not k.startswith("phase_")}
    outside = sorted(k for k in det_keys if k.startswith("transformer.decoder.layers.") and k not in exp)[0]
    res = json.loads((d / "work/t1b_result.json").read_text())
    out = {"trainable_equals_W2": det_side == exp, "n_trainable_det_side": len(det_side), "n_W2": len(exp),
           "iface_keys": sorted(k for k in keys if k.startswith("phase_")),
           "iface_only_phase_iface": all(k.startswith("phase_iface.") for k in keys if k.startswith("phase_")),
           "with_one_outside_weight_equals": det_side == exp | {outside}, "outside_weight_used": outside,
           "frozen_digest_unchanged": res["frozen_digest_before"] == res["frozen_digest_after"],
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
    out["ok"] = (out["trainable_equals_W2"] and out["iface_only_phase_iface"] and not out["with_one_outside_weight_equals"]
                 and out["frozen_digest_unchanged"] and out["det_lr_ok"] and out["film_lr_ok"]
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
    for r in plan["runs"]:
        if run_state(r) == "完了":
            runs[r["run"] + "@" + r["level"]] = run_checks(D.Path(r["store"]) / "runs" / r["run"], dk, r["det_lr"])
    gt = D.read_json(DEST / "signals_gt.json")
    planned = {r["run"] + "@" + r["level"] for r in plan["runs"]}
    done = {k for k in planned if run_state(next(r for r in plan["runs"] if r["run"] + "@" + r["level"] == k)) == "完了"}
    stopped = D.read_json(L.DEST / "stopped.json")
    out = {"task_id": D.TASK_ID, "written_at": now(), "git_head": D.git_head(), "runs": runs,
           "gt_signal": {p: {k: v[k] for k in ("matches_phase_gt", "one_frame_changed_copy_matches", "sha256")} for p, v in gt["parts"].items()},
           "plan_minus_done": sorted(planned - done), "plan_diff_empty": planned == done,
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
        if st != "完了":
            rows[key] = {"arm": r["arm"], "level": r["level"], "state": st}
            continue
        d = D.Path(r["store"]) / "runs" / r["run"]
        res = json.loads((d / "work/t1b_result.json").read_text())
        j = L.E.judge(res["per_epoch_eval"])
        tag = "ctrl" if res["zero_ctx"] else "inj"
        rows[key] = {"arm": r["arm"], "level": r["level"], "det_lr": res["lr"], "state": st, "epochs": res["epochs"],
                     "init_mAP": res["init_mAP"], "chosen_epoch": j["chosen_epoch"], "chosen_mAP": j["chosen_mAP"],
                     "delta_vs_init": j["chosen_mAP"] - res["init_mAP"], "mark_best_at_last_epoch": j["trigger"],
                     "per_epoch": {str(e["epoch"]): e["mAP"] for e in res["per_epoch_eval"]}}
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


def cmd_smoke(a):
    m = {"run": run_name("gt", SEED), "arm": "gt", "seed": SEED, "level": "0.1", "det_lr": DET_LR * 0.1, "film_lr": FILM_LR, "epochs": EPOCHS,
         "store": str(STORE / "smoke")}
    rc = subprocess.run(["bash", str(RUNNER), "P1", "gt", str(SEED), "smoke"], env=env_for(m, a.gpu)).returncode
    print("[p1_w2 smoke] rc", rc)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("stopped", "signals", "plan", "queue", "watch", "w1final"):
        sub.add_parser(c)
    r = sub.add_parser("run")
    r.add_argument("--batch", required=True)
    r.add_argument("--gpu", type=int, required=True)
    s = sub.add_parser("smoke")
    s.add_argument("--gpu", type=int, default=0)
    t = sub.add_parser("table")
    t.add_argument("--wave", type=int, default=1)
    c = sub.add_parser("check")
    c.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    {"stopped": cmd_stopped, "signals": cmd_signals, "plan": cmd_plan, "run": cmd_run, "queue": cmd_queue, "watch": cmd_watch,
     "smoke": cmd_smoke, "w1final": cmd_w1final, "check": cmd_check, "table": cmd_table}[a.cmd](a)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    main()
