"""検出の指標と副指標（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、SPEC 2.2 節、Task B-2）。

本体の .venv と .venv-relation-detr の両方で動く（numpy と pycocotools だけ）。

- overall mAP、AP50、クラス別の AP、signature class（規約 det_groups の標的群）と陰性対照群の AP、動画ごとの overall mAP:
  scripts/stage2pilot/det_metrics.summary（過去の測定と同じ COCOeval。評価集合に現れないクラスは群から除き、除いたクラスを書く）
- クラスの取り違えの件数: tasks/T-2026-11-22-dtower-class-error-breakdown/SPEC.md 4.2 節の定義（score 0.05 以上の予測だけ）。
  同契約の道具 experiments/analysis/dtower_class_error_breakdown/tools/c_decomp.py の run() をそのまま呼ぶ。
  同契約の報告は読み 1（A6 の字面）と読み 2（同じクラスを優先）の両方を出し、どちらかを採っていない。本契約も両方を出す
- 工程に合わない検出の件数: 予測（取り違えと同じ集合 = score 0.05 以上）のうち、そのフレームの正解の工程で、Fold A の train の
  術具注釈のあるフレームに一度も注釈が現れない術具クラスの予測の件数。工程とクラスの表は train だけから作る（phase_table）。
  正解の工程は data/processed/phase_manifest（九工程の語彙。disinfection を含む）。train に一度も現れない工程のフレームは
  別に数える（読み A: 数えない、読み B: その工程では全クラスが「現れない」ので全て数える）
- 件数の指標は総数と、評価したフレームあたりの値の両方を出す
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

sys.path.insert(0, str(C.ROOT / "scripts"))
from stage2pilot import det_metrics as M  # noqa: E402

CEB_TOOLS = C.ROOT / "experiments/analysis/dtower_class_error_breakdown/tools"
SCORE_MIN = 0.05


def _load_ceb():
    """11-22 の契約の c_decomp を、その common と一緒に別名で読む（本契約の common と名前が重なるため）。"""
    saved = sys.modules.get("common")
    try:
        spec = importlib.util.spec_from_file_location("ceb_common", CEB_TOOLS / "common.py")
        ceb_common = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ceb_common)
        ceb_common.log_reads = False  # 同契約の reads.jsonl に書かない
        sys.modules["common"] = ceb_common
        spec2 = importlib.util.spec_from_file_location("ceb_c_decomp", CEB_TOOLS / "c_decomp.py")
        c_decomp = importlib.util.module_from_spec(spec2)
        spec2.loader.exec_module(c_decomp)
    finally:
        if saved is not None:
            sys.modules["common"] = saved
        else:
            sys.modules.pop("common", None)
    assert ceb_common.SCORE_MIN == SCORE_MIN
    return ceb_common, c_decomp


CEB_COMMON, C_DECOMP = _load_ceb()


def ann_file(split: str) -> Path:
    assert split in C.SPLITS, split
    return C.ANN_DIR / f"instances_{split}.json"


def frame_phase(split: str) -> dict[str, int]:
    m = C.read_json(C.MANIFEST_DIR / f"{split}.json")
    return {f["frame"]: int(f["label"]) for c in m["clips"] for f in c["frames"]}


def phase_names() -> list[str]:
    vocab = C.read_json(C.MANIFEST_DIR / "phase_vocab.json")
    return [k for k, _ in sorted(vocab.items(), key=lambda kv: kv[1])]


def phase_table() -> dict:
    """Fold A の train の術具注釈のあるフレームで、工程ごとに現れた術具クラスの表。"""
    ann = C.read_json(ann_file("train"))
    names = [c["name"] for c in sorted(ann["categories"], key=lambda c: c["id"])]
    fp = frame_phase("train")
    pn = phase_names()
    present = {}
    for a in ann["annotations"]:
        present.setdefault(a["image_id"], set()).add(int(a["category_id"]))
    n_phase = np.zeros(len(pn), dtype=np.int64)
    n_both = np.zeros((len(pn), len(names)), dtype=np.int64)
    no_phase, videos = 0, set()
    for im in ann["images"]:
        stem = Path(im["file_name"]).stem
        videos.add(C.video_of(stem))
        p = fp.get(stem)
        if p is None:
            no_phase += 1
            continue
        n_phase[p] += 1
        for c in present.get(im["id"], ()):
            n_both[p, c] += 1
    return {"phase_names": pn, "class_names": names, "train_videos": sorted(videos), "train_images": len(ann["images"]),
            "train_images_without_phase": no_phase, "n_phase": n_phase.tolist(), "n_both": n_both.tolist(),
            "absent_pairs": [[pn[p], names[c]] for p in range(len(pn)) if n_phase[p] > 0
                             for c in range(len(names)) if n_both[p, c] == 0],
            "phases_not_in_train": [pn[p] for p in range(len(pn)) if n_phase[p] == 0]}


_TABLE = None


def table() -> dict:
    global _TABLE
    if _TABLE is None:
        _TABLE = phase_table()
    return _TABLE


def phase_mismatch(split: str, ann: dict, P: dict, tbl: dict | None = None, fp: dict | None = None) -> dict:
    """P は score 0.05 以上に絞った予測の配列（CEB_COMMON.arrays の形）。"""
    tbl = tbl or table()
    fp = fp if fp is not None else frame_phase(split)
    pn, names = tbl["phase_names"], tbl["class_names"]
    absent = {(pn.index(p), names.index(c)) for p, c in tbl["absent_pairs"]}
    unseen_phase = {pn.index(p) for p in tbl["phases_not_in_train"]}
    img_phase = {}
    for im in ann["images"]:
        p = fp.get(Path(im["file_name"]).stem)
        if p is not None:
            img_phase[int(im["id"])] = p
    n, n_unseen, n_nophase = 0, 0, 0
    by_class = {}
    for i, c in zip(P["image_id"].tolist(), P["category_id"].tolist()):
        p = img_phase.get(int(i))
        if p is None:
            n_nophase += 1
        elif p in unseen_phase:
            n_unseen += 1
        elif (p, int(c)) in absent:
            n += 1
            by_class[names[int(c)]] = by_class.get(names[int(c)], 0) + 1
    return {"count": n, "count_in_phases_not_in_train": n_unseen, "preds_without_phase": n_nophase,
            "count_readB": n + n_unseen, "images_without_phase": len(ann["images"]) - len(img_phase), "by_class": by_class}


def full(split: str, results: list, img_ids=None) -> dict:
    """主指標と全ての副指標。results は COCO の検出結果の list（image_id, category_id, bbox, score）。"""
    af = ann_file(split)
    out = M.summary(af, results, img_ids)
    ann = C.read_json(af)
    if img_ids is not None:
        keep_ids = set(int(i) for i in img_ids)
        ann = {**ann, "images": [im for im in ann["images"] if int(im["id"]) in keep_ids],
               "annotations": [a for a in ann["annotations"] if int(a["image_id"]) in keep_ids]}
    out.update(secondary(ann, results, frame_phase(split)))
    return out


def secondary(ann: dict, results: list, fp: dict, tbl: dict | None = None) -> dict:
    """取り違えの件数と工程に合わない検出の件数（score 0.05 以上の予測）。fp はフレーム名 → 正解の工程。"""
    out = {}
    names = [c["name"] for c in sorted(ann["categories"], key=lambda c: c["id"])]
    G = CEB_COMMON.gt_arrays(ann)
    P = CEB_COMMON.arrays(results)
    dec = C_DECOMP.run(G, P, names)
    Pf = CEB_COMMON.subset(P, np.flatnonzero(P["score"] >= SCORE_MIN))
    n_img = len(ann["images"])
    pm = phase_mismatch(None, ann, Pf, tbl=tbl, fp=fp)
    out["n_frames"] = n_img
    out["confusion_gt_side"] = {k: {"count": dec["totals"][k]["confusion"], "per_frame": dec["totals"][k]["confusion"] / n_img}
                                for k in ("r1", "r2")}
    out["confusion_pred_side"] = {"count": dec["totals"]["pred"]["confusion"], "per_frame": dec["totals"]["pred"]["confusion"] / n_img}
    out["decomp_totals"] = dec["totals"]
    out["decomp_all_sums_ok"] = dec["all_sums_ok"]
    out["n_pred_ge_0.05"] = dec["n_pred_ge_0.05"]
    out["phase_mismatch"] = {**pm, "per_frame": pm["count"] / n_img, "per_frame_readB": pm["count_readB"] / n_img}
    return out


def load_results(path) -> list:
    return M.load_results(path)


if __name__ == "__main__":
    # 表だけを書く（train だけから作る。出力先に置く）
    t = table()
    C.write_json(C.DEST / "phase_class_table.json", t)
    print(json.dumps({k: t[k] for k in ("train_videos", "train_images", "train_images_without_phase", "phases_not_in_train")}),
          "absent_pairs", len(t["absent_pairs"]))
