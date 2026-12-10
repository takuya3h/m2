"""修正 6 の (3)（利用者の決定 2026-12-10）。4 epoch で止めた W2 の run の、凍結した重みの確かめの代わり。

止めた run は学習の終わりに書く t1b_result.json（凍結した重みの hash の前後）を持たず、epoch ごとに保存した重みは
学ぶ重み（W2 と界面）だけである（train_t1b.py の trainable_state）。そこで、検出塔の重み（sha256 を照合）に、
run が保存した epoch N の学ぶ重みを重ねて val を推論し、学習の途中に同じ epoch で保存した val の予測と比べる。
学習の途中で凍結した重みや buffer が変わっていれば、同じ学ぶ重みでも予測は変わるので一致しない。

--perturb は対照: 凍結した重みを一つ（decoder の 0 層目の重み、W2 の外）ずらして同じことをし、一致しないことを見る。
本体の仮想環境（.venv-relation-detr）の python で走らせる（p1_w2.py proxy が呼ぶ）。
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parent / "p1_tools"))
import common as C  # noqa: E402  対の道具の定数だけを読む（書き換えない）


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def norm(rs):
    return sorted((r["image_id"], r["category_id"], round(r["score"], 5), *[round(v, 2) for v in r["bbox"]]) for r in rs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--epoch", type=int, default=3)
    ap.add_argument("--perturb", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import torch
    sys.path.insert(0, str(C.BODY / "scripts"))
    os.environ.setdefault("EGO_BODY", str(C.BODY))
    os.environ.setdefault("EGO_ROOT", str(C.EGO_ROOT))
    os.environ.setdefault("EGO_ANN_DIR", str(C.ANN_DIR))
    import train_t1b as t1b  # noqa: I001  import 時に cwd を third_party/Relation-DETR へ移す（以下は絶対パスだけ使う）
    from datasets.coco import CocoDetection
    from torch.utils import data
    from util.collate_fn import collate_fn

    d = Path(a.run_dir)
    lines = (d / "args.txt").read_text().splitlines()
    head = dict(x.split("=", 1) for x in lines[0].split() if "=" in x)
    args = dict(x.split("=", 1) for x in lines[1:] if "=" in x)
    det_ckpt = Path(args["det_ckpt"])
    if sha256(det_ckpt) != C.DET_SHA256:
        raise SystemExit(f"[w2_proxy] 検出塔の重みの sha256 が違う: {det_ckpt}")
    device = torch.device("cuda")
    torch.manual_seed(0)
    ds = CocoDetection(img_folder=t1b.EGO_ROOT, ann_file=f"{t1b.ANN_DIR}/instances_val.json", transforms=None, train=False)
    # build_det_loader(train=False) と同じ並べ方（batch 1、順番どおり、workers 4）
    loader = data.DataLoader(ds, 1, shuffle=False, num_workers=4, collate_fn=collate_fn, pin_memory=True)  # nosemgrep
    model = t1b.build_model(device, int(head["seed"]), args["cfg"], ckpt_override=str(det_ckpt))
    t1b.register_classes(model, loader)
    t1b.set_trainable(model, head["trainable"])
    digest_rebuilt = t1b.frozen_digest(model)
    ck = d / "ckpt" / f"epoch{a.epoch}.pth"
    st = torch.load(ck, map_location="cpu")
    assert st["epoch"] == a.epoch, (st["epoch"], a.epoch)
    missing, unexpected = model.load_state_dict(st["model"], strict=False)
    assert not unexpected, unexpected
    assert all(not k.startswith("phase") for k in missing), [k for k in missing if k.startswith("phase")]
    trainable = {n for n, p in model.named_parameters() if p.requires_grad}
    assert {k for k in st["model"] if not k.startswith("phase")} <= trainable
    perturbed = None
    if a.perturb:
        perturbed = sorted(n for n, p in model.named_parameters()
                           if n.startswith("transformer.decoder.layers.0.") and not p.requires_grad and p.dim() == 2)[0]
        with torch.no_grad():
            dict(model.named_parameters())[perturbed].add_(0.01)
    zero_ctx = head["arm"] == "empty"
    sig = t1b.load_signal_npz(args["signal_val"])
    dim = next(iter(sig.values())).shape[0]
    imgid_to_ctx, miss = t1b.build_imgid_to_ctx(loader.dataset.coco, sig, dim)
    m_ap, _, preds = t1b.eval_detection(model, loader, imgid_to_ctx, device, zero_ctx, collect_predictions=True, dim=dim)
    tag = "ctrl" if zero_ctx else "inj"
    saved_path = d / "work/predictions" / f"val_{tag}_ep{a.epoch}.json.gz"
    with gzip.open(saved_path, "rt") as f:
        saved = json.load(f)
    out = {"run_dir": str(d), "epoch": a.epoch, "perturb": a.perturb, "perturbed_weight": perturbed,
           "ckpt": str(ck), "ckpt_sha256": sha256(ck), "det_ckpt": str(det_ckpt), "signal_val": args["signal_val"],
           "zero_ctx": zero_ctx, "missing_ctx": miss, "rebuilt_frozen_digest": digest_rebuilt,
           "saved_preds": str(saved_path), "saved_preds_sha256": sha256(saved_path),
           "n_preds_rebuilt": len(preds["results"]), "n_preds_saved": len(saved),
           "preds_equal_rounded": norm(preds["results"]) == norm(saved), "eval_detection_mAP": m_ap}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: out[k] for k in ("perturb", "n_preds_rebuilt", "n_preds_saved", "preds_equal_rounded", "eval_detection_mAP")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
