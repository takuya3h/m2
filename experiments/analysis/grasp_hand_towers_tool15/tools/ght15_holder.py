"""持つ手の一致の測定（T-2026-12-15-grasp-hand-towers-rebuild-tool15、SPEC §7、Task E）。本体の .venv。GPU は使わない。

対象の bounding box: val の各フレームの、検出塔（train 全体で学んだ塔）の出力の重複しない上位 10（rc1_data と同じ集合:
    `$S/T-2026-10-18-stage2-pilot-folda/signals/final/D0-INST-UQ_val.npz` の先頭 10 行、枠は中心と幅高を画像の大きさで割った 4 値）。
参照: §3.1 で絞り込んだ注釈（G3f_val.json）の術具の mask から ghg_graph.holder と同じ規則で作った 3 つの値（score は 1、
    instance の枠は mask の外接の bounding box）。3 つとも 0 なら「なし」、そうでなければ最大のクラス。
予測: 今の G3・G3b・G3x の val の信号から同じ規則で作った 3 つの値。最大が閾値 t を超えれば最大のクラス、超えなければ「なし」。

    .venv/bin/python …/ght15_holder.py --g3f-val <O/ann/G3f_val.json> --sig name=prefix ... --out <json>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

PROJ = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(PROJ / "scripts"))
sys.path.insert(0, str(PROJ / "src"))
from grasppilot import ghg_graph as G  # noqa: E402
from stage2pilot import common as C  # noqa: E402

TASK = "T-2026-12-15-grasp-hand-towers-rebuild-tool15"
D0 = Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-18-stage2-pilot-folda/signals/final/D0-INST-UQ_val.npz")
K, NT = 10, 15
LAB = ["left", "right", "both", "none"]
TS = [round(x, 2) for x in np.arange(0.0, 1.0, 0.01)]


def cxcywh_to_xyxy(b):
    return np.stack([b[..., 0] - b[..., 2] / 2, b[..., 1] - b[..., 3] / 2, b[..., 0] + b[..., 2] / 2, b[..., 1] + b[..., 3] / 2], -1)


def ref_instances(g3f, swap=False):
    from pycocotools import mask as M
    imgs = {im["id"]: im for im in g3f["images"]}
    out = {im["stem"]: ([], []) for im in g3f["images"]}
    for x in g3f["annotations"]:
        im = imgs[x["image_id"]]
        w, h = im["width"], im["height"]
        bx, by, bw, bh = M.toBbox(x["segmentation"]).tolist()
        lab = x["category_id"] - 1
        if swap and lab in (0, 1):
            lab = 1 - lab
        out[im["stem"]][0].append(lab)
        out[im["stem"]][1].append([bx / w, by / h, (bx + bw) / w, (by + bh) / h])
    return {s: (np.asarray(lb, np.int64), np.ones(len(lb), np.float32), np.asarray(b, np.float32).reshape(-1, 4)) for s, (lb, b) in out.items()}


def label_of(v, t=None):
    """v (N, 3)。t が None なら参照の規則（3 つとも 0 なら「なし」）、そうでなければ最大が t を超えなければ「なし」。"""
    m = v.max(1)
    a = v.argmax(1)
    return np.where(m > 0 if t is None else m > t, a, 3)


def agreement(ref, pred):
    return float((ref == pred).mean())


def confusion(ref, pred):
    c = np.zeros((4, 4), np.int64)
    np.add.at(c, (ref, pred), 1)
    return c.tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--g3f-val", required=True)
    ap.add_argument("--sig", action="append", required=True, help="名前=信号の接頭辞（.npz と _report.json）")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with np.load(D0) as d:
        frames = [str(f) for f in d["frame_ids"]]
        tok = d["x"][:, :K].astype(np.float32)
    boxes = cxcywh_to_xyxy(tok[..., NT:NT + 4])
    valid = (boxes[..., 2] > boxes[..., 0]) & (boxes[..., 3] > boxes[..., 1])
    g3f = json.loads(Path(a.g3f_val).read_text())
    ref_i = ref_instances(g3f)
    ref_sw = ref_instances(g3f, swap=True)
    sigs = {}
    for s in a.sig:
        name, prefix = s.split("=", 1)
        sigs[name] = G.Raw(prefix)
    common = [i for i, f in enumerate(frames) if f in ref_i and all(f in r.row for r in sigs.values())]
    videos = sorted({C.video_of(frames[i]) for i in common})
    test_hit = sorted(set(videos) & set(C.TEST_VIDEOS))
    test_ctrl = sorted((set(videos) | {"04"}) & set(C.TEST_VIDEOS))
    rows = {"ref": [], "ref_swapped": []}
    vals = {n: [] for n in sigs}
    for i in common:
        f = frames[i]
        bx = boxes[i][valid[i]]
        lab, sc, ib = ref_i[f]
        rows["ref"].append(label_of(G.holder(bx, lab, sc, ib)))
        lab, sc, ib = ref_sw[f]
        rows["ref_swapped"].append(label_of(G.holder(bx, lab, sc, ib)))
        for n, r in sigs.items():
            lab, sc, ib, _ = r.get(f)
            vals[n].append(G.holder(bx, lab, sc, ib))
    ref = np.concatenate(rows["ref"])
    ref_sw_lab = np.concatenate(rows["ref_swapped"])
    res = {"task_id": TASK, "d0": str(D0), "d0_sha256": C.sha256(D0), "g3f_val": a.g3f_val, "g3f_val_sha256": C.sha256(a.g3f_val),
           "signals": {n: {"prefix": str(r.prefix), "npz_sha256": C.sha256(str(r.prefix) + ".npz")} for n, r in sigs.items()},
           "frames_d0": len(frames), "frames_used": len(common), "frames_dropped_no_ref_or_signal": len(frames) - len(common),
           "videos": videos, "test_videos_in_set": test_hit, "control_test_video_added": test_ctrl,
           "boxes": int(len(ref)), "boxes_invalid_slots_excluded": int((~valid[common]).sum()),
           "ref_label_counts": {LAB[k]: int((ref == k).sum()) for k in range(4)},
           "control_ref_vs_ref": agreement(ref, ref), "control_ref_vs_lr_swapped_ref": agreement(ref, ref_sw_lab),
           "thresholds": TS, "towers": {}}
    for n, v in vals.items():
        v = np.concatenate(v)
        curve = [agreement(ref, label_of(v, t)) for t in TS]
        b = int(np.argmax(curve))
        res["towers"][n] = {"agreement_by_t": curve, "best_t": TS[b], "best_agreement": curve[b],
                            "confusion_at_best_t": confusion(ref, label_of(v, TS[b])), "confusion_axes": "行 = 参照、列 = 予測（left, right, both, none）",
                            "pred_label_counts_at_best_t": {LAB[k]: int((label_of(v, TS[b]) == k).sum()) for k in range(4)}}
    C.write_json(a.out, res)
    print(json.dumps({k: v for k, v in res.items() if k not in ("towers", "thresholds")}, ensure_ascii=False))
    for n, t in res["towers"].items():
        print(n, "best_t", t["best_t"], "best", round(t["best_agreement"], 4), t["pred_label_counts_at_best_t"])


if __name__ == "__main__":
    main()
