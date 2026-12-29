"""渡し方 A と B の型（SPEC 2 章）。.venv-relation-detr で、train_t1b の import の後に使う。検出塔の部分は変えず、足した部分の名前はすべて phase で始まる。

共通の 2 層（A と B で同じ）: 4 枚の mask（自分の左手・右手、左手・右手が持つ術具）を C3 の大きさ（8 分の 1）へ面積の平均で縮め、
    3×3 の畳み込み（stride 2、幅 64、bias なし）→ ReLU を 2 回。正規化の層は入れない。初期値は nn.Conv2d の既定。
    bias が無いので、mask が 0 の所では特徴も 0 になる（今の形の「mask が 0 の所には何も足さない」と同じ）。
A: 1×1 の畳み込み（64 → 2048、bias なし、零初期化）で C5 に足す。場所は今の形と同じ（neck の前）。
B: 1×1 の畳み込み（64 → 256、bias なし）で decoder の次元にし、検出塔の C5 の段の位置の符号（同じ PositionEmbeddingSine）を足して token の列にする。
    decoder の 6 層のそれぞれで、deformable の cross attention の後・ffn の前（既存の RelationTransformerDecoderLayerPhaseCA と同じ場所）に、
    query → token の MultiheadAttention（256、8 head、key と value は同じ token）を足す。出力の射影（out_proj の weight と bias）は零初期化。
    既存の実装との違いは 2 つ: query に、query の bounding box の中心の位置の符号（token と同じ関数）を足す（既存の token は工程の信号で位置を持たない）。画像の余白の token を見ない。
    denoising と補助の matching（hybrid）の query も、既存の実装と同じく、同じ token を参照する。
"""
from __future__ import annotations

from types import SimpleNamespace

import torch
from grasppilot.pd_grasp_model import RelationDETRGraspMap
from models.bricks.position_encoding import get_sine_pos_embed
from models.bricks.relation_transformer import RelationTransformerDecoderLayer
from models.detectors.relation_detr import RelationDETR
from torch import nn
from torch.nn import functional as NF

FOUR = (0, 1, 3, 4)          # 読み込む 5 枚の並びのうち使う 4 枚（tool_L, tool_R, hand_L, hand_R）。残りの tool_B は常に 0
WIDTH = 64
C5 = 2                       # neck の出力（C3, C4, C5, C6）のうち C5 の段


class _MaskShape(RelationDETRGraspMap):
    """mask を読む 2 層。検出塔の作り（RelationDETR）と mask の受け取り（set_grasp_maps）は親のまま。"""

    def __init__(self, *args, n_channels=5, **kw):
        super().__init__(*args, n_channels=n_channels, **kw)
        del self.phase_iface
        self._n_in = n_channels
        self.phase_conv1 = nn.Conv2d(len(FOUR), WIDTH, 3, stride=2, padding=1, bias=False)
        self.phase_conv2 = nn.Conv2d(WIDTH, WIDTH, 3, stride=2, padding=1, bias=False)

    def reduce_maps(self, images, hw):
        """親の reduce_maps（大きさを合わせ、余白を 0 で埋め、面積の平均で縮める）をそのまま使い、4 枚だけを取る。"""
        s = SimpleNamespace(phase_iface=SimpleNamespace(in_channels=self._n_in), _grasp_maps=self._grasp_maps, channel_scale=self.channel_scale)
        return RelationDETRGraspMap.reduce_maps(s, images, hw)[:, list(FOUR)]

    def shape_feature(self, images, c3_hw, c5_hw):
        r = self.reduce_maps(images, c3_hw)
        self.last_reduced = r.detach()
        x = NF.relu(self.phase_conv2(NF.relu(self.phase_conv1(r))))
        assert tuple(x.shape[-2:]) == tuple(c5_hw), (x.shape, c5_hw)
        return x

    def gate_values(self):
        return {f"{n}_{k}": v for n, p in self.named_parameters() if n.startswith("phase") for k, v in (("max_abs", float(p.detach().abs().max())), ("l2", float(p.detach().float().norm())))}


