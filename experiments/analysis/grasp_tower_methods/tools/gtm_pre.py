"""見えている術具すべての mask で、形を先に学習するための教師を作る（利用者の了承、2026-12-24）。
    gtm_pre.py ann     $G/ann/pre_withextra/T1b_{train,val}.json（1 術具、2 境界）
- フレーム: 2 クラスの教師（両手のフレームを外したもの）のうち、tool_seg の注釈が在るもの。動画は Fold A の train・val のまま
- 術具: tool_seg の全部（種類は分けない）＋ 持っている術具のうち tool_seg に無いもの（IoU 0.5 未満。開口器など）。tool_seg どうしの重複（IoU 0.8 以上）は 1 つにする
- 境界: 2 クラスの教師と同じ
- 開口器は tool_seg に mask が無いので、持っていない開口器は「何も無い」扱いのまま（2 クラスの学習でも同じ扱い）"""
from __future__ import annotations

import collections
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "grasp_hand_towers_tool15/tools")]
import ght15_teacher as T  # noqa: E402
import gtm_common as C  # noqa: E402

CATS = [{"id": 1, "name": "Tool"}, {"id": 2, "name": "Boundary"}]


def frame(a):
    from grasppilot.grasp_signals import decode
    from pycocotools import mask as M
    im, own, tools = a
    enc = lambda s: M.encode(np.asfortranarray(decode(s, C.H, C.W).astype(np.uint8)))  # noqa: E731
    seg, src, n = [], [], collections.Counter()
    for k, xs in (("tool_seg", tools), ("held", [x for x in own if x["category_id"] < 3])):
        for x in xs:
            e = enc(x["segmentation"])
            u = float(np.max(M.iou([e], seg, [0] * len(seg)))) if seg else 0.0
            if M.area(e) == 0 or u >= (0.8 if k == "tool_seg" else 0.5):
                n[f"{k} 重複か空"] += 1
                continue
            seg.append(e)
            src.append((1, k, x["category_id"], x["id"]))
            n[f"{k} 使う"] += 1
    for x in own:
        if x["category_id"] == 3:
            seg.append(enc(x["segmentation"]))
            src.append((2, "boundary", 3, x["id"]))
    return [{"image_id": im["id"], "category_id": c, "segmentation": {"size": [C.H, C.W], "counts": e["counts"].decode()}, "area": int(M.area(e)), "bbox": [float(v) for v in M.toBbox(e)], "iscrowd": 0,
             "source": k, "source_category_id": q, "source_ann_id": i} for e, (c, k, q, i) in zip(seg, src)], n


def ann():
    rep = {}
    for part in ("train", "val"):
        d, tb = C.load(C.ANN / f"lr_withextra/G2b_{part}.json"), {}
        for s in (("train", "extra") if part == "train" else ("val",)):
            for k, v in T.load_coco(T.HTS / "tool_seg" / f"{s}.json")[1].items():
                tb.setdefault(k, v)
        by = collections.defaultdict(list)
        for x in d["annotations"]:
            by[x["image_id"]].append(x)
        ims = [i for i in d["images"] if tb.get(i["stem"])]
        C.videos_checked([i["stem"] for i in ims], f"pre {part}", part)
        with Pool(16) as p:
            out = p.map(frame, [(i, by[i["id"]], tb[i["stem"]]) for i in ims], chunksize=32)
        an = [{**x, "id": k + 1} for k, x in enumerate(x for r, _ in out for x in r)]
        f = C.ANN / f"pre_withextra/T1b_{part}.json"
        C.write_json(f, {"info": {"description": f"{C.TASK}: 見えている術具すべて（1 クラス）と境界"}, "images": ims, "annotations": an, "categories": CATS}, indent=None)
        rep[part] = {"frames": len(ims), "frames_dropped_no_tool_seg": len(d["images"]) - len(ims), "videos": sorted({C.video(i["stem"]) for i in ims}), "masks": dict(sum((n for _, n in out), collections.Counter())),
                     "per_class": dict(collections.Counter(x["category_id"] for x in an)), "held_in_2class_teacher": sum(x["category_id"] < 3 for x in d["annotations"]), "sha256": C.sha256(f)}
    C.write_json(C.REC / "pre_teacher.json", {"task_id": C.TASK, "written_at": C.now(), "result": rep})
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    {"ann": ann}[sys.argv[1]]()
