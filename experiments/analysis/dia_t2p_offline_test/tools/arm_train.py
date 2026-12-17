"""Task F: 検出塔から工程塔へ渡す腕の学習（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC §2.5・§2.6）。本体の .venv。

型は scripts/stage2pilot/dp_train.py の TYPES、界面は dp_model.DPReceiver、学習範囲は dp_train.apply_scope と scope_report の定義のまま:
    D1-L1  concat、D0（15）         D1-L2  concat、D0-RT（3840）      D2  film、D0（15）
    D3-L2  attn、D0-INST-UQ の先頭 10 行 ×［15 クラスの点数｜枠 4｜埋め込み 256｜出所の印 0］（12-07 の契約と同じ変種）
腕: empty（vec は零、D3-L2 はトークン 0 個）、pred_noCF（train も確定の検出塔）、pred_CF（train は半分の検出塔、
    signals/cf）、shuffle（pred_noCF の値をフレームとの対応だけ入れ替えたもの。fix 契約の signals/shuffle）。val は確定の検出塔の出力。
受け取り手: 同じ seed の工程塔単独（八工程、offline）の選んだ checkpoint（tower_selection.json）。W1 は界面だけ、W2 は界面 ＋ 最後の段、
    W3 は界面 ＋ 時間ヘッドの全体。時間ヘッドは eval（dropout なし。dp_train と同じ）。
学習: 一動画が一 batch、各段の重みつき交差エントロピー（八工程、disinfection は ignore）＋ 平滑化 0.3、AdamW の二つの群
    （界面: 5e-4 × 倍率・wd 0.01、受け取り手: 5e-4 × 倍率・wd 0.01。dp_train の STOP と RECEIVER の値に同じ倍率）、学習率一定、
    L = 50 固定。候補は学習前（epoch 0 = 出発点）と各 epoch、val の macro Jaccard（小数第四位までの丸め）が最良、同点は早い方。
選んだ状態（界面と受け取り手）を保存する（test の採点は score_test.py が選定の記録を確かめてから行う）。

    .venv/bin/python …/arm_train.py --type D2 --scope W1 --arm pred_noCF --mult 1 --seed 42
"""
from __future__ import annotations

import argparse
import hashlib
import math
import random
import time
from pathlib import Path

import dt_common as D
import numpy as np
import phase_metrics as PM
import torch
import torch.nn.functional as F
from dt_common import C
from stage2pilot import dp_train as T  # noqa: E402
from stage2pilot.dp_model import DPReceiver  # noqa: E402
from torch import nn

SIG_OF = {"D1-L1": "D0", "D1-L2": "D0-RT", "D2": "D0", "D3-L2": "D0-INST-UQ"}
K_TOK = 10
TOK_BASE = 15 + 4 + 256
TYPES = tuple(SIG_OF)
SCOPES = ("W1", "W2", "W3")
ARMS = ("empty", "pred_noCF", "pred_CF", "shuffle")


def signal_path(type_name, arm, part):
    """腕の信号のファイル。空の腕は形を取るために pred_noCF のファイル。test は本契約の置き場（score の経路だけ）。"""
    s = SIG_OF[type_name]
    if part == "test":
        sub = "shuffle" if arm == "shuffle" else "final"
        return D.O / f"signals/det/{sub}/{s}_test.npz"
    if arm == "shuffle":
        return D.SHUF / f"{s}_{part}.npz"
    if arm == "pred_CF" and part == "train":
        return D.F18 / f"cf/{s}_train.npz"
    return D.F18 / f"final/{s}_{part}.npz"