class RelationDETRMaskConv(_MaskShape):
    """A。"""

    def __init__(self, *args, c5_dim=2048, **kw):
        super().__init__(*args, c5_dim=c5_dim, **kw)
        self.phase_iface = nn.Conv2d(WIDTH, c5_dim, 1, bias=False)
        nn.init.zeros_(self.phase_iface.weight)

    def get_multi_levels(self, images, mask):
        feats = self.backbone(images.tensors)
        if self._grasp_maps is not None:
            k = list(feats.keys())
            assert len(k) == 3
            c3, c5 = feats[k[0]], feats[k[-1]]
            feats[k[-1]] = c5 + self.phase_iface(self.shape_feature(images, c3.shape[-2:], c5.shape[-2:])).to(c5.dtype)
        feats = self.neck(feats)
        masks = [NF.interpolate(mask[None], size=f.shape[-2:])[0].to(torch.bool) for f in feats]
        return feats, masks, [self.position_embedding(m) for m in masks]


class MaskCrossAttn(nn.Module):
    def __init__(self, dim, heads):
        super().__init__()
        self.norm = nn.LayerNorm(dim)
        self.attn = nn.MultiheadAttention(dim, heads, batch_first=True)
        nn.init.zeros_(self.attn.out_proj.weight)
        nn.init.zeros_(self.attn.out_proj.bias)

    def forward(self, query, pos, tok, pad):
        return self.attn(query=self.norm(query) + pos, key=tok, value=tok, key_padding_mask=pad, need_weights=False)[0]


class DecoderLayerMaskCA(RelationTransformerDecoderLayer):
    """検出塔の decoder の層。forward は親のままで、ffn の直前に query → mask の token の cross attention を挟む。学習する部分は検出器の phase_ca に在り、ここは参照だけを持つ。"""

    _ca = _tok = _ref = None

    def forward(self, **kw):
        self._ref = kw["reference_points"]
        try:
            return super().forward(**kw)
        finally:
            self._ref = None

    def forward_ffn(self, query):
        if self._tok is not None:
            tok, pad, ratio = self._tok
            assert tok.shape[0] == query.shape[0]
            pos = get_sine_pos_embed(self._ref[:, :, C5, :2] / ratio[:, None], query.shape[-1] // 2)
            query = query + self._ca[0](query, pos, tok, pad)
        return super().forward_ffn(query)


class RelationDETRMaskQuery(_MaskShape):
    """B。"""

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        layers = self.transformer.decoder.layers
        assert all(isinstance(m, DecoderLayerMaskCA) for m in layers)
        d, h = self.transformer.decoder.embed_dim, self.transformer.decoder.num_heads
        self.phase_token = nn.Conv2d(WIDTH, d, 1, bias=False)
        self.phase_ca = nn.ModuleList([MaskCrossAttn(d, h) for _ in layers])
        for m, c in zip(layers, self.phase_ca):
            m._ca = [c]          # 一覧に入れて、層の子として登録しない（parameter の名前を phase で始めるため）

    def get_multi_levels(self, images, mask):
        feats, masks, pos = RelationDETR.get_multi_levels(self, images, mask)
        tok = None
        if self._grasp_maps is not None:
            hw = feats[C5].shape[-2:]
            assert images.tensors.shape[-2] == 32 * hw[0] and images.tensors.shape[-1] == 32 * hw[1]
            x = self.phase_token(self.shape_feature(images, (4 * hw[0], 4 * hw[1]), hw)) + pos[C5]
            tok = (x.flatten(2).transpose(1, 2), masks[C5].flatten(1), self.transformer.get_valid_ratios(masks[C5]))
        for m in self.transformer.decoder.layers:
            m._tok = tok
        return feats, masks, pos
