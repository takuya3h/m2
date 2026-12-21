"""台どうしで、base（G-0）の学習の最初の 1 update ぶんの計算が合うかを比べる（利用者の指示、2026-12-21。hinton の RTX A5000 を足すため）。
    host_check.py grads --out <npz>          入力 8 枚（micro 4 回）の中身の hash、loss、勾配を 2 回計算して書く
    host_check.py grads --out <npz> cpurand  同じ。ただし GPU の乱数（torch.rand）を CPU で作って渡す
    …に eps=<値> を足すと、入力を (1 + 値 × 正規乱数) 倍してから計算する（同じ台の中での、ごく小さいずれの広がり方を見る対照）
    …に ckpt=<重み> を足すと、学習の途中の重みで計算する
    host_check.py compare <a.npz> <b.npz>    2 つの台の記録を比べる
    host_check.py rand                       同じ種の GPU の乱数の hash を、個数ごとに出す
    host_check.py history <名前>=<history.json> …   同じ条件・同じ seed の学習を epoch ごとに比べる。名前の先頭の英字が台の名前（hinton0 と hinton1 は同じ台）
勾配は 50 個に 1 個だけ残す（全体で約 2 億個）。学習の道具（gtm_*.py）は変えない。"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
STEP = 50


def rand():
    """torch の GPU の乱数は、個数が多いと、SM の数（A6000 は 84、A5000 は 64）で並びが変わる。境目を個数を変えて見る"""
    import torch
    r = {}
    for n in (25088, 75264, 262144, 262145, 344064, 344065, 400000):
        torch.cuda.manual_seed(7)
        r[n] = hashlib.sha256(torch.rand(n, device="cuda").cpu().numpy().tobytes()).hexdigest()[:12]
    print(json.dumps({"gpu": torch.cuda.get_device_name(0), "sm": torch.cuda.get_device_properties(0).multi_processor_count, "rand": r}))


def grads(out, cpurand=False, eps=0.0, ckpt=""):
    import gtm_conds as K
    import gtm_tower as T
    import torch
    from grasppilot.g5_train import patch_msda_bf16
    if cpurand:
        gen, one = torch.Generator(), torch.rand

        def by_cpu(*size, device=None, **k):
            if device is None or "cuda" not in str(device):
                return one(*size, device=device, **k)
            return one(*size, generator=gen, **k).to(device)
        torch.rand = by_cpu
    T.setup(K.resolve("G0"))
    patch_msda_bf16()
    model, _, _ = T.build()
    if ckpt:
        model.load_state_dict(torch.load(ckpt, map_location="cpu")["state_dict"])
    model.eval()
    feats = {}
    ps = [p for p in model.parameters() if p.requires_grad]
    md = hashlib.sha256()
    for p in ps:
        md.update(p.detach().cpu().numpy().tobytes())
    ld, _ = T.loader(T.COND, True, T.SETTINGS["micro"], T.SETTINGS["workers"])       # 学習と同じ取り出し（種 42、worker 8）
    batches = [b for _, b in zip(range(4), ld)]

    with torch.no_grad():                                                                     # 乱数の無い順伝播（評価の形）の特徴と予測
        x, s = T.to_inputs(model, batches[0], True)
        for tag, on in (("bf16", True), ("fp32", False)):
            with torch.autocast("cuda", dtype=torch.bfloat16, enabled=on):
                f = model.extract_feat(x)
                c, m = model.panoptic_head(f, s)
            feats |= {f"feat_{tag}": f[-1].float().flatten()[::97].cpu().numpy(), f"cls_{tag}": c[-1].float().flatten().cpu().numpy(), f"mask_{tag}": m[-1].float().flatten()[::997].cpu().numpy()}
    model.train()
    noise = torch.Generator()
    noise.manual_seed(5)

    def once(collect=None):
        model.zero_grad(set_to_none=True)
        loss = []
        for k, b in enumerate(batches):
            torch.cuda.manual_seed(100 + k)
            if cpurand:
                gen.manual_seed(100 + k)
            x, s = T.to_inputs(model, b, True)
            if collect is not None:
                collect.append(hashlib.sha256(x.detach().float().cpu().numpy().tobytes()).hexdigest())
            if eps:
                x = x * (1 + eps * torch.randn(x.shape, generator=noise).to(x.device))
            with torch.autocast("cuda", dtype=torch.bfloat16):
                v = model.parse_losses(model.loss(x, s))[0]
            (v / 4).backward()
            loss.append(float(v))
        g = torch.cat([(p.grad if p.grad is not None else torch.zeros_like(p)).flatten() for p in ps])
        return np.array(loss), g[::STEP].cpu().numpy()
    hx = []
    l1, g1 = once(hx)
    l2, g2 = once()
    np.savez(out, **feats, loss=l1, loss_again=l2, grad=g1, grad_again=g2, input_sha256=np.array(hx), init_sha256=md.hexdigest(), host=os.uname().nodename, gpu=torch.cuda.get_device_name(0))
    print(json.dumps({"host": os.uname().nodename, "gpu": torch.cuda.get_device_name(0), "init": md.hexdigest()[:12], "inputs": [h[:12] for h in hx], "loss": l1.tolist(), "peak_gib": torch.cuda.max_memory_allocated() / 2**30}), flush=True)


def compare(a, b):
    a, b = np.load(a), np.load(b)
    rel = lambda x, y: float(np.linalg.norm(x - y) / np.linalg.norm(y))  # noqa: E731
    half = b["grad"].copy()
    half[::2] = 0                                                         # 対照: 半分を 0 にした勾配
    print(json.dumps({"hosts": [str(a["host"]), str(b["host"])], "gpus": [str(a["gpu"]), str(b["gpu"])], "same_init": str(a["init_sha256"]) == str(b["init_sha256"]),
                      "same_inputs": (a["input_sha256"] == b["input_sha256"]).tolist(), "loss": [a["loss"].tolist(), b["loss"].tolist()],
                      "loss_rel_max": float(np.abs(a["loss"] / b["loss"] - 1).max()), "grad_between_hosts": rel(a["grad"], b["grad"]), "grad_same_host_again": [rel(a["grad_again"], a["grad"]), rel(b["grad_again"], b["grad"])],
                      "forward": {k: rel(a[k], b[k]) for k in a.files if k.split("_")[0] in ("feat", "cls", "mask") and k in b.files},
                      "control_half_zero": rel(half, b["grad"])}, ensure_ascii=False, indent=1))


def history(items):
    runs = {k: [r["segm_mAP"] for r in json.loads(Path(p).read_text())] for k, p in (x.split("=", 1) for x in items)}
    host = {k: k.rstrip("0123456789") for k in runs}
    out = {"runs": {k: {"host": host[k], "epochs": len(v), "best": max(v), "best_epoch": int(np.argmax(v)), "last": v[-1], "segm_mAP": v} for k, v in runs.items() if v}, "pairs": []}
    ks = list(out["runs"])
    for i, a in enumerate(ks):
        for b in ks[i + 1:]:
            n = min(len(runs[a]), len(runs[b]))
            d = np.array(runs[a][1:n]) - np.array(runs[b][1:n])                 # epoch 0 は学習の前（ほぼ 0）なので除く
            if len(d):
                out["pairs"].append({"pair": [a, b], "same_host": host[a] == host[b], "epochs": len(d), "mean_diff": float(d.mean()), "mean_abs_diff": float(np.abs(d).mean()), "max_abs_diff": float(np.abs(d).max()),
                                     "best_diff": max(runs[a]) - max(runs[b])})
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "rand":
        rand()
    elif sys.argv[1] == "history":
        history(sys.argv[2:])
    elif sys.argv[1] == "grads":
        kv = dict(x.split("=", 1) for x in sys.argv if "=" in x)
        grads(sys.argv[3], "cpurand" in sys.argv, float(kv.get("eps", 0)), kv.get("ckpt", ""))
    else:
        compare(sys.argv[2], sys.argv[3])
