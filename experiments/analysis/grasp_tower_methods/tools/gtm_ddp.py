"""1 本の学習を、同じ台の 2 枚の GPU に分けて速く回す（利用者の指示、2026-12-20。G-13 に使う）。本体の .venv。

    gtm_ddp.py launch <train|check|bench> --cond G13 ...      2 つの process を、GPU 0 と 1 に 1 つずつ起こす（引数は gtm_tower.py の train・trial と同じ）

1 枚のときと同じ計算になるように分ける:
- 1 回の更新は、どちらも「2 枚ずつ 4 回（batch 8）の勾配の平均」。4 回のうち、0・2 回目を GPU 0、1・3 回目を GPU 1 が計算し、重みの更新の前に勾配を足し合わせる
- フレームの並びも、取り出しの乱数（反転・切り取り・色）も 1 枚のときと同じ（同じ worker が同じ回を受け持つ）。loss の正規化も、1 枚のときと同じ 2 枚ごと（GPU をまたいで平均しない）
- 違うのは、drop path と、loss を測る点の抽選の乱数の列だけ（GPU ごとに別の列になる。1 枚の学習を別の seed で回すのと同じ種類の違い）
- val は、フレームを半分ずつ通し、予測を 1 つに集めてから、同じ計算で 1 度だけ採点する
学習の loop・停止規則・記録は、1 枚のときと同じ関数（ght15_tower.cmd_train）をそのまま使う。

3 枚に分ける（環境変数 GTM_WORLD=3。hinton 用、利用者の指示、2026-12-21）: 0〜2 回目を GPU 0〜2 に 1 つずつ、3 回目の 2 枚は GPU 0 と 1 に 1 枚ずつ分ける。
分けた 1 枚ずつの loss は、2 枚まとめて計算したときの分母（正解の数、クラスの重みの和）に直してから足すので、勾配は 2 枚まとめたときと同じ式になる。"""
from __future__ import annotations

import os
import pickle
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
WORLD = int(os.environ.get("GTM_WORLD", "2"))
ACCUM = 4                                                             # 1 回の更新 = 2 枚ずつ 4 回


def launch(argv):
    """同じ引数で GPU の数だけ起こす。1 つが落ちたら、残りも止める。"""
    env = {**os.environ, "MASTER_ADDR": "127.0.0.1", "MASTER_PORT": os.environ.get("GTM_PORT", "29617"), "WORLD_SIZE": str(WORLD), "NCCL_P2P_DISABLE": os.environ.get("NCCL_P2P_DISABLE", "1")}
    ps = [subprocess.Popen([sys.executable, __file__, *argv], env={**env, "RANK": str(r), "CUDA_VISIBLE_DEVICES": str(r)}) for r in range(WORLD)]
    while True:
        rc = [p.poll() for p in ps]
        if all(c is not None for c in rc):
            sys.exit(max(abs(c) for c in rc))
        if any(c not in (None, 0) for c in rc):
            for p in ps:
                if p.poll() is None:
                    p.terminate()
        time.sleep(2)


def mine(k, rank, train):
    """k 回目の組を受け持つか。3 枚のときは、学習の 4 回に 1 回を GPU 0 と 1 で分け合う。"""
    if WORLD == 3 and train:
        return k % ACCUM == rank or (k % ACCUM == 3 and rank < 2)
    return k % WORLD == rank


def halve(model, x, s, i):
    """2 枚の組から i 枚目だけを取り出し、loss に掛ける値（自分の分母 ÷ 2 枚まとめたときの分母）を返す。"""
    head = model.panoptic_head
    gts = head.preprocess_gt([q.gt_instances for q in s], [q.gt_sem_seg if "gt_sem_seg" in q else None for q in s])
    w = x.new_tensor(head.class_weight, dtype=x.dtype)
    n = [len(g.labels) for g in gts]
    c = [float(w[g.labels].sum()) + (head.num_queries - len(g.labels)) * float(w[-1]) for g in gts]
    m = max(n[i], 1) / max(sum(n), 1)
    return x[i:i + 1], s[i:i + 1], {"loss_cls": c[i] / sum(c), "loss_mask": m, "loss_dice": m}


def weighted(d, w):
    return {k: v * w[k.split(".")[-1]] for k, v in d.items()}


