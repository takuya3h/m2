"""修正 11（spec.yaml meta.amendments 2026-12-11、利用者の決定）: 学習なしの確かめを三つ。GPU を使わない。本体の .venv。

塔も interface も学習しない。使うのは Fold A の train と val だけで、test の予測・注釈・特徴を開かない
（open を監査の仕組みで記録し、test の形の名前が無いことを確かめる。12-10 の probe.py の仕組みをそのまま使う）。
CUDA を見えなくしてから torch を読む。並列は作業のプロセス PROBE2_JOBS 本（既定 6）、一本一スレッド、nice 19 で回す。

    python probe2.py base     共通の基準と対照（三つの確かめの前に通す）
    python probe2.py p23      確かめ 2（足し方）と確かめ 3（絞る）
    python probe2.py p1       確かめ 1（上乗せの情報）
    python probe2.py box      確かめ 1 の枠ごとの比べ（検出塔の枠ごとの特徴が保存済みのとき）
    python probe2.py report   probe2/REPORT.md を書く（json から。手で写さない）

出力: $A/probe2/（表と規則の結果）。フレームごとの値は repo に置かない（$O/probe2/ にだけ置く）。

実装で決めたこと（測る前に決めて、報告にも書く）
- 採点は COCO の評価器が点数の順位だけを使う。logit の領域で直すときは σ を掛けずに logit をそのまま点数に渡す
  （σ の飽和で同点が生じるのを避ける）。補正が零のときに記録を再現することを陽性対照にする。
- 在否・出やすさの確率の logit は [1e-6, 1 − 1e-6] に切ってから取る。検出の点数の logit は [1e-12, 1 − 1e-12]。
- 確かめ 1 の主の直し方（規則に使う）: logit(s') = logit(s) + w·ℓ（ℓ は腕の在否の logit。B との合成 logit(B) + w·ℓ と
  同じ形を、枠では枠の点数 s が B の役をする）。参考: 12-10 の「点数 × 確率」を重みを乗数にして s × p^w
  （w = 1 は 12-10 と同じ計算）。補足: 在否の合成そのもので直す logit(s') = logit(s) + logit(B) + w·ℓ。
- 確かめ 1d の窓は、同じ動画の注釈フレームの並びで前後 k 個（自身を含まない）。動画全体は自身を除く同じ動画の全フレーム。
- 確かめ 2 の出やすさの表は train の注釈から、八工程（P8 と同じ。disinfection は train の動画 06 の 11 フレームだけで、
  P8 に無いので除く）× 15 クラスの在る割合を (在る数 + 0.5) / (フレーム数 + 1) で作る。予測の工程は seed 42 の P8 の
  確率で表の割合を混ぜてから logit を取る。正解の工程は val の正解の one-hot。
- 確かめ 2b の検出塔の内部の出やすさは、交差適合用の検出塔（H1・H2）の train の信号 D0（後処理後の上位 300 の
  クラスごとの最大の点数、10-18 の契約の signals/cf/D0_train.npz）を、train の正解の工程ごとに平均したもの。
"""
from __future__ import annotations

import os

os.environ["CUDA_VISIBLE_DEVICES"] = ""  # 修正 11: GPU を使用しない
for _k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_k] = "1"

import argparse  # noqa: E402
import contextlib  # noqa: E402
import io  # noqa: E402
import math  # noqa: E402
import time  # noqa: E402

import dt_common as D  # noqa: E402
import numpy as np  # noqa: E402
import probe as P  # noqa: E402  12-10 の道具（open の監査の仕組みもここで入る）
from joblib import Parallel, delayed  # noqa: E402
from stage2pilot import det_metrics as M  # noqa: E402

OUT = D.ANALYSIS / "probe2"
STORE = D.O / "probe2"
JOBS = int(os.environ.get("PROBE2_JOBS", "6"))
WEIGHTS = (0.25, 0.5, 1.0)
WINDOWS = (1, 2, 4, "all")
TAUS = (0.5, 0.7, 0.9)
EPS_P, EPS_S = 1e-6, 1e-12
MARGIN1, MARGIN23 = 0.005, 0.002
PRESENCE_REF = 0.9349833074117214          # probe/stack.json の part1_presence.detector_max_score.mean_AP（probe/REPORT.md 8.1 節の 0.9350）
CF_D0 = D.F18 / "cf/D0_train.npz"           # 交差適合用の検出塔（H1・H2）の train の D0
FINAL_D0_VAL = D.F18 / "final/D0_val.npz"   # 確定の検出塔の val の D0（B の照合に使う）
P8 = {part: D.O / f"signals/phase/s42/P8_{part}.npz" for part in ("train", "val")}
SAVED = {"1a": ("S0_s42", "probs_S0_s42.npz"), "1b": ("S1_s42", "probs_S1_s42.npz"),
         "1c": ("S2", "probs_S2.npz"), "1e": ("S1shuf_s42", "probs_S1shuf_s42.npz")}
ARM_NAMES = {"1a": "工程の確率 seed 42", "1b": "時間ヘッドの中間 seed 42", "1c": "backbone の特徴",
             "1e": "対照 1b の入れ替え seed 42", **{f"1d_{k}": f"検出塔の点数の前後 {k} の平均" for k in (1, 2, 4)},
             "1d_all": "検出塔の点数の動画全体の平均"}


def log(*a):
    print(f"[probe2] {P.dt.datetime.now(P.JST):%H:%M:%S}", *a, flush=True)


def logit(p, eps):
    p = np.clip(np.asarray(p, np.float64), eps, 1 - eps)
    return np.log(p) - np.log1p(-p)


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


