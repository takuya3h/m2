"""完了判定 b: 既定の道が変わっていない（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task B-3・B-4）。

1. 過去の設定の試走（b_smoke.sh）を、train_t1b.py を直す前に二本（before1・before2）、直した後に
   足した選択肢なし（after_default）とあり（after_option）で回したものを突き合わせる。
   突き合わせるもの: t1b_result.json の数値（学習前と epoch ごとの mAP、クラス別の値、凍結部の要約値）、
   best_t1b.pth の重み、val の予測（学習前と結果）の展開後の sha256
2. 検出塔単独の val の値（pd_eval.py --cfg plain）を記録（0.3 の 1）と並べる。記録は 7 桁の表示なので 5e-8 以内を一致とする
3. 陽性対照: 値を小さくずらした写しでは一致の検査が落ちる

    .venv/bin/python experiments/analysis/dia_p2t_offline_test/tools/b_default_path.py
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

SMOKE = C.STORE / "b_smoke"
KEYS = ("init_mAP", "mAP", "final_mAP", "best_epoch", "final_epoch", "frozen_digest_before", "frozen_digest_after",
        "per_epoch_eval", "init_per_class_coco_map", "per_class_coco_map")


def record(label: str) -> dict:
    run = SMOKE / label / "run"
    res = C.read_json(run / "t1b_result.json")
    st = torch.load(SMOKE / label / "ckpt/best_t1b.pth", map_location="cpu")["model"]
    preds = {p.name: hashlib.sha256(gzip.open(p).read()).hexdigest() for p in sorted((run / "predictions").glob("*.json.gz"))}
    return {"result": {k: res[k] for k in KEYS}, "weights": {k: v.double().tolist() for k, v in st.items()},
            "preds": {k: v for k, v in preds.items() if k in ("val_inj_ep-1.json.gz", "val_inj_best.json.gz")},
            "exit_code": (SMOKE / label / "exit_code.txt").read_text().strip(),
            "each_epoch_files": sorted(p.name for p in (SMOKE / label / "ckpt").glob("epoch*.pth")),
            "all_pred_files": sorted(preds)}


def same(a: dict, b: dict) -> bool:
    return a["result"] == b["result"] and a["weights"] == b["weights"] and a["preds"] == b["preds"]


def main():
    recs = {k: record(k) for k in ("before1", "before2", "after_default", "after_option")}
    out = {"labels": list(recs), "train_t1b_sha256_after": C.sha256(C.ROOT / "scripts/train_t1b.py"),
           "summary": {k: {"init_mAP": v["result"]["init_mAP"], "per_epoch_mAP": [e["mAP"] for e in v["result"]["per_epoch_eval"]],
                           "preds": v["preds"], "exit_code": v["exit_code"], "each_epoch_files": v["each_epoch_files"],
                           "all_pred_files": v["all_pred_files"]} for k, v in recs.items()},
           "before1_eq_before2": same(recs["before1"], recs["before2"]),
           "after_default_eq_before1": same(recs["after_default"], recs["before1"]),
           "after_option_eq_before1": same(recs["after_option"], recs["before1"]),
           "after_default_has_no_epoch_files": recs["after_default"]["each_epoch_files"] == [],
           "after_option_epoch_files": recs["after_option"]["each_epoch_files"]}
    # 陽性対照: 学習前の mAP を 1e-6 だけずらした写し、重みを一つ 1e-7 だけずらした写し
    bad1 = copy.deepcopy(recs["after_default"])
    bad1["result"]["init_mAP"] += 1e-6
    bad2 = copy.deepcopy(recs["after_default"])
    k0 = next(iter(bad2["weights"]))
    w = bad2["weights"][k0]
    while isinstance(w[0], list):
        w = w[0]
    w[0] += 1e-7
    out["control_shifted_init_mAP_eq"] = same(bad1, recs["before1"])
    out["control_shifted_weight_eq"] = same(bad2, recs["before1"])
    # 2. 検出塔単独の val
    plain = C.read_json(C.STORE / "plain/pd_plain_val.json")
    m = plain["metrics"]
    tol = 5e-8
    cmp = {k: {"measured": m[k], "record": v, "diff": m[k] - v, "match": abs(m[k] - v) <= tol} for k, v in C.DET_RECORD_VAL.items()}
    out["plain_val_vs_record"] = cmp
    out["plain_val_det_ckpt_sha256_ok"] = plain["det_ckpt_sha256"] == C.DET_SHA256
    out["plain_val_eval_detection_mAP"] = plain["eval_detection_mAP"]
    shifted = {k: abs((m[k] + 1e-6) - v) <= tol for k, v in C.DET_RECORD_VAL.items()}
    out["control_plain_shifted_match"] = shifted
    ok = (out["before1_eq_before2"] and out["after_default_eq_before1"] and out["after_option_eq_before1"]
          and out["after_default_has_no_epoch_files"] and out["after_option_epoch_files"] == ["epoch-1.pth", "epoch0.pth"]
          and not out["control_shifted_init_mAP_eq"] and not out["control_shifted_weight_eq"]
          and all(v["match"] for v in cmp.values()) and not any(shifted.values()) and out["plain_val_det_ckpt_sha256_ok"])
    out["pass"] = bool(ok)
    C.write_json(C.DEST / "b_default_path.json", out)
    print({k: out[k] for k in ("before1_eq_before2", "after_default_eq_before1", "after_option_eq_before1",
                               "after_option_epoch_files", "control_shifted_init_mAP_eq", "control_shifted_weight_eq",
                               "control_plain_shifted_match", "pass")})
    print({k: (v["measured"], v["diff"]) for k, v in cmp.items()})


if __name__ == "__main__":
    main()
