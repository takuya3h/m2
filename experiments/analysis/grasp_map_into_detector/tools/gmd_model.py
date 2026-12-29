"""S3 の型: 地図を C3・C4・C5 に、段ごとに別の 1×1 の畳み込み（bias なし、零初期化）で足す。前の測定の RelationDETRGraspMap（C5 だけ）の派生で、.venv-relation-detr で使う。

縮め方（余白を含む画像の格子から、特徴の段の格子へ面積の平均）は、元の reduce_maps をそのまま使う。学習する parameter の名前は phase で始まる（train_t1b の選び方に合わせる）。
"""
from __future__ import annotations

from grasppilot.pd_grasp_model import RelationDETRGraspMap
from torch import nn
from torch.nn import functional as NF


class RelationDETRGraspMapC345(RelationDETRGraspMap):
    def __init__(self, *args, dims=(512, 1024, 2048), n_channels=5, **kw):
        super().__init__(*args, c5_dim=dims[2], n_channels=n_channels, **kw)
        self.phase_iface_c3 = nn.Conv2d(n_channels, dims[0], 1, bias=False)
        self.phase_iface_c4 = nn.Conv2d(n_channels, dims[1], 1, bias=False)
        nn.init.zeros_(self.phase_iface_c3.weight)
        nn.init.zeros_(self.phase_iface_c4.weight)

    def gate_values(self):
        out = {}
        for n, m in (("c3", self.phase_iface_c3), ("c4", self.phase_iface_c4), ("c5", self.phase_iface)):
            w = m.weight.detach()
            out[f"iface_{n}_max_abs"], out[f"iface_{n}_l2"] = float(w.abs().max()), float(w.float().norm())
        return out

    def get_multi_levels(self, images, mask):
        feats = self.backbone(images.tensors)
        if self._grasp_maps is not None:
            isd = isinstance(feats, dict)
            keys = list(feats.keys()) if isd else None
            f = list(feats.values()) if isd else list(feats)
            assert len(f) == 3
            for i, conv in enumerate((self.phase_iface_c3, self.phase_iface_c4, self.phase_iface)):
                assert f[i].shape[1] == conv.out_channels
                f[i] = f[i] + conv(self.reduce_maps(images, f[i].shape[-2:]).to(f[i].dtype))
            feats = type(feats)(zip(keys, f)) if isd else f
        feats = self.neck(feats)
        masks = [NF.interpolate(mask[None], size=x.shape[-2:])[0].bool() for x in feats]
        return feats, masks, [self.position_embedding(m) for m in masks]