# ---- 作業のプロセスの採点 ----

_W: dict = {}


def _wsetup():
    if "res" not in _W:
        ids, _, _ = P.frames("val")
        _, _, img_row, _ = P.presence("val", ids)
        res = M.load_results(P.PLAIN_VAL)
        _W["res"] = res
        _W["row"] = np.array([img_row[r["image_id"]] for r in res])
        _W["cat"] = np.array([r["category_id"] for r in res])
        _W["s"] = np.array([r["score"] for r in res], np.float64)
        with contextlib.redirect_stdout(io.StringIO()):
            _W["gt"] = M.COCO(str(P.ANN / "instances_val.json"))
    return _W


def fast_eval(gt, results):
    """M.summary と同じ評価（動画ごとの値だけを除く）。overall mAP・AP50・クラス別・標的群・陰性対照群。"""
    ev = M._eval(gt, results, sorted(gt.getImgIds()))
    prec = ev.eval["precision"]
    names = {c["id"]: c["name"] for c in gt.loadCats(gt.getCatIds())}
    per_class = {}
    for k, cid in enumerate(ev.params.catIds):
        p = prec[:, :, k, 0, -1]
        p = p[p > -1]
        per_class[names[cid]] = float(p.mean()) if p.size else float("nan")
    out = {"AP": float(ev.stats[0]), "AP50": float(ev.stats[1]), "per_class_ap": per_class}
    for g, classes in M.read_groups().items():
        used = [per_class[c] for c in classes if not math.isnan(per_class[c])]
        out[f"{g}_AP"] = float(np.mean(used)) if used else None
    return out


def _job(mode, arr):
    """保存済みの検出塔単独の val の予測を直して採点する。
    mode: none（そのまま）、logit（logit(s) + arr[行, クラス] を点数に）、mul（s × arr[行, クラス]）、
    rev（点数の並びを逆にした写し）、keep（arr[行, クラス] が真の予測だけを残す）。"""
    w = _wsetup()
    s, row, cat, res = w["s"], w["row"], w["cat"], w["res"]
    if mode == "keep":
        out = [r for r, k in zip(res, arr[row, cat]) if k]
    else:
        if mode == "none":
            new = s
        elif mode == "logit":
            new = logit(s, EPS_S) + arr[row, cat]
        elif mode == "mul":
            new = s * arr[row, cat]
        elif mode == "rev":
            new = s[::-1]
        elif mode == "vec":
            new = arr
        else:
            raise ValueError(mode)
        out = [{**r, "score": float(v)} for r, v in zip(res, new)]
    return fast_eval(w["gt"], out), P.data_opened()


def run_jobs(jobs, opened):
    """jobs: {名前: (mode, arr)}。返り値 {名前: 採点}。"""
    names = list(jobs)
    t = time.time()
    got = Parallel(n_jobs=JOBS)(delayed(_job)(*jobs[n]) for n in names)
    out = {}
    for n, (v, op) in zip(names, got):
        out[n] = v
        opened.update(op)
    log(f"採点 {len(names)} 件", f"{time.time() - t:.0f}s")
    return out


def delta(after, before):
    d = {k: after[k] - before[k] for k in ("AP", "AP50", "target_AP", "control_AP")}
    d["per_class_ap"] = {c: after["per_class_ap"][c] - before["per_class_ap"][c] for c in before["per_class_ap"]
                         if not (math.isnan(after["per_class_ap"][c]) or math.isnan(before["per_class_ap"][c]))}
    return d


# ---- 共通の準備 ----

def setup():
    S = {}
    for part in ("train", "val"):
        ids, labels, seqs = P.frames(part)
        Y, names, img_row, nimg = P.presence(part, ids)
        S[part] = {"ids": ids, "labels": labels, "seqs": seqs, "Y": Y, "img_row": img_row, "nimg": nimg}
    S["names"] = names
    S["frames_ok"] = (len(S["train"]["ids"]) == 9657 and len(S["val"]["ids"]) == 1515
                      and S["train"]["nimg"] == 9657 and S["val"]["nimg"] == 1515)
    S["res"] = M.load_results(P.PLAIN_VAL)
    S["B"] = P.detector_max(S["res"], S["val"]["img_row"], len(S["val"]["ids"]), len(names))
    S["inputs"] = {"plain_val_preds": {"path": str(P.PLAIN_VAL), "sha256": D.sha256(P.PLAIN_VAL)}}
    return S


def frames_check(S):
    return {"train": len(S["train"]["ids"]), "val": len(S["val"]["ids"]),
            "ann_images": {"train": S["train"]["nimg"], "val": S["val"]["nimg"]}, "ok": S["frames_ok"]}


def test_check(opened):
    allf = sorted(set(P.data_opened()) | opened)
    bad = [p for p in allf if P.TEST_PAT.search(p)]
    return {"data_files_opened": allf, "test_like": bad, "ok": not bad, "workers_included": True, "n_jobs": JOBS,
            "split_lists_opened": [p for p in allf if "/data/splits/" in p],
            "split_lists_note": "data/splits/ego_*.txt は動画の番号の一覧。既存の fold の関数が test の動画を除くために読む。test の注釈・予測・特徴ではない"}


def gpu_check():
    import torch
    return {"CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"), "cuda_available": bool(torch.cuda.is_available()),
            "ok": not torch.cuda.is_available()}


def header(what):
    return {"task_id": D.TASK_ID, "amendment": "spec.yaml meta.amendments 2026-12-11 の修正 11", "part": what,
            "written_at": P.now(), "git_head": D.git_head()}


