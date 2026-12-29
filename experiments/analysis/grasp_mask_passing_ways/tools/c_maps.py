"""クラス別の正解の mask（渡し方 C、SPEC 2.3 節）を作り、検査する（完了判定 e）。本体の .venv、CPU。

32 枚: 0〜14 = 左手が持つ術具（検出塔の 15 クラスの順）、15〜29 = 右手が持つ術具、30 = 自分の左手、31 = 自分の右手。手の 2 枚は、前の契約の正解の mask から取る。
在る枚だけを (K, 270, 480) の uint8 に並べる。大きさの縮め方は前の契約の b_maps.pool4（4×4 の平均、255 倍して丸める）。
検査は 1080×1920 の画素で行う: 持つ手ごとに 15 枚の和集合を取り、pool4 した値が、前の契約の正解の mask（gt4）と全部の画素で同じか。両手だけに在る画素が 0 か。
対照: 両手の mask を足した写しでは、両手だけの画素が 0 でなくなり、gt4 とも違う。

    c_maps.py            → 保存先の maps/cls_{train,val}.npy と view_C_{train,val}.json、記録 records/c_maps.json
"""
from __future__ import annotations

import collections
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmp_common as C  # noqa: E402

sys.path.insert(0, str(C.M / "scripts"))
import b_maps as B  # noqa: E402
import gmd_reads  # noqa: E402

MAPS = C.S / "maps"
_g = {}


def source(part):
    """フレーム → (側, クラスの番号) → segmentation の並び。クラスは G3f_records.json から、検出塔のクラスの名前と完全一致で引く。"""
    names = [c["name"] for c in sorted(C.load(C.ANN / f"instances_{part}.json")["categories"], key=lambda c: c["id"])]
    assert len(names) == 15
    rec = {(r["stem"], r["ann_id"]): r for r in C.load(C.GRASP_ANN / "G3f_records.json")["records"] if r["part"] == part and r["keep"]}
    g = C.load(C.GRASP_ANN / f"G3f_{part}.json")
    im = {i["id"]: i["stem"] for i in g["images"]}
    C.no_test(im.values())
    out, n = collections.defaultdict(lambda: collections.defaultdict(list)), collections.Counter()
    for a in g["annotations"]:
        side = "LRB"[a["category_id"] - 1]
        r = rec.get((im[a["image_id"]], a["source_ann_id"]))
        cls = r["cls"] if r is not None and "左右両手".find(r["side"]) >= 0 and {"左": "L", "右": "R", "両手": "B"}[r["side"]] == side else None
        n["masks"] += 1
        n["side_" + side] += 1
        if cls not in names:
            n["no_class"] += 1
            n["no_class_LR"] += side != "B"
            out[im[a["image_id"]]][(side, None)].append(a["segmentation"])
            continue
        n[f"{side}|{cls}"] += side != "B"
        out[im[a["image_id"]]][(side, names.index(cls))].append(a["segmentation"])
    return names, out, n


def one(k):
    s = _g["src"].get(_g["stems"][k], {})
    full = {key: B.union(v) for key, v in s.items()}
    zero = np.zeros((1080, 1920), bool)
    rows, per = [], {}
    for h, side in enumerate("LR"):
        u = zero.copy()
        for c in range(15):
            m = full.get((side, c))
            if m is not None and m.any():
                u |= m
                rows.append((15 * h + c, B.pool4(m)))
        per[side] = u
    both = np.logical_or.reduce([m for (side, _), m in full.items() if side == "B"] or [zero])
    gt = _g["gt"][k]
    LR = per["L"] | per["R"]
    ctl = per["L"] | both
    lab = [m for (side, _), m in full.items() if side != "B"]
    true_lr = np.logical_or.reduce(lab) if lab else zero
    bo = both & ~true_lr
    return rows, {"diff": int((B.pool4(per["L"]) != gt[0]).sum() + (B.pool4(per["R"]) != gt[1]).sum()), "both_only": int(bo.sum()), "both_only_in_30": int((LR & bo).sum()),
                  "control_both_added_in_30": int(((ctl | per["R"]) & bo).sum()), "control_diff": int((B.pool4(ctl) != gt[0]).sum()), "on": int((gt[0] > 0).sum() + (gt[1] > 0).sum()),
                  "support_diff": int(((np.max([m for c, m in rows if c < 15] or [np.zeros((270, 480), np.uint8)], 0) > 0) != (gt[0] > 0)).sum() + ((np.max([m for c, m in rows if c >= 15] or [np.zeros((270, 480), np.uint8)], 0) > 0) != (gt[1] > 0)).sum())}


