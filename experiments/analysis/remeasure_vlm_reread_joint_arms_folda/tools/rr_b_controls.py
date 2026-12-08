"""Task B-3: 完了判定 c・d・e・f の対照（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda）。本体の .venv。

    iface     c: Task D の全ての群の腕（群 1〜5）で、「最初から学ぶ」の学習前（乱数で初期化した時間ヘッド ＋ 零で初期化した interface）の
              出力が、同じ重みの時間ヘッドだけの出力と一致すること。対照: interface の最後の層を乱数にすると、入力のある腕で出力が変わる
    signals   e: 入れ替えの信号（VLM v1、D3-L2、グラフ DGH）の値の集まりの hash が元と一致し、行が対応表どおりで、対応が変わった割合が高い。
              対照: 恒等の並べ替えでは値が変わった割合が 0
    rc1       f: 混ぜる重み a = 0 の検出の値が検出塔の元の val の値と一致（クラス別まで）。対照: a = 0.05 で値が変わる
    compare   d: 二つの run の val の確率（val_probs_best.npz）が全て一致するか（同じ比べ方で、一致する組と一致しない組を並べる）
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import rr_common as RR
import rr_joint_train as J
import torch
from rr_common import C

import b_signals as BS  # 前の契約の入れ替えの統計（stats・multiset_hash）

S = Path("/home/ubuntu/slocal2/stage2pilot_store")
MAP = S / "T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle"
GROUPS = {1: [("vlm", arm, 1) for arm in ("empty", "pred", "shuffle")],
          2: [("all", arm, 1) for arm in ("empty", "pred")],
          3: [("d3", arm, 1) for arm in ("empty", "pred", "shuffle", "rescored")],
          4: [("gr", arm, 1) for arm in ("empty", "D", "DGH-U", "DGH", "DGH-S")],
          5: [("gr", arm, 2) for arm in ("DGH-U", "DGH", "DGH-S")]}


class Args:
    pass


def cmd_iface(a):
    feats = C.load_features()
    _, val_v = RR.video_data("val", feats)
    out = {"task_id": RR.TASK_ID, "vlm_dir": str(RR.VLM_V1), "all_d3": "rescored", "cases": {}}
    for gid, cases in GROUPS.items():
        for group, arm, L in cases:
            args = Args()
            args.group, args.arm, args.gr_L, args.all_d3, args.vlm_dir = group, arm, L, "rescored", str(RR.VLM_V1)
            RR.seed_all(42)
            head = J.scratch_head()
            head_alone = __import__("copy").deepcopy(head).cuda().eval()
            parts = J.parts_for(args, "val")
            model = J.build(args, head.cuda().eval(), parts).cuda()
            J.T.apply_scope(model, "W3")
            data = J.make_data(val_v, parts)
            model.eval()
            d0 = J.max_diff_vs_head(model, head_alone, data, group)
            with torch.no_grad():
                g = torch.Generator().manual_seed(1234)
                for p in model.iface_last_params():
                    p.copy_((torch.randn(p.shape, generator=g) * 0.05).to(p.device))
            d1 = J.max_diff_vs_head(model, head_alone, data, group)
            key = f"{gid}:{group}{'-L' + str(L) if group in ('gr', 'all') else ''}_{arm}"
            out["cases"][key] = {"identity_max_abs_logit_diff": d0, "perturbed_max_abs_logit_diff": d1,
                                 "signals": {k: s.record() for k, s in parts.items()}}
            print(f"{key}: identity {d0} perturbed {d1}", flush=True)
    out["c_pass"] = all(v["identity_max_abs_logit_diff"] == 0.0 for v in out["cases"].values())
    out["c_control_pass"] = all(v["perturbed_max_abs_logit_diff"] > 0 for k, v in out["cases"].items() if not k.endswith("_empty"))
    RR.write_json(a.out, out)
    print("c_pass", out["c_pass"], "control", out["c_control_pass"])


def cmd_signals(a):
    srcs = {"vlm_v1": ({p: RR.VLM_V1 / f"vec_{p}.npz" for p in ("train", "val")},
                       {p: RR.VLM_V1 / f"vec_shuffle_{p}.npz" for p in ("train", "val")}),
            "d3": ({p: J.files("d3", "pred", RR.VLM_V1)[p] for p in ("train", "val")},
                   {p: J.files("d3", "shuffle", RR.VLM_V1)[p] for p in ("train", "val")}),
            "gr_DGH": ({p: J.files("gr", "DGH", RR.VLM_V1)[p] for p in ("train", "val")},
                       {p: J.files("gr", "DGH-S", RR.VLM_V1)[p] for p in ("train", "val")})}
    rep = {"task_id": RR.TASK_ID, "mapping_dir": str(MAP), "signals": {}}
    for kind, (src, shuf) in srcs.items():
        for part in ("train", "val"):
            mp = json.loads((MAP / f"mapping_{part}.json").read_text())["mapping"]
            with np.load(src[part]) as d:
                frames = [str(f) for f in d["frame_ids"]]
                x = d["x"]
            with np.load(shuf[part]) as d:
                assert [str(f) for f in d["frame_ids"]] == frames
                y = d["x"]
            C.assert_no_test(frames, f"signals {kind} {part}")
            ident = {f: f for f in frames}
            rep["signals"][f"{kind}/{part}"] = {
                "source": str(src[part]), "source_sha256": C.sha256(src[part]), "shuffle": str(shuf[part]),
                "shuffle_sha256": C.sha256(shuf[part]), "shape": list(x.shape),
                "n_distinct_rows": int(len(np.unique(x.reshape(len(x), -1), axis=0))),
                "stats": BS.stats(x, y, frames, mp), "control_identity": BS.stats(x, x, frames, ident)}
    rep["e_pass"] = all(r["stats"]["multiset_hash_equal"] and r["stats"]["rows_follow_mapping"] and r["stats"]["frac_value_changed"] > 0.9
                        for r in rep["signals"].values())
    rep["e_control_pass"] = all(r["control_identity"]["frac_value_changed"] == 0.0 for r in rep["signals"].values())
    RR.write_json(a.out, rep)
    for k, r in rep["signals"].items():
        print(k, r["shape"], r["n_distinct_rows"], {kk: r["stats"][kk] for kk in ("multiset_hash_equal", "rows_follow_mapping",
                                                                                   "frac_value_changed")},
              "| identity", r["control_identity"]["frac_value_changed"])
    print("e_pass", rep["e_pass"], "control", rep["e_control_pass"])


def cmd_rc1(a):
    from rc1_eval import Evaluator
    ev = Evaluator(procs=4)
    orig = ev.evaluate_original()
    qpath = RR.OLD_O / "runs/phase1/rc1_cls_017_R-HC_lr0.333333_L50_seed42/predictions/val_q_best.npy"
    q = np.load(qpath)
    r0, r005 = ev.evaluate([(q, 0.0), (q, 0.05)])
    ev.close()
    out = {"q": str(qpath), "q_sha256": C.sha256(qpath), "original_saved_top300": orig, "a0": r0, "a0.05": r005,
           "det_record_AP": C.DET_RECORD["AP"],
           "f_pass": r0["mAP"] == orig["mAP"] == C.DET_RECORD["AP"] and r0["per_class_AP"] == orig["per_class_AP"],
           "f_control_pass": r005["mAP"] != orig["mAP"]}
    RR.write_json(a.out, out)
    for k in ("original_saved_top300", "a0", "a0.05"):
        print(k, out[k]["mAP"], out[k]["target_AP"], out[k]["confusions"])
    print("f_pass", out["f_pass"], "control", out["f_control_pass"])


def probs(path):
    with np.load(path) as d:
        return {k: d[k] for k in d.files}


def cmd_compare(a):
    rows = []
    for spec in a.pairs:
        name, x, y = spec.split("=", 2)[0], *spec.split("=", 2)[1].split(",")
        px, py = probs(Path(x) / "predictions/val_probs_best.npz"), probs(Path(y) / "predictions/val_probs_best.npz")
        same_keys = set(px) == set(py)
        diff = max(float(np.abs(px[k] - py[k]).max()) for k in px) if same_keys else None
        mx, my = (json.loads((Path(p) / "metrics.json").read_text()) for p in (x, y))
        rows.append({"name": name, "x": x, "y": y, "equal": same_keys and all(np.array_equal(px[k], py[k]) for k in px),
                     "max_abs_diff": diff, "x_jaccard": mx["phase_jaccard"], "y_jaccard": my["phase_jaccard"],
                     "x_best_epoch": mx["best_epoch"], "y_best_epoch": my["best_epoch"]})
        print(rows[-1])
    RR.write_json(a.out, {"task_id": RR.TASK_ID, "pairs": rows})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["iface", "signals", "rc1", "compare"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--pairs", nargs="*", default=[], help="compare: 名前=実験フォルダ1,実験フォルダ2")
    a = ap.parse_args()
    {"iface": cmd_iface, "signals": cmd_signals, "rc1": cmd_rc1, "compare": cmd_compare}[a.cmd](a)


if __name__ == "__main__":
    main()