# ---- 共通の基準と対照 ----

def cmd_base(_):
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    S = setup()
    opened: set = set()
    Yv = S["val"]["Y"]
    before = P.full_eval(S["res"])  # 記録と同じ M.summary
    keep = Yv.astype(bool)
    got = run_jobs({"none": ("none", None), "logit0": ("logit", np.zeros(Yv.shape)), "rev": ("rev", None),
                    "removal": ("keep", keep)}, opened)
    chk = {"frames": frames_check(S)}
    chk["before_reproduces_record"] = {"before_AP": before["AP"], "record": P.RECORD_AP, "equal": before["AP"] == P.RECORD_AP,
                                       "reversed_scores_AP": got["rev"]["AP"], "reversed_differs": got["rev"]["AP"] != P.RECORD_AP,
                                       "ok": before["AP"] == P.RECORD_AP and got["rev"]["AP"] != P.RECORD_AP}
    chk["fast_eval_equals_summary"] = {"fast_AP": got["none"]["AP"], "summary_AP": before["AP"],
                                       "max_abs_per_class_diff": max(abs(got["none"]["per_class_ap"][c] - before["per_class_ap"][c])
                                                                     for c in before["per_class_ap"] if not math.isnan(before["per_class_ap"][c])),
                                       "ok": got["none"]["AP"] == before["AP"]}
    chk["logit_path_zero_reproduces"] = {"AP": got["logit0"]["AP"], "ok": got["logit0"]["AP"] == P.RECORD_AP,
                                         "note": "logit の領域で零を足した点数（logit そのもの）で採点して記録を再現するか（陽性対照）"}
    d = got["removal"]["AP"] - before["AP"]
    n_removed = int(len(S["res"]) - sum(1 for r in S["res"] if keep[S["val"]["img_row"][r["image_id"]], r["category_id"]]))
    chk["past_d_reproduced"] = {"removal_AP": got["removal"]["AP"], "delta": d, "delta_rounded4": round(d, 4),
                                "past_delta": P.PAST_D, "removed_preds": n_removed, "ok": round(d, 4) == P.PAST_D,
                                "source": "experiments/analysis/dtower_class_error_breakdown/REPORT.md の 6 節"}
    q = P.probe_quality(Yv, S["B"], S["names"])
    chk["detector_presence_reproduced"] = {"mean_AP": q["mean_AP"], "ref_12_10": PRESENCE_REF,
                                           "abs_diff": abs(q["mean_AP"] - PRESENCE_REF), "ok": abs(q["mean_AP"] - PRESENCE_REF) < 1e-12,
                                           "source": "probe/stack.json part1_presence.detector_max_score.mean_AP（probe/REPORT.md 8.1 節）"}
    with np.load(FINAL_D0_VAL) as z:
        same = [str(x) for x in z["frame_ids"]] == S["val"]["ids"]
        dmax = float(np.abs(z["x"].astype(np.float64) - S["B"]).max()) if same else None
    chk["B_vs_signal_D0_val"] = {"same_frames": same, "max_abs_diff": dmax, "path": str(FINAL_D0_VAL), "sha256": D.sha256(FINAL_D0_VAL),
                                 "note": "B（保存済みの予測のクラスごとの最大）と、10-18 の契約が同じ検出塔で作った D0 の照合（参考）"}
    chk["no_gpu"] = gpu_check()
    chk["no_test_files_opened"] = test_check(opened)
    names_ok = [k for k in ("before_reproduces_record", "past_d_reproduced", "detector_presence_reproduced")]
    out = {**header("共通の基準と対照"), "inputs": S["inputs"], "before": before, "checks": chk,
           "common_ok": all(chk[k]["ok"] for k in names_ok),
           "rules_held": not chk["past_d_reproduced"]["ok"], "elapsed_s": time.time() - t0}
    D.write_json(OUT / "base.json", out)
    log("基準", {k: v.get("ok") for k, v in chk.items() if isinstance(v, dict)}, "removal の差", round(d, 5), "在否", q["mean_AP"])


# ---- 確かめ 2・3 ----

def phase_inputs(S):
    p9, p8 = D.phase9(), D.phase8()
    m98 = D.map98()
    lab_tr = m98[S["train"]["labels"]]
    lab_va = m98[S["val"]["labels"]]
    assert (lab_va != D.IGNORE).all(), "val に disinfection がある"
    Ytr = S["train"]["Y"]
    n_k = np.array([(lab_tr == k).sum() for k in range(len(p8))])
    pos = np.stack([Ytr[lab_tr == k].sum(0) for k in range(len(p8))])
    a = (pos + 0.5) / (n_k[:, None] + 1.0)
    with np.load(CF_D0) as z:
        fid = [str(x_) for x_ in z["frame_ids"]]   # H1 の予測した動画、H2 の予測した動画の順に並ぶ。名前で並べ直す
        assert sorted(fid) == sorted(S["train"]["ids"]) and len(set(fid)) == len(fid), "cf の D0 のフレームの集合が違う"
        pos = {f: i for i, f in enumerate(fid)}
        x = z["x"].astype(np.float64)[[pos[f] for f in S["train"]["ids"]]]
    d = np.stack([x[lab_tr == k].mean(0) for k in range(len(p8))])
    pi = {}
    with np.load(P8["val"]) as z:
        assert [str(x_) for x_ in z["frame_ids"]] == S["val"]["ids"]
        pi["pred"] = z["x"].astype(np.float64)
    pi["gt"] = np.eye(len(p8))[lab_va]
    info = {"phase8": p8, "train_frames_per_phase": dict(zip(p8, n_k.tolist())),
            "dropped_train_frames": int((lab_tr == D.IGNORE).sum()), "dropped_phase": D.DROP,
            "table_rate": {p: dict(zip(S["names"], a[k].round(4).tolist())) for k, p in enumerate(p8)},
            "table_detector_cf_mean": {p: dict(zip(S["names"], d[k].round(4).tolist())) for k, p in enumerate(p8)},
            "inputs": {"cf_D0_train": {"path": str(CF_D0), "sha256": D.sha256(CF_D0)},
                       "P8_s42_val": {"path": str(P8["val"]), "sha256": D.sha256(P8["val"])},
                       "crossfit_record": "i_crossfit_check.json（H1・H2 の検出塔、train の動画を半分ずつ予測）"},
            "unused_phase9": [q for q in p9 if q not in p8]}
    return a, d, pi, info


