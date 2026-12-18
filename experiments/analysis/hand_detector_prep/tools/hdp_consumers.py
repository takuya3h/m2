"""調査 3（SPEC §5、完了判定 e）: ずれたファイルを読む道具と設定、それを使った成果の一覧。本体の .venv。GPU は使わない。読み取りだけ。
分類（読むファイル・ずれを受けるか・結果を引く文書）は、道具を開いて読んだ結果を CURATED に書いたもの。機械の探索で見つかったものが CURATED に無ければ止まる。"""
from __future__ import annotations

import collections
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402

PAT = r"egosurgery_tool_hand|egosurgery_tool/hand|egosurgery_hand4|oracle_handfeature|oraclehand"
EXT = ("*.py", "*.sh", "*.yaml", "*.yml", "*.toml", "*.cfg", "*.ipynb", "Makefile")
SKIP = {".git", "data", "third_party", "wandb", "node_modules", "__pycache__", "archive"}
# 道具か設定: (読むファイル, ずれを受けるか, 使った成果, 引いている文書)
M19, H4, OH, HO = "instances_*.json（19 クラス）", "hand4", "oracle_handfeature", "手だけの train/val/test.json"
EDA = "docs/phase_tool_annotation_stats.md（手の出所の違いを注記済み）、experiments/analysis/annotations_eda/REPORT.md、docs/experiment_log.md 2026-06-20"
CURATED = {
    "scripts/build_tool_hand_coco.py": (f"{HO}（入力）→ {M19}（出力）", "作る側。train と test の手がずれる", "下の各行", "—"),
    "scripts/build_hand_coco.py": (f"{M19} → {H4}", "受ける（train・test）", "hand4 を学習に使った run は 0 件", "docs/history/README_log_2026-05_to_2026-08.md 2026-07-31"),
    "scripts/build_oracle_handfeature.py": (f"{M19} → {OH}", "受ける（train・test）", "haux の 18 run", "docs/experiment_log.md 2026-07-01〜02"),
    "scripts/train_haux.py": (OH, "受ける（学習に train、評価は val）", "haux の 18 run（experiments/transfer/haux_hand_*）", "experiments/analysis/haux/REPORT.md ほか（haux_citations）"),
    "scripts/run_haux_oracle_gate.sh": (OH, "受ける（train_haux.py を呼ぶ）", "haux の 18 run", "同上"),
    "scripts/ptower_attribution.py": (M19, "受ける（train 側の 5 動画の手の枠）。val 09・10 は受けない", "学習の run は 0。帰属の図と表 1 組", "experiments/analysis/ptower_attribution/REPORT.md、docs/experiment_log.md（T-2026-10-04-ptower-attribution-val）"),
    "scripts/run_s2.sh": (M19, "受ける（学習に train）。無ければ併合の script を呼ぶ", "S2 の 3 run（2026-05。今の版ではない）", "docs/experiment_log.md 2026-05-23 [S2]"),
    "configs/stage/s2_hand.yaml": (M19, "受ける（学習に train）", "S2 の 3 run（2026-05。今の版ではない）", "docs/experiment_log.md 2026-05-23 [S2]"),
    "configs/stage/s2_hand_independent.yaml": (H4, "受ける（学習に train）。今は読み先のファイルが無い（退避済み）", "run は 0 件", "—"),
    "configs/stage/s3_phase_frame.yaml": (M19, "受けない（S3 の学習は工程の CSV と画像だけを読む。この欄は画像の数を記録に書くのに使う）", "S3 の 3 run（2026-05）", "docs/experiment_log.md 2026-05-23 [S3]"),
    "scripts/analyze_annotations_eda.py": (M19, "受ける（train の手）", "集計 1 組", EDA),
    "scripts/analyze_annotations_advanced.py": (M19, "受ける（train の手）", "集計 1 組", EDA),
    "scripts/analyze_annotations_extra.py": (M19, "受ける（train・test の手。手と術具の接触の統計を含む）", "集計 1 組", EDA),
    "scripts/diag_hand_coord_mismatch.py": (H4, "受ける（train・test）。「2 種の手は座標系が違う」の根拠になった", "診断 1 件", "experiments/analysis/hts_raw_provenance_2026-07-29/REPORT.md、docs/experiment_log.md 2026-07-29"),
    "scripts/diag_hand_tool_consistency.py": (f"{M19}、{H4}", "受ける（train・test）。「術具と整合するのは raw02」の根拠になった", "診断 1 件", "同上"),
    "scripts/audit_l0b_raw_provenance.py": (H4, "受ける（幾何の一致 C8）。件数は受けない", "監査 1 件", "同上"),
    "scripts/audit_l0_hts_acceptance.py": (f"{H4}、{M19}", "受けない（件数・クラス・mask の型だけを見る）", "監査（2026-07-29、2026-08-30）", "experiments/analysis/hts_candidate_acceptance/REPORT.md"),
    "scripts/audit_tool_class_distribution.py": (HO, "受けない（手だけの注釈を読む）", "監査 1 件", "experiments/audit/tool_class_distribution_2026-07-31/REPORT.md"),
    "scripts/audit_hts_coverage_export.py": (HO, "受けない（手だけの注釈のファイル名だけ）", "監査 1 件", "experiments/analysis/hts_coverage_2026-07-30/REPORT.md"),
    "scripts/audit_hts_vs_tool_phase.py": (HO, "受けない（該当する行は comment の中）", "監査 1 件", "同上"),
    "docs/analysis_scripts/phase_tool_annotation_stats.py": (f"{M19}、{HO}", "受けない（手の集計は HTS の側。19 クラス版は、ずれの割合を測るために読む）", "集計 1 組", "docs/phase_tool_annotation_stats.md"),
    "experiments/analysis/dataset_eda/analyze.py": (HO, "受けない（手だけの注釈を読む）", "集計 1 組", "experiments/analysis/dataset_eda/"),
    "experiments/analysis/frame_signal_audit/tools/time_alignment_check.py": (f"{M19}、{OH}", "受けない（val だけを読む）", "監査 1 件", "experiments/analysis/frame_signal_audit/REPORT.md"),
    "experiments/analysis/hand_box_sam3_probe/tools/hbs_boxes.py": (f"{M19}、{HO}", "受ける（ずれを見つけた測定そのもの）", "前の契約", "tasks/T-2026-12-18-hand-box-errors-sam3-box-prompt/RESULT.md 3.4 節"),
    "experiments/analysis/hand_box_sam3_probe/tools/hbs_common.py": (f"{M19}、{H4}", "受ける（ずれを見つけた測定そのもの）", "前の契約", "同上"),
    "experiments/analysis/hand_box_sam3_probe/tools/hbs_hand4check.py": (f"{M19}、{H4}", "受ける（ずれを見つけた測定そのもの）", "前の契約", "同上"),
    "experiments/analysis/hts_candidate_acceptance/apply_criteria.py": (f"{M19}、{H4}、{HO}", "受けない（件数・クラス・mask の型だけ）", "監査 1 件", "experiments/analysis/hts_candidate_acceptance/REPORT.md"),
    "experiments/analysis/hts_candidate_acceptance/hand_count.py": (f"{M19}、{H4}、{HO}", "受けない（件数だけ）", "監査 1 件", "同上"),
    "experiments/analysis/hts_candidate_acceptance/make_outputs.py": ("置き場の名前だけ", "受けない", "監査 1 件", "同上"),
}


