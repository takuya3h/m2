"""val と test の採点（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、SPEC 2.4 節、Task E）。

val（GPU を使わない。本体の .venv）:
    score.py --split val --plain                 塔単独の val の予測（pd_eval.py --cfg plain の保存）から
    score.py --split val --run <run>             選定の記録の epoch の val の予測（学習中に保存したもの）から

test（GPU。.venv-relation-detr を有効化して回す。MS-Deform-Attn の CUDA 拡張が読み込めなければ採点しない）:
    score.py --split test --plain
    score.py --split test --run <run>

test の採点の前提（満たさなければ採点しない。完了判定 i・j）:
1. 選定の記録（--selection）が HEAD に今の中身のまま在り、その commit が遠隔の分岐の祖先（push 済み）。--run はその記録に在ること
2. 構成と seed ごとに一度。出力（<dest>/scores/test/<名前>.json）か予測（<store>/test_preds/<名前>.json.gz）が在れば採点しない
3. 順序（--w-from で決める。本契約は shuffle、対の契約の P1 は empty）
   - baseline（塔単独と空の腕）は 1 だけ
   - w-from が shuffle: 入れ替えの腕は、塔単独と、計画の空の腕の全ての test の採点が在ること。予測の腕は w の記録（--w-record）が
     HEAD に在り push 済みであること
   - w-from が empty: 入れ替えと予測の腕は、w の記録が HEAD に在り push 済みであること
採点の記録には、使った選定の記録と w の記録の commit、採点の時刻（JST）、HEAD を書く（order_check.py が順序を確かめる）。

P1 の W2（契約の修正 4。名前に _w2_dlr を含む run）: 主の run は水準の選定（w2_level.json、w2.py level）で確定した腕の、採った水準の
run だけ（common.w2_primary_name）。w は空の腕から取る（--w-from empty でなければ採点しない）。選定の記録と w の記録は W2 のもの
（--selection と --w-record で渡す）。正解の腕の信号は --gt-dir の gt_test.npz（学習と同じ置き場。run_arm.sh の DIA_GT_DIR）。

予測は repo の外（<store>/test_preds）に置き、repo には集計だけを置く。
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

JST = dt.timezone(dt.timedelta(hours=9))


def now() -> str:
    return dt.datetime.now(JST).isoformat(timespec="seconds")


def arm_of(run: str) -> str:
    for a in dict.fromkeys(C.ARMS + C.W2_ARMS):
        if f"_{a}_seed" in run:
            return a
    raise ValueError(run)


def guard_test(name: str, a) -> dict:
    """test の採点の前提を確かめ、満たさなければ SystemExit。記録に書く値を返す。"""
    dest_scores = Path(a.dest) / "scores/test"
    if (dest_scores / f"{name}.json").exists() or (Path(a.store) / "test_preds" / f"{name}.json.gz").exists():
        raise SystemExit(f"[score] {name} の test は採点済み（構成と seed ごとに一度）")
    sel = C.committed_and_pushed(a.selection)
    if not (sel["in_head"] and sel["same_content"] and sel["pushed"]):
        raise SystemExit(f"[score] 選定の記録が commit・push されていない: {sel}")
    info = {"selection": sel}
    if name == "plain":
        return info
    selection = C.read_json(a.selection)
    if name not in selection["runs"]:
        raise SystemExit(f"[score] 選定の記録に {name} が無い")
    w2 = "_w2_dlr" in name
    if w2:
        if a.w_from != "empty":
            raise SystemExit("[score] W2 の w は空の腕から取る（--w-from empty）")
        primary = {C.w2_primary_name(x, s, Path(a.dest)) for x in C.W2_ARMS for s in C.SEEDS} - {None}
    else:
        primary = {C.primary_name(t, x, s, Path(a.dest)) for t in C.TYPES for x in C.ARMS for s in C.SEEDS}
    if name not in primary:
        # 契約の修正（2026-12-09）: 延長で置き換わった 4 epoch の run と、並べ方の相方（_dup）の test は採点しない
        raise SystemExit(f"[score] {name} は主の run ではない（延長の判定 extend_decision.json）。test は採点しない")
    arm = arm_of(name)
    if arm == "empty":
        return info
    if a.order_override:
        # 利用者の指示で 3 の順序だけを外す（1 と 2 は外さない）。記録に残し、order_check が j を落とす
        info["order_override"] = {"reason": a.order_override, "at": now()}
        return info
    if a.w_from == "shuffle" and arm == "shuffle":
        plan = C.read_json(a.plan)
        # 契約の修正 4: 計画には止めた run と W2 の run も在る。求めるのは W1 の主の空の腕（型ごと・seed ごと）だけ
        need = ["plain"] + sorted({C.primary_name(r["type"], "empty", r["seed"], Path(a.dest)) for r in plan["runs"]
                                   if r["arm"] == "empty" and r.get("trainable", "film") == "film" and r["type"] in C.TYPES})
        missing = [n for n in need if not (dest_scores / f"{n}.json").exists()]
        if missing:
            raise SystemExit(f"[score] 入れ替えの腕の前に塔単独と空の腕の test が要る。無い: {missing}")
        return info
    w = C.committed_and_pushed(a.w_record)
    if not (w["in_head"] and w["same_content"] and w["pushed"]):
        raise SystemExit(f"[score] w の記録が commit・push されていない: {w}")
    info["w_record"] = w
    return info


def score_val(name: str, a) -> dict:
    import metrics as MT
    if name == "plain":
        preds = Path(a.store) / "plain/plain_val_preds.json.gz"
        epoch = None
    else:
        rec = C.read_json(a.selection)["runs"][name]
        preds, epoch = Path(rec["val_preds"]), rec["epoch"]
        assert C.sha256(preds) == rec["val_preds_sha256"], preds
    results = MT.load_results(preds)
    res = MT.full("val", results)
    n_img = len({r["image_id"] for r in results})
    return {"split": "val", "name": name, "epoch": epoch, "preds": str(preds), "preds_sha256": C.sha256(preds),
            "n_images_with_preds": n_img, "covers_all_images": n_img == res["n_images"], "metrics": res}


def score_test(name: str, a, info: dict) -> dict:
    import torch
    sys.path.insert(0, str(C.BODY / "scripts"))
    os.environ.setdefault("EGO_BODY", str(C.BODY))
    os.environ.setdefault("EGO_ROOT", str(C.EGO_ROOT))
    os.environ.setdefault("EGO_ANN_DIR", str(C.ANN_DIR))
    import train_t1b as t1b  # noqa: I001  import 時に cwd を third_party/Relation-DETR へ移し、sys.path を通す

    import metrics as MT
    import models.bricks.ms_deform_attn as msda
    from datasets.coco import CocoDetection
    from torch.utils import data
    from util.collate_fn import collate_fn

    # 学習と val の評価は MS-Deform-Attn の CUDA 拡張で計算している。拡張が読み込めないと（仮想環境を有効化せず PATH に ninja が
    # 無いなど）PyTorch の代わりの実装に黙って切り替わり、予測が少し変わる（2026-12-10 に判明）。採点はしない
    if msda._C is None:
        raise SystemExit("[score] MS-Deform-Attn の CUDA 拡張が読み込まれていない（source .venv-relation-detr/bin/activate してから回す）")
    info["ms_deform_attn_ext"] = True
    device = torch.device("cuda")
    torch.manual_seed(0)
    ann = Path(t1b.ANN_DIR) / "instances_test.json"
    ds = CocoDetection(img_folder=t1b.EGO_ROOT, ann_file=str(ann), transforms=None, train=False)
    # build_det_loader(train=False) と同じ並べ方（batch 1、順番どおり、workers 4）
    loader = data.DataLoader(ds, 1, shuffle=False, num_workers=4, collate_fn=collate_fn, pin_memory=True)  # nosemgrep
    det_ckpt = a.det_ckpt
    if C.sha256(det_ckpt) != a.det_sha256:
        raise SystemExit(f"[score] 検出塔の重みの sha256 が違う: {det_ckpt}")
    rec = None
    if name == "plain":
        cfg = str(t1b.RELDETR / "configs/relation_detr/relation_detr_resnet50_egosurgery.py")
        model = t1b.build_model(device, 42, cfg, ckpt_override=det_ckpt)
        model.set_phase_context = lambda ctx: None
        zero_ctx, sig, dim = True, {}, a.dim
    else:
        rec = C.read_json(a.selection)["runs"][name]
        args = dict(line.split("=", 1) for line in (Path(a.store) / "runs" / name / "args.txt").read_text().splitlines()
                    if "=" in line and not line.startswith("type="))
        cfg = args["cfg"]
        model = t1b.build_model(device, 42, cfg, ckpt_override=det_ckpt)
        if C.sha256(rec["iface_ckpt"]) != rec["iface_ckpt_sha256"]:
            raise SystemExit(f"[score] 界面の重みの sha256 が選定の記録と違う: {rec['iface_ckpt']}")
        st = torch.load(rec["iface_ckpt"], map_location="cpu")
        assert st["epoch"] == rec["epoch"]
        missing, unexpected = model.load_state_dict(st["model"], strict=False)
        assert not unexpected, unexpected
        assert all(not k.startswith("phase") for k in missing), [k for k in missing if k.startswith("phase")]
        zero_ctx = rec["zero_ctx"]
        if arm_of(name) == "gt":
            sig_path = Path(a.gt_dir) / "gt_test.npz"
        else:
            sig_path = Path(a.sig_dir) / f"seed{rec['seed']}" / ("shuffle_test.npz" if arm_of(name) == "shuffle" else "pred_test.npz")
        sig = t1b.load_signal_npz(sig_path)
        dim = next(iter(sig.values())).shape[0]
        info["signal_test"] = {"path": str(sig_path), "sha256": C.sha256(sig_path)}
    t1b.register_classes(model, loader)
    imgid_to_ctx, miss = t1b.build_imgid_to_ctx(loader.dataset.coco, sig, dim)
    if sig and miss:
        raise SystemExit(f"[score] 信号の無い test のフレーム {miss}")
    m_ap, _, preds = t1b.eval_detection(model, loader, imgid_to_ctx, device, zero_ctx, collect_predictions=True, dim=dim)
    out_preds = Path(a.store) / "test_preds" / f"{name}.json.gz"
    out_preds.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out_preds, "wt") as f:
        json.dump(preds["results"], f)
    res = MT.full("test", preds["results"])
    return {"split": "test", "name": name, "epoch": rec["epoch"] if rec else None, "cfg": cfg, "zero_ctx": bool(zero_ctx),
            "dim": dim, "eval_detection_mAP": m_ap, "n_images_evaluated": len(preds["image_ids"]),
            "preds": str(out_preds), "preds_sha256": C.sha256(out_preds), "det_ckpt": str(det_ckpt), "metrics": res, **info}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=("val", "test"), required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--plain", action="store_true")
    g.add_argument("--run", default=None)
    ap.add_argument("--plan", default=str(C.DEST / "plan.json"))
    ap.add_argument("--selection", default=str(C.DEST / "selection.json"))
    ap.add_argument("--w-record", default=str(C.DEST / "w.json"))
    ap.add_argument("--w-from", choices=("shuffle", "empty"), default="shuffle")
    ap.add_argument("--store", default=str(C.STORE))
    ap.add_argument("--dest", default=str(C.DEST))
    ap.add_argument("--sig-dir", default=os.environ.get("DIA_SIG_DIR", str(C.STORE / "signals")))
    ap.add_argument("--gt-dir", default=os.environ.get("DIA_GT_DIR", str(C.STORE / "signals/gt")))
    ap.add_argument("--det-ckpt", default=os.environ.get("DIA_DET_CKPT", str(C.DET_CKPT)))
    ap.add_argument("--det-sha256", default=C.DET_SHA256)
    ap.add_argument("--dim", type=int, default=8)
    ap.add_argument("--order-override", default=None,
                    help="利用者の指示で test の順序（3）だけを外す理由。選定の記録と一度だけの規則（1・2）は外さない")
    a = ap.parse_args()
    name = "plain" if a.plain else a.run
    started = now()
    if a.split == "test":
        info = guard_test(name, a)
        out = score_test(name, a, info)
    else:
        out = score_val(name, a)
    out.update({"task_id": C.TASK_ID, "started_at": started, "scored_at": now(), "head": C.git("rev-parse", "HEAD")})
    path = Path(a.dest) / "scores" / a.split / f"{name}.json"
    if path.exists() and a.split == "test":
        raise SystemExit(f"[score] 既に在る: {path}")
    C.write_json(path, out)
    m = out["metrics"]
    print(f"[score] {a.split} {name} epoch={out['epoch']} AP={m['AP']:.6f} target={m['target_AP']} control={m['control_AP']} -> {path}")


if __name__ == "__main__":
    main()
