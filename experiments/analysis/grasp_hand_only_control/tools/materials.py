"""材料（SPEC 1.3 節）の経路・大きさ・hash・在否（完了判定 a・i）と、G4 の best_t1b.pth が最後の epoch の重みと同じか（SPEC 1.2 節）。検出器の環境でも本体の環境でも動く。

    materials.py start|end      hash の取り方と 1 バイト変えた写しの対照は、前の契約の a_materials.one を使う
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gho_common as C  # noqa: E402

sys.path.insert(0, str(C.M / "scripts"))
import a_materials as A  # noqa: E402
from stage2pilot.shuffle_signals import mapping_stats  # noqa: E402

M0 = C.load(C.O1 / "a/materials_start.json")["materials"]
REC1 = {m["path"]: m["sha256"] for m in M0}                   # 前の契約が記録した hash
P = {s: C.load(C.O1 / f"s0/P_s{s}.json") for s in C.SEEDS}
T0, T1 = C.O0 / "tools", C.O1 / "tools"
GD = C.M / "experiments/analysis/gt_holder_det_rescore/tools"
ROWS = [("検出塔", C.DET, C.DET_SHA),
        *[("正解と予測の mask", C.S0 / f"maps/{n}.npy", A.MAPS[f"{n}.npy"]) for n in ("gt4_train", "gt4_val", "pred4_train", "pred4_val", "pred_hand_train", "pred_hand_val")],
        *[("mask を指す view", C.S0 / f"maps/view_{c}_{p}.json", REC1.get(str(C.S0 / f"maps/view_{c}_{p}.json"))) for c in ("G4", "P4", "P-hand", "P4-sh42", "P4-sh123", "P4-sh456") for p in ("train", "val")],
        *[("G4 の重み", Path(P[s]["iface_state"]), P[s]["iface_state_sha256"]) for s in C.SEEDS], *[("G4 の最後の epoch の重み", C.S0 / f"ckpt/G4_s{s}/epoch3.pth", None) for s in C.SEEDS],
        *[("G→P の予測", Path(P[s]["saved_preds"]), None) for s in C.SEEDS], ("すべて 0 の mask の予測", C.S0 / "preds/zero_val.json.gz", None), ("把持塔の val の予測", C.S0 / "grasp/val_0of1.npz", None),
        *[("検出の注釈", C.ANN / f"instances_{p}.json", REC1[str(C.ANN / f"instances_{p}.json")]) for p in ("train", "val")], ("把持の正解", C.GRASP_ANN / "G3f_train.json", REC1[str(C.GRASP_ANN / "G3f_train.json")]),
        *[("学習と評価の道具", p, REC1.get(str(p))) for p in [C.M / k for k in ("scripts/train_t1b.py", "scripts/grasppilot/pd_grasp.py", "scripts/grasppilot/pd_grasp_model.py", "scripts/grasppilot/pd_grasp_eval.py", "scripts/grasppilot/grasp_signals.py", "configs/stage2pilot/pd_graspmap_pred5.py")]
          + [T0 / k for k in ("t_run.py", "gmd_common.py", "gmd_model.py", "gmd_reads.py", "b_maps.py", "s0a.py", "s3_stack.py", "gmd_eval.py", "gmd_checks.py")] + [T1 / k for k in ("gmp_common.py", "gmp_eval.py", "gmp_view.py", "gmp_env.sh", "collect.py", "checks.py", "a_materials.py")] + [GD / k for k in ("ghd_common.py", "measure.py")]]]


def same_as_last(s):
    import torch
    a, b = (torch.load(C.S0 / f"ckpt/G4_s{s}/{n}.pth", map_location="cpu") for n in ("best_t1b", "epoch3"))
    return {"best_t1b_epoch": a["epoch"], "equal_to_epoch3": sorted(a["model"]) == sorted(b["model"]) and all(torch.equal(a["model"][k], b["model"][k]) for k in a["model"]),
            "control_equal_to_epoch2": all(torch.equal(a["model"][k], v) for k, v in torch.load(C.S0 / f"ckpt/G4_s{s}/epoch2.pth", map_location="cpu")["model"].items())}


if __name__ == "__main__":
    w = sys.argv[1]
    with ThreadPoolExecutor(12) as ex:
        rows = list(ex.map(A.one, ROWS))
    sh, mp = C.load(C.O0 / "records/shuffle.json")["seeds"], {}
    for s in C.SEEDS:
        for p in ("train", "val"):
            h = mapping_stats(C.load(C.S0 / f"maps/view_P4-sh{s}_{p}.json")["mapping"])["mapping_sha256"]
            mp[f"{s}_{p}"] = {"mapping_sha256": h, "match_record": h == sh[str(s)][p]["mapping_sha256"]}
    out = {"task_id": C.TASK, "at_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "materials": rows, "shuffle_mapping": mp, "G4_best_t1b": {s: same_as_last(s) for s in C.SEEDS}, "all_exist": all(r["exists"] for r in rows),
           "all_match": all(r.get("match_record") in (None, True) for r in rows) and all(m["match_record"] for m in mp.values()), "controls_all_differ": not any(r.get("control_one_byte_changed_equal") for r in rows)}
    if w == "end":
        a = {r["path"]: r.get("sha256") for r in C.load(C.O / "a/materials_start.json")["materials"]}
        out["same_as_start"] = a == {r["path"]: r.get("sha256") for r in rows}
    C.write_json(C.O / f"a/materials_{w}.json", out)
    print(len(rows), json.dumps({k: v for k, v in out.items() if k not in ("materials", "shuffle_mapping")}, ensure_ascii=False), [r["path"] for r in rows if not r["exists"] or r.get("match_record") is False])
