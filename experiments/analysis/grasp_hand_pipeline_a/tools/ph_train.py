"""工程塔の学習（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio、SPEC §5、Task D）。本体の .venv。

群（SPEC §5.3）と界面（dp_model。各界面の最後の層は零初期化）:
    TO   時間ヘッド単独（界面なし）。12-07 の head_train と同じ手続き
    T1   D1-L1 concat 15     空・予測(D0)・予測(D0r)・入れ替え(D0r)
    T2   D1-L2 concat 3840   空・予測(D0-RT)・入れ替え
    T3   D2 film 15          空・予測(D0)・予測(D0r)・入れ替え(D0r)
    T4   D3-L2 attn          空（トークン 0 個）・予測(元の点数)・予測(3.4 の点数)・入れ替え(3.4 の点数)
    M1   HS concat 45 / M2 HS logit_corr 45 / M3 HELD concat 15 / M4 HELD logit_corr 15
                             空・予測・入れ替え・持つ手だけ入れ替え
    S1   SPLIT concat 30     空・予測・持つ手だけ入れ替え
    S2   4.3 のトークン attn  空・予測・持つ手だけ入れ替え
    G    graph（N 10、段数 1 か 2）  空（D の形の零）・D・DGH-U・DGH・DGH-S
    ALL  T の 1 つと M の 1 つを MultiReceiver（extra_types=True）で同時に渡す。空・予測
トークン（T4・S2）は［15 クラスの点数｜枠 4｜埋め込み 256｜出所の印 0（予測）｜（S2 だけ）持つ手 3］。12-07 の w2_train と同じく上位 10 行。
予測の信号は交差適合あり（train は動画を学んでいない半分の塔、val は確定の塔）。信号の置き場は gp_common.SIG（GHP_SIGNALS で替えられる）。

学習範囲（SPEC §5.2）:
    W2    12-07 の w2_train と同じ。受け取り手 = 同じ seed の TO 単独の選んだ checkpoint（--head-ckpt）、界面 ＋ 時間ヘッドの最後の段を学ぶ
          （dp_train.apply_scope "W2"、scope_report で定義と照合）、時間ヘッドは eval（dropout なし）、AdamW 二群（lr 5e-4 × 倍率、wd 0.01）、学習率一定
    full  界面 ＋ 時間ヘッドの全体。TO 単独と同じ初期化と手続き: seed → 特徴 → 動画 → 重み → TeCNO を作る（head_train と同じ順）→ 界面を作る。
          時間ヘッドは学習中 train（dropout あり）、AdamW 二群（界面・時間ヘッドとも lr 5e-4 × 倍率、wd 0.01）、
          LinearLR(0.5 → 1、2 epoch) の後に cosine（T_max = L − 2）。scope_report "W3"（界面 ＋ head.）で定義と照合
共通: 一動画が一 batch、各段の重みつき交差エントロピー（train の逆頻度）＋ 平滑化 0.3、長さ L 固定・早期打ち切りなし、
epoch ごとに val を評価して macro Jaccard が最良の epoch を選ぶ。最後の epoch の値も保存。

    .venv/bin/python …/ph_train.py --group T1 --arm pred_D0r --scope W2 --seed 42 --lr-scale 1 --head-ckpt <TO の best.pth>
    .venv/bin/python …/ph_train.py --group TO --scope full --seed 42 --lr-scale 1
"""
from __future__ import annotations

import argparse
import math
import os
import random
import time
from pathlib import Path

import gp_common as G
import numpy as np
import rc_common as R
import torch
import torch.nn.functional as F
from gp_common import C
from stage2pilot import dp_train as DT  # noqa: E402
from stage2pilot.dp_model import DPReceiver, MultiReceiver  # noqa: E402
from torch import nn

LR, WD, WARMUP, SMOOTH = 5e-4, 0.01, 2, 0.3
K_TOK, N_GR, GR_ROWS, TOK_BASE = 10, 10, 30, 15 + 4 + 256
TYPE = {"T1": "concat", "T2": "concat", "T3": "film", "T4": "attn", "M1": "concat", "M2": "logit_corr", "M3": "concat",
        "M4": "logit_corr", "S1": "concat", "S2": "attn", "G": "graph"}
ARMS = {"T1": ("empty", "pred_D0", "pred_D0r", "shuffle_D0r"), "T2": ("empty", "pred", "shuffle"),
        "T3": ("empty", "pred_D0", "pred_D0r", "shuffle_D0r"), "T4": ("empty", "pred_orig", "pred_resc", "shuffle_resc"),
        **{m: ("empty", "pred", "shuffle", "hs") for m in ("M1", "M2", "M3", "M4")},
        "S1": ("empty", "pred", "hs"), "S2": ("empty", "pred", "hs"), "G": ("empty", "D", "DGH-U", "DGH", "DGH-S"),
        "ALL": ("empty", "pred")}
