"""Qwen4 の6問の答えを offline TeCNO に入れる type × scope の比較（計画は data/processed/phase_six_iface/plan.md）。

tower・data・signal の前処理・arm・評価を固定し、type（film / concat / branch / logit_corr / stack_lr）と
scope（W1 / W2 / W3）だけを変える。全 run は同じ seed の tower 単独の checkpoint から出発する（NN は zero-init）。
train・select は test（04・05・07）を読まない。test を読むのは score だけで、selection.json が無ければ動かない。

    .venv-vlm/bin/python scripts/phase_six_iface.py tower --shard 0/10
    .venv-vlm/bin/python scripts/phase_six_iface.py work --stage lr --shard 0/16
    .venv-vlm/bin/python scripts/phase_six_iface.py pick        # learning rate の倍率を選ぶ
    .venv-vlm/bin/python scripts/phase_six_iface.py work --stage seeds --shard 0/16
    .venv-vlm/bin/python scripts/phase_six_iface.py select
    .venv-vlm/bin/python scripts/phase_six_iface.py score --shard 0/16
"""
import argparse, csv, hashlib, json, os, random, time
from pathlib import Path

os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

import phase_six_answers as A
from phase_six_answers import IGNORE, PHASES, Q, TeCNO, scores
from scipy import stats as scipy_stats

OUT = A.S1 / "run_out"
HALF_CACHE = {
    "H1": Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-18-stage2-pilot-folda/cf_ptower/H1/all_gap.npz"),
    "H2": Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-18-stage2-pilot-folda/cf_ptower/H2/all_gap.npz"),
}
HALF = {"H1": ("01", "06", "11", "12", "15"), "H2": ("02", "03", "08", "13", "14")}
TEST = {"04", "05", "07"}
SEEDS = (42, 123, 456, 789, 1024, 1, 2, 3, 4, 5)
RECHECK = tuple(range(11, 21))
MULTS = (1 / 3, 1.0, 3.0, 10.0, 30.0)
CS = (0.001, 0.003, 0.01, 0.03, 0.1)
TYPES, SCOPES = ("film", "concat", "branch", "logit_corr"), ("W1", "W2", "W3")
LOGIT_TYPES = ("branch", "logit_corr")
SHIFTS = ("shift25", "shift50", "shift75")
ARMS = ("empty", "pred", *SHIFTS, "hint")
PICK_ARMS = ("empty", "pred", *SHIFTS)
SIG, RADIUS, TOWER_MULT = 28, 4, 3.0
NOCF = [(t, s, "noCF") for t in TYPES for s in SCOPES]
CF = [(t, "W1", "CF") for t in LOGIT_TYPES]
STACK = [("stack_lr", "W1", "noCF"), ("stack_lr", "W1", "CF")]
ALL_CONFIGS = [
    ("film", "W1", "noCF"), ("film", "W2", "noCF"), ("film", "W3", "noCF"),
    ("concat", "W1", "noCF"), ("concat", "W2", "noCF"), ("concat", "W3", "noCF"),
    ("branch", "W1", "noCF"), ("branch", "W1", "CF"), ("branch", "W2", "noCF"), ("branch", "W3", "noCF"),
    ("logit_corr", "W1", "noCF"), ("logit_corr", "W1", "CF"), ("logit_corr", "W2", "noCF"), ("logit_corr", "W3", "noCF"),
    ("stack_lr", "W1", "noCF"), ("stack_lr", "W1", "CF"),
]
ALL_NN_CONFIGS = [c for c in ALL_CONFIGS if c[0] != "stack_lr"]


def name(config):
    return "_".join(config)


def seed_all(seed):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    torch.backends.cudnn.benchmark = False
    torch.use_deterministic_algorithms(True)


# ---------------------------------------------------------------- data

