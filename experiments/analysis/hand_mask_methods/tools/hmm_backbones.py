"""C-2・C-5 の backbone（DINOv3 ConvNeXt-L と ViT-L）を mmdet の Mask2Former へつなぐ部品。本体の .venv（timm 1.0.27、mmcv 2.1.0）。

重みは公式の配布（Hugging Face の facebook/dinov3-*）の鍵を timm の鍵へ写して読む。写し方は `hmm_dinocheck.py` で transformers の出力と照合する。
ConvNeXt-L: 4 段の出力のそれぞれに LayerNorm を 1 つ足す（今の塔の Swin-L の出力の norm と同じ位置）。
ViT-L: 公式の部品 `DINOv3_Adapter`（dinov3/eval/segmentation/models/backbone/dinov3_adapter.py）のクラスをそのまま読み、
    変わるのは (1) 変形注意を mmcv の拡張で計算する、(2) backbone を固定せずに学習する（今の塔と同じ ×0.1）、(3) BatchNorm を GroupNorm(32) に替える
    （1 枚の GPU で 1 度に通すのが 2 枚で、batch の統計が取れないため）、の 3 点。"""
from __future__ import annotations

import importlib.util
import os
import sys
import types

import hmm_common as C
import torch
import torch.nn.functional as F
from mmdet.registry import MODELS
from torch import nn
from torch.utils.checkpoint import checkpoint

WEIGHTS = {"cnxl": C.P / "weights/dinov3-convnext-large-pretrain-lvd1689m/model.safetensors", "vitl": C.P / "weights/dinov3-vitl16-pretrain-lvd1689m/model.safetensors"}
WEIGHT_SHA = {"cnxl": "8bab82eaa133954d0557bebf70416e0b667fa417a19ea47b697683b34190633d", "vitl": "dcb2e45127cccbf1601e5f42fef165eea275c8e5213197e8dcf3f48822718179"}
VIT_LAYERS = [4, 11, 17, 23]          # 公式の _get_backbone_out_indices が ViT-L に使う番号（0 始まり）


def convnext_from_hf(sd):
    out = {}
    for k, v in sd.items():
        if k.startswith("layer_norm."):
            continue                                       # 分類用の最後の norm。段ごとの出力には使わない
        p = k.split(".")
        s = int(p[1])
        if p[2] == "downsample_layers":
            out[(f"stem.{p[3]}." if s == 0 else f"stages.{s}.downsample.{p[3]}.") + p[4]] = v
        else:
            name = {"depthwise_conv": "conv_dw", "layer_norm": "norm", "pointwise_conv1": "mlp.fc1", "pointwise_conv2": "mlp.fc2", "gamma": "gamma"}[p[4]]
            out[f"stages.{s}.blocks.{p[3]}.{name}" + ("" if name == "gamma" else "." + p[5])] = v
    return out


def vit_from_hf(sd):
    out = {"cls_token": sd["embeddings.cls_token"], "reg_token": sd["embeddings.register_tokens"], "patch_embed.proj.weight": sd["embeddings.patch_embeddings.weight"],
           "patch_embed.proj.bias": sd["embeddings.patch_embeddings.bias"], "norm.weight": sd["norm.weight"], "norm.bias": sd["norm.bias"]}
    n = 1 + max(int(k.split(".")[1]) for k in sd if k.startswith("layer."))
    for i in range(n):
        a, b = f"layer.{i}.", f"blocks.{i}."
        out[b + "attn.qkv.weight"] = torch.cat([sd[a + f"attention.{x}_proj.weight"] for x in "qkv"])
        out[b + "attn.q_bias"], out[b + "attn.v_bias"] = sd[a + "attention.q_proj.bias"], sd[a + "attention.v_proj.bias"]
        out[b + "gamma_1"], out[b + "gamma_2"] = sd[a + "layer_scale1.lambda1"], sd[a + "layer_scale2.lambda1"]
        for w in ("weight", "bias"):
            out[b + f"attn.proj.{w}"] = sd[a + f"attention.o_proj.{w}"]
            out[b + f"norm1.{w}"], out[b + f"norm2.{w}"] = sd[a + f"norm1.{w}"], sd[a + f"norm2.{w}"]
            out[b + f"mlp.fc1.{w}"], out[b + f"mlp.fc2.{w}"] = sd[a + f"mlp.up_proj.{w}"], sd[a + f"mlp.down_proj.{w}"]
    return out


