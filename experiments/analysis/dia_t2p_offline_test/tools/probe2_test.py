"""修正 13（spec.yaml meta.amendments 2026-12-11 の四件目、利用者の決定）: 修正 11・12 の学習なしの形を test で採点する。
GPU を使わない（CUDA を見えなくする）。塔も interface も学習しない。test は採点にだけ使い、設定を選ばない。

    python probe2_test.py main   主の値と、先に通す基準・val の一致の確かめ。出力 $A/probe2/p13.json
    python probe2_test.py ref    参考の値（修正 11・12 の表のほかの重みと版）。p13.json に足す
    python probe2_test.py s1     時間ヘッドの中間（S1）の test を CPU の順伝播で作る（利用者が許したときだけ回す）

決めたこと（test を見る前。報告にも書く）
- 主の値は修正 13 の本文で固定した設定: 表引き 2a 重み 0.25・2b 重み 0.5・3_sig 重み 0.5、枠ごとの付け直し 19 次元・275 次元の
  時間ヘッドの中間・logit に足す・重み 0.25。test の値で選び直さない。test の規則は置かれていないので判定を書かない。
- 出やすさの表は修正 11 と同じ関数（probe2.phase_inputs）で train から作る（決定的）。val の logit の配列が p23_inputs.npz と、
  主の設定の val の値が p23.json と一致することで、修正 11 の表と同じものと確かめる。
- 枠ごとの当てはめは保存していなかったので、修正 11・12 と同じ材料・同じ C（box.json・p12.json に記録した値）で当て直す（決定的。
  C を選び直さない）。val の枠の平均適合率が box.json・p12.json と、主の設定の val の付け直しの値が p12.json と一致することを確かめる。
- 予測の工程は工程塔の seed 42・123・456 の P8 の test。「その平均」は三つの seed の値（mAP・群の AP・差）の平均。
  入れ替えの対照は同じ seed の P8shuf の test（本契約の E で作った。対応 mapping_test.json を当てた P8 と一致することを確かめる）。
- 枠ごとの当てはめは seed 42 の入力で当てたもの。時間ヘッドの中間は seed ごとに表現の空間が違うので、その腕は seed 42 だけ。
  工程の確率の腕（参考）は確率の意味が seed で揃うので、seed 42 の入力で当てたものに三つの seed の P8 の test を入れる。
- 3_gate の確からしさは、予測・入れ替えではその工程の確率の最大、正解の工程では seed 42 の予測の確率の最大（修正 11 と同じ）。
- test に disinfection のフレームは無い（0 件）。正解の工程は採点の経路（dt_common.sequences の TEST_KEY）で読む。
"""
from __future__ import annotations

import os

os.environ["CUDA_VISIBLE_DEVICES"] = ""  # 修正 13: GPU を使用しない
for _k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_k] = "1"

import argparse  # noqa: E402
import contextlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import probe2 as Q  # noqa: E402  open の監査の仕組みも入る（probe の冒頭）
from joblib import Parallel, delayed  # noqa: E402

P, D, M = Q.P, Q.D, Q.M
PLAIN_TEST = D.O / "p1_final/test_preds/plain.json.gz"
TEST_RECORD = 0.5085214694781
LOCAL_RECORD = D.ANALYSIS / "p1_final/scores/test/plain.json"
PAIR = "origin/feat/dia-p2t-offline-test-andrew"
PAIR_DIR = "experiments/analysis/dia_p2t_offline_test/scores/test"
INST_TEST = D.O / "signals/det/final/D0-INST-UQ_test.npz"
D0_TEST = D.O / "signals/det/final/D0_test.npz"
MAP_TEST = D.O / "signals/shuffle_map/mapping_test.json"
S1_TEST = Q.STORE / "S1_s42_test.npz"
MODELS = Q.STORE / "p13_box_models.joblib"
OUTJ = Q.OUT / "p13.json"
MAIN_TABLE = (("2a", 0.25), ("2b", 0.5), ("3_sig", 0.5))
MAIN_BOX = ((19, "logit0.25"), (275, "logit0.25"))
METHODS = ("replace", "logit0.25", "logit0.5", "logit1.0")
ADDS = ("det", "1a", "1b", "1e", "gtph")
SRCS = (*[f"pred_s{sd}" for sd in D.SEEDS], *[f"shuf_s{sd}" for sd in D.SEEDS], "gt")
BOX_SRCS = {"det": ("-",), "1a": tuple(f"pred_s{sd}" for sd in D.SEEDS), "1b": ("pred_s42",), "1e": ("shuf_s42",), "gtph": ("gt",)}


