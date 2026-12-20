"""回した候補の値を集めて records/ に書く（SPEC §7 の F）。本体の .venv、GPU は使わない。bengio の出力は、先に andrew の保存先へ写しておく。

    runs    run ごとの選んだ epoch、最後の epoch、時間、GPU メモリ、学習のフレームの集合 → records/runs.json
    eval    手の検出の bounding box の AP、クラスを決める部分の AP、候補ごとの mask の AP → records/box_ap.json・mask_ap.json
    time    見積もりと実際の時間 → records/time.json"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402
import hmm_eval as E  # noqa: E402

TOWERS = {"C-1": "ght15_hmm_C1_seed42", "C-2": "ght15_hmm_C2_seed42", "C-3": "hmm_C3_seed42", "C-4": "hmm_C4_seed42", "C-5": "ght15_hmm_C5_seed42"}
DETS = {f"{m} {k} クラス": f"det_{s}{k}_seed42" for s, m in (("rfdetr", "RF-DETR L"), ("dfine", "D-FINE X")) for k in (4, 1)}
BASE = C.S / "grasp_hand_towers_tool15/checks/preds_H4x_all.json"
NOTE = ("時間は仕事の始めから終わりまで（学習、epoch ごとの評価、終わりの評価）。手の検出は 1 枚の GPU で同じモデルの 2 本を同時に動かした。D1 と D2_infer は学習の無い推論で、見積もりを置いていない。"
        "S1short は、S-1 を始めるのが遅れたときに 1 epoch に縮めて回すための予備で、S-1 が 2 epoch で回ったので要らなかった。C-5 の学習の間、同じ台で CPU の集計を何度か動かした。")


def hist(run):
    f = next((p for p in (run / "logs/history.json", run / "history.json") if p.exists()), None)
    return C.load(f) if f else []


def stems_of(p):
    d = C.load(p)
    return sorted(i.get("stem") or C.stem(i["file_name"]) for i in d["images"]) if isinstance(d, dict) else sorted(r["stem"] for r in d)


def cmd_runs():
    out = {"task_id": C.TASK, "runs": {}}
    sets = {}
    ann = {"C-1": "H4_train.json", "C-2": "H4_train.json", "C-5": "H4_train.json", "C-3": "H4box_train.json", "C-4": "H4box_train.json", "D-2": "sam_train.json", "S-1": "s1_train.json"}
    for n, r in {**TOWERS, "D-2": "hmm_D2_seed42", "S-1": "hmm_S1_seed42", "S-1（1 epoch）": "hmm_S1short_seed42", **DETS}.items():
        run = C.P / "runs" / r
        if not (run / "metrics.json").exists():
            continue
        m, h, c = C.load(run / "metrics.json"), hist(run), C.load(run / "config.json")
        log = run / "out/logs/hands/log.txt"
        if n.startswith("S-1") and log.exists():  # SAM 3 の公式の学習の道具の表示（max_memory_allocated を 1e9 で割って切り捨てた値）
            m["peak_alloc_gb_floor_in_log"] = max(float(x) for x in re.findall(r"Mem \(GB\): [\d.]+ \([\d.]+/([\d.]+)\)", log.read_text()))
        a = ann.get(n.split("（")[0]) or f"det{4 if '4' in n.split()[-2] else 1}_train.json"
        if a not in sets:
            import hashlib
            s = stems_of(C.ANN / a)
            v = sorted({C.video(x) for x in s})
            vt = set(C.FOLD_A["val"]) | set(C.FOLD_A["test"])
            sets[a] = {"frames": len(s), "videos": v, "stems_sha256": hashlib.sha256("\n".join(s).encode()).hexdigest(), "common_with_val_test": sorted(set(v) & vt), "control_add_04": sorted((set(v) | {"04"}) & vt), "ann_sha256": C.sha256(C.ANN / a)}
        out["runs"][n] = {"run": r, "host": c.get("host"), "git_commit": c.get("git_commit"), "ann": a, "ann_sha256_in_config": c.get("ann_sha256"), "metrics": {k: v for k, v in m.items() if not isinstance(v, dict)}, "history": [{k: v for k, v in x.items() if isinstance(v, (int, float, str, bool))} for x in h]}
    out["frame_sets"] = sets
    out["cls"] = {r: {k: ({a: b for a, b in v.items() if a not in ("history", "structure")} | {"epochs": len(v["history"])} if isinstance(v, dict) and "history" in v else v) for k, v in C.load(C.P / "runs" / r / "cls.json").items()} for r in ("det_rfdetr1_seed42", "det_dfine1_seed42") if (C.P / "runs" / r / "cls.json").exists()}
    C.write_json(C.REC / "runs.json", out)
    print({k: v["metrics"] for k, v in out["runs"].items()})
    print(sets)


def cmd_eval():
    assert E.same_images()
    box = {"task_id": C.TASK, "gt": "data/annotations/egosurgery_tool_hand/val.json（人が描いた側。det4_val.json に写したもの）"}
    for n, r in DETS.items():
        run = C.P / "runs" / r
        if (run / "pred_val.json").exists():
            box[n] = {**E.box_ap(run / "pred_val.json", only1=" 1 " in n), "pred_sha256": C.sha256(run / "pred_val.json")}
        for p in ("P1", "P2"):
            f = run / f"pred_val_{p}.json"
            if f.exists():
                box[f"{n}＋{p}"] = {**E.box_ap(f), "pred_sha256": C.sha256(f)}
    C.write_json(C.REC / "box_ap.json", box)
    mask = {"task_id": C.TASK}
    items = {"baseline": BASE}
    for n, r in TOWERS.items():
        for x in ("best", "last"):
            items[f"{n} {x}"] = C.P / "ckpt" / r / f"preds_{x}.json"
    for s in ("S1", "S1short"):
        for e in (1, 2):
            items[f"S-1 {s} epoch{e}"] = C.P / f"runs/hmm_{s}_seed42/preds_epoch{e}.json"
    for t in ("D1", "D2best", "D2last"):
        for f in sorted((C.P / "preds").glob(f"{t}_*.json")):
            items[f.stem] = f
    for n, f in items.items():
        if f.exists():
            mask[n] = {**E.mask_ap(f), "pred": str(f), "pred_sha256": C.sha256(f)}
            print(n, round(mask[n]["AP"], 4), flush=True)
    C.write_json(C.REC / "mask_ap.json", mask)
    for k, v in box.items():
        if isinstance(v, dict):
            print(k, {a: round(b["AP"], 4) for a, b in v.items() if isinstance(b, dict)})


def cmd_time():
    plan, clock = C.load(C.REC / "plan.json"), C.load(C.REC / "clock.json")
    ev = [json.loads(x) for f in sorted((C.P / "queue").glob("*0.jsonl")) + sorted((C.P / "queue").glob("*1.jsonl")) for x in f.read_text().splitlines()]
    est = {j["id"]: j.get("est_hours") for ln in plan["lanes"].values() for j in ln["jobs"]}
    rows, t0 = {}, dt.datetime.fromisoformat(clock["t0"])
    for e in ev:
        if "id" not in e:
            continue
        r = rows.setdefault((e["lane"], e["id"]), {"lane": e["lane"], "id": e["id"], "est_hours": est.get(e["id"])})
        t = dt.datetime.fromisoformat(e["time"])
        r[e["event"]] = e["time"]
        r[f"{e['event']}_hours_from_t0"] = round((t - t0).total_seconds() / 3600, 2)
        for k in ("returncode", "reason"):
            if k in e:
                r[k] = e[k]
        if e["event"] == "end":
            r["hours"] = round(e["hours"], 2)
    C.write_json(C.REC / "time.json", {"task_id": C.TASK, "t0": clock["t0"], "deadline": clock["deadline_24h"], "note": NOTE, "jobs": list(rows.values())})
    for r in rows.values():
        print(r)


if __name__ == "__main__":
    for c in sys.argv[1:] or ["runs", "eval", "time"]:
        {"runs": cmd_runs, "eval": cmd_eval, "time": cmd_time}[c]()
