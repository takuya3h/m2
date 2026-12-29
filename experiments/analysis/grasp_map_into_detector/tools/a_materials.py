"""材料（SPEC 1.3 節）の経路・大きさ・hash・在否と、開始状態（完了判定 a）。hash は 6 本ずつ並列に取る。start か end を渡す。

    .venv/bin/python a_materials.py start|end
対照: それぞれの 1 バイト変えた写しの hash が違うこと（1 GiB を超えるものは、先頭の 64 MiB だけの写しで示す）。
"""
import hashlib
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402

G3 = C.load(C.M / "experiments/analysis/grasp_hand_towers_tool15/records/G3f_summary.json")["parts"]
OL = C.PILOT / "T-2026-11-01-grasp-pilot-g/pd_ckpt/grasppilot2_B_gt_ep4_seed42/best_t1b.pth"
GD = C.M / "experiments/analysis/gt_holder_det_rescore"
sig = {p.name: C.load(str(p) + "_report.json").get("hand_u8_sha256") for v in C.HAND_SIG.values() for p in v}
ROWS = [("検出塔", C.M / "experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth", "30d199b15201cf3c03954852d8acc6fb58fe5349baef2fd200e877237ff682c4"),
        ("把持塔", C.TOWER_CKPT, None),
        *[("手の信号", Path(str(p) + "_hand.u8"), sig[p.name]) for v in C.HAND_SIG.values() for p in v],
        *[("把持の正解", C.GRASP_ANN / f"G3f_{p}.json", G3[p]["sha256"]) for p in ("train", "val")],
        ("前の測定の interface の重み", OL, None),
        *[("手の正解の mask", C.HTS / f"{k}/{p}.json", None) for k in ("hand_tool_seg", "hand_seg") for p in ("train", "val")],
        *[("学習の道具", C.M / p, None) for p in ("scripts/train_t1b.py", "scripts/grasppilot/pd_grasp.py", "scripts/grasppilot/pd_grasp_model.py", "scripts/grasppilot/grasp_signals.py", "configs/stage2pilot/pd_graspmap_pred5.py")],
        *[("把持塔の推論の道具", GD / "oracle/tools/a_infer.py", None), ("把持塔の推論の道具", C.M / "experiments/analysis/grasp_tower_methods/tools/gtm_tower.py", None)],
        *[("後から直す道具", GD / p, None) for p in ("tools/ghd_common.py", "tools/measure.py", "oracle/tools/a_measure.py", "oracle/tools/o_common.py")],
        *[("検出の注釈", C.ANN / f"instances_{p}.json", {"train": "fc63621ea496ccdc", "val": "db605c06626ff824"}[p]) for p in ("train", "val")]]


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
    w = sys.argv[1]
    t0 = time.time()
    with ThreadPoolExecutor(6) as ex:
        rows = list(ex.map(one, ROWS))
    run = lambda *a: subprocess.run(a, capture_output=True, text=True).stdout.strip()          # noqa: E731
    fails = sorted(set(re.findall(r"tests/\S+::\S+", (C.O / f"{w}/pytest_fail_names_{w}.txt").read_text(), re.M))) if (C.O / f"{w}/pytest_fail_names_{w}.txt").exists() else None
    out = {"task_id": C.TASK, "at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), "materials": rows, "all_exist": all(r["exists"] for r in rows), "all_match": all(r.get("match_record") in (None, True) for r in rows),
           "controls_all_differ": not any(r.get("control_one_byte_changed_equal") for r in rows), "head": run("git", "rev-parse", "HEAD"), "branch": run("git", "branch", "--show-current"), "base": run("git", "rev-parse", "origin/phase0"),
           "disk": run("df", "-BG", "--output=avail,pcent", "/home/ubuntu/slocal2").split("\n")[-1].strip(), "gpu": run("nvidia-smi", "--query-gpu=index,name,uuid,memory.total,power.limit", "--format=csv,noheader").split("\n"), "pytest_failures": fails, "seconds": time.time() - t0}
    C.write_json(C.O / f"a/materials_{w}.json", out)
    for r in rows:
        print(r["material"], r["exists"], r.get("sha256", "")[:16], r.get("match_record"), r.get("control_one_byte_changed_equal"), r["path"][-70:])
    print({k: v for k, v in out.items() if k != "materials"})
    if w == "end":
        s = {r["path"]: r.get("sha256") for r in C.load(C.O / "a/materials_start.json")["materials"]}
        print("開始時と同じ", all(s[r["path"]] == r.get("sha256") for r in rows))