# ---- 作業のプロセスの採点（val と test） ----

_W: dict = {}


def test_frames():
    seqs = D.sequences(D.fold()["test"], allow_test=D.TEST_KEY)
    ids = [f for _, fr, _ in seqs for f in fr]
    labels = np.concatenate([lab for _, _, lab in seqs])
    Y, names, img_row, nimg = P.presence("test", ids)
    return {"ids": ids, "labels": labels, "seqs": seqs, "Y": Y, "img_row": img_row, "nimg": nimg, "names": names}


def _psetup(part):
    if part not in _W:
        if part == "val":
            _W["val"] = Q._wsetup()
        else:
            T = test_frames()
            res = M.load_results(PLAIN_TEST)
            w = {"res": res, "row": np.array([T["img_row"][r["image_id"]] for r in res]),
                 "cat": np.array([r["category_id"] for r in res]), "s": np.array([r["score"] for r in res], np.float64)}
            with contextlib.redirect_stdout(io.StringIO()):
                w["gt"] = M.COCO(str(P.ANN / "instances_test.json"))
            _W["test"] = w
    return _W[part]


def _pjob(part, mode, arr):
    """mode: none（そのまま）、logit（logit(s) + arr[行, クラス]）、vec（点数の列をそのまま）。"""
    w = _psetup(part)
    s = w["s"]
    if mode == "none":
        new = s
    elif mode == "logit":
        new = Q.logit(s, Q.EPS_S) + arr[w["row"], w["cat"]]
    elif mode == "vec":
        new = arr
    else:
        raise ValueError(mode)
    return Q.fast_eval(w["gt"], [{**r, "score": float(v)} for r, v in zip(w["res"], new)]), P.data_opened()


def run(jobs, opened):
    names = list(jobs)
    t = time.time()
    got = Parallel(n_jobs=Q.JOBS)(delayed(_pjob)(*jobs[n]) for n in names)
    out = {}
    for n, (v, op) in zip(names, got):
        out[n] = v
        opened.update(op)
    Q.log(f"採点 {len(names)} 件", f"{time.time() - t:.0f}s")
    return out


def row_of(v, plain):
    return {**{m: v[m] for m in ("AP", "AP50", "target_AP", "control_AP")}, "per_class_ap": v["per_class_ap"], "delta": Q.delta(v, plain)}


# ---- 表引き ----

def table_arrays(pi, conf, a, d, sig, keep):
    L2a = Q.logit(pi @ a, Q.EPS_P)
    L2b = L2a - Q.logit(pi @ d, Q.EPS_P)
    out = {}
    for w in Q.WEIGHTS:
        base = w * L2a
        v = {"2a": base, "2b": w * L2b, "3_sig": base * sig[None, :]}
        for t in Q.TAUS:
            g = (conf >= t).astype(np.float64)[:, None]
            v[f"3_gate{t}"] = base * g
            v[f"3_gate{t}_sig"] = base * g * sig[None, :]
        for k, A in v.items():
            if keep(k, w):
                out[(k, w)] = A
    return out, L2a, L2b


def test_sources(T):
    pi, conf, rec = {}, {}, {}
    m = json.loads(MAP_TEST.read_text())["mapping"]
    assert set(m) == set(T["ids"])
    row = {f: i for i, f in enumerate(T["ids"])}
    perm = [row[m[f]] for f in T["ids"]]
    for sd in D.SEEDS:
        for kind, fn in (("pred", "P8_test"), ("shuf", "P8shuf_test")):
            path = D.O / f"signals/phase/s{sd}/{fn}.npz"
            with np.load(path) as z:
                assert [str(x) for x in z["frame_ids"]] == T["ids"], path
                pi[f"{kind}_s{sd}"] = z["x"].astype(np.float64)
            rec[f"{kind}_s{sd}"] = {"path": str(path), "sha256": D.sha256(path)}
        rec[f"shuf_s{sd}"]["equals_pred_with_mapping_test"] = bool(np.array_equal(pi[f"shuf_s{sd}"], pi[f"pred_s{sd}"][perm]))
    pi["gt"] = np.eye(len(D.phase8()))[D.map98()[T["labels"]]]
    for k in pi:
        conf[k] = pi["pred_s42" if k == "gt" else k].max(1)
    return pi, conf, rec, perm


