"""追加 B: 再判定 1 を、12-15 の契約の道具（sig_build.py・rc1g_train.py）で学習する入口。本体の .venv。道具は変えず、読み込んで使う。

置き場は環境変数で本契約の保存先へ向ける（GHP_STORE=…/gt_holder_det_rescore/rc1、信号は GHP_SIGNALS）。task_id は本契約のもの。
採点は、同じ COCOeval を面積の範囲 all・上位 100 だけで通す（overall mAP とクラス別の AP に使うのはこの範囲だけ。check で元の採点と同じ値になることを確かめる）。

    b_run.py data …          sig_build の rc1data（元の持つ手。12-07 の保存と照合する）
    b_run.py gt              data の持つ手を正解に替えた写し（signals_gt）。入れ替えは同じ並べ替え hs_perm
    b_run.py train …         rc1g_train（--epochs 100。学習率は一定なので、50 epoch の run は 100 epoch の run の前半と同じ）
    b_run.py check           採点の一致
"""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[5]
STORE = Path("/home/ubuntu/slocal2/stage2pilot_store/gt_holder_det_rescore")
os.environ["GHP_STORE"] = str(STORE / "rc1")
if "--gt" in sys.argv:
    sys.argv.remove("--gt")
    os.environ["GHP_SIGNALS"] = str(STORE / "rc1/signals_gt")
sys.path.insert(0, str(ROOT / "experiments/analysis/grasp_hand_pipeline_a/tools"))
import gp_common as GP  # noqa: E402
import numpy as np  # noqa: E402

GP.TASK_ID = "T-2026-12-25-gt-holder-det-rescore"
OUT = ROOT / "experiments/analysis/gt_holder_det_rescore/oracle/b"


def fast_coco(rows):
    import contextlib
    import io

    import rc1_eval as E
    from pycocotools.cocoeval import COCOeval as CocoEvaluatorAlias
    gt = E._G["gt"]
    with contextlib.redirect_stdout(io.StringIO()):
        ev = CocoEvaluatorAlias(gt, gt.loadRes(rows), "bbox")
        ev.params.imgIds = sorted(gt.getImgIds())
        ev.params.areaRng, ev.params.areaRngLbl, ev.params.maxDets = [ev.params.areaRng[0]], ["all"], [100]
        ev.evaluate()
        ev.accumulate()
    prec = ev.eval["precision"][:, :, :, 0, -1]
    per = {int(c): (float(prec[:, :, k][prec[:, :, k] > -1].mean()) if (prec[:, :, k] > -1).any() else None) for k, c in enumerate(ev.params.catIds)}
    return float(np.mean(prec[prec > -1])), per


def check():
    import rc1_eval as E
    old = E._coco
    d = dict(np.load(GP.SIG / "rc1/data_val.npz"))
    q = d["teacher"] * 0.7 + 0.1 * np.random.default_rng(0).random(d["teacher"].shape)
    jobs = [(None, 0.0), (q, 0.125), (q, 0.75)]
    res = {}
    for n, f in (("old", old), ("fast", fast_coco)):
        E._coco = f
        ev = E.Evaluator(data=d, procs=3)
        res[n] = [(r["mAP"], r["per_class_AP"]) for r in ev.evaluate_many(jobs)]
        ev.close()
    out = {"values": [r[0] for r in res["old"]], "identical": res["old"] == res["fast"]}
    GP.write_json(OUT / "eval_check.json", {"task_id": GP.TASK_ID, **out})
    print(json.dumps(out))


def gt():
    import o_common as O
    from o_common import G, M
    rep = {"task_id": GP.TASK_ID, "rule": "SPEC 2.2 節（box と、把持の正解の mask を囲む長方形の IoU が最大で 0.5 以上）。左 (1,0,0)・右 (0,1,0)・両手 (0,0,1)・なし (0,0,0)", "parts": {}}
    (STORE / "rc1/signals_gt/rc1").mkdir(parents=True, exist_ok=True)
    for part in ("train", "val"):
        d = dict(np.load(STORE / f"rc1/signals/rc1/data_{part}.npz"))
        ann, held = G.load_ann(part), G.load_held(part)
        sid = M.stems_of(ann)
        img = np.repeat([sid[str(f)] for f in d["frame_ids"]], O.K)
        lab, _, tie = G.match(img, d["tok_bbox"].reshape(-1, 4), G.pool_from_held(held, sid))
        h = np.zeros((len(lab), 3), np.float32)
        for k, s in enumerate((G.LEFT, G.RIGHT, G.BOTH)):
            h[lab == s, k] = 1
        old, hs = d["holder"].reshape(-1, 3), h[d["hs_perm"]]
        srt = lambda x: G.OLD.hashlib.sha256(x[np.lexsort(x.T)].tobytes()).hexdigest() if hasattr(G.OLD, "hashlib") else __import__("hashlib").sha256(x[np.lexsort(x.T)].tobytes()).hexdigest()  # noqa: E731
        st = np.where((old > 0).any(1), old.argmax(1), 3)
        gs = np.where((h > 0).any(1), h.argmax(1), 3)
        rep["parts"][part] = {"boxes": len(lab), "gt_label": {O.HN[k]: int((lab == k).sum()) for k in range(4)}, "ties_with_different_label": tie,
                              "boxes_value_differs_from_R-Ha": int((old != h).any(1).sum()), "boxes_state_differs_from_R-Ha": int((st != gs).sum()),
                              "multiset_hash": srt(h), "multiset_hash_shuffled": srt(hs), "multiset_equal": srt(h) == srt(hs), "boxes_changed_by_shuffle": int((h != hs).any(1).sum())}
        d["holder"], d["holder_s"] = h.reshape(d["holder"].shape), hs.reshape(d["holder"].shape)
        np.savez(STORE / f"rc1/signals_gt/rc1/data_{part}.npz", **d)
    GP.write_json(OUT / "gt_data.json", rep)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    cmd = sys.argv.pop(1)
    if cmd == "data":
        import sig_build
        sys.argv.insert(1, "rc1data")
        sig_build.main()
    elif cmd == "train":
        import rc1_eval
        import rc1g_train
        rc1_eval._coco = fast_coco
        rc1g_train.main()
    else:
        {"check": check, "gt": gt}[cmd]()
