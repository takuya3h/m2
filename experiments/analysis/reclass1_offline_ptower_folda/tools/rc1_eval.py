"""再判定 1 の検出の評価（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §2.1・§3.1）。本体の .venv。

評価器と後処理は検出塔の評価と同じ: pycocotools の bbox、NMS なし、確信度の閾値 0、一枚あたり上位 300。
付け直しは上位 10 個の枠（query）だけ。その枠の 15 クラスの点数を、元の点数 p と付け直した点数 q（分類器の出力の sigmoid）を
重み a で混ぜた (1 − a) p + a q にし（a = 0 なら元のまま、1 なら置き換え）、それ以外の枠の件は元の点数のまま残して、
一枚ごとに得点の降順で上位 300 件を取り直す。元の点数 p はトークンの 15 クラスの点数（上位 300 件の得点と一致することを
rc1_data で確かめた）。枠の位置は上位 300 件の元の値（bbox）を使う。

指標: overall mAP（COCO の AP@[.5:.95]、stats[0]）、標的群 AP（規約 det_groups の 5 クラスの AP の平均）、陰性対照群 AP、
クラス別の AP、クラスの取り違えの件数（val の上位 10 個の枠のうち教師のある枠で、最終の点数の最大のクラスが教師のクラスと違う件数）。
val の評価集合に正解の無いクラスは群の平均から除き、除いたことを記録する（0 で埋めない）。
"""
from __future__ import annotations

import contextlib
import io
import json
import multiprocessing as mp
from pathlib import Path

import numpy as np
import rc_common as R
from rc_common import C

TARGET = ("Skewer", "Bipolar Forceps", "Scalpel", "Syringe", "Raspatory")
NEGCTL = ("Gauze", "Mouth Gag", "Suction Cannula", "Tweezers")
TOPN = 300
_G = {}
_EV = None                     # evaluate_many の子の処理が fork で受け継ぐ評価器（--batch-eval）


def load_val(path=None):
    path = Path(path or R.O / "rc1/data_val.npz")
    with np.load(path) as d:
        return {k: d[k] for k in d.files}


def _init_worker(ann_path):
    from pycocotools.coco import COCO
    with contextlib.redirect_stdout(io.StringIO()):
        _G["gt"] = COCO(str(ann_path))


def _coco(rows):
    from pycocotools.cocoeval import COCOeval as CocoEvaluatorAlias
    gt = _G["gt"]
    with contextlib.redirect_stdout(io.StringIO()):
        dt = gt.loadRes(rows)
        ev = CocoEvaluatorAlias(gt, dt, "bbox")
        ev.params.imgIds = sorted(gt.getImgIds())
        ev.evaluate()
        ev.accumulate()
        ev.summarize()
    prec = ev.eval["precision"][:, :, :, 0, -1]                 # T, R, K（area all、maxDets 100）
    per = {}
    for k, cid in enumerate(ev.params.catIds):
        p = prec[:, :, k]
        per[int(cid)] = float(p[p > -1].mean()) if (p > -1).any() else None
    return float(ev.stats[0]), per


def _job(qa):
    q, a = qa
    return _coco(_EV.rows(q, a))