# ---- 枠ごとの当てはめ ----

def _fit_predict(X, y, Cv, Xs):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    m = make_pipeline(StandardScaler(), LogisticRegression(C=Cv, max_iter=3000)).fit(X, y)
    outs = []
    for Xv in Xs:
        o = np.zeros((len(Xv), Q.BG + 1))
        o[:, m.classes_] = m.predict_proba(Xv)
        outs.append(o)
    return m, outs, P.data_opened()


def load_inst_test(ids):
    with np.load(INST_TEST) as z:
        fid = [str(x) for x in z["frame_ids"]]
        pos = {f: i for i, f in enumerate(fid)}
        assert sorted(fid) == sorted(ids)
        return z["x"][[pos[f] for f in ids]].astype(np.float64)


def map_preds(res, img_row, inst, ann_path):
    ann = json.loads(ann_path.read_text())
    wh = {im["id"]: (im["width"], im["height"]) for im in ann["images"]}
    row = np.array([img_row[r["image_id"]] for r in res])
    cat = np.array([r["category_id"] for r in res])
    s = np.array([r["score"] for r in res], np.float64)
    bb = np.array([r["bbox"] for r in res], np.float64)
    W = np.array([wh[r["image_id"]][0] for r in res], np.float64)
    H = np.array([wh[r["image_id"]][1] for r in res], np.float64)
    box = np.stack([(bb[:, 0] + bb[:, 2] / 2) / W, (bb[:, 1] + bb[:, 3] / 2) / H, bb[:, 2] / W, bb[:, 3] / H], 1)
    dist = np.abs(inst[row][:, :, 15:19] - box[:, None, :]).max(-1)
    kk = dist.argmin(1)
    hit = dist[np.arange(len(res)), kk] < 1e-4
    ti = np.flatnonzero(hit)
    sdiff = float(np.abs(inst[row[ti], kk[ti], cat[ti]] - s[ti]).max())
    stats = {"preds": len(res), "targets": int(hit.sum()), "target_frac": float(hit.mean()),
             "queries_with_preds": len({(int(a), int(b)) for a, b in zip(row[ti], kk[ti])}), "queries_total": int(inst.shape[0] * inst.shape[1]),
             "max_abs_score_diff": sdiff, "ok": sdiff < 1e-6}
    return {"s": s, "ti": ti, "rr": row[ti], "kq": kk[ti], "cc": cat[ti]}, stats


def rescore_vecs(mp, Pm, n, K, methods):
    s, ti = mp["s"], mp["ti"]
    p_hat = Pm.reshape(n, K, -1)[mp["rr"], mp["kq"], mp["cc"]]
    out = {}
    for mth in methods:
        if mth == "replace":
            v = s.copy()
            v[ti] = p_hat
        else:
            w = float(mth[5:])
            v = Q.logit(s, Q.EPS_S)
            v[ti] += w * Q.logit(p_hat, Q.EPS_P)
        out[mth] = v
    return out


def box_inputs(S, T):
    ids = {"train": S["train"]["ids"], "val": S["val"]["ids"]}
    inst, tgt = {}, {}
    for part in ("train", "val"):
        inst[part], tgt[part] = Q.load_inst(part, ids[part])
    inst["test"] = load_inst_test(T["ids"])
    with np.load(D.O / "probe/S1_s42.npz") as z:
        assert [str(x) for x in z["train_ids"]] == ids["train"] and [str(x) for x in z["val_ids"]] == ids["val"]
        s1 = {part: z[part].astype(np.float64) for part in ("train", "val")}
    ph = {"1b": dict(s1), "1e": {part: P.shuffle_with_map(part, ids[part], s1[part])[0] for part in ("train", "val")}, "1a": {}}
    for part in ("train", "val"):
        with np.load(Q.P8[part]) as z:
            assert [str(x) for x in z["frame_ids"]] == ids[part]
            ph["1a"][part] = z["x"].astype(np.float64)
    m99 = np.eye(len(D.phase9()))
    ph["gtph"] = {"train": m99[S["train"]["labels"]], "val": m99[S["val"]["labels"]]}
    return inst, tgt, ph