def load_dino(module, kind):
    from safetensors.torch import load_file
    d = C.sha256(WEIGHTS[kind])
    if d != WEIGHT_SHA[kind]:
        raise RuntimeError(f"重みの要約値が違う: {WEIGHTS[kind]} {d}")
    sd = load_file(str(WEIGHTS[kind]))
    new = (convnext_from_hf if kind == "cnxl" else vit_from_hf)(sd)
    missing, unexpected = module.load_state_dict(new, strict=False)
    if unexpected or missing:
        raise RuntimeError(f"鍵が合わない: 足りない {missing[:5]}、余り {unexpected[:5]}")
    used = len(sd) - (2 if kind == "cnxl" else 1)            # 使わないもの: ConvNeXt の最後の norm 2 つ、ViT の mask_token
    return {"dino_weight": str(WEIGHTS[kind]), "dino_sha256": d, "dino_tensors": len(sd), "dino_tensors_used": used, "dino_tensors_loaded_as": len(new)}


class LN2d(nn.LayerNorm):
    def forward(self, x):
        return super().forward(x.permute(0, 2, 3, 1)).permute(0, 3, 1, 2)


@MODELS.register_module()
class HmmConvNeXt(nn.Module):
    def __init__(self, drop_path_rate=0.3, with_cp=False, init_cfg=None):
        super().__init__()
        import timm
        net = timm.create_model("convnext_large", pretrained=False, drop_path_rate=drop_path_rate)
        self.net = nn.ModuleDict({"stem": net.stem, "stages": net.stages})
        self.outnorm = nn.ModuleList(LN2d(c, eps=1e-6) for c in (192, 384, 768, 1536))
        self.with_cp = with_cp

    def load_dino(self):
        m = nn.Module()
        m.stem, m.stages = self.net["stem"], self.net["stages"]
        return load_dino(m, "cnxl")

    def stages_raw(self, x):
        out = []
        x = self.net["stem"](x)
        for s in self.net["stages"]:
            x = s.downsample(x)
            for b in s.blocks:
                x = checkpoint(b, x, use_reentrant=False) if self.with_cp and self.training else b(x)
            out.append(x)
        return out

    def forward(self, x):
        return tuple(n(f) for n, f in zip(self.outnorm, self.stages_raw(x)))


