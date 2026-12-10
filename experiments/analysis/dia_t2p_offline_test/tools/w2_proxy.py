"""修正 6 の (3)（利用者の決定 2026-12-10）。4 epoch で止めた W2 の run の、凍結した重みの確かめの代わり。

止めた run は学習の終わりに書く t1b_result.json（凍結した重みの hash の前後）を持たず、epoch ごとに保存した重みは
学ぶ重み（W2 と界面）だけである（train_t1b.py の trainable_state）。そこで、検出塔の重み（sha256 を照合）に、
run が保存した epoch N の学ぶ重みを重ねて val を推論し、学習の途中に同じ epoch で保存した val の予測との差を量で出す。
2026-12-10 の対照で、終わった run の学習前の重みでも予測の約 3 割が 5 桁の丸めで一致しなかった（作り直し同士は mAP が 16 桁まで同じ。
違いの原因は UNKNOWN）。そのため止めた run の凍結は「未確認」とし、この差は参考の値として記録するだけにする（修正 6 の (3)）。

--perturb は対照: 凍結した重みを一つ（decoder の 0 層目の FFN の linear1.weight、W2 の外）に、要素ごとに独立な小さな揺れ
（その重みの標準偏差の 1%、種 0）を足して同じことをし、差がどれだけ大きくなるかを見る。全要素に同じ値を足すずらし方は、
softmax の前の一定のずれになって出力を変えないことがあるので使わない（2026-12-10 の最初の対照で、注意の重みに 0.01 を足して ΔmAP 2e-10）。
作り直しは学習中の予測と完全には一致しないことがある（GPU の計算の揺れ）。差は真偽ではなく量で出す（予測の一致の割合、
画像ごとに score の順に並べた score の差、mAP の差）。作り直した予測は --save-preds に置く（repo には置かない）。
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
    ap.add_argument("--save-preds", default=None)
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
        perturbed = "transformer.decoder.layers.0.linear1.weight"
        w = dict(model.named_parameters())[perturbed]
        assert not w.requires_grad
        g = torch.Generator(device="cpu").manual_seed(0)
        with torch.no_grad():
            w.add_((torch.randn(w.shape, generator=g) * (0.01 * float(w.std()))).to(w.device))
    zero_ctx = head["arm"] == "empty"
    sig = t1b.load_signal_npz(args["signal_val"])
    dim = next(iter(sig.values())).shape[0]
    imgid_to_ctx, miss = t1b.build_imgid_to_ctx(loader.dataset.coco, sig, dim)
    m_ap, _, preds = t1b.eval_detection(model, loader, imgid_to_ctx, device, zero_ctx, collect_predictions=True, dim=dim)
    tag = "ctrl" if zero_ctx else "inj"
    saved_path = d / "work/predictions" / f"val_{tag}_ep{a.epoch}.json.gz"
    with gzip.open(saved_path, "rt") as f:
        saved = json.load(f)
    if a.save_preds:
        with gzip.open(a.save_preds, "wt") as f:
            json.dump(preds["results"], f)
    nr, ns = norm(preds["results"]), norm(saved)
    from collections import Counter
    cr, cs = Counter(nr), Counter(ns)
    n_common = sum((cr & cs).values())
    by_r, by_s = {}, {}
    for x in preds["results"]:
        by_r.setdefault(x["image_id"], []).append(x["score"])
    for x in saved:
        by_s.setdefault(x["image_id"], []).append(x["score"])
    ds_ = []
    for k in set(by_r) | set(by_s):
        u, v = sorted(by_r.get(k, []), reverse=True), sorted(by_s.get(k, []), reverse=True)
        if len(u) != len(v):
            ds_.append(float("inf"))
            continue
        ds_ += [abs(x - y) for x, y in zip(u, v)]
    ds_.sort()
    stats = {"frac_preds_equal_rounded": n_common / max(len(nr), 1), "n_preds_differing_rounded": len(nr) - n_common,
             "score_diff_rank_aligned_max": ds_[-1] if ds_ else None,
             "score_diff_rank_aligned_p9999": ds_[int(0.9999 * (len(ds_) - 1))] if ds_ else None,
             "score_diff_rank_aligned_mean": sum(ds_) / len(ds_) if ds_ else None}
    out = {"run_dir": str(d), "epoch": a.epoch, "perturb": a.perturb, "perturbed_weight": perturbed, **stats,
           "ckpt": str(ck), "ckpt_sha256": sha256(ck), "det_ckpt": str(det_ckpt), "signal_val": args["signal_val"],
           "zero_ctx": zero_ctx, "missing_ctx": miss, "rebuilt_frozen_digest": digest_rebuilt,
           "saved_preds": str(saved_path), "saved_preds_sha256": sha256(saved_path),
           "n_preds_rebuilt": len(preds["results"]), "n_preds_saved": len(saved),
           "preds_equal_rounded": norm(preds["results"]) == norm(saved), "eval_detection_mAP": m_ap}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: out[k] for k in ("epoch", "perturb", "n_preds_rebuilt", "n_preds_saved", "preds_equal_rounded", "eval_detection_mAP",
                                          "frac_preds_equal_rounded", "n_preds_differing_rounded", "score_diff_rank_aligned_max")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
