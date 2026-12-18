"""終わりの検査（完了判定 m・n）。本体の .venv。

    videos   各段で通した動画の集合と test の動画の共通（対照: test の動画を 1 本足す）
    secrets  秘匿の形をした文字列の検査。値は出さず、種類とファイルと行だけを出す（対照: 偽の文字列を一時ファイルに置いて検出し、消す）
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hbs_common as B  # noqa: E402

PAT = {"hf": r"hf_[A-Za-z0-9]{20,}", "github": r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})", "notion": r"(ntn_[A-Za-z0-9]{20,}|secret_[A-Za-z0-9]{30,})",
       "openai_anthropic": r"(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20,}", "aws": r"AKIA[0-9A-Z]{16}", "private_key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
       "assigned": r"(?i)(api[_-]?key|token|passwd|password|secret)\s*[=:]\s*['\"]?[A-Za-z0-9_\-]{24,}"}


def scan(paths):
    hits, n = [], 0
    for p in paths:
        if not p.is_file():
            continue
        n += 1
        for i, ln in enumerate(p.open(errors="replace"), 1):
            hits += [{"file": str(p), "line": i, "kind": k} for k, r in PAT.items() if re.search(r, ln)]
    return n, hits


def cmd_videos():
    R = {p.stem: B.load(p) for p in B.REC.glob("*.json")}
    src = R["hand4_source_check"]["parts"]
    runs = [B.load(p) for p in sorted((B.P / "sam").glob("report_shard*.json"))]
    st = {"B 手の bounding box の評価と内訳": R["box_breakdown"]["videos"], "B 2 種類の正解 train": R["two_annotations"]["parts"]["train"]["videos"], "B 2 種類の正解 val": R["two_annotations"]["parts"]["val"]["videos"],
          "G1 hand4 の照合 train": src["train"]["videos"], "G1 hand4 の照合 val": src["val"]["videos"], "C 渡し方の対照": R["trial_controls"]["videos"],
          "D・E 渡した bounding box": R["prompts_main"]["file"]["videos"], "D・E 推論": sorted({v for r in runs for v in r["videos"]}), "D 手の測定": R["measure_hand"]["videos"], "E 術具の測定": R["measure_tool"]["videos"]}
    t = set(B.TEST_VIDEOS)
    res = {"test_videos": sorted(t), "stages": {k: {"videos": sorted(v), "common_with_test": len(t & set(v))} for k, v in st.items()}}
    c = [*st["D・E 推論"], sorted(t)[0]]
    res["control_one_test_video_added"] = len(t & set(c))
    res["pass"] = all(v["common_with_test"] == 0 for v in res["stages"].values()) and res["control_one_test_video_added"] == 1
    B.write_json(B.REC / "videos_per_stage.json", res)
    print(json.dumps(res, ensure_ascii=False))


def cmd_secrets():
    roots = [B.REC.parent, B.PROJ / "tasks" / B.TASK, B.P / "logs", B.P / "start", B.P / "end", B.P / "trial"]
    fs = [p for r in roots if r.exists() for p in sorted(r.rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    fs += [B.PROJ / f"tasks/inbox.d/{B.TASK}.md", B.PROJ / "README.md", B.PROJ / "docs/experiment_log.md", *sorted((B.P / "sam").glob("report_*.json"))]
    n, hits = scan(fs)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("x\nfake hf_" + "A1b2C3d4" * 4 + "\n")
    q = Path(f.name)
    _, ch = scan([q])
    q.unlink()
    print(json.dumps({"files": n, "hits": hits, "control_hits": len(ch), "control_kinds": [h["kind"] for h in ch], "control_file_removed": not q.exists()}, ensure_ascii=False))


if __name__ == "__main__":
    {"videos": cmd_videos, "secrets": cmd_secrets}[sys.argv[1]]()
