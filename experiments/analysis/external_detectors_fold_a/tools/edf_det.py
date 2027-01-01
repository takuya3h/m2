"""3 つの手法の学習と推論。手法ごとの仮想環境で動かす（起動は edf_run.sh。LD_LIBRARY_PATH と秘匿の環境変数を渡さない）。

    edf_det.py train <dfine|tinyformer|rfdetr> --name N --weight K --mult 1 --seed 42 [--stop-after E] [--resume]
    edf_det.py coco  <重みの名前> [--random]                 COCO の val 5,000 枚を推論 → preds/coco_*.npz
    edf_det.py infer --name N --epoch E                      run の epoch E の EMA の重みで val を推論し直す → preds/<N>_ep<E>.npz
公式の設定ファイルを読み込み、クラスの数・データの場所・出力先・学習率の倍率だけを上書きする（D-FINE と TinyFormer）。RF-DETR は train() の引数で同じことをする。
どの run でも、最初の更新の前に、実際の optimizer・DataLoader・モデル・読み込んだ重みから設定を書き出し（settings.json）、epoch ごとに、EMA の重みと、付属の評価に渡った予測を残す。
"""
from __future__ import annotations

import argparse
import collections
import importlib
import json
import math
import os
import random
import runpy
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

YML = {"dfine": "configs/dfine/custom/objects365/dfine_hgnetv2_l_obj2custom.yml", "tinyformer": "configs/tinyformer/visdrone/tinyformer_dinov3_l_coco_pbm_visdrone.yml"}
COCO_YML = {"dfine_l_coco": ("dfine", "configs/dfine/dfine_hgnetv2_l_coco.yml"), "dfine_l_obj2coco": ("dfine", "configs/dfine/objects365/dfine_hgnetv2_l_obj2coco.yml"),
            "tinyformer_l_pbm": ("tinyformer", "configs/tinyformer/tinyformer_dinov3_l_coco_pbm.yml"), "rfdetr_l": ("rfdetr", None)}
PKG = {"dfine": "src", "tinyformer": "engine"}
DFINE_EMA_WARMUPS = 1000
RANK = int(os.environ.get("RANK", 0))
BUFFER_OK = ("_kp_active_mask",)                                       # RF-DETR の keypoint 用の buffer。parameter ではなく、公開の重みに無い。検出では使わない
HEAD = ("score_head", "denoising_class_embed", "class_embed")          # 分類の部分の parameter の名前


class Done(Exception):
    pass


def rel(p):
    return p.removeprefix(str(C.RAW) + "/")


def enter(method):
    root = C.SRC[method]
    sys.path.insert(0, str(root))
    return root


# ------------------------------------------------------------ 記録
def compare_weights(now, ref):
    """学習の前のモデルの値と、公開の重みの値を、名前ごとに比べる。"""
    r = collections.defaultdict(list)
    for k, v in now.items():
        if k not in ref:
            r["not_in_file"].append(k)
        elif v.shape != ref[k].shape:
            same = v.dim() and v.shape[1:] == ref[k].shape[1:] and v.shape[0] < ref[k].shape[0] and torch.equal(v.cpu().float(), ref[k][: v.shape[0]].cpu().float())
            r["shape_differs_first_rows_copied" if same else "shape_differs_not_copied"].append(k)
        elif torch.equal(v.cpu().to(ref[k].dtype), ref[k].cpu()):
            r["equal"].append(k)
        else:
            r["same_shape_value_differs"].append(k)
    out = {"tensors": len(now), "equal": len(r["equal"]), **{k: v for k, v in r.items() if k != "equal"}, "file_only": [k for k in ref if k not in now]}
    bad = [k for n, v in r.items() if n != "equal" for k in v if not any(h in k for h in HEAD) and k not in BUFFER_OK]
    out["outside_classification_not_loaded"] = bad
    out["pass"] = not bad and len(r["equal"]) > 0
    return out