ALL_PRED = {"T1": "pred_D0r", "T2": "pred", "T3": "pred_D0r", "T4": "pred_resc", "M1": "pred", "M2": "pred", "M3": "pred", "M4": "pred"}
PARTS = ("train", "val")
SCORES = os.environ.get("GHP_SCORES", "rescored")   # 信号の点数の置き場（SIG/<SCORES>）。対照と試走だけが "orig" に替える（3.4 の点数ができる前に形を確かめるため）


def files(group, arm):
    """腕の信号のファイル {part: path}。空の腕は形を取るためのファイル（予測の腕と同じ形）。"""
    rs = G.SIG / SCORES

    def f18(name):
        return {p: G.mat(f"{G.F18}/{'cf' if p == 'train' else 'final'}/{name}_{p}.npz") for p in PARTS}

    def sig(fmt):
        return {p: Path(str(fmt).format(p=p)) for p in PARTS}

    vec = {"HS": "HS", "HELD": "HELD", "SPLIT": "SPLIT"}
    table = {
        "T1": {"pred_D0": f18("D0"), "pred_D0r": sig(rs / "D0r_{p}.npz"), "shuffle_D0r": sig(rs / "shuffle/D0r_{p}.npz")},
        "T2": {"pred": f18("D0-RT"), "shuffle": sig(G.SIG / "shuffle/D0-RT_{p}.npz")},
        "T4": {"pred_orig": f18("D0-INST-UQ"), "pred_resc": sig(rs / "d3_{p}.npz"), "shuffle_resc": sig(rs / "shuffle/d3_{p}.npz")},
        "S2": {"pred": sig(rs / "s2_{p}.npz"), "hs": sig(rs / "hs_s2_{p}.npz")},
        "G": {"D": sig(rs / "graph_sideonly/D_{p}.npz"), "DGH-U": sig(rs / "graph_sideonly/DGH-U_{p}.npz"),
              "DGH": sig(rs / "graph_sideonly/DGH_{p}.npz"), "DGH-S": sig(rs / "shuffle/graph_sideonly/DGH_{p}.npz")},
    }
    table["T3"] = table["T1"]
    for g, v in (("M1", "HS"), ("M2", "HS"), ("M3", "HELD"), ("M4", "HELD"), ("S1", "SPLIT")):
        table[g] = {"pred": sig(rs / f"{vec[v]}_{{p}}.npz"), "shuffle": sig(rs / f"shuffle/{vec[v]}_{{p}}.npz"),
                    "hs": sig(rs / f"hs_{vec[v]}_{{p}}.npz")}
    if arm == "empty":
        arm = {"T1": "pred_D0", "T3": "pred_D0", "T4": "pred_orig", "G": "D"}.get(group, "pred")
    return table[group][arm]


class Sig:
    """フレーム名 → 信号。attn はトークンと有効の印、graph は術具 N 行と手 2 行、ほかはベクトル。"""

    def __init__(self, group, arm, part):
        self.group, self.arm, self.part, self.type = group, arm, part, TYPE[group]
        self.path = files(group, arm)[part]
        with np.load(self.path) as d:
            frames = [str(f) for f in d["frame_ids"]]
            x = d["x"].astype(np.float32)
        C.assert_no_test(frames, f"ph {group} {arm} {part}")
        self.ix = {f: i for i, f in enumerate(frames)}
        self.empty = arm == "empty"
        if self.type == "attn":
            assert x.shape[1] >= K_TOK and x.shape[2] in (TOK_BASE, TOK_BASE + 3), x.shape
            x = x[:, :K_TOK]
            x = np.concatenate([x[..., :TOK_BASE], np.zeros(x.shape[:2] + (1,), np.float32), x[..., TOK_BASE:]], -1)   # 出所の印 0
        elif self.type == "graph":
            assert x.shape[1] == GR_ROWS + 2 and x.shape[2] == 27, x.shape
            x = np.concatenate([x[:, :N_GR], x[:, GR_ROWS:GR_ROWS + 2]], 1)
        self.dim = x.shape[-1]
        if self.empty and self.type != "attn":
            x = np.zeros_like(x)
        self.x = x

    def iface(self, gr_L):
        kw = {"gr": {"n_tools": N_GR, "layers": gr_L, "k": 64}} if self.type == "graph" else {}
        return self.type, self.dim, kw

    def for_frames(self, frames, device):
        rows = [self.ix[f] for f in frames]
        if self.type == "attn":
            if self.empty:
                return (torch.zeros(len(frames), 0, self.dim, device=device),
                        torch.zeros(len(frames), 0, dtype=torch.bool, device=device))
            t = self.x[rows]
            return torch.from_numpy(t).to(device), torch.ones(t.shape[:2], dtype=torch.bool, device=device)
        return torch.from_numpy(self.x[rows]).to(device), None

    def record(self):
        return {"group": self.group, "arm": self.arm, "part": self.part, "type": self.type, "path": str(self.path),
                "resolved": str(Path(self.path).resolve()), "sha256": C.sha256(self.path), "dim": self.dim, "empty": self.empty}


