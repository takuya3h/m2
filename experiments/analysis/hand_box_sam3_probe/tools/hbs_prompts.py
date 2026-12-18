"""SAM 3 に渡す bounding box を作る（SPEC §5.4・§6・§7）。本体の .venv。GPU は使わない。

    trial   渡し方の対照（G3）に使う少数のフレーム: 正解、重ならない場所へ動かしたもの、横と縦を入れ替えたもの、同じものの 2 回目
    main    測定 3・4 の条件すべて（P-A・P-4・P-J*・P-W*・P-N*・P-H・T-A・T-D・T-G と、ずらさない対照 P-J100）

出力は 1 行 1 個の JSON（cond・stem・ref・box）。box は元の画像の画素の xyxy（左上と右下。右下 = 左上 + 幅・高さ）。
ref は、正解の手・術具なら注釈の id、予測なら予測の並びの番号。
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import numpy as np
from pycocotools import mask as M

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hbs_boxes as X  # noqa: E402
import hbs_common as B  # noqa: E402

SEED = 42
S_MIN = 0.05           # SPEC §0.2 の 3
JIT = {"P-J90": 0.9, "P-J80": 0.8, "P-J70": 0.7, "P-J60": 0.6, "P-J50": 0.5}
SCALE = {"P-W10": 1.10, "P-W25": 1.25, "P-W50": 1.50, "P-N10": 0.90, "P-N25": 0.75}
TRIAL_FRAMES = 40


def xyxy(b):
    return [b[0], b[1], b[0] + b[2], b[1] + b[3]]


def clip(b):
    return [min(max(b[0], 0), B.W), min(max(b[1], 0), B.H), min(max(b[2], 0), B.W), min(max(b[3], 0), B.H)]


def iou(a, b):
    iw, ih = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    i = max(iw, 0) * max(ih, 0)
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0.0


def moved(b, d, lam):
    """d = (横の移動, 縦の移動, 幅の log 倍率, 高さの log 倍率)。移動は幅・高さを単位とする。画像の端で切る。"""
    w, h = b[2] - b[0], b[3] - b[1]
    cx, cy = (b[0] + b[2]) / 2 + lam * d[0] * w, (b[1] + b[3]) / 2 + lam * d[1] * h
    w2, h2 = w * np.exp(lam * d[2]), h * np.exp(lam * d[3])
    return clip([cx - w2 / 2, cy - h2 / 2, cx + w2 / 2, cy + h2 / 2])


def jitter(b, t, rng, tries=50):
    """位置と大きさの両方を動かす向きを乱数で決め、端で切った後の IoU が t ± 0.02 の中の一様な乱数 u になる強さを二分法で求める。
    向き: 位置の 2 次元の単位ベクトル × cosθ と、大きさの 2 次元の単位ベクトル × sinθ（θ は 15〜75 度の一様）。どちらかだけにならない。
    その向きでは u に届かない（端で切られる）ときは向きから作り直す。返す: box, 作り直した回数（届かなければ None）"""
    for k in range(tries):
        u = rng.uniform(t - 0.02, t + 0.02)
        th, p, q = rng.uniform(np.pi / 12, 5 * np.pi / 12), rng.uniform(0, 2 * np.pi), rng.uniform(0, 2 * np.pi)
        d = (np.cos(th) * np.cos(p), np.cos(th) * np.sin(p), np.sin(th) * np.cos(q), np.sin(th) * np.sin(q))
        lo, hi = 0.0, 3.0
        if iou(moved(b, d, hi), b) > u:
            continue
        for _ in range(60):
            mid = (lo + hi) / 2
            if iou(moved(b, d, mid), b) > u:
                lo = mid
            else:
                hi = mid
        c = moved(b, d, hi)
        if abs(iou(c, b) - t) <= 0.02 + 1e-9:
            return c, k
    return None, tries


def elsewhere(b, rng):
    """同じ大きさで、元の bounding box と重ならない場所（画像の中）。"""
    w, h = b[2] - b[0], b[3] - b[1]
    for _ in range(2000):
        x, y = rng.uniform(0, max(B.W - w, 0)), rng.uniform(0, max(B.H - h, 0))
        c = [x, y, x + w, y + h]
        if iou(c, b) == 0:
            return c
    return None


def hands():
    images, gts = X.load_gt()
    st = {im["id"]: im["stem"] for im in images}
    B.videos_checked(st.values(), "prompts H4")
    return images, gts, st


def dump(name, rows):
    p = B.P / f"prompts/{name}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w") as f:
        for r in rows:
            f.write(json.dumps({**r, "box": [float(v) for v in r["box"]]}) + "\n")
    return {"path": str(p), "sha256": B.sha256(p), "n": len(rows), "by_cond": dict(collections.Counter(r["cond"] for r in rows)),
            "videos": B.videos_checked([r["stem"] for r in rows], name)}


def cmd_trial():
    images, gts, st = hands()
    pick = {images[i]["id"] for i in np.linspace(0, len(images) - 1, TRIAL_FRAMES).round().astype(int)}
    rng = np.random.default_rng(SEED)
    rows, no_room = [], 0
    for g in gts:
        if g["image_id"] not in pick:
            continue
        b = xyxy(g["bbox"])
        base = {"stem": st[g["image_id"]], "ref": g["ann_id"]}
        rows += [{**base, "cond": "gt", "box": b}, {**base, "cond": "gt_again", "box": b}, {**base, "cond": "swap_xy", "box": [b[1], b[0], b[3], b[2]]}]
        e = elsewhere(b, rng)
        if e is None:
            no_room += 1
        else:
            rows.append({**base, "cond": "elsewhere", "box": e})
    info = dump("trial", rows)
    info.update(frames=len(pick), selection="val の 1,515 フレームを並び順に等間隔で 40", no_room_for_elsewhere=no_room)
    B.write_json(B.REC / "prompts_trial.json", info)
    print(info)


def cmd_main():
    images, gts, st = hands()
    rows, info = [], {"task_id": B.TASK, "seed": SEED, "s_min": S_MIN, "jitter_rule": jitter.__doc__}
    # P-A と、ずらしたもの
    act, retry, fail = collections.defaultdict(list), collections.Counter(), collections.Counter()
    rng = {c: np.random.default_rng([SEED, i]) for i, c in enumerate(JIT)}
    for g in gts:
        b = xyxy(g["bbox"])
        base = {"stem": st[g["image_id"]], "ref": g["ann_id"]}
        cand = {"P-A": b, "P-J100": moved(b, (1, 0, 0, 1), 0.0)}
        for c, t in JIT.items():
            cand[c], k = jitter(b, t, rng[c])
            retry[c] += k
        for c, f in SCALE.items():
            cand[c] = moved(b, (0, 0, np.log(f), np.log(f)), 1.0)
        for c, x in cand.items():
            if x is None:
                fail[c] += 1
                continue
            act[c].append(iou(x, b))
            rows.append({**base, "cond": c, "box": x})
    info["actual_iou_with_gt_box"] = {c: B.dist(v) for c, v in act.items()}
    info["jitter_retries"] = {c: retry[c] for c in JIT}
    info["jitter_failed_hands"] = {c: fail[c] for c in JIT}
    # P-4: 4 章と同じ対応づけ（クラスを使わない、IoU 0.5 以上）
    h4, by = B.load_hand4("val"), collections.defaultdict(list)
    for g in gts:
        by[g["image_id"]].append(g)
    n4 = 0
    p4 = []
    for im, gs in by.items():
        q = h4.get(st[im], [])
        m = B.match1to1(B.iou_xywh([g["bbox"] for g in gs], [b for _, b in q])) if q else []
        for i, j, v in m:
            if v >= 0.5:
                n4 += 1
                p4.append(v)
                rows.append({"stem": st[im], "ref": gs[i]["ann_id"], "cond": "P-4", "box": xyxy(q[j][1])})
    info["P-4"] = {"matched": n4, "unmatched_gt_hands": len(gts) - n4, "iou_with_gt_box": B.dist(p4)}
    # P-H・T-G: 予測（score 0.05 以上、空の mask を除く）。ref は予測の並びの番号
    g3 = B.load(B.G3_VAL)
    st3 = {im["id"]: im["stem"] for im in g3["images"]}
    B.videos_checked(st3.values(), "prompts G3")
    for cond, name, s in (("P-H", "H4x", st), ("T-G", "G3x", st3)):
        ps = X.load_preds(name)
        sel = [k for k, p in enumerate(ps) if p["score"] >= S_MIN]
        info[cond] = {"score_ge_min": len(sel), "empty_masks_in_set": sum(ps[k]["empty"] for k in sel)}
        rows += [{"stem": s[ps[k]["image_id"]], "ref": k, "cond": cond, "box": xyxy(ps[k]["bbox"])} for k in sel if not ps[k]["empty"]]
    # T-A・T-D
    det = B.load(B.DET_VAL)
    dst = {im["id"]: B.stem(im["file_name"]) for im in det["images"]}
    dby = collections.defaultdict(list)
    for a in det["annotations"]:
        dby[dst[a["image_id"]]].append([float(v) for v in a["bbox"]])
    tools = [a for a in g3["annotations"] if a["category_id"] in B.TOOLS]
    hts = {a["id"]: a for a in B.load(B.HTS / "hand_tool_seg/val.json")["annotations"]}
    same, miss, dv = 0, 0, []
    for a in tools:
        o = M.toBbox(B.to_rle(a["segmentation"])).tolist()
        same += bool(np.all(np.abs(np.array(hts[a["source_ann_id"]]["bbox"], float) - o) <= 1))
        base = {"stem": st3[a["image_id"]], "ref": a["id"]}
        rows.append({**base, "cond": "T-A", "box": xyxy(o)})
        d = dby.get(base["stem"], [])
        v = B.iou_xywh([o], d)[0] if d else np.zeros(1)
        if v.max() >= 0.5:
            dv.append(v.max())
            rows.append({**base, "cond": "T-D", "box": xyxy(d[int(v.argmax())])})
        else:
            miss += 1
    info["T-A"] = {"n": len(tools), "hand_tool_seg_bbox_within_1px_of_mask_box": same, "rate": same / len(tools)}
    info["T-D"] = {"matched": len(dv), "tools_without_box": miss, "iou_with_mask_box": B.dist(dv), "source": str(B.DET_VAL.relative_to(B.PROJ)), "sha256": B.sha256(B.DET_VAL)}
    rows.sort(key=lambda r: r["stem"])
    info["file"] = dump("main", rows)
    B.write_json(B.REC / "prompts_main.json", info)
    print(json.dumps(info, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    {"trial": cmd_trial, "main": cmd_main}[sys.argv[1]]()
