"""正解の腕の信号（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、契約の修正 4 の C・E）。本体の .venv で動かす。

正解の工程の one-hot（八工程。disinfection のフレームは零）を、副指標の道具と同じ工程の正解の出所
（data/processed/phase_manifest。metrics.frame_phase と metrics.phase_names）から作る。
列の並びは対の契約の工程塔の出力と同じ: 九工程の語彙（phase_vocab.json の番号順）から disinfection を外した順
（対の契約の dt_common.phase8()。その記録 class_order と同じ）。フレームは Fold A の各 split の術具注釈のあるフレーム。

    gt_signals.py make      $DIA_STORE/signals/gt/gt_{train,val,test}.npz（frame_ids, x）を書き、gt_signals.json に hash を記録する
    gt_signals.py check     置いた信号を出所から作り直して一致を確かめる。陽性対照: 一フレームを書き換えた写しは一致しない。
                            列の並びの確かめ: 受け取った予測の信号（三つの seed の val）の最大の列と正解の工程の一致率を、
                            この並びと、disinfection を外さない並び（九工程の先頭の八つ）で比べる

フレームごとの信号は repo に置かない（置き場は repo の外）。repo には hash と件数だけを書く。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import metrics as MT  # noqa: E402
import signals_check as SC  # noqa: E402

DROP = "disinfection"
GT_DIR = C.STORE / "signals" / "gt"
REC = C.DEST / "gt_signals.json"


def phase8() -> list[str]:
    return [p for p in MT.phase_names() if p != DROP]


def build(split: str, order: list[str] | None = None) -> tuple[list[str], np.ndarray]:
    """split の術具注釈のあるフレーム（名前の昇順）の one-hot。order は列の並び（既定は八工程）。"""
    order = order or phase8()
    names = MT.phase_names()
    fp = MT.frame_phase(split)
    ids = sorted(SC.fold_frames(split))
    missing = [f for f in ids if f not in fp]
    assert not missing, f"{split}: 正解の工程が無いフレーム {len(missing)} 件（例 {missing[:3]}）"
    x = np.zeros((len(ids), len(order)), np.float32)
    for i, f in enumerate(ids):
        p = names[fp[f]]
        if p in order:
            x[i, order.index(p)] = 1.0
    return ids, x


def check(path, split: str) -> dict:
    ids, x = C.load_signal(path)
    ref_ids, ref_x = build(split)
    same_ids = ids == ref_ids
    equal = same_ids and x.shape == ref_x.shape and bool(np.array_equal(x, ref_x))
    rows = x.sum(1)
    return {"path": str(path), "sha256": C.sha256(path), "n": len(ids), "dim": int(x.shape[1]), "frame_ids_equal": same_ids,
            "equal_to_manifest": equal, "rows_onehot": int((rows == 1).sum()), "rows_zero": int((rows == 0).sum()),
            "rows_other": int(((rows != 0) & (rows != 1)).sum())}


def make() -> dict:
    GT_DIR.mkdir(parents=True, exist_ok=True)
    names = MT.phase_names()
    rec = {"task_id": C.TASK_ID, "rule": "契約の修正 4 の C: 正解の工程の one-hot。八工程。disinfection のフレームは零",
           "class_order": phase8(), "dropped": DROP,
           "source": {"frame_phase": "metrics.frame_phase（data/processed/phase_manifest/<split>.json の clips[].frames[].label）",
                      "phase_vocab_sha256": C.sha256(C.MANIFEST_DIR / "phase_vocab.json"),
                      **{f"manifest_{s}_sha256": C.sha256(C.MANIFEST_DIR / f"{s}.json") for s in C.SPLITS}},
           "files": {}}
    for split in C.SPLITS:
        ids, x = build(split)
        path = GT_DIR / f"gt_{split}.npz"
        np.savez(path, frame_ids=np.asarray(ids), x=x)
        fp = MT.frame_phase(split)
        n_by = {p: 0 for p in names}
        for f in ids:
            n_by[names[fp[f]]] += 1
        rec["files"][split] = {"path": str(path), "sha256": C.sha256(path), "n": len(ids), "dim": int(x.shape[1]),
                               "disinfection_frames": n_by[DROP], "frames_by_phase": n_by}
    C.write_json(REC, rec)
    return rec


def order_agreement() -> dict:
    """受け取った予測の信号の最大の列と正解の工程の一致率（disinfection のフレームを除く）。"""
    names = MT.phase_names()
    fp = MT.frame_phase("val")
    alt = names[:8]  # disinfection を外さない並び（誤った読みの作り物）
    out = {}
    for seed in C.SEEDS:
        ids, x = C.load_signal(C.STORE / "signals" / f"seed{seed}" / "pred_val.npz")
        keep = [i for i, f in enumerate(ids) if names[fp[f]] != DROP]
        am = x[keep].argmax(1)
        truth = [names[fp[ids[i]]] for i in keep]
        out[str(seed)] = {"n": len(keep),
                          "agree_phase8": float(np.mean([phase8()[a] == t for a, t in zip(am, truth)])),
                          "agree_first8_of_9": float(np.mean([alt[a] == t for a, t in zip(am, truth)]))}
    return out


def run_check() -> dict:
    rec = C.read_json(REC)
    res = {s: check(GT_DIR / f"gt_{s}.npz", s) for s in C.SPLITS}
    for s in C.SPLITS:
        res[s]["sha256_equal_record"] = res[s]["sha256"] == rec["files"][s]["sha256"]
        res[s]["shape"] = SC.shape_ok(GT_DIR / f"gt_{s}.npz", s)
    # 陽性対照: val の一フレームを別の工程に書き換えた写し
    ids, x = C.load_signal(GT_DIR / "gt_val.npz")
    i = int(np.flatnonzero(x.sum(1) == 1)[0])
    y = x.copy()
    j = int(y[i].argmax())
    y[i] = 0
    y[i, (j + 1) % y.shape[1]] = 1
    alt = C.STORE / "b_signals" / "gt_val_one_frame_altered.npz"
    alt.parent.mkdir(parents=True, exist_ok=True)
    np.savez(alt, frame_ids=np.asarray(ids), x=y)
    ctl = check(alt, "val")
    ctl["altered_frame"] = ids[i]
    order = order_agreement()
    ok = (all(res[s]["equal_to_manifest"] and res[s]["sha256_equal_record"] and res[s]["rows_other"] == 0
              and res[s]["rows_zero"] == rec["files"][s]["disinfection_frames"]
              and res[s]["shape"]["dim_ok"] and res[s]["shape"]["finite"] and res[s]["shape"]["frames_equal_fold"]
              for s in C.SPLITS)
          and not ctl["equal_to_manifest"]
          and all(v["agree_phase8"] > v["agree_first8_of_9"] for v in order.values()))
    out = {"checks": res, "control_one_frame_altered": ctl, "order_agreement_val": order, "pass": bool(ok)}
    rec["check"] = out
    C.write_json(REC, rec)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("make", "check"))
    a = ap.parse_args()
    if a.cmd == "make":
        r = make()
        print({s: (v["n"], v["disinfection_frames"], v["sha256"][:12]) for s, v in r["files"].items()})
    else:
        r = run_check()
        print({s: v["equal_to_manifest"] for s, v in r["checks"].items()}, "control", r["control_one_frame_altered"]["equal_to_manifest"],
              r["order_agreement_val"], "pass", r["pass"])


if __name__ == "__main__":
    main()
