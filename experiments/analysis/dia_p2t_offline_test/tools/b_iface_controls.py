"""完了判定 c と d の対照（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task B-4）。.venv-relation-detr で動かす。

c: P2L と P1 の両方で、学習前（界面は零初期化）の val の予測が検出塔単独と一致する。陽性対照として界面の最後の層を乱数にすると、
   信号のある腕で値が変わる。scripts/stage2pilot/pd_eval.py を、八次元の設定（tools/configs）と作り物の八次元の信号で呼ぶ
d: 学ぶパラメータの名前の集合（train_t1b.set_trainable(model, "film")）が界面の重み（phase_iface.*）と一致する。
   陰性対照として検出塔のパラメータを一つ混ぜた集合では一致しない。凍結部の要約値（train_t1b.frozen_digest）は、試走の前後で一致し
   （t1b_result.json）、検出塔の重みを一つずらすと変わる

    CUDA_VISIBLE_DEVICES=0 .venv-relation-detr/bin/python .../b_iface_controls.py --part d
    .venv-relation-detr/bin/python .../b_iface_controls.py --part c-collect   （pd_eval の出力を集める）
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

OUT = C.STORE / "b_iface"


def part_d() -> dict:
    sys.path.insert(0, str(C.BODY / "scripts"))
    os.environ.setdefault("EGO_BODY", str(C.BODY))
    import torch
    import train_t1b as t1b
    res = {}
    for typ, spec in C.TYPES.items():
        cfg = str(C.TOOLS / "configs" / f"pd_{spec['iface']}_d8.py")
        model = t1b.build_model(torch.device("cpu"), 42, cfg, ckpt_override=str(C.DET_CKPT))
        t1b.set_trainable(model, spec["trainable"])
        trainable = sorted(n for n, p in model.named_parameters() if p.requires_grad)
        iface = sorted(n for n, _ in model.named_parameters() if n.startswith("phase_iface"))
        det_one = next(n for n, _ in model.named_parameters() if not n.startswith("phase"))
        before = t1b.frozen_digest(model)
        with torch.no_grad():
            p = dict(model.named_parameters())[det_one]
            p.view(-1)[0] += 1e-3
        after_shift = t1b.frozen_digest(model)
        smoke = C.STORE / "b_runs/runs" / f"dia_{typ}_pred_noCF_seed42_smoke/work/t1b_result.json"
        sr = C.read_json(smoke)
        res[typ] = {"trainable": trainable, "iface": iface, "n_trainable": int(sum(dict(model.named_parameters())[n].numel()
                                                                                    for n in trainable)),
                    "match": trainable == iface, "control_with_detector_param": det_one,
                    "control_match": sorted(trainable + [det_one]) == iface,
                    "smoke_frozen_before_eq_after": sr["frozen_digest_before"] == sr["frozen_digest_after"],
                    "control_frozen_digest_changes_when_detector_shifted": before != after_shift}
        res[typ]["ok"] = (res[typ]["match"] and not res[typ]["control_match"] and res[typ]["smoke_frozen_before_eq_after"]
                          and res[typ]["control_frozen_digest_changes_when_detector_shifted"])
    res["pass"] = all(v["ok"] for v in res.values() if isinstance(v, dict))
    return res


def part_c_collect() -> dict:
    plain = C.read_json(C.STORE / "plain/pd_plain_val.json")
    res = {"plain_AP": plain["metrics"]["AP"]}
    for typ in C.TYPES:
        r = {}
        for kind in ("init", "perturb"):
            d = C.read_json(OUT / f"{typ}_{kind}.json")
            r[kind] = {"AP": d["metrics"]["AP"], "target_AP": d["metrics"]["target_AP"], "diff_vs_plain": d["diff_vs_ref"],
                       "cfg": d["cfg"], "signal_val": d["signal_val"], "dim": d["dim"], "zero_ctx": d["zero_ctx"],
                       "missing_are_interface_only": d["load_report"]["missing_are_interface_only"],
                       "non_interface_digest": d["non_interface_digest"]}
        i, p = r["init"], r["perturb"]
        r["init_equal_plain"] = (i["diff_vs_plain"]["comparable"] and i["diff_vs_plain"]["max_abs_score_diff"] == 0.0
                                 and i["diff_vs_plain"]["max_abs_bbox_diff_px"] == 0.0 and i["diff_vs_plain"]["label_mismatch"] == 0
                                 and i["AP"] == plain["metrics"]["AP"])
        pd = p["diff_vs_plain"]
        r["perturb_changes"] = (not pd["comparable"]) or pd["max_abs_score_diff"] > 0 or pd["label_mismatch"] > 0
        r["perturb_AP_changes"] = p["AP"] != plain["metrics"]["AP"]
        r["ok"] = r["init_equal_plain"] and r["perturb_changes"] and i["dim"] == 8 and not i["zero_ctx"]
        res[typ] = r
    res["pass"] = all(res[t]["ok"] for t in C.TYPES)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=("d", "c-collect"), required=True)
    a = ap.parse_args()
    if a.part == "d":
        res = part_d()
        C.write_json(C.DEST / "b_iface_d.json", res)
    else:
        res = part_c_collect()
        C.write_json(C.DEST / "b_iface_c.json", res)
    print({k: (v.get("ok") if isinstance(v, dict) else v) for k, v in res.items()})


if __name__ == "__main__":
    main()
