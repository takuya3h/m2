"""地図を作り、検査する（SPEC 2.1・2.2 節、完了判定 c・d・i）。本体の .venv、CPU。

地図は (N, 5, 270, 480) の uint8（255 倍した値）。並びは pd_grasp の tool_L, tool_R, tool_B, hand_L, hand_R で、tool_B は常に 0（両手を使わない）。
N の並びは、検出の注釈の画像の id の順。検出器の側では、画像の大きさへ双線形で戻し、画像と同じ変換を掛け、1/255 を掛けてから面積の平均で特徴の段の大きさへ縮める。

    b_maps.py gt        正解の地図（gt4・gt_tool1）。術具は G3f の左手・右手だけ、手は HTS の hand_tool_seg の自分の手（hand_seg の読みとの違いも数える）
    b_maps.py pred      予測の地図（pred4・pred_hand・pred_merge）。b_infer.py と手の信号から
    b_maps.py views     学習の道具に渡す見取り（json）と、入れ替えの対応（P4-sh）
    b_maps.py check     覆い・左右の向き・IoU・両手が入っていないこと、と対照 → records/map_check.json
"""
from __future__ import annotations

import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402
import gmd_reads  # noqa: E402

sys.path.insert(0, str(C.M / "scripts"))
MAPS = C.S / "maps"
SHAPE = (270, 480)
W = 10
_g = {}


def pool4(m):
    """(1080, 1920) の 0〜1 → (270, 480) の uint8。"""
    return np.round(np.asarray(m, np.float32).reshape(270, 4, 480, 4).mean((1, 3)) * 255).clip(0, 255).astype(np.uint8)


def src(part):
    """フレームごとの正解の segmentation: 術具（左・右・両手）と、手の 2 つの読み（hand_tool_seg・hand_seg の自分の左・右）。"""
    out = {}
    g = C.load(C.GRASP_ANN / f"G3f_{part}.json")
    im = {i["id"]: i["stem"] for i in g["images"]}
    C.no_test(im.values())
    for s in im.values():
        out[s] = {}
    for a in g["annotations"]:
        out[im[a["image_id"]]].setdefault("tool_" + "LRB"[a["category_id"] - 1], []).append(a["segmentation"])
    have = {}
    for kind in ("hand_tool_seg", "hand_seg"):
        d = C.load(C.HTS / kind / f"{part}.json")
        im = {i["id"]: Path(i["file_name"]).stem for i in d["images"]}
        C.no_test(im.values())
        have[kind] = set(im[a["image_id"]] for a in d["annotations"])
        for a in d["annotations"]:
            if a["category_id"] <= 2:
                out.setdefault(im[a["image_id"]], {}).setdefault(f"{kind}_" + "LR"[a["category_id"] - 1], []).append(a["segmentation"])
    return out, set(C.load(C.GRASP_ANN / f"G3f_{part}.json")["images"][k]["stem"] for k in range(len(g["images"]))), have


def union(segs):
    from grasppilot.grasp_signals import decode
    m = np.zeros((1080, 1920), bool)
    for s in segs or []:
        m |= decode(s, 1080, 1920)
    return m


def _gt(k):
    s = _g["src"].get(_g["stems"][k], {})
    L, R, B = (union(s.get("tool_" + c)) for c in "LRB")
    hl, hr = (union(s.get("hand_tool_seg_" + c)) for c in "LR")
    al, ar = (union(s.get("hand_seg_" + c)) for c in "LR")
    a = np.zeros((5, *SHAPE), np.uint8)
    a[0], a[1], a[3], a[4] = pool4(L), pool4(R), pool4(hl), pool4(hr)
    np.load(MAPS / f"gt4_{_g['part']}.npy", mmap_mode="r+")[k] = a
    b = np.zeros((5, *SHAPE), np.uint8)
    b[0] = pool4(L | R)
    np.load(MAPS / f"gt_tool1_{_g['part']}.npy", mmap_mode="r+")[k] = b
    return int((B & ~(L | R)).sum()), int((hl != al).sum() + (hr != ar).sum())


def gt(part):
    stems = [i["stem"] for i in C.det_images(part)]
    sr, g3f, have = src(part)
    for n in ("gt4", "gt_tool1"):
        np.lib.format.open_memmap(MAPS / f"{n}_{part}.npy", mode="w+", dtype=np.uint8, shape=(len(stems), 5, *SHAPE)).flush()
    _g.update(src=sr, stems=stems, part=part)
    with Pool(W) as p:
        r = np.array(p.map(_gt, range(len(stems)), chunksize=16))
    rec = {"frames": len(stems), "frames_without_grasp_annotation": sum(s not in g3f for s in stems), "examples": [s for s in stems if s not in g3f][:3],
           "frames_without_hand_tool_seg": sum(s not in have["hand_tool_seg"] for s in stems), "frames_without_hand_seg": sum(s not in have["hand_seg"] for s in stems),
           "frames_where_two_hand_readings_differ": int((r[:, 1] > 0).sum()), "both_only_pixels_in_annotation": int(r[:, 0].sum()), "frames_with_both_label": int(sum("tool_B" in sr.get(s, {}) for s in stems)),
           "hand_reading_used": "hand_tool_seg（SPEC 1.3 節の表）"}
    C.write_json(C.O / f"records/gt_maps_{part}.json", rec)
    print(part, rec)


