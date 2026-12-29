"""材料（SPEC 1.3 節）の経路・大きさ・hash・在否（完了判定 a・j）。本体の .venv、CPU。

    a_materials.py start|end
対照: 材料ごとに 1 バイト変えた写しの hash が違うこと（64 MiB を超えるものは、先頭の 64 MiB の写しで示す）。
"""
import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmp_common as C  # noqa: E402

sys.path.insert(0, str(C.M / "scripts"))
from stage2pilot.shuffle_signals import mapping_stats  # noqa: E402

MAPS = {x.split()[1]: x.split()[0] for x in (C.O0 / "records/maps_sha256.txt").read_text().splitlines()}
CHK = C.load(C.O0 / "records/run_checks.json")
G3 = C.load(C.M / "experiments/analysis/grasp_hand_towers_tool15/records/G3f_summary.json")["parts"]
V = {f"view_{c}_{p}.json": CHK[r]["view_sha256"][i] for c, r in [("P4", "P4_s42"), ("G4", "G4_s123"), *[(f"P4-sh{s}", f"P4-sh_s{s}") for s in (42, 123)]] for i, p in enumerate(("train", "val"))}
CODE = {x.split()[1].split("/m2/")[-1]: x.split()[0] for x in (C.O0 / "runs/P4_s42/code_sha256.txt").read_text().splitlines()}
ROWS = [("検出塔", C.DET, C.DET_SHA),
        *[("予測と正解の mask", C.S0 / f"maps/{n}_{p}.npy", MAPS[f"{n}_{p}.npy"]) for n in ("pred4", "gt4") for p in ("train", "val")],
        *[("mask を指す view", C.S0 / f"maps/view_{c}_{p}.json", V.get(f"view_{c}_{p}.json")) for c in ("P4", "G4", "P4-sh42", "P4-sh123", "P4-sh456") for p in ("train", "val")],
        *[("G4 の interface の重み", C.S0 / f"ckpt/G4_s{s}/best_t1b.pth", CHK[f"G4_s{s}"]["iface_sha256"]) for s in C.SEEDS],
        *[("把持の正解", C.GRASP_ANN / f"G3f_{p}.json", G3[p]["sha256"]) for p in ("train", "val")], ("把持の正解の記録（クラス）", C.GRASP_ANN / "G3f_records.json", None),
        *[("検出の注釈", C.ANN / f"instances_{p}.json", {"train": "fc63621ea496ccdc", "val": "db605c06626ff824"}[p]) for p in ("train", "val")],
        *[("学習と評価の道具", C.M / k, CODE.get(k)) for k in ("scripts/train_t1b.py", "scripts/grasppilot/pd_grasp.py", "scripts/grasppilot/pd_grasp_model.py", "scripts/grasppilot/pd_grasp_eval.py", "scripts/grasppilot/grasp_signals.py", "configs/stage2pilot/pd_graspmap_pred5.py")],
        *[("前の契約の道具", C.O0 / f"tools/{k}", CODE.get(f"experiments/analysis/grasp_map_into_detector/tools/{k}")) for k in ("t_run.py", "gmd_model.py", "gmd_common.py", "gmd_reads.py", "b_maps.py", "s0a.py", "gmd_eval.py", "gmd_checks.py", "t_collect.py", "run_one.sh")]]


def one(r):
    k, p, rec = r
    if not Path(p).exists():
        return {"material": k, "path": str(p), "exists": False}
    h, first = hashlib.sha256(), None
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 26), b""):
            first = first or b
            h.update(b)
    n = Path(p).stat().st_size
    c = bytearray(first)
    c[len(c) // 2] ^= 1
    whole = n <= 1 << 26
    a, b = (h.hexdigest() if whole else hashlib.sha256(first).hexdigest()), hashlib.sha256(bytes(c)).hexdigest()
    return {"material": k, "path": str(p), "exists": True, "bytes": n, "sha256": h.hexdigest(), "record": rec, "match_record": None if rec is None else h.hexdigest().startswith(rec),
            "control_one_byte_changed_equal": a == b, "control_on": "全体" if whole else "先頭の 64 MiB"}


if __name__ == "__main__":
    w, t0 = sys.argv[1], time.time()
    with ThreadPoolExecutor(12) as ex:
        rows = list(ex.map(one, ROWS))
    sh = C.load(C.O0 / "records/shuffle.json")["seeds"]
    mp = {}
    for s in C.SEEDS:
        for p in ("train", "val"):
            v = C.load(C.S0 / f"maps/view_P4-sh{s}_{p}.json")
            h = mapping_stats(v["mapping"])["mapping_sha256"]
            mp[f"{s}_{p}"] = {"mapping_sha256": h, "match_record": h == sh[str(s)][p]["mapping_sha256"], "maps": Path(v["maps"]).name}
    out = {"task_id": C.TASK, "at_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "materials": rows, "shuffle_mapping": mp, "all_exist": all(r["exists"] for r in rows),
           "all_match": all(r.get("match_record") in (None, True) for r in rows) and all(m["match_record"] for m in mp.values()), "controls_all_differ": not any(r.get("control_one_byte_changed_equal") for r in rows)}
    if w == "end":
        a = {r["path"]: r.get("sha256") for r in C.load(C.O / "a/materials_start.json")["materials"]}
        out["same_as_start"] = a == {r["path"]: r.get("sha256") for r in rows}
    C.write_json(C.O / f"a/materials_{w}.json", out)
    for r in rows:
        print(r["material"], r["exists"], r.get("sha256", "")[:12], r.get("match_record"), r.get("control_one_byte_changed_equal"), r["path"][-60:])
    print(json.dumps({k: v for k, v in out.items() if k != "materials"}, ensure_ascii=False), f"{time.time() - t0:.0f} s")