def groups_of(opt, model):
    name = {id(p): n for n, p in model.named_parameters()}
    out = []
    for g in opt.param_groups:
        ns = [name.get(id(p), "?") for p in g["params"]]
        out.append({"lr": g["lr"], "initial_lr": g.get("initial_lr"), "weight_decay": g["weight_decay"], "betas": list(g.get("betas", [])), "tensors": len(ns), "parameters": int(sum(p.numel() for p in g["params"])), "first": ns[0], "last": ns[-1]})
    return out


class Rec:
    """run の記録。history.json（epoch ごと）、settings.json（最初の更新の前）、inputs.json（モデルに入った形）。"""

    def __init__(self, run, a):
        self.run, self.a, self.hist = run, a, []
        if a.resume and (run / "history.json").exists():
            self.hist = C.load(run / "history.json")
        self.t = time.time()
        self.shapes, self.steps, self.lrs, self.amp = collections.Counter(), 0, [], None
        self.trained = False

    def watch(self, model, opt):
        def pre(m, x, k=None):
            if not m.training:
                return
            t = x[0]
            t = getattr(t, "tensors", t)
            self.shapes["x".join(map(str, t.shape))] += 1
            if self.amp is None:
                self.amp = {"autocast": torch.is_autocast_enabled(), "dtype": str(torch.get_autocast_gpu_dtype())}
        model.register_forward_pre_hook(pre)

        def post(o, *_):
            self.steps += 1
            if self.steps % 100 == 0 and RANK == 0:
                print(f"[step] {self.steps} {time.time():.1f}", flush=True)
            if self.steps <= 3:
                self.lrs.append([g["lr"] for g in o.param_groups])
        opt.register_step_post_hook(post)

    def settings(self, d):
        if RANK == 0:
            C.write_json(self.run / ("settings_resume.json" if self.a.resume else "settings.json"), d)

    def add(self, epoch, ap, extra, preds, state):
        now = time.time()
        row = {"epoch": epoch, "trainer_mAP": float(ap), **extra, "peak_alloc_gib": torch.cuda.max_memory_allocated() / 2**30, "peak_reserved_gib": torch.cuda.max_memory_reserved() / 2**30, "seconds_with_eval": now - self.t, "optimizer_steps_total": self.steps, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        self.t = now
        self.hist.append(row)
        C.write_json(self.run / "history.json", self.hist)
        C.write_json(self.run / "inputs.json", {"shapes": dict(self.shapes), "amp": self.amp, "first_steps_lr": self.lrs, "steps": self.steps, "ranks": int(os.environ.get("WORLD_SIZE", 1))})
        (self.run / "ema").mkdir(exist_ok=True)
        (self.run / "pred").mkdir(exist_ok=True)
        np.savez(self.run / f"pred/ep{epoch:03d}.npz", **preds)
        torch.save(state, self.run / f"ema/ep{epoch:03d}.pth")
        best = max(self.hist, key=lambda r: r["trainer_mAP"])
        print(f"[edf] {self.a.name} epoch {epoch} mAP {ap:.4f} best {best['trainer_mAP']:.4f}@{best['epoch']} {row['seconds_with_eval']:.0f}s peak {row['peak_alloc_gib']:.1f}GiB", flush=True)


def pack(rows, n_cls=None):
    """rows: (image_id, labels, boxes xyxy, scores) の並び → 共通の採点が読む配列。n_cls 以上の番号（RF-DETR の余分の枠）は落とす。"""
    I, L, B, K = [], [], [], []
    for i, lab, box, sc in rows:
        lab, box, sc = (torch.as_tensor(x).detach().float().cpu().numpy() for x in (lab, box, sc))
        ok = np.ones(len(sc), bool) if n_cls is None else (lab >= 0) & (lab < n_cls)
        lab, box, sc = lab[ok], box[ok].astype(np.float64), sc[ok]
        I.append(np.full(len(sc), i))
        L.append(lab.astype(np.int64))
        B.append(np.concatenate([box[:, :2], box[:, 2:] - box[:, :2]], 1))
        K.append(sc.astype(np.float64))
    return {"image_id": np.concatenate(I).astype(np.int64), "category_id": np.concatenate(L), "bbox": np.concatenate(B), "score": np.concatenate(K)}


# ------------------------------------------------------------ D-FINE と TinyFormer
def ds_yaml(method, run, a):
    k = a.mult
    if method == "dfine":
        opt = [("^(?=.*backbone)(?!.*norm|bn).*$", 1.25e-5, None), ("^(?=.*(?:encoder|decoder))(?=.*(?:norm|bn)).*$", None, 0.0)]
        lr = 2.5e-4
    else:
        opt = [("^(?=.*.dinov3)(?!.*(?:norm|bn|bias)).*$", 1.25e-5, None), ("^(?=.*.dinov3)(?=.*(?:norm|bn|bias)).*$", 1.25e-5, 0.0), ("^(?=.*(?:sda|encoder|decoder))(?=.*(?:norm|bn|bias)).*$", None, 0.0)]
        lr = 5e-4
    lines = [f"__include__: ['{C.SRC[method] / YML[method]}']", f"num_classes: {C.N_CLS}", "remap_mscoco_category: False", f"output_dir: {run}/out", "optimizer:", "  params:"]
    for rx, l, wd in opt:
        lines += [f"    - params: '{rx}'"] + ([f"      lr: {l * k!r}"] if l is not None else []) + ([f"      weight_decay: {wd}"] if wd is not None else [])
    lines += [f"  lr: {lr * k!r}"]
    if method == "dfine":
        lines += ["ema:", f"  warmups: {DFINE_EMA_WARMUPS}"]          # 利用者の決定（2027-01-01、spec.yaml の meta.amendments）。公式の obj2custom.yml は 0。decay 0.9999 は変えない
    for part, key in (("train", "train_dataloader"), ("val", "val_dataloader")):
        lines += [f"{key}:", "  dataset:", "    img_folder: /", f"    ann_file: {small_train(run, a) if part == 'train' and a.debug_batch else C.ANN / f'coco/{part}.json'}"]
        if part == "train" and a.debug_batch:
            lines += [f"  total_batch_size: {a.debug_batch}"]
    return "\n".join(lines) + "\n"


def small_train(run, a):
    """道具の動作の確認だけに使う、学習の画像の少ない写し（--debug-batch）。本番では使わない。"""
    d = C.load(C.ANN / "coco/train.json")
    im = d["images"][:: len(d["images"]) // (a.debug_batch * 10)][: a.debug_batch * 10]
    ids = {i["id"] for i in im}
    C.write_json(run / "debug_train.json", {**d, "images": im, "annotations": [x for x in d["annotations"] if x["image_id"] in ids]}, indent=None)
    return run / "debug_train.json"


def ds_unwrap(m):
    return m.module if hasattr(m, "module") else m


def train_ds(method, run, a, rec):
    root = enter(method)
    (run / "cwd").mkdir(exist_ok=True)
    os.chdir(run / "cwd")                       # 公式のコードは相対の場所に書くものが在る
    DS = importlib.import_module(f"{PKG[method]}.solver.det_solver")
    ev0, tr0, off = DS.evaluate, DS.train_one_epoch, 0 if method == "dfine" else 2
    ref = torch.load(C.WEIGHT[a.weight], map_location="cpu", weights_only=False)
    ref = ref["ema"]["module"] if "ema" in ref else ref["model"]
    state = {}

    def train_one_epoch(*x, **k):
        model, crit, loader, opt, dev, epoch = x[off:off + 6]
        if a.stop_after and len(rec.hist) >= a.stop_after:
            raise Done
        if not rec.trained:
            m = ds_unwrap(model)
            cf = loader.collate_fn
            t = getattr(loader.dataset, "_transforms", None)
            rec.settings({"task_id": C.TASK, "method": method, "name": a.name, "mult": a.mult, "seed": a.seed, "torch_initial_seed": torch.initial_seed(), "weight": a.weight, "weight_file": str(C.WEIGHT[a.weight]), "weight_check": compare_weights(m.state_dict(), ref),
                          "optimizer": type(opt).__name__, "groups": groups_of(opt, m), "lr_scheduler": {kk: str(v) for kk, v in vars(x[1]).items()} if method == "tinyformer" else None, "warmup": str(vars(k["lr_warmup_scheduler"]).get("warmup_duration")) if k.get("lr_warmup_scheduler") is not None else None,
                          "batch_per_rank": loader.batch_size, "world_size": int(os.environ.get("WORLD_SIZE", 1)), "batch_total": loader.batch_size * int(os.environ.get("WORLD_SIZE", 1)), "accumulate": 1, "drop_last": loader.drop_last, "workers": loader.num_workers, "steps_per_epoch": len(loader),
                          "train_images": len(loader.dataset), "train_names_sha256": __import__("hashlib").sha256("\n".join(sorted(rel(i["file_name"]) for i in loader.dataset.coco.dataset["images"])).encode()).hexdigest(), "train_ann": str(loader.dataset.ann_file), "transforms": repr(t).split("\n"),
                          "collate": {kk: v for kk, v in vars(cf).items() if isinstance(v, (int, float, str, bool, list, tuple))}, "max_norm": k.get("max_norm"), "scaler": k.get("scaler") is not None, "ema": {"decay": k["ema"].decay, "warmups": k["ema"].warmups, "start": getattr(k["ema"], "start", None)},
                          "criterion": {"weight_dict": crit.weight_dict, "losses": crit.losses, "matcher": repr(crit.matcher), "vars": {kk: v for kk, v in vars(crit).items() if isinstance(v, (int, float, str, bool))}},
                          "parameters": sum(p.numel() for p in m.parameters()), "parameters_trainable": sum(p.numel() for p in m.parameters() if p.requires_grad), "class_head_shape": list(m.decoder.dec_score_head[-1].weight.shape), "eval_spatial_size": getattr(m.decoder, "eval_spatial_size", None),
                          "epochs": state["cfg"].get("epochs", state["cfg"].get("epoches")), "yaml_all": state["cfg"]})
            rec.watch(m, opt)
        rec.trained = True
        state["model"] = ds_unwrap(model)
        state["epoch"], t = epoch, time.time()
        r = tr0(*x, **k)
        state["raw"] = {n: v.detach().cpu().clone() for n, v in ds_unwrap(model).state_dict().items()} if RANK == 0 else None          # EMA を掛ける前の重み（記録だけ）
        state["train_seconds"], state["loss"], state["ema"], state["lr"] = time.time() - t, r.get("loss"), k["ema"], [g["lr"] for g in opt.param_groups]
        return r

    def evaluate(module, crit, post, loader, evaluator, *x, **k):
        rows, up = [], evaluator.update

        def update(res):
            rows.extend((int(i), o["labels"].cpu(), o["boxes"].cpu(), o["scores"].cpu()) for i, o in res.items())
            return up(res)
        evaluator.update = update
        raw = {}
        if method == "dfine" and rec.trained:           # EMA を掛ける前の重みの値（記録だけ。選択と判定に使わない）。学習の乱数を動かさない
            t, st = time.time(), (torch.get_rng_state(), torch.cuda.get_rng_state(), np.random.get_state(), random.getstate())
            q = ev0(state["model"], crit, post, loader, evaluator, *x, **k)[0]["coco_eval_bbox"]
            torch.set_rng_state(st[0])
            torch.cuda.set_rng_state(st[1])
            np.random.set_state(st[2])
            random.setstate(st[3])
            raw = {"raw_mAP": q[0], "raw_AP50": q[1], "raw_eval_seconds": time.time() - t}
            if RANK == 0:
                (run / "pred").mkdir(exist_ok=True)
                np.savez(run / f"pred/raw_ep{state['epoch']:03d}.npz", **pack(rows))
            rows.clear()
        t = time.time()
        r = ev0(module, crit, post, loader, evaluator, *x, **k)
        del evaluator.update
        if not rec.trained:                     # 続きから始めるときの、学習の前の評価
            return r
        if torch.distributed.is_available() and torch.distributed.is_initialized():
            got = [None] * torch.distributed.get_world_size()
            torch.distributed.all_gather_object(got, rows)
            rows = list({q[0]: q for g in got for q in g}.values())
        if RANK == 0:
            rec.add(state["epoch"], r[0]["coco_eval_bbox"][0], {"trainer_AP50": r[0]["coco_eval_bbox"][1], **raw, "loss": state["loss"], "lr_end": state["lr"], "train_seconds": state["train_seconds"], "eval_seconds": time.time() - t, "ema_decay": k_decay(state["ema"])}, pack(rows),
                    {"ema": {"module": ds_unwrap(module).state_dict()}, "raw": state["raw"], "epoch": state["epoch"]})
        return r

    def k_decay(ema):
        return ema.decay

    DS.evaluate, DS.train_one_epoch = evaluate, train_one_epoch
    core = importlib.import_module(f"{PKG[method]}.core")
    Y0 = core.YAMLConfig

    class Y(Y0):
        def __init__(self, *x, **k):
            super().__init__(*x, **k)
            state["cfg"] = json.loads(json.dumps(self.yaml_cfg, default=str))
    core.YAMLConfig = Y
    yml = run / "config.yml"
    if RANK == 0 and not a.resume:
        yml.write_text(ds_yaml(method, run, a))
    while not yml.exists():
        time.sleep(0.2)
    if a.resume:
        last = torch.load(run / "out/last.pth", map_location="cpu", weights_only=False)["last_epoch"]
        rec.hist = [h for h in rec.hist if h["epoch"] <= last]
        src = ["-r", str(run / "out/last.pth")]
    else:
        src = ["-t", str(C.WEIGHT[a.weight])]
    sys.argv = [str(root / "train.py"), "-c", str(yml), *src, "--use-amp", "--seed", str(a.seed)]
    try:
        runpy.run_path(sys.argv[0], run_name="__main__")
    except Done:
        pass


def ds_model(method, yml, ckpt):
    root = enter(method)
    Y = importlib.import_module(f"{PKG[method]}.core").YAMLConfig
    os.chdir(root)
    cfg = Y(str(yml))
    if "HGNetv2" in cfg.yaml_cfg:
        cfg.yaml_cfg["HGNetv2"]["pretrained"] = False
    m, chk = cfg.model, None
    if ckpt is not None:
        ref = torch.load(ckpt, map_location="cpu", weights_only=False)
        ref = ref["ema"]["module"] if "ema" in ref else ref["model"]
        m.load_state_dict(ref)
        chk = compare_weights(m.state_dict(), ref)
    return cfg, m.cuda().eval(), chk


@torch.no_grad()
def ds_infer(method, cfg, m, img_folder, ann):
    """公式の val の DataLoader と後処理をそのまま使う。fp32。"""
    v = cfg.yaml_cfg["val_dataloader"]
    v["dataset"]["img_folder"], v["dataset"]["ann_file"] = str(img_folder), str(ann)
    v["total_batch_size"], v["num_workers"] = 32, 8
    post, rows = cfg.postprocessor.cuda().eval(), []
    for x, t in cfg.val_dataloader:
        r = post(m(x.cuda()), torch.stack([q["orig_size"] for q in t]).cuda())
        rows += [(int(q["image_id"]), o["labels"], o["boxes"], o["scores"]) for q, o in zip(t, r, strict=True)]
    return rows, {"input": list(x.shape), "images": len(rows)}


# ------------------------------------------------------------ RF-DETR
def train_rfdetr(run, a, rec):
    import rfdetr.training as RT
    from pytorch_lightning import Callback
    from rfdetr import RFDETRLarge
    (run / "cwd").mkdir(exist_ok=True)
    os.chdir(run / "cwd")
    ref = torch.load(C.WEIGHT[a.weight], map_location="cpu", weights_only=False)
    ref = ref.get("model", ref)
    keep = {}

    class Hook(Callback):
        def on_train_start(self, tr, pm):
            net, opt, tc, dl = pm.model, tr.optimizers[0], pm.train_config, tr.train_dataloader
            net = getattr(net, "_orig_mod", net)
            ds = tr.datamodule._dataset_train
            rec.settings({"task_id": C.TASK, "method": "rfdetr", "name": a.name, "mult": a.mult, "seed": a.seed, "torch_initial_seed": torch.initial_seed(), "weight": a.weight, "weight_file": str(C.WEIGHT[a.weight]), "weight_check": compare_weights(net.state_dict(), ref),
                          "optimizer": type(opt).__name__, "groups": groups_of(opt, net), "batch_per_rank": dl.batch_size, "world_size": tr.world_size, "accumulate": tr.accumulate_grad_batches, "batch_total": dl.batch_size * tr.world_size * tr.accumulate_grad_batches, "drop_last": dl.drop_last, "workers": dl.num_workers, "steps_per_epoch": len(dl) // tr.accumulate_grad_batches,
                          "train_images": len(ds), "train_loader_items": len(dl.dataset), "train_names_sha256": __import__("hashlib").sha256("\n".join(sorted(rel(i["file_name"]) for i in ds.coco.dataset["images"])).encode()).hexdigest(), "transforms": repr(ds._transforms).split("\n"), "cat2label": getattr(ds, "cat2label", None) and {str(q): v for q, v in ds.cat2label.items()},
                          "precision": str(tr.precision), "max_norm": tc.clip_max_norm, "epochs": tr.max_epochs, "ema": {"decay": tc.ema_decay, "tau": tc.ema_tau, "use": tc.use_ema}, "parameters": sum(p.numel() for p in net.parameters()), "parameters_trainable": sum(p.numel() for p in net.parameters() if p.requires_grad), "class_head_shape": list(net.class_embed.weight.shape),
                          "train_config": json.loads(tc.model_dump_json()), "model_config": json.loads(pm.model_config.model_dump_json()), "test_folder_exists": (C.ANN / "rfdetr/test").exists()})
            rec.watch(net, opt)

        def on_train_epoch_start(self, tr, pm):
            keep["t"], keep["loss"] = time.time(), []

        def on_train_batch_end(self, tr, pm, out, batch, i):
            keep["loss"].append((out["loss"] if isinstance(out, dict) else out).detach())

        def on_validation_epoch_start(self, tr, pm):
            keep["rows"], keep["tv"] = [], time.time()

        def on_validation_batch_end(self, tr, pm, out, batch, i, dataloader_idx=0):
            keep["rows"] += [(int(t["image_id"]), o["labels"].cpu(), o["boxes"].float().cpu(), o["scores"].float().cpu()) for t, o in zip(out["targets"], out["results"], strict=True)]

        def on_validation_end(self, tr, pm):
            if tr.sanity_checking:
                return
            m = tr.callback_metrics
            ema = next(c for c in tr.callbacks if hasattr(c, "get_ema_model_state_dict"))
            sd = {k: v.detach().cpu().clone() for k, v in ema.get_ema_model_state_dict().items()}
            rec.add(tr.current_epoch, m["val/ema_mAP_50_95"], {"trainer_AP50": float(m.get("val/ema_mAP_50", math.nan)), "loss": float(torch.stack(keep["loss"]).mean()), "loss_nonfinite_steps": int((~torch.isfinite(torch.stack(keep["loss"]))).sum()), "lr_end": [g["lr"] for g in tr.optimizers[0].param_groups], "train_seconds": keep["tv"] - keep["t"], "eval_seconds": time.time() - keep["tv"]}, pack(keep["rows"], C.N_CLS), {"model": sd, "epoch": tr.current_epoch})
            if a.stop_after and len(rec.hist) >= a.stop_after:
                tr.should_stop = True

    b0 = RT.build_trainer

    def build(*x, **k):
        t = b0(*x, **k)
        t.callbacks.append(Hook())
        return t
    RT.build_trainer = build
    m = RFDETRLarge(pretrain_weights=str(C.WEIGHT[a.weight]), num_classes=C.N_CLS)
    more = {}
    if a.resume:
        ck = max((run / "out").glob("*.ckpt"), key=lambda p: p.stat().st_mtime)
        ep = torch.load(ck, map_location="cpu", weights_only=False)["epoch"]
        rec.hist = [h for h in rec.hist if h["epoch"] <= ep]
        more = {"resume": str(ck)}
    m.train(dataset_dir=str(C.ANN / "rfdetr"), output_dir=str(run / "out"), epochs=100, batch_size=a.micro, grad_accum_steps=16 // a.micro, lr=1e-4 * a.mult, lr_encoder=1.5e-4 * a.mult, seed=a.seed, num_workers=a.workers, run_test=False, tensorboard=False, device="cuda", **more)


def rf_model(ckpt, n=None, sd=None):
    from rfdetr import RFDETRLarge
    m = RFDETRLarge(pretrain_weights=None if ckpt is None else str(ckpt), **({"num_classes": n} if n else {}))
    net = m.model.model
    chk = None
    if sd is not None:
        net.load_state_dict(sd)
        chk = compare_weights(net.state_dict(), sd)
    elif ckpt is not None:
        ref = torch.load(ckpt, map_location="cpu", weights_only=False)
        chk = compare_weights(net.state_dict(), ref.get("model", ref))
    return m, net.cuda().eval(), chk


@torch.no_grad()
def rf_infer(m, net, kind, root):
    """公式の val の dataset と後処理をそのまま使う。fp32。"""
    from rfdetr.config import TrainConfig
    from rfdetr.datasets import build_dataset
    from rfdetr.models.postprocess import PostProcess
    from rfdetr.training.module_data import _namespace_from_configs
    from rfdetr.utilities.tensors import collate_fn
    ns = _namespace_from_configs(m.model_config, TrainConfig(dataset_dir=str(root), dataset_file=kind))
    ds = build_dataset("val", ns, m.model_config.resolution)
    post, rows = PostProcess(num_select=300), []
    for x, t in torch.utils.data.DataLoader(ds, 16, num_workers=8, collate_fn=collate_fn):
        r = post(net(x.to("cuda")), torch.stack([q["orig_size"] for q in t]).cuda())
        rows += [(int(q["image_id"]), o["labels"], o["boxes"], o["scores"]) for q, o in zip(t, r, strict=True)]
    return rows, {"input": list(x.tensors.shape), "images": len(rows)}


# ------------------------------------------------------------ 命令
def cmd_train(a):
    run = C.S / "runs" / a.name
    if RANK == 0 and not a.resume:
        if run.exists():
            raise SystemExit(f"出力先が在る: {run}")
        run.mkdir(parents=True)
        free = shutil.disk_usage(C.S).free / 2**30
        if free < 150:
            raise SystemExit(f"保存先の空きが足りない: {free:.0f} GiB")
        C.write_json(run / "command.json", {"argv": [sys.executable, *sys.argv], "git_commit": __import__("subprocess").run(["git", "-C", str(C.M), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(), "tool_sha256": C.sha256(__file__), "torch": torch.__version__, "host": C.HOST, "gpus": os.environ.get("CUDA_VISIBLE_DEVICES"),
                                             "weight_sha256": C.sha256(C.WEIGHT[a.weight]), "ann_sha256": {p: C.sha256(C.ANN / f"coco/{p}.json") for p in ("train", "val")}, "start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    rec = Rec(run, a)
    train_rfdetr(run, a, rec) if a.method == "rfdetr" else train_ds(a.method, run, a, rec)
    if RANK == 0:
        C.write_json(run / "done.json", {"epochs": len(rec.hist), "last_epoch": rec.hist[-1]["epoch"], "end_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "stop_after": a.stop_after})
        print("[edf] DONE", a.name, flush=True)


def save(name, rows, n_cls, info):
    (C.S / "preds").mkdir(exist_ok=True)
    P = pack(rows, n_cls)
    np.savez(C.S / f"preds/{name}.npz", **P)
    C.write_json(C.S / f"preds/{name}.json", {"task_id": C.TASK, "name": name, **info, "predictions": len(P["score"])})
    print("[edf]", name, {k: v for k, v in info.items() if k != "weight_check"}, len(P["score"]), (info.get("weight_check") or {}).get("pass"), flush=True)


def cmd_coco(a):
    method, yml = COCO_YML[a.key]
    ck, ann, t = None if a.random else C.WEIGHT[a.key], C.S / "coco/annotations/instances_val2017.json", time.time()
    if a.random:
        torch.manual_seed(0)
    if method == "rfdetr":
        m, net, chk = rf_model(ck)
        rows, info = rf_infer(m, net, "coco", C.S / "coco")
    else:
        cfg, net, chk = ds_model(method, C.SRC[method] / yml, ck)
        rows, info = ds_infer(method, cfg, net, C.S / "coco/val2017", ann)
    save(f"coco_{a.key}" + ("_random" if a.random else ""), rows, None, {**info, "weight": str(ck), "weight_check": chk, "parameters": sum(p.numel() for p in net.parameters()), "seconds": time.time() - t})


def cmd_infer(a):
    run = C.S / "runs" / a.name
    method, ck, t = C.load(run / "settings.json")["method"], run / f"ema/ep{a.epoch:03d}.pth", time.time()
    if method == "rfdetr":
        m, net, chk = rf_model(C.WEIGHT["rfdetr_l"], C.N_CLS, torch.load(ck, map_location="cpu", weights_only=False)["model"])
        rows, info = rf_infer(m, net, "roboflow", C.ANN / "rfdetr")
    else:
        cfg, net, chk = ds_model(method, run / "config.yml", ck)
        rows, info = ds_infer(method, cfg, net, "/", C.ANN / "coco/val.json")
    save(f"{a.name}_ep{a.epoch:03d}", rows, C.N_CLS, {**info, "weight": str(ck), "weight_sha256": C.sha256(ck), "weight_check": chk, "parameters": sum(p.numel() for p in net.parameters()), "seconds": time.time() - t})


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("train")
    p.add_argument("method", choices=["dfine", "tinyformer", "rfdetr"])
    p.add_argument("--name", required=True)
    p.add_argument("--weight", required=True, choices=list(C.WEIGHT))
    p.add_argument("--mult", type=float, required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--micro", type=int, default=16)
    p.add_argument("--workers", type=int, default=2)          # RF-DETR だけ。公式の既定は 2。6 にしても速くならなかった（0.405 対 0.385 秒/step）
    p.add_argument("--debug-batch", type=int, default=0)      # D-FINE と TinyFormer の道具の動作の確認だけ
    p.add_argument("--stop-after", type=int, default=0)
    p.add_argument("--resume", action="store_true")
    p = sp.add_parser("coco")
    p.add_argument("key", choices=list(COCO_YML))
    p.add_argument("--random", action="store_true")
    p = sp.add_parser("infer")
    p.add_argument("--name", required=True)
    p.add_argument("--epoch", type=int, required=True)
    a = ap.parse_args()
    C.log_reads(f"{a.cmd}_{getattr(a, 'name', None) or a.key}")
    {"train": cmd_train, "coco": cmd_coco, "infer": cmd_infer}[a.cmd](a)


if __name__ == "__main__":
    main()
