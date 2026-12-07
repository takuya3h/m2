"""再判定 1 の入力の組み立て（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §3.1、Task B）。本体の .venv。

対象の枠: フレームごとに、検出塔の後処理後の出力の重複しない query の上位 10 個（D0-INST-UQ の先頭 10 行。D3 の型のトークンと同じ規則）。
    学習の枠 = train の動画に交差適合の検出塔が出した枠（signals/cf/D0-INST-UQ_train）、評価の枠 = val の動画に確定の検出塔が出した枠。
E: 枠の埋め込み 256、15 クラスの点数、枠の位置と大きさ（中心と幅高を画像の大きさで割った 4）= トークンの 275 次元そのまま。
H: 持つ手（T-2026-11-20-grasp-hand-graph-pilot がグラフの辺を作った規則 ghg_graph.holder: G3 のクラス c（左・右・両手）のインスタンスの
   マスクの外接矩形と枠の IoU × G3 の得点の最大、3 次元。全部 0 が「なし」）と、手の枠（H4 の自分の左手・右手のそれぞれ得点の最も高い
   インスタンス。ghg_graph.pred_hands）の［有無 1｜外接矩形 xyxy 4（画像の大きさで割る）］を左・右の順。計 13 次元。
   train は動画を学んでいない半分の G3・H4（交差適合）、val は確定の G3・H4。
Hs: H を、同じ part の全ての枠にわたる一つの固定の並べ替え（seed 42）で別の枠と入れ替えたもの。
教師: 正解の枠と IoU 0.5 以上で重なれば IoU が最大の正解のクラスを 1、ほかを 0。どの正解とも重ならなければ全クラス 0。

val の評価のために、上位 300 件の検出結果（pred_val_top300.json）の各件が上位 10 個のどの枠（query）から出たかを対応づける。
後処理の順（得点の降順、同点は元の順）にたどり、枠（bbox の値）が初めて出た順に 10 個を取ると D0-INST-UQ の順と同じになる
（D0-INST-UQ の作り方と同じ規則）。対応は、枠の位置がトークンの枠と一致し、各件の得点がトークンのそのクラスの点数と一致することで確かめる。

    .venv/bin/python …/rc1_data.py --out-dir <O/rc1> --report <json>
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import rc_common as R
from grasppilot import ghg_graph as G  # noqa: E402
from rc_common import C

S = Path("/home/ubuntu/slocal2/stage2pilot_store")
F18 = S / "T-2026-10-18-stage2-pilot-folda/signals"
GHG = S / "grasp_hand_graph"
K = 10
NT = 15
IOU_T = 0.5


def cxcywh_to_xyxy(b):
    return np.stack([b[..., 0] - b[..., 2] / 2, b[..., 1] - b[..., 3] / 2, b[..., 0] + b[..., 2] / 2,
                     b[..., 1] + b[..., 3] / 2], -1)


def cxcywh_norm(xyxy, w, h):
    """extract_det_signals.cxcywh_norm と同じ式（float32）。"""
    x0, y0, x1, y1 = xyxy[..., 0], xyxy[..., 1], xyxy[..., 2], xyxy[..., 3]
    return np.stack([(x0 + x1) / 2 / w, (y0 + y1) / 2 / h, (x1 - x0) / w, (y1 - y0) / h], -1)


def raw_sources(part):
    if part == "val":
        return {"G3": {"all": G.Raw(GHG / "signals/raw/G3_all_val")}, "H4": {"all": G.Raw(GHG / "signals/raw/H4_all_val")}}
    return {t: {h: G.Raw(GHG / f"signals/raw/{t}_{h}_train") for h in ("H1", "H2")} for t in ("G3", "H4")}


def hand_vec(hands):
    v = np.zeros(10, np.float32)
    for side, off in ((0, 0), (1, 5)):
        if side in hands:
            v[off] = 1.0
            v[off + 1:off + 5] = hands[side][1]
    return v


def build(part, ann, rng):
    src = F18 / ("final/D0-INST-UQ_val.npz" if part == "val" else "cf/D0-INST-UQ_train.npz")
    with np.load(src) as d:
        frames = [str(f) for f in d["frame_ids"]]
        tok = d["x"][:, :K].astype(np.float32)
    C.assert_no_test(frames, f"rc1_data {part}")
    imgs = {Path(im["file_name"]).stem: im for im in ann["images"]}
    gts = {}
    for a in ann["annotations"]:
        gts.setdefault(a["image_id"], []).append(a)
    raws = raw_sources(part)
    teacher = np.zeros((len(frames), K, NT), np.float32)
    max_iou = np.zeros((len(frames), K), np.float32)
    gt_cls = np.full((len(frames), K), -1, np.int16)
    H = np.zeros((len(frames), K, 13), np.float32)
    box_norm = cxcywh_to_xyxy(tok[..., NT:NT + 4])
    src_used = {"G3": {}, "H4": {}}
    for i, f in enumerate(frames):
        im = imgs[f]
        w, h = im["width"], im["height"]
        bx = box_norm[i]
        g = gts.get(im["id"], [])
        if g:
            gb = np.array([[a["bbox"][0] / w, a["bbox"][1] / h, (a["bbox"][0] + a["bbox"][2]) / w,
                            (a["bbox"][1] + a["bbox"][3]) / h] for a in g], np.float32)
            iou = G.iou(bx, gb)
            j = iou.argmax(1)
            m = iou.max(1)
            max_iou[i] = m
            for k in range(K):
                if m[k] >= IOU_T:
                    c = g[int(j[k])]["category_id"]
                    teacher[i, k, c] = 1.0
                    gt_cls[i, k] = c
        key = "all" if part == "val" else G.cf_half(C.video_of(f))
        src_used["G3"][key] = src_used["G3"].get(key, 0) + 1
        g3 = raws["G3"][key].get(f)
        h4 = raws["H4"][key].get(f)
        if g3 is None or h4 is None:
            raise SystemExit(f"G3・H4 の出力が無い: {f} {key}")
        lab, sc, ib, _ = g3
        hold = G.holder(bx, lab, sc, ib)
        hv = hand_vec(G.pred_hands(h4))
        H[i, :, :3] = hold
        H[i, :, 3:] = hv[None]
    flat = H.reshape(-1, 13)
    perm = rng.permutation(len(flat))
    Hs = flat[perm].reshape(H.shape)
    return {"frames": frames, "tok": tok, "teacher": teacher, "max_iou": max_iou, "gt_cls": gt_cls, "H": H, "Hs": Hs,
            "perm": perm, "src": src, "src_used": src_used}


def val_dets(frames, tok, ann):
    """上位 300 件の各件の枠の番号（0..9、上位 10 個の外は −1）と、トークンとの照合。"""
    imgs = {Path(im["file_name"]).stem: im for im in ann["images"]}
    by_img = {}
    for d in json.loads((F18 / "final/pred_val_top300.json").read_text()):
        by_img.setdefault(d["image_id"], []).append(d)
    out = {"img": [], "score": [], "cat": [], "bbox": [], "slot": []}
    tok_bbox = np.zeros((len(frames), K, 4), np.float64)
    worst_box, worst_score, unmatched_tokens, n300 = 0.0, 0.0, 0, set()
    for i, f in enumerate(frames):
        im = imgs[f]
        w, h = im["width"], im["height"]
        dets = sorted(by_img[im["id"]], key=lambda d: -d["score"])          # 安定な並べ替え（同点は元の順）
        n300.add(len(dets))
        slots, order = {}, []
        for d in dets:
            key = tuple(d["bbox"])
            if key not in slots and len(order) < K:
                slots[key] = len(order)
                order.append(key)
        for d in dets:
            s = slots.get(tuple(d["bbox"]), -1)
            out["img"].append(im["id"])
            out["score"].append(d["score"])
            out["cat"].append(d["category_id"])
            out["bbox"].append(d["bbox"])
            out["slot"].append(s)
            if s >= 0:
                worst_score = max(worst_score, abs(d["score"] - float(tok[i, s, d["category_id"]])))
        if len(order) < K:
            unmatched_tokens += K - len(order)
        for s, key in enumerate(order):
            tok_bbox[i, s] = key
            x0, y0, bw, bh = key
            xyxy = np.array([x0, y0, x0 + bw, y0 + bh], np.float32)
            worst_box = max(worst_box, float(np.abs(cxcywh_norm(xyxy, np.float32(w), np.float32(h)) - tok[i, s, NT:NT + 4]).max()))
    arr = {k: np.asarray(v) for k, v in out.items()}
    check = {"dets": int(len(arr["score"])), "dets_per_image": sorted(n300), "tokens_without_dets": unmatched_tokens,
             "max_abs_box_diff_token_vs_det": worst_box, "max_abs_score_diff_token_vs_det": worst_score,
             "dets_in_top10_slots": int((arr["slot"] >= 0).sum())}
    return arr, tok_bbox, check


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=str(R.O / "rc1"))
    ap.add_argument("--report", required=True)
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rep = {"task_id": R.TASK_ID, "k": K, "iou_teacher": IOU_T, "parts": {}}
    for part in ("train", "val"):
        ann = json.loads((C.DET_ANN_A / f"instances_{part}.json").read_text())
        d = build(part, ann, np.random.default_rng(42))
        extra = {}
        if part == "val":
            dets, tok_bbox, check = val_dets(d["frames"], d["tok"], ann)
            extra = {f"det_{k}": v for k, v in dets.items()}
            extra["tok_bbox"] = tok_bbox
            rep["val_dets_check"] = check
        path = out / f"data_{part}.npz"
        np.savez(path, frame_ids=np.asarray(d["frames"]), tok=d["tok"], teacher=d["teacher"], max_iou=d["max_iou"],
                 gt_cls=d["gt_cls"], H=d["H"], Hs=d["Hs"], hs_perm=d["perm"], **extra)
        pos = d["teacher"].sum(-1) > 0
        same = np.all(d["H"].reshape(-1, 13) == d["Hs"].reshape(-1, 13), 1)
        rep["parts"][part] = {"path": str(path), "sha256": C.sha256(path), "source": str(d["src"]),
                              "source_sha256": C.sha256(d["src"]), "frames": len(d["frames"]),
                              "videos": sorted({C.video_of(f) for f in d["frames"]}), "boxes": int(pos.size),
                              "boxes_with_teacher": int(pos.sum()), "teacher_class_counts": d["teacher"].sum((0, 1)).astype(int).tolist(),
                              "holder_nonzero_boxes": int((d["H"][..., :3].sum(-1) > 0).sum()),
                              "left_hand_frames": int((d["H"][:, 0, 3] > 0).sum()), "right_hand_frames": int((d["H"][:, 0, 8] > 0).sum()),
                              "Hs_frac_rows_changed": float(1 - same.mean()), "Hs_perm_fixed_points": int((d["perm"] == np.arange(len(d["perm"]))).sum()),
                              "G3_H4_source_frames": d["src_used"]}
        print(part, json.dumps(rep["parts"][part], ensure_ascii=False)[:600], flush=True)
    print("val_dets_check", rep.get("val_dets_check"))
    R.write_json(a.report, rep)


if __name__ == "__main__":
    main()
