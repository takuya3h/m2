"""共通の採点（本体の .venv、CPU）。pycocotools の COCOeval を、検出塔の記録と同じ設定（IoU 0.5〜0.95、area all、maxDets 100、上位 300 件の予測）で使う。

    edf_eval.py start              検出塔の記録の値の再現と対照 → records/score_start.json
    evaluate(jobs) は、名前 → (正解の辞書, 予測) を受けて、名前 → 範囲（all・09・10）→ 値を返す。1 本 1 過程で並べる。
予測の形は、COCO の結果の並びの配列版 {"image_id","category_id","bbox"(xywh),"score"}。"""
from __future__ import annotations

import contextlib
import copy
import gzip
import io
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402
from pycocotools.coco import COCO  # noqa: E402
from pycocotools.cocoeval import COCOeval as CocoEvalAlias  # noqa: E402  （semgrep の誤検知を避ける別名）

AREAS = ["all", "small", "medium", "large"]
TARGET5 = ["Skewer", "Bipolar Forceps", "Scalpel", "Syringe", "Raspatory"]           # conventions#det_groups の標的群
NEG4 = ["Gauze", "Mouth Gag", "Suction Cannula", "Tweezers"]                        # 同 陰性対照群


def gt_val():
    d = C.load(C.ANN0 / "instances_val.json")
    C.no_test(i["file_name"] for i in d["images"])
    return d


def arrays(rows):
    return {"image_id": np.array([r["image_id"] for r in rows], np.int64), "category_id": np.array([r["category_id"] for r in rows], np.int64),
            "bbox": np.array([r["bbox"] for r in rows], np.float64).reshape(-1, 4), "score": np.array([r["score"] for r in rows], np.float64)}


def load_pred(p):
    p = Path(p)
    if p.suffix == ".npz":
        with np.load(p) as z:
            return {k: z[k] for k in ("image_id", "category_id", "bbox", "score")}
    d = json.loads(gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes())
    return arrays(d["detections"] if isinstance(d, dict) else d)


def rows_of(P):
    return [{"image_id": int(i), "category_id": int(c), "bbox": b, "score": float(s)} for i, c, b, s in zip(P["image_id"], P["category_id"], P["bbox"].tolist(), P["score"].tolist(), strict=True)]


def coco_of(d):
    g = COCO()
    g.dataset = copy.deepcopy(d)
    with contextlib.redirect_stdout(io.StringIO()):
        g.createIndex()
    return g


def _mean(x):
    x = x[x > -1]
    return float(x.mean()) if x.size else None


def summary(pr, names):
    """pr: precision [T, R, K, A]"""
    out = {"mAP": _mean(pr[..., 0]), "AP50": _mean(pr[0, ..., 0]), "AP75": _mean(pr[5, ..., 0]), **{f"AP_{a}": _mean(pr[..., k]) for k, a in enumerate(AREAS) if k}}
    per = {n: _mean(pr[:, :, k, 0]) for k, n in enumerate(names)}
    f = lambda ks: float(np.mean([per[k] for k in ks])) if all(per.get(k) is not None for k in ks) else None          # noqa: E731
    if len(names) == C.N_CLS:
        out.update(six=f(C.SIX), rest8=f([n for n in names if n not in C.SIX and n != C.MISSING]), target5=f(TARGET5), neg4=f(NEG4))
        out["missing"] = [n for n in names if per[n] is None]
        out["per_class"] = per
    return out


def score(gt, P, videos=("09", "10"), maxdet=100):
    g = coco_of(gt)
    with contextlib.redirect_stdout(io.StringIO()):
        ev = CocoEvalAlias(g, g.loadRes(rows_of(P)), "bbox")
        ev.params.maxDets = [1, 10, maxdet]
        ev.evaluate()
        ev.accumulate()
    names = [g.cats[c]["name"] for c in ev.params.catIds]
    out = {"all": {**summary(ev.eval["precision"][:, :, :, :, 2], names), "images": len(ev.params.imgIds), "predictions": len(P["score"]), "max_per_image": int(np.bincount(P["image_id"]).max())}}
    ids, K, A = ev.params.imgIds, len(ev.params.catIds), len(ev.params.areaRng)
    for v in videos:
        at = [k for k, i in enumerate(ids) if C.video_of(g.imgs[i]["file_name"]) == v]
        e = CocoEvalAlias(iouType="bbox")
        e.params = copy.deepcopy(ev.params)
        e.params.imgIds = [ids[k] for k in at]
        e._paramsEval = copy.deepcopy(e.params)
        e.evalImgs = [ev.evalImgs[(c * A + a) * len(ids) + k] for c in range(K) for a in range(A) for k in at]
        with contextlib.redirect_stdout(io.StringIO()):
            e.accumulate()
        out[v] = {**summary(e.eval["precision"][:, :, :, :, 2], names), "images": len(at)}
    return out


