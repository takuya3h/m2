"""把持塔のモデル: Mask2Former ＋ DINOv3 ConvNeXt-L に、手の情報の渡し方と部品を足したもの（SPEC 5.1〜5.3）。本体の .venv。

前の契約の手の塔の組み立て（`hmm_tower.py`・`hmm_backbones.py`）を変えずに読む。足した部品はどれも、出力の最後の層を 0 から始める（学習の前は、足さないモデルと同じ出力。
G-4 だけは元の文献のとおり、倍率 0.05 から始める）。足した部品の学習率は head と同じ（×1.0）。部品の乱数は、元の部分の初期値に影響しない。

G-4（RITM の Conv1S）: 手の channel → 1×1 conv（2→16）→ LeakyReLU 0.2 → 4×4 conv・stride 4（16→192）→ 倍率（0.05 から）を、backbone の最初の層（conv と norm）の出力に足す。
    元の実装は、最初の層（conv・bn・relu）の後に足し、2 つ目の conv は最初の層と同じ縮め方（3×3、stride 2）。ここでは ConvNeXt の最初の層に合わせて 4×4、stride 4
G-5（ACANet）: F + Σ_{左,右} conv1×1_h(F) ⊙ m_h。元の実装は decoder の 1/4 の特徴の 1 か所。ここでは backbone の 4 段の出力すべて（pixel decoder の入力）。m は手の channel を面積の平均で縮めたもの（確率のまま）
G-6（Cutie の object memory）: pixel decoder の 1/8 の特徴 ＋ 位置の符号 → Linear → 値 U と重み W（どちらも 2 層の MLP、W は sigmoid × 手の mask）→ S_h = ΣUW / (ΣW + 1e-4)。
    左手・右手の S をそれぞれ別の Linear に通し、100 個の query すべての中身（query_feat）と位置（query_embed）に足す（元の実装も両方に足す）
G-7（CaRe-Ego の HOFE）: Q = 手の領域の特徴（1/4 の mask_features × 手の mask）、K・V = mask_features。どちらも norm → 1×1 conv → 3×3 depthwise conv。元の実装と同じ channel の間の attention（C×C）。
    (attention の出力 ＋ 手の領域の特徴) を 1×1 conv に通して mask_features に足す。左手と右手に 1 回ずつ。元の実装に無い学習する温度（1 から）を足した
G-8（PViC）: 手の塔の予測ごとの embedding（自分の左手・右手、score 0.05 以上、それぞれ上位 4 個まで）を、decoder の 9 層それぞれの前に置いた cross attention の K・V にする。
    bounding box は、中心と幅・高さの sine の符号（各 256 次元）→ Linear を K に足す。左右の別と score も足す。手が 1 つも無いときのために、学習する「手なし」を 1 つ常に置く
G-9（InterFormer の DQG）: decoder の最初の 3 層を 1 度通して境界のクラスの予測を出し、境界の確率の地図 B = max_q p(境界)・sigmoid(mask) を作る。query の最初の値 = 学習した値 ＋ cross attention（query → 1/8 の特徴、重みに B を掛ける）。
    その query で 9 層を初めから通す。1 度目の 3 層の出力にも base と同じ loss を掛ける（境界の予測を学ばせるため）
G-12（InterFormer の CoCo loss）: 手が無い側の、その手が持つ術具と両手の術具について、L = Σ_c 画素の平均 [Σ_q p_q(c)・sigmoid(mask_q)]、重み 1。decoder の 10 個の出力すべてに掛ける。
    文献の式は (1 − 1{N_手 > τ})・N_術具（N は予測の mask の画素の数、重み 1）。公開のコードでは N が argmax から作られて勾配が流れないので、微分できる画素の数（画像の大きさで割る）に替えた"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import torch
import torch.nn.functional as F
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_mask_methods/tools"))
import hmm_backbones as B  # noqa: E402
import hmm_tower as HT  # noqa: E402
from mmdet.models.dense_heads import Mask2FormerHead  # noqa: E402
from mmdet.registry import MODELS  # noqa: E402

G = HT.G
G.TOWERS["G2B"] = {"n": 3, "swap0": [1, 0, 2], "main": [1, 2], "aux": [3], "ann": "G2b"}          # 1 左手・2 右手・3 境界
G.TOWERS["T1B"] = {"n": 2, "swap0": [0, 1], "main": [1], "aux": [2], "ann": "T1b"}                # 1 術具・2 境界（事前学習）
BOUNDARY = C.N_CLS - 1                      # 境界のクラスの番号（0 始まり）
FORBID = {0: (0,), 1: (1,)} if C.LR else {0: (0, 2), 1: (1, 2)}             # 左手が無いとき罰するクラス、右手が無いとき罰するクラス（0 左手・1 右手・2 両手の術具）
TOK_MIN = 0.05


def area(m, size):
    return F.adaptive_avg_pool2d(m.float(), size)


def mlp(a, b, c):
    return nn.Sequential(nn.Linear(a, b), nn.ReLU(inplace=True), nn.Linear(b, c))


def zero_(m):
    for p in m.parameters():
        nn.init.zeros_(p)
    return m


def sine(x, n=128, temperature=10000):
    """[0, 1] の座標 → n 次元。decoder の位置の符号（SinePositionalEncoding、normalize）と同じ式。"""
    d = torch.arange(n, dtype=torch.float32, device=x.device)
    d = temperature ** (2 * (d // 2) / n)
    p = x[..., None] * 2 * math.pi / d
    return torch.stack([p[..., 0::2].sin(), p[..., 1::2].cos()], -1).flatten(-2)


@MODELS.register_module()
class GtmConvNeXt(B.HmmConvNeXt):
    def __init__(self, in_channels=3, hand="none", **kw):
        super().__init__(**kw)
        self.in_channels, self.hand = in_channels, hand
        with torch.random.fork_rng(devices=[]):
            if in_channels != 3:
                c = self.net["stem"][0]
                self.net["stem"][0] = nn.Conv2d(in_channels, c.out_channels, c.kernel_size, c.stride)
            if hand == "conv1s":
                self.conv1s = nn.Sequential(nn.Conv2d(2, 16, 1), nn.LeakyReLU(0.2), nn.Conv2d(16, 192, 4, 4))
                self.gamma = nn.Parameter(torch.tensor(0.05))
            if hand == "mul":
                self.mulconv = nn.ModuleList(nn.ModuleList(zero_(nn.Conv2d(c, c, 1)) for _ in range(2)) for c in (192, 384, 768, 1536))

    def load_dino(self):
        from safetensors.torch import load_file
        p = B.WEIGHTS["cnxl"]
        d = C.sha256(p)
        if d != B.WEIGHT_SHA["cnxl"]:
            raise RuntimeError(f"重みの要約値が違う: {p} {d}")
        sd = load_file(str(p))
        new = B.convnext_from_hf(sd)
        w = new["stem.0.weight"]
        if self.in_channels != 3:                       # 足した channel の重みは 0 から
            new["stem.0.weight"] = torch.cat([w, w.new_zeros(w.shape[0], self.in_channels - 3, *w.shape[2:])], 1)
        m = nn.Module()
        m.stem, m.stages = self.net["stem"], self.net["stages"]
        miss, unexp = m.load_state_dict(new, strict=False)
        if miss or unexp:
            raise RuntimeError(f"鍵が合わない: {miss[:5]} {unexp[:5]}")
        return {"dino_weight": str(p), "dino_sha256": d, "dino_tensors": len(sd), "dino_tensors_loaded_as": len(new), "stem_expanded_channels": self.in_channels - 3}

    def forward(self, x):
        if self.hand in ("none", "channel"):
            return super().forward(x)
        img, hand = x[:, :3], x[:, 3:5]
        if self.hand == "conv1s":
            h = self.net["stem"].register_forward_hook(lambda m, i, o: o + self.gamma.abs() * self.conv1s(hand))
            try:
                return super().forward(img)
            finally:
                h.remove()
        out = super().forward(img)
        if self.hand == "mul":
            out = tuple(f + sum(c(f) * area(hand[:, i:i + 1], f.shape[-2:]).to(f.dtype) for i, c in enumerate(cs)) for f, cs in zip(out, self.mulconv))
        return out


class HandQuery(nn.Module):
    """G-6"""

    def __init__(self, c=256):
        super().__init__()
        self.inp, self.val, self.wt = nn.Linear(c, c), mlp(c, c, c), mlp(c, c, 1)
        self.to_feat = nn.ModuleList(zero_(nn.Linear(c, c)) for _ in range(2))
        self.to_embed = nn.ModuleList(zero_(nn.Linear(c, c)) for _ in range(2))

    def forward(self, f, pos, hand):
        with torch.autocast("cuda", enabled=False):
            m = area(hand, f.shape[-2:]).flatten(2)                                   # (b, 2, hw)
            x = self.inp(f.float().flatten(2).transpose(1, 2)) + pos.float()
            w = self.wt(x).sigmoid()[..., 0][:, None] * m                             # (b, 2, hw)
            s = torch.einsum("bhn,bnc->bhc", w, self.val(x)) / (w.sum(-1, keepdim=True) + 1e-4)
            on = (m.sum(-1) > 0).float()[..., None]
            return tuple(sum(p[h](s[:, h]) * on[:, h] for h in range(2))[:, None] for p in (self.to_feat, self.to_embed))


class HandAttn(nn.Module):
    """G-7"""

    def __init__(self, c=256):
        super().__init__()
        self.nq, self.nk = B.LN2d(c), B.LN2d(c)
        self.q = nn.Sequential(nn.Conv2d(c, c, 1), nn.Conv2d(c, c, 3, padding=1, groups=c))
        self.kv = nn.Sequential(nn.Conv2d(c, 2 * c, 1), nn.Conv2d(2 * c, 2 * c, 3, padding=1, groups=2 * c))
        self.temp = nn.Parameter(torch.ones(1))
        self.out = nn.ModuleList(zero_(nn.Conv2d(c, c, 1)) for _ in range(2))

    def forward(self, f, hand):
        m = area(hand, f.shape[-2:]).to(f.dtype)
        k, v = self.kv(self.nk(f)).chunk(2, 1)
        k, v = F.normalize(k.flatten(2).float(), dim=-1), v.flatten(2).float()
        r = 0
        for h in range(2):
            fh = f * m[:, h:h + 1]
            q = F.normalize(self.q(self.nq(fh)).flatten(2).float(), dim=-1)
            with torch.autocast("cuda", enabled=False):
                d = ((q @ k.transpose(1, 2)) * self.temp).softmax(-1) @ v
            r = r + self.out[h](d.view_as(f).to(f.dtype) + fh)
        return f + r


class TokenAttn(nn.Module):
    """G-8"""

    def __init__(self, layers, c=256, heads=8):
        super().__init__()
        self.emb, self.norm, self.pos, self.score, self.side = nn.Linear(c, c), nn.LayerNorm(c), nn.Linear(4 * 128, c), nn.Linear(1, c), nn.Embedding(2, c)
        self.none = nn.Parameter(torch.randn(1, 1, c) * 0.02)
        self.qn = nn.ModuleList(nn.LayerNorm(c) for _ in range(layers))
        self.attn = nn.ModuleList(nn.MultiheadAttention(c, heads, batch_first=True) for _ in range(layers))
        self.out = nn.ModuleList(zero_(nn.Linear(c, c)) for _ in range(layers))

    def prepare(self, emb, box, score, wh):
        """box は入力の画素の xyxy、wh は詰めた後の入力の大きさ。"""
        b = box / box.new_tensor([wh[0], wh[1], wh[0], wh[1]])
        c = torch.stack([(b[..., 1] + b[..., 3]) / 2, (b[..., 0] + b[..., 2]) / 2, b[..., 3] - b[..., 1], b[..., 2] - b[..., 0]], -1)          # 中心 y・x、高さ、幅
        n = emb.shape[1] // 2
        side = self.side.weight.repeat_interleave(n, 0)[None]
        v = self.norm(self.emb(emb)) + side + self.score(score[..., None])
        k = v + self.pos(sine(c).flatten(-2))
        none = self.none.expand(len(v), -1, -1)
        return torch.cat([none, k.to(none.dtype)], 1), torch.cat([none, v.to(none.dtype)], 1), torch.cat([score.new_zeros(len(v), 1, dtype=torch.bool), score < TOK_MIN], 1)

    def forward(self, i, q, qe, kvm):
        k, v, m = kvm
        x = self.qn[i](q) + qe
        return q + self.out[i](self.attn[i](x, k, v, key_padding_mask=m, need_weights=False)[0])


class BoundaryQuery(nn.Module):
    """G-9"""

    def __init__(self, c=256, heads=8):
        super().__init__()
        self.heads, self.q, self.k, self.v = heads, nn.Linear(c, c), nn.Linear(c, c), nn.Linear(c, c)
        self.out = zero_(nn.Linear(c, c))

    def forward(self, qf, qe, f, pos, b):
        n, nq, c = qf.shape
        s = lambda t: t.view(n, -1, self.heads, c // self.heads).transpose(1, 2)  # noqa: E731
        with torch.autocast("cuda", enabled=False):
            b = (b.float().flatten(1) + 1e-6).log()[:, None, None]
            x = F.scaled_dot_product_attention(s(self.q((qf + qe).float())), s(self.k((f + pos).float())), s(self.v(f.float())), attn_mask=b.expand(-1, self.heads, nq, -1))
            return self.out(x.transpose(1, 2).reshape(n, nq, c))


@MODELS.register_module()
class GtmHead(Mask2FormerHead):
    def __init__(self, *a, gtm=None, **kw):
        super().__init__(*a, **kw)
        self.gtm = dict(gtm)
        self._hand = None
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(20261220)
            if self.gtm["hand"] == "query":
                self.handquery = HandQuery()
            if self.gtm["handattn"]:
                self.handattn = HandAttn()
            if self.gtm["handtoken"]:
                self.tokattn = TokenAttn(self.num_transformer_decoder_layers)
            if self.gtm["bndquery"]:
                self.bndq = BoundaryQuery()

    def _decode(self, qf, qe, maskf, mem, din, dpos, layers, tok):
        """mmdet の Mask2FormerHead.forward の decoder の部分と同じ計算。違いは、層の前の G-8 の cross attention と、層の数だけ。"""
        cls, mask, attn = self._forward_head(qf, maskf, mem[0].shape[-2:])
        cl, ml = [cls], [mask]
        for i in range(layers):
            j = i % self.num_transformer_feat_level
            attn = attn & (attn.sum(-1) != attn.shape[-1]).unsqueeze(-1)
            if tok is not None:
                qf = self.tokattn(i, qf, qe, tok)
            qf = self.transformer_decoder.layers[i](query=qf, key=din[j], value=din[j], query_pos=qe, key_pos=dpos[j], cross_attn_mask=attn, query_key_padding_mask=None, key_padding_mask=None)
            cls, mask, attn = self._forward_head(qf, maskf, mem[(i + 1) % self.num_transformer_feat_level].shape[-2:])
            cl.append(cls)
            ml.append(mask)
        return cl, ml

    def forward(self, x, samples):
        g, hand, n = self.gtm, self._hand, x[0].shape[0]
        maskf, mem = self.pixel_decoder(x)
        if g["handattn"]:
            maskf = self.handattn(maskf, hand)
        din, dpos = [], []
        for i in range(self.num_transformer_feat_level):
            d = self.decoder_input_projs[i](mem[i]).flatten(2).permute(0, 2, 1) + self.level_embed.weight[i].view(1, 1, -1)
            p = self.decoder_positional_encoding(d.new_zeros((n,) + mem[i].shape[-2:], dtype=torch.bool))
            din.append(d)
            dpos.append(p.flatten(2).permute(0, 2, 1))
        qf, qe = (w.weight.unsqueeze(0).repeat((n, 1, 1)) for w in (self.query_feat, self.query_embed))
        if g["hand"] == "query":
            a, b = self.handquery(mem[2], dpos[2], hand)
            qf, qe = qf + a, qe + b
        tok = None
        if g["handtoken"]:
            t = [s.metainfo["gtm_tok"] for s in samples]
            h, w = samples[0].metainfo["batch_input_shape"]
            tok = self.tokattn.prepare(*(torch.stack([u[k] for u in t]).to(maskf.device) for k in range(3)), (w, h))
        self._p1 = None
        if g["bndquery"]:
            self._p1 = self._decode(qf, qe, maskf, mem, din, dpos, self.num_transformer_feat_level, tok)
            with torch.no_grad():
                p, s = self._p1[0][-1].float().softmax(-1)[..., BOUNDARY], self._p1[1][-1].float().sigmoid()
                b = F.interpolate((p[..., None, None] * s).amax(1)[:, None], size=mem[2].shape[-2:], mode="bilinear", align_corners=False)
            qf = qf + self.bndq(qf, qe, din[2], dpos[2], b)
        self._out = self._decode(qf, qe, maskf, mem, din, dpos, self.num_transformer_decoder_layers, tok)
        return self._out

    def loss(self, x, samples):
        losses = super().loss(x, samples)
        if self._p1 is not None:
            gts = self.preprocess_gt([s.gt_instances for s in samples], [None] * len(samples))
            losses.update({f"p1.{k}": v for k, v in self.loss_by_feat(*self._p1, gts, [s.metainfo for s in samples]).items()})
        if self.gtm["coco"]:
            ab = torch.tensor([s.metainfo["gtm_absent"] for s in samples], device=x[0].device)                # (b, 2) 左手・右手が無い
            w = torch.zeros(len(samples), self.num_classes, device=x[0].device)
            for h, cs in FORBID.items():
                for c in cs:
                    w[:, c] = torch.maximum(w[:, c], ab[:, h].float())
            for i, (c, m) in enumerate(zip(*self._out)):
                p = c.float().softmax(-1)[..., :-1]                                                            # (b, q, クラス)
                losses[f"co{i}.loss_coco"] = torch.einsum("bqc,bq,bc->", p, m.float().sigmoid().mean((-1, -2)), w) / len(samples)
        return losses


def build_cfg(cond):
    cfg = HT._cfg("cnxl", C.N_CLS, 3)
    m = cfg.model
    m.backbone = dict(type="GtmConvNeXt", drop_path_rate=0.3, in_channels=5 if cond["hand"] == "channel" else 3, hand=cond["hand"])
    m.panoptic_head.type = "GtmHead"
    m.panoptic_head.gtm = {k: cond[k] for k in ("hand", "handattn", "handtoken", "bndquery", "coco")}
    with torch.random.fork_rng(devices=[]):
        probe = MODELS.build(dict(m.backbone))
    keys = {k: v for k, v in cfg.optim_wrapper.paramwise_cfg.custom_keys.items() if not k.startswith("backbone")}
    keys["backbone"] = dict(lr_mult=0.1, decay_mult=1.0)
    keys.update(B.no_decay_keys(probe, ("outnorm", "conv1s", "mulconv", "gamma")))
    cfg.optim_wrapper.paramwise_cfg = dict(_delete_=True, custom_keys=keys, norm_decay_mult=0.0)
    cfg.optim_wrapper.paramwise_cfg.pop("_delete_", None)
    return cfg


def build_model(cond, seed=42, load=True):
    """構造 → COCO の head の重みの形の合う所 → DINOv3 の backbone。元の部分の乱数の初期値（クラスの層）は、条件によらず同じ。"""
    G.build_cfg = lambda *_: build_cfg(cond)
    torch.manual_seed(seed)
    model, cfg, rep = HT._model("cnxl", C.N_CLS, 3, load)
    h = model.panoptic_head
    with torch.random.fork_rng(devices=[0]):
        torch.manual_seed(seed)
        h.cls_embed.reset_parameters()
    if load:
        rep.update(model.backbone.load_dino())
        rep["n_params"] = sum(p.numel() for p in model.parameters())
    orig = model.extract_feat

    def extract(inputs):
        h._hand = inputs[:, 3:5] if inputs.shape[1] == 5 else None
        return orig(inputs)
    model.extract_feat = extract
    return model, cfg, rep
