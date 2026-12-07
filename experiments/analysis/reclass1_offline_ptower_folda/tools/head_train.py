"""Task D: 時間ヘッド単独（TC・TO）の学習（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §5.1・§2.2）。本体の .venv。

現行の時間ヘッドの学習（scripts/stage1_ptower.py の train、candidate C、確定塔 stage1_ptower_20_009 の設定）と同じ:
TeCNO（2 段・8 層・64 チャネル・kernel 3・膨張 2^i・dropout 0.5）、入力は確定の工程塔の backbone の保存済みの特徴、
一動画が一 batch、損失は各段の重みつき交差エントロピー（train の逆頻度）＋ 平滑化 0.3、AdamW（lr 5e-4 × 倍率、wd 0.01）、
LinearLR（0.5 → 1、2 epoch）の後に cosine（T_max = L − 2）。

違い（SPEC §2.2）: 長さ L 固定で早期打ち切りなし、epoch ごとに val を評価して macro Jaccard が最良の epoch を選ぶ、最後の epoch の値も保存。
TO は --arch TO（TeCNO(causal=False)）。学習対象の数は TC と同じ。

    .venv/bin/python …/head_train.py --arch TO --lr-scale 1 --seed 42 [--epochs 50]
"""
from __future__ import annotations

import argparse
import random
import time

import rc_common as R
import torch
import torch.nn.functional as F
from rc_common import C
from torch import nn

LR, WD, WARMUP, SMOOTH = 5e-4, 0.01, 2, 0.3


def build(arch):
    from egosurgery.models.heads.tecno_head import TeCNO
    return TeCNO(**C.PT_ARCH, causal=(arch == "TC"))


