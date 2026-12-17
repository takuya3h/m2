"""再判定 1 の分類器（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio、SPEC §3、Task C）。本体の .venv。

12-07 の rc1_train と同じ分類器・学習・評価（SPEC §3: 対象の枠、出力、学習の枠、教師、評価の枠、混ぜ方、分類器は 12-07 の SPEC 3.1 と同じ）。違いは 3 点:
- 混ぜる重み a の候補に 0.125 を足す（0.125、0.25、0.5、0.75、1）
- 入力の部品から手の枠・切り出し・VLM を外す
- 持つ手の使い方を二つ置く
    Ha  持つ手の 3 値（ghg_graph.holder の出力そのまま）を入力に連結する（3.1）
    Hb  持つ手の状態（3 値がすべて 0 なら「なし」、そうでなければ最大のクラス）ごとの事前の偏りの表（4 × 15）を logit に足す（3.2）:
        学習の枠のうち教師のクラスが付いたものを状態ごとに数え、1 を足して行ごとの割合にし、対数を取る。表は固定。
        logit ＋ s × 表[状態]、s は学ぶ値で 0 から始める（分類器と同じ AdamW の群、wd 0.01）。交差適合では学んだ半分の枠だけで表を作る

    腕  R-E = E、R-Ha = E・Ha、R-Has = E・Ha（入れ替え）、R-Hb = E ＋ Hb、R-Hbs = E ＋ Hb（入れ替え）、R-Hab = E・Ha ＋ Hb
        入れ替えは 12-07 の R-Hs と同じ（同じ part の全ての枠にわたる固定の並べ替え default_rng(42)、rc1data の holder_s）。
        R-Hbs は入れ替えた持つ手から状態を作り、表もその状態で作る（学習と評価で同じ規則。実行者の読み）

学習: 長さ L（50）固定・早期打ち切りなし、AdamW（lr 5e-4 × 倍率、wd 0.01）、学習率一定、batch 512 枠、15 クラスの独立の BCE。
入力は次元ごとに学ぶ枠の平均と標準偏差で標準化（定数の次元は 1 で割る）。epoch ごとに val の枠に点数を出し、a の全ての候補で
検出の値（12-07 の rc1_eval.Evaluator）を測り、overall mAP が最良の (epoch, a) を選ぶ（同値は早い epoch、同じ epoch の中では小さい a）。

    --cf-half H1|H2   3.4 の交差適合。その半分の動画の枠だけで学び（表もその枠だけで作る）、他方の半分の train の枠に点数を出す
    --batch-eval N    全 epoch を学んでから (epoch, a) の全てを N 本の処理で一度に評価する（値は同じ。速さのため）
"""
from __future__ import annotations

import argparse
import math
import time

import gp_common as G
import numpy as np
import torch
import torch.nn.functional as F
from gp_common import C
from torch import nn

LR, WD, BATCH = 5e-4, 0.01, 512
A_GRID = (0.125, 0.25, 0.5, 0.75, 1.0)
ARMS = {"R-E": ("E",), "R-Ha": ("E", "Ha"), "R-Has": ("E", "Has"), "R-Hb": ("E", "Hb"), "R-Hbs": ("E", "Hbs"),
        "R-Hab": ("E", "Ha", "Hb")}
NONE = 3


def state_of(h):
    return np.where((h > 0).any(-1), h.argmax(-1), NONE)


def load_part(part, parts):
    with np.load(G.SIG / f"rc1/data_{part}.npz") as d:
        frames = [str(f) for f in d["frame_ids"]]
        tok, teacher, hold, hold_s = d["tok"], d["teacher"], d["holder"], d["holder_s"]
    C.assert_no_test(frames, f"rc1g_train {part}")
    cols = [tok.reshape(-1, tok.shape[-1])]
    if "Ha" in parts:
        cols.append(hold.reshape(-1, 3))
    if "Has" in parts:
        cols.append(hold_s.reshape(-1, 3))
    x = np.concatenate(cols, 1).astype(np.float32)
    st = None
    if "Hb" in parts:
        st = state_of(hold).reshape(-1)
    elif "Hbs" in parts:
        st = state_of(hold_s).reshape(-1)
    vids = np.repeat(np.array([C.video_of(f) for f in frames]), 10)
    return frames, x, teacher.reshape(-1, 15).astype(np.float32), vids, st


