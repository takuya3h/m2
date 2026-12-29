"""mask の読み方。grasppilot.pd_grasp.PredView の派生で、読み方（270×480 の uint8 を画像の大きさへ双線形で戻して丸める）は変えない。

足したもの（view の json のキー。どれも無ければ元と同じ）:
    permute        枚の並べ替え（左右を入れ替える検査）
    sparse         クラス別の mask（C）。{"maps": (K, 270, 480) の npy, "rows": {フレーム: [[枚, 行], ...]}, "channels": 32, "hand": {"30": 3, "31": 4}}
                   在る枚だけを同じ読み方で戻し、無い枚は 0。hand は maps（前の契約の 5 枚の並び）から取る枚
    zero_channels  すべて 0 の mask をこの枚数で返す（検査）
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch
from grasppilot import pd_grasp


def restore(m, shape):
    """PredView.get と同じ戻し方。m: (C, 270, 480) の uint8。"""
    m = torch.from_numpy(np.ascontiguousarray(m)).float()[None]
    m = torch.nn.functional.interpolate(m, size=tuple(shape), mode="bilinear", align_corners=False)[0]
    return m.round().clamp(0, 255).to(torch.uint8).numpy()


class View(pd_grasp.PredView):
    def __init__(self, path):
        d = json.loads(Path(path).read_text())
        self.zero_channels = d.get("zero_channels")
        self.path, self.maps_path = str(path), d.get("maps")
        self.row = {f: i for i, f in enumerate(d.get("frame_ids", []))}
        self.mapping, self.permute, self.sparse = d.get("mapping"), d.get("permute"), d.get("sparse")
        self._maps = self._cls = None

    def get(self, stem, shape):
        if self.zero_channels:
            return np.zeros((self.zero_channels, *shape), np.uint8)
        if self.sparse is None:
            m = super().get(stem, shape)
            return m if self.permute is None else np.ascontiguousarray(m[self.permute])
        assert self.mapping is None and self.permute is None
        if self._cls is None:
            self._cls, self._maps = np.load(self.sparse["maps"], mmap_mode="r"), np.load(self.maps_path, mmap_mode="r")
        out = np.zeros((self.sparse["channels"], *shape), np.uint8)
        src = [(int(c), self._maps[self.row[stem], k]) for c, k in self.sparse["hand"].items()] + [(c, self._cls[r]) for c, r in self.sparse["rows"][stem]]
        src = [(c, m) for c, m in src if m.any()]
        if src:
            out[[c for c, _ in src]] = restore(np.stack([m for _, m in src]), shape)
        return out


def install():
    pd_grasp.PredView = View
