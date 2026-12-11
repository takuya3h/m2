"""W2 の run を test で採点する（T-2026-12-09-dia-t2p-offline-test-bengio、修正 4 の D）。p1_w2_test.py だけが呼ぶ。

検出器の仮想環境（.venv-relation-detr を有効化した後）で動かす。予測の経路は対の契約の score.score_test（p1_tools_w2/ に写したもの）を
そのまま使い、引数だけを本契約の置き場に向ける。順序の確かめは呼ぶ側（p1_w2_test.py）が済ませてから呼ぶ。

    python p1_w2_score1.py --name <run> --store <水準の置き場> --selection <選定の記録> --sig-dir D --gt-dir G --out <採点の JSON> --info '{}'
    python p1_w2_score1.py --check-val --name <run,...> ...   採点の経路の陽性対照（作業用の置き場で val を回し、学習中の val の予測と比べる）
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

TW = Path(__file__).resolve().parent.parent / "p1_tools_w2"
sys.path.insert(0, str(TW))
import common as C  # noqa: E402
import score as S  # noqa: E402


def check_val(a, ns):
    """score_test を val で走らせる（呼ぶ側が test の名前の場所に val の注釈と信号を置いた作業用の置き場を渡す）。"""
    import metrics as MT
    sys.path.insert(0, str(C.BODY / "scripts"))
    from stage2pilot import det_metrics as M

    MT.full = lambda split, results: {"AP": None}  # 名前だけ test の val を、test の正解で評価しない
    recs = C.read_json(a.selection)["runs"]
    out = {"task_id": "T-2026-12-09-dia-t2p-offline-test-bengio", "what": "score.score_test を val で走らせ、学習中の val の予測と比べる（test は読まない）",
           "tools": str(TW), "runs": {}}
    for name in a.name.split(","):
        rec = recs[name]
        (Path(a.store) / "test_preds" / f"{name}.json.gz").unlink(missing_ok=True)
        info = {}
        res = S.score_test(name, ns, info)
        got = M.load_results(res["preds"])
        diff = M.max_output_diff(got, M.load_results(rec["val_preds"]))
        row = {"epoch": rec["epoch"], "arm": S.arm_of(name), "level": rec["level"], "signal": info.get("signal_test"),
               "vs_training_val_preds": diff,
               "match": diff.get("comparable", False) and diff["max_abs_score_diff"] == 0.0 and diff["max_abs_bbox_diff_px"] == 0.0
               and diff["label_mismatch"] == 0}
        other = rec["epoch"] - 1 if rec["epoch"] >= 0 else 0
        tg = "ctrl" if rec["zero_ctx"] else "inj"
        ctl = Path(rec["val_preds"]).with_name(f"val_{tg}_ep{other}.json.gz")
        if ctl.exists():
            d2 = M.max_output_diff(got, M.load_results(ctl))
            row["control_other_epoch"] = {"epoch": other, "diff": d2, "match": d2.get("comparable", False) and d2["max_abs_score_diff"] == 0.0
                                          and d2["label_mismatch"] == 0}
        out["runs"][name] = row
        print(name, "match", row["match"], "control_other_epoch_match", row.get("control_other_epoch", {}).get("match"), flush=True)
    out["pass"] = all(v["match"] for v in out["runs"].values()) and all(
        not v["control_other_epoch"]["match"] for v in out["runs"].values() if "control_other_epoch" in v)
    C.write_json(Path(a.out), out)
    print("pass", out["pass"], flush=True)


def main():
    ap = argparse.ArgumentParser()
    for k in ("--name", "--store", "--selection", "--sig-dir", "--gt-dir", "--out", "--info"):
        ap.add_argument(k, required=True)
    ap.add_argument("--check-val", action="store_true")
    a = ap.parse_args()
    ns = argparse.Namespace(store=a.store, selection=a.selection, sig_dir=a.sig_dir, gt_dir=a.gt_dir,
                            det_ckpt=str(C.DET_CKPT), det_sha256=C.DET_SHA256, dim=8)
    if a.check_val:
        return check_val(a, ns)
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"[score1] 採点済み: {out}")
    started = dt.datetime.now(S.JST).isoformat(timespec="seconds")
    rec = S.score_test(a.name, ns, json.loads(a.info))
    rec.update({"task_id": "T-2026-12-09-dia-t2p-offline-test-bengio", "started_at": started,
                "scored_at": dt.datetime.now(S.JST).isoformat(timespec="seconds"), "head": C.git("rev-parse", "HEAD")})
    C.write_json(out, rec)
    print(f"[score1] {a.name} test AP {rec['metrics']['AP']:.6f}", flush=True)


if __name__ == "__main__":
    main()
