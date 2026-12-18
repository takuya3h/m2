"""mmdet 3.3.0 の PhotoMetricDistortion と同じ計算（mmdet を持たない仮想環境で、今の手の塔と同じ augmentation を使うため）。
乱数の引き方の順も同じにしてある。`.venv` の本物との一致は `hmm_d2.py parity` で確かめる。"""
from __future__ import annotations

import sys
import types

import cv2
import numpy as np
from numpy import random


class PhotoMetricDistortion:
    def transform(self, results):
        img = results["img"].astype(np.float32)
        mode, bright, contrast, sat, hue, swap = (random.randint(2) for _ in range(6))
        delta, alpha, satv, huev, perm = random.uniform(-32, 32), random.uniform(0.5, 1.5), random.uniform(0.5, 1.5), random.uniform(-18, 18), random.permutation(3)
        if bright:
            img += delta
        if mode == 1 and contrast:
            img *= alpha
        img = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        if sat:
            img[..., 1] *= satv
            if satv > 1:
                img[..., 1] = img[..., 1].clip(0, 1)
        if hue:
            img[..., 0] += huev
            img[..., 0][img[..., 0] > 360] -= 360
            img[..., 0][img[..., 0] < 0] += 360
        img = cv2.cvtColor(img, cv2.COLOR_HSV2BGR)
        if mode == 0 and contrast:
            img *= alpha
        if swap:
            img = img[..., perm]
        results["img"] = img
        return results


def install():
    """mmdet が無い環境で `from mmdet.datasets.transforms import PhotoMetricDistortion` をこの実装に向ける。"""
    for n in ("mmdet", "mmdet.datasets", "mmdet.datasets.transforms"):
        sys.modules.setdefault(n, types.ModuleType(n))
    sys.modules["mmdet.datasets.transforms"].PhotoMetricDistortion = PhotoMetricDistortion
