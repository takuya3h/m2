"""工程認識（前後のフレームも見る TeCNO、八工程）に Qwen4 の6問の答えを足す試し。

手順は 12-09 の工程塔単独（origin/feat/dia-t2p-offline-test-bengio の to_train.py）と同じ。違いは入力だけ。
  A 画像の特徴だけ / B 特徴＋答え / C 特徴＋同じ動画の中で入れ替えた答え / D 答えだけ
  （速さを揃えた比べ直し用: Z 特徴＋全部0 / N 特徴＋でたらめな答え）
学習の速さは seed 42 の検証用で決める。train は test を読まない。test を読むのは score だけ。

    .venv-vlm/bin/python scripts/phase_six_answers.py train --arm B --mult 3 --seed 42
"""
import argparse, csv, json, math, os, random, time
from pathlib import Path

os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

ROOT = Path(__file__).resolve().parents[4]
S1 = Path("/home/ubuntu/slocal2/stage2pilot_store/qwen4_answers_into_ptower")
OUT = S1 / "phase_six_answers"
CACHE = Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-18-stage2-pilot-folda/efros_ptower/data/processed/stage1_features/p15ctl_coco_lr0.0001_foldA_seed42/all_gap.npz")
MANIFEST = S1 / "handoff/phase_manifest"
ANSWERS = S1 / "handoff"
Q = {"touch": 5, "spread": 3, "motion": 5, "threads": 4, "open": 6, "other": 4}
PHASES = ["anesthesia", "closure", "design", "dissection", "dressing", "hemostasis", "incision", "irrigation"]
ARMS = ("A", "B", "C", "D")
SEEDS = (42, 123, 456, 789, 1024)
MULTS = (1 / 3, 1.0, 3.0, 10.0, 30.0)
IGNORE = -100
EPOCHS, WARMUP, LR, WD, SMOOTH = 50, 2, 5e-4, 0.01, 0.3


class Layer(nn.Module):
    def __init__(self, d, c):
        super().__init__()
        self.d = d
        self.conv_dilated = nn.Conv1d(c, c, 3, dilation=d)
        self.conv_1x1 = nn.Conv1d(c, c, 1)
        self.dropout = nn.Dropout(0.5)

    def forward(self, x):
        return x + self.dropout(self.conv_1x1(F.relu(self.conv_dilated(F.pad(x, (self.d, self.d))))))


class Stage(nn.Module):
    def __init__(self, in_dim, classes, c=64, n=8):
        super().__init__()
        self.conv_in = nn.Conv1d(in_dim, c, 1)
        self.layers = nn.ModuleList([Layer(2 ** i, c) for i in range(n)])
        self.conv_out = nn.Conv1d(c, classes, 1)

    def forward(self, x):
        x = self.conv_in(x)
        for layer in self.layers:
            x = layer(x)
        return self.conv_out(x)


class TeCNO(nn.Module):
    def __init__(self, in_dim, classes):
        super().__init__()
        self.stage1, self.stage2 = Stage(in_dim, classes), Stage(classes, classes)

    def forward(self, x):
        a = self.stage1(x)
        return [a, self.stage2(F.softmax(a, 1))]


