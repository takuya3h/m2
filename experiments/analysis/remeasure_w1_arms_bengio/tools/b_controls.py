"""Task B の対照（非公式 T-2026-12-08-remeasure-w1-arms-bengio、完了判定 c・d の空振りでないことの確認、G2）。本体の .venv、CPU。

受け取り手: 確定の工程塔の時間ヘッドの重みを TO の構造（TeCNO(causal=False)）で読んだもの（前の契約の b_iface_controls と同じ）。
本番の値は使わない。学習の run は作らない（ExperimentManager も W&B も使わない）。

    d  学習前（零初期化の最後の層）の val のロジットが受け取り手単独と一致する（差の最大 0）。対照: 最後の層を乱数
       （N(0, 0.05²)、固定の generator）にすると、入力のある腕で値（ロジットと val の macro Jaccard）が変わる
    c  W1 で一 epoch 学ぶと、時間ヘッドの重みの hash は変わらない。対照: 時間ヘッドの最終段も学ぶ範囲（W2、dp_train.apply_scope）で
       一 epoch 学ぶと hash が変わる。どちらも同じ腕（VLM の予測）・同じ学習率（5e-4）・同じ seed

    .venv/bin/python …/b_controls.py --out experiments/analysis/remeasure_w1_arms_bengio/b_controls.json
"""
from __future__ import annotations

import argparse
import random

import rw_common as W
import torch
import torch.nn.functional as F
from torch import nn

import w1_train as W1  # noqa: E402  （files の差し替えを含む）

C, R, W2, T = W.C, W.R, W1.W2, W1.T
DEV = "cpu"


class A:
    pass


def head_as_to():
    from egosurgery.models.heads.tecno_head import TeCNO
    h = TeCNO(**C.PT_ARCH, causal=False)
    h.load_state_dict(torch.load(C.PT_HEAD_CKPT, map_location="cpu")["model"])
    return h.to(DEV).eval()


def args(group, arm, L=1):
    a = A()
    a.group, a.arm, a.gr_L, a.all_d3 = group, arm, L, "pred"
    return a


def model_for(a, part):
    parts = W2.parts_for(a, part)
    torch.manual_seed(0)
    return W2.build(a, head_as_to(), parts).to(DEV), parts


@torch.no_grad()
def max_diff(model, head, data, group):
    d = 0.0
    for _, x, sigs, _ in data:
        d = max(d, float((W2.forward(model, x, sigs, group)[-1] - head(x.T[None])[-1]).abs().max()))
    return d


def one_epoch(a, scope, train_v, val_v):
    R.seed_all(42)
    model, p_tr = model_for(a, "train")
    recv = T.apply_scope(model, scope)
    sc = T.scope_report(model, scope)
    train = W2.make_data(train_v, p_tr, device=DEV)
    weights, _ = R.class_weights(train_v)
    ce = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32))
    groups = [{"params": list(model.iface.parameters())}] + ([{"params": recv}] if recv else [])
    opt = torch.optim.AdamW(groups, lr=W1.LR, weight_decay=W1.WD)
    before = W1.state_hash(model.head.state_dict())
    model.train()
    order = list(range(len(train)))
    random.shuffle(order)
    for i in order:
        _, x, sigs, y = train[i]
        outs = W2.forward(model, x, sigs, a.group)
        loss = sum(ce(o[0].T, y) for o in outs)
        for o in outs:
            logp = F.log_softmax(o, dim=1)
            loss = loss + W1.SMOOTH * F.mse_loss(logp[:, :, 1:], logp[:, :, :-1].detach(), reduction="none").clamp(max=16).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
    after = W1.state_hash(model.head.state_dict())
    return {"scope": scope, "scope_equal": sc["equal"], "n_receiver_trainable": sc["n_receiver_trainable"],
            "head_sha256_before": before, "head_sha256_after": after, "head_unchanged": before == after}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    torch.set_num_threads(8)
    R.seed_all(42)
    feats = C.load_features()
    tr_vids, train_v = R.video_data("train", feats, device=DEV)
    va_vids, val_v = R.video_data("val", feats, device=DEV)
    head = head_as_to()
    cases = [("vlm", arm, 1) for arm in ("empty", "pred", "shuffle")] + [("d3", arm, 1) for arm in ("empty", "pred", "shuffle")]
    if W1.files("d3", "rescored")["val"].exists():
        cases += [("d3", "rescored", 1)]
    if W1.files("gr", "DGH")["val"].exists():
        cases += [("gr", arm, 1) for arm in ("empty", "D", "DGH-U", "DGH", "DGH-S")] + [("all", arm, 1) for arm in ("empty", "pred")]
        cases += [("gr", arm, 2) for arm in ("DGH-U", "DGH", "DGH-S")]
    out = {"task_id": W.TASK_ID, "device": DEV, "receiver": "確定の工程塔の時間ヘッドの重みを TO の構造で読んだもの",
           "receiver_ckpt_sha256": C.sha256(C.PT_HEAD_CKPT), "videos": {"train": tr_vids, "val": va_vids}, "d": {}}
    ys = {v: y.numpy() for v, _, _, y in val_v}
    for group, arm, L in cases:
        ca = args(group, arm, L)
        model, parts = model_for(ca, "val")
        data = W2.make_data(val_v, parts, device=DEV)
        d0 = max_diff(model, head, data, group)
        m0, _ = W2.evaluate(model, data, group)
        with torch.no_grad():
            g = torch.Generator().manual_seed(1234)
            for p in model.iface_last_params():
                p.copy_(torch.randn(p.shape, generator=g) * 0.05)
        d1 = max_diff(model, head, data, group)
        m1, _ = W2.evaluate(model, data, group)
        out["d"][f"{group}{'-L' + str(L) if group in ('gr', 'all') else ''}-{arm}"] = {"identity_max_abs_logit_diff": d0, "identity_phase_jaccard": m0["phase_jaccard"],
                                      "perturbed_max_abs_logit_diff": d1, "perturbed_phase_jaccard": m1["phase_jaccard"],
                                      "n_last_params": len(model.iface_last_params())}
        print(f"d {group}-L{L}-{arm}: identity {d0} J {m0['phase_jaccard']:.6f} | perturbed {d1:.4f} J {m1['phase_jaccard']:.6f}",
              flush=True)
    with torch.no_grad():
        pred = {v: head(x.T[None])[-1][0].argmax(0).numpy() for v, _, x, _ in val_v}
    out["receiver_alone_phase_jaccard"] = R.phase_eval(pred, ys)["phase_jaccard"]
    out["c"] = {"W1": one_epoch(args("vlm", "pred"), "W1", train_v, val_v),
                "W2": one_epoch(args("vlm", "pred"), "W2", train_v, val_v)}
    d = out["d"]
    out["d_pass"] = all(v["identity_max_abs_logit_diff"] == 0.0
                        and v["identity_phase_jaccard"] == out["receiver_alone_phase_jaccard"] for v in d.values())
    out["d_control_pass"] = all(v["perturbed_max_abs_logit_diff"] > 0 for k, v in d.items() if not k.endswith("-empty"))
    out["c_pass"] = out["c"]["W1"]["head_unchanged"] and out["c"]["W1"]["scope_equal"]
    out["c_control_pass"] = (not out["c"]["W2"]["head_unchanged"]) and out["c"]["W2"]["scope_equal"]
    W.write_json(a.out, out)
    print({k: out[k] for k in ("d_pass", "d_control_pass", "c_pass", "c_control_pass", "receiver_alone_phase_jaccard")})
    print("c", {k: v["head_unchanged"] for k, v in out["c"].items()})


if __name__ == "__main__":
    main()