def cmd_p23(_):
    t0 = time.time()
    S = setup()
    opened: set = set()
    base = D.read_json(OUT / "base.json")
    before = base["before"]
    a, d, pi, info = phase_inputs(S)
    sig = np.array([n in M.read_groups()["target"] for n in S["names"]], np.float64)
    conf = pi["pred"].max(1)
    gate = {t: (conf >= t).astype(np.float64) for t in TAUS}
    L = {}
    for src in ("pred", "gt"):
        amix, dmix = pi[src] @ a, pi[src] @ d
        L[("2a", src)] = logit(amix, EPS_P)
        L[("2b", src)] = logit(amix, EPS_P) - logit(dmix, EPS_P)
    jobs, meta = {}, {}
    for src in ("pred", "gt"):
        for w in WEIGHTS:
            base_a = w * L[("2a", src)]
            v = {"2a": base_a, "2b": w * L[("2b", src)], "3_sig": base_a * sig[None, :]}
            for t in TAUS:
                v[f"3_gate{t}"] = base_a * gate[t][:, None]
                v[f"3_gate{t}_sig"] = base_a * gate[t][:, None] * sig[None, :]
            for name, A in v.items():
                key = f"{name}|{src}|{w}"
                jobs[key] = ("logit", A)
                fr = float(gate[float(name.split("gate")[1].split("_")[0])].mean()) if "gate" in name else 1.0
                meta[key] = {"variant": name, "phase": src, "weight": w, "applied_frame_frac": fr,
                             "applied_classes": "signature 5" if name.endswith("sig") else "全 15"}
    got = run_jobs(jobs, opened)
    rows = {k: {**meta[k], **{m: got[k][m] for m in ("AP", "AP50", "target_AP", "control_AP")},
                "per_class_ap": got[k]["per_class_ap"], "delta": delta(got[k], before)} for k in jobs}
    r2 = []
    for src in ("pred", "gt"):
        for w in WEIGHTS:
            dd = rows[f"2b|{src}|{w}"]["AP"] - rows[f"2a|{src}|{w}"]["AP"]
            r2.append({"phase": src, "weight": w, "2b_minus_2a": dd, "meets": dd >= MARGIN23})
    r3 = []
    for k, v in rows.items():
        if v["variant"].startswith("3"):
            dd = v["AP"] - rows[f"2a|{v['phase']}|{v['weight']}"]["AP"]
            r3.append({"variant": v["variant"], "phase": v["phase"], "weight": v["weight"], "minus_2a": dd, "meets": dd >= MARGIN23})
    held = base["rules_held"]
    rule2 = {"rule": "2b が、同じ工程・同じ重みの 2a を +0.002 以上上回る組が在る", "pairs": r2,
             "met": any(x["meets"] for x in r2), "held": held}
    rule3 = {"rule": "確かめ 3 のどれかが、同じ重み（同じ工程）の 2a を +0.002 以上上回る", "pairs": r3,
             "met": any(x["meets"] for x in r3), "held": held}
    gt_vs_pred = [{"weight": w, "gt_2a": rows[f"2a|gt|{w}"]["AP"], "pred_2a": rows[f"2a|pred|{w}"]["AP"],
                   "ok": rows[f"2a|gt|{w}"]["AP"] >= rows[f"2a|pred|{w}"]["AP"]} for w in WEIGHTS]
    obs = D.read_json(D.ANALYSIS / "probe/checks.json")["observed_val_diffs"]
    p2l = {k: {"minus_plain": v["minus_plain"], "AP": before["AP"] + v["minus_plain"], "n": v["n"], "source": v["source"]}
           for k, v in obs.items() if k.startswith("P2L")}
    best = max((k for k in rows if rows[k]["variant"] in ("2a", "2b")), key=lambda k: rows[k]["AP"])
    best3 = max((k for k in rows if rows[k]["variant"].startswith("3")), key=lambda k: rows[k]["AP"])
    chk = {"frames": frames_check(S), "gt_2a_not_below_pred_2a": {"by_weight": gt_vs_pred, "ok": all(x["ok"] for x in gt_vs_pred)},
           "no_gpu": gpu_check(), "no_test_files_opened": test_check(opened)}
    STORE.mkdir(parents=True, exist_ok=True)
    np.savez(STORE / "p23_inputs.npz", val_ids=np.array(S["val"]["ids"]), pi_pred=pi["pred"], pi_gt=pi["gt"], conf=conf,
             **{f"L_{k[0]}_{k[1]}": v for k, v in L.items()})
    out = {**header("確かめ 2・3"), "before": {m: before[m] for m in ("AP", "AP50", "target_AP", "control_AP")},
           "signature_classes": M.read_groups()["target"], "control_classes": M.read_groups()["control"],
           "gate_frame_frac": {str(t): float(g.mean()) for t, g in gate.items()}, "phase_info": info, "rows": rows,
           "rule2": rule2, "rule3": rule3, "checks": chk, "P2L_reference": p2l,
           "val_selected_best": {"p2": {"key": best, "AP": rows[best]["AP"], "note": "val で選んだ最良（選んだ値）"},
                                 "p3": {"key": best3, "AP": rows[best3]["AP"], "note": "val で選んだ最良（選んだ値）"}},
           "elapsed_s": time.time() - t0}
    D.write_json(OUT / "p23.json", out)
    log("規則 2", rule2["met"], "規則 3", rule3["met"], "正解 ≥ 予測", chk["gt_2a_not_below_pred_2a"]["ok"],
        "test", chk["no_test_files_opened"]["ok"])


