"""Task D の検査。

    d_checks.py indep     R-main を、別の書き方（辞書と素の計算だけ。numpy の組・対応づけ・割り戻しを使わない）で作り直し、
                          score と、前の契約の evaluate での mAP を measure.py の値と比べる（4 本）
    d_checks.py reads     読んだファイルの一覧に test が無いこと、hash が開始時と同じこと。対照: test の名前を 1 つ混ぜる
    d_checks.py secrets   出力と契約のフォルダに、環境の資格情報の値が現れないこと（値は出さない）。対照: 偽の文字列
"""
from __future__ import annotations

import collections
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ghd_common as G  # noqa: E402

TDIR = G.ROOT / "tasks" / G.TASK


def box_iou(a, b):
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / (a[2] * a[3] + b[2] * b[3] - w * h)


def indep(t):
    from pycocotools import mask as M
    G.OLD.log_reads = False
    va, tr = (json.loads((G.ANN / f"instances_{p}.json").read_text()) for p in ("val", "train"))
    rec = {(r["part"], r["ann_id"]): r["cls"] for r in json.loads((G.GRASP / "G3f_records.json").read_text())["records"]}
    g = {p: json.loads((G.GRASP / f"G3f_{p}.json").read_text()) for p in ("train", "val")}
    name = {c["id"]: c["name"] for c in tr["categories"]}
    cnt = collections.Counter((rec[("train", a["source_ann_id"])], a["category_id"]) for a in g["train"]["annotations"])   # 1 左・2 右・3 両手
    tot = collections.Counter(name[a["category_id"]] for a in tr["annotations"])
    tab = {c: {1: cnt[(c, 1)] + 1, 2: cnt[(c, 2)] + 1, 0: tot[c] - cnt[(c, 1)] - cnt[(c, 2)] - cnt[(c, 3)] + 1} for c in name.values()}
    whole = sum(sum(v.values()) for v in tab.values())
    r = {(c, h): (v[h] / sum(v.values())) / (sum(x[h] for x in tab.values()) / whole) for c, v in tab.items() for h in (1, 2)}
    img = {Path(i["file_name"]).stem: i["id"] for i in va["images"]}
    st = {i["id"]: i["stem"] for i in g["val"]["images"]}
    held = collections.defaultdict(list)
    for a in g["val"]["annotations"]:
        s = a["segmentation"]
        held[img[st[a["image_id"]]]].append((M.toBbox({"size": s["size"], "counts": s["counts"].encode()}).tolist(), a["category_id"]))
    raw = G.read_json(G.TOWERS[t], "")
    grp = collections.defaultdict(list)
    for k, d in enumerate(raw):
        grp[(d["image_id"], tuple(d["bbox"]))].append(k)
    new = [d["score"] for d in raw]
    for (i, b), ks in grp.items():
        best, hand = 0.0, 0
        for hb, h in held.get(i, []):
            v = box_iou(b, hb)
            if v >= 0.5 and v > best:
                best, hand = v, h
        if hand in (1, 2):
            w = [raw[k]["score"] * r[(name[raw[k]["category_id"]], hand)] ** 0.25 for k in ks]
            q = sum(raw[k]["score"] for k in ks) / sum(w)
            for k, x in zip(ks, w):
                new[k] = x * q
    P = G.OLD.arrays([{**d, "score": s} for d, s in zip(raw, new)])
    ap = G.OLD.evaluate(G.coco_from(va), P)["AP"]
    lab = np.load(G.OUT / f"b/label_{t}.npz")["prediction_label"]
    changed = np.array([a != d["score"] for a, d in zip(new, raw)])
    big = int((np.abs(np.array(new) - np.array([d["score"] for d in raw])) > 1e-12).sum())
    main = json.loads((G.OUT / "b/eval.json").read_text())[f"{t}|R-main"]["all"]["AP"]
    return t, {"AP_independent": ap, "AP_measure": main, "abs_diff": abs(ap - main),
               "changed_predictions_outside_label_LR": int((changed & ~np.isin(lab, (1, 2))).sum()), "changed": int(changed.sum()),
               "changed_more_than_1e-12": big}


def reads(rows):
    return sorted({r["path"] for r in rows if G.is_test_path(r["path"])})


def main_reads():
    rows = [json.loads(x) for f in (G.READS, G.OUT / "oracle/reads.jsonl") if f.exists() for x in f.read_text().splitlines()]
    first = {}
    for r in rows:
        first.setdefault(r["path"], r["sha256"])
    ctl = rows + [{"path": str(G.ANN / "instances_test.json")}]
    vids = {p: sorted({G.video_of(i["file_name"]) for i in json.loads((G.ANN / f"instances_{p}.json").read_text())["images"]}) for p in ("train", "val")}
    out = {"rows": len(rows), "files": len(first), "test_files": reads(rows), "control_injected": len(reads(ctl)),
           "changed_since_first_read": [p for p, h in first.items() if G.sha256(p) != h],
           "inconsistent_within_log": sorted({r["path"] for r in rows if r["sha256"] != first[r["path"]]}),
           "videos_of_frames": vids, "test_videos_in_frames": sorted((set(vids["train"]) | set(vids["val"])) & set(G.TEST_V)), "list": sorted(first)}
    G.write_json(G.OUT / "d/reads_check.json", out)
    print(json.dumps({k: v for k, v in out.items() if k != "list"}, ensure_ascii=False))


def main_secrets():
    vals = {k: v for k, v in os.environ.items() if any(x in k for x in ("KEY", "TOKEN", "SECRET", "PASS")) and len(v) >= 12}
    files = [p for d in (G.OUT, TDIR) for p in d.rglob("*") if p.is_file()] + list((G.ROOT / "tasks/inbox.d").glob(f"{G.TASK}.md"))
    fake = "zz-fake-" + "k" * 24
    hit = [(str(p.relative_to(G.ROOT)), k) for p in files for k, v in vals.items() if v.encode() in p.read_bytes()]
    ctl = sum(v in ("x" + fake + "y") for v in [*vals.values(), fake])
    out = {"names_checked": sorted(vals), "files": len(files), "hits": hit, "control_fake_detected": ctl}
    G.write_json(G.OUT / "d/secrets_check.json", out)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    m = sys.argv[1]
    if m == "indep":
        with ProcessPoolExecutor(4) as ex:
            res = dict(ex.map(indep, G.TOWERS))
        G.write_json(G.OUT / "d/independent.json", res)
        print(json.dumps(res, indent=1))
    else:
        {"reads": main_reads, "secrets": main_secrets}[m]()
