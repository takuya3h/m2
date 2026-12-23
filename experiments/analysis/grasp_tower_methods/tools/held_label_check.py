"""「持っている」の正解（hand_tool_seg の左手・右手・両手の術具）が、どう決まっているかと、付け忘れを調べる（利用者の依頼、2026-12-23）。正解・指標・学習は変えない。GPU は使わない。
見えている術具（tool_seg。31 種類、Mouth Gag は無い）ごとに、
- 印: hand_tool_seg のどの術具と同じか（mask の IoU 0.5 以上）
- 手との距離: 自分の左手・右手の mask までの最短の画素（1080×1920）
- 規則: 自分の左手（右手）の外接長方形と、外接長方形の IoU が最も大きい術具か
を出し、保存先の report/held_labels.json に書く。"""
from __future__ import annotations

import collections
import sys
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "grasp_hand_towers_tool15/tools")]
import ght15_teacher as T  # noqa: E402
import gtm_common as C  # noqa: E402

OUT = C.GT / "report/held_labels.json"
SIDE = {3: "左手", 4: "右手", 5: "両手"}


def biou(a, b):
    x = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    y = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return x * y / (a[2] * a[3] + b[2] * b[3] - x * y + 1e-9)


def frame(a):
    from grasppilot.grasp_signals import decode
    from pycocotools import mask as M
    cv2.setNumThreads(1)
    part, st, ht, ts, names = a
    enc = lambda s: M.encode(np.asfortranarray(decode(s, C.H, C.W).astype(np.uint8)))  # noqa: E731
    held = [(x["category_id"], enc(x["segmentation"])) for x in ht if x["category_id"] >= 3]
    hand = {s: [x for x in ht if x["category_id"] == s] for s in (1, 2)}
    dist, box = {}, {}
    for s in (1, 2):
        if hand[s]:
            m = np.zeros((C.H, C.W), bool)
            for x in hand[s]:
                m |= decode(x["segmentation"], C.H, C.W).astype(bool)
            dist[s] = cv2.distanceTransform((~m[::2, ::2]).astype(np.uint8), cv2.DIST_L2, 5) * 2
            box[s] = max(hand[s], key=lambda x: x["bbox"][2] * x["bbox"][3])["bbox"]
    best = {s: int(np.argmax(v)) for s in box if (v := [biou(box[s], t["bbox"]) for t in ts]) and max(v) > 0}
    out = []
    for k, t in enumerate(ts):
        e = enc(t["segmentation"])
        m = decode(t["segmentation"], C.H, C.W).astype(bool)[::2, ::2]
        lab = [c for c, h in held if M.iou([e], [h], [0])[0][0] >= .5]
        out.append({"part": part, "stem": st, "tool": t["id"], "kind": names[t["category_id"]], "label": SIDE[lab[0]] if lab else None, "rule_left": best.get(1) == k, "rule_right": best.get(2) == k,
                    **{f"d_{n}": float(dist[s][m].min()) if s in dist and m.any() else None for s, n in ((1, "left"), (2, "right"))}})
    return {"part": part, "stem": st, "video": C.video(st), "labels": sorted(SIDE[c] for c, _ in held), "tools": out}


def main():
    jobs = []
    for part in ("train", "val"):
        _, hb = T.load_coco(T.HTS / "hand_tool_seg" / f"{part}.json")
        t, tb = T.load_coco(T.HTS / "tool_seg" / f"{part}.json")
        names = {c["id"]: c["name"] for c in t["categories"]}
        C.videos_checked(list(hb), f"held {part}", part)
        jobs += [(part, s, hb[s], tb.get(s, []), names) for s in sorted(hb)]
    with Pool(10) as p:
        rows = p.map(frame, jobs, chunksize=32)
    C.write_json(OUT, rows, indent=None)
    res = {}
    near = lambda x, k, r=20: x[f"d_{k}"] is not None and x[f"d_{k}"] <= r  # noqa: E731
    for part in ("train", "val"):
        F = [r for r in rows if r["part"] == part]
        X = [x for r in F for x in r["tools"]]
        c = collections.Counter()
        for x in X:
            c[(x["label"], x["rule_left"], x["rule_right"])] += 1
        un = [x for x in X if x["label"] is None]
        two = [r for r in F if "両手" in r["labels"]]
        multi = {n: sum(sum(near(x, n) for x in r["tools"]) >= 2 for r in F) for n in ("left", "right")}
        res[part] = {"frames": len(F), "見えている術具": len(X), "印と規則": {f"{k[0]} / 左手の規則 {k[1]} / 右手の規則 {k[2]}": v for k, v in c.most_common()},
                     "規則で印が決まる割合": {"左手": sum(x["rule_left"] for x in X if x["label"] == "左手") / max(1, sum(x["label"] == "左手" for x in X)), "右手": sum(x["rule_right"] for x in X if x["label"] == "右手") / max(1, sum(x["label"] == "右手" for x in X)),
                                       "両手（左右とも同じ術具が最大）": sum(x["rule_left"] and x["rule_right"] for x in X if x["label"] == "両手") / max(1, sum(x["label"] == "両手" for x in X)), "左右とも同じ術具が最大のもののうち両手の印": sum(x["label"] == "両手" for x in X if x["rule_left"] and x["rule_right"]) / max(1, sum(x["rule_left"] and x["rule_right"] for x in X))},
                     "両手の frame": len(two), "印の無い術具": len(un), "印が無く、自分の左手に 20 画素以内": sum(near(x, "left") for x in un), "印が無く、自分の右手に 20 画素以内": sum(near(x, "right") for x in un), "印が無く、どちらかの手に 20 画素以内": sum(near(x, "left") or near(x, "right") for x in un),
                     "1 つの手に 2 つ以上の術具が 20 画素以内の frame": multi, "印の無い近い術具の種類": dict(collections.Counter(x["kind"] for x in un if near(x, "left") or near(x, "right")).most_common(8))}
        print(part, res[part])
    C.write_json(C.REC / "held_labels.json", {"task_id": C.TASK, "written_at": C.now(), "result": res})


if __name__ == "__main__":
    main()
