"""追加 C の信号（ADDENDUM 4.2 節）を作る。本体の .venv、CPU。書く先は保存先の phase/signals/<条件>_{train,val}.npz、記録は oracle/c_signals.json。

材料は、交差適合なしの検出塔（確定の塔）の出力。train も同じ塔が自分の学習した動画に出した値（12-09 の契約の pred_noCF と同じ）。
- 対象の box: 上位 10 個（D0-INST-UQ の先頭 10 行）。教師は A-4 の T1（再判定 1 の教師）
- C1-vec   教師を上位 10 個からクラスごとに最大（15）。D1-L1 と D2 で使う
- C1-rt    D0-RT の作り方（クラス c ごとに、c の score が最大の query の［score × embedding］。同じ score なら先頭）で、score を教師に、query を上位 10 個に替えたもの（3840）
- C1-tok   D3-L2 の token の 15 クラスの score だけを教師に替えたもの（10 × 275）
- C2-vec   既存の D-GT。C2-tok は既存の D-GT-INST の one-hot と box に、embedding の所を 0 にして足したもの（最大 11 個、count で数を持つ）
- C2e-tok  今の token の embedding だけを 0 にしたもの
- C3-*     予測の score と、把持塔 G3x の予測の持つ手（score 0.5 以上。train は、その動画を学習していない半分の塔）
- C4-*     予測の score と、正解の持つ手。C5-* は正解の術具と、正解の持つ手
  持つ手は SPEC 2.2 節の対応づけ（mask を囲む長方形との IoU が最大で 0.5 以上）。C5 は術具の注釈の box に同じ対応づけを当てる
  HELD・SPLIT・HS は 12-15 の契約の sig_build.vectors（D0 と同じ集め方。上位 10 個の外の box は「なし」。両手は左手用と右手用の両方に入る）
  tokH は token の末尾に持つ手の 3 つの値を足す: 左 (1,0,0)・右 (0,1,0)・両手 (1,1,1)・なし (0,0,0)
- *-sh     C1・C2 はフレームとの対応だけの入れ替え（既存の mapping）。C3・C4・C5 は持つ手だけを、同じ part の別の box のものと入れ替え（default_rng(42).permutation）
- NOW-*    今の信号の写し（D0・D0-RT・D0-INST-UQ の先頭 10 行。12-09 の契約の pred_noCF と同じ値）。引数 now で作る。再現の確認で使う
- PGT      対照: 正解の工程の one-hot（既存の P-GT、9 工程）
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import o_common as O
from o_common import G, M

os.environ["GHP_STORE"] = str(O.STORE / "rc1")
sys.path.insert(0, str(G.ROOT / "experiments/analysis/grasp_hand_pipeline_a/tools"))
import a_measure as A  # noqa: E402
import sig_build as SB  # noqa: E402

SIG = O.STORE / "phase/signals"
SB.DET_JSON = {"val": [O.F18 / "final/pred_val_top300.json"], "train": [O.F18 / "final_recheck/pred_train_top300.json"]}
N_FRAMES = {"train": 9657, "val": 1515}
ONE = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], np.float32)      # なし・左・右・両手（状態を渡す形。sig_build.state_of が読む）
TOK3 = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 1]], np.float32)     # token に足す形


def sha(x):
    return hashlib.sha256(np.ascontiguousarray(x).tobytes()).hexdigest()


def load(name, part):
    with np.load(O.log_read(O.F18 / f"final/{name}_{part}.npz", f"{name}（確定の検出塔、{part}）")) as d:
        return [str(f) for f in d["frame_ids"]], d["x"].astype(np.float32), (d["count"] if "count" in d.files else None)


def pred_held(part):
    if part == "val":
        return O.held_from_npz(O.G3X / "signals/G3x_all_val.npz", "C-3 の把持の予測（val）")[1]
    rows = []
    for n, learn in (("G3x_H1_onH2_train", "H1"), ("G3x_H2_onH1_train", "H2")):
        ids, r = O.held_from_npz(O.G3X / f"signals/{n}.npz", f"C-3 の把持の予測（{n}）")
        assert not {G.video_of(f) for f in ids} & set(G.HALVES[learn]["learn"])
        rows += r
    return rows


def build(part):
    t0 = time.time()
    ann, held = G.load_ann(part), G.load_held(part)
    sid = M.stems_of(ann)
    frames, tok, _ = load("D0-INST-UQ", part)
    tok = tok[:, :O.K]
    assert len(frames) == N_FRAMES[part] and set(frames) == set(sid)
    img_ids = [sid[f] for f in frames]
    out, rec = {}, {"frames": len(frames), "videos": sorted({G.video_of(f) for f in frames})}
    for p in SB.DET_JSON[part]:
        O.log_read(p, f"確定の検出塔の上位 300 件（{part}）")
    det, boxes, wh, chk = SB.det_table(part, frames, tok, ann)
    d = {"frame_ids": np.asarray(frames), "tok": tok, "tok_bbox": boxes, **{f"det_{k}": v for k, v in det.items()}}
    rec["det_check"] = chk
    # C-1
    q, _, _ = A.teachers(boxes, img_ids, ann)
    q = q.astype(np.float32)
    emb = tok[..., O.NT + 4:]
    out["C1-vec"] = q.max(1)
    k = q.argmax(1)                                                            # (F, 15) 教師が 1 の先頭の box
    out["C1-rt"] = (out["C1-vec"][..., None] * np.take_along_axis(emb, k[..., None], 1)).reshape(len(q), -1)
    out["C1-tok"] = np.concatenate([q, tok[..., O.NT:]], -1)
    # C-2
    _, out["C2-vec"], _ = load("D-GT", part)
    _, gti, cnt = load("D-GT-INST", part)
    out["C2-tok"] = (np.concatenate([gti, np.zeros(gti.shape[:2] + (256,), np.float32)], -1), cnt)
    out["C2e-tok"] = np.concatenate([tok[..., :O.NT + 4], np.zeros_like(emb)], -1)
    # C-3・C-4
    rows = SB.frame_rows(d, tok[..., :O.NT].astype(np.float64))
    img10, box10 = np.repeat(img_ids, O.K), boxes.reshape(-1, 4)
    perm = np.random.default_rng(42).permutation(len(img10))
    labels = {}
    for c, h in (("C3", pred_held(part)), ("C4", held)):
        lab, _, tie = G.match(img10, box10, G.pool_from_held(h, sid))
        labels[c] = lab
        rec[c] = {"boxes": len(lab), "label": {O.HN[j]: int((lab == j).sum()) for j in range(4)}, "ties_with_different_label": tie}
        for tag, lb in (("", lab), ("-sh", lab[perm])):
            v = SB.vectors(rows, ONE[lb].reshape(len(frames), O.K, 3))
            if c == "C3" and not tag:
                _, d0, _ = load("D0", part)
                rec["D0r_equals_D0"] = bool(np.array_equal(v["D0r"], d0))
            for n in ("HELD", "SPLIT", "HS"):
                out[f"{c}-{n}{tag}"] = v[n]
            out[f"{c}-tokH{tag}"] = np.concatenate([tok, TOK3[lb].reshape(len(frames), O.K, 3)], -1)
        rec[c]["shuffle"] = {"multiset_equal": sha(np.sort(lab)) == sha(np.sort(lab[perm])), "changed": int((lab != lab[perm]).sum())}
    rec["C3_vs_C4_table"] = A.table44(labels["C4"], labels["C3"], np.arange(len(img10)))
    # C-5
    by = G.by_image(np.array([a["image_id"] for a in ann["annotations"]]))
    abox = np.array([a["bbox"] for a in ann["annotations"]], dtype=np.float64)
    acat = np.array([a["category_id"] for a in ann["annotations"]])
    alab, _, tie = G.match(np.array([a["image_id"] for a in ann["annotations"]]), abox, G.pool_from_held(held, sid))
    fi, ki, ai = [], [], []
    for f, i in enumerate(img_ids):
        r = by.get(i, [])
        assert len(r) == cnt[f]
        fi += [f] * len(r)
        ki += range(len(r))
        ai += list(r)
    ai = np.array(ai)
    cx = np.stack([(abox[:, 0] + abox[:, 2] / 2) / O.W, (abox[:, 1] + abox[:, 3] / 2) / O.H, abox[:, 2] / O.W, abox[:, 3] / O.H], -1)
    assert (gti[fi, ki, :O.NT].argmax(-1) == acat[ai]).all() and np.abs(gti[fi, ki, O.NT:] - cx[ai]).max() < 1e-5
    lab = alab[ai]
    p2 = np.random.default_rng(42).permutation(len(lab))
    noann = set(sid) - {i["stem"] for i in G.read_json(G.GRASP / f"G3f_{part}.json", f"把持の正解の画像の一覧（{part}）")["images"]}
    rec["C5"] = {"tools": len(lab), "label": {O.HN[j]: int((lab == j).sum()) for j in range(4)}, "ties_with_different_label": tie,
                 "shuffle": {"multiset_equal": sha(np.sort(lab)) == sha(np.sort(lab[p2])), "changed": int((lab != lab[p2]).sum())}}
    rec["frames_without_grasp_annotation"] = {"frames": len(noann), "top10_boxes": len(noann) * O.K, "tools": int(sum(cnt[f] for f, s in enumerate(frames) if s in noann))}
    for tag, lb in (("", lab), ("-sh", lab[p2])):
        v = {n: np.zeros((len(frames), O.NT), np.float32) for n in "LRNH"}
        for n, sel in (("L", (lb == G.LEFT) | (lb == G.BOTH)), ("R", (lb == G.RIGHT) | (lb == G.BOTH)), ("N", lb == G.NONE), ("H", lb != G.NONE)):
            v[n][np.array(fi)[sel], acat[ai][sel]] = 1
        out[f"C5-HELD{tag}"], out[f"C5-SPLIT{tag}"], out[f"C5-HS{tag}"] = v["H"], np.concatenate([v["H"], v["N"]], 1), np.concatenate([v["L"], v["R"], v["N"]], 1)
        t3 = np.zeros(gti.shape[:2] + (3,), np.float32)
        t3[fi, ki] = TOK3[lb]
        out[f"C5-tokH{tag}"] = (np.concatenate([out["C2-tok"][0], t3], -1), cnt)
    _, out["PGT"], _ = load("P-GT", part)
    # フレームの入れ替え
    mp = G.read_json(O.SHUF / f"mapping_{part}.json", f"フレームの入れ替えの対応表（{part}）")["mapping"]
    ix = {f: i for i, f in enumerate(frames)}
    src = np.array([ix[mp[f]] for f in frames])
    assert sorted(src) == list(range(len(frames)))
    rec["frame_shuffle"] = {"source_frame_changed": int((src != np.arange(len(src))).sum()), "saved_D0_shuffle_reproduced":
                            bool(np.array_equal(load("D0", part)[1][src], np.load(O.SHUF / f"D0_{part}.npz")["x"]))}
    for n in ("C1-vec", "C1-rt", "C1-tok", "C2-vec", "C2-tok"):
        out[f"{n}-sh"] = tuple(x[src] for x in out[n]) if isinstance(out[n], tuple) else out[n][src]
    rec["files"] = {}
    for n, x in out.items():
        x, c = x if isinstance(x, tuple) else (x, None)
        assert np.isfinite(x).all() and len(x) == len(frames)
        path = SIG / f"{n}_{part}.npz"
        np.savez(path, frame_ids=np.asarray(frames), x=x.astype(np.float32), **({} if c is None else {"count": c}))
        rec["files"][n] = {"shape": list(x.shape), "sha256": G.sha256(path), "frames_nonzero": int((x.reshape(len(x), -1) != 0).any(1).sum())}
    rec["seconds"] = round(time.time() - t0)
    return part, rec


def now():
    rec = {}
    for part in N_FRAMES:
        for n, src in (("NOW-vec", "D0"), ("NOW-rt", "D0-RT"), ("NOW-tok", "D0-INST-UQ")):
            frames, x, _ = load(src, part)
            x = x[:, :O.K] if x.ndim == 3 else x
            path = SIG / f"{n}_{part}.npz"
            np.savez(path, frame_ids=np.asarray(frames), x=x)
            rec[f"{n}_{part}"] = {"source": src, "shape": list(x.shape), "sha256": G.sha256(path)}
    G.write_json(O.ORACLE / "c_signals_now.json", {"task_id": G.TASK, "files": rec})


if __name__ == "__main__":
    SIG.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["now"]:
        now()
        sys.exit()
    with ProcessPoolExecutor(2) as ex:
        rec = dict(ex.map(build, ("train", "val")))
    G.write_json(O.ORACLE / "c_signals.json", {"task_id": G.TASK, "parts": rec})
    for p, r in rec.items():
        print(p, json.dumps({k: v for k, v in r.items() if k != "files"}, ensure_ascii=False))
        print({n: v["shape"] for n, v in r["files"].items()})
