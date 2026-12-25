"""Task A（G1）: 材料の経路・hash・件数と、検出塔 4 本・交差適合の 2 本の補正なしの mAP の再現。

    .venv/bin/python experiments/analysis/gt_holder_det_rescore/tools/a_start.py

書くもの: a/materials.json、a/repro.json。対照: 1 バイト変えた写しの hash、1 つの画像の score の並びを逆にした写しの mAP。
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ghd_common as G  # noqa: E402


def old_eval(t):
    """前の契約の evaluate（記録の値を作ったのと同じ COCOeval をそのまま）で 1 本を採点する。"""
    G.OLD.log_reads = False
    ann = json.loads((G.ANN / "instances_val.json").read_text())
    return t, G.OLD.evaluate(G.coco_from(ann), PRED[t])["AP"]


PRED: dict = {}


def main():
    t0 = time.time()
    from importlib.metadata import version
    summ = G.read_json(G.SUMMARY, "把持の正解の件数の記録", "record")
    am = {m["path"]: m["sha256"] for m in G.read_json(G.A_MATERIALS, "保存先の予測の hash の記録", "record")["materials"]}
    expect = {G.TOWERS["D-now"]: "323805234ad09bb3", G.TOWERS["D-42"]: "f0e10398f15e884e", G.TOWERS["D-123"]: "57763b21b53fec60",
              G.TOWERS["D-456"]: "ae0bac83fe53318d", G.ANN / "instances_train.json": "fc63621ea496ccdc",
              G.ANN / "instances_val.json": "db605c06626ff824", G.GRASP / "G3f_train.json": summ["parts"]["train"]["sha256"],
              G.GRASP / "G3f_val.json": summ["parts"]["val"]["sha256"], G.GRASP / "G3f_records.json": None,
              G.CF_PRED["H1"]: am[str(G.CF_PRED["H1"])], G.CF_PRED["H2"]: am[str(G.CF_PRED["H2"])]}
    rows = []
    for p, e in expect.items():
        b = G.read_bytes(p, "材料の hash")
        h = hashlib.sha256(b).hexdigest()
        c = bytearray(b)
        c[len(c) // 2] ^= 1
        rows.append({"path": str(p), "bytes": len(b), "sha256": h, "record": e, "match": None if e is None else h.startswith(e),
                     "control_one_byte_changed_match": None if e is None else hashlib.sha256(bytes(c)).hexdigest().startswith(e)})
    names = G.class_names(G.load_ann("val"))
    ann = G.load_ann("val")
    tr = G.load_ann("train")
    cnt = {"val": {"images": len(ann["images"]), "annotations": len(ann["annotations"]), "id0": sum(a["id"] == 0 for a in ann["annotations"])},
           "train": {"images": len(tr["images"]), "annotations": len(tr["annotations"]), "id0": sum(a["id"] == 0 for a in tr["annotations"])}}
    for part, a in (("train", tr), ("val", ann)):
        held = G.load_held(part)
        d = np.array([np.abs(np.array(h["bbox"]) - np.array(h["maskbox"])).max() for h in held])
        stems = {Path(i["file_name"]).stem for i in a["images"]}
        cnt[part].update(held=len(held), held_frames_not_in_ann=len({h["stem"] for h in held} - stems),
                         image_sizes_ann=sorted({(i["width"], i["height"]) for i in a["images"]}), image_sizes_held=sorted({h["size"] for h in held}),
                         bbox_field_differs_from_mask_rect=int((d > 0).sum()), bbox_field_vs_mask_rect_max_px=float(d.max()),
                         videos=sorted({G.video_of(i["file_name"]) for i in a["images"]}))
    for t, p in G.TOWERS.items():
        PRED[t] = G.load_pred(p, f"{t} の val の予測")
    jobs = {t: (ann, P, P["score"]) for t, P in PRED.items()}
    scopes = {t: {"all": G.VAL_V, "09": ["09"], "10": ["10"]} for t in G.TOWERS}
    P = PRED["D-now"]
    s = P["score"].copy()
    r = np.flatnonzero(P["image_id"] == 0)
    s[r] = s[r][::-1]
    jobs["control"] = (ann, P, s)
    scopes["control"] = {"all": G.VAL_V}
    H = {}
    for h, v in G.HALVES.items():
        H[h] = G.load_pred(G.CF_PRED[h], f"{h} の塔の、学習していない側の動画の予測")
        a = {**tr, "images": [i for i in tr["images"] if G.video_of(i["file_name"]) in v["eval"]]}
        ids = {i["id"] for i in a["images"]}
        a["annotations"] = [x for x in tr["annotations"] if x["image_id"] in ids]
        assert set(H[h]["image_id"].tolist()) <= ids
        jobs[h] = (a, H[h], H[h]["score"])
        scopes[h] = {"all": v["eval"]}
    U = {k: np.concatenate([H["H1"][k], H["H2"][k]]) for k in ("image_id", "category_id", "bbox", "score")}
    jobs["H1+H2"] = (tr, U, U["score"])
    scopes["H1+H2"] = {"all": G.TRAIN_V}
    ev = G.evaluate_all(jobs, scopes)
    with ProcessPoolExecutor(4) as ex:
        old = dict(ex.map(old_eval, G.TOWERS))
    rec = {**G.AP_RECORD, **G.CF_RECORD}
    rep = {t: {"AP": ev[t]["all"]["AP"], "record": rec[t], "equal_4dp": round(ev[t]["all"]["AP"], 4) == round(rec[t], 4),
               "AP_old_evaluate": old.get(t), "abs_diff_old": abs(ev[t]["all"]["AP"] - old[t]) if t in old else None,
               "missing": ev[t]["all"]["missing"], "images": ev[t]["all"]["images"], "detections": len(jobs[t][1]["score"])} for t in rec}
    rep["control_score_reversed_in_one_image"] = {"tower": "D-now", "image_id": 0, "AP": ev["control"]["all"]["AP"],
                                                  "abs_diff": abs(ev["control"]["all"]["AP"] - rep["D-now"]["AP"])}
    G.write_json(G.OUT / "a/materials.json", {"task_id": G.TASK, "materials": rows, "counts": cnt, "class_names": names,
                                             "env": {"python": platform.python_version(), "prefix": sys.prefix, "numpy": version("numpy"),
                                                     "pycocotools": version("pycocotools")}})
    G.write_json(G.OUT / "a/repro.json", rep)
    for x in rows:
        print(x["sha256"][:16], x["match"], x["control_one_byte_changed_match"], x["bytes"], x["path"][-80:])
    print(json.dumps(cnt, ensure_ascii=False))
    for k, v in rep.items():
        print(k, json.dumps(v, ensure_ascii=False))
    print("G1", all(rep[t]["equal_4dp"] for t in G.TOWERS) and all(x["match"] in (True, None) for x in rows), "sec", round(time.time() - t0))


if __name__ == "__main__":
    main()