def prior_table(state, teacher, rows, vids, allowed_videos):
    """表（4 × 15）= log((数 + 1) / 行の和)。数 = rows のうち教師のクラスが付いた枠の (状態, クラス)。
    表を作った枠の動画の集合が allowed_videos に含まれなければ止まる（完了判定 g）。"""
    used = sorted(set(vids[rows].tolist()))
    if not set(used) <= set(allowed_videos):
        raise SystemExit(f"表を作る枠に学習の外の動画がある: {sorted(set(used) - set(allowed_videos))}")
    pos = rows[teacher[rows].sum(1) > 0]
    cnt = np.zeros((4, 15), np.float64)
    np.add.at(cnt, (state[pos], teacher[pos].argmax(1)), 1.0)
    p = (cnt + 1.0) / (cnt + 1.0).sum(1, keepdims=True)
    return np.log(p).astype(np.float32), cnt, used


class Net(nn.Module):
    def __init__(self, d_in, table=None):
        super().__init__()
        self.mlp = nn.Sequential(nn.Linear(d_in, 512), nn.ReLU(inplace=True), nn.Linear(512, 15))
        if table is not None:
            self.register_buffer("table", torch.as_tensor(table))
            self.s = nn.Parameter(torch.zeros(()))
        else:
            self.table = None

    def forward(self, x, st=None):
        z = self.mlp(x)
        if self.table is not None:
            z = z + self.s * self.table[st]
        return z


