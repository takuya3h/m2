"""手の検出（SPEC §4.2）。RF-DETR L（.venv-rfdetr）と D-FINE X（.venv-dfine）を、COCO の公開の重みから公式の fine-tune の設定で学習する。

    train <dfine|rfdetr> --cls 4|1 --run-dir D [--smoke N]
    infer <dfine|rfdetr> --cls 4|1 --run-dir D --part val|train     予測を書く。1 クラスのときは query ごとの embedding（分類の head の入力）も書く
前の契約の道具（hdp_flip.py）の反転（左右の label を入れ替える）を 4 クラスで使う。1 クラスは label が 1 つなので標準の反転のまま。
停止規則: epoch ごとに val の bounding box の AP を測り、5 epoch 前までの最良からの伸びが 0.005 より小さくなった最初の epoch で止める。上限は公式の epoch の数。
D-FINE の公式の batch 32（GPU 4 枚）は 1 枚に載らないので 8 にし、README の「Customizing Batch Size」の線形の換算（学習率、EMA、warmup）を当てる。"""
from __future__ import annotations

import argparse
import os
import runpy
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_detector_prep/tools"))
import hdp_flip as F  # noqa: E402

OLD = C.S / "hand_detector_prep"
SRC = OLD / "src"
W8 = OLD / "weights"
F.SRC = SRC
GAIN, SPAN = 0.005, 5
EPOCHS = {"dfine": 80, "rfdetr": 100}       # 公式の fine-tune の設定の epoch の数
BATCH = {"dfine": 8, "rfdetr": 4}


def should_stop(ap):
    """ap: epoch ごとの値。最後の epoch までの最良が、5 epoch 前までの最良から 0.005 以上伸びていなければ止める。"""
    return len(ap) > SPAN and max(ap) - max(ap[:-SPAN]) < GAIN


class Log:
    def __init__(self, run, a):
        self.f, self.hist, self.t, self.run, self.a = run / "history.json", [], time.time(), run, a

    def add(self, ap):
        self.hist.append({"epoch": len(self.hist) + 1, "val_bbox_AP": float(ap), "seconds": time.time() - self.t, "peak_alloc_bytes": int(torch.cuda.max_memory_allocated()), "time": time.strftime("%Y-%m-%d %H:%M:%S %z")})
        self.t = time.time()
        C.write_json(self.f, self.hist)
        s = [h["val_bbox_AP"] for h in self.hist]
        print(f"[det] epoch {len(s)} AP {s[-1]:.4f} best {max(s):.4f} stop={should_stop(s)} {self.hist[-1]['seconds']:.0f}s", flush=True)

    def stop(self):
        return should_stop([h["val_bbox_AP"] for h in self.hist]) or (self.a.smoke and len(self.hist) >= 1)


class Done(Exception):
    pass


def dfine_cfg(run, a):
    k = BATCH["dfine"] / 32
    flip = "RandomHorizontalFlipSwapLR" if a.cls == 4 else "RandomHorizontalFlip"
    return f"""__include__: ['{SRC}/D-FINE/configs/dfine/custom/dfine_hgnetv2_x_custom.yml']
num_classes: {a.cls}
output_dir: {run}/out
optimizer:
  type: AdamW
  params:
    - {{params: '^(?=.*backbone)(?!.*norm|bn).*$', lr: {0.0000025 * k}}}
    - {{params: '^(?=.*(?:encoder|decoder))(?=.*(?:norm|bn)).*$', weight_decay: 0.}}
  lr: {0.00025 * k}
  betas: [0.9, 0.999]
  weight_decay: 0.000125
ema:
  decay: {1 - (1 - 0.9999) * k}
  warmups: {int(1000 / k)}
lr_warmup_scheduler:
  warmup_duration: {int(500 / k)}
train_dataloader:
  total_batch_size: {BATCH["dfine"]}
  num_workers: 8
  dataset:
    img_folder: /
    ann_file: {train_json(a)}
    transforms:
      ops:
        - {{type: RandomPhotometricDistort, p: 0.5}}
        - {{type: RandomZoomOut, fill: 0}}
        - {{type: RandomIoUCrop, p: 0.8}}
        - {{type: SanitizeBoundingBoxes, min_size: 1}}
        - {{type: {flip}}}
        - {{type: Resize, size: [640, 640]}}
        - {{type: SanitizeBoundingBoxes, min_size: 1}}
        - {{type: ConvertPILImage, dtype: 'float32', scale: True}}
        - {{type: ConvertBoxes, fmt: 'cxcywh', normalize: True}}
val_dataloader:
  total_batch_size: 16
  num_workers: 4
  dataset:
    img_folder: /
    ann_file: {C.ANN}/det{a.cls}_val.json
"""