def parts_for(a, part):
    if a.group == "TO":
        return {}
    if a.group == "ALL":
        return {g: Sig(g, "empty" if a.arm == "empty" else ALL_PRED[g], part) for g in (a.all_t, a.all_m)}
    return {a.group: Sig(a.group, a.arm, part)}


def build(a, head, parts):
    if a.group == "TO":
        return head
    if a.group == "ALL":
        return MultiReceiver(head, {g: s.iface(a.gr_L) for g, s in parts.items()}, extra_types=True)
    t, dim, kw = parts[a.group].iface(a.gr_L)
    return DPReceiver(head, t, dim, **kw)


def forward(model, x, sigs, group):
    if group == "TO":
        return model(x.T[None])
    if group == "ALL":
        return model(x, sigs)
    s, m = sigs[group]
    return model(x, s, m)


def make_data(videos, parts, device="cuda"):
    return [(video, x, {g: s.for_frames(frames, device) for g, s in parts.items()}, y) for video, frames, x, y in videos]


@torch.no_grad()
def evaluate(model, data, group):
    model.eval()
    pred, ys, probs = {}, {}, {}
    for video, x, sigs, y in data:
        out = forward(model, x, sigs, group)[-1][0]
        pred[video] = out.argmax(0).cpu().numpy()
        ys[video] = y.cpu().numpy()
        probs[video] = torch.softmax(out, 0).T.cpu().numpy()
    return R.phase_eval(pred, ys), probs


@torch.no_grad()
def max_diff_vs_head(model, head, data, group):
    model.eval()
    head.eval()
    d = 0.0
    for _, x, sigs, _ in data:
        d = max(d, float((forward(model, x, sigs, group)[-1] - head(x.T[None])[-1]).abs().max()))
    return d


def load_head(path):
    from egosurgery.models.heads.tecno_head import TeCNO
    h = TeCNO(**C.PT_ARCH, causal=False)
    st = torch.load(path, map_location="cpu")
    if st.get("arch") not in (None, "TO"):
        raise SystemExit(f"受け取り手が TO でない: {st.get('arch')}")
    h.load_state_dict(st["model"])
    return h.cuda().eval(), st


