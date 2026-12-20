"""「手」の 1 クラスの検出に付ける、クラスを決める部分（SPEC §4.3）。本体の .venv。

    P1  bounding box ごとの embedding と、bounding box の位置と大きさ（中心 x・y、幅、高さを画像の大きさで割った値と、幅と高さの対数）→ MLP
    P2  P1 と同じ入力を、同じフレームの bounding box すべてについてまとめて受け取る → transformer encoder 2 層。
        注意の相手は、得点 0.05 以上の bounding box だけ（それより低いものも、分類はする）
どちらも「左か右か」と「自分か他者か」の 2 つを出し、4 クラスの確率は積にする。検出のモデルは動かさない。
学習: 検出のモデルが学習のフレームで出した得点 0.05 以上の予測のうち、最も重なる人の bounding box と IoU 0.5 以上のもの。label はその正解のクラス。
4 クラスの採点: 確率の最も高いクラスを付け、score は検出の score とその確率の積。epoch は val の 4 クラスの bounding box の AP で選ぶ（最後の epoch の値も残す）。

    hmm_cls.py --run-dir <1 クラスの検出の run> [--epochs 30]"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_box_sam3_probe/tools"))
import hbs_common as B  # noqa: E402

KEY = 0.05


def geom(box):
    cx, cy, w, h = (box[:, 0] + box[:, 2]) / 2 / C.W, (box[:, 1] + box[:, 3]) / 2 / C.H, (box[:, 2] - box[:, 0]) / C.W, (box[:, 3] - box[:, 1]) / C.H
    return np.stack([cx, cy, w, h, np.log(np.clip(w, 1e-4, None)), np.log(np.clip(h, 1e-4, None))], 1).astype(np.float32)


class P1(nn.Module):
    def __init__(self, d_in, d=256):
        super().__init__()
        self.net = nn.Sequential(nn.LayerNorm(d_in), nn.Linear(d_in, d), nn.GELU(), nn.Dropout(0.1), nn.Linear(d, d), nn.GELU(), nn.Dropout(0.1), nn.Linear(d, 2))

    def forward(self, x, key, pad):
        return self.net(x)


class P2(nn.Module):
    def __init__(self, d_in, d=256):
        super().__init__()
        self.inp = nn.Sequential(nn.LayerNorm(d_in), nn.Linear(d_in, d))
        self.enc = nn.ModuleList(nn.TransformerEncoderLayer(d, 4, 512, 0.1, "gelu", batch_first=True, norm_first=True) for _ in range(2))
        self.out = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, 2))

    def forward(self, x, key, pad):
        """key (B, N): 注意の相手にしてよいもの。自分自身には、いつも注意できる。"""
        n = x.shape[1]
        block = (~key)[:, None, :].expand(-1, n, -1) & ~torch.eye(n, dtype=torch.bool, device=x.device)[None]
        m = block.repeat_interleave(4, 0)
        x = self.inp(x)
        for e in self.enc:
            x = e(x, src_mask=m)
        return self.out(x)


def frames(npz, gt=None):
    d = np.load(npz)
    ids, st = np.unique(d["image_id"], return_index=True)
    ed = [*st[1:], len(d["image_id"])]
    emb, box, sc = d["emb"], d["box"], d["score"]
    out = []
    for i, a, b in zip(ids.tolist(), st, ed):
        r = {"id": i, "x": np.concatenate([emb[a:b].astype(np.float32), geom(box[a:b])], 1), "box": box[a:b], "score": sc[a:b]}
        if gt is not None:
            g = gt.get(i, [])
            y = np.full(b - a, -1, np.int64)
            if g:
                p = np.concatenate([box[a:b, :2], box[a:b, 2:] - box[a:b, :2]], 1)
                u = B.iou_xywh(p, [x["bbox"] for x in g])
                j = u.argmax(1)
                ok = u[np.arange(b - a), j] >= 0.5
                y[ok] = np.array([x["category_id"] for x in g])[j[ok]]      # 0 自分の左、1 自分の右、2 他者の左、3 他者の右
            r["y"] = y
        out.append(r)
    return out


def collate(fs, dev):
    n = max(len(f["score"]) for f in fs)
    x = torch.zeros(len(fs), n, fs[0]["x"].shape[1])
    key, y = torch.zeros(len(fs), n, dtype=torch.bool), torch.full((len(fs), n), -1)
    for i, f in enumerate(fs):
        k = len(f["score"])
        x[i, :k] = torch.from_numpy(f["x"])
        key[i, :k] = torch.from_numpy(f["score"] >= KEY)
        if "y" in f:
            y[i, :k] = torch.from_numpy(f["y"])
    return x.to(dev), key.to(dev), y.to(dev)


@torch.no_grad()
def classify(model, fs, dev):
    """検出の予測に 4 クラスを付けた COCO 形式の予測と、得点を掛ける前の情報。"""
    model.eval()
    out = []
    for k in range(0, len(fs), 32):
        b = fs[k:k + 32]
        x, key, _ = collate(b, dev)
        p = model(x, key, None).sigmoid().cpu().numpy()      # [右である確率, 他者である確率]
        for f, q in zip(b, p):
            q = q[:len(f["score"])]
            pr = np.stack([(1 - q[:, 0]) * (1 - q[:, 1]), q[:, 0] * (1 - q[:, 1]), (1 - q[:, 0]) * q[:, 1], q[:, 0] * q[:, 1]], 1)
            c = pr.argmax(1)
            s = f["score"] * pr[np.arange(len(c)), c]
            for bx, cc, ss, ds in zip(f["box"].tolist(), c.tolist(), s.tolist(), f["score"].tolist()):
                out.append({"image_id": f["id"], "category_id": cc, "bbox": [bx[0], bx[1], bx[2] - bx[0], bx[3] - bx[1]], "score": ss, "det_score": ds})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--epochs", type=int, default=30)
    a = ap.parse_args()
    run, dev = Path(a.run_dir), "cuda"
    g4, v4 = C.load(C.ANN / "det4_train.json"), C.load(C.ANN / "det4_val.json")
    vids = C.videos_checked([C.stem(i["file_name"]) for i in g4["images"]], "クラス分類の学習", "train")
    gt = {}
    for x in g4["annotations"]:
        gt.setdefault(x["image_id"], []).append(x)
    tr, va = frames(run / "emb_train.npz", gt), frames(run / "emb_val.npz")
    lab = np.concatenate([f["y"] for f in tr])
    d_in = tr[0]["x"].shape[1]
    rec = {"task_id": C.TASK, "run": str(run), "train_videos": vids, "train_boxes": int(len(lab)), "train_boxes_matched": int((lab >= 0).sum()), "per_class": {C.DET_NAMES[c]: int((lab == c).sum()) for c in range(4)}, "input_dim": d_in, "optimizer": "AdamW lr 1e-3 wd 1e-2、cosine、batch 32 フレーム", "epochs": a.epochs, "seed": C.SEED}
    for name, cls in (("P1", P1), ("P2", P2)):
        torch.manual_seed(C.SEED)
        rng = np.random.default_rng(C.SEED)
        m = cls(d_in).to(dev)
        opt = torch.optim.AdamW(m.parameters(), 1e-3, weight_decay=1e-2)
        use = [f for f in tr if (f["y"] >= 0).any()]
        sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epochs * ((len(use) + 31) // 32))
        hist, best, t0 = [], -1.0, time.time()
        for ep in range(1, a.epochs + 1):
            m.train()
            tot = n = 0
            o = rng.permutation(len(use))
            for k in range(0, len(o), 32):
                x, key, y = collate([use[i] for i in o[k:k + 32]], dev)
                ok = y >= 0
                t = torch.stack([y % 2, y // 2], -1).float()
                loss = nn.functional.binary_cross_entropy_with_logits(m(x, key, None)[ok], t[ok])
                opt.zero_grad()
                loss.backward()
                opt.step()
                sch.step()
                tot, n = tot + float(loss), n + 1
            pr = classify(m, va, dev)
            r = B.coco_eval(v4["images"], v4["annotations"], pr, "bbox", [0, 1, 2, 3])
            hist.append({"epoch": ep, "loss": tot / n, "val_bbox_AP_4class": r["AP"]})
            if r["AP"] > best:
                best = r["AP"]
                C.write_json(run / f"pred_val_{name}.json", pr, indent=None)
                torch.save({"state_dict": m.state_dict(), "epoch": ep}, run / f"cls_{name}.pth")
            print(name, hist[-1], flush=True)
        b = max(hist, key=lambda h: h["val_bbox_AP_4class"])
        rec[name] = {"parameters": sum(p.numel() for p in m.parameters()), "best_epoch": b["epoch"], "best_val_bbox_AP_4class": b["val_bbox_AP_4class"], "last_val_bbox_AP_4class": hist[-1]["val_bbox_AP_4class"], "seconds": time.time() - t0, "history": hist, "structure": str(m)}
    C.write_json(run / "cls.json", rec)
    print({k: v for k, v in rec.items() if k not in ("P1", "P2")})


if __name__ == "__main__":
    main()