def test_phase_feats(T, pi, perm):
    f = {"1a": {k: pi[k] for k in BOX_SRCS["1a"]}, "gtph": {"gt": np.eye(len(D.phase9()))[T["labels"]]}, "det": {"-": None}}
    if S1_TEST.exists():
        with np.load(S1_TEST) as z:
            assert [str(x) for x in z["test_ids"]] == T["ids"]
            s1t = z["test"].astype(np.float64)
        f["1b"] = {"pred_s42": s1t}
        f["1e"] = {"shuf_s42": s1t[perm]}
    return f


def feat(det, extra, K):
    return det if extra is None else np.hstack([det, np.repeat(extra, K, 0)])


# ---- 主の値 ----

def cmd_main(_):
    t0 = time.time()
    S = Q.setup()
    T = test_frames()
    opened: set = set()
    names = S["names"]
    assert T["names"] == names
    n_t, K = len(T["ids"]), 11
    chk = {"frames_test": {"frames": n_t, "ann_images": T["nimg"], "ok": n_t == 4265 and T["nimg"] == 4265},
           "frames_train_val": Q.frames_check(S), "no_gpu": Q.gpu_check()}
    loc = json.loads(LOCAL_RECORD.read_text())["metrics"]["AP"]
    pr = subprocess.run(["git", "-C", str(D.ROOT), "show", f"{PAIR}:{PAIR_DIR}/plain.json"], capture_output=True, text=True)
    pair = json.loads(pr.stdout)["metrics"]["AP"] if pr.returncode == 0 else None
    chk["records_agree"] = {"local_p1_final": loc, "pair_branch": pair, "amendment_value": TEST_RECORD,
                            "ok": loc == TEST_RECORD and pair is not None and abs(pair - TEST_RECORD) < 1e-13}
    res_t = M.load_results(PLAIN_TEST)
    B_t = P.detector_max(res_t, T["img_row"], n_t, len(names))
    with np.load(D0_TEST) as z:
        fid = [str(x) for x in z["frame_ids"]]
        pos = {f: i for i, f in enumerate(fid)}
        d0 = z["x"][[pos[f] for f in T["ids"]]].astype(np.float64)
    chk["B_test_vs_D0_test"] = {"max_abs_diff": float(np.abs(B_t - d0).max()), "ok": float(np.abs(B_t - d0).max()) < 1e-6}

    # 表
    a, d, pi_v, info = Q.phase_inputs(S)
    sig = np.array([nm in M.read_groups()["target"] for nm in names], np.float64)
    st = np.load(Q.STORE / "p23_inputs.npz")
    rep = {}
    for src in ("pred", "gt"):
        _, L2a, L2b = table_arrays(pi_v[src], pi_v["pred"].max(1), a, d, sig, lambda k, w: False)
        rep[src] = {"2a": bool(np.array_equal(L2a, st[f"L_2a_{src}"])), "2b": bool(np.array_equal(L2b, st[f"L_2b_{src}"]))}
    chk["tables_reproduce_p23_inputs"] = {"by_src": rep, "ok": all(all(v.values()) for v in rep.values())}
    pi_t, conf_t, src_rec, perm = test_sources(T)
    chk["shuffle_test_equals_mapping"] = {k: v["equals_pred_with_mapping_test"] for k, v in src_rec.items() if k.startswith("shuf")}
    chk["shuffle_test_equals_mapping"]["ok"] = all(chk["shuffle_test_equals_mapping"].values())
    is_main = lambda k, w: (k, w) in MAIN_TABLE  # noqa: E731
    jobs = {"pass_none|test": ("test", "none", None), "pass_logit|test": ("test", "vec", Q.logit(np.array([r["score"] for r in res_t], np.float64), Q.EPS_S)),
            "pass_none|val": ("val", "none", None)}
    for src in ("pred", "gt"):
        arrs, _, _ = table_arrays(pi_v[src], pi_v["pred"].max(1), a, d, sig, is_main)
        for (k, w), A in arrs.items():
            jobs[f"val|{k}|{src}|{w}"] = ("val", "logit", A)
    for src in SRCS:
        arrs, _, _ = table_arrays(pi_t[src], conf_t[src], a, d, sig, is_main)
        for (k, w), A in arrs.items():
            jobs[f"{k}|{src}|{w}"] = ("test", "logit", A)

    # 枠ごと
    inst, tgt, ph = box_inputs(S, T)
    tf = test_phase_feats(T, pi_t, perm)
    p12 = Q.D.read_json(Q.OUT / "p12.json")
    Cs = {k: v["C"] for k, v in p12["fits"].items()}
    y = tgt["train"].reshape(-1)
    fit_jobs, fit_keys = [], []
    for dv in (19, 275):
        det = {part: inst[part][..., :dv].reshape(-1, dv) for part in ("train", "val", "test")}
        for add in ADDS:
            X = feat(det["train"], None if add == "det" else ph[add]["train"], K)
            Xs = [feat(det["val"], None if add == "det" else ph[add]["val"], K)]
            srcs = [s_ for s_ in BOX_SRCS[add] if s_ in tf.get(add, {})]
            Xs += [feat(det["test"], tf[add][s_], K) for s_ in srcs]
            fit_jobs.append(delayed(_fit_predict)(X, y, Cs[f"{dv}|{add}"], Xs))
            fit_keys.append((dv, add, srcs))
    t = time.time()
    fitted = Parallel(n_jobs=Q.JOBS)(fit_jobs)
    Q.log("当てはめ", f"{time.time() - t:.0f}s")
    models, Pv, Pt, fitq = {}, {}, {}, {}
    for (dv, add, srcs), (m, outs, op) in zip(fit_keys, fitted):
        opened.update(op)
        models[f"{dv}|{add}"] = m
        Pv[(dv, add)] = outs[0]
        for s_, o in zip(srcs, outs[1:]):
            Pt[(dv, add, s_)] = o
        q = Q.box_quality(tgt["val"].reshape(-1), outs[0], names)["mean_AP"]
        ref = p12["fits"][f"{dv}|{add}"]["box_mean_AP"]
        fitq[f"{dv}|{add}"] = {"C": Cs[f"{dv}|{add}"], "val_box_mean_AP": q, "p12_box_mean_AP": ref, "equal": q == ref}
    chk["box_refit_reproduces_p12"] = {"by_model": fitq, "ok": all(v["equal"] for v in fitq.values())}
    joblib.dump(models, MODELS)
    np.savez(Q.STORE / "p13_box_probs_test.npz", **{f"{dv}_{add}_{s_}": v for (dv, add, s_), v in Pt.items()})
    mp_v, st_v = map_preds(S["res"], S["val"]["img_row"], inst["val"], P.ANN / "instances_val.json")
    mp_t, st_t = map_preds(res_t, T["img_row"], inst["test"], P.ANN / "instances_test.json")
    chk["box_mapping"] = {"val": st_v, "test": st_t, "ok": st_v["ok"] and st_t["ok"]}
    n_v = len(S["val"]["ids"])
    for dv, mth in MAIN_BOX:
        for add in ADDS:
            if add == "1a":
                continue
            jobs[f"val|box|{dv}|{add}|{mth}"] = ("val", "vec", rescore_vecs(mp_v, Pv[(dv, add)], n_v, K, (mth,))[mth])
            for s_ in BOX_SRCS[add]:
                if (dv, add, s_) in Pt:
                    jobs[f"box|{dv}|{add}|{s_}|{mth}"] = ("test", "vec", rescore_vecs(mp_t, Pt[(dv, add, s_)], n_t, K, (mth,))[mth])
    got = run(jobs, opened)
    plain = got["pass_none|test"]
    before_v = Q.D.read_json(Q.OUT / "base.json")["before"]
    chk["pass_through_reproduces_test_record"] = {"none": got["pass_none|test"]["AP"], "logit": got["pass_logit|test"]["AP"],
                                                  "ok": got["pass_none|test"]["AP"] == TEST_RECORD == got["pass_logit|test"]["AP"]}
    p23 = Q.D.read_json(Q.OUT / "p23.json")["rows"]
    vrep = {}
    for k, v in got.items():
        if k.startswith("val|"):
            kk = k[4:]
            rec = p12["rows"][kk[4:]]["AP"] if kk.startswith("box|") else p23[kk]["AP"]
            vrep[kk] = {"this": v["AP"], "recorded": rec, "equal": v["AP"] == rec}
    chk["val_main_reproduces_records"] = {"rows": vrep, "pass_none_val": got["pass_none|val"]["AP"] == before_v["AP"],
                                          "ok": all(v["equal"] for v in vrep.values()) and got["pass_none|val"]["AP"] == before_v["AP"]}
    rows = {k: row_of(v, plain) for k, v in got.items() if not k.startswith(("val|", "pass_"))}
    out = {"task_id": D.TASK_ID, "amendment": "spec.yaml meta.amendments 2026-12-11 の修正 13", "written_at": P.now(), "git_head": D.git_head(),
           "fixed_settings": {"table": [list(x) for x in MAIN_TABLE], "box": [[dv, "1b", m] for dv, m in MAIN_BOX],
                              "fixed_in": "修正 13 の本文（spec.yaml、commit e9b4c6d5 で採点の前に push）"},
           "plain_test": row_of(plain, plain), "rows": rows, "summary": summarize(rows),
           "s1_test": {"exists": S1_TEST.exists(), "path": str(S1_TEST)}, "inputs": {"plain_test": {"path": str(PLAIN_TEST), "sha256": D.sha256(PLAIN_TEST)},
           "inst_test": {"path": str(INST_TEST), "sha256": D.sha256(INST_TEST)}, "sources": src_rec},
           "checks": chk, "learned_reference": learned(), "decisions": __doc__.split("決めたこと（test を見る前。報告にも書く）")[1].strip(),
           "test_files_opened": sorted(p for p in (set(P.data_opened()) | opened) if P.TEST_PAT.search(p) or "instances_test" in p),
           "elapsed_s": time.time() - t0}
    D.write_json(OUTJ, out)
    Q.log("主の値", {k: round(v["delta"]["AP"], 4) for k, v in rows.items()})
    Q.log("確かめ", {k: v.get("ok") for k, v in chk.items() if isinstance(v, dict)})


