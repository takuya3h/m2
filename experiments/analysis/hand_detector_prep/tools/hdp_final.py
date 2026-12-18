"""終わりの検査（完了判定 l・n）。本体の .venv。GPU は使わない。

    stat      開始時に控えた一覧（経路・大きさ・更新時刻）と今を比べ、増えた・消えた・変わったファイルを出す
    docs      訂正の前の版（起点の commit）と今の文書で、直したファイルの名前が出る数を比べる
    secrets   秘匿の形をした文字列の検査。値は出さず、種類とファイルと行だけを出す（対照: 偽の文字列を一時ファイルに置いて検出し、消す）"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402

sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_box_sam3_probe/tools"))
import hbs_final as F  # noqa: E402

BASE = "e379dbf5cca0b060b3cf067195da7692215455cc"
EXPECT_NEW = {f"data/annotations/egosurgery_tool_hand/instances_{s}_handfix.json" for s in ("train", "val", "test")}


def listing(args):
    out = subprocess.run(["find", *args, "(", "-type", "f", "-o", "-type", "l", ")", "-printf", "%p\\t%s\\t%T@\\n"], cwd=C.PROJ, capture_output=True, text=True, check=True).stdout
    return {ln.split("\t")[0]: ln for ln in out.splitlines()}      # __pycache__ は開始時の一覧に入っていないので cmd_stat で除く


def cmd_stat():
    res = {}
    for k, args in {"data": ["data"], "experiments": ["experiments", "-path", str(C.OUT.relative_to(C.PROJ)), "-prune", "-o"], "third_party": ["third_party"], "store": [str(C.S), "-path", str(C.P), "-prune", "-o"]}.items():
        a = {ln.split("\t")[0]: ln for ln in (C.P / f"start/a9_stat_{k}.txt").read_text().splitlines()}
        b = {p: ln for p, ln in listing(args).items() if k == "store" or "__pycache__" not in p}
        res[k] = {"start": len(a), "end": len(b), "added": sorted(set(b) - set(a)), "removed": sorted(set(a) - set(b)), "changed": sorted(p for p in set(a) & set(b) if a[p] != b[p])}
    res["data_only_three_new_files"] = set(res["data"]["added"]) == EXPECT_NEW and not res["data"]["removed"] and not res["data"]["changed"]
    print(json.dumps(res, ensure_ascii=False, indent=1))


def cmd_docs():
    for f in ("docs/experiment_log.md", "README.md", "docs/hts_phase_tool_annotation_stats.md", "scripts/build_tool_hand_coco.py"):
        old = subprocess.run(["git", "--no-pager", "show", f"{BASE}:{f}"], cwd=C.PROJ, capture_output=True, text=True, check=True).stdout
        new = (C.PROJ / f).read_text()
        print(f, {k: [old.count(k), new.count(k)] for k in ("_handfix", C.TASK)}, "（起点, 今）")


def cmd_secrets():
    roots = [C.OUT, C.PROJ / "tasks" / C.TASK, C.P / "logs", C.P / "start", C.P / "end", C.P / "survey", C.P / "trial"]
    fs = [p for r in roots if r.exists() for p in sorted(r.rglob("*")) if p.is_file() and "__pycache__" not in p.parts and p.suffix in {".md", ".yaml", ".yml", ".json", ".jsonl", ".txt", ".py", ".sh", ".log", ".csv"}]
    git = subprocess.run(["git", "--no-pager", "diff", "--name-only", BASE], cwd=C.PROJ, capture_output=True, text=True, check=True).stdout.split()
    fs += [C.PROJ / f"tasks/inbox.d/{C.TASK}.md", *(C.PROJ / g for g in git)]
    n, hits = F.scan(sorted(set(fs)))
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("x\nfake hf_" + "A1b2C3d4" * 4 + "\n")
    q = Path(f.name)
    _, ch = F.scan([q])
    q.unlink()
    print(json.dumps({"files": n, "hits": hits, "control_hits": len(ch), "control_kinds": [h["kind"] for h in ch], "control_file_removed": not q.exists()}, ensure_ascii=False))


if __name__ == "__main__":
    {"stat": cmd_stat, "docs": cmd_docs, "secrets": cmd_secrets}[sys.argv[1]]()
