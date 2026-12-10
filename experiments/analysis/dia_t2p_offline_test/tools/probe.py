"""修正 3（spec.yaml meta.amendments 2026-12-10、利用者の決定）: P→T の学習なしの見積もり。GPU を使わない。本体の .venv。

工程塔の表現から「各術具クラスがそのフレームに在るか」を線形に当て（train だけで作り、正則化の強さも train の中の動画単位の
検証で決める）、検出塔単独の保存済みの val の予測の点数を、そのフレームでそのクラスが在る確率で直して採点する。

入力（フレームごとのベクトル）
    S0_s<seed>      確定の工程塔の 8 工程の確率（P1・P2L に渡している P8_{train,val}.npz）
    S1_s<seed>      同じ工程塔の時間ヘッド（TeCNO）の最後の段の出力層（conv_out）の直前の表現（64 次元）。CPU で順伝播
    S2              工程塔の backbone の特徴（時間ヘッドの入力、2048 次元。全 seed で共通の特徴）
    S1shuf_s<seed>  S1 のフレームとの対応を入れ替えたもの（入れ替えの規則は既存の対応表 mapping_{train,val}.json のまま）
    PH_onehot       正解の工程（九工程の one-hot。上限の参照）
    GT_presence     正解の在否そのもの（当てはめをしない。上限の参照）

test を読まない: 特徴のファイル（train・val・test が一つの非圧縮の npz）は、名前の列だけを読み、train・val の行だけを位置で読む
（memmap）。開いたファイルは監査の仕組み（sys.addaudithook の open）で記録し、test の注釈・予測・信号を開いていないことを確かめる。

    python probe.py run      全部（S1 の作成、当てはめ、点数の直し、採点、確かめ）。出力: $A/probe/、フレームごとの値は $O/probe/
"""
from __future__ import annotations

import os

for _k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_k] = "1"  # 並列は作業のプロセスの数で取る（一本一スレッド）。nice 10 で回し、学習を先に回す

import sys  # noqa: E402

OPENED: list[str] = []


