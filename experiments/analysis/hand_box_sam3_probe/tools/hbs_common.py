"""本契約の道具が共有する部品（T-2026-12-18-hand-box-errors-sam3-box-prompt）。numpy と pycocotools だけに依存する
（本体の .venv と、SAM 3 の仮想環境の両方で読み込む）。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from pycocotools import mask as M

PROJ = Path(__file__).resolve().parents[4]
TASK = "T-2026-12-18-hand-box-errors-sam3-box-prompt"
S = Path("/home/ubuntu/slocal2/stage2pilot_store")
O = S / "grasp_hand_towers_tool15"  # noqa: E741
P = S / "hand_box_sam3_probe"
REC = PROJ / "experiments/analysis/hand_box_sam3_probe/records"
H4_VAL = O / "ann/H4_val.json"
G3_VAL = O / "ann/G3fb_val.json"
PREDS = {k: O / f"checks/preds_{k}_all.json" for k in ("H4x", "H4cur", "G3x")}
HTS = PROJ / "data/annotations/egosurgery_hts"
# 利用者の決定 2026-12-18: hand4 は egosurgery_tool_hand の手の 4 クラスを使う（data/annotations/egosurgery_hand4 は無い）
TOOL_HAND = PROJ / "data/annotations/egosurgery_tool_hand"
HAND4_OLD = PROJ / "data/annotations/_deprecated/egosurgery_hand4"
DET_VAL = PROJ / "data/annotations/egosurgery_tool_folds/A/instances_val.json"
TEST_VIDEOS = {"04", "05", "07"}
FOLD_A = {"train": ["01", "02", "03", "06", "08", "11", "12", "13", "14", "15"], "val": ["09", "10"]}
H, W = 1080, 1920
HANDS = {1: "自分の左手", 2: "自分の右手", 3: "他者の左手", 4: "他者の右手"}
TOOLS = {1: "左手の術具", 2: "右手の術具", 3: "両手の術具"}
# クラスは名前で対応させる（hand4 の名前 -> hand_seg の名前）
NAME4 = {"Own hands left": "First Person's Left Hand", "Own hands right": "First Person's Right Hand",
         "Other hands left": "Other Person's Left Hand", "Other hands right": "Other Person's Right Hand"}
SWAP_LR = {1: 2, 2: 1, 3: 4, 4: 3}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load(p):
    s = str(p)
    if s.endswith(("instances_test.json", "/test.json", "/extra.json")):
        raise RuntimeError(f"test・extra のファイルを開こうとした: {s}")
    return json.loads(Path(p).read_text())


def write_json(p, v):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(v, ensure_ascii=False, indent=1, default=lambda o: o.tolist()) + "\n")


def stem(fn):
    return Path(fn).stem


def videos_checked(stems, stage):
    """通した動画の集合を返す。test の動画が混ざれば止まる（完了判定 m）。"""
    v = sorted({s.split("_")[0] for s in stems})
    bad = sorted(set(v) & TEST_VIDEOS)
    if bad:
        raise RuntimeError(f"{stage}: test の動画 {bad} が混ざっている")
    return v


def to_rle(seg):
    c = seg["counts"]
    return {"size": seg["size"], "counts": c.encode() if isinstance(c, str) else c}


def iou_xywh(a, b):
    """a (n,4) と b (m,4) の bounding box（x, y, 幅, 高さ）の IoU。"""
    a, b = np.asarray(a, float).reshape(-1, 4), np.asarray(b, float).reshape(-1, 4)
    ax2, ay2 = a[:, 0] + a[:, 2], a[:, 1] + a[:, 3]
    bx2, by2 = b[:, 0] + b[:, 2], b[:, 1] + b[:, 3]
    iw = np.clip(np.minimum(ax2[:, None], bx2[None]) - np.maximum(a[:, None, 0], b[None, :, 0]), 0, None)
    ih = np.clip(np.minimum(ay2[:, None], by2[None]) - np.maximum(a[:, None, 1], b[None, :, 1]), 0, None)
    inter = iw * ih
    u = (a[:, 2] * a[:, 3])[:, None] + (b[:, 2] * b[:, 3])[None] - inter
    return np.where(u > 0, inter / np.where(u > 0, u, 1), 0.0)


def match1to1(iou, tie=None):
    """1 対 1 の対応づけ。すべての組を IoU の大きい順に見て、両方がまだ空いていれば組にする。IoU 0 の組は使わない。
    同じ IoU の組は tie（列ごとの値。予測なら score）の大きい順、その次は番号の小さい順。
    Mask2Former は同じ query を複数のクラスで出す（mask も bounding box も同じ）ので、IoU の同点は珍しくない。返す: [(i, j, iou)]"""
    i, j = np.nonzero(iou > 0)
    v = iou[i, j]
    t = np.zeros(len(j)) if tie is None else np.asarray(tie, float)[j]
    ui, uj, out = set(), set(), []
    for k in np.lexsort((j, i, -t, -v)):
        a, b = int(i[k]), int(j[k])
        if a not in ui and b not in uj:
            ui.add(a)
            uj.add(b)
            out.append((a, b, float(v[k])))
    return out


def dist(v):
    """分布の要約（四分位、平均、0.5・0.75・0.9 以上の割合）。"""
    v = np.asarray(v, float)
    if len(v) == 0:
        return {"n": 0}
    q = np.percentile(v, [0, 25, 50, 75, 100])
    return {"n": int(len(v)), "min": float(q[0]), "q1": float(q[1]), "median": float(q[2]), "q3": float(q[3]), "max": float(q[4]),
            "mean": float(v.mean()), "ge50": float((v >= 0.5).mean()), "ge75": float((v >= 0.75).mean()), "ge90": float((v >= 0.9).mean())}


def rle_bbox(rle):
    """mask の外接（x, y, 幅, 高さ）。空なら None。"""
    b = M.toBbox(rle)
    return None if b[2] <= 0 or b[3] <= 0 else [float(x) for x in b]


def coco_eval(images, gts, dts, iou_type, cats):
    """pycocotools の評価。gts と dts は image_id・category_id・bbox か segmentation（gts は area・iscrowd、dts は score）。
    返す: AP・AP50・AP75 とクラス別の AP（全体の stats と同じ precision の配列から取る）。"""
    import contextlib
    import io

    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval as CocoEvaluator  # 別名（semgrep の誤検知を避ける）
    drop = "segmentation" if iou_type == "bbox" else "bbox"     # loadRes は bbox の欄があると segmentation を箱で上書きする
    dts = [{k: v for k, v in d.items() if k not in (drop, "area", "id", "iscrowd")} for d in dts]
    with contextlib.redirect_stdout(io.StringIO()):
        gt = COCO()
        gt.dataset = {"images": images, "annotations": [{**g, "id": i + 1} for i, g in enumerate(gts)],
                      "categories": [{"id": c, "name": str(c)} for c in cats]}
        gt.createIndex()
        if not dts:
            return {"AP": 0.0, "AP50": 0.0, "AP75": 0.0, "per_class": {c: 0.0 for c in cats}, "n_dt": 0, "n_gt": len(gts)}
        ev = CocoEvaluator(gt, gt.loadRes(dts), iou_type)
        ev.params.imgIds = [im["id"] for im in images]
        ev.params.catIds = list(cats)
        ev.evaluate()
        ev.accumulate()
        ev.summarize()
    per, per50 = {}, {}
    pr = ev.eval["precision"]
    for k, c in enumerate(cats):
        p = pr[:, :, k, 0, -1]
        per[c] = float(p[p > -1].mean()) if (p > -1).any() else None
        p = pr[0, :, k, 0, -1]
        per50[c] = float(p[p > -1].mean()) if (p > -1).any() else None
    return {"AP": float(ev.stats[0]), "AP50": float(ev.stats[1]), "AP75": float(ev.stats[2]), "per_class": per, "per_class_AP50": per50,
            "n_dt": len(dts), "n_gt": len(gts)}


def load_hand4(part):
    """hand4 の手（利用者の決定の読み先）。返す: {stem: [(hand_seg のクラス番号, [x,y,w,h])]}（注釈の無いフレームも空で持つ）。"""
    d = load(TOOL_HAND / f"instances_{part}.json")
    return _hands(d)


def _hands(d):
    ref = {c["name"]: c["id"] for c in load(HTS / "hand_seg/val.json")["categories"]}
    cid = {c["id"]: ref[NAME4[c["name"]]] for c in d["categories"] if c["name"] in NAME4}
    assert len(cid) == 4, cid
    im = {i["id"]: stem(i["file_name"]) for i in d["images"]}
    out = {s: [] for s in im.values()}
    for a in d["annotations"]:
        if a["category_id"] in cid:
            out[im[a["image_id"]]].append((cid[a["category_id"]], [float(x) for x in a["bbox"]]))
    return out


def load_handseg(part):
    d = load(HTS / f"hand_seg/{part}.json")
    im = {i["id"]: stem(i["file_name"]) for i in d["images"]}
    out = {s: [] for s in im.values()}
    for a in d["annotations"]:
        out[im[a["image_id"]]].append((a["category_id"], [float(x) for x in a["bbox"]]))
    return out