def adapter_module():
    """公式の dinov3_adapter.py を、変形注意だけ mmcv の拡張のものに差し替えて読む（公式の側の拡張は torch 2.1 では組めない）。"""
    if "hmm_dinov3_adapter" in sys.modules:
        return sys.modules["hmm_dinov3_adapter"]
    import math

    from mmcv.ops import multi_scale_deform_attn as M

    class MSDeformAttn(nn.Module):
        """公式の MSDeformAttn と同じ層・同じ初期化（_reset_parameters）。参照点は 2 次元だけを使う。"""

        def __init__(self, d_model=256, n_levels=4, n_heads=8, n_points=4, ratio=1.0):
            super().__init__()
            self.d_model, self.n_levels, self.n_heads, self.n_points, self.ratio = d_model, n_levels, n_heads, n_points, ratio
            self.sampling_offsets = nn.Linear(d_model, n_heads * n_levels * n_points * 2)
            self.attention_weights = nn.Linear(d_model, n_heads * n_levels * n_points)
            self.value_proj = nn.Linear(d_model, int(d_model * ratio))
            self.output_proj = nn.Linear(int(d_model * ratio), d_model)
            self._reset_parameters()

        def _reset_parameters(self):
            nn.init.zeros_(self.sampling_offsets.weight)
            th = torch.arange(self.n_heads, dtype=torch.float32) * (2.0 * math.pi / self.n_heads)
            g = torch.stack([th.cos(), th.sin()], -1)
            g = (g / g.abs().max(-1, keepdim=True)[0]).view(self.n_heads, 1, 1, 2).repeat(1, self.n_levels, self.n_points, 1)
            for i in range(self.n_points):
                g[:, :, i, :] *= i + 1
            with torch.no_grad():
                self.sampling_offsets.bias.copy_(g.view(-1))
            nn.init.zeros_(self.attention_weights.weight)
            nn.init.zeros_(self.attention_weights.bias)
            for m in (self.value_proj, self.output_proj):
                nn.init.xavier_uniform_(m.weight)
                nn.init.zeros_(m.bias)

        def forward(self, query, ref, feat, shapes, start, mask=None):
            n, lq, _ = query.shape
            v = self.value_proj(feat).view(n, feat.shape[1], self.n_heads, -1)
            off = self.sampling_offsets(query).view(n, lq, self.n_heads, self.n_levels, self.n_points, 2)
            w = self.attention_weights(query).view(n, lq, self.n_heads, self.n_levels * self.n_points).softmax(-1).view(n, lq, self.n_heads, self.n_levels, self.n_points)
            norm = torch.stack([shapes[..., 1], shapes[..., 0]], -1)
            loc = ref[:, :, None, :, None, :] + off / norm[None, None, None, :, None, :]
            return self.output_proj(M.MultiScaleDeformableAttnFunction.apply(v, shapes, start, loc.to(v.dtype) if v.dtype != torch.bfloat16 else loc, w, 64))

    for name in ("dinov3", "dinov3.eval", "dinov3.eval.segmentation", "dinov3.eval.segmentation.models", "dinov3.eval.segmentation.models.utils"):
        sys.modules.setdefault(name, types.ModuleType(name))
    sh = types.ModuleType("dinov3.eval.segmentation.models.utils.ms_deform_attn")
    sh.MSDeformAttn = MSDeformAttn
    sys.modules[sh.__name__] = sh
    path = C.P / "src/dinov3/dinov3/eval/segmentation/models/backbone/dinov3_adapter.py"
    spec = importlib.util.spec_from_file_location("hmm_dinov3_adapter", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hmm_dinov3_adapter"] = mod
    spec.loader.exec_module(mod)
    return mod


def bn_to_gn(m):
    for n, c in m.named_children():
        if isinstance(c, nn.modules.batchnorm._BatchNorm):
            setattr(m, n, nn.GroupNorm(32, c.num_features))
        else:
            bn_to_gn(c)


@MODELS.register_module()
class HmmViTAdapter(nn.Module):
    def __init__(self, drop_path_rate=0.3, with_cp=None, init_cfg=None):
        super().__init__()
        import timm
        with_cp = os.environ.get("HMM_CP", "1") == "1" if with_cp is None else with_cp      # 計算を省くための checkpointing。値は変わらない
        A = adapter_module()
        vit = timm.create_model("vit_large_patch16_dinov3_qkvb", pretrained=False, num_classes=0, drop_path_rate=drop_path_rate)
        vit.patch_size = 16
        ad = A.DINOv3_Adapter(vit, interaction_indexes=VIT_LAYERS, with_cp=with_cp)
        vit.requires_grad_(True)
        vit.set_grad_checkpointing(with_cp)
        del ad.backbone
        bn_to_gn(ad)
        self.A, self.net, self.adapter = None, vit, ad
        self._deform_inputs = A.deform_inputs

    def load_dino(self):
        return load_dino(self.net, "vitl")

    def vit_layers(self, x):
        return self.net.forward_intermediates(x, indices=VIT_LAYERS, norm=True, output_fmt="NLC", intermediates_only=True)

    def forward(self, x):
        """公式の DINOv3_Adapter.forward と同じ計算。違いは backbone に勾配を流すことだけ。"""
        ad = self.adapter
        d1, d2 = self._deform_inputs(x, 16)
        c1, c2, c3, c4 = ad.spm(x)
        c2, c3, c4 = ad._add_level_embed(c2, c3, c4)
        n2, n3 = c2.size(1), c3.size(1)
        c = torch.cat([c2, c3, c4], 1)
        h, w = x.shape[2] // 16, x.shape[3] // 16
        outs = []
        for layer, f in zip(ad.interactions, self.vit_layers(x)):
            _, c, _ = layer(f, c, None, d1, d2, h, w, h, w)
            outs.append(f.transpose(1, 2).reshape(x.shape[0], -1, h, w))
        sp = [c[:, :n2], c[:, n2:n2 + n3], c[:, n2 + n3:]]
        c2, c3, c4 = (t.transpose(1, 2).reshape(x.shape[0], -1, hh, ww) for t, (hh, ww) in zip(sp, [(h * 2, w * 2), (h, w), (h // 2, w // 2)]))
        c1 = ad.up(c2) + c1
        o = [F.interpolate(t, size=s, mode="bilinear", align_corners=False) for t, s in zip(outs, [(4 * h, 4 * w), (2 * h, 2 * w), (h, w), (h // 2, w // 2)])]
        return ad.norm1(c1 + o[0]), ad.norm2(c2 + o[1]), ad.norm3(c3 + o[2]), ad.norm4(c4 + o[3])


def no_decay_keys(backbone, new_prefixes):
    """norm・層の倍率・token は減衰 0、読み込んだ重みは学習率 ×0.1、足した部品は ×1.0（今の塔の設定の backbone と head の扱いに合わせる）。"""
    keys = {}
    for mn, m in backbone.named_modules():
        for pn, _ in m.named_parameters(recurse=False):
            name = f"{mn}.{pn}" if mn else pn
            lr = 1.0 if name.startswith(new_prefixes) else 0.1
            plain = isinstance(m, (nn.LayerNorm, nn.GroupNorm)) or pn in ("gamma", "gamma_1", "gamma_2", "cls_token", "reg_token", "level_embed") or type(m).__name__ == "LayerNorm"
            if plain or lr == 1.0:
                keys[f"backbone.{name}"] = dict(lr_mult=lr, decay_mult=0.0 if plain else 1.0)
    return keys
