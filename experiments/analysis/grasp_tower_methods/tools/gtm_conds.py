"""把持塔の条件の表（SPEC 5.1・5.2 節）。base（G-0）の設定と、条件ごとに変える 1 点。標準ライブラリだけに依存する。"""
from __future__ import annotations

BASE = {
    "hand": "channel",        # 手の情報の渡し方: channel（入力の channel）・none・conv1s（G-4）・mul（G-5）・query（G-6）
    "hand_src": "pred",       # 渡す手の情報: pred（4 章の信号）・gt（正解の mask）
    "extra": True,            # extra のうち train の動画のフレームを足すか
    "handattn": False,        # G-7
    "handtoken": False,       # G-8
    "bndquery": False,        # G-9
    "coco": False,            # G-12
    "res": "base",            # base（短辺 800・長辺 1333、LSJ 1024）・zoom（G-10）・full（G-11。1080×1920、LSJ 1472）
}
CONDS = {
    "G0": {}, "G1": {"hand": "none"}, "G2": {"hand_src": "gt"}, "G3": {"extra": False}, "G4": {"hand": "conv1s"}, "G5": {"hand": "mul"}, "G6": {"hand": "query"},
    "G7": {"handattn": True}, "G8": {"handtoken": True}, "G9": {"bndquery": True}, "G10": {"res": "zoom"}, "G11": {"res": "full"}, "G12": {"coco": True},
}


def resolve(name, extra_conds=None):
    """条件の名前から、すべての項目を埋めた設定を返す。"""
    over = {**CONDS, **(extra_conds or {})}[name]
    bad = set(over) - set(BASE)
    assert not bad, bad
    return {**BASE, **over}


def diff(a, b):
    return {k: [a.get(k), b.get(k)] for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)}
