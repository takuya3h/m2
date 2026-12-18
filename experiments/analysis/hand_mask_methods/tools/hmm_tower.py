"""C-1・C-2・C-5（Mask2Former の手の塔）の学習・試走・評価。本体の .venv。

前の契約の道具 `ght15_tower.py` を変えずに読み、学習の loop・augmentation・停止規則・評価をそのまま使う。差し替えるのは backbone の組み立てだけ:
    swinl  C-1。今の手の塔と同じ（何も差し替えない）
    cnxl   C-2。DINOv3 ConvNeXt-L
    vitl   C-5。DINOv3 ViT-L ＋ 公式の多段の部品
head（pixel decoder と transformer decoder）は、今の塔と同じ COCO の Swin-L の重みを、形の合う所だけ読む。
引数は ght15_tower.py と同じ。run の名前は前の道具の規則で `ght15_` から始める（`ght15_hmm_<候補>_seed42`）。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/grasp_hand_towers_tool15/tools"))
import ght15_tower as G  # noqa: E402

SWIN = "mask2former_swin-l-p4-w12-384-in21k_16xb1-lsj-100e_coco-panoptic_20220407_104949-82f8d28d.pth"
NEW = {"cnxl": ("outnorm",), "vitl": ("adapter",)}

G.TASK = C.TASK
G.O = C.P
w = G.ARCHS["swinl"]["weight"]
G.ARCHS["swinl"]["weight"] = w if w.exists() else C.P / "inputs" / SWIN
for k in NEW:
    G.ARCHS[k] = dict(G.ARCHS["swinl"])
_cfg, _model = G.build_cfg, G.build_model


def build_cfg(arch, n, in_ch=3):
    cfg = _cfg(arch, n, in_ch)
    if arch in NEW:
        import hmm_backbones as B
        m = cfg.model
        m.backbone = dict(type={"cnxl": "HmmConvNeXt", "vitl": "HmmViTAdapter"}[arch], drop_path_rate=0.3)
        if arch == "vitl":
            m.panoptic_head.in_channels = [1024] * 4
        probe = B.MODELS.build(dict(m.backbone))
        keys = {k: v for k, v in cfg.optim_wrapper.paramwise_cfg.custom_keys.items() if not k.startswith("backbone")}
        keys["backbone"] = dict(lr_mult=0.1, decay_mult=1.0)
        keys.update(B.no_decay_keys(probe, NEW[arch]))
        # Config の更新は辞書を混ぜるので、Swin の鍵を残さないように作り直す
        cfg.optim_wrapper.paramwise_cfg = dict(_delete_=True, custom_keys=keys, norm_decay_mult=0.0)
        cfg.optim_wrapper.paramwise_cfg.pop("_delete_", None)
    return cfg


def build_model(arch, n, in_ch=3, load=True):
    model, cfg, rep = _model(arch, n, in_ch, load)
    if arch in NEW and load:
        rep.update(model.backbone.load_dino())
        rep["n_params"] = sum(p.numel() for p in model.parameters())
    return model, cfg, rep


G.build_cfg, G.build_model = build_cfg, build_model

if __name__ == "__main__":
    G.main()
