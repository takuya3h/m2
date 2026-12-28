"""段階 0c: 把持塔の特徴から、持たれた術具のクラスを当てられるか（SPEC 2.3 の 0c）。本体の .venv。GPU は使わない（CPU で足りる大きさ）。

    s0c.py data    対象と教師を作る → 保存先 grasp/s0c.npz
    s0c.py fit     大きさと長さを train の動画の leave-one-video-out で決め、val で測る → s0/s0c.json

- 対象: 把持塔の予測（score 0.5 以上）のうち、mask を囲む長方形と術具の注釈の bounding box の IoU が 0.5 以上（IoU が最大の注釈）のもの。同じ注釈に複数が当たれば score の最も高い 1 つ（件数は予測の単位でも書く）
- 入力: decoder の最後の query の embedding（256）＋ mask の内側で平均した mask_features（256）。train の平均と標準偏差で割る
- 検出塔の側: その注釈に、score 0.05 以上の予測のうち IoU が最大（0.5 以上）の bounding box の、最も score の高いクラス（同じ IoU なら score の高い方。gt_holder_det_rescore の混同の数え方と同じ）
- 対照: 検出塔自身の decoder の embedding（保存済みの D0-INST-UQ。重複しない query の上位 11 個のうち、注釈との IoU が最大（0.5 以上）のもの）、train の教師を入れ替えたもの
- 重み: 1 / クラスの数 × 1 / 動画の数（平均が 1 になるように割り、10 で頭打ち）
"""
from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402
import gmd_reads  # noqa: E402

SIG = C.PILOT / "T-2026-10-18-stage2-pilot-folda/signals/final"
DNOW = C.PILOT / "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/identity/plain_val_preds.json.gz"
PAIRS = [("Needle Holders", "Scissors"), ("Bipolar Forceps", "Scissors"), ("Skewer", "Scalpel")]
OUT = C.S / "grasp/s0c.npz"
GRID = [(h, wd) for h in (0, 256) for wd in (1e-4, 1e-2)]          # h = 0 は線形
EPOCHS = [2, 5, 10, 20, 40]


def iou(a, b):
    """xyxy の組どうしの IoU。"""
    x0, y0 = np.maximum(a[:, None, 0], b[None, :, 0]), np.maximum(a[:, None, 1], b[None, :, 1])
    x1, y1 = np.minimum(a[:, None, 2], b[None, :, 2]), np.minimum(a[:, None, 3], b[None, :, 3])
    i = np.clip(x1 - x0, 0, None) * np.clip(y1 - y0, 0, None)
    ar = lambda v: (v[:, 2] - v[:, 0]) * (v[:, 3] - v[:, 1])          # noqa: E731
    return i / np.maximum(ar(a)[:, None] + ar(b)[None] - i, 1e-9)


def xyxy(b):
    b = np.asarray(b, np.float64).reshape(-1, 4)
    return np.concatenate([b[:, :2], b[:, :2] + b[:, 2:]], 1)


