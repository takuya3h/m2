"""学習の結果を 1 つの表にまとめ、G-13 に入れる変更を選ぶ（SPEC 4 章・5.4・5.5・7 節、完了判定 f・h・j・l）。
    gtm_report.py collect     3 台から history.json・metrics.json・condition.json を保存先の report/ へ集める
    gtm_report.py table       表を records/report.json に書き、画面に出す（途中でも動く。終わっていない学習は「学習中」と出す）
    gtm_report.py choose      5.4 節の規則で G-13 の中身を決め、records/g13.json に書く。全部の学習が終わっていなければ止まる。1 度書いたら書き換えない
    gtm_report.py control     規則の確かめ: 比が 1 より小さい条件が選ばれないこと、良い条件が無ければ回さないこと
値は、その条件の val の mask AP（術具の 3 クラスの平均。学習の道具が epoch を選ぶ値そのもの）。"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402
import gtm_conds as K  # noqa: E402

OUT = C.GT / "report"
SSH = {"bengio": C.GT / "setup/bssh", "hinton": C.GT / "setup/hssh"}
BASES = {"andrew": "ght15_gtm_G0_seed42", "bengio": "ght15_gtm_G0_seed42_bengio", "hinton": "ght15_gtm_G0_seed42_hinton3g"}
HAND42 = C.HMM / "runs/ght15_hmm_C2_seed42"
NAME = re.compile(r"ght15_gtm_(hand_(?:all|H1|H2)|G\d+)_seed(\d+)(?:_bengio|_hinton|_hinton3g)?")     # 試走（_smoke）と、hinton の始めに止めた 3 本（_hinton0〜2）は当たらない
WAYS, PARTS, RES = ("G4", "G5", "G6"), ("G7", "G8", "G9", "G12"), ("G10", "G11")


def collect():
    OUT.mkdir(exist_ok=True)
    keep = ["--include=ght15_gtm_*/", "--include=logs/", "--include=history.json", "--include=metrics.json", "--include=condition.json", "--exclude=*"]
    for h in ("andrew", "bengio", "hinton"):
        src = f"{C.RUNS}/" if h == "andrew" else f"{h}:{C.RUNS}/"
        subprocess.run(["rsync", "-a", *(["-e", str(SSH[h])] if h != "andrew" else []), *keep, src, f"{OUT}/{h}/"], check=True)
    subprocess.run(["rsync", "-a", "--include=logs/", "--include=history.json", "--include=metrics.json", "--exclude=*", f"{HAND42}/", f"{OUT}/andrew/ght15_gtm_hand_all_seed42/"], check=True)


def row(host, d):
    g = NAME.fullmatch(d.name)
    p = d / "logs/history.json"
    r = [x for x in C.load(p) if x["epoch"] >= 1] if g and p.exists() else []
    if not r:
        return None
    m = np.array([x["segm_mAP"] for x in r])
    k = int(m.argmax())
    three = m[max(0, k - 1):k + 2]
    return {"run": d.name, "host": host, "cond": g[1], "seed": int(g[2]), "done": (d / "metrics.json").exists(), "epochs": len(r), "best_epoch": r[k]["epoch"], "best": float(m[k]), "last": float(m[-1]),
            "three_point_mean": float(three.mean()), "three_point_n": len(three), "per_class_best": r[k]["per_class_ap"], "hours": sum(x["train_seconds"] + x["infer_seconds"] + x["eval_seconds"] for x in r) / 3600,
            "peak_alloc_gib": max(x["peak_alloc_bytes"] for x in r) / 2**30}


def rows():
    out, seen = [], set()
    for h in ("bengio", "andrew", "hinton"):
        for r in (row(h, d) for d in sorted((OUT / h).glob("ght15_gtm_*"))):
            if r and r["run"] not in seen:                  # 手の塔の H1・H2 は bengio で学習し、信号を作るために andrew へ写した。学習した台の側を先に読む
                seen.add(r["run"])
                out.append(r)
    n = [(r["cond"], r["seed"], r["host"]) for r in out]
    assert len(n) == len(set(n)), "同じ台に、同じ条件と seed の学習が 2 つ在る"
    return out


def spread(v):
    return {"n": len(v), "mean": float(np.mean(v)), "pstd": float(np.std(v)), "sstd": float(np.std(v, ddof=1)) if len(v) > 1 else None}


def compare(rs):
    """条件ごとに、同じ台の base の seed 42 との差と、base の seed 間の標準偏差（andrew の 42・43・44）との比を足す。"""
    base = {h: next((r for r in rs if r["run"] == n), None) for h, n in BASES.items()}
    seeds = [r for r in rs if r["cond"] == "G0" and r["host"] == "andrew"]
    sp = spread([r["best"] for r in seeds]) if seeds else None
    full = len(seeds) == 3 and all(r["done"] for r in seeds)
    for r in rs:
        b = base[r["host"]]
        if r["cond"].startswith("hand") or r["cond"] == "G0" or not b:
            continue
        r["diff"] = r["best"] - b["best"]
        r["diff_last"], r["diff_three"] = r["last"] - b["last"], r["three_point_mean"] - b["three_point_mean"]
        r["base_done"] = b["done"]
        r["ratio"] = r["diff"] / sp["pstd"] if full else None
        r["reads_as_effect"] = abs(r["ratio"]) >= 2 if full else None
    return base, sp, full


def pick(v):
    """5.4 節の規則。v = {条件: {"best", "ratio"}}。返すのは (G-13 の設定の差, 理由)。"""
    good = [c for c, x in v.items() if c not in ("G1", "G2") and x["ratio"] >= 1]                       # 手なし（対照）と正解の手（上限）は、足す変更ではない
    top = lambda cs: max(cs, key=lambda c: v[c]["best"]) if cs else None  # noqa: E731
    way, res = top([c for c in WAYS if c in good]), top([c for c in RES if c in good])
    use = [c for c in (way, *[p for p in PARTS if p in good], res, "G3" if "G3" in good else None) if c]
    over = {}
    for c in use:
        over.update(K.CONDS[c])
    return over, {"good": sorted(good, key=lambda c: int(c[1:])), "way": way, "parts": [p for p in PARTS if p in good], "resolution": res, "no_extra": "G3" in good, "used": use}


def table():
    rs = rows()
    base, sp, full = compare(rs)
    hand = [r for r in rs if r["cond"] == "hand_all"]
    want = {f"G{i}" for i in range(1, 13)} | {"G0_42", "G0_43", "G0_44", "G0_42_bengio", "hand_43", "hand_44", "hand_H1", "hand_H2"}
    have = {(f"G0_{r['seed']}" + ("_bengio" if r["host"] == "bengio" else "") if r["cond"] == "G0" else f"hand_{r['seed']}" if r["cond"] == "hand_all" else r["cond"]) for r in rs if r["done"]}
    d = {"task_id": C.TASK, "written_at": C.now(), "rows": rs, "base_seed_spread_andrew": sp, "spread_is_final": full, "hand_seed_spread": spread([r["best"] for r in hand]) if hand else None,
         "hand_seed_spread_final": len(hand) == 3 and all(r["done"] for r in hand), "base_between_hosts": {h: b["best"] for h, b in base.items() if b}, "not_finished_or_not_run": sorted(want - have)}
    C.write_json(C.REC / "report.json", d)
    print("| 条件 | seed | 台 | 状態 | 最良@epoch | 最後 | 3 点平均 | 左手 | 右手 | 両手 | 同じ台の base との差 | 比 | 時間 | GiB |\n|" + "---|" * 14)
    for r in sorted(rs, key=lambda r: (r["cond"].startswith("hand"), int(re.sub(r"\D", "", r["cond"]) or 0), r["seed"], r["host"])):
        pc = [f"{v:.3f}" for v in list(r["per_class_best"].values())[:3]]
        print(f"| {r['cond']} | {r['seed']} | {r['host']} | {'終わり' if r['done'] else '学習中'} | {r['best']:.4f}@{r['best_epoch']}/{r['epochs']} | {r['last']:.4f} | {r['three_point_mean']:.4f} | {' | '.join(pc)} | "
              f"{format(r['diff'], '+.4f') if 'diff' in r else '—'} | {format(r['ratio'], '+.2f') if r.get('ratio') is not None else '—'} | {r['hours']:.1f} | {r['peak_alloc_gib']:.1f} |")
    print("base の seed 間（andrew）:", sp, "確定" if full else "途中", "\n手の塔の seed 間:", d["hand_seed_spread"], "確定" if d["hand_seed_spread_final"] else "途中", "\n終わっていない・回していない:", d["not_finished_or_not_run"])
    return d


def choose():
    p = C.REC / "g13.json"
    if p.exists():
        raise SystemExit(f"もう決めてある: {p}")
    rs = rows()
    base, sp, full = compare(rs)
    v = {r["cond"]: r for r in rs if "diff" in r}
    lack = [c for c in K.CONDS if c != "G0" and not (c in v and v[c]["done"] and v[c]["base_done"])]
    if lack or not full:
        raise SystemExit(f"まだ決められない: 終わっていない条件 {lack}、base の seed 3 つ {'済み' if full else '未了'}")
    over, why = pick(v)
    by_diff = {k: max(cs, key=lambda c: v[c]["diff"]) if cs else None for k, cs in (("way", [c for c in WAYS if c in why["good"]]), ("resolution", [c for c in RES if c in why["good"]]))}
    C.write_json(p, {"task_id": C.TASK, "written_at": C.now(), "rule": "SPEC 5.4 節", "base_seed_spread_andrew": sp, "values": {c: {k: v[c][k] for k in ("host", "best", "diff", "ratio")} for c in v}, "choice": why,
                     "note_if_ranked_by_diff": by_diff, "run_g13": bool(over), "conds": {"G13": over} if over else {}})
    print("良かった条件:", why["good"], "\nG-13:", over or "回さない", "\n値でなく差で順を付けた場合:", by_diff)


def control():
    """今の値に頼らない、作った値での確かめ。"""
    f = lambda **k: {c: {"best": 0.60 + k.get(c, 0) * 0.01, "ratio": k.get(c, 0)} for c in K.CONDS if c != "G0"}  # noqa: E731
    t = {"良い条件なし": (pick(f(G4=0.99, G7=0.5))[0], {}), "比 0.99 は入らず 1.0 は入る": (pick(f(G7=1.0, G8=0.99))[0], {"handattn": True}),
         "渡し方は値が最も高い 1 つ": (pick(f(G4=1.5, G5=2.5, G6=2.0))[0], {"hand": "mul"}), "部品は良いもの全部": (pick(f(G7=1, G8=3, G9=1.2, G12=2))[0], {"handattn": True, "handtoken": True, "bndquery": True, "coco": True}),
         "解像度は片方だけ": (pick(f(G10=1.1, G11=2))[0], {"res": "full"}), "G-3 が良ければ extra なし": (pick(f(G3=1))[0], {"extra": False}), "対照と上限は足さない": (pick(f(G1=5, G2=5))[0], {})}
    bad = {k: x for k, x in t.items() if x[0] != x[1]}
    C.write_json(C.REC / "g13_control.json", {"task_id": C.TASK, "written_at": C.now(), "cases": {k: {"got": a, "want": b, "ok": a == b} for k, (a, b) in t.items()}})
    print("規則の確かめ", len(t), "件、違い", bad or 0)


if __name__ == "__main__":
    {"collect": collect, "table": table, "choose": choose, "control": control}[sys.argv[1]]()