@torch.no_grad()
def evaluate(model, val):
    model.eval()
    probs, pred, ys = {}, {}, {}
    for video, _, x, y in val:
        out = model(x.T[None])[-1][0]
        probs[video] = torch.softmax(out, 0).T.cpu().numpy()
        pred[video] = out.argmax(0).cpu().numpy()
        ys[video] = y.cpu().numpy()
    return R.phase_eval(pred, ys), probs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arch", choices=["TC", "TO"], required=True)
    ap.add_argument("--lr-scale", type=float, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--epochs", type=int, default=R.L_DEFAULT)
    ap.add_argument("--label", default="", help="名前に足す印（例: 未収束の印の二倍の長さ x2）")
    a = ap.parse_args()
    R.seed_all(a.seed)
    feats = C.load_features()
    tr_v, train = R.video_data("train", feats)
    va_v, val = R.video_data("val", feats)
    weights, counts = R.class_weights(train)
    model = build(a.arch).cuda()
    n_params = int(sum(p.numel() for p in model.parameters() if p.requires_grad))
    lr = LR * a.lr_scale
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=WD)
    warm = torch.optim.lr_scheduler.LinearLR(opt, start_factor=0.5, total_iters=WARMUP)
    cos = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=a.epochs - WARMUP)
    sched = torch.optim.lr_scheduler.SequentialLR(opt, [warm, cos], [WARMUP])
    ce = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device="cuda"))
    cfg = {"group": "head", "arch": a.arch, "causal": a.arch == "TC", "seed": a.seed, "lr_scale": a.lr_scale, "lr": lr,
           "weight_decay": WD, "epochs": a.epochs, "warmup_epochs": WARMUP, "smoothing_weight": SMOOTH,
           "schedule": f"LinearLR(0.5→1, {WARMUP}) then cosine T_max {a.epochs - WARMUP}", "early_stopping": None,
           "selection": "best val macro Jaccard over epochs (fixed length)", "arch_params": C.PT_ARCH,
           "trainable_params": n_params, "features": str(C.PT_CACHE), "features_sha256": C.sha256(C.PT_CACHE),
           "videos": {"train": tr_v, "val": va_v}, "class_counts": counts.tolist(), "class_weights": weights.tolist(),
           "recipe_source": "scripts/stage1_ptower.py train（candidate C）、確定塔 stage1_ptower_20_009 の config"}
    desc = f"{a.arch}_lr{a.lr_scale:g}_L{a.epochs}{a.label}"
    manager, tracking = R.new_run("rc1_head", desc, a.seed, cfg)
    history, best, best_probs = [], None, None
    started = time.monotonic()
    for epoch in range(1, a.epochs + 1):
        model.train()
        order = list(range(len(train)))
        random.shuffle(order)
        total = 0.0
        for i in order:
            _, _, x, y = train[i]
            outs = model(x.T[None])
            loss = sum(ce(o[0].T, y) for o in outs)
            for o in outs:
                logp = F.log_softmax(o, dim=1)
                loss = loss + SMOOTH * F.mse_loss(logp[:, :, 1:], logp[:, :, :-1].detach(),
                                                  reduction="none").clamp(max=16).mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += float(loss)
        cur_lr = opt.param_groups[0]["lr"]
        val_m, probs = evaluate(model, val)
        history.append({"epoch": epoch, "train_loss": total / len(order), "lr": cur_lr, **val_m})
        tracking.log({"train/loss": total / len(order), "val/jaccard": val_m["phase_jaccard"],
                      "val/accuracy": val_m["phase_accuracy"], "lr": cur_lr}, step=epoch)
        if best is None or val_m["phase_jaccard"] > best["phase_jaccard"]:
            best = {**val_m, "epoch": epoch}
            best_probs = probs
            torch.save({"model": model.state_dict(), "epoch": epoch, "arch": a.arch, "seed": a.seed,
                        "lr_scale": a.lr_scale}, manager.exp_dir / "checkpoints/best.pth")
        sched.step()
    last = {**history[-1]}
    ed = manager.exp_dir
    sha_best = R.save_probs(ed / "predictions/val_probs_best.npz", best_probs)
    sha_last = R.save_probs(ed / "predictions/val_probs_last.npz", probs)
    R.write_json(ed / "logs/history.json", history)
    metrics = {"phase_jaccard": best["phase_jaccard"], "phase_accuracy": best["phase_accuracy"],
               "phase_macro_f1": best["phase_macro_f1"], "best_epoch": best["epoch"], "epochs": a.epochs,
               "best_in_last_tenth": best["epoch"] > a.epochs - max(1, a.epochs // 10),
               "per_video": best["per_video"], "last": {k: last[k] for k in ("epoch", "phase_jaccard", "phase_accuracy")},
               "elapsed_seconds": time.monotonic() - started, "trainable_params": n_params,
               "ckpt": str(ed / "checkpoints/best.pth"), "ckpt_sha256": C.sha256(ed / "checkpoints/best.pth"),
               "val_probs_best_sha256": sha_best, "val_probs_last_sha256": sha_last}
    manager.log_metrics(metrics)
    manager.log_per_class_ap(best["phase_per_class_jaccard"])
    manager.log_eval_recipe({"test_cfg": {"task": "phase", "inference_protocol": "offline" if a.arch == "TO" else "online_causal",
                                          "jaccard_mode": "strict", "split": "val"}})
    (ed / "notes.md").write_text(
        f"# 非公式（{R.TASK_ID}） 時間ヘッド単独 {a.arch} lr×{a.lr_scale:g} seed {a.seed} L {a.epochs}\n\n"
        f"長さ固定・早期打ち切りなし。val の macro Jaccard が最良の epoch {best['epoch']} を選ぶ。test は通していない。\n"
        f"best val macro Jaccard {best['phase_jaccard']} / accuracy {best['phase_accuracy']}\n"
        f"last epoch {last['epoch']} Jaccard {last['phase_jaccard']}\n")
    tracking.finish()
    print(f"RC_RUN_COMPLETE {ed} jaccard={best['phase_jaccard']:.6f} epoch={best['epoch']}", flush=True)


if __name__ == "__main__":
    main()
