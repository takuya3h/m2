"""完了判定 c と d の対照（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task B-4）。.venv-relation-detr で動かす。

c: P2L と P1 の両方で、学習前（界面は零初期化）の val の予測が検出塔単独と一致する。陽性対照として界面の最後の層を乱数にすると、
   信号のある腕で値が変わる。scripts/stage2pilot/pd_eval.py を、八次元の設定（tools/configs）と作り物の八次元の信号で呼ぶ
d: 学ぶパラメータの名前の集合（train_t1b.set_trainable(model, "film")）が界面の重み（phase_iface.*）と一致する。
   陰性対照として検出塔のパラメータを一つ混ぜた集合では一致しない。凍結部の要約値（train_t1b.frozen_digest）は、試走の前後で一致し
   （t1b_result.json）、検出塔の重みを一つずらすと変わる

w2（契約の修正 4 の E）: P1 の W2 の学ぶパラメータの名前の集合（train_t1b.set_trainable(model, "w2")）が、W2 の定義（界面
   phase_iface.* と、decoder の最後の層とそのクラスと枠のヘッド。最後の層の番号は設定の transformer_dec_layers から読む）と一致する。
   陰性対照として定義の外の検出塔のパラメータを一つ混ぜた集合では一致しない。凍結部の要約値は、定義の外の重みを一つずらすと変わり、
   定義の中の重みをずらしても変わらない。検出塔の側の学習率の水準ごとに param_dict.finetune_t1b の群の学習率を記録する

    CUDA_VISIBLE_DEVICES=0 .venv-relation-detr/bin/python .../b_iface_controls.py --part d
    .venv-relation-detr/bin/python .../b_iface_controls.py --part w2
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


def w2_definition(names: list[str], cfg: Path) -> list[str]:
    """W2 の定義（train_t1b.py の w2_parameter_names とは別に、設定の層の数から作る）。"""
    import re
    n_dec = int(re.search(r"^transformer_dec_layers\s*=\s*(\d+)", cfg.read_text(), re.M).group(1))
    last = n_dec - 1
    pre = ("phase_iface.", f"transformer.decoder.layers.{last}.", f"transformer.decoder.class_head.{last}.",
           f"transformer.decoder.bbox_head.{last}.")
    return sorted(n for n in names if n.startswith(pre))


def part_w2() -> dict:
    sys.path.insert(0, str(C.BODY / "scripts"))
    os.environ.setdefault("EGO_BODY", str(C.BODY))
    import torch
    import train_t1b as t1b
    from optimizer import param_dict
    cfg = C.TOOLS / "configs" / "pd_film_d8.py"
    model = t1b.build_model(torch.device("cpu"), 123, str(cfg), ckpt_override=str(C.DET_CKPT))
    t1b.set_trainable(model, "w2")
    params = dict(model.named_parameters())
    trainable = sorted(n for n, p in params.items() if p.requires_grad)
    definition = w2_definition(list(params), cfg)
    outside = next(n for n in params if n.startswith("transformer.decoder.layers.") and n not in definition)
    inside = next(n for n in definition if not n.startswith("phase"))
    before = t1b.frozen_digest(model)
    with torch.no_grad():
        params[inside].view(-1)[0] += 1e-3
    after_inside = t1b.frozen_digest(model)
    with torch.no_grad():
        params[outside].view(-1)[0] += 1e-3
    after_outside = t1b.frozen_digest(model)
    groups = {}
    for lv, val in C.DET_LR_VALUE.items():
        g = param_dict.finetune_t1b(model, lr=float(val), film_lr=5e-4)
        by_name = {id(p): n for n, p in params.items()}
        rows = []
        for grp in g:
            names = [by_name[id(p)] for p in grp["params"]]
            if names:
                rows.append({"lr": grp.get("lr", float(val)), "n_tensors": len(names),
                             "n_params": int(sum(params[n].numel() for n in names)),
                             "interface": all(n.startswith("phase") for n in names), "examples": names[:3]})
        det = [r for r in rows if not r["interface"]]
        groups[lv] = {"value": val, "groups": rows,
                      "interface_lr_is_default": all(r["lr"] == 5e-4 for r in rows if r["interface"]),
                      "detector_lrs": sorted({r["lr"] for r in det}),
                      "detector_lrs_are_value_or_tenth": all(r["lr"] in (float(val), float(val) * 0.1) for r in det)}
    res = {"cfg": str(cfg), "n_trainable_tensors": len(trainable),
           "n_trainable_params": int(sum(params[n].numel() for n in trainable)),
           "trainable": trainable, "definition": definition, "match": trainable == definition,
           "control_with_outside_param": outside, "control_match": sorted(trainable + [outside]) == definition,
           "frozen_digest_unchanged_when_inside_shifted": before == after_inside,
           "frozen_digest_changes_when_outside_shifted": after_inside != after_outside,
           "lr_groups": groups}
    res["pass"] = (res["match"] and not res["control_match"] and res["frozen_digest_unchanged_when_inside_shifted"]
                   and res["frozen_digest_changes_when_outside_shifted"]
                   and all(v["interface_lr_is_default"] and v["detector_lrs_are_value_or_tenth"] for v in groups.values()))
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
    ap.add_argument("--part", choices=("d", "c-collect", "w2"), required=True)
    a = ap.parse_args()
    if a.part == "w2":
        res = part_w2()
        C.write_json(C.DEST / "w2_iface_controls.json", res)
        print({k: v for k, v in res.items() if k not in ("trainable", "definition", "lr_groups")},
              {lv: v["detector_lrs"] for lv, v in res["lr_groups"].items()})
        return
    if a.part == "d":
        res = part_d()
        C.write_json(C.DEST / "b_iface_d.json", res)
    else:
        res = part_c_collect()
        C.write_json(C.DEST / "b_iface_c.json", res)
    print({k: (v.get("ok") if isinstance(v, dict) else v) for k, v in res.items()})


if __name__ == "__main__":
    main()
