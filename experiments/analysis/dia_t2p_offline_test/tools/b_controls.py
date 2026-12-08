"""完了判定 b・c の対照（T-2026-12-09-dia-t2p-offline-test-bengio、Task B）。GPU を使わない。

b  八工程の教師: 出力の次元が八、損失に入るフレームに disinfection が零件、時間ヘッドの入力の列の長さが外す前と同じ。
   空振りでないこと: disinfection を教師に残した写し（九工程の恒等の対応）では検査が落ちる
c  指標の道具: 全て当たり・全て外れ・区間を一つずらした作り物で手計算の値と一致。実際の予測（12-08 の bengio の run の val の確率）で
   既存の評価の関数（egosurgery.metrics.phase.PhaseEvaluator）と一致。空振りでないこと: 予測を一フレーム書き換えた写しで値が変わる

    .venv/bin/python …/b_controls.py b|c
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import dt_common as D
import numpy as np
import phase_metrics as PM
from dt_common import C


def teacher_check(mapping, n_out):
    seqs = D.sequences(D.fold()["train"])
    dis = D.phase9().index(D.DROP)
    in_loss_dis = 0
    lens_after, lens_before = {}, {}
    for v, frames, y in seqs:
        m = mapping[y]
        in_loss_dis += int(((y == dis) & (m != D.IGNORE)).sum())
        lens_after[v] = len(m)
        lens_before[v] = len(y)
    return {"n_out": n_out, "out_is_8": n_out == 8, "disinfection_frames_in_loss": in_loss_dis,
            "disinfection_frames_total": int(sum(int((y == dis).sum()) for _, _, y in seqs)),
            "lengths_equal_before": lens_after == lens_before,
            "ok": n_out == 8 and in_loss_dis == 0 and lens_after == lens_before}


def cmd_b(_):
    import to_train as TT
    model = TT.build()
    n_out = model.stage1.conv_out.out_channels
    assert all(s.conv_out.out_channels == n_out for s in model.refine_stages)
    ok = teacher_check(D.map98(), n_out)
    bad = teacher_check(np.arange(9), 9)
    res = {"eight": ok, "control_nine_kept": bad, "control_fails": not bad["ok"], "map98": D.map98().tolist(),
           "phase8": D.phase8()}
    D.write_json(D.ANALYSIS / "b_teacher_check.json", res)
    print(json.dumps({"ok": ok, "control": bad}, ensure_ascii=False))


def cmd_c(_):
    from egosurgery.metrics.phase import PhaseEvaluator
    names = ["a", "b", "c"]
    gt = {"v1": np.array([0, 0, 0, 1, 1, 2, 2, 2, 2, 0])}
    cases = {}
    # 全て当たり
    m = PM.all_metrics({"v1": gt["v1"].copy()}, gt, names)
    cases["all_correct"] = {"got": [m["macro_jaccard"], m["macro_precision"], m["macro_recall"], m["frame_accuracy"], m["edit"],
                                    m["f1_10"], m["f1_50"]], "hand": [1, 1, 1, 1, 100, 1, 1]}
    # 全て外れ（0→1、1→2、2→0）
    wrong = (gt["v1"] + 1) % 3
    m = PM.all_metrics({"v1": wrong}, gt, names)
    # 区間の並び: 予測 [1,2,0,1]、正解 [0,1,2,0]。先頭に 0 を足し末尾の 1 を消す → 編集距離 2 → edit = 100 * (1 - 2/4) = 50
    # （初めの手計算は 0 と書いたが誤り。道具の 50 を手で確かめ直した）。F1 は同じ工程の区間が重ならないので 0
    cases["all_wrong"] = {"got": [m["macro_jaccard"], m["macro_precision"], m["macro_recall"], m["frame_accuracy"], m["edit"],
                                  m["f1_10"]], "hand": [0, 0, 0, 0, 50.0, 0]}
    # 区間を一つずらす: 正解 [0,0,0,1,1,2,2,2,2,0] に対し予測 [0,0,1,1,2,2,2,2,0,0]（境界を一つ前へ）
    shift = np.array([0, 0, 1, 1, 2, 2, 2, 2, 0, 0])
    m = PM.all_metrics({"v1": shift}, gt, names)
    # 手計算: 混同 tp(0)=3（位置 0,1,9）、gt0=4（0,1,2,9）、pred0=4（0,1,8,9）→ J0 = 3/5、P0 = 3/4、R0 = 3/4
    # tp(1)=1（位置 3）、gt1=2（3,4）、pred1=2（2,3）→ J1 = 1/3、P1 = 1/2、R1 = 1/2
    # tp(2)=3（5,6,7）、gt2=4（5..8）、pred2=4（4..7）→ J2 = 3/5、P2 = 3/4、R2 = 3/4
    # accuracy 7/10。区間の並び [0,1,2,0] と [0,1,2,0] → edit 100
    # F1@50: 正解の区間 (0,3,0)(3,5,1)(5,9,2)(9,10,0)、予測 (0,2,0)(2,4,1)(4,8,2)(8,10,0)
    #   IoU: 2/3、1/3、3/5、1/2 → 閾値 0.5 で当たり 3（0.333 は外れ）→ P = R = 3/4 → F1 = 0.75。F1@25 は 4/4 → 1.0
    cases["shift_one"] = {"got": [m["macro_jaccard"], m["macro_precision"], m["macro_recall"], m["frame_accuracy"], m["edit"],
                                  m["f1_25"], m["f1_50"]],
                          "hand": [(0.6 + 1 / 3 + 0.6) / 3, (0.75 + 0.5 + 0.75) / 3, (0.75 + 0.5 + 0.75) / 3, 0.7, 100.0, 1.0, 0.75]}
    for k, r in cases.items():
        r["equal"] = bool(np.allclose(r["got"], r["hand"], atol=1e-12))
    # 実際の予測（12-08 の bengio の契約の run。九工程の val の確率）で既存の関数と比べる
    runs = sorted(Path("/home/ubuntu/slocal2/stage2pilot_store/remeasure_w1_arms_bengio/runs/phase1").glob("*/predictions/val_probs_best.npz"))[:6]
    seqs = {v: y for v, _, y in D.sequences(D.fold()["val"])}
    real = []
    for p in runs:
        with np.load(p) as d:
            pred = {v: d[v].argmax(1) for v in d.files}
        mine = PM.all_metrics(pred, seqs, D.phase9())
        ev = PhaseEvaluator(num_classes=9, class_names=D.phase9())
        for v in pred:
            ev.update(pred[v], seqs[v], video_id=v)
        ref = ev.compute()
        pairs = {"macro_jaccard": (mine["macro_jaccard"], ref["phase_jaccard"]),
                 "frame_accuracy": (mine["frame_accuracy"], ref["phase_accuracy"]),
                 "edit": (mine["edit"], ref["phase_edit_score"]), "f1_10": (mine["f1_10"], ref["phase_seg_f1_10"]),
                 "f1_25": (mine["f1_25"], ref["phase_seg_f1_25"]), "f1_50": (mine["f1_50"], ref["phase_seg_f1_50"])}
        pc = {n: (mine["per_class"][n]["jaccard"], ref["phase_per_class_jaccard"][n]) for n in D.phase9()}
        # 一フレーム書き換えた写し
        v0 = next(iter(pred))
        bad = {v: x.copy() for v, x in pred.items()}
        bad[v0][len(bad[v0]) // 2] = (bad[v0][len(bad[v0]) // 2] + 1) % 9
        mb = PM.all_metrics(bad, seqs, D.phase9())
        real.append({"run": str(p.parent.parent.name), "max_abs_diff": max(abs(a - b) for a, b in pairs.values()),
                     "per_class_jaccard_max_abs_diff": max(abs(a - b) for a, b in pc.values()), "pairs": pairs,
                     "one_frame_changed": {"macro_jaccard_changed": mb["macro_jaccard"] != mine["macro_jaccard"],
                                           "frame_accuracy_changed": mb["frame_accuracy"] != mine["frame_accuracy"]}})
    res = {"synthetic": cases, "synthetic_all_equal": all(r["equal"] for r in cases.values()), "real": real,
           "real_max_abs_diff": max(r["max_abs_diff"] for r in real), "real_per_class_max_abs_diff":
           max(r["per_class_jaccard_max_abs_diff"] for r in real),
           "one_frame_changes_value": all(r["one_frame_changed"]["macro_jaccard_changed"] and
                                          r["one_frame_changed"]["frame_accuracy_changed"] for r in real),
           "note": "macro precision・recall は既存の関数に無いので作り物と工程別の値（tp と件数）だけで確かめる"}
    D.write_json(D.ANALYSIS / "c_metrics_check.json", res)
    print(json.dumps({k: res[k] for k in ("synthetic_all_equal", "real_max_abs_diff", "real_per_class_max_abs_diff",
                                          "one_frame_changes_value")}, ensure_ascii=False))
    for k, r in cases.items():
        print(k, r["equal"], np.round(r["got"], 6).tolist(), np.round(r["hand"], 6).tolist())
    _ = C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["b", "c"])
    a = ap.parse_args()
    {"b": cmd_b, "c": cmd_c}[a.cmd](a)


if __name__ == "__main__":
    main()
