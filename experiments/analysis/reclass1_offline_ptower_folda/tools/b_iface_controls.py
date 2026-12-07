"""完了判定 e（非公式 T-2026-12-07-reclass1-offline-ptower-folda、Task B）。本体の .venv。

零で初期化した interface を足した学習前の出力（val の最終段のロジット）が TO 単独と一致するか。全ての型（D3-L2・グラフ L1/L2・D2）と
「全部」の群で、全ての腕について測る。対照: 零で初期化した層を乱数（N(0, 0.05²)、固定の generator）にすると、入力のある腕で
出力が変わる（空の腕は D3-L2 では界面が働かないので変わらない、グラフと D2 は零の入力でも bias で変わり得る。値をそのまま記録する）。

受け取り手: --head-ckpt（TO の checkpoint）。無ければ確定の工程塔の時間ヘッドの重みを TO の構造で読む。
VLM の答えが無い間は --synthetic-vlm で、Fold A の train と val のフレームに乱数の 0/1 を置いた合成の信号（20 次元）を使う。
合成の信号は形の確認だけに使い、結果の値には使わない。

    .venv/bin/python …/b_iface_controls.py --out <json> [--head-ckpt <pth>] [--synthetic-vlm]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import rc_common as R
import torch
import w2_train as W
from rc_common import C


def synth_vlm(dim=20):
    d = R.O / "b/vlm_synthetic"
    split = C.fold_a()
    paths = {}
    for part in ("train", "val"):
        frames = [f for _, fr, _ in C.phase_sequences(split[part]) for f in fr]
        x = (np.random.default_rng(3).random((len(frames), dim)) > 0.7).astype(np.float32)
        paths[part] = d / f"vec_{part}.npz"
        C.save_signal(paths[part], frames, x)
    return {"pred": paths, "shuffle": paths}


class A:
    pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--head-ckpt", default=None)
    ap.add_argument("--synthetic-vlm", action="store_true")
    a = ap.parse_args()
    R.seed_all(42)
    head_path = a.head_ckpt
    if head_path is None:
        st = torch.load(C.PT_HEAD_CKPT, map_location="cpu")
        head_path = str(R.O / "b/confirmed_head_as_TO.pth")
        Path(head_path).parent.mkdir(parents=True, exist_ok=True)
        torch.save({"model": st["model"], "arch": "TO", "note": "確定の工程塔の時間ヘッドの重みを TO の構造で読むための写し"}, head_path)
    vlm_files = None
    if a.synthetic_vlm:
        vlm_files = synth_vlm()
        orig = W.files

        def files(group, arm):
            if group == "vlm":
                return vlm_files["pred" if arm == "empty" else arm]
            return orig(group, arm)
        W.files = files
    feats = C.load_features()
    _, val_v = R.video_data("val", feats)
    head_alone, _ = W.load_head(head_path)
    cases = [("d3", arm, 1) for arm in ("empty", "pred", "shuffle")]
    cases += [("gr", arm, L) for L in (1, 2) for arm in ("empty", "D", "DGH-U", "DGH", "DGH-S")]
    cases += [("vlm", arm, 1) for arm in ("empty", "pred", "shuffle")]
    cases += [("all", arm, L) for L in (1, 2) for arm in ("empty", "pred")]
    out = {"head_ckpt": head_path, "head_sha256": C.sha256(head_path), "synthetic_vlm": bool(a.synthetic_vlm),
           "vlm_files": {k: {p: str(v) for p, v in d.items()} for k, d in (vlm_files or {}).items()}, "cases": {}}
    for group, arm, L in cases:
        if group in ("vlm", "all") and not a.synthetic_vlm and not W.files("vlm", "pred")["val"].exists():
            out["cases"][f"{group}-L{L}-{arm}"] = {"skipped": "VLM の答えが無い"}
            continue
        args = A()
        args.group, args.arm, args.gr_L, args.all_d3 = group, arm, L, "pred"
        head, _ = W.load_head(head_path)
        parts = W.parts_for(args, "val")
        torch.manual_seed(0)
        model = W.build(args, head, parts).cuda()
        data = W.make_data(val_v, parts)
        d0 = W.max_diff_vs_head(model, head_alone, data, group)
        with torch.no_grad():
            g = torch.Generator().manual_seed(1234)
            for p in model.iface_last_params():
                p.copy_((torch.randn(p.shape, generator=g) * 0.05).to(p.device))
        d1 = W.max_diff_vs_head(model, head_alone, data, group)
        out["cases"][f"{group}-L{L}-{arm}"] = {"identity_max_abs_logit_diff": d0, "perturbed_max_abs_logit_diff": d1,
                                               "signals": {k: s.record() for k, s in parts.items()},
                                               "n_last_params": len(model.iface_last_params())}
        print(f"{group}-L{L}-{arm}: identity {d0} perturbed {d1}", flush=True)
    done = {k: v for k, v in out["cases"].items() if "skipped" not in v}
    out["e_pass"] = all(v["identity_max_abs_logit_diff"] == 0.0 for v in done.values())
    out["e_control_pass"] = all(v["perturbed_max_abs_logit_diff"] > 0 for k, v in done.items() if not k.endswith("-empty"))
    R.write_json(a.out, out)
    print("e_pass", out["e_pass"], "control", out["e_control_pass"])


if __name__ == "__main__":
    main()
