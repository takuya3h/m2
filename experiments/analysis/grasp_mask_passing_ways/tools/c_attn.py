"""B-G の学習した重みで、mask が query に届いているかの検査（.venv-relation-detr、GPU、val の一部）→ records/attn_B.json

decoder の 6 層それぞれで、(1) 層に渡した query の位置の符号が、その query の bounding box の中心から直接計算した符号と同じか、(2) attention の重みで平均した token の位置と query の中心の距離（画像の幅と高さを 1 とする）を、
全 token に均等な重みのときと並べる、(3) 足した量の大きさ（query の大きさに対する比）と、mask を 0 にしたときとの差の比。score の上位 50 の query で見る。学習も選択もしない。
"""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["EGO_BODY"] + "/scripts")
import gmd_reads  # noqa: E402

gmd_reads.install("attn_B")
import torch  # noqa: E402
import train_t1b as t1b  # noqa: E402  (先に読む。Relation-DETR の経路を通す)
import gmp_model as GM  # noqa: E402, I001
from grasppilot import pd_grasp  # noqa: E402

M, S = os.environ["EGO_BODY"], os.environ["GMD_S"]
O = Path(M) / "experiments/analysis/grasp_mask_passing_ways"
view = S.replace("2026-12-29-grasp-mask-passing-ways", "2026-12-28-grasp-map-into-detector") + "/maps/view_G4_val.json"
dev = torch.device("cuda")
m = t1b.build_model(dev, 42, str(O / "configs/gmp_B.py"), ckpt_override=M + "/experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth")
m.load_state_dict(torch.load(S + "/ckpt/B-G_s42/best_t1b.pth", map_location="cpu")["model"], strict=False)
m.eval()
ds = pd_grasp.build_grasp_loader(t1b.EGO_ROOT, t1b.ANN_DIR, False, "pred", object(), pred_view=view).dataset
cap, refs = [], []
f0 = GM.MaskCrossAttn.forward


def fwd(self, q, pos, tok, pad):
    out, w = self.attn(query=self.norm(q) + pos, key=tok, value=tok, key_padding_mask=pad, need_weights=True)
    cap.append((q, pos, out, w, pad))
    return out


g0 = GM.DecoderLayerMaskCA.forward_ffn


def ffn(self, q):
    refs.append((self._ref[:, :, GM.C5, :2] / self._tok[2][:, None]).detach())
    return g0(self, q)


GM.MaskCrossAttn.forward, GM.DecoderLayerMaskCA.forward_ffn = fwd, ffn
rows = [[] for _ in range(6)]
with torch.no_grad():
    for i in range(0, len(ds), 30):
        im, t = ds[i][:2]
        gm = t["grasp_map"]
        if not gm.any():
            continue
        r = []
        for x in (gm, torch.zeros_like(gm)):
            cap.clear(), refs.clear()
            m.set_grasp_maps([x])
            m([im.to(dev)])
            r.append((list(cap), list(refs)))
        h32, w32 = m.preprocess_image([im.to(dev)]).tensors.shape[-2:]
        h, w = h32 // 32, w32 // 32
        yy, xx = torch.meshgrid((torch.arange(h, device=dev) + .5) / h, (torch.arange(w, device=dev) + .5) / w, indexing="ij")
        xy = torch.stack([xx, yy], -1).flatten(0, 1)
        for k in range(6):
            q, pos, out, a, pad = r[0][0][k]
            c = r[0][1][k]
            top = m.transformer.decoder.class_head[k](q[0]).max(-1)[0].topk(50).indices
            d = torch.cdist(c[0, top], xy)
            code = GM.get_sine_pos_embed(c, 128)
            rows[k].append([float((code - pos).abs().max()), float((a[0, top] * d).sum(-1).mean()), float(d.mean()), float((out[0, top].norm(dim=-1) / q[0, top].norm(dim=-1)).mean()),
                            float(((out - r[1][0][k][2])[0, top].norm(dim=-1) / out[0, top].norm(dim=-1)).mean()) if k == 0 else None])
res = {"frames": len(rows[0]), "layers": [{"position_code_max_diff": max(x[0] for x in r), "attended_distance": sum(x[1] for x in r) / len(r), "uniform_distance": sum(x[2] for x in r) / len(r), "added_over_query": sum(x[3] for x in r) / len(r),
                                         "change_when_mask_zero_over_added_first_layer": None if r[0][4] is None else sum(x[4] for x in r) / len(r)} for r in rows]}
(O / "records/attn_B.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
print(json.dumps(res, indent=1))
