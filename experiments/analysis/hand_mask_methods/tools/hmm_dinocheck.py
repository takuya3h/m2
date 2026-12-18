"""DINOv3 の重みの写し方の照合（C-2・C-5）。

    dump     transformers（.venv-rfdetr の 5.27.1）の DINOv3ConvNextModel・DINOv3ViTModel の、段・層ごとの出力を書く
    compare  本体の .venv の部品（hmm_backbones）の出力と比べる。対照: 重みを 1 つだけ入れ替えると差が大きくなる"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

OUT = C.P / "checks/dino_ref.npz"
VIT_LAYERS = [4, 11, 17, 23]


def image():
    """val の実画像 1 枚（512×896、正規化済み）。"""
    from PIL import Image
    im = C.load(C.ANN / "H4_val.json")["images"][0]
    C.videos_checked([im["stem"]], "照合の画像", "val")
    a = np.asarray(Image.open(C.REPO / im["file_name"]).convert("RGB").resize((896, 512)), np.float32)
    a = (a - np.array([123.675, 116.28, 103.53], np.float32)) / np.array([58.395, 57.12, 57.375], np.float32)
    return torch.from_numpy(a.transpose(2, 0, 1).copy())[None].cuda()


@torch.no_grad()
def dump():
    import transformers
    from transformers import AutoModel
    x, out = image(), {}
    m = AutoModel.from_pretrained(C.P / "weights/dinov3-convnext-large-pretrain-lvd1689m", local_files_only=True).cuda().eval()
    h = x
    for i, s in enumerate(m.stages if hasattr(m, "stages") else m.model.stages):
        h = s(h)
        out[f"cnx{i}"] = h.cpu().numpy()
    m = AutoModel.from_pretrained(C.P / "weights/dinov3-vitl16-pretrain-lvd1689m", local_files_only=True, attn_implementation="sdpa").cuda().eval()
    hs = m(x, output_hidden_states=True).hidden_states
    for i in VIT_LAYERS:
        t = hs[i + 1]
        last_normed = i == 23 and torch.allclose(t, m(x).last_hidden_state)
        out[f"vit{i}"] = (t if last_normed else m.norm(t))[:, 5:].cpu().numpy()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez(OUT, **out)
    print("transformers", transformers.__version__, {k: v.shape for k, v in out.items()})


@torch.no_grad()
def compare():
    import hmm_backbones as B
    ref, x, rec = np.load(OUT), image(), {"task_id": C.TASK, "reference": "transformers 5.27.1（.venv-rfdetr）"}

    def rel(a, b):
        b = torch.from_numpy(b).cuda()
        return float((a - b).norm() / b.norm()), float(torch.nn.functional.cosine_similarity(a.flatten(), b.flatten(), dim=0))

    for arch, cls in (("cnxl", B.HmmConvNeXt), ("vitl", B.HmmViTAdapter)):
        m = cls(drop_path_rate=0.3).cuda()
        rep = m.load_dino()
        m.eval()

        def run(m=m, arch=arch):
            fs = m.stages_raw(x) if arch == "cnxl" else m.vit_layers(x)
            keys = [f"cnx{i}" for i in range(4)] if arch == "cnxl" else [f"vit{i}" for i in VIT_LAYERS]
            return {k: rel(f, ref[k]) for k, f in zip(keys, fs)}
        r = run()
        p = m.net["stages"][0].blocks[0].gamma if arch == "cnxl" else m.net.blocks[0].gamma_1
        p.mul_(1.5)
        ctrl = run()
        rec[arch] = {"relative_l2_and_cosine": r, "control_one_layer_scale_x1.5": ctrl, "load": rep, "params": sum(q.numel() for q in m.parameters())}
        if arch == "vitl":
            m.train()
        out = m(x)
        rec[arch]["output_shapes"] = [list(o.shape) for o in out]
    C.write_json(C.REC / "dino_check.json", rec)
    print(C.json.dumps(rec, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    {"dump": dump, "compare": compare}[sys.argv[1]]()
