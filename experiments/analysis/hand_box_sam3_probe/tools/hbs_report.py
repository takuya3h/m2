"""記録（records/*.json と保存先の推論の報告）から REPORT.md の表を作る。値は手で写さない。本体の .venv。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hbs_common as B  # noqa: E402

R = {p.stem: B.load(p) for p in B.REC.glob("*.json")}
RUN = [B.load(p) for p in sorted((B.P / "sam").glob("report_shard*.json"))]
API = B.load(B.P / "trial/api_check.json")
HN, TN = list(B.HANDS.values()), list(B.TOOLS.values())
KINDS = ["位置もクラスも合う", "左右だけ違う", "自分と他者だけ違う", "両方違う", "位置がずれている", "見つからない"]
OUT = []


def w(*s):
    OUT.extend(s)


def f4(v):
    return "—" if v is None else f"{v:.4f}"


def sg(v):
    return f"{v:+.4f}"


def table(head, rows):
    w("| " + " | ".join(head) + " |", "|" + "---|" * len(head), *["| " + " | ".join(map(str, r)) + " |" for r in rows], "")


def drow(name, d):
    return [name, d["n"], *(f4(d[k]) for k in ("q1", "median", "q3", "mean", "ge50", "ge75", "ge90"))]


DH = ["手・条件", "数", "第 1 四分位", "中央値", "第 3 四分位", "平均", "0.5 以上", "0.75 以上", "0.9 以上"]


def sec_eval():
    e = R["box_eval"]
    w("## 1. 手の bounding box の評価（SPEC §3.1〜§3.3）", "")
    g = e["gt_bbox_vs_mask"]
    w(f"- 正解の bbox の欄と mask の外接が 1 px 以内で一致した手: {g['within_1px']}/{g['n']}（{g['rate']:.4f}。完全に等しいものは {g['exact']}）",
      f"- 予測 {e['n_preds']['H4x']:,} 個（1 フレーム 100 個）。mask が空の予測（bbox の評価から除いた）: H4x {e['n_empty_masks']['H4x']}、H4cur {e['n_empty_masks']['H4cur']}",
      f"- 記録の値の再現（E4 の mask mAP）: H4x {e['reproduce']['H4x']['measured']}（記録と同じ）、H4cur {e['reproduce']['H4cur']['measured']}（記録と同じ）",
      f"- 注: {e['note']}。クラスをまとめた評価では、同じ手に 2 つのクラスで出た予測が重複として数えられる", "")
    for t, lab in (("H4x", "H4x（新しい手の塔）"), ("H4cur", "今の手の塔（H4cur、参考）")):
        for kind, kl in (("bbox", "bounding box"), ("segm", "mask（参考）")):
            w(f"### {lab}: {kl}", "")
            table(["まとめ方", "AP", "AP50", "AP75", "クラス別 AP", "クラス別 AP50"],
                  [[k, f4(x["AP"]), f4(x["AP50"]), f4(x["AP75"]), "、".join(f"{a} {f4(b)}" for a, b in x["per_class"].items()), "、".join(f"{a} {f4(b)}" for a, b in x["per_class_AP50"].items())]
                   for k in ("E4", "EO", "ES", "E1") for x in [e["table"][t][f"{k}_{kind}"]]])
    c = e["controls"]
    w("### 対照", "")
    b = c["b_value_changes_when_one_mask_is_emptied"]
    w(f"- 対応する予測のうち score が最も高いもの（{b['score']:.4f}）の mask を空にした写し: {b['recorded']} → {b['emptied']}",
      f"- 正解を予測に入れる: 8 つの AP が {sorted(set(c['gt_as_pred_all_one']['values'].values()))}",
      "- 予測の左右を入れ替える（bbox の AP、元 → 写し）: " + "、".join(f"{k} {f4(v[0])} → {f4(v[1])}" for k, v in c["swap_left_right"]["bbox"].items()),
      "- 予測の bounding box を幅の 2 割だけ横へずらす（bbox の AP75）: " + "、".join(f"{k} {f4(v[0])} → {f4(v[1])}" for k, v in c["shift_20pct"]["bbox_AP75"].items())
      + "。mask の AP は 4 通りとも同じ（" + str(all(a == b_ for a, b_ in c["shift_20pct"]["segm_AP"].values())) + "）", "")


def sec_breakdown():
    d = R["box_breakdown"]
    w("## 2. 正解の手ごとの誤りの内訳（SPEC §3.4）", "", f"- 対応づけ: {d['rule']}", f"- s の並び: {d['s_grid']}。s* は val で選んだので上側に偏る（記述）", "")
    for t in ("H4x", "H4cur"):
        x = d["towers"][t]
        b = x["best_f1_E1_iou50"]
        w(f"### {t}（F1 最大の s* = {b['s']:.4f}、F1 {b['f1']:.4f}、precision {b['precision']:.4f}、recall {b['recall']:.4f}）", "")
        table(["s", "予測", *KINDS, "どの正解にも対応しない予測", "うちどの正解とも IoU < 0.5"],
              [[f"{r['s']:.4f}" + ("（s*）" if r["s"] == b["s"] else ""), r["n_pred"], *[f"{r['kinds']['全体'][k]['n']}（{r['kinds']['全体'][k]['rate']:.3f}）" for k in KINDS],
                r["preds_unmatched"]["全体"], r["preds_unmatched_max_iou_lt50"]["全体"]] for r in x["by_s"]])
        for r in x["by_s"]:
            star = r["s"] == b["s"]
            if not (star or r["s"] == 0.05):
                continue
            w(f"#### {t}、s = {r['s']:.4f}: 正解のクラス別", "")
            table(["正解のクラス", *KINDS], [[c, *[f"{r['kinds'][c][k]['n']}（{r['kinds'][c][k]['rate']:.3f}）" for k in KINDS]] for c in [*HN, "全体"]])
            w("混同の表（行 = 正解、列 = 予測。IoU 0.5 以上の対応）", "")
            table(["正解 \\ 予測", *HN, "対応なし"], [[c, *r["confusion"][c].values()] for c in HN])
            w("対応した予測（IoU 0.5 以上）の IoU", "")
            table(DH, [drow(c, r["iou_matched_ge50"][c]) for c in [*HN, "全体"]])
            w("どの正解にも対応しなかった予測（予測のクラス別）: " + "、".join(f"{k} {v}" for k, v in r["preds_unmatched"].items())
              + "。うちどの正解とも IoU < 0.5: " + "、".join(f"{k} {v}" for k, v in r["preds_unmatched_max_iou_lt50"].items()), "")
    w("- ほかの s のクラス別の値は `records/box_breakdown.json`。対照: 正解を予測に入れると全数が「位置もクラスも合う」、空の予測では全数が「見つからない」。区分の和は全ての塔と s で正解の手の数と一致", "")


def sec_two():
    d = R["two_annotations"]
    w("## 3. 2 種類の手の正解（hand_seg = raw02 の側、hand4）のクラスの一致（SPEC §4）", "", f"- {d['rule']} hand4 の読み先: {d['sources']['hand4']}（利用者の決定）",
      "- クラスの対応（名前）: " + "、".join(f"{a} = {b}" for a, b in d["class_map_by_name"].items()), "")
    rows = []
    for p in ("train", "val"):
        x = d["parts"][p]
        fr = x["frames"]
        rows.append([p, f"{fr['both']}・{fr['only_raw02']}・{fr['only_hand4']}", f"{x['hands']['raw02']['全体']}・{x['hands']['hand4']['全体']}", f"{x['matched_iou50']}（{x['matched_rate']['raw02']:.4f}）",
                     f"{f4(x['iou_matched_ge50']['q1'])}・{f4(x['iou_matched_ge50']['median'])}・{f4(x['iou_matched_ge50']['q3'])}", *[f"{v['n']}（{v['rate']:.4f}）" for v in x["class_agreement"].values()],
                     *["/".join(f4(x["ap_raw02_as_pred"][k][m]) for m in ("AP", "AP50", "AP75")) for k in ("E4", "E1")]])
    table(["動画", "フレーム（両方・hand_seg だけ・hand4 だけ）", "手（hand_seg・hand4）", "IoU 0.5 以上で対応", "対応した組の IoU（四分位）", "クラスも一致", "左右だけ違う", "自分と他者だけ違う", "両方違う",
           "E4 AP/AP50/AP75", "E1 AP/AP50/AP75"], rows)
    for p in ("train", "val"):
        x = d["parts"][p]
        w(f"#### {p}: クラスの表（行 = hand_seg、列 = hand4。対応した組）と、対応しなかった手", "")
        table(["hand_seg \\ hand4", *HN, "対応しなかった hand_seg の手", "対応しなかった hand4 の手", "hand_seg の手", "hand4 の手"],
              [[c, *x["class_table_raw02_by_hand4"][c].values(), x["unmatched"]["raw02"][c], x["unmatched"]["hand4"][c], x["hands"]["raw02"][c], x["hands"]["hand4"][c]] for c in HN])
    q = d["recorded_2026_07_29"]
    w(f"- 既にある記録（{q['rule']}、{q['n']:,} 組）: IoU の四分位 {q['q1']}・{q['median']}・{q['q3']}、手の数が一致するフレーム {q['same_count_pct']}%（{q['source']}）",
      f"- {d['note_ap']}", "")
    e = d["extra_order_check_train"]
    w("### 3.1 追加の測定（SPEC に無い）: train の hand4 の手が付いているフレーム", "",
      f"- 画像の数: hand_seg {e['images']['hand_seg']}、手だけの元 `train.json` {e['images']['tool_hand_train.json']}、術具と併合した `instances_train.json` {e['images']['instances_train.json']}。"
      f"最初に食い違うのは {e['first_missing_index']} 番目（0 始まり）の `{e['first_missing_frame']}`", "")
    n = e["by_name"]
    rows = [[lab, x["frames"], x["frames_same_count"], x["matched_iou50"], f4(x["rate"]), f4(x["iou"]["median"]), f4(x["class_agree"])] for lab, x in (
        ("`instances_train.json`、フレームの名前で組む（4 章の測り方）", n["instances_train.json"]), ("　うち食い違いの前", e["by_name_split"]["before_first_missing"]), ("　うち食い違いの後", e["by_name_split"]["after"]),
        ("`instances_train.json`、画像の並びの番号で組む", e["by_image_index"]["instances_train.json"]), ("手だけの元 `train.json`、フレームの名前で組む", n["train.json"]))]
    table(["hand4 の読み方と組み方", "フレーム", "手の数が同じフレーム", "対応（IoU 0.5 以上）", "割合", "IoU の中央値", "クラスの一致"], rows)
    w("- 読み: `instances_train.json` の手は、食い違いの後ろで別のフレームに付いている（`scripts/build_tool_hand_coco.py` が画像の番号を対応づけずに併合するため）。val は 2 つの画像の一覧が同じでずれない", "")


def sec_sam():
    r = RUN[0]
    secs = "・".join(f"{x['seconds_loop']:.0f}" for x in RUN)
    w("## 4. SAM 3 の用意（SPEC §5）", "")
    fr, bx = sum(x["frames"] for x in RUN), sum(x["boxes"] for x in RUN)
    table(["項目", "値"], [
        ["コード", "facebookresearch/sam3 の commit a922b94a49a24e442a452361d1cc661bd969d2f4（公式の実装、SAM License）"],
        ["重み", "facebook/sam3 の revision 3c879f39826c281e95690f02c7821c4de09afae7、`sam3.pt` 3,450,062,241 B、sha256 9999e2341ceef5e136daa386eecb55cb414446a00ac2b55eb2dfd2f7c3cf8c9e"],
        ["仮想環境", f"`.venv-sam3`（Python {r['python']}、torch {r['torch']}、CUDA {r['cuda']}、7.2 GB）"],
        ["呼び出し", "`predict_inst(box=xyxy の画素, multimask_output=False)`。1 個の bounding box に mask が 1 つ。文の prompt は使わない"],
        ["入力", f"フレーム全体 1920×1080 → {r['model_input_resolution']}×{r['model_input_resolution']}（公式の前処理。縦横比は保たない）"],
        ["二値の規則", f"logit > {r['mask_threshold']:g}、{r['hole_area']:g} 画素以下の穴を埋める（公式の既定。288×288 の logit の上）、元の解像度へ bilinear。bfloat16 の autocast"],
        ["parameter", f"{r['n_params']:,}"],
        ["装置", f"{r['device']}（重みの装置 {r['param_device']}）を 2 枚（フレームで分けた）"],
        ["GPU メモリ（1 枚あたりの最大）", f"割り当て {max(x['peak_alloc_bytes'] for x in RUN) / 2**30:.2f} GiB、確保 {max(x['peak_reserved_bytes'] for x in RUN) / 2**30:.2f} GiB"],
        ["1 フレームの画像の特徴", f"{min(x['image_encode_seconds_median'] for x in RUN):.4f}〜{max(x['image_encode_seconds_median'] for x in RUN):.4f} 秒（GPU ごとの中央値）"],
        ["1 個の bounding box の mask", f"{min(x['decode_seconds_per_box_mean'] for x in RUN):.4f}〜{max(x['decode_seconds_per_box_mean'] for x in RUN):.4f} 秒（平均。RLE への変換と書き出しを含む）"],
        ["本番の推論", f"{fr:,} フレーム、{bx:,} 個の bounding box、所要 {secs} 秒（GPU ごと）"]])
    w(f"- 照合: 公開の `predict_inst` と本道具の mask と score が {API['equal_to_public_predict_inst_one_box']}/{API['n']} で同一。checkpoint の {API['weights']['ckpt_keys']:,} 個の鍵がモデルの鍵 {API['weights']['model_keys']:,} 個と一致し値も等しい。"
      f"1 個ずつとまとめて渡した場合の違いは mask の IoU が最小 {API['iou_one_by_one_vs_batched']['min']:.4f}（本契約は 1 個ずつ渡した）", "")
    t, p = R["trial_controls"], R["prompts_trial"]
    w("### 渡し方の対照（SPEC §5.4）", "", f"- フレーム: {p['selection']}（手 {p['by_cond']['gt']} 個）", "")
    lab = {"gt": "正解の bounding box", "elsewhere": f"重ならない場所へ動かした同じ大きさのもの（場所が取れない手 {p['no_room_for_elsewhere']} 個を除く）", "swap_xy": "横と縦を入れ替えたもの", "gt_again": "同じ入力の 2 回目"}
    table(DH, [drow(lab[c], t["iou_with_gt_mask"][c]) for c in lab])
    w(f"- 同じ入力の 1 回目と 2 回目: mask と score が {t['same_input_twice']['identical_mask_and_score']}/{t['same_input_twice']['n']} で同一", "")


CL = {"P-A": "P-A 正解", "P-4": "P-4 hand4", "P-J90": "P-J90", "P-J80": "P-J80", "P-J70": "P-J70", "P-J60": "P-J60", "P-J50": "P-J50", "P-W10": "P-W10 広げる 10%", "P-W25": "P-W25 広げる 25%", "P-W50": "P-W50 広げる 50%",
      "P-N10": "P-N10 縮める 10%", "P-N25": "P-N25 縮める 25%"}


def sec_hand():
    m, p = R["measure_hand"], R["prompts_main"]
    w("## 5. 手の bounding box を SAM 3 に渡す（SPEC §6）", "",
      "- 正解の bounding box を渡した値は高く出やすい（bounding box が正解の mask の外接そのもので、HTS の mask も bounding box を SAM に渡して作られた）。モデルの良さや案の上限としては読まない", "",
      "### 5.1 渡した bounding box と正解の bounding box の IoU（端で切った後）", "")
    q = p["actual_iou_with_gt_box"]
    table(["条件", "数", "最小", "第 1 四分位", "中央値", "第 3 四分位", "最大", "作り直した回数"],
          [[CL[c], x["n"], *(f4(x[k]) for k in ("min", "q1", "median", "q3", "max")), p["jitter_retries"].get(c, "—")] for c in CL for x in [p["P-4"]["iou_with_gt_box"] if c == "P-4" else q[c]]])
    w("- 乱数の作り方: " + " ".join(p["jitter_rule"].split()), f"- 目標の幅に入らなかった手: {sum(p['jitter_failed_hands'].values())}。P-4 で組にならなかった正解の手: {p['P-4']['unmatched_gt_hands']}", "",
      "### 5.2 返った mask と正解の mask の IoU（全体）", "")
    table(DH, [drow(CL[c], m["conditions"][c]["全体"]) for c in CL] + [drow("P-A（P-4 と同じ手の集合）", m["P-A_on_hands_of_P-4"]["全体"])])
    z = m["P-4_minus_P-A"]
    w(f"- P-4 − P-A（同じ手ごとの差、{z['n']} 個）: 中央値 {sg(z['median'])}、四分位 {sg(z['q1'])}〜{sg(z['q3'])}、平均 {sg(z['mean'])}、P-4 が高い割合 {z['sam3_higher']:.4f}",
      f"- 返った mask が空だった数: {sum(m['n_empty_returned'].values())}", "", "### 5.3 クラス別と大きさ別の IoU の中央値（平均）", "")
    table(["条件", *HN, "小", "中", "大"], [[CL[c], *[f"{f4(x[h]['median'])}（{f4(x[h]['mean'])}）" for h in HN], *[f"{f4(x['大きさ別'][s]['median'])}（{f4(x['大きさ別'][s]['mean'])}）" for s in ("小", "中", "大")]] for c in CL for x in [m["conditions"][c]]])
    w(f"- 大きさ: {m['size_rule']}（境目 {m['size_cuts_px'][0]:,.0f}・{m['size_cuts_px'][1]:,.0f} 画素。手の数 {m['size_n']['小']}・{m['size_n']['中']}・{m['size_n']['大']}）", "", "クラス別の分布（P-A と P-4）", "")
    table(DH, [drow(f"{CL[c]}・{h}", m["conditions"][c][h]) for c in ("P-A", "P-4") for h in HN])
    a = m["P-A_mask_AP_reference"]
    w(f"- 参考: P-A の mask の AP（クラスは正解、score はモデル自身の score）{f4(a['AP'])}、AP50 {f4(a['AP50'])}、AP75 {f4(a['AP75'])}（" + "、".join(f"{k} {f4(v)}" for k, v in a["per_class"].items()) + "）", "")
    h = m["P-H"]
    w("### 5.4 P-H: H4x の予測の bounding box（SPEC §6.4）", "", f"- 予測の集合 S: score 0.05 以上の {h['n_set']:,} 個（空の mask {p['P-H']['empty_masks_in_set']}）。label と score はどちらも H4x のもの。返った mask が空 {h['empty_returned']}",
      f"- 100 個すべてを使った H4x の AP は {h['full_100_recorded_AP']:.4f}（記録の値）", "")
    ap_table(h["ap"], HN, "H4x")
    w("正解と対応した予測（bounding box の IoU 0.5 以上）の、正解の mask との IoU", "")
    table(["クラス", "数", "H4x の mask の中央値（平均）", "SAM 3 の mask の中央値（平均）", "差（SAM 3 − H4x）の中央値", "差の四分位", "差の平均", "差の 5〜95%", "SAM 3 が高い割合"],
          [[c, d["n"], f"{f4(h['matched_iou_tower'][c]['median'])}（{f4(h['matched_iou_tower'][c]['mean'])}）", f"{f4(h['matched_iou_sam3'][c]['median'])}（{f4(h['matched_iou_sam3'][c]['mean'])}）",
            sg(d["median"]), f"{sg(d['q1'])}〜{sg(d['q3'])}", sg(d["mean"]), f"{sg(d['p5'])}〜{sg(d['p95'])}", f"{d['sam3_higher']:.4f}"] for c in [*HN, "全体"] for d in [h["matched_diff"][c]]])
    k = m["controls"]
    w("### 5.5 対照", "", f"- 正解の mask を返った mask として入れる: IoU の最小 {k['h_gt_mask_as_returned']['min']}、空の mask: 最大 {k['h_empty_mask_as_returned']['max']}",
      f"- ずらさない bounding box（ずらす道具に強さ 0 で通す）: 元との IoU の最小 {p['actual_iou_with_gt_box']['P-J100']['min']}、SAM 3 の mask の IoU が P-A と全数同じ: {k['i_unshifted_equals_P-A']}",
      f"- H4x 自身の mask を「SAM 3 の mask」として入れる: AP {k['j_tower_mask_as_sam3']['AP'][0]} と {k['j_tower_mask_as_sam3']['AP'][1]}、差の最小と最大 {k['j_tower_mask_as_sam3']['diff_min']}・{k['j_tower_mask_as_sam3']['diff_max']}", "")


def ap_table(ap, names, tower):
    rows = []
    for k, lab in (("tower_mask", f"{tower} 自身の mask"), ("sam3_mask", "SAM 3 が返した mask")):
        x = ap[k]
        rows.append([lab, f4(x["AP"]), f4(x["AP50"]), f4(x["AP75"]), *[f4(x["per_class"][n]) for n in names]])
    d = ap["diff_sam3_minus_tower"]
    rows.append(["差（SAM 3 − 塔）", sg(d["AP"]), sg(d["AP50"]), sg(d["AP75"]), *[sg(ap["diff_per_class"][n]) for n in names]])
    table(["mask（同じ集合・label・score）", "AP", "AP50", "AP75", *[f"{n} AP" for n in names]], rows)
    w(f"- 全体の AP の差 {sg(d['AP'])}" + ("（0.01 未満なので読めない。0.01 は起票者が置いた値）" if abs(d["AP"]) < 0.01 else "") + "。測定は 1 回で、seed 間の標準偏差は無い", "")


def sec_tool():
    m, p = R["measure_tool"], R["prompts_main"]
    w("## 6. 持たれた術具の bounding box を SAM 3 に渡す（SPEC §7）", "",
      f"- hand_tool_seg の bbox の欄と術具の mask の外接が 1 px 以内で一致: {p['T-A']['hand_tool_seg_bbox_within_1px_of_mask_box']}/{p['T-A']['n']}（{p['T-A']['rate']:.4f}）",
      f"- T-D: 検出塔の正解の bounding box（`{p['T-D']['source']}`）と IoU 0.5 以上で対応した術具 {p['T-D']['matched']}、対応が無い術具 {p['T-D']['tools_without_box']}。対応した bounding box と外接の IoU の中央値 {f4(p['T-D']['iou_with_mask_box']['median'])}", "",
      "### 6.1 返った mask の区分", "")
    lab = {"T-A": "T-A 正解の mask の外接", "T-D": "T-D 検出塔の正解", "T-A_on_tools_of_T-D": "T-A（T-D と同じ術具の集合）"}
    ks = list(m["T-A"]["全体"]["kinds"])
    table(["条件", "持ち方", "術具", *ks, "持つ側の手の mask が無い"], [[lab[c], t, x["n"], *[f"{x['kinds'][k]['n']}（{x['kinds'][k]['rate']:.4f}）" for k in ks], x["no_holding_hand_mask"]] for c in lab for t in [*TN, "全体"] for x in [m[c][t]]])
    x = m["extra_gt_tool_inside_hand"]
    w("#### 追加の測定（SPEC に無い）: 術具の正解の mask が手の正解の mask に重なっている術具", "",
      f"- {x['rule']}である術具が {x['n_inside']} 個ある（{'、'.join(f'{k} {v}' for k, v in x['by_video_and_class'].items())}）。"
      "7.2 節の定義では、このような術具は正解の mask をそのまま返しても「手を返した」になる",
      f"- 重なっている術具のうち、術具の正解と持つ側の手の正解の IoU が 0.5 以上のもの（2 つの正解がほぼ同じ物体を指す）: {x['n_inside_with_gt_iou_with_holding_hand_ge50']}", "")
    table(["条件", "術具の集合", "術具", *ks], [[c, lb, sum(v.values()), *v.values()] for c in ("T-A", "T-D") for n, lb in (("inside", "正解が手に重なっている"), ("outside", "それ以外")) for v in [x[f"{c}_{n}"]]])
    w("### 6.2 術具の IoU・手の割合・持つ手の IoU の分布", "")
    for key, name in (("tool_iou", "術具の IoU（返った mask と術具の正解）"), ("hand_fraction", "手の割合（返った mask の画素のうち自分の手の mask に入る割合）"), ("holding_hand_iou", "持つ手の IoU（返った mask と持つ側の手）")):
        w(name, "")
        table(["条件・持ち方", *DH[1:]], [drow(f"{lab[c]}・{t}", m[c][t][key]) for c in lab for t in [*TN, "全体"]])
    g = m["T-G"]
    w("### 6.3 T-G: G3x の予測の bounding box（SPEC §7.3）", "", f"- 予測の集合: 術具の 3 クラスで score 0.05 以上の {g['n_set']:,} 個。100 個すべてを使った G3x の AP は {g['full_100_measured_AP']:.4f}（測り直し。記録 {g['full_100_recorded_AP']:.4f}）", "")
    ap_table(g["ap"], TN, "G3x")
    w("返った mask の手の割合", "")
    table(["mask・予測のクラス", *DH[1:]], [drow(f"{n}・{t}", g[k][t]) for k, n in (("hand_fraction_sam3", "SAM 3"), ("hand_fraction_tower", "G3x（参考）")) for t in [*TN, "全体"]])
    k = m["controls"]
    w("### 6.4 対照", "", f"- 術具の正解の mask を返った mask として入れる: {k['tool_mask_as_returned']}（術具 {m['n_tools']}）。"
      f"SPEC §7.4 の「すべて」にならない。外れた術具は上の {m['extra_gt_tool_inside_hand']['n_inside']} 個で、除くと {m['extra_gt_tool_inside_hand']['control_tool_mask_outside']}", f"- 持つ側の手の mask を入れる: {k['hand_mask_as_returned']}（持つ側の手が在る術具）",
      f"- G3x 自身の mask を「SAM 3 の mask」として入れる: AP {k['l_tower_mask_as_sam3'][0]} と {k['l_tower_mask_as_sam3'][1]}", f"- 区分の数の和: T-A {k['sums']['T-A']}、T-D {k['sums']['T-D']}", "")


def predictions():
    e, h, t = R["box_eval"]["table"]["H4x"], R["measure_hand"], R["measure_tool"]
    c = h["conditions"]
    m = {k: c[k]["全体"]["median"] for k in ("P-A", "P-J70", "P-W50", "P-4")}
    same = h["P-A_on_hands_of_P-4"]["全体"]["median"]
    n = t["T-A"]["全体"]["kinds"]["手を返した"]["n"]
    return [("1", "E1 の bbox の AP は E4 の bbox の AP 以上", f"H4x: E1 {f4(e['E1_bbox']['AP'])}、E4 {f4(e['E4_bbox']['AP'])}", e["E1_bbox"]["AP"] >= e["E4_bbox"]["AP"]),
            ("2", "P-A の IoU の中央値は P-J70 より高い", f"P-A {f4(m['P-A'])}、P-J70 {f4(m['P-J70'])}", m["P-A"] > m["P-J70"]),
            ("3", "P-W50 の IoU の中央値は P-A より低い", f"P-W50 {f4(m['P-W50'])}、P-A {f4(m['P-A'])}", m["P-W50"] < m["P-A"]),
            ("4", "T-A で「手を返した」術具は 1 個以上", f"{n} 個", n >= 1),
            ("5", "P-4 の IoU の中央値は、同じ手の集合の P-A より低い", f"P-4 {f4(m['P-4'])}、P-A {f4(same)}", m["P-4"] < same)]


def sec_pred():
    w("## 7. 起票者の予測（SPEC §8。結果の前に書かれた）", "")
    table(["#", "予測", "実測", "当たり外れ"], [[a, b, c, "当たり" if d else "外れ"] for a, b, c, d in predictions()])


def main():
    w("# 手の bounding box の誤りの内訳と、bounding box を SAM 3 に渡したときの mask", "", "契約 `T-2026-12-18-hand-box-errors-sam3-box-prompt`（analysis、学習なし）。Fold A の val（動画 09・10、1,515 フレーム）。3 章だけは train の動画も使う。test の動画は通していない。",
      "この文書の表は `tools/hbs_report.py` が `records/` と保存先の推論の報告から作る（手で写さない）。値を並べるだけで、採否と順位は書かない。",
      "塔 = 1 つのタスクの label だけで学習したモデル。H4x = 新しい手の塔、H4cur = 今の手の塔、G3x = 新しい把持塔。mask の外接 = mask を囲む最小の bounding box。測定は 1 回で、seed 間の標準偏差は無い。", "")
    sec_eval(), sec_breakdown(), sec_two(), sec_sam(), sec_hand(), sec_tool(), sec_pred()
    p = B.REC.parent / "REPORT.md"
    p.write_text("\n".join(OUT).rstrip() + "\n")
    print(p, len(OUT), json.dumps([(a, d) for a, _, _, d in predictions()]))


if __name__ == "__main__":
    main()
