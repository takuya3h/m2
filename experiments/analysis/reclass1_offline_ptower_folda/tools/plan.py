"""計画した構成の一覧と、段ごとの命令の生成（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §2.2・§9、完了判定 i・j）。本体の .venv。

    inventory          計画した構成の一覧を書く（--out）。測る前に書く。結果を見て構成を足さない
    results            完了した run の一覧（O/runs/phase1 の config.yaml と metrics.json）を書く（--out）
    cmds <段>          段の命令を一行ずつ出す（待ち行列 run_queue.sh に渡す）。学習率の水準の選定は完了した run から行う

段: head_search・head_seeds（Task D）、w2_search・w2_seeds（Task E、--groups で群を絞る）、x2（未収束の印の二倍の長さ）。
学習率の水準（SPEC §2.2）: 各経路の既定値を基準に 1/3 倍・1 倍・3 倍。構成ごとに seed 42 で三水準を回し、val の主指標が最良の水準を採る。
同値なら基準の値。採った水準で残りの seed を回す（工程の側は 42・123・456）。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import rc_common as R
import yaml

TOOLS = R.ANALYSIS / "tools"
PY = str(R.ROOT / ".venv/bin/python")
SCALES = (1 / 3, 1.0, 3.0)
P_SEEDS = (42, 123, 456)
D_SEEDS = (42, 123)
W2_CONFIGS = ([("d3", arm, None) for arm in ("empty", "pred", "shuffle", "rescored")]
              + [("gr", arm, L) for L in (1, 2) for arm in ("empty", "D", "DGH-U", "DGH", "DGH-S")]
              + [("vlm", arm, None) for arm in ("empty", "pred", "shuffle")]
              + [("all", arm, None) for arm in ("empty", "pred")])
RC1_ARMS = ("R-E", "R-H", "R-Hs", "R-C", "R-HC", "R-V", "R-Vs", "R-all")


def scale_key(s):
    return round(float(s), 6)


def inventory():
    rows = []
    for arch in ("TC", "TO"):
        rows.append({"task": "D", "group": "head", "config": arch, "scales": list(SCALES), "seeds": list(P_SEEDS)})
    for g, arm, L in W2_CONFIGS:
        rows.append({"task": "F" if g in ("vlm", "all") else "E", "group": f"w2-{g}", "config": f"{g}{'' if L is None else f'-L{L}'}_{arm}",
                     "scales": list(SCALES), "seeds": list(P_SEEDS),
                     "note": {"all": "D3-L2 の点数と グラフの段数は SPEC §5.2 の規則で Task E の後に決める",
                              "vlm": "Task F（G3 の後）", "d3": "rescored は 3.3 の付け直した点数（Task C の後）"}.get(g)})
    rows.append({"task": "C", "group": "rc1-crop", "config": "ResNet-50 crop", "scales": list(SCALES), "seeds": list(D_SEEDS)})
    rows.append({"task": "C", "group": "rc1", "config": "R0", "scales": [], "seeds": [], "note": "学習しない（元の値）"})
    for arm in RC1_ARMS:
        rows.append({"task": "F" if "V" in arm or arm == "R-all" else "C", "group": "rc1", "config": arm,
                     "scales": list(SCALES), "seeds": list(D_SEEDS), "a_grid": [0.25, 0.5, 0.75, 1.0]})
    rows.append({"task": "C", "group": "rc1-cf", "config": "3.3 の交差適合（選んだ腕）", "halves": list(R.HALVES),
                 "note": "選んだ腕の採った水準・a・seed 42 で、train の半分ずつ学び、学んでいない側の枠に点数を出す"})
    return rows


def runs():
    out = []
    for d in sorted((R.O / "runs/phase1").glob("*/")):
        m = d / "metrics.json"
        c = d / "config.yaml"
        if not m.exists() or not c.exists():
            continue
        metrics = json.loads(m.read_text())
        if not any(k in metrics for k in ("phase_jaccard", "mAP", "val_mean_class_ap")):
            continue
        cfg = yaml.safe_load(c.read_text())
        out.append({"dir": str(d), "exp_id": d.name, "cfg": cfg, "metrics": metrics})
    return out


def key_of(cfg):
    g = cfg.get("group")
    if g == "head":
        return ("head", cfg["arch"])
    if g in ("d3", "gr", "vlm", "all"):
        L = cfg.get("gr_L") if g in ("gr", "all") else None
        extra = cfg.get("all_d3") if g == "all" and cfg.get("arm") != "empty" else None
        return ("w2", g, cfg["arm"], L, extra)
    if g == "rc1":
        return ("rc1", cfg["arm"], cfg.get("cf_half"))
    if g == "rc1-crop":
        return ("rc1-crop", cfg.get("train_half"))
    return (g, cfg.get("arm"))


def main_metric(m):
    for k in ("phase_jaccard", "mAP", "val_mean_class_ap"):
        if k in m:
            return m[k]
    raise KeyError("主指標が無い")


CROP_L = 12                          # 切り出しの画像モデルの長さ（検出塔の設定の既定）
CROP_EXT, CROP_EXT_MILESTONE = 15, 10  # 切り出しの画像モデルの未収束の印の延長（利用者の決定 2026-12-07: 12 ＋ 3、下げる位置 10）


def marked(m):
    """未収束の印: 最良の epoch が長さ L の最後の一割（epoch > L − ceil(L/10)）。利用者の決定（2026-12-07）で切り上げ。
    L = 50・100 では run の記録の best_in_last_tenth（切り捨て）と同じ。L = 12 では 11・12 epoch 目。"""
    return m["best_epoch"] > m["epochs"] - math.ceil(m["epochs"] / 10)


def table(mult=1):
    """長さ（群の既定の長さ × mult）の run だけを拾う。時間ヘッド・W2・再判定 1 は L、切り出しの画像モデルは 12。
    mult = "ext" は切り出しの画像モデルの延長（CROP_EXT）の run だけを拾う。"""
    t = {}
    for r in runs():
        cfg = r["cfg"]
        crop = cfg.get("group") == "rc1-crop"
        if mult == "ext":
            if not crop:
                continue
            length = CROP_EXT
        else:
            length = (CROP_L if crop else R.L_DEFAULT) * mult
        if int(cfg.get("epochs", -1)) != length:
            continue
        t.setdefault(key_of(cfg), {})[(scale_key(cfg["lr_scale"]), int(cfg["seed"]))] = r
    return t


def choose(cell):
    """seed 42 の三水準から val の主指標が最良の水準。同値なら基準の 1 倍。三水準が揃わなければ None。"""
    got = {s: cell.get((scale_key(s), 42)) for s in SCALES}
    if any(v is None for v in got.values()):
        return None
    score = {s: main_metric(got[s]["metrics"]) for s in SCALES}
    best = max(score.values())
    if score[1.0] == best:
        return 1.0
    return max((s for s in SCALES if score[s] == best), key=lambda s: -abs(s - 1.0))


def head_ckpt(t, seed):
    cell = t.get(("head", "TO"), {})
    s = choose(cell)
    if s is None:
        return None
    r = cell.get((scale_key(s), seed))
    return None if r is None else r["metrics"]["ckpt"]


def cmds(stage, groups=None):
    t = table()
    lines = []
    if stage == "head_search":
        for arch in ("TC", "TO"):
            for s in SCALES:
                if (scale_key(s), 42) not in t.get(("head", arch), {}):
                    lines.append(f"{PY} {TOOLS}/head_train.py --arch {arch} --lr-scale {s!r} --seed 42")
    elif stage == "head_seeds":
        for arch in ("TC", "TO"):
            s = choose(t.get(("head", arch), {}))
            if s is None:
                sys.exit(f"{arch} の水準が選べない（seed 42 の三水準が揃っていない）")
            for seed in P_SEEDS[1:]:
                if (scale_key(s), seed) not in t.get(("head", arch), {}):
                    lines.append(f"{PY} {TOOLS}/head_train.py --arch {arch} --lr-scale {s!r} --seed {seed}")
    elif stage in ("w2_search", "w2_seeds"):
        import w2_train as W
        for g, arm, L in W2_CONFIGS:
            if (groups and g not in groups) or (not groups and g == "all"):
                continue
            if g != "all" and not all(Path(p).exists() for p in W.files(g, arm).values()):
                print(f"skip {g} {arm}: 信号のファイルがまだ無い", file=sys.stderr)
                continue
            key = ("w2", g, arm, L, None)
            cell = t.get(key, {})
            gl = f" --gr-L {L}" if L else ""
            if stage == "w2_search":
                ck = head_ckpt(t, 42)
                if ck is None:
                    sys.exit("TO の seed 42 の選んだ checkpoint が無い")
                for s in SCALES:
                    if (scale_key(s), 42) not in cell:
                        lines.append(f"{PY} {TOOLS}/w2_train.py --group {g} --arm {arm}{gl} --seed 42 --lr-scale {s!r} --head-ckpt {ck}")
            else:
                s = choose(cell)
                if s is None:
                    sys.exit(f"{key} の水準が選べない")
                for seed in P_SEEDS[1:]:
                    ck = head_ckpt(t, seed)
                    if ck is None:
                        sys.exit(f"TO の seed {seed} の checkpoint が無い")
                    if (scale_key(s), seed) not in cell:
                        lines.append(f"{PY} {TOOLS}/w2_train.py --group {g} --arm {arm}{gl} --seed {seed} --lr-scale {s!r} --head-ckpt {ck}")
    elif stage in ("rc1_search", "rc1_seeds"):
        crop = choose(t.get(("rc1-crop", None), {}))
        for arm in (groups or RC1_ARMS):
            cell = t.get(("rc1", arm, None), {})
            need_c = arm in ("R-C", "R-HC", "R-all")
            if arm in ("R-V", "R-Vs", "R-all") and not (R.O / "signals/vlm/vec_val.npz").exists():
                print(f"skip {arm}: VLM の信号がまだ無い", file=sys.stderr)
                continue
            if need_c and crop is None:
                print(f"skip {arm}: 切り出しの画像モデルの水準がまだ選べない", file=sys.stderr)
                continue
            if stage == "rc1_search":
                todo = [(s, 42) for s in SCALES]
            else:
                s = choose(cell)
                if s is None:
                    sys.exit(f"{arm} の水準が選べない")
                todo = [(s, seed) for seed in D_SEEDS[1:]]
            for s, seed in todo:
                if (scale_key(s), seed) in cell:
                    continue
                cr = ""
                if need_c:
                    r = t[("rc1-crop", None)].get((scale_key(crop), seed))
                    if r is None:
                        print(f"skip {arm} seed {seed}: その seed の切り出しの画像モデルが無い", file=sys.stderr)
                        continue
                    cr = f" --crop-run {r['dir']}"
                lines.append(f"{PY} {TOOLS}/rc1_train.py --arm {arm} --lr-scale {s!r} --seed {seed}{cr}")
    elif stage == "crop_seeds":
        s = choose(t.get(("rc1-crop", None), {}))
        if s is None:
            sys.exit("切り出しの画像モデルの水準が選べない")
        for seed in D_SEEDS[1:]:
            if (scale_key(s), seed) not in t.get(("rc1-crop", None), {}):
                lines.append(f"{PY} {TOOLS}/rc1_cropnet.py train --lr-scale {s!r} --seed {seed}")
    elif stage == "x2":
        # 未収束の印（採った水準の run のどれかで最良の epoch が長さの最後の一割）の構成を、二倍の長さで印の付いた seed で一本
        t2 = table(2)
        for key, cell in t.items():
            s = choose(cell)
            if s is None:
                continue
            mk = [r for (sc, seed), r in cell.items() if sc == scale_key(s) and marked(r["metrics"])]
            if not mk:
                continue
            r = mk[0]                  # 印の付いた seed で二倍を回し、同じ seed の一倍と比べる（実行者の判断）
            cfg = r["cfg"]
            seed = int(cfg["seed"])
            if (scale_key(s), seed) in t2.get(key, {}):
                continue
            if key[0] == "head":
                lines.append(f"{PY} {TOOLS}/head_train.py --arch {cfg['arch']} --lr-scale {s!r} --seed {seed} --epochs {2 * R.L_DEFAULT}")
            elif key[0] == "w2":
                gl = f" --gr-L {cfg['gr_L']}" if cfg.get("gr_L") else ""
                ad = f" --all-d3 {cfg['all_d3']}" if cfg.get("all_d3") else ""
                lines.append(f"{PY} {TOOLS}/w2_train.py --group {cfg['group']} --arm {cfg['arm']}{gl}{ad} --seed {seed} --lr-scale {s!r} "
                             f"--head-ckpt {cfg['receiver']['ckpt']} --epochs {2 * R.L_DEFAULT}")
            elif key[0] == "rc1":
                cr = f" --crop-run {cfg['crop_run']}" if cfg.get("crop_run") else ""
                lines.append(f"{PY} {TOOLS}/rc1_train.py --arm {cfg['arm']} --lr-scale {s!r} --seed {seed}{cr} --epochs {2 * R.L_DEFAULT}")
            elif key[0] == "rc1-crop":
                if (scale_key(s), seed) not in table("ext").get(key, {}):
                    lines.append(f"{PY} {TOOLS}/rc1_cropnet.py train --lr-scale {s!r} --seed {seed} --epochs {CROP_EXT} "
                                 f"--milestone {CROP_EXT_MILESTONE}")
    else:
        sys.exit(f"段 {stage} は未実装")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["inventory", "results", "cmds"])
    ap.add_argument("stage", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--groups", nargs="*")
    a = ap.parse_args()
    if a.cmd == "inventory":
        R.write_json(a.out, {"task_id": R.TASK_ID, "written_before_runs": True, "L": R.L_DEFAULT, "scales": list(SCALES),
                             "process_seeds": list(P_SEEDS), "detection_seeds": list(D_SEEDS), "configs": inventory()})
        print(f"{len(inventory())} 構成")
    elif a.cmd == "results":
        rs = runs()
        R.write_json(a.out, [{"exp_id": r["exp_id"], "key": list(map(str, key_of(r["cfg"]))), "lr_scale": r["cfg"].get("lr_scale"),
                              "seed": r["cfg"].get("seed"), "epochs": r["cfg"].get("epochs"),
                              "main": r["metrics"].get("phase_jaccard", r["metrics"].get("mAP")),
                              "best_epoch": r["metrics"].get("best_epoch")} for r in rs])
        print(f"{len(rs)} run")
    else:
        for line in cmds(a.stage, a.groups):
            print(line)


if __name__ == "__main__":
    main()
