"""手だけの正解の mask と、評価に使う mask を作り、検査する（完了判定 c）。本体の .venv、CPU。 masks.py → 保存先の maps/ と records/masks.json

並びは元の契約と同じ 5 枚（tool_L, tool_R, tool_B, hand_L, hand_R）で、使わない枚は 0。元の契約の mask の枚を写すだけで、注釈から作り直さない。
    gt_hand_{train,val}.npy   gt4 の手の 2 枚。学習（Gh）と Gh→Gh
    pred_hand_val.npy         pred4 の手の 2 枚。Gh→Ph、Gh→Ph-sh、G→P(手)（元の契約の pred_hand_val.npy と同じことを確かめる）
    pred_tool_val.npy         pred4 の術具の 2 枚。G→P(術具)
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gho_common as C  # noqa: E402

D, D0 = C.S / "maps", C.S0 / "maps"
HAND, TOOL = [3, 4], [0, 1]
JOBS = {"gt_hand_train": ("gt4_train", HAND), "gt_hand_val": ("gt4_val", HAND), "pred_hand_val": ("pred4_val", HAND), "pred_tool_val": ("pred4_val", TOOL)}


def make(n):
    src, keep = JOBS[n]
    a = np.load(D0 / f"{src}.npy", mmap_mode="r")
    drop = [c for c in range(5) if c not in keep]
    b = np.lib.format.open_memmap(D / f"{n}.npy", mode="w+", dtype=np.uint8, shape=a.shape)

    def f(k):
        x = np.array(a[k:k + 256])
        x[:, drop] = 0
        b[k:k + 256] = x
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(f, range(0, len(a), 256)))
    b.flush()
    b = np.load(D / f"{n}.npy", mmap_mode="r")

    def g(k):
        x, y = np.asarray(a[k:k + 256]), np.asarray(b[k:k + 256])
        w = y.copy()
        w[:, drop] = x[:, drop]                      # 対照: 0 にした枚を戻した写し
        return [int((x[:, keep] != y[:, keep]).sum()), int((y[:, drop] != 0).sum()), int((w[:, drop] != 0).sum()), int((y[:, keep] != 0).sum())]
    with ThreadPoolExecutor(8) as ex:
        r = np.sum(list(ex.map(g, range(0, len(a), 256))), 0)
    return {"source": f"{src}.npy", "kept_channels": keep, "frames": len(a), "pixels_kept_differ_from_source": int(r[0]), "nonzero_pixels_in_zeroed": int(r[1]), "control_restored_nonzero_pixels": int(r[2]), "nonzero_pixels_in_kept": int(r[3]), "sha256": C.sha256(D / f"{n}.npy")}


if __name__ == "__main__":
    st = {p: [i["stem"] for i in C.det_images(p)] for p in ("train", "val")}
    rec = {n: make(n) for n in JOBS}
    ph = {x.split()[1]: x.split()[0] for x in (C.O0 / "records/maps_sha256.txt").read_text().splitlines()}["pred_hand_val.npy"]
    v = lambda n, p, **k: C.write_json(D / f"view_{n}_{p}.json", {"maps": str(k.pop("maps")), "frame_ids": st[p], "mapping": k.pop("mapping", None), **k}, None)          # noqa: E731
    for p in ("train", "val"):
        v("Gh", p, maps=D / f"gt_hand_{p}.npy")
    v("Ph", "val", maps=D / "pred_hand_val.npy")
    v("Phid", "val", maps=D / "pred_hand_val.npy", mapping={f: f for f in st["val"]})
    v("Pt", "val", maps=D / "pred_tool_val.npy")
    v("Pswap", "val", maps=D0 / "pred4_val.npy", permute=[1, 0, 2, 4, 3])
    for s in C.SEEDS:
        v(f"Ph-sh{s}", "val", maps=D / "pred_hand_val.npy", mapping=C.load(D0 / f"view_P4-sh{s}_val.json")["mapping"])
    same_ids = all(C.load(D0 / f"view_{x}_{p}.json")["frame_ids"] == st[p] for x, p in (("G4", "train"), ("G4", "val"), ("P4", "val")))
    out = {"task_id": C.TASK, "masks": rec, "frame_order_same_as_source_views": same_ids, "pred_hand_val_same_as_original_contract": rec["pred_hand_val"]["sha256"] == ph}
    out["ok"] = same_ids and out["pred_hand_val_same_as_original_contract"] and all(r["pixels_kept_differ_from_source"] == 0 == r["nonzero_pixels_in_zeroed"] and r["control_restored_nonzero_pixels"] > 0 for r in rec.values())
    C.write_json(C.O / "records/masks.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=1))
