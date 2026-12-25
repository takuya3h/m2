"""把持塔（base と条件）の学習・試走・検査（SPEC 5 章）。本体の .venv。

前々の契約の道具 `ght15_tower.py` の学習の loop・augmentation・停止規則・採点を変えずに呼ぶ。差し替えるのは、モデルの組み立て（gtm_model）、取り出し（下の DS）、
val の評価（epoch ごとの予測を保存する。採点の計算は同じ）だけ。
    gtm_tower.py train --cond G0 --seed 42 [--host-tag bengio] [--smoke]      学習
    gtm_tower.py trial --cond G0 --updates 20 --out <json>                    試走（1 update の時間、GPU メモリ、val 1 フレームの時間）
    gtm_tower.py zeroinit --cond G0 --out <json>                               足した部品が 0 から始まることの検査
    gtm_tower.py evalckpt --cond G0 --ckpt <重み> --out <json>                  val の評価

G-10（res=zoom）: 学習では、base と同じ全体の 1 枚に、手の crop の 1 枚を足す（loss は 2 枚ずつの平均の平均）。crop は、自分の左手・右手のうち手の channel に在るものから 1 つを無作為に選ぶ。どちらも無ければ base と同じ取り出しをもう 1 枚。
    crop にも base と同じ色の変換と左右反転（0.5）を掛ける。広げ方は records/crop_threshold.json の値。拡大率は gtm_crop.scale_of。
    評価では、全体と、在る手の crop を別々に通し、全体と crop の予測（クラスの組ごとに上位 100 ずつ）を 1 つに集める。crop の端（画像の端を除く）から 2 画素以内に掛かる crop の予測は捨てる（crop の外へ続く術具は全体の予測に任せる。SAM の自動の mask の規則と同じ考え方）。
    同じクラスどうしで、mask の IoU が 0.5 より大きいか、score の低い方の面積の半分より多くが高い方と重なるものは、score の高い方だけを残し（SAHI の既定の閾値 0.5 と、その 2 つの重なりの測り方）、score の上位 100 を採点に使う。
    後の条件は、途中が手で隠れて 2 つに分かれた術具の、crop に入った片方だけの mask を除くためのもの。
G-11（res=full）: 評価は 1080×1920 のまま。学習の LSJ は 1024 → 1472（1920 / 1333 × 1024 = 1475 を 32 の倍数に丸めた）。"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402
import gtm_conds as K  # noqa: E402
import gtm_crop as Z  # noqa: E402
import gtm_model as M  # noqa: E402

G = M.G
G.TASK, G.O = C.TASK, C.GT
SETTINGS = {"tower": C.TOWER, "aug": "lsj", "batch": 8, "micro": 2, "amp": "bf16", "max_epochs": 36, "patience": 4, "workers": 8}
PRED = [str(C.SIG / "H2_onH1_train"), str(C.SIG / "H1_onH2_train")], [str(C.SIG / "all_val")]
TRUE = [str(C.SIG / "gt_train")], [str(C.SIG / "gt_val")]
NMS_IOU, NMS_IOS, EDGE = 0.5, 0.5, 2
COND, AUX = {}, {}
# 続きから、学習率を下げて学習する（利用者の了承、2026-12-23）。GTM_INIT = 始めの重み、GTM_LR_SCALE = 学習率の倍率、GTM_MAX_EPOCHS = epoch の上限。どれも無ければ今までと同じ
INIT, LR_SCALE = os.environ.get("GTM_INIT", ""), float(os.environ.get("GTM_LR_SCALE", 1))
SETTINGS["max_epochs"] = int(os.environ.get("GTM_MAX_EPOCHS", SETTINGS["max_epochs"]))


def setup(cond):
    """条件に合わせて、読み込んだ道具の部品を差し替える。"""
    COND.clear()
    COND.update(cond)
    fixed = C.load(Z.OUT)
    AUX.update(expand=fixed["crop"]["factor"], tau=fixed["threshold"]["tau"])
    if cond["res"] == "full":
        G.T.SHORT, G.T.LONG = C.H, C.W
        G.LSJ.update(scale=(1472, 1472), crop_size=(1472, 1472))
    G.AugDS, G.to_inputs, G.evaluate = DS, to_inputs, evaluate
    G.build_model = lambda arch, n, in_ch=3, load=True: build(load)


def build(load=True, seed=None):
    model, cfg, rep = M.build_model(COND, seed if seed is not None else AUX.get("seed", 42), load)
    rep["gtm_condition"] = dict(COND)
    rep["gtm_values"] = {"zoom_expand": AUX["expand"] if COND["res"] == "zoom" else None, "coco_tau": AUX["tau"] if COND["coco"] else None}
    rep["gtm_code_sha256"] = {p.name: C.sha256(p) for p in sorted(Path(__file__).parent.glob("gtm_*.py"))}
    if INIT and load:
        st, own = torch.load(INIT, map_location="cpu")["state_dict"], model.state_dict()
        new = sorted(k for k in own if k not in st or st[k].shape != own[k].shape)               # クラスの数が違うときのクラスの層だけは、base と同じ初期値のまま
        assert set(st) == set(own) and all(k.startswith("panoptic_head.cls_embed.") for k in new), new[:5]
        model.load_state_dict({k: own[k] if k in new else v for k, v in st.items()})
        cfg.optim_wrapper.optimizer.lr *= LR_SCALE
        rep["gtm_init"] = {"path": INIT, "sha256": C.sha256(INIT), "lr_scale": LR_SCALE, "lr": cfg.optim_wrapper.optimizer.lr, "tensors_loaded": len(own) - len(new), "tensors_kept_random": new}
        print("GTM_INIT", rep["gtm_init"], flush=True)
    one = model.loss

    def loss(inputs, samples):
        if not isinstance(inputs, list):
            return one(inputs, samples)
        out = {}
        for tag, x, s in zip(("full", "crop"), inputs, samples):
            out.update({f"{tag}.{k}": v * 0.5 for k, v in one(x, s).items()})
        return out
    model.loss = loss
    return model, cfg, rep


_Aug, _to_inputs, _evaluate = G.AugDS, G.to_inputs, G.evaluate


class DS(_Aug):
    """前々の契約の取り出しに、G-8 の token、G-12 の「手が無い」、G-10 の crop を足したもの。"""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.tok = None
        if COND["handtoken"] or COND["coco"]:
            self.tok = {}
            for p in self.hand.prefixes:
                z = np.load(p + "_tok.npz")
                d = {q: z[q] for q in z.files}
                self.tok.update({str(s): (d, i) for i, s in enumerate(d["frame_ids"])})

    def finish(self, item, r, s):
        """r は、元の画素の座標で見た、この 1 枚の範囲 (x0, y0)。s は拡大率。"""
        arr, meta, tgt, h = item
        fl = bool(meta.get("flipped"))
        if COND["coco"] and self.train:
            d, i = self.tok[meta["stem"]]
            px = d["hand_px"][i][::-1] if fl else d["hand_px"][i]
            meta["gtm_absent"] = [bool(v < AUX["tau"]) for v in px]
        if COND["handtoken"]:
            d, i = self.tok[meta["stem"]]
            v = int(fl)
            nh, nw = meta["size"]
            b = d["box"][i, v] * np.array([C.W, C.H] * 2, np.float32)
            b = (b - np.array([r[0], r[1]] * 2, np.float32)) * s
            b = np.clip(b, 0, np.array([nw, nh] * 2, np.float32))
            sc = np.where((b[:, 2] > b[:, 0]) & (b[:, 3] > b[:, 1]), d["score"][i, v], 0).astype(np.float32)
            meta["gtm_tok"] = [torch.from_numpy(d["emb"][i, v].astype(np.float32)), torch.from_numpy(b.astype(np.float32)), torch.from_numpy(sc)]
        return arr, meta, tgt, h

    def base(self, i):
        item = super().__getitem__(i)
        oy, ox = item[1].get("crop", (0, 0))
        return self.finish(item, (ox / item[1]["scale"], oy / item[1]["scale"]), item[1]["scale"])

    def __getitem__(self, i):
        item = self.base(i)
        if COND["res"] != "zoom":
            return item
        h = self.hand_of(self.images[i]["stem"])
        rs = [None if b is None else Z.expand(b, AUX["expand"]) for b in (Z.hand_box(h[0]), Z.hand_box(h[1]))]
        if not self.train:
            item[1]["gtm_crops"] = [self.crop(i, r, h) for r in rs if r is not None]
            return item
        on = [r for r in rs if r is not None]
        item[1]["gtm_crops"] = [self.crop(i, on[int(torch.randint(0, len(on), (1,)).item())], h) if on else self.base(i)]
        return item

    def crop(self, i, r, hand):
        import cv2
        from grasppilot.grasp_signals import decode
        from mmdet.datasets.transforms import PhotoMetricDistortion
        im = self.images[i]
        x0, y0, x1, y1 = r
        arr = np.asarray(G.Image.open(C.PROJ / im["file_name"]).convert("RGB"))[y0:y1, x0:x1]
        s = Z.scale_of(r)
        nh, nw = int((y1 - y0) * s + 0.5), int((x1 - x0) * s + 0.5)
        fl = bool(self.train and torch.rand(1).item() < 0.5)
        tgt = None
        if self.train:
            if self._pmd is None:
                self._pmd = PhotoMetricDistortion()
            arr = self._pmd.transform({"img": np.ascontiguousarray(arr[:, :, ::-1]).astype(np.float32)})["img"][:, :, ::-1]
            ms, lb = [], []
            for x in self.by.get(im["id"], []):
                m = cv2.resize(np.ascontiguousarray(decode(x["segmentation"], C.H, C.W).astype(np.uint8)[y0:y1, x0:x1]), (nw, nh), interpolation=cv2.INTER_NEAREST)
                if m.any():
                    ms.append(m[:, ::-1] if fl else m)
                    lb.append(x["category_id"] - 1)
            lb = np.array(lb, np.int64)
            if fl and len(lb):
                lb = self.swap0[lb]
            tgt = (np.ascontiguousarray(np.stack(ms)) if ms else np.zeros((0, nh, nw), np.uint8), lb)
        arr = cv2.resize(np.ascontiguousarray(arr), (nw, nh), interpolation=cv2.INTER_LINEAR)
        hc = cv2.resize(np.ascontiguousarray(hand.transpose(1, 2, 0)), (C.W, C.H), interpolation=cv2.INTER_LINEAR)[y0:y1, x0:x1]
        hc = cv2.resize(np.ascontiguousarray(hc), (nw, nh), interpolation=cv2.INTER_LINEAR).transpose(2, 0, 1)
        x = x0
        if fl:
            arr, hc, x = arr[:, ::-1], hc[::-1, :, ::-1], C.W - x1
        meta = {"image_id": im["id"], "stem": im["stem"], "ori": (C.H, C.W), "size": (nh, nw), "scale": s, "flipped": fl, "region": (x0, y0, x1, y1)}
        return self.finish((np.ascontiguousarray(arr), meta, tgt, np.ascontiguousarray(hc)), (x, y0), s)


def to_inputs(model, batch, training):
    if training and COND["res"] == "zoom":
        a, b = one_input(model, batch, True), one_input(model, [x[1]["gtm_crops"][0] for x in batch], True)
        return [a[0], b[0]], [a[1], b[1]]
    return one_input(model, batch, training)


def one_input(model, batch, training):
    inputs, samples = _to_inputs(model, batch, training)
    for s, b in zip(samples, batch):
        s.set_metainfo({k: b[1][k] for k in ("gtm_tok", "gtm_absent") if k in b[1]})
    return inputs, samples


@torch.no_grad()
def zoom_frame(model, full, crops, sets):
    """1 フレームの全体と crop の予測を 1 つに集める。full は (cls, mask, 大きさ)。返すのは {組の名前: (label, score, 元の解像度の mask)}。"""
    views = [(full, None)]
    if crops:
        x, s = one_input(model, crops, False)
        c, m = model.panoptic_head.predict(model.extract_feat(x), s)
        views += [((c[k], m[k], crops[k][1]["size"]), crops[k][1]["region"]) for k in range(len(crops))]
    out = {}
    for name, keep in sets.items():
        L, P, B = [], [], []
        for (c, m, (h, w)), r in views:
            lb, top, q = G.postprocess(c, None, keep)
            size = (C.H, C.W) if r is None else (r[3] - r[1], r[2] - r[0])
            g = F.interpolate(m[q][:, None, :h, :w], size=size, mode="bilinear", align_corners=False)[:, 0]
            b = g > 0
            sc = top * ((g.sigmoid() * b).flatten(1).sum(1) / (b.flatten(1).sum(1) + 1e-6))
            if r is not None:
                cut = torch.zeros(len(b), dtype=torch.bool, device=b.device)
                for side, on in ((b[:, :, :EDGE], r[0] > 0), (b[:, :EDGE], r[1] > 0), (b[:, :, -EDGE:], r[2] < C.W), (b[:, -EDGE:], r[3] < C.H)):
                    if on:
                        cut |= side.flatten(1).any(1)
                ok = ~cut
                f = torch.zeros((int(ok.sum()), C.H, C.W), dtype=torch.bool, device=b.device)
                f[:, r[1]:r[3], r[0]:r[2]] = b[ok]
                lb, sc, b = lb[ok], sc[ok], f
            L.append(lb)
            P.append(sc)
            B.append(b)
        L, P, B = torch.cat(L), torch.cat(P), torch.cat(B)
        o = torch.argsort(P, descending=True)
        L, P, B = L[o], P[o], B[o]
        f = B[:, ::2, ::2].flatten(1).float()
        inter = f @ f.T
        ar = f.sum(1)
        near = (inter / (ar[:, None] + ar[None] - inter).clamp_min(1) > NMS_IOU) | (inter / ar[None].clamp_min(1) > NMS_IOS)          # 行が score の高い方、列が低い方
        dup = near & (L[:, None] == L[None])
        dup = dup.cpu().numpy()
        live = np.ones(len(L), bool)
        for i in range(len(L)):
            if live[i]:
                live[i + 1:] &= ~dup[i, i + 1:]
        k = torch.from_numpy(np.flatnonzero(live)[:G.TOPK]).to(L.device)
        out[name] = (L[k], P[k], B[k])
    return out


@torch.no_grad()
def evaluate_zoom(model, loader, gt_path, tower, limit=None):
    """ght15_tower.evaluate と同じ採点。違いは、1 フレームの予測の集め方（zoom_frame）だけ。全体の画像だけの予測も残す。"""
    model.eval()
    sets = {"main": [c - 1 for c in tower["main"]], "aux": [c - 1 for c in tower["aux"]]}
    res, ids, t0 = {"main": [], "aux": [], "full_only": []}, [], time.monotonic()

    def put(name, meta, lb, sc, b):
        for rle, s, c in zip(G.T.rle_gpu(b), sc.float().cpu().numpy(), lb.cpu().numpy()):
            res[name].append({"image_id": meta["image_id"], "category_id": int(c) + 1, "segmentation": {"size": rle["size"], "counts": rle["counts"].decode()}, "score": float(s)})
    for k, batch in enumerate(loader):
        if limit is not None and k >= limit:
            break
        x, s = one_input(model, batch, False)
        cls, masks = model.panoptic_head.predict(model.extract_feat(x), s)
        for i, (_, meta, _, _) in enumerate(batch):
            ids.append(meta["image_id"])
            full = (cls[i], masks[i], meta["size"])
            for name, v in zoom_frame(model, full, meta["gtm_crops"], sets).items():
                put(name, meta, *v)
            lb, top, q = G.postprocess(cls[i], None, sets["main"])
            g = F.interpolate(masks[i][q][:, None, :meta["size"][0], :meta["size"][1]], size=meta["ori"], mode="bilinear", align_corners=False)[:, 0]
            b = g > 0
            put("full_only", meta, lb, top * ((g.sigmoid() * b).flatten(1).sum(1) / (b.flatten(1).sum(1) + 1e-6)), b)
    infer = time.monotonic() - t0
    out = {"n_images": len(ids), "n_pred": sum(map(len, res.values())), "infer_seconds": infer}
    out.update(score({k: res[k] for k in ("main", "aux")}, ids, gt_path, sets))
    out["full_only_mAP"] = score({"main": res["full_only"]}, ids, gt_path, {"main": sets["main"]})["main_mAP"]
    out["segm_mAP"] = out["main_mAP"]
    out["eval_seconds"] = time.monotonic() - t0 - infer
    return {**out, "_results": res, "_img_ids": ids}


def score(res, ids, gt_path, sets):
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval as Evaluator
    gt, out, per = COCO(str(gt_path)), {}, {}
    for name, keep in sets.items():
        ev = Evaluator(gt, gt.loadRes([{q: r[q] for q in ("image_id", "category_id", "segmentation", "score")} for r in res[name]]), "segm")
        ev.params.imgIds, ev.params.catIds = ids, [c + 1 for c in keep]
        ev.evaluate()
        ev.accumulate()
        ev.summarize()
        for k, cid in enumerate(ev.params.catIds):
            p = ev.eval["precision"][:, :, k, 0, -1]
            per[gt.cats[cid]["name"]] = float(np.mean(p[p > -1])) if (p > -1).any() else None
        out[f"{name}_mAP"], out[f"{name}_mAP50"] = float(ev.stats[0]), float(ev.stats[1])
    return {**out, "per_class_ap": per}


def evaluate(model, loader, gt_path, tower, limit=None, hand_zero=False, keep_results=False):
    """前々の契約の採点をそのまま呼び、主クラスの予測を epoch ごとに保存する。"""
    r = evaluate_zoom(model, loader, gt_path, tower, limit) if COND["res"] == "zoom" else _evaluate(model, loader, gt_path, tower, limit=limit, hand_zero=hand_zero, keep_results=True)
    res = r.pop("_results")
    r.pop("_img_ids")
    d = AUX.get("pred_dir")
    if d:
        k = AUX["n_eval"] = AUX.get("n_eval", -1) + 1
        Path(d).mkdir(parents=True, exist_ok=True)
        keep = ("image_id", "category_id", "segmentation", "score")
        out = {q: [{f: x[f] for f in keep} for x in v] for q, v in res.items() if q != "aux"}
        for v in out.values():
            for x in v:
                x["segmentation"] = {"size": list(map(int, x["segmentation"]["size"])), "counts": x["segmentation"]["counts"]}
        C.write_json(Path(d) / f"preds_ep{k:02d}.json", {"task_id": C.TASK, "epoch": k, "results": out}, indent=None)
    return r


def hands(cond):
    if cond["hand"] == "none":
        return "", ""
    tr, va = TRUE if cond["hand_src"] == "gt" else PRED
    return ",".join(tr), ",".join(va)


def run_name(a):
    return f"{C.RUN}_{a.cond}_seed{a.seed}" + (f"_{a.host_tag}" if a.host_tag else "")


def cmd_train(a, cond):
    name = run_name(a)
    run, ck = C.RUNS / name, C.CKPT / name
    if (run / "start.txt").exists() and not a.smoke:
        raise SystemExit(f"同じ名前の学習が在る: {run}")
    AUX.update(seed=a.seed, pred_dir=str(ck), n_eval=-1)
    tr, va = hands({**cond, "hand_src": "gt"} if a.smoke and cond["hand"] != "none" else cond)          # 動作の確認は、交差適合の信号ができる前に行う
    n = argparse.Namespace(**SETTINGS, arch="cnxl", ann_dir=str(C.ann_of(cond["extra"], "train").parent), hand_train=tr, hand_val=va, run_dir=str(run), ckpt_dir=str(ck), videos="all", seed=a.seed, smoke=a.smoke,
                           smoke_steps=a.smoke_steps, smoke_val=a.smoke_val)
    run.mkdir(parents=True, exist_ok=True)
    C.write_json(run / "condition.json", {"task_id": C.TASK, "cond": a.cond, "condition": cond, "diff_from_base": K.diff(K.BASE, cond), "settings": SETTINGS, "hand_train": tr, "hand_val": va, "init": INIT, "lr_scale": LR_SCALE, "started_at": C.now()})
    ims = C.load(C.ann_of(cond["extra"], "train"))["images"]
    (run / "train_frames.txt").write_text("\n".join(sorted(i["stem"] for i in ims)) + "\n")
    G.cmd_train(n)


def loader(cond, train, bs, workers, limit=None, override=""):
    d = C.load(C.ann_of(cond["extra"], "train" if train else "val"))
    if limit or override:
        have = set(C.load(override + "_hand_index.json")["frames"]) if override else None
        ims = [i for i in d["images"] if i["stem"] in have] if override else d["images"][:: max(1, len(d["images"]) // limit)][:limit]
        ids = {i["id"] for i in ims}
        d = {**d, "images": ims, "annotations": [x for x in d["annotations"] if x["image_id"] in ids]}
    h = hands(cond)[0 if train else 1]
    if h and not all(Path(p + "_hand_index.json").exists() for p in h.split(",")):          # 試走は、交差適合の信号ができる前に行う。正解の手の channel で代える
        h = override or ",".join(TRUE[0 if train else 1])
    ds = DS(d, train, G.tower_of(C.TOWER)["swap0"], aug="lsj" if train else "none", hand=G.hand_store(h))
    g = torch.Generator()
    g.manual_seed(42)
    return torch.utils.data.DataLoader(ds, batch_size=bs, shuffle=train, num_workers=workers, collate_fn=G.T.collate, generator=g, drop_last=train), h  # nosemgrep


def optimizer(cfg, model, accum):
    from grasppilot.g5_train import patch_msda_bf16
    from mmengine.optim import build_optim_wrapper
    cfg.optim_wrapper.accumulative_counts = accum
    cfg.optim_wrapper.type, cfg.optim_wrapper.loss_scale, cfg.optim_wrapper.dtype = "AmpOptimWrapper", "dynamic", "bfloat16"
    patch_msda_bf16()
    return build_optim_wrapper(model, cfg.optim_wrapper)


def cmd_trial(a, cond):
    accum = SETTINGS["batch"] // SETTINGS["micro"]
    torch.manual_seed(42)
    np.random.seed(42)
    model, cfg, rep = build()
    optim = optimizer(cfg, model, accum)
    tl, h = loader(cond, True, SETTINGS["micro"], SETTINGS["workers"], override=a.hand_override)
    res = {"task_id": C.TASK, "cond": a.cond, "condition": cond, "values": rep["gtm_values"], "host": os.uname().nodename, "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"), "pid": os.getpid(), "hand_train_used": h,
           "frames_per_epoch": len(tl.dataset), "micro_per_epoch": len(tl.dataset) // SETTINGS["batch"] * accum, "n_params": rep["n_params"], "written_at": C.now()}
    groups = {}
    for gr in optim.optimizer.param_groups:
        for p in gr["params"]:
            groups[id(p)] = (gr["lr"], gr["weight_decay"])
    res["new_parts_lr"] = {k: groups[id(p)] for k, p in model.named_parameters() if any(q in k for q in ("conv1s", "backbone.gamma", "mulconv", "handquery", "handattn", "tokattn", "bndq", "stem.0.weight"))}
    model.train()
    torch.cuda.reset_peak_memory_stats()
    it, ts, first, last = iter(tl), [], None, None
    try:
        for u in range(a.updates + 3):
            t0 = time.monotonic()
            for _ in range(accum):
                x, s = G.to_inputs(model, next(it), training=True)
                with optim.optim_context(model):
                    losses = model.loss(x, s)
                loss, logv = model.parse_losses(losses)
                assert torch.isfinite(loss)
                optim.update_params(loss)
            torch.cuda.synchronize()
            first, last = first if first is not None else float(loss), float(loss)
            if u >= 3:
                ts.append(time.monotonic() - t0)
        res.update(ok=True, seconds_per_micro=float(np.mean(ts) / accum), seconds_per_micro_median=float(np.median(ts) / accum), loss_first=first, loss_last=last, n_losses=len(losses),
                   losses_sample={k: float(v) for k, v in list(logv.items())[:4] + list(logv.items())[-3:]}, peak_train_gib=torch.cuda.max_memory_allocated() / 2**30, peak_reserved_gib=torch.cuda.max_memory_reserved() / 2**30)
        new = {k: float(p.grad.abs().max()) if p.grad is not None else None for k, p in model.named_parameters() if k in res["new_parts_lr"]}
        res["new_parts_changed"] = {k: float(p.detach().abs().max()) for k, p in model.named_parameters() if k in res["new_parts_lr"] and (".out" in k or "to_" in k or "mulconv" in k or k.endswith("gamma"))}
        res["n_new_params"] = len(new)
        vl, _ = loader(cond, False, 2, SETTINGS["workers"], limit=a.val_frames)
        torch.cuda.reset_peak_memory_stats()
        r = evaluate(model, vl, C.ann_of(True, "val"), G.tower_of(C.TOWER))
        res.update(val_frames=r["n_images"], val_seconds_per_frame=(r["infer_seconds"] + 0) / r["n_images"], peak_val_gib=torch.cuda.max_memory_allocated() / 2**30)
    except torch.cuda.OutOfMemoryError as e:
        res.update(ok=False, error="OutOfMemoryError", detail=str(e)[:300])
    C.write_json(a.out, res)
    print("[trial] DONE", json.dumps({k: v for k, v in res.items() if k not in ("new_parts_lr", "new_parts_changed", "condition")}, ensure_ascii=False), flush=True)


@torch.no_grad()
def cmd_zeroinit(a, cond):
    """同じ画像で、足した部品の在るモデルと無いモデルの出力を比べる。部品の最後の層を乱数にすると差が出ることも見る。
    比べる相手: G0 は 3 channel のモデル（G-1 と同じ）、それ以外は base（渡し方を替える G-4〜G-6 は 3 channel のモデル）。"""
    import copy
    vl, h = loader(cond, False, 2, 2, limit=4)
    batches = list(vl)
    ref = copy.deepcopy(K.BASE) if not (a.cond == "G0" or cond["hand"] != "channel") else {**K.BASE, "hand": "none"}
    torch.manual_seed(42)
    model, _, rep = build()
    model.eval()

    def outs(m, zero3=False):
        o = []
        for b in batches:
            x, s = one_input(m, b, False)
            x = x[:, :3] if zero3 else x
            c, k = m.panoptic_head.predict(m.extract_feat(x), s)
            o.append((c.cpu(), k.cpu()))
        return o
    mine = outs(model)
    names = [k for k, _ in model.named_parameters() if any(q in k for q in (".out.", "to_feat", "to_embed", "mulconv", "bndq.out", "gamma")) and "stages" not in k and any(q in k for q in ("backbone.gamma", "mulconv", "handquery", "handattn", "tokattn", "bndq"))]
    if cond["hand"] == "channel" and a.cond == "G0":
        names = ["backbone.net.stem.0.weight"]
    for k, p in model.named_parameters():
        if k in names:
            if k.endswith("stem.0.weight"):
                p[:, 3:] = torch.randn_like(p[:, 3:]) * 0.02
            elif not k.endswith("gamma"):
                p.copy_(torch.randn_like(p) * 0.02)
    broken = outs(model)
    n_mine = sum(p.numel() for p in model.parameters())
    del model
    setup_ref = {**cond, **ref}
    COND.clear()
    COND.update(setup_ref)
    torch.manual_seed(42)
    base, _, rb = build()
    base.eval()
    other = outs(base, zero3=ref["hand"] == "none")
    d = lambda p, q: {"cls": max(float((x[0] - y[0]).abs().max()) for x, y in zip(p, q)), "mask": max(float((x[1] - y[1]).abs().max()) for x, y in zip(p, q))}  # noqa: E731
    res = {"task_id": C.TASK, "cond": a.cond, "written_at": C.now(), "reference": ref, "frames": [m["stem"] for b in batches for _, m, _, _ in b], "hand_val_used": h, "max_abs_diff_before_training": d(mine, other),
           "max_abs_diff_with_random_last_layer": d(broken, other), "randomized": names, "n_params": n_mine, "n_params_reference": sum(p.numel() for p in base.parameters())}
    C.write_json(a.out, res)
    print("[zeroinit]", json.dumps({k: res[k] for k in ("cond", "max_abs_diff_before_training", "max_abs_diff_with_random_last_layer", "n_params", "n_params_reference")}), len(names), flush=True)


def cmd_evalckpt(a, cond):
    va = C.ann_of(True, "val")
    n = argparse.Namespace(tower=C.TOWER, val_json=str(va), ann_dir="", ckpt=a.ckpt, arch="cnxl", hand_val=hands(cond)[1], hand_zero=False, save_preds="", out=a.out)
    AUX["pred_dir"] = a.pred_dir
    G.cmd_evalckpt(n)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("train", "trial", "zeroinit", "evalckpt"))
    ap.add_argument("--cond", required=True)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--host-tag", default="")
    ap.add_argument("--updates", type=int, default=20)
    ap.add_argument("--val-frames", type=int, default=40)
    ap.add_argument("--out", default="")
    ap.add_argument("--ckpt", default="")
    ap.add_argument("--pred-dir", default="")
    ap.add_argument("--hand-override", default="", help="試走だけ: 交差適合の信号ができる前に、この信号の在るフレームだけで回す")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--smoke-steps", type=int, default=4)
    ap.add_argument("--smoke-val", type=int, default=10)
    a = ap.parse_args()
    extra = C.load(C.REC / "g13.json")["conds"] if a.cond not in K.CONDS else None
    cond = K.resolve(a.cond, extra)
    setup(cond)
    {"train": cmd_train, "trial": cmd_trial, "zeroinit": cmd_zeroinit, "evalckpt": cmd_evalckpt}[a.cmd](a, cond)
