"""T-2026-12-25-gt-holder-det-rescore の共通部分。本体の .venv。GPU・学習・推論を使わない。

- 読むファイルは read_bytes / read_json を通し、経路・sha256・大きさ・目的を reads.jsonl に足す。test の予測と注釈は開く前に止める
- 前の契約の道具（dtower_class_error_breakdown/tools の common.py と c_decomp.py）は、読み込んで使う。その記録先（READS）は
  本契約の reads.jsonl へ向け、.pyc を書かない（過去の契約の出力と道具を変えないため）
- 採点は記録の値と同じ COCOeval（area all、maxDets 100、IoU 0.5〜0.95）。画像の束ごとに evaluate を並列に走らせ、
  集めた evalImgs を COCOeval.accumulate に 1 回通す（old_evaluate = 前の契約の evaluate と値が同じことを a_start.py で確かめる）
"""
from __future__ import annotations

import collections
import contextlib
import copy
import gzip
import importlib.util
import io
import json
import multiprocessing as mp
import re
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
TASK = "T-2026-12-25-gt-holder-det-rescore"
ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "experiments/analysis/gt_holder_det_rescore"
STORE = Path("/home/ubuntu/slocal2/stage2pilot_store")
READS = OUT / "reads.jsonl"
OLD_TOOLS = ROOT / "experiments/analysis/dtower_class_error_breakdown/tools"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


OLD = _load("common", OLD_TOOLS / "common.py")          # c_decomp.py は `import common` で同じ実体を使う
OLD.READS = READS
DEC = _load("c_decomp_old", OLD_TOOLS / "c_decomp.py")
assert DEC.C is OLD
CocoEvalAlias = OLD.CocoEvalAlias

ANN = ROOT / "data/annotations/egosurgery_tool"
STEP0 = ROOT / "experiments/analysis/step0_recipe"
GRASP = STORE / "grasp_hand_towers_tool15/ann"
CF = STORE / "T-2026-10-18-stage2-pilot-folda/signals"
SUMMARY = ROOT / "experiments/analysis/grasp_hand_towers_tool15/records/G3f_summary.json"
A_MATERIALS = ROOT / "experiments/analysis/reclass1_offline_ptower_folda/a_materials.json"
TOWERS = {"D-now": STORE / "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/identity/plain_val_preds.json.gz",
          "D-42": STEP0 / "pred_val_seed42.json", "D-123": STEP0 / "pred_val_seed123.json", "D-456": STEP0 / "pred_val_seed456.json"}
AP_RECORD = {"D-now": 0.7273450, "D-42": 0.7303, "D-123": 0.7292, "D-456": 0.7217}
HALVES = {"H1": {"learn": ["01", "06", "11", "12", "15"], "eval": ["02", "03", "08", "13", "14"]},
          "H2": {"learn": ["02", "03", "08", "13", "14"], "eval": ["01", "06", "11", "12", "15"]}}
CF_PRED = {h: CF / f"cf_det_from_{h}/pred_train_top300.json" for h in HALVES}
CF_RECORD = {"H1": 0.3562, "H2": 0.4534, "H1+H2": 0.4002}     # stage2_pilot_folda/REPORT.md の 45 行
TRAIN_V = ["01", "02", "03", "06", "08", "11", "12", "13", "14", "15"]
VAL_V = ["09", "10"]
TEST_V = ["04", "05", "07"]
SIDES = ["左", "右", "両手"]
NONE, LEFT, RIGHT, BOTH = 0, 1, 2, 3
SIDE_ID = {"左": LEFT, "右": RIGHT, "両手": BOTH}
IOU_MIN = 0.5
FOCUS = ["Forceps", "Hook", "Scissors", "Tweezers"]
TEST_NAME = re.compile(r"(^|[_./-])test([_./-]|$)", re.I)


def is_test_path(path) -> bool:
    """名前に test を含む予測・注釈か（ファイル名と親フォルダの名前で見る）。"""
    p = Path(path)
    return bool(TEST_NAME.search(p.name) or p.parent.name == "test")


def read_bytes(path, purpose, kind="material"):
    if is_test_path(path):
        raise RuntimeError(f"test のファイルは開かない: {path}")
    return OLD.read_bytes(path, purpose, kind)


def read_json(path, purpose, kind="material"):
    data = read_bytes(path, purpose, kind)
    return json.loads(gzip.decompress(data) if str(path).endswith(".gz") else data)


sha256, write_json, video_of, coco_from, iou, by_image = OLD.sha256, OLD.write_json, OLD.video_of, OLD.coco_from, OLD.iou, OLD.by_image


# ------------------------------------------------------------ 材料
def load_ann(part, videos=None):
    d = read_json(ANN / f"instances_{part}.json", f"術具の注釈（{part}）")
    if videos is not None:
        ims = [i for i in d["images"] if video_of(i["file_name"]) in videos]
        ids = {i["id"] for i in ims}
        d = {**d, "images": ims, "annotations": [a for a in d["annotations"] if a["image_id"] in ids]}
    vids = {video_of(i["file_name"]) for i in d["images"]}
    assert not vids & set(TEST_V), vids
    return d


