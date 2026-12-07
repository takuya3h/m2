"""再判定 1 の切り出しの画像モデル（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §3.1 の C・§3.3）。本体の .venv。

ResNet-50。初期化は検出塔と同じ COCO の重み（data/external/weights/relation_detr_resnet50_800_1333_coco_1x.pth）の backbone の部分。
検出塔の backbone の設定に合わせる: 正規化は FrozenBatchNorm2d、stem と layer1 を凍結（freeze_indices=(0,)）、
optimizer は AdamW（betas 0.9・0.999、wd 1e-4。bias の群は wd 0）で backbone の学習率は基準の 0.1 倍、学習率の基準は
1e-4 × 倍率、MultiStepLR（10 epoch の後に 0.1 倍）、長さ 12 epoch（検出塔の設定の既定の長さ）、勾配の刈り込み 0.1、fp16 の混合精度。
頭は新しい線形層（2048 → 15）。学習の枠と教師は rc1_data と同じ（交差適合の検出塔の上位 10 個の枠、IoU 0.5 以上の最大の正解のクラス
を 1、ほかを 0）。15 クラスの独立の二値交差エントロピー。増強は使わない（左右の反転は持つ手の左右と食い違う）。batch 64。
入力は切り出し（rc1_crops）を ImageNet の平均と標準偏差で正規化。
checkpoint は val の枠でのクラス別の AP の平均（val の枠に正例のあるクラスの平均）が最良の epoch。学んだ後は凍結し、全ての枠の
特徴（layer4 の後の大域平均 2048）を保存する（repo の外）。

    train   --lr-scale s --seed n [--train-half H1|H2]   学ぶ（--train-half は 3.3 の交差適合。その半分の動画の枠だけで学ぶ）
            学んだ後、train の全ての枠と val の枠の特徴を書く
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import rc_common as R
import torch
import torch.nn.functional as F
import torchvision
from rc_common import C
from torch import nn

COCO_W = C.ROOT / "data/external/weights/relation_detr_resnet50_800_1333_coco_1x.pth"
BASE_LR, WD, EPOCHS, MILESTONE, CLIP, BATCH = 1e-4, 1e-4, 12, 10, 0.1, 64   # 二倍の長さでは MILESTONE も比例させる
MEAN = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1) * 255
STD = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1) * 255
K, SIDE = 10, 224


def crops(part):
    with np.load(R.O / f"rc1/data_{part}.npz") as d:
        frames = [str(f) for f in d["frame_ids"]]
        teacher = d["teacher"].reshape(-1, 15).astype(np.float32)
    mm = np.memmap(R.O / f"rc1/crops_{part}.u8", dtype=np.uint8, mode="r", shape=(len(frames) * K, SIDE, SIDE, 3))
    vid = np.repeat(np.array([C.video_of(f) for f in frames]), K)
    return frames, mm, teacher, vid


def build_model():
    from torchvision.ops.misc import FrozenBatchNorm2d
    m = torchvision.models.resnet50(weights=None, norm_layer=FrozenBatchNorm2d)
    st = torch.load(COCO_W, map_location="cpu")
    st = st.get("model", st)
    bb = {k[len("backbone."):]: v for k, v in st.items() if k.startswith("backbone.")}
    missing, unexpected = m.load_state_dict(bb, strict=False)
    assert set(missing) == {"fc.weight", "fc.bias"} and not unexpected, (missing, unexpected)
    m.fc = nn.Linear(2048, 15)
    for mod in (m.conv1, m.bn1, m.layer1):
        for p in mod.parameters():
            p.requires_grad_(False)
    return m, {"loaded_backbone_tensors": len(bb), "missing": sorted(missing), "frozen": ["conv1", "bn1", "layer1"]}


def batches(mm, rows, bs):
    for i in range(0, len(rows), bs):
        r = np.sort(rows[i:i + bs])
        x = torch.from_numpy(np.ascontiguousarray(mm[r])).cuda(non_blocking=True).permute(0, 3, 1, 2).float()
        yield r, (x - MEAN.cuda()) / STD.cuda()


def class_ap(scores, labels):
    """クラスごとの average precision（正例のあるクラスだけ）と平均。sklearn の average_precision_score と同じ定義（段階和）。"""
    aps = {}
    for c in range(labels.shape[1]):
        y = labels[:, c]
        if y.sum() == 0:
            continue
        order = np.argsort(-scores[:, c], kind="stable")
        y = y[order]
        tp = np.cumsum(y)
        prec = tp / np.arange(1, len(y) + 1)
        aps[c] = float((prec * y).sum() / y.sum())
    return aps, float(np.mean(list(aps.values())))


@torch.no_grad()
def infer(model, mm, rows, feats=False):
    model.eval()
    out_s, out_f = np.zeros((len(rows), 15), np.float32), (np.zeros((len(rows), 2048), np.float16) if feats else None)
    pos = {r: i for i, r in enumerate(rows)}
    body = nn.Sequential(*list(model.children())[:-1])
    for r, x in batches(mm, np.asarray(rows), 256):
        with torch.autocast("cuda", dtype=torch.float16):
            f = body(x).flatten(1)
            s = model.fc(f)
        idx = [pos[i] for i in r]
        out_s[idx] = torch.sigmoid(s.float()).cpu().numpy()
        if feats:
            out_f[idx] = f.float().cpu().numpy().astype(np.float16)
    return out_s, out_f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["train"])
    ap.add_argument("--lr-scale", type=float, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--train-half", choices=["H1", "H2"], default=None)
    ap.add_argument("--epochs", type=int, default=EPOCHS)
    ap.add_argument("--milestone", type=int, default=None,
                    help="学習率を 0.1 倍にする epoch。既定は長さに比例（10 × epochs / 12）。利用者の決定（2026-12-07）で、"
                         "未収束の印の延長（12 ＋ 3 epoch）は 10 のまま回す")
    a = ap.parse_args()
    R.seed_all(a.seed)
    tr_frames, tr_mm, tr_y, tr_vid = crops("train")
    va_frames, va_mm, va_y, _ = crops("val")
    if a.train_half:
        learn = np.flatnonzero(np.isin(tr_vid, R.HALVES[a.train_half]))
    else:
        learn = np.arange(len(tr_y))
    out_rows = np.arange(len(tr_y))          # 特徴は train の全ての枠に書く（交差適合では、学んだ半分で分類器を学び、他方に点数を出す）
    model, load_rec = build_model()
    model = model.cuda()
    lr = BASE_LR * a.lr_scale
    bb_w = [p for n, p in model.named_parameters() if p.requires_grad and not n.startswith("fc.") and "bias" not in n]
    bb_b = [p for n, p in model.named_parameters() if p.requires_grad and not n.startswith("fc.") and "bias" in n]
    opt = torch.optim.AdamW([{"params": [model.fc.weight], "lr": lr, "weight_decay": WD},
                             {"params": [model.fc.bias], "lr": lr, "weight_decay": 0.0},
                             {"params": bb_w, "lr": lr * 0.1, "weight_decay": WD},
                             {"params": bb_b, "lr": lr * 0.1, "weight_decay": 0.0}], betas=(0.9, 0.999))
    milestone = round(MILESTONE * a.epochs / EPOCHS) if a.milestone is None else a.milestone
    sched = torch.optim.lr_scheduler.MultiStepLR(opt, milestones=[milestone], gamma=0.1)
    scaler = torch.cuda.amp.GradScaler()
    cfg = {"group": "rc1-crop", "arm": "crop", "lr_scale": a.lr_scale, "lr": lr, "seed": a.seed, "epochs": a.epochs,
           "train_half": a.train_half, "learn_videos": sorted(set(tr_vid[learn].tolist())),
           "feature_videos_train": sorted(set(tr_vid[out_rows].tolist())), "init": str(COCO_W), "init_sha256": C.sha256(COCO_W),
           "load": load_rec, "norm": "FrozenBatchNorm2d", "optimizer": "AdamW(0.9, 0.999)", "weight_decay": WD,
           "backbone_lr_factor": 0.1, "schedule": f"MultiStepLR([{milestone}], 0.1)", "grad_clip": CLIP, "batch": BATCH,
           "precision": "fp16 autocast", "augmentation": None, "loss": "BCEWithLogits over 15 classes",
           "selection": "best val mean per-class AP over val boxes (classes with positives)",
           "crops": {p: str(R.O / f"rc1/crops_{p}.u8") for p in ("train", "val")},
           "boxes_train": int(len(learn)), "boxes_val": int(len(va_y))}
    desc = f"crop{'_' + a.train_half if a.train_half else ''}_lr{a.lr_scale:g}_E{a.epochs}"
    manager, tracking = R.new_run("rc1_crop", desc, a.seed, cfg)
    ed = manager.exp_dir
    history, best = [], None
    started = time.monotonic()
    rng = np.random.default_rng(a.seed)
    ty = torch.from_numpy(tr_y)
    for epoch in range(1, a.epochs + 1):
        model.train()
        order = rng.permutation(learn)
        total, n = 0.0, 0
        for i in range(0, len(order), BATCH):
            r = np.sort(order[i:i + BATCH])
            x = torch.from_numpy(np.ascontiguousarray(tr_mm[r])).cuda(non_blocking=True).permute(0, 3, 1, 2).float()
            x = (x - MEAN.cuda()) / STD.cuda()
            y = ty[r].cuda()
            with torch.autocast("cuda", dtype=torch.float16):
                loss = F.binary_cross_entropy_with_logits(model(x).float(), y)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], CLIP)
            scaler.step(opt)
            scaler.update()
            total += float(loss) * len(r)
            n += len(r)
        sched.step()
        s, _ = infer(model, va_mm, np.arange(len(va_y)))
        aps, mean_ap = class_ap(s, va_y)
        history.append({"epoch": epoch, "train_loss": total / n, "val_mean_class_ap": mean_ap, "val_class_ap": aps,
                        "lr": [g["lr"] for g in opt.param_groups]})
        tracking.log({"train/loss": total / n, "val/mean_class_ap": mean_ap}, step=epoch)
        print(f"epoch {epoch} loss {total / n:.4f} val_mean_class_ap {mean_ap:.4f} {time.monotonic() - started:.0f}s", flush=True)
        if best is None or mean_ap > best["val_mean_class_ap"]:
            best = history[-1]
            torch.save({"model": model.state_dict(), "epoch": epoch}, ed / "checkpoints/best.pth")
    model.load_state_dict(torch.load(ed / "checkpoints/best.pth", map_location="cuda")["model"])
    feat_dir = R.O / f"rc1/cropfeat/{manager.exp_id}"
    feat_dir.mkdir(parents=True, exist_ok=True)
    s_tr, f_tr = infer(model, tr_mm, out_rows, feats=True)
    s_va, f_va = infer(model, va_mm, np.arange(len(va_y)), feats=True)
    np.save(feat_dir / "feat_train.npy", f_tr)
    np.save(feat_dir / "rows_train.npy", out_rows)
    np.save(feat_dir / "feat_val.npy", f_va)
    np.save(feat_dir / "score_val.npy", s_va)
    R.write_json(ed / "logs/history.json", history)
    metrics = {"val_mean_class_ap": best["val_mean_class_ap"], "best_epoch": best["epoch"], "epochs": a.epochs,
               "best_in_last_tenth": best["epoch"] > a.epochs - max(1, a.epochs // 10), "val_class_ap": best["val_class_ap"],
               "feat_dir": str(feat_dir), "feat_train_sha256": C.sha256(feat_dir / "feat_train.npy"),
               "feat_val_sha256": C.sha256(feat_dir / "feat_val.npy"), "rows_train": int(len(out_rows)),
               "ckpt": str(ed / "checkpoints/best.pth"), "ckpt_sha256": C.sha256(ed / "checkpoints/best.pth"),
               "elapsed_seconds": time.monotonic() - started}
    manager.log_metrics(metrics)
    manager.log_per_class_ap({str(k): v for k, v in best["val_class_ap"].items()})
    (ed / "notes.md").write_text(f"# 非公式（{R.TASK_ID}） 再判定 1 の切り出しの画像モデル {desc} seed {a.seed}\n\n"
                                 f"val の枠のクラス別 AP の平均が最良の epoch {best['epoch']}（{best['val_mean_class_ap']}）。test は通していない。\n")
    tracking.finish()
    print(f"RC_RUN_COMPLETE {ed} val_mean_class_ap={best['val_mean_class_ap']:.6f} epoch={best['epoch']}", flush=True)


if __name__ == "__main__":
    main()