def setup_ranks():
    import gtm_tower as T
    import mmengine.optim as MO
    import torch
    import torch.distributed as D
    from mmdet.models.dense_heads import mask2former_head, maskformer_head
    rank = int(os.environ["RANK"])
    D.init_process_group("nccl", rank=rank, world_size=WORLD)
    for m in (mask2former_head, maskformer_head):
        m.reduce_mean = lambda x: x                                   # 正規化は 1 枚のときと同じ（自分の 2 枚だけで割る）
    if rank:
        os.environ.pop("WANDB_API_KEY", None)                         # 記録は GPU 0 の process だけが残す
    Loader = torch.utils.data.DataLoader

    class Mine:
        """自分の番の組だけ番号を出し、相手の番では空の組を出す（並びと数は 1 枚のときと同じ）。"""

        def __init__(self, base, keep_empty):
            self.base, self.keep = base, keep_empty

        def __iter__(self):
            for k, b in enumerate(self.base):
                if mine(k, rank, self.keep):
                    yield b
                elif self.keep:
                    yield []

        def __len__(self):
            return len(self.base) if self.keep else len(range(rank, len(self.base), WORLD))

    class Split(Loader):
        def __init__(self, ds, batch_size=1, shuffle=False, drop_last=False, generator=None, **k):
            S = torch.utils.data
            sm = S.RandomSampler(ds, generator=generator) if shuffle else S.SequentialSampler(ds)
            super().__init__(ds, batch_sampler=Mine(S.BatchSampler(sm, batch_size, drop_last), shuffle), generator=generator, **k)
    torch.utils.data.DataLoader = Split
    build, opt, one = T.build, MO.build_optim_wrapper, T.one_input
    state = {"last": 0.0, "k": 0, "w": None}
    dummy = torch.zeros((), device="cuda", requires_grad=True)

    def new_build(*a, **k):
        model, cfg, rep = build(*a, **k)
        for p in model.parameters():                                  # 2 つの process の最初の重みが同じことを確かめる
            q = p.detach().clone()
            D.broadcast(q, 0)
            if not torch.equal(p.detach(), q):
                raise RuntimeError("2 つの process の最初の重みが違う")
        inner, parse = model.loss, model.parse_losses

        def loss(x, s):
            if x is None:
                return {"loss": dummy * 0 + state["last"]}
            return weighted(inner(x, s), state["w"]) if state["w"] else inner(x, s)

        def parse_losses(d):
            v, logs = parse(d)
            if state["w"]:                                            # 半分の組は、勾配だけを使い、記録の loss は自分の 1 つ前の組の値にする
                return v + (state["last"] - v).detach(), logs
            state["last"] = float(v)
            return v, logs
        model.loss, model.parse_losses = loss, parse_losses
        rep["gtm_ddp"] = {"world": WORLD, "backend": "nccl", "p2p_disabled": os.environ.get("NCCL_P2P_DISABLE")}
        return model, cfg, rep
    T.build = new_build
    T.G.build_model = lambda arch, n, in_ch=3, load=True: T.build(load)
    T.one_input = lambda model, batch, training: one(model, batch, training) if batch else (None, None)

    def to_inputs(model, batch, training):
        x, s = T_to(model, batch, training) if batch else (None, None)
        if training and WORLD == 3:
            k, state["w"] = state["k"], None
            state["k"] += 1
            if batch and k % ACCUM == 3:
                x, s, state["w"] = halve(model, x, s, rank)
        return x, s
    T_to = T.to_inputs
    T.to_inputs = T.G.to_inputs = to_inputs

    def new_opt(model, cfg):
        w = opt(model, cfg)
        ps = [p for p in model.parameters() if p.requires_grad]
        step = w.step

        def reduced(**k):
            for p in ps:
                if p.grad is None:
                    p.grad = torch.zeros_like(p)
            buf = torch.cat([p.grad.flatten() for p in ps])
            D.all_reduce(buf)                                         # 足し算。1/4 は optim wrapper が掛けている
            i = 0
            for p in ps:
                p.grad.copy_(buf[i:i + p.numel()].view_as(p))
                i += p.numel()
            step(**k)
        w.step = reduced
        torch.cuda.manual_seed(int(T.AUX.get("seed", 42)) + 1000 * rank)
        return w
    MO.build_optim_wrapper = new_opt
    inner_eval, zoom = T._evaluate, T.evaluate_zoom

    def gathered(f):
        def g(model, ld, gt_path, tower, limit=None, **k):
            t0 = time.monotonic()
            r = f(model, ld, gt_path, tower, limit=limit, **k)
            part = T.C.GT / f"ddp_tmp/{os.environ['MASTER_PORT']}_{rank}.pkl"
            part.parent.mkdir(parents=True, exist_ok=True)
            part.write_bytes(pickle.dumps((r["_results"], r["_img_ids"])))
            D.barrier()
            box = [None]
            if rank == 0:
                res, ids = {q: list(v) for q, v in r["_results"].items()}, list(r["_img_ids"])
                for o in range(1, WORLD):
                    a, b = pickle.loads(part.with_name(f"{os.environ['MASTER_PORT']}_{o}.pkl").read_bytes())
                    ids += b
                    for q, v in a.items():
                        res[q] += v
                sets = {"main": [c - 1 for c in tower["main"]], "aux": [c - 1 for c in tower["aux"]]}
                out = {"n_images": len(ids), "n_pred": sum(len(v) for q, v in res.items() if q != "full_only"), "infer_seconds": r["infer_seconds"], **T.score({q: res[q] for q in sets}, ids, gt_path, sets)}
                if "full_only" in res:
                    out["full_only_mAP"] = T.score({"main": res["full_only"]}, ids, gt_path, {"main": sets["main"]})["main_mAP"]
                out["segm_mAP"] = out["main_mAP"]
                out["eval_seconds"] = time.monotonic() - t0 - r["infer_seconds"]
                box = [out]
                r = {**out, "_results": res, "_img_ids": ids}
            D.broadcast_object_list(box, 0)
            return r if rank == 0 else {**box[0], "_results": {}, "_img_ids": []}
        return g
    T._evaluate, T.evaluate_zoom = gathered(inner_eval), gathered(zoom)
    if rank:                                                          # GPU 1 の process の記録と重みは、仮の置き場に書く
        d = T.C.GT / ("ddp_tmp" if rank == 1 else f"ddp_tmp/rank{rank}")
        T.C.RUNS, T.C.CKPT = d / "runs", d / "ckpt"
    return T, rank


