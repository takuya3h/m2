"""左右反転のときに左右の label を入れ替える変換（SPEC §7.1・§7.3）。4 つの実装の形で 1 つずつ。
4 つとも、標準の左右反転は bounding box の位置だけを変え、label を変えない。LR_SWAP は 0 始まりのクラスで、自分の左⇄自分の右、他者の左⇄他者の右。

    <仮想環境>/bin/python hdp_flip.py <dfine|rfdetr|reldetr|dino>     対照: 実画像 1 枚を、入れ替えあり・なしで反転する"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402

LR_SWAP = (1, 0, 3, 2)
SRC = C.P / "src"


def swapped(labels):
    import torch

    return torch.tensor(LR_SWAP, device=labels.device)[labels]


def rfdetr_flip():
    import torch
    from rfdetr.datasets._torchvision import RandomHorizontalFlip

    class RandomHorizontalFlipSwapLR(RandomHorizontalFlip):
        swap = True

        def __call__(self, image, target=None):
            if torch.rand(()) >= self.p:
                return image, target
            image, target = RandomHorizontalFlip(p=1.0)(image, target)
            if target is not None and self.swap:
                target["labels"] = swapped(target["labels"])
            return image, target

    return RandomHorizontalFlipSwapLR


def dfine_flip():
    global RandomHorizontalFlipSwapLR      # D-FINE の登録は、モジュールの属性として名前を引く
    import torch
    import torchvision.transforms.v2 as T
    from src.core import register

    @register()
    class RandomHorizontalFlipSwapLR(torch.nn.Module):
        def __init__(self, p=0.5, swap=True):
            super().__init__()
            self.p, self.swap = p, swap

        def forward(self, *inputs):
            sample = inputs if len(inputs) > 1 else inputs[0]
            if torch.rand(1) >= self.p:
                return sample
            img, target, *rest = T.RandomHorizontalFlip(p=1.0)(sample)
            if self.swap:
                target = {**target, "labels": swapped(target["labels"])}
            return (img, target, *rest)

    return RandomHorizontalFlipSwapLR


def reldetr_flip():
    import torch
    from transforms import v2 as T

    class RandomHorizontalFlipSwapLR(torch.nn.Module):
        def __init__(self, p=0.5, swap=True):
            super().__init__()
            self.p, self.swap = p, swap

        def forward(self, *inputs):
            sample = inputs if len(inputs) > 1 else inputs[0]
            if torch.rand(1) >= self.p:
                return sample
            img, boxes, labels = T.RandomHorizontalFlip(p=1.0)(sample)
            return img, boxes, swapped(labels) if self.swap else labels

    return RandomHorizontalFlipSwapLR


def dino_flip():
    import numpy as np
    from mmdet.datasets.transforms import RandomFlip
    from mmdet.registry import TRANSFORMS

    @TRANSFORMS.register_module()
    class RandomFlipSwapLR(RandomFlip):
        def __init__(self, swap=True, **kw):
            super().__init__(**kw)
            self.swap = swap

        def _flip(self, results):
            super()._flip(results)
            if self.swap:
                results["gt_bboxes_labels"] = np.asarray(LR_SWAP)[results["gt_bboxes_labels"]]

    return RandomFlipSwapLR


def sample(model, flip, swap):
    """その実装のデータの読み方で flip1.json の 1 枚を読み、(xyxy の一覧, label の一覧) を返す。flip=False は反転しない。"""
    f = C.P / "trial/data/flip1.json"
    if model == "rfdetr":
        from rfdetr.datasets.coco import CocoDetection

        t = rfdetr_flip()(p=1.0)
        t.swap = swap
        _, g = CocoDetection("/", f, transforms=t if flip else None)[0]
        return g["boxes"].tolist(), g["labels"].tolist()
    if model == "dfine":
        from src.data.dataset.coco_dataset import CocoDetection

        cls = globals().get("RandomHorizontalFlipSwapLR") or dfine_flip()
        t = cls(p=1.0, swap=swap)
        _, g = CocoDetection("/", str(f), transforms=(lambda *s: t(*s)) if flip else None)[0]
        return g["boxes"].tolist(), g["labels"].tolist()
    if model == "reldetr":
        from datasets.coco import CocoDetection
        from transforms import v2 as T

        _, g = CocoDetection("/", str(f), transforms=T.Compose([reldetr_flip()(p=1.0, swap=swap)]) if flip else None)[0]
        return g["boxes"].tolist(), g["labels"].tolist()
    from mmdet.datasets import CocoDataset
    from mmdet.registry import TRANSFORMS

    if "RandomFlipSwapLR" not in TRANSFORMS.module_dict:
        dino_flip()
    pipe = [dict(type="LoadImageFromFile"), dict(type="LoadAnnotations", with_bbox=True)] + ([dict(type="RandomFlipSwapLR", prob=1.0, swap=swap)] if flip else [])
    r = CocoDataset(ann_file=str(f), data_prefix=dict(img="/"), metainfo=dict(classes=("own_left", "own_right", "other_left", "other_right")), pipeline=pipe)[0]
    return r["gt_bboxes"].tensor.tolist(), [int(x) for x in r["gt_bboxes_labels"]]


def main():
    model = sys.argv[1]
    if model == "dfine":
        sys.path.insert(0, str(SRC / "D-FINE"))
    elif model == "reldetr":
        sys.path.insert(0, str(SRC / "Relation-DETR"))
    elif model == "dino":
        from mmdet.utils import register_all_modules

        register_all_modules()
    box0, lab0 = sample(model, False, True)
    mirror = [[C.W - b[2], b[1], C.W - b[0], b[3]] for b in box0]
    res = {"task_id": C.TASK, "model": model, "image": Path(C.load(C.P / "trial/data/flip1.json")["images"][0]["file_name"]).name, "labels_0based": lab0, "boxes_xyxy": box0}
    for key, swap in (("swap_on", True), ("swap_off", False)):
        b, lab = sample(model, True, swap)
        place = all(max(abs(x - y) for x, y in zip(p, q, strict=True)) <= 1.0 for p, q in zip(b, mirror, strict=True))
        want = [LR_SWAP[x] for x in lab0] if swap else lab0
        res[key] = {"labels": lab, "boxes_mirrored_within_1px": place, "labels_as_expected": lab == want}
    i = lab0.index(0)
    res["own_left_example"] = {"before": [lab0[i], box0[i]], "after_swap_on": [res["swap_on"]["labels"][i], mirror[i]], "after_swap_off": res["swap_off"]["labels"][i]}
    res["pass"] = all(res[k]["boxes_mirrored_within_1px"] and res[k]["labels_as_expected"] for k in ("swap_on", "swap_off")) and res["swap_on"]["labels"] != res["swap_off"]["labels"]
    C.write_json(C.REC / f"flip_{model}.json", res)
    print({k: res[k] for k in ("model", "image", "labels_0based", "swap_on", "swap_off", "pass")})


if __name__ == "__main__":
    main()
