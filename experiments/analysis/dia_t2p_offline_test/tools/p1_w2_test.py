"""P1 の W2 の選定の記録と test の採点（T-2026-12-09-dia-t2p-offline-test-bengio、修正 4 の D・E）。本体の .venv で動かす。

本契約の W2 の run（bengio の seed 42 と 456）を、腕ごとに最後の選定で採った水準で一本ずつ選び、test を対の契約の採点の経路
（andrew の score.score_test。p1_tools_w2/ に写した）で採点する。順序（対の score.py の guard_test と同じ意味）:
(1) 選定の記録（p1_w2/selection_final.json）が commit・push 済み、(2) run ごとに一度、(3) 空の腕が先で、w の記録（p1_w2/w.json。
空の腕の三つの seed の test から）が commit・push 済みになってから、予測・入れ替え・正解の腕。

    copy --commit C            andrew の分岐の C から score.py・common.py・metrics.py を p1_tools_w2/ に写す（要約値を SOURCE.json に）
    scorepath --gpu G --arms A 採点の経路の陽性対照（val だけで回し、学習中の val の予測と一致し、別の epoch とは一致しないこと）
    select                     選定の記録を書く（8 本。val の予測を採点し直して選定の値と照合する。andrew の seed 123 の記録を参考に写す）
    gt-test                    正解の腕の test の信号（$O/p1_w2/signals_gt/gt_test.npz）を作る（選定の記録が push 済みのときだけ）
    score --gpu G --arms A,.. [--seeds 42,456]  test を採点する（検出器の仮想環境で p1_w2_score1.py を呼ぶ）
    w --seed123-from andrew    w の記録を書く（空の腕の三つの seed の test。seed 123 は andrew の採点の記録を読む）
    table                      対の w2_table.md と同じ様式の val の表（p1_w2/w2_table.md・json）
    order                      順序の確かめ（p1_w2/order_check.json。順序を逆にした作り物で落ちることも示す）
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys

import dt_common as D
import numpy as np
import p1_w2 as W

TW = D.ANALYSIS / "p1_tools_w2"
PAIR = "origin/feat/dia-p2t-offline-test-andrew"
PAIR_DEST = "experiments/analysis/dia_p2t_offline_test"
SEL = W.DEST / "selection_final.json"
WREC = W.DEST / "w.json"
SCORES = W.DEST / "scores/test"
GT_TEST = W.GT_DIR / "gt_test.npz"
PLAIN_TEST = D.ANALYSIS / "p1_final/scores/test/plain.json"   # 検出塔単独の test（W1 で採点済み。同じ塔、同じ経路）
SEEDS = (W.SEED, W.SEED_LAST)
PY_RD = f"{D.ROOT}/.venv-relation-detr/bin/python"


def sha(p) -> str:
    return W.sha256(p)


def tw():
    """写した対の道具の common（p1_tools/ の古い common が "common" の名前で読み込まれていることがあるので、別の名前で読む）。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("tw_common", TW / "common.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def cmd_copy(a):
    TW.mkdir(parents=True, exist_ok=True)
    src = {}
    for f in ("score.py", "common.py", "metrics.py"):
        body = subprocess.run(["git", "--no-pager", "show", f"{a.commit}:{PAIR_DEST}/tools/{f}"], cwd=D.ROOT, check=True,
                              capture_output=True).stdout
        (TW / f).write_bytes(body)
        src[f] = {"from": f"{a.commit}:{PAIR_DEST}/tools/{f}", "sha256": sha(TW / f)}
    D.write_json(TW / "SOURCE.json", {"task_id": D.TASK_ID, "written_at": W.now(), "pair_branch": PAIR, "commit": a.commit,
                                      "note": "対の契約の採点の道具の写し（読むだけで写した。中身は変えない）", "files": src})
    print(json.dumps(src, ensure_ascii=False, indent=1))


def chosen_runs(plan):
    """腕ごとに最後の選定で採った水準の、seed 42 と 456 の run。"""
    fin = plan["selection_final_seed42"]
    out = []
    for arm in W.ARMS:
        tag = fin[arm]["chosen"]
        for seed in SEEDS:
            if seed == W.SEED:
                k = fin[arm]["values"][tag]["run"]
                rs = [r for r in plan["runs"] if W.key(r) == k]
            else:
                rs = [r for r in plan["runs"] if r["arm"] == arm and r["seed"] == seed and r["batch"] == f"s{seed}_{arm}"]
            assert len(rs) == 1, (arm, seed, len(rs))
            out.append(rs[0])
    return out


def record(plan, r) -> dict:
    """選んだ epoch の記録（score.score_test が読む形。val の値だけから決める）。"""
    d = D.Path(r["store"]) / "runs" / r["run"]
    assert (d / "exit_code.txt").read_text().strip() == "0", r["run"]
    c = W.candidates(plan, r)
    assert c is not None and len(c) == 9, (r["run"], c)
    j = W.L.E.judge(c)
    e = j["chosen_epoch"]
    ck = d / "ckpt" / f"epoch{e}.pth"
    vp = d / "work/predictions" / f"val_{'ctrl' if r['arm'] == 'empty' else 'inj'}_ep{e}.json.gz"
    return {"run": r["run"], "key": W.key(r), "arm": r["arm"], "seed": r["seed"], "level": r["level"], "det_lr": r["det_lr"],
            "film_lr": r["film_lr"], "store": r["store"], "zero_ctx": r["arm"] == "empty", "epochs": r["epochs"],
            "exit_code": "0", "epoch": e, "mAP": j["chosen_mAP"], "mAP_rounded": round(j["chosen_mAP"], 4), "candidates": c,
            "chosen_is_init": e == -1, "iface_ckpt": str(ck), "iface_ckpt_sha256": sha(ck),
            "val_preds": str(vp), "val_preds_sha256": sha(vp)}


def cmd_select(_):
    sys.path.insert(0, str(D.ROOT / "scripts"))
    from stage2pilot import det_metrics as M  # noqa: E402
    plan = D.read_json(W.DEST / "plan.json")
    runs, checks = {}, {}
    for r in chosen_runs(plan):
        rec = runs[r["run"]] = record(plan, r)
        e, vp, j = rec["epoch"], rec["val_preds"], {"chosen_mAP": rec["mAP"]}
        rescored = M.summary(str(D.ROOT / "data/annotations/egosurgery_tool_folds/A/instances_val.json"), M.load_results(str(vp)))["AP"]
        checks[r["run"]] = {"val_preds_rescored_AP": rescored, "selection_mAP": j["chosen_mAP"], "abs_diff": abs(rescored - j["chosen_mAP"])}
        print(r["run"], r["level"], "epoch", e, f"{j['chosen_mAP']:.4f}", f"差 {checks[r['run']]['abs_diff']:.2e}", flush=True)
    # andrew の seed 123（読むだけ。参考に写す。採点の経路と順序は利用者の決定による）
    head = subprocess.run(["git", "rev-parse", PAIR], cwd=D.ROOT, check=True, capture_output=True, text=True).stdout.strip()
    show = lambda f: json.loads(subprocess.run(["git", "--no-pager", "show", f"{head}:{PAIR_DEST}/{f}"], cwd=D.ROOT, check=True,  # noqa: E731
                                               capture_output=True, text=True).stdout)
    lv_pair = show("w2_level.json")["arms"]
    tag2dlr = {"3": "x3", "1": "x1", "0.333": "d3", "0.1": "d10", "0.0333": "d30"}
    lv = {arm: lv_pair[arm]["chosen_level"] for arm in W.ARMS}
    same = {arm: lv_pair[arm]["final"] and lv[arm] == tag2dlr[plan["selection_final_seed42"][arm]["chosen"]] for arm in W.ARMS}
    if not all(same.values()):
        raise SystemExit(f"[w2test] andrew の w2_level.json の水準が本契約の最後の選定と違う: {lv} {same}")
    sel123 = show("selection_w2_ep8.json")
    a123 = {arm: sel123["runs"].get(f"dia_P1_{arm}_seed123_ep{lv_pair[arm]['epochs']}_w2_dlr{lv[arm]}") for arm in W.ARMS}
    out = {"task_id": D.TASK_ID, "written_at": W.now(), "git_head": D.git_head(),
           "rule": "腕ごとに seed 42 の最後の選定（plan.json の selection_final_seed42）で採った水準の run。epoch は学習前と 8 つの epoch の終わりの"
                   "val の overall mAP が最良（小数第四位に丸めて比べ、同点は epoch の早い方。p1_tools/select_epoch.choose）。test は読まない",
           "levels": {arm: plan["selection_final_seed42"][arm]["chosen"] for arm in W.ARMS}, "runs": runs, "val_rescore_check": checks,
           "val_rescore_max_abs_diff": max(v["abs_diff"] for v in checks.values()),
           "seed123_andrew": {"branch": PAIR, "commit": head, "file": f"{PAIR_DEST}/selection_w2_ep8.json",
                              "levels_andrew_names": lv, "runs": a123}}
    D.write_json(SEL, out)
    print("val の採点し直しと選定の値の差の最大", out["val_rescore_max_abs_diff"])
    print("andrew の seed 123:", {k: (None if v is None else (v.get("epoch"), round(v.get("mAP", float("nan")), 4))) for k, v in a123.items()})


def cmd_scorepath(a):
    """採点の経路の陽性対照（対の w2_scorepath_check.py と同じ考え）。score.score_test を val で走らせ、学習中の val の予測と比べる。
    test の注釈・信号は読まない（test の名前の場所に val のものを置いた作業用の置き場で回す）。seed 42 の選んだ run だけ。"""
    plan = D.read_json(W.DEST / "plan.json")
    work = W.STORE / "scorepath_check"
    (work / "ann").mkdir(parents=True, exist_ok=True)
    ann_real = D.ROOT / "data/annotations/egosurgery_tool_folds/A"
    for f in ("instances_train.json", "instances_val.json"):
        if not (work / "ann" / f).exists():
            (work / "ann" / f).symlink_to(ann_real / f)
    if not (work / "ann/instances_test.json").exists():
        (work / "ann/instances_test.json").symlink_to(ann_real / "instances_val.json")
    d = work / "sig/seed42"
    d.mkdir(parents=True, exist_ok=True)
    for kind in ("pred", "shuffle"):
        if not (d / f"{kind}_test.npz").exists():
            (d / f"{kind}_test.npz").symlink_to(W.SIG_DIR / "seed42" / f"{kind}_val.npz")
    (work / "gt").mkdir(exist_ok=True)
    if not (work / "gt/gt_test.npz").exists():
        (work / "gt/gt_test.npz").symlink_to(W.GT_DIR / "gt_val.npz")
    recs = {}
    for r in chosen_runs(plan):
        if r["seed"] != W.SEED or r["arm"] not in a.arms.split(","):
            continue
        recs[r["run"]] = rec = record(plan, r)
        link = work / "store/runs" / r["run"]
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists():
            link.symlink_to(D.Path(r["store"]) / "runs" / r["run"])
        rec["store"] = str(work / "store")
    sel = work / f"selection_gpu{a.gpu}.json"
    D.write_json(sel, {"runs": recs})
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(a.gpu), "PATH": f"{D.ROOT}/.venv-relation-detr/bin:" + os.environ["PATH"],
           "VIRTUAL_ENV": f"{D.ROOT}/.venv-relation-detr", "EGO_ANN_DIR": str(work / "ann")}
    subprocess.run([PY_RD, str(D.ANALYSIS / "tools/p1_w2_score1.py"), "--check-val", "--selection", str(sel), "--store", str(work / "store"),
                    "--sig-dir", str(work / "sig"), "--gt-dir", str(work / "gt"), "--out", str(W.DEST / f"scorepath_check_gpu{a.gpu}.json"),
                    "--name", ",".join(recs), "--info", "{}"], env=env, check=True)