def summarize(rows):
    """設定ごとに、seed の値・その平均・予測 − 入れ替え。"""
    out = {}
    keys = {}
    for k in rows:
        parts = k.split("|")
        if parts[0] == "box":
            setting, src = "|".join(["box", parts[1], parts[4]]), parts[3]
            arm = parts[2]
        else:
            setting, src, arm = f"{parts[0]}|{parts[2]}", parts[1], "table"
        keys.setdefault(setting, []).append((arm, src, k))
    for setting, lst in keys.items():
        o = {}
        by = {(arm, src): rows[k] for arm, src, k in lst}
        for arm in sorted({a_ for a_, _ in by}):
            sub = {src: v for (a_, src), v in by.items() if a_ == arm}
            preds = [sub[f"pred_s{sd}"] for sd in D.SEEDS if f"pred_s{sd}" in sub]
            shufs = [sub[f"shuf_s{sd}"] for sd in D.SEEDS if f"shuf_s{sd}" in sub]
            e = {}
            for nm, grp in (("pred_mean", preds), ("shuf_mean", shufs)):
                if len(grp) == len(D.SEEDS):
                    e[nm] = {m: float(np.mean([g[m] for g in grp])) for m in ("AP", "target_AP", "control_AP")}
                    e[nm]["delta_AP"] = float(np.mean([g["delta"]["AP"] for g in grp]))
            e["pred_minus_shuf"] = {sd: sub[f"pred_s{sd}"]["AP"] - sub[f"shuf_s{sd}"]["AP"] for sd in D.SEEDS
                                    if f"pred_s{sd}" in sub and f"shuf_s{sd}" in sub}
            if "pred_mean" in e and "shuf_mean" in e:
                e["pred_minus_shuf"]["mean"] = e["pred_mean"]["AP"] - e["shuf_mean"]["AP"]
            o[arm] = e
        if ("1b", "pred_s42") in by and ("1e", "shuf_s42") in by:
            o["1b_minus_1e"] = by[("1b", "pred_s42")]["AP"] - by[("1e", "shuf_s42")]["AP"]
        out[setting] = o
    return out