# ---- 確かめ 1 ----

def window_mean(B, seqs, k):
    """同じ動画の注釈フレームの並びで、前後 k 個（自身を含まない）の B の平均。k = "all" は自身を除く動画全体。"""
    out = np.zeros_like(B)
    i0 = 0
    for _, fr, _ in seqs:
        n = len(fr)
        X = B[i0:i0 + n]
        if k == "all":
            out[i0:i0 + n] = (X.sum(0)[None, :] - X) / max(n - 1, 1)
        else:
            cs = np.vstack([np.zeros((1, X.shape[1])), np.cumsum(X, 0)])
            for t in range(n):
                lo, hi = max(0, t - k), min(n, t + k + 1)
                out[i0 + t] = (cs[hi] - cs[lo] - X[t]) / max(hi - lo - 1, 1)
        i0 += n
    assert i0 == len(B)
    return out


def cmd_p1(_):
    t0 = time.time()
    S = setup()
    opened: set = set()
    base = D.read_json(OUT / "base.json")
    before = base["before"]
    Yv, names, B = S["val"]["Y"], S["names"], S["B"]
    LB = logit(B, EPS_P)
    prob, inputs = {}, {}
    for arm, (nm, fn) in SAVED.items():
        path = D.O / "probe" / fn
        with np.load(path) as z:
            assert [str(x) for x in z["val_ids"]] == S["val"]["ids"]
            prob[arm] = z["p"].astype(np.float64)
        inputs[arm] = {"path": str(path), "sha256": D.sha256(path), "probe_12_10_name": nm}
    for k in WINDOWS:
        prob[f"1d_{k}"] = window_mean(B, S["val"]["seqs"], k)
    arms = ["1a", "1b", "1c", *[f"1d_{k}" for k in WINDOWS], "1e"]
    ell = {a: logit(prob[a], EPS_P) for a in arms}
    q_B = P.probe_quality(Yv, B, names)
    pres = {"B": {"mean_AP": q_B["mean_AP"], "mean_AUROC": q_B["mean_AUROC"],
                  "per_class_AP": {c: v.get("AP") for c, v in q_B["per_class"].items()}}}
    for a in arms:
        q = P.probe_quality(Yv, prob[a], names)
        pres[f"{a}|alone"] = {"mean_AP": q["mean_AP"], "mean_AUROC": q["mean_AUROC"]}
        for w in WEIGHTS:
            q = P.probe_quality(Yv, sigmoid(LB + w * ell[a]), names)
            pres[f"{a}|{w}"] = {"mean_AP": q["mean_AP"], "mean_AUROC": q["mean_AUROC"], "minus_B": q["mean_AP"] - q_B["mean_AP"],
                                "per_class_AP": {c: v.get("AP") for c, v in q["per_class"].items()}}
    jobs = {"B_only|logit_comp": ("logit", LB)}
    for a in arms:
        for w in WEIGHTS:
            jobs[f"{a}|{w}|main"] = ("logit", w * ell[a])
            jobs[f"{a}|{w}|ref_mul"] = ("mul", np.clip(prob[a], 0.0, 1.0) ** w)
            jobs[f"{a}|{w}|sup_comp"] = ("logit", LB + w * ell[a])
    got = run_jobs(jobs, opened)
    rows = {k: {**{m: got[k][m] for m in ("AP", "AP50", "target_AP", "control_AP")}, "per_class_ap": got[k]["per_class_ap"],
                "delta": delta(got[k], before)} for k in jobs}
    # 陽性対照: 参考の直し方の w = 1 は 12-10 の ×p と同じ計算
    R = D.read_json(D.ANALYSIS / "probe/probe_results.json")["scores"]
    repro = {a: {"AP": rows[f"{a}|1.0|ref_mul"]["AP"], "ref_12_10": R[SAVED[a][0]]["powers"]["1.0"]["AP"],
                 "equal": rows[f"{a}|1.0|ref_mul"]["AP"] == R[SAVED[a][0]]["powers"]["1.0"]["AP"]} for a in SAVED}
    # 規則
    held = base["rules_held"]
    def ap(a, w):
        return rows[f"{a}|{w}|main"]["AP"]
    cand = []
    for a in ["1b", *[f"1d_{k}" for k in WINDOWS]]:
        for w in WEIGHTS:
            cand.append({"arm": a, "weight": w, "AP": ap(a, w), "minus_before": ap(a, w) - before["AP"], "AP_1e": ap("1e", w),
                         "above_1e": ap(a, w) > ap("1e", w), "meets": ap(a, w) - before["AP"] >= MARGIN1 and ap(a, w) > ap("1e", w)})
    shuf = [{"weight": w, "1b": ap("1b", w), "1e": ap("1e", w), "ok": ap("1e", w) <= ap("1b", w),
             "presence_1b": pres[f"1b|{w}"]["mean_AP"], "presence_1e": pres[f"1e|{w}"]["mean_AP"]} for w in WEIGHTS]
    shuf_ok = all(x["ok"] for x in shuf)
    rule = {"rule": "1b か 1d のどれかの重み・窓で、val の overall mAP が直す前より +0.005 以上高く、かつ 1e（同じ重み）を上回る。"
                    "主の直し方 logit(s') = logit(s) + w·ℓ で判定する",
            "pairs": cand, "met_1b": any(x["meets"] for x in cand if x["arm"] == "1b"),
            "met_1d": any(x["meets"] for x in cand if x["arm"].startswith("1d")),
            "held": held, "1b_reading_held": not shuf_ok}
    best = {}
    for a in arms:
        k = max(WEIGHTS, key=lambda w: ap(a, w))
        best[a] = {"weight": k, "AP": ap(a, k), "note": "val で選んだ重み（選んだ値）"}
    k1d = max(((f"1d_{k}", w) for k in WINDOWS for w in WEIGHTS), key=lambda t: ap(*t))
    best["1d_any"] = {"arm": k1d[0], "weight": k1d[1], "AP": ap(*k1d), "note": "val で選んだ窓と重み（選んだ値）"}
    S2_note = "1c（S2）の C は 12-10 に GPU の解き方で選び、scikit-learn の当てはめで確率を作った（probe/REPORT.md 7 節の陽性対照 3.0e-08）。本修正では GPU を使っていない"
    chk = {"frames": frames_check(S), "shuffle_not_above_1b": {"by_weight": shuf, "ok": shuf_ok},
           "ref_mul_w1_reproduces_12_10": {"by_arm": repro, "ok": all(v["equal"] for v in repro.values())},
           "no_gpu": gpu_check(), "no_test_files_opened": test_check(opened)}
    STORE.mkdir(parents=True, exist_ok=True)
    np.savez(STORE / "p1_presence.npz", val_ids=np.array(S["val"]["ids"]), B=B, **{f"p_{a}": prob[a] for a in arms})
    out = {**header("確かめ 1"), "before": {m: before[m] for m in ("AP", "AP50", "target_AP", "control_AP")},
           "before_per_class": before["per_class_ap"], "arms": arms, "arm_names": ARM_NAMES, "inputs": inputs, "S2_note": S2_note,
           "presence": pres, "rows": rows, "rule": rule, "val_selected_best": best, "checks": chk,
           "methods": {"main": "logit(s') = logit(s) + w·ℓ（規則に使う）", "ref_mul": "s' = s × p^w（12-10 の点数 × 確率、w は乗数）",
                       "sup_comp": "logit(s') = logit(s) + logit(B) + w·ℓ（在否の合成そのもので直す）",
                       "presence": "在否 = σ(logit(B) + w·ℓ)。val、Retractor を除く 14 クラスの平均適合率の平均"},
           "elapsed_s": time.time() - t0}
    D.write_json(OUT / "p1.json", out)
    log("規則 1b", rule["met_1b"], "1d", rule["met_1d"], "1e ≤ 1b", shuf_ok, "12-10 の再現", chk["ref_mul_w1_reproduces_12_10"]["ok"])