_J: dict = {}


def _one(k):
    gt, P, *o = _J[k]
    return k, score(gt, load_pred(P) if isinstance(P, (str, Path)) else P, **(o[0] if o else {}))


def evaluate(jobs, workers=12):
    global _J
    _J = jobs
    with mp.get_context("fork").Pool(min(workers, len(jobs))) as p:
        return dict(p.imap_unordered(_one, list(jobs)))


def gt_as_pred(d, shift=0, n=C.N_CLS):
    a = d["annotations"]
    return arrays([{"image_id": x["image_id"], "category_id": (x["category_id"] + shift) % n, "bbox": x["bbox"], "score": 1.0} for x in a])


def start():
    gt = gt_val()
    tower = C.PILOT / "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/identity/plain_val_preds.json.gz"
    P = load_pred(tower)
    conv = {k: C.load(C.ANN / f) for k, f in (("coco", "coco/val.json"), ("rfdetr", "rfdetr/valid/_annotations.coco.json"))}
    jobs = {"tower42": (gt, P), "tower42_on_converted": (conv["coco"], P), "tower42_reversed_score": (gt, {**P, "score": -P["score"]}), **{f"gt_{k}": (gt, gt_as_pred(d)) for k, d in conv.items()}, **{f"gt_shift1_{k}": (gt, gt_as_pred(d, 1)) for k, d in conv.items()}}
    # 注釈の番号に 0 が在り、pycocotools は番号 0 の正解に当たった予測を「当たっていない」と数える。番号を 1 ずつ足した写しで、その影響を分ける
    plus = lambda d: {**d, "annotations": [{**a, "id": a["id"] + 1} for a in d["annotations"]]}          # noqa: E731
    jobs.update({"gt_coco_annid_plus1": (plus(gt), gt_as_pred(conv["coco"])), "gt_rfdetr_annid_plus1": (plus(gt), gt_as_pred(conv["rfdetr"])), "tower42_annid_plus1": (plus(gt), P)})
    r = evaluate(jobs)
    rec = {"recorded_mAP": C.load(C.M / "experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/metrics.json")["val"]["mAP"], "pred": str(tower), "pred_sha256": C.sha256(tower), "scores": r}
    rec["diff"] = r["tower42"]["all"]["mAP"] - rec["recorded_mAP"]
    rec["same_to_6_decimals"] = f"{r['tower42']['all']['mAP']:.6f}" == f"{rec['recorded_mAP']:.6f}"
    C.write_json(C.O / "records/score_start.json", rec)
    print(rec["recorded_mAP"], rec["diff"], rec["same_to_6_decimals"], {k: (v["all"]["mAP"], v["all"]["predictions"], v["all"]["max_per_image"]) for k, v in r.items()})
    print(json.dumps(r["tower42"]["all"], ensure_ascii=False))


def coco():
    """公開の重みの COCO の val の値と、公式の表の値。"""
    table = {"rfdetr_l": 56.5, "dfine_l_obj2coco": 57.3, "dfine_l_coco": 54.0, "tinyformer_l_pbm": 56.8}
    gt = C.load(C.S / "coco/annotations/instances_val2017.json")
    ps = sorted((C.S / "preds").glob("coco_*.npz"))
    r = evaluate({p.stem.removeprefix("coco_"): (gt, p, {"videos": ()}) for p in ps})
    out = {}
    for p in ps:
        k, info = p.stem.removeprefix("coco_"), C.load(p.with_suffix(".json"))
        x = r[k]["all"]
        t = table.get(k)
        out[k] = {"AP": x["mAP"], "AP50": x["AP50"], "AP75": x["AP75"], "AP_small": x["AP_small"], "AP_medium": x["AP_medium"], "AP_large": x["AP_large"], "images": x["images"], "official_table_AP": t, "diff_points": None if t is None else x["mAP"] * 100 - t, "within_0.5": None if t is None else abs(x["mAP"] * 100 - t) <= 0.5,
                  "parameters": info["parameters"], "weight": info["weight"], "weight_check_pass": (info["weight_check"] or {}).get("pass"), "input": info["input"][1:], "pred_sha256": C.sha256(p)}
        print(k, {a: b for a, b in out[k].items() if a not in ("weight", "pred_sha256")})
    C.write_json(C.O / "records/coco_check.json", out)


if __name__ == "__main__":
    C.log_reads("eval_" + sys.argv[1])
    {"start": start, "coco": coco}[sys.argv[1]]()
