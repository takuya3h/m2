"""完了判定 b: 既存の経路の出力が変更の前後で一致するか（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio、SPEC §10 b）。本体の .venv。

    snapshot  変更の前（起点 8eb7a132 の dp_model.py）に、既存の経路の val の確率とロジットを保存する（--snapshot <npz>）
    compare   変更の後に、同じ経路で作り直して snapshot と比べる（--out <json>）。陽性対照: 新しい引数を指定した経路
              （MultiReceiver に本契約で足した concat・logit_corr の界面を足したもの）は、同じ比べ方で一致しない

既存の経路（どれも test の動画を読まない。CPU で回す。受け取り手の重みは確定の工程塔の時間ヘッド）:
    head_TC   確定の工程塔の時間ヘッド（C.load_ptower_head、因果）の最終段の確率
    head_TO   同じ重みを TO（TeCNO(causal=False)、12-07 の契約が足した選択肢）で読んだ確率
    dp_*      DPReceiver（受け取り手 TO）の D1-L1（concat、D0）・D2（film、D0）・D3-L2（attn、D0-INST-UQ の先頭 10）・
              LC（logit_corr、D0）・GR（graph、N 10・L 1、t2p の DGH-CF）。界面の零初期化の層を固定の乱数にした最終段のロジット
    w2_D3L2   D3-L2 を W2（dp_train.apply_scope）で 1 動画ぶん 1 回だけ更新した後の最終段のロジット（W2 の経路）
    multi     MultiReceiver（12-07 の「全部」の受け口）に film（D0）・attn（D3-L2）・graph（DGH-CF）を束ねたもの
"""
from __future__ import annotations

import argparse
import json

import gp_common as G
import numpy as np
import torch
from gp_common import C

DEV = "cpu"


def sig(rel, key="x"):
    with np.load(G.mat(rel)) as d:
        return {str(f): i for i, f in enumerate(d["frame_ids"])}, d[key].astype(np.float32)


def seqs():
    split = C.fold_a()
    feats = C.load_features()
    return [(v, fr, torch.from_numpy(np.stack([feats[f] for f in fr])), torch.from_numpy(y))
            for v, fr, y in C.phase_sequences(split["val"])]


def heads():
    from egosurgery.models.heads.tecno_head import TeCNO
    tc = C.load_ptower_head(device=DEV)
    to = TeCNO(**C.PT_ARCH, causal=False)
    to.load_state_dict(torch.load(C.PT_HEAD_CKPT, map_location="cpu")["model"])
    return tc, to.eval()


def perturb(model):
    with torch.no_grad():
        g = torch.Generator().manual_seed(1234)
        for p in model.iface_last_params():
            p.copy_((torch.randn(p.shape, generator=g) * 0.05).to(p.device))


def inputs(kind, rows):
    ix, x = kind
    r = [ix[f] for f in rows]
    return torch.from_numpy(x[r])