# ---- 確かめ 1 の枠ごとの比べ ----
# 検出塔の枠ごとの特徴は 10-18 の契約の D0-INST-UQ（後処理の順位をたどって重複しない query の上位 11 個。D0-INST は同じ query が
# クラスを変えて並ぶので使わない）。train は交差適合用の検出塔（cf、本番の検出塔の train の予測は使わない）、val は本番の検出塔。
# 標的は枠ごとのクラス（IoU 0.5 以上で最も重なる正解の枠のクラス、無ければ背景）。主の検出塔の特徴は 15 クラスの点数と枠の 4 つ
# （19。検出塔の間で意味がそろう）。埋め込み 256 を足した 275 は補足（train と val で別の検出塔の埋め込みの空間）。
INST = {"train": D.F18 / "cf/D0-INST-UQ_train.npz", "val": D.F18 / "final/D0-INST-UQ_val.npz"}
GTI = {part: D.F18 / f"final/D-GT-INST_{part}.npz" for part in ("train", "val")}
BOX_CGRID = (1e-4, 1e-3, 1e-2, 1e-1, 1.0)
BOX_CGRID_FIRST = (1e-2, 1e-1, 1.0)   # 最初の格子。全部が端の 1e-2 を選んだので下へ 1e-3・1e-4 を足した（選び方は同じ）。最初の結果は box_first_grid.json
BG = 15


def _xyxy(b):
    return np.stack([b[..., 0] - b[..., 2] / 2, b[..., 1] - b[..., 3] / 2, b[..., 0] + b[..., 2] / 2, b[..., 1] + b[..., 3] / 2], -1)


