"""調査 4 の評価の道具と対照（SPEC §7.2・§7.3、完了判定 j・k・m）。本体の .venv の pycocotools。GPU は使わない。
評価の値は、動作の確認のための記録で、性能として読まない。

    python hdp_eval.py <モデル>/<run> [...]      例: dfine/b8 rfdetr/b4
出力: records/trials.json（試走・推論・評価・対照のまとめ）"""
from __future__ import annotations

import contextlib
import copy
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402
import hdp_flip as F  # noqa: E402

GT = C.P / "trial/data/val.json"


def evaluate(gt, pred):
    from pycocotools.cocoeval import COCOeval as Evaluator

    with contextlib.redirect_stdout(io.StringIO()):
        e = Evaluator(gt, gt.loadRes(pred), "bbox")
        e.evaluate()
        e.accumulate()
        e.summarize()
    return {"AP": float(e.stats[0]), "AP50": float(e.stats[1])}


def swap(pred):
    out = copy.deepcopy(pred)
    for x in out:
        x["category_id"] = F.LR_SWAP[x["category_id"]]
    return out


def main():
    from pycocotools.coco import COCO

    with contextlib.redirect_stdout(io.StringIO()):
        gt = COCO(str(GT))
    perfect = [{"image_id": a["image_id"], "category_id": a["category_id"], "bbox": a["bbox"], "score": 1.0} for a in gt.dataset["annotations"]]
    res = {"task_id": C.TASK, "note": "試走は動作の確認であり、AP は性能として読まない", "gt": {"images": len(gt.imgs), "annotations": len(gt.anns), "videos": sorted({C.video(C.stem(i["file_name"])) for i in gt.imgs.values()})},
           "control_gt_as_prediction": evaluate(gt, perfect), "control_gt_lr_swapped": evaluate(gt, swap(perfect)), "models": {}}
    for arg in sys.argv[1:]:
        run = C.P / "trial" / arg
        pred = C.load(run / "pred_val.json")
        m, z, inf = C.load(run / "meter.json"), C.load(run.parent / f"{run.name}_zero/meter.json"), C.load(run / "infer.json")
        a, b = evaluate(gt, pred), evaluate(gt, swap(pred))
        res["models"][m["model"] + ("_swinl" if m.get("variant") == "swinl" else "")] = {"run": arg, "train": m, "zero": z, "infer": inf, "eval_not_performance": a, "eval_lr_swapped": b, "predictions_from_images": len({x["image_id"] for x in pred}),
                                     "checks": {"backward_200": m["backward_calls"] == 200, "loss_all_finite": m["loss_all_finite"], "zero_memory_smaller": z["max_memory_allocated_bytes"] < m["max_memory_allocated_bytes"] and z["device_used_bytes_max"] < m["device_used_bytes_max"],
                                                "zero_has_no_steps": z["optimizer_steps"] == 0, "lr_swap_lowers_ap": b["AP"] < a["AP"]}}
    seen = set(res["gt"]["videos"]) | {v for m in res["models"].values() for v in m["train"]["train_videos"]}
    res["videos_passed_to_models"] = {"videos": sorted(seen), "common_with_test": sorted(seen & C.TEST_VIDEOS), "control_with_04_added": sorted((seen | {"04"}) & C.TEST_VIDEOS)}
    try:
        C.videos_checked(["09_1_0001", "04_1_0001"], "対照")
        res["videos_passed_to_models"]["guard_stops_on_04"] = False
    except RuntimeError:
        res["videos_passed_to_models"]["guard_stops_on_04"] = True
    C.write_json(C.REC / "trials.json", res)
    print({k: v for k, v in res.items() if k != "models"})
    for k, v in res["models"].items():
        print(k, v["eval_not_performance"], v["eval_lr_swapped"], v["checks"])


if __name__ == "__main__":
    main()