def learned():
    out = {"P2L": {}, "P1_W1": {}, "note": "学習した P2L（対の契約の分岐 origin/feat/dia-p2t-offline-test-andrew の scores/test）と "
                                         "P1 の W1（本契約の p1_final/scores/test）の記録。参考として並べる（ホストが違うので型どうしの差を処置の差として読まない）"}
    ls = subprocess.run(["git", "-C", str(D.ROOT), "ls-tree", "--name-only", PAIR, f"{PAIR_DIR}/"], capture_output=True, text=True)
    for p in ls.stdout.split():
        nm = p.rsplit("/", 1)[1][:-5]
        r = subprocess.run(["git", "-C", str(D.ROOT), "show", f"{PAIR}:{p}"], capture_output=True, text=True)
        d = json.loads(r.stdout)
        out["P2L"][nm] = {"epoch": d.get("epoch"), **{m: d["metrics"][m] for m in ("AP", "target_AP", "control_AP")}}
    for p in sorted((D.ANALYSIS / "p1_final/scores/test").glob("*.json")):
        d = json.loads(p.read_text())
        out["P1_W1"][p.stem] = {"epoch": d.get("epoch"), **{m: d["metrics"][m] for m in ("AP", "target_AP", "control_AP")}}
    out["pair_head"] = subprocess.run(["git", "-C", str(D.ROOT), "rev-parse", PAIR], capture_output=True, text=True).stdout.strip()
    return out


