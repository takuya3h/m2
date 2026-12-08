"""渡す腕（学習範囲 W1）の学習（非公式 T-2026-12-08-remeasure-w1-arms-bengio、SPEC §2.3）。本体の .venv。

受け取り手は同じ seed の、本契約（bengio）で学んだ TO 単独の選んだ checkpoint（--head-ckpt）。界面は前の契約の w2_train と同じ
（D3-L2 = attn、グラフ = graph、D2 = film、「全部」= MultiReceiver。最後の層は零で初期化）。信号の読み方も w2_train の Sig を使い、
置き場の表（files）だけを本契約のものに差し替える。

学習範囲 W1 = 界面だけ（dp_train.apply_scope(model, "W1") は受け取り手を学ばない。学ぶ集合を scope_report で定義と照合する）。
時間ヘッドは凍結・eval（dropout なし）。学習率は界面の既定値 5e-4（dp_train.STOP）× 倍率、wd 0.01、一定。ほかは既存の W1 の経路
（dp_train の cmd_train）と同じ: 一動画が一 batch、各段の重みつき交差エントロピー（train の逆頻度）＋ 平滑化 0.3。
手続き（SPEC §2.1・§2.3）: 長さ L 固定・早期打ち切りなし。候補は学習前（epoch 0、出発点そのもの）と各 epoch で、val の macro Jaccard が
最良のものを選ぶ（同値なら早い方）。最後の epoch の値も保存する。

記録（完了判定 c・d）: 学習の前後の時間ヘッドの重みの hash、学習前の val の値と出発点（TO 単独の run の metrics.json）の値、
学習前のロジットと TO 単独のロジットの差の最大。

    .venv/bin/python …/w1_train.py --group vlm --arm pred --seed 42 --lr-scale 1 --head-ckpt <TO の best.pth>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import time
from pathlib import Path

import rw_common as W
import torch
import torch.nn.functional as F
from torch import nn

import w2_train as W2  # noqa: E402  前の契約の道具
from stage2pilot import dp_train as T  # noqa: E402

C, R = W.C, W.R
F18 = W.S / "T-2026-10-18-stage2-pilot-folda/signals"
T2P = W.O / "inputs/grasp_hand_graph_t2p/graph"           # andrew から読むだけで写した場合の置き場（無ければ群 3・4・5 は省く）
LR, WD, SMOOTH = T.STOP["lr"], T.STOP["weight_decay"], T.STOP["smoothing_weight"]


def files(group, arm):
    """腕の信号のファイル {part: path}。空の腕は形を取るためのファイル（w2_train.files と同じ表で、置き場だけ本契約）。"""
    o = W.O / "signals"
    table = {
        "d3": {"pred": {"train": F18 / "cf/D0-INST-UQ_train.npz", "val": F18 / "final/D0-INST-UQ_val.npz"},
               "shuffle": {p: o / f"d3/shuffle_{p}.npz" for p in ("train", "val")},
               "rescored": {p: W.O / f"inputs/rescored/rescored_{p}.npz" for p in ("train", "val")}},
        "gr": {"D": {p: T2P / f"D-CF_{p}.npz" for p in ("train", "val")},
               "DGH-U": {p: T2P / f"DGH-U-CF_{p}.npz" for p in ("train", "val")},
               "DGH": {p: T2P / f"DGH-CF_{p}.npz" for p in ("train", "val")},
               "DGH-S": {p: o / f"graph/DGH-CFS_{p}.npz" for p in ("train", "val")}},
        "vlm": {"pred": {p: o / f"vlm/vec_{p}.npz" for p in ("train", "val")},
                "shuffle": {p: o / f"vlm/vec_shuffle_{p}.npz" for p in ("train", "val")}},
    }
    if arm == "empty":
        arm = {"d3": "pred", "gr": "D", "vlm": "pred"}[group]
    return table[group][arm]


W2.files = files                 # w2_train.Sig が読む置き場の表を本契約のものに差し替える


def state_hash(state) -> str:
    h = hashlib.sha256()
    for k in sorted(state):
        h.update(k.encode())
        h.update(state[k].detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def last_tenth(best_epoch, epochs):
    """未収束の印: 最良の epoch が長さの最後の一割（切り上げで数える）に在る。"""
    return best_epoch > epochs - math.ceil(epochs / 10)


def head_run_metrics(head_ckpt):
    """出発点の TO 単独の run の metrics.json（checkpoints/best.pth の二つ上の実験フォルダ）。"""
    p = Path(head_ckpt).resolve().parents[1] / "metrics.json"
    return json.loads(p.read_text()) if p.exists() else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", choices=["d3", "gr", "vlm", "all"], required=True)
    ap.add_argument("--arm", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--lr-scale", type=float, required=True)
    ap.add_argument("--head-ckpt", required=True, help="同じ seed の、本契約で学んだ TO 単独の選んだ checkpoint")
    ap.add_argument("--epochs", type=int, default=W.L_DEFAULT)
    ap.add_argument("--gr-L", type=int, choices=[1, 2], default=1)
    ap.add_argument("--all-d3", choices=["pred", "rescored"], default="pred")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    R.seed_all(a.seed)
    feats = C.load_features()
    tr_v, train_v = R.video_data("train", feats)
    va_v, val_v = R.video_data("val", feats)
    head, head_state = W2.load_head(a.head_ckpt)
    if head_state.get("seed") != a.seed:
        raise SystemExit(f"受け取り手の seed {head_state.get('seed')} が run の seed {a.seed} と違う")
    p_tr, p_va = W2.parts_for(a, "train"), W2.parts_for(a, "val")
    model = W2.build(a, head, p_tr).cuda()
    if T.apply_scope(model, "W1"):
        raise SystemExit("W1 で受け取り手のパラメータが学ぶ集合に入った")
    sc = T.scope_report(model, "W1")
    if not sc["equal"] or sc["n_receiver_trainable"] != 0:
        raise SystemExit("学ぶ集合が W1 の定義と一致しない")
    train = W2.make_data(train_v, p_tr)
    val = W2.make_data(val_v, p_va)
    weights, counts = R.class_weights(train_v)
    ce = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device="cuda"))
    iface_params = list(model.iface.parameters())
    lr = LR * a.lr_scale
    opt = torch.optim.AdamW(iface_params, lr=lr, weight_decay=WD)
    head_alone = W2.load_head(a.head_ckpt)[0]
    init_diff = W2.max_diff_vs_head(model, head_alone, val, a.group)
    init_m, init_probs = W2.evaluate(model, val, a.group)
    head_metrics = head_run_metrics(a.head_ckpt)
    head_sha_before = state_hash(model.head.state_dict())
    gtxt = f"-L{a.gr_L}" if a.group in ("gr", "all") else ""
    cfg = {"group": a.group, "arm": a.arm, "seed": a.seed, "lr_scale": a.lr_scale, "lr_iface": lr,
           "weight_decay": WD, "lr_schedule": "constant", "epochs": a.epochs, "early_stopping": None,
           "selection": "best val macro Jaccard over {epoch 0 (before training)} ∪ epochs 1..L (fixed length, ties keep the earlier)",
           "scope": "W1", "scope_check": sc,
           "receiver": {"arch": "TO", "ckpt": a.head_ckpt, "ckpt_sha256": C.sha256(a.head_ckpt),
                        "ckpt_epoch": head_state.get("epoch"), "ckpt_lr_scale": head_state.get("lr_scale"),
                        "mode": "W1: frozen, eval (dropout off)",
                        "run_phase_jaccard": (head_metrics or {}).get("phase_jaccard")},
           "gr_L": a.gr_L if a.group in ("gr", "all") else None, "all_d3": a.all_d3 if a.group == "all" else None,
           "k_tokens": W2.K_TOK, "gr_N": W2.N_GR, "smoothing_weight": SMOOTH,
           "signals_train": {g: s.record() for g, s in p_tr.items()}, "signals_val": {g: s.record() for g, s in p_va.items()},
           "iface_params": int(sum(p.numel() for p in iface_params)), "videos": {"train": tr_v, "val": va_v},
           "class_counts": counts.tolist(), "init_max_abs_logit_diff_vs_TO": init_diff,
           "init_phase_jaccard": init_m["phase_jaccard"], "features_sha256": C.sha256(C.PT_CACHE)}
    desc = (f"{a.group}{gtxt}_{a.arm}{'-' + a.all_d3 if a.group == 'all' and a.arm != 'empty' else ''}"
            f"_lr{a.lr_scale:g}_L{a.epochs}{a.label}")
    manager, tracking = W.new_run("rw_w1", desc, a.seed, cfg)
    ed = manager.exp_dir
    best = {**init_m, "epoch": 0}
    best_probs = init_probs
    torch.save({"iface": model.iface.state_dict(), "epoch": 0, "group": a.group, "arm": a.arm, "seed": a.seed},
               ed / "checkpoints/best.pth")
    history = [{"epoch": 0, "train_loss": None, **init_m}]
    no_grad, started = 0, time.monotonic()
    probs = init_probs
    for epoch in range(1, a.epochs + 1):
        model.train()
        order = list(range(len(train)))
        random.shuffle(order)
        total = 0.0
        for i in order:
            _, x, sigs, y = train[i]
            outs = W2.forward(model, x, sigs, a.group)
            loss = sum(ce(o[0].T, y) for o in outs)
            for o in outs:
                logp = F.log_softmax(o, dim=1)
                loss = loss + SMOOTH * F.mse_loss(logp[:, :, 1:], logp[:, :, :-1].detach(),
                                                  reduction="none").clamp(max=16).mean()
            if not torch.isfinite(loss):
                raise RuntimeError(f"非数の損失 epoch {epoch}")
            total += float(loss)
            if not loss.requires_grad:
                no_grad += 1
                continue
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        val_m, probs = W2.evaluate(model, val, a.group)
        history.append({"epoch": epoch, "train_loss": total / len(order), **val_m})
        tracking.log({"train/loss": total / len(order), "val/jaccard": val_m["phase_jaccard"],
                      "val/accuracy": val_m["phase_accuracy"]}, step=epoch)
        if val_m["phase_jaccard"] > best["phase_jaccard"]:
            best = {**val_m, "epoch": epoch}
            best_probs = probs
            torch.save({"iface": model.iface.state_dict(), "epoch": epoch, "group": a.group, "arm": a.arm, "seed": a.seed},
                       ed / "checkpoints/best.pth")
    head_sha_after = state_hash(model.head.state_dict())
    sha_best = R.save_probs(ed / "predictions/val_probs_best.npz", best_probs)
    sha_last = R.save_probs(ed / "predictions/val_probs_last.npz", probs)
    R.write_json(ed / "logs/history.json", history)
    last = history[-1]
    start_value = (head_metrics or {}).get("phase_jaccard")
    metrics = {"phase_jaccard": best["phase_jaccard"], "phase_accuracy": best["phase_accuracy"],
               "phase_macro_f1": best["phase_macro_f1"], "best_epoch": best["epoch"], "epochs": a.epochs,
               "best_in_last_tenth": last_tenth(best["epoch"], a.epochs),
               "per_video": best["per_video"], "last": {k: last[k] for k in ("epoch", "phase_jaccard", "phase_accuracy")},
               "init_phase_jaccard": init_m["phase_jaccard"], "init_phase_accuracy": init_m["phase_accuracy"],
               "start_run_phase_jaccard": start_value,
               "init_equals_start_value": start_value is not None and init_m["phase_jaccard"] == start_value,
               "init_max_abs_logit_diff_vs_TO": init_diff,
               "head_sha256_before": head_sha_before, "head_sha256_after": head_sha_after,
               "head_unchanged": head_sha_before == head_sha_after,
               "steps_without_grad": no_grad, "elapsed_seconds": time.monotonic() - started,
               "ckpt": str(ed / "checkpoints/best.pth"), "ckpt_sha256": C.sha256(ed / "checkpoints/best.pth"),
               "val_probs_best_sha256": sha_best, "val_probs_last_sha256": sha_last}
    manager.log_metrics(metrics)
    manager.log_per_class_ap(best["phase_per_class_jaccard"])
    manager.log_eval_recipe({"test_cfg": {"task": "phase", "inference_protocol": "offline", "jaccard_mode": "strict",
                                          "split": "val"}})
    (ed / "notes.md").write_text(
        f"# 非公式（{W.TASK_ID}） W1 {a.group}{gtxt} {a.arm} lr×{a.lr_scale:g} seed {a.seed} L {a.epochs}\n\n"
        f"受け取り手は同じ seed の bengio の TO 単独の選んだ checkpoint（凍結）。界面だけを学ぶ（W1）。長さ固定・早期打ち切りなし、"
        f"学習前（epoch 0）と各 epoch のうち val の macro Jaccard が最良の epoch {best['epoch']} を選ぶ。test は通していない。\n"
        f"best val macro Jaccard {best['phase_jaccard']} / accuracy {best['phase_accuracy']}、学習前 {init_m['phase_jaccard']}"
        f"（出発点の run の値 {start_value}）。時間ヘッドの重みの hash は学習の前後で {'一致' if head_sha_before == head_sha_after else '不一致'}\n")
    tracking.finish()
    print(f"RC_RUN_COMPLETE {ed} jaccard={best['phase_jaccard']:.6f} epoch={best['epoch']}", flush=True)


if __name__ == "__main__":
    main()
