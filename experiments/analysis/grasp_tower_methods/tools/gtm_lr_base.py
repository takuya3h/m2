"""2 クラス（左手・右手）で学習した base（G-0）の終わった分を表にし、records/lr_base.json に書く。先に history.json を保存先の report/lr/<run>.json へ集めておく。
比べる相手は、3 クラスで学習した base の seed 42 を同じ val・同じ 2 クラスで採点し直した値（records/lr_rescore.json）。"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402

old = C.load(C.REC / "lr_rescore.json")["per_epoch"]
OLD = {"andrew": "ght15_gtm_G0_seed42", "bengio": "ght15_gtm_G0_seed42_bengio", "hinton": "ght15_gtm_G0_seed42_hinton3g"}
rows = []
for p in sorted((C.GT / "report/lr").glob("ght15_gtmlr_G0_*.json")):
    h = [x for x in C.load(p) if x["epoch"] >= 1]
    v = np.array([x["segm_mAP"] for x in h])
    k = int(v.argmax())
    q = v[max(0, k - 1):k + 2]
    rows.append({"run": p.stem, "epochs": len(v), "best": float(v[k]), "best_epoch": h[k]["epoch"], "last": float(v[-1]), "three_point_mean": float(q.mean()), "per_class": h[k]["per_class_ap"], "history": v.tolist(),
                 "hours": sum(x["train_seconds"] + x["infer_seconds"] + x["eval_seconds"] for x in h) / 3600,
                 "old_base_best_within_same_epochs": {o: max(x["AP"] for x in old[n] if x["epoch"] <= len(v)) for o, n in OLD.items()}})
b = [r["best"] for r in rows]
res = {"task_id": C.TASK, "written_at": C.now(), "rows": rows, "old_base_best_lr": {o: max(x["AP"] for x in old[n]) for o, n in OLD.items()},
       "seeds": {"n": len(b), "mean": float(np.mean(b)), "pstd": float(np.std(b)), "sstd": float(np.std(b, ddof=1)) if len(b) > 1 else None, "note": "seed 42 は andrew、43・44 は bengio。seed と台が重なる"}}
C.write_json(C.REC / "lr_base.json", res)
for r in rows:
    print({k: (round(x, 4) if isinstance(x, float) else x) for k, x in r.items() if k != "history"})
print(res["old_base_best_lr"], res["seeds"])
