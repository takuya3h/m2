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
    os.environ[_k] = "4"  # 回っている学習と CPU を取り合わない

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

def fit_probe(Xtr, Ytr, groups, Xva):
    """クラスごとに L2 のロジスティック回帰。C は train の中の動画単位の 5 分割の、折りの外の予測をまとめた log loss で選ぶ。"""
    n, k = Ytr.shape
    P = np.zeros((len(Xva), k))
    info = []
    splits = list(GroupKFold(n_splits=NFOLD).split(Xtr, Ytr[:, 0], groups))
    for c in range(k):
        y = Ytr[:, c]
        if y.min() == y.max():
            P[:, c] = float(y[0])
            info.append({"C": None, "note": "train で一定"})
            continue
        ll = {}
        for Cv in CGRID:
            oof = np.zeros(n)
            for tr, te in splits:
                if y[tr].min() == y[tr].max():
                    oof[te] = y[tr].mean()
                    continue
                pipe = make_pipeline(StandardScaler(), LogisticRegression(C=Cv, max_iter=5000))
                pipe.fit(Xtr[tr], y[tr])
                oof[te] = pipe.predict_proba(Xtr[te])[:, 1]
            ll[Cv] = float(log_loss(y, np.clip(oof, 1e-7, 1 - 1e-7)))
        best = min(CGRID, key=lambda v: (ll[v], v))
        pipe = make_pipeline(StandardScaler(), LogisticRegression(C=best, max_iter=5000)).fit(Xtr, y)
        P[:, c] = pipe.predict_proba(Xva)[:, 1]
        info.append({"C": best, "C_at_grid_edge": best in (CGRID[0], CGRID[-1]), "oof_logloss": ll})
    return P, info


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

    # 当てはめ
    probs, probe = {}, {}
    order = ["S0_s42", "S0_s123", "S0_s456", "S1_s42", "S1_s123", "S1_s456", "S1shuf_s42", "S1shuf_s123", "S1shuf_s456",
             "S2", "PH_onehot"]
    for name in order:
        t = time.time()
        P, info = fit_probe(X[name][0], Y["train"], groups, X[name][1])
        probs[name] = P
        probe[name] = {"dims": int(X[name][0].shape[1]), "fit": info, **probe_quality(Y["val"], P, names)}
        np.savez(STORE / f"probs_{name}.npz", val_ids=np.array(ids["val"]), p=P.astype(np.float32))
        log(f"当てはめ {name}", f"{time.time() - t:.0f}s", "平均 AP", round(probe[name]["mean_AP"], 4), "AUROC", round(probe[name]["mean_AUROC"], 4))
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
    for name in [*order, "GT_presence"]:
        t = time.time()
        main = {}
        for pw in POWERS_MAIN:
            if name == "GT_presence" and pw != 1.0:
                continue
            ev = full_eval(rescore(res, img_row["val"], probs[name], pw))
            main[str(pw)] = {**ev, "delta": deltas(ev, before)}
        ref = {}
        if name != "GT_presence":
            for pw in POWERS_REF:
                ref[str(pw)] = main[str(pw)]["AP"] if str(pw) in main else ap_only(gt, rescore(res, img_row["val"], probs[name], pw))
        best = max(ref, key=lambda k: ref[k]) if ref else None
        scores[name] = {"powers": main, "ref_powers_AP": ref, "best_power": best, "best_power_AP": ref.get(best) if best else None}
        log(f"採点 {name}", f"{time.time() - t:.0f}s", "×p の AP", round(main["1.0"]["AP"], 5), "差", round(main["1.0"]["delta"]["AP"], 5))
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
    data_opened = sorted({p for p in OPENED if not ("/.venv" in p or "/lib/python" in p or p.endswith((".py", ".pyc", ".so")))})
    bad = [p for p in data_opened if TEST_PAT.search(p)]
    checks["no_test_files_opened"] = {"data_files_opened": data_opened, "test_like": bad, "ok": not bad,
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


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    a = ap.parse_args()
    {"run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