def check(T, rank, a, cond):
    """同じ 8 枚から作った勾配を、1 枚で計算したものと 2 枚に分けて計算したもので比べる。乱数は回ごとに同じ値に固定する。"""
    import mmengine.optim as MO
    import torch
    import torch.distributed as D
    from grasppilot.g5_train import patch_msda_bf16
    patch_msda_bf16()
    model, cfg, _ = T.build()
    model.train()
    ld, _ = T.loader(cond, True, 2, 4, limit=400, override=a.hand_override)
    S = torch.utils.data
    ds = ld.dataset
    g = torch.Generator()
    g.manual_seed(7)
    items = [[ds[i] for i in b] for _, b in zip(range(4), S.BatchSampler(S.RandomSampler(ds, generator=g), 2, True))] if rank == 0 else None
    box = [items]
    D.broadcast_object_list(box, 0)
    items = box[0]
    ps = [p for p in model.parameters() if p.requires_grad]

    def grads(mine):
        model.zero_grad(set_to_none=True)
        for k in mine:
            torch.cuda.manual_seed(100 + k)
            x, s = T.to_inputs(model, items[k], True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                d = model.loss(x, s)
            (model.parse_losses(d)[0] / 4).backward()
        return torch.cat([(p.grad if p.grad is not None else torch.zeros_like(p)).flatten() for p in ps])
    one, again = grads(range(4)), grads(range(4))
    part = grads(range(rank, 4, WORLD))
    both = part.clone()
    D.all_reduce(both)
    rel = lambda x, y: float((x - y).norm() / y.norm())  # noqa: E731
    r = {"task_id": T.C.TASK, "cond": a.cond, "written_at": T.C.now(), "host": os.uname().nodename, "grad_norm": float(one.norm()), "two_gpus_vs_one": rel(both, one), "one_vs_one_again": rel(again, one), "control_half_only_vs_one": rel(part * 2, one),
         "cos": float(torch.nn.functional.cosine_similarity(both, one, 0))}
    if rank == 0:
        T.C.write_json(a.out, r)
        print("[ddp check]", r, flush=True)
    del MO


def check3(T, rank, a, cond):
    """3 枚に分けた勾配を、1 枚で 2 枚ずつ計算したものと比べる。点の抽選をどの mask でも同じ点に、drop path を無しに固定し、fp32・640 px で計算する（分け方の式だけを見るため）。"""
    import torch
    import torch.distributed as D
    T.G.LSJ.update(scale=(640, 640), crop_size=(640, 640))
    model, _, _ = T.build()
    model.train()
    for m in model.modules():
        if hasattr(m, "drop_prob"):
            m.drop_prob = 0.0
    one = torch.rand

    def fixed(*size, device=None, **k):
        size = tuple(size[0]) if isinstance(size[0], (tuple, list, torch.Size)) else size
        return one(size[-2:], generator=torch.Generator().manual_seed(3)).to(device or "cpu").expand(size).clone()
    torch.rand = fixed
    ds = T.loader(cond, True, 2, 0, limit=400)[0].dataset
    g = torch.Generator()
    g.manual_seed(7)
    items = [[ds[i] for i in b] for _, b in zip(range(ACCUM), torch.utils.data.BatchSampler(torch.utils.data.RandomSampler(ds, generator=g), 2, True))] if rank == 0 else None
    box = [items]
    D.broadcast_object_list(box, 0)
    items = box[0]
    ps = [p for p in model.parameters() if p.requires_grad]
    T_to, inner = T._to_inputs, model.loss

    def grads(split, plain=False):
        model.zero_grad(set_to_none=True)
        for k in range(ACCUM):
            if split and not mine(k, rank, True):
                continue
            x, s = T_to(model, items[k], True)
            w = None
            if split and k == 3:
                x, s, w = halve(model, x, s, rank)
                w = dict.fromkeys(w, 0.5) if plain else w
            d = inner(x, s)
            (sum((weighted(d, w) if w else d).values()) / ACCUM).backward()
        return torch.cat([(p.grad if p.grad is not None else torch.zeros_like(p)).flatten() for p in ps])
    ref, again, part, naive = grads(False), grads(False), grads(True), grads(True, True)
    for t in (part, naive):
        D.all_reduce(t)
    rel = lambda x, y: float((x - y).norm() / y.norm())  # noqa: E731
    r = {"task_id": T.C.TASK, "cond": a.cond, "written_at": T.C.now(), "host": os.uname().nodename, "world": WORLD, "n_gt": [[len(q[2][1]) for q in b] for b in items], "grad_norm": float(ref.norm()),
         "three_gpus_vs_one": rel(part, ref), "one_vs_one_again": rel(again, ref), "control_plain_half_vs_one": rel(naive, ref), "note": "fp32、640 px、点の抽選は固定、drop path なし"}
    if rank == 0:
        T.C.write_json(a.out, r)
        print("[ddp check3]", r, flush=True)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("train", "check", "bench"))
    ap.add_argument("--cond", required=True)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--host-tag", default="")
    ap.add_argument("--updates", type=int, default=25)
    ap.add_argument("--val-frames", type=int, default=60)
    ap.add_argument("--out", default="")
    ap.add_argument("--hand-override", default="")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--smoke-steps", type=int, default=4)
    ap.add_argument("--smoke-val", type=int, default=10)
    a = ap.parse_args()
    T, rank = setup_ranks()
    extra = T.C.load(T.C.REC / "g13.json")["conds"] if a.cond not in T.K.CONDS else None
    cond = T.K.resolve(a.cond, extra)
    if WORLD == 3 and cond["res"] == "zoom":
        raise SystemExit("3 枚に分けるのは、拡大の条件（crop も 1 組に入る）には対応していない")
    T.setup(cond)
    if a.cmd == "check":
        (check3 if WORLD == 3 else check)(T, rank, a, cond)
    elif a.cmd == "bench":
        a.out = a.out if rank == 0 else a.out + f".rank{rank}"
        T.cmd_trial(a, cond)
    else:
        T.cmd_train(a, cond)
    import torch.distributed as D
    D.barrier()
    D.destroy_process_group()


if __name__ == "__main__":
    if sys.argv[1] == "launch":
        launch(sys.argv[2:])
    main()
