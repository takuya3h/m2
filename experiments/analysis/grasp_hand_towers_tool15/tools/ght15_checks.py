"""完了判定の検査（T-2026-12-15-grasp-hand-towers-rebuild-tool15、SPEC §10 の h・i・k と §6 の目録）。本体の .venv。GPU は使わない。

    remeasure  保存した予測（ght15_tower.py evalckpt --save-preds）から val の mask mAP を測り直し、記録の値と比べる（判定 i）
    signals    信号のフレームの集合・交差適合・mask の外接の bounding box を確かめ、目録を書く（判定 h、§6）
    testcheck  各段で通した動画の集合と test の動画の共通を数える（判定 k）
    zeroinit   G3x の学習前の出力が手の入力を足さない同じ重みの出力と一致するか（判定 g）。ght15_tower.py の zeroinit は
               対照の乱数を CPU で作って GPU の重みに掛ける誤りで落ちる。ght15_tower.py を学習の途中で変えないため、ここに置いた
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

PROJ = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(PROJ / "scripts"))
sys.path.insert(0, str(PROJ / "src"))
from grasppilot.g_train import HALVES  # noqa: E402
from stage2pilot import common as C  # noqa: E402

TASK = "T-2026-12-15-grasp-hand-towers-rebuild-tool15"
S = Path("/home/ubuntu/slocal2/stage2pilot_store")
O = S / "grasp_hand_towers_tool15"  # noqa: E741
CUR = S / "grasp_hand_graph/signals/raw"
TOPK = 100
H, W = 1080, 1920


# ---------------------------------------------------------------- remeasure（判定 i）
def coco_map(gt_path, results, img_ids, cats):
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval as CocoEvaluator
    gt = COCO(str(gt_path))
    ev = CocoEvaluator(gt, gt.loadRes(results), "segm")
    ev.params.imgIds = img_ids
    ev.params.catIds = cats
    ev.evaluate()
    ev.accumulate()
    ev.summarize()
    return float(ev.stats[0])


def cmd_remeasure(a):
    p = json.loads(Path(a.preds).read_text())
    ev = json.loads(Path(a.evalout).read_text())
    m = json.loads(Path(a.metrics).read_text())
    res = {"task_id": TASK, "preds": a.preds, "preds_sha256": C.sha256(a.preds), "metrics": a.metrics, "ckpt": p["ckpt"], "sets": {}}
    for name, cats, key in (("main", p["main_classes"], "best_segm_mAP"), ("aux", p["aux_classes"], "best_aux_mAP")):
        if not cats:
            continue
        v = coco_map(p["val_json"], p["results"][name], p["img_ids"], cats)
        rec = m[key]
        shifted = rec + 1e-6
        res["sets"][name] = {"remeasured": v, "evalckpt": ev[f"{name}_mAP"], "recorded_in_metrics": rec,
                             "diff_remeasured_minus_recorded": v - rec, "equal": v == rec,
                             "control_shifted_1e-6": shifted, "control_detected": shifted != v}
        print(name, res["sets"][name], flush=True)
    C.write_json(a.out, res)


# ---------------------------------------------------------------- signals（判定 h と §6 の目録）
def load_sig(prefix):
    z = np.load(str(prefix) + ".npz")
    rep = json.loads(Path(str(prefix) + "_report.json").read_text())
    return z, rep


def crossfit_violations(frame_src):
    """frame_src: [(frame, 当てた塔の半分 g)]。塔 g が学んだ動画のフレームに当てた数（g = all は train の全部を学んでいる）。"""
    fold = C.fold_a()
    learned = {"all": set(fold["train"]), **{k: set(v) for k, v in HALVES.items()}}
    return sum(1 for f, g in frame_src if C.video_of(f) in learned[g])


def bbox_check(z, frames):
    """フレームの番号の集合について、RLE を戻した mask の外接の bounding box と保存した boxes を画素の整数で比べる（max_abs は画素）。"""
    from pycocotools import mask as M
    z = {k: z[k] for k in ("rle_offsets", "mask_hw", "labels", "boxes", "rle_blob")}   # NpzFile は添字のたびに読み直すので一度だけ読む
    off = z["rle_offsets"]
    hw = [int(x) for x in z["mask_hw"]]
    n_inst, n_diff, shapes_ok, max_abs = 0, 0, True, 0
    for k in frames:
        for j in range(TOPK):
            if z["labels"][k, j] < 0:
                continue
            c = bytes(z["rle_blob"][off[k * TOPK + j]:off[k * TOPK + j + 1]])
            m = M.decode({"counts": c, "size": hw})
            shapes_ok &= m.shape == (H, W)
            rows, cols = m.any(1), m.any(0)                                # 行・列ごとの有無（np.nonzero より速い。同じ値）
            if cols.any():
                ys, xs = np.flatnonzero(rows), np.flatnonzero(cols)
                b = np.asarray([xs[0], ys[0], xs[-1] + 1, ys[-1] + 1], np.int64)
            else:
                b = np.zeros(4, np.int64)
            saved = np.rint(z["boxes"][k, j].astype(np.float64) * [W, H, W, H]).astype(np.int64)     # 保存は画素 ÷ 大きさの float32
            d = int(np.abs(b - saved).max())
            max_abs = max(max_abs, d)
            n_diff += d > 0
            n_inst += 1
    return {"instances": n_inst, "boxes_differ": n_diff, "max_abs_diff": max_abs, "mask_shape_1080x1920": bool(shapes_ok)}


def cmd_signals(a):
    rng = np.random.default_rng(42)
    sigs = {}
    for s in a.sig:
        name, prefix = s.split("=", 1)
        sigs[name] = Path(prefix)
    cur_name = {("H1", "train"): "H1_train", ("H2", "train"): "H2_train", ("all", "val"): "all_val"}       # 今の信号の同じ塔・同じ半分
    out = {"task_id": TASK, "rule": {"instances_per_frame": TOPK, "selection": "主クラスの列から選ぶ上位 100（MaskFormerFusionHead.instance_postprocess と同じ）",
                                     "binarize": "元の解像度（1080×1920）の mask の logit > 0（確率 > 0.5）",
                                     "box": "二値 mask の外接矩形を画像の大きさで割った xyxy（空の mask は 0）",
                                     "current_signal_rule": "今の信号（ghg_tower.py infer）も上位 100、箱は mask から作る"},
           "signals": {}, "crossfit": {}}
    frame_src = {}
    for name, prefix in sigs.items():
        z, rep = load_sig(prefix)
        fr = [str(x) for x in z["frame_ids"]]
        cur = CUR / f"{'H4' if rep['tower'].startswith('H4') else 'G3'}_{cur_name[(rep['g'], rep['part'])]}"
        cf = [str(x) for x in np.load(str(cur) + ".npz")["frame_ids"]]
        picks = sorted(rng.choice(len(fr), min(a.bbox_frames, len(fr)), replace=False).tolist())
        bb = bbox_check(z, picks)
        row = {"prefix": str(prefix), "tower": rep["tower"], "applied_tower_half": rep["g"], "part": rep["part"], "videos": rep["videos"],
               "frames": len(fr), "frames_phase_path": rep["frames_phase_path"], "coverage": len(fr) / rep["frames_phase_path"],
               "npz_sha256": C.sha256(str(prefix) + ".npz"), "report_sha256": C.sha256(str(prefix) + "_report.json"),
               "ckpt": rep.get("ckpt"), "ckpt_sha256": rep.get("ckpt_sha256"), "hand_src": rep.get("hand_src"),
               "current_signal": str(cur), "frames_only_new": len(set(fr) - set(cf)), "frames_only_current": len(set(cf) - set(fr)),
               "bbox_check": {"frames": len(picks), **bb}}
        if Path(str(prefix) + "_hand.u8").exists():
            row["hand_u8_sha256"] = C.sha256(str(prefix) + "_hand.u8")
            hi = json.loads(Path(str(prefix) + "_hand_index.json").read_text())
            row["hand_frames"] = len(hi["frames"])
            row["hand_frames_equal_signal_frames"] = hi["frames"] == fr
        out["signals"][name] = row
        print(name, {k: v for k, v in row.items() if k not in ("prefix", "current_signal")}, flush=True)
        if rep["part"] == "train":
            frame_src.setdefault(rep["tower"], []).extend((f, rep["g"]) for f in fr)
        else:
            frame_src.setdefault(rep["tower"] + "_val", []).extend((f, rep["g"]) for f in fr)
        # 箱の対照: 1 個の箱を 1 画素ずらした写しで、違いを数える
        if a.bbox_control and name == a.bbox_control:
            k = picks[0]
            z2 = {key: z[key] for key in z.files}
            z2["boxes"] = z2["boxes"].copy()
            j = int(np.nonzero(z2["labels"][k] >= 0)[0][0])
            z2["boxes"][k, j, 0] += 1.0 / W
            out["bbox_control"] = {"signal": name, "frame": fr[k], "instance": j, **bbox_check(z2, [k])}
    for tw, src in frame_src.items():
        fold = C.fold_a()
        vids = sorted({C.video_of(f) for f, _ in src})
        res = {"frames": len(src), "violations": crossfit_violations(src) if not tw.endswith("_val") else None, "videos": vids}
        if tw.endswith("_val"):
            res["applied_halves"] = sorted({g for _, g in src})
            res["val_from_all"] = res["applied_halves"] == ["all"]
        else:
            res["covers_all_train_videos"] = vids == sorted(fold["train"])
            res["each_frame_once"] = len({f for f, _ in src}) == len(src)
        out["crossfit"][tw] = res
    # 交差適合の対照: train 全体の塔（今の H4_all_train）の信号を数フレーム混ぜた写し
    if a.contaminate:
        tw = a.contaminate
        src = list(frame_src[tw])
        allf = [str(x) for x in np.load(str(CUR / "H4_all_train") + ".npz")["frame_ids"]]
        idx = set(rng.choice(len(src), a.contaminate_n, replace=False).tolist())
        assert {src[i][0] for i in idx} <= set(allf)                     # 混ぜるフレームは train 全体の塔の信号に在る
        mixed = [(f, "all") if i in idx else (f, g) for i, (f, g) in enumerate(src)]
        out["crossfit_control"] = {"tower": tw, "frames_replaced_by_all_tower_signal": len(idx), "source": str(CUR / "H4_all_train"),
                                   "violations": crossfit_violations(mixed)}
    C.write_json(a.out, out)
    print(json.dumps({"crossfit": out["crossfit"], "crossfit_control": out.get("crossfit_control"), "bbox_control": out.get("bbox_control")},
                     ensure_ascii=False), flush=True)


# ---------------------------------------------------------------- testcheck（判定 k）
def videos_of_stems(stems):
    return {C.video_of(s) for s in stems}


def cmd_testcheck(a):
    test = set(C.TEST_VIDEOS)
    stages = {}
    for p in sorted((O / "ann").glob("*_train.json")) + sorted((O / "ann").glob("*_val.json")):
        d = json.loads(p.read_text())
        stages[f"B/ann/{p.name}"] = videos_of_stems(im["stem"] for im in d["images"])
    st = json.loads((O / "teacher/statsref.json").read_text())
    stages["B/statsref"] = set(st["videos"])
    for d in sorted((PROJ / "experiments/phase1").glob("ght15_*")):
        if (d / "config.json").exists():
            c = json.loads((d / "config.json").read_text())
            stages[f"CD/run/{d.name}"] = set(c["train_videos"]) | set(c["val_videos"])
    for p in sorted((O / "signals").glob("*_report.json")):
        z = np.load(str(p).replace("_report.json", ".npz"))
        stages[f"CD/signal/{p.name.replace('_report.json', '')}"] = videos_of_stems(str(x) for x in z["frame_ids"])
    for p in sorted((O / "signals").glob("*_hand_index.json")):
        stages[f"CD/hand/{p.name}"] = videos_of_stems(json.loads(p.read_text())["frames"])
    if (O / "holder/holder.json").exists():
        h = json.loads((O / "holder/holder.json").read_text())
        stages["E/holder"] = set(h["videos"])
    rows = {k: {"videos": sorted(v), "test_common": len(v & test)} for k, v in stages.items()}
    first = next(iter(rows))
    ctrl = len((stages[first] | {"04"}) & test)
    out = {"task_id": TASK, "test_videos": sorted(test), "stages": rows, "all_zero": all(r["test_common"] == 0 for r in rows.values()),
           "control": {"stage": first, "added": "04", "test_common": ctrl}}
    C.write_json(a.out, out)
    print(json.dumps({"n_stages": len(rows), "all_zero": out["all_zero"], "control": out["control"]}, ensure_ascii=False), flush=True)


# ---------------------------------------------------------------- zeroinit（判定 g）
def cmd_zeroinit(a):
    """ght15_tower.cmd_zeroinit と同じ手順。違いは対照の乱数を重みと同じ装置に置くことだけ。"""
    import torch
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import ght15_tower as TW
    tower = TW.tower_of(a.tower)
    va = json.loads(Path(a.val_json).read_text())
    stems = sorted(np.random.default_rng(42).choice([im["stem"] for im in va["images"]], a.frames, replace=False).tolist())
    C.assert_no_test(stems, "zeroinit")
    hs = TW.hand_store(a.hand_val)
    ds5 = TW.AugDS({"images": TW.frame_images("val", stems), "annotations": []}, False, tower["swap0"], hand=hs)
    torch.manual_seed(42)
    m5, _, rep5 = TW.build_model(a.arch, tower["n"], 5)
    torch.manual_seed(42)
    m3, _, rep3 = TW.build_model(a.arch, tower["n"], 3)
    sd3 = m3.state_dict()                      # 頭の乱数で初期化される部分を揃える: 最初の層以外を 3 channel のものへ写す
    exp = rep5["expanded_in_channels"]
    sd5 = {k: (v if k in exp else sd3[k]) for k, v in m5.state_dict().items()}
    m5.load_state_dict(sd5)
    m5.eval()
    m3.eval()
    m5r, _, _ = TW.build_model(a.arch, tower["n"], 5, load=False)
    sdr = {k: v.clone() for k, v in sd5.items()}
    for k in exp:
        g = torch.Generator().manual_seed(7)
        sdr[k][:, 3:] = torch.randn(sdr[k][:, 3:].shape, generator=g).to(sdr[k].device) * sdr[k][:, :3].std()
    m5r.load_state_dict(sdr)
    m5r.eval()
    rows = []
    with torch.no_grad():
        for i in range(len(ds5)):
            arr, meta, _, h = ds5[i]
            i5, s5 = TW.to_inputs(m5, [(arr, meta, None, h)], training=False)
            i3, s3 = TW.to_inputs(m3, [(arr, meta, None, None)], training=False)
            f5 = m5.panoptic_head.predict(m5.extract_feat(i5), s5)
            f3 = m3.panoptic_head.predict(m3.extract_feat(i3), s3)
            fr = m5r.panoptic_head.predict(m5r.extract_feat(i5), s5)
            rows.append({"stem": meta["stem"], "hand_max": float(h.max()), "hand_lr_differ": bool(not np.allclose(h[0], h[1])),
                         "cls_maxabs_diff_zero": float((f5[0] - f3[0]).abs().max()), "mask_maxabs_diff_zero": float((f5[1] - f3[1]).abs().max()),
                         "cls_maxabs_diff_random": float((fr[0] - f3[0]).abs().max()), "mask_maxabs_diff_random": float((fr[1] - f3[1]).abs().max())})
            print(rows[-1], flush=True)
    res = {"task_id": TASK, "arch": a.arch, "tower": a.tower, "expanded": exp, "frames": len(rows), "rows": rows,
           "weights_loaded_5ch": rep5.get("loaded"), "weights_loaded_3ch": rep3.get("loaded"),
           "zero_all_equal": all(r["cls_maxabs_diff_zero"] == 0 and r["mask_maxabs_diff_zero"] == 0 for r in rows),
           "random_all_differ": all(r["cls_maxabs_diff_random"] > 0 for r in rows),
           "precision": "fp32（評価と同じ）", "tower_tool_sha256": C.sha256(Path(TW.__file__))}
    C.write_json(a.out, res)
    print(json.dumps({k: res[k] for k in ("expanded", "frames", "zero_all_equal", "random_all_differ")}), flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("remeasure")
    p.add_argument("--preds", required=True)
    p.add_argument("--evalout", required=True)
    p.add_argument("--metrics", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("signals")
    p.add_argument("--sig", action="append", required=True, help="name=prefix")
    p.add_argument("--bbox-frames", type=int, default=50)
    p.add_argument("--bbox-control", default="")
    p.add_argument("--contaminate", default="", help="対照で混ぜる塔の名前（信号の report の tower）")
    p.add_argument("--contaminate-n", type=int, default=5)
    p.add_argument("--out", required=True)
    p = sub.add_parser("testcheck")
    p.add_argument("--out", required=True)
    p = sub.add_parser("zeroinit")
    p.add_argument("--tower", default="G3B")
    p.add_argument("--arch", required=True)
    p.add_argument("--val-json", required=True)
    p.add_argument("--hand-val", required=True)
    p.add_argument("--frames", type=int, default=6)
    p.add_argument("--out", required=True)
    a = ap.parse_args()
    {"remeasure": cmd_remeasure, "signals": cmd_signals, "testcheck": cmd_testcheck, "zeroinit": cmd_zeroinit}[a.cmd](a)


if __name__ == "__main__":
    main()
