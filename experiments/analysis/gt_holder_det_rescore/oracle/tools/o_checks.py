"""追加の測定の確認（ADDENDUM 6 章の p・q の対照）。本体の .venv、CPU。信号を作った道具とは別の書き方で、注釈から作り直して照合する。

    o_checks.py frames      p: C-1・C-2・C-4・C-5 の信号のフレームの集合、test の動画が 0、注釈から作り直した値との一致。
                            対照: 1 フレームの正解を書き換えた写しで違いが出る。動画 04 のフレームを混ぜた写しで検査が落ちる
    o_checks.py infer       A-1: 当て直した把持の予測が、保存済みの予測（両手のフレームを外した 1,338 フレーム、同じ epoch）と一致するか
    o_checks.py rt          C-1 の D1-L2: 同じ作り方に、教師の代わりに今の score を入れると、既存の D0-RT になるか（クラスの score の最大が上位 10 個に在る所）
"""
from __future__ import annotations

import copy
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import o_common as O
from o_common import G

SIG = O.STORE / "phase/signals"
VIDEOS = {"train": sorted(G.TRAIN_V), "val": sorted(G.VAL_V)}


def iou1(a, b):
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / (a[2] * a[3] + b[2] * b[3] - w * h)


def nearest(box, cands):
    """IoU が最大（0.5 以上）の相手の番号。無ければ None。"""
    v = [iou1(box, c) for c in cands]
    if not v or max(v) < 0.5:
        return None
    return v.index(max(v))


def frame_table(part):
    """フレーム → 術具の注釈 [(クラス, box)]、把持の正解 [(手, mask を囲む長方形)]。"""
    ann, held = G.load_ann(part), G.load_held(part)
    fr = {i["stem"] if "stem" in i else i["file_name"].rsplit("/", 1)[-1].rsplit(".", 1)[0]: {"id": i["id"], "tools": [], "held": []} for i in ann["images"]}
    by = {v["id"]: v for v in fr.values()}
    for a in ann["annotations"]:
        by[a["image_id"]]["tools"].append((a["category_id"], tuple(map(float, a["bbox"]))))
    for h in held:
        fr[h["stem"]]["held"].append((h["side"], tuple(map(float, h["maskbox"]))))
    return fr


def state(box, held):
    j = nearest(box, [h[1] for h in held])
    return "なし" if j is None else held[j][0]


def expect(f, dets):
    """1 フレームの、作り直した信号。dets は (score の順の) [(クラス, score, box)]。"""
    out = {}
    top = []
    for _, _, b in dets:
        if b not in top:
            top.append(b)
        if len(top) == 10:
            break
    tools = f["tools"]
    teach = np.zeros((10, 15))
    for k, b in enumerate(top):
        j = nearest(b, [t[1] for t in tools])
        if j is not None:
            teach[k, tools[j][0]] = 1
    out["C1-vec"], out["C1-tok"] = teach.max(0), teach
    out["C2-vec"] = np.array([float(any(t[0] == c for t in tools)) for c in range(15)])
    st = {b: state(b, f["held"]) for b in top}
    for tag, items in (("C4", [(c, s, st.get(b, "なし")) for c, s, b in dets]), ("C5", [(c, 1.0, state(b, f["held"])) for c, b in tools])):
        v = {n: np.zeros(15) for n in ("左", "右", "なし", "持つ")}
        for c, s, h in items:
            for n in {"左": ("左", "持つ"), "右": ("右", "持つ"), "両手": ("左", "右", "持つ"), "なし": ("なし",)}[h]:
                v[n][c] = max(v[n][c], s)
        out[f"{tag}-HELD"], out[f"{tag}-SPLIT"] = v["持つ"], np.r_[v["持つ"], v["なし"]]
        out[f"{tag}-HS"] = np.r_[v["左"], v["右"], v["なし"]]
    three = {"左": (1, 0, 0), "右": (0, 1, 0), "両手": (1, 1, 1), "なし": (0, 0, 0)}
    out["C4-tokH"] = np.array([three[st[b]] for b in top], dtype=float)
    out["C5-tokH"] = np.array([[c, *three[state(b, f["held"])]] for c, b in sorted(tools)], dtype=float).reshape(-1, 4)
    return out


