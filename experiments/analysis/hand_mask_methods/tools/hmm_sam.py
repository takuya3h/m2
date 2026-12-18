"""手の検出の bounding box を SAM 3 に渡して mask を得る（SPEC §4.4 の D-1・D-2）。SAM 3 の仮想環境（.venv-sam3 か .venv-sam3tr）で動かす。

    prompts --det-run D ... --out F        手の検出の val の予測（1 クラスの検出の score 0.05 以上）を、1 個ずつの prompt の表にする
    run     --prompts F --out F2 --report R [--weights W]      前の契約の hbs_sam.py の推論（1 個ずつ渡す）をそのまま使う。W を渡すと D-2 の重みに替える
    collect --prompts F --sam F2 --out-dir D        検出の label と score を付けて、COCO 形式の予測にする
    d2train --run-dir D      人の bounding box を prompt、HTS の mask を正解にして fine-tune する
D-2 で学習するのは prompt encoder と mask decoder（と no_mem_embed）だけ。画像の encoder と neck は固定する。
SAM 3 の公式の code には、bounding box を渡す側（SAM 1 の課題）の fine-tune の設定が無い。次の値は近い公式の設定から取った:
  学習率 8e-5・weight decay 0.1・clip 0.1・bfloat16・bounding box の揺らし（標準偏差 0.1、上限 20 画素）は SAM 3 の公式の fine-tune の設定（roboflow_v100_full_ft）の transformer のもの、
  loss（focal 20、dice 1、IoU の L1 1、複数 mask の枝は最も良い 1 枚）は SAM 2 の公式の学習の設定のもの。epoch の数 5 と cosine は実行者が置いた。"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_box_sam3_probe/tools"))
KEY = 0.05
LR, WD, CLIP, EPOCHS, MICRO, WARM = 8e-5, 0.1, 0.1, 5, 4, 200
FOCAL, DICE, IOU = 20.0, 1.0, 1.0


def cmd_prompts(a):
    """1 クラスの検出は P1・P2 の label を後で付けるので、bounding box は 1 組だけ。score は検出の score（分類器の確率を掛ける前）で選ぶ。"""
    st = {i["id"]: C.stem(i["file_name"]) for i in C.load(C.ANN / "det4_val.json")["images"]}
    n = {}
    with open(a.out, "w") as f:
        for run in a.det_run:
            for j, p in enumerate(C.load(Path(run) / "pred_val.json")):
                if p["score"] >= KEY:
                    x, y, w, h = p["bbox"]
                    f.write(json.dumps({"cond": Path(run).name, "stem": st[p["image_id"]], "ref": j, "box": [x, y, x + w, y + h]}) + "\n")
                    n[Path(run).name] = n.get(Path(run).name, 0) + 1
    print(n)


def build(weights=None):
    import hbs_sam as HS
    model, proc = HS.build()
    if weights:
        import torch
        sd = torch.load(weights, map_location="cpu", weights_only=True)["state_dict"]
        own = model.inst_interactive_predictor.model.state_dict()
        assert set(sd) <= set(own), sorted(set(sd) - set(own))[:3]
        model.inst_interactive_predictor.model.load_state_dict({**own, **{k: v.to(own[k].dtype) for k, v in sd.items()}})
    return model, proc


def cmd_run(a):
    import hbs_sam as HS
    orig = HS.build
    if a.weights:
        def b():
            HS.build = orig
            return build(a.weights)
        HS.build = b
    HS.cmd_run(argparse.Namespace(prompts=a.prompts, out=a.out, report=a.report, shard=a.shard, chunk=1, limit=a.limit))
    r = C.load(a.report)
    C.write_json(a.report, {**r, "task_id": C.TASK, "weights": a.weights, "weights_sha256": C.sha256(a.weights) if a.weights else C.sha256(HS.CKPT)})


def cmd_collect(a):
    ids = {C.stem(i["file_name"]): i["id"] for i in C.load(C.ANN / "det4_val.json")["images"]}
    sam = {}
    for f in a.sam:
        for ln in open(f):
            r = json.loads(ln)
            sam[r["cond"], r["ref"]] = r
    out = Path(a.out_dir)
    for run in map(Path, a.det_run):
        det = C.load(run / "pred_val.json")
        src = {run.name: det}
        for p in ("P1", "P2"):
            if (run / f"pred_val_{p}.json").exists():
                src[f"{run.name}_{p}"] = match_rows(det, C.load(run / f"pred_val_{p}.json"))
        if len(src) > 1:
            src.pop(run.name)
        for name, rows in src.items():
            o = []
            for j, p in enumerate(rows):
                if det[j]["score"] >= KEY:
                    r = sam[run.name, j]
                    assert ids[r["stem"]] == p["image_id"]
                    o.append({"image_id": p["image_id"], "category_id": p["category_id"] + 1, "segmentation": {"size": [C.H, C.W], "counts": r["counts"]}, "score": p["score"]})
            C.write_json(out / f"{a.tag}_{name}.json", o, indent=None)
            print(name, len(o))


def match_rows(det, lab):
    """分類器の予測を、検出の予測の並びへ戻す（同じ画像、同じ検出の score、同じ bounding box）。"""
    k = {}
    for p in lab:
        k.setdefault((p["image_id"], round(p["det_score"], 5)), []).append(p)
    out = []
    for d in det:
        c = k.get((d["image_id"], round(d["score"], 5)), [])
        b = [p for p in c if max(abs(x - y) for x, y in zip(p["bbox"], d["bbox"])) < 0.05]
        assert b or d["score"] < KEY, d
        out.append(b[0] if b else None)
    return out


# ---- D-2 の学習 ----
class DS:
    def __init__(self, rows):
        self.rows = rows

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        import torch
        from PIL import Image
        from pycocotools import mask as M
        r = self.rows[i]
        g = torch.Generator()
        g.manual_seed(int(torch.randint(1 << 31, (1,))))
        im = torch.from_numpy(np.array(Image.open(C.REPO / r["file_name"]).convert("RGB"))).permute(2, 0, 1)
        m = torch.from_numpy(M.decode([{"size": [C.H, C.W], "counts": x["counts"].encode()} for x in r["rows"]])).permute(2, 0, 1)
        b = torch.tensor([x["box"] for x in r["rows"]])
        if torch.rand(1, generator=g) < 0.5:
            im, m = im.flip(-1), m.flip(-1)
            b = torch.stack([C.W - b[:, 2], b[:, 1], C.W - b[:, 0], b[:, 3]], 1)
        wh = (b[:, 2:] - b[:, :2]).repeat(1, 2)
        n = b + (0.1 * torch.randn(b.shape, generator=g) * wh).clamp(-20, 20)
        n = torch.minimum(n.clamp(min=0), torch.tensor([C.W, C.H, C.W, C.H]).float())
        ok = ((n[:, 2] - n[:, 0]) > 1) & ((n[:, 3] - n[:, 1]) > 1)
        return im, m, torch.where(ok[:, None], n, b)


def features(model, x):
    """Sam3Processor.set_image と hbs_sam.set_features と同じ計算を、まとめた画像に対して行う。固定した encoder と neck には勾配を流さない。"""
    import torch
    ip = model.inst_interactive_predictor
    with torch.no_grad():
        bo = model.backbone.forward_image(x)["sam2_backbone_out"]
    bo["backbone_fpn"][0] = ip.model.sam_mask_decoder.conv_s0(bo["backbone_fpn"][0])
    bo["backbone_fpn"][1] = ip.model.sam_mask_decoder.conv_s1(bo["backbone_fpn"][1])
    _, vf, _, _ = ip.model._prepare_backbone_features(bo)
    vf[-1] = vf[-1] + ip.model.no_mem_embed
    return [f.permute(1, 2, 0).reshape(x.shape[0], -1, *s) for f, s in zip(vf[::-1], ip._bb_feat_sizes[::-1])][::-1]


def loss_fn(masks, ious, gt):
    """masks (n,4,h,w) の logit。0 番は 1 枚だけ出すときの mask、1〜3 番は複数 mask の枝（loss の最も小さい 1 枚だけに mask の loss）。"""
    import torch
    import torch.nn.functional as F
    n = len(gt)
    lg = F.interpolate(masks.float(), size=gt.shape[-2:], mode="bilinear", align_corners=False).flatten(2)
    t = gt.flatten(1)[:, None].expand_as(lg).float()
    p = lg.sigmoid()
    ce = F.binary_cross_entropy_with_logits(lg, t, reduction="none")
    pt = p * t + (1 - p) * (1 - t)
    fo = ((0.25 * t + 0.75 * (1 - t)) * ce * (1 - pt) ** 2).mean(-1)
    di = 1 - (2 * (p * t).sum(-1) + 1) / (p.sum(-1) + t.sum(-1) + 1)
    with torch.no_grad():
        b = lg > 0
        iou = (b & (t > 0)).sum(-1) / (b | (t > 0)).sum(-1).clamp(min=1)
    seg = FOCAL * fo + DICE * di
    li = IOU * (ious.float() - iou).abs()
    k = seg[:, 1:].argmin(1)
    tot = (seg[:, 0] + li[:, 0] + seg[:, 1:].gather(1, k[:, None])[:, 0] + li[:, 1:].mean(1)).sum() / n
    return tot, float(iou[:, 0].mean())


def evaluate(model, proc, rows):
    """val の人の bounding box を 1 個ずつ渡したときの、正解の mask との IoU の平均。推論は hbs_sam と同じ。"""
    import hbs_sam as HS
    import torch
    from PIL import Image
    from pycocotools import mask as M
    out = []
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
        for r in rows:
            ip = HS.set_features(model, proc.set_image(Image.open(C.REPO / r["file_name"]).convert("RGB")))
            g = torch.from_numpy(M.decode([{"size": [C.H, C.W], "counts": x["counts"].encode()} for x in r["rows"]])).permute(2, 0, 1).cuda().bool()
            for k, m, _ in HS.predict(ip, [x["box"] for x in r["rows"]], 1):
                out.append(float((m[0] & g[k]).sum() / (m[0] | g[k]).sum()))
    return float(np.mean(out)), len(out)


def val_rows():
    """val の人の bounding box と mask の組（同じフレーム、同じクラス、IoU の大きい順に 1 対 1。学習の組と同じ作り方）。"""
    import hbs_common as B
    m, b = C.load(C.ANN / "H4_val.json"), C.load(C.ANN / "det4_val.json")
    bx, mk = {}, {}
    for x in b["annotations"]:
        bx.setdefault(x["image_id"], []).append(x)
    for x in m["annotations"]:
        mk.setdefault(x["image_id"], []).append(x)
    name = {C.stem(i["file_name"]): i["id"] for i in b["images"]}
    out = []
    for i in m["images"]:
        rows, A, G = [], bx.get(name[i["stem"]], []), mk.get(i["id"], [])
        if A and G:
            u = B.iou_xywh(np.array([x["bbox"] for x in A], float), [x["bbox"] for x in G])
            u = u * np.array([[x["category_id"] + 1 == y["category_id"] for y in G] for x in A])
            while u.max() > 0:
                p, q = np.unravel_index(u.argmax(), u.shape)
                x, y, w, h = A[p]["bbox"]
                c = G[q]["segmentation"]["counts"]
                rows.append({"category_id": G[q]["category_id"], "box": [x, y, x + w, y + h], "counts": c})
                u[p], u[:, q] = 0, 0
        if rows:
            out.append({"stem": i["stem"], "file_name": i["file_name"], "rows": rows})
    return out


def cmd_d2train(a):
    import torch
    import torch.nn.functional as F
    run = Path(a.run_dir)
    if run.exists():
        raise SystemExit(f"出力先が在る: {run}")
    run.mkdir(parents=True)
    torch.manual_seed(C.SEED)
    np.random.seed(C.SEED)
    tr, va = C.load(C.ANN / "sam_train.json"), val_rows()
    vids = C.videos_checked([r["stem"] for r in tr], "D-2 の学習", "train")
    C.videos_checked([r["stem"] for r in va], "D-2 の評価", "val")
    if a.smoke:
        tr, va = tr[::max(1, len(tr) // a.smoke)][:a.smoke], va[::10]
    model, proc = build()
    net = model.inst_interactive_predictor.model
    net.bf16_context.__exit__(None, None, None)      # 公式の code は作った時に autocast に入ったままにする。そのままだと、変換した重みの控えが更新の後も使われる
    train = {k: p for k, p in net.named_parameters() if k.startswith(("sam_prompt_encoder.", "sam_mask_decoder.")) or k == "no_mem_embed"}
    for p in train.values():
        p.requires_grad_(True)
    nd = [p for k, p in train.items() if p.ndim < 2 or k == "no_mem_embed"]
    opt = torch.optim.AdamW([{"params": [p for k, p in train.items() if p.ndim >= 2 and k != "no_mem_embed"]}, {"params": nd, "weight_decay": 0.0}], lr=LR, weight_decay=WD)
    dl = torch.utils.data.DataLoader(DS(tr), batch_size=MICRO, shuffle=True, num_workers=a.workers, drop_last=True, collate_fn=lambda b: b, persistent_workers=True)
    total = EPOCHS * len(dl)
    sch = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / WARM) * (0.1 + 0.9 * 0.5 * (1 + np.cos(np.pi * min(s / total, 1)))))
    commit = subprocess.run(["git", "-C", str(C.PROJ), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    cfg = {"task_id": C.TASK, "candidate": "D-2", "lr": LR, "weight_decay": WD, "clip": CLIP, "epochs": EPOCHS, "frames_per_step": MICRO, "warmup": WARM, "loss": {"focal": FOCAL, "dice": DICE, "iou_l1": IOU}, "box_noise": "標準偏差 0.1 × 辺、上限 20 画素", "flip": 0.5,
           "trained_parameters": sum(p.numel() for p in train.values()), "all_parameters": sum(p.numel() for p in model.parameters()), "train_frames": len(tr), "train_boxes": sum(len(r["rows"]) for r in tr), "train_videos": vids, "val_boxes": sum(len(r["rows"]) for r in va),
           "seed": C.SEED, "git_commit": commit, "ann_sha256": C.sha256(C.ANN / "sam_train.json"), "torch": torch.__version__, "host": os.uname().nodename, "smoke": a.smoke, "select": "val の人の bounding box を渡したときの平均 IoU"}
    C.write_json(run / "config.json", cfg)
    (run / "command.sh").write_text(" ".join([sys.executable, *sys.argv]) + "\n")
    (run / "git_commit.txt").write_text(commit + "\n")
    t0 = time.time()
    v0, n = evaluate(model, proc, va)
    hist = [{"epoch": 0, "val_mean_iou": v0, "val_boxes": n}]
    print("epoch 0", hist, flush=True)
    best = -1.0
    for ep in range(1, EPOCHS + 1):
        net.sam_mask_decoder.train()
        net.sam_prompt_encoder.train()
        t, tot, ti, k = time.time(), 0.0, 0.0, 0
        for batch in dl:
            x = torch.stack([proc.transform(b[0].cuda(non_blocking=True)) for b in batch])
            with torch.autocast("cuda", dtype=torch.bfloat16):
                fe = features(model, x)
                idx = torch.cat([torch.full((len(b[2]),), i) for i, b in enumerate(batch)]).cuda()
                bx = torch.cat([b[2] for b in batch]).cuda() / torch.tensor([C.W, C.H, C.W, C.H]).cuda() * 1008
                lab = torch.tensor([[2, 3]], dtype=torch.int, device="cuda").repeat(len(bx), 1)
                sp, de = net.sam_prompt_encoder(points=(bx.reshape(-1, 2, 2), lab), boxes=None, masks=None)
                m, q, _, _ = net.sam_mask_decoder.predict_masks(image_embeddings=fe[2][idx], image_pe=net.sam_prompt_encoder.get_dense_pe(), sparse_prompt_embeddings=sp, dense_prompt_embeddings=de, repeat_image=False, high_res_features=[fe[0][idx], fe[1][idx]])
            g = torch.cat([F.interpolate(b[1].cuda(non_blocking=True)[None].float(), size=(1008, 1008), mode="bilinear", align_corners=False)[0] > 0.5 for b in batch])
            loss, iou = loss_fn(m, q, g)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(train.values(), CLIP)
            opt.step()
            sch.step()
            tot, ti, k = tot + float(loss), ti + iou, k + 1
            if k % 200 == 0 or (a.smoke and k % 20 == 0):
                print(f"ep {ep} {k}/{len(dl)} loss {tot / k:.4f} iou {ti / k:.4f} {(time.time() - t) / k:.3f} s/it {torch.cuda.max_memory_allocated() / 2**30:.1f} GiB", flush=True)
        net.eval()
        te = time.time()
        v, n = evaluate(model, proc, va)
        hist.append({"epoch": ep, "loss": tot / k, "train_iou": ti / k, "val_mean_iou": v, "train_seconds": te - t, "val_seconds": time.time() - te, "time": time.strftime("%Y-%m-%d %H:%M:%S %z")})
        C.write_json(run / "history.json", hist)
        sd = {"state_dict": {kk: p.detach().cpu() for kk, p in train.items()}, "epoch": ep}
        torch.save(sd, run / "last.pth")
        if v > best:
            best = v
            torch.save(sd, run / "best.pth")
        print(hist[-1], flush=True)
        if a.smoke:
            break
    b = max(hist[1:], key=lambda h: h["val_mean_iou"])
    C.write_json(run / "metrics.json", {"task_id": C.TASK, "best_epoch": b["epoch"], "best_val_mean_iou": b["val_mean_iou"], "last_epoch": hist[-1]["epoch"], "last_val_mean_iou": hist[-1]["val_mean_iou"], "untrained_val_mean_iou": v0, "elapsed_seconds": time.time() - t0,
                                        "peak_alloc_bytes": int(torch.cuda.max_memory_allocated()), "best_sha256": C.sha256(run / "best.pth"), "last_sha256": C.sha256(run / "last.pth")})
    print("DONE", (run / "metrics.json").read_text(), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prompts", "run", "collect", "d2train"])
    ap.add_argument("--det-run", nargs="*", default=[])
    ap.add_argument("--prompts")
    ap.add_argument("--out")
    ap.add_argument("--report")
    ap.add_argument("--weights")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--sam", nargs="*", default=[])
    ap.add_argument("--out-dir")
    ap.add_argument("--tag", default="D1")
    ap.add_argument("--run-dir")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--smoke", type=int, default=0)
    a = ap.parse_args()
    {"prompts": cmd_prompts, "run": cmd_run, "collect": cmd_collect, "d2train": cmd_d2train}[a.cmd](a)


if __name__ == "__main__":
    main()
