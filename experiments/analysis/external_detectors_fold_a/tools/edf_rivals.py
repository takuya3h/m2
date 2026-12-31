"""比べる相手の予測の在りか（val の予測だけ）と、記録の値。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402

B, P = C.M / "experiments/baselines", C.PILOT
G = P / "T-2026-12-29-grasp-mask-passing-ways/preds"
OWN = C.S / "preds_rivals"
# 名前 → (予測, 記録の値, 記録の在りか)
RIVALS = {
    "tower_s42": (P / "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/identity/plain_val_preds.json.gz", B / "stage1_dtower_r2/dcoco_foldA_seed42/metrics.json"),
    "tower_s123": (P / "T-2026-11-01-stage2-w23-bengio/b/plain_val_preds_seed123.json.gz", B / "stage1_dtower_r2/dcoco_foldA_seed123/metrics.json"),
    "tower_s456": (OWN / "tower_s456.detections.json.gz", B / "stage1_dtower_r2/dcoco_foldA_seed456/metrics.json"),
    "search_b6_s42": (OWN / "search_b6_s42.detections.json.gz", B / "stage1_dtower_batch/dtowerbatch_b6_dcoco_foldA_seed42/metrics.json"),
    "search_b6_s123": (OWN / "search_b6_s123.detections.json.gz", B / "stage1_dtower_batch/dtowerbatch_b6_dcoco_foldA_seed123/metrics.json"),
    "search_rerun_s42": (P / "T-2026-11-07-dtower-rerun/runs/dtowerrerun_p12_dcoco_foldA_seed42/eval_val.detections.json.gz", B / "stage1_dtower_rerun/dtowerrerun_p12_dcoco_foldA_seed42/metrics.json"),
    "search_rerun_s123": (P / "T-2026-11-07-dtower-rerun/runs/dtowerrerun_p12_dcoco_foldA_seed123/eval_val.detections.json.gz", B / "stage1_dtower_rerun/dtowerrerun_p12_dcoco_foldA_seed123/metrics.json"),
    **{f"handgrasp_s{s}": (G / f"s0_P_s{s}.json.gz", C.M / f"experiments/analysis/grasp_mask_passing_ways/s0/P_s{s}.json") for s in (42, 123, 456)},
}
CKPT = {"tower_s456": B / "stage1_dtower_r2/dcoco_foldA_seed456/work/best_ap.pth", **{f"search_b6_s{s}": P / f"T-2026-11-06-dtower-batch-search/runs/dtowerbatch_b6_dcoco_foldA_seed{s}/best_ap.pth" for s in (42, 123)}}


def recorded(f):
    d = C.load(f)
    return d["eval_detection_mAP"] if "eval_detection_mAP" in d else d["val"]["mAP"] if isinstance(d.get("val"), dict) else d.get("mAP", d.get("val/mAP"))


def score():
    import edf_eval as E
    gt, have = E.gt_val(), {k: v for k, v in RIVALS.items() if v[0].exists()}
    r, out = E.evaluate({k: (gt, v[0]) for k, v in have.items()}), {}
    for k, (p, f) in have.items():
        out[k] = {"pred": str(p), "pred_sha256": C.sha256(p), "recorded_mAP": recorded(f), "record": str(f), "diff": r[k]["all"]["mAP"] - recorded(f), "scores": r[k]}
        print(k, out[k]["recorded_mAP"], r[k]["all"]["mAP"], out[k]["diff"], r[k]["all"]["six"])
    C.write_json(C.O / "records/rivals.json", out)


if __name__ == "__main__":
    C.log_reads("rivals")
    score()