TAG2DLR = {"3": "x3", "1": "x1", "0.333": "d3", "0.1": "d10", "0.0333": "d30"}   # 対の契約の水準の名前（検出塔の側の学習率の倍率）


def cmd_table(_):
    """対の契約の w2_table.md と同じ様式の val の表（修正 4 の F「andrew と bengio は同じ表の様式で結果を置く」）。test は読まない。
    8 epoch の run は、最初の 4 epoch の読み（学習前と epoch 0〜3）と 8 epoch の読みの二行。group の AP は選んだ epoch の val の予測から。"""
    from concurrent.futures import ProcessPoolExecutor
    plan = D.read_json(W.DEST / "plan.json")
    order = {t: i for i, t in enumerate(TAG2DLR)}
    runs = sorted(plan["runs"], key=lambda r: (order[r["level"]], W.ARMS.index(r["arm"]), r["seed"], r["epochs"]))
    rows, jobs, states = [], {}, {}
    for r in runs:
        st = W.run_state(r)
        if st != "完了":
            states[W.key(r)] = st
            continue
        d = D.Path(r["store"]) / "runs" / r["run"]
        res = json.loads((d / "work/t1b_result.json").read_text())
        v = [{"epoch": e["epoch"], "mAP": e["mAP"]} for e in res["per_epoch_eval"]]
        reads = [("4", [e for e in v if e["epoch"] <= 3])] + ([("8", v)] if r["epochs"] == 8 else [])
        tag = "ctrl" if r["arm"] == "empty" else "inj"
        for nep, cand in reads:
            j = W.L.E.judge(cand)
            row = {"key": W.key(r), "run": r["run"], "level": TAG2DLR[r["level"]], "level_mult": r["level"], "arm": r["arm"], "seed": r["seed"],
                   "epochs_read": int(nep), "epochs_run": r["epochs"], "init_AP_recorded": j["per_epoch"][0]["mAP"], "chosen_epoch": j["chosen_epoch"],
                   "val": j["chosen_mAP"], "trigger": j["trigger"], "per_epoch": [e["mAP"] for e in j["per_epoch"]]}
            rows.append(row)
            jobs[(len(rows) - 1, "chosen")] = str(d / "work/predictions" / f"val_{tag}_ep{j['chosen_epoch']}.json.gz")
            jobs[(len(rows) - 1, "init_metrics")] = str(d / "work/predictions" / f"val_{tag}_ep-1.json.gz")
    with ProcessPoolExecutor(max_workers=8) as ex:
        got = dict(zip(jobs, ex.map(W._summ, jobs.values())))
    for (i, which), v in got.items():
        rows[i][which] = v
    for r in rows:
        r["chosen_AP_matches_recorded"] = abs(r["chosen"]["AP"] - r["val"]) < 1e-12
        e = [x for x in rows if x["arm"] == "empty" and x["level"] == r["level"] and x["seed"] == r["seed"] and x["epochs_read"] == r["epochs_read"]
             and x["epochs_run"] == r["epochs_run"]]
        r["empty_ref"] = e[-1]["key"] if e and r["arm"] != "empty" else None
        r["init_AP_matches_recorded"] = abs(r["init_metrics"]["AP"] - r["init_AP_recorded"]) < 1e-12
    md = ["# P1 の W2 の val（契約の修正 4、T-2026-12-09-dia-t2p-offline-test-bengio）", "",
          "様式は対の契約の w2_table.md と同じ。水準の名前も対に合わせた（x1 = 1 倍、d3 = 1/3 倍、d10 = 1/10 倍、d30 = 1/30 倍。検出塔の側の学習率 1e-4 に掛ける）。",
          "差は同じ水準と seed と読みの空の腕との差（空の行は —）。group の AP は選んだ epoch の val の予測から（学習前が選ばれたら学習前の予測 = 塔単独）。",
          "4 epoch の読みは学習前と epoch 0〜3 から選ぶ。8 epoch の読みは学習前と epoch 0〜7 から選ぶ（修正 10。どの水準も引き金に当たったので 8 epoch の読みを使う）。", "",
          "| 水準 | 腕 | seed | epoch 数 | 学習前 | 選んだ epoch | val | 学習前との差 | 空との差 | signature AP | 学習前との差 | 空との差 | 陰性対照 AP | 学習前との差 | 空との差 | 引き金 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        e = next((x for x in rows if x["key"] == r["empty_ref"] and x["epochs_read"] == r["epochs_read"]), None) if r["empty_ref"] else None
        cells = []
        for k in ("AP", "target_AP", "control_AP"):
            c, i = r["chosen"][k], r["init_metrics"][k]
            cells += [f"{c:.4f}", f"{c - i:+.4f}", "—" if r["arm"] == "empty" or e is None else f"{c - e['chosen'][k]:+.4f}"]
        trig = "（8 epoch の読み）" if r["epochs_read"] == 8 else ("当たる" if r["trigger"] else "—")
        md.append(f"| {r['level']} | {r['arm']} | {r['seed']} | {r['epochs_read']} | {r['init_metrics']['AP']:.4f} | "
                  f"{'学習前' if r['chosen_epoch'] == -1 else r['chosen_epoch']} | " + " | ".join(cells) + f" | {trig} |")
    md += ["", "epoch ごとの val（学習前、epoch 0、1、…）:", ""]
    for r in rows:
        md.append(f"- {r['run']}@{r['level_mult']}_e{r['epochs_run']}@{r['epochs_read']}ep: " + "、".join(f"{x:.4f}" for x in r["per_epoch"]))
    if states:
        md += ["", "完了していない run（表に入れない）: " + "、".join(f"{k}（{v}）" for k, v in states.items())]
    out = {"task_id": D.TASK_ID, "written_at": W.now(), "git_head": D.git_head(), "rows": rows, "not_complete": states,
           "all_chosen_AP_match_recorded": all(r["chosen_AP_matches_recorded"] for r in rows),
           "all_init_AP_match_recorded": all(r["init_AP_matches_recorded"] for r in rows), "pair_format": f"{PAIR}:{PAIR_DEST}/w2_table.md"}
    D.write_json(W.DEST / "w2_table.json", out)
    (W.DEST / "w2_table.md").write_text("\n".join(md) + "\n")
    print(f"rows {len(rows)}、完了していない {len(states)}、選んだ epoch と学習前の AP が記録と一致 "
          f"{out['all_chosen_AP_match_recorded']} {out['all_init_AP_match_recorded']}")


def order_rows(scores, ancestor) -> dict:
    """対の order_check.check と同じ条件。i: 選定の記録の commit が採点の始まりより前で、採点の時の HEAD の祖先。
    j: 空でない腕（予測・入れ替え・正解）は w の記録の commit も同じ条件。一つの run に採点は一つ。"""
    import datetime as dt
    t = dt.datetime.fromisoformat
    rows = []
    for s in scores:
        sel = s.get("selection") or {}
        r = {"name": s["name"], "started_at": s.get("started_at"), "selection_commit": sel.get("commit"),
             "selection_commit_time": sel.get("commit_time")}
        r["i_ok"] = bool(sel.get("commit") and sel.get("pushed") and s.get("started_at") and t(sel["commit_time"]) < t(s["started_at"])
                         and ancestor(sel["commit"], s["head"]))
        if "_empty_" not in s["name"]:
            w = s.get("w_record") or {}
            r.update(w_commit=w.get("commit"), w_commit_time=w.get("commit_time"))
            r["j_ok"] = bool(w.get("commit") and w.get("pushed") and t(w["commit_time"]) < t(s["started_at"]) and ancestor(w["commit"], s["head"]))
        rows.append(r)
    names = [s["name"] for s in scores]
    once = len(names) == len(set(names))
    return {"rows": rows, "each_once": once, "i_ok": once and all(r["i_ok"] for r in rows), "j_ok": all(r.get("j_ok", True) for r in rows),
            "n_scores": len(rows), "first_test_scored_at": min((r["started_at"] for r in rows if r["started_at"]), default=None)}


def cmd_order(_):
    def anc(c, h):
        return subprocess.run(["git", "merge-base", "--is-ancestor", c, h], cwd=D.ROOT).returncode == 0
    scores = [D.read_json(p) for p in sorted(SCORES.glob("*.json"))]
    out = order_rows(scores, anc)
    sel = D.read_json(SEL)
    want = sorted(f"{r['run']}.json.gz" for r in sel["runs"].values() if (SCORES / f"{r['run']}.json").exists())
    have = sorted(p.name for r in sel["runs"].values() for p in (D.Path(r["store"]) / "test_preds").glob(f"{r['run']}.json.gz"))
    out["test_preds_match_scores"] = want == have and len(want) == len(scores)
    gtt = W.DEST / "signals_gt_test.json"
    if gtt.exists():
        g = D.read_json(gtt)
        import datetime as dt
        wa = dt.datetime.strptime(g["written_at"], "%Y-%m-%d %H:%M:%S JST").replace(tzinfo=dt.timezone(dt.timedelta(hours=9)))
        out["gt_test_signal_after_selection_push"] = bool(g["selection_record"]["pushed"]
                                                          and dt.datetime.fromisoformat(g["selection_record"]["commit_time"]) < wa)
    # 陽性対照: 順序を逆にした作り物では落ちる
    def rec(name, start, sel_time, w_time=None):
        x = {"name": name, "started_at": start, "head": "H", "selection": {"commit": "S", "pushed": True, "commit_time": sel_time}}
        if w_time:
            x["w_record"] = {"commit": "W", "pushed": True, "commit_time": w_time}
        return x
    yes = lambda c, h: True  # noqa: E731
    good = [rec("dia_P1W2_empty_seed42", "2026-12-12T10:00:00+09:00", "2026-12-12T09:50:00+09:00"),
            rec("dia_P1W2_gt_seed42", "2026-12-12T11:00:00+09:00", "2026-12-12T09:50:00+09:00", "2026-12-12T10:50:00+09:00")]
    ctl = {"good": order_rows(good, yes),
           "selection_after_test": order_rows([rec("dia_P1W2_empty_seed42", "2026-12-12T10:00:00+09:00", "2026-12-12T10:30:00+09:00")], yes),
           "w_after_gt": order_rows([good[0], rec("dia_P1W2_gt_seed42", "2026-12-12T11:00:00+09:00", "2026-12-12T09:50:00+09:00",
                                                  "2026-12-12T11:30:00+09:00")], yes),
           "gt_without_w": order_rows([good[0], rec("dia_P1W2_gt_seed42", "2026-12-12T11:00:00+09:00", "2026-12-12T09:50:00+09:00")], yes),
           "scored_twice": order_rows([good[0], good[0]], yes), "not_ancestor": order_rows(good, lambda c, h: False)}
    out["controls"] = {k: {"i_ok": v["i_ok"], "j_ok": v["j_ok"]} for k, v in ctl.items()}
    out["controls_pass"] = (ctl["good"]["i_ok"] and ctl["good"]["j_ok"] and not ctl["selection_after_test"]["i_ok"]
                            and not ctl["w_after_gt"]["j_ok"] and not ctl["gt_without_w"]["j_ok"] and not ctl["scored_twice"]["i_ok"]
                            and not ctl["not_ancestor"]["i_ok"] and not ctl["not_ancestor"]["j_ok"])
    D.write_json(W.DEST / "order_check.json", out)
    print({k: out[k] for k in ("n_scores", "each_once", "i_ok", "j_ok", "test_preds_match_scores", "first_test_scored_at", "controls_pass")},
          out.get("gt_test_signal_after_selection_push"))


def pushed(path) -> dict:
    return tw().committed_and_pushed(path)


def cmd_gt_test(_):
    p = pushed(SEL)
    if not (p["in_head"] and p["same_content"] and p["pushed"]):
        raise SystemExit(f"[w2test] 選定の記録が commit・push されていない: {p}")
    if GT_TEST.exists():
        raise SystemExit(f"[w2test] 既に在る: {GT_TEST}")
    with np.load(W.SIG_DIR / "seed42" / "pred_test.npz") as z:
        fids = [str(v) for v in z["frame_ids"]]
    lab = {f: int(v) for _, fr, labs in D.sequences(D.fold()["test"], allow_test=D.TEST_KEY) for f, v in zip(fr, labs)}
    assert set(lab) == set(fids), len(set(lab) ^ set(fids))
    m98, p8 = D.map98(), D.phase8()
    x = np.zeros((len(fids), len(p8)), np.float32)
    for i, f in enumerate(fids):
        if m98[lab[f]] != D.IGNORE:
            x[i, m98[lab[f]]] = 1.0
    np.savez(GT_TEST, frame_ids=np.array(fids), x=x)
    with np.load(GT_TEST) as z:
        xr, fr = z["x"], [str(v) for v in z["frame_ids"]]
    bad = xr.copy()
    i = int(np.flatnonzero(bad.sum(1) == 1)[0])
    bad[i] = np.roll(bad[i], 1)
    rec = {"task_id": D.TASK_ID, "written_at": W.now(), "git_head": D.git_head(), "file": str(GT_TEST), "sha256": sha(GT_TEST),
           "frames": len(fids), "dim": int(xr.shape[1]), "zero_rows_disinfection": int((xr.sum(1) == 0).sum()),
           "frame_order": "W1 の予測の信号（$O/p1/signals/seed42/pred_test.npz）の frame_ids の順",
           "matches_phase_gt": W.matches_gt(xr, fr, lab) and fr == fids, "one_frame_changed_copy_matches": W.matches_gt(bad, fr, lab),
           "selection_record": p}
    rec["ok"] = rec["matches_phase_gt"] and not rec["one_frame_changed_copy_matches"]
    D.write_json(W.DEST / "signals_gt_test.json", rec)
    print(json.dumps({k: v for k, v in rec.items() if k != "selection_record"}, ensure_ascii=False))


def cmd_score(a):
    sel = D.read_json(SEL)
    p = pushed(SEL)
    if not (p["in_head"] and p["same_content"] and p["pushed"]):
        raise SystemExit(f"[w2test] 選定の記録が commit・push されていない: {p}")
    arms = a.arms.split(",")
    info0 = {"selection": p}
    if any(x != "empty" for x in arms):
        wp = pushed(WREC)
        if not (wp["in_head"] and wp["same_content"] and wp["pushed"]):
            raise SystemExit(f"[w2test] w の記録が commit・push されていない（予測・入れ替え・正解の腕の前に要る）: {wp}")
        info0["w_record"] = wp
    if "gt" in arms and not D.read_json(W.DEST / "signals_gt_test.json")["ok"]:
        raise SystemExit("[w2test] 正解の腕の test の信号の確かめが通っていない")
    SCORES.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(a.gpu), "PATH": f"{D.ROOT}/.venv-relation-detr/bin:" + os.environ["PATH"],
           "VIRTUAL_ENV": f"{D.ROOT}/.venv-relation-detr", "DIA_DEST": str(W.DEST), "DIA_STORE": str(W.STORE)}
    seeds = {int(x) for x in a.seeds.split(",")}
    for arm in arms:
        for rec in [v for v in sel["runs"].values() if v["arm"] == arm and v["seed"] in seeds]:
            name, out = rec["run"], SCORES / f"{rec['run']}.json"
            if out.exists() or (D.Path(rec["store"]) / "test_preds" / f"{name}.json.gz").exists():
                print(f"[w2test] {name} は採点済み（run ごとに一度）。飛ばす", flush=True)
                continue
            info = {**info0, "level": rec["level"]}
            cmd = [PY_RD, str(D.ANALYSIS / "tools/p1_w2_score1.py"), "--name", name, "--store", rec["store"], "--selection", str(SEL),
                   "--sig-dir", str(W.SIG_DIR), "--gt-dir", str(W.GT_DIR), "--out", str(out), "--info", json.dumps(info, ensure_ascii=False)]
            print("$", name, rec["level"], "epoch", rec["epoch"], flush=True)
            subprocess.run(cmd, env=env, check=True)