def load(parts, arm):
    """動画ごとの (動画, フレーム名, 入力 (T, 次元), 正解)。答えの無い disinfection の11枚は全部0の列。"""
    answers = {}
    for name in ["qwen4_6q_test.csv"] if parts == ["test"] else ["qwen4_6q_full.csv"]:
        for r in csv.DictReader(open(ANSWERS / name, encoding="utf-8-sig")):
            answers[r["frame_id"]] = np.concatenate([np.eye(n, dtype=np.float32)[int(r[q]) - 1] for q, n in Q.items()])
    with np.load(CACHE) as z:
        row = {str(f): i for i, f in enumerate(z["frame_ids"])}
        features = z["features"]
    result = {}
    for part in parts:
        clips = json.loads((MANIFEST / f"{part}.json").read_text())["clips"]
        result[part] = []
        for video in sorted({c["video"] for c in clips}):
            fr = [f for c in sorted((c for c in clips if c["video"] == video), key=lambda c: int(c["clip_id"].split("_")[1]))
                  for f in c["frames"]]
            ids = [f["frame"] for f in fr]
            missing = [f["frame"] for f in fr if f["frame"] not in answers]
            assert all(f["phase"] == "disinfection" for f in fr if f["frame"] in set(missing)), missing[:3]
            y = np.array([PHASES.index(f["phase"]) if f["phase"] in PHASES else IGNORE for f in fr])
            a = np.stack([answers.get(i, np.zeros(27, np.float32)) for i in ids])
            if arm == "C":   # 答えのあるフレームどうしで、6問を一組のまま入れ替える
                has = np.flatnonzero([i in answers for i in ids])
                a[has] = a[np.random.default_rng(1000 + int(video)).permutation(has)]
            if arm == "Z":   # 答えの場所を全部0にする
                a[:] = 0
            if arm == "N":   # 答えの場所にでたらめな番号を入れる
                rng = np.random.default_rng(2000 + int(video))
                a = np.concatenate([np.eye(n, dtype=np.float32)[rng.integers(0, n, len(ids))] for n in Q.values()], 1) * a.any(1, keepdims=True)
            x = np.stack([features[row[i]] for i in ids])
            x = {"A": x, "D": a}.get(arm, np.concatenate([x, a], 1))
            result[part].append((video, ids, torch.from_numpy(x).cuda(), torch.from_numpy(y).cuda()))
    return result


def scores(pred, y):
    pred, y = pred[y != IGNORE], y[y != IGNORE]
    per = {}
    for i, p in enumerate(PHASES):
        if (y == i).any():
            tp = int(((pred == i) & (y == i)).sum())
            per[p] = {"jaccard": tp / int(((pred == i) | (y == i)).sum()), "recall": tp / int((y == i).sum()),
                      "precision": tp / max(1, int((pred == i).sum())), "n": int((y == i).sum())}
    return {"macro_jaccard": float(np.mean([v["jaccard"] for v in per.values()])),
            "accuracy": float((pred == y).mean()), "per_class": per}


@torch.no_grad()
def predict(model, data):
    model.eval()
    return {v: torch.softmax(model(x.T[None])[-1][0], 0).T.cpu().numpy() for v, _, x, _ in data}


def evaluate(model, data):
    p = predict(model, data)
    return scores(np.concatenate([p[v].argmax(1) for v, *_ in data]), np.concatenate([d[3].cpu().numpy() for d in data]))


def run_dir(arm, mult, seed):
    return OUT / "runs" / f"{arm}_m{mult:.3g}_s{seed}"


