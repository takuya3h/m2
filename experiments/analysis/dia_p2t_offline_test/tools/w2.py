"""P1 の W2 の確かめと表（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、契約の修正 4 の D・E）。本体の .venv で動かす。

    w2.py check [--waves 7,8]   run ごとの確かめ（修正 4 の E）を w2_checks.json に書く
        - 検出塔の側の学習率: args.txt の水準と値、config.yaml の lr が計画の値（common.DET_LR_VALUE）と一致し、film_lr は既定（5e-4）
        - 学ぶ重みの集合: 学習前の保存（ckpt/epoch-1.pth。train_t1b の trainable_state）の鍵が W2 の定義（w2_iface_controls.json）を
          全て含み、定義の外は interface の buffer（phase で始まる）だけ
        - 定義の外の重みの hash（train_t1b.frozen_digest）が学習の前後で一致し、全ての run で同じ
        - 学習前の val の予測（val_*_ep-1.json.gz）が検出塔単独の val の予測（plain_val_preds.json.gz）と一致（score・bbox・クラスの差が零）、
          学習前の val の overall mAP が塔単独の値と一致
        陽性対照: 計画の値を 3 倍にした作り物の学習率は一致しない。定義の外の重みを一つ足した鍵の集合は一致しない。
                  epoch 0 の予測を塔単独と比べると一致しない
    w2.py table [--waves 7]     腕と水準ごとの val の表（修正 4 の D）を w2_table.json と w2_table.md に書く。
        学習前、選んだ epoch（select_epoch.choose。学習前を含む、同点は早い方）、その val の overall mAP、学習前との差、
        同じ水準と seed の空の腕との差、signature class（標的群）の AP と陰性対照群の AP（選んだ epoch の val の予測から。学習前は塔単独）、
        修正 1 の引き金。test は読まない
    w2.py level                 水準の選定（修正 4 の C）を w2_level.json に書く。bengio の seed 42 の 8 epoch の run を読むだけで
        読み（ssh は known_hosts を変えない設定。known_hosts の要約値を前後で確かめる）、終わった run（exit_code 0）の
        t1b_result.json の候補から run ごとの最良（select_epoch.choose）を取り、腕ごとに最良の水準を採る（小数第四位で同点なら
        1 倍に近い方）。端（x1 か d10）が採られた腕は、外側（x3 か d30）が終わってから四つの水準で選び直して確定する（一度だけ）。
        終わっていない run は train.log の値を参考に並べるだけで、選定に使わない

経路は common.py と同じ環境変数（DIA_STORE、DIA_DEST）で差し替える（対の契約の bengio も同じ様式で置ける）。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import metrics as MT  # noqa: E402
import select_epoch as SE  # noqa: E402

FILM_LR_DEFAULT = 5e-4


def w2_rows(waves: list[int] | None) -> list[dict]:
    plan = C.read_json(C.DEST / "plan.json")
    return [r for r in plan["runs"] if r.get("trainable") == "w2" and r.get("role") != "companion"
            and (waves is None or r["wave"] in waves)]


def top_level(cfg_text: str, key: str) -> str | None:
    m = re.search(rf"^{key}:\s*(.+)$", cfg_text, re.M)
    return m.group(1).strip() if m else None


def tag(res: dict) -> str:
    return "ctrl" if res.get("zero_ctx") else "inj"


def lr_ok(cfg_lr: str | None, cfg_film: str | None, level: str) -> bool:
    return (cfg_lr is not None and float(cfg_lr) == float(C.DET_LR_VALUE[level])
            and cfg_film is not None and float(cfg_film) == FILM_LR_DEFAULT)


def keys_ok(keys: set[str], definition: set[str]) -> bool:
    return definition <= keys and all(k.startswith("phase") for k in keys - definition)


def check(waves: list[int] | None) -> dict:
    import torch
    from stage2pilot import det_metrics as M
    definition = set(C.read_json(C.DEST / "w2_iface_controls.json")["definition"])
    plain_preds = M.load_results(C.STORE / "plain/plain_val_preds.json.gz")
    plain_ap = C.read_json(C.DEST / "scores/val/plain.json")["metrics"]["AP"]
    out, digests, ctl = {}, set(), {}
    for r in w2_rows(waves):
        d = C.STORE / "runs" / r["run"]
        if not (d / "work/t1b_result.json").exists():
            out[r["run"]] = {"done": False}
            continue
        res = C.read_json(d / "work/t1b_result.json")
        args = dict(x.split("=", 1) for x in (d / "args.txt").read_text().split() if "=" in x)
        cfg = (d / "work/config.yaml").read_text()
        cfg_lr, cfg_film = top_level(cfg, "lr"), top_level(cfg, "film_lr")
        keys = set(torch.load(d / "ckpt/epoch-1.pth", map_location="cpu")["model"])
        init = M.load_results(d / "work/predictions" / f"val_{tag(res)}_ep-1.json.gz")
        diff = M.max_output_diff(init, plain_preds)
        init_map = next(e["mAP"] for e in res["per_epoch_eval"] if e["epoch"] == -1)
        rec = {"done": True, "det_lr": r["det_lr"], "plan_value": C.DET_LR_VALUE[r["det_lr"]],
               "args_trainable": args.get("trainable"), "args_det_lr": args.get("det_lr"), "args_det_lr_value": args.get("det_lr_value"),
               "config_lr": cfg_lr, "config_film_lr": cfg_film, "config_trainable": top_level(cfg, "trainable"),
               "lr_ok": (lr_ok(cfg_lr, cfg_film, r["det_lr"]) and args.get("det_lr") == r["det_lr"]
                         and args.get("det_lr_value") == (C.DET_LR_VALUE[r["det_lr"]] if r["det_lr"] != "x1" else "default")),
               "trainable_ok": top_level(cfg, "trainable") == "w2" and args.get("trainable") == "w2" and keys_ok(keys, definition),
               "n_keys": len(keys), "keys_outside_definition": sorted(keys - definition),
               "frozen_unchanged": res["frozen_digest_before"] == res["frozen_digest_after"], "frozen_digest": res["frozen_digest_after"],
               "init_vs_plain": diff, "init_mAP": init_map, "plain_AP": plain_ap,
               "init_equal_plain": (diff.get("comparable", False) and diff["max_abs_score_diff"] == 0.0
                                    and diff["max_abs_bbox_diff_px"] == 0.0 and diff["label_mismatch"] == 0 and init_map == plain_ap)}
        rec["ok"] = rec["lr_ok"] and rec["trainable_ok"] and rec["frozen_unchanged"] and rec["init_equal_plain"]
        digests.add(res["frozen_digest_before"])
        out[r["run"]] = rec
        if not ctl:
            ep0 = M.load_results(d / "work/predictions" / f"val_{tag(res)}_ep0.json.gz")
            d0 = M.max_output_diff(ep0, plain_preds)
            outside = "transformer.decoder.layers.0.cross_attn.sampling_offsets.weight"
            fake = repr(float(C.DET_LR_VALUE[r["det_lr"]]) * 3)
            ctl = {"run": r["run"], "fake_config_lr": fake, "fake_lr_ok": lr_ok(fake, cfg_film, r["det_lr"]),
                   "keys_plus_outside": outside, "keys_plus_outside_ok": keys_ok(keys | {outside}, definition),
                   "ep0_vs_plain": d0,
                   "ep0_equal_plain": d0.get("comparable", False) and d0["max_abs_score_diff"] == 0.0 and d0["label_mismatch"] == 0}
    done = [v for v in out.values() if v["done"]]
    summary = {"n_runs": len(out), "n_done": len(done), "all_ok": bool(done) and all(v["ok"] for v in done),
               "frozen_digest_same_across_runs": len(digests) <= 1,
               "controls_fail_as_expected": bool(ctl) and not ctl["fake_lr_ok"] and not ctl["keys_plus_outside_ok"] and not ctl["ep0_equal_plain"]}
    summary["pass"] = summary["all_ok"] and summary["frozen_digest_same_across_runs"] and summary["controls_fail_as_expected"]
    rec = {"task_id": C.TASK_ID, "waves": waves, "summary": summary, "controls": ctl, "runs": out}
    C.write_json(C.DEST / "w2_checks.json", rec)
    return rec


def group_aps(preds_path) -> dict:
    m = MT.full("val", MT.load_results(preds_path))
    return {"AP": m["AP"], "target_AP": m["target_AP"], "control_AP": m["control_AP"]}


LOGVAL = re.compile(r"\[t1b\]\[ep(\d+)\] val mAP=([\d.]+)")
LOGINIT = re.compile(r"\[t1b\] warm-start init mAP=([\d.]+)")


def _ap(path: str) -> float:
    return MT.full("val", MT.load_results(path))["AP"]


def per_epoch(d: Path) -> tuple[list[dict], str, str]:
    """epoch ごとの val の overall mAP（学習前を含む）、予測の記録の名前の印、出所。
    終わった run は t1b_result.json から。学習の途中の run は、epoch ごとの val の予測の記録から計算する
    （終わった run で t1b_result.json の値と完全に一致することを確かめた。2026-12-10）。train.log の小数第四位の値と照合して書く。"""
    if (d / "work/t1b_result.json").exists():
        res = C.read_json(d / "work/t1b_result.json")
        return [{"epoch": e["epoch"], "mAP": e["mAP"]} for e in res["per_epoch_eval"]], tag(res), "t1b_result.json"
    from concurrent.futures import ProcessPoolExecutor
    pdir = d / "work/predictions"
    tg = "ctrl" if (pdir / "val_ctrl_ep-1.json.gz").exists() else "inj"
    eps = []
    while (pdir / f"val_{tg}_ep{len(eps) - 1}.json.gz").exists():
        eps.append(len(eps) - 1)
    with ProcessPoolExecutor(max_workers=max(1, min(8, len(eps)))) as ex:
        aps = list(ex.map(_ap, [str(pdir / f"val_{tg}_ep{e}.json.gz") for e in eps]))
    txt = (d / "train.log").read_text(errors="replace")
    logv = {int(e): float(v) for e, v in LOGVAL.findall(txt)}
    m = LOGINIT.search(txt)
    if m:
        logv[-1] = float(m[1])
    cand = []
    for e, ap in zip(eps, aps):
        c = {"epoch": e, "mAP": ap}
        if e in logv:
            c.update(log_4dp=logv[e], log_match=round(ap, 4) == logv[e])
        cand.append(c)
    return cand, tg, "val の予測の記録から計算（学習の途中）"


def table(waves: list[int] | None) -> dict:
    """読み: 4 epoch の run は 4 epoch。8 epoch の run（利用者の決定 2026-12-10、最初から 8 epoch）は、epoch 3 までの候補で
    4 epoch の値を、全部の候補で 8 epoch の値を読む。読みの候補が揃っていない run は載せない。引き金は 4 epoch の読みだけで見る。"""
    plain = C.read_json(C.DEST / "scores/val/plain.json")["metrics"]
    base = {"AP": plain["AP"], "target_AP": plain["target_AP"], "control_AP": plain["control_AP"]}
    rows = {}
    for r in w2_rows(waves):
        d = C.STORE / "runs" / r["run"]
        if not (d / "work/predictions").exists():
            continue
        allc, tg, src = per_epoch(d)
        done = (d / "work/t1b_result.json").exists()
        for reading in sorted({4, r["epochs"]}):
            cand = [c for c in allc if c["epoch"] <= reading - 1]
            if not cand or cand[-1]["epoch"] != reading - 1 or (reading == r["epochs"] and not done):
                continue
            sel = SE.choose([{"epoch": c["epoch"], "mAP": c["mAP"]} for c in cand])
            e = sel["epoch"]
            g = dict(base) if e == -1 else group_aps(d / "work/predictions" / f"val_{tg}_ep{e}.json.gz")
            init = next(c["mAP"] for c in cand if c["epoch"] == -1)
            key = r["run"] if reading == r["epochs"] == 4 else f"{r['run']}@{reading}ep"
            rows[key] = {"run": r["run"], "arm": r["arm"], "det_lr": r["det_lr"], "seed": r["seed"], "epochs": reading,
                         "run_epochs": r["epochs"], "source": src, "candidates": cand,
                         "init": init, "epoch": e, "val": sel["mAP"], "d_init": sel["mAP"] - init,
                         "trigger": SE.trigger(sel) if reading == 4 else None,
                         "target_AP": g["target_AP"], "control_AP": g["control_AP"], "AP_from_preds": g["AP"],
                         "d_target_init": g["target_AP"] - base["target_AP"], "d_control_init": g["control_AP"] - base["control_AP"]}
    for v in rows.values():
        emp = next((w for w in rows.values() if w["arm"] == "empty" and w["det_lr"] == v["det_lr"] and w["seed"] == v["seed"]
                    and w["epochs"] == v["epochs"]), None)
        v["d_empty"] = None if emp is None or v["arm"] == "empty" else v["val"] - emp["val"]
        v["d_target_empty"] = None if emp is None or v["arm"] == "empty" else v["target_AP"] - emp["target_AP"]
        v["d_control_empty"] = None if emp is None or v["arm"] == "empty" else v["control_AP"] - emp["control_AP"]
    levels = sorted({v["det_lr"] for v in rows.values()}, key=lambda x: C.DET_LR_MULT[x], reverse=True)
    trig = {lv: sorted(n for n, v in rows.items() if v["det_lr"] == lv and v["trigger"]) for lv in levels}
    bad_log = sorted(n for n, v in rows.items() for c in v["candidates"] if c.get("log_match") is False)
    out = {"task_id": C.TASK_ID, "waves": waves, "plain_val": base,
           "rule": "選んだ epoch は val の overall mAP が最良（学習前を含む、小数第四位までの丸めで同点は早い方）。差は丸める前の値で取る",
           "triggered_by_level": trig, "log_mismatch": bad_log, "runs": rows}
    C.write_json(C.DEST / "w2_table.json", out)
    (C.DEST / "w2_table.md").write_text(markdown(out, levels))
    return out


def f4(x) -> str:
    return "—" if x is None else f"{x:.4f}"


def s4(x) -> str:
    return "—" if x is None else f"{x:+.4f}"


def markdown(out: dict, levels: list[str]) -> str:
    order = {a: i for i, a in enumerate(C.W2_ARMS)}
    b = out["plain_val"]
    lines = [f"# P1 の W2 の val（契約の修正 4、{C.TASK_ID}）", "",
             f"塔単独の val: overall mAP {b['AP']:.4f}、signature class の AP {b['target_AP']:.4f}、陰性対照群の AP {b['control_AP']:.4f}。",
             "差は同じ水準と seed の空の腕との差（空の行は —）。group の AP は選んだ epoch の val の予測から（学習前が選ばれたら塔単独）。", "",
             "| 水準 | 腕 | seed | epoch 数 | 学習前 | 選んだ epoch | val | 学習前との差 | 空との差 | signature AP | 学習前との差 | 空との差 "
             "| 陰性対照 AP | 学習前との差 | 空との差 | 引き金 |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    rows = sorted(out["runs"].values(), key=lambda v: (levels.index(v["det_lr"]), v["seed"], order[v["arm"]]))
    for v in rows:
        lines.append(f"| {v['det_lr']} | {v['arm']} | {v['seed']} | {v['epochs']} | {f4(v['init'])} | {'学習前' if v['epoch'] == -1 else v['epoch']} "
                     f"| {f4(v['val'])} | {s4(v['d_init'])} | {s4(v['d_empty'])} | {f4(v['target_AP'])} | {s4(v['d_target_init'])} "
                     f"| {s4(v['d_target_empty'])} | {f4(v['control_AP'])} | {s4(v['d_control_init'])} | {s4(v['d_control_empty'])} "
                     f"| {'当たる' if v['trigger'] else ('—' if v['trigger'] is False else '（8 epoch の読み）')} |")
    lines += ["", "epoch ごとの val（学習前、epoch 0、1、…）:", ""]
    for n, v in sorted(out["runs"].items(), key=lambda kv: (levels.index(kv[1]["det_lr"]), order[kv[1]["arm"]])):
        lines.append(f"- {n}: " + "、".join(f"{c['mAP']:.4f}" for c in sorted(v["candidates"], key=lambda c: c["epoch"])))
    lines += ["", "水準ごとの修正 1 の引き金に当たった run: " + "、".join(f"{lv} {len(t)} 本" for lv, t in out["triggered_by_level"].items()), ""]
    return "\n".join(lines)


BENGIO_HOST = "bengio"
BENGIO_W2 = "/home/ubuntu/slocal2/stage2pilot_store/dia_t2p_offline_test/p1_w2"  # bengio の p1_w2.py の STORE
BENGIO_TAG = {"x1": "1", "d3": "0.333", "d10": "0.1", "x3": "3", "d30": "0.0333"}  # bengio の p1_w2.py の LEVELS と OUTER
KNOWN_HOSTS_MD5 = "ce3bd548745c"  # ~/.ssh/known_hosts の md5 の頭（契約の SPEC。読む前後で変わらないこと）
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no", "-o", "ConnectTimeout=15"]
REMOTE = r"""
import json, os, re, sys
base, out = sys.argv[1], {}
for key in sys.argv[2:]:
    arm, tag = key.split(":")
    d = f"{base}/l{tag}_e8/runs/dia_P1W2_{arm}_seed42"
    r = {"dir": d, "exists": os.path.isdir(d)}
    if r["exists"]:
        p = f"{d}/exit_code.txt"
        r["exit_code"] = open(p).read().strip() if os.path.exists(p) else None
        p = f"{d}/work/t1b_result.json"
        if os.path.exists(p):
            res = json.load(open(p))
            r["result"] = {"epochs": res["epochs"], "seed": res["seed"], "lr": res["lr"], "film_lr": res["film_lr"],
                           "per_epoch_eval": [{"epoch": e["epoch"], "mAP": e["mAP"]} for e in res["per_epoch_eval"]]}
        p = f"{d}/train.log"
        if os.path.exists(p):
            t = open(p, errors="replace").read()
            m = re.search(r"init mAP=([\d.]+)", t)
            r["log_4dp"] = ([float(m[1])] if m else []) + [float(v) for v in re.findall(r"\[t1b\]\[ep\d+\] val mAP=([\d.]+)", t)]
    out[key] = r
