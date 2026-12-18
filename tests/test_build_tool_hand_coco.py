"""術具と手の併合（scripts/build_tool_hand_coco.py）が、画像のファイル名で対応づけること。

手だけの注釈は手の無い画像を載せないので、番号（id）が術具の側とずれる。番号で
対応づけていた以前の版は、手を別のフレームに付けた。合成の小さい入力で確かめる。

出所: T-2026-12-18-hand-merge-fix-and-detector-prep（SPEC §6.2、完了判定 f）
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "build_tool_hand_coco.py"
# 直す前の版（番号で対応づける）。対照に使う。
PRE_FIX_COMMIT = "e379dbf5cca0b060b3cf067195da7692215455cc"
SPLITS = ("train", "val", "test")
# 術具の側は 4 枚。手の側は 2 枚目（0002、手が無い）を載せず、番号を 0 から振り直す。
TOOL_FRAMES = ("0001", "0002", "0003", "0004")
HAND_FRAMES = ("0001", "0003", "0004")


def _load(path: Path):
    spec = importlib.util.spec_from_file_location("merge_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _hand_bbox(frame: str) -> list[int]:
    """フレームの番号から決まる手の bounding box。付け間違えると食い違う。"""
    return [int(frame) * 10, 5, 20, 30]


def _coco(names: list[str], boxes: list[list[int]], category_id: int) -> dict:
    return {
        "images": [
            {"id": i, "file_name": n, "width": 1920, "height": 1080}
            for i, n in enumerate(names)
        ],
        "annotations": [
            {"id": i, "image_id": i, "category_id": category_id, "bbox": b}
            for i, b in enumerate(boxes)
        ],
        "categories": [],
    }


def _write_inputs(
    root: Path, hand_frames: tuple[str, ...] = HAND_FRAMES, bad_split: str = "train"
) -> None:
    """3 split の入力を書く。hand_frames は bad_split にだけ使う。"""
    (root / "tool" / "hand").mkdir(parents=True)
    (root / "out").mkdir()
    for split in SPLITS:
        frames = hand_frames if split == bad_split else HAND_FRAMES
        tool = _coco(
            [f"{split}/01/01_1_{f}.jpg" for f in TOOL_FRAMES],
            [[int(f), 1, 2, 3] for f in TOOL_FRAMES],
            category_id=0,
        )
        hand = _coco(
            [f"01_1_{f}.jpg" for f in frames],
            [_hand_bbox(f) for f in frames],
            category_id=1,
        )
        (root / "tool" / f"instances_{split}.json").write_text(json.dumps(tool))
        (root / "tool" / "hand" / f"{split}.json").write_text(json.dumps(hand))


def _module(root: Path, script: Path = SCRIPT):
    module = _load(script)
    module.TOOL_DIR = root / "tool"
    module.HAND_DIR = root / "tool" / "hand"
    module.OUT_DIR = root / "out"
    return module


def _hands_by_frame(merged: dict) -> dict[str, list[int]]:
    name = {i["id"]: Path(i["file_name"]).stem[-4:] for i in merged["images"]}
    return {
        name[a["image_id"]]: a["bbox"]
        for a in merged["annotations"]
        if a["category_id"] >= 15
    }


EXPECTED = {f: _hand_bbox(f) for f in HAND_FRAMES}


def test_hands_stay_on_their_frame_when_a_handless_image_is_missing(
    tmp_path: Path,
) -> None:
    _write_inputs(tmp_path)
    merged = _module(tmp_path).merge_split("train")
    assert _hands_by_frame(merged) == EXPECTED
    tool = json.loads((tmp_path / "tool" / "instances_train.json").read_text())
    assert merged["images"] == tool["images"]
    assert [a for a in merged["annotations"] if a["category_id"] < 15] == tool[
        "annotations"
    ]
    ids = [a["id"] for a in merged["annotations"]]
    assert len(set(ids)) == len(ids)


def test_pre_fix_version_puts_hands_on_the_wrong_frame(tmp_path: Path) -> None:
    """対照: 直す前の版では、1 つ目の試験の期待が成り立たない。"""
    proc = subprocess.run(
        ["git", "show", f"{PRE_FIX_COMMIT}:scripts/build_tool_hand_coco.py"],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    if proc.returncode != 0:
        pytest.skip(f"直す前の版 {PRE_FIX_COMMIT[:8]} を読めない（浅い複製など）")
    old = tmp_path / "pre_fix.py"
    old.write_bytes(proc.stdout)
    _write_inputs(tmp_path)
    got = _hands_by_frame(_module(tmp_path, old).merge_split("train"))
    assert got != EXPECTED
    assert got["0002"] == _hand_bbox("0003")  # 手の無いフレームに、次のフレームの手


def test_writes_new_names_by_default(tmp_path: Path) -> None:
    _write_inputs(tmp_path)
    _module(tmp_path).main([])
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == sorted(
        f"instances_{s}_handfix.json" for s in SPLITS
    )
    merged = json.loads((tmp_path / "out" / "instances_train_handfix.json").read_text())
    assert _hands_by_frame(merged) == EXPECTED


@pytest.mark.parametrize(
    ("hand_frames", "message"),
    [
        (("0001", "0003", "0009"), "tool に無い hand の画像が 1 件"),
        (("0001", "0003", "0003"), "重複する file_name が 1 件"),
    ],
)
def test_stops_without_writing_anything(
    tmp_path: Path, hand_frames: tuple[str, ...], message: str
) -> None:
    """最後の split（test）だけが悪くても、先の split も書き出さない。"""
    _write_inputs(tmp_path, hand_frames, bad_split="test")
    with pytest.raises(ValueError, match=message):
        _module(tmp_path).main([])
    assert list((tmp_path / "out").iterdir()) == []


def test_refuses_to_overwrite_existing_files(tmp_path: Path) -> None:
    _write_inputs(tmp_path)
    existing = tmp_path / "out" / "instances_val.json"
    existing.write_text("過去の run が読んだファイル")
    with pytest.raises(FileExistsError, match="上書きしない"):
        _module(tmp_path).main(["--out-name", "instances_{split}.json"])
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["instances_val.json"]
    assert existing.read_text() == "過去の run が読んだファイル"
