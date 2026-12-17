"""修正 12（spec.yaml meta.amendments 2026-12-11 の三件目、利用者の決定）: 枠ごとの当てはめで検出の点数を付け直し、val の mAP を測る。
GPU を使わない（probe2 と同じく CUDA を見えなくする）。塔も interface も学習しない。Fold A の train と val だけ。

    python probe2_rescore.py run      当てはめ（修正 11 の枠ごとの比べと同じ）、付け直し、採点、確かめ。出力 $A/probe2/p12.json

決めたこと（測る前。報告にも書く）
- 付け直す対象: 検出塔単独の保存済みの val の予測（一枚 300 個）のうち、修正 11 の枠ごとの比べの枠（重複しない query の上位 11 個、
  D0-INST-UQ）から出た予測。対応は枠の一致（画像の大きさで割った中心と幅高の差の最大が 1e-4 未満）で取り、点数がその query の
  そのクラスの確率と一致することを確かめる。対象に入らない予測は元のまま。
- (i) 置き換え: 対象の予測 (枠, クラス c) の点数を、当てはめた 16 クラス（15 + 背景）の確率の c で置き換える。
  (ii) logit の和: 全部の予測を logit(s) にし、対象の予測に w·logit(p̂_c) を足す（logit は [1e-6, 1 − 1e-6] で切る）。
- 上限: 対象の枠に正解のクラス（修正 11 と同じ: IoU 0.5 以上で最も重なる正解の枠のクラス、無ければ背景）を与える。正解のクラスの予測を
  対象でないどの予測より上（1 + s）、それ以外のクラスの予測をどの予測より下（s − 1）に置く。上限 A は背景の枠も下げる（16 クラス）、
  上限 B は正解の枠に重なる枠だけを直し、背景の枠は元のまま（記録の (b) に近い読み）。
- 取り違えの件数: 点数（確率の尺度。(ii) は σ を掛ける）0.05 以上の予測のうち、クラスを問わず IoU が最大の正解の枠（IoU 0.5 以上）の
  クラスが予測のクラスと違い、両方が Forceps・Hook・Scissors・Needle Holders・Tweezers に入るもの（記録の SPEC §4.4 の足切りと取り違えの定義）。
- 正解の工程の腕: train・val とも正解の九工程の one-hot を足す。C は他の腕と同じく train の中の動画単位の 5 分割で選ぶ。
  ほかの腕の C は修正 11 の box.json の値（同じ選び方）を使い、当てはめ直した枠の平均適合率が box.json と一致することを確かめる。
"""
from __future__ import annotations

import os

os.environ["CUDA_VISIBLE_DEVICES"] = ""  # 修正 12: GPU を使用しない（numpy・torch を読む前に置く）
for _k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_k] = "1"

import argparse  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402
import probe2 as Q  # noqa: E402  open の監査の仕組みを入れる（probe2 の冒頭）
from joblib import Parallel, delayed  # noqa: E402

P, D, M = Q.P, Q.D, Q.M
F5 = ["Forceps", "Hook", "Scissors", "Needle Holders", "Tweezers"]
ADDS = ("det", "1a", "1b", "1e", "gtph")
ADD_NAMES = {"det": "なし（特徴だけ）", "1a": "工程の確率（予測、seed 42）", "1b": "時間ヘッドの中間 seed 42",
             "1e": "入れ替えの対照（1b）", "gtph": "正解の工程"}
METHODS = ("replace", "logit0.25", "logit0.5", "logit1.0")
MAP_TOL = 1e-4
THR = 0.05
BEST_P23 = {"pred": ("3_sig|pred|0.5", 0.0050), "gt": ("3_sig|gt|1.0", 0.0080)}


def gt_boxes(ann, img_row, n):
    G = np.zeros((n, 11, 4))
    Gc = np.full((n, 11), -1)
    cnt = np.zeros(n, int)
    for a in ann["annotations"]:
        t = img_row[a["image_id"]]
        G[t, cnt[t]] = a["bbox"]
        Gc[t, cnt[t]] = a["category_id"]
        cnt[t] += 1
    return G, Gc, cnt