def box_targets(pred_box, gt, count):
    """枠ごとのクラス。pred_box (N, K, 4)、gt (N, K, 19)（one-hot 15 と枠 4）、count (N,)。"""
    p, g = _xyxy(pred_box), _xyxy(gt[..., 15:19])
    lt = np.maximum(p[:, :, None, :2], g[:, None, :, :2])
    rb = np.minimum(p[:, :, None, 2:], g[:, None, :, 2:])
    inter = np.clip(rb - lt, 0, None).prod(-1)
    ap_ = ((p[..., 2] - p[..., 0]) * (p[..., 3] - p[..., 1]))[:, :, None]
    ag = ((g[..., 2] - g[..., 0]) * (g[..., 3] - g[..., 1]))[:, None, :]
    iou = inter / np.maximum(ap_ + ag - inter, 1e-12)
    valid = np.arange(gt.shape[1])[None, :] < count[:, None]
    iou = np.where(valid[:, None, :], iou, -1.0)
    j = iou.argmax(-1)
    best = np.take_along_axis(iou, j[..., None], -1)[..., 0]
    cls = gt[..., :15].argmax(-1)
    t = np.take_along_axis(cls, j, 1)
    return np.where(best >= 0.5, t, BG)


def load_inst(part, ids):
    with np.load(INST[part]) as z:
        fid = [str(x) for x in z["frame_ids"]]
        pos = {f: i for i, f in enumerate(fid)}
        assert sorted(fid) == sorted(ids)
        x = z["x"][[pos[f] for f in ids]].astype(np.float64)
    with np.load(GTI[part]) as z:
        fid = [str(x_) for x_ in z["frame_ids"]]
        pos = {f: i for i, f in enumerate(fid)}
        assert sorted(fid) == sorted(ids)
        gt, cnt = z["x"][[pos[f] for f in ids]].astype(np.float64), z["count"][[pos[f] for f in ids]]
    return x, box_targets(x[..., 15:19], gt, cnt)


def _box_cv(X, y, splits, Cv):
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import log_loss
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    oof = np.zeros((len(y), BG + 1))
    for tr, te in splits:
        m = make_pipeline(StandardScaler(), LogisticRegression(C=Cv, max_iter=3000)).fit(X[tr], y[tr])
        oof[np.ix_(te, m.classes_)] = m.predict_proba(X[te])
    return float(log_loss(y, np.clip(oof, 1e-7, 1), labels=list(range(BG + 1)))), P.data_opened()


def _box_refit(X, y, Cv, Xv):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    m = make_pipeline(StandardScaler(), LogisticRegression(C=Cv, max_iter=3000)).fit(X, y)
    out = np.zeros((len(Xv), BG + 1))
    out[:, m.classes_] = m.predict_proba(Xv)
    return out, P.data_opened()


def box_quality(y, Pm, names):
    from sklearn.metrics import average_precision_score
    per = {}
    for c, nm in enumerate(names):
        pos = int((y == c).sum())
        per[nm] = {"AP": float(average_precision_score(y == c, Pm[:, c])), "positives": pos} if pos else {"excluded": "val に枠が無い"}
    used = [v["AP"] for v in per.values() if "AP" in v]
    return {"mean_AP": float(np.mean(used)), "n_classes": len(used), "per_class": per}


