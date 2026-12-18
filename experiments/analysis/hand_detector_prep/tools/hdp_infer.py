"""調査 4 の推論（SPEC §7.2）。試走が書いた checkpoint を読み、val の 1,515 フレームを 1 枚ずつ通して、COCO 形式の予測を書き出す。性能としては読まない。

    <仮想環境>/bin/python hdp_infer.py <dfine|rfdetr|reldetr|dino> --run b8      $P/trial/<モデル>/<run>/ の checkpoint を使う
    <仮想環境>/bin/python hdp_infer.py <モデル> --classes                         クラスの数を 1・2・4 にしたモデルを作り、head の形を出す（学習も推論もしない）
1 フレームの時間は、画像の読み込みから予測を CPU に置くまで。最初の 10 枚は数えない。画像の読み込みだけの時間は別に測る。"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402
import torch  # noqa: E402

SRC, DATA = C.P / "src", C.P / "trial/data"
WARM = 10


def one(d, pat):
    """フォルダの下で、型に合う checkpoint をちょうど 1 つ見つける。"""
    f = sorted(d.glob(pat))
    if len(f) != 1:
        raise SystemExit(f"{d}/{pat} に合うものが {len(f)} 個: {f[:5]}")
    return f[0]


# 各 build_* は (nn.Module, 最後の分類 head, 1 枚を読んで (xyxy, label, score) を返す関数, checkpoint) を返す。head の入力が、query ごとの embedding である


def build_dfine(run, n):
    import torchvision.transforms as T
    from PIL import Image

    sys.path.insert(0, str(SRC / "D-FINE"))
    import hdp_flip
    from src.core import GLOBAL_CONFIG, YAMLConfig

    if "RandomHorizontalFlipSwapLR" not in GLOBAL_CONFIG:
        hdp_flip.dfine_flip()

    cfg = YAMLConfig(str(run / "config.yml"), num_classes=n)
    cfg.yaml_cfg["HGNetv2"]["pretrained"] = False
    model, ck = cfg.model, None
    if n == 4:
        ck = run / "run/last.pth"
        model.load_state_dict(torch.load(ck, map_location="cpu", weights_only=False)["ema"]["module"])
    model = model.deploy().cuda().eval()
    post = cfg.postprocessor.deploy()
    tf = T.Compose([T.Resize((640, 640)), T.ToTensor()])

    def predict(path):
        im = Image.open(path).convert("RGB")
        lab, box, sc = post(model(tf(im)[None].cuda()), torch.tensor([[im.width, im.height]]).cuda())
        return box[0], lab[0], sc[0]

    return model, model.decoder.dec_score_head[model.decoder.decoder.eval_idx], predict, ck


def build_rfdetr(run, n):
    from rfdetr import RFDETRLarge

    ck = None
    if n == 4:
        ck = run / "run/checkpoint_best_total.pth"
        m = RFDETRLarge(pretrain_weights=str(ck), num_classes=4)
    else:
        m = RFDETRLarge(pretrain_weights=None, num_classes=n)
    net = m.model.model

    def predict(path):
        d = m.predict(path, threshold=0.0, include_source_image=False, antialias=True)
        return torch.from_numpy(d.xyxy), torch.from_numpy(d.class_id), torch.from_numpy(d.confidence)

    return net, net.class_embed, predict, ck


def build_reldetr(run, n):
    import cv2
    import numpy as np

    sys.path.insert(0, str(SRC / "Relation-DETR"))
    from util.lazy_load import Config
    from util.utils import load_checkpoint, load_state_dict

    src = (run / "model_config.py").read_text()
    f = C.P / "trial/reldetr" / f"model_config_{n}cls.py"
    f.write_text(src.replace("num_classes = 4", f"num_classes = {n}"))
    model, ck = Config(str(f)).model, None
    if n == 4:
        ck = one(run / "run", "**/pytorch_model.bin")
        load_state_dict(model, load_checkpoint(str(ck)))
    model = model.cuda().eval()

    def predict(path):
        im = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB).transpose(2, 0, 1)
        r = model([torch.from_numpy(np.ascontiguousarray(im)).cuda()])[0]
        return r["boxes"], r["labels"], r["scores"]

    return model, model.transformer.decoder.class_head[-1], predict, ck


def build_dino(run, n):
    from mmdet.apis import inference_detector, init_detector
    from mmengine.config import Config

    cfg = Config.fromfile(str(run / "config.py"))
    cfg.model.bbox_head.num_classes = n
    ck = run / "run/epoch_1.pth" if n == 4 else None
    model = init_detector(cfg, str(ck) if ck else None, device="cuda:0", palette="random")

    def predict(path):
        p = inference_detector(model, str(path)).pred_instances
        return p.bboxes, p.labels, p.scores

    return model, model.bbox_head.cls_branches[model.decoder.num_layers - 1], predict, ck


def head_shape(h):
    return list(next(p for k, p in h.named_parameters() if k.endswith("weight")).shape)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model", choices=["dfine", "rfdetr", "reldetr", "dino"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--classes", action="store_true")
    a = ap.parse_args()
    run = C.P / "trial" / a.model / a.run
    build = globals()[f"build_{a.model}"]
    if a.classes:
        r = {"task_id": C.TASK, "model": a.model, "class_head_weight_shape": {n: head_shape(build(run, n)[1]) for n in (1, 2, 4)}}
        C.write_json(C.REC / f"classes_{a.model}.json", r)
        print(r)
        return
    model, head, predict, ck = build(run, 4)
    emb = {}
    head.register_forward_pre_hook(lambda m, x: emb.update(shape=list(x[0].shape), dtype=str(x[0].dtype)))
    d = C.load(DATA / "val.json")
    vids = C.videos_checked([C.stem(i["file_name"]) for i in d["images"]], "val の推論")
    out, dt = [], []
    torch.cuda.reset_peak_memory_stats()
    with torch.inference_mode():
        for im in d["images"]:
            t = time.perf_counter()
            box, lab, sc = (x.detach().float().cpu() for x in predict(im["file_name"]))
            dt.append(time.perf_counter() - t)
            for b, k, s in zip(box.tolist(), lab.tolist(), sc.tolist(), strict=True):
                if 0 <= k < 4:      # RF-DETR の head は物体なしの枠を 1 つ余分に持つ
                    out.append({"image_id": im["id"], "category_id": int(k), "bbox": [b[0], b[1], b[2] - b[0], b[3] - b[1]], "score": s})
    from PIL import Image

    rd = []
    for im in d["images"][:200]:
        t = time.perf_counter()
        Image.open(im["file_name"]).convert("RGB")
        rd.append(time.perf_counter() - t)
    q = sorted(dt[WARM:])
    C.write_json(run / "pred_val.json", out)
    r = {"task_id": C.TASK, "model": a.model, "run": a.run, "videos": vids, "images": len(d["images"]), "predictions": len(out), "pred_sha256": C.sha256(run / "pred_val.json"),
         "seconds_per_frame_median": q[len(q) // 2], "seconds_per_frame_p90": q[int(len(q) * 0.9)], "frames_timed": len(q), "image_decode_seconds_median_pil": sorted(rd)[len(rd) // 2],
         "max_memory_allocated_bytes": torch.cuda.max_memory_allocated(), "parameters": sum(p.numel() for p in model.parameters()), "embedding_input_to_class_head": emb,
         "class_head_weight_shape": head_shape(head), "checkpoint": str(ck.relative_to(C.P)), "checkpoint_bytes": ck.stat().st_size, "checkpoint_files": {str(f.relative_to(run)): f.stat().st_size for f in sorted((run / "run").rglob("*")) if f.is_file() and f.stat().st_size > 1e6}}
    C.write_json(run / "infer.json", r)
    print(r)


if __name__ == "__main__":
    main()