def pred(part):
    import torch
    stems = [i["stem"] for i in C.det_images(part)]
    row = {s: i for i, s in enumerate(stems)}
    N = len(stems)
    out = {n: np.lib.format.open_memmap(MAPS / f"{n}_{part}.npy", mode="w+", dtype=np.uint8, shape=(N, 5, *SHAPE)) for n in ("pred4", "pred_hand", "pred_merge")}
    seen = np.zeros(N, bool)
    parts = [C.S / f"grasp/{part}_{i}of{n}" for n in ((4,) if part == "train" else (1,)) for i in range(n)]
    for p in parts:
        ids = np.load(str(p) + ".npz")["frame_ids"]
        m = np.load(str(p) + "_tool.npy", mmap_mode="r")
        a = row[str(ids[0])]
        assert [str(x) for x in ids] == stems[a:a + len(ids)]
        out["pred4"][a:a + len(ids), 0:2] = m
        seen[a:a + len(ids)] = True
    assert seen.all()
    hs, n_sig = np.zeros(N, bool), 0
    for p in C.HAND_SIG[part]:
        idx = C.load(str(p) + "_hand_index.json")
        mm = np.memmap(str(p) + "_hand.u8", dtype=np.uint8, mode="r", shape=tuple(idx["shape"]))
        for k in range(0, len(idx["frames"]), 256):
            fr = [(j, row[f]) for j, f in enumerate(idx["frames"][k:k + 256]) if f in row]
            x = torch.from_numpy(np.asarray(mm[k:k + 256])).float()
            y = torch.nn.functional.avg_pool2d(x, 2).round().clamp(0, 255).to(torch.uint8).numpy()
            for j, r in fr:
                assert not hs[r]
                out["pred4"][r, 3:5] = y[j]
                hs[r] = True
    for k in range(0, N, 512):
        a = np.asarray(out["pred4"][k:k + 512])
        h = a.copy()
        h[:, :3] = 0
        out["pred_hand"][k:k + 512] = h
        g = np.zeros_like(a)
        g[:, 0], g[:, 3] = a[:, 0:2].max(1), a[:, 3:5].max(1)
        out["pred_merge"][k:k + 512] = g
    for v in out.values():
        v.flush()
    C.write_json(C.O / f"records/pred_maps_{part}.json", {"frames": N, "frames_with_tool_prediction_rows": int(seen.sum()), "frames_without_hand_signal": int((~hs).sum()), "hand_map_of_those_frames": 0})
    print(part, N, int((~hs).sum()))


KINDS = {"P4": "pred4", "P-hand": "pred_hand", "P-merge": "pred_merge", "G4": "gt4", "G-tool": "gt_tool1"}


def views():
    from stage2pilot.shuffle_signals import make_mapping, mapping_stats
    st = {p: [i["stem"] for i in C.det_images(p)] for p in ("train", "val")}
    for k, n in KINDS.items():
        for p in st:
            C.write_json(MAPS / f"view_{k}_{p}.json", {"maps": str(MAPS / f"{n}_{p}.npy"), "frame_ids": st[p], "mapping": None}, None)
    rec = {"tool": "scripts/stage2pilot/shuffle_signals.py の make_mapping（名前の昇順に並べて並べ替える。動画をまたぐ）", "seeds": {}}
    for s in C.SEEDS:
        rec["seeds"][s] = {}
        for p in st:
            mp = make_mapping(st[p], s)
            C.write_json(MAPS / f"view_P4-sh{s}_{p}.json", {"maps": str(MAPS / f"pred4_{p}.npy"), "frame_ids": st[p], "mapping": mp}, None)
            same = sum(a == b for a, b in mp.items())
            x = np.load(MAPS / f"pred4_{p}.npy", mmap_mode="r")
            pos = {f: i for i, f in enumerate(st[p])}
            import hashlib
            hh = {f: hashlib.md5(x[pos[f]].tobytes()).hexdigest() for f in st[p]} if s == 42 else _g["hh"][p]
            _g.setdefault("hh", {})[p] = hh
            rec["seeds"][s][p] = {**mapping_stats(mp), "frames_mapped_to_itself": same,
                                  "same_set_of_maps": sorted(hh[mp[f]] for f in st[p]) == sorted(hh.values()),
                                  "control_identity_mapped_to_itself": sum(a == b for a, b in {f: f for f in st[p]}.items())}
    C.write_json(C.O / "records/shuffle.json", rec)
    print(rec)


