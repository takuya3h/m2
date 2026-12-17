"""再判定 1 の入力と、工程塔へ渡す信号を作る（非公式 T-2026-12-15-grasp-hand-pipeline-a-bengio、SPEC §3・§4・§5.3、Task B・C）。本体の .venv。

    rc1data   再判定 1 の入力の組み立て（SIG/rc1/data_{train,val}.npz）。12-07 の rc1_data と同じ規則で、H を持つ手の 3 値だけにした:
              対象の枠 = 検出塔の後処理後の出力の重複しない query の上位 10 個（D0-INST-UQ の先頭 10 行。train は交差適合の検出塔、val は確定）
              tok（枠の埋め込み 256・15 クラスの点数・位置と大きさ 4 = 275）、教師（IoU 0.5 以上で IoU 最大の正解のクラス）、
              holder（ghg_graph.holder: G3 のクラス c のインスタンスの mask の外接矩形と枠の IoU × G3 の得点の最大。train は交差適合の G3）、
              holder_s（同じ part の全ての枠にわたる固定の並べ替え default_rng(42).permutation。12-07 の Hs と同じ）、
              上位 300 件の各件の枠の番号（det_slot、上位 10 の外は −1。12-07 の val_dets と同じ対応づけを train にも行う）、
              手（H4 の自分の左手・右手。ghg_graph.pred_hands）
              --check-rc12 で 12-07 の rc1/data_{train,val}.npz と照合する（tok・teacher・gt_cls・max_iou・holder = H[..., :3]・並べ替え）
    signals   最終の点数（--scores orig は元の点数、rescored は 3.4 の点数）から、フレームの信号を作る（SIG/<scores>/…）:
              D0r（15）・HS（45）・HELD（15）・SPLIT（30）と、持つ手だけ入れ替えた hs_*、D3-L2 のトークン（d3）と 4.3 のトークン（s2）、
              グラフの材料（graph/{D,DGH-U,DGH}）。集め方は D0 と同じ（クラスごとに、後処理後の上位 300 件のうち対象の枠の件の得点の最大）
    shuffle   フレームの入れ替え（12-07 と同じ対応表 mapping_{train,val}.json、seed 42）で、入れ替えの信号を作る
    rescore   3.4 の点数（選んだ腕の seed 42 の run の val の点数と、交差適合の 2 本の train の点数、a はその run が val で選んだ値）

D0 の集め方（実装 scripts/stage2pilot/extract_det_signals.py の D0）: 後処理後の上位 300 件（(query, クラス) の対を得点の降順）から、
クラスごとの最大の得点。300 件は上位 10 個より多い枠（query）から出るので（SPEC §4.1）、D0 と同じ 300 件を使い、上位 10 の外の枠の持つ手は「なし」。
最終の点数を変えたときの 300 件は rc1_eval.rows と同じ（上位 10 の枠の 15 クラスを混ぜた点数に替え、ほかの件は元のまま、一枚ごとに得点の降順で
上位 300 を取り直す）。
持つ手の状態（SPEC §3.2）: 3 値がすべて 0 なら「なし」（3）、そうでなければ最大のクラス（0 左手・1 右手・2 両手）。
HS = ［左手用（状態が左手か両手の枠）｜右手用（右手か両手）｜その他用（なし）］、HELD = なしでない枠、SPLIT = ［なしでない｜なし］、D0r = すべて。
対象の枠が無い部分は 0。
グラフ（12-07 の「手と把持」と同じ作り、ghg_graph.cmd_assemble）: 術具の節は上位 300 件の得点の上位 30 件
［有無｜クラスの one-hot 15・得点・枠 xyxy 4・持ち手 3｜辺 3］。持ち手は ghg_graph.holder を件の枠に当てる。
手の節（--hands sideonly、SPEC §5.3 G）は［有無｜側の one-hot 2｜0（得点・位置・大きさを入れない）］。--hands full は 12-07 と同じ（照合用）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import gp_common as G
import numpy as np
from gp_common import C
from grasppilot import ghg_graph as GG

K, NT, IOU_T = G.K, G.NT, 0.5
TOPN, ROWS = 300, 30
NONE = 3
DET_JSON = {"val": [f"{G.F18}/final/pred_val_top300.json"],
            "train": [f"{G.F18}/cf_det_from_H1/pred_train_top300.json", f"{G.F18}/cf_det_from_H2/pred_train_top300.json"]}
TOK = {"val": f"{G.F18}/final/D0-INST-UQ_val.npz", "train": f"{G.F18}/cf/D0-INST-UQ_train.npz"}


def cxcywh_to_xyxy(b):
    return np.stack([b[..., 0] - b[..., 2] / 2, b[..., 1] - b[..., 3] / 2, b[..., 0] + b[..., 2] / 2, b[..., 1] + b[..., 3] / 2], -1)


def cxcywh_norm(xyxy, w, h):
    x0, y0, x1, y1 = xyxy[..., 0], xyxy[..., 1], xyxy[..., 2], xyxy[..., 3]
    return np.stack([(x0 + x1) / 2 / w, (y0 + y1) / 2 / h, (x1 - x0) / w, (y1 - y0) / h], -1)


def raw(tower, key):
    p = G.mat(f"{G.GHG_RAW}/{tower}_{key}.npz")
    return GG.Raw(str(p)[:-4])


def raw_sources(part):
    if part == "val":
        return {t: {"all": raw(t, "all_val")} for t in ("G3", "H4")}
    return {t: {h: raw(t, f"{h}_train") for h in ("H1", "H2")} for t in ("G3", "H4")}


def state_of(h):
    """持つ手の状態（…, 3）→（…）。3 値がすべて 0 なら 3（なし）、そうでなければ最大のクラス。"""
    return np.where((h > 0).any(-1), h.argmax(-1), NONE)


# ------------------------------------------------------------------ rc1data
def build_rc1(part):
    ann = json.loads((C.DET_ANN_A / f"instances_{part}.json").read_text())
    with np.load(G.mat(TOK[part])) as d:
        frames = [str(f) for f in d["frame_ids"]]
        tok = d["x"][:, :K].astype(np.float32)
    C.assert_no_test(frames, f"rc1data {part}")
    imgs = {Path(im["file_name"]).stem: im for im in ann["images"]}
    gts = {}
    for a in ann["annotations"]:
        gts.setdefault(a["image_id"], []).append(a)
    raws = raw_sources(part)
    n = len(frames)
    teacher = np.zeros((n, K, NT), np.float32)
    max_iou = np.zeros((n, K), np.float32)
    gt_cls = np.full((n, K), -1, np.int16)
    holder = np.zeros((n, K, 3), np.float32)
    hands = np.zeros((n, 2, 7), np.float32)          # 側ごとに［有無｜得点｜外接矩形 4｜面積］（12-07 の手の節の材料。照合用に全部持つ）
    box_norm = cxcywh_to_xyxy(tok[..., NT:NT + 4])
    src_key = []
    for i, f in enumerate(frames):
        im = imgs[f]
        w, h = im["width"], im["height"]
        bx = box_norm[i]
        g = gts.get(im["id"], [])
        if g:
            gb = np.array([[a["bbox"][0] / w, a["bbox"][1] / h, (a["bbox"][0] + a["bbox"][2]) / w,
                            (a["bbox"][1] + a["bbox"][3]) / h] for a in g], np.float32)
            iou = GG.iou(bx, gb)
            j = iou.argmax(1)
            m = iou.max(1)
            max_iou[i] = m
            for k in range(K):
                if m[k] >= IOU_T:
                    c = g[int(j[k])]["category_id"]
                    teacher[i, k, c] = 1.0
                    gt_cls[i, k] = c
        key = "all" if part == "val" else G.cf_half(C.video_of(f))
        src_key.append(key)
        g3 = raws["G3"][key].get(f)
        h4 = raws["H4"][key].get(f)
        if g3 is None or h4 is None:
            raise SystemExit(f"G3・H4 の出力が無い: {f} {key}")
        lab, sc, ib, _ = g3
        holder[i] = GG.holder(bx, lab, sc, ib)
        for side, (s, b, ar) in GG.pred_hands(h4).items():
            hands[i, side] = [1.0, s, *b, ar]
    perm = np.random.default_rng(42).permutation(n * K)
    holder_s = holder.reshape(-1, 3)[perm].reshape(holder.shape)
    dets, tok_bbox, wh, check = det_table(part, frames, tok, ann)
    return {"frames": frames, "tok": tok, "teacher": teacher, "max_iou": max_iou, "gt_cls": gt_cls, "holder": holder,
            "holder_s": holder_s, "hs_perm": perm, "hands": hands, "tok_bbox": tok_bbox, "wh": wh, "src_key": np.asarray(src_key),
            **{f"det_{k}": v for k, v in dets.items()}}, check


def det_table(part, frames, tok, ann):
    """上位 300 件の各件の枠の番号（0..9、上位 10 の外は −1）と、トークンとの照合（12-07 の rc1_data.val_dets と同じ規則）。"""
    imgs = {Path(im["file_name"]).stem: im for im in ann["images"]}
    by_img = {}
    for rel in DET_JSON[part]:
        for d in json.loads(G.mat(rel).read_text()):
            by_img.setdefault(d["image_id"], []).append(d)
    out = {"img": [], "score": [], "cat": [], "bbox": [], "slot": [], "frame": []}
    tok_bbox = np.zeros((len(frames), K, 4), np.float64)
    wh = np.zeros((len(frames), 2), np.float32)
    worst_box, worst_score, unmatched, n300 = 0.0, 0.0, 0, set()
    for i, f in enumerate(frames):
        im = imgs[f]
        w, h = im["width"], im["height"]
        wh[i] = (w, h)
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
            out["frame"].append(i)
            out["score"].append(d["score"])
            out["cat"].append(d["category_id"])
            out["bbox"].append(d["bbox"])
            out["slot"].append(s)
            if s >= 0:
                worst_score = max(worst_score, abs(d["score"] - float(tok[i, s, d["category_id"]])))
        unmatched += K - len(order)
        for s, key in enumerate(order):
            tok_bbox[i, s] = key
            x0, y0, bw, bh = key
            xyxy = np.array([x0, y0, x0 + bw, y0 + bh], np.float32)
            worst_box = max(worst_box, float(np.abs(cxcywh_norm(xyxy, np.float32(w), np.float32(h)) - tok[i, s, NT:NT + 4]).max()))
    arr = {k: np.asarray(v) for k, v in out.items()}
    check = {"dets": int(len(arr["score"])), "dets_per_image": sorted(n300), "tokens_without_dets": unmatched,
             "max_abs_box_diff_token_vs_det": worst_box, "max_abs_score_diff_token_vs_det": worst_score,
             "dets_in_top10_slots": int((arr["slot"] >= 0).sum())}
    return arr, tok_bbox, wh, check


def cmd_rc1data(a):
    out = G.SIG / "rc1"
    out.mkdir(parents=True, exist_ok=True)
    rep = {"task_id": G.TASK_ID, "k": K, "iou_teacher": IOU_T, "parts": {}}
    for part in ("train", "val"):
        d, check = build_rc1(part)
        path = out / f"data_{part}.npz"
        np.savez(path, frame_ids=np.asarray(d.pop("frames")), **d)
        z = np.load(path)
        pos = z["teacher"].sum(-1) > 0
        st = state_of(z["holder"])
        rec = {"path": str(path), "sha256": C.sha256(path), "source": str(G.mat(TOK[part])), "frames": int(len(z["frame_ids"])),
               "videos": sorted({C.video_of(f) for f in z["frame_ids"]}), "boxes": int(pos.size), "boxes_with_teacher": int(pos.sum()),
               "teacher_class_counts": z["teacher"].sum((0, 1)).astype(int).tolist(),
               "holder_state_counts": {s: int((st == i).sum()) for i, s in enumerate(("left", "right", "both", "none"))},
               "holder_s_frac_rows_changed": float(1 - np.all(z["holder"].reshape(-1, 3) == z["holder_s"].reshape(-1, 3), 1).mean()),
               "perm_fixed_points": int((z["hs_perm"] == np.arange(len(z["hs_perm"]))).sum()),
               "G3_H4_source": {k: int((z["src_key"] == k).sum()) for k in sorted(set(z["src_key"].tolist()))}, "det_check": check}
        if a.check_rc12:
            rec["rc12"] = compare_rc12(part, z)
        rep["parts"][part] = rec
        print(part, json.dumps(rec, ensure_ascii=False)[:1500], flush=True)
    G.write_json(a.report, rep)


def compare_rc12(part, z):
    """12-07 の rc1/data_{part}.npz（andrew から写したもの）と照合する。H の先頭 3 列が持つ手、Hs は H の並べ替え。"""
    with np.load(G.mat(f"reclass1_offline_ptower_folda/rc1/data_{part}.npz")) as r:
        r = {k: r[k] for k in r.files}
    eq = {"frame_ids": bool(np.array_equal(r["frame_ids"], z["frame_ids"])), "tok": bool(np.array_equal(r["tok"], z["tok"])),
          "teacher": bool(np.array_equal(r["teacher"], z["teacher"])), "gt_cls": bool(np.array_equal(r["gt_cls"], z["gt_cls"])),
          "max_iou": bool(np.array_equal(r["max_iou"], z["max_iou"])), "holder": bool(np.array_equal(r["H"][..., :3], z["holder"])),
          "perm": bool(np.array_equal(r["hs_perm"], z["hs_perm"])),
          "holder_s": bool(np.array_equal(r["Hs"][..., :3], z["holder_s"]))}
    if part == "val":
        for k in ("det_img", "det_score", "det_cat", "det_bbox", "det_slot", "tok_bbox"):
            eq[k] = bool(np.array_equal(r[k], z[k]))
    return eq


# ------------------------------------------------------------------ signals
def load_rc1(part):
    with np.load(G.SIG / f"rc1/data_{part}.npz") as d:
        return {k: d[k] for k in d.files}


def frame_rows(d, final):
    """最終の点数 final（F, 10, 15）から、一枚ごとの後処理後の上位 300 件（rc1_eval.rows と同じ）。
    戻り値: フレームごとの (枠の番号 slot、クラス、得点、bbox xywh 画素) の配列の list。"""
    n = len(d["frame_ids"])
    df, ds = d["det_frame"], d["det_slot"]
    order = np.argsort(df, kind="stable")
    b0 = np.searchsorted(df[order], np.arange(n))
    b1 = np.searchsorted(df[order], np.arange(n), side="right")
    out = []
    for i in range(n):
        rows = order[b0[i]:b1[i]]
        kr = rows[ds[rows] < 0]
        s = np.concatenate([final[i].reshape(-1).astype(np.float64), d["det_score"][kr].astype(np.float64)])
        c = np.concatenate([np.tile(np.arange(NT), K), d["det_cat"][kr]])
        sl = np.concatenate([np.repeat(np.arange(K), NT), np.full(len(kr), -1)])
        b = np.concatenate([np.repeat(d["tok_bbox"][i], NT, axis=0), d["det_bbox"][kr]])
        top = np.argsort(-s, kind="stable")[:TOPN]
        out.append((sl[top], c[top], s[top], b[top]))
    return out


def classmax(cls, score, sel):
    v = np.zeros(NT, np.float32)
    if sel.any():
        np.maximum.at(v, cls[sel], score[sel].astype(np.float32))
    return v


def vectors(rows, holder):
    """D0r・HS・HELD・SPLIT（フレームごと）。holder（F, 10, 3）の状態で枠を分ける。上位 10 の外の枠は「なし」。"""
    n = len(rows)
    out = {k: np.zeros((n, d), np.float32) for k, d in (("D0r", NT), ("HS", 3 * NT), ("HELD", NT), ("SPLIT", 2 * NT))}
    st_all = state_of(holder)
    for i, (sl, c, s, _) in enumerate(rows):
        st = np.where(sl >= 0, st_all[i][np.clip(sl, 0, K - 1)], NONE)
        held, none = st != NONE, st == NONE
        out["D0r"][i] = classmax(c, s, np.ones(len(c), bool))
        out["HS"][i, :NT] = classmax(c, s, (st == 0) | (st == 2))
        out["HS"][i, NT:2 * NT] = classmax(c, s, (st == 1) | (st == 2))
        out["HS"][i, 2 * NT:] = classmax(c, s, none)
        out["HELD"][i] = classmax(c, s, held)
        out["SPLIT"][i, :NT] = out["HELD"][i]
        out["SPLIT"][i, NT:] = classmax(c, s, none)
    return out


def graph(d, rows, hands_mode, g3):
    """グラフの材料 {D, DGH-U, DGH}（F, 32, 27）。術具の節は上位 300 件の得点の上位 30 件、持ち手は件の枠に ghg_graph.holder。"""
    n = len(rows)
    X = {arm: np.zeros((n, ROWS + 2, 27), np.float32) for arm in ("D", "DGH-U", "DGH")}
    for i, (_, c, s, b) in enumerate(rows):
        w, h = d["wh"][i]
        c, s, b = c[:ROWS], s[:ROWS].astype(np.float32), b[:ROWS]
        bx = np.stack([b[:, 0] / w, b[:, 1] / h, (b[:, 0] + b[:, 2]) / w, (b[:, 1] + b[:, 3]) / h], -1).astype(np.float32)
        lab, sc, ib, _ = g3[i]
        hold = GG.holder(bx, lab, sc, ib)
        z = np.zeros_like(hold)
        u = np.repeat(hold.max(1, keepdims=True), 3, 1)
        GG.tool_rows(X["D"], i, c, s, bx, z, z)
        GG.tool_rows(X["DGH"], i, c, s, bx, hold, hold)
        GG.tool_rows(X["DGH-U"], i, c, s, bx, u, u)
        hd = {}
        for side in (0, 1):
            pres, sco, x0, y0, x1, y1, ar = d["hands"][i, side]
            if pres > 0.5:
                hd[side] = (float(sco), np.array([x0, y0, x1, y1], np.float32), float(ar)) if hands_mode == "full" \
                    else (0.0, np.zeros(4, np.float32), 0.0)
        for arm in ("DGH-U", "DGH"):
            GG.hand_rows(X[arm], i, hd)
    return X


def g3_rows(part, frames, src_key):
    raws = raw_sources(part)
    return [raws["G3"][k].get(f) for f, k in zip(frames, src_key)]


def tokens(d, final, holder=None):
    """D3-L2 のトークン（F, 10, 275）の 15 クラスの点数を final に替え、holder があれば末尾に 3 値を足す（4.3、F, 10, 278）。"""
    x = d["tok"].astype(np.float32).copy()
    x[..., :NT] = final.astype(np.float32)
    if holder is not None:
        x = np.concatenate([x, holder.astype(np.float32)], -1)
    return x


def cmd_signals(a):
    rep = {"task_id": G.TASK_ID, "scores": a.scores, "hands": a.hands, "parts": {}}
    out = G.SIG / a.scores
    for part in ("train", "val"):
        d = load_rc1(part)
        frames = [str(f) for f in d["frame_ids"]]
        if a.scores == "orig":
            final = d["tok"][..., :NT].astype(np.float64)
            src = {"scores": "元の点数（トークンの 15 クラスの点数）"}
        else:
            with np.load(G.SIG / f"rescore/q_{part}.npz") as z:
                assert [str(f) for f in z["frame_ids"]] == frames
                final = z["final"].astype(np.float64)
                src = {"scores": str(G.SIG / f"rescore/q_{part}.npz"), "sha256": C.sha256(G.SIG / f"rescore/q_{part}.npz")}
        rows = frame_rows(d, final)
        files = {}
        for tag, hold in (("", d["holder"]), ("hs_", d["holder_s"])):
            for k, x in vectors(rows, hold).items():
                if tag and k == "D0r":
                    continue
                files[f"{tag}{k}"] = C.save_signal(out / f"{tag}{k}_{part}.npz", frames, x)
        files["d3"] = C.save_signal(out / f"d3_{part}.npz", frames, tokens(d, final))
        files["s2"] = C.save_signal(out / f"s2_{part}.npz", frames, tokens(d, final, d["holder"]))
        files["hs_s2"] = C.save_signal(out / f"hs_s2_{part}.npz", frames, tokens(d, final, d["holder_s"]))
        X = graph(d, rows, a.hands, g3_rows(part, frames, d["src_key"]))
        for arm, x in X.items():
            files[f"graph/{arm}"] = C.save_signal(out / f"graph_{a.hands}/{arm}_{part}.npz", frames, x)
        rep["parts"][part] = {"frames": len(frames), "src": src, "files": files,
                              "rows_per_frame": sorted({len(r[0]) for r in rows})}
        print(part, json.dumps(rep["parts"][part], ensure_ascii=False)[:800], flush=True)
    G.write_json(a.report, rep)


# ------------------------------------------------------------------ ctrl
def eq_report(x, y):
    same = np.array([np.array_equal(x[i], y[i]) for i in range(len(x))])
    return {"shape": list(x.shape), "equal_all": bool(same.all()), "frames_equal": int(same.sum()), "frames": len(x),
            "max_abs_diff": float(np.abs(x.astype(np.float64) - y.astype(np.float64)).max())}


def rowset_equal(x, y):
    """フレームごとに行の集合（並びを問わない）が一致するか。点数の同点で行の並びが替わる分を見分ける。"""
    n = 0
    for i in range(len(x)):
        a = x[i][np.lexsort(x[i].T[::-1])]
        b = y[i][np.lexsort(y[i].T[::-1])]
        n += np.array_equal(a, b)
    return int(n)


def aligned(path_a, frames):
    with np.load(path_a) as d:
        fa = [str(f) for f in d["frame_ids"]]
        x = d["x"]
    if fa == frames:
        return x, True
    idx = {f: i for i, f in enumerate(fa)}
    if set(fa) != set(frames):
        raise SystemExit(f"フレームの集合が違う {path_a}")
    return x[np.array([idx[f] for f in frames])], False


def cmd_ctrl(a):
    """元の点数（a = 0 と同じ）の信号が既存の信号と一致するか（D0r = D0、グラフ（手の節を全部入れたもの）= 12-07 の t2p の D-CF・DGH-CF・DGH-U-CF）。
    対照: 1 フレームずらした写しが一致しないこと。"""
    rep = {"task_id": G.TASK_ID, "parts": {}}
    base = G.SIG / "orig"
    for part in ("train", "val"):
        with np.load(base / f"D0r_{part}.npz") as d:
            frames = [str(f) for f in d["frame_ids"]]
            d0r = d["x"]
        d0, same_order = aligned(G.mat(f"{G.F18}/{'cf' if part == 'train' else 'final'}/D0_{part}.npz"), frames)
        r = {"D0r_vs_D0": {**eq_report(d0r, d0), "same_frame_order": same_order,
                           "control_shift1": eq_report(np.roll(d0r, 1, 0), d0)["equal_all"]}}
        for arm, ref in (("D", "D-CF"), ("DGH", "DGH-CF"), ("DGH-U", "DGH-U-CF")):
            with np.load(base / f"graph_full/{arm}_{part}.npz") as d:
                x = d["x"]
            y, so = aligned(G.mat(f"{G.T2P}/{ref}_{part}.npz"), frames)
            r[f"graph_{arm}_vs_{ref}"] = {**eq_report(x, y), "same_frame_order": so, "frames_rowset_equal": rowset_equal(x, y),
                                         "control_shift1": eq_report(np.roll(x, 1, 0), y)["equal_all"]}
        rep["parts"][part] = r
        print(part, json.dumps(r, ensure_ascii=False), flush=True)
    G.write_json(a.report, rep)


# ------------------------------------------------------------------ shuffle
def multiset_hash(x):
    flat = np.ascontiguousarray(x.reshape(len(x), -1))
    return hashlib.sha256(b"".join(sorted(flat[i].tobytes() for i in range(len(flat))))).hexdigest()


def shuffle_stats(x, y, frames, mapping):
    idx = {f: i for i, f in enumerate(frames)}
    rows = np.array([idx[mapping[f]] for f in frames])
    same = np.array([np.array_equal(y[i], x[i]) for i in range(len(frames))])
    return {"n": len(frames), "rows_follow_mapping": bool(np.array_equal(y, x[rows])),
            "multiset_hash_equal": multiset_hash(x) == multiset_hash(y),
            "frac_source_frame_changed": float(np.mean([mapping[f] != f for f in frames])),
            "frac_value_changed": float(1.0 - same.mean())}


def shuffle_file(src, dst, part):
    mp = json.loads(G.mat(f"{G.SHUF}/mapping_{part}.json").read_text())["mapping"]
    with np.load(src) as d:
        frames = [str(f) for f in d["frame_ids"]]
        x = d["x"]
    if set(mp) != set(frames) or len(mp) != len(frames):
        raise SystemExit(f"対応表のフレームの集合が信号と違う {src}")
    C.assert_no_test(frames, f"shuffle {src}")
    idx = {f: i for i, f in enumerate(frames)}
    y = x[np.array([idx[mp[f]] for f in frames])]
    sha = C.save_signal(dst, frames, y)
    ident = {f: f for f in frames}
    return {"source": str(src), "source_sha256": C.sha256(src), "out": str(dst), "out_sha256": sha,
            "mapping_sha256": C.sha256(G.mat(f"{G.SHUF}/mapping_{part}.json")), "shape": list(x.shape),
            "shuffle": shuffle_stats(x, y, frames, mp), "control_identity": shuffle_stats(x, x, frames, ident)}


def cmd_shuffle(a):
    rep = {"task_id": G.TASK_ID, "signals": {}}
    base = G.SIG / a.scores
    jobs = {"D0r": base / "D0r_{p}.npz", "HS": base / "HS_{p}.npz", "HELD": base / "HELD_{p}.npz", "d3": base / "d3_{p}.npz",
            "graph/DGH": base / "graph_sideonly/DGH_{p}.npz", "D0-RT": None}
    for name, pat in jobs.items():
        for part in ("train", "val"):
            if name == "D0-RT":
                src = G.mat(f"{G.F18}/{'cf' if part == 'train' else 'final'}/D0-RT_{part}.npz")
                dst = G.SIG / f"shuffle/D0-RT_{part}.npz"
            else:
                src = Path(str(pat).format(p=part))
                dst = base / "shuffle" / Path(str(pat).format(p=part)).relative_to(base)
            rep["signals"][f"{name}/{part}"] = shuffle_file(src, dst, part)
    rs = rep["signals"].values()
    rep["d_pass"] = all(r["shuffle"]["multiset_hash_equal"] and r["shuffle"]["rows_follow_mapping"]
                        and r["shuffle"]["frac_value_changed"] > 0.9 for r in rs)
    rep["d_control_pass"] = all(r["control_identity"]["frac_value_changed"] == 0.0 for r in rs)
    for k, r in rep["signals"].items():
        print(k, r["shape"], r["shuffle"], "| identity", r["control_identity"]["frac_value_changed"])
    print("d_pass", rep["d_pass"], "control", rep["d_control_pass"])
    G.write_json(a.report, rep)


# ------------------------------------------------------------------ rescore
def cmd_rescore(a):
    full = Path(a.full_run)
    fm = json.loads((full / "metrics.json").read_text())
    alpha = float(fm["best_a"])
    rep = {"full_run": str(full), "a": alpha, "cf_runs": a.cf_runs, "parts": {}}
    out = G.SIG / "rescore"
    out.mkdir(parents=True, exist_ok=True)
    for part in ("train", "val"):
        d = load_rc1(part)
        frames = [str(f) for f in d["frame_ids"]]
        p = d["tok"][..., :NT].astype(np.float64)
        if part == "val":
            q = np.load(full / "predictions/val_q_best.npy").astype(np.float64)
            src = {"val": str(full / "predictions/val_q_best.npy")}
        else:
            q = np.full(p.shape, np.nan)
            flat = q.reshape(-1, NT)
            src = {}
            for run in a.cf_runs:
                run = Path(run)
                m = json.loads((run / "metrics.json").read_text())
                rows = np.load(run / "predictions/train_rows_other_half.npy")
                qo = np.load(run / "predictions/train_q_other_half.npy").astype(np.float64)
                if np.isfinite(flat[rows]).any():
                    raise SystemExit("二つの半分の枠が重なる")
                flat[rows] = qo
                src[m["other_half"]] = str(run)
            if not np.isfinite(q).all():
                raise SystemExit("付け直した点数の無い train の枠がある")
        final = (1.0 - alpha) * p + alpha * q
        path = out / f"q_{part}.npz"
        np.savez(path, frame_ids=np.asarray(frames), q=q.astype(np.float32), final=final.astype(np.float32))
        rep["parts"][part] = {"frames": len(frames), "out": str(path), "sha256": C.sha256(path), "q_sources": src,
                              "mean_abs_score_change": float(np.abs(final - p).mean())}
    G.write_json(a.report, rep)
    print(json.dumps(rep, ensure_ascii=False)[:1500])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("rc1data")
    p.add_argument("--report", required=True)
    p.add_argument("--check-rc12", action="store_true")
    p = sub.add_parser("signals")
    p.add_argument("--scores", choices=["orig", "rescored"], required=True)
    p.add_argument("--hands", choices=["sideonly", "full"], default="sideonly")
    p.add_argument("--report", required=True)
    p = sub.add_parser("ctrl")
    p.add_argument("--report", required=True)
    p = sub.add_parser("shuffle")
    p.add_argument("--scores", choices=["orig", "rescored"], required=True)
    p.add_argument("--report", required=True)
    p = sub.add_parser("rescore")
    p.add_argument("--full-run", required=True)
    p.add_argument("--cf-runs", nargs=2, required=True)
    p.add_argument("--report", required=True)
    a = ap.parse_args()
    {"rc1data": cmd_rc1data, "signals": cmd_signals, "ctrl": cmd_ctrl, "shuffle": cmd_shuffle, "rescore": cmd_rescore}[a.cmd](a)


if __name__ == "__main__":
    main()
