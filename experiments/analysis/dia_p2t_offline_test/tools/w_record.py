"""揺れの幅 w の記録（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、SPEC 2.4 節の 3、完了判定 j）。

w = 一つの構成の seed 間の標本分散（ddof=1）の平方根。本契約は入れ替えの腕（--arm shuffle）、対の契約の P1 は空の腕（--arm empty）。
test と val の両方から同じ式で出す。val は全ての構成でまとめた w（構成ごとの分散を平均して平方根。12-07 の契約の
「プールした seed 内の SD」と同じ式）も併記する。test の全構成の w は、予測の腕の test の後に aggregate.py が出す。

予測の腕の test の採点が一つでも在れば書かない（w は予測の腕の test の値より前に固定する）。
契約の修正（2026-12-09）の後は、主の run（C.primary_name。延ばした腕は延長の run）で読む。修正の前に採点した
4 epoch の予測の腕の test は主ではないので、書くのを妨げない（記録の test_scores_present_at_write に残る）。
書いた w.json を commit して push してから、予測の腕の test を採点する（score.py が確かめる）。

契約の修正 4（P1 の W2）: --w2 で、空の腕の三つの seed の test から w を出し w2_w.json に書く。seed 123 は andrew の採点
（scores/test/、水準は w2_level.json の採った水準）、seed 42・456 は bengio が push した採点（遠隔の分岐の
p1_w2/scores/test/dia_P1W2_empty_seed<S>.json。bengio の p1_w2_test.py w と同じ式）を読む。予測・入れ替え・正解の腕の
W2 の test が andrew に一つでも在れば書かない。

    .venv/bin/python .../w_record.py [--arm shuffle] [--type P2L]
    .venv/bin/python .../w_record.py --w2
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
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


PAIR_REF = "refs/remotes/origin/feat/dia-t2p-offline-test-bengio"
PAIR_W2 = "experiments/analysis/dia_t2p_offline_test/p1_w2"


def w2_record(dest: Path) -> None:
    tests = sorted((dest / "scores/test").glob("*.json"))
    others = {f"{C.w2_primary_name(x, s, dest)}.json" for x in C.W2_ARMS if x != "empty" for s in C.SEEDS}
    if any(p.name in others for p in tests):
        raise SystemExit("[w_record] W2 の予測・入れ替え・正解の腕の test の採点が在る。w はその前に固定する")
    C.git("fetch", "--quiet", "origin", "feat/dia-t2p-offline-test-bengio")
    head = C.git("rev-parse", PAIR_REF)
    lv = C.read_json(dest / "w2_level.json")["arms"]["empty"]
    pair_sel = json.loads(C.git("show", f"{head}:{PAIR_W2}/selection_final.json"))
    vals, src = {}, {}
    for seed in C.SEEDS:
        if seed == 123:
            p = dest / "scores/test" / f"{C.w2_primary_name('empty', seed, dest)}.json"
            vals[str(seed)] = C.read_json(p)["metrics"]["AP"]
            src[str(seed)] = {"file": str(p.relative_to(C.ROOT))}
        else:
            name = f"dia_P1W2_empty_seed{seed}"
            rec = [v for v in pair_sel["runs"].values() if v["arm"] == "empty" and v["seed"] == seed]
            assert len(rec) == 1 and rec[0]["run"] == name, rec
            rel = f"{PAIR_W2}/scores/test/{name}.json"
            vals[str(seed)] = json.loads(C.git("show", f"{head}:{rel}"))["metrics"]["AP"]
            src[str(seed)] = {"branch": PAIR_REF, "commit": head, "file": rel, "selection": rec[0]}
    v = [vals[str(s)] for s in C.SEEDS]
    out = {"task_id": C.TASK_ID, "type": "P1", "trainable": "W2", "w_from_arm": "empty", "empty_level": lv["chosen_level"],
           "rule": "w = sqrt(標本分散 ddof=1)。空の腕の三つの seed の test の overall mAP（修正 4 の D）。予測・入れ替え・正解の腕の test より前に固定する",
           "written_at": dt.datetime.now(JST).isoformat(timespec="seconds"),
           "test": {"values_by_seed": vals, "mean": float(np.mean(v)), "w": sd(v)}, "sources": src,
           "test_scores_present_at_write": [p.name for p in tests]}
    C.write_json(dest / "w2_w.json", out)
    print(json.dumps(out["test"], ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", default="shuffle", choices=("shuffle", "empty"))
    ap.add_argument("--type", default="P2L")
    ap.add_argument("--dest", default=str(C.DEST))
    ap.add_argument("--w2", action="store_true")
    a = ap.parse_args()
    dest = Path(a.dest)
    if a.w2:
        return w2_record(dest)
    tests = sorted((dest / "scores/test").glob("*.json"))
    primary_pred = {f"{C.primary_name(a.type, x, s, dest)}.json" for x in C.ARMS if x.startswith("pred") for s in C.SEEDS}
    if any(p.name in primary_pred for p in tests):
        raise SystemExit("[w_record] 予測の腕（主の run）の test の採点が在る。w はその前に固定する")
    out = {"task_id": C.TASK_ID, "rule": "w = sqrt(標本分散 ddof=1)。差の絶対値が w 以下なら「中」、超えたら「外」",
           "w_from_arm": a.arm, "type": a.type, "written_at": dt.datetime.now(JST).isoformat(timespec="seconds")}
    for split in ("test", "val"):
        vals = {}
        for seed in C.SEEDS:
            p = dest / "scores" / split / f"{C.primary_name(a.type, a.arm, seed, dest)}.json"
            if not p.exists():
                raise SystemExit(f"[w_record] 無い: {p}")
            vals[seed] = C.read_json(p)["metrics"]["AP"]
        out[split] = {"values_by_seed": vals, "mean": float(np.mean(list(vals.values()))), "w": sd(list(vals.values()))}
    groups = {}
    for arm in C.ARMS:
        for seed in C.SEEDS:
            p = dest / "scores/val" / f"{C.primary_name(a.type, arm, seed, dest)}.json"
            if p.exists():
                groups.setdefault(arm, []).append(C.read_json(p)["metrics"]["AP"])
    out["val_pooled_all_configs"] = pooled(groups)
    out["runs_used"] = {split: [C.primary_name(a.type, a.arm, s, dest) for s in C.SEEDS] for split in ("test", "val")}
    out["test_scores_present_at_write"] = [p.name for p in tests]
    C.write_json(dest / "w.json", out)
    print({k: out[k] for k in ("w_from_arm",)}, "test w", out["test"]["w"], "val w", out["val"]["w"],
          "val pooled", out["val_pooled_all_configs"]["w"])


if __name__ == "__main__":
    main()