def videos(parts, cache=A.CACHE, allow_test=False, access_log=None):
    """動画ごとの dict。x は feature、clip は frame ごとの clip の番号、raw は平均を取る前の 28 次元（答えの無い frame は全部 0）。"""
    if not allow_test and "test" in parts:
        raise RuntimeError("test split read blocked: allow_test=False")
    answers = {}
    ans_files = (["qwen4_6q_test.csv"] if "test" in parts else []) + (["qwen4_6q_full.csv"] if set(parts) - {"test"} else [])
    for n in ans_files:
        if not allow_test and "test" in n:
            raise RuntimeError(f"test answer file read blocked: {n}")
        for r in csv.DictReader(open(A.ANSWERS / n, encoding="utf-8-sig")):
            if not allow_test and r["frame_id"].split("_")[0] in TEST:
                raise RuntimeError(f"test frame in answer CSV blocked: {r['frame_id']}")
            answers[r["frame_id"]] = np.concatenate([np.eye(k, dtype=np.float32)[int(r[q]) - 1] for q, k in Q.items()] + [np.ones(1, np.float32)])
    with np.load(cache) as z:
        row = {str(f): i for i, f in enumerate(z["frame_ids"])}
        features = z["features"]
    out = {}
    manifest_files = []
    loaded_videos = []
    loaded_frames = []
    for part in parts:
        mf = A.MANIFEST / f"{part}.json"
        if not allow_test and part == "test":
            raise RuntimeError(f"test manifest read blocked: {mf}")
        manifest_files.append(str(mf))
        clips = json.loads(mf.read_text())["clips"]
        out[part] = []
        for video in sorted({c["video"] for c in clips}):
            if not allow_test and video in TEST:
                raise RuntimeError(f"test video read blocked: {video}")
            cs = sorted((c for c in clips if c["video"] == video), key=lambda c: int(c["clip_id"].split("_")[1]))
            fr = [f for c in cs for f in c["frames"]]
            ids = [f["frame"] for f in fr]
            assert all(f["phase"] == "disinfection" for f in fr if f["frame"] not in answers)
            loaded_videos.append(video)
            loaded_frames.extend(ids)
            out[part].append({
                "video": video, "ids": ids, "clip": np.concatenate([np.full(len(c["frames"]), i) for i, c in enumerate(cs)]),
                "y": np.array([PHASES.index(f["phase"]) if f["phase"] in PHASES else IGNORE for f in fr]),
                "raw": np.stack([answers.get(i, np.zeros(SIG, np.float32)) for i in ids]),
                "x": torch.from_numpy(np.stack([features[row[i]] for i in ids])).cuda()})
    log_path = access_log if access_log is not None else (OUT / "access_log.jsonl")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
        "parts": list(parts),
        "allow_test": bool(allow_test),
        "cache": str(cache),
        "answer_files": [str(A.ANSWERS / n) for n in ans_files],
        "manifest_files": manifest_files,
        "videos": sorted(set(loaded_videos)),
        "n_frames": len(loaded_frames),
        "n_test_frames": sum(1 for fid in loaded_frames if fid.split("_")[0] in TEST),
    }
    with log_path.open("a", encoding="utf-8") as fp:
        fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return out


def smooth(raw, clip):
    """同じ clip の中で、前後 RADIUS frame と自分の平均（端はある frame だけ）。"""
    out = np.zeros_like(raw)
    for c in np.unique(clip):
        i = np.flatnonzero(clip == c)
        cum = np.concatenate([np.zeros((1, raw.shape[1]), np.float64), np.cumsum(raw[i], 0, dtype=np.float64)])
        lo, hi = np.clip(np.arange(len(i)) - RADIUS, 0, None), np.clip(np.arange(len(i)) + RADIUS + 1, None, len(i))
        out[i] = (cum[hi] - cum[lo]) / (hi - lo)[:, None]
    return out


def shifted(raw, frac):
    """答えのある frame どうしで、答えの列を時間方向に回す。"""
    has = np.flatnonzero(raw[:, -1] > 0)
    k = int(round(frac * len(has)))
    assert 0 < k < len(has)
    out = raw.copy()
    out[has] = raw[np.roll(has, k)]
    return out


def signal(v, arm):
    raw = v["raw"]
    if arm == "empty":
        raw = np.zeros_like(raw)
    elif arm in SHIFTS:
        raw = shifted(raw, int(arm[5:]) / 100)
    elif arm == "hint":   # 正解の phase を先頭の 8 次元に。残りは 0
        raw = np.zeros_like(raw)
        ok = v["y"] != IGNORE
        raw[np.flatnonzero(ok), v["y"][ok]] = 1
    else:
        assert arm == "pred"
    return torch.from_numpy(smooth(raw, v["clip"]).astype(np.float32)).cuda()


def weights_of(data):
    ys = np.concatenate([v["y"] for v in data])
    counts = np.bincount(ys[ys != IGNORE], minlength=len(PHASES))
    w = np.where(counts > 0, 1 / np.maximum(counts, 1), 0.0)   # その動画群に無い class は 0（half tower 用）
    w = w / w[counts > 0].mean()
    return counts, torch.tensor(w, dtype=torch.float32, device="cuda")


def loss_of(outs, y, ce):
    y = torch.as_tensor(y, device="cuda")
    loss = sum(ce(o[0].T, y) for o in outs)
    for o in outs:
        logp = F.log_softmax(o, 1)
        loss = loss + A.SMOOTH * F.mse_loss(logp[:, :, 1:], logp[:, :, :-1].detach(), reduction="none").clamp(max=16).mean()
    return loss


def evaluate(pred, data):
    return scores(np.concatenate(pred), np.concatenate([v["y"] for v in data]))


# ---------------------------------------------------------------- tower

def tower_dir(kind, seed):
    return OUT / "towers" / f"{kind}_s{seed}"