def saved(name, x, count, i):
    if name == "C1-tok":
        return x[i][:, :15]
    if name == "C4-tokH":
        return x[i][:, -3:]
    if name == "C5-tokH":
        r = x[i][:int(count[i])]
        assert not x[i][int(count[i]):].any()
        return np.c_[r[:, :15].argmax(1), r[:, -3:]]
    return x[i]


def same(name, a, b):
    if name == "C5-tokH":                                  # 注釈の並びは問わない
        a, b = (np.array(sorted(map(tuple, v))).reshape(-1, 4) for v in (a, b))
    return a.shape == b.shape and bool(np.abs(a - b).max(initial=0) < 1e-6)


def set_check(frames, part, ref):
    vids = sorted({f.split("_")[0] for f in frames})
    if set(vids) & set(G.TEST_V):
        raise SystemExit(f"test の動画がある: {sorted(set(vids) & set(G.TEST_V))}")
    return {"frames": len(frames), "unique": len(set(frames)), "equal_to_split": set(frames) == set(ref) and len(frames) == len(ref), "videos_equal": vids == VIDEOS[part]}


NAMES = ["C1-vec", "C1-tok", "C2-vec", "C4-HELD", "C4-SPLIT", "C4-HS", "C4-tokH", "C5-HELD", "C5-SPLIT", "C5-HS", "C5-tokH"]


def one(part):
    fr = frame_table(part)
    sub = "final" if part == "val" else "final_recheck"
    P = G.load_pred(O.F18 / f"{sub}/pred_{part}_top300.json", f"確定の検出塔の上位 300 件（{part}）")
    o = np.lexsort((np.arange(len(P["score"])), -P["score"], P["image_id"]))
    P = {k: P[k][o] for k in ("image_id", "category_id", "score", "bbox")}
    sig = {n: dict(np.load(SIG / f"{n}_{part}.npz")) for n in NAMES}
    sets, res = {}, {n: 0 for n in NAMES}
    for p in sorted(SIG.glob(f"C[1245]*_{part}.npz")):
        with np.load(p) as z:
            sets[p.name] = set_check([str(x) for x in z["frame_ids"]], part, fr)
    frames = [str(x) for x in sig["C5-HS"]["frame_ids"]]
    exp1 = None
    for i, s in enumerate(frames):
        f = fr[s]
        a, b = np.searchsorted(P["image_id"], [f["id"], f["id"] + 1])
        dets = [(int(c), float(v), tuple(x)) for c, v, x in zip(P["category_id"][a:b], P["score"][a:b], P["bbox"][a:b].tolist())]
        e = expect(f, dets)
        for n in NAMES:
            res[n] += not same(n, e[n], saved(n, sig[n]["x"], sig[n].get("count"), i))
        if exp1 is None and len(f["held"]) == 2 and {h[0] for h in f["held"]} == {"左", "右"} and all(nearest(h[1], [t[1] for t in f["tools"]]) is not None for h in f["held"]):
            exp1 = (i, s, dets)
    # 対照: 1 フレームの正解を書き換えた写し（術具 1 個のクラスを替え、片方の手の左右を替え、もう片方の手を消す）
    i, s, dets = exp1
    g = copy.deepcopy(fr[s])
    g["tools"][0] = ((g["tools"][0][0] + 1) % 15, g["tools"][0][1])
    g["held"] = [("右" if h == "左" else "左", b) for h, b in g["held"][:1]]
    e = expect(g, dets)
    ctl = {n: not same(n, e[n], saved(n, sig[n]["x"], sig[n].get("count"), i)) for n in NAMES}
    try:
        set_check([*frames[:-1], "04_1_0001"], part, fr)
        ctl04 = "落ちなかった"
    except SystemExit as err:
        ctl04 = f"落ちた: {err}"
    return part, {"files": len(sets), "all_sets_equal": all(v["equal_to_split"] and v["videos_equal"] and v["unique"] == v["frames"] for v in sets.values()),
                  "frames": sorted({v["frames"] for v in sets.values()}), "frames_compared": len(frames), "frames_different": res,
                  "control_changed_frame": {"frame": s, "difference_found": ctl}, "control_video04": ctl04}