def _audit(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        OPENED.append(os.fsdecode(args[0]))


sys.addaudithook(_audit)

import argparse  # noqa: E402
import datetime as dt  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import struct  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import zipfile  # noqa: E402
from pathlib import Path  # noqa: E402

import dt_common as D  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from dt_common import C  # noqa: E402
from joblib import Parallel, delayed  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import average_precision_score, log_loss, roc_auc_score  # noqa: E402
from sklearn.model_selection import GroupKFold  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from stage2pilot import det_metrics as M  # noqa: E402

torch.set_num_threads(4)
OUT = D.ANALYSIS / "probe"
STORE = D.O / "probe"
ANN = D.ROOT / "data/annotations/egosurgery_tool_folds/A"
PLAIN_VAL = D.O / "p1/plain/plain_val_preds.json.gz"   # 検出塔単独の保存済みの val の予測（P1 の score.py --plain と同じ）
RECORD_AP = 0.7273450248398429                           # 記録（P1 の学習前の val、score.py の plain の val）
PAST_D = 0.0276                                          # dtower_class_error_breakdown/REPORT.md の 6 節、塔 2・Fold A の (d)
CGRID = (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0, 100.0)
NFOLD = 5
POWERS_MAIN = (1.0, 0.5, 2.0)
POWERS_REF = (0.25, 0.5, 1.0, 2.0, 4.0)                  # 「val で最も良かった乗数」を探す範囲（参考。判定に使わない）
MARGIN = 0.005
N_JOBS = int(os.environ.get("PROBE_JOBS", "16"))          # 利用者の指示（2026-12-10「見積もり優先」）で並列にした
GPU_INPUTS = {"S2"}                                       # 利用者の指示（2026-12-10「GPU 片方だけ使っていい」）。GPU0 だけを使う
CROSS_INPUTS = {"S0_s42", "S1_s42"}                       # GPU の道を scikit-learn の道と照合する入力（GPU が混んでいて一つ 40 秒ほどかかるので二つに絞る）
DEV = None                                                # cmd_run で決める（作業のプロセスでは CUDA に触れない）
JST = dt.timezone(dt.timedelta(hours=9))
TEST_PAT = re.compile(r"instances_test|_test\.npz|test_preds|/test/|pred_test|shuffle_test")


def now():
    return dt.datetime.now(JST).isoformat(timespec="seconds")


def log(*a):
    print(f"[probe] {dt.datetime.now(JST):%H:%M:%S}", *a, flush=True)


# ---- フレームと正解 ----

def frames(part):
    seqs = D.sequences(D.fold()[part])
    ids = [f for _, fr, _ in seqs for f in fr]
    labels = np.concatenate([lab for _, _, lab in seqs])
    return ids, labels, seqs


def presence(part, ids):
    ann = json.loads((ANN / f"instances_{part}.json").read_text())
    cats = sorted(ann["categories"], key=lambda c: c["id"])
    assert [c["id"] for c in cats] == list(range(len(cats)))
    stem = {im["id"]: Path(im["file_name"]).stem for im in ann["images"]}
    row = {f: i for i, f in enumerate(ids)}
    assert set(stem.values()) == set(ids), (part, len(set(stem.values()) ^ set(ids)))
    Y = np.zeros((len(ids), len(cats)), np.int64)
    for a in ann["annotations"]:
        Y[row[stem[a["image_id"]]], a["category_id"]] = 1
    return Y, [c["name"] for c in cats], {i: row[s] for i, s in stem.items()}, len(ann["images"])


# ---- 入力 ----

def read_rows(npz, names):
    """非圧縮の npz の features.npy から、names の行だけを位置で読む（他の行に触れない）。"""
    with zipfile.ZipFile(npz) as z:
        info = z.getinfo("features.npy")
        assert info.compress_type == zipfile.ZIP_STORED, "圧縮されている"
        with z.open("frame_ids.npy") as f:
            ids = [str(x) for x in np.load(f)]
        with z.open("features.npy") as f:
            ver = np.lib.format.read_magic(f)
            shape, fortran, dtype = (np.lib.format.read_array_header_1_0 if ver == (1, 0) else np.lib.format.read_array_header_2_0)(f)
            hdr = f.tell()
    assert not fortran and len(shape) == 2 and shape[0] == len(ids)
    assert info.file_size == hdr + shape[0] * shape[1] * dtype.itemsize, "大きさが合わない"
    with open(npz, "rb") as fh:
        fh.seek(info.header_offset)
        lh = fh.read(30)
    n, m = struct.unpack("<HH", lh[26:30])
    mm = np.memmap(npz, dtype=dtype, mode="r", offset=info.header_offset + 30 + n + m + hdr, shape=shape)
    idx = {f: i for i, f in enumerate(ids)}
    out = np.asarray(mm[[idx[f] for f in names]], dtype=np.float32)
    del mm
    return out, {"rows_in_file": shape[0], "rows_read": len(names)}


def tower_reprs(sd, seqs_by_part, feats_by_part):
    """確定の工程塔（seed sd）を CPU で順伝播し、最後の段の conv_out の入力（S1）と出力の softmax を返す。"""
    import to_train as TT
    ck = D.read_json(D.ANALYSIS / "tower_selection.json")["final"]["seeds"][str(sd)]["ckpt"]
    model = TT.build()
    st = torch.load(ck, map_location="cpu")
    model.load_state_dict(st["model"])
    model.eval()
    grab = {}
    h = model.refine_stages[-1].conv_out.register_forward_pre_hook(lambda mod, inp: grab.__setitem__("x", inp[0].detach()))
    out = {}
    with torch.no_grad():
        for part, seqs in seqs_by_part.items():
            feats = feats_by_part[part]
            s1, pr, start = [], [], 0
            for _, fr, _ in seqs:
                x = torch.from_numpy(feats[start:start + len(fr)])
                start += len(fr)
                logits = model(x.T[None])[-1][0]
                s1.append(grab["x"][0].T.numpy().copy())
                pr.append(torch.softmax(logits, 0).T.numpy())
            out[part] = (np.concatenate(s1).astype(np.float32), np.concatenate(pr).astype(np.float32))
    h.remove()
    return out, {"ckpt": ck, "ckpt_sha256": D.sha256(ck), "epoch": st["epoch"]}


def shuffle_with_map(part, ids, x):
    m = json.loads((D.SHUF / f"mapping_{part}.json").read_text())["mapping"]
    assert set(m) == set(ids)
    row = {f: i for i, f in enumerate(ids)}
    return x[[row[m[f]] for f in ids]], str(D.SHUF / f"mapping_{part}.json")


# ---- 当てはめ ----

def data_opened():
    return sorted({p for p in OPENED if not ("/.venv" in p or "/lib/python" in p or p.endswith((".py", ".pyc", ".so")))})


def _cv_job(Xtr, y, splits, Cv):
    """一つのクラスと一つの C の、折りの外の予測をまとめた log loss（作業のプロセスで回す）。"""
    oof = np.zeros(len(y))
    for tr, te in splits:
        if y[tr].min() == y[tr].max():
            oof[te] = y[tr].mean()
            continue
        pipe = make_pipeline(StandardScaler(), LogisticRegression(C=Cv, max_iter=5000))
        pipe.fit(Xtr[tr], y[tr])
        oof[te] = pipe.predict_proba(Xtr[te])[:, 1]
    return float(log_loss(y, np.clip(oof, 1e-7, 1 - 1e-7))), data_opened()


def _refit_job(Xtr, y, Cv, Xva):
    pipe = make_pipeline(StandardScaler(), LogisticRegression(C=Cv, max_iter=5000)).fit(Xtr, y)
    return pipe.predict_proba(Xva)[:, 1], data_opened()


def fit_probe(Xtr, Ytr, groups, Xva, pool, worker_opened):
    """クラスごとに L2 のロジスティック回帰。C は train の中の動画単位の 5 分割の、折りの外の予測をまとめた log loss で選ぶ。
    クラスと C の組を作業のプロセスに分けて回す（値は一本ずつ回した場合と同じ計算）。"""
    n, k = Ytr.shape
    P = np.zeros((len(Xva), k))
    splits = list(GroupKFold(n_splits=NFOLD).split(Xtr, Ytr[:, 0], groups))
    classes = [c for c in range(k) if Ytr[:, c].min() != Ytr[:, c].max()]
    jobs = [(c, Cv) for Cv in reversed(CGRID) for c in classes]  # 重い大きな C を先に配る
    got = pool(delayed(_cv_job)(Xtr, Ytr[:, c], splits, Cv) for c, Cv in jobs)
    ll = {}
    for (c, Cv), (v, op) in zip(jobs, got):
        ll.setdefault(c, {})[Cv] = v
        worker_opened.update(op)
    best = {c: min(CGRID, key=lambda v: (ll[c][v], v)) for c in classes}
    refit = pool(delayed(_refit_job)(Xtr, Ytr[:, c], best[c], Xva) for c in classes)
    info = []
    for c in range(k):
        if c not in best:
            P[:, c] = float(Ytr[0, c])
            info.append({"C": None, "note": "train で一定"})
            continue
        pv, op = refit[classes.index(c)]
        worker_opened.update(op)
        P[:, c] = pv
        info.append({"C": best[c], "C_at_grid_edge": best[c] in (CGRID[0], CGRID[-1]), "oof_logloss": {str(k_): v for k_, v in ll[c].items()}})
    return P, info


# ---- GPU の解き方（利用者の指示 2026-12-10「GPU 片方だけ使っていい」）----
# GPU は C の選定（train の中の 5 分割 × 7 つの C、重い部分）だけに使う。選んだ C での最後の当てはめ（val の確率）は
# fit_probe と同じ scikit-learn で CPU の上で行う。低い次元の入力では両方の道で C を選び、選ぶ C と折りの外の log loss を照合する。

def _std64(X, idx):
    """StandardScaler と同じ（ddof 0、10·eps 未満の尺度は 1）。"""
    mu = X[idx].mean(0)
    sd = X[idx].std(0)
    return mu, np.where(sd < 10 * np.finfo(np.float64).eps, 1.0, sd)


def _torch_lr(Xs, M, Y, lam, R, Off):
    """独立な L2 のロジスティック回帰を列にまとめて一度に解く。列 j の目的は scikit-learn と同じ
    （列 j の学習の行の log loss の平均 + 0.5 lam_j ‖w_j‖²、w は列 j の標準化の空間、切片は罰しない）。列どうしは分かれているので最適点は列ごとに解いた場合と同じ。
    Xs は train 全体の平均と尺度で標準化した float32。列 j の標準化へは R（尺度の比）と Off（平均のずれ）で直す。
    大きな行列の積だけ float32、損失の和・係数・LBFGS は float64。止める基準は scikit-learn の lbfgs と同じ勾配の最大 1e-4、反復の上限 5000。"""
    import torch.nn.functional as F
    d, J = R.shape
    W = torch.zeros(d, J, dtype=torch.float64, device=Xs.device, requires_grad=True)
    b = torch.zeros(J, dtype=torch.float64, device=Xs.device, requires_grad=True)
    opt = torch.optim.LBFGS([W, b], lr=1, max_iter=5000, max_eval=6250, history_size=10, tolerance_grad=1e-4,
                            tolerance_change=1e-12, line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad()
        z = (Xs @ (W * R).float()).double() + (Off * W).sum(0) + b
        loss = (F.binary_cross_entropy_with_logits(z, Y, reduction="none") * M).sum() + 0.5 * (lam * (W * W).sum(0)).sum()
        loss.backward()
        return loss
    opt.step(closure)
    closure()
    g = torch.maximum(W.grad.abs().amax(0), b.grad.abs()).cpu().numpy()
    return W.detach(), b.detach(), g, int(opt.state[opt._params[0]]["n_iter"])


def _torch_predict(Xs, W, b, R, Off):
    with torch.no_grad():
        return torch.sigmoid((Xs @ (W * R).float()).double() + (Off * W).sum(0) + b).cpu().numpy()


def fit_probe_torch(Xtr, Ytr, groups, Xva, dev, pool, worker_opened):
    """fit_probe と同じ手順（同じ分割、同じ C の格子、同じ選び方、同じ最後の当てはめ）。C の選定の当てはめだけを GPU で行う。
    返す P は scikit-learn の最後の当てはめ。meta に GPU の最後の当てはめの確率（照合用）と収束の記録を入れる。"""
    n, k = Ytr.shape
    X64 = np.asarray(Xtr, np.float64)
    d = X64.shape[1]
    splits = list(GroupKFold(n_splits=NFOLD).split(Xtr, Ytr[:, 0], groups))
    classes = [c for c in range(k) if Ytr[:, c].min() != Ytr[:, c].max()]
    mu0, sd0 = _std64(X64, np.arange(n))
    Xs = torch.from_numpy(((X64 - mu0) / sd0).astype(np.float32)).to(dev)
    probs = [(f, c) for f in range(NFOLD) for c in classes]
    J = len(probs)
    Mw, Yb, R, Off, const = np.zeros((n, J)), np.zeros((n, J)), np.ones((d, J)), np.zeros((d, J)), {}
    for j, (f, c) in enumerate(probs):
        tr = splits[f][0]
        Yb[:, j] = Ytr[:, c]
        if Ytr[tr, c].min() == Ytr[tr, c].max():
            const[j] = Ytr[tr, c].mean()          # fit_probe と同じく、折りの外を学習の行の平均で埋める（重みは 0 のまま）
            continue
        Mw[tr, j] = 1.0 / len(tr)
        mu, sd = _std64(X64, tr)
        R[:, j], Off[:, j] = sd0 / sd, (mu0 - mu) / sd

    def to(a):
        return torch.from_numpy(np.ascontiguousarray(a, np.float64)).to(dev)
    tM, tY, tR, tO = to(Mw), to(Yb), to(R), to(Off)
    ll, conv = {c: {} for c in classes}, {}
    for Cv in CGRID:
        lam = np.array([1.0 / (Cv * len(splits[f][0])) for f, _ in probs])
        t = time.time()
        W, b, g, it = _torch_lr(Xs, tM, tY, to(lam), tR, tO)
        Pall = _torch_predict(Xs, W, b, tR, tO)
        oof = np.zeros((n, k))
        for j, (f, c) in enumerate(probs):
            te = splits[f][1]
            oof[te, c] = const[j] if j in const else Pall[te, j]
        for c in classes:
            ll[c][Cv] = float(log_loss(Ytr[:, c], np.clip(oof[:, c], 1e-7, 1 - 1e-7)))
        conv[str(Cv)] = {"n_iter": it, "max_abs_grad": float(g.max()), "n_problems": J, "seconds": round(time.time() - t, 1)}
        log(f"  GPU の C の選定 C={Cv}", conv[str(Cv)])
    best = {c: min(CGRID, key=lambda v: (ll[c][v], v)) for c in classes}
    refit = pool(delayed(_refit_job)(Xtr, Ytr[:, c], best[c], Xva) for c in classes)
    Xv = torch.from_numpy(((np.asarray(Xva, np.float64) - mu0) / sd0).astype(np.float32)).to(dev)
    P, Pg = np.zeros((len(Xva), k)), np.zeros((len(Xva), k))
    ones, zeros = to(np.ones((d, 1))), to(np.zeros((d, 1)))
    for Cv in sorted(set(best.values())):
        cols = [c for c in classes if best[c] == Cv]
        W, b, g, it = _torch_lr(Xs, to(np.full((n, len(cols)), 1.0 / n)), to(Ytr[:, cols]), to(np.full(len(cols), 1.0 / (Cv * n))),
                                ones.expand(d, len(cols)), zeros.expand(d, len(cols)))
        Pg[:, cols] = _torch_predict(Xv, W, b, ones.expand(d, len(cols)), zeros.expand(d, len(cols)))
        conv[f"refit_C{Cv}"] = {"n_iter": it, "max_abs_grad": float(g.max()), "n_problems": len(cols)}
    info = []
    for c in range(k):
        if c not in best:
            P[:, c] = Pg[:, c] = float(Ytr[0, c])
            info.append({"C": None, "note": "train で一定"})
            continue
        pv, op = refit[classes.index(c)]
        worker_opened.update(op)
        P[:, c] = pv
        info.append({"C": best[c], "C_at_grid_edge": best[c] in (CGRID[0], CGRID[-1]),
                     "oof_logloss": {str(k_): v for k_, v in ll[c].items()},
                     "C_selection": "GPU（torch LBFGS、積は float32）", "refit": "scikit-learn"})
    return P, info, {"P_gpu_refit": Pg, "convergence": conv,
                     "max_abs_prob_diff_sklearn_vs_gpu_refit": float(np.abs(P - Pg).max())}


def probe_quality(Yva, P, names):
    out = {}
    for c, nm in enumerate(names):
        y = Yva[:, c]
        if y.sum() == 0:
            out[nm] = {"excluded": "val に枠が無い"}
            continue
        out[nm] = {"AP": float(average_precision_score(y, P[:, c])),
                   "AUROC": float(roc_auc_score(y, P[:, c])) if y.min() != y.max() else None, "positives": int(y.sum())}
    used = [v for v in out.values() if "AP" in v]
    return {"per_class": out, "mean_AP": float(np.mean([v["AP"] for v in used])),
            "mean_AUROC": float(np.mean([v["AUROC"] for v in used if v["AUROC"] is not None])), "n_classes": len(used)}


# ---- 点数の直しと採点 ----

def rescore(res, img_row, P, power):
    out = []
    for r in res:
        p = float(P[img_row[r["image_id"]], r["category_id"]])
        out.append({**r, "score": r["score"] * (p ** power)})
    return out


def full_eval(results):
    s = M.summary(ANN / "instances_val.json", results)
    return {k: s[k] for k in ("AP", "AP50", "target_AP", "control_AP", "per_class_ap", "target_missing", "control_missing")}


def ap_only(gt, results):
    return float(M._eval(gt, results, sorted(gt.getImgIds())).stats[0])


_CACHE = {}


def _res_and_rows():
    if "res" not in _CACHE:
        ids, _, _ = frames("val")
        _, _, img_row, _ = presence("val", ids)
        _CACHE["res"], _CACHE["img_row"] = M.load_results(PLAIN_VAL), img_row
    return _CACHE["res"], _CACHE["img_row"]


def _eval_job(P, power, full):
    """保存済みの val の予測の点数を P の power 乗で直して採点する（作業のプロセスで回す）。"""
    res, img_row = _res_and_rows()
    r = rescore(res, img_row, P, power)
    if full:
        return full_eval(r), data_opened()
    import contextlib
    import io
    if "gt" not in _CACHE:
        with contextlib.redirect_stdout(io.StringIO()):
            _CACHE["gt"] = M.COCO(str(ANN / "instances_val.json"))
    return ap_only(_CACHE["gt"], r), data_opened()


def deltas(after, before):
    d = {k: after[k] - before[k] for k in ("AP", "AP50", "target_AP", "control_AP")}
    d["per_class_ap"] = {c: after["per_class_ap"][c] - before["per_class_ap"][c] for c in before["per_class_ap"]}
    return d


# ---- 比べる値（P1・P2L の val の差） ----

def observed_val_diffs():
    import p1
    import p1_extend as E
    sel = E.SE.choose
    out = {}
    for tag, store, seeds in (("P1_4ep", E.STORE4, (42, 123)), ("P1_8ep_1x", E.STORE8, D.SEEDS)):
        m = {}
        for arm in p1.ARMS:
            v = []
            for s in seeds:
                res, _ = E.run_state(store, p1.run_name(arm, s))
                v.append(sel([{"epoch": e["epoch"], "mAP": e["mAP"]} for e in res["per_epoch_eval"]])["mAP"])
            m[arm] = float(np.mean(v))
        out[tag] = {"pred_minus_plain": m["pred_noCF"] - RECORD_AP, "pred_minus_empty": m["pred_noCF"] - m["empty"],
                    "pred_minus_shuffle": m["pred_noCF"] - m["shuffle"], "seeds": list(seeds)}
    rel = "experiments/analysis/dia_p2t_offline_test/selection.json"
    ref = "origin/feat/dia-p2t-offline-test-andrew"
    r = subprocess.run(["git", "-C", str(D.ROOT), "show", f"{ref}:{rel}"], capture_output=True, text=True)
    if r.returncode == 0:
        runs = json.loads(r.stdout)["runs"]
        commit = subprocess.run(["git", "-C", str(D.ROOT), "rev-parse", ref], capture_output=True, text=True).stdout.strip()
        for arm in ("pred_noCF", "pred_CF", "shuffle"):
            for length, pat in (("4ep", re.compile(rf"^dia_P2L_{arm}_seed\d+$")), ("8ep", re.compile(rf"^dia_P2L_{arm}_seed\d+_ep8$"))):
                v = [x["mAP"] for k, x in runs.items() if pat.match(k)]
                if v:
                    out[f"P2L_{arm}_{length}"] = {"minus_plain": float(np.mean(v)) - RECORD_AP, "n": len(v), "source": f"{ref}:{rel} @ {commit}"}
    return out


# ---- 本体 ----

def cmd_run(_):
    global DEV
    DEV = torch.device("cuda")
    t0 = time.time()
    STORE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    ids, seqs, labels, Y, img_row = {}, {}, {}, {}, {}
    nimg = {}
    for part in ("train", "val"):
        ids[part], labels[part], seqs[part] = frames(part)
        Y[part], names, img_row[part], nimg[part] = presence(part, ids[part])
    groups = np.array([C.video_of(f) for f in ids["train"]])
    checks = {"frames": {"train": len(ids["train"]), "val": len(ids["val"]), "ann_images": nimg,
                         "ok": len(ids["train"]) == 9657 and len(ids["val"]) == 1515 and nimg == {"train": 9657, "val": 1515}}}
    log("フレーム", checks["frames"])

    # 入力を作る
    X = {}
    feats = {}
    for part in ("train", "val"):
        feats[part], rinfo = read_rows(D.PT_CACHE, ids[part])
        checks.setdefault("features_rows", {})[part] = rinfo
    X["S2"] = (feats["train"], feats["val"])
    m98 = np.eye(len(D.phase9()), dtype=np.float32)
    X["PH_onehot"] = (m98[labels["train"]], m98[labels["val"]])
    towers, repro = {}, {}
    for sd in D.SEEDS:
        sig = {}
        for part in ("train", "val"):
            with np.load(D.O / f"signals/phase/s{sd}/P8_{part}.npz") as z:
                assert [str(x) for x in z["frame_ids"]] == ids[part]
                sig[part] = z["x"].astype(np.float32)
        X[f"S0_s{sd}"] = (sig["train"], sig["val"])
        reps, towers[sd] = tower_reprs(sd, seqs, feats)
        X[f"S1_s{sd}"] = (reps["train"][0], reps["val"][0])
        repro[sd] = {part: float(np.abs(reps[part][1] - sig[part]).max()) for part in ("train", "val")}
        sh = {part: shuffle_with_map(part, ids[part], reps[part][0]) for part in ("train", "val")}
        X[f"S1shuf_s{sd}"] = (sh["train"][0], sh["val"][0])
        np.savez(STORE / f"S1_s{sd}.npz", train_ids=np.array(ids["train"]), val_ids=np.array(ids["val"]),
                 train=reps["train"][0], val=reps["val"][0])
        log(f"S1 seed {sd}", X[f"S1_s{sd}"][0].shape, "S0 の再現（softmax と P8 の差の最大）", repro[sd])
    checks["S0_reproduced_by_cpu_forward"] = {"max_abs_diff": repro, "ok": all(v < 1e-2 for r in repro.values() for v in r.values()),
                                                "note": "P8 は GPU（cuDNN の TF32 を許す）で作った。CPU の順伝播との差は 1e-2 未満なら同じ塔とみなす"}

    # 当てはめ（クラスと C の組を作業のプロセスに分ける。作業のプロセスが開いたファイルも集める）
    pool = Parallel(n_jobs=N_JOBS)
    worker_opened = set()
    solver_info, cross = {}, {}
    probs, probe = {}, {}
    order = ["S2", "S0_s42", "S0_s123", "S0_s456", "S1_s42", "S1_s123", "S1_s456", "S1shuf_s42", "S1shuf_s123", "S1shuf_s456",
             "PH_onehot"]
    for name in order:
        t = time.time()
        if name in GPU_INPUTS:
            P, info, meta = fit_probe_torch(X[name][0], Y["train"], groups, X[name][1], DEV, pool, worker_opened)
            solver_info[name] = {"convergence": meta["convergence"],
                                 "max_abs_prob_diff_sklearn_vs_gpu_refit": meta["max_abs_prob_diff_sklearn_vs_gpu_refit"]}
        else:
            P, info = fit_probe(X[name][0], Y["train"], groups, X[name][1], pool, worker_opened)
        if name in CROSS_INPUTS:
            _, info_t, meta = fit_probe_torch(X[name][0], Y["train"], groups, X[name][1], DEV, pool, worker_opened)
            lld = [abs(a["oof_logloss"][key] - b["oof_logloss"][key]) for a, b in zip(info, info_t) if a["C"] is not None for key in a["oof_logloss"]]
            cross[name] = {"C_agree": sum(a["C"] == b["C"] for a, b in zip(info, info_t)), "n_classes": len(info),
                           "max_abs_oof_logloss_diff": max(lld), "max_abs_prob_diff_sklearn_vs_gpu_refit": float(np.abs(P - meta["P_gpu_refit"]).max()),
                           "gpu_max_abs_grad": max(v["max_abs_grad"] for v in meta["convergence"].values())}
        probs[name] = P
        probe[name] = {"dims": int(X[name][0].shape[1]), "fit": info, **probe_quality(Y["val"], P, names)}
        np.savez(STORE / f"probs_{name}.npz", val_ids=np.array(ids["val"]), p=P.astype(np.float32))
        log(f"当てはめ {name}", f"{time.time() - t:.0f}s", "平均 AP", round(probe[name]["mean_AP"], 4), "AUROC", round(probe[name]["mean_AUROC"], 4))
    checks["solver_cross_check"] = {"gpu_inputs": sorted(GPU_INPUTS), "device": torch.cuda.get_device_name(DEV) if DEV.type == "cuda" else "cpu",
                                    "by_input": cross, "gpu_fits": solver_info,
                                    "cross_inputs": sorted(CROSS_INPUTS), "rule": "照合の入力で、scikit-learn と GPU の道の採る C が全クラスで同じで、最後の当てはめの val の確率の差の最大が 1e-2 未満。"
                                            "S2 では最後の当てはめの val の確率の差の最大が 1e-2 未満（S2 の val の確率は scikit-learn の当てはめ）",
                                    "ok": all(v["C_agree"] == v["n_classes"] and v["max_abs_prob_diff_sklearn_vs_gpu_refit"] < 1e-2 for v in cross.values())
                                          and all(v["max_abs_prob_diff_sklearn_vs_gpu_refit"] < 1e-2 for v in solver_info.values())}
    log("解き方の照合", {k: (v["C_agree"], f"{v['max_abs_oof_logloss_diff']:.1e}", f"{v['max_abs_prob_diff_sklearn_vs_gpu_refit']:.1e}") for k, v in cross.items()},
        {k: f"{v['max_abs_prob_diff_sklearn_vs_gpu_refit']:.1e}" for k, v in solver_info.items()})
    probs["GT_presence"] = Y["val"].astype(np.float64)
    probe["GT_presence"] = {"dims": None, "fit": "当てはめなし（正解の在否そのもの）", **probe_quality(Y["val"], probs["GT_presence"], names)}

    # 採点
    res = M.load_results(PLAIN_VAL)
    before = full_eval(res)
    with __import__("contextlib").redirect_stdout(__import__("io").StringIO()):
        gt = M.COCO(str(ANN / "instances_val.json"))
    rev_scores = [r["score"] for r in res][::-1]
    rev = ap_only(gt, [{**r, "score": s} for r, s in zip(res, rev_scores)])
    checks["before_reproduces_record"] = {"before_AP": before["AP"], "record": RECORD_AP, "equal": before["AP"] == RECORD_AP,
                                          "reversed_scores_AP": rev, "reversed_differs": rev != RECORD_AP,
                                          "ok": before["AP"] == RECORD_AP and rev != RECORD_AP}
    present = {(i, c) for i, row in img_row["val"].items() for c in np.flatnonzero(Y["val"][row])}
    removed = [r for r in res if (r["image_id"], r["category_id"]) in present]
    d_rm = full_eval(removed)
    checks["past_d_reproduced"] = {"removal_AP": d_rm["AP"], "delta": d_rm["AP"] - before["AP"], "past_delta": PAST_D,
                                   "delta_rounded4": round(d_rm["AP"] - before["AP"], 4), "removed_preds": len(res) - len(removed),
                                   "ok": round(d_rm["AP"] - before["AP"], 4) == PAST_D}
    log("直す前", before["AP"], "逆順", rev, "(d) の差", checks["past_d_reproduced"]["delta"])
    scores = {}
    t = time.time()
    names_all = [*order, "GT_presence"]
    jobs = [(n, pw, True) for n in names_all for pw in POWERS_MAIN if not (n == "GT_presence" and pw != 1.0)]
    jobs += [(n, pw, False) for n in names_all if n != "GT_presence" for pw in POWERS_REF if pw not in POWERS_MAIN]
    got = pool(delayed(_eval_job)(probs[n], pw, full) for n, pw, full in jobs)
    main_all, ref_all = {}, {}
    for (n, pw, full), (v, op) in zip(jobs, got):
        worker_opened.update(op)
        if full:
            main_all.setdefault(n, {})[str(pw)] = {**v, "delta": deltas(v, before)}
        else:
            ref_all.setdefault(n, {})[str(pw)] = v
    for name in names_all:
        main = main_all[name]
        ref = {} if name == "GT_presence" else {str(pw): (main[str(pw)]["AP"] if str(pw) in main else ref_all[name][str(pw)]) for pw in POWERS_REF}
        best = max(ref, key=lambda k: ref[k]) if ref else None
        scores[name] = {"powers": main, "ref_powers_AP": ref, "best_power": best, "best_power_AP": ref.get(best) if best else None}
        log(f"採点 {name}", "×p の AP", round(main["1.0"]["AP"], 5), "差", round(main["1.0"]["delta"]["AP"], 5))
    log(f"採点 {len(jobs)} 件", f"{time.time() - t:.0f}s")
    gtp = scores["GT_presence"]["powers"]["1.0"]["AP"]
    checks["gt_presence_times_score_equals_removal"] = {"times_AP": gtp, "removal_AP": d_rm["AP"], "abs_diff": abs(gtp - d_rm["AP"])}

    # 規則
    def mean_ap(prefix):
        return float(np.mean([scores[f"{prefix}_s{sd}"]["powers"]["1.0"]["AP"] for sd in D.SEEDS]))
    s0, s1, s2 = mean_ap("S0"), mean_ap("S1"), scores["S2"]["powers"]["1.0"]["AP"]
    rule = {"rule": "S1 か S2 の主の直し方（点数 × 確率）の overall mAP が、S0 の主の直し方を +0.005 以上上回れば進む。"
                    "S0・S1 は三つの seed の平均（判断: 修正の文は seed の扱いを書いていない）",
            "S0_mean": s0, "S1_mean": s1, "S2": s2, "S1_minus_S0": s1 - s0, "S2_minus_S0": s2 - s0,
            "S1_meets": s1 - s0 >= MARGIN, "S2_meets": s2 - s0 >= MARGIN,
            "per_seed_S1_minus_S0": {sd: scores[f"S1_s{sd}"]["powers"]["1.0"]["AP"] - scores[f"S0_s{sd}"]["powers"]["1.0"]["AP"] for sd in D.SEEDS},
            "per_seed_S2_minus_S0": {sd: s2 - scores[f"S0_s{sd}"]["powers"]["1.0"]["AP"] for sd in D.SEEDS}}
    rule["proceed"] = rule["S1_meets"] or rule["S2_meets"]
    rule["only_S2_meets"] = rule["S2_meets"] and not rule["S1_meets"]
    rule["held"] = not checks["past_d_reproduced"]["ok"]
    rule["result"] = ("保留（過去の (d) を再現しない）" if rule["held"] else
                      ("進む（S2 だけが上回る）" if rule["only_S2_meets"] else ("進む" if rule["proceed"] else "進まない")))
    shuf = {sd: {"S1shuf": scores[f"S1shuf_s{sd}"]["powers"]["1.0"]["AP"], "S1": scores[f"S1_s{sd}"]["powers"]["1.0"]["AP"]} for sd in D.SEEDS}
    checks["shuffle_not_above_S1"] = {"by_seed": shuf, "ok": all(v["S1shuf"] <= v["S1"] for v in shuf.values())}
    checks["observed_val_diffs"] = observed_val_diffs()
    checks["S0_estimate_vs_observed"] = {"S0_mean_delta": s0 - before["AP"], "observed": checks["observed_val_diffs"]}
    opened_all = sorted(set(data_opened()) | worker_opened)
    bad = [p for p in opened_all if TEST_PAT.search(p)]
    checks["no_test_files_opened"] = {"data_files_opened": opened_all, "test_like": bad, "ok": not bad,
                                      "workers_included": True, "n_jobs": N_JOBS,
                                      "split_lists_opened": [p for p in opened_all if "/data/splits/" in p],
                                      "split_lists_note": "data/splits/ego_*.txt は動画の番号の一覧（ego_test.txt は 04・05・07 の三行）。"
                                                          "既存の fold の関数が test の動画を除くために読む。test の注釈・予測・特徴ではない",
                                      "note": "特徴のファイルは train・val・test が一つの非圧縮の npz。名前の列だけを読み、train・val の行だけを位置で読んだ"}
    D.write_json(OUT / "probe_results.json", {"task_id": D.TASK_ID, "amendment": "spec.yaml meta.amendments 2026-12-10 の修正 3",
                                              "written_at": now(), "git_head": D.git_head(), "class_names": names,
                                              "C_grid": CGRID, "n_folds": NFOLD, "towers": towers, "before": before,
                                              "past_d_removal": d_rm, "probe": probe, "scores": scores, "rule": rule,
                                              "elapsed_s": time.time() - t0})
    D.write_json(OUT / "checks.json", {"task_id": D.TASK_ID, **checks,
                                       "all_ok": all(v.get("ok", True) for v in checks.values() if isinstance(v, dict))})
    log("規則", rule["result"], {k: rule[k] for k in ("S0_mean", "S1_mean", "S2", "S1_minus_S0", "S2_minus_S0")})
    log("確かめ", {k: v.get("ok") for k, v in checks.items() if isinstance(v, dict)})


def cmd_sens(_):
    """S2 の C をクラスごとに一段ずらす確かめ（利用者の指示 2026-12-10「確かめて」。解き方の照合が基準を満たさなかったため）。
    採った C・一段下（C/10、格子の端 1e-4 では格子の外の 1e-5）・一段上（C×10）で、scikit-learn の最後の当てはめをやり直して採点する。
    採った C のやり直しは陽性対照（run の値を再現するはず）。GPU は使わない。"""
    t0 = time.time()
    R = json.loads((OUT / "probe_results.json").read_text())
    ids, _, _ = frames("train")
    idv, _, _ = frames("val")
    Y, names, _, _ = presence("train", ids)
    Xtr, _ = read_rows(D.PT_CACHE, ids)
    Xva, _ = read_rows(D.PT_CACHE, idv)
    fit = R["probe"]["S2"]["fit"]
    chosen = [f["C"] for f in fit]
    variants = {"chosen": chosen, "down": [c / 10 for c in chosen], "up": [c * 10 for c in chosen]}
    pool = Parallel(n_jobs=N_JOBS)
    jobs = [(v, c) for v in variants for c in range(len(names))]
    got = pool(delayed(_refit_job)(Xtr, Y[:, c], variants[v][c], Xva) for v, c in jobs)
    worker_opened = set()
    P = {v: np.zeros((len(idv), len(names))) for v in variants}
    for (v, c), (pv, op) in zip(jobs, got):
        P[v][:, c] = pv
        worker_opened.update(op)
    log("当てはめ直し", f"{time.time() - t0:.0f}s")
    with np.load(STORE / "probs_S2.npz") as z:
        p_run = z["p"]
    ev = pool(delayed(_eval_job)(P[v], 1.0, True) for v in variants)
    before = R["before"]
    s0 = R["rule"]["S0_mean"]
    out = {"task_id": D.TASK_ID, "written_at": now(), "git_head": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
           "why": "解き方の照合（GPU と scikit-learn の最後の当てはめの確率の差）が基準 1e-2 を満たさなかったので、S2 の採る C がずれた場合に規則の結果が変わるかを見る",
           "C": variants, "S0_mean": s0, "margin": MARGIN, "variants": {}}
    for v, (e, op) in zip(variants, ev):
        worker_opened.update(op)
        out["variants"][v] = {"AP": e["AP"], "delta": e["AP"] - before["AP"], "S2_minus_S0": e["AP"] - s0,
                              "S2_meets": e["AP"] - s0 >= MARGIN, "AP50": e["AP50"], "target_AP": e["target_AP"], "control_AP": e["control_AP"]}
        log(v, round(e["AP"], 5), "S2 − S0", round(e["AP"] - s0, 5))
    Yv, _, _, _ = presence("val", idv)
    for v in variants:
        q = probe_quality(Yv, P[v], names)
        out["variants"][v]["presence"] = {"mean_AP": q["mean_AP"], "mean_AUROC": q["mean_AUROC"]}
    out["positive_control"] = {"chosen_refit_vs_run_max_abs_prob_diff": float(np.abs(P["chosen"] - p_run).max()),
                               "chosen_AP_vs_run": [out["variants"]["chosen"]["AP"], R["scores"]["S2"]["powers"]["1.0"]["AP"]],
                               "ok": out["variants"]["chosen"]["AP"] == R["scores"]["S2"]["powers"]["1.0"]["AP"]}
    margins = []
    for c, f in enumerate(fit):
        ll = {float(k): v for k, v in f["oof_logloss"].items()}
        nb = [ll[x] for x in ll if x != f["C"]]
        margins.append({"class": names[c], "C": f["C"], "oof_logloss": ll[f["C"]], "next_best_gap": min(nb) - ll[f["C"]]})
    out["oof_logloss_margin"] = margins
    opened = sorted(set(data_opened()) | worker_opened)
    out["no_test_files_opened"] = {"test_like": [x for x in opened if TEST_PAT.search(x)], "ok": not any(TEST_PAT.search(x) for x in opened)}
    out["rule_changes"] = any(out["variants"][v]["S2_meets"] for v in variants)
    out["elapsed_s"] = round(time.time() - t0, 1)
    (OUT / "sensitivity_S2_C.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    log("書いた", OUT / "sensitivity_S2_C.json", "規則が変わるか", out["rule_changes"])


def detector_max(res, img_row, n, k):
    """検出塔単独の予測から、フレームごと・クラスごとの最大の点数（予測の無いクラスは 0。予測は一枚 300 個）。"""
    S = np.zeros((n, k))
    for r in res:
        i, c = img_row[r["image_id"]], r["category_id"]
        if r["score"] > S[i, c]:
            S[i, c] = r["score"]
    return S


def cmd_stack(_):
    """修正 3 の続きの確かめ（利用者の指示 2026-12-10）。学習なし、val と保存済みの予測だけ。点数を直して mAP を出す手順は行わない。
    1. 検出塔自身の在否: val のフレームごと・クラスごとの最大の点数を在否の予測として、S0・S1・S2 と同じ指標（val、Retractor を除く 14 クラス）。
    2. 足し合わせ: 入力 (i) 最大の点数 15 個、(ii) (i)+S0（seed ごと）、(iii) (i)+S2。val の二本の動画（09・10）を入れ替え、片方で当てはめ、もう片方で測る。
       当てはめは run と同じ（標準化 + L2 のロジスティック回帰、同じ C の格子、折りの外の log loss で C を選ぶ）。動画が一本なので、
       C の選定の分割は当てはめる動画を時間の順に 5 つの連続した塊に分けたもの（判断）。
       当てはめる動画で一定のクラスは当てはめられない（その動画の平均を予測とする。三つの入力で同じ）。
       主の値（判断、結果の前に置く）: 当てはめられ（当てはめる動画に在と不在の両方）、測れる（測る動画に在る）(向き, クラス) の組の平均適合率の平均。
       S0 は三つの seed の平均で比べ、seed ごとも並べる。向きごとの値も並べる。"""
    t0 = time.time()
    R = json.loads((OUT / "probe_results.json").read_text())
    idv, _, _ = frames("val")
    Y, names, img_row, _ = presence("val", idv)
    n, k = Y.shape
    vids = np.array([C.video_of(f) for f in idv])
    res = M.load_results(PLAIN_VAL)
    S = detector_max(res, img_row, n, k)
    q_det = probe_quality(Y, S, names)
    part1 = {"detector_max_score": {"mean_AP": q_det["mean_AP"], "mean_AUROC": q_det["mean_AUROC"], "n_classes": q_det["n_classes"],
                                    "per_class": q_det["per_class"], "preds_per_image": 300}}
    for nm in [*[f"S0_s{sd}" for sd in D.SEEDS], *[f"S1_s{sd}" for sd in D.SEEDS], "S2", "PH_onehot"]:
        pq = R["probe"][nm]
        part1[nm] = {"mean_AP": pq["mean_AP"], "mean_AUROC": pq["mean_AUROC"], "n_classes": pq["n_classes"],
                     "per_class_AP": {c: v.get("AP") for c, v in pq["per_class"].items()}}
    log("検出塔自身の在否", round(q_det["mean_AP"], 4), round(q_det["mean_AUROC"], 4))

    feats, _ = read_rows(D.PT_CACHE, idv)
    inputs = {"i_det": S}
    for sd in D.SEEDS:
        with np.load(D.O / f"signals/phase/s{sd}/P8_val.npz") as z:
            assert [str(x) for x in z["frame_ids"]] == idv
            inputs[f"ii_det+S0_s{sd}"] = np.hstack([S, z["x"].astype(np.float64)])
    inputs["iii_det+S2"] = np.hstack([S, feats.astype(np.float64)])
    dirs = {"09->10": ("09", "10"), "10->09": ("10", "09")}
    pool = Parallel(n_jobs=N_JOBS)
    plan, cv_jobs = {}, []
    for dn, (fv, ev) in dirs.items():
        fi, ei = np.flatnonzero(vids == fv), np.flatnonzero(vids == ev)
        blocks = np.zeros(len(fi), int)
        for b, part in enumerate(np.array_split(np.arange(len(fi)), NFOLD)):
            blocks[part] = b
        splits = list(GroupKFold(n_splits=NFOLD).split(fi, groups=blocks))
        fittable = [c for c in range(k) if Y[fi, c].min() != Y[fi, c].max()]
        evaluable = [c for c in range(k) if Y[ei, c].sum() > 0 and Y[ei, c].min() != Y[ei, c].max()]
        plan[dn] = {"fit_video": fv, "eval_video": ev, "fi": fi, "ei": ei, "splits": splits, "fittable": fittable, "evaluable": evaluable,
                    "main": [c for c in evaluable if c in fittable]}
        for inp, X in inputs.items():
            for c in fittable:
                for Cv in CGRID:
                    cv_jobs.append((dn, inp, c, Cv))
    got = pool(delayed(_cv_job)(inputs[inp][plan[dn]["fi"]], Y[plan[dn]["fi"], c], plan[dn]["splits"], Cv) for dn, inp, c, Cv in cv_jobs)
    worker_opened = set()
    ll = {}
    for (dn, inp, c, Cv), (v, op) in zip(cv_jobs, got):
        ll.setdefault((dn, inp, c), {})[Cv] = v
        worker_opened.update(op)
    best = {key: min(CGRID, key=lambda v: (d[v], v)) for key, d in ll.items()}
    keys = sorted(best)
    refit = pool(delayed(_refit_job)(inputs[inp][plan[dn]["fi"]], Y[plan[dn]["fi"], c], best[(dn, inp, c)], inputs[inp][plan[dn]["ei"]])
                 for dn, inp, c in keys)
    pred = {}
    for (dn, inp, c), (pv, op) in zip(keys, refit):
        pred[(dn, inp, c)] = pv
        worker_opened.update(op)
    log("足し合わせの当てはめ", len(cv_jobs), "件", f"{time.time() - t0:.0f}s")

    part2 = {"directions": {}, "inputs": {}}
    for dn, pl in plan.items():
        ei, fi = pl["ei"], pl["fi"]
        part2["directions"][dn] = {"fit_video": pl["fit_video"], "eval_video": pl["eval_video"], "n_fit": len(fi), "n_eval": len(ei),
                                   "fittable": [names[c] for c in pl["fittable"]], "evaluable": [names[c] for c in pl["evaluable"]],
                                   "main_classes": [names[c] for c in pl["main"]],
                                   "evaluable_not_fittable": [names[c] for c in pl["evaluable"] if c not in pl["fittable"]]}
    for inp in [*inputs, "raw_det_max"]:
        rows, by_dir = [], {}
        for dn, pl in plan.items():
            ei, fi = pl["ei"], pl["fi"]
            per = {}
            for c in pl["evaluable"]:
                y = Y[ei, c]
                if inp == "raw_det_max":
                    pv = S[ei, c]
                elif c in pl["fittable"]:
                    pv = pred[(dn, inp, c)]
                else:
                    pv = np.full(len(ei), Y[fi, c].mean())
                per[names[c]] = {"AP": float(average_precision_score(y, pv)), "AUROC": float(roc_auc_score(y, pv)),
                                 "positives": int(y.sum()), "fittable": c in pl["fittable"],
                                 "C": best.get((dn, inp, c)) if inp != "raw_det_max" else None}
            main = [per[names[c]] for c in pl["main"]]
            by_dir[dn] = {"per_class": per, "main_mean_AP": float(np.mean([v["AP"] for v in main])),
                          "main_mean_AUROC": float(np.mean([v["AUROC"] for v in main])), "n_main": len(main),
                          "all_evaluable_mean_AP": float(np.mean([v["AP"] for v in per.values()]))}
            rows += main
        part2["inputs"][inp] = {"by_direction": by_dir, "main_mean_AP": float(np.mean([v["AP"] for v in rows])),
                                "main_mean_AUROC": float(np.mean([v["AUROC"] for v in rows])), "n_pairs": len(rows)}
    I = part2["inputs"]
    ii = float(np.mean([I[f"ii_det+S0_s{sd}"]["main_mean_AP"] for sd in D.SEEDS]))
    cmp_ = {"i": I["i_det"]["main_mean_AP"], "ii_seed_mean": ii, "iii": I["iii_det+S2"]["main_mean_AP"],
            "ii_minus_i": ii - I["i_det"]["main_mean_AP"], "iii_minus_i": I["iii_det+S2"]["main_mean_AP"] - I["i_det"]["main_mean_AP"],
            "ii_per_seed_minus_i": {sd: I[f"ii_det+S0_s{sd}"]["main_mean_AP"] - I["i_det"]["main_mean_AP"] for sd in D.SEEDS}}
    cmp_["ii_above_i"], cmp_["iii_above_i"] = cmp_["ii_minus_i"] > 0, cmp_["iii_minus_i"] > 0
    cmp_["by_direction"] = {dn: {"ii_minus_i": float(np.mean([I[f"ii_det+S0_s{sd}"]["by_direction"][dn]["main_mean_AP"] for sd in D.SEEDS]))
                                 - I["i_det"]["by_direction"][dn]["main_mean_AP"],
                                 "iii_minus_i": I["iii_det+S2"]["by_direction"][dn]["main_mean_AP"] - I["i_det"]["by_direction"][dn]["main_mean_AP"]}
                            for dn in plan}
    part2["comparison"] = cmp_
    opened = sorted(set(data_opened()) | worker_opened)
    out = {"task_id": D.TASK_ID, "written_at": now(), "elapsed_s": round(time.time() - t0, 1),
           "git_head": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
           "instruction": "修正 3 の続きの確かめ（利用者の指示 2026-12-10）。学習なし、val と保存済みの予測だけ、test は読まない。点数を直す手順は行わない",
           "part1_presence": part1, "part2_stack": part2,
           "C_selection": "当てはめる動画を時間の順に 5 つの連続した塊に分け（GroupKFold）、折りの外の log loss で C を選ぶ。格子は run と同じ",
           "no_test_files_opened": {"test_like": [x for x in opened if TEST_PAT.search(x)], "ok": not any(TEST_PAT.search(x) for x in opened)}}
    (OUT / "stack.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    log("書いた", OUT / "stack.json", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in cmp_.items() if k != "by_direction"})


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    sub.add_parser("sens")
    sub.add_parser("stack")
    a = ap.parse_args()
    {"run": cmd_run, "sens": cmd_sens, "stack": cmd_stack}[a.cmd](a)


if __name__ == "__main__":
    main()
