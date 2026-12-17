"""Task D: 工程塔単独（offline、八工程）と交差適合用の塔の学習（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC §2.4・§2.6）。本体の .venv。

12-07 の契約の本体の手順（experiments/analysis/reclass1_offline_ptower_folda/tools/head_train.py の TO）と同じ:
TeCNO（2 段・8 層・64・kernel 3・膨張 2^i・dropout 0.5、causal=False）、入力は backbone の保存済みの特徴、一動画が一 batch、
損失は各段の重みつき交差エントロピー（train の逆頻度）＋ 平滑化 0.3、AdamW（lr 5e-4 × 倍率、wd 0.01）、
LinearLR（0.5 → 1、2 epoch）の後に cosine（T_max = L − 2）、長さ L = 50 固定・早期打ち切りなし。

違い（SPEC §2.1・§2.4・0.1）:
- 出力は八工程（disinfection を外す）。disinfection のフレームは列に残し、交差エントロピーに入れない（ignore_index）。平滑化の項は列の全体
- 候補は学習前（epoch 0）と各 epoch。val の macro Jaccard（小数第四位までの丸め）が最良の epoch、同点は早い方
- 交差適合用の塔（--half H1/H2）: train をその半分の動画だけにし、特徴はその半分だけで学ばれた backbone の特徴（andrew から写した）

    .venv/bin/python …/to_train.py --mult 1 --seed 42 [--half H1]
"""
from __future__ import annotations

import argparse
import math
import random
import time

import dt_common as D
import numpy as np
import phase_metrics as PM
import torch
import torch.nn.functional as F
from dt_common import C
from torch import nn


def build():
    from egosurgery.models.heads.tecno_head import TeCNO
    return TeCNO(**{**C.PT_ARCH, "num_classes": len(D.phase8())}, causal=False)


@torch.no_grad()
def predict(model, data):
    model.eval()
    probs, pred = {}, {}
    for video, _, x, _ in data:
        out = model(x.T[None])[-1][0]
        probs[video] = torch.softmax(out, 0).T.cpu().numpy()
        pred[video] = out.argmax(0).cpu().numpy()
    return pred, probs


def evaluate(model, data, groups=None):
    pred, probs = predict(model, data)
    ys = {v: y.cpu().numpy() for v, _, _, y in data}
    return PM.all_metrics(pred, ys, D.phase8(), groups), probs