class Sig:
    def __init__(self, type_name, arm, part):
        self.type, self.arm, self.part = type_name, arm, part
        self.path = signal_path(type_name, arm, part)
        with np.load(self.path) as d:
            frames = [str(f) for f in d["frame_ids"]]
            x = d["x"].astype(np.float32)
        if part != "test":
            C.assert_no_test(frames, f"arm {type_name} {arm} {part}")
        self.ix = {f: i for i, f in enumerate(frames)}
        self.empty = arm == "empty"
        self.kind = T.TYPES[type_name][1]
        if self.kind == "tok":
            assert x.shape[1] >= K_TOK and x.shape[2] == TOK_BASE, x.shape
            self.x = x[:, :K_TOK]
            self.dim = TOK_BASE + 1
        else:
            self.x = np.zeros_like(x) if self.empty else x
            self.dim = x.shape[1]

    def for_frames(self, frames, device="cuda"):
        rows = [self.ix[f] for f in frames]
        if self.kind == "tok":
            if self.empty:
                return (torch.zeros(len(frames), 0, self.dim, device=device),
                        torch.zeros(len(frames), 0, dtype=torch.bool, device=device))
            t = self.x[rows]
            t = np.concatenate([t, np.zeros(t.shape[:2] + (1,), np.float32)], -1)
            return torch.from_numpy(t).to(device), torch.ones(t.shape[:2], dtype=torch.bool, device=device)
        return torch.from_numpy(self.x[rows]).to(device), None

    def record(self):
        return {"type": self.type, "arm": self.arm, "part": self.part, "path": str(self.path),
                "resolved": str(Path(self.path).resolve()), "sha256": D.sha256(self.path), "dim": self.dim, "empty": self.empty}


def load_head(path, seed):
    from egosurgery.models.heads.tecno_head import TeCNO
    h = TeCNO(**{**C.PT_ARCH, "num_classes": len(D.phase8())}, causal=False)
    st = torch.load(path, map_location="cpu")
    if st.get("seed") != seed or st.get("half") is not None or st.get("num_classes") != len(D.phase8()):
        raise SystemExit(f"受け取り手が同じ seed の確定の八工程の塔でない: {path}")
    h.load_state_dict(st["model"])
    return h.cuda().eval(), st


def tower_ckpt(seed):
    sel = D.read_json(D.ANALYSIS / "tower_selection.json")
    return sel["final"]["seeds"][str(seed)]["ckpt"]


def make_data(seqs, feats, sig):
    out = []
    for video, x_frames, x, y in D.video_tensors(seqs, feats):
        s, m = sig.for_frames(x_frames)
        out.append((video, x_frames, x, s, m, y))
    return out


@torch.no_grad()
def predict(model, data):
    model.eval()
    pred, probs, logits = {}, {}, {}
    for video, _, x, s, m, _ in data:
        out = model(x, s, m)[-1][0]
        pred[video] = out.argmax(0).cpu().numpy()
        probs[video] = torch.softmax(out, 0).T.cpu().numpy()
        logits[video] = out
    return pred, probs, logits


def evaluate(model, data, groups):
    pred, probs, logits = predict(model, data)
    ys = {v: y.cpu().numpy() for v, *_, y in data}
    return PM.all_metrics(pred, ys, D.phase8(), groups), probs, logits


