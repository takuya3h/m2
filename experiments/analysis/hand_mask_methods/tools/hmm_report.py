"""records/ の JSON から REPORT.md を書く。数は記録から読む。学習していない候補は「回していない」と書き、推定の値を書かない。GPU は使わない。"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

GIB = 2**30
L = []
SAM_NOTE = "★"
TOWER = {"C-1": "Mask2Former Swin-L（今の手の塔と同じ構成）", "C-2": "Mask2Former ＋ DINOv3 ConvNeXt-L", "C-3": "Mask DINO Swin-L", "C-4": "Mask R-CNN ＋ ViTDet ViT-L", "C-5": "Mask2Former ＋ DINOv3 ViT-L ＋ 多段の部品"}
DET = [("dfine4", "D-FINE X 4 クラス", ""), ("dfine1", "D-FINE X 1 クラス＋P1", "_P1"), ("dfine1", "D-FINE X 1 クラス＋P2", "_P2"), ("rfdetr4", "RF-DETR L 4 クラス", ""), ("rfdetr1", "RF-DETR L 1 クラス＋P1", "_P1"), ("rfdetr1", "RF-DETR L 1 クラス＋P2", "_P2")]


def w(*s):
    L.extend(s)


def table(head, rows):
    w("", "| " + " | ".join(head) + " |", "|" + "---|" * len(head))
    for r in rows:
        w("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in r) + " |")
    w("")


def f4(x):
    return "—" if x is None else f"{x:.4f}"


def sg(x):
    return f"{x:+.4f}"


def rd(name):
    p = C.REC / name
    return C.load(p) if p.exists() else {}


M, B, R, TM, PL, SE, CT, DA = (rd(f"{n}.json") for n in ("mask_ap", "box_ap", "runs", "time", "plan", "settings", "controls", "data"))
RUN = R.get("runs", {})
base, c1 = M["baseline"]["AP"], M["C-1 best"]["AP"]


def s1_best():
    """S-1 は回した側（2 epoch か 1 epoch）の、val の mask の AP が最も高い epoch と、最後の epoch。"""
    k = [n for n in M if n.startswith("S-1 ")]
    return (max(k, key=lambda n: M[n]["AP"]), sorted(k)[-1]) if k else None


def mask_rows():
    """(記号, 作り方, 最良の行の名前, 最後の行の名前, SAM か)"""
    out = [("baseline", "今の手の塔（Mask2Former Swin-L、extra なし。学習していない）", "baseline", None, False)]
    out += [(c, d, f"{c} best", f"{c} last", False) for c, d in TOWER.items()]
    out += [("D-1", f"{d} → SAM 3（学習なし）", f"D1_det_{k}_seed42{p}", None, True) for k, d, p in DET]
    out += [("D-2", f"{d} → SAM 3（bounding box を prompt に fine-tune）", f"D2best_det_{k}_seed42{p}", f"D2last_det_{k}_seed42{p}", True) for k, d, p in DET]
    s = s1_best()
    out.append(("S-1", "SAM 3 を 4 クラスの mask に fine-tune", *(s or ("S-1 無し", None)), True))
    return out


def ep(c, which):
    m = RUN.get({"D-2": "D-2", "S-1": "S-1"}.get(c, c), {}).get("metrics", {})
    h = RUN.get(c, {}).get("history", [])
    if c in TOWER:
        return m.get("best_epoch") if which == "best" else max((x["epoch"] for x in h), default="—")
    return "—"


def sec_mask():
    w("## 2. 手の mask の AP", "", "Fold A の val の 1,515 フレーム、HTS の hand_seg の mask、pycocotools、1 画像あたり上位 100。C-1〜C-5 と S-1 は val で最も良い epoch、D-2 は人の bounding box を渡したときの平均 IoU が val で最も良い epoch。",
      f"{SAM_NOTE} は SAM 系のモデルを使う候補。**正解の mask は、人が描いた bounding box を SAM に渡して作り、医師が確かめたものなので、SAM 系の候補は正解に似やすい可能性がある。**",
      "すべて seed 1 つの値。候補どうしの 0.02 より小さい差は順位として読まない。baseline は extra を足していないので、作り方の違いは C-1 との差で読む。")
    rows = []
    for c, d, b, _, sam in mask_rows():
        v = M.get(b)
        n = c + (f" {SAM_NOTE}" if sam else "")
        if v is None:
            rows.append([n, d, "回していない", *["—"] * 8])
            continue
        rows.append([n, d, f4(v["AP"]), f4(v["AP50"]), f4(v["AP75"]), *(f4(x) for x in v["per_class"].values()), "—" if c == "baseline" else sg(v["AP"] - base), "—" if c in ("baseline", "C-1") else sg(v["AP"] - c1)])
    rows.append([f"参考 {SAM_NOTE}", "今の手の塔の予測の bounding box → SAM 3（学習なし。前の契約 `T-2026-12-18-hand-box-errors-sam3-box-prompt` の記録。測り直していない）", "0.6337", "0.7848", "0.6682", "0.7491", "0.8356", "0.4599", "0.4900", sg(0.6337 - base), sg(0.6337 - c1)])
    table(["記号", "作り方", "AP", "AP50", "AP75", "自分の左", "自分の右", "他者の左", "他者の右", "baseline との差", "C-1 との差"], rows)
    w("### 2.1 最良の epoch と最後の epoch")
    rows = []
    for c, d, b, last, _ in mask_rows():
        if last and b in M and last in M:
            e1, e2 = (ep(c, "best"), ep(c, "last")) if c in TOWER else ((b.split()[-1], last.split()[-1]) if c == "S-1" else (RUN.get("D-2", {}).get("metrics", {}).get("best_epoch", "—"), RUN.get("D-2", {}).get("metrics", {}).get("last_epoch", "—")))
            rows.append([c, d, e1, f4(M[b]["AP"]), e2, f4(M[last]["AP"]), sg(M[last]["AP"] - M[b]["AP"])])
    table(["記号", "作り方", "最良の epoch", "AP", "最後の epoch", "AP", "差"], rows)
    w("### 2.2 epoch ごとの val の mask の AP（学習中の採点）")
    rows = []
    for c in TOWER:
        h = [x for x in RUN.get(c, {}).get("history", []) if x["epoch"] > 0]
        if h:
            k = "segm_mAP" if "segm_mAP" in h[0] else next(k for k in h[0] if "mAP" in k and "aux" not in k)
            rows.append([c, "、".join(f"{x['epoch']}: {x[k]:.4f}" for x in h)])
    table(["記号", "epoch: AP"], rows)


def sec_box():
    w("## 3. 手の検出の bounding box の AP", "", "正解は人が描いた側の手の bounding box（`data/annotations/egosurgery_tool_hand/val.json`、1,515 フレーム・4,918 個）。HTS の hand_seg の bbox の欄は、学習にも採点にも使っていない。",
      "「手だけ」は 4 クラスを 1 つにまとめた値。1 クラスの検出の「手だけ」は、検出の score をそのまま使う。P1・P2 の行の score は、検出の score と分類器の確率の積。")
    rows = []
    for k in ("RF-DETR L 4 クラス", "RF-DETR L 1 クラス＋P1", "RF-DETR L 1 クラス＋P2", "D-FINE X 4 クラス", "D-FINE X 1 クラス＋P1", "D-FINE X 1 クラス＋P2", "RF-DETR L 1 クラス", "D-FINE X 1 クラス"):
        v = B.get(k)
        if not v:
            rows.append([k, "回していない", *["—"] * 9])
            continue
        q, h = v.get("4class"), v["hand_only"]
        rows.append([k, *((f4(q["AP"]), f4(q["AP50"]), f4(q["AP75"]), *(f4(x) for x in q["per_class"].values())) if q else ["—"] * 7), f4(h["AP"]), f4(h["AP50"]), f4(h["AP75"])])
    table(["検出", "4 クラス AP", "AP50", "AP75", "自分の左", "自分の右", "他者の左", "他者の右", "手だけ AP", "AP50", "AP75"], rows)
    w("### 3.1 検出の学習（学習中の採点）")
    rows = []
    for k in ("RF-DETR L 4 クラス", "RF-DETR L 1 クラス", "D-FINE X 4 クラス", "D-FINE X 1 クラス"):
        r = RUN.get(k)
        if r:
            m = r["metrics"]
            rows.append([k, m["best_epoch"], f4(m["best_val_bbox_AP_trainer"]), m["last_epoch"], f4(m["last_val_bbox_AP_trainer"]), "規則" if m["stopped_by_rule"] else "上限", "、".join(f"{x['epoch']}: {x['val_bbox_AP']:.4f}" for x in r["history"])])
    table(["検出", "最良の epoch", "AP", "最後の epoch", "AP", "止まった理由", "epoch: AP"], rows)
    w("### 3.2 クラスを決める部分（P1・P2）")
    rows = []
    for k, r in (("RF-DETR L 1 クラス", "det_rfdetr1_seed42"), ("D-FINE X 1 クラス", "det_dfine1_seed42")):
        d = (R.get("cls") or {}).get(r)
        for p in ("P1", "P2"):
            if d:
                x = d[p]
                rows.append([k, p, C_n(x["parameters"]), x["best_epoch"], f4(x["best_val_bbox_AP_4class"]), x["epochs"], f4(x["last_val_bbox_AP_4class"]), f"{C_n(d['train_boxes_matched'])} / {C_n(d['train_boxes'])}", *acc(r, p)])
    table(["検出", "案", "parameter の数", "最良の epoch", "AP", "最後の epoch", "AP", "学習に使った bounding box（正解と対応 / score 0.05 以上）", "左右の正解率", "自他の正解率", "4 クラスの正解率"], rows)
    w("正解率は、val の予測（score 0.05 以上）のうち正解と IoU 0.5 以上で 1 対 1 に対応したものについて、分類器の label と正解のクラスを比べた値（`records/cls_accuracy.json`）。4 クラスの検出の行は 3.3 節。")
    a = rd("cls_accuracy.json")
    if a:
        w("", "### 3.3 対応した手のクラスの正解率（4 クラスの検出と並べる）")
        table(["検出", "対応した数", "左右の正解率", "自他の正解率", "4 クラスの正解率"], [[k, C_n(v["matched"]), f4(v["side"]), f4(v["owner"]), f4(v["four"])] for k, v in a.items() if isinstance(v, dict)])


def acc(r, p):
    a = rd("cls_accuracy.json")
    v = next((x for k, x in a.items() if isinstance(x, dict) and x.get("run") == r and x.get("part") == p), None)
    return [f4(v["side"]), f4(v["owner"]), f4(v["four"])] if v else ["UNKNOWN"] * 3


def C_n(x):
    return f"{x:,}" if isinstance(x, int) else str(x)


def sec_settings():
    w("## 4. 候補ごとの設定", "", f"`records/settings.json`（学習の前、{SE['written_at']} に書いた）の写し。重みの sha256 と出所はそのファイルに在る。", "")
    for k, v in SE["candidates"].items():
        w(f"### {k}", "")
        for a, b in v.items():
            if a == "重み" and isinstance(b, list):
                b = "、".join(f"`{Path(x['file']).name}`（{x.get('source', '—')}、{x.get('license', '—')}、sha256 {x['sha256'][:16]}…）" for x in b)
            w(f"- {a}: {b}")
        w("")


def sec_time():
    w("## 5. 見積もりと実際の時間", "", f"最初の学習の開始は {TM['t0']}、新しい学習を始めてよい期限は {TM['deadline']}。見積もりは `records/plan.json`（{PL['written_at']}）。")
    rows = []
    hhmm = lambda s: "—" if not s else dt.datetime.fromisoformat(s).strftime("%m-%d %H:%M")  # noqa: E731
    for j in TM["jobs"]:
        if "start" in j or "not_started" in j:
            rows.append([j["id"], j["lane"], "—" if j.get("est_hours") is None else j["est_hours"], j.get("hours", "—"), hhmm(j.get("start")), hhmm(j.get("end")), j.get("end_hours_from_t0", "—"), j.get("reason") or f"終了コード {j.get('returncode', '—')}"])
    table(["仕事", "GPU", "見積もり（時間）", "実際（時間）", "開始（JST）", "終了（JST）", "最初の開始からの時間", "結果"], rows)
    if TM.get("note"):
        w(TM["note"], "")
    w("### 5.1 学習の GPU メモリと台")
    rows = []
    for k, r in RUN.items():
        m = r["metrics"]
        e = tuple(x.split("epoch")[-1] for x in s1_best() or ("—", "—")) if k == "S-1" else (m.get("best_epoch", "—"), m.get("early_stopped_epoch") or m.get("last_epoch", "—"))
        rows.append([k, r.get("host") or "—", *e, f"{m['elapsed_seconds'] / 3600:.2f}" if m.get("elapsed_seconds") else "—", f"{m['peak_alloc_bytes'] / GIB:.1f}" if m.get("peak_alloc_bytes") else (f"{m['peak_alloc_gb_floor_in_log']:.0f} GB（公式の道具の表示。1e9 で割って切り捨て）" if m.get("peak_alloc_gb_floor_in_log") else "—")])
    table(["学習", "台", "選んだ epoch", "止まった epoch", "学習と評価の時間", "GPU メモリの最大（割り当て、GiB）"], rows)


def sec_frames():
    w("## 6. 学習のフレーム")
    t = DA["train_frames"]
    w("", f"分割の train {t['split']:,} 枚 ＋ extra のうち train の動画 {t['extra_train_videos']:,} 枚 ＋ 手の正解が無い train の {t['no_hand']} 枚 = {t['total']:,} 枚。extra の val・test の動画のフレームは使っていない。手の正解が無い 30 枚の中には、手が写っている画像が在る（03_2_0569・03_2_0813 など。注釈の漏れの疑い。直していない）。")
    table(["注釈", "使う候補", "フレーム", "動画", "val・test の動画との共通", "対照（04 を足す）"],
          [[k, "、".join(n for n, r in RUN.items() if r["ann"] == k) or "—", C_n(v["frames"]), "・".join(v["videos"]), len(v["common_with_val_test"]), f"{len(v['control_add_04'])}（{'・'.join(v['control_add_04'])}）"] for k, v in R["frame_sets"].items()])


def sec_controls():
    w("## 8. 採点の対照", "")
    rows = [["正解の mask を予測として入れる", "AP 1.0", f4(CT["mask_gt_as_prediction"])],
            [f"左右の label を入れ替える（{Path(CT['mask_pred']).parent.name}/{Path(CT['mask_pred']).name}）", f"{f4(CT['mask_AP'])} から下がる", f4(CT["mask_AP_swapped_left_right"])],
            ["mask を 1 個空にする", f"{CT['mask_AP']:.6f} から変わる", f"{CT['mask_AP_one_mask_emptied']:.6f}"],
            ["正解の bounding box を予測として入れる", "AP 1.0", f4(CT["box_gt_as_prediction"])],
            ["bounding box の正解を HTS の bbox の欄に替える", f"{f4(CT['box_AP_human'])} から変わる（人の側を使っていることの確認）", f4(CT["box_AP_hts_bbox_column"])],
            ["P の label をでたらめに付ける", f"{f4(CT['cls_AP'])} から下がる", f4(CT["cls_AP_random_class"])]]
    table(["対照", "期待", "実測"], rows)


def main():
    best = {c: M[b]["AP"] for c, _, b, _, _ in mask_rows() if b in M and c.startswith("C")}
    head = Path(C.REC / "report_points.md")
    w("# REPORT — 手の mask の作り方の比較", "", f"契約 `{C.TASK}`（analysis、andrew と bengio）。`tools/hmm_report.py` が `records/` から作る。判定と逸脱は `tasks/{C.TASK}/RESULT.md`、命令と出力は同じ場所の `audit.md`。", "", "## 1. 要点", "")
    w(head.read_text().rstrip() if head.exists() else f"（未記入）{best}", "")
    sec_mask()
    sec_box()
    sec_settings()
    sec_time()
    sec_frames()
    w("", "## 7. 起票者の予測の当否", "")
    d1 = [(d, M[f"D1_det_{k}_seed42{p}"]["AP"], B[d]["4class"]["AP"]) for k, d, p in DET if f"D1_det_{k}_seed42{p}" in M and B.get(d)]
    hi = [x for x in d1 if x[1] > x[2]]
    w(f"- 「C-1 は baseline 以上」: **{'当たり' if c1 >= base else '外れ'}**。C-1 {c1:.4f}、baseline {base:.4f}（差 {c1 - base:+.4f}）",
      f"- 「D-1 の mask の AP は、手の検出の 4 クラスの bounding box の AP より高くならない」: **{'外れ' if hi else '当たり'}**。{len(d1)} 通りのうち {len(hi)} 通りで mask の AP のほうが高い。正解の作り方が違う 2 つの AP（人の bounding box と、SAM で作った mask）の比較である")
    table(["検出", "D-1 の mask の AP", "検出の 4 クラスの bounding box の AP", "差"], [[d, f4(a), f4(b), sg(a - b)] for d, a, b in d1])
    if CT:
        sec_controls()
    out = C.REC.parent / "REPORT.md"
    out.write_text("\n".join(L).replace("\n\n\n", "\n\n").rstrip() + "\n")
    print(out, len(L))


if __name__ == "__main__":
    main()