print(json.dumps(out))
"""


def known_hosts_md5() -> str:
    import hashlib
    return hashlib.md5((Path.home() / ".ssh/known_hosts").read_bytes()).hexdigest()


def near_one(levels: list[str]) -> tuple[str, bool]:
    """1 倍に最も近い水準と、近さが同じ水準が二つ以上あるか（x3 と d3 は近さが同じ。当たれば利用者に諮る）。"""
    import math
    dist = {lv: abs(math.log(C.DET_LR_MULT[lv])) for lv in levels}
    best = min(dist.values())
    near = [lv for lv in levels if math.isclose(dist[lv], best)]
    return near[0], len(near) > 1


def choose_level(best4: dict[str, float]) -> tuple[str, bool]:
    top = max(best4.values())
    return near_one([lv for lv, v in best4.items() if v == top])


def level_controls() -> dict:
    """水準の選び方の作り物（期待と違えば pass が False）。"""
    cases = {"outer_edge_wins": ({"x1": 0.7273, "d3": 0.7273, "d10": 0.7281}, "d10", False),
             "all_tie_goes_to_x1": ({"x1": 0.7273, "d3": 0.7273, "d10": 0.7273}, "x1", False),
             "middle_wins": ({"x1": 0.7290, "d3": 0.7301, "d10": 0.7288}, "d3", False),
             "tie_d3_d10_goes_to_d3": ({"x1": 0.7200, "d3": 0.7301, "d10": 0.7301}, "d3", False),
             "tie_x3_d3_is_ambiguous": ({"x1": 0.7200, "d3": 0.7301, "d10": 0.7100, "x3": 0.7301}, "d3", True)}
    out = {}
    for n, (vals, exp, amb) in cases.items():
        got, a = choose_level(vals)
        out[n] = {"values": vals, "expected": exp, "expected_ambiguous": amb, "chosen": got, "ambiguous": a,
                  "ok": got == exp and a == amb}
    out["pass"] = all(v["ok"] for v in out.values())
    return out


def level() -> dict:
    import datetime as dt
    import json
    import math
    import subprocess
    before = known_hosts_md5()
    if not before.startswith(KNOWN_HOSTS_MD5):
        raise SystemExit(f"[w2 level] known_hosts の要約値が違う（{before[:12]}）。読まない")
    keys = [f"{arm}:{BENGIO_TAG[lv]}" for arm in C.W2_ARMS for lv in BENGIO_TAG]
    r = subprocess.run([*SSH, BENGIO_HOST, "python3", "-", BENGIO_W2, *keys], input=REMOTE, capture_output=True, text=True,
                       timeout=120, check=True)
    raw = json.loads(r.stdout)
    after = known_hosts_md5()
    if after != before:
        raise SystemExit(f"[w2 level] 読む間に known_hosts が変わった（{before[:12]} → {after[:12]}）")
    arms = {}
    for arm in C.W2_ARMS:
        levels = {}
        for lv, tag in BENGIO_TAG.items():
            x = raw[f"{arm}:{tag}"]
            rec = {"dir": x["dir"], "exists": x["exists"], "exit_code": x.get("exit_code"), "log_4dp": x.get("log_4dp")}
            res = x.get("result")
            rec["finished"] = bool(res) and x.get("exit_code") == "0"
            if rec["finished"]:
                assert res["seed"] == 42 and res["epochs"] == 8 and math.isclose(float(res["lr"]), float(C.DET_LR_VALUE[lv]), rel_tol=1e-9), (arm, lv, res["lr"])  # ホストで表記が違いうる（x3 は 0.0003 と 0.00030000000000000003）
                sel = SE.choose(res["per_epoch_eval"])
                rec.update(lr=res["lr"], film_lr=res["film_lr"], epochs=res["epochs"], candidates=sel["candidates"],
                           chosen_epoch=sel["epoch"], best=sel["mAP"], best_4dp=sel["mAP_rounded"])
            levels[lv] = rec
        a = {"levels": levels, "epochs": 8, "final": False}
        main = list(C.DET_LR_MAIN)
        if all(levels[lv]["finished"] for lv in main):
            c0, amb0 = choose_level({lv: levels[lv]["best_4dp"] for lv in main})
            a.update(main_choice=c0, main_choice_ambiguous=amb0, edge=c0 in C.DET_LR_OUTER)
            if amb0:
                a["status"] = "1 倍からの近さが同じ水準が同点（利用者に諮る）"
            elif c0 not in C.DET_LR_OUTER:
                a.update(chosen_level=c0, final=True, status="確定（端でない）")
            else:
                outer = C.DET_LR_OUTER[c0]
                a["outer"] = outer
                if levels[outer]["finished"]:
                    c1, amb1 = choose_level({lv: levels[lv]["best_4dp"] for lv in [*main, outer]})
                    a.update(choice_with_outer=c1, choice_with_outer_ambiguous=amb1)
                    if amb1:
                        a["status"] = "外側を足した四つの水準で、1 倍からの近さが同じ水準が同点（利用者に諮る）"
                    else:
                        a.update(chosen_level=c1, final=True, status="確定（外側を足して選び直した。足すのは一度だけ）")
                else:
                    a["status"] = f"端（{c0}）が採られた。外側の {outer} の seed 42（bengio）が終わるまで確定しない"
        else:
            a["status"] = "seed 42 の三つの水準が終わっていない: " + "、".join(lv for lv in main if not levels[lv]["finished"])
        arms[arm] = a
    out = {"task_id": C.TASK_ID, "written_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"),
           "rule": "契約の修正 4 の C。腕ごとに seed 42 の三つの水準（x1・d3・d10）のうち値が最も高い水準を採る。値は run ごとの "
                   "select_epoch.choose の最良（学習前を含む、小数第四位の丸めで同点は早い候補）を小数第四位で比べ、同点は 1 倍に近い方。"
                   "端（x1 か d10）が採られた腕は、外側（x3 か d30）を seed 42 で一度だけ足し、四つの水準で選び直す。"
                   "終わった run（exit_code 0）の t1b_result.json だけを使い、train.log の値は参考",
           "source": {"host": BENGIO_HOST, "base": BENGIO_W2, "known_hosts_md5_before": before[:12], "known_hosts_md5_after": after[:12],
                      "ssh_options": SSH[1:]},
           "controls": level_controls(), "arms": arms}
    C.write_json(C.DEST / "w2_level.json", out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("check", "table", "level"))
    ap.add_argument("--waves", default=None)
    a = ap.parse_args()
    waves = sorted(int(w) for w in a.waves.split(",")) if a.waves else None
    if a.cmd == "level":
        r = level()
        for arm, v in r["arms"].items():
            print(arm, v.get("chosen_level"), v["final"], v["status"],
                  {lv: x.get("best_4dp") for lv, x in v["levels"].items() if x["exists"]})
    elif a.cmd == "check":
        r = check(waves)
        print(r["summary"], {n: v.get("ok") for n, v in r["runs"].items()})
    else:
        r = table(waves)
        print((C.DEST / "w2_table.md").read_text())


if __name__ == "__main__":
    main()