def collect(new_args=False):
    from stage2pilot import dp_train as T
    from stage2pilot.dp_model import DPReceiver, MultiReceiver
    torch.use_deterministic_algorithms(True)
    data = seqs()
    tc, to = heads()
    d0 = sig(f"{G.F18}/final/D0_val.npz")
    d3 = sig(f"{G.F18}/final/D0-INST-UQ_val.npz")
    gr = sig(f"{G.T2P}/DGH-CF_val.npz")
    res = {}
    with torch.no_grad():
        for v, fr, x, _ in data:
            res[f"head_TC/{v}"] = torch.softmax(tc(x.T[None])[-1][0], 0).T.numpy()
            res[f"head_TO/{v}"] = torch.softmax(to(x.T[None])[-1][0], 0).T.numpy()

    def tok(rows):
        t = inputs(d3, rows)[:, :G.K]
        return torch.cat([t, torch.zeros(t.shape[0], t.shape[1], 1)], -1), torch.ones(t.shape[:2], dtype=torch.bool)

    def grs(rows):
        t = inputs(gr, rows)
        return torch.cat([t[:, :10], t[:, 30:32]], 1)

    cases = {"dp_D1L1": ("concat", 15, {}, lambda r: (inputs(d0, r), None)),
             "dp_D2": ("film", 15, {}, lambda r: (inputs(d0, r), None)),
             "dp_D3L2": ("attn", 15 + 4 + 256 + 1, {}, tok),
             "dp_LC": ("logit_corr", 15, {}, lambda r: (inputs(d0, r), None)),
             "dp_GR": ("graph", 27, {"gr": {"n_tools": 10, "layers": 1, "k": 64}}, lambda r: (grs(r), None))}
    for key, (t, dim, kw, fn) in cases.items():
        torch.manual_seed(0)
        model = DPReceiver(to, t, dim, **kw)
        perturb(model)
        model.eval()
        with torch.no_grad():
            for v, fr, x, _ in data:
                s, m = fn(fr)
                res[f"{key}/{v}"] = model(x, s, m)[-1][0].T.numpy()
    # W2 の経路: D3-L2 を W2 で 1 動画ぶん 1 回だけ更新（w2_train と同じ損失の主項と optimizer の作り）
    torch.manual_seed(0)
    _, to2 = heads()
    model = DPReceiver(to2, "attn", 15 + 4 + 256 + 1)
    perturb(model)
    recv = T.apply_scope(model, "W2")
    opt = torch.optim.AdamW([{"params": list(model.iface.parameters())}, {"params": recv, "lr": 5e-4, "weight_decay": 0.01}],
                            lr=5e-4, weight_decay=0.01)
    model.train()
    v, fr, x, y = data[0]
    s, m = tok(fr)
    loss = sum(torch.nn.functional.cross_entropy(o[0].T, y) for o in model(x, s, m))
    opt.zero_grad(set_to_none=True)
    loss.backward()
    opt.step()
    model.eval()
    with torch.no_grad():
        for v, fr, x, _ in data:
            s, m = tok(fr)
            res[f"w2_D3L2/{v}"] = model(x, s, m)[-1][0].T.numpy()
    # 12-07 の「全部」の受け口
    parts = {"film": ("film", 15, {}), "attn": ("attn", 15 + 4 + 256 + 1, {}),
             "graph": ("graph", 27, {"gr": {"n_tools": 10, "layers": 1, "k": 64}})}
    extra = {}
    if new_args:
        parts.update({"cat": ("concat", 15, {}), "lc": ("logit_corr", 15, {})})
        extra = {"extra_types": True}
    torch.manual_seed(0)
    model = MultiReceiver(to, parts, **extra)
    perturb(model)
    model.eval()
    with torch.no_grad():
        for v, fr, x, _ in data:
            sigs = {"film": (inputs(d0, fr), None), "attn": tok(fr), "graph": (grs(fr), None)}
            if new_args:
                sigs.update({"cat": (inputs(d0, fr), None), "lc": (inputs(d0, fr), None)})
            res[f"multi/{v}"] = model(x, sigs)[-1][0].T.numpy()
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["snapshot", "compare"])
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    if a.cmd == "snapshot":
        res = collect()
        np.savez(a.snapshot, **res)
        print(json.dumps({"saved": a.snapshot, "sha256": C.sha256(a.snapshot), "keys": sorted(res)}, ensure_ascii=False))
        return
    res = collect()
    ctl = collect(new_args=True)
    with np.load(a.snapshot) as d:
        snap = {k: d[k] for k in d.files}
    rows = {k: {"equal": bool(np.array_equal(v, res[k])), "max_abs_diff": float(np.abs(v - res[k]).max())} for k, v in snap.items()}
    crow = {k: {"equal": bool(np.array_equal(snap[k], ctl[k])), "max_abs_diff": float(np.abs(snap[k] - ctl[k]).max())}
            for k in snap if k.startswith("multi/")}
    out = {"snapshot": a.snapshot, "snapshot_sha256": C.sha256(a.snapshot), "device": DEV, "paths": rows,
           "b_pass": all(r["equal"] for r in rows.values()) and len(rows) > 0,
           "control_new_args_multi": crow, "control_differs": all(not r["equal"] for r in crow.values()) and len(crow) > 0}
    G.write_json(a.out, out)
    print(json.dumps({k: out[k] for k in ("b_pass", "control_differs")}, ensure_ascii=False))
    for k, r in {**rows, **{f"ctl {k}": r for k, r in crow.items()}}.items():
        print(k, r)


if __name__ == "__main__":
    main()