def cmd_w(a):
    if any("_empty_" not in f.name for f in SCORES.glob("*.json")):
        raise SystemExit("[w2test] 予測・入れ替え・正解の腕の test が既に在る。w は書かない（その値より前に固定する）")
    sel = D.read_json(SEL)
    vals, src = {}, {}
    for rec in [v for v in sel["runs"].values() if v["arm"] == "empty"]:
        f = SCORES / f"{rec['run']}.json"
        vals[str(rec["seed"])] = D.read_json(f)["metrics"]["AP"]
        src[str(rec["seed"])] = {"file": str(f.relative_to(D.ROOT)), "sha256": sha(f)}
    if a.seed123_from == "andrew":
        head = subprocess.run(["git", "rev-parse", PAIR], cwd=D.ROOT, check=True, capture_output=True, text=True).stdout.strip()
        name = "dia_P1_empty_seed123_ep8_w2_dlrd10"
        rel = f"{PAIR_DEST}/scores/test/{name}.json"
        body = subprocess.run(["git", "--no-pager", "show", f"{head}:{rel}"], cwd=D.ROOT, capture_output=True, text=True)
        if body.returncode != 0:
            raise SystemExit(f"[w2test] andrew の seed 123 の空の腕の test の記録がまだ無い: {PAIR} {rel}")
        vals["123"] = json.loads(body.stdout)["metrics"]["AP"]
        src["123"] = {"branch": PAIR, "commit": head, "file": rel}
    assert set(vals) == {"42", "123", "456"}, vals
    v = np.array([vals[s] for s in ("42", "123", "456")])
    rec = {"task_id": D.TASK_ID, "written_at": W.now(), "git_head": D.git_head(), "type": "P1", "trainable": "W2", "w_from_arm": "empty",
           "rule": "w = sqrt(標本分散 ddof=1)。空の腕の三つの seed の test の overall mAP（修正 4 の D）。予測・入れ替え・正解の腕の test より前に固定する",
           "test": {"values_by_seed": vals, "mean": float(v.mean()), "w": float(math.sqrt(v.var(ddof=1)))}, "sources": src,
           "plain_test": D.read_json(PLAIN_TEST)["metrics"]["AP"]}
    D.write_json(WREC, rec)
    print(json.dumps(rec["test"], ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("copy")
    c.add_argument("--commit", required=True)
    sub.add_parser("select")
    sub.add_parser("gt-test")
    s = sub.add_parser("score")
    s.add_argument("--gpu", type=int, required=True, choices=(0, 1))
    s.add_argument("--arms", required=True)
    s.add_argument("--seeds", default="42,456")
    sub.add_parser("table")
    sub.add_parser("order")
    sp = sub.add_parser("scorepath")
    sp.add_argument("--gpu", type=int, required=True, choices=(0, 1))
    sp.add_argument("--arms", required=True)
    w = sub.add_parser("w")
    w.add_argument("--seed123-from", choices=("andrew",), required=True)
    a = ap.parse_args()
    {"copy": cmd_copy, "select": cmd_select, "scorepath": cmd_scorepath, "table": cmd_table, "order": cmd_order, "gt-test": cmd_gt_test, "score": cmd_score, "w": cmd_w}[a.cmd](a)


if __name__ == "__main__":
    main()