class Evaluator:
    def __init__(self, data=None, procs=4):
        self.d = data or load_val()
        self.ann_path = C.DET_ANN_A / "instances_val.json"
        ann = json.loads(self.ann_path.read_text())
        self.names = {c["id"]: c["name"] for c in ann["categories"]}
        self.present = sorted({a["category_id"] for a in ann["annotations"]})
        frames = [str(f) for f in self.d["frame_ids"]]
        img_of = {str(__import__("pathlib").Path(im["file_name"]).stem): im["id"] for im in ann["images"]}
        self.img = np.array([img_of[f] for f in frames])
        self.orig = self.d["tok"][..., :15].astype(np.float64)        # (F, 10, 15)
        di, ds = self.d["det_img"], self.d["det_slot"]
        self.keep_rows = {}
        order = np.argsort(di, kind="stable")
        bounds = np.searchsorted(di[order], self.img)
        bounds_end = np.searchsorted(di[order], self.img, side="right")
        for i, im in enumerate(self.img):
            rows = order[bounds[i]:bounds_end[i]]
            self.keep_rows[i] = rows[ds[rows] < 0]
        global _EV
        _EV = self
        self.pool = mp.get_context("fork").Pool(procs, initializer=_init_worker, initargs=(self.ann_path,)) if procs else None
        if not procs:
            _init_worker(self.ann_path)

    def close(self):
        if self.pool is not None:
            self.pool.close()
            self.pool.join()

    def rows(self, q, a):
        """付け直した点数 q (F, 10, 15)（None は元のまま）と重み a から、COCO の検出結果の配列 (N, 7)。"""
        d = self.d
        mix = self.orig if q is None else (1.0 - a) * self.orig + a * q.astype(np.float64)
        out = []
        for i, im in enumerate(self.img):
            kr = self.keep_rows[i]
            s_other = d["det_score"][kr].astype(np.float64)
            c_other = d["det_cat"][kr]
            b_other = d["det_bbox"][kr]
            s_new = mix[i].reshape(-1)
            c_new = np.tile(np.arange(15), 10)
            b_new = np.repeat(d["tok_bbox"][i], 15, axis=0)
            s = np.concatenate([s_new, s_other])
            c = np.concatenate([c_new, c_other])
            b = np.concatenate([b_new, b_other])
            top = np.argsort(-s, kind="stable")[:TOPN]
            out.append(np.column_stack([np.full(len(top), im), b[top], s[top], c[top]]))
        return np.concatenate(out)

    def original_rows(self):
        d = self.d
        return np.column_stack([d["det_img"], d["det_bbox"], d["det_score"], d["det_cat"]])

    def confusion(self, q, a):
        mix = self.orig if q is None else (1.0 - a) * self.orig + a * q.astype(np.float64)
        gt = self.d["gt_cls"]
        m = gt >= 0
        pred = mix.argmax(-1)
        return int((pred[m] != gt[m]).sum()), int(m.sum())

    def summarize(self, ap, per, conf):
        named = {self.names[c]: v for c, v in per.items()}
        def group(names):
            use = [n for n in names if n in named and named[n] is not None and
                   any(self.names[c] == n for c in self.present)]
            return (float(np.mean([named[n] for n in use])) if use else None), use, sorted(set(names) - set(use))
        tg, tu, tx = group(TARGET)
        ng, nu, nx = group(NEGCTL)
        return {"mAP": ap, "target_AP": tg, "target_used": tu, "target_excluded": tx, "negctl_AP": ng,
                "negctl_used": nu, "negctl_excluded": nx, "per_class_AP": named,
                "confusions": conf[0], "boxes_with_teacher": conf[1]}

    def evaluate(self, jobs):
        """jobs = [(q, a), ...]。戻り値は同じ順の要約。"""
        tables = [self.rows(q, a) for q, a in jobs]
        res = self.pool.map(_coco, tables) if self.pool is not None else [_coco(t) for t in tables]
        return [self.summarize(ap, per, self.confusion(q, a)) for (ap, per), (q, a) in zip(res, jobs)]

    def evaluate_many(self, jobs):
        """evaluate と同じ値。検出結果の表を子の処理の側で作るので、多くの (q, a) を一度に並列で測れる。"""
        res = self.pool.map(_job, jobs, chunksize=1)
        return [self.summarize(ap, per, self.confusion(q, a)) for (ap, per), (q, a) in zip(res, jobs)]

    def evaluate_original(self):
        t = self.original_rows()
        ap, per = (self.pool.apply(_coco, (t,)) if self.pool is not None else _coco(t))
        return self.summarize(ap, per, self.confusion(None, 0.0))