def class_names(ann):
    cats = sorted(ann["categories"], key=lambda c: c["id"])
    assert [c["id"] for c in cats] == list(range(15))
    return [c["name"] for c in cats]


def load_pred(path, purpose):
    P = OLD.arrays(read_json(path, purpose))
    assert np.isfinite(P["score"]).all() and np.isfinite(P["bbox"]).all()
    return P


def load_held(part):
    """把持の正解。G3f の注釈に、G3f_records の種類を結ぶ。返り値は mask ごとの辞書の並び。"""
    from pycocotools import mask as M
    g = read_json(GRASP / f"G3f_{part}.json", f"把持の正解（{part}）")
    rec = {(r["part"], r["ann_id"]): r for r in read_json(GRASP / "G3f_records.json", "把持の正解の mask ごとの種類")["records"]}
    im = {i["id"]: i for i in g["images"]}
    out = []
    for a in g["annotations"]:
        r = rec[(part, a["source_ann_id"])]
        i = im[a["image_id"]]
        assert r["stem"] == i["stem"] and r["keep"] and r["category_id"] == a["source_category_id"]
        s = a["segmentation"]
        c = s["counts"].encode() if isinstance(s["counts"], str) else s["counts"]
        out.append({"stem": i["stem"], "video": i["video"], "side": r["side"], "cls": r["cls"], "bbox": [float(v) for v in a["bbox"]],
                    "maskbox": [float(v) for v in M.toBbox({"size": s["size"], "counts": c})], "id": a["id"],
                    "size": (i["width"], i["height"])})
    assert not {h["video"] for h in out} & set(TEST_V)
    return out


# ------------------------------------------------------------ 数え表と倍率
def count_table(ann, held, names):
    """クラスごとの 左・右・両手・なし の数（足す前）。ann と held は同じ動画の範囲で渡す。"""
    n = np.zeros((len(names), 4), dtype=np.int64)     # 列: なし・左・右・両手（NONE, LEFT, RIGHT, BOTH）
    for h in held:
        n[names.index(h["cls"]), SIDE_ID[h["side"]]] += 1
    total = np.bincount([a["category_id"] for a in ann["annotations"]], minlength=len(names))
    n[:, NONE] = total - n[:, 1:].sum(1)
    return n, total


def ratio(n):
    """r(c, h)。列は NONE, LEFT, RIGHT（両手は表の列にしない）。3 つの数に 1 を足した後で割合を取る。"""
    m = n[:, [NONE, LEFT, RIGHT]].astype(np.float64) + 1.0
    return (m / m.sum(1, keepdims=True)) / (m.sum(0) / m.sum())


# ------------------------------------------------------------ 対応づけと補正
def groups_of(P, decimals=None):
    """同じ画像で座標が同じ予測の組。返り値: 予測ごとの組の番号、組ごとの画像と bounding box。"""
    b = P["bbox"] if decimals is None else np.round(P["bbox"], decimals)
    key = np.concatenate([P["image_id"][:, None].astype(np.float64), b], 1)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return inv.reshape(-1), P["image_id"][first], P["bbox"][first]


def pool_from_held(held, stem2img, field="maskbox", swap=False):
    pool = collections.defaultdict(lambda: ([], [], []))
    sw = {LEFT: RIGHT, RIGHT: LEFT, BOTH: BOTH}
    for k, h in enumerate(held):
        if h["stem"] not in stem2img:
            continue
        s = SIDE_ID[h["side"]]
        b, ls, i = pool[stem2img[h["stem"]]]
        b.append(h[field])
        ls.append(sw[s] if swap else s)
        i.append(k)
    return pool


def pool_from_anns(ann, labels):
    """術具の注釈（添え字ごとの label）を相手にする。labels は長さ = 注釈の数、None は相手に入れない。"""
    pool = collections.defaultdict(lambda: ([], [], []))
    for k, (a, lb) in enumerate(zip(ann["annotations"], labels)):
        if lb is None:
            continue
        b, ls, i = pool[a["image_id"]]
        b.append(a["bbox"])
        ls.append(int(lb))
        i.append(k)
    return pool


def match(gimg, gbox, pool):
    """組の bounding box ごとに、IoU が最大（0.5 以上）の相手の label と番号を返す。無ければ label 0・番号 -1。"""
    lab = np.zeros(len(gimg), dtype=np.int64)
    idx = np.full(len(gimg), -1, dtype=np.int64)
    tie = 0
    for img, rows in by_image(gimg).items():
        if img not in pool:
            continue
        b, ls, i = pool[img]
        M = iou(gbox[rows], np.asarray(b, dtype=np.float64))
        j = M.argmax(1)
        mx = M[np.arange(len(rows)), j]
        ok = mx >= IOU_MIN
        lab[rows[ok]] = np.asarray(ls)[j[ok]]
        idx[rows[ok]] = np.asarray(i)[j[ok]]
        for r in np.flatnonzero(ok):
            c = np.flatnonzero(M[r] == mx[r])
            tie += len(c) > 1 and len({ls[k] for k in c}) > 1
    return lab, idx, int(tie)