def train_json(a):
    """学習の注釈。--smoke N のときは、先頭から等間隔に N 枚だけの写し（試走用。成果に使わない）。"""
    src = C.ANN / f"det{a.cls}_train.json"
    if not a.smoke:
        return src
    d = C.load(src)
    im = d["images"][::max(1, len(d["images"]) // a.smoke)][:a.smoke]
    ids = {i["id"] for i in im}
    f = Path(a.run_dir) / "smoke_train.json"
    C.write_json(f, {**d, "images": im, "annotations": [x for x in d["annotations"] if x["image_id"] in ids]}, indent=None)
    return f


def train_dfine(run, a, log):
    root = SRC / "D-FINE"
    sys.path.insert(0, str(root))
    os.chdir(run)
    F.dfine_flip()
    import src.solver.det_solver as DS
    ev, tr = DS.evaluate, DS.train_one_epoch

    def evaluate(*x, **k):
        r = ev(*x, **k)
        log.add(r[0]["coco_eval_bbox"][0])
        return r

    def train_one_epoch(*x, **k):       # 次の epoch の始まり（前の epoch の checkpoint は書き終わっている）で判定する
        if log.hist and log.stop():
            raise Done
        return tr(*x, **k)

    DS.evaluate, DS.train_one_epoch = evaluate, train_one_epoch
    (run / "config.yml").write_text(dfine_cfg(run, a))
    sys.argv = [str(root / "train.py"), "-c", str(run / "config.yml"), "-t", str(W8 / "dfine_x_coco.pth"), "--use-amp", "--seed", str(C.SEED)]
    try:
        runpy.run_path(str(root / "train.py"), run_name="__main__")
    except Done:
        pass


def train_rfdetr(run, a, log):
    import rfdetr.datasets.coco as rc
    import rfdetr.training as RT
    from pytorch_lightning import Callback
    from rfdetr import RFDETRLarge

    if a.cls == 4:
        rc.RandomHorizontalFlip = F.rfdetr_flip()

    class Stop(Callback):
        def on_validation_end(self, trainer, pl_module):
            if trainer.sanity_checking:
                return
            m = trainer.callback_metrics
            log.add(m["val/ema_mAP_50_95"] if "val/ema_mAP_50_95" in m else m["val/mAP_50_95"])
            if log.stop():
                trainer.should_stop = True

    build = RT.build_trainer

    def build_trainer(*x, **k):
        t = build(*x, **k)
        t.callbacks.append(Stop())
        return t

    RT.build_trainer = build_trainer
    data = C.ANN / f"rfdetr{a.cls}"
    if a.smoke:
        f, data = train_json(a), run / "smoke_data"
        (data / "train").mkdir(parents=True)
        (data / "valid").mkdir()
        (data / "train/_annotations.coco.json").write_text(f.read_text())
        (data / "valid/_annotations.coco.json").write_text((C.ANN / f"rfdetr{a.cls}/valid/_annotations.coco.json").read_text())
    m = RFDETRLarge(pretrain_weights=str(W8 / "rf-detr-large-2026.pth"), num_classes=a.cls)
    m.train(dataset_dir=str(data), output_dir=str(run / "out"), epochs=EPOCHS["rfdetr"], batch_size=BATCH["rfdetr"], num_workers=8, seed=C.SEED, tensorboard=False, augmentation_backend="torchvision", device="cuda")


def best_ckpt(model, run):
    return run / "out" / {"dfine": "best_stg1.pth", "rfdetr": "checkpoint_best_total.pth"}[model]


def cmd_train(a):
    run = Path(a.run_dir)
    if run.exists():
        raise SystemExit(f"出力先が在る: {run}")
    run.mkdir(parents=True)
    for p, part in ((C.ANN / f"det{a.cls}_train.json", "train"), (C.ANN / f"det{a.cls}_val.json", "val")):
        C.videos_checked([C.stem(i["file_name"]) for i in C.load(p)["images"]], part, part)
    commit = __import__("subprocess").run(["git", "-C", str(C.PROJ), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    (run / "command.sh").write_text(" ".join([sys.executable, *sys.argv]) + "\n")
    (run / "git_commit.txt").write_text(commit + "\n")
    C.write_json(run / "config.json", {"task_id": C.TASK, "model": a.model, "classes": a.cls, "batch": BATCH[a.model], "max_epochs": EPOCHS[a.model], "stop_rule": f"続く {SPAN} epoch の伸びが {GAIN} より小さい", "seed": C.SEED, "git_commit": commit,
                                       "ann_sha256": {p: C.sha256(C.ANN / f"det{a.cls}_{p}.json") for p in ("train", "val")}, "weight": {"dfine": "dfine_x_coco.pth", "rfdetr": "rf-detr-large-2026.pth"}[a.model],
                                       "weight_sha256": C.sha256(W8 / {"dfine": "dfine_x_coco.pth", "rfdetr": "rf-detr-large-2026.pth"}[a.model]), "torch": torch.__version__, "host": os.uname().nodename, "smoke": a.smoke,
                                       "dfine_config": dfine_cfg(run, argparse.Namespace(**{**vars(a), "smoke": 0})) if a.model == "dfine" else None})
    t0, log = time.time(), Log(run, a)
    {"dfine": train_dfine, "rfdetr": train_rfdetr}[a.model](run, a, log)
    h = log.hist
    b = max(h, key=lambda r: r["val_bbox_AP"])
    ck = best_ckpt(a.model, run)
    C.write_json(run / "metrics.json", {"task_id": C.TASK, "model": a.model, "classes": a.cls, "best_epoch": b["epoch"], "best_val_bbox_AP_trainer": b["val_bbox_AP"], "last_epoch": h[-1]["epoch"], "last_val_bbox_AP_trainer": h[-1]["val_bbox_AP"],
                                        "stopped_by_rule": should_stop([r["val_bbox_AP"] for r in h]), "elapsed_seconds": time.time() - t0, "peak_alloc_bytes": max(r["peak_alloc_bytes"] for r in h), "best_ckpt": str(ck), "best_ckpt_sha256": C.sha256(ck)})
    print("DONE", (run / "metrics.json").read_text(), flush=True)


def build(model, run, n):
    """(module, 分類の head, 画像の経路 → (xyxy, class, score) の関数) を返す。どちらも公式の推論の前処理。"""
    ck = best_ckpt(model, run)
    if model == "rfdetr":
        from rfdetr import RFDETRLarge
        m = RFDETRLarge(pretrain_weights=str(ck), num_classes=n)
        net = m.model.model

        def predict(path):
            d = m.predict(path, threshold=0.0, include_source_image=False, antialias=True)
            return torch.from_numpy(d.xyxy), torch.from_numpy(d.class_id), torch.from_numpy(d.confidence)
        return net, net.class_embed, predict, ck
    import torchvision.transforms as T
    from PIL import Image
    sys.path.insert(0, str(SRC / "D-FINE"))
    F.dfine_flip()
    from src.core import YAMLConfig
    cfg = YAMLConfig(str(run / "config.yml"), num_classes=n)
    cfg.yaml_cfg["HGNetv2"]["pretrained"] = False
    mod = cfg.model
    mod.load_state_dict(torch.load(ck, map_location="cpu", weights_only=False)["ema"]["module"])
    mod = mod.deploy().cuda().eval()
    post = cfg.postprocessor.deploy()
    tf = T.Compose([T.Resize((640, 640)), T.ToTensor()])

    def predict(path):
        im = Image.open(path).convert("RGB")
        lab, box, sc = post(mod(tf(im)[None].cuda()), torch.tensor([[im.width, im.height]]).cuda())
        return box[0], lab[0], sc[0]
    return mod, mod.decoder.dec_score_head[mod.decoder.decoder.eval_idx], predict, ck


@torch.no_grad()
def cmd_infer(a):
    run = Path(a.run_dir)
    net, head, predict, ck = build(a.model, run, a.cls)
    cap = {}
    head.register_forward_hook(lambda m, x, y: cap.update(emb=x[0].detach()))
    # 得点は、モデルの最後の出力の logit から取る（D-FINE は分類の head の後に、枠の質による補正 LQE を足す）
    net.register_forward_hook(lambda m, x, y: cap.update(logit=(y["pred_logits"] if isinstance(y, dict) else y[1] if isinstance(y, tuple) else None).detach()))
    d = C.load(C.ANN / f"det{a.cls}_{a.part}.json")
    vids = C.videos_checked([C.stem(i["file_name"]) for i in d["images"]], a.part, a.part)
    preds, E, meta = [], [], []
    t0 = time.time()
    for im in d["images"][:a.limit or None]:
        box, lab, sc = (x.detach().float().cpu().numpy() for x in predict(im["file_name"]))
        ok = (lab >= 0) & (lab < a.cls)                      # RF-DETR の head は物体なしの枠を 1 つ余分に持つ
        box, lab, sc = box[ok], lab[ok].astype(int), sc[ok]
        if a.cls == 1:      # 予測と query を、得点で対応づける（1 クラスなので、得点は query ごとに 1 つ）
            lg = cap["logit"].float().reshape(-1, cap["logit"].shape[-1])[:, 0].sigmoid().cpu().numpy()
            em = cap["emb"].float().reshape(-1, cap["emb"].shape[-1]).cpu().numpy()
            q, s = np.argsort(-lg, kind="stable"), np.argsort(-sc, kind="stable")
            q = q[:len(s)]
            assert np.abs(lg[q] - sc[s]).max() < 1e-4, (np.abs(lg[q] - sc[s]).max(), len(lg), len(sc))
            box, lab, sc, em = box[s], lab[s], sc[s], em[q]
            keep = np.ones(len(sc), bool) if a.part == "val" else sc >= 0.05
            E.append(em[keep].astype(np.float16))
            meta.append((im["id"], box[keep], sc[keep]))
        for b, k, s_ in zip(box.tolist(), lab.tolist(), sc.tolist(), strict=True):
            preds.append({"image_id": im["id"], "category_id": int(k), "bbox": [b[0], b[1], b[2] - b[0], b[3] - b[1]], "score": s_})
    if a.part == "val":
        C.write_json(run / "pred_val.json", preds, indent=None)
    if a.cls == 1:
        np.savez(run / f"emb_{a.part}.npz", image_id=np.concatenate([np.full(len(s), i) for i, _, s in meta]), box=np.concatenate([b for _, b, _ in meta]).astype(np.float32), score=np.concatenate([s for *_, s in meta]).astype(np.float32), emb=np.concatenate(E))
    rec = {"task_id": C.TASK, "model": a.model, "classes": a.cls, "part": a.part, "videos": vids, "images": len(d["images"][:a.limit or None]), "predictions": len(preds), "seconds": time.time() - t0, "checkpoint": str(ck), "checkpoint_sha256": C.sha256(ck),
           "embedding_dim": int(E[0].shape[1]) if E else None, "embeddings": int(sum(map(len, E))), "parameters": sum(p.numel() for p in net.parameters())}
    C.write_json(run / f"infer_{a.part}.json", rec)
    print(rec, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["train", "infer"])
    ap.add_argument("model", choices=["dfine", "rfdetr"])
    ap.add_argument("--cls", type=int, choices=[1, 4], required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--part", choices=["val", "train"], default="val")
    ap.add_argument("--smoke", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    a.run_dir = str(Path(a.run_dir).resolve())
    {"train": cmd_train, "infer": cmd_infer}[a.cmd](a)


if __name__ == "__main__":
    main()
