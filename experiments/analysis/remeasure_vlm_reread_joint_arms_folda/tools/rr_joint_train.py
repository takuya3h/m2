"""工程塔へ渡す腕の学習（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda、SPEC Task B-2・Task D）。本体の .venv。

前の契約の w2_train.py（experiments/analysis/reclass1_offline_ptower_folda/tools/、書き換えない）の写しに、
「最初から学ぶ」選択肢 --from-scratch を足したもの。指定しなければ前の契約の W2 の経路と同じ処理を同じ順で行う（完了判定 d）。

    既定（W2）       受け取り手は同じ seed の TO 単独の選んだ checkpoint（--head-ckpt）。界面 ＋ 時間ヘッドの最後の段を学ぶ。
                     受け取り手は eval（dropout なし）、学習率一定。前の契約の w2_train と同じ
    --from-scratch   時間ヘッド（TO の構成、TeCNO(causal=False)）を乱数で初期化し、TO 単独の checkpoint は読まない。
                     時間ヘッドの全体と interface を同じ run の中で最初から一緒に学ぶ（学ぶ集合は dp_train の W3 の定義 = 界面 ＋ head.）。
                     学習設定は TO 単独（前の契約の head_train.py）と同じ: AdamW（lr 5e-4 × 倍率、wd 0.01）、LinearLR（0.5→1、2 epoch）の後に
                     cosine（T_max = L − 2）を epoch ごと、学習中は時間ヘッドの dropout を有効（head.train()）、同じ損失。
                     interface の学習率の基準は実装の既定値 5e-4（dp_train の STOP・RECEIVER）。倍率は両方の群に同じ値を掛ける（SPEC §2）。
                     interface の最後の層は零で初期化（dp_model の既定）

信号（前の契約と同じ。予測は交差適合あり）:
    d3   D3-L2。腕 empty・pred・shuffle・rescored（前の契約の付け直した点数）
    gr   グラフの型（N 10、L 1 か 2）。腕 empty・D・DGH-U・DGH・DGH-S
    vlm  D2。腕 empty・pred・shuffle。--vlm-dir で数値化の版を選ぶ（既定は前の契約の版 v0。本契約の腕は v1 を渡す）
    all  d3・gr（DGH）・vlm を同時に渡す。腕 empty・pred（--all-d3 で D3-L2 の点数）

    .venv/bin/python …/rr_joint_train.py --group vlm --arm pred --seed 42 --lr-scale 1 --from-scratch --vlm-dir <v1>
"""
from __future__ import annotations

import argparse
import copy
import math
import random
import time
from pathlib import Path

import numpy as np
import rr_common as RR
import torch
import torch.nn.functional as F
from rr_common import C
from stage2pilot import dp_train as T  # noqa: E402
from stage2pilot.dp_model import DPReceiver, MultiReceiver  # noqa: E402
from torch import nn

S = Path("/home/ubuntu/slocal2/stage2pilot_store")
F18 = S / "T-2026-10-18-stage2-pilot-folda/signals"
T2P = S / "grasp_hand_graph_t2p/graph"
LR, WD, SMOOTH, WARMUP = 5e-4, 0.01, 0.3, 2
K_TOK, N_GR, GR_ROWS = 10, 10, 30
D3_BASE = 15 + 4 + 256