def train_tower(kind, seed):
    """tower 単独（kind = full）と half tower（H1・H2）。recipe は phase_six_answers.train の A・×3 と同じ。"""
    out = tower_dir(kind, seed)
    if (out / "metrics.json").exists():
        return
    out.mkdir(parents=True, exist_ok=True)
    seed_all(seed)
    cache = A.CACHE if kind == "full" else HALF_CACHE[kind]
    data = videos(["train", "val"], cache, allow_test=False)
    assert not {v["video"] for p in data.values() for v in p} & TEST
    held = [] if kind == "full" else [v for v in data["train"] if v["video"] not in HALF[kind]]
    train = [v for v in data["train"] if kind == "full" or v["video"] in HALF[kind]]
    assert len(train) == (10 if kind == "full" else 5) and len(held) == (0 if kind == "full" else 5)
    counts, w = weights_of(train)
    model = TeCNO(2048, len(PHASES)).cuda()
    opt = torch.optim.AdamW(model.parameters(), lr=A.LR * TOWER_MULT, weight_decay=A.WD)
    sched = torch.optim.lr_scheduler.SequentialLR(opt, [
        torch.optim.lr_scheduler.LinearLR(opt, start_factor=0.5, total_iters=A.WARMUP),
        torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=A.EPOCHS - A.WARMUP)], [A.WARMUP])
    ce = nn.CrossEntropyLoss(weight=w, ignore_index=IGNORE)
    start, history, best = time.monotonic(), [], None
    for epoch in range(A.EPOCHS + 1):
        if epoch:
            model.train()
            order = list(range(len(train)))
            random.shuffle(order)
            for i in order:
                loss = loss_of(model(train[i]["x"].T[None]), train[i]["y"], ce)
                assert torch.isfinite(loss)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
            sched.step()
        val = evaluate(tower_pred(model, data["val"]), data["val"])
        history.append({"epoch": epoch, "val": val["macro_jaccard"], "accuracy": val["accuracy"]})
        if best is None or round(val["macro_jaccard"], 4) > round(best["val"]["macro_jaccard"], 4):
            best = {"epoch": epoch, "val": val}
            torch.save(model.state_dict(), out / "best.pth")
    model.load_state_dict(torch.load(out / "best.pth"))
    model.eval()
    with torch.no_grad():   # val と、full は train（in-sample）、half は学習に使っていない 5 本（out-of-fold）の logit
        logits = {v["video"]: model(v["x"].T[None])[-1][0].T.cpu().numpy() for v in (train if kind == "full" else held) + data["val"]}
    np.savez(out / "logits.npz", **logits)
    extra = {}
    if held:
        extra["oof"] = evaluate([logits[v["video"]].argmax(1) for v in held], held)
        extra["oof_videos"] = [v["video"] for v in held]
    (out / "metrics.json").write_text(json.dumps({"kind": kind, "seed": seed, "train_videos": [v["video"] for v in train], "counts": counts.tolist(),
        "seconds": time.monotonic() - start, **best, **extra, "history": history}, indent=1))
    print(f"DONE tower {kind} s{seed} epoch {best['epoch']} val {best['val']['macro_jaccard']:.4f}", flush=True)


@torch.no_grad()
def tower_pred(model, data):
    model.eval()
    return [model(v["x"].T[None])[-1][0].argmax(0).cpu().numpy() for v in data]


def load_tower(seed):
    model = TeCNO(2048, len(PHASES)).cuda()
    model.load_state_dict(torch.load(tower_dir("full", seed) / "best.pth"))
    return model


# ---------------------------------------------------------------- interface

class BranchLayer(nn.Module):
    def __init__(self, d, c):
        super().__init__()
        self.d, self.conv_dilated, self.conv_1x1 = d, nn.Conv1d(c, c, 3, dilation=d), nn.Conv1d(c, c, 1)

    def forward(self, x):
        return x + self.conv_1x1(F.relu(self.conv_dilated(F.pad(x, (self.d, self.d)))))


class Iface(nn.Module):
    """tower に signal を入れる。最後の層は zero-init で、学習前の出力は tower 単独と一致する。"""

    def __init__(self, tower, kind, zero=True):
        super().__init__()
        self.tower, self.kind, c = tower, kind, len(PHASES)
        if kind == "film":
            self.mlp = nn.Sequential(nn.Linear(SIG, 64), nn.ReLU(inplace=True), nn.Linear(64, 2 * 2048))
            last = [self.mlp[-1].weight, self.mlp[-1].bias]
        elif kind == "concat":
            self.w = nn.Conv1d(SIG, 64, 1, bias=False)
            last = [self.w.weight]
        elif kind == "branch":
            self.inp = nn.Conv1d(SIG, 16, 1)
            self.layers = nn.Sequential(*[BranchLayer(2 ** i, 16) for i in range(4)])
            self.out = nn.Conv1d(16, c, 1)
            last = [self.out.weight, self.out.bias]
        else:
            assert kind == "logit_corr"
            self.w_in, self.w_p, self.w_out = nn.Linear(SIG, 32), nn.Linear(c, 32, bias=False), nn.Linear(32, c)
            last = [self.w_out.weight, self.w_out.bias]
        if zero:
            for p in last:
                nn.init.zeros_(p)

    def own(self):
        return [p for n, p in self.named_parameters() if not n.startswith("tower.")]

    def forward(self, x, s, logits=None):   # x (T, 2048), s (T, 28)。logits (T, 8) を渡すと tower を通さない
        if logits is None:
            if self.kind == "film":
                gb = self.mlp(s)
                x = (1.0 + gb[:, :2048]) * x + gb[:, 2048:]
            st = self.tower.stage1
            h = st.conv_in(x.T[None])
            if self.kind == "concat":
                h = h + self.w(s.T[None])
            for layer in st.layers:
                h = layer(h)
            a = st.conv_out(h)
            b = self.tower.stage2(F.softmax(a, 1))
        else:
            a, b = None, logits.T[None]
        if self.kind == "branch":
            b = b + self.out(self.layers(self.inp(s.T[None])))
        if self.kind == "logit_corr":
            b = b + self.w_out(F.gelu(self.w_in(s) + self.w_p(F.softmax(b[0].T, 1)))).T[None]
        return [b] if a is None else [a, b]