def cmd_box(_):
    from sklearn.decomposition import PCA
    from sklearn.model_selection import GroupKFold
    t0 = time.time()
    S = setup()
    opened: set = set()
    names = S["names"]
    ids = {part: S[part]["ids"] for part in ("train", "val")}
    inst, tgt = {}, {}
    for part in ("train", "val"):
        inst[part], tgt[part] = load_inst(part, ids[part])
    K = inst["val"].shape[1]
    ph = {}
    with np.load(D.O / "probe/S1_s42.npz") as z:
        assert [str(x) for x in z["train_ids"]] == ids["train"] and [str(x) for x in z["val_ids"]] == ids["val"]
        s1 = {part: z[part].astype(np.float64) for part in ("train", "val")}
    ph["1a"] = {}
    for part in ("train", "val"):
        with np.load(P8[part]) as z:
            assert [str(x) for x in z["frame_ids"]] == ids[part]
            ph["1a"][part] = z["x"].astype(np.float64)
    ph["1b"] = s1
    ph["1e"] = {part: P.shuffle_with_map(part, ids[part], s1[part])[0] for part in ("train", "val")}
    s2 = {part: P.read_rows(D.PT_CACHE, ids[part])[0] for part in ("train", "val")}
    pca = PCA(n_components=64, random_state=0).fit(s2["train"])
    ph["1c"] = {part: pca.transform(s2[part]).astype(np.float64) for part in ("train", "val")}
    groups = np.repeat([D.C.video_of(f) for f in ids["train"]], K)
    y = {part: tgt[part].reshape(-1) for part in ("train", "val")}
    splits = list(GroupKFold(n_splits=5).split(np.zeros(len(y["train"])), y["train"], groups))
    feats = {}
    for dv, sl in (("19", slice(0, 19)), ("275", slice(0, 275))):
        det = {part: inst[part][..., sl].reshape(-1, sl.stop) for part in ("train", "val")}
        feats[(dv, "det")] = det
        for a in ("1a", "1b", "1c", "1e"):
            feats[(dv, a)] = {part: np.hstack([det[part], np.repeat(ph[a][part], K, 0)]) for part in ("train", "val")}
    pool = Parallel(n_jobs=JOBS)
    prev = D.read_json(OUT / "box_first_grid.json")["results"] if (OUT / "box_first_grid.json").exists() else {}
    ll = {k: {Cv: prev[f"{k[0]}|{k[1]}"]["oof_logloss"][str(Cv)] for Cv in BOX_CGRID_FIRST} for k in feats if f"{k[0]}|{k[1]}" in prev}
    jobs = [(k, Cv) for k in feats for Cv in BOX_CGRID if Cv not in ll.get(k, {})]
    t = time.time()
    got = pool(delayed(_box_cv)(feats[k]["train"], y["train"], splits, Cv) for k, Cv in jobs)
    for (k, Cv), (v, op) in zip(jobs, got):
        ll.setdefault(k, {})[Cv] = v
        opened.update(op)
    best = {k: min(BOX_CGRID, key=lambda c: (ll[k][c], c)) for k in feats}
    log("枠ごとの C の選定", f"{time.time() - t:.0f}s", {f"{k[0]}+{k[1]}": best[k] for k in feats})
    keys = list(feats)
    got = pool(delayed(_box_refit)(feats[k]["train"], y["train"], best[k], feats[k]["val"]) for k in keys)
    res = {}
    for k, (Pm, op) in zip(keys, got):
        opened.update(op)
        q = box_quality(y["val"], Pm, names)
        res[f"{k[0]}|{k[1]}"] = {"det_dims": int(k[0]), "arm": k[1], "C": best[k], "C_at_grid_edge": best[k] in (BOX_CGRID[0], BOX_CGRID[-1]),
                                 "oof_logloss": {str(c): v for c, v in ll[k].items()}, **q}
    raw = box_quality(y["val"], np.hstack([inst["val"][..., :15].reshape(-1, 15), np.zeros((len(y["val"]), 1))]), names)
    for dv in ("19", "275"):
        for a in ("1a", "1b", "1c", "1e"):
            res[f"{dv}|{a}"]["minus_det"] = res[f"{dv}|{a}"]["mean_AP"] - res[f"{dv}|det"]["mean_AP"]
    cnt = {part: {"boxes": int(y[part].size), "background": int((y[part] == BG).sum())} for part in ("train", "val")}
    chk = {"frames": frames_check(S), "no_gpu": gpu_check(), "no_test_files_opened": test_check(opened),
           "shuffle_not_above_1b": {dv: {"1b": res[f"{dv}|1b"]["mean_AP"], "1e": res[f"{dv}|1e"]["mean_AP"],
                                         "ok": res[f"{dv}|1e"]["mean_AP"] <= res[f"{dv}|1b"]["mean_AP"]} for dv in ("19", "275")}}
    lines = ["検出塔の枠ごとの特徴は保存済みだった（10-18 の契約の D0-INST-UQ。順伝播で作り直していない）。"
             "標的は枠ごとのクラス（IoU 0.5 以上で最も重なる正解の枠のクラス、無ければ背景。16 クラス）。"
             "train は交差適合用の検出塔の枠（本番の検出塔の train の予測は使わない）、val は本番の検出塔の枠（一枚 11 個）。"
             "当てはめは多クラスのロジスティック回帰、C は train の中の動画単位の 5 分割で選んだ。1c は backbone の特徴を train で 64 次元に縮めた（PCA）。"
             "指標は val の枠の、クラスごとの平均適合率の平均（背景を除く、val に枠の在るクラス）。",
             f"枠の数: train {cnt['train']['boxes']}（背景 {cnt['train']['background']}）、val {cnt['val']['boxes']}（背景 {cnt['val']['background']}）", "",
             f"参考: 当てはめなし（枠の 15 クラスの点数そのもの）{raw['mean_AP']:.4f}", "",
             "| 検出塔の特徴 | 足したもの | 平均適合率 | 検出塔の特徴だけとの差 | C |", "|---|---|---|---|---|"]
    for dv, dn in (("19", "点数と枠 19（主）"), ("275", "＋埋め込み 275（補足）")):
        for a in ("det", "1a", "1b", "1c", "1e"):
            v = res[f"{dv}|{a}"]
            lines.append(f"| {dn} | {'なし' if a == 'det' else a + ' ' + ARM_NAMES[a]} | {v['mean_AP']:.4f} | "
                         f"{'—' if a == 'det' else format(v['minus_det'], '+.4f')} | {v['C']}{'（端）' if v['C_at_grid_edge'] else ''} |")
    lines += ["", f"- C の格子 {list(BOX_CGRID)}。最初の格子 {list(BOX_CGRID_FIRST)} で十本とも端の 1e-2 を選んだので、下へ 1e-3・1e-4 を足した"
              "（選び方は同じ。最初の格子の値は box_first_grid.json）",
              "- 1e が 1b を上回らない: " + "、".join(f"{dv} 1b {v['1b']:.4f} / 1e {v['1e']:.4f} → {v['ok']}" for dv, v in chk["shuffle_not_above_1b"].items()),
              f"- test のファイルを開いていない → {chk['no_test_files_opened']['ok']}。GPU を使っていない → {chk['no_gpu']['ok']}"]
    inputs = {k: {"path": str(v), "sha256": D.sha256(v)} for k, v in (("inst_train_cf", INST["train"]), ("inst_val", INST["val"]),
                                                                    ("gt_inst_train", GTI["train"]), ("gt_inst_val", GTI["val"]))}
    out = {**header("確かめ 1 の枠ごとの比べ"), "status": "行った", "inputs": inputs, "box_counts": cnt,
           "raw_scores": raw, "results": res, "checks": chk, "report_lines": lines, "elapsed_s": time.time() - t0}
    D.write_json(OUT / "box.json", out)
    log("枠ごと", {k: round(v["mean_AP"], 4) for k, v in res.items()}, "当てはめなし", round(raw["mean_AP"], 4))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("base", "p23", "p1", "box", "report"):
        sub.add_parser(c)
    a = ap.parse_args()
    if a.cmd == "report":
        import probe2_report as PR
        PR.cmd_report(a)
        return
    {"base": cmd_base, "p23": cmd_p23, "p1": cmd_p1, "box": cmd_box}[a.cmd](a)


if __name__ == "__main__":
    main()