def state_digest(sd, keys):
    h = hashlib.sha256()
    for k in sorted(keys):
        h.update(k.encode())
        h.update(sd[k].detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


def build(type_name, head, dim):
    return DPReceiver(head, T.TYPES[type_name][0], dim).cuda()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--type", choices=TYPES, required=True)
    ap.add_argument("--scope", choices=SCOPES, required=True)
    ap.add_argument("--arm", choices=ARMS, required=True)
    ap.add_argument("--mult", type=float, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--epochs", type=int, default=D.L)
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    D.seed_all(a.seed)
    fold = D.fold()
    feats = D.load_features(D.PT_CACHE, fold["train"] + fold["val"])
    s_tr, s_va = Sig(a.type, a.arm, "train"), Sig(a.type, a.arm, "val")
    assert s_tr.dim == s_va.dim
    train = make_data(D.sequences(fold["train"]), feats, s_tr)
    val = make_data(D.sequences(fold["val"]), feats, s_va)
    weights, counts = D.class_weights8([(v, f, x, y) for v, f, x, _, _, y in train])
    groups = D.read_json(D.ANALYSIS / "phase_groups.json")
    ck = tower_ckpt(a.seed)
    head, head_state = load_head(ck, a.seed)
    torch.manual_seed(a.seed)
    model = build(a.type, head, s_tr.dim)
    recv = T.apply_scope(model, a.scope)
    sc = T.scope_report(model, a.scope)
    if not sc["equal"]:
        raise SystemExit("学ぶ集合が学習範囲の定義と一致しない")
    ce = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device="cuda"), ignore_index=D.IGNORE)
    iface = list(model.iface.parameters())
    groups_opt = [{"params": iface, "lr": T.STOP["lr"] * a.mult, "weight_decay": T.STOP["weight_decay"]}]
    if recv:
        groups_opt.append({"params": recv, "lr": T.RECEIVER["lr"] * a.mult, "weight_decay": T.RECEIVER["weight_decay"]})
    opt = torch.optim.AdamW(groups_opt)
    alone, _ = load_head(ck, a.seed)
    names = [n for n, _ in model.named_parameters()]
    outside = [n for n in names if n not in sc["expected_names"]]
    sd0 = dict(model.named_parameters())
    outside_hash0 = state_digest(sd0, outside)
    inside_hash0 = state_digest(sd0, sc["expected_names"])
    m0, p0, l0 = evaluate(model, val, groups)
    with torch.no_grad():
        init_diff = max(float((l0[v] - alone(x.T[None])[-1][0]).abs().max()) for v, _, x, *_ in val)
    cfg = {"group": "arm", "type": a.type, "iface": T.TYPES[a.type][0], "scope": a.scope, "arm": a.arm, "seed": a.seed,
           "mult": a.mult, "lr_iface": T.STOP["lr"] * a.mult, "lr_receiver": T.RECEIVER["lr"] * a.mult if recv else None,
           "weight_decay": D.WD, "lr_schedule": "constant", "epochs": a.epochs, "early_stopping": None,
           "selection": "best val macro Jaccard over epochs 0..L (epoch 0 = start point; rounded to 4 decimals, earliest on tie)",
           "scope_check": sc, "receiver": {"ckpt": ck, "ckpt_sha256": D.sha256(ck), "ckpt_epoch": head_state.get("epoch"),
                                           "ckpt_mult": head_state.get("mult"), "mode": "eval (dropout off)"},
           "k_tokens": K_TOK if s_tr.kind == "tok" else None, "smoothing_weight": D.SMOOTH,
           "signals_train": s_tr.record(), "signals_val": s_va.record(),
           "iface_params": int(sum(p.numel() for p in iface)), "videos": {"train": fold["train"], "val": fold["val"]},
           "class_counts_in_loss": counts.tolist(), "init_max_abs_logit_diff_vs_tower": init_diff,
           "init_val_macro_jaccard": m0["macro_jaccard"], "features_sha256": D.sha256(D.PT_CACHE),
           "outside_names": outside, "outside_hash_before": outside_hash0, "inside_hash_before": inside_hash0,
           "optim_groups": T.optim_groups(model, opt)}
    desc = f"{a.type}_{a.scope}_{a.arm}_m{D.mult_tag(a.mult)}_L{a.epochs}{a.label}"
    manager, tracking = D.new_run("dt_arm", desc, a.seed, cfg)
    ed = manager.exp_dir

    def save(epoch):
        torch.save({"iface": model.iface.state_dict(), "receiver": model.head.state_dict(), "epoch": epoch,
                    "type": a.type, "scope": a.scope, "arm": a.arm, "seed": a.seed, "mult": a.mult, "tower_ckpt": ck},
                   ed / "checkpoints/best.pth")
    history = [{"epoch": 0, "train_loss": None, **{k: m0[k] for k in ("macro_jaccard", "frame_accuracy")}}]
    best = {"epoch": 0, "metrics": m0, "probs": p0}
    save(0)
    no_grad, started = 0, time.monotonic()
    for epoch in range(1, a.epochs + 1):
        model.train()
        order = list(range(len(train)))
        random.shuffle(order)
        total = 0.0
        for i in order:
            _, _, x, s, m, y = train[i]
            outs = model(x, s, m)
            loss = sum(ce(o[0].T, y) for o in outs)
            for o in outs:
                logp = F.log_softmax(o, dim=1)
                loss = loss + D.SMOOTH * F.mse_loss(logp[:, :, 1:], logp[:, :, :-1].detach(),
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
        mv, probs, _ = evaluate(model, val, groups)
        history.append({"epoch": epoch, "train_loss": total / len(order),
                        **{k: mv[k] for k in ("macro_jaccard", "frame_accuracy", "macro_precision", "macro_recall")}})
        tracking.log({"train/loss": total / len(order), "val/jaccard": mv["macro_jaccard"],
                      "val/accuracy": mv["frame_accuracy"]}, step=epoch)
        if round(mv["macro_jaccard"], 4) > round(best["metrics"]["macro_jaccard"], 4):
            best = {"epoch": epoch, "metrics": mv, "probs": probs}
            save(epoch)
    sd1 = dict(model.named_parameters())
    sha_best = D.save_probs(ed / "predictions/val_probs_best.npz", best["probs"])
    D.write_json(ed / "logs/history.json", history)
    last_tenth = a.epochs - math.ceil(a.epochs / 10)
    vals = [h["macro_jaccard"] for h in history]
    metrics = {"phase_jaccard": best["metrics"]["macro_jaccard"], "best_epoch": best["epoch"], "epochs": a.epochs,
               "best_in_last_tenth": best["epoch"] > last_tenth, "val": best["metrics"],
               "init_val_macro_jaccard": m0["macro_jaccard"], "init_max_abs_logit_diff_vs_tower": init_diff,
               "all_epochs_equal_start": all(v == vals[0] for v in vals),
               "outside_hash_after": state_digest(sd1, outside), "outside_unchanged": state_digest(sd1, outside) == outside_hash0,
               "inside_hash_after": state_digest(sd1, sc["expected_names"]),
               "inside_changed": state_digest(sd1, sc["expected_names"]) != inside_hash0,
               "steps_without_grad": no_grad, "elapsed_seconds": time.monotonic() - started,
               "ckpt": str(ed / "checkpoints/best.pth"), "ckpt_sha256": D.sha256(ed / "checkpoints/best.pth"),
               "val_probs_best_sha256": sha_best, "last": history[-1]}
    manager.log_metrics(metrics)
    manager.log_per_class_ap({p: r["jaccard"] for p, r in best["metrics"]["per_class"].items()})
    manager.log_eval_recipe({"test_cfg": {"task": "phase", "inference_protocol": "offline", "jaccard_mode": "strict",
                                          "split": "val", "classes": D.phase8()}})
    (ed / "notes.md").write_text(
        f"# {D.TASK_ID} 腕 {a.type} {a.scope} {a.arm} lr×{a.mult:g} seed {a.seed} L {a.epochs}\n\n"
        f"受け取り手は同じ seed の工程塔単独の選んだ checkpoint。学習前を含む候補で val の macro Jaccard が最良の epoch {best['epoch']}。"
        f"test は通していない。\nbest val macro Jaccard {best['metrics']['macro_jaccard']}、学習前 {m0['macro_jaccard']}\n")
    tracking.finish()
    print(f"DT_RUN_COMPLETE {ed} jaccard={best['metrics']['macro_jaccard']:.6f} epoch={best['epoch']}", flush=True)


if __name__ == "__main__":
    main()
