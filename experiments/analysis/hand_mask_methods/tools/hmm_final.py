"""終わりの検査（完了判定 j・k）。標準ライブラリだけで動く（bengio では保存先の写しから動かす）。GPU は使わない。

    compare <開始時の場所> <終了時の場所>    $P/start/state.sh が控えた一覧（経路・大きさ・更新時刻、中身の hash）を比べ、増えた・消えた・変わったファイルを出す
    count <場所>                             ファイルの数（対照: 一時ファイルを 1 つ足して数え、消す）
    secrets [<場所> ...]                     秘匿の形をした文字列の検査。値は出さず、種類とファイルと行だけを出す（対照: 偽の文字列を一時ファイルに置いて検出し、消す）"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
PROJ = TOOLS.parents[3]
TASK = "T-2026-12-18-hand-mask-methods-two-hosts"
TEXT = {".md", ".yaml", ".yml", ".json", ".jsonl", ".txt", ".py", ".sh", ".log", ".csv", ".patch"}


def cmd_compare(a, b):
    a, b, res = Path(a), Path(b), {}
    for k in ("data", "store", "experiments"):
        x, y = ({ln.rsplit(" ", 2)[0]: ln for ln in (d / f"{k}.stat").read_text(errors="surrogateescape").splitlines()} for d in (a, b))
        new = sorted(set(y) - set(x))
        own = [p for p in new if p.startswith("experiments/analysis/hand_mask_methods/")]
        res[k] = {"start": len(x), "end": len(y), "added_by_this_task": len(own), "added_other": [p for p in new if p not in own], "removed": sorted(set(x) - set(y)), "changed": sorted(p for p in set(x) & set(y) if x[p] != y[p])}
    for f in sorted(a.glob("tree_*.txt")):
        res[f.stem] = "同じ" if (b / f.name).exists() and f.read_bytes() == (b / f.name).read_bytes() else "違う"
    print(json.dumps(res, ensure_ascii=False, indent=1))


def cmd_count(root):
    n = lambda: sum(p.is_file() for p in Path(root).rglob("*"))  # noqa: E731
    f = Path(root) / "hmm_final_control.tmp"
    c = {"files": n()}
    f.write_text("x\n")
    c["with_one_added"] = n()
    f.unlink()
    c["after_removed"] = n()
    print(json.dumps(c))


def cmd_secrets(*roots):
    sys.path.insert(0, str(PROJ / "experiments/analysis/hand_box_sam3_probe/tools"))
    import hbs_final as F
    roots = [Path(r) for r in roots] or [TOOLS.parent, PROJ / "tasks" / TASK, PROJ / f"tasks/inbox.d/{TASK}.md", PROJ / "README.md", PROJ / "docs/experiment_log.md"]
    fs = sorted({p for r in roots for p in (r.rglob("*") if r.is_dir() else [r]) if p.is_file() and p.suffix in TEXT and "__pycache__" not in p.parts})
    n, hits = F.scan(fs)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("x\nfake hf_" + "A1b2C3d4" * 4 + "\n")
    q = Path(f.name)
    _, ch = F.scan([q])
    q.unlink()
    print(json.dumps({"files": n, "hits": hits, "control_hits": len(ch), "control_kinds": [h["kind"] for h in ch], "control_file_removed": not q.exists()}, ensure_ascii=False))


if __name__ == "__main__":
    {"compare": cmd_compare, "count": cmd_count, "secrets": cmd_secrets}[sys.argv[1]](*sys.argv[2:])
