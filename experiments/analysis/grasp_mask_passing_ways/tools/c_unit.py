"""A と B の型の検査（学習の前。.venv-relation-detr、GPU）。 c_unit.py <A|B|C> → records/unit_<x>.json

1. token の位置の符号と、query の位置の符号が同じ関数で、同じ所を指す（B）
2. mask の読み方: 足す 2 層が C3 の大きさの 4 枚を受け、C5 の大きさを出す。4 枚の縮めた値が、親の縮め方の同じ枚と同じ
3. 出力側の最後の層を乱数にすると、mask の有り無しと左右の入れ替えで出力が変わる。零初期化のままでは、学習の経路（train の forward）の loss も検出塔だけと同じ
4. 学習の経路で、足した部分に勾配が流れ、検出塔に流れない
"""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ["EGO_BODY"] + "/scripts")
import gmd_reads  # noqa: E402

X = sys.argv[1]
gmd_reads.install("unit_" + X)
import gmp_view  # noqa: E402
import torch  # noqa: E402
import train_t1b as t1b  # noqa: E402
from grasppilot import pd_grasp  # noqa: E402

gmp_view.install()
O, S, S0 = (Path(p) for p in (os.environ["EGO_BODY"] + "/experiments/analysis/grasp_mask_passing_ways", os.environ["GMD_S"], os.environ["GMD_S"].replace("2026-12-29-grasp-mask-passing-ways", "2026-12-28-grasp-map-into-detector")))
DET = os.environ["EGO_BODY"] + "/experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth"
NoIndex = type("NoIndex", (), {})
view = str(S / "maps/view_C_train.json") if X == "C" else str(S0 / "maps/view_G4_train.json")
torch.manual_seed(0)
dev = torch.device("cuda")
dl = pd_grasp.build_grasp_loader(t1b.EGO_ROOT, t1b.ANN_DIR, True, "pred", NoIndex(), pred_view=view)
batches = []
for b in dl:
    if all(t["grasp_map"].any() for t in b[1]):
        batches.append(b)
    if len(batches) == 3:
        break
del dl
mv = lambda b: ([i.to(dev) for i in b[0]], [{k: v.to(dev) if torch.is_tensor(v) else v for k, v in t.items()} for t in b[1]])          # noqa: E731


def losses(m, b, maps, train=True):
    m.train(train)
    im, tg = mv(b)
    m.set_grasp_maps(maps)
    torch.manual_seed(1)
    out = m(im, tg) if train else m(im)
    return {k: float(v) for k, v in out.items()} if train else torch.cat([torch.cat([o["scores"].flatten(), o["boxes"].flatten()]) for o in out])


cfg = str(O / f"configs/gmp_{X}.py")
m = t1b.build_model(dev, 42, cfg, ckpt_override=DET)
torch.manual_seed(0)
plain = t1b.build_model(dev, 42, os.environ["EGO_BODY"] + "/configs/stage2pilot/pd_graspmap_pred5.py", ckpt_override=DET)
rec = {"form": X, "phase_params": {n: list(p.shape) for n, p in m.named_parameters() if n.startswith("phase")}, "n_params": sum(p.numel() for n, p in m.named_parameters() if n.startswith("phase"))}
t1b.set_trainable(m, "film")
rec["trainable_all_start_with_phase"] = all(n.startswith("phase") for n, p in m.named_parameters() if p.requires_grad) and all(p.requires_grad for n, p in m.named_parameters() if n.startswith("phase"))
rec["detector_state_equal"] = all(torch.equal(v, m.state_dict()[k]) for k, v in plain.state_dict().items() if not k.startswith("phase"))
zero_layers = [m.phase_iface.weight] if X != "B" else [p for c in m.phase_ca for p in (c.attn.out_proj.weight, c.attn.out_proj.bias)]
rec["last_layer_zero"] = all(float(p.abs().max()) == 0 for p in zero_layers)
rec["loss_diff_zero_init_vs_detector_only"], rec["eval_diff_zero_init"] = [], []
with torch.no_grad():
    for b in batches:
        maps = [t["grasp_map"] for t in b[1]]
        p, q = losses(plain, b, None), losses(m, b, maps)
        rec["loss_diff_zero_init_vs_detector_only"].append(max(abs(p[k] - q[k]) for k in p))
        rec["eval_diff_zero_init"].append(float((losses(plain, b, None, False) - losses(m, b, maps, False)).abs().max()))
