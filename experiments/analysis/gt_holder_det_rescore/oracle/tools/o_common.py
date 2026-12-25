"""追加の測定（ADDENDUM.md）の共通部分。本体の .venv。

元の測定の道具（../../tools の ghd_common.py・measure.py）を読み込んで使い、読んだファイルの記録だけを oracle/reads.jsonl へ向ける。
把持の予測は、元の測定の把持の正解（load_held）と同じ形の並び（stem・side・maskbox）にして、同じ対応づけ（SPEC 2.2 節）に通す。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import ghd_common as G  # noqa: E402
import measure as M  # noqa: E402

ORACLE = HERE.parent
STORE = Path("/home/ubuntu/slocal2/stage2pilot_store/gt_holder_det_rescore")
G.READS = G.OLD.READS = ORACLE / "reads.jsonl"
S = G.STORE
F18 = S / "T-2026-10-18-stage2-pilot-folda/signals"
SHUF = S / "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle"
G3X = S / "grasp_hand_towers_tool15"
GTM = S / "grasp_tower_methods"
SCORE_MIN = 0.5                 # 把持の予測はこの値以上だけを使う（ADDENDUM 2 章 A-1）
K, NT = 10, 15
HN = M.HN                       # なし・左・右・両手（NONE, LEFT, RIGHT, BOTH = 0..3）
W, H = 1920, 1080


def log_read(path, purpose):
    """npz などの大きな材料は、hash だけを記録して np.load で読む（read_bytes と同じ記録、test ガード）。"""
    G.read_bytes(path, purpose)
    return path


def held_from_npz(path, purpose, keep_both=True):
    """塔の推論の保存（labels 0 左・1 右・2 両手、boxes = mask を囲む長方形の xyxy を画像の大きさで割ったもの）から、score 0.5 以上を並びにする。"""
    with np.load(log_read(path, purpose)) as z:
        ids, lab, sc, bx = [str(f) for f in z["frame_ids"]], z["labels"], z["scores"], z["boxes"].astype(np.float64)
    return ids, held_rows(ids, lab, sc, bx, keep_both)


def held_rows(ids, lab, sc, bx, keep_both=True):
    out = []
    for i, k in zip(*np.nonzero((sc >= SCORE_MIN) & (lab >= 0))):
        x0, y0, x1, y1 = bx[i, k] * [W, H, W, H]
        if x1 <= x0 or (lab[i, k] == 2 and not keep_both):       # 空の mask は対応づかない
            continue
        out.append({"stem": ids[i], "video": G.video_of(ids[i]), "side": G.SIDES[int(lab[i, k])], "maskbox": [x0, y0, x1 - x0, y1 - y0], "score": float(sc[i, k])})
    assert not {h["video"] for h in out} & set(G.TEST_V)
    return out


def top10_groups(T, k=K):
    """画像ごとに、score の順の上位 k 個の bounding box（組）の番号。同じ score は予測の並びの順（再判定 1 の対象と同じ規則）。"""
    P = T.P
    o = np.lexsort((np.arange(len(P["score"])), -P["score"], P["image_id"]))
    out = {}
    for img in np.unique(P["image_id"]):
        out[int(img)] = []
    done = set()
    for i in o:
        g = int(T.inv[i])
        lst = out[int(P["image_id"][i])]
        if len(lst) < k and g not in done:
            done.add(g)
            lst.append(g)
    return out
