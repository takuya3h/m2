"""計画・選定・上限の判定（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda、SPEC §2・§3・Task C・Task D・§8、完了判定 h・i）。本体の .venv。

    inventory   計画した構成の一覧と、揺れの幅と読み方の規則を書く（--out）。測る前に書く。結果を見て構成を足さない
    replay      上限の判定の記録（O/sched/decisions.jsonl）を、上限を変えた写しで判定し直す（完了判定 i の対照）

学習率の水準（前の契約の SPEC §2.2）: 1/3・1・3 倍。構成ごとに seed 42 で三水準を回し、val の主指標が最良の水準を採る。
同値なら基準の 1 倍。採った水準で残りの seed（工程 123・456、検出 123）。

上限（SPEC §3）: 60 分。GPU を使う学習の run を最初に起動した時刻 T0 から壁時計で測る。群は Task D の表の番号の順。
群を始める前に、それまでに終わった run の実測の時間から終わる時刻の見込みを出し、見込みが T0 ＋ 上限を超えるなら、
その群と後ろの群は始めない。最初の群は見込みを出さずに始める。見込み = 段ごとの波の数（ceil(本数 / 並べる本数)）の和 ×
終わった run（長さ L の Task D の run）の所要の中央値。二倍の長さの run は所要の中央値の二倍で見込む。
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

import rr_common as RR
import yaml

TOOLS = RR.ANALYSIS / "tools"
PY = str(RR.ROOT / ".venv/bin/python")
SCALES = (1 / 3, 1.0, 3.0)
P_SEEDS = (42, 123, 456)
D_SEEDS = (42, 123)
A_GRID = (0.05, 0.1, 0.15, 0.2, 0.25, 0.5, 0.75, 1.0)
CAP_SECONDS = 3600
GROUPS = {   # Task D の表（番号 = 回す順）
    1: {"name": "VLM（D2）", "configs": [("vlm", arm, None) for arm in ("empty", "pred", "shuffle")]},
    2: {"name": "全部（D3-L2 付け直した点数 ＋ グラフ一段 DGH ＋ D2 VLM）", "configs": [("all", arm, 1) for arm in ("empty", "pred")]},
    3: {"name": "検出塔（D3-L2）", "configs": [("d3", arm, None) for arm in ("empty", "pred", "shuffle", "rescored")]},
    4: {"name": "手と把持（一段）", "configs": [("gr", arm, 1) for arm in ("empty", "D", "DGH-U", "DGH", "DGH-S")]},
    5: {"name": "手と把持（二段）", "configs": [("gr", arm, 2) for arm in ("DGH-U", "DGH", "DGH-S")]},
}
ALL_D3 = "rescored"
RC1_RECOMPUTE = ("R-E", "R-H", "R-C", "R-HC")       # 学習率は前の契約で採った水準のまま
RC1_VLM = ("R-V", "R-Vs", "R-all")                  # 三水準、seed 42・123
RC1_CANDIDATES = ("R-E", "R-H", "R-C", "R-HC", "R-V", "R-all")
RC1_PARTS = {"R-E": 1, "R-H": 2, "R-Hs": 2, "R-C": 2, "R-HC": 3, "R-V": 2, "R-Vs": 2, "R-all": 4}
EXCLUDE_LABELS = ("_smoke", "_ctl", "_solo")


def scale_key(s):
    return round(float(s), 6)


def name_of(group, arm, L):
    if group == "all":
        return f"all-L{L}_{arm}{'' if arm == 'empty' else '-' + ALL_D3}"
    return f"{group}{'' if L is None else f'-L{L}'}_{arm}"


def n_signals(group, arm):
    return 3 if group == "all" else 1


def prev_rc1():
    agg = json.loads((RR.PREV_ANALYSIS / "aggregate.json").read_text())
    det = agg["detection"]
    crop = {int(r["seed"]): str(RR.OLD_O / "runs/phase1" / exp) for exp, r in agg["crop"]["runs"].items()
            if r["scale"] == scale_key(agg["crop"]["chosen_scale"])}
    return {a: det[a]["chosen_scale"] for a in RC1_RECOMPUTE}, crop, agg


def inventory():
    chosen, crop, _ = prev_rc1()
    rows = []
    for gid, g in GROUPS.items():
        for group, arm, L in g["configs"]:
            rows.append({"task": "D", "group_id": gid, "group": g["name"], "config": name_of(group, arm, L),
                         "scales_seed42": list(SCALES), "seeds_at_chosen": list(P_SEEDS[1:]), "L": RR.L_DEFAULT,
                         "from_scratch": True, "vlm": "v1" if group in ("vlm", "all") else None})
    for arm in RC1_RECOMPUTE:
        rows.append({"task": "C", "group": "計算し直し", "config": arm, "scales": [chosen[arm]], "seeds": list(D_SEEDS),
                     "a_grid": list(A_GRID), "note": "学習率は前の契約で採った水準のまま。分類器だけを学び直す（保存物に epoch ごとの点数が無い）"})
    for arm in RC1_VLM:
        rows.append({"task": "C", "group": "VLM の腕", "config": arm, "scales_seed42": list(SCALES), "seeds_at_chosen": [123],
                     "a_grid": list(A_GRID), "vlm": "v1"})
    return rows, chosen, crop


def runs():
    out = []
    for d in sorted((RR.O / "runs/phase1").glob("*/")):
        if any(t in d.name for t in EXCLUDE_LABELS):
            continue
        m, c = d / "metrics.json", d / "config.yaml"
        if not m.exists() or not c.exists():
            continue
        try:   # 並べて回している別の run が書きかけの記録は読まない（その run は終わってから読む）
            metrics = json.loads(m.read_text())
            cfg = yaml.safe_load(c.read_text())
        except (json.JSONDecodeError, yaml.YAMLError):
            continue
        out.append({"dir": str(d), "exp_id": d.name, "cfg": cfg, "metrics": metrics})
    return out


def key_of(cfg):
    g = cfg.get("group")
    if g in ("d3", "gr", "vlm", "all"):
        if not cfg.get("from_scratch"):
            return None
        if g in ("vlm", "all") and Path(cfg.get("vlm_dir") or "").resolve() != RR.VLM_V1.resolve():
            return None
        L = cfg.get("gr_L") if g in ("gr", "all") else None
        if g == "all" and cfg["arm"] != "empty" and cfg.get("all_d3") != ALL_D3:
            return None
        return ("joint", name_of(g, cfg["arm"], L))
    if g == "rc1":
        if tuple(cfg.get("a_grid") or ()) != A_GRID:
            return None
        if any(p in ("V", "Vs") for p in cfg["parts"]) and Path(cfg.get("vlm_dir") or "").resolve() != RR.VLM_V1.resolve():
            return None
        return ("rc1", cfg["arm"])
    return None


def table(epochs=RR.L_DEFAULT):
    t = {}
    for r in runs():
        k = key_of(r["cfg"])
        if k is None or int(r["cfg"]["epochs"]) != epochs:
            continue
        t.setdefault(k, {})[(scale_key(r["cfg"]["lr_scale"]), int(r["cfg"]["seed"]))] = r
    return t


def main_metric(m):
    return m["phase_jaccard"] if "phase_jaccard" in m else m["mAP"]


def choose(cell):
    """seed 42 の三水準から val の主指標が最良の水準。同値なら基準の 1 倍（次に 1 倍に近い水準）。揃わなければ None。"""
    got = {s: cell.get((scale_key(s), 42)) for s in SCALES}
    if any(v is None for v in got.values()):
        return None
    score = {s: main_metric(got[s]["metrics"]) for s in SCALES}
    best = max(score.values())
    if score[1.0] == best:
        return 1.0
    return max((s for s in SCALES if score[s] == best), key=lambda s: -abs(s - 1.0))


def marked(m):
    """未収束の印: 最良の epoch が長さの最後の一割（切り上げ。長さ 50 なら 46 epoch 目から）。"""
    return m["best_epoch"] > m["epochs"] - math.ceil(m["epochs"] / 10)


def joint_cmd(group, arm, L, seed, s, epochs=RR.L_DEFAULT):
    gl = f" --gr-L {L}" if L else ""
    ad = f" --all-d3 {ALL_D3}" if group == "all" else ""
    ep = "" if epochs == RR.L_DEFAULT else f" --epochs {epochs}"
    return (f"{PY} {TOOLS}/rr_joint_train.py --group {group} --arm {arm}{gl}{ad} --seed {seed} --lr-scale {s!r} "
            f"--from-scratch --vlm-dir {RR.VLM_V1}{ep}")


def rc1_cmd(arm, s, seed, crop, procs):
    cr = f" --crop-run {crop[seed]}" if arm in ("R-C", "R-HC", "R-all") else ""
    vd = f" --vlm-dir {RR.VLM_V1}" if arm in RC1_VLM else ""
    return (f"{PY} {TOOLS}/rr_rc1_train.py --arm {arm} --lr-scale {s!r} --seed {seed}{cr}{vd} "
            f"--a-grid {' '.join(str(x) for x in A_GRID)} --procs {procs}")


def estimate(stage_sizes, durations, slots, mult=1.0):
    """見込みの秒数 = 段ごとの波の数の和 × 所要の中央値 × mult。durations が空なら None。"""
    if not durations:
        return None, None
    med = statistics.median(durations)
    waves = sum(math.ceil(n / slots) for n in stage_sizes if n)
    return waves * med * mult, med


def decide(first, now, t0, cap, est):
    """群を始めるか。最初の群は見込みを出さずに始める。見込みが無ければ始めない（測れていない）。"""
    if first:
        return True, None
    if est is None:
        return False, None
    finish = now + est
    return finish <= t0 + cap, finish


def replay(records, cap):
    """記録の入力（now・t0・見込み）で判定し直す。始めない群が出たら、後ろの群も始めない。"""
    out, stopped = [], False
    for r in records:
        if r["kind"] != "group":
            continue
        if stopped:
            out.append({"group_id": r["group_id"], "start": False, "reason": "前の群を始めなかった"})
            continue
        start, finish = decide(r["first"], r["now"], r["t0"], cap, r["estimate_seconds"])
        if not start:
            stopped = True
        out.append({"group_id": r["group_id"], "start": start, "estimated_finish": finish, "deadline": r["t0"] + cap})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["inventory", "replay"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--cap", type=float, default=CAP_SECONDS)
    a = ap.parse_args()
    if a.cmd == "inventory":
        rows, chosen, crop = inventory()
        RR.write_json(a.out, {
            "task_id": RR.TASK_ID, "written_before_runs": True, "L": RR.L_DEFAULT, "scales": list(SCALES),
            "process_seeds": list(P_SEEDS), "detection_seeds": list(D_SEEDS), "a_grid": list(A_GRID),
            "cap_seconds": CAP_SECONDS, "groups": {str(k): {"name": v["name"], "configs": [name_of(*c) for c in v["configs"]]}
                                                   for k, v in GROUPS.items()},
            "rc1_recompute_scales": chosen, "crop_runs": crop, "configs": rows,
            "rules_written_before_results": {
                "yardstick": "揺れの幅は二つ並べる。(1) Task A-3 で前の契約の値を重複を除いて計算し直したもの（工程 0.022960836741995、"
                             "検出 0.001397368223965376）。(2) 本契約の同じ構成の seed 間の散らばり: 構成ごとの主指標の標本標準偏差（ddof=1）を、"
                             "seed が揃った構成（工程 3 seed、検出 2 seed）をまたいで二乗平均した平方根。全ての seed の値が全桁で同じ構成の組は一つに数える",
                "inside": "二つの構成の seed の平均の差 d について |d| <= w を「揺れの幅の中」。(1) と (2) の両方の読みを書く",
                "process_selection": "SPEC §8: 候補は前の契約の TO 単独と、空と入れ替え（_empty・_shuffle・_DGH-S）を除く本契約の腕。"
                                     "seed の平均の主指標が最も高いもの。同点（小数第四位まで同じ）なら TO 単独、次に渡す信号が少ない腕。始めなかった群の腕は候補に入れない",
                "rc1_selection": "前の契約の SPEC §9: 候補 R-E・R-H・R-C・R-HC・R-V・R-all。seed の平均の overall mAP が最も高い腕。同点（小数第四位）は部品が少ない腕、次に並びの早い腕",
                "rc1_a_selection": "(epoch, a) を val の overall mAP で選ぶ。同値は早い epoch、同じ epoch の中では小さい a。選ばれた a が 0.05 の腕に印",
                "unconverged": "最良の epoch が最後の一割（切り上げ）の構成に印。二倍の長さの run（印の付いた seed で一本）は上限の中に収まる見込みのときだけ回す。"
                               "群を順に回すことを先にし、二倍の run は始めた群が全て終わった後に群の順で見込みを出して回す（実行者の判断）。"
                               "二倍の最良が上回れば、同じ群の全構成を二倍の長さで回し直す（前の契約の SPEC §2.2）。これも収まる見込みのときだけ",
                "cap": "SPEC §3。T0 = GPU を使う学習の run（Task C・D。対照と試走を除く）を最初に起動した時刻。見込みは rr_plan.estimate",
            }})
        print(f"{len(rows)} 構成")
    else:
        recs = [json.loads(x) for x in (RR.O / "sched/decisions.jsonl").read_text().splitlines()]
        res = {"cap": a.cap, "replay": replay(recs, a.cap), "recorded": [r for r in recs if r["kind"] == "group"]}
        RR.write_json(a.out, res)
        print(json.dumps(res["replay"], ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