def set_scope(model, scope):
    model.train()
    model.tower.eval()
    for p in model.tower.parameters():
        p.requires_grad_(False)
    parts = {"W1": [], "W2": [model.tower.stage2], "W3": [model.tower]}[scope]
    for m in parts:
        m.train()
        for p in m.parameters():
            p.requires_grad_(True)
    return model.own() + [p for m in parts for p in m.parameters()]


def run_dir(config, arm, mult, seed):
    return OUT / "runs" / name(config) / f"{arm}_m{mult:.3g}_s{seed}"


def oof_logits(seed):
    z = {}
    for h in HALF:
        with np.load(tower_dir(h, seed) / "logits.npz") as f:
            z.update({v: f[v] for v in f.files if v not in HALF[h] and v not in ("09", "10")})
    assert sorted(z) == sorted(sum(HALF.values(), ()))
    return z


def full_logits(seed):
    with np.load(tower_dir("full", seed) / "logits.npz") as f:
        return {v: f[v] for v in f.files}


def train_iface(config, arm, mult, seed, data):
    kind, scope, cf = config
    out = run_dir(config, arm, mult, seed)
    if (out / "metrics.json").exists():
        return
    out.mkdir(parents=True, exist_ok=True)
    seed_all(seed)
    assert not {v["video"] for p in data.values() for v in p} & TEST
    model = Iface(load_tower(seed), kind).cuda()
    params = set_scope(model, scope)
    pre = kind in LOGIT_TYPES and scope == "W1"   # tower は固定で logit だけ読むので、先に logit を作っておく
    assert cf == "noCF" or pre
    lg = {}
    if pre:
        full = full_logits(seed)
        tr = oof_logits(seed) if cf == "CF" else full
        lg = {v["video"]: torch.from_numpy((tr if p == "train" else full)[v["video"]]).cuda() for p in data for v in data[p]}
    sig = {v["video"]: signal(v, arm) for p in data for v in data[p]}
    _, w = weights_of(data["train"])
    ce = nn.CrossEntropyLoss(weight=w, ignore_index=IGNORE)
    opt = torch.optim.AdamW(params, lr=A.LR * mult, weight_decay=A.WD)

    def forward(v):
        return model(v["x"], sig[v["video"]], lg.get(v["video"]))

    start, history, best, diverged = time.monotonic(), [], None, None
    for epoch in range(A.EPOCHS + 1):
        if epoch:
            set_scope(model, scope)
            order = list(range(len(data["train"])))
            random.shuffle(order)
            for i in order:
                v = data["train"][i]
                outs = forward(v)
                loss = loss_of(outs if scope != "W1" else outs[-1:], v["y"], ce)
                if not torch.isfinite(loss):   # 発散したらそこで止め、それまでの最良を使う
                    diverged = epoch
                    break
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
            if diverged:
                break
        model.eval()
        with torch.no_grad():
            val = evaluate([forward(v)[-1][0].argmax(0).cpu().numpy() for v in data["val"]], data["val"])
        history.append(round(val["macro_jaccard"], 6))
        if best is None or round(val["macro_jaccard"], 4) > round(best["val"]["macro_jaccard"], 4):
            best = {"epoch": epoch, "val": val}
            torch.save(model.state_dict() if scope != "W1" else {k: v for k, v in model.state_dict().items() if not k.startswith("tower.")}, out / "best.pth")
    (out / "metrics.json").write_text(json.dumps({"config": list(config), "arm": arm, "mult": mult, "seed": seed, "tower_val": history[0], "diverged": diverged,
        "seconds": time.monotonic() - start, **best, "history": history}))
    print(f"DONE {name(config)} {arm} m{mult:.3g} s{seed} epoch {best['epoch']} val {best['val']['macro_jaccard']:.4f} (tower {history[0]:.4f})", flush=True)


def load_iface(config, arm, mult, seed):
    model = Iface(load_tower(seed), config[0]).cuda()
    state = torch.load(run_dir(config, arm, mult, seed) / "best.pth")
    missing, unexpected = model.load_state_dict(state, strict=False)
    assert not unexpected and all(k.startswith("tower.") for k in missing) and (config[1] == "W1") == bool(missing)
    return model.eval()


# ---------------------------------------------------------------- stack_lr