def train(arm, mult, seed):
    out = run_dir(arm, mult, seed)
    if (out / "metrics.json").exists():
        return
    out.mkdir(parents=True, exist_ok=True)
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    torch.backends.cudnn.benchmark = False
    torch.use_deterministic_algorithms(True)
    data = load(["train", "val"], arm)
    assert not {d[0] for p in data.values() for d in p} & {"04", "05", "07"}
    ys = np.concatenate([d[3].cpu().numpy() for d in data["train"]])
    counts = np.bincount(ys[ys != IGNORE], minlength=len(PHASES))
    weights = 1 / counts
    weights /= weights.mean()
    model = TeCNO(data["train"][0][2].shape[1], len(PHASES)).cuda()
    opt = torch.optim.AdamW(model.parameters(), lr=LR * mult, weight_decay=WD)
    sched = torch.optim.lr_scheduler.SequentialLR(opt, [
        torch.optim.lr_scheduler.LinearLR(opt, start_factor=0.5, total_iters=WARMUP),
        torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOCHS - WARMUP)], [WARMUP])
    ce = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device="cuda"), ignore_index=IGNORE)
    start, history, best = time.monotonic(), [], None
    for epoch in range(EPOCHS + 1):
        total = 0.0
        if epoch:
            model.train()
            order = list(range(len(data["train"])))
            random.shuffle(order)
            for i in order:
                _, _, x, y = data["train"][i]
                outs = model(x.T[None])
                loss = sum(ce(o[0].T, y) for o in outs)
                for o in outs:
                    logp = F.log_softmax(o, 1)
                    loss = loss + SMOOTH * F.mse_loss(logp[:, :, 1:], logp[:, :, :-1].detach(), reduction="none").clamp(max=16).mean()
                assert torch.isfinite(loss)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
                total += float(loss)
            sched.step()
        val = evaluate(model, data["val"])
        history.append({"epoch": epoch, "loss": total / len(data["train"]), "val": val["macro_jaccard"], "accuracy": val["accuracy"]})
        if best is None or round(val["macro_jaccard"], 4) > round(best["val"]["macro_jaccard"], 4):
            best = {"epoch": epoch, "val": val}
            torch.save(model.state_dict(), out / "best.pth")
    (out / "history.json").write_text(json.dumps(history))
    (out / "metrics.json").write_text(json.dumps({"arm": arm, "mult": mult, "lr": LR * mult, "seed": seed, "in_dim": model.stage1.conv_in.in_channels,
        "counts": counts.tolist(), "seconds": time.monotonic() - start, **best}, indent=1))
    print(f"DONE {out.name} epoch {best['epoch']} val {best['val']['macro_jaccard']:.4f} acc {best['val']['accuracy']:.4f} {time.monotonic() - start:.0f}秒", flush=True)


def choose():
    """seed 42 の検証用が一番高い速さ（同点は小さい方）。"""
    result = {}
    for arm in ARMS:
        v = {m: json.loads((run_dir(arm, m, 42) / "metrics.json").read_text())["val"]["macro_jaccard"] for m in MULTS}
        result[arm] = {"mult": max(MULTS, key=lambda m: (round(v[m], 4), -m)), "val": {f"{m:.3g}": v[m] for m in MULTS}}
    (OUT / "choice.json").write_text(json.dumps(result, indent=1))
    return result


def score():
    """選び終わった20本だけを test に通す。"""
    choice = json.loads((OUT / "choice.json").read_text())
    result = {}
    for arm in ARMS:
        data = load(["test"], arm)["test"]
        assert sum(len(d[1]) for d in data) == 4265
        for seed in SEEDS:
            out = run_dir(arm, choice[arm]["mult"], seed)
            model = TeCNO(data[0][2].shape[1], len(PHASES)).cuda()
            model.load_state_dict(torch.load(out / "best.pth"))
            probs = predict(model, data)
            np.savez(out / "test_probs.npz", **probs)
            y = {d[0]: d[3].cpu().numpy() for d in data}
            r = scores(np.concatenate([probs[v].argmax(1) for v in y]), np.concatenate(list(y.values())))
            r["per_video"] = {v: scores(probs[v].argmax(1), y[v]) for v in y}
            r["val"] = json.loads((out / "metrics.json").read_text())["val"]
            result[f"{arm}_{seed}"] = r
    (OUT / "test_scores.json").write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["train", "sweep", "seeds", "score"])
    ap.add_argument("--arm", choices=ARMS)
    ap.add_argument("--mult", type=float)
    ap.add_argument("--seed", type=int)
    a = ap.parse_args()
    if a.action == "train":
        train(a.arm, a.mult, a.seed)
    elif a.action == "sweep":
        for m in MULTS:
            train(a.arm, m, 42)
    elif a.action == "seeds":
        for s in SEEDS:
            train(a.arm, json.loads((OUT / "choice.json").read_text())[a.arm]["mult"], s)
    else:
        score()
