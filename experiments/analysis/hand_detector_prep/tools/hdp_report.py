"""records/ の JSON から REPORT.md を書く。数は記録から読む（文章の中の版・URL・設定の項目だけは、ここに直に書く）。GPU は使わない。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402

GIB = 2**30
MODELS = ["rfdetr", "dfine", "reldetr", "dino"]
NAME = {"rfdetr": "RF-DETR", "dfine": "D-FINE", "reldetr": "Relation-DETR", "dino": "DINO"}
L = []


def w(*s):
    L.extend(s)


def table(head, rows):
    w("", "| " + " | ".join(head) + " |", "|" + "---|" * len(head))
    for r in rows:
        w("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in r) + " |")
    w("")


def n(x):
    return f"{x:,}"


def gib(b):
    return f"{b / GIB:.2f}"


PHASE_DIRS = {"egosurgery_phase": "data/annotations/egosurgery_phase", "raw": "data/raw/OpenSurgery_Dataset/05_egosurgery_hts/egosurgery_tool_bbox/annotations/phase"}


def sec_videos():
    d = C.load(C.REC / "videos_16_22.json")
    w("## 2. 調査 1: 動画 16〜22 の注釈", "", "**動画 16〜22 の手の mask・手の bounding box・持たれた術具の mask・術具の mask・術具の bounding box は、探した範囲に 1 件も無い。** 在るのは画像、工程の CSV、視線の CSV、工程塔の特徴である。", "",
      "方法 1 はファイルとフォルダの名前、方法 2 はファイルを開いて中のフレームの名前（COCO 形式は `images` の file_name）を数える。", "", "### 2.1 探した場所")
    table(["場所", "ファイル", "画像（中は開かない）", "開けた", "開けない", "COCO 形式", "COCO 形式に出る動画"],
          [[s["what"], n(s["n_files"]), n(s["n_image_files"]), n(s["n_opened"]), n(s["n_unopened"]), n(s["n_coco_files"]), f"{s['videos_in_coco_files'][0]}〜{s['videos_in_coco_files'][-1]}（{len(s['videos_in_coco_files'])} 本）" if s["videos_in_coco_files"] else "—"] for s in d["scans"].values()])
    s = d["scans"]["data"]
    w("開けないファイルの中に注釈が在る可能性は、この調査では否定できない。`data/` の開けない " + str(s["n_unopened"]) + " 件は " + "、".join(f"{k} {v} 件" for k, v in s["unopened_by_reason"].items()) + "（場所: " + "、".join(f"`{p}` {k}" for p, k in s["unopened_by_place_top20"]) + "）。"
      "保存先と repo のほかの場所の内訳は `records/videos_16_22.json` の `unopened_by_reason`・`unopened_by_place_top20`。", "", "### 2.2 動画ごとに見つかったもの（`data/`）")
    rows = []
    for v, r in d["videos"].items():
        c = {}      # method2_content の一覧は上位 24 件で切れているので、工程の CSV はここで直接数える
        for where, d0 in PHASE_DIRS.items():
            k = [sum(1 for _ in q.open()) - 1 for q in sorted((C.PROJ / d0).glob(f"{v}_*.csv"))]
            if k:
                c[where] = k
        im = sum(f["files"] for f in r["method1_names"]["data"]["files"] if f["kind"] == "画像")
        gaze = sum(f["files"] for f in r["method1_names"]["data"]["files"] if f["dir"] == "data/raw/gaze")
        rows.append([v, n(im), *(f"{len(c[k])} 本・{n(sum(c[k]))} 行" if k in c else "0" for k in ("egosurgery_phase", "raw")), gaze, "無し", "無し", "無し"])
    table(["動画", "画像", "工程の CSV（`data/annotations/egosurgery_phase`）", "工程の CSV（`data/raw/…/annotations/phase`）", "視線の CSV", "手（mask・bounding box）", "把持", "術具（mask・bounding box）"], rows)
    w("画像は `data/raw/ego/other(17~21)/`。17〜21 の工程の行の数は、画像の数と同じである。",
      "`data/raw/OpenSurgery_Dataset/README.md` も「動画 16〜22 は … セグメンテーションは存在しない」と書いている。`docs/hts_phase_tool_annotation_stats.md` 0.2 節の「動画 17〜21 は含まない」は今の状態と合う。"
      "手の bounding box が見つからなかったので、「人が描いたものか mask の外接か」の見分けは対象が無い。", "", "### 2.3 対照")
    k = d["controls"]
    table(["対照", "結果"], [["動画 01 の手", f"COCO 形式 {k['動画 01 の手（方法 2 の COCO のファイル数）']} ファイル、名前 {n(k['動画 01（方法 1 の名前のファイル数）'])} ファイル"],
                          ["動画 17〜21 の工程（方法 1 / 方法 2）", "、".join(f"{v}: {x['方法 1']}/{x['方法 2']}" for v, x in k["動画 17〜21 の工程の CSV"].items())],
                          ["動画 99（方法 1 / 方法 2）", "、".join(f"{q}: {x['方法 1']}/{x['方法 2']}" for q, x in k["動画 99（存在しない番号）"].items()) + "。0 でないものは、SAM 3 の例の画像 `assets/videos/0001/99.jpg` と、`scripts/analysis/hts_denominator.py`・`tests/test_joint_dataset.py` の中の文字列"]])


def sec_extra():
    d = C.load(C.REC / "extra_frames.json")
    ty = d["types"]
    w("## 3. 調査 1: extra のフレーム", "")
    jp = {"hand_seg": "手の mask", "hand_tool_seg": "把持の mask", "tool_seg": "術具の mask"}
    table(["種類", "フレーム", "個数", "clip", "train の動画", "val の動画", "test の動画", "画像が在るフレーム", "動画 16〜22", "分割との共通", "分割を extra として入れたときの共通"],
          [[jp[k], n(t["frames"]), n(t["anns"]), t["n_clips"], *(f"{n(t['by_part'][p]['frames'])} 枚・{n(t['by_part'][p]['anns'])} 個" for p in ("train", "val", "test")), n(t["frames_with_image_file"]["いずれか"]), len(t["videos_16_to_22"]),
            t["control_common_with_tool_split"], f"{n(t['control_split_put_in_as_extra']['common'])}/{n(t['control_split_put_in_as_extra']['put_in'])}"] for k, t in ty.items()])
    w("画像は `data/raw/OpenSurgery_Dataset/01_frames/initial_videos` と `data/raw/EgoSurgery_HTS2/images` に在る（`data/raw/ego` には無い）。", "", "### 3.1 動画ごと（フレーム・個数）")
    vs = sorted({v for t in ty.values() for v in t["by_video"]})
    table(["動画", "分割", *jp.values()], [[v, C.PART_OF[v], *(f"{n(ty[k]['by_video'][v]['frames'])}・{n(ty[k]['by_video'][v]['anns'])}" if v in ty[k]["by_video"] else "0" for k in jp)] for v in vs])
    w("### 3.2 clip ごと（フレーム・個数）")
    cs = sorted({c for t in ty.values() for c in t["clips"]})
    table(["clip", "分割", *jp.values()], [[c, C.PART_OF[C.video(c)], *(f"{n(ty[k]['clips'][c]['frames'])}・{n(ty[k]['clips'][c]['anns'])}" if c in ty[k]["clips"] else "0" for k in jp)] for c in cs])
    w("### 3.3 train の動画のクラス別の個数", "")
    for k in jp:
        w(f"- {jp[k]}: " + "、".join(f"{c} {n(x)}" for c, x in ty[k]["train_videos_per_class"].items()))
    w("", "### 3.4 同じ clip の分割のフレームとの、番号の差の最小値（train の動画）")
    table(["種類", "数えたフレーム", "最小・四分位・最大", "1", "2", "3〜5", "6〜10", "11〜30", "31〜", "分割のフレームが無い clip"],
          [[jp[k], n(g["n"]), "・".join(f"{x:g}" for x in g["min_q1_med_q3_max"]), *(n(g["hist"].get(h, 0)) for h in ("1", "2", "3-5", "6-10", "11-30", "31-")), "、".join(f"{c}（{x} 枚）" for c, x in g["frames_in_clips_without_split_frames"].items())]
           for k, g in ((k, ty[k]["frame_number_gap_to_tool_split_same_clip_train_videos"]) for k in jp)])
    h = d["human_hand_boxes"]
    m, b = h["00_master_annotations/annotations_raw/*/annotations.json"], h["egosurgery_tool_bbox/annotations/bbox/by_video/hands/*/annotations.json"]
    q = d["iou_with_hand_seg"]["extra（train の動画）master"]
    w("### 3.5 extra のフレームの、人が描いた手の bounding box", "",
      f"**在る。** `data/raw/OpenSurgery_Dataset/` の `00_master_annotations/annotations_raw/*/annotations.json` は、手だけの注釈（train・val）{n(m['gt_train_val_frames'])} フレームと全行が一致し（{n(m['gt_frames_identical_rows'])}/{n(m['gt_frames_found'])}）、"
      f"extra の {n(m['extra_frames_with_hand'])} フレーム・{n(m['extra_hands'])} 個の手を含む（train の動画 {n(m['extra_by_part']['train']['frames_with_hand'])} 枚・{n(m['extra_by_part']['train']['hands'])} 個）。"
      f"mask の外接ではない: 外接と同じ bounding box は train の動画の {n(q['hand_seg_hands'])} 個のうち {q['identical_box']} 個、対応した {n(q['matched'])} 個の IoU の中央値は {q['iou_median']:.4f}、クラスの一致は {n(q['class_agree'])} 個。", "",
      f"`egosurgery_tool_bbox/annotations/bbox/by_video/hands/` にも extra の手が在るが、手だけの注釈と全行が一致するのは {n(b['gt_frames_identical_rows'])}/{n(b['gt_frames_found'])} フレームだけで、使わない（違う理由は調べていない）。", "")


def sec_gt():
    d = C.load(C.REC / "hand_gt_check.json")
    P = d["parts"]
    w("## 4. 調査 2: 手の正解（手だけの注釈）の検査", "")
    ks = ["幅か高さが 0 以下", "画像の外に出る", "同じ画像の中で完全に重なる", "面積が画像の 0.01% 未満"]
    cov = "前の契約と同じ術具の集合（Tool15。G3fb）"
    rows = [["画像", *(n(r["images"]) for r in P.values())], ["行", *(n(r["annotations"]) for r in P.values())], *([c, *(n(r["per_class"][c]) for r in P.values())] for c in C.HANDS.values()),
            *([k, *(str(r["box_checks"][k]["n"]) + ("（" + "、".join(f"`{e[0]}` {e[1]} {e[2]}" for e in r["box_checks"][k]["examples"][:3]) + "）" if r["box_checks"][k]["n"] else "") for r in P.values())] for k in ks),
            ["術具の側に在って手の側に無い画像（手の無いフレーム）", *(r["tool_side_images_not_in_hand_side"] for r in P.values())], ["画像のファイルの実在", *(f"{n(r['image_files_exist'][0])}/{n(r['image_files_exist'][1])}" for r in P.values())],
            ["画像の大きさ", *("、".join(f"{k} {n(v)} 枚" for k, v in r["image_sizes"].items()) for r in P.values())], ["HTS の手との対応（クラスを使わず、IoU 0.5 以上）", *(f"{n(r['hts_match']['matched'])}/{n(r['hts_match']['hts_hands'])}" for r in P.values())],
            ["対応しなかった手（HTS の側 / 手だけの注釈の側）", *(" / ".join(str(x["n"]) for x in r["hts_match"]["unmatched"].values()) for r in P.values())],
            ["手の mask が持っている術具を覆う数（Tool15 の集合）", *(f"{r['hand_mask_covers_tool'][cov]['n_iou_ge50']}/{n(r['hand_mask_covers_tool'][cov]['held_tools'])}" for r in P.values())],
            ["同（hand_tool_seg の術具すべて）", *(f"{r['hand_mask_covers_tool']['hand_tool_seg の持たれた術具すべて']['n_iou_ge50']}/{n(r['hand_mask_covers_tool']['hand_tool_seg の持たれた術具すべて']['held_tools'])}" for r in P.values())],
            ["対照: 幅 0 を足さない写し / 1 個足した写し", *(f"{r['control_zero_width']['足さない写し']} / {r['control_zero_width']['幅 0 を 1 個足した写し']}" for r in P.values())]]
    table(["項目", "train", "val"], rows)
    t = d["test_counts_only"]
    w(f"test は画像 {n(t['images'])} 枚・{n(t['annotations'])} 行（数だけ）。前の契約の val の 38 個は再現した（{d['control_val_cover_equals_previous_contract_38']}）。対応しなかった手と、手が術具を覆う例の一覧は `records/hand_gt_check.json`。", "", "### 4.1 動画ごとのクラス別の数")
    table(["動画", "分割", "フレーム", *C.HANDS.values()], [[v, p, n(x["frames"]), *(n(x.get(c, 0)) for c in C.HANDS.values())] for p, r in P.items() for v, x in r["per_video"].items()])


def sec_consumers():
    d = C.load(C.REC / "misaligned_consumers.json")
    w("## 5. 調査 3: ずれたファイルを読んだ成果", "", "ずれているのは `instances_train.json`・`instances_test.json`、退避先の hand4 の train・test、`data/processed/oracle_handfeature` の train である。**過去の測定はやり直していない。** 値の大きさへの影響は UNKNOWN。", "", "### 5.1 読む道具と設定")
    table(["道具か設定", "読むファイル", "ずれを受けるか", "使った run", "引いている文書"], [[f"`{t['tool']}`", t["reads"], t["affected"], t["used_by"], t["cited_in"]] for t in d["table"]])
    s, r = d["s2_2026_05"], d["s2_2026_05"]["reconstructed"]
    w("### 5.2 run", "", f"- 手の特徴の {d['haux_runs']['n']} run（`experiments/transfer/`）: " + "、".join(f"{k} {v}" for k, v in d["haux_runs"]["by_arm"].items()) + "。学習に train の手を読むので受ける",
      f"- 2026-05 の 19 クラスの学習（S2 の 3 run）: **ずれたファイルを読んでいた。** 当時のファイルは今と別の版（分割が違う）で、残っていない。git の当時の分割（{s['split_in_git_45eae0ad_2026-05-22']['train']} / {s['split_in_git_45eae0ad_2026-05-22']['val']}）を"
      f"番号の併合で復元すると train {n(r['train_images'])} 枚・val {n(r['val_images'])} 枚になり、run の log（batch 4 で 2,407 batch、val 3,745 枚）と合う。今のファイル（{n(s['current_file']['train_images'])}・{n(s['current_file']['val_images'])}）では合わない。"
      f"復元した版では、術具の側の train {n(r['train_tool_images'])} 枚のうち {n(r['train_tool_images_with_hands_of_another_frame'])} 枚に別のフレームの手が付き、{n(r['train_images_only_from_hand_side'])} 枚は手だけの画像だった。当時の崩れの原因がこれかどうかは測っていない（UNKNOWN）",
      f"- 読み先を設定に書いている run の設定は {len(d['run_configs_mentioning'])} 件（S2・S3 の 3 run ずつと、その写し・smoke）。S3 は手を読まないので受けない", "",
      "対照: `build_oracle_handfeature.py` は同じ探し方で見つかり、存在しない名前 `egosurgery_tool_hand9` は " + str(d["controls"]["存在しない名前 egosurgery_tool_hand9 の一致"]) + " 件。", "",
      "### 5.3 `experiments/` の中の、訂正が要る文書（書き換えていない）", "", "契約は起点に在る `experiments/` を書けないので、一覧だけを置く。")
    table(["文書", "訂正が要る点"], [
        ["`experiments/analysis/haux/REPORT.md`", "手の特徴の 18 run。train の手が別のフレームのもの（8,062/9,657 フレーム）。「手は術具に冗長」という読みの根拠を含む"],
        ["`experiments/analysis/delta_convention_2026-07-29/REPORT.md`・`g2_main_2026-07-29/REPORT.md`・`nondeterminism_audit_impact/REPORT.md`・`repro_variance_2026-07-29/REPORT.md`", "上の 18 run の値を引いている"],
        ["`experiments/analysis/frame_signal_audit/REPORT.md`", "18 run の値を引いている。自分の測定は val だけなので受けない"],
        ["`experiments/analysis/annotations_eda/REPORT.md`（3・14・18・22 節）", "train・test の手の集計と、手と術具の接触の統計"],
        ["`experiments/analysis/ptower_attribution/REPORT.md`", "train 側の 5 動画の手の枠の帰属。val は受けない"],
        ["`experiments/analysis/hts_raw_provenance_2026-07-29/REPORT.md`・`hand_tool_consistency.json`", "「2 種類の手の注釈は別の世代の独立した注釈」「座標系が違う」という判定。train・test のずれたファイルで測っていた"]])


def sec_merge():
    a, d = C.load(C.REC / "merge_check_memory.json"), C.load(C.REC / "merge_check_written.json")
    w("## 6. 併合の修正", "", "`scripts/build_tool_hand_coco.py` は、手の側の画像を術具の側の画像にファイル名で対応づける。対応づかない手の画像か重複する名前が在れば何も書かずに止まり、既存のファイルには書き出せない。", "")
    table(["分割", "新しいファイル（`data/annotations/egosurgery_tool_hand/`）", "sha256", "大きさ（B）", "画像", "行", "手の行（手だけの注釈と全行一致）", "画像・術具の注釈・クラスが今のファイルと同じ", "今のファイルと手が違うフレーム", "今のファイルを入れた対照で合わない行"],
          [[p, f"`{Path(r['path']).name}`", f"`{r['sha256']}`", n(r["bytes"]), n(r["images"]), n(r["annotations"]), f"{n(r['hand_rows'])}/{n(r['hand_only_rows'])}（{r['hands_equal_hand_only_all_rows']}）", r["images_equal_placed"] and r["tool_annotations_equal_placed"] and r["categories_equal_placed"],
            n(r["frames_with_different_hands_from_placed"]), n(d["control_placed_file_as_input"][p]["hand_rows_not_in_hand_only"])] for p, r in d["parts"].items()])
    w(f"書き出す前（メモリの中）の確認: {a['pass']}、書き出した後に読み直した確認: {d['pass']}、メモリの中の併合と同じ中身: {all(r['equals_merge_in_memory'] for r in d['parts'].values())}。val は今の `instances_val.json` とバイトまで同じ。", "",
      "今後の使い分け: 術具と手の 19 クラスなら `_handfix` の 3 つ。手だけなら `train.json`・`val.json`・`test.json`。`instances_train.json`・`instances_test.json`・退避先の hand4・`oracle_handfeature` の train は使わない。", "")


SPECS = [
    ("実装と版", "rfdetr 1.13.2（github.com/roboflow/rf-detr、`b2b16ff8`）", "github.com/Peterande/D-FINE、`c09540b2`", "github.com/xiuqhou/Relation-DETR、`b485955c`（v1.0.1）", "mmdet 3.3.0（`.venv`）。本家は github.com/IDEA-Research/DINO、`d84a491d`"),
    ("コードの license", "Apache-2.0", "Apache-2.0", "Apache-2.0", "Apache-2.0（mmdet も本家も）"),
    ("公開の重み（parameter 数）", "N 30.5M、S 32.1M、M 33.7M、**L 33.9M**。A・F・P 7.4〜8.4M、XL 126.4M、2XL 126.9M", "N 4M、S 10M、M 19M、L 31M、**X 62M**（COCO）。S〜X の Objects365 と Objects365→COCO",
     "R50 12・24 epoch、Swin-L 12・24 epoch（COCO）、Focal-L（Objects365 → COCO、1200×2000）、**Focal-L（Objects365、800×1333）**、R50（SA-Det-100k）。公式の表に parameter の数は無い。4 クラスで組み立てて数えると Focal-L 229.9M、Swin-L 218.8M（R50 は UNKNOWN）。1200×2000 の Focal-L は学習が GPU 1 枚に載らない（7.4）", "mmdet: R50 4scale 12 epoch（通常・improved）、**Swin-L 5scale 12 epoch**、36 epoch。本家: R50・Swin-L の 4・5scale 12〜36 epoch。試走した Swin-L 5scale 以外の数は UNKNOWN（表に無い）"),
    ("事前学習のデータ", "公開の L は COCO。その前の段は README に記載なし（backbone は DINOv2）", "COCO（backbone の HGNetv2 の事前学習は設定の `pretrained`。データは UNKNOWN）。Objects365 の版も在る", "試走した Focal-L（800×1333）: ImageNet-22K → Objects365 4 epoch。1200×2000 の重みは、その後に COCO 24 epoch。Swin-L: ImageNet-22K → COCO 12・24 epoch", "Swin-L の ImageNet-22K（384）→ COCO 12 epoch"),
    ("重みの license", "N〜L は Apache-2.0。A・F・P・XL・2XL は PML 1.0（取得していない）", "COCO の重みはコードと同じ Apache-2.0 と読んだ。Objects365 を使った重みは「商用可と見なすべきでない」と README に注記があり、使っていない", "重みだけの記載は無い。repo の license は Apache-2.0", "重みだけの記載は無い。mmdet の license は Apache-2.0。mmdet の 36 epoch は第三者の置き場、本家の重みは Google Drive と百度で、どちらも取得していない"),
    ("取得した重み", "`rf-detr-large-2026.pth`（135,954,129 B、sha256 `0f4e20e1…`、repo.roboflow.com/rfdetr/）", "`dfine_x_coco.pth`（252,128,986 B、`9a82252f…`、github.com/Peterande/storage の dfinev1.0）", "`relation_detr_focalnet_large_lrf_fl4_800_1333_o365_4e.pth`（923,246,536 B、`abf631e9…`）。ほかに `…fl4_1200_2000_o365_4e-coco_2x.pth`（920,747,494 B、`9ff33f7f…`）と `relation_detr_swin_l_800_1333_coco_2x.pth`（876,717,489 B、`bb501e19…`）。どれも同 repo の release v1.0.0",
     "`dino-5scale_swin-l_8xb2-12e_coco_20230228_072924-a654145f.pth`（877,491,712 B、`a654145f…`、download.openmmlab.com/mmdetection/v3.0/dino/）"),
    ("仮想環境", "新しい `.venv-rfdetr`", "新しい `.venv-dfine`", "既存の `.venv-relation-detr`（足していない）", "既存の `.venv`（足していない）"),
    ("入力の大きさ", "正方形に縮める（縦横比は保たない）。既定 704。`resolution` で変えられ、patch_size × num_windows の倍数。(高さ, 幅) の組も可", "640×640 に縮める（縦横比は保たない）。学習は collate が batch ごとに大きさを変える。`eval_spatial_size` と `Resize` の設定で変えられ、32 の倍数", "短辺と長辺の上限で縮める（縦横比を保つ）。試走した構成は 800・1333（1920×1080 → 1333×750）。1200・2000 の設定も在る（→ 2000×1125）。`min_size`・`max_size` と学習の変換で変えられる",
     "短辺と長辺の上限で縮める（縦横比を保つ）。800・1333。1920×1080 → 1333×750。pipeline の `scale` で変えられる"),
    ("左右反転", "学習で p = 0.5。bounding box の label は入れ替えない（keypoint の組だけ設定が在る）。**入れ替えにはコードが要る**（変換を 1 つ差し替える）。augmentation の設定から外せば切れる", "学習で p = 0.5。label は入れ替えない。**コードが要る**（登録した変換を設定に書く）。`ops` から外せば切れる",
     "学習で p = 0.5。label は入れ替えない。**コードが要る**（変換の class を 1 つ足す）。外せば切れる。`strong_album` 系の組は上下反転も含み、上下反転でも左右は入れ替わるので、使うなら同じ処理が要る", "学習で `RandomFlip` prob = 0.5。label は入れ替えない。**コードが要る**（`RandomFlip` の subclass を登録する）。`prob=0` か外せば切れる"),
    ("query と embedding", "query 300。最後の分類 head `class_embed` の入力", "query 300。`decoder.dec_score_head[eval_idx]` の入力", "query 900。`transformer.decoder.class_head[-1]` の入力", "query 900。`bbox_head.cls_branches[num_layers-1]` の入力"),
    ("COCO 形式と評価", "`predict` の出力を書き出し、pycocotools に通した", "`postprocessor` の出力を同じ形で通した。学習中の評価は faster-coco-eval", "model の出力（boxes・labels・scores）を同じ形で通した。公式の `test.py --result` も在る", "`inference_detector` の出力を同じ形で通した。公式の `CocoMetric` も在る"),
    ("seed と複数 GPU", "`train(seed=)`。@RF_MULTI@", "`train.py --seed`。`torchrun`（DDP）", "`main.py --seed`（と `--use-deterministic-algorithms`）。`accelerate launch`", "`randomness = dict(seed=)`。`tools/dist_train.sh`（DDP）"),
]


def sec_models():
    env = C.load(C.REC / "model_envs.json")
    cls = {m: (C.load(p) if (p := C.REC / f"classes_{m}.json").is_file() else None) for m in MODELS}
    t = C.load(C.REC / "trials.json")["models"]
    w("## 7. 調査 4: 手を検出する 4 つのモデル", "", "### 7.1 モデルの表", "", "太字は試走した構成。分からない項目は UNKNOWN と書く。")
    rows = [[k, *(v.replace("@RF_MULTI@", env["rfdetr_multi_gpu"]) for v in vs)] for k, *vs in SPECS]
    rows.insert(7, ["Python・torch・package の数・大きさ", *(f"{env['envs'][m]['python']}・{env['envs'][m]['torch']}・{env['envs'][m]['packages']}・{env['envs'][m]['size']}（一覧 `{env['envs'][m]['freeze']}`）" for m in MODELS)])
    rows.insert(9, ["クラスの数の変え方", *({"rfdetr": "dataset のクラスの数から自動（`num_classes` でも指定できる）", "dfine": "設定の `num_classes`。category_id は 0 始まり", "reldetr": "モデルの設定の `num_classes`。category_id は 0 始まり", "dino": "`bbox_head.num_classes` と dataset の `metainfo`"}[m]
                                           + ("。1・2・4 クラスで組み立てた head の重み: " + "、".join("×".join(map(str, cls[m]["class_head_weight_shape"][k])) for k in ("1", "2", "4")) if cls[m] else "。組み立ての確認は UNKNOWN") for m in MODELS)])
    rows.append(["試走で測った parameter 数・embedding の形", *(f"{n(t[m]['infer']['parameters'])}・{t[m]['infer']['embedding_input_to_class_head']['shape']}" if m in t else "UNKNOWN" for m in MODELS)])
    table(["項目", *(NAME[m] for m in MODELS)], rows)
    w("- 1・2 クラスは、その数で model を組み立てて head の形を見ただけで、学習の反復は回していない", "- `.venv-dfine` には、公式の一覧に無い matplotlib を足し、faster-coco-eval を 1.6.6 に固定した（1.8.1 では D-FINE の評価が落ちる）",
      "- `.venv-dfine` と `.venv-rfdetr`（CUDA 12.8 の torch）は、`LD_LIBRARY_PATH` を外して起動する。andrew の既定（CUDA 12.9）のままでは cuBLAS が落ちる", "")


def sec_trials():
    d = C.load(C.REC / "trials.json")
    t = d["models"]
    w("### 7.2 短い試走（4 クラス、Fold A の train の動画、反復 200 回、GPU 1 枚 = RTX A6000）", "", "**動作の確認であり、性能の測定ではない。** 学習の中身・checkpoint・AP は成果として使わない。")
    PREC = {"rfdetr": "bf16（既定の `amp`）", "dfine": "fp16（設定の `use_amp`）", "dino": "fp32", "reldetr": "fp32", "reldetr_swinl": "fp32"}

    def prec(m):
        return {"fp16": "fp16（`--mixed-precision fp16`）"}.get(t[m]["train"]["amp_arg"], PREC[m])

    cols = [*MODELS, "reldetr_swinl"]

    def row(label, f):
        return [label, *(f(m) if m in t else "UNKNOWN" for m in cols)]

    table(["項目", *({**NAME, "reldetr": "Relation-DETR（Focal-L 800×1333）", "reldetr_swinl": "追加: Relation-DETR（Swin-L）"}[m] for m in cols)], [
        row("落ちずに回った反復", lambda m: t[m]["train"]["backward_calls"]), row("loss が全反復で有限", lambda m: t[m]["train"]["loss_all_finite"]),
        row("batch・数値精度", lambda m: f"{t[m]['train']['batch']}・{prec(m)}"),
        row("学習の入力（backbone に入る形。多い順に 3 つ / 種類）", lambda m: "、".join(list(t[m]["train"]["input_shapes"])[:3]) + f" / {len(t[m]['train']['input_shapes'])} 種類" + ("以上（記録は上位 40 種類まで）" if len(t[m]["train"]["input_shapes"]) == 40 else "")),
        row("GPU メモリの最大: 割り当て / 確保 / GPU 全体の使用（GiB）", lambda m: f"{gib(t[m]['train']['max_memory_allocated_bytes'])} / {gib(t[m]['train']['max_memory_reserved_bytes'])} / {gib(t[m]['train']['device_used_bytes_max'])}"),
        row("対照: 反復 0 回の割り当て / GPU 全体の使用（GiB）", lambda m: f"{gib(t[m]['zero']['max_memory_allocated_bytes'])} / {gib(t[m]['zero']['device_used_bytes_max'])}"),
        row("1 反復の時間: 中央値 / 上位 1 割の境（秒）", lambda m: f"{t[m]['train']['iter_seconds_median']:.3f} / {t[m]['train']['iter_seconds_p90']:.3f}"),
        row("同: 51 回目から最後までの平均（同期あり、秒）", lambda m: f"{t[m]['train']['iter_seconds_mean_between_syncs']:.3f}"),
        row("1 枚あたり（上の平均 ÷ batch、秒）", lambda m: f"{t[m]['train']['iter_seconds_mean_between_syncs'] / t[m]['train']['batch']:.3f}"),
        row("checkpoint（B）", lambda m: "、".join(f"{Path(k).name} {n(v)}" for k, v in t[m]["infer"]["checkpoint_files"].items())),
        row("val の推論", lambda m: f"{n(t[m]['infer']['images'])} 枚・予測 {n(t[m]['infer']['predictions'])} 個"),
        row("推論の 1 フレームの時間: 中央値 / 上位 1 割の境（秒、画像の読み込みを含む、batch 1）", lambda m: f"{t[m]['infer']['seconds_per_frame_median']:.4f} / {t[m]['infer']['seconds_per_frame_p90']:.4f}"),
        row("推論の GPU メモリの最大（割り当て、GiB）", lambda m: gib(t[m]["infer"]["max_memory_allocated_bytes"])),
        row("pycocotools の AP（**性能として読まない**）", lambda m: f"{t[m]['eval_not_performance']['AP']:.4f}"),
        row("対照: 予測の左右の label を入れ替えた AP", lambda m: f"{t[m]['eval_lr_swapped']['AP']:.4f}")])
    w("時間と GPU メモリは 1 回の測定で、batch・入力の大きさ・数値精度がモデルごとに違う。横に並べて速さの優劣とは読まない。反復の時間はデータの読み込み（worker 4）を含む。GPU 全体の使用は反復の区切りで見た値なので、確保の最大を下回ることがある（DINO）。",
      "記録は `records/trials.json`、出力は版管理の外の `" + str(C.P) + "/trial/`。", "", "### 7.3 対照")
    v = d["videos_passed_to_models"]
    fl = {m: C.load(C.REC / f"flip_{m}.json") for m in MODELS}
    table(["対照", "結果"], [["正解を予測として入れる", f"AP {d['control_gt_as_prediction']['AP']:.4f}"], ["正解の左右の label を入れ替えて入れる", f"AP {d['control_gt_lr_swapped']['AP']:.4f}"],
                          ["左右反転（実画像 " + fl["dino"]["image"] + "）。入れ替えあり", "、".join(f"{NAME[m]} {fl[m]['labels_0based']} → {fl[m]['swap_on']['labels']}" for m in MODELS) + "。位置は鏡像と 1 画素以内"],
                          ["同。入れ替えなし", "、".join(f"{NAME[m]} → {fl[m]['swap_off']['labels']}" for m in MODELS)], ["自分の左手の bounding box", "反転後の位置で自分の右手の label になる（4 モデルとも " + str(all(f["pass"] for f in fl.values())) + "）"],
                          ["モデルに通した動画", f"{v['videos']}。test との共通 {len(v['common_with_test'])}、04 を足すと {len(v['control_with_04_added'])}。道具は 04 のフレームを渡すと止まる（{v['guard_stops_on_04']}）"]])
    w("label は 0 = 自分の左手、1 = 自分の右手、2 = 他者の左手、3 = 他者の右手。", "")
    f = C.load(C.REC / "trial_reldetr_focal.json")
    w("### 7.4 Relation-DETR の構成の決め方", "", "parameter の数が最大の公開の構成は Focal-L で、入力の大きさが 2 つ在る。1200×2000 は、batch と数値精度を下げても GPU メモリが足りなかったので、SPEC 0.2 節の規則に従い、次の Focal-L（800×1333）を 7.2 の試走に使った。"
      "800×1333 も batch 2 では足りず、batch 1 で回った。")
    table(["入力", "batch", "数値精度", "結果", "表示"], [[r["input"], r["batch"], r["precision"], r["result"], r["message"]] for r in f["oom"]])
    w("Swin-L（COCO 24 epoch、800×1333）は、Focal-L（800×1333）の公開の重みを見落として先に試走したもので、batch 2 で回った。比べる材料として 7.2 の表の右端に残す。", "")


def main():
    w("# REPORT — 手を検出するモデルの実験の前の修正と調査", "", f"契約 `{C.TASK}`（impl、andrew、学習なし）。`tools/hdp_report.py` が `records/` から作る。判定と逸脱は `tasks/{C.TASK}/RESULT.md`、命令と出力は同じ場所の `audit.md`。", "",
      "## 1. 要点", "", "- 術具と手を合わせた注釈のずれを直し、`instances_{train,val,test}_handfix.json` を作った。手は手だけの注釈と全行で一致する（6 章）", "- 動画 16〜22 の手・把持・術具の注釈は、`data/`・保存先・repo のどこにも見つからなかった（2 章）",
      "- extra のうち train の動画は、手の mask 2,986 フレーム・7,897 個。人が描いた手の bounding box も同じフレームに在る（3 章）", "- 手の正解は、幅 0 の bounding box 1 個を除いて異常が無い（4 章）", "- ずれた手で学習した run は、手の特徴の 18 run と、2026-05 の 19 クラスの 3 run（5 章）",
      "- RF-DETR・D-FINE・Relation-DETR・DINO は、4 つとも andrew で試走が回った（Relation-DETR の Focal-L は、1200×2000 では載らず 800×1333・batch 1）。標準の左右反転は、どれも左右の label を入れ替えない（7 章）", "")
    for f in (sec_videos, sec_extra, sec_gt, sec_consumers, sec_merge, sec_models, sec_trials):
        f()
    (C.OUT / "REPORT.md").write_text("\n".join(L).rstrip() + "\n", encoding="utf-8")
    print(len(L), "行")


if __name__ == "__main__":
    main()
