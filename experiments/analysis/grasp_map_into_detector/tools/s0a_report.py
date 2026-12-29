"""0a の集計: 前の interface の重みに、新しい予測の地図（P4）と、両手を外した新しい正解の地図（G4）を入れた val の値 → s0/s0a.json"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402

b = C.load(C.O / "a/g1_zero.json")["metrics"]
B, out = C.groups(b["per_class_ap"]), {"task_id": C.TASK, "previous": {"gt_maps_with_both": {"AP": 0.0091, "six": 0.0182}}, "zero_map_same_weights_AP": C.load(C.O / "a/g1_zero_oldw.json")["metrics"]["AP"], "detector_AP": b["AP"]}
for k, th in (("P4", 0.006), ("G4", 0.014)):
    r = C.load(C.O / f"s0/s0a_{k}.json")
    m, g = r["metrics"], C.groups(r["metrics"]["per_class_ap"])
    out[k] = {"AP": m["AP"] - b["AP"], "AP50": m["AP50"] - b["AP50"], **{q: g[q] - B[q] for q in g}, "per_class": {c: m["per_class_ap"][c] - v for c, v in b["per_class_ap"].items() if v is not None and v == v},
              "threshold": th, "reached": bool(g["six"] - B["six"] >= th), "iface_state_sha256": r["iface_state_sha256"]}
C.write_json(C.O / "s0/s0a.json", out)
print(json.dumps(out, ensure_ascii=False, indent=1))
