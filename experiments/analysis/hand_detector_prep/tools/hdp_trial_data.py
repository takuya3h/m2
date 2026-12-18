"""調査 4 の試走の入力を作る（SPEC §7.2）。本体の .venv。GPU は使わない。書き出し先は $P/trial/data だけ。
正解は手だけの注釈の train.json / val.json。category_id は 0 始まり（1..4 → 0..3）に直す（4 つの実装で同じファイルを使うため）。
train_b<N>.json: 反復 200 回 × batch N 枚（Fold A の train の動画から種 0 で抽出）。val_small.json: 学習の直後の評価を短くするための 8 枚。val.json: 1,515 枚。
flip1.json: 左右反転の対照の 1 枚（4 クラスがそろうフレームのうち、ファイル名の順で最初）。"""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402

ITERS = 200
BATCHES = (1, 2, 4, 8)
DATA = C.P / "trial" / "data"
NAMES = ["own_left", "own_right", "other_left", "other_right"]


def subset(d, part, ids):
    """画像の番号の集合から、絶対の経路と 0 始まりのクラスの COCO の辞書を作る。"""
    keep = set(ids)
    im = [{"id": i["id"], "file_name": str(C.RAW_EGO / part / C.video(C.stem(i["file_name"])) / Path(i["file_name"]).name), "width": C.W, "height": C.H} for i in d["images"] if i["id"] in keep]
    an = [{"id": n + 1, "image_id": a["image_id"], "category_id": a["category_id"] - 1, "bbox": a["bbox"], "area": a["bbox"][2] * a["bbox"][3], "iscrowd": 0}
          for n, a in enumerate(x for x in d["annotations"] if x["image_id"] in keep)]
    C.videos_checked([C.stem(i["file_name"]) for i in im], part)
    miss = [i["file_name"] for i in im if not Path(i["file_name"]).exists()]
    if miss:
        raise RuntimeError(f"画像が無い: {miss[:3]}（{len(miss)} 枚）")
    return {"info": {}, "licenses": [], "images": im, "annotations": an, "categories": [{"id": k, "name": n, "supercategory": "hand"} for k, n in enumerate(NAMES)]}


def main():
    tr, va = C.load(C.TOOL_HAND / "train.json"), C.load(C.TOOL_HAND / "val.json")
    ids = sorted(i["id"] for i in tr["images"])
    rec = {"iters": ITERS, "source_train_sha256": C.sha256(C.TOOL_HAND / "train.json"), "source_val_sha256": C.sha256(C.TOOL_HAND / "val.json"), "files": {}}
    out = {f"train_b{b}": subset(tr, "train", random.Random(0).sample(ids, ITERS * b)) for b in BATCHES}
    vids = sorted(i["id"] for i in va["images"])
    out["val"] = subset(va, "val", vids)
    out["val_small"] = subset(va, "val", vids[:: len(vids) // 8][:8])
    cls = {}
    for a in tr["annotations"]:
        cls.setdefault(a["image_id"], set()).add(a["category_id"])
    name = {i["id"]: i["file_name"] for i in tr["images"]}
    out["flip1"] = subset(tr, "train", [min((i for i, c in cls.items() if len(c) == 4), key=lambda i: name[i])])
    for k, d in out.items():
        C.write_json(DATA / f"{k}.json", d)
        rec["files"][k] = {"images": len(d["images"]), "annotations": len(d["annotations"]), "videos": sorted({C.video(C.stem(i["file_name"])) for i in d["images"]}), "sha256": C.sha256(DATA / f"{k}.json")}
    for b in BATCHES:      # RF-DETR は <フォルダ>/{train,valid}/_annotations.coco.json を読む
        for sub, src in (("train", f"train_b{b}"), ("valid", "val_small")):
            C.write_json(DATA / f"rfdetr_b{b}" / sub / "_annotations.coco.json", out[src])
    C.write_json(C.REC / "trial_data.json", rec)
    for k, v in rec["files"].items():
        print(k, v)


if __name__ == "__main__":
    main()
