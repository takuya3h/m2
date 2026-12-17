"""W2 の test の採点の経路の確かめ（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、契約の修正 4）。GPU を使う。

score.py の score_test（test の採点で重みを読み込んで予測する経路）を、test の代わりに val で走らせ、学習中に保存した val の予測
（選定の記録の val_preds）と一致するかを見る。test の注釈と信号は読まない（作業用の場所に、名前だけ test にした val への
symlink を作って渡す）。W2 の重み（interface と decoder の最後の層とヘッド）と正解の腕の信号を読む経路が、学習と同じ予測を出すことの陽性対照。
対照: 選んだ epoch と違う epoch の重みを読ませた予測は一致しない。

    source .venv-relation-detr/bin/activate && CUDA_VISIBLE_DEVICES=<g> python .../w2_scorepath_check.py --work <作業用の場所> \\
        --run <selection_w2.json に在る run>... [--record-run <run>...]

--record-run は選定の記録に無い終わった run（select_epoch.run_record で記録を作る）。結果は <dest>/w2_scorepath_check.json。
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--run", nargs="*", default=[])
    ap.add_argument("--record-run", nargs="*", default=[])
    a = ap.parse_args()
    work = Path(a.work).resolve()
    sys.path.insert(0, str(TOOLS))
    import common as C

    ann = work / "ann"
    ann.mkdir(parents=True, exist_ok=True)
    for f in ("instances_train.json", "instances_val.json"):
        if not (ann / f).exists():
            (ann / f).symlink_to(C.ANN_DIR / f)
    if not (ann / "instances_test.json").exists():
        (ann / "instances_test.json").symlink_to(C.ANN_DIR / "instances_val.json")
    sig_real = C.STORE / "signals"
    for seed in C.SEEDS:
        d = work / "sig" / f"seed{seed}"
        d.mkdir(parents=True, exist_ok=True)
        for kind in ("pred", "shuffle"):
            if not (d / f"{kind}_test.npz").exists() and (sig_real / f"seed{seed}" / f"{kind}_val.npz").exists():
                (d / f"{kind}_test.npz").symlink_to(sig_real / f"seed{seed}" / f"{kind}_val.npz")
    (work / "gt").mkdir(exist_ok=True)
    if not (work / "gt/gt_test.npz").exists():
        (work / "gt/gt_test.npz").symlink_to(sig_real / "gt/gt_val.npz")
    os.environ["EGO_ANN_DIR"] = str(ann)

    sys.path.insert(0, str(C.BODY / "scripts"))
    import metrics as MT
    import score
    import select_epoch as SE
    from stage2pilot import det_metrics as M

    MT.full = lambda split, results: {"AP": None}  # 名前だけ test の val を test の正解で評価しない
    sel = C.read_json(C.DEST / "selection_w2.json")["runs"]
    recs = {r: sel[r] for r in a.run}
    recs.update({r: SE.run_record(r, C.STORE) for r in a.record_run})
    # score_test は <store>/runs/<run>/args.txt を読み、予測を <store>/test_preds に書く。本物の置き場の test_preds に書かない
    # （書くと本番の test が「採点済み」で止まる）ため、作業用の store の runs に本物の run への symlink を置く
    for r in recs:
        link = work / "store/runs" / r
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists():
            link.symlink_to(C.STORE / "runs" / r)
    selection = work / "selection.json"
    C.write_json(selection, {"runs": recs})
    out = {"task_id": C.TASK_ID, "what": "score.score_test を val で走らせ、学習中の val の予測と比べる（test は読まない）", "runs": {}}
    ns = argparse.Namespace(selection=str(selection), store=str(work / "store"), sig_dir=str(work / "sig"),
                            gt_dir=str(work / "gt"), det_ckpt=str(C.DET_CKPT), det_sha256=C.DET_SHA256, dim=8)
    for name, rec in recs.items():
        pred_file = work / "store/test_preds" / f"{name}.json.gz"
        pred_file.unlink(missing_ok=True)
        info = {}
        res = score.score_test(name, ns, info)
        got = M.load_results(res["preds"])
        diff = M.max_output_diff(got, M.load_results(rec["val_preds"]))
        row = {"epoch": rec["epoch"], "arm": score.arm_of(name), "signal": info.get("signal_test"), "vs_training_val_preds": diff,
               "match": diff.get("comparable", False) and diff["max_abs_score_diff"] == 0.0 and diff["max_abs_bbox_diff_px"] == 0.0
               and diff["label_mismatch"] == 0}
        other = rec["epoch"] - 1 if rec["epoch"] >= 0 else 0
        tg = "ctrl" if rec["zero_ctx"] else "inj"
        ctl_preds = Path(rec["val_preds"]).with_name(f"val_{tg}_ep{other}.json.gz")
        if ctl_preds.exists():
            d2 = M.max_output_diff(got, M.load_results(ctl_preds))
            row["control_other_epoch"] = {"epoch": other, "diff": d2,
                                          "match": d2.get("comparable", False) and d2["max_abs_score_diff"] == 0.0
                                          and d2["label_mismatch"] == 0}
        out["runs"][name] = row
        print(name, "match", row["match"], "control_other_epoch_match", row.get("control_other_epoch", {}).get("match"))
    out["pass"] = all(v["match"] for v in out["runs"].values()) and all(
        not v["control_other_epoch"]["match"] for v in out["runs"].values() if "control_other_epoch" in v)
    C.write_json(C.DEST / "w2_scorepath_check.json", out)
    print("pass", out["pass"])


if __name__ == "__main__":
    main()
