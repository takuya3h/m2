"""見積もりと割り当て（SPEC 6 章、G2、完了判定 d）。最初の学習の前に動かす。標準ライブラリだけに依存する。
    gtm_plan.py write     試走の記録から、仕事ごとの時間と 4 枚の GPU の割り当てを records/plan.json に書き、台ごとの仕事の表を保存先の queue/plan_<台>.json に置く"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402
import gtm_conds as K  # noqa: E402

TR = C.GT / "trial"
HOST = {"andrew": "Andrew", "bengio": "Bengio"}
HINTON_S = 2.27                              # hinton（A5000）で base を 1 枚で回したときの 1 回の更新の秒（3 枚同時に回して測った。records/hinton.json）
HINTON_FREE = str(C.GT / "queue/hinton_free")  # hinton の base が終わった印。hinton の仕事はこの後に始める
EPOCHS = {"grasp": 14, "hand": 9}           # 見積もりに使う epoch の数。今の把持塔（G3x_all）は 14、手の塔 C-2 は 9 で止まった
COCO_EVAL_S = 12                             # 採点（1 回）。zoom は 3 回ぶん
HMM = C.HMM
READY = str(C.SIG / "TRAIN_READY.json")
# 優先の順（SPEC 6 章）に並べる。同じ順の中は、割り当てやすい順
ORDER = {
    "andrew": ["G2", "G1", "G0", "hand43", "hand44", "G12", "G8", "G11", "G0_s43", "G0_s44", "G3"],
    "bengio": ["handH1", "handH2", "sigH1", "sigH2", "check", "G0", "G10", "G7", "G9", "G4", "G5", "G6"],
}


def trial(c, host):
    c = {"G2": "G0", "G3": "G0"}.get(c, c)          # 計算は base と同じ（渡すファイルとフレームの数だけが違う）
    for h in (HOST[host], *HOST.values()):
        p = TR / f"trial_{c}_{h}.json"
        if p.exists() and C.load(p).get("ok"):
            return C.load(p), h == HOST[host]
    raise SystemExit(f"試走の記録が無い: {c}")


def hours(c, host, frames=11848, epochs=EPOCHS["grasp"]):
    if host == "hinton":                      # 試走の記録は無いので、bengio の見積もりに、base の実際の速さの比を掛ける
        return hours(c, "bengio", frames, epochs) * HINTON_S / 4 / trial("G0", "bengio")[0]["seconds_per_micro"]
    d, same = trial(c, host)
    r = 1.0 if same else trial("G0", host)[0]["seconds_per_micro"] / trial("G0", [h for h in HOST if h != host][0])[0]["seconds_per_micro"]
    ev = d["val_seconds_per_frame"] * 1514 + COCO_EVAL_S * (3 if c == "G10" else 1)
    return (r * (d["seconds_per_micro"] * (frames // 8 * 4) * epochs + ev * (epochs + 1))) / 3600


def jobs(host, order=None):
    out = []
    hand = "$PY $T/gtm_hand.py train --tower H4 --arch cnxl --aug lsj --run-dir $P/runs/{n} --ckpt-dir $P/ckpt/{n} --ann-dir %s/ann --videos {v} --micro 2 --workers 8 --seed {s}" % HMM
    n_hand = {"all": 12643, "H1": 6081, "H2": 6562}
    for j in order or ORDER[host]:
        if j.startswith("hand"):
            v, s = (j[4:], 42) if j[4:].startswith("H") else ("all", int(j[4:]))
            n = f"ght15_gtm_hand_{v}_seed{s}"
            out.append({"id": n, "cmd": hand.format(n=n, v=v, s=s), "training": True, "est_hours": hours("G1", host, n_hand[v], EPOCHS["hand"])})
        elif j.startswith("sig"):
            h = j[3:]
            o = {"H1": "H2", "H2": "H1"}[h]
            n = f"ght15_gtm_hand_{h}_seed42"
            out.append({"id": f"signals_{h}_on{o}", "needs": [str(C.RUNS / n / "exit_code.txt")], "est_hours": 0.37 * n_hand[o] * 11848 / 12643 / 3600,
                        "cmd": f"$PY $T/gtm_hand.py signals --ckpt $P/ckpt/{n}/best.pth --frames $P/ann/withextra/G3fb_train.json --part train --videos {','.join(C.HALVES[o])} --flip --eval-ann {HMM}/ann/H4_train.json --out $P/signals/{h}_on{o}_train"})
        elif j == "check":
            out.append({"id": f"signals_check_{host}", "needs": [str(C.SIG / f"{a}_on{b}_train_report.json") for a, b in (("H1", "H2"), ("H2", "H1"))], "est_hours": 0.12,          # 検査の後、2 枚とも空いている間に、1 本を 2 枚に分けた学習の速さも測る
                        "cmd": "$PY $T/gtm_signals.py check && { for c in G0 G10; do $PY $T/gtm_ddp.py launch bench --cond $c --out $P/ddp/bench_${c}_bengio.json > $P/logs/ddp_bench_$c.log 2>&1 || true; done; $PY $T/gtm_signals.py check --mark; }"})
        else:
            c, _, s = j.partition("_s")
            s = s or "42"
            cond = K.resolve(c)
            tag = "" if host == "andrew" else f" --host-tag {host}"
            need = ([] if cond["hand"] == "none" or cond["hand_src"] == "gt" else [READY]) + ([HINTON_FREE] if host == "hinton" else [])
            out.append({"id": f"ght15_gtm_{c}_seed{s}" + ("" if host == "andrew" else f"_{host}"), "cond": c, "seed": int(s), "needs": need, "training": True, "est_hours": hours(c, host, 9356 if not cond["extra"] else 11848),
                        "cmd": f"$PY $T/gtm_tower.py train --cond {c} --seed {s}{tag}"})
    return out


def simulate(plan):
    """車線の動き（gtm_queue.py と同じ取り方）を、見積もりの時間で追う。信号は bengio で検査した後、andrew へ写る。"""
    free = {(h, g): 0.0 for h in plan for g in (0, 1)}
    left, done, ready, log = {h: list(js) for h, js in plan.items()}, {}, None, []
    while any(left.values()):
        moved = False
        for (h, g), t in sorted(free.items(), key=lambda x: x[1]):
            if not left[h]:
                continue
            for j in left[h]:
                ts = [ready + (0.1 if h == "andrew" else 0) if n == READY and ready is not None else done.get(next((i for i in done if i in n), ""), None) if n != READY else None for n in j.get("needs", [])]
                if j["id"].startswith("signals_check"):
                    ts = [done.get("signals_H1_onH2"), done.get("signals_H2_onH1")]
                if any(x is None for x in ts) or max([0.0, *ts]) > t:
                    continue
                e = t + j["est_hours"]
                log.append({"host": h, "gpu": g, "id": j["id"], "start_h": round(t, 2), "end_h": round(e, 2)})
                done[j["id"]] = e
                if j["id"].startswith("signals_check"):
                    ready = e
                free[(h, g)] = e
                left[h].remove(j)
                moved = True
                break
            else:
                free[(h, g)] = t + 0.05
                moved = True
            break
        assert moved
    return log


def write():
    plan = {h: jobs(h) for h in ORDER}
    log = simulate(plan)
    end = max(x["end_h"] for x in log)
    g13 = {"crop を入れない（base の 1.4 倍）": 1.4 * hours("G0", "andrew"), "crop を入れる（G-10 の 1.2 倍）": 1.2 * hours("G10", "andrew")}          # 部品を足した分の倍率は、G-7・G-9 の試走の比から
    rows = {f"{c}/{h}": {k: round(v, 3) if isinstance(v, float) else v for k, v in ((q, d.get(q)) for q in ("seconds_per_micro", "peak_train_gib", "peak_reserved_gib", "val_seconds_per_frame", "peak_val_gib", "micro_per_epoch"))}
            for c in K.CONDS for h in HOST if (TR / f"trial_{c}_{HOST[h]}.json").exists() for d in [C.load(TR / f"trial_{c}_{HOST[h]}.json")]}
    total = sum(j["est_hours"] for js in plan.values() for j in js)
    res = {"task_id": C.TASK, "written_at": C.now(), "epochs_assumed": EPOCHS, "trials": rows, "jobs": {h: [{k: j[k] for k in ("id", "est_hours", "needs") if k in j} for j in js] for h, js in plan.items()}, "schedule": log,
           "gpu_hours_without_g13": round(total, 1), "wall_hours_without_g13": round(end, 1), "g13_hours": {k: round(v, 1) for k, v in g13.items()}, "wall_hours_total": {k: round(end + v, 1) for k, v in g13.items()}, "limit_hours": 80}
    per = {k: round((total + v) / 4, 1) for k, v in g13.items()}
    res["sum_of_estimates_over_4_gpus"] = per
    res["rule"] = "SPEC 6 章の「見積もりの合計が、4 枚で 80 時間」を、仕事の時間の合計 ÷ 4 枚と読む（利用者に伝えた概算の約 65 時間と同じ量）。G-13 はほかがすべて終わってから 1 枚で回すので、経過の時間（wall_hours_total）はこれより長い。両方を記録する"
    res["G2"] = "超えない" if max(per.values()) <= 80 else "超える"
    C.write_json(C.REC / "plan.json", res)
    (C.GT / "queue").mkdir(exist_ok=True)
    for h, js in plan.items():
        C.write_json(C.GT / f"queue/plan_{h}.json", {"closed": False, "jobs": js})
    for x in log:
        print(x)
    print({k: res[k] for k in ("gpu_hours_without_g13", "wall_hours_without_g13", "g13_hours", "wall_hours_total", "sum_of_estimates_over_4_gpus", "G2")})


if __name__ == "__main__":
    write()
