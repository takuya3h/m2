"""完了判定 c と d（非公式 T-2026-12-07-reclass1-offline-ptower-folda、Task B）。本体の .venv。

c  offline の時間ヘッドだけが未来のフレームに応答する。val の動画 09 の特徴で、時刻 t0 より後の特徴だけを変えたとき、
   TO は t0 の出力が変わり、TC は変わらない。対照: t0 より前の特徴を変えると両方とも変わる。
   重みは確定の工程塔の時間ヘッドを TC と TO の両方の構造で読んだもの（学習した重みでも構造の性質は同じ。学習後の重みでも回す）。
d  TC と TO の学習対象の数が一致する。対照: 層を一つ減らした構成（num_layers 7）では数が変わる。

    .venv/bin/python …/b_head_controls.py --out <json> [--extra-ckpt TC=<pth> TO=<pth>]
"""
from __future__ import annotations

import argparse

import numpy as np
import rc_common as R
import torch
from rc_common import C


def nparams(m):
    return int(sum(p.numel() for p in m.parameters() if p.requires_grad))


@torch.no_grad()
def response(head, x, t0):
    """t0 より後だけ／前だけを変えたときの、時刻 t0 の最終段のロジットの最大の差。"""
    base = head(x.T[None])[-1][0][:, t0]
    g = torch.Generator(device="cpu").manual_seed(7)
    noise = (torch.randn(x.shape, generator=g) * x.std().cpu()).to(x.device)
    fut = x.clone()
    fut[t0 + 1:] += noise[t0 + 1:]
    past = x.clone()
    past[:t0] += noise[:t0]
    d_fut = float((head(fut.T[None])[-1][0][:, t0] - base).abs().max())
    d_past = float((head(past.T[None])[-1][0][:, t0] - base).abs().max())
    return {"t0": t0, "future_changed_max_abs": d_fut, "past_changed_max_abs": d_past}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--extra-ckpt", nargs="*", default=[], help="ARCH=<checkpoint>（学習後の重みでも c を回す）")
    a = ap.parse_args()
    from egosurgery.models.heads.tecno_head import TeCNO
    R.seed_all(42)
    feats = C.load_features()
    split = C.fold_a()
    video, frames, _ = next(s for s in C.phase_sequences(split["val"]) if s[0] == "09")
    x = torch.from_numpy(np.stack([feats[f] for f in frames])).cuda()
    state = torch.load(C.PT_HEAD_CKPT, map_location="cpu")["model"]
    heads = {}
    for arch in ("TC", "TO"):
        h = TeCNO(**C.PT_ARCH, causal=arch == "TC")
        h.load_state_dict(state)
        heads[arch] = h.cuda().eval()
    out = {"video": video, "frames": len(frames), "weights": str(C.PT_HEAD_CKPT), "c": {}, "d": {}}
    for t0 in (len(frames) // 4, len(frames) // 2):
        out["c"][f"confirmed_weights_t0_{t0}"] = {arch: response(h, x, t0) for arch, h in heads.items()}
    for spec in a.extra_ckpt:
        arch, path = spec.split("=", 1)
        h = TeCNO(**C.PT_ARCH, causal=arch == "TC")
        h.load_state_dict(torch.load(path, map_location="cpu")["model"])
        h = h.cuda().eval()
        out["c"][f"trained_{arch}"] = {"ckpt": path, "ckpt_sha256": C.sha256(path), **response(h, x, len(frames) // 2)}
    cc = [v for k, v in out["c"].items() if k.startswith("confirmed")]
    out["c_pass"] = all(r["TO"]["future_changed_max_abs"] > 0 and r["TC"]["future_changed_max_abs"] == 0.0 for r in cc)
    out["c_control_pass"] = all(r["TO"]["past_changed_max_abs"] > 0 and r["TC"]["past_changed_max_abs"] > 0 for r in cc)
    tc, to = TeCNO(**C.PT_ARCH, causal=True), TeCNO(**C.PT_ARCH, causal=False)
    fewer = TeCNO(**{**C.PT_ARCH, "num_layers": C.PT_ARCH["num_layers"] - 1}, causal=False)
    out["d"] = {"TC": nparams(tc), "TO": nparams(to), "TO_layers_minus_1": nparams(fewer),
                "same_names_and_shapes": [(n, tuple(p.shape)) for n, p in tc.named_parameters()]
                == [(n, tuple(p.shape)) for n, p in to.named_parameters()]}
    out["d_pass"] = out["d"]["TC"] == out["d"]["TO"] and out["d"]["same_names_and_shapes"]
    out["d_control_pass"] = out["d"]["TO_layers_minus_1"] != out["d"]["TO"]
    R.write_json(a.out, out)
    print({k: out[k] for k in ("c_pass", "c_control_pass", "d_pass", "d_control_pass")}, out["d"]["TC"], out["d"]["TO"],
          out["d"]["TO_layers_minus_1"])
    for k, v in out["c"].items():
        print(k, v)


if __name__ == "__main__":
    main()
