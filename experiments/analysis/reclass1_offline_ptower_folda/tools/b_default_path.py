"""完了判定 b: 既定の経路の出力が変更の前後で一致するか（非公式 T-2026-12-07-reclass1-offline-ptower-folda）。本体の .venv。

    snapshot  変更の前に、既定の経路の val の確率とロジットを保存する（--out <npz>）
    compare   変更の後に、同じ経路で作り直して snapshot と比べる。陽性対照として TO（causal=False）を指定した経路も同じ比べ方で比べる

既定の経路は 4 つ。どれも test の動画を読まない。
    head      確定の工程塔の時間ヘッド（TeCNO、C.load_ptower_head）を val の特徴に通した最終段の確率
    dp_D3L2   dp_train の受け取り手（DPReceiver、W1、D3-L2、inst literal、予測-noCF）。界面の零初期化の層を固定の乱数にした出力
    dp_D2     同じく D2、予測-noCF
    dp_GR     同じく GR（N 10、L 1、腕 DGH-CF、材料は t2p の graph）
陽性対照（compare のときだけ）: 同じ重みを TO（causal=False）の構造で読んだ head の確率。
"""
from __future__ import annotations

import argparse
import inspect
import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from stage2pilot import common as C  # noqa: E402
from stage2pilot import dp_train as T  # noqa: E402
from stage2pilot.dp_model import DPReceiver  # noqa: E402

GR_DIR = "/home/ubuntu/slocal2/stage2pilot_store/grasp_hand_graph_t2p"


@torch.no_grad()
def head_probs(head, feats, split):
    out = {}
    for video, frames, _ in C.phase_sequences(split["val"]):
        x = torch.from_numpy(np.stack([feats[f] for f in frames])).cuda()
        logits = head(x.T[None])[-1][0]
        out[video] = torch.softmax(logits, 0).T.cpu().numpy()
    return out


@torch.no_grad()
def dp_logits(type_name, arm, variant, head, feats, split):
    sig = T.Signals(type_name, arm, "val", variant)
    torch.manual_seed(0)
    model = DPReceiver(head, T.TYPES[type_name][0], sig.dim, **sig.model_kwargs()).cuda()
    g = torch.Generator().manual_seed(1234)
    for p in model.iface_last_params():
        p.copy_((torch.randn(p.shape, generator=g) * 0.05).to(p.device))
    model.eval()
    out = {}
    for video, x, s, m, _ in T.build_data(split["val"], sig, feats, "cuda"):
        out[video] = model(x, s, m)[-1][0].T.cpu().numpy()
    return out


def collect(head_offline=None):
    import stage1_ptower as base
    base.deterministic(42)
    split = C.fold_a()
    feats = C.load_features()
    head = C.load_ptower_head(device="cuda")
    res = {f"head/{v}": p for v, p in head_probs(head, feats, split).items()}
    T.GR.update(dir=GR_DIR, N=10, L=1)
    for key, (t, arm, var) in {"dp_D3L2": ("D3-L2", "pred_noCF", "literal"), "dp_D2": ("D2", "pred_noCF", None),
                               "dp_GR": ("GR", "DGH-CF", None)}.items():
        res.update({f"{key}/{v}": p for v, p in dp_logits(t, arm, var, head, feats, split).items()})
    if head_offline is not None:
        from egosurgery.models.heads.tecno_head import TeCNO
        to = TeCNO(**C.PT_ARCH, causal=False)
        to.load_state_dict(torch.load(C.PT_HEAD_CKPT, map_location="cpu")["model"])
        to = to.cuda().eval()
        res.update({f"head_TO/{v}": p for v, p in head_probs(to, feats, split).items()})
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
    from egosurgery.models.heads.tecno_head import TeCNO
    assert "causal" in inspect.signature(TeCNO).parameters, "TeCNO に causal の選択肢が無い（変更の前に compare を回した）"
    res = collect(head_offline=True)
    with np.load(a.snapshot) as d:
        snap = {k: d[k] for k in d.files}
    rows = {}
    for k, v in snap.items():
        rows[k] = {"equal": bool(np.array_equal(v, res[k])), "max_abs_diff": float(np.abs(v - res[k]).max())}
    to = {}
    for k in [k for k in snap if k.startswith("head/")]:
        kk = "head_TO/" + k.split("/", 1)[1]
        to[k] = {"equal": bool(np.array_equal(snap[k], res[kk])), "max_abs_diff": float(np.abs(snap[k] - res[kk]).max())}
    out = {"snapshot": a.snapshot, "snapshot_sha256": C.sha256(a.snapshot), "default_paths": rows,
           "all_default_equal": all(r["equal"] for r in rows.values()),
           "control_TO_vs_TC_snapshot": to, "control_TO_differs": all(not r["equal"] for r in to.values())}
    C.write_json(a.out, out)
    print(json.dumps({k: v for k, v in out.items() if k in ("all_default_equal", "control_TO_differs")}, ensure_ascii=False))
    for k, r in {**rows, **{f"TO {k}": r for k, r in to.items()}}.items():
        print(k, r)


if __name__ == "__main__":
    main()
