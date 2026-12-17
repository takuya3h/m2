"""揺れの幅 w の記録（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、SPEC 2.4 節の 3、完了判定 j）。

w = 一つの構成の seed 間の標本分散（ddof=1）の平方根。本契約は入れ替えの腕（--arm shuffle）、対の契約の P1 は空の腕（--arm empty）。
test と val の両方から同じ式で出す。val は全ての構成でまとめた w（構成ごとの分散を平均して平方根。12-07 の契約の
「プールした seed 内の SD」と同じ式）も併記する。test の全構成の w は、予測の腕の test の後に aggregate.py が出す。

予測の腕の test の採点が一つでも在れば書かない（w は予測の腕の test の値より前に固定する）。
書いた w.json を commit して push してから、予測の腕の test を採点する（score.py が確かめる）。

    .venv/bin/python .../w_record.py [--arm shuffle] [--type P2L]
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

JST = dt.timezone(dt.timedelta(hours=9))


def sd(vals: list[float]) -> float | None:
    return float(np.std(vals, ddof=1)) if len(vals) > 1 else None


def pooled(groups: dict[str, list[float]]) -> dict:
    var = {k: float(np.var(v, ddof=1)) for k, v in groups.items() if len(v) > 1}
    return {"w": math.sqrt(float(np.mean(list(var.values())))) if var else None, "n_configs": len(var), "var_by_config": var}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", default="shuffle", choices=("shuffle", "empty"))
    ap.add_argument("--type", default="P2L")
    ap.add_argument("--dest", default=str(C.DEST))
    a = ap.parse_args()
    dest = Path(a.dest)
    tests = sorted((dest / "scores/test").glob("*.json"))
    if any("_pred_" in p.name for p in tests):
        raise SystemExit("[w_record] 予測の腕の test の採点が在る。w はその前に固定する")
    out = {"task_id": C.TASK_ID, "rule": "w = sqrt(標本分散 ddof=1)。差の絶対値が w 以下なら「中」、超えたら「外」",
           "w_from_arm": a.arm, "type": a.type, "written_at": dt.datetime.now(JST).isoformat(timespec="seconds")}
    for split in ("test", "val"):
        vals = {}
        for seed in C.SEEDS:
            p = dest / "scores" / split / f"{C.run_name(a.type, a.arm, seed)}.json"
            if not p.exists():
                raise SystemExit(f"[w_record] 無い: {p}")
            vals[seed] = C.read_json(p)["metrics"]["AP"]
        out[split] = {"values_by_seed": vals, "mean": float(np.mean(list(vals.values()))), "w": sd(list(vals.values()))}
    groups = {}
    for p in sorted((dest / "scores/val").glob(f"dia_{a.type}_*_seed*.json")):
        arm = next(x for x in C.ARMS if f"_{x}_seed" in p.name)
        groups.setdefault(arm, []).append(C.read_json(p)["metrics"]["AP"])
    out["val_pooled_all_configs"] = pooled(groups)
    out["test_scores_present_at_write"] = [p.name for p in tests]
    C.write_json(dest / "w.json", out)
    print({k: out[k] for k in ("w_from_arm",)}, "test w", out["test"]["w"], "val w", out["val"]["w"],
          "val pooled", out["val_pooled_all_configs"]["w"])


if __name__ == "__main__":
    main()
