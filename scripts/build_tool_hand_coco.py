"""tool (15 クラス) と hand (4 クラス) の COCO を 19 クラス統合 COCO に結合する。

S2 (手検出追加) で mmdet の検出ヘッドを 19 クラスで学習させるため、
``data/annotations/egosurgery_tool/instances_{train,val,test}.json`` と
``data/annotations/egosurgery_tool/hand/{train,val,test}.json`` を画像の
**ファイル名**でマージし、新しい annotation ファイル
``data/annotations/egosurgery_tool_hand/instances_{train,val,test}_handfix.json``
を生成する。

画像の番号（id）では対応づけない。手だけの注釈は手の無い画像を載せておらず、
番号が術具の側とずれるためである。以前の版は番号で対応づけており、その出力
``instances_{train,test}.json`` の手は別のフレームに付いている（val は正しい）。
以前の出力は、過去の run が読んだファイルとして残してあり、この道具は上書きしない。
出所: T-2026-12-18-hand-merge-fix-and-detector-prep

カテゴリ ID の割当:
    - tool:  0-14（変更なし、constants.TOOL_CLASSES に一致）
    - hand: 15-18（hand JSON の元 id 1-4 を +14 シフト、HAND_CLASSES に一致）

実行:
    python scripts/build_tool_hand_coco.py
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR / "src"))

from egosurgery.datasets.constants import (  # noqa: E402
    HAND_CLASSES,
    TOOL_CLASSES,
    coco_categories,
)

TOOL_DIR = PROJECT_DIR / "data" / "annotations" / "egosurgery_tool"
HAND_DIR = TOOL_DIR / "hand"
OUT_DIR = PROJECT_DIR / "data" / "annotations" / "egosurgery_tool_hand"
OUT_NAME = "instances_{split}_handfix.json"
SPLITS = ("train", "val", "test")


def _hand_cat_shift(orig_id: int) -> int:
    """hand JSON の category_id (1-4) を統合後 id (15-18) に対応させる。"""
    # hand JSON は category_id を 1..4 で持つので 1->15, 2->16, 3->17, 4->18。
    return int(orig_id) + 14


def _normalize_hand_file_name(file_name: str, split: str) -> str:
    """hand JSON の素の file_name (例: ``14_1_0250.jpg``) を tool 形式
    （``train/14/14_1_0250.jpg``）へ正規化する。

    file_name は ``<vidid>_<sess>_<frame>.jpg`` 形式を想定し、先頭の vidid を
    取り出してサブディレクトリを付ける。既にスラッシュを含む場合はそのまま返す。
    """
    if "/" in file_name:
        return file_name
    head = file_name.split("_", 1)[0]
    return f"{split}/{head}/{file_name}"


def _duplicates(names: list[str]) -> list[str]:
    return sorted(n for n, c in Counter(names).items() if c > 1)


def merge_split(split: str) -> dict:
    """1 split を tool + hand から 1 つの COCO 辞書へマージする。

    手の画像は、ファイル名で術具の側の画像に対応づける。対応づかない手の画像か、
    重複するファイル名が 1 つでもあれば ``ValueError`` で止まる。
    """
    tool_path = TOOL_DIR / f"instances_{split}.json"
    hand_path = HAND_DIR / f"{split}.json"
    if not tool_path.exists() or not hand_path.exists():
        raise FileNotFoundError(f"missing: {tool_path} or {hand_path}")

    tool = json.loads(tool_path.read_text(encoding="utf-8"))
    hand = json.loads(hand_path.read_text(encoding="utf-8"))

    # tool 側の file_name を真として保持。hand 側は短縮形式 (例: 14_1_0250.jpg)
    # を tool 形式 (train/14/14_1_0250.jpg) へ正規化する。
    tool_names = [img["file_name"] for img in tool["images"]]
    hand_names = [
        _normalize_hand_file_name(img["file_name"], split) for img in hand["images"]
    ]
    for side, names in (("tool", tool_names), ("hand", hand_names)):
        if dup := _duplicates(names):
            raise ValueError(
                f"[{split}] {side} に重複する file_name が {len(dup)} 件: {dup[:5]}"
            )
    tool_id = {img["file_name"]: img["id"] for img in tool["images"]}
    if unmatched := [n for n in hand_names if n not in tool_id]:
        raise ValueError(
            f"[{split}] tool に無い hand の画像が {len(unmatched)} 件: {unmatched[:5]}"
        )
    hand_to_tool = {
        img["id"]: tool_id[name]
        for img, name in zip(hand["images"], hand_names, strict=True)
    }

    # 画像は tool 側を真とする（手の無い画像も残る）。
    images = list(tool["images"])

    # annotations を結合: tool は id をそのまま、hand は category_id をシフトし、
    # image_id を対応づけた tool 側の画像の id に付け替える。
    next_ann_id = max((a["id"] for a in tool["annotations"]), default=0) + 1
    annotations = list(tool["annotations"])
    for ann in hand["annotations"]:
        ann2 = dict(ann)
        ann2["image_id"] = hand_to_tool[ann["image_id"]]
        ann2["category_id"] = _hand_cat_shift(ann["category_id"])
        ann2["id"] = next_ann_id
        next_ann_id += 1
        annotations.append(ann2)

    # categories は constants から正規生成（順序を安定化）。
    categories = coco_categories(include_hand=True)
    assert len(categories) == len(TOOL_CLASSES) + len(HAND_CLASSES) == 19

    merged = {
        "info": tool.get("info", {"description": "EgoSurgery Tool+Hand merged"}),
        "licenses": tool.get("licenses", []),
        "images": images,
        "annotations": annotations,
        "categories": categories,
    }
    print(
        f"  [{split}] images={len(images)} annotations={len(annotations)} "
        f"(tool ann={len(tool['annotations'])} + hand ann={len(hand['annotations'])})"
    )
    return merged


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out-name",
        default=OUT_NAME,
        help="出力のファイル名。{split} を含める（既定: %(default)s）",
    )
    args = parser.parse_args(argv)

    out_paths = {s: OUT_DIR / args.out_name.format(split=s) for s in SPLITS}
    if len(set(out_paths.values())) != len(SPLITS):
        raise ValueError(f"--out-name に {{split}} が無い: {args.out_name}")
    if existing := [str(p) for p in out_paths.values() if p.exists()]:
        raise FileExistsError(f"既存のファイルは上書きしない: {existing}")

    # 3 split とも作れることを確かめてから、初めて書き出す。
    merged = {split: merge_split(split) for split in SPLITS}

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"output: {OUT_DIR}")
    for split, out_path in out_paths.items():
        with out_path.open("x", encoding="utf-8") as f:
            f.write(
                json.dumps(merged[split], ensure_ascii=False, separators=(",", ":"))
                + "\n"
            )
        print(f"  wrote {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