def iou_max_class(bb, row, G, Gc, cnt):
    """予測ごとに、クラスを問わず IoU が最大の正解の枠（IoU 0.5 以上）のクラス。無ければ −1。"""
    p = np.stack([bb[:, 0], bb[:, 1], bb[:, 0] + bb[:, 2], bb[:, 1] + bb[:, 3]], 1)
    g = G[row]
    g = np.stack([g[..., 0], g[..., 1], g[..., 0] + g[..., 2], g[..., 1] + g[..., 3]], -1)
    lt = np.maximum(p[:, None, :2], g[..., :2])
    rb = np.minimum(p[:, None, 2:], g[..., 2:])
    inter = np.clip(rb - lt, 0, None).prod(-1)
    ua = (bb[:, 2] * bb[:, 3])[:, None] + G[row][..., 2] * G[row][..., 3] - inter
    iou = np.where(np.arange(11)[None, :] < cnt[row][:, None], inter / np.maximum(ua, 1e-12), -1.0)
    j = iou.argmax(1)
    best = iou[np.arange(len(row)), j]
    return np.where(best >= 0.5, Gc[row, j], -1)


def confusions(score_prob, cat, gcls, names):
    f5 = np.array([n in F5 for n in names])
    m = (score_prob >= THR) & f5[cat] & (gcls >= 0) & (gcls != cat)
    m &= f5[np.where(gcls >= 0, gcls, 0)]
    pairs = {}
    for g_, c_ in zip(gcls[m], cat[m]):
        k = f"{names[g_]} → {names[c_]}"
        pairs[k] = pairs.get(k, 0) + 1
    return {"total": int(m.sum()), "pairs": dict(sorted(pairs.items(), key=lambda t: -t[1]))}