def find(pat, roots=(".",)):
    """名前か内容で、道具と設定のファイルを探す（追跡の有無を問わない）。"""
    args = ["grep", "-rlIE", pat, *roots, *[f"--include={e}" for e in EXT], *[f"--exclude-dir={d}" for d in SKIP], "--exclude-dir=.venv*"]
    r = subprocess.run(args, cwd=C.PROJ, capture_output=True, text=True, check=False)
    if r.returncode > 1:
        raise RuntimeError(r.stderr)
    return sorted(x.removeprefix("./") for x in r.stdout.split())


def s2_reconstruction():
    """2026-05 の S2 の学習が読んだファイルを、学習のログの反復の数と、git に残る当時の分割から復元する。"""
    out = {"runs": {}}
    for d in sorted((C.PROJ / "experiments/phase0/_prior_no_eval_recipe").glob("s2_00*")):
        log = next(d.glob("2*/*.log")).read_text()
        tr = int(re.search(r"Epoch\(train\) +\[1\]\[ *\d+/(\d+)\]", log).group(1))
        va = int(re.search(r"Epoch\(val\) +\[1\]\[ *\d+/(\d+)\]", log).group(1))
        out["runs"][d.name] = {"config_ann_file": re.search(r"ann_file: (\S+instances_train.json)", (d / "config.yaml").read_text()).group(1), "log_dir": next(d.glob("2*/*.log")).parent.name,
                               "train_batches_of_4": tr, "train_images_from_batches": [4 * (tr - 1) + 1, 4 * tr], "val_images": va, "git_commit": (d / "git_commit.txt").read_text().strip()}
    sp = {k: subprocess.run(["git", "--no-pager", "show", f"45eae0ad:data/splits/ego_{k}.txt"], cwd=C.PROJ, capture_output=True, text=True, check=True).stdout.split() for k in ("train", "val")}
    tool = {i["id"]: C.stem(i["file_name"]) for i in C.load(C.TOOL / "instances_train.json")["images"]}
    hand = {p: {i["id"]: C.stem(i["file_name"]) for i in C.load(C.TOOL_HAND / f"{p}.json")["images"]} for p in ("train", "val")}
    tr = {i: s for i, s in tool.items() if C.video(s) in sp["train"]}
    va = {i: s for i, s in tool.items() if C.video(s) in sp["val"]}
    out["split_in_git_45eae0ad_2026-05-22"] = sp
    out["reconstructed"] = {"rule": "当時の分割の術具の側の画像と、手だけの注釈の画像を、番号で併合した（scripts/build_tool_hand_coco.py の最初の版と同じ規則）",
                            "train_images": len(set(tr) | set(hand["train"])), "val_images": len(set(va) | set(hand["val"])),
                            "train_tool_images": len(tr), "train_tool_images_with_hands_of_another_frame": sum(hand["train"].get(i) != s for i, s in tr.items()),
                            "train_images_only_from_hand_side": len(set(hand["train"]) - set(tr)), "val_tool_images_without_hands": len(set(va) - set(hand["val"])), "val_images_only_from_hand_side": len(set(hand["val"]) - set(va))}
    r = out["reconstructed"]
    out["current_file"] = {"train_images": len(tool), "val_images": len(hand["val"])}
    out["reconstruction_matches_logs"] = all(a["train_images_from_batches"][0] <= r["train_images"] <= a["train_images_from_batches"][1] and a["val_images"] == r["val_images"] for a in out["runs"].values())
    out["current_file_matches_logs"] = all(a["train_images_from_batches"][0] <= len(tool) <= a["train_images_from_batches"][1] for a in out["runs"].values())
    return out