def build(part):
    stems = [i["stem"] for i in C.det_images(part)]
    names, src, n = source(part)
    _g.update(src=src, stems=stems, gt=np.load(C.S0 / f"maps/gt4_{part}.npy", mmap_mode="r"))
    assert set(src) <= set(stems)
    with Pool(24) as p:
        r = p.map(one, range(len(stems)), chunksize=16)
    K = sum(len(x[0]) for x in r)
    a = np.lib.format.open_memmap(MAPS / f"cls_{part}.npy", mode="w+", dtype=np.uint8, shape=(K, 270, 480))
    rows, j, ch = {}, 0, collections.Counter()
    for s, (m, _) in zip(stems, r):
        rows[s] = []
        for c, x in m:
            a[j] = x
            rows[s].append([c, j])
            ch[c] += 1
            j += 1
    a.flush()
    C.write_json(MAPS / f"view_C_{part}.json", {"maps": str(C.S0 / f"maps/gt4_{part}.npy"), "frame_ids": stems, "mapping": None,
                                               "sparse": {"maps": str(MAPS / f"cls_{part}.npy"), "rows": rows, "channels": 32, "hand": {"30": 3, "31": 4}}}, None)
    t = {k: sum(x[1][k] for x in r) for k in r[0][1]}
    rec = {"frames": len(stems), "frames_with_any_class_mask": sum(bool(v) for v in rows.values()), "stored_masks": K, "masks_in_G3f": n["masks"], "by_side": {s: n["side_" + s] for s in "LRB"},
           "masks_without_class": n["no_class"], "masks_without_class_LR": n["no_class_LR"], "share_without_class": n["no_class"] / n["masks"], "frames_per_channel": {f"{'LR'[c // 15]}|{names[c % 15]}": ch[c] for c in range(30)},
           "cells_union_of_30_differs_from_gt4": t["diff"], "cells_support_of_stored_30_differs_from_gt4": t["support_diff"], "cells_on_in_gt4": t["on"], "pixels_both_only": t["both_only"], "pixels_both_only_in_30": t["both_only_in_30"],
           "control_both_added": {"pixels_both_only_in_30": t["control_both_added_in_30"], "cells_differ_from_gt4": t["control_diff"]}, "sha256": C.sha256(MAPS / f"cls_{part}.npy")}
    return names, rec


if __name__ == "__main__":
    gmd_reads.install("c_maps")
    out = {"task_id": C.TASK, "channels": "0〜14 = 左手が持つ術具、15〜29 = 右手が持つ術具（クラスの順は classes）、30 = 自分の左手、31 = 自分の右手", "parts": {}}
    for p in ("train", "val"):
        out["classes"], out["parts"][p] = build(p)
    q = out["parts"].values()
    out["ok"] = all(x["cells_union_of_30_differs_from_gt4"] == 0 == x["pixels_both_only_in_30"] and x["cells_support_of_stored_30_differs_from_gt4"] == 0 and x["share_without_class"] <= 0.01 and x["control_both_added"]["pixels_both_only_in_30"] > 0 and x["control_both_added"]["cells_differ_from_gt4"] > 0 for x in q)
    C.write_json(C.O / "records/c_maps.json", out)
    print(json.dumps(out, ensure_ascii=False, indent=1))