def files(group, arm, vlm_dir):
    """腕の信号のファイル {part: path}。空の腕は形を取るためのファイル。前の契約の信号は前の契約の置き場から読む。"""
    o = RR.OLD_O / "signals"
    v = Path(vlm_dir)
    table = {
        "d3": {"pred": {"train": F18 / "cf/D0-INST-UQ_train.npz", "val": F18 / "final/D0-INST-UQ_val.npz"},
               "shuffle": {p: o / f"d3/shuffle_{p}.npz" for p in ("train", "val")},
               "rescored": {p: o / f"d3/rescored_{p}.npz" for p in ("train", "val")}},
        "gr": {"D": {p: T2P / f"D-CF_{p}.npz" for p in ("train", "val")},
               "DGH-U": {p: T2P / f"DGH-U-CF_{p}.npz" for p in ("train", "val")},
               "DGH": {p: T2P / f"DGH-CF_{p}.npz" for p in ("train", "val")},
               "DGH-S": {p: o / f"graph/DGH-CFS_{p}.npz" for p in ("train", "val")}},
        "vlm": {"pred": {p: v / f"vec_{p}.npz" for p in ("train", "val")},
                "shuffle": {p: v / f"vec_shuffle_{p}.npz" for p in ("train", "val")}},
    }
    if arm == "empty":
        arm = {"d3": "pred", "gr": "D", "vlm": "pred"}[group]
    return table[group][arm]


class Sig:
    """フレーム名 → 信号。kind は d3（トークンと有効の印）・gr（グラフ）・vlm（ベクトル）。前の契約の Sig と同じ。"""

    def __init__(self, group, arm, part, vlm_dir):
        self.group, self.arm, self.part = group, arm, part
        self.path = files(group, arm, vlm_dir)[part]
        with np.load(self.path) as d:
            frames = [str(f) for f in d["frame_ids"]]
            x = d["x"].astype(np.float32)
        C.assert_no_test(frames, f"joint {group} {arm} {part}")
        self.ix = {f: i for i, f in enumerate(frames)}
        self.empty = arm == "empty"
        if group == "d3":
            assert x.shape[1] >= K_TOK and x.shape[2] == D3_BASE, x.shape
            x = x[:, :K_TOK]
            self.dim = D3_BASE + 1
        elif group == "gr":
            assert x.shape[1] == GR_ROWS + 2 and x.shape[2] == 27, x.shape
            x = np.concatenate([x[:, :N_GR], x[:, GR_ROWS:GR_ROWS + 2]], 1)
            self.dim = 27
        else:
            self.dim = x.shape[1]
        if self.empty and group != "d3":
            x = np.zeros_like(x)
        self.x = x

    def iface(self, gr_L):
        if self.group == "d3":
            return "attn", self.dim, {}
        if self.group == "gr":
            return "graph", self.dim, {"gr": {"n_tools": N_GR, "layers": gr_L, "k": 64}}
        return "film", self.dim, {}

    def for_frames(self, frames, device):
        rows = [self.ix[f] for f in frames]
        if self.group == "d3":
            if self.empty:
                return (torch.zeros(len(frames), 0, self.dim, device=device),
                        torch.zeros(len(frames), 0, dtype=torch.bool, device=device))
            t = self.x[rows]
            t = np.concatenate([t, np.zeros(t.shape[:2] + (1,), np.float32)], -1)       # 出所の印 0（予測）
            return torch.from_numpy(t).to(device), torch.ones(t.shape[:2], dtype=torch.bool, device=device)
        return torch.from_numpy(self.x[rows]).to(device), None

    def record(self):
        return {"group": self.group, "arm": self.arm, "part": self.part, "path": str(self.path),
                "resolved": str(Path(self.path).resolve()), "sha256": C.sha256(self.path), "dim": self.dim,
                "empty": self.empty}


def load_head(path):
    from egosurgery.models.heads.tecno_head import TeCNO
    h = TeCNO(**C.PT_ARCH, causal=False)
    st = torch.load(path, map_location="cpu")
    if st.get("arch") not in (None, "TO"):
        raise SystemExit(f"受け取り手が TO でない: {st.get('arch')}")
    h.load_state_dict(st["model"])
    return h.cuda().eval(), st


def scratch_head():
    """TO の構成の時間ヘッドを乱数で初期化する（前の契約の head_train.build と同じ作り方・同じ乱数の消費）。"""
    from egosurgery.models.heads.tecno_head import TeCNO
    return TeCNO(**C.PT_ARCH, causal=False)


