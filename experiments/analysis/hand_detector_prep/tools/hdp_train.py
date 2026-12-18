"""調査 4 の短い試走（SPEC §7.2）。公式の学習の入り口を、測定の hook を付けて 1 epoch（反復 200 回）走らせる。学習の成果は使わない。

    <仮想環境>/bin/python hdp_train.py <dfine|rfdetr|reldetr|dino> --batch N [--zero] [--amp fp16|bf16] [--variant swinl]
出力は $P/trial/<モデル>/ だけ。--zero は反復 0 回の対照（学習 mode の最初の forward の手前で、GPU メモリを記録して終わる）。
反復の時間は、optimizer の step の終わりの間隔。毎回の同期はしない（51 回目と最後の step だけ同期し、その間の平均も出す）。"""
from __future__ import annotations

import argparse
import atexit
import multiprocessing
import os
import runpy
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402
import hdp_flip as F  # noqa: E402
import torch  # noqa: E402

DATA, SRC, W8 = C.P / "trial/data", C.P / "src", C.P / "weights"
CLASSES = ("own_left", "own_right", "other_left", "other_right")
SYNC_AT = 50


class Meter:
    """反復ごとの時刻・GPU メモリ・loss を集め、終わりに JSON へ書く。"""

    def __init__(self, path, meta, zero):
        self.path, self.meta, self.zero = path, meta, zero
        self.t, self.used, self.loss, self.sync, self.shapes, self.done = [], [], [], {}, {}, False
        from torch.nn.modules.module import register_module_forward_pre_hook
        from torch.optim.optimizer import register_optimizer_step_post_hook

        register_optimizer_step_post_hook(self.on_step)
        back = torch.Tensor.backward

        def backward(x, *a, **k):
            self.loss.append(x.detach().float().clone())
            return back(x, *a, **k)

        torch.Tensor.backward = backward
        self.peak, reset = [0, 0], torch.cuda.reset_peak_memory_stats      # mmengine は記録のたびに最大値を戻すので、戻す前の値を残す

        def reset_keep(*a, **k):
            self.keep_peak()
            return reset(*a, **k)

        torch.cuda.reset_peak_memory_stats = reset_keep
        self.handle = register_module_forward_pre_hook(self.on_forward)
        atexit.register(self.write)

    def keep_peak(self):
        self.peak = [max(self.peak[0], torch.cuda.max_memory_allocated()), max(self.peak[1], torch.cuda.max_memory_reserved())]

    def on_forward(self, m, args):
        x = next((a for a in args if isinstance(a, torch.Tensor) and a.is_cuda), None)
        if x is None or not m.training or not torch.is_grad_enabled():
            return
        if self.zero:
            self.write()
            sys.stdout.flush()
            for c in multiprocessing.active_children():      # 残すと DataLoader の子が GPU メモリを掴んだままになる
                c.kill()
            os._exit(0)
        if x.dim() == 4 and x.shape[1] == 3:      # backbone に入る画像の大きさ
            k = "x".join(map(str, x.shape))
            self.shapes[k] = self.shapes.get(k, 0) + 1

    def on_step(self, opt, args, kwargs):
        if len(self.t) in (SYNC_AT, self.meta["iters"] - 1):
            torch.cuda.synchronize()
            self.sync[len(self.t)] = time.perf_counter()
        self.t.append(time.perf_counter())
        free, total = torch.cuda.mem_get_info()
        self.used.append(total - free)

    def write(self):
        if self.done:
            return
        self.done = True
        self.keep_peak()
        d = sorted(b - a for a, b in zip(self.t[SYNC_AT:-1], self.t[SYNC_AT + 1:], strict=True))
        loss = [float(x) for x in self.loss]
        free, total = torch.cuda.mem_get_info()
        r = {**self.meta, "zero_iterations": self.zero, "optimizer_steps": len(self.t), "backward_calls": len(loss), "loss_all_finite": bool(loss) and all(x == x and abs(x) != float("inf") for x in loss),
             "loss_first_last": [loss[0], loss[-1]] if loss else None, "max_memory_allocated_bytes": self.peak[0], "max_memory_reserved_bytes": self.peak[1],
             "device_used_bytes_max": max([*self.used, total - free]), "input_shapes": dict(sorted(self.shapes.items(), key=lambda kv: -kv[1])[:40])}
        if d:
            r.update({"iter_seconds_median": d[len(d) // 2], "iter_seconds_p90": d[int(len(d) * 0.9)], "iter_seconds_max": d[-1], "iter_seconds_counted": len(d)})
        if len(self.sync) == 2:
            (i, a), (j, b) = sorted(self.sync.items())
            r["iter_seconds_mean_between_syncs"] = (b - a) / (j - i)
        C.write_json(self.path, r)


def script(path, *argv):
    sys.argv = [str(path), *map(str, argv)]
    sys.path.insert(0, str(Path(path).parent))
    runpy.run_path(str(path), run_name="__main__")


def dfine(out, a):
    root = SRC / "D-FINE"
    sys.path.insert(0, str(root))
    F.dfine_flip()
    cfg = f"""__include__: ['{root}/configs/dfine/custom/dfine_hgnetv2_x_custom.yml']
num_classes: 4
output_dir: {out}/run
epochs: 1
train_dataloader:
  total_batch_size: {a.batch}
  dataset:
    img_folder: /
    ann_file: {DATA}/train_b{a.batch}.json
    transforms:
      ops:
        - {{type: RandomPhotometricDistort, p: 0.5}}
        - {{type: RandomZoomOut, fill: 0}}
        - {{type: RandomIoUCrop, p: 0.8}}
        - {{type: SanitizeBoundingBoxes, min_size: 1}}
        - {{type: RandomHorizontalFlipSwapLR}}
        - {{type: Resize, size: [640, 640]}}
        - {{type: SanitizeBoundingBoxes, min_size: 1}}
        - {{type: ConvertPILImage, dtype: 'float32', scale: True}}
        - {{type: ConvertBoxes, fmt: 'cxcywh', normalize: True}}
val_dataloader:
  total_batch_size: 8
  dataset:
    img_folder: /
    ann_file: {DATA}/val_small.json
"""
    (out / "config.yml").write_text(cfg)
    script(root / "train.py", "-c", out / "config.yml", "-t", W8 / "dfine_x_coco.pth", "--seed", 0, *(["--use-amp"] if a.amp else []))


def rfdetr(out, a):
    import rfdetr.datasets.coco as rc
    from rfdetr import RFDETRLarge

    rc.RandomHorizontalFlip = F.rfdetr_flip()
    m = RFDETRLarge(pretrain_weights=str(W8 / "rf-detr-large-2026.pth"), num_classes=4)
    m.train(dataset_dir=str(DATA / f"rfdetr_b{a.batch}"), output_dir=str(out / "run"), epochs=1, batch_size=a.batch, grad_accum_steps=1, num_workers=4, seed=0, tensorboard=False,
            augmentation_backend="torchvision", device="cuda")


# 設定の名前: (モデルの設定, 重み, presets の縮める大きさの名前, 長辺の上限, 切り取りの前の短辺, 切り取りの大きさ)
RELDETR = {"focal1200": ("focalnet_large_lrf_fl4_1200_2000", "focalnet_large_lrf_fl4_1200_2000_o365_4e-coco_2x", "scales_1200", 2000, [600, 750, 900], (576, 900)),
           "swinl": ("swin_l_800_1333", "swin_l_800_1333_coco_2x", "scales", 1333, [400, 500, 600], (384, 600)),
           "focal800": ("focalnet_large_lrf_fl4_800_1333", "focalnet_large_lrf_fl4_800_1333_o365_4e", "scales", 1333, [400, 500, 600], (384, 600))}


def reldetr(out, a):
    root = SRC / "Relation-DETR"
    mc, wt, scales, longest, pre, crop = RELDETR[a.variant]
    sys.path.insert(0, str(root))
    src = (root / f"configs/relation_detr/relation_detr_{mc}.py").read_text()
    if src.count("num_classes = 91") != 1:
        raise RuntimeError("num_classes の行が 1 つでない")
    (out / "model_config.py").write_text(src.replace("num_classes = 91", "num_classes = 4"))
    t = (root / "configs/train_config.py").read_text()
    t = t[t.index("learning_rate = 1e-4"):]
    (out / "train_config.py").write_text(f'''import sys
import torch
from torch import optim
sys.path.insert(0, "{Path(__file__).resolve().parent}")
import hdp_flip
from datasets.coco import CocoDetection
from optimizer import param_dict
from transforms import v2 as T
from transforms.crop import RandomSizeCrop
from transforms.presets import labels_getter, {scales}
num_epochs, batch_size, num_workers, pin_memory, print_freq, starting_epoch, max_norm = 1, {a.batch}, 4, True, 50, 0, 0.1
output_dir = "{out}/run"
find_unused_parameters = False
# presets.detr と同じ組み立て（focal1200 だけは、縮める大きさを presets.strong_album_1200_2000 のものにした）。反転は左右の label を入れ替える
aug = T.Compose([
    hdp_flip.reldetr_flip()(p=0.5),
    T.RandomChoice([
        T.RandomShortestSize(min_size={scales}, max_size={longest}, antialias=True),
        T.Compose([T.RandomShortestSize({pre}, antialias=True), RandomSizeCrop{crop}, T.RandomShortestSize(min_size={scales}, max_size={longest}, antialias=True)]),
    ]),
    T.PILToTensor(), T.ConvertImageDtype(torch.float), T.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
    T.SanitizeBoundingBox(labels_getter=labels_getter),
])
train_dataset = CocoDetection(img_folder="/", ann_file="{DATA}/train_b{a.batch}.json", transforms=aug, train=True)
test_dataset = CocoDetection(img_folder="/", ann_file="{DATA}/val_small.json", transforms=None)
model_path = "{out}/model_config.py"
resume_from_checkpoint = "{W8}/relation_detr_{wt}.pth"
''' + t)
    script(root / "main.py", "--config-file", out / "train_config.py", "--seed", 0, *(["--mixed-precision", a.amp] if a.amp else []))


def dino(out, a):
    import mmdet

    root = Path(mmdet.__file__).parent / ".mim"
    (out / "config.py").write_text(f'''_base_ = "{root}/configs/dino/dino-5scale_swin-l_8xb2-12e_coco.py"
custom_imports = dict(imports=["hdp_register_dino"], allow_failed_imports=False)
classes = {CLASSES!r}
model = dict(backbone=dict(init_cfg=None), bbox_head=dict(num_classes=4))
load_from = "{W8}/dino-5scale_swin-l_8xb2-12e_coco_20230228_072924-a654145f.pth"
sc = [(480, 1333), (512, 1333), (544, 1333), (576, 1333), (608, 1333), (640, 1333), (672, 1333), (704, 1333), (736, 1333), (768, 1333), (800, 1333)]
# もとの設定の train_pipeline のうち、RandomFlip だけを左右の label を入れ替えるものに換えた
train_pipeline = [
    dict(type="LoadImageFromFile"), dict(type="LoadAnnotations", with_bbox=True), dict(type="RandomFlipSwapLR", prob=0.5),
    dict(type="RandomChoice", transforms=[
        [dict(type="RandomChoiceResize", scales=sc, keep_ratio=True)],
        [dict(type="RandomChoiceResize", scales=[(400, 4200), (500, 4200), (600, 4200)], keep_ratio=True), dict(type="RandomCrop", crop_type="absolute_range", crop_size=(384, 600), allow_negative_crop=True),
         dict(type="RandomChoiceResize", scales=sc, keep_ratio=True)]]),
    dict(type="PackDetInputs")]
train_dataloader = dict(batch_size={a.batch}, num_workers=4, dataset=dict(data_root="", metainfo=dict(classes=classes), ann_file="{DATA}/train_b{a.batch}.json", data_prefix=dict(img="/"), pipeline=train_pipeline))
val_dataloader = dict(dataset=dict(data_root="", metainfo=dict(classes=classes), ann_file="{DATA}/val_small.json", data_prefix=dict(img="/")))
test_dataloader = val_dataloader
val_evaluator = dict(ann_file="{DATA}/val_small.json")
test_evaluator = val_evaluator
train_cfg = dict(max_epochs=1)
randomness = dict(seed=0)
''')
    script(root / "tools/train.py", out / "config.py", "--work-dir", out / "run", *(["--amp"] if a.amp else []))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model", choices=["dfine", "rfdetr", "reldetr", "dino"])
    ap.add_argument("--batch", type=int, required=True)
    ap.add_argument("--zero", action="store_true")
    ap.add_argument("--amp", default=None)
    ap.add_argument("--variant", choices=list(RELDETR), default="focal1200", help="Relation-DETR の構成")
    a = ap.parse_args()
    d = C.load(DATA / f"train_b{a.batch}.json")
    vids = C.videos_checked([C.stem(i["file_name"]) for i in d["images"]], "train")
    out = C.P / "trial" / a.model / ((f"{a.variant}_" if a.model == "reldetr" else "") + f"b{a.batch}" + (f"_{a.amp}" if a.amp else "") + ("_zero" if a.zero else ""))
    if out.exists():
        raise SystemExit(f"出力先が在る: {out}")
    out.mkdir(parents=True)
    os.chdir(out)
    free, total = torch.cuda.mem_get_info()
    meta = {"task_id": C.TASK, "model": a.model, "batch": a.batch, "variant": a.variant if a.model == "reldetr" else None, "amp_arg": a.amp, "iters": len(d["images"]) // a.batch, "train_videos": vids, "torch": torch.__version__, "gpu": torch.cuda.get_device_name(0), "device_used_bytes_before": total - free}
    Meter(out / "meter.json", meta, a.zero)
    globals()[a.model](out, a)


if __name__ == "__main__":
    main()
