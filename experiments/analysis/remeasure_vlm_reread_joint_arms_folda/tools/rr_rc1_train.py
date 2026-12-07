"""再判定 1 の分類器（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda、SPEC Task C）。本体の .venv。

前の契約の rc1_train.py（書き換えない）と同じ学習（入力の読み込み load_part・分類器 Net・点数 scores をそのまま使う）で、
違いは次の二つだけ。指定しなければ前の契約と同じ値になる。

    --a-grid      元の点数と付け直した点数を混ぜる重み a の候補（既定は前の契約の 0.25・0.5・0.75・1）。
                  本契約は 0.05・0.1・0.15・0.2・0.25・0.5・0.75・1 の八つを渡す。(epoch, a) を val の overall mAP で選ぶ
                  （同値は早い epoch、同じ epoch の中では小さい a。前の契約と同じ規則）
    --vlm-dir     VLM の数値化の置き場（既定は前の契約の版 v0。本契約の VLM の腕は読み直した版 v1 を渡す）

学習（前の契約と同じ）: 長さ L（50）固定・早期打ち切りなし、AdamW（lr 5e-4 × 倍率、wd 0.01）、学習率一定、batch 512 枠、
入力は次元ごとに train の平均と標準偏差で標準化、15 クラスの独立の二値交差エントロピー。
全 epoch を学んでから (epoch, a) の全てを並列で評価する（前の契約の --batch-eval と同じ。値は epoch ごとの評価と同じ）。
run の証拠は本契約の置き場（rr_common.O）に書く。前の契約の材料（rc1 のデータ、切り出しの特徴）は読むだけ。
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import rr_common as RR
import torch
import torch.nn.functional as F
from rr_common import C

import rc1_train as RT  # 前の契約の分類器（読むだけ）

A_GRID_PREV = (0.25, 0.5, 0.75, 1.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=list(RT.ARMS), required=True)
    ap.add_argument("--lr-scale", type=float, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--epochs", type=int, default=RR.L_DEFAULT)
    ap.add_argument("--crop-run", default=None, help="切り出しの画像モデルの実験フォルダ（C を使う腕。前の契約の run）")
    ap.add_argument("--vlm-dir", default=str(RR.VLM_V0))
    ap.add_argument("--a-grid", type=float, nargs="+", default=list(A_GRID_PREV))
    ap.add_argument("--procs", type=int, default=24, help="(epoch, a) の評価の並列の数")
    ap.add_argument("--save-epoch-q", action="store_true", help="epoch ごとの val の付け直した点数を保存する（後で a を足して評価し直せる）")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    a_grid = tuple(sorted(a.a_grid))
    parts = RT.ARMS[a.arm]
    if "C" in parts and not a.crop_run:
        raise SystemExit("C を使う腕は --crop-run を渡す")
    RR.seed_all(a.seed)
    tr_frames, x_tr, y_tr, v_tr, rec_tr = RT.load_part("train", parts, a.crop_run, a.vlm_dir)
    va_frames, x_va, y_va, _, rec_va = RT.load_part("val", parts, a.crop_run, a.vlm_dir)
    learn = np.arange(len(y_tr))
    mu = x_tr[learn].mean(0)
    sd = x_tr[learn].std(0)
    sd = np.where(sd > 1e-6, sd, 1.0)
    dev = "cuda"
    xt = torch.from_numpy((x_tr - mu) / sd).to(dev)
    yt = torch.from_numpy(y_tr).to(dev)
    xv = torch.from_numpy((x_va - mu) / sd).to(dev)
    model = RT.Net(x_tr.shape[1]).to(dev)
    lr = RT.LR * a.lr_scale
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=RT.WD)
    from rc1_eval import Evaluator
    ev = Evaluator(procs=a.procs)
    vlm_used = any(p in ("V", "Vs") for p in parts)
    cfg = {"group": "rc1", "arm": a.arm, "parts": list(parts), "lr_scale": a.lr_scale, "lr": lr, "weight_decay": RT.WD,
           "seed": a.seed, "epochs": a.epochs, "batch": RT.BATCH, "lr_schedule": "constant", "early_stopping": None,
           "a_grid": list(a_grid), "selection": "best val overall mAP over (epoch, a); ties: earlier epoch, then smaller a",
           "standardize": "train mean/std per dim", "d_in": int(x_tr.shape[1]), "hidden": 512, "cf_half": None,
           "learn_videos": sorted(set(v_tr[learn].tolist())), "boxes_learn": int(len(learn)), "boxes_val": int(len(y_va)),
           "inputs_train": rec_tr, "inputs_val": rec_va, "crop_run": a.crop_run, "vlm_dir": a.vlm_dir if vlm_used else None,
           "eval_mode": f"batch after training ({a.procs} procs)", "recipe_source": "前の契約の rc1_train.py（load_part・Net・scores）",
           "data": {p: {"path": str(RR.OLD_O / f"rc1/data_{p}.npz"), "sha256": C.sha256(RR.OLD_O / f"rc1/data_{p}.npz")}
                    for p in ("train", "val")}}
    vtag = "" if not vlm_used else ("_v1" if a.vlm_dir.rstrip("/") == str(RR.VLM_V1) else
                                     ("_v0" if a.vlm_dir.rstrip("/") == str(RR.VLM_V0) else "_vX"))
    gtag = "" if a_grid == A_GRID_PREV else f"_a{len(a_grid)}"
    desc = f"{a.arm}{vtag}_lr{a.lr_scale:g}_L{a.epochs}{gtag}{a.label}"
    manager, tracking = RR.new_run("rr_rc1", desc, a.seed, cfg)
    ed = manager.exp_dir
    history, best = [], None
    started = time.monotonic()
    g = torch.Generator(device="cpu").manual_seed(a.seed)

    def train_epoch():
        model.train()
        order = torch.from_numpy(learn)[torch.randperm(len(learn), generator=g)].to(dev)
        total = 0.0
        for i in range(0, len(order), RT.BATCH):
            r = order[i:i + RT.BATCH]
            loss = F.binary_cross_entropy_with_logits(model(xt[r]), yt[r])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += float(loss) * len(r)
        return total, RT.scores(model, xv).reshape(len(va_frames), 10, 15)

    pre = []
    for epoch in range(1, a.epochs + 1):
        total, q = train_epoch()
        pre.append((total, q, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}))
        if a.save_epoch_q:
            np.save(ed / f"predictions/val_q_epoch{epoch:03d}.npy", q.astype(np.float32))
    train_seconds = time.monotonic() - started
    flat = ev.evaluate_many([(q, aa) for _, q, _ in pre for aa in a_grid])
    for epoch in range(1, a.epochs + 1):
        total, q, state = pre[epoch - 1]
        res = flat[(epoch - 1) * len(a_grid):epoch * len(a_grid)]
        model.load_state_dict(state)
        row = {"epoch": epoch, "train_loss": total / len(learn),
               "by_a": {str(aa): {k: r[k] for k in ("mAP", "target_AP", "negctl_AP", "confusions")} for aa, r in zip(a_grid, res)}}
        history.append(row)
        j = int(np.argmax([r["mAP"] for r in res]))
        tracking.log({"train/loss": row["train_loss"], "val/mAP_best_a": res[j]["mAP"], "val/best_a": a_grid[j]}, step=epoch)
        if best is None or res[j]["mAP"] > best["mAP"]:
            best = {**res[j], "epoch": epoch, "a": a_grid[j]}
            torch.save({"model": model.state_dict(), "mu": mu, "sd": sd, "epoch": epoch, "a": a_grid[j], "arm": a.arm},
                       ed / "checkpoints/best.pth")
            np.save(ed / "predictions/val_q_best.npy", q.astype(np.float32))
    ev.close()
    RR.write_json(ed / "logs/history.json", history)
    metrics = {"mAP": best["mAP"], "target_AP": best["target_AP"], "negctl_AP": best["negctl_AP"],
               "per_class_AP": best["per_class_AP"], "confusions": best["confusions"],
               "boxes_with_teacher": best["boxes_with_teacher"], "best_epoch": best["epoch"], "best_a": best["a"],
               "best_a_is_grid_min": best["a"] == min(a_grid), "a_grid": list(a_grid),
               "epochs": a.epochs, "best_in_last_tenth": best["epoch"] > a.epochs - int(np.ceil(a.epochs / 10)),
               "target_excluded": best["target_excluded"], "negctl_excluded": best["negctl_excluded"],
               "last": history[-1], "elapsed_seconds": time.monotonic() - started, "train_seconds": train_seconds,
               "ckpt": str(ed / "checkpoints/best.pth"), "ckpt_sha256": C.sha256(ed / "checkpoints/best.pth"),
               "val_q_best_sha256": C.sha256(ed / "predictions/val_q_best.npy")}
    manager.log_metrics(metrics)
    manager.log_per_class_ap(best["per_class_AP"])
    manager.log_eval_recipe({"test_cfg": {"task": "detection", "evaluator": "pycocotools bbox", "nms": None,
                                          "score_threshold": 0.0, "max_dets_per_image": 300, "split": "val"}})
    (ed / "notes.md").write_text(f"# 非公式（{RR.TASK_ID}） 再判定 1 {desc} seed {a.seed}\n\n"
                                 f"val の overall mAP が最良の epoch {best['epoch']}・a {best['a']}（候補 {list(a_grid)}）: mAP {best['mAP']}、"
                                 f"標的群 AP {best['target_AP']}、陰性対照群 AP {best['negctl_AP']}。test は通していない。\n")
    tracking.finish()
    print(f"RC_RUN_COMPLETE {ed} mAP={best['mAP']:.6f} epoch={best['epoch']} a={best['a']}", flush=True)


if __name__ == "__main__":
    main()