def build(a, head, parts_tr):
    if a.group == "all":
        parts = {g: s.iface(a.gr_L) for g, s in parts_tr.items()}
        return MultiReceiver(head, parts)
    t, dim, kw = parts_tr[a.group].iface(a.gr_L)
    return DPReceiver(head, t, dim, **kw)


def forward(model, x, sigs, group):
    if group == "all":
        return model(x, sigs)
    s, m = sigs[group]
    return model(x, s, m)


def make_data(videos, parts, device="cuda"):
    out = []
    for video, frames, x, y in videos:
        out.append((video, x, {g: s.for_frames(frames, device) for g, s in parts.items()}, y))
    return out


@torch.no_grad()
def evaluate(model, data, group):
    model.eval()
    pred, ys, probs = {}, {}, {}
    for video, x, sigs, y in data:
        out = forward(model, x, sigs, group)[-1][0]
        pred[video] = out.argmax(0).cpu().numpy()
        ys[video] = y.cpu().numpy()
        probs[video] = torch.softmax(out, 0).T.cpu().numpy()
    return RR.phase_eval(pred, ys), probs


@torch.no_grad()
def max_diff_vs_head(model, head, data, group):
    d = 0.0
    for _, x, sigs, _ in data:
        d = max(d, float((forward(model, x, sigs, group)[-1] - head(x.T[None])[-1]).abs().max()))
    return d


def parts_for(a, part):
    if a.group == "all":
        arm = {"empty": "empty", "pred": None}[a.arm]
        return {"d3": Sig("d3", arm or a.all_d3, part, a.vlm_dir), "gr": Sig("gr", arm or "DGH", part, a.vlm_dir),
                "vlm": Sig("vlm", arm or "pred", part, a.vlm_dir)}
    return {a.group: Sig(a.group, a.arm, part, a.vlm_dir)}