if X != "C":
    from grasppilot.pd_grasp_model import RelationDETRGraspMap
    from util.misc import inverse_sigmoid  # noqa: F401
    seen = {}
    h1 = m.phase_conv1.register_forward_hook(lambda mod, i, o: seen.update(c3=i[0].detach()))
    h2 = m.phase_conv2.register_forward_hook(lambda mod, i, o: seen.update(c5=o.detach()))
    m.eval()
    im, tg = mv(batches[0])
    m.set_grasp_maps([t["grasp_map"] for t in batches[0][1]])
    plain.set_grasp_maps([t["grasp_map"] for t in batches[0][1]])
    with torch.no_grad():
        m(im)
        ims, _, mask = plain.preprocess(im, None)
        full = plain.reduce_maps(ims, seen["c3"].shape[-2:])
    rec["c3_shape"], rec["c5_shape"], rec["padded_image"] = list(seen["c3"].shape), list(seen["c5"].shape), list(ims.tensors.shape)
    rec["reduced_equal_to_parent"] = bool(torch.equal(seen["c3"], full[:, [0, 1, 3, 4]]))
    rec["reduced_unused_channel_max"] = float(full[:, 2].max())
    h1.remove(), h2.remove()
if X == "B":
    from models.bricks.position_encoding import get_sine_pos_embed
    ms = torch.nn.functional.interpolate(mask[None], size=seen["c5"].shape[-2:])[0].bool()
    tokpos = m.position_embedding(ms)
    d = []
    for i in range(len(ms)):
        h, w = int((~ms[i][:, 0]).sum()), int((~ms[i][0]).sum())
        yy, xx = torch.meshgrid((torch.arange(h, device=dev) + .5) / h, (torch.arange(w, device=dev) + .5) / w, indexing="ij")
        d.append(float((get_sine_pos_embed(torch.stack([xx, yy], -1), 128).permute(2, 0, 1) - tokpos[i][:, :h, :w]).abs().max()))
    rec["query_and_token_position_code_max_diff"] = d
    # 層に渡る中心が、画像の有効な範囲に対する 0〜1 に戻ること
    cap = []
    hk = m.phase_ca[0].register_forward_pre_hook(lambda mod, a: cap.append(a[1].detach()))
    with torch.no_grad():
        m(im)
    hk.remove()
    rec["query_position_code_shape"] = list(cap[0].shape)
# 勾配（学習と同じ bf16）
m.train()
im, tg = mv(batches[1])
m.set_grasp_maps([t["grasp_map"] for t in batches[1][1]])
g = {}
for step in range(2):
    m.zero_grad()
    with torch.autocast("cuda", dtype=torch.bfloat16):
        L = sum(m(im, tg).values())
    L.backward()
    g[step] = {n: float(p.grad.abs().sum()) for n, p in m.named_parameters() if p.grad is not None}
    if step == 0:
        with torch.no_grad():
            for p in zero_layers:
                p.add_(torch.randn_like(p) * 0.05)          # 2 回目は、最後の層を乱数にして、前の層まで勾配が届くか見る
rec["grad_only_in_phase"] = all(n.startswith("phase") for d in g.values() for n in d)
rec["params_with_nonzero_grad"] = {s: sum(v > 0 for v in d.values()) for s, d in g.items()}
rec["params"] = len(rec["phase_params"])
with torch.no_grad():
    b = batches[2]
    maps = [t["grasp_map"] for t in b[1]]
    a = losses(m, b, maps, False)
    perm = [1, 0, 2, 4, 3] if X != "C" else [*range(15, 30), *range(15), 31, 30]
    rec["perturbed"] = {"vs_no_mask": float((a - losses(m, b, None, False)).abs().max()), "vs_zero_mask": float((a - losses(m, b, [torch.zeros_like(x) for x in maps], False)).abs().max()),
                        "vs_left_right_swapped": float((a - losses(m, b, [x[perm] for x in maps], False)).abs().max()), "same_input_twice": float((a - losses(m, b, maps, False)).abs().max())}
(O / f"records/unit_{X}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n")
print(json.dumps({k: v for k, v in rec.items() if k != "phase_params"}, ensure_ascii=False, indent=1))