def infer_one(a):
    from pycocotools import mask as MK
    n, ep = a
    im = {i["id"]: i["stem"] for i in G.read_json(O.GTM / "ann/lr_withextra/G2b_val.json", "2 クラスの把持塔の val の画像の番号")["images"]}
    d = G.read_json(O.GTM / f"ckpt/ght15_gtmlr_G0_{n}_lowlr/preds_ep{ep:02d}.json", f"保存済みの把持の予測（{n} epoch {ep}）")["results"]["main"]
    old = {}
    for r in d:
        if r["score"] >= O.SCORE_MIN:
            b = MK.toBbox({"size": r["segmentation"]["size"], "counts": r["segmentation"]["counts"].encode()})
            old.setdefault(im[r["image_id"]], []).append((G.SIDES[r["category_id"] - 1], r["score"], *map(float, b)))
    new = {}
    for h in O.held_from_npz(O.STORE / f"grasp_val/{n}.npz", f"A-1 の把持の予測（{n}）")[1]:
        new.setdefault(h["stem"], []).append((h["side"], h["score"], *h["maskbox"]))
    bad, worst_s, worst_b = 0, 0.0, 0.0
    for s in im.values():
        a, b = sorted(old.get(s, [])), sorted(new.get(s, []))
        if [x[0] for x in a] != [x[0] for x in b]:
            bad += 1
            continue
        for x, y in zip(a, b):
            worst_s, worst_b = max(worst_s, abs(x[1] - y[1])), max(worst_b, *(abs(u - v) for u, v in zip(x[2:], y[2:])))
    return n, {"epoch": ep, "frames": len(im), "predictions_saved": sum(map(len, old.values())), "predictions_new_same_frames": sum(len(new.get(s, [])) for s in im.values()),
               "frames_label_or_count_differ": bad, "max_abs_score_diff": worst_s, "max_abs_box_diff_px": worst_b}


def rt():
    out = {}
    for part in ("train", "val"):
        z = {n: np.load(O.log_read(O.F18 / f"final/{n}_{part}.npz", f"{n}（{part}）"))["x"] for n in ("D0-INST-UQ", "D0-RT", "D0")}
        t = z["D0-INST-UQ"][:, :10]
        p, e = t[..., :15], t[..., 19:]
        mine = p.max(1)[..., None] * np.take_along_axis(e, p.argmax(1)[..., None], 1)
        old = z["D0-RT"].reshape(mine.shape)
        d = np.abs(mine - old).max(-1)
        m = np.abs(p.max(1) - z["D0"]) < 1e-7                # そのクラスの最大の score が上位 10 個に在る（フレーム, クラス）
        out[part] = {"pairs": int(m.size), "max_in_top10": int(m.sum()), "equal_1e-5": int((d[m] < 1e-5).sum()), "max_abs_diff_in_top10": float(d[m].max()), "max_score_where_not_in_top10": float(z["D0"][~m].max())}
    G.write_json(O.ORACLE / "check_rt.json", {"task_id": G.TASK, "parts": out})
    print(json.dumps(out, ensure_ascii=False, indent=1))


def infer():
    with ProcessPoolExecutor(3) as ex:
        r = dict(ex.map(infer_one, (("seed42", 5), ("seed43", 6), ("seed44", 6))))
    G.write_json(O.ORACLE / "a/check_infer.json", {"task_id": G.TASK, "seeds": r})
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if sys.argv[1] in ("infer", "rt"):
        {"infer": infer, "rt": rt}[sys.argv[1]]()
        sys.exit(0)
    with ProcessPoolExecutor(2) as ex:
        r = dict(ex.map(one, ("train", "val")))
    G.write_json(O.ORACLE / "check_frames.json", {"task_id": G.TASK, "parts": r})
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(0)
