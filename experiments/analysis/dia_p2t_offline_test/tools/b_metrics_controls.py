"""完了判定 f: 副指標の道具が作り物の入力で期待どおりの値を返す（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task B-2）。

metrics.secondary（metrics.full が test と val で呼ぶものと同じ関数）に作り物の注釈・予測・工程・表を渡す。

- 取り違えを一件、工程に合わない検出を一件だけ含む作り物 → それぞれ一件。足切り（score 0.05）の下に、同じ種類の予測を
  置いても数えない
- どちらも含まない作り物 → 零件
- 取り違えの集計が実物で 11-22 の契約の記録と一致すること（塔 2 の Fold A の val）は scores/val/plain.json と
  experiments/analysis/dtower_class_error_breakdown/c/decomp_T2_A.json の totals で確かめる
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import metrics as MT  # noqa: E402

NAMES = [f"c{i}" for i in range(5)]
BOX_A = [10.0, 10.0, 50.0, 50.0]
BOX_B = [200.0, 200.0, 40.0, 40.0]
FAR = [400.0, 10.0, 30.0, 30.0]


def synth_ann() -> dict:
    return {"images": [{"id": 1, "file_name": "x/91_1_0001.jpg", "width": 640, "height": 480},
                       {"id": 2, "file_name": "x/91_1_0002.jpg", "width": 640, "height": 480}],
            "annotations": [{"id": 11, "image_id": 1, "category_id": 0, "bbox": BOX_A, "area": 2500.0, "iscrowd": 0},
                            {"id": 12, "image_id": 2, "category_id": 1, "bbox": BOX_B, "area": 1600.0, "iscrowd": 0}],
            "categories": [{"id": i, "name": n} for i, n in enumerate(NAMES)]}


FP = {"91_1_0001": 0, "91_1_0002": 1}
TBL = {"phase_names": ["p0", "p1"], "class_names": NAMES, "absent_pairs": [["p1", "c3"]], "phases_not_in_train": []}


def det(img, cls, box, score):
    return {"image_id": img, "category_id": cls, "bbox": list(box), "score": score}


def main():
    ann = synth_ann()
    one_each = [det(1, 2, BOX_A, 0.9), det(2, 1, BOX_B, 0.9), det(2, 3, FAR, 0.5)]
    below = [det(1, 4, BOX_A, 0.01), det(2, 3, FAR, 0.02)]
    neither = [det(1, 0, BOX_A, 0.9), det(2, 1, BOX_B, 0.9), det(2, 2, FAR, 0.5)]
    cases = {"one_each": one_each, "one_each_plus_below_cutoff": one_each + below, "neither": neither,
             "neither_plus_below_cutoff": neither + below}
    expect = {"one_each": (1, 1, 1), "one_each_plus_below_cutoff": (1, 1, 1), "neither": (0, 0, 0),
              "neither_plus_below_cutoff": (0, 0, 0)}
    out = {}
    for k, res in cases.items():
        s = MT.secondary(ann, res, FP, tbl=TBL)
        got = (s["confusion_gt_side"]["r1"]["count"], s["confusion_gt_side"]["r2"]["count"], s["phase_mismatch"]["count"])
        out[k] = {"got_r1_r2_phase": got, "expected": expect[k], "ok": got == expect[k],
                  "per_frame": (s["confusion_gt_side"]["r1"]["per_frame"], s["phase_mismatch"]["per_frame"])}
    ours = C.read_json(C.DEST / "scores/val/plain.json")["metrics"]["decomp_totals"]
    rec = C.read_json(C.ROOT / "experiments/analysis/dtower_class_error_breakdown/c/decomp_T2_A.json")["totals"]
    out["real_plain_val_equals_1122_T2_A"] = {"ours": ours, "record": rec, "ok": ours == rec}
    out["pass"] = all(v["ok"] for v in out.values())
    C.write_json(C.DEST / "b_metrics_controls.json", out)
    print({k: (v["got_r1_r2_phase"] if "got_r1_r2_phase" in v else v["ok"]) for k, v in out.items() if isinstance(v, dict)},
          out["pass"])


if __name__ == "__main__":
    main()