def redistribute(P, inv, factor, target):
    """target の組だけ、score × factor を組の中の合計が変わらないように割り戻す。"""
    s = P["score"]
    n = len(target)
    f = np.where(target[inv], factor, 1.0)
    s0 = np.bincount(inv, weights=s, minlength=n)
    s1 = np.bincount(inv, weights=s * f, minlength=n)
    scale = np.where(target & (s1 > 0), s0 / np.where(s1 > 0, s1, 1.0), 1.0)
    return np.where(target[inv], s * f * scale[inv], s)


def rescore(P, inv, lab, r, power, use_none=False):
    """持つ手の label から score を直す。r は ratio() の表（列 = NONE, LEFT, RIGHT）。"""
    target = (lab == LEFT) | (lab == RIGHT) | (use_none & (lab == NONE))
    col = np.where(lab == BOTH, 0, lab)[inv]
    return redistribute(P, inv, r[P["category_id"], col] ** power, target)


# ------------------------------------------------------------ 採点（束ごとに並列）
JOBS: dict = {}     # 名前 → (注釈の dict, P, score)。Pool を作る前に入れる（fork で共有する）


def _params(ev, ids):
    ev.params.imgIds = ids
    ev.params.areaRng = [[0, 1e5 ** 2]]
    ev.params.areaRngLbl = ["all"]
    ev.params.maxDets = [100]


def _eval_chunk(task):
    name, ids = task
    ann, P, score = JOBS[name]
    s = set(ids)
    gt = coco_from({**ann, "images": [i for i in ann["images"] if i["id"] in s],
                    "annotations": [dict(a) for a in ann["annotations"] if a["image_id"] in s]})
    keep = np.isin(P["image_id"], ids)
    res = [{"image_id": int(i), "category_id": int(c), "bbox": b, "score": float(x)}
           for i, c, b, x in zip(P["image_id"][keep], P["category_id"][keep], P["bbox"][keep].tolist(), score[keep])]
    with contextlib.redirect_stdout(io.StringIO()):
        ev = CocoEvalAlias(gt, gt.loadRes(res), "bbox")
        _params(ev, list(ids))
        ev.evaluate()
    keys = ("dtScores", "dtMatches", "dtIgnore", "gtIgnore")
    ei = [None if e is None else {k: np.asarray(e[k]) for k in keys} for e in ev.evalImgs]
    return name, ids, ei


def _accumulate(names, ids, cube):
    """cube[(img)] = クラスごとの evalImg の並び。ids の順（昇順）に並べて COCOeval.accumulate に通す。"""
    ev = CocoEvalAlias(iouType="bbox")
    ev.params.catIds = list(range(len(names)))
    _params(ev, list(ids))
    ev.evalImgs = [cube[i][k] for k in range(len(names)) for i in ids]
    ev._paramsEval = copy.deepcopy(ev.params)
    with contextlib.redirect_stdout(io.StringIO()):
        ev.accumulate()
    pr = ev.eval["precision"][:, :, :, 0, 0]
    per = {}
    for k, c in enumerate(names):
        p = pr[:, :, k]
        p = p[p > -1]
        per[c] = float(p.mean()) if p.size else None
    v = pr[pr > -1]
    return {"AP": float(v.mean()), "per_class": per, "images": len(ids), "missing": [c for c, x in per.items() if x is None]}


def _acc_task(t):
    return t[0], t[1], _accumulate(t[2], t[3], _CUBES[t[0]])


_CUBES: dict = {}


def evaluate_all(jobs, scopes, workers=24, chunk=170):
    """jobs: 名前 → (注釈, P, score)。scopes: 名前 → {範囲の名前: 動画の並び}。値は {名前: {範囲: 採点}}。"""
    global JOBS, _CUBES
    JOBS, _CUBES = jobs, {}
    tasks = []
    for n, (ann, _, _) in jobs.items():
        ids = sorted(i["id"] for i in ann["images"])
        tasks += [(n, ids[k:k + chunk]) for k in range(0, len(ids), chunk)]
    ctx = mp.get_context("fork")
    with ctx.Pool(workers) as pool:
        for n, ids, ei in pool.imap_unordered(_eval_chunk, tasks):
            K = len(jobs[n][0]["categories"])
            cube = _CUBES.setdefault(n, {})
            for j, i in enumerate(ids):
                cube[i] = [ei[k * len(ids) + j] for k in range(K)]
    acc = []
    for n, (ann, _, _) in jobs.items():
        names = class_names(ann)
        vid = {i["id"]: video_of(i["file_name"]) for i in ann["images"]}
        for sc, vs in scopes[n].items():
            acc.append((n, sc, names, sorted(i for i, v in vid.items() if v in vs)))
    out = collections.defaultdict(dict)
    with ctx.Pool(workers) as pool:
        for n, sc, r in pool.imap_unordered(_acc_task, acc):
            out[n][sc] = r
    return dict(out)