@torch.no_grad()
def scores(model, x, st=None):
    model.eval()
    return torch.sigmoid(model(x, st)).cpu().numpy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=list(ARMS), required=True)
    ap.add_argument("--lr-scale", type=float, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--epochs", type=int, default=G.L_DEFAULT)
    ap.add_argument("--cf-half", choices=["H1", "H2"], default=None)
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--label", default="")
    ap.add_argument("--batch-eval", type=int, default=0)
    a = ap.parse_args()
    parts = ARMS[a.arm]
    G.seed_all(a.seed)
    tr_frames, x_tr, y_tr, v_tr, st_tr = load_part("train", parts)
    va_frames, x_va, y_va, _, st_va = load_part("val", parts)
    learn = np.flatnonzero(np.isin(v_tr, G.HALVES[a.cf_half])) if a.cf_half else np.arange(len(y_tr))
    learn_videos = G.HALVES[a.cf_half] if a.cf_half else C.fold_a()["train"]
    table = cnt = table_videos = None
    if st_tr is not None:
        table, cnt, table_videos = prior_table(st_tr, y_tr, learn, v_tr, learn_videos)
    mu = x_tr[learn].mean(0)
    sd = x_tr[learn].std(0)
    sd = np.where(sd > 1e-6, sd, 1.0)
    dev = "cuda"
    xt = torch.from_numpy((x_tr - mu) / sd).to(dev)
    yt = torch.from_numpy(y_tr).to(dev)
    xv = torch.from_numpy((x_va - mu) / sd).to(dev)
    stt = torch.from_numpy(st_tr).to(dev) if st_tr is not None else None
    stv = torch.from_numpy(st_va).to(dev) if st_va is not None else None
    model = Net(x_tr.shape[1], table).to(dev)
    lr = LR * a.lr_scale
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=WD)
    from rc1_eval import Evaluator
    with np.load(G.SIG / "rc1/data_val.npz") as d:
        vdata = {k: d[k] for k in d.files}
    ev = Evaluator(data=vdata, procs=a.batch_eval or a.procs)
    data_rec = {p: {"path": str(G.SIG / f"rc1/data_{p}.npz"), "sha256": C.sha256(G.SIG / f"rc1/data_{p}.npz")} for p in ("train", "val")}
    cfg = {"group": "rc1", "arm": a.arm, "parts": list(parts), "lr_scale": a.lr_scale, "lr": lr, "weight_decay": WD,
           "seed": a.seed, "epochs": a.epochs, "batch": BATCH, "lr_schedule": "constant", "early_stopping": None,
           "a_grid": list(A_GRID), "selection": "best val overall mAP over (epoch, a)", "standardize": "learn-box mean/std per dim",
           "d_in": int(x_tr.shape[1]), "hidden": 512, "cf_half": a.cf_half,
           "learn_videos": sorted(set(v_tr[learn].tolist())), "boxes_learn": int(len(learn)), "boxes_val": int(len(y_va)),
           "prior_table": None if table is None else {"log_table": table.tolist(), "counts": cnt.tolist(),
                                                      "videos": table_videos, "states": ["left", "right", "both", "none"],
                                                      "holder": "shuffled (holder_s)" if "Hbs" in parts else "holder"},
           "eval_mode": f"batch after training ({a.batch_eval} procs)" if a.batch_eval else "per epoch", "data": data_rec}
    desc = f"{a.arm}{'_' + a.cf_half if a.cf_half else ''}_lr{a.lr_scale:g}_L{a.epochs}{a.label}"
    manager, tracking = G.new_run("ghp_rc1", desc, a.seed, cfg)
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
            loss = F.binary_cross_entropy_with_logits(model(xt[r], None if stt is None else stt[r]), yt[r])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            total += float(loss) * len(r)
        return total, scores(model, xv, stv).reshape(len(va_frames), 10, 15)

    def s_value():
        return float(model.s.detach()) if table is not None else None

    pre = None
    if a.batch_eval:
        pre = []
        for epoch in range(1, a.epochs + 1):
            total, q = train_epoch()
            pre.append((total, q, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}, s_value()))
        flat = ev.evaluate_many([(q, aa) for _, q, _, _ in pre for aa in A_GRID])
    for epoch in range(1, a.epochs + 1):
        if pre is None:
            total, q = train_epoch()
            sv = s_value()
            res = ev.evaluate([(q, aa) for aa in A_GRID])
        else:
            total, q, state, sv = pre[epoch - 1]
            res = flat[(epoch - 1) * len(A_GRID):epoch * len(A_GRID)]
            model.load_state_dict(state)
        row = {"epoch": epoch, "train_loss": total / len(learn), "s": sv,
               "by_a": {str(aa): {k: r[k] for k in ("mAP", "target_AP", "negctl_AP", "confusions")} for aa, r in zip(A_GRID, res)}}
        history.append(row)
        j = int(np.argmax([r["mAP"] for r in res]))
        tracking.log({"train/loss": row["train_loss"], "val/mAP_best_a": res[j]["mAP"], "val/best_a": A_GRID[j]}, step=epoch)
        print(f"epoch {epoch} loss {row['train_loss']:.4f} s {sv} " + " ".join(f"a{aa}={r['mAP']:.4f}" for aa, r in zip(A_GRID, res)),
              flush=True)
        if best is None or res[j]["mAP"] > best["mAP"]:
            best = {**res[j], "epoch": epoch, "a": A_GRID[j], "s": sv}
            torch.save({"model": model.state_dict(), "mu": mu, "sd": sd, "epoch": epoch, "a": A_GRID[j], "arm": a.arm},
                       ed / "checkpoints/best.pth")
            np.save(ed / "predictions/val_q_best.npy", q.astype(np.float32))
    ev.close()
    ck = torch.load(ed / "checkpoints/best.pth", map_location=dev, weights_only=False)
    model.load_state_dict(ck["model"])
    extra = {}
    if a.cf_half:
        other = [h for h in G.HALVES if h != a.cf_half][0]
        rows = np.flatnonzero(np.isin(v_tr, G.HALVES[other]))
        rt = torch.from_numpy(rows).to(dev)
        qo = scores(model, xt[rt], None if stt is None else stt[rt])
        np.save(ed / "predictions/train_q_other_half.npy", qo.astype(np.float32))
        np.save(ed / "predictions/train_rows_other_half.npy", rows)
        extra = {"other_half": other, "train_rows_other_half": int(len(rows)),
                 "train_q_other_half_sha256": C.sha256(ed / "predictions/train_q_other_half.npy")}
    G.write_json(ed / "logs/history.json", history)
    metrics = {"mAP": best["mAP"], "target_AP": best["target_AP"], "negctl_AP": best["negctl_AP"],
               "per_class_AP": best["per_class_AP"], "confusions": best["confusions"],
               "boxes_with_teacher": best["boxes_with_teacher"], "best_epoch": best["epoch"], "best_a": best["a"], "best_s": best["s"],
               "epochs": a.epochs, "best_in_last_tenth": best["epoch"] > a.epochs - math.ceil(a.epochs / 10),
               "target_excluded": best["target_excluded"], "negctl_excluded": best["negctl_excluded"],
               "last": history[-1], "elapsed_seconds": time.monotonic() - started,
               "ckpt": str(ed / "checkpoints/best.pth"), "ckpt_sha256": C.sha256(ed / "checkpoints/best.pth"),
               "val_q_best_sha256": C.sha256(ed / "predictions/val_q_best.npy"), **extra}
    manager.log_metrics(metrics)
    manager.log_per_class_ap(best["per_class_AP"])
    manager.log_eval_recipe({"test_cfg": {"task": "detection", "evaluator": "pycocotools bbox", "nms": None,
                                          "score_threshold": 0.0, "max_dets_per_image": 300, "split": "val"}})
    (ed / "notes.md").write_text(f"# 非公式（{G.TASK_ID}） 再判定 1 {desc} seed {a.seed}\n\n"
                                 f"val の overall mAP が最良の epoch {best['epoch']}・a {best['a']}: mAP {best['mAP']}、"
                                 f"標的群 AP {best['target_AP']}、陰性対照群 AP {best['negctl_AP']}。test は通していない。\n")
    tracking.finish()
    print(f"RC_RUN_COMPLETE {ed} mAP={best['mAP']:.6f} epoch={best['epoch']} a={best['a']}", flush=True)


if __name__ == "__main__":
    main()