def marked(best_epoch, epochs):
    """未収束の印（SPEC §5.1）: 最良の epoch が長さ L の最後の一割（epoch > L − ceil(L/10)）。"""
    return best_epoch > epochs - math.ceil(epochs / 10)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", choices=["TO", *TYPE, "ALL"], required=True)
    ap.add_argument("--arm", default="none")
    ap.add_argument("--scope", choices=["W2", "full"], required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--lr-scale", type=float, required=True)
    ap.add_argument("--head-ckpt", default=None, help="W2: 同じ seed の TO 単独の選んだ checkpoint")
    ap.add_argument("--epochs", type=int, default=G.L_DEFAULT)
    ap.add_argument("--gr-L", type=int, choices=[1, 2], default=1)
    ap.add_argument("--all-t", choices=["T1", "T2", "T3", "T4"], default=None)
    ap.add_argument("--all-m", choices=["M1", "M2", "M3", "M4"], default=None)
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    if a.group == "TO":
        if a.scope != "full" or a.arm != "none":
            raise SystemExit("TO は --scope full、腕なし")
    elif a.arm not in ARMS[a.group]:
        raise SystemExit(f"{a.group} の腕は {ARMS[a.group]}")
    if a.group == "ALL" and not (a.all_t and a.all_m):
        raise SystemExit("ALL は --all-t と --all-m を渡す")
    if a.scope == "W2" and not a.head_ckpt:
        raise SystemExit("W2 は --head-ckpt を渡す")
    G.seed_all(a.seed)
    feats = C.load_features()
    tr_v, train_v = R.video_data("train", feats)
    va_v, val_v = R.video_data("val", feats)
    weights, counts = R.class_weights(train_v)
    head_state = {}
    if a.scope == "full":
        from egosurgery.models.heads.tecno_head import TeCNO
        head = TeCNO(**C.PT_ARCH, causal=False).cuda()                   # head_train と同じ順で作る（同じ seed なら同じ初期値）
        head_init = {k: v.clone() for k, v in head.state_dict().items()}
    else:
        head, head_state = load_head(a.head_ckpt)
        if head_state.get("seed") not in (None, a.seed):
            raise SystemExit(f"受け取り手の seed {head_state.get('seed')} が run の seed {a.seed} と違う")
    p_tr, p_va = parts_for(a, "train"), parts_for(a, "val")
    model = build(a, head, p_tr).cuda()
    if a.group == "TO":
        recv = list(model.parameters())
        sc = {"scope": "full", "equal": True, "note": "時間ヘッド単独。全パラメータを学ぶ"}
        iface_params = []
    else:
        recv = DT.apply_scope(model, "W2" if a.scope == "W2" else "W3")
        sc = DT.scope_report(model, "W2" if a.scope == "W2" else "W3")
        if not sc["equal"]:
            raise SystemExit("学ぶ集合が学習範囲の定義と一致しない")
        iface_params = list(model.iface.parameters())
    train = make_data(train_v, p_tr)
    val = make_data(val_v, p_va)
    ce = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device="cuda"))
    lr = LR * a.lr_scale
    groups = ([{"params": iface_params}] if iface_params else []) + [{"params": recv}]
    opt = torch.optim.AdamW(groups, lr=lr, weight_decay=WD)
    sched = None
    if a.scope == "full":
        warm = torch.optim.lr_scheduler.LinearLR(opt, start_factor=0.5, total_iters=WARMUP)
        cos = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=a.epochs - WARMUP)
        sched = torch.optim.lr_scheduler.SequentialLR(opt, [warm, cos], [WARMUP])
    if a.scope == "W2":
        ref = load_head(a.head_ckpt)[0]
    else:
        from egosurgery.models.heads.tecno_head import TeCNO
        ref = TeCNO(**C.PT_ARCH, causal=False).cuda()
        ref.load_state_dict(head_init)
    init_diff = max_diff_vs_head(model, ref, val, a.group)
    init_m, _ = evaluate(model, val, a.group)
    del ref
    gtxt = f"-L{a.gr_L}" if a.group == "G" else ""
    alltxt = f"-{a.all_t}{a.all_m}" if a.group == "ALL" else ""
    cfg = {"group": a.group, "arm": a.arm, "scope": a.scope, "seed": a.seed, "lr_scale": a.lr_scale, "lr": lr,
           "weight_decay": WD, "epochs": a.epochs, "early_stopping": None,
           "lr_schedule": "constant" if a.scope == "W2" else f"LinearLR(0.5→1, {WARMUP}) then cosine T_max {a.epochs - WARMUP}",
           "selection": "best val macro Jaccard over epochs (fixed length)", "scope_check": sc,
           "receiver": ({"arch": "TO", "ckpt": a.head_ckpt, "ckpt_sha256": C.sha256(a.head_ckpt), "ckpt_epoch": head_state.get("epoch"),
                         "ckpt_lr_scale": head_state.get("lr_scale"), "mode": "W2: last refine stage trained, eval (dropout off)"}
                        if a.scope == "W2" else
                        {"arch": "TO", "init": f"seed {a.seed}（head_train と同じ順で作る）", "mode": "full: whole head trained, train (dropout on)"}),
           "gr_L": a.gr_L if a.group == "G" else None, "all_t": a.all_t, "all_m": a.all_m,
           "all_arms": {g: s.arm for g, s in p_tr.items()} if a.group == "ALL" else None,
           "k_tokens": K_TOK, "gr_N": N_GR, "smoothing_weight": SMOOTH, "signals_dir": str(G.SIG),
           "signals_train": {g: s.record() for g, s in p_tr.items()}, "signals_val": {g: s.record() for g, s in p_va.items()},
           "iface_params": int(sum(p.numel() for p in iface_params)), "videos": {"train": tr_v, "val": va_v},
           "class_counts": counts.tolist(), "init_max_abs_logit_diff_vs_head": init_diff,
           "init_phase_jaccard": init_m["phase_jaccard"], "features": str(C.PT_CACHE), "features_sha256": C.sha256(C.PT_CACHE)}
    arm = "" if a.group == "TO" else f"_{a.arm}"
    desc = f"{a.scope}_{a.group}{gtxt}{alltxt}{arm}_lr{a.lr_scale:g}_L{a.epochs}{a.label}"
    manager, tracking = G.new_run("ghp_ph", desc, a.seed, cfg)
    history, best, best_probs, no_grad = [], None, None, 0
    started = time.monotonic()
    state0 = {k: v.clone() for k, v in model.state_dict().items()} if a.group == "TO" else \
        {k: v.clone() for k, v in model.head.state_dict().items()}
    for epoch in range(1, a.epochs + 1):
        model.train()
        if a.scope == "full" and a.group != "TO":
            model.head.train()                                          # 全体: 時間ヘッドも dropout あり（TO 単独と同じ）
        order = list(range(len(train)))
        random.shuffle(order)
        total = 0.0
        for i in order:
            _, x, sigs, y = train[i]
            outs = forward(model, x, sigs, a.group)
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
        cur_lr = opt.param_groups[-1]["lr"]
        val_m, probs = evaluate(model, val, a.group)
        history.append({"epoch": epoch, "train_loss": total / len(order), "lr": cur_lr, **val_m})
        tracking.log({"train/loss": total / len(order), "val/jaccard": val_m["phase_jaccard"],
                      "val/accuracy": val_m["phase_accuracy"], "lr": cur_lr}, step=epoch)
        if best is None or val_m["phase_jaccard"] > best["phase_jaccard"]:
            best = {**val_m, "epoch": epoch}
            best_probs = probs
            if a.group == "TO":
                torch.save({"model": model.state_dict(), "epoch": epoch, "arch": "TO", "seed": a.seed, "lr_scale": a.lr_scale},
                           manager.exp_dir / "checkpoints/best.pth")
            else:
                torch.save({"iface": model.iface.state_dict(), "receiver": model.head.state_dict(), "epoch": epoch,
                            "group": a.group, "arm": a.arm, "scope": a.scope, "seed": a.seed}, manager.exp_dir / "checkpoints/best.pth")
        if sched is not None:
            sched.step()
    now = model.state_dict() if a.group == "TO" else model.head.state_dict()
    last_stage = f"refine_stages.{len(head.refine_stages) - 1}."
    ed = manager.exp_dir
    sha_best = R.save_probs(ed / "predictions/val_probs_best.npz", best_probs)
    sha_last = R.save_probs(ed / "predictions/val_probs_last.npz", probs)
    G.write_json(ed / "logs/history.json", history)
    last = history[-1]
    metrics = {"phase_jaccard": best["phase_jaccard"], "phase_accuracy": best["phase_accuracy"],
               "phase_macro_f1": best["phase_macro_f1"], "best_epoch": best["epoch"], "epochs": a.epochs,
               "best_in_last_tenth": marked(best["epoch"], a.epochs),
               "per_video": best["per_video"], "last": {k: last[k] for k in ("epoch", "phase_jaccard", "phase_accuracy")},
               "init_phase_jaccard": init_m["phase_jaccard"], "init_max_abs_logit_diff_vs_head": init_diff,
               "receiver_last_stage_changed": any(not torch.equal(state0[k], now[k]) for k in state0 if k.startswith(last_stage)),
               "receiver_outside_last_stage_changed": any(not torch.equal(state0[k], now[k]) for k in state0 if not k.startswith(last_stage)),
               "steps_without_grad": no_grad, "elapsed_seconds": time.monotonic() - started,
               "ckpt": str(ed / "checkpoints/best.pth"), "ckpt_sha256": C.sha256(ed / "checkpoints/best.pth"),
               "val_probs_best_sha256": sha_best, "val_probs_last_sha256": sha_last}
    manager.log_metrics(metrics)
    manager.log_per_class_ap(best["phase_per_class_jaccard"])
    manager.log_eval_recipe({"test_cfg": {"task": "phase", "inference_protocol": "offline", "jaccard_mode": "strict", "split": "val"}})
    (ed / "notes.md").write_text(
        f"# 非公式（{G.TASK_ID}） {a.scope} {a.group}{gtxt}{alltxt}{arm} lr×{a.lr_scale:g} seed {a.seed} L {a.epochs}\n\n"
        f"長さ固定・早期打ち切りなし、val の macro Jaccard が最良の epoch {best['epoch']} を選ぶ。test は通していない。\n"
        f"best val macro Jaccard {best['phase_jaccard']} / accuracy {best['phase_accuracy']}、学習前 {init_m['phase_jaccard']}\n")
    tracking.finish()
    print(f"RC_RUN_COMPLETE {ed} jaccard={best['phase_jaccard']:.6f} epoch={best['epoch']}", flush=True)


if __name__ == "__main__":
    main()