def loss_fn(model, x, y, ce):
    outs = model(x.T[None])
    loss = sum(ce(o[0].T, y) for o in outs)
    for o in outs:
        logp = F.log_softmax(o, dim=1)
        loss = loss + D.SMOOTH * F.mse_loss(logp[:, :, 1:], logp[:, :, :-1].detach(), reduction="none").clamp(max=16).mean()
    return loss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mult", type=float, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--half", choices=["H1", "H2"])
    ap.add_argument("--epochs", type=int, default=D.L)
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    D.seed_all(a.seed)
    fold = D.fold()
    tr_videos = D.halves()[a.half] if a.half else fold["train"]
    cache = D.HALF_CACHE[a.half] if a.half else D.PT_CACHE
    feats = D.load_features(cache, tr_videos + fold["val"])
    train = D.video_tensors(D.sequences(tr_videos), feats)
    val = D.video_tensors(D.sequences(fold["val"]), feats)
    weights, counts = D.class_weights8(train)
    groups = D.read_json(D.ANALYSIS / "phase_groups.json")
    model = build().cuda()
    n_params = int(sum(p.numel() for p in model.parameters() if p.requires_grad))
    lr = D.BASE_LR * a.mult
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=D.WD)
    warm = torch.optim.lr_scheduler.LinearLR(opt, start_factor=0.5, total_iters=D.WARMUP)
    cos = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=a.epochs - D.WARMUP)
    sched = torch.optim.lr_scheduler.SequentialLR(opt, [warm, cos], [D.WARMUP])
    ce = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device="cuda"), ignore_index=D.IGNORE)
    n_in_loss = {p: int(sum(int((y == i).sum()) for _, _, _, y in train)) for i, p in enumerate(D.phase8())}
    n_ignored = int(sum(int((y == D.IGNORE).sum()) for _, _, _, y in train))
    seq_len = {v: len(fr) for v, fr, _, _ in train}
    cfg = {"group": "tower", "half": a.half, "arch": "TO", "causal": False, "num_classes": len(D.phase8()),
           "class_order": D.phase8(), "seed": a.seed, "mult": a.mult, "lr": lr, "weight_decay": D.WD, "epochs": a.epochs,
           "warmup_epochs": D.WARMUP, "smoothing_weight": D.SMOOTH,
           "schedule": f"LinearLR(0.5→1, {D.WARMUP}) then cosine T_max {a.epochs - D.WARMUP}", "early_stopping": None,
           "selection": "best val macro Jaccard over epochs 0..L (rounded to 4 decimals, earliest on tie)",
           "arch_params": {**C.PT_ARCH, "num_classes": len(D.phase8())}, "trainable_params": n_params,
           "features": str(cache), "features_sha256": D.sha256(cache), "videos": {"train": tr_videos, "val": fold["val"]},
           "class_counts_in_loss": counts.tolist(), "class_weights": weights.tolist(), "frames_in_loss_by_phase": n_in_loss,
           "frames_ignored_in_loss": n_ignored, "sequence_lengths": seq_len,
           "recipe_source": "12-07 head_train.py TO（本体の手順）。出力を八工程にし、学習前を候補に入れた"}
    half_tag = f"_{a.half}" if a.half else ""
    desc = f"TO8{half_tag}_m{D.mult_tag(a.mult)}_L{a.epochs}{a.label}"
    manager, tracking = D.new_run("dt_tower", desc, a.seed, cfg)
    ed = manager.exp_dir
    history = []
    m0, p0 = evaluate(model, val, groups)
    history.append({"epoch": 0, "train_loss": None, "lr": None, **{k: m0[k] for k in ("macro_jaccard", "frame_accuracy")}})
    best = {"epoch": 0, "metrics": m0, "probs": p0}
    torch.save({"model": model.state_dict(), "epoch": 0, "seed": a.seed, "mult": a.mult, "half": a.half,
                "num_classes": len(D.phase8())}, ed / "checkpoints/best.pth")
    started = time.monotonic()
    for epoch in range(1, a.epochs + 1):
        model.train()
        order = list(range(len(train)))
        random.shuffle(order)
        total = 0.0
        for i in order:
            _, _, x, y = train[i]
            loss = loss_fn(model, x, y, ce)
            if not torch.isfinite(loss):
                raise RuntimeError(f"非数の損失 epoch {epoch}")
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += float(loss)
        cur_lr = opt.param_groups[0]["lr"]
        m, probs = evaluate(model, val, groups)
        history.append({"epoch": epoch, "train_loss": total / len(order), "lr": cur_lr,
                        **{k: m[k] for k in ("macro_jaccard", "frame_accuracy", "macro_precision", "macro_recall")}})
        tracking.log({"train/loss": total / len(order), "val/jaccard": m["macro_jaccard"],
                      "val/accuracy": m["frame_accuracy"], "lr": cur_lr}, step=epoch)
        if round(m["macro_jaccard"], 4) > round(best["metrics"]["macro_jaccard"], 4):
            best = {"epoch": epoch, "metrics": m, "probs": probs}
            torch.save({"model": model.state_dict(), "epoch": epoch, "seed": a.seed, "mult": a.mult, "half": a.half,
                        "num_classes": len(D.phase8())}, ed / "checkpoints/best.pth")
        sched.step()
    sha_best = D.save_probs(ed / "predictions/val_probs_best.npz", best["probs"])
    D.write_json(ed / "logs/history.json", history)
    last_tenth = a.epochs - math.ceil(a.epochs / 10)
    metrics = {"phase_jaccard": best["metrics"]["macro_jaccard"], "best_epoch": best["epoch"], "epochs": a.epochs,
               "best_in_last_tenth": best["epoch"] > last_tenth, "val": best["metrics"],
               "init_val_macro_jaccard": m0["macro_jaccard"], "last": history[-1],
               "elapsed_seconds": time.monotonic() - started, "trainable_params": n_params,
               "ckpt": str(ed / "checkpoints/best.pth"), "ckpt_sha256": D.sha256(ed / "checkpoints/best.pth"),
               "val_probs_best_sha256": sha_best, "frames_ignored_in_loss": n_ignored}
    manager.log_metrics(metrics)
    manager.log_per_class_ap({p: r["jaccard"] for p, r in best["metrics"]["per_class"].items()})
    manager.log_eval_recipe({"test_cfg": {"task": "phase", "inference_protocol": "offline", "jaccard_mode": "strict",
                                          "split": "val", "classes": D.phase8()}})
    (ed / "notes.md").write_text(
        f"# {D.TASK_ID} 工程塔単独{(' 交差適合 ' + a.half) if a.half else ''} TO 八工程 lr×{a.mult:g} seed {a.seed} L {a.epochs}\n\n"
        f"長さ固定・早期打ち切りなし。学習前を含む候補で val の macro Jaccard が最良の epoch {best['epoch']} を選ぶ。test は通していない。\n"
        f"best val macro Jaccard {best['metrics']['macro_jaccard']} / accuracy {best['metrics']['frame_accuracy']}\n")
    tracking.finish()
    print(f"DT_RUN_COMPLETE {ed} jaccard={best['metrics']['macro_jaccard']:.6f} epoch={best['epoch']}", flush=True)


if __name__ == "__main__":
    np.set_printoptions(precision=4)
    main()
