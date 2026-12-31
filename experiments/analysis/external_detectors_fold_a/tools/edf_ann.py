"""注釈の変換と検査（標準ライブラリだけ。どの環境でも動く）。

    edf_ann.py convert   保存先の data/ に、D-FINE と TinyFormer が読む coco/{train,val}.json と、RF-DETR が読む rfdetr/{train,valid}/_annotations.coco.json を作る
    edf_ann.py tower     検出塔の学習の DataLoader が読む画像の名前（.venv-relation-detr で動かす）
    edf_ann.py check     元の注釈と比べる → records/ann_check.json
変えるもの: train から術具の bounding box の無い画像を除く。file_name を絶対の経路にする。image の番号、category_id（0 始まり）、bounding box は元のまま。test のフォルダは作らない。
"""
import collections
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402

FILES = {"coco": {"train": C.ANN / "coco/train.json", "val": C.ANN / "coco/val.json"},
         "rfdetr": {"train": C.ANN / "rfdetr/train/_annotations.coco.json", "val": C.ANN / "rfdetr/valid/_annotations.coco.json"}}


def source(part):
    d = C.load(C.ANN0 / f"instances_{part}.json")
    C.no_test(i["file_name"] for i in d["images"])
    return d


def convert():
    for part in ("train", "val"):
        d = source(part)
        has = {a["image_id"] for a in d["annotations"]}
        im = [{"id": i["id"], "width": i["width"], "height": i["height"], "file_name": str(C.RAW / i["file_name"])} for i in d["images"] if i["id"] in has or part == "val"]
        an = [{k: a[k] for k in ("id", "image_id", "category_id", "bbox", "area", "iscrowd")} for a in d["annotations"]]
        out = {"images": im, "annotations": an, "categories": [{"id": c["id"], "name": c["name"], "supercategory": "none"} for c in d["categories"]]}
        for k in FILES:
            C.write_json(FILES[k][part], out, indent=None)
        print(part, len(im), len(an))


def tower():
    repo = C.M / "third_party/Relation-DETR"
    os.environ.update(EGO_ROOT=str(C.RAW), EGO_ANN_DIR=str(C.ANN0), RELDETR_OUTPUT_DIR="/nonexistent-not-written")
    os.chdir(repo)
    sys.path.insert(0, str(repo))
    from util.lazy_load import Config
    cfg = Config("configs/train_config_egosurgery_seed42.py", partials=("lr_scheduler", "optimizer", "param_dicts"))
    out = {}
    for part, d in (("train", cfg.train_dataset), ("val", cfg.test_dataset)):
        ids = [d.ids[i] for i in d.indices] if hasattr(d, "indices") else list(d.ids)
        out[part] = sorted(d.coco.imgs[i]["file_name"] for i in ids)
        C.no_test(out[part])
        print(part, len(ids), type(d).__name__, len(d))
    C.write_json(C.S / "data/tower_loader_names.json", out)


def table(d, strip=False):
    name = {c["id"]: c["name"] for c in d["categories"]}
    im = {i["id"]: (i["file_name"].removeprefix(str(C.RAW) + "/"), i["width"], i["height"]) for i in d["images"]}
    return im, collections.Counter((im.get(a["image_id"], ("無い画像",))[0], name[a["category_id"]], tuple(a["bbox"]), a["area"], a["iscrowd"]) for a in d["annotations"])


def check():
    names, out = C.load(C.S / "data/tower_loader_names.json"), {}
    for part, n in (("train", C.N_TRAIN), ("val", C.N_VAL)):
        s = source(part)
        im0, box0 = table(s)
        has = {a["image_id"] for a in s["annotations"]}
        want = {k: v for k, v in im0.items() if part == "val" or k in has}
        for k in FILES:
            d = C.load(FILES[k][part])
            im, box = table(d)
            shifted = {**d, "annotations": [{**a, "category_id": (a["category_id"] + 1) % 15} for a in d["annotations"]]}
            moved = {**d, "annotations": [{**d["annotations"][0], "bbox": [d["annotations"][0]["bbox"][0] + 1, *d["annotations"][0]["bbox"][1:]]}, *d["annotations"][1:]]}
            cls = lambda x: dict(sorted(collections.Counter(b[1] for b in x.elements()).items()))          # noqa: E731
            r = {"file": str(FILES[k][part]), "sha256": C.sha256(FILES[k][part]), "images": len(im), "annotations": sum(box.values()), "images_equal_source_with_box": im == want, "boxes_equal_source": box == box0, "per_class": cls(box), "per_class_equal": cls(box) == cls(box0),
                 "names_equal_tower_loader": sorted(v[0] for v in im.values()) == names[part], "categories": [(c["id"], c["name"]) for c in d["categories"]], "categories_equal_source": [(c["id"], c["name"]) for c in d["categories"]] == [(c["id"], c["name"]) for c in s["categories"]],
                 "videos": C.no_test(v[0] for v in im.values()), "missing_image_files": sum(not Path(i["file_name"]).is_file() for i in d["images"]), "control_class_shifted_detected": table(shifted)[1] != box0, "control_one_box_moved_by_1px_detected": table(moved)[1] != box0, "control_one_name_removed_detected": sorted(v[0] for v in im.values())[1:] != names[part]}
            r["pass"] = len(im) == n and all(v for kk, v in r.items() if isinstance(v, bool)) and r["missing_image_files"] == 0
            out[f"{k}/{part}"] = r
            print(k, part, {a: b for a, b in r.items() if a not in ("per_class", "categories", "file")})
    out["source"] = {p: {"images": len(source(p)["images"]), "sha256": C.sha256(C.ANN0 / f"instances_{p}.json"), "category_id_min": min(c["id"] for c in source(p)["categories"])} for p in ("train", "val")}
    out["rfdetr_test_folder_exists"] = (C.ANN / "rfdetr/test").exists()
    C.write_json(C.O / "records/ann_check.json", out)
    assert all(v["pass"] for k, v in out.items() if "/" in k)


if __name__ == "__main__":
    C.log_reads("ann_" + sys.argv[1])
    {"convert": convert, "tower": tower, "check": check}[sys.argv[1]]()