# ---- 参考の値 ----

def cmd_ref(_):
    t0 = time.time()
    S = Q.setup()
    T = test_frames()
    opened: set = set()
    names = S["names"]
    n_t, K = len(T["ids"]), 11
    a, d, _, _ = Q.phase_inputs(S)
    sig = np.array([nm in M.read_groups()["target"] for nm in names], np.float64)
    pi_t, conf_t, _, perm = test_sources(T)
    is_ref = lambda k, w: (k, w) not in MAIN_TABLE  # noqa: E731
    jobs = {"pass_none|test": ("test", "none", None)}
    for src in SRCS:
        arrs, _, _ = table_arrays(pi_t[src], conf_t[src], a, d, sig, is_ref)
        for (k, w), A in arrs.items():
            jobs[f"{k}|{src}|{w}"] = ("test", "logit", A)
    res_t = M.load_results(PLAIN_TEST)
    inst_t = load_inst_test(T["ids"])
    mp_t, _ = map_preds(res_t, T["img_row"], inst_t, P.ANN / "instances_test.json")
    with np.load(Q.STORE / "p13_box_probs_test.npz") as z:
        Pt = {k: z[k] for k in z.files}
    for key, Pm in Pt.items():
        dv, add, s_ = key.split("_", 2)
        vecs = rescore_vecs(mp_t, Pm, n_t, K, METHODS)
        for mth, v in vecs.items():
            if add != "1a" and (int(dv), mth) in MAIN_BOX:
                continue   # 主の値で出した
            jobs[f"box|{dv}|{add}|{s_}|{mth}"] = ("test", "vec", v)
    got = run(jobs, opened)
    plain = got.pop("pass_none|test")
    assert plain["AP"] == TEST_RECORD
    rows = {k: row_of(v, plain) for k, v in got.items()}
    out = Q.D.read_json(OUTJ)
    out["ref"] = {"rows": rows, "summary": summarize(rows), "written_at": P.now(), "git_head": D.git_head(), "elapsed_s": time.time() - t0,
                  "note": "参考の値。修正 11・12 の表のほかの重みと版。ここから設定を選び直さない"}
    out["test_files_opened_ref"] = sorted(p for p in (set(P.data_opened()) | opened) if P.TEST_PAT.search(p) or "instances_test" in p)
    D.write_json(OUTJ, out)
    Q.log("参考の値", len(rows), "件")


# ---- 時間ヘッドの中間の test（利用者が許したときだけ） ----

