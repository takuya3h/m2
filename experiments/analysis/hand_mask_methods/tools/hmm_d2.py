"""C-3（Mask DINO、Swin-L）と C-4（Mask R-CNN、ViTDet）の手の塔の学習・試走・評価。仮想環境は .venv-d2（detectron2）。

augmentation（LSJ 1024・色の変換・左右反転で label を入れ替える）、batch 8、AdamW lr 1e-4・backbone ×0.1・weight decay 0.05（norm と埋め込みは 0）、勾配の切り 0.01、
停止規則（val の mask AP が 4 epoch 最良を超えなければ止める、上限 36、学習率は下げない）、bf16、評価（上位 100、元の解像度、pycocotools）は今の手の塔と同じ。
取り出しは `ght15_tower.AugDS` を継いで、人の bounding box を同じ変換で動かす所だけを足した。
評価の入力の大きさ: maskdino は今の塔と同じ（短辺 800・長辺 1333）、vitdet は公式の評価（長辺 1024、1024 の正方形に詰める）。

    parity   取り出しが ght15_tower.AugDS と一致するか（同じ乱数で画像・mask・label を比べる。PhotoMetricDistortion の一致は .venv の出力と比べる）
    trial    短い試走（1 反復の時間と GPU メモリ）
    train    学習
    evalckpt 重みの評価と予測の保存"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

try:
    import mmdet  # noqa: F401
except ImportError:
    import hmm_pmd
    hmm_pmd.install()
sys.path.insert(0, str(C.PROJ / "experiments/analysis/grasp_hand_towers_tool15/tools"))
import ght15_tower as G  # noqa: E402

T = G.T
SRC = C.P / "src"
WEIGHT = {"maskdino": ("maskdino_swinl_instance_maskenhanced_52.3.pth", "6ad634ffb2b7d802aa92312fd27e95c321c563b306744e0cff4aaa2394aaa8a2"),
          "vitdet_l": ("mask_rcnn_vitdet_l_6146ed.pkl", "c4dd4e1f0abcac6700d0d3bb118d1e0e7576dea264e1de17983bf56ddee36013"),
          "vitdet_h": ("mask_rcnn_vitdet_h_7224f1.pkl", "f1c71995bf80ed83a650727c61ba58136ec8774c2d36a64d959ae8d39669f90e")}
N = 4
# fp32 の行列積を TF32 で計算する（Mask DINO の encoder は公式のコードが自動混合精度を切って fp32 で計算するため、ここが遅い）。HMM_TF32=0 で切れる
torch.backends.cuda.matmul.allow_tf32 = os.environ.get("HMM_TF32", "1") == "1"


# ---------------------------------------------------------------- 取り出し
class BoxAugDS(G.AugDS):
    """AugDS.lsj と同じ乱数・同じ計算。meta に人の bounding box（xyxy、切り取り後）と、残した注釈の番号を足す。"""

    def lsj(self, i):
        out = super().lsj(i)
        arr, meta, (masks, labels), hand = out
        im = self.images[i]
        anns = self.by.get(im["id"], [])
        W = im["width"]
        nw, nh = int(W * meta["scale"] + 0.5), int(im["height"] * meta["scale"] + 0.5)
        sx, sy = nw / W, nh / im["height"]
        ch, cw = meta["size"]
        oy, ox = meta["crop"]
        boxes = []
        for a in anns:
            x, y, w, h = a["hbox"]
            if meta["flipped"]:
                x = W - x - w
            boxes.append([x * sx - ox, y * sy - oy, (x + w) * sx - ox, (y + h) * sy - oy])
        b = np.asarray(boxes, np.float32).reshape(-1, 4)
        b[:, 0::2] = b[:, 0::2].clip(0, cw)
        b[:, 1::2] = b[:, 1::2].clip(0, ch)
        keep = np.array(self._kept(anns, im, meta, nh, nw), np.int64)
        b = b[keep] if len(b) else b
        ok = (b[:, 2] - b[:, 0] >= 1) & (b[:, 3] - b[:, 1] >= 1) if len(b) else np.zeros(0, bool)
        meta["boxes"], meta["n_drop_box"] = b[ok], int((~ok).sum())
        return arr, meta, (masks[ok], labels[ok]), hand

    def _kept(self, anns, im, meta, nh, nw):
        """AugDS.lsj が残した注釈（切り取りの後に空でない mask）の番号。同じ縮小・切り取りをもう一度当てて決める。"""
        import cv2
        from grasppilot.grasp_signals import decode
        ch, cw = meta["size"]
        oy, ox = meta["crop"]
        kept = []
        for j, x in enumerate(anns):
            m = decode(x["segmentation"], im["height"], im["width"]).astype(np.uint8)
            if meta["flipped"]:
                m = m[:, ::-1]
            m = cv2.resize(np.ascontiguousarray(m), (nw, nh), interpolation=cv2.INTER_NEAREST)
            if m[oy:oy + ch, ox:ox + cw].any():
                kept.append(j)
        return kept


# ---------------------------------------------------------------- モデル
def patch_msda(mod):
    """bf16 の自動混合精度で変形注意だけを fp32 で計算する（今の塔の g5_train.patch_msda_bf16 と同じ扱い）。"""
    orig = mod.MSDeformAttnFunction

    class F32:
        @staticmethod
        def apply(value, shapes, start, loc, w, step):
            if value.dtype != torch.bfloat16:
                return orig.apply(value, shapes, start, loc.to(value.dtype), w.to(value.dtype), step)
            return orig.apply(value.float(), shapes, start, loc.float(), w.float(), step).to(torch.bfloat16)
    mod.MSDeformAttnFunction = F32


def build(arch, load=True):
    if arch == "maskdino":
        sys.path.insert(0, str(SRC / "MaskDINO"))
        from detectron2.config import get_cfg
        from detectron2.modeling import build_model
        from detectron2.projects.deeplab import add_deeplab_config
        from maskdino import add_maskdino_config
        from maskdino.modeling.pixel_decoder.ops.modules import ms_deform_attn as MS
        patch_msda(MS)
        cfg = get_cfg()
        add_deeplab_config(cfg)
        add_maskdino_config(cfg)
        conf = SRC / "MaskDINO/configs/coco/instance-segmentation/swin/maskdino_R50_bs16_50ep_4s_dowsample1_2048.yaml"
        cfg.merge_from_file(str(conf))
        cfg.MODEL.SEM_SEG_HEAD.NUM_CLASSES = N
        cfg.TEST.DETECTIONS_PER_IMAGE = G.TOPK
        cfg.MODEL.DEVICE = "cuda"
        model = build_model(cfg)
        lowlr = ("backbone.",)
    else:
        from detectron2.config import LazyConfig, instantiate
        from detectron2.layers import ShapeSpec  # noqa: F401
        conf = C.P / "build/detectron2/projects/ViTDet/configs/COCO" / {"vitdet_l": "mask_rcnn_vitdet_l_100ep.py", "vitdet_h": "mask_rcnn_vitdet_h_75ep.py"}[arch]
        if not conf.exists():
            conf = SRC / "detectron2/projects/ViTDet/configs/COCO" / conf.name
        m = LazyConfig.load(str(conf)).model
        m.roi_heads.num_classes = N
        m.roi_heads.box_predictor.test_score_thresh = 0.0
        m.roi_heads.box_predictor.test_topk_per_image = G.TOPK
        m.backbone.net.use_act_checkpoint = os.environ.get("HMM_CP", "0") == "1"
        model = instantiate(m).cuda()
        lowlr = ("backbone.net.",)
    rep = {"arch": arch, "config": str(conf), "n_params": sum(p.numel() for p in model.parameters()), "lowlr_prefix": list(lowlr)}
    if load:
        f, want = WEIGHT[arch]
        p = C.P / "weights" / f
        if (got := C.sha256(p)) != want:
            raise RuntimeError(f"重みの要約値が違う: {p} {got}")
        if p.suffix == ".pkl":
            import pickle
            with open(p, "rb") as fh:      # 公式の配布（dl.fbaipublicfiles.com）。要約値を上で照合した
                st = pickle.load(fh, encoding="latin1")
            st = {k: torch.as_tensor(np.asarray(v)) for k, v in st["model"].items()}
        else:
            st = torch.load(p, map_location="cpu", weights_only=False)
            st = st.get("model", st)
        own = model.state_dict()
        keep = {k: v for k, v in st.items() if k in own and own[k].shape == v.shape}
        if arch == "maskdino":       # クラスの層は形が合わない。シグモイドの出力なので、乱数のままでは背景の得点が高い所から始まる。COCO の person の行を 4 クラスに写す
            for k in own:
                if "class_embed" in k and k not in keep:
                    keep[k] = st[k][:1].expand(own[k].shape).clone() if st[k].ndim == 2 else st[k][:1].expand(own[k].shape).clone()
                    rep.setdefault("class_rows_from_coco_person", []).append(k)
        missing, _ = model.load_state_dict(keep, strict=False)
        rep.update(checkpoint=str(p), sha256=got, n_checkpoint=len(st), loaded=len(keep), skipped_shape=sorted(k for k in st if k in own and k not in keep),
                   absent_in_model=sorted(k for k in st if k not in own), model_params_not_loaded=sorted(missing))
    return model, rep, lowlr


def to_d2(batch, arch, training):
    from detectron2.structures import BitMasks, Boxes, Instances
    out = []
    if training and arch == "maskdino":       # 正規化した box の分母が詰めた後の大きさになるよう、先に 32 の倍数へ詰める
        hh = (max(b[0].shape[0] for b in batch) + 31) // 32 * 32
        ww = (max(b[0].shape[1] for b in batch) + 31) // 32 * 32
    for arr, meta, tgt, _ in batch:
        t = torch.from_numpy(np.ascontiguousarray(arr)).permute(2, 0, 1).float().contiguous()
        if not training:
            out.append({"image": t, "height": meta["ori"][0], "width": meta["ori"][1]})
            continue
        m, c = tgt
        m = torch.from_numpy(np.ascontiguousarray(m)).bool()
        if arch == "maskdino":
            mean = torch.tensor([123.675, 116.28, 103.53]).view(3, 1, 1)      # 詰めた所は正規化の後で 0（今の塔と同じ）
            pad = mean.expand(3, hh, ww).clone()
            pad[:, :t.shape[1], :t.shape[2]] = t
            mp = torch.zeros((len(m), hh, ww), dtype=torch.bool)
            mp[:, :m.shape[1], :m.shape[2]] = m
            t, m = pad, mp
        inst = Instances(tuple(t.shape[1:]))
        inst.gt_classes = torch.from_numpy(np.ascontiguousarray(c)).long()
        inst.gt_boxes = Boxes(torch.from_numpy(np.ascontiguousarray(meta["boxes"])))
        inst.gt_masks = m if arch == "maskdino" else BitMasks(m)
        out.append({"image": t, "instances": inst, "height": t.shape[1], "width": t.shape[2]})
    return out


def make_optimizer(model, lowlr, lr=1e-4, wd=0.05):
    norm = (torch.nn.LayerNorm, torch.nn.GroupNorm, torch.nn.modules.batchnorm._BatchNorm, torch.nn.Embedding)
    groups, seen = {}, set()
    for mn, m in model.named_modules():
        for pn, p in m.named_parameters(recurse=False):
            if id(p) in seen or not p.requires_grad:
                continue
            seen.add(id(p))
            name = f"{mn}.{pn}"
            nd = isinstance(m, norm) or type(m).__name__ == "LayerNorm" or any(k in pn for k in ("relative_position_bias_table", "absolute_pos_embed", "pos_embed", "rel_pos", "level_embed"))
            groups.setdefault((lr * (0.1 if name.startswith(lowlr) else 1.0), 0.0 if nd else wd), []).append(p)
    assert len(seen) == sum(1 for p in model.parameters() if p.requires_grad)
    return torch.optim.AdamW([{"params": v, "lr": k[0], "weight_decay": k[1]} for k, v in groups.items()], lr=lr), {f"lr {k[0]:g} wd {k[1]:g}": sum(p.numel() for p in v) for k, v in groups.items()}


# ---------------------------------------------------------------- 評価
@torch.no_grad()
def evaluate(model, loader, gt_path, arch, limit=None):
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval as CocoEvaluator
    model.eval()
    res, ids, t0 = [], [], time.monotonic()
    for k, batch in enumerate(loader):
        if limit is not None and k >= limit:
            break
        for (_, meta, _, _), o in zip(batch, model(to_d2(batch, arch, False))):
            inst = o["instances"]
            ids.append(meta["image_id"])
            if not len(inst):
                continue
            m = inst.pred_masks
            m = m.bool() if m.dtype != torch.bool else m
            assert m.shape[-2:] == tuple(meta["ori"])
            for r, s, c in zip(T.rle_gpu(m), inst.scores.cpu().numpy(), inst.pred_classes.cpu().numpy()):
                r["counts"] = r["counts"].decode()
                res.append({"image_id": meta["image_id"], "category_id": int(c) + 1, "segmentation": r, "score": float(s)})
    sec = time.monotonic() - t0
    out = {"n_images": len(ids), "n_pred": len(res), "infer_seconds": sec, "segm_mAP": 0.0, "per_class_ap": {}, "_results": res, "_img_ids": ids}
    if res:
        gt = COCO(str(gt_path))
        ev = CocoEvaluator(gt, gt.loadRes([dict(r) for r in res]), "segm")
        ev.params.imgIds, ev.params.catIds = ids, [1, 2, 3, 4]
        ev.evaluate()
        ev.accumulate()
        ev.summarize()
        pr = ev.eval["precision"]
        out.update(segm_mAP=float(ev.stats[0]), segm_mAP50=float(ev.stats[1]),
                   per_class_ap={gt.cats[c]["name"]: float(pr[:, :, j, 0, -1][pr[:, :, j, 0, -1] > -1].mean()) for j, c in enumerate(ev.params.catIds) if (pr[:, :, j, 0, -1] > -1).any()})
    out["eval_seconds"] = time.monotonic() - t0 - sec
    return out


def loaders(a, train_json):
    swap = np.asarray([1, 0, 3, 2], np.int64)
    if a.arch.startswith("vitdet"):
        T.SHORT, T.LONG = 1024, 1024             # 公式の評価の大きさ（1920×1080 → 1024×576）
    tr, va = C.load(train_json), C.load(C.ANN / "H4_val.json")
    tv = C.videos_checked([i["stem"] for i in tr["images"]], f"{a.arch} train", "train")
    vv = C.videos_checked([i["stem"] for i in va["images"]], f"{a.arch} val", "val")
    g = torch.Generator()
    g.manual_seed(C.SEED)
    trl = torch.utils.data.DataLoader(BoxAugDS(tr, True, swap, aug="lsj"), batch_size=a.micro, shuffle=True, num_workers=a.workers, collate_fn=T.collate, generator=g, persistent_workers=True,
                                      drop_last=True)  # nosemgrep
    val = torch.utils.data.DataLoader(G.AugDS(va, False, swap), batch_size=2, shuffle=False, num_workers=a.workers, collate_fn=T.collate)  # nosemgrep
    return tr, tv, va, vv, trl, val


def step_loss(model, batch, arch):
    from detectron2.utils.events import EventStorage
    with EventStorage(), torch.autocast("cuda", dtype=torch.bfloat16):      # 記録の置き場は detectron2 の head が要る（使わない）
        losses = model(to_d2(batch, arch, True))
    return sum(losses.values())


def seed_all():
    import random
    random.seed(C.SEED)
    np.random.seed(C.SEED)
    torch.manual_seed(C.SEED)


def cmd_trial(a):
    seed_all()
    model, rep, lowlr = build(a.arch)
    opt, groups = make_optimizer(model, lowlr)
    tr, _, _, _, trl, val = loaders(a, C.ANN / "H4box_train.json")
    accum, it, times = 8 // a.micro, iter(trl), []
    res = {"task_id": C.TASK, "arch": a.arch, "micro": a.micro, "accum": accum, "load": {k: (v if not isinstance(v, list) or len(v) < 40 else len(v)) for k, v in rep.items()}, "param_groups": groups, "host": os.uname().nodename}
    model.train()
    torch.cuda.reset_peak_memory_stats()
    try:
        # 正解が 1 つも無い batch でも落ちないこと
        arr = np.full((512, 704, 3), 100, np.float32)
        e = (arr, {"boxes": np.zeros((0, 4), np.float32)}, (np.zeros((0, 512, 704), np.uint8), np.zeros(0, np.int64)), None)
        le = step_loss(model, [e] * a.micro, a.arch)
        le.backward()
        res["loss_empty_gt_batch"] = float(le)
        opt.zero_grad(set_to_none=True)
        t = time.monotonic()
        for u in range(a.updates + 3):
            for _ in range(accum):
                loss = step_loss(model, next(it), a.arch)
                (loss / accum).backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 0.01)
            opt.step()
            opt.zero_grad(set_to_none=True)
            torch.cuda.synchronize()
            if u >= 3:
                times.append(time.monotonic() - t)
            t = time.monotonic()
            if u % 10 == 0:
                print(a.arch, u, f"{float(loss):.3f}", f"{torch.cuda.max_memory_allocated() / 2**30:.1f}GiB", flush=True)
        res.update(ok=True, seconds_per_update=float(np.mean(times)), updates=len(times), train_peak_gib=torch.cuda.max_memory_allocated() / 2**30, reserved_gib=torch.cuda.max_memory_reserved() / 2**30, last_loss=float(loss))
        torch.cuda.reset_peak_memory_stats()
        ev = evaluate(model, val, C.ANN / "H4_val.json", a.arch, limit=a.val_batches)
        res.update(val_frames=ev["n_images"], val_seconds=ev["infer_seconds"], val_peak_gib=torch.cuda.max_memory_allocated() / 2**30, val_n_pred=ev["n_pred"])
    except torch.cuda.OutOfMemoryError as e:
        res.update(ok=False, error="OutOfMemoryError", detail=str(e)[:300])
    C.write_json(a.out, res)
    print("[trial] DONE", {k: v for k, v in res.items() if k != "load"}, flush=True)


def cmd_train(a):
    seed_all()
    run, ck = Path(a.run_dir), Path(a.ckpt_dir)
    if (run / "metrics.json").exists():
        raise SystemExit(f"既に終わった run が在る: {run}")
    (run / "logs").mkdir(parents=True, exist_ok=True)
    ck.mkdir(parents=True, exist_ok=True)
    tj = C.ANN / "H4box_train.json"
    tr, tv, va, vv, trl, val = loaders(a, tj)
    model, rep, lowlr = build(a.arch)
    opt, groups = make_optimizer(model, lowlr)
    accum = 8 // a.micro
    steps = len(tr["images"]) // 8 * accum
    commit = subprocess.run(["git", "-C", str(C.PROJ), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    cfg = {"task_id": C.TASK, "run": run.name, "arch": a.arch, "init": rep, "param_groups": groups, "train_videos": tv, "val_videos": vv, "train_frames": len(tr["images"]), "train_instances": len(tr["annotations"]),
           "val_frames": len(va["images"]), "ann_sha256": {"train": C.sha256(tj), "val": C.sha256(C.ANN / "H4_val.json")}, "lsj": G.LSJ, "photometric": "mmdet と同じ計算（hmm_pmd.py）", "flip_label_swap": "左右を入れ替える",
           "eval_input": [T.SHORT, T.LONG], "batch": 8, "micro": a.micro, "accum": accum, "steps_per_epoch_micro": steps, "lr": 1e-4, "backbone_lr_mult": 0.1, "weight_decay": 0.05, "clip": 0.01, "amp": "bf16（変形注意は fp32）",
           "patience": a.patience, "max_epochs": a.max_epochs, "seed": C.SEED, "git_commit": commit, "host": os.uname().nodename, "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"), "torch": torch.__version__,
           "act_checkpoint": os.environ.get("HMM_CP", "0"), "code_sha256": {p.name: C.sha256(p) for p in sorted(Path(__file__).parent.glob("hmm_*.py"))}}
    C.write_json(run / "config.json", cfg)
    (run / "command.sh").write_text(" ".join([sys.executable, *sys.argv]) + "\n")
    (run / "git_commit.txt").write_text(commit + "\n")
    hist, best, best_ep, stop = [], -1.0, None, None
    start = time.time()
    for ep in range(1, a.max_epochs + 1):
        model.train()
        torch.cuda.reset_peak_memory_stats()
        t0, tot, n, empty = time.monotonic(), 0.0, 0, 0
        for step, batch in enumerate(trl, 1):
            if step > steps:
                break
            empty += sum(1 for b in batch if len(b[2][1]) == 0)
            loss = step_loss(model, batch, a.arch)
            if not torch.isfinite(loss):
                raise RuntimeError(f"非数の損失 epoch {ep} step {step}")
            (loss / accum).backward()
            if step % accum == 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 0.01)
                opt.step()
                opt.zero_grad(set_to_none=True)
            tot += float(loss)
            n += 1
            if step % (200 * accum) == 0 or step == 1:
                print(f"[{a.arch}] ep{ep} {step}/{steps} loss={tot / n:.4f} {(time.monotonic() - t0) / step * accum:.3f}s/update peak={torch.cuda.max_memory_allocated() / 2**30:.1f}GiB", flush=True)
            if a.smoke and step >= 4 * accum:
                break
        ts = time.monotonic() - t0
        pk = torch.cuda.max_memory_allocated()
        ev = evaluate(model, val, C.ANN / "H4_val.json", a.arch, limit=4 if a.smoke else None)
        preds = {"task_id": C.TASK, "epoch": ep, "img_ids": ev.pop("_img_ids"), "results": {"main": ev.pop("_results")}}
        up = ev["segm_mAP"] > best
        if up:
            best, best_ep = ev["segm_mAP"], ep
            torch.save({"state_dict": model.state_dict(), "epoch": ep, "arch": a.arch, "task_id": C.TASK}, ck / "best.pth")
            C.write_json(ck / "preds_best.json", preds, indent=None)
        hist.append({"epoch": ep, "train_loss": tot / max(n, 1), "train_micro_steps": n, "empty_images": empty, "train_seconds": ts, "peak_alloc_bytes": int(max(pk, torch.cuda.max_memory_allocated())), "improved": up, "stale": ep - best_ep, **ev})
        C.write_json(run / "logs/history.json", hist)
        print(f"[{a.arch}] epoch={ep} loss={hist[-1]['train_loss']:.4f} segm_mAP={ev['segm_mAP']:.4f} stale={ep - best_ep} train {ts:.0f}s eval {ev['infer_seconds'] + ev['eval_seconds']:.0f}s", flush=True)
        if ep - best_ep >= a.patience:
            stop = ep
            break
        if a.smoke:
            break
    C.write_json(ck / "preds_last.json", preds, indent=None)
    m = {"task_id": C.TASK, "run": run.name, "arch": a.arch, "best_epoch": best_ep, "best_segm_mAP": best, "last_epoch": ep, "last_segm_mAP": hist[-1]["segm_mAP"], "early_stopped_epoch": stop, "elapsed_seconds": time.time() - start,
         "peak_alloc_bytes": max(h["peak_alloc_bytes"] for h in hist), "best_ckpt": str(ck / "best.pth"), "best_ckpt_sha256": C.sha256(ck / "best.pth"), "best_per_class_ap": hist[best_ep - 1]["per_class_ap"]}
    C.write_json(run / "metrics.json", m)
    print("DONE", m, flush=True)


def cmd_parity(a):
    """同じ乱数で、継いだ取り出しと元の AugDS を比べる。.venv（本物の mmdet）で npz を書き、.venv-d2 で比べると、色の変換の一致も分かる。"""
    tr = C.load(C.ANN / "H4box_train.json")
    swap = np.asarray([1, 0, 3, 2], np.int64)
    d0, d1 = G.AugDS(tr, True, swap, aug="lsj"), BoxAugDS(tr, True, swap, aug="lsj")
    got, bad, inside = {}, 0, []
    ri = torch.randint      # torch の版で大きな範囲の randint の値が変わるので、縮小と切り取りの種は番号から決める
    for k, i in enumerate(range(5, len(tr["images"]), len(tr["images"]) // 40)):
        for d, n in ((d0, "a"), (d1, "b")):
            torch.manual_seed(1000 + k)
            np.random.seed(1000 + k)
            torch.randint = lambda *x, k=k, **y: torch.tensor([1000 + k])
            got[n] = d[i]
            torch.randint = ri
        a0, m0, (k0, l0), _ = got["a"]
        a1, m1, (k1, l1), _ = got["b"]
        bad += not (np.array_equal(a0, a1) and (m1["n_drop_box"] or (np.array_equal(k0, k1) and np.array_equal(l0, l1))))
        for mm, b in zip(k1, m1["boxes"]):
            yy, xx = np.nonzero(mm)
            t = np.array([xx.min(), yy.min(), xx.max() + 1, yy.max() + 1], np.float32)
            iw, ih = max(0, min(t[2], b[2]) - max(t[0], b[0])), max(0, min(t[3], b[3]) - max(t[1], b[1]))
            inside.append(float(iw * ih / ((t[2] - t[0]) * (t[3] - t[1]) + (b[2] - b[0]) * (b[3] - b[1]) - iw * ih)))
        got[f"img{k}"] = a1[::7, ::7].astype(np.float32)
    imgs = {k: v for k, v in got.items() if k.startswith("img")}
    f = C.P / "checks/pmd_ref.npz"
    if a.write:
        f.parent.mkdir(parents=True, exist_ok=True)
        np.savez(f, **imgs)
        print("書いた", f, len(imgs), "AugDS との不一致", bad)
        return
    ref = np.load(f)
    diff = max(float(np.abs(ref[k] - v).max()) for k, v in imgs.items())
    rec = {"task_id": C.TASK, "images": len(imgs), "mismatch_vs_AugDS": bad, "max_abs_pixel_diff_vs_mmdet": diff, "iou_human_box_vs_mask_extent_after_aug": {"n": len(inside), "median": float(np.median(inside)), "p05": float(np.percentile(inside, 5))}}
    C.write_json(C.REC / "d2_parity.json", rec)
    print(rec)


def cmd_evalckpt(a):
    _, _, _, _, _, val = loaders(a, C.ANN / "H4box_train.json")
    model, _, _ = build(a.arch, load=False)
    st = torch.load(a.ckpt, map_location="cpu", weights_only=True)
    model.load_state_dict(st["state_dict"])
    ev = evaluate(model, val, C.ANN / "H4_val.json", a.arch)
    C.write_json(a.out, {"task_id": C.TASK, "epoch": st["epoch"], "img_ids": ev.pop("_img_ids"), "results": {"main": ev.pop("_results")}}, indent=None)
    print(ev)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    for n in ("parity", "trial", "train", "evalckpt"):
        p = sp.add_parser(n)
        p.add_argument("--arch", choices=sorted(WEIGHT), default="maskdino")
        p.add_argument("--micro", type=int, default=2)
        p.add_argument("--workers", type=int, default=8)
        p.add_argument("--updates", type=int, default=20)
        p.add_argument("--val-batches", type=int, default=20)
        p.add_argument("--out", default="")
        p.add_argument("--run-dir", default="")
        p.add_argument("--ckpt-dir", default="")
        p.add_argument("--ckpt", default="")
        p.add_argument("--max-epochs", type=int, default=36)
        p.add_argument("--patience", type=int, default=4)
        p.add_argument("--smoke", action="store_true")
        p.add_argument("--write", action="store_true")
    a = ap.parse_args()
    {"parity": cmd_parity, "trial": cmd_trial, "train": cmd_train, "evalckpt": cmd_evalckpt}[a.cmd](a)


if __name__ == "__main__":
    main()