def marked(best_epoch, epochs):
    """未収束の印: 最良の epoch が長さの最後の一割（切り上げ。SPEC §2。長さ 50 なら 46 epoch 目から）。"""
    return best_epoch > epochs - math.ceil(epochs / 10)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", choices=["d3", "gr", "vlm", "all"], required=True)
    ap.add_argument("--arm", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--lr-scale", type=float, required=True)
    ap.add_argument("--head-ckpt", default=None, help="既定（W2）の経路: 同じ seed の TO 単独の選んだ checkpoint")
    ap.add_argument("--from-scratch", action="store_true", help="時間ヘッドを乱数で初期化し、interface と最初から一緒に学ぶ")
    ap.add_argument("--epochs", type=int, default=RR.L_DEFAULT)
    ap.add_argument("--gr-L", type=int, choices=[1, 2], default=1)
    ap.add_argument("--all-d3", choices=["pred", "rescored"], default="pred", help="「全部」の D3-L2 の点数")
    ap.add_argument("--vlm-dir", default=str(RR.VLM_V0), help="VLM の数値化の置き場（既定は前の契約の版 v0）")
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    if a.from_scratch == bool(a.head_ckpt):
        raise SystemExit("--head-ckpt（既定の W2）か --from-scratch のどちらか一つを渡す")
    scope = "W3" if a.from_scratch else "W2"
    RR.seed_all(a.seed)
    feats = C.load_features()
    tr_v, train_v = RR.video_data("train", feats)
    va_v, val_v = RR.video_data("val", feats)
    if a.from_scratch:
        head = scratch_head()
        head_alone = copy.deepcopy(head).cuda().eval()
        head = head.cuda().eval()
        head_state = {"arch": "TO", "seed": a.seed, "init": "random (seed_all(seed) then TeCNO(causal=False))"}
    else:
        head, head_state = load_head(a.head_ckpt)
        if head_state.get("seed") not in (None, a.seed):
            raise SystemExit(f"受け取り手の seed {head_state.get('seed')} が run の seed {a.seed} と違う")
    p_tr, p_va = parts_for(a, "train"), parts_for(a, "val")
    model = build(a, head, p_tr).cuda()
    recv = T.apply_scope(model, scope)
    sc = T.scope_report(model, scope)
    if not sc["equal"]:
        raise SystemExit(f"学ぶ集合が {scope} の定義と一致しない")
    train = make_data(train_v, p_tr)
    val = make_data(val_v, p_va)
    weights, counts = RR.class_weights(train_v)
    ce = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device="cuda"))
    iface_params = list(model.iface.parameters())
    lr = LR * a.lr_scale
    opt = torch.optim.AdamW([{"params": iface_params}, {"params": recv, "lr": lr, "weight_decay": WD}],
                            lr=lr, weight_decay=WD)
    sched = None
    if a.from_scratch:
        warm = torch.optim.lr_scheduler.LinearLR(opt, start_factor=0.5, total_iters=WARMUP)
        cos = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=a.epochs - WARMUP)
        sched = torch.optim.lr_scheduler.SequentialLR(opt, [warm, cos], [WARMUP])
    else:
        head_alone = load_head(a.head_ckpt)[0]
    init_diff = max_diff_vs_head(model, head_alone, val, a.group)
    init_m, _ = evaluate(model, val, a.group)
    gtxt = f"-L{a.gr_L}" if a.group in ("gr", "all") else ""
    vlm_used = a.group in ("vlm", "all")
    cfg = {"group": a.group, "arm": a.arm, "seed": a.seed, "lr_scale": a.lr_scale, "lr_iface": lr, "lr_receiver": lr,
           "weight_decay": WD, "from_scratch": a.from_scratch,
           "lr_schedule": f"LinearLR(0.5→1, {WARMUP}) then cosine T_max {a.epochs - WARMUP}" if a.from_scratch else "constant",
           "epochs": a.epochs, "early_stopping": None,
           "selection": "best val macro Jaccard over epochs (fixed length)", "scope": scope, "scope_check": sc,
           "receiver": ({"arch": "TO", "init": head_state["init"], "mode": "head + interface trained from scratch; head dropout on in training"}
                        if a.from_scratch else
                        {"arch": "TO", "ckpt": a.head_ckpt, "ckpt_sha256": C.sha256(a.head_ckpt),
                         "ckpt_epoch": head_state.get("epoch"), "ckpt_lr_scale": head_state.get("lr_scale"),
                         "mode": "W2: last refine stage trained, eval (dropout off)"}),
           "gr_L": a.gr_L if a.group in ("gr", "all") else None, "all_d3": a.all_d3 if a.group == "all" else None,
           "vlm_dir": a.vlm_dir if vlm_used else None,
           "k_tokens": K_TOK, "gr_N": N_GR, "smoothing_weight": SMOOTH,
           "signals_train": {g: s.record() for g, s in p_tr.items()}, "signals_val": {g: s.record() for g, s in p_va.items()},
           "iface_params": int(sum(p.numel() for p in iface_params)), "videos": {"train": tr_v, "val": va_v},
           "class_counts": counts.tolist(), "init_max_abs_logit_diff_vs_head": init_diff,
           "init_phase_jaccard": init_m["phase_jaccard"], "features_sha256": C.sha256(C.PT_CACHE)}
    vtag = "" if not vlm_used else ("_v1" if Path(a.vlm_dir).resolve() == RR.VLM_V1.resolve() else
                                     ("_v0" if Path(a.vlm_dir).resolve() == RR.VLM_V0.resolve() else "_vX"))
    desc = (f"{a.group}{gtxt}_{a.arm}{'-' + a.all_d3 if a.group == 'all' and a.arm != 'empty' else ''}{vtag}"
            f"_lr{a.lr_scale:g}_L{a.epochs}{a.label}")
    manager, tracking = RR.new_run("rr_joint" if a.from_scratch else "rr_w2", desc, a.seed, cfg)
    history, best, best_probs, no_grad = [], None, None, 0
    started = time.monotonic()
    state0 = {k: v.clone() for k, v in model.head.state_dict().items()}
    for epoch in range(1, a.epochs + 1):
        model.train()
        if a.from_scratch:
            model.head.train()                  # TO 単独と同じく時間ヘッドの dropout を有効にする（受け取り手のクラスは eval に固定するため）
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
        cur_lr = opt.param_groups[0]["lr"]
        val_m, probs = evaluate(model, val, a.group)
        history.append({"epoch": epoch, "train_loss": total / len(order), "lr": cur_lr, **val_m})
        tracking.log({"train/loss": total / len(order), "val/jaccard": val_m["phase_jaccard"],
                      "val/accuracy": val_m["phase_accuracy"], "lr": cur_lr}, step=epoch)
        if best is None or val_m["phase_jaccard"] > best["phase_jaccard"]:
            best = {**val_m, "epoch": epoch}
            best_probs = probs
            torch.save({"iface": model.iface.state_dict(), "receiver": model.head.state_dict(), "epoch": epoch,
                        "group": a.group, "arm": a.arm, "seed": a.seed, "from_scratch": a.from_scratch},
                       manager.exp_dir / "checkpoints/best.pth")
        if sched is not None:
            sched.step()
    now = model.head.state_dict()
    last_stage = f"refine_stages.{len(model.head.refine_stages) - 1}."
    ed = manager.exp_dir
    sha_best = RR.save_probs(ed / "predictions/val_probs_best.npz", best_probs)
    sha_last = RR.save_probs(ed / "predictions/val_probs_last.npz", probs)
    RR.write_json(ed / "logs/history.json", history)
    last = history[-1]
    metrics = {"phase_jaccard": best["phase_jaccard"], "phase_accuracy": best["phase_accuracy"],
               "phase_macro_f1": best["phase_macro_f1"], "best_epoch": best["epoch"], "epochs": a.epochs,
               "best_in_last_tenth": marked(best["epoch"], a.epochs),
               "per_video": best["per_video"], "last": {k: last[k] for k in ("epoch", "phase_jaccard", "phase_accuracy")},
               "init_phase_jaccard": init_m["phase_jaccard"], "init_max_abs_logit_diff_vs_head": init_diff,
               "receiver_last_stage_changed": any(not torch.equal(state0[k], now[k]) for k in state0 if k.startswith(last_stage)),
               "receiver_outside_last_stage_changed": any(not torch.equal(state0[k], now[k]) for k in state0
                                                          if not k.startswith(last_stage)),
               "steps_without_grad": no_grad, "elapsed_seconds": time.monotonic() - started,
               "ckpt": str(ed / "checkpoints/best.pth"), "ckpt_sha256": C.sha256(ed / "checkpoints/best.pth"),
               "val_probs_best_sha256": sha_best, "val_probs_last_sha256": sha_last}
    manager.log_metrics(metrics)
    manager.log_per_class_ap(best["phase_per_class_jaccard"])
    manager.log_eval_recipe({"test_cfg": {"task": "phase", "inference_protocol": "offline", "jaccard_mode": "strict",
                                          "split": "val"}})
    mode = "時間ヘッドと interface を最初から一緒に学ぶ" if a.from_scratch else "受け取り手は同じ seed の TO 単独の選んだ checkpoint（W2）"
    (ed / "notes.md").write_text(
        f"# 非公式（{RR.TASK_ID}） {scope} {a.group}{gtxt} {a.arm}{vtag} lr×{a.lr_scale:g} seed {a.seed} L {a.epochs}\n\n"
        f"{mode}。長さ固定・早期打ち切りなし、val の macro Jaccard が最良の epoch {best['epoch']} を選ぶ。test は通していない。\n"
        f"best val macro Jaccard {best['phase_jaccard']} / accuracy {best['phase_accuracy']}、学習前 {init_m['phase_jaccard']}\n")
    tracking.finish()
    print(f"RC_RUN_COMPLETE {ed} jaccard={best['phase_jaccard']:.6f} epoch={best['epoch']}", flush=True)


if __name__ == "__main__":
    main()