def fit_lr(x, y, c):
    """multinomial logistic regression。sum(CE) + ||W||² / (2C)（intercept には penalty なし）。class weight なし。"""
    w = torch.zeros(x.shape[1], len(PHASES), dtype=torch.float64, device="cuda", requires_grad=True)
    b = torch.zeros(len(PHASES), dtype=torch.float64, device="cuda", requires_grad=True)
    opt = torch.optim.LBFGS([w, b], lr=1, max_iter=500, tolerance_grad=1e-9, tolerance_change=1e-12, history_size=20, line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad()
        loss = F.cross_entropy(x @ w + b, y, reduction="sum") + (w ** 2).sum() / (2 * c)
        loss.backward()
        return loss

    opt.step(closure)
    return w.detach(), b.detach()


def stack_inputs(data, logits, arm):
    """動画ごとの [tower の log-probability 8｜signal 28]（標準化の前）。"""
    return {v["video"]: np.concatenate([torch.log_softmax(torch.from_numpy(logits[v["video"]]).double(), 1).numpy(), signal(v, arm).cpu().numpy()], 1) for v in data}


def standard(train_x):
    mean, std = train_x.mean(0), train_x.std(0)
    return mean, np.where(std > 1e-8, std, 1.0)


def stack_fit_predict(train, apply, c):
    """train = [(x, y)], apply = {video: x}。train の平均と標準偏差で標準化して fit し、apply の probability を返す。"""
    x, y = np.concatenate([a for a, _ in train]), np.concatenate([b for _, b in train])
    keep = y != IGNORE
    mean, std = standard(x[keep])
    w, b = fit_lr(torch.from_numpy((x[keep] - mean) / std).cuda(), torch.from_numpy(y[keep]).cuda(), c)
    return {v: torch.softmax(torch.from_numpy((a - mean) / std).cuda() @ w + b, 1).cpu().numpy() for v, a in apply.items()}


def stack_lovo(cf, arm, seed, c, data):
    full = full_logits(seed)
    tr = oof_logits(seed) if cf == "CF" else full
    x = stack_inputs(data["train"], tr, arm)
    pred = []
    for held in data["train"]:
        fit = [(x[v["video"]], v["y"]) for v in data["train"] if v is not held]
        pred.append(stack_fit_predict(fit, {held["video"]: x[held["video"]]}, c)[held["video"]].argmax(1))
    return evaluate(pred, data["train"])["macro_jaccard"]


# ---------------------------------------------------------------- jobs

def picked():
    f = OUT / "lr_choice.json"
    return json.loads(f.read_text()) if f.exists() else {}


def config_list(mode, only=None):
    if only:
        want = set(only)
        return [c for c in ALL_CONFIGS if name(c) in want]
    if mode == "all":
        return list(ALL_NN_CONFIGS)
    return list(CF if mode == "cf" else NOCF)


def jobs(stage, mode, seeds, only=None):
    configs = [c for c in config_list(mode, only) if c[0] != "stack_lr"]
    if stage == "lr":
        extra = {k: v.get("extra", []) for k, v in picked().items()}
        return [(c, a, m, 42) for c in configs for m in [*MULTS, *extra.get(name(c), [])] for a in PICK_ARMS]
    choice = picked()
    return [(c, a, choice[name(c)]["mult"], s) for c in configs for s in seeds for a in ARMS]


def pick_best_mult(mean_by_mult):
    mults = sorted(mean_by_mult)
    return max(mults, key=lambda m: (round(mean_by_mult[m], 4), -round(abs(np.log(m)), 9), -m))


def pick_best_c(mean_by_c):
    cs = sorted(mean_by_c)
    return max(cs, key=lambda c: (round(mean_by_c[c], 4), -round(abs(np.log(c / 0.01)), 9), -c))


def pick(mode):
    """config ごとに、seed 42 の val で learning rate の倍率を 1 つ選ぶ（empty・pred・shift 3 通りの平均、の 3 つの平均）。"""
    choice, again = picked(), False
    for c in config_list(mode):
        old = choice.get(name(c), {})
        mults = sorted({*MULTS, *old.get("extra", [])})
        v = {m: {a: json.loads((run_dir(c, a, m, 42) / "metrics.json").read_text())["val"]["macro_jaccard"] for a in PICK_ARMS} for m in mults}
        mean = {m: (v[m]["empty"] + v[m]["pred"] + np.mean([v[m][a] for a in SHIFTS])) / 3 for m in mults}
        best = pick_best_mult(mean)   # 同点は 1 倍に近い方（1/3 と 3 が同じなら 1/3）
        extra = list(old.get("extra", []))
        if not extra and best in (min(MULTS), max(MULTS)):   # 端なら外側に一水準足して選び直す（1 回だけ）
            extra, again = [0.1 if best < 1 else 100.0], True
        choice[name(c)] = {"mult": best, "extra": extra, "mean_val": {f"{m:.3g}": mean[m] for m in mults}, "val": {f"{m:.3g}": v[m] for m in mults}}
        print(name(c), "→", f"×{best:.3g}", {f"{m:.3g}": round(mean[m], 4) for m in mults}, "extra", extra)
    (OUT / "lr_choice.json").write_text(json.dumps(choice, indent=1))
    return again


def pick_c(cf, data):
    """stack_lr の C を config ごとに 1 つ（seed 42、train の leave-one-video-out、同点は 0.01 に近い方）。"""
    v = {c: {a: stack_lovo(cf, a, 42, c, data) for a in PICK_ARMS} for c in CS}
    mean = {c: (v[c]["empty"] + v[c]["pred"] + np.mean([v[c][a] for a in SHIFTS])) / 3 for c in CS}
    best = pick_best_c(mean)
    return {"C": best, "mean_lovo": {str(c): mean[c] for c in CS}, "lovo": {str(c): v[c] for c in CS}}


def stack_val_eval(cf, c_val, seeds, data):
    """train で fit した stack_lr の val macro Jaccard（test を読まない、G4 要約用）。"""
    out = {}
    for s in seeds:
        full = full_logits(s)
        tr = oof_logits(s) if cf == "CF" else full
        for a in ARMS:
            x_tr = stack_inputs(data["train"], tr, a)
            x_va = stack_inputs(data["val"], full, a)
            prob = stack_fit_predict([(x_tr[v["video"]], v["y"]) for v in data["train"]], x_va, c_val)
            out[f"{a}_s{s}"] = result(prob, data["val"])["macro_jaccard"]
    return out


def select(mode, seeds, tag, only=None):
    """test を見る前に、選んだ倍率・C・各 run の epoch を書く。"""
    data = videos(["train", "val"], allow_test=False)
    choice, sel = picked(), {"seeds": list(seeds), "configs": {}}
    configs = list(ALL_CONFIGS) if mode == "all" else (CF + [STACK[1]] if mode == "cf" else NOCF + [STACK[0]])
    if only:
        want = set(only)
        configs = [c for c in configs if name(c) in want]
    base_sel_path = OUT / "selection_all.json"
    base_sel = json.loads(base_sel_path.read_text()) if (tag.endswith("recheck") and base_sel_path.exists()) else None
    for c in configs:
        if c[0] == "stack_lr":
            if base_sel is not None and name(c) in base_sel["configs"]:
                info = dict(base_sel["configs"][name(c)])
            else:
                info = pick_c(c[2], data)
            info["val"] = stack_val_eval(c[2], info["C"], seeds, data)
            sel["configs"][name(c)] = info
            continue
        m = base_sel["configs"][name(c)]["mult"] if (base_sel is not None and name(c) in base_sel["configs"]) else choice[name(c)]["mult"]
        runs = {f"{a}_s{s}": json.loads((run_dir(c, a, m, s) / "metrics.json").read_text()) for a in ARMS for s in seeds}
        sel["configs"][name(c)] = {
            "mult": m,
            "lr_search": choice.get(name(c), {}),
            "epoch": {k: r["epoch"] for k, r in runs.items()},
            "val": {k: r["val"]["macro_jaccard"] for k, r in runs.items()},
            "tower_val": {k: r["tower_val"] for k, r in runs.items()},
        }
    sel["written"] = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    (OUT / f"selection_{tag}.json").write_text(json.dumps(sel, indent=1))
    print("selection", tag, {k: (v.get("mult") or v.get("C")) for k, v in sel["configs"].items()})


def result(prob, data):
    y = {v["video"]: v["y"] for v in data}
    r = scores(np.concatenate([prob[v].argmax(1) for v in y]), np.concatenate(list(y.values())))
    r["per_video"] = {v: scores(prob[v].argmax(1), y[v]) for v in y}
    return r


def score(mode, tag, shard):
    """selection_{tag}.json にある run だけを test に通す（1 run 1 回）。"""
    sel_path = OUT / f"selection_{tag}.json"
    if not sel_path.exists():
        raise FileNotFoundError(f"selection record missing: {sel_path}")
    sel = json.loads(sel_path.read_text())   # 無ければここで止まる
    i, n = shard
    todo = [(k, a, s) for k in sel["configs"] for s in sel["seeds"] for a in ARMS]
    todo += [("tower", "empty", s) for s in sel["seeds"]] if mode in ("all", "nocf") else []
    out = OUT / "test" / tag
    out.mkdir(parents=True, exist_ok=True)
    data = None
    for k, a, s in todo[i::n]:
        f = out / f"{k}__{a}__s{s}.json"
        if f.exists():
            continue
        if data is None:
            data = videos(["test"], allow_test=True)["test"]
            assert sum(len(v["ids"]) for v in data) == 4265 and {v["video"] for v in data} == TEST
            train = videos(["train", "val"], allow_test=False)["train"]
        seed_all(s)
        with torch.no_grad():
            if k == "tower":
                model = load_tower(s).eval()
                prob = {v["video"]: torch.softmax(model(v["x"].T[None])[-1][0], 0).T.cpu().numpy() for v in data}
            elif k.startswith("stack_lr"):
                model = load_tower(s).eval()
                test_logits = {v["video"]: model(v["x"].T[None])[-1][0].T.cpu().numpy() for v in data}
                tr = oof_logits(s) if k.rsplit("_", 1)[1] == "CF" else full_logits(s)
                x = stack_inputs(train, tr, a)
                with torch.enable_grad():
                    prob = stack_fit_predict([(x[v["video"]], v["y"]) for v in train], stack_inputs(data, test_logits, a), sel["configs"][k]["C"])
            else:
                config = tuple(k.rsplit("_", 2))
                assert config in NOCF + CF
                model = load_iface(config, a, sel["configs"][k]["mult"], s)
                prob = {v["video"]: torch.softmax(model(v["x"], signal(v, a))[-1][0], 0).T.cpu().numpy() for v in data}
        np.savez_compressed(out / f"{k}__{a}__s{s}.npz", **{v: p.astype(np.float32) for v, p in prob.items()})
        f.write_text(json.dumps(result(prob, data)))
    print("score", tag, shard, "done", flush=True)


# ---------------------------------------------------------------- report

def ci(d):
    d = np.asarray(d, float)
    tcrit = float(scipy_stats.t.ppf(0.975, len(d) - 1))
    h = tcrit * d.std(ddof=1) / np.sqrt(len(d))
    return float(d.mean()), float(d.mean() - h), float(d.mean() + h)


def judge_config(e, p, sh, h, pv_e, pv_p, pv_sh, vids):
    """SPEC 5 章の 4 つの判定を 1 config 分計算する。"""
    d1 = ci(p - e)
    d2 = ci(p - sh)
    dh = ci(h - e)
    ds = ci(sh - e)
    v1 = [float((pv_p[v] - pv_e[v]).mean()) for v in vids]
    v2 = [float((pv_p[v] - pv_sh[v]).mean()) for v in vids]
    a_ok = (d1[1] > 0.0) and (d2[1] > 0.0)
    b_ok = all(x >= 0.0 for x in v1 + v2)
    return {
        "d1": d1, "d2": d2, "dh": dh, "ds": ds,
        "v1": dict(zip(vids, v1)), "v2": dict(zip(vids, v2)),
        "a_ok": bool(a_ok), "b_ok": bool(b_ok),
        "candidate": bool(a_ok and b_ok),
        "hint_up": bool(dh[1] > 0.0),
        "shift_up": bool(ds[1] > 0.0),
    }


def report(tag):
    """selection_{tag}.json と（あれば）test/{tag}/ から表を作る。test が無ければ val 側の表だけ。"""
    sel = json.loads((OUT / f"selection_{tag}.json").read_text())
    seeds, lines = sel["seeds"], []
    w = lines.append
    w(f"## 選択の記録（{tag}、test を見る前に決めたもの。{sel['written']}）\n")
    w("| config | 選ばれた倍率（stack_lr は C） | 端の追加 | 学習前（epoch 0）が選ばれた run の数（10 seed 中）: empty / pred / shift25 / shift50 / shift75 / hint | 発散した run |")
    w("|---|---|---|---|---|")
    for k, c in sel["configs"].items():
        if "C" in c:
            w(f"| {k} | C = {c['C']} | — | —（epoch は無い） | — |")
            continue
        zero = [sum(c["epoch"][f"{a}_s{s}"] == 0 for s in seeds) for a in ARMS]
        div = sum(json.loads((run_dir(tuple(k.rsplit('_', 2)), a, c["mult"], s) / "metrics.json").read_text())["diverged"] is not None for a in ARMS for s in seeds)
        ext = c.get("lr_search", {}).get("extra", [])
        w(f"| {k} | ×{c['mult']:.3g} | {ext or 'なし'} | {' / '.join(map(str, zero))} | {div} |")
    w("\n## val の macro Jaccard（選択に使った値。10 seed の平均）\n")
    w("| config | tower 単独 | empty | pred | shift の平均 | hint | pred − empty | pred − shift |")
    w("|---|---|---|---|---|---|---|---|")
    for k, c in sel["configs"].items():
        if "val" not in c:
            continue
        v = {a: np.array([c["val"][f"{a}_s{s}"] for s in seeds]) for a in ARMS}
        sh = np.mean([v[a] for a in SHIFTS], 0)
        t_str = f"{np.mean([c['tower_val'][f'empty_s{s}'] for s in seeds]):.4f}" if "tower_val" in c else "—"
        w(f"| {k} | {t_str} | {v['empty'].mean():.4f} | {v['pred'].mean():.4f} | {sh.mean():.4f} | {v['hint'].mean():.4f} | {(v['pred'] - v['empty']).mean():+.4f} | {(v['pred'] - sh).mean():+.4f} |")
    test = OUT / "test" / tag
    if not test.exists():
        w("\n**test は採点していない。**\n")
        (OUT / f"report_{tag}.md").write_text("\n".join(lines))
        print("\n".join(lines))
        return
    R = {tuple(f.stem.split("__")): json.loads(f.read_text()) for f in test.glob("*.json")}
    vids = sorted(TEST)

    def col(k, a, f):
        return np.array([f(R[(k, a, f"s{s}")]) for s in seeds])

    mj = lambda r: r["macro_jaccard"]
    w("\n## test の macro Jaccard（3本の frame をまとめて計算。10 seed）\n")
    if ("tower", "empty", f"s{seeds[0]}") in R:
        t = col("tower", "empty", mj)
        w(f"tower 単独: {t.mean():.4f} ± {t.std(ddof=1):.4f}（accuracy {col('tower', 'empty', lambda r: r['accuracy']).mean():.4f}）\n")
    w("| config | empty | pred | shift の平均 | hint | d1 = pred − empty [95%] | d2 = pred − shift [95%] | (a) | 動画ごとの d1（04/05/07） | 動画ごとの d2（04/05/07） | (b) | 候補 | hint↑ | shift↑ |")
    w("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    cand, hint_up_list, shift_up_list, verdicts = [], [], [], {}
    for k in sel["configs"]:
        missing_any = any((k, a, f"s{s}") not in R for a in ARMS for s in seeds)
        if missing_any:
            verdicts[k] = {"incomplete": True}
            w(f"| {k} | INCOMPLETE | — | — | — | — | — | — | — | — | — | — | — | — |")
            continue
        e, p, h = col(k, "empty", mj), col(k, "pred", mj), col(k, "hint", mj)
        sh = np.mean([col(k, a, mj) for a in SHIFTS], 0)
        pv = lambda a, v: col(k, a, lambda r: r["per_video"][v]["macro_jaccard"])
        pv_e = {v: pv("empty", v) for v in vids}
        pv_p = {v: pv("pred", v) for v in vids}
        pv_sh = {v: np.mean([pv(a, v) for a in SHIFTS], 0) for v in vids}
        j = judge_config(e, p, sh, h, pv_e, pv_p, pv_sh, vids)
        verdicts[k] = j
        if j["candidate"]:
            cand.append(k)
        if j["hint_up"]:
            hint_up_list.append(k)
        if j["shift_up"]:
            shift_up_list.append(k)
        d1, d2 = j["d1"], j["d2"]
        v1 = [j["v1"][v] for v in vids]
        v2 = [j["v2"][v] for v in vids]
        w(f"| {k} | {e.mean():.4f} | {p.mean():.4f} | {sh.mean():.4f} | {h.mean():.4f} | {d1[0]:+.4f} [{d1[1]:+.4f}, {d1[2]:+.4f}] | {d2[0]:+.4f} [{d2[1]:+.4f}, {d2[2]:+.4f}] | {'○' if j['a_ok'] else '×'} | "
          f"{' / '.join(f'{x:+.4f}' for x in v1)} | {' / '.join(f'{x:+.4f}' for x in v2)} | {'○' if j['b_ok'] else '×'} | {'**候補**' if j['candidate'] else '—'} | {'○' if j['hint_up'] else '×'} | {'○' if j['shift_up'] else '×'} |")
    w(f"\n候補: {cand or 'なし'}\n")
    w(f"hint が上がった: {hint_up_list or 'なし'}\n")
    w(f"shift も上がった: {shift_up_list or 'なし'}\n")
    w("## 副の metric（test、10 seed の平均）\n")
    w("| config | arm | accuracy | 動画ごとの macro Jaccard の平均 | " + " | ".join(PHASES) + " |")
    w("|---|---|---|---|" + "---|" * len(PHASES))
    for k in (["tower"] if ("tower", "empty", f"s{seeds[0]}") in R else []) + list(sel["configs"]):
        for a in (("empty",) if k == "tower" else ("empty", "pred", "shift50", "hint")):
            if any((k, a, f"s{s}") not in R for s in seeds):
                continue
            acc = col(k, a, lambda r: r["accuracy"]).mean()
            pvm = col(k, a, lambda r: np.mean([r["per_video"][v]["macro_jaccard"] for v in vids])).mean()
            pc = [col(k, a, lambda r: r["per_class"][c]["jaccard"]).mean() for c in PHASES]
            w(f"| {k} | {a} | {acc:.4f} | {pvm:.4f} | " + " | ".join(f"{x:.3f}" for x in pc) + " |")
    (OUT / f"report_{tag}.md").write_text("\n".join(lines))
    (OUT / f"candidates_{tag}.json").write_text(json.dumps(cand, indent=1))
    (OUT / f"verdicts_{tag}.json").write_text(json.dumps(verdicts, indent=1))
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["tower", "work", "pick", "select", "score", "report"])
    ap.add_argument("--stage", choices=["lr", "seeds"])
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--cf", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--configs", default="")
    ap.add_argument("--recheck", action="store_true")
    ap.add_argument("--kinds", default="full")
    a = ap.parse_args()
    shard = tuple(int(x) for x in a.shard.split("/"))
    seeds = RECHECK if a.recheck else SEEDS
    mode = "all" if a.all else ("cf" if a.cf else "nocf")
    only = [x.strip() for x in a.configs.split(",") if x.strip()] if a.configs else None
    tag = ("all" if a.all else ("CF" if a.cf else "noCF")) + ("_recheck" if a.recheck else "")
    if a.action == "tower":
        for kind, seed in [(k, s) for k in a.kinds.split(",") for s in seeds][shard[0]::shard[1]]:
            train_tower(kind, seed)
    elif a.action == "work":
        todo = [j for j in jobs(a.stage, mode, seeds, only)[shard[0]::shard[1]] if not (run_dir(*j) / "metrics.json").exists()]
        data = videos(["train", "val"], allow_test=False) if todo else None
        for j in todo:
            train_iface(*j, data)
    elif a.action == "pick":
        print("AGAIN" if pick(mode) else "FIXED")
    elif a.action == "select":
        select(mode, seeds, tag, only)
    elif a.action == "report":
        report(tag)
    else:
        score(mode, tag, shard)


if __name__ == "__main__":
    main()
