"""把持塔 G3b・G3x と手の塔 H4x（T-2026-12-15-grasp-hand-towers-rebuild-tool15、SPEC §4・§6）。本体の .venv。

既存の道具（`scripts/grasppilot/ghg_tower.py`・`g_train.py`・`g_bench.py`・`g_signals.py`・`g5_train.py`）は変えずに、
その部品（`FlipSwap`・`to_inputs`・`collate`・`rle_gpu`・`resize_shape`・`patch_msda_bf16`・`stale_since_best`）を読んで使う派生。

構成（SPEC §4.1）:
    H4x  hand_seg の 4 クラス。--arch は §4.2 で採った backbone、--aug lsj（§4.3）
    G3b  §3.1 の 3 クラス。--arch r50、--aug none（今の ghg_tower の学習と同じ取り出し FlipSwap）
    G3x  §3.1 の 3 クラスと §3.2 の境界（4 クラス）。--arch は H4x と同じ、--aug lsj、--hand（§4.4 の 2 channel）

    candidates  Mask2Former の設定の候補（backbone の parameter の数、重みの種類、metafile の配布元、手元の在否）
    trial       試走（数十 update。GPU メモリの最大と 1 update の時間）
    train       学ぶ（--videos all|H1|H2）
    evalckpt    重み（または学習前）の val の評価
    infer       工程の経路のフレームに当て、上位 100 のインスタンス（ラベル・得点・外接矩形・面積の割合・元の解像度の二値マスクの RLE）を保存。
                --hand-out で手の channel（§4.4。H4x の自分の左手・右手）も保存する
    flipdata    反転の取り出しの対照（ラベル・手の channel の入れ替えと、入れ替えない写し）
    flipmodel   学習後の反転の整合（val の数十フレーム）
    zeroinit    手の入力の零初期化の検査（§4.4、完了判定 g）

W&B は offline（WANDB_DIR は `$O/wandb`）。
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

PROJ = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(PROJ / "scripts"))
sys.path.insert(0, str(PROJ / "src"))
from grasppilot import g_train as T  # noqa: E402
from grasppilot import ghg_tower as GT  # noqa: E402
from stage2pilot import common as C  # noqa: E402

TASK = "T-2026-12-15-grasp-hand-towers-rebuild-tool15"
S = Path("/home/ubuntu/slocal2/stage2pilot_store")
O = S / "grasp_hand_towers_tool15"  # noqa: E741
HALVES = T.HALVES
TOPK = 100
HAND_HW = (540, 960)          # 手の channel を保存する解像度（元の 1/2）。値は uint8（×255 で丸める）
LSJ = {"scale": (1024, 1024), "ratio_range": (0.1, 2.0), "crop_size": (1024, 1024), "crop_type": "absolute",
       "allow_negative_crop": True, "flip_prob": 0.5}       # mask2former_r50_8xb2-lsj-50e_coco.py の train_pipeline から写した値

ARCHS = {
    "r50": {"cfg": "mask2former_r50_8xb2-lsj-50e_coco.py", "kind": "instance",
            "weight": S / "grasp_hand_graph/inputs/coco/mask2former_r50_8xb2-lsj-50e_coco_20220506_191028-41b088b6.pth",
            "sha256": "41b088b62838c986004f94bab2870395b669ec6bd11b6590369b838b0de06879"},
    "swinl": {"cfg": "mask2former_swin-l-p4-w12-384-in21k_16xb1-lsj-100e_coco-panoptic.py", "kind": "panoptic",
              "weight": O / "inputs/swinl/mask2former_swin-l-p4-w12-384-in21k_16xb1-lsj-100e_coco-panoptic_20220407_104949-82f8d28d.pth",
              "sha256": "82f8d28d3d096dec27d0a476c30a849c95d2832b0092c72f83f34523ab5e1c0d"},
}
TOWERS = {
    "H4": {"n": 4, "swap0": [1, 0, 3, 2], "main": [1, 2, 3, 4], "aux": [], "ann": "H4"},
    "G3": {"n": 3, "swap0": [1, 0, 2], "main": [1, 2, 3], "aux": [], "ann": "G3f"},
    "G3B": {"n": 4, "swap0": [1, 0, 2, 3], "main": [1, 2, 3], "aux": [4], "ann": "G3fb"},
}


def tower_of(name):
    t = dict(TOWERS[name])
    t["swap0"] = np.asarray(t["swap0"], np.int64)
    return t


def mmcfg_dir():
    import mmdet
    return Path(mmdet.__file__).parent / ".mim/configs/mask2former"


# ---------------------------------------------------------------- model
def build_cfg(arch, n, in_ch=3):
    """設定ファイルを読み、instance のクラス数 n に直す（g_bench.mmdet_model と同じ上書き ＋ panoptic の設定では stuff を 0、
    panoptic の出力を切る）。LSJ の 1024 への詰め物（batch_augments）は外し、32 の倍数へ詰める（今の道具と同じ）。"""
    from mmengine.config import Config
    cfg = Config.fromfile(str(mmcfg_dir() / ARCHS[arch]["cfg"]))
    m = cfg.model
    m.panoptic_head.num_things_classes = n
    m.panoptic_head.num_stuff_classes = 0
    m.panoptic_head.loss_cls.class_weight = [1.0] * n + [0.1]
    m.panoptic_fusion_head.num_things_classes = n
    m.panoptic_fusion_head.num_stuff_classes = 0
    m.test_cfg.panoptic_on = False
    m.test_cfg.semantic_on = False
    m.test_cfg.instance_on = True
    cfg.num_things_classes = n
    cfg.num_stuff_classes = 0
    m.data_preprocessor.batch_augments = None
    m.data_preprocessor.pad_seg = False
    if in_ch != 3:
        m.backbone.in_channels = in_ch
    if "init_cfg" in m.backbone:
        m.backbone.init_cfg = None
    return cfg


def build_model(arch, n, in_ch=3, load=True):
    """構造 → COCO の重みの形の合う部分（g5_train.build_model と同じ順）。in_ch > 3 なら最初の層の重みを広げ、広げた部分を零にする。"""
    from mmdet.apis import init_detector
    cfg = build_cfg(arch, n, in_ch)
    # panoptic の設定の test の dataset（CocoPanopticDataset）は panopticapi を要するので、色の表（palette）を引かない。
    # palette は表示用で、構造と乱数の消費には関わらない。instance の設定は今の道具（g_bench.mmdet_model）と同じ呼び方
    model = init_detector(cfg, None, device="cuda", palette="random" if ARCHS[arch]["kind"] == "panoptic" else "none")
    if not load:
        return model, cfg, {}
    w = ARCHS[arch]["weight"]
    d = C.sha256(w)
    if d != ARCHS[arch]["sha256"]:
        raise RuntimeError(f"重みの要約値が違う: {w} {d}")
    st = torch.load(w, map_location="cpu")["state_dict"]
    own = model.state_dict()
    keep, expanded = {}, []
    for k, v in st.items():
        if k not in own:
            continue
        if own[k].shape == v.shape:
            keep[k] = v
        elif (in_ch != 3 and v.ndim == 4 and v.shape[1] == 3 and own[k].shape[1] == in_ch
              and own[k].shape[0] == v.shape[0] and own[k].shape[2:] == v.shape[2:]):
            nv = torch.zeros(own[k].shape, dtype=v.dtype)
            nv[:, :3] = v
            keep[k] = nv
            expanded.append(k)
    skipped = sorted(k for k in st if k in own and k not in keep)
    absent = sorted(k for k in st if k not in own)
    missing, _ = model.load_state_dict(keep, strict=False)
    rep = {"arch": arch, "config": ARCHS[arch]["cfg"], "weight_kind": ARCHS[arch]["kind"], "checkpoint": str(w), "sha256": d,
           "n_checkpoint": len(st), "loaded": len(keep), "expanded_in_channels": expanded, "skipped_shape": skipped,
           "absent_in_model": absent, "n_absent_in_model": len(absent), "model_params_not_loaded": sorted(missing),
           "in_channels": in_ch}
    return model, cfg, rep


def load_trained(ckpt, arch, n, in_ch):
    if ckpt == "coco":
        torch.manual_seed(42)
        np.random.seed(42)
        model, _, rep = build_model(arch, n, in_ch)
        model.eval()
        return model, {"ckpt": "coco", "load": rep}
    model, _, _ = build_model(arch, n, in_ch, load=False)
    state = torch.load(ckpt, map_location="cpu")
    if state.get("num_classes") != n or state.get("arch", "r50") != arch or state.get("in_ch", 3) != in_ch:
        raise RuntimeError(f"塔の重みの形が違う: {ckpt} {state.get('num_classes')} {state.get('arch')} {state.get('in_ch')}")
    model.load_state_dict(state["state_dict"])
    model.eval()
    return model, {"ckpt": str(ckpt), "ckpt_sha256": C.sha256(ckpt), "epoch": state.get("epoch"), "task_id": state.get("task_id"),
                   "tower": state.get("tower"), "videos": state.get("videos")}


def to_inputs(model, batch, training):
    """g_train.to_inputs（画像の 3 channel を正規化して詰める）の後に、手の 2 channel を同じ左上の位置へ 0 詰めで足す。"""
    inputs, samples = T.to_inputs(model, [b[:3] for b in batch], training)
    if batch[0][3] is None:
        return inputs, samples
    n, _, hp, wp = inputs.shape
    hand = inputs.new_zeros((n, 2, hp, wp))
    for i, b in enumerate(batch):
        h = torch.from_numpy(np.ascontiguousarray(b[3])).to(inputs.device, inputs.dtype)
        hand[i, :, :h.shape[1], :h.shape[2]] = h
    return torch.cat([inputs, hand], 1), samples


# ---------------------------------------------------------------- hand channels（§4.4）
class HandStore:
    """手の channel の保存（uint8 の (N, 2, 540, 960) の memmap と、フレーム名の目録）を複数まとめて名前で引く。"""

    def __init__(self, prefixes):
        self.prefixes = [str(p) for p in prefixes]
        self.where = {}
        self.maps = []
        for j, p in enumerate(self.prefixes):
            idx = json.loads(Path(p + "_hand_index.json").read_text())
            self.maps.append(None)
            for i, f in enumerate(idx["frames"]):
                if f in self.where:
                    raise RuntimeError(f"手の channel のフレームが重なる: {f}")
                self.where[f] = (j, i)
        self.shapes = [json.loads(Path(p + "_hand_index.json").read_text())["shape"] for p in self.prefixes]

    def get(self, stem):
        j, i = self.where[stem]
        if self.maps[j] is None:
            self.maps[j] = np.memmap(self.prefixes[j] + "_hand.u8", dtype=np.uint8, mode="r", shape=tuple(self.shapes[j]))
        return self.maps[j][i].astype(np.float32) / 255.0                 # (2, 540, 960)


def resize_hand(h, nh, nw):
    import cv2
    return cv2.resize(np.ascontiguousarray(h.transpose(1, 2, 0)), (nw, nh), interpolation=cv2.INTER_LINEAR).transpose(2, 0, 1)


# ---------------------------------------------------------------- dataset
class AugDS(torch.utils.data.Dataset):
    """画像・インスタンス・手の channel の取り出し。

    aug="none": 学習は ghg_tower.FlipSwap と同じ（短辺 800・長辺 1333 へ縮め、確率 0.5 の左右反転でラベルを入れ替える）。
    aug="lsj":  §4.3。PhotoMetricDistortion（既定の値。画像の 3 channel だけ）→ 左右反転（0.5、ラベルと手の 2 channel を入れ替える）
                → RandomResize（scale 1024×1024、ratio 0.1〜2.0、比を保つ）→ RandomCrop（1024×1024、absolute、負の切り取りを許す）
                → 空になったマスクを除く。マスクは最近傍、画像と手の channel は双線形で縮める。
    評価（train=False）は今と同じ大きさ（短辺 800・長辺 1333）。手の channel は同じ大きさへ双線形で縮める。
    """

    def __init__(self, coco, train, swap0, aug="none", hand=None, swap=True, hand_swap=True, force_flip=None, force_ratio=None,
                 photometric=True):
        self.images = coco["images"]
        self.by = collections.defaultdict(list)
        for a in coco["annotations"]:
            self.by[a["image_id"]].append(a)
        self.train, self.swap0, self.aug, self.hand = train, swap0, aug, hand
        self.swap, self.hand_swap, self.force_flip, self.force_ratio, self.photometric = swap, hand_swap, force_flip, force_ratio, photometric
        self.flipswap = GT.FlipSwap(coco, train, swap0, swap=swap, force_flip=force_flip)
        self._pmd = None

    def __len__(self):
        return len(self.images)

    def hand_of(self, stem):
        return None if self.hand is None else self.hand.get(stem)

    def __getitem__(self, i):
        im = self.images[i]
        if not self.train or self.aug == "none":
            self.flipswap.force_flip = self.force_flip
            arr, meta, tgt = self.flipswap[i]
            h = self.hand_of(im["stem"])
            if h is not None:
                if meta.get("flipped"):
                    h = h[:, :, ::-1]
                    if self.hand_swap:
                        h = h[::-1]
                nh, nw = meta["size"]
                h = resize_hand(h, nh, nw)
            return arr, meta, tgt, h
        return self.lsj(i)

    def lsj(self, i):
        import cv2
        from grasppilot.grasp_signals import decode
        from mmdet.datasets.transforms import PhotoMetricDistortion
        im = self.images[i]
        H, W = im["height"], im["width"]
        rng = np.random.default_rng(int(torch.randint(0, 2**31 - 1, (1,)).item()))
        arr = np.asarray(Image.open(PROJ / im["file_name"]).convert("RGB"))
        if self.photometric:
            if self._pmd is None:
                self._pmd = PhotoMetricDistortion()
            bgr = np.ascontiguousarray(arr[:, :, ::-1]).astype(np.float32)          # mmcv の色の変換は BGR を前提にする
            arr = self._pmd.transform({"img": bgr})["img"][:, :, ::-1]
        else:
            arr = arr.astype(np.float32)
        masks, labels = [], []
        for x in self.by.get(im["id"], []):
            masks.append(decode(x["segmentation"], H, W).astype(np.uint8))
            labels.append(x["category_id"] - 1)
        labels = np.array(labels, np.int64)
        hand = self.hand_of(im["stem"])
        flip = bool(torch.rand(1).item() < LSJ["flip_prob"]) if self.force_flip is None else bool(self.force_flip)
        if flip:
            arr = arr[:, ::-1]
            masks = [m[:, ::-1] for m in masks]
            if self.swap and len(labels):
                labels = self.swap0[labels]
            if hand is not None:
                hand = hand[:, :, ::-1]
                if self.hand_swap:
                    hand = hand[::-1]
        ratio = (rng.random() * (LSJ["ratio_range"][1] - LSJ["ratio_range"][0]) + LSJ["ratio_range"][0]
                 if self.force_ratio is None else float(self.force_ratio))
        sw, sh = int(LSJ["scale"][0] * ratio), int(LSJ["scale"][1] * ratio)
        sf = min(max(sw, sh) / max(H, W), min(sw, sh) / min(H, W))              # mmcv.rescale_size と同じ
        nw, nh = int(W * sf + 0.5), int(H * sf + 0.5)
        arr = cv2.resize(np.ascontiguousarray(arr), (nw, nh), interpolation=cv2.INTER_LINEAR)
        masks = [cv2.resize(np.ascontiguousarray(m), (nw, nh), interpolation=cv2.INTER_NEAREST) for m in masks]
        if hand is not None:
            hand = resize_hand(hand, nh, nw)
        ch, cw = min(LSJ["crop_size"][0], nh), min(LSJ["crop_size"][1], nw)
        oy = int(rng.integers(0, nh - ch + 1))
        ox = int(rng.integers(0, nw - cw + 1))
        arr = arr[oy:oy + ch, ox:ox + cw]
        masks = [m[oy:oy + ch, ox:ox + cw] for m in masks]
        if hand is not None:
            hand = np.ascontiguousarray(hand[:, oy:oy + ch, ox:ox + cw])
        keep = [j for j, m in enumerate(masks) if m.any()]                     # FilterAnnotations(by_mask) と今の道具の扱い
        masks = np.stack([masks[j] for j in keep]) if keep else np.zeros((0, ch, cw), np.uint8)
        labels = labels[keep] if len(labels) else labels
        meta = {"image_id": im["id"], "stem": im["stem"], "ori": (H, W), "size": (ch, cw), "scale": sf, "flipped": flip,
                "ratio": ratio, "crop": (oy, ox)}
        return np.ascontiguousarray(arr), meta, (np.ascontiguousarray(masks), labels), hand


def frame_images(part, stems):
    return GT.frame_images(part, stems)


# ---------------------------------------------------------------- 後処理と評価
def postprocess(cls_logits, mask_logits_ori, keep):
    """mmdet の MaskFormerFusionHead.instance_postprocess と同じ上位 100（クラスの列を keep に絞ってから選ぶ）。
    返す: ラベル（keep の中の番号ではなく元のクラス番号 0 始まり）、得点（分類 × マスクの得点）、元の解像度のマスクの logit。"""
    scores = F.softmax(cls_logits, -1)[:, :-1][:, keep]
    nk = len(keep)
    top, idx = scores.flatten().topk(min(TOPK, scores.numel()), sorted=False)
    labels = torch.as_tensor(keep, device=idx.device)[idx % nk]
    q = idx // nk
    return labels, top, q


def frame_instances(model, inputs, samples, ori, keep):
    """1 batch の各フレームについて (labels, scores, mask の logit（元の解像度）)。"""
    feats = model.extract_feat(inputs)
    cls, masks = model.panoptic_head.predict(feats, samples)
    out = []
    for i, s in enumerate(samples):
        h, w = s.metainfo["img_shape"]
        labels, top, q = postprocess(cls[i], None, keep)
        mlog = F.interpolate(masks[i][q][:, None, :h, :w], size=ori, mode="bilinear", align_corners=False)[:, 0]
        binary = (mlog > 0).float()
        mscore = (mlog.sigmoid() * binary).flatten(1).sum(1) / (binary.flatten(1).sum(1) + 1e-6)
        out.append((labels, top * mscore, mlog))
    return out


@torch.no_grad()
def evaluate(model, loader, gt_path, tower, limit=None, hand_zero=False, keep_results=False):
    """ghg_tower.evaluate と同じ測り方（元の解像度の RLE、pycocotools の segm、上位 100）。
    主指標は tower["main"] のクラスの mask mAP（その列だけから上位 100 を選ぶ）。aux（境界）は別に上位 100 を選び AP を出す。"""
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import (
        COCOeval as CocoEvaluator,  # 別名（semgrep の誤検知を避ける）
    )
    model.eval()
    sets = {"main": [c - 1 for c in tower["main"]]}
    if tower["aux"]:
        sets["aux"] = [c - 1 for c in tower["aux"]]
    res = {k: [] for k in sets}
    ids, n_pred = [], 0
    t0 = time.monotonic()
    for k, batch in enumerate(loader):
        if limit is not None and k >= limit:
            break
        if hand_zero:
            batch = [(a, m, t, None if h is None else np.zeros_like(h)) for a, m, t, h in batch]
        inputs, samples = to_inputs(model, batch, training=False)
        feats = model.extract_feat(inputs)
        cls, masks = model.panoptic_head.predict(feats, samples)
        for i, (s, (_, meta, _, _)) in enumerate(zip(samples, batch)):
            ids.append(meta["image_id"])
            h, w = s.metainfo["img_shape"]
            for name, keep in sets.items():
                labels, top, q = postprocess(cls[i], None, keep)
                mlog = F.interpolate(masks[i][q][:, None, :h, :w], size=meta["ori"], mode="bilinear", align_corners=False)[:, 0]
                binary = mlog > 0
                bf = binary.float()
                mscore = (mlog.sigmoid() * bf).flatten(1).sum(1) / (bf.flatten(1).sum(1) + 1e-6)
                sc = (top * mscore).cpu().numpy()
                lb = labels.cpu().numpy()
                for rle, s_, c in zip(T.rle_gpu(binary), sc, lb):
                    rle["counts"] = rle["counts"].decode()
                    res[name].append({"image_id": meta["image_id"], "category_id": int(c) + 1, "segmentation": rle, "score": float(s_)})
                n_pred += len(lb)
    infer_s = time.monotonic() - t0
    gt = COCO(str(gt_path))
    out = {"n_images": len(ids), "n_pred": n_pred, "infer_seconds": infer_s}
    per = {}
    for name, keep in sets.items():
        cats = [c + 1 for c in keep]
        if not res[name]:
            out[f"{name}_mAP"] = 0.0
            continue
        ev = CocoEvaluator(gt, gt.loadRes(res[name]), "segm")
        ev.params.imgIds = ids
        ev.params.catIds = cats
        ev.evaluate()
        ev.accumulate()
        ev.summarize()
        prec = ev.eval["precision"]
        for kk, cid in enumerate(ev.params.catIds):
            p = prec[:, :, kk, 0, -1]
            per[gt.cats[cid]["name"]] = float(np.mean(p[p > -1])) if (p > -1).any() else None
        out[f"{name}_mAP"] = float(ev.stats[0])
        out[f"{name}_mAP50"] = float(ev.stats[1])
    out["segm_mAP"] = out["main_mAP"]
    out["per_class_ap"] = per
    out["eval_seconds"] = time.monotonic() - t0 - infer_s
    if keep_results:
        out["_results"] = res
        out["_img_ids"] = ids
    return out


# ---------------------------------------------------------------- data loading
def load_ann(ann_dir, tower):
    ann = Path(ann_dir)
    key = tower["ann"]
    return ann / f"{key}_train.json", ann / f"{key}_val.json"


def subset(coco, videos):
    if videos == "all":
        return coco
    keep = set(HALVES[videos])
    images = [im for im in coco["images"] if im["video"] in keep]
    ids = {im["id"] for im in images}
    return {**coco, "images": images, "annotations": [x for x in coco["annotations"] if x["image_id"] in ids]}


def hand_store(arg):
    return None if not arg else HandStore(arg.split(","))


# ---------------------------------------------------------------- train
def cmd_train(a):
    from grasppilot.g5_train import patch_msda_bf16
    from mmengine.optim import build_optim_wrapper

    from egosurgery.utils import tracking
    tower = tower_of(a.tower)
    os.environ["WANDB_MODE"] = "offline"
    os.environ["WANDB_DIR"] = str(O / "wandb")
    Path(os.environ["WANDB_DIR"]).mkdir(parents=True, exist_ok=True)
    run, ckpt = Path(a.run_dir), Path(a.ckpt_dir)
    if not run.name.startswith("ght15_") and not a.smoke:
        raise SystemExit("run の置き場は experiments/phase1/ght15_ で始まる名前にする（SPEC §2）")
    if a.batch % a.micro:
        raise SystemExit("batch は micro の倍数にする")
    accum = a.batch // a.micro
    torch.manual_seed(a.seed)
    np.random.seed(a.seed)
    tr_path, va_path = load_ann(a.ann_dir, tower)
    tr = subset(json.loads(tr_path.read_text()), a.videos)
    va = json.loads(va_path.read_text())
    train_videos = C.assert_no_test([im["stem"] for im in tr["images"]], f"{a.tower} train")
    val_videos = C.assert_no_test([im["stem"] for im in va["images"]], f"{a.tower} val")
    if {c["id"] for c in tr["categories"]} != set(range(1, tower["n"] + 1)):
        raise RuntimeError(f"注釈のクラスが {tower['n']} クラスでない: {tr['categories']}")
    in_ch = 5 if a.hand_train else 3
    htr, hva = hand_store(a.hand_train), hand_store(a.hand_val)
    if in_ch == 5:
        miss = [im["stem"] for im in tr["images"] if im["stem"] not in htr.where] + \
               [im["stem"] for im in va["images"] if im["stem"] not in hva.where]
        if miss:
            raise RuntimeError(f"手の channel が無いフレーム {len(miss)} 件（{miss[:3]}）")
    (run / "logs").mkdir(parents=True, exist_ok=True)
    ckpt.mkdir(parents=True, exist_ok=True)
    model, cfg, load_report = build_model(a.arch, tower["n"], in_ch)
    cfg.optim_wrapper.accumulative_counts = accum
    if a.amp == "bf16":
        cfg.optim_wrapper.type = "AmpOptimWrapper"
        cfg.optim_wrapper.loss_scale = "dynamic"
        cfg.optim_wrapper.dtype = "bfloat16"
        patch_msda_bf16()
    optim = build_optim_wrapper(model, cfg.optim_wrapper)
    g = torch.Generator()
    g.manual_seed(a.seed)
    train_ds = AugDS(tr, True, tower["swap0"], aug=a.aug, hand=htr)
    train_loader = torch.utils.data.DataLoader(train_ds, batch_size=a.micro, shuffle=True, num_workers=a.workers, collate_fn=T.collate,
                                               generator=g, persistent_workers=True, pin_memory=False, drop_last=True)  # nosemgrep
    val_loader = torch.utils.data.DataLoader(AugDS(va, False, tower["swap0"], hand=hva), batch_size=2, shuffle=False,
                                             num_workers=a.workers, collate_fn=T.collate, pin_memory=False)  # nosemgrep
    steps_per_epoch = (len(tr["images"]) // a.batch) * accum      # 1 epoch = batch 8 の drop_last と同じ枚数
    name = run.name
    config = {"task_id": TASK, "run": name, "tower": a.tower, "videos": a.videos, "train_videos": train_videos, "val_videos": val_videos,
              "train_frames": len(tr["images"]), "train_instances": len(tr["annotations"]),
              "train_frames_without_instance": len(tr["images"]) - len({x["image_id"] for x in tr["annotations"]}),
              "train_instances_per_class": dict(collections.Counter(str(x["category_id"]) for x in tr["annotations"])),
              "val_frames": len(va["images"]), "classes": tower["n"],
              "class_names": [c["name"] for c in sorted(tr["categories"], key=lambda c: c["id"])],
              "main_classes": tower["main"], "aux_classes": tower["aux"],
              "ann_sha256": {"train": T.sha(tr_path), "val": T.sha(va_path)},
              "arch": a.arch, "model_config": ARCHS[a.arch]["cfg"], "init": load_report, "in_channels": in_ch,
              "hand_train": a.hand_train, "hand_val": a.hand_val, "hand_hw": list(HAND_HW),
              "aug": a.aug, "lsj": LSJ if a.aug == "lsj" else None,
              "photometric": "mmdet PhotoMetricDistortion 既定（brightness_delta 32、contrast 0.5〜1.5、saturation 0.5〜1.5、hue_delta 18）"
                             if a.aug == "lsj" else None,
              "input_eval": f"短辺 {T.SHORT}・長辺 {T.LONG} まで（双線形）、32 の倍数へ詰める、batch_augments なし",
              "flip_label_swap": {str(i + 1): int(j) + 1 for i, j in enumerate(tower["swap0"])},
              "batch": a.batch, "micro_batch": a.micro, "accumulative_counts": accum, "steps_per_epoch_micro": steps_per_epoch,
              "val_batch": 2, "optim_wrapper": json.loads(json.dumps(cfg.optim_wrapper.to_dict(), default=str)),
              "amp": a.amp, "msda_fp32_for_bf16": a.amp == "bf16", "eval_precision": "fp32", "max_epochs": a.max_epochs,
              "patience": a.patience, "lr_decay": None,
              "selection": "val の主クラスの mask mAP（pycocotools segm、元の解像度、主クラスの列から選ぶ上位 100）。改善 = 最良を厳密に上回る",
              "stop_rule": f"最良が {a.patience} epoch 更新されなければ打ち切り、上限 {a.max_epochs}、学習率は下げない",
              "seed": a.seed, "smoke": a.smoke, "wandb_mode": os.environ["WANDB_MODE"], "git_commit": T.git("rev-parse", "HEAD"),
              "code_sha256": {p: T.sha(PROJ / p) for p in ("experiments/analysis/grasp_hand_towers_tool15/tools/ght15_tower.py",
                                                         "scripts/grasppilot/ghg_tower.py", "scripts/grasppilot/g_train.py",
                                                         "scripts/grasppilot/g_bench.py", "scripts/grasppilot/g5_train.py")},
              "host": os.uname().nodename, "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES")}
    C.write_json(run / "config.json", config)
    (run / "command.sh").write_text("#!/usr/bin/env bash\n" + " ".join(map(str, [sys.executable] + sys.argv)) + "\n")
    (run / "git_commit.txt").write_text(config["git_commit"] + "\n")
    (run / "start.txt").write_text(time.strftime("%Y-%m-%d %H:%M:%S %Z") + "\n")
    tracking.init(name, config=config, group=f"ght15_{a.tower}")
    print(json.dumps({k: config[k] for k in ("tower", "arch", "in_channels", "aug", "train_videos", "train_frames", "val_frames",
                                             "train_frames_without_instance", "micro_batch", "accumulative_counts")}),
          "init", load_report["loaded"], "/", load_report["n_checkpoint"], "skipped", len(load_report["skipped_shape"]), flush=True)
    limit = a.smoke_val if a.smoke else None
    history = []
    pre = evaluate(model, val_loader, va_path, tower, limit=limit)
    history.append({"epoch": 0, "lr": max(gr["lr"] for gr in optim.optimizer.param_groups), **pre})
    C.write_json(run / "logs/history.json", history)
    print(f"[{a.tower}] epoch=0 (学習前) segm_mAP={pre['segm_mAP']:.4f}", flush=True)
    tracking.log({"val/segm_mAP": pre["segm_mAP"]}, step=0)
    best, best_epoch, stopped_at = -1.0, None, None
    torch.cuda.reset_peak_memory_stats()
    started = time.monotonic()
    epoch = 0
    state_meta = {"task_id": TASK, "num_classes": tower["n"], "tower": a.tower, "videos": a.videos, "arch": a.arch, "in_ch": in_ch}
    for epoch in range(1, a.max_epochs + 1):
        model.train()
        t0, tot, n = time.monotonic(), 0.0, 0
        for step, batch in enumerate(train_loader, start=1):
            if step > steps_per_epoch:
                break
            inputs, samples = to_inputs(model, batch, training=True)
            with optim.optim_context(model):
                losses = model.loss(inputs, samples)
            loss, _ = model.parse_losses(losses)
            if not torch.isfinite(loss):
                raise RuntimeError(f"非数の損失 epoch {epoch} step {step}")
            optim.update_params(loss)
            tot += float(loss)
            n += 1
            if step % (200 * accum) == 0 or step == 1:
                print(f"[{a.tower}] ep{epoch} {step}/{steps_per_epoch} loss={tot / n:.4f} {(time.monotonic() - t0) / step * accum:.3f}s/update "
                      f"peak={torch.cuda.max_memory_allocated() / 2**30:.1f}GiB", flush=True)
            if a.smoke and step >= a.smoke_steps * accum:
                break
        train_s = time.monotonic() - t0
        val = evaluate(model, val_loader, va_path, tower, limit=limit)
        lr = max(gr["lr"] for gr in optim.optimizer.param_groups)
        improved = val["segm_mAP"] > best
        if improved:
            best, best_epoch = val["segm_mAP"], epoch
            torch.save({"state_dict": model.state_dict(), "epoch": epoch, **state_meta}, ckpt / "best.pth")
        rec = {"epoch": epoch, "lr": lr, "lr_backbone": min(gr["lr"] for gr in optim.optimizer.param_groups),
               "train_loss": tot / max(n, 1), "train_micro_steps": n, "train_seconds": train_s, "improved": improved,
               "peak_alloc_bytes": int(torch.cuda.max_memory_allocated()), **val}
        history.append(rec)
        _, _, stale = GT.stale_since_best(history)
        rec["stale"] = stale
        C.write_json(run / "logs/history.json", history)
        tracking.log({"train/loss": rec["train_loss"], "val/segm_mAP": val["segm_mAP"], "lr": lr}, step=epoch)
        print(f"[{a.tower}] epoch={epoch} lr={lr:g} loss={rec['train_loss']:.4f} segm_mAP={val['segm_mAP']:.4f} "
              f"aux={val.get('aux_mAP')} stale={stale} train {train_s:.0f}s eval {val['infer_seconds'] + val['eval_seconds']:.0f}s", flush=True)
        if stale >= a.patience:
            stopped_at = epoch
            break
        if a.smoke and epoch >= 1:
            break
    torch.save({"state_dict": model.state_dict(), "epoch": epoch, **state_meta}, ckpt / "last.pth")
    best_rec = next(h for h in history if h["epoch"] == best_epoch)
    metrics = {"task_id": TASK, "run": name, "tower": a.tower, "videos": a.videos, "arch": a.arch, "in_channels": in_ch, "aug": a.aug,
               "best_epoch": best_epoch, "best_segm_mAP": best, "best_aux_mAP": best_rec.get("aux_mAP"),
               "pre_segm_mAP": pre["segm_mAP"], "pre_aux_mAP": pre.get("aux_mAP"), "epochs_completed": epoch,
               "early_stopped_epoch": stopped_at, "reached_epoch_cap": stopped_at is None and epoch == a.max_epochs,
               "elapsed_seconds": time.monotonic() - started, "peak_alloc_bytes": int(torch.cuda.max_memory_allocated()),
               "coco_weights_loaded": load_report["loaded"], "coco_weights_total": load_report["n_checkpoint"],
               "best_ckpt": str(ckpt / "best.pth"), "best_ckpt_sha256": T.sha(ckpt / "best.pth"),
               "last_ckpt_sha256": T.sha(ckpt / "last.pth"), "best_per_class_ap": best_rec["per_class_ap"]}
    C.write_json(run / "metrics.json", metrics)
    C.write_json(run / "per_class_ap.json", best_rec["per_class_ap"])
    (run / "notes.md").write_text(
        f"# {name}（{TASK}）\n\n塔 {a.tower}（Mask2Former {a.arch}、{tower['n']} クラス、入力 {in_ch} channel、augmentation {a.aug}）、"
        f"学ぶ動画 {train_videos}、val {val_videos}。\n最良 epoch {best_epoch}: 主クラスの segm mAP {best:.4f}"
        f"（境界 {best_rec.get('aux_mAP')}）。学習前 {pre['segm_mAP']:.4f}。\n回した epoch {epoch}、打ち切り {stopped_at}。test は通していない。\n")
    (run / "end.txt").write_text(time.strftime("%Y-%m-%d %H:%M:%S %Z") + "\n")
    (run / "exit_code.txt").write_text("0\n")
    tracking.finish()
    print(f"[{a.tower}] DONE", json.dumps({k: v for k, v in metrics.items() if k != "best_per_class_ap"}, ensure_ascii=False), flush=True)


# ---------------------------------------------------------------- trial（Task A）
def cmd_trial(a):
    from grasppilot.g5_train import patch_msda_bf16
    from mmengine.optim import build_optim_wrapper
    tower = tower_of(a.tower)
    accum = a.batch // a.micro
    torch.manual_seed(42)
    tr = json.loads(Path(a.train_json).read_text())
    if a.n_classes:
        tower = {**tower, "n": a.n_classes}
    in_ch = a.in_ch
    hand = None
    if in_ch == 5:
        class Zero:
            def get(self, stem):
                return np.zeros((2,) + HAND_HW, np.float32)
        hand = Zero()
    res = {"task_id": TASK, "arch": a.arch, "tower": a.tower, "n_classes": tower["n"], "in_ch": in_ch, "aug": a.aug,
           "force_ratio": a.force_ratio, "batch": a.batch, "micro": a.micro, "accum": accum, "updates": a.updates,
           "pid": os.getpid(), "host": os.uname().nodename, "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES")}
    try:
        model, cfg, rep = build_model(a.arch, tower["n"], in_ch)
        res["load"] = {k: (v if not isinstance(v, list) or len(v) < 40 else {"n": len(v), "head": v[:40]}) for k, v in rep.items()}
        cfg.optim_wrapper.accumulative_counts = accum
        cfg.optim_wrapper.type = "AmpOptimWrapper"
        cfg.optim_wrapper.loss_scale = "dynamic"
        cfg.optim_wrapper.dtype = "bfloat16"
        patch_msda_bf16()
        optim = build_optim_wrapper(model, cfg.optim_wrapper)
        res["optim_wrapper"] = json.loads(json.dumps(cfg.optim_wrapper.to_dict(), default=str))
        ds = AugDS(tr, True, tower["swap0"], aug=a.aug, hand=hand, force_ratio=a.force_ratio)
        g = torch.Generator()
        g.manual_seed(42)
        loader = torch.utils.data.DataLoader(ds, batch_size=a.micro, shuffle=True, num_workers=a.workers, collate_fn=T.collate,
                                             generator=g, drop_last=True)  # nosemgrep
        model.train()
        torch.cuda.reset_peak_memory_stats()
        times, step = [], 0
        t_last = time.monotonic()
        it = iter(loader)
        for u in range(a.updates + a.warmup):
            for _ in range(accum):
                batch = next(it)
                inputs, samples = to_inputs(model, batch, training=True)
                with optim.optim_context(model):
                    losses = model.loss(inputs, samples)
                loss, _ = model.parse_losses(losses)
                optim.update_params(loss)
                step += 1
            torch.cuda.synchronize()
            now = time.monotonic()
            if u >= a.warmup:
                times.append(now - t_last)
            t_last = now
            if u % 10 == 0:
                print(f"[trial] {a.arch} update {u} loss {float(loss):.3f} {now - t_last:.2f}s peak {torch.cuda.max_memory_allocated() / 2**30:.1f}GiB",
                      flush=True)
        res.update({"ok": True, "seconds_per_update_mean": float(np.mean(times)), "seconds_per_update_median": float(np.median(times)),
                    "peak_alloc_bytes": int(torch.cuda.max_memory_allocated()), "peak_reserved_bytes": int(torch.cuda.max_memory_reserved()),
                    "last_loss": float(loss), "input_shapes_last": list(inputs.shape)})
    except torch.cuda.OutOfMemoryError as e:
        res.update({"ok": False, "error": "OutOfMemoryError", "detail": str(e)[:400],
                    "peak_alloc_bytes": int(torch.cuda.max_memory_allocated())})
    C.write_json(a.out, res)
    print("[trial] DONE", json.dumps({k: v for k, v in res.items() if k not in ("load", "optim_wrapper")}, ensure_ascii=False), flush=True)


# ---------------------------------------------------------------- evalckpt
def cmd_evalckpt(a):
    tower = tower_of(a.tower)
    va_path = Path(a.val_json) if a.val_json else load_ann(a.ann_dir, tower)[1]
    va = json.loads(va_path.read_text())
    C.assert_no_test([im["stem"] for im in va["images"]], "evalckpt")
    in_ch = 5 if a.hand_val else 3
    model, info = load_trained(a.ckpt, a.arch, tower["n"], in_ch)
    loader = torch.utils.data.DataLoader(AugDS(va, False, tower["swap0"], hand=hand_store(a.hand_val)), batch_size=2, shuffle=False,
                                         num_workers=8, collate_fn=T.collate)  # nosemgrep
    r = evaluate(model, loader, va_path, tower, hand_zero=a.hand_zero, keep_results=bool(a.save_preds))
    if a.save_preds:      # loadRes が足した area（uint32）・bbox（ndarray）も numpy の型なので tolist で書く
        Path(a.save_preds).write_text(json.dumps({"task_id": TASK, "ckpt": a.ckpt, "val_json": str(va_path), "img_ids": r.pop("_img_ids"),
                                                  "main_classes": tower["main"], "aux_classes": tower["aux"], "results": r.pop("_results")},
                                                 default=lambda o: o.tolist()))
    C.write_json(a.out, {"task_id": TASK, "tower": a.tower, "arch": a.arch, "val_json": str(va_path), "val_sha256": C.sha256(va_path),
                         "hand_val": a.hand_val, "hand_zero": a.hand_zero, **info, **r})
    print(json.dumps({"tower": a.tower, "segm_mAP": r["segm_mAP"], "aux_mAP": r.get("aux_mAP"), "per_class_ap": r["per_class_ap"]}), flush=True)


# ---------------------------------------------------------------- infer（§6）
def cmd_infer(a):
    """工程の経路のフレームに当て、主クラスの列から選ぶ上位 100 のインスタンスのラベル・得点・外接矩形・面積の割合（ghg_tower.infer と同じ）と、
    元の解像度の二値マスク（確率 > 0.5）の COCO RLE を保存する。--hand-out なら H4x の自分の左手・右手の channel
    （そのクラスのインスタンスの得点 × マスクの確率の画素ごとの最大、元の解像度で作って 2×2 の平均で 540×960 へ縮め、×255 で丸めた uint8）も保存する。"""
    tower = tower_of(a.tower)
    part, videos = a.part, a.videos.split(",")
    C.assert_no_test(videos, f"{a.tower} infer")
    fold = C.fold_a()
    assert set(videos) <= set(fold[part]), (videos, part)
    seqs = {v: fr for v, fr, _ in C.phase_sequences(videos)}
    stems = [f for v in videos for f in seqs[v]]
    if a.limit:
        stems = stems[:a.limit]
    missing = [s for s in stems if not (PROJ / f"data/raw/ego/{part}/{C.video_of(s)}/{s}.jpg").exists()]
    present = [s for s in stems if s not in set(missing)]
    in_ch = 5 if a.hand_src else 3
    hs = hand_store(a.hand_src)
    if hs is not None:
        lack = [s for s in present if s not in hs.where]
        if lack:
            raise RuntimeError(f"手の channel が無いフレーム {len(lack)} 件")
    ds = AugDS({"images": frame_images(part, present), "annotations": []}, False, tower["swap0"], hand=hs)
    loader = torch.utils.data.DataLoader(ds, batch_size=2, shuffle=False, num_workers=a.workers, collate_fn=T.collate)  # nosemgrep
    model, info = load_trained(a.ckpt, a.arch, tower["n"], in_ch)
    keep = [c - 1 for c in tower["main"]]
    n = len(present)
    labels = np.full((n, TOPK), -1, np.int16)
    scores = np.zeros((n, TOPK), np.float32)
    boxes = np.zeros((n, TOPK, 4), np.float32)
    area = np.zeros((n, TOPK), np.float32)
    rle_counts, rle_off = [], np.zeros(n * TOPK + 1, np.int64)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    hand_mm = None
    if a.hand_out:
        hand_mm = np.memmap(str(out) + "_hand.u8", dtype=np.uint8, mode="w+", shape=(n, 2) + HAND_HW)
    empty_masks = 0
    H, W = 1080, 1920
    t0 = time.monotonic()
    k = 0
    pos = 0
    with torch.no_grad():
        for batch in loader:
            inputs, samples = to_inputs(model, batch, training=False)
            for (lb, sc, mlog), (_, meta, _, _) in zip(frame_instances(model, inputs, samples, (H, W), keep), batch):
                assert meta["stem"] == present[k]
                order = torch.argsort(sc, descending=True)
                lb, sc, mlog = lb[order], sc[order], mlog[order]
                binm = mlog > 0
                rows, cols = binm.any(2), binm.any(1)
                has = rows.any(1)
                ar = torch.arange(H, device=binm.device)
                ac = torch.arange(W, device=binm.device)
                y0 = torch.where(rows, ar, H).amin(1)
                y1 = torch.where(rows, ar, -1).amax(1) + 1
                x0 = torch.where(cols, ac, W).amin(1)
                x1 = torch.where(cols, ac, -1).amax(1) + 1
                bx = torch.stack([x0 / W, y0 / H, x1 / W, y1 / H], 1).float()
                bx[~has] = 0.0
                m = len(lb)
                labels[k, :m] = lb.cpu().numpy().astype(np.int16)
                scores[k, :m] = sc.float().cpu().numpy()
                boxes[k, :m] = bx.cpu().numpy()
                area[k, :m] = (binm.flatten(1).sum(1).float() / (H * W)).cpu().numpy()
                for j, rle in enumerate(T.rle_gpu(binm)):
                    rle_counts.append(rle["counts"])
                    pos += len(rle["counts"])
                    rle_off[k * TOPK + j + 1] = pos
                for j in range(m, TOPK):
                    rle_off[k * TOPK + j + 1] = pos
                empty_masks += int((~has).sum())
                if hand_mm is not None:
                    P = GT.class_P(lb, sc, mlog.sigmoid(), tower["n"], (H, W))[:2]          # 自分の左手・右手（クラス 1・2）
                    Ph = F.avg_pool2d(P[None], 2)[0]
                    hand_mm[k] = (Ph.clamp(0, 1) * 255).round().to(torch.uint8).cpu().numpy()
                k += 1
            if k % 500 < 2:
                print(f"[infer] {a.tower} {a.g} {part} {k}/{n} {(time.monotonic() - t0) / k:.3f}s/frame", flush=True)
    blob = np.frombuffer(b"".join(rle_counts), np.uint8)
    np.savez(str(out) + ".npz", frame_ids=np.asarray(present), labels=labels, scores=scores, boxes=boxes, area=area,
             class_names=np.asarray([str(c) for c in tower["main"]]), rle_blob=blob, rle_offsets=rle_off,
             mask_hw=np.asarray([H, W]))
    rep = {"task_id": TASK, "tower": a.tower, "g": a.g, "arch": a.arch, **info, "part": part, "videos": videos,
           "frames_phase_path": len(stems), "frames": n, "frames_without_image": len(missing), "missing_examples": missing[:5],
           "topk": TOPK, "classes_saved": tower["main"], "hand_src": a.hand_src, "empty_mask_instances": empty_masks,
           "seconds": time.monotonic() - t0, "npz_sha256": C.sha256(str(out) + ".npz"),
           "code_sha256": C.sha256(Path(__file__)),
           "box_rule": "元の解像度の二値マスク（確率 > 0.5）の外接矩形を画像の大きさで割った xyxy。空のマスクは 0",
           "mask_rule": "元の解像度（1080×1920）の二値マスク（mask の logit > 0 = 確率 > 0.5）の COCO 圧縮 RLE の counts。"
                        "rle_blob[rle_offsets[k*100+j]:rle_offsets[k*100+j+1]] がフレーム k の j 番目（得点の降順）。"}
    if hand_mm is not None:
        hand_mm.flush()
        C.write_json(str(out) + "_hand_index.json", {"frames": present, "shape": [n, 2, *HAND_HW], "dtype": "uint8",
                                                     "rule": "H4x のクラス 1（自分の左手）・2（自分の右手）の、インスタンスの得点 × マスクの確率の画素ごとの最大"
                                                             "（元の解像度、インスタンスが無ければ 0）を 2×2 の平均で 540×960 へ縮め、×255 で丸めた"})
        rep["hand_u8_sha256"] = C.sha256(str(out) + "_hand.u8")
    C.write_json(str(out) + "_report.json", rep)
    print("[infer] DONE", json.dumps(rep, ensure_ascii=False), flush=True)


def decode_rle(npz, k, j):
    from pycocotools import mask as mask_utils
    off = npz["rle_offsets"]
    h, w = [int(x) for x in npz["mask_hw"]]
    c = bytes(npz["rle_blob"][off[k * TOPK + j]:off[k * TOPK + j + 1]])
    return mask_utils.decode({"counts": c, "size": [h, w]})


# ---------------------------------------------------------------- flipdata（完了判定 f）
def mask_iou(x, y):
    u = np.logical_or(x, y).sum()
    return float(np.logical_and(x, y).sum() / u) if u else 1.0


def outside1(x, y):
    """x と y の、相手を 3×3 で広げた領域の外に在る画素の数（両向きの和）。0 なら互いに 1 画素の近さに収まる。"""
    import cv2
    k = np.ones((3, 3), np.uint8)
    xb, yb = x.astype(bool), y.astype(bool)
    return int((xb & ~cv2.dilate(y.astype(np.uint8), k).astype(bool)).sum() + (yb & ~cv2.dilate(x.astype(np.uint8), k).astype(bool)).sum())


def near1(x, y):
    return outside1(x, y) == 0


def cmd_flipdata(a):
    """同じフレームを反転なし・ありで取り出し（PhotoMetricDistortion を切り、ratio を 0.9 に固定して切り取りを起こさない）、
    画像・マスクの左右反転、ラベルの入れ替え、手の 2 channel の反転と左右の入れ替えを数える。入れ替えない写しの経路と並べる。
    マスクは最近傍で縮めるので、反転してから縮めたものと縮めてから反転したものは境界の画素が 1 画素までずれる。
    反転の判定は「互いに 1 画素の近さに収まる」（片方を 3×3 で広げるともう片方を含む、を両向きで）。IoU の最小も記録する。
    対照: 反転なしの mask を反転せずに比べた写し（mask_near_unflipped）は、左右対称でない mask では収まらないはず。"""
    tower = tower_of(a.tower)
    tr = json.loads(Path(a.train_json).read_text())
    lr = {c + 1 for c in range(tower["n"]) if tower["swap0"][c] != c}
    cats = collections.defaultdict(set)
    for x in tr["annotations"]:
        cats[x["image_id"]].add(x["category_id"])
    pos = [j for j, im in enumerate(tr["images"]) if cats[im["id"]] & lr]
    picks = sorted(np.random.default_rng(42).choice(pos, a.frames, replace=False).tolist())
    hs = hand_store(a.hand)
    res = {"task_id": TASK, "tower": a.tower, "aug": a.aug, "frames": len(picks), "swap0": tower["swap0"].tolist(), "paths": {}}
    paths = [("swap", True, True), ("noswap_copy", False, True)]
    if hs is not None:
        paths.append(("hand_noswap_copy", True, False))
    for name, swap, hswap in paths:
        ds = AugDS(tr, True, tower["swap0"], aug=a.aug, hand=hs, swap=swap, hand_swap=hswap, force_ratio=0.9, photometric=False)
        rows = []
        for j in picks:
            ds.force_flip = False
            torch.manual_seed(j)
            a0, m0, (k0, l0), h0 = ds[j]
            ds.force_flip = True
            torch.manual_seed(j)
            a1, m1, (k1, l1), h1 = ds[j]
            r = {"stem": m0["stem"], "labels_noflip": (l0 + 1).tolist(), "labels_flip": (l1 + 1).tolist(),
                 "image_flipped": bool(np.allclose(a1, a0[:, ::-1], atol=1e-3)),
                 "masks_flipped": len(k0) == len(k1) and all(near1(x1, x0[:, ::-1]) for x0, x1 in zip(k0, k1)),
                 "mask_near_unflipped": len(k0) == len(k1) and all(near1(x1, x0) for x0, x1 in zip(k0, k1)),
                 "px_outside_1px": sum(outside1(x1, x0[:, ::-1]) for x0, x1 in zip(k0, k1)) if len(k0) == len(k1) else None,
                 "px_outside_1px_unflipped": sum(outside1(x1, x0) for x0, x1 in zip(k0, k1)) if len(k0) == len(k1) else None,
                 "mask_px": int(sum(int(x.sum()) for x in k1)),
                 "mask_iou_min": min((mask_iou(x1, x0[:, ::-1]) for x0, x1 in zip(k0, k1)), default=None) if len(k0) == len(k1) else None,
                 "labels_swapped": bool(np.array_equal(l1, tower["swap0"][l0])),
                 "labels_unchanged": bool(np.array_equal(l1, l0))}
            if h0 is not None:
                r["hand_flipped_and_swapped"] = bool(np.allclose(h1, h0[::-1, :, ::-1], atol=1e-4))
                r["hand_flipped_not_swapped"] = bool(np.allclose(h1, h0[:, :, ::-1], atol=1e-4))
                r["hand_lr_differ"] = bool(not np.allclose(h0[0], h0[1], atol=1e-4))
            rows.append(r)
        keys = [k for k in rows[0] if k not in ("stem", "labels_noflip", "labels_flip", "mask_iou_min", "px_outside_1px", "px_outside_1px_unflipped",
                                                "mask_px")]
        res.setdefault("mask_iou_min", {})[name] = min((r["mask_iou_min"] for r in rows if r["mask_iou_min"] is not None), default=None)
        res.setdefault("mask_px", {})[name] = {k: sum(r[k] or 0 for r in rows) for k in ("mask_px", "px_outside_1px", "px_outside_1px_unflipped")}
        res.setdefault("not_within_1px", {})[name] = [{"stem": r["stem"], "px_outside_1px": r["px_outside_1px"], "mask_px": r["mask_px"]}
                                                      for r in rows if not r["masks_flipped"]]
        res["paths"][name] = {k: sum(bool(r[k]) for r in rows) for k in keys}
        res["paths"][name]["examples"] = rows[:3]
        print(a.tower, name, {k: v for k, v in res["paths"][name].items() if k != "examples"}, flush=True)
    C.write_json(a.out, res)


# ---------------------------------------------------------------- flipmodel（完了判定 f）
def cmd_flipmodel(a):
    """反転した画像（G3x は手の channel も反転し左右を入れ替える）の P をラベルで入れ替え（swap）または入れ替えず（noswap）に反転し直し、
    元の画像の P と soft IoU で比べる（ghg_tower.flipmodel と同じ規則: 270×480、両方の最大が 0.05 未満のクラスは数えない）。"""
    tower = tower_of(a.tower)
    va = json.loads(Path(a.val_json).read_text())
    stems = sorted(np.random.default_rng(42).choice([im["stem"] for im in va["images"]], a.frames, replace=False).tolist())
    C.assert_no_test(stems, "flipmodel")
    in_ch = 5 if a.hand_val else 3
    hs = hand_store(a.hand_val)
    ds = AugDS({"images": frame_images("val", stems), "annotations": []}, False, tower["swap0"], hand=hs)
    model, info = load_trained(a.ckpt, a.arch, tower["n"], in_ch)
    names = [c["name"] for c in sorted(va["categories"], key=lambda c: c["id"])]
    keep = [c - 1 for c in tower["main"]]
    acc = {m: {names[c]: [] for c in keep} for m in ("swap", "noswap")}
    nk = len(keep)
    with torch.no_grad():
        for i in range(len(ds)):
            arr, meta, _, h = ds[i]
            Ps = []
            for flip in (False, True):
                b = [(arr[:, ::-1].copy() if flip else arr, meta, None,
                      None if h is None else (np.ascontiguousarray(h[::-1, :, ::-1]) if flip else h))]
                inputs, samples = to_inputs(model, b, training=False)
                labels, scores, mlog = frame_instances(model, inputs, samples, (270, 480), keep)[0]
                Ps.append(GT.class_P(labels, scores, mlog.sigmoid(), tower["n"], (270, 480))[keep])
            P0, back = Ps[0], Ps[1].flip(-1)
            for mode, perm in (("swap", [keep.index(int(tower["swap0"][c])) for c in keep]), ("noswap", list(range(nk)))):
                Q = back[perm]
                for j, c in enumerate(keep):
                    if P0[j].max() < 0.05 and Q[j].max() < 0.05:
                        continue
                    acc[mode][names[c]].append(GT.soft_iou(P0[j], Q[j]))
    res = {"task_id": TASK, "tower": a.tower, "label": a.label, **info, "frames": len(stems), "stems": stems, "hand_val": a.hand_val,
           "rule": "P_c を 270×480 で作り、反転した入力（手の channel も反転し左右を入れ替える）の P をラベルで入れ替え（swap）"
                   "または入れ替えず（noswap）に反転し直して元の P と比べる。soft IoU = Σmin/Σmax。両方の最大が 0.05 未満のクラスは数えない",
           "per_class": {m: {n: {"frames_counted": len(v), "soft_iou_mean": float(np.mean(v)) if v else None} for n, v in d.items()}
                         for m, d in acc.items()}}
    for m in ("swap", "noswap"):
        lr = [res["per_class"][m][names[c]]["soft_iou_mean"] for c in keep if tower["swap0"][c] != c]
        res[f"{m}_soft_iou_mean_over_lr_classes"] = float(np.mean([x for x in lr if x is not None])) if lr else None
    C.write_json(a.out, res)
    print(json.dumps({k: res[k] for k in ("tower", "label", "swap_soft_iou_mean_over_lr_classes", "noswap_soft_iou_mean_over_lr_classes")}),
          flush=True)


# ---------------------------------------------------------------- zeroinit（完了判定 g）
def cmd_zeroinit(a):
    """学習前の G3x（手の 2 channel を足し零で初期化）の出力が、手の入力を足さない同じ重みの出力と一致するか。
    対照: 広げた重みを乱数にすると出力が変わる。val の数フレーム、手の channel は保存した H4x の出力。"""
    tower = tower_of(a.tower)
    va = json.loads(Path(a.val_json).read_text())
    stems = sorted(np.random.default_rng(42).choice([im["stem"] for im in va["images"]], a.frames, replace=False).tolist())
    hs = hand_store(a.hand_val)
    ds5 = AugDS({"images": frame_images("val", stems), "annotations": []}, False, tower["swap0"], hand=hs)
    torch.manual_seed(42)
    m5, _, rep5 = build_model(a.arch, tower["n"], 5)
    torch.manual_seed(42)
    m3, _, rep3 = build_model(a.arch, tower["n"], 3)
    # 頭の乱数で初期化される部分（cls_embed など）を揃える: 5 channel の重みのうち最初の層以外を 3 channel のものへ写す
    sd3 = m3.state_dict()
    exp = rep5["expanded_in_channels"]
    sd5 = {k: (v if k in exp else sd3[k]) for k, v in m5.state_dict().items()}
    m5.load_state_dict(sd5)
    m5.eval()
    m3.eval()
    m5r, _, _ = build_model(a.arch, tower["n"], 5, load=False)
    sdr = {k: v.clone() for k, v in sd5.items()}
    for k in exp:
        g = torch.Generator().manual_seed(7)
        sdr[k][:, 3:] = torch.randn(sdr[k][:, 3:].shape, generator=g) * sdr[k][:, :3].std()
    m5r.load_state_dict(sdr)
    m5r.eval()
    rows = []
    with torch.no_grad():
        for i in range(len(ds5)):
            arr, meta, _, h = ds5[i]
            i5, s5 = to_inputs(m5, [(arr, meta, None, h)], training=False)
            i3, s3 = to_inputs(m3, [(arr, meta, None, None)], training=False)
            f5 = m5.panoptic_head.predict(m5.extract_feat(i5), s5)
            f3 = m3.panoptic_head.predict(m3.extract_feat(i3), s3)
            fr = m5r.panoptic_head.predict(m5r.extract_feat(i5), s5)
            rows.append({"stem": meta["stem"], "hand_max": float(h.max()),
                         "cls_maxabs_diff_zero": float((f5[0] - f3[0]).abs().max()), "mask_maxabs_diff_zero": float((f5[1] - f3[1]).abs().max()),
                         "cls_maxabs_diff_random": float((fr[0] - f3[0]).abs().max()), "mask_maxabs_diff_random": float((fr[1] - f3[1]).abs().max())})
            print(rows[-1], flush=True)
    res = {"task_id": TASK, "arch": a.arch, "tower": a.tower, "expanded": exp, "frames": len(rows), "rows": rows,
           "zero_all_equal": all(r["cls_maxabs_diff_zero"] == 0 and r["mask_maxabs_diff_zero"] == 0 for r in rows),
           "random_all_differ": all(r["cls_maxabs_diff_random"] > 0 for r in rows),
           "precision": "fp32（評価と同じ）"}
    C.write_json(a.out, res)
    print(json.dumps({k: res[k] for k in ("expanded", "frames", "zero_all_equal", "random_all_differ")}), flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("trial")
    p.add_argument("--arch", required=True)
    p.add_argument("--tower", required=True)
    p.add_argument("--train-json", required=True)
    p.add_argument("--n-classes", type=int, default=0)
    p.add_argument("--in-ch", type=int, default=3)
    p.add_argument("--aug", default="lsj")
    p.add_argument("--force-ratio", type=float, default=None)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--micro", type=int, default=8)
    p.add_argument("--updates", type=int, default=30)
    p.add_argument("--warmup", type=int, default=5)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--out", required=True)
    p = sub.add_parser("train")
    p.add_argument("--tower", required=True, choices=sorted(TOWERS))
    p.add_argument("--arch", required=True, choices=sorted(ARCHS))
    p.add_argument("--aug", required=True, choices=("none", "lsj"))
    p.add_argument("--run-dir", required=True)
    p.add_argument("--ckpt-dir", required=True)
    p.add_argument("--ann-dir", required=True)
    p.add_argument("--videos", choices=("all", "H1", "H2"), required=True)
    p.add_argument("--hand-train", default="", help="手の channel の接頭辞（カンマ区切り）。与えると 5 channel")
    p.add_argument("--hand-val", default="")
    p.add_argument("--max-epochs", type=int, default=36)
    p.add_argument("--patience", type=int, default=4)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--micro", type=int, default=8)
    p.add_argument("--amp", choices=("none", "bf16"), default="bf16")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--smoke-steps", type=int, default=20)
    p.add_argument("--smoke-val", type=int, default=10)
    p = sub.add_parser("evalckpt")
    p.add_argument("--tower", required=True, choices=sorted(TOWERS))
    p.add_argument("--arch", required=True, choices=sorted(ARCHS))
    p.add_argument("--ckpt", required=True, help="重みのファイル、または coco（学習前）")
    p.add_argument("--ann-dir", default="")
    p.add_argument("--val-json", default="")
    p.add_argument("--hand-val", default="")
    p.add_argument("--hand-zero", action="store_true")
    p.add_argument("--save-preds", default="", help="評価に使った予測（COCO の結果の形、主クラスと境界）を書く先")
    p.add_argument("--out", required=True)
    p = sub.add_parser("infer")
    p.add_argument("--tower", required=True, choices=sorted(TOWERS))
    p.add_argument("--arch", required=True, choices=sorted(ARCHS))
    p.add_argument("--ckpt", required=True)
    p.add_argument("--g", choices=("all", "H1", "H2"), required=True, help="当てる塔（記録用）")
    p.add_argument("--part", choices=("train", "val"), required=True)
    p.add_argument("--videos", required=True)
    p.add_argument("--hand-src", default="")
    p.add_argument("--hand-out", action="store_true")
    p.add_argument("--out", required=True)
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--limit", type=int, default=0)
    p = sub.add_parser("flipdata")
    p.add_argument("--tower", required=True, choices=sorted(TOWERS))
    p.add_argument("--train-json", required=True)
    p.add_argument("--aug", default="lsj")
    p.add_argument("--hand", default="")
    p.add_argument("--frames", type=int, default=24)
    p.add_argument("--out", required=True)
    p = sub.add_parser("flipmodel")
    p.add_argument("--tower", required=True, choices=sorted(TOWERS))
    p.add_argument("--arch", required=True, choices=sorted(ARCHS))
    p.add_argument("--val-json", required=True)
    p.add_argument("--ckpt", required=True)
    p.add_argument("--hand-val", default="")
    p.add_argument("--label", required=True)
    p.add_argument("--frames", type=int, default=40)
    p.add_argument("--out", required=True)
    p = sub.add_parser("zeroinit")
    p.add_argument("--tower", default="G3B")
    p.add_argument("--arch", required=True, choices=sorted(ARCHS))
    p.add_argument("--val-json", required=True)
    p.add_argument("--hand-val", required=True)
    p.add_argument("--frames", type=int, default=6)
    p.add_argument("--out", required=True)
    a = ap.parse_args()
    {"trial": cmd_trial, "train": cmd_train, "evalckpt": cmd_evalckpt, "infer": cmd_infer, "flipdata": cmd_flipdata,
     "flipmodel": cmd_flipmodel, "zeroinit": cmd_zeroinit}[a.cmd](a)


if __name__ == "__main__":
    main()
