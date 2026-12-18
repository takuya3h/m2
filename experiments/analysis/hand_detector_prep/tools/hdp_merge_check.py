"""SPEC §6.3・§6.4（完了判定 g・h）: 直した併合の確認。本体の .venv。GPU は使わない。

    python hdp_merge_check.py memory     書き出す前。scripts/build_tool_hand_coco.py の merge_split をメモリの中で呼ぶ（data/ に書かない）
    python hdp_merge_check.py written    書き出した後。instances_<分割>_handfix.json を読み直して、同じ確認を通す
test は、画像の数・行の数・違うフレームの数だけを出す。"""
from __future__ import annotations

import collections
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402

PARTS = ("train", "val", "test")


def script():
    sp = importlib.util.spec_from_file_location("merge_script", C.PROJ / "scripts/build_tool_hand_coco.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def hands(d, shift):
    """{フレーム: (クラス 1..4, bbox) の多重集合}。手の無い画像も空で持つ。"""
    im = {i["id"]: C.stem(i["file_name"]) for i in d["images"]}
    out = {s: collections.Counter() for s in im.values()}
    for a in d["annotations"]:
        if a["category_id"] > shift:
            out[im[a["image_id"]]][a["category_id"] - shift, tuple(a["bbox"])] += 1
    return out


def rows(h):
    return collections.Counter((s, *k) for s, c in h.items() for k, n in c.items() for _ in range(n))


def checks(new, placed, hand, part):
    """直した版（かそれに代えて入れたもの）を、手だけの注釈と、置いてある版とに比べる。"""
    hn, hp, h0 = hands(new, 14), hands(placed, 14), hands(hand, 0)
    a, b = rows(hn), rows(h0)
    tool = lambda d: [x for x in d["annotations"] if x["category_id"] <= 14]  # noqa: E731
    differ = sum(hn[s] != hp.get(s) for s in hn)
    r = {"images": len(new["images"]), "annotations": len(new["annotations"]), "hand_rows": sum(a.values()), "hand_only_rows": sum(b.values()),
         "hands_equal_hand_only_all_rows": a == b, "hand_rows_not_in_hand_only": sum((a - b).values()), "images_equal_placed": new["images"] == placed["images"],
         "tool_annotations_equal_placed": tool(new) == tool(placed), "categories_equal_placed": new["categories"] == placed["categories"], "info_equal_placed": new["info"] == placed["info"],
         "frames_with_different_hands_from_placed": differ, "hand_rows_equal_placed": a == rows(hp)}
    if part != "test" and a != b:
        r["examples_not_in_hand_only"] = [list(map(str, x)) for x in list((a - b))[:3]]
    if part == "val":      # 全体の比較が False になる理由を、欄の単位で示す
        dif = collections.Counter(k for x, y in zip(new["annotations"], placed["annotations"], strict=True) for k in x.keys() | y.keys() if x.get(k) != y.get(k))
        r["whole_dict_equal_placed"] = new == placed
        r["annotation_fields_that_differ"] = dict(dif)
        r["top_level_keys_that_differ"] = [k for k in new.keys() | placed.keys() if new.get(k) != placed.get(k)]
    return r


def ok(r, part):
    base = r["hands_equal_hand_only_all_rows"] and r["images_equal_placed"] and r["tool_annotations_equal_placed"] and r["categories_equal_placed"]
    return base and {"train": r["frames_with_different_hands_from_placed"] > 0, "val": r["frames_with_different_hands_from_placed"] == 0, "test": True}[part]


def main():
    mode = sys.argv[1]
    m = script()
    res = {"task_id": C.TASK, "mode": mode, "script_sha256": C.sha256(C.PROJ / "scripts/build_tool_hand_coco.py"), "parts": {}, "control_placed_file_as_input": {}}
    for part in PARTS:
        placed, hand = C.load(C.TOOL_HAND / f"instances_{part}.json"), C.load(C.TOOL_HAND / f"{part}.json")
        p = C.TOOL_HAND / m.OUT_NAME.format(split=part)
        new = m.merge_split(part) if mode == "memory" else C.load(p)
        r = checks(new, placed, hand, part)
        r["pass"] = ok(r, part)
        if mode == "written":
            r.update({"path": C.rel(p), "sha256": C.sha256(p), "bytes": p.stat().st_size, "equals_merge_in_memory": new == m.merge_split(part)})
            r["pass"] = r["pass"] and r["equals_merge_in_memory"]
        res["parts"][part] = r
        c = checks(placed, placed, hand, part)
        res["control_placed_file_as_input"][part] = {k: c[k] for k in ("hands_equal_hand_only_all_rows", "hand_rows_not_in_hand_only")}
    q = res["control_placed_file_as_input"]
    res["control_pass"] = not q["train"]["hands_equal_hand_only_all_rows"] and q["val"]["hands_equal_hand_only_all_rows"]
    res["train_frames_different_vs_recorded_8062"] = res["parts"]["train"]["frames_with_different_hands_from_placed"] == 8062
    res["pass"] = all(r["pass"] for r in res["parts"].values()) and res["control_pass"]
    C.write_json(C.REC / f"merge_check_{mode}.json", res)
    for k, v in res["parts"].items():
        print(k, v)
    print({k: v for k, v in res.items() if k != "parts"})
    if not res["pass"]:
        raise SystemExit("期待どおりでない。書き出さない（G2）")


if __name__ == "__main__":
    main()