def main():
    hit = [p for p in find(PAT) if not p.startswith(("tasks/", "outputs/", "experiments/phase0/", "experiments/transfer/", C.rel(C.OUT)))]
    runs_cfg = [p for p in find(PAT, ("outputs", "experiments/phase0", "experiments/transfer", "experiments/baselines", "experiments/final", "experiments/ablations")) if p.endswith("config.yaml")]
    new = {"scripts/build_tool_hand_coco.py"} | {p for p in hit if p.startswith("tests/")}
    missing = [p for p in hit if p not in CURATED and p not in new]
    stale = [p for p in CURATED if p not in hit]
    if missing or stale:
        raise SystemExit(f"表と探索が合わない: 表に無い {missing}、見つからない {stale}")
    haux = sorted(p.name for p in (C.PROJ / "experiments/transfer").glob("haux_*"))
    by = collections.Counter(re.sub(r"_\d{3}_haux.*", "", n) for n in haux)
    cite = subprocess.run(["git", "--no-pager", "grep", "-lE", "haux", "--", "*.md", "runindex/*.csv", ":!tasks/T-2026-12-18*", ":!docs/adam-preserve*", ":!context/auto"], cwd=C.PROJ, capture_output=True, text=True, check=True).stdout.split()
    store = [p for p in find(PAT, (str(C.S),)) if "hand_detector_prep" not in p]
    res = {"task_id": C.TASK, "pattern": PAT, "extensions": EXT,
           "table": [{"tool": k, "reads": v[0], "affected": v[1], "used_by": v[2], "cited_in": v[3]} for k, v in CURATED.items()],
           "run_configs_mentioning": runs_cfg, "haux_runs": {"n": len(haux), "by_arm": dict(by), "dirs": haux}, "haux_citations": cite, "stage2pilot_store_files": store,
           "s2_2026_05": s2_reconstruction(),
           "controls": {"build_oracle_handfeature.py が見つかる": "scripts/build_oracle_handfeature.py" in hit,
                        "存在しない名前 egosurgery_tool_hand9 の一致": len(find(r"egosurgery_tool_hand9|oracle_handfeature_zzz", ("scripts", "src", "configs", "docs", "tests", "tools")))}}
    C.write_json(C.REC / "misaligned_consumers.json", res)
    print("道具と設定", len(hit), "run の設定", len(runs_cfg), "haux", len(haux), dict(by), "引く文書", len(cite), "保存先", store)
    print(res["controls"], {k: v for k, v in res["s2_2026_05"].items()})


if __name__ == "__main__":
    main()