def cmd_s1(_):
    S = Q.setup()
    T = test_frames()
    feats = {"val": P.read_rows(D.PT_CACHE, S["val"]["ids"])[0], "test": P.read_rows(D.PT_CACHE, T["ids"])[0]}
    reps, tower = P.tower_reprs(42, {"val": S["val"]["seqs"], "test": T["seqs"]}, feats)
    with np.load(D.O / "probe/S1_s42.npz") as z:
        dv = float(np.abs(reps["val"][0] - z["val"]).max())
    with np.load(D.O / "signals/phase/s42/P8_test.npz") as z:
        dp = float(np.abs(reps["test"][1] - z["x"]).max())
    np.savez(S1_TEST, test_ids=np.array(T["ids"]), test=reps["test"][0])
    rec = {"tower": tower, "val_equals_saved_S1_max_abs_diff": dv, "test_softmax_vs_P8_test_max_abs_diff": dp,
           "ok": dv < 1e-4 and dp < 1e-2, "path": str(S1_TEST), "sha256": D.sha256(S1_TEST), "written_at": P.now()}
    D.write_json(Q.STORE / "S1_s42_test.json", rec)
    Q.log("S1 の test", rec)


def cmd_s1box(_):
    """S1 の test が出来た後に、保存した当てはめ（main で当てたもの）で時間ヘッドの中間と入れ替えの腕の主の値を出し、p13.json に足す。"""
    T = test_frames()
    opened: set = set()
    n_t, K = len(T["ids"]), 11
    pi_t, _, _, perm = test_sources(T)
    tf = test_phase_feats(T, pi_t, perm)
    assert "1b" in tf, "S1 の test が無い"
    models = joblib.load(MODELS)
    inst_t = load_inst_test(T["ids"])
    with np.load(Q.STORE / "p13_box_probs_test.npz") as z:
        Pt = {k: z[k] for k in z.files}
    for dv in (19, 275):
        det = inst_t[..., :dv].reshape(-1, dv)
        for add in ("1b", "1e"):
            for s_ in BOX_SRCS[add]:
                o = np.zeros((len(det), Q.BG + 1))
                m = models[f"{dv}|{add}"]
                o[:, m.classes_] = m.predict_proba(feat(det, tf[add][s_], K))
                Pt[f"{dv}_{add}_{s_}"] = o
    np.savez(Q.STORE / "p13_box_probs_test.npz", **Pt)
    res_t = M.load_results(PLAIN_TEST)
    mp_t, _ = map_preds(res_t, T["img_row"], inst_t, P.ANN / "instances_test.json")
    jobs = {"pass_none|test": ("test", "none", None)}
    for dv, mth in MAIN_BOX:
        for add in ("1b", "1e"):
            s_ = BOX_SRCS[add][0]
            jobs[f"box|{dv}|{add}|{s_}|{mth}"] = ("test", "vec", rescore_vecs(mp_t, Pt[f"{dv}_{add}_{s_}"], n_t, K, (mth,))[mth])
    got = run(jobs, opened)
    plain = got.pop("pass_none|test")
    assert plain["AP"] == TEST_RECORD
    out = Q.D.read_json(OUTJ)
    out["rows"].update({k: row_of(v, plain) for k, v in got.items()})
    out["summary"] = summarize(out["rows"])
    out["s1_test"] = {"exists": True, **Q.D.read_json(Q.STORE / "S1_s42_test.json"),
                      "decision": "利用者の決定（2026-12-11 15 時台 JST、問いへの回答「CPU で作ってよい」）。枠ごとの当てはめは seed 42 だけ（回答「seed 42 だけ」）"}
    out["test_files_opened_s1box"] = sorted(p for p in (set(P.data_opened()) | opened) if P.TEST_PAT.search(p) or "instances_test" in p)
    D.write_json(OUTJ, out)
    Q.log("S1 の主の値", {k: round(v["delta"]["AP"], 4) for k, v in out["rows"].items() if "|1b|" in k or "|1e|" in k})


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("main", "ref", "s1", "s1box"):
        sub.add_parser(c)
    a = ap.parse_args()
    {"main": cmd_main, "ref": cmd_ref, "s1": cmd_s1, "s1box": cmd_s1box}[a.cmd](a)


if __name__ == "__main__":
    main()