def cmd_run(_):
    t0 = time.time()
    S = Q.setup()
    opened: set = set()
    names = S["names"]
    ids = {part: S[part]["ids"] for part in ("train", "val")}
    res = S["res"]
    img_row = S["val"]["img_row"]
    ann = json.loads((P.ANN / "instances_val.json").read_text())
    wh = {im["id"]: (im["width"], im["height"]) for im in ann["images"]}
    n = len(ids["val"])
    row = np.array([img_row[r["image_id"]] for r in res])
    cat = np.array([r["category_id"] for r in res])
    s = np.array([r["score"] for r in res], np.float64)
    bb = np.array([r["bbox"] for r in res], np.float64)
    W = np.array([wh[r["image_id"]][0] for r in res], np.float64)
    H = np.array([wh[r["image_id"]][1] for r in res], np.float64)
    box = np.stack([(bb[:, 0] + bb[:, 2] / 2) / W, (bb[:, 1] + bb[:, 3] / 2) / H, bb[:, 2] / W, bb[:, 3] / H], 1)

    # 枠の対応
    inst, tgt = {}, {}
    for part in ("train", "val"):
        inst[part], tgt[part] = Q.load_inst(part, ids[part])
    K = inst["val"].shape[1]
    dist = np.abs(inst["val"][row][:, :, 15:19] - box[:, None, :]).max(-1)
    kk = dist.argmin(1)
    hit = dist[np.arange(len(res)), kk] < MAP_TOL
    k_of = np.where(hit, kk, -1)
    sdiff = float(np.abs(inst["val"][row[hit], kk[hit], cat[hit]] - s[hit]).max())
    per_img = np.bincount(row[hit], minlength=n)
    queries_hit = len({(int(a), int(b)) for a, b in zip(row[hit], kk[hit])})
    mapping = {"preds": len(res), "targets": int(hit.sum()), "target_frac": float(hit.mean()),
               "targets_per_image_mean": float(per_img.mean()), "queries_with_preds": queries_hit, "queries_total": int(n * K),
               "max_abs_score_diff": sdiff, "ok": sdiff < 1e-6,
               "second_nearest_min": float(np.sort(dist[hit], 1)[:, 1].min()) if K > 1 else None}
    Q.log("対応", mapping)

    # 当てはめ（修正 11 の枠ごとの比べと同じ材料と選び方）
    with np.load(D.O / "probe/S1_s42.npz") as z:
        assert [str(x) for x in z["train_ids"]] == ids["train"] and [str(x) for x in z["val_ids"]] == ids["val"]
        s1 = {part: z[part].astype(np.float64) for part in ("train", "val")}
    ph = {"1b": s1, "1e": {part: P.shuffle_with_map(part, ids[part], s1[part])[0] for part in ("train", "val")}, "1a": {}}
    for part in ("train", "val"):
        with np.load(Q.P8[part]) as z:
            assert [str(x) for x in z["frame_ids"]] == ids[part]
            ph["1a"][part] = z["x"].astype(np.float64)
    ph["gtph"] = {part: np.eye(len(D.phase9()))[S[part]["labels"]] for part in ("train", "val")}
    y = {part: tgt[part].reshape(-1) for part in ("train", "val")}
    groups = np.repeat([D.C.video_of(f) for f in ids["train"]], K)
    from sklearn.model_selection import GroupKFold
    splits = list(GroupKFold(n_splits=5).split(np.zeros(len(y["train"])), y["train"], groups))
    feats = {}
    for dv in (19, 275):
        det = {part: inst[part][..., :dv].reshape(-1, dv) for part in ("train", "val")}
        for a in ADDS:
            feats[(dv, a)] = det if a == "det" else {part: np.hstack([det[part], np.repeat(ph[a][part], K, 0)]) for part in ("train", "val")}
    prev = D.read_json(Q.OUT / "box.json")["results"]
    Cs = {k: prev[f"{k[0]}|{k[1]}"]["C"] for k in feats if k[1] != "gtph"}
    pool = Parallel(n_jobs=Q.JOBS)
    cv_jobs = [((dv, "gtph"), Cv) for dv in (19, 275) for Cv in Q.BOX_CGRID]
    t = time.time()
    first = pool([*(delayed(Q._box_cv)(feats[k]["train"], y["train"], splits, Cv) for k, Cv in cv_jobs),
                  *(delayed(Q._box_refit)(feats[k]["train"], y["train"], Cs[k], feats[k]["val"]) for k in Cs)])
    ll = {}
    for (k, Cv), (v, op) in zip(cv_jobs, first[:len(cv_jobs)]):
        ll.setdefault(k, {})[Cv] = v
        opened.update(op)
    Pm = {}
    for k, (pm, op) in zip(Cs, first[len(cv_jobs):]):
        Pm[k] = pm
        opened.update(op)
    for k in ll:
        Cs[k] = min(Q.BOX_CGRID, key=lambda c: (ll[k][c], c))
    second = pool(delayed(Q._box_refit)(feats[k]["train"], y["train"], Cs[k], feats[k]["val"]) for k in ll)
    for k, (pm, op) in zip(ll, second):
        Pm[k] = pm
        opened.update(op)
    Q.log("当てはめ", f"{time.time() - t:.0f}s", {f"{k[0]}|{k[1]}": Cs[k] for k in Cs})
    fitq = {}
    for k in feats:
        q = Q.box_quality(y["val"], Pm[k], names)
        ref = prev.get(f"{k[0]}|{k[1]}", {}).get("mean_AP")
        fitq[f"{k[0]}|{k[1]}"] = {"C": Cs[k], "C_at_grid_edge": Cs[k] in (Q.BOX_CGRID[0], Q.BOX_CGRID[-1]), "box_mean_AP": q["mean_AP"],
                                  "box_json_mean_AP": ref, "reproduces_box_json": (abs(q["mean_AP"] - ref) < 1e-9) if ref is not None else None,
                                  "oof_logloss": {str(c): v for c, v in ll.get(k, {}).items()} or None}

    # 付け直し
    ti = np.flatnonzero(hit)
    rr, kq, cc = row[ti], k_of[ti], cat[ti]
    base_logit = Q.logit(s, Q.EPS_S)
    jobs, prob_scale = {}, {}
    jobs["pass_none"] = ("vec", s)
    jobs["pass_logit"] = ("vec", base_logit)
    for k in feats:
        p_hat = Pm[k].reshape(n, K, -1)[rr, kq, cc]
        v = s.copy()
        v[ti] = p_hat
        key = f"{k[0]}|{k[1]}|replace"
        jobs[key], prob_scale[key] = ("vec", v), v
        for w in (0.25, 0.5, 1.0):
            z = base_logit.copy()
            z[ti] += w * Q.logit(p_hat, Q.EPS_P)
            key = f"{k[0]}|{k[1]}|logit{w}"
            jobs[key], prob_scale[key] = ("vec", z), Q.sigmoid(z)
    yb = tgt["val"][rr, kq]
    for nm, bg_down in (("oracle_A", True), ("oracle_B", False)):
        v = s.copy()
        true = cc == yb
        wrong = ~true & ((yb != Q.BG) | bg_down)
        v[ti[true]] = 1 + s[ti[true]]
        v[ti[wrong]] = s[ti[wrong]] - 1
        jobs[nm], prob_scale[nm] = ("vec", v), v
    got = Q.run_jobs(jobs, opened)
    before = D.read_json(Q.OUT / "base.json")["before"]
    G, Gc, cnt = gt_boxes(ann, img_row, n)
    gcls = iou_max_class(bb, row, G, Gc, cnt)
    conf_before = confusions(s, cat, gcls, names)
    rows = {}
    for k, v in got.items():
        rows[k] = {m: v[m] for m in ("AP", "AP50", "target_AP", "control_AP")}
        rows[k]["per_class_ap"] = v["per_class_ap"]
        rows[k]["delta"] = Q.delta(v, before)
        if k in prob_scale:
            rows[k]["confusions"] = confusions(prob_scale[k], cat, gcls, names)
    chk = {"pass_none_reproduces": {"AP": rows["pass_none"]["AP"], "ok": rows["pass_none"]["AP"] == P.RECORD_AP},
           "pass_logit_reproduces": {"AP": rows["pass_logit"]["AP"], "ok": rows["pass_logit"]["AP"] == P.RECORD_AP},
           "mapping": mapping,
           "refit_reproduces_box_json": {"by_model": {k: v["reproduces_box_json"] for k, v in fitq.items() if v["reproduces_box_json"] is not None},
                                         "ok": all(v["reproduces_box_json"] for v in fitq.values() if v["reproduces_box_json"] is not None)},
           "frames": Q.frames_check(S), "no_gpu": Q.gpu_check(), "no_test_files_opened": Q.test_check(opened)}
    # 規則
    pairs = []
    for dv in (19, 275):
        for m in METHODS:
            for a in ("1a", "1b"):
                ap = rows[f"{dv}|{a}|{m}"]["AP"]
                pairs.append({"det_dims": dv, "method": m, "arm": a, "AP": ap, "minus_before": ap - before["AP"],
                              "AP_det_only": rows[f"{dv}|det|{m}"]["AP"], "AP_shuffle": rows[f"{dv}|1e|{m}"]["AP"],
                              "meets": ap - before["AP"] >= Q.MARGIN1 and ap > rows[f"{dv}|det|{m}"]["AP"] and ap > rows[f"{dv}|1e|{m}"]["AP"]})
    rule = {"rule": "工程の確率か時間ヘッドの中間の表現を足した腕のどれかが、直す前より +0.005 以上高く、同じ特徴・同じ付け直し方の"
                    "「特徴だけ」と入れ替えの対照の両方を上回る", "pairs": pairs, "met": any(x["meets"] for x in pairs)}
    cand = [k for k in rows if k.count("|") == 2]
    best_all = max(cand, key=lambda k: rows[k]["AP"])
    best_pred = max((k for k in cand if k.split("|")[1] in ("1a", "1b")), key=lambda k: rows[k]["AP"])
    p23 = D.read_json(Q.OUT / "p23.json")["rows"]
    cmp11 = {src: {"key": key, "delta": p23[key]["delta"]["AP"], "user_quoted": q} for src, (key, q) in BEST_P23.items()}
    out = {**Q.header("修正 12 の付け直し"), "amendment": "spec.yaml meta.amendments 2026-12-11 の修正 12",
           "before": {m: before[m] for m in ("AP", "AP50", "target_AP", "control_AP")}, "before_per_class": before["per_class_ap"],
           "confusions_before": conf_before, "fits": fitq, "rows": rows, "rule": rule, "checks": chk,
           "record_upper": {"value": 0.0344, "source": "experiments/analysis/dtower_class_error_breakdown/REPORT.md 6 節 塔 2 Fold A の Δ(b)−(a)（全クラスの平均）",
                            "definition": "予測の全件で、クラスを問わず IoU が最大の正解の枠（IoU 0.5 以上）を持つ予測のクラスをその正解の枠のクラスに書き換え、重複を除いた後と、重複だけを除いた後の差"},
           "compare_amendment11_p23_best": cmp11,
           "val_selected_best": {"all": {"key": best_all, "AP": rows[best_all]["AP"], "delta": rows[best_all]["delta"]["AP"]},
                                 "pred_arms": {"key": best_pred, "AP": rows[best_pred]["AP"], "delta": rows[best_pred]["delta"]["AP"]},
                                 "note": "val で選んだ最良（選んだ値）"},
           "decisions": __doc__.split("決めたこと（測る前。報告にも書く）")[1].strip(), "elapsed_s": time.time() - t0}
    D.write_json(Q.OUT / "p12.json", out)
    Q.log("規則", rule["met"], "上限 A", round(rows["oracle_A"]["delta"]["AP"], 4), "上限 B", round(rows["oracle_B"]["delta"]["AP"], 4),
          "確かめ", {k: v.get("ok") for k, v in chk.items() if isinstance(v, dict)})


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    a = ap.parse_args()
    {"run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
