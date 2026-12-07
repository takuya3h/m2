"""再判定 1 の分類器（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §3、Task C・F）。本体の .venv。

検出塔を凍結したまま、上位 10 個の枠ごとに 15 クラスの独立の点数を出し直す小さな分類器。
入力の部品（rc1_data・rc1_cropnet・VLM の答え）を連結し、中間の層一つ（幅 512、ReLU）を通して 15 個の点数を出す。
入力は次元ごとに train の平均と標準偏差で標準化する（定数の次元は 1 で割る）。教師は rc1_data と同じ。15 クラスの独立の二値交差エントロピー。

    腕  R-E = E、R-H = E・H、R-Hs = E・Hs、R-C = E・C、R-HC = E・H・C、R-V = E・V、R-Vs = E・Vs、R-all = E・H・C・V
        V はフレームの答えの数値化（同じフレームの全ての枠に同じ値）、Vs は別のフレームと入れ替えたもの（T→P の対応表）

学習（SPEC §2.2）: 長さ L（50）固定・早期打ち切りなし、AdamW（lr 5e-4 × 倍率、wd 0.01）、学習率一定、batch 512 枠。
既存の経路に分類器が無いため、学習率の基準と optimizer は界面（dp_train の STOP）の既定に合わせた（実行者の判断。報告に書く）。
epoch ごとに val の枠に点数を出し、a ∈ {0.25, 0.5, 0.75, 1} の全てで検出の値（rc1_eval）を測り、overall mAP が最良の (epoch, a) を選ぶ
（同値は早い epoch、同じ epoch の中では小さい a）。

    --cf-half H1|H2   3.3 の交差適合。その半分の動画の枠だけで学び、他方の半分の train の枠に点数を出す（val の評価は記録だけ）
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import rc_common as R
import torch
import torch.nn.functional as F
from rc_common import C
from torch import nn

LR, WD, BATCH = 5e-4, 0.01, 512
A_GRID = (0.25, 0.5, 0.75, 1.0)
ARMS = {"R-E": ("E",), "R-H": ("E", "H"), "R-Hs": ("E", "Hs"), "R-C": ("E", "C"), "R-HC": ("E", "H", "C"),
        "R-V": ("E", "V"), "R-Vs": ("E", "Vs"), "R-all": ("E", "H", "C", "V")}


def load_part(part, parts, crop_run, vlm_dir):
    with np.load(R.O / f"rc1/data_{part}.npz") as d:
        frames = [str(f) for f in d["frame_ids"]]
        tok, teacher, H, Hs = d["tok"], d["teacher"], d["H"], d["Hs"]
    C.assert_no_test(frames, f"rc1_train {part}")
    cols, rec = [], {}
    for p in parts:
        if p == "E":
            cols.append(tok.reshape(-1, tok.shape[-1]))
        elif p in ("H", "Hs"):
            cols.append((H if p == "H" else Hs).reshape(-1, 13))
        elif p == "C":
            fdir = Path(json.loads((Path(crop_run) / "metrics.json").read_text())["feat_dir"])
            f = np.load(fdir / f"feat_{part}.npy").astype(np.float32)
            if part == "train":
                rows = np.load(fdir / "rows_train.npy")
                assert np.array_equal(rows, np.arange(len(frames) * 10)), "切り出しの特徴が train の全ての枠に無い"
            cols.append(f)
            rec["C"] = {"crop_run": str(crop_run), "feat": str(fdir / f"feat_{part}.npy"), "sha256": C.sha256(fdir / f"feat_{part}.npy")}
        elif p in ("V", "Vs"):
            path = Path(vlm_dir) / f"{'vec' if p == 'V' else 'vec_shuffle'}_{part}.npz"
            with np.load(path) as d:
                ix = {str(f): i for i, f in enumerate(d["frame_ids"])}
                v = d["x"].astype(np.float32)
            cols.append(np.repeat(v[[ix[f] for f in frames]], 10, axis=0))
            rec[p] = {"path": str(path), "sha256": C.sha256(path)}
    x = np.concatenate(cols, 1).astype(np.float32)
    vids = np.repeat(np.array([C.video_of(f) for f in frames]), 10)
    return frames, x, teacher.reshape(-1, 15).astype(np.float32), vids, rec


class Net(nn.Module):
    def __init__(self, d_in):
        super().__init__()
        self.mlp = nn.Sequential(nn.Linear(d_in, 512), nn.ReLU(inplace=True), nn.Linear(512, 15))

    def forward(self, x):
        return self.mlp(x)


@torch.no_grad()
def scores(model, x):
    model.eval()
    return torch.sigmoid(model(x)).cpu().numpy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=list(ARMS), required=True)
    ap.add_argument("--lr-scale", type=float, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--epochs", type=int, default=R.L_DEFAULT)
    ap.add_argument("--crop-run", default=None, help="切り出しの画像モデルの実験フォルダ（C を使う腕）")
    ap.add_argument("--vlm-dir", default=str(R.O / "signals/vlm"))
    ap.add_argument("--cf-half", choices=["H1", "H2"], default=None)
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--label", default="")
    ap.add_argument("--batch-eval", type=int, default=0,
                    help="N > 0 なら、全 epoch を学んでから (epoch, a) の全てを N 本の処理で一度に評価する（値は同じ。速さのため）")
    a = ap.parse_args()
    parts = ARMS[a.arm]
    if "C" in parts and not a.crop_run:
        raise SystemExit("C を使う腕は --crop-run を渡す")
    R.seed_all(a.seed)
    tr_frames, x_tr, y_tr, v_tr, rec_tr = load_part("train", parts, a.crop_run, a.vlm_dir)
    va_frames, x_va, y_va, _, rec_va = load_part("val", parts, a.crop_run, a.vlm_dir)
    learn = np.flatnonzero(np.isin(v_tr, R.HALVES[a.cf_half])) if a.cf_half else np.arange(len(y_tr))
    mu = x_tr[learn].mean(0)
    sd = x_tr[learn].std(0)
    sd = np.where(sd > 1e-6, sd, 1.0)
    dev = "cuda"
    xt = torch.from_numpy((x_tr - mu) / sd).to(dev)
    yt = torch.from_numpy(y_tr).to(dev)
    xv = torch.from_numpy((x_va - mu) / sd).to(dev)
    model = Net(x_tr.shape[1]).to(dev)
    lr = LR * a.lr_scale
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=WD)
    from rc1_eval import Evaluator
    ev = Evaluator(procs=a.batch_eval or a.procs)
    cfg = {"group": "rc1", "arm": a.arm, "parts": list(parts), "lr_scale": a.lr_scale, "lr": lr, "weight_decay": WD,
           "seed": a.seed, "epochs": a.epochs, "batch": BATCH, "lr_schedule": "constant", "early_stopping": None,
           "a_grid": list(A_GRID), "selection": "best val overall mAP over (epoch, a)", "standardize": "train mean/std per dim",
           "d_in": int(x_tr.shape[1]), "hidden": 512, "cf_half": a.cf_half,
           "learn_videos": sorted(set(v_tr[learn].tolist())), "boxes_learn": int(len(learn)), "boxes_val": int(len(y_va)),
           "inputs_train": rec_tr, "inputs_val": rec_va, "crop_run": a.crop_run,
           "eval_mode": f"batch after training ({a.batch_eval} procs)" if a.batch_eval else "per epoch",
           "data": {p: {"path": str(R.O / f"rc1/data_{p}.npz"), "sha256": C.sha256(R.O / f"rc1/data_{p}.npz")}
                    for p in ("train", "val")}}
    desc = f"{a.arm}{'_' + a.cf_half if a.cf_half else ''}_lr{a.lr_scale:g}_L{a.epochs}{a.label}"
    manager, tracking = R.new_run("rc1_cls", desc, a.seed, cfg)
    ed = manager.exp_dir
    history, best = [], None
    started = time.monotonic()
    g = torch.Generator(device="cpu").manual_seed(a.seed)

    def train_epoch():
        model.train()
        order = torch.from_numpy(learn)[torch.randperm(len(learn), generator=g)].to(dev)
        total = 0.0
        for i in range(0, len(order), BATCH):
            r = order[i:i + BATCH]
            loss = F.binary_cross_entropy_with_logits(model(xt[r]), yt[r])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += float(loss) * len(r)
        return total, scores(model, xv).reshape(len(va_frames), 10, 15)

    pre = None
    if a.batch_eval:                  # 先に全 epoch を学び、epoch ごとの点数と状態を手元に持ってから一度に評価する
        pre = []
        for epoch in range(1, a.epochs + 1):
            total, q = train_epoch()
            pre.append((total, q, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}))
        flat = ev.evaluate_many([(q, aa) for _, q, _ in pre for aa in A_GRID])
    for epoch in range(1, a.epochs + 1):
        if pre is None:
            total, q = train_epoch()
            res = ev.evaluate([(q, aa) for aa in A_GRID])
        else:
            total, q, state = pre[epoch - 1]
            res = flat[(epoch - 1) * len(A_GRID):epoch * len(A_GRID)]
            model.load_state_dict(state)
        row = {"epoch": epoch, "train_loss": total / len(learn),
               "by_a": {str(aa): {k: r[k] for k in ("mAP", "target_AP", "negctl_AP", "confusions")} for aa, r in zip(A_GRID, res)}}
        history.append(row)
        j = int(np.argmax([r["mAP"] for r in res]))
        tracking.log({"train/loss": row["train_loss"], "val/mAP_best_a": res[j]["mAP"], "val/best_a": A_GRID[j]}, step=epoch)
        print(f"epoch {epoch} loss {row['train_loss']:.4f} " + " ".join(f"a{aa}={r['mAP']:.4f}" for aa, r in zip(A_GRID, res)),
              flush=True)
        if best is None or res[j]["mAP"] > best["mAP"]:
            best = {**res[j], "epoch": epoch, "a": A_GRID[j]}
            torch.save({"model": model.state_dict(), "mu": mu, "sd": sd, "epoch": epoch, "a": A_GRID[j], "arm": a.arm},
                       ed / "checkpoints/best.pth")
            np.save(ed / "predictions/val_q_best.npy", q.astype(np.float32))
    ev.close()
    ck = torch.load(ed / "checkpoints/best.pth", map_location=dev, weights_only=False)
    model.load_state_dict(ck["model"])
    extra = {}
    if a.cf_half:
        other = [h for h in R.HALVES if h != a.cf_half][0]
        rows = np.flatnonzero(np.isin(v_tr, R.HALVES[other]))
        qo = scores(model, xt[torch.from_numpy(rows).to(dev)])
        np.save(ed / "predictions/train_q_other_half.npy", qo.astype(np.float32))
        np.save(ed / "predictions/train_rows_other_half.npy", rows)
        extra = {"other_half": other, "train_rows_other_half": int(len(rows)),
                 "train_q_other_half_sha256": C.sha256(ed / "predictions/train_q_other_half.npy")}
    R.write_json(ed / "logs/history.json", history)
    metrics = {"mAP": best["mAP"], "target_AP": best["target_AP"], "negctl_AP": best["negctl_AP"],
               "per_class_AP": best["per_class_AP"], "confusions": best["confusions"],
               "boxes_with_teacher": best["boxes_with_teacher"], "best_epoch": best["epoch"], "best_a": best["a"],
               "epochs": a.epochs, "best_in_last_tenth": best["epoch"] > a.epochs - max(1, a.epochs // 10),
               "target_excluded": best["target_excluded"], "negctl_excluded": best["negctl_excluded"],
               "last": history[-1], "elapsed_seconds": time.monotonic() - started,
               "ckpt": str(ed / "checkpoints/best.pth"), "ckpt_sha256": C.sha256(ed / "checkpoints/best.pth"),
               "val_q_best_sha256": C.sha256(ed / "predictions/val_q_best.npy"), **extra}
    manager.log_metrics(metrics)
    manager.log_per_class_ap(best["per_class_AP"])
    manager.log_eval_recipe({"test_cfg": {"task": "detection", "evaluator": "pycocotools bbox", "nms": None,
                                          "score_threshold": 0.0, "max_dets_per_image": 300, "split": "val"}})
    (ed / "notes.md").write_text(f"# 非公式（{R.TASK_ID}） 再判定 1 {desc} seed {a.seed}\n\n"
                                 f"val の overall mAP が最良の epoch {best['epoch']}・a {best['a']}: mAP {best['mAP']}、"
                                 f"標的群 AP {best['target_AP']}、陰性対照群 AP {best['negctl_AP']}。test は通していない。\n")
    tracking.finish()
    print(f"RC_RUN_COMPLETE {ed} mAP={best['mAP']:.6f} epoch={best['epoch']} a={best['a']}", flush=True)


if __name__ == "__main__":
    main()