def data():
    import collections
    import gzip
    import json
    save = {}
    for part in ("train", "val"):
        d = C.load(C.ANN / f"instances_{part}.json")
        st = {i["id"]: Path(i["file_name"]).stem for i in d["images"]}
        C.no_test(st.values())
        by = collections.defaultdict(list)
        for a in d["annotations"]:
            by[st[a["image_id"]]].append(a)
        uq = np.load(SIG / f"D0-INST-UQ_{part}.npz")
        ux, ur = uq["x"], {str(f): i for i, f in enumerate(uq["frame_ids"])}
        dn = collections.defaultdict(list)
        if part == "val":
            for r in json.loads(gzip.open(DNOW, "rt").read()):
                if r["score"] >= 0.05:
                    dn[st[r["image_id"]]].append(r)
        rows = collections.defaultdict(list)
        n = collections.Counter()
        for p in [C.S / f"grasp/train_{i}of4" for i in range(4)] if part == "train" else [C.S / "grasp/val_0of1"]:
            z, f = np.load(str(p) + ".npz"), np.load(str(p) + "_feat.npz")
            box, sc, ids, lab = z["boxes"], z["scores"], [str(x) for x in z["frame_ids"]], z["labels"]
            fr, rk, em, ft = f["frame"], f["rank"], f["emb"], f["feat"]
            best = {}
            for j in range(len(fr)):
                s = ids[fr[j]]
                n["予測（0.5 以上）"] += 1
                if not by[s]:
                    continue
                v = iou(box[fr[j], rk[j]][None].astype(np.float64) * [1920, 1080, 1920, 1080], xyxy([a["bbox"] for a in by[s]]))[0]
                k = int(v.argmax())
                if v[k] < 0.5:
                    continue
                n["注釈に当たった予測"] += 1
                q = (s, k)
                if q not in best or sc[fr[j], rk[j]] > best[q][0]:
                    best[q] = (sc[fr[j], rk[j]], j)
            for (s, k), (_, j) in sorted(best.items()):
                a = by[s][k]
                b = xyxy([a["bbox"]])
                rows["x"].append(np.concatenate([em[j], ft[j]]))
                rows["y"].append(a["category_id"])
                rows["video"].append(int(C.video_of(s)))
                rows["side"].append(lab[fr[j], rk[j]])
                u = ux[ur[s]]
                c = u[:, 15:19] * [1920, 1080, 1920, 1080]
                v = iou(np.concatenate([c[:, :2] - c[:, 2:] / 2, c[:, :2] + c[:, 2:] / 2], 1), b)[:, 0]
                m = int(v.argmax())
                rows["ok_det"].append(v[m] >= 0.5)
                rows["xd"].append(u[m, 19:])
                top = -1
                if dn[s]:
                    w = iou(xyxy([r["bbox"] for r in dn[s]]), b)[:, 0]
                    if w.max() >= 0.5:
                        top = max((r["score"], r["category_id"]) for r, x in zip(dn[s], w) if x == w.max())[1]
                rows["det"].append(top)
        for k, v in rows.items():
            save[f"{part}_{k}"] = np.asarray(v)
        n["対象（注釈の単位）"] = len(rows["y"])
        save[f"{part}_n"] = np.asarray([f"{k}={v}" for k, v in n.items()])
        print(part, dict(n), "検出塔の embedding が在る", int(np.sum(rows["ok_det"])), "検出塔の box なし", int((np.asarray(rows["det"]) < 0).sum()) if part == "val" else "")
    np.savez(OUT, **save)


def fit(x, y, v, hidden, wd, epochs, seed, xs):
    """学習し、epochs の各時点での xs の予測クラスを返す。"""
    import torch
    torch.set_num_threads(2)
    torch.manual_seed(seed)
    mu, sd = x.mean(0), x.std(0) + 1e-6
    X, Y = torch.from_numpy(((x - mu) / sd).astype(np.float32)), torch.from_numpy(y.astype(np.int64))
    nc, nv = np.bincount(y, minlength=15), np.bincount(v)
    w = 1.0 / nc[y] / nv[v]
    w = np.minimum(w / w.mean(), 10)
    w = torch.from_numpy((w / w.mean()).astype(np.float32))
    d = X.shape[1]
    net = torch.nn.Linear(d, 15) if not hidden else torch.nn.Sequential(torch.nn.Linear(d, hidden), torch.nn.ReLU(), torch.nn.Dropout(0.2), torch.nn.Linear(hidden, 15))
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=wd)
    T = [torch.from_numpy(((t - mu) / sd).astype(np.float32)) for t in xs]
    out = {}
    for e in range(1, max(epochs) + 1):
        net.train()
        for b in torch.randperm(len(X)).split(256):
            loss = (torch.nn.functional.cross_entropy(net(X[b]), Y[b], reduction="none") * w[b]).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
        if e in epochs:
            net.eval()
            with torch.no_grad():
                out[e] = [net(t).argmax(1).numpy() for t in T]
    return out


def _lovo(a):
    kind, h, wd, vid = a
    z = np.load(OUT)
    x, y, v = z["train_x" if kind == "grasp" else "train_xd"], z["train_y"], z["train_video"]
    ok = np.ones(len(y), bool) if kind == "grasp" else z["train_ok_det"]
    tr, te = ok & (v != vid), ok & (v == vid)
    r = fit(x[tr], y[tr], v[tr], h, wd, EPOCHS, 0, [x[te]])
    return a, {e: (int((p[0] == y[te]).sum()), int(te.sum())) for e, p in r.items()}


