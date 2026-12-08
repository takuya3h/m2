"""工程の指標（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC §2.2・完了判定 c）。既存の評価の関数を呼ばずに実装する。

単位:
- macro Jaccard・macro precision・macro recall・frame accuracy・工程別の値: その split の動画の予測をまとめて一回計算し、
  その split の正解に在る工程だけで平均する。予測が一件も無い工程の precision は零とし、その件数を記録する
- Edit・F1@10・F1@25・F1@50: 動画ごとに、採点対象のフレームを時刻順に並べた列の上で、同じ工程が続く範囲を区間とし、
  動画ごとに計算して平均する（既存の PhaseEvaluator と同じ単位）。Edit は 0〜100
  区間の照合は、既存の関数の docstring の定義（正解の区間ごとに、同じ工程で未使用の予測の区間のうち IoU 最大の一つ、
  IoU が閾値以上なら当たり）と同じ定義を別に書いたもの
- 動画ごとの macro Jaccard: 動画ごとに、その動画の正解に在る工程で平均
- 工程の群の値: signature class の Jaccard の平均と、陰性対照群の recall の平均（その split の正解に在る工程だけ。使った工程を記録）
- 正解が IGNORE（-100）のフレームは採点しない（val・test には無い）
"""
from __future__ import annotations

import numpy as np

IGNORE = -100


def _confusion(pred, gt, n):
    m = np.zeros((n, n), np.int64)
    np.add.at(m, (gt, pred), 1)
    return m


def frame_scores(pred, gt, names):
    """split をまとめた一回の計算。pred・gt は連結した列。"""
    n = len(names)
    keep = gt != IGNORE
    pred, gt = pred[keep], gt[keep]
    cm = _confusion(pred, gt, n)
    tp = np.diag(cm).astype(np.float64)
    gt_n = cm.sum(1).astype(np.float64)
    pr_n = cm.sum(0).astype(np.float64)
    present = gt_n > 0
    jac = np.divide(tp, gt_n + pr_n - tp, out=np.zeros(n), where=(gt_n + pr_n - tp) > 0)
    prec = np.divide(tp, pr_n, out=np.zeros(n), where=pr_n > 0)
    rec = np.divide(tp, gt_n, out=np.zeros(n), where=gt_n > 0)
    no_pred = [names[c] for c in range(n) if present[c] and pr_n[c] == 0]
    return {"macro_jaccard": float(jac[present].mean()), "macro_precision": float(prec[present].mean()),
            "macro_recall": float(rec[present].mean()), "frame_accuracy": float(tp.sum() / max(1, len(gt))),
            "n_frames": int(len(gt)), "present": [names[c] for c in range(n) if present[c]],
            "precision_zero_no_prediction": no_pred, "n_precision_zero_no_prediction": len(no_pred),
            "per_class": {names[c]: {"jaccard": float(jac[c]), "precision": float(prec[c]), "recall": float(rec[c]),
                                     "gt_frames": int(gt_n[c]), "pred_frames": int(pr_n[c]), "present": bool(present[c])}
                          for c in range(n)}}


def segments(seq):
    """(開始, 終わりの次, 工程) の列。"""
    seq = np.asarray(seq)
    if seq.size == 0:
        return []
    cut = np.flatnonzero(seq[1:] != seq[:-1]) + 1
    starts = np.concatenate([[0], cut])
    ends = np.concatenate([cut, [len(seq)]])
    return [(int(s), int(e), int(seq[s])) for s, e in zip(starts, ends)]


def edit(pred, gt):
    a = [s[2] for s in segments(pred)]
    b = [s[2] for s in segments(gt)]
    if not a and not b:
        return 100.0
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1]))
        prev = cur
    return 100.0 * (1.0 - prev[-1] / max(len(a), len(b)))


def f1_at(pred, gt, thr):
    ps, gs = segments(pred), segments(gt)
    if not ps and not gs:
        return 1.0
    if not ps or not gs:
        return 0.0
    P = np.array([[s, e] for s, e, _ in ps], float)
    G = np.array([[s, e] for s, e, _ in gs], float)
    pl = np.array([c for *_, c in ps])
    gl = np.array([c for *_, c in gs])
    inter = np.clip(np.minimum(G[:, None, 1], P[None, :, 1]) - np.maximum(G[:, None, 0], P[None, :, 0]), 0, None)
    union = np.maximum(G[:, None, 1], P[None, :, 1]) - np.minimum(G[:, None, 0], P[None, :, 0])
    iou = np.where(gl[:, None] == pl[None, :], inter / union, -1.0)
    used = np.zeros(len(ps), bool)
    tp = 0
    for g in range(len(gs)):
        row = np.where(used, -1.0, iou[g])
        j = int(np.argmax(row))
        if row[j] > 0 and row[j] >= thr:
            used[j] = True
            tp += 1
    if tp == 0:
        return 0.0
    prec, rec = tp / len(ps), tp / len(gs)
    return 2 * prec * rec / (prec + rec)


def video_macro_jaccard(pred, gt, n):
    keep = gt != IGNORE
    pred, gt = pred[keep], gt[keep]
    vals = []
    for c in np.unique(gt):
        tp = np.sum((pred == c) & (gt == c))
        vals.append(tp / np.sum((pred == c) | (gt == c)))
    return float(np.mean(vals)), float(np.mean(pred == gt))


def all_metrics(pred_by_video, gt_by_video, names, groups=None):
    """SPEC §2.2 の全ての指標。pred・gt は八工程の番号の列（動画ごと）。"""
    vids = list(pred_by_video)
    P = np.concatenate([np.asarray(pred_by_video[v]) for v in vids])
    G = np.concatenate([np.asarray(gt_by_video[v]) for v in vids])
    out = frame_scores(P, G, names)
    seg = {"edit": [], "f1_10": [], "f1_25": [], "f1_50": []}
    per_video = {}
    for v in vids:
        p, g = np.asarray(pred_by_video[v]), np.asarray(gt_by_video[v])
        keep = g != IGNORE
        p, g = p[keep], g[keep]
        seg["edit"].append(edit(p, g))
        seg["f1_10"].append(f1_at(p, g, 0.10))
        seg["f1_25"].append(f1_at(p, g, 0.25))
        seg["f1_50"].append(f1_at(p, g, 0.50))
        mj, acc = video_macro_jaccard(p, g, len(names))
        per_video[v] = {"macro_jaccard": mj, "frame_accuracy": acc, "edit": seg["edit"][-1], "f1_10": seg["f1_10"][-1],
                        "f1_25": seg["f1_25"][-1], "f1_50": seg["f1_50"][-1]}
    out.update({k: float(np.mean(x)) for k, x in seg.items()})
    out["per_video"] = per_video
    if groups is not None:
        sig = [p for p in groups["signature"] if out["per_class"][p]["present"]]
        neg = [p for p in groups["negative_control"] if out["per_class"][p]["present"]]
        out["groups"] = {"signature_mean_jaccard": float(np.mean([out["per_class"][p]["jaccard"] for p in sig])) if sig else None,
                         "signature_used": sig,
                         "negative_mean_recall": float(np.mean([out["per_class"][p]["recall"] for p in neg])) if neg else None,
                         "negative_used": neg}
    return out