def _chk(k):
    p, g = _g["pred"][k], _g["gt"][k]
    pt, gb = p >= 128, g >= 128
    pf, gf = p.astype(np.float64) / 255, g.astype(np.float64) / 255
    # 重なり: 予測の 4 種類 × 正解の [左手, 右手, 左の術具, 右の術具]
    ov = np.array([[(pf[a] * gf[b]).sum() for b in (3, 4, 0, 1)] for a in (0, 1, 3, 4)])
    s = _g["src"].get(_g["stems"][k], {})
    L, R, B = (union(s.get("tool_" + c)) for c in "LRB")
    U = L | R
    cell = lambda m: m.reshape(270, 4, 480, 4).any((1, 3))          # noqa: E731
    on = (g[0] > 0) | (g[1] > 0)
    big = cell(U) & (U.reshape(270, 4, 480, 4).sum((1, 3)) >= 1)
    both_only = cell(B) & ~cell(U)
    ctl = np.maximum(pool4(U), pool4(B)) > 0
    return ((pt & gb).reshape(5, -1).sum(1), (pt | gb).reshape(5, -1).sum(1), ov, int((on != big).sum()), int((on & both_only).sum()), int((ctl & both_only).sum()),
            int((np.maximum(g[0], g[1]) != 0).sum()), int(both_only.sum()))


def check():
    rec = {"rule_iou": "予測 ≥ 128/255 と、正解の 4×4 の平均 ≥ 128/255 を 270×480 で比べ、全フレームの画素で IoU（scripts/grasppilot/g_signals.py の compare と同じ）",
           "rule_direction": "予測の地図の値 × 正解の mask の面積の割合 の、全フレームの和。正解は [左手, 右手, 左手が持つ術具, 右手が持つ術具]",
           "previous_tower_iou_val": {"tool_L": 0.512, "tool_R": 0.386, "tool_B": 0.283, "hand_L": 0.826, "hand_R": 0.846, "source": "tasks/T-2026-11-05-grasp-tower-rebuild/RESULT.md:46"}, "parts": {}}
    ok = True
    for part in ("train", "val"):
        stems = [i["stem"] for i in C.det_images(part)]
        P, Q = (np.load(MAPS / f"{n}_{part}.npy", mmap_mode="r") for n in ("pred4", "gt4"))
        assert P.shape == Q.shape == (C.PART_N[part], 5, *SHAPE)
        _g.update(pred=P, gt=Q, stems=stems, src=src(part)[0])
        with Pool(W) as p:
            r = p.map(_chk, range(len(stems)), chunksize=16)
        inter, uni = np.sum([x[0] for x in r], 0), np.sum([x[1] for x in r], 0)
        ov = np.sum([x[2] for x in r], 0)
        names = ["tool_L", "tool_R", "hand_L", "hand_R"]
        side = [0, 1, 0, 1]
        d = {}
        for a, n in enumerate(names):
            own, oth = ov[a][side[a]], ov[a][1 - side[a]]
            d[n] = {"overlap_with_hand_L": ov[a][0], "overlap_with_hand_R": ov[a][1], "overlap_with_tool_L": ov[a][2], "overlap_with_tool_R": ov[a][3], "ok_hand": bool(own > oth), "ok_tool": bool(ov[a][2 + side[a]] > ov[a][3 - side[a]])}
        sw = {n: bool(ov[a ^ 1][side[a]] > ov[a ^ 1][1 - side[a]]) for a, n in enumerate(names)}          # 左右の種類を入れ替えた写し
        q = {"frames": len(stems), "frames_in_map": int(P.shape[0]), "direction": d, "direction_ok": all(v["ok_hand"] and v["ok_tool"] for v in d.values()), "control_swapped_ok": sw,
             "iou": {n: float(inter[i] / max(uni[i], 1)) for i, n in enumerate(C.CHANNELS) if n != "tool_B"}, "tool_B_channel_max": [int(P[:, 2].max()), int(Q[:, 2].max())],
             "cells_where_gt_map_differs_from_union_of_left_right": sum(x[3] for x in r), "cells_of_both_only_in_gt_map": sum(x[4] for x in r), "control_both_added_cells_of_both_only": sum(x[5] for x in r),
             "cells_on_in_gt_tool_map": sum(x[6] for x in r), "cells_of_both_only": sum(x[7] for x in r), "blank_pred_tool_frames": int((P[:, :2].reshape(len(stems), -1).max(1) == 0).sum())}
        rec["parts"][part] = q
        ok &= q["direction_ok"] and not any(sw.values()) and q["cells_of_both_only_in_gt_map"] == 0 and q["cells_where_gt_map_differs_from_union_of_left_right"] == 0 and q["tool_B_channel_max"] == [0, 0]
        print(part, q)
    rec["G2"] = bool(ok)
    C.write_json(C.O / "records/map_check.json", rec)
    print("G2", ok)


if __name__ == "__main__":
    c = sys.argv[1]
    gmd_reads.install("b_maps_" + c)
    if c in ("gt", "pred"):
        for p in sys.argv[2].split(","):
            {"gt": gt, "pred": pred}[c](p)
    else:
        {"views": views, "check": check}[c]()