def _final(a):
    kind, h, wd, e, seed = a
    z = np.load(OUT)
    k = "x" if kind != "det" else "xd"
    x, y, v = z["train_" + k], z["train_y"].copy(), z["train_video"]
    ok = np.ones(len(y), bool) if kind != "det" else z["train_ok_det"]
    if kind == "shuffled":
        y = np.random.default_rng(seed).permutation(y)
    return a, fit(x[ok], y[ok], v[ok], h, wd, [e], seed, [z["val_" + k]])[e][0]


def run():
    names = [c["name"] for c in sorted(C.load(C.ANN / "instances_val.json")["categories"], key=lambda c: c["id"])]
    z = np.load(OUT)
    vids = sorted(set(z["train_video"].tolist()))
    with ProcessPoolExecutor(7) as ex:
        lo = list(ex.map(_lovo, [(k, h, wd, v) for k in ("grasp", "det") for h, wd in GRID for v in vids]))
        cv, best = {}, {}
        for k in ("grasp", "det"):
            cv[k] = {}
            for h, wd in GRID:
                for e in EPOCHS:
                    r = [q[e] for (kk, hh, ww, _), q in lo if (kk, hh, ww) == (k, h, wd)]
                    cv[k][f"hidden{h}_wd{wd}_ep{e}"] = sum(a for a, _ in r) / sum(b for _, b in r)
            m = max(cv[k], key=lambda q: cv[k][q])
            best[k] = m
        cfg = {k: next((h, wd, e) for h, wd in GRID for e in EPOCHS if f"hidden{h}_wd{wd}_ep{e}" == best[k]) for k in best}
        fin = dict(ex.map(_final, [(k, *cfg["det" if k == "det" else "grasp"], s) for k in ("grasp", "det", "shuffled") for s in range(3)]))
    y, det, okd = z["val_y"], z["val_det"], z["val_ok_det"]
    n = {"detector_correct": det == y, "detector_wrong": (det != y) & (det >= 0), "no_detector_box": det < 0}
    for a, b in PAIRS:
        i, j = names.index(a), names.index(b)
        n[f"pair {a}–{b}: 間違えたもの"] = ((y == i) & (det == j)) | ((y == j) & (det == i))
        n[f"pair {a}–{b}: 正しいもの"] = ((y == i) | (y == j)) & (det == y)
    res = {}
    for k in ("grasp", "det", "shuffled"):
        P = [p for a, p in fin.items() if a[0] == k]
        base = okd if k == "det" else np.ones(len(y), bool)
        res[k] = {g: {"n": int((m & base).sum()), "acc": None if not (m & base).any() else float(np.mean([(p == y)[m & base].mean() for p in P])), "acc_seeds": [None if not (m & base).any() else float((p == y)[m & base].mean()) for p in P]} for g, m in {"all": np.ones(len(y), bool), **n}.items()}
        if k == "grasp":
            res["grasp_on_frames_with_det_embedding"] = {g: {"n": int((m & okd).sum()), "acc": None if not (m & okd).any() else float(np.mean([(p == y)[m & okd].mean() for p in P]))} for g, m in {"all": np.ones(len(y), bool), **n}.items()}
            by = {c: {"n": int((y == i).sum()), "wrong_n": int((n["detector_wrong"] & (y == i)).sum()), "acc": float(np.mean([(p == y)[y == i].mean() for p in P])) if (y == i).any() else None} for i, c in enumerate(names)}
    a, b = res["grasp"]["detector_correct"]["acc"], res["grasp"]["detector_wrong"]["acc"]
    out = {"task_id": C.TASK, "counts": {p: z[f"{p}_n"].tolist() for p in ("train", "val")}, "lovo_accuracy": cv, "chosen": best, "val": res, "val_by_class_grasp": by,
           "rule": "検出塔が正しいもので 0.95 以上、かつ、間違えたもので 0.3 以上", "candidate": bool(a >= 0.95 and b >= 0.3), "label": "次の実験の候補" if a >= 0.95 and b >= 0.3 else "候補にしない",
           "control_shuffled_lower": bool(res["shuffled"]["all"]["acc"] < res["grasp"]["all"]["acc"])}
    C.write_json(C.O / "s0/s0c.json", out)
    print(best, {k: round(cv[k][best[k]], 4) for k in best})
    for k, r in res.items():
        print(k, {g: (v["n"], None if v["acc"] is None else round(v["acc"], 4)) for g, v in r.items()})
    print(out["label"])


if __name__ == "__main__":
    gmd_reads.install("s0c_" + sys.argv[1])
    {"data": data, "fit": run}[sys.argv[1]]()
