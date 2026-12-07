"""tools/restamp_task.py（起票時の値の測り直し）の試験。

隔離した repo（偽の origin と複製）で、runindex の CSV・conventions.md・コメント入りの spec.yaml を置き、
分岐を作った後に phase0 が進んだ状態を作って実物の道具を走らせる。
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL = REPO_ROOT / "tools" / "restamp_task.py"
TASK = "T-2026-01-01-sample-restamp"

CONV_V1 = """# 規約
<a id="alpha"></a>
## alpha
本文 a1

<a id="beta"></a>
## beta
本文 b1

## 変更履歴
| 1 | 初版 |
"""

SPEC = """# 起票者のコメント（保たれること）
spec_version: 1
meta:
  task_id: "{task}"
  created_from:
    runindex_commit: "00000000"
    counts: {{index: 0, experiments: 0, verdicts: 0}}
{amendments}
contract:
  # 注入する節
  inject_verbatim: [{inject}]
  conventions_rev: "{rev}"
"""

EXISTING_BLOCK = """  amendments:
    - date: "2026-01-02"
      diff: "前の修正"
      reason: "前の理由\""""


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def _commit(work: Path, message: str) -> str:
    _git(work, "add", "-A")
    _git(work, "commit", "-q", "-m", message)
    return _git(work, "rev-parse", "--short=8", "HEAD")


def _csvs(work: Path, n_index: int) -> None:
    (work / "runindex").mkdir(exist_ok=True)
    rows = ['id,note'] + [f'{i},"行\n内の改行"' for i in range(n_index)]
    (work / "runindex" / "index.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (work / "runindex" / "experiments.csv").write_text("a\n1\n2\n3\n", encoding="utf-8")
    (work / "runindex" / "verdicts.csv").write_text("a\n1\n", encoding="utf-8")


def _build(tmp_path: Path, *, amendments: str = "  amendments: []", inject: str = '"conventions#alpha"',
           change: str = "beta", counts_block: bool = False, old_rev: str | None = None) -> dict:
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    _git(tmp_path, "init", "-q", "--bare", "-b", "phase0", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    _git(work, "checkout", "-q", "-b", "phase0")
    (work / "context").mkdir()
    (work / "context" / "conventions.md").write_text(CONV_V1, encoding="utf-8")
    _csvs(work, 1)
    c1 = _commit(work, "c1")
    _csvs(work, 2)                                        # runindex を変える（2 行、各行に改行を含む）
    c2 = _commit(work, "c2 runindex")
    text = CONV_V1.replace("本文 a1", "本文 a1 改") if change == "alpha" else CONV_V1.replace("本文 b1", "本文 b1 改")
    (work / "context" / "conventions.md").write_text(text, encoding="utf-8")
    c3 = _commit(work, "c3 conventions")
    spec = SPEC.format(task=TASK, amendments=amendments, inject=inject, rev=old_rev or c1)
    if counts_block:
        spec = spec.replace("    counts: {index: 0, experiments: 0, verdicts: 0}",
                            "    counts:\n      index: 0\n      experiments: 0\n      verdicts: 0")
    (work / "tasks" / TASK).mkdir(parents=True)
    (work / "tasks" / TASK / "spec.yaml").write_text(spec, encoding="utf-8")
    _commit(work, "task")
    _git(work, "push", "-q", "origin", "phase0")
    _git(work, "checkout", "-q", "-b", "feat/sample-restamp")
    # 分岐の後に phase0 が進む（runindex をさらに変える）。起点では測らないはず
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", "-b", "phase0", str(origin), str(other))
    _csvs(other, 5)
    _commit(other, "c4 later runindex")
    _git(other, "push", "-q", "origin", "phase0")
    _git(work, "fetch", "-q", "origin")
    return {"work": work, "spec": work / "tasks" / TASK / "spec.yaml", "c1": c1, "c2": c2, "c3": c3}


def _run(f: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), TASK, *args], cwd=f["work"], capture_output=True, text=True)


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_dry_run_does_not_write_and_measures_at_branch_start(tmp_path: Path) -> None:
    f = _build(tmp_path)
    before = _sha(f["spec"])
    proc = _run(f)
    assert proc.returncode == 0, proc.stderr
    assert _sha(f["spec"]) == before
    assert f"runindex_commit: 00000000 -> {f['c2']}" in proc.stdout       # 起点の後の c4 は拾わない
    assert "counts: {index: 0, experiments: 0, verdicts: 0} -> {index: 2, experiments: 3, verdicts: 1}" in proc.stdout
    assert f"conventions_rev: {f['c1']} -> {f['c3']}" in proc.stdout
    assert "変わったもの: なし" in proc.stdout                            # beta が変わったが注入は alpha だけ


def test_write_replaces_three_lines_and_adds_amendment(tmp_path: Path) -> None:
    f = _build(tmp_path)
    old_lines = f["spec"].read_text(encoding="utf-8").splitlines()
    proc = _run(f, "--write")
    assert proc.returncode == 0, proc.stderr
    new_lines = f["spec"].read_text(encoding="utf-8").splitlines()
    changed = {i for i, (a, b) in enumerate(zip(old_lines, new_lines)) if a != b}
    # 置き換えた 3 行と、[] を block にした行（とその後ろのずれ）以外は同じ。コメントも残る
    assert new_lines[0] == "# 起票者のコメント（保たれること）" and "  # 注入する節" in new_lines
    spec = yaml.safe_load(f["spec"].read_text(encoding="utf-8"))
    assert spec["meta"]["created_from"] == {"runindex_commit": f["c2"],
                                            "counts": {"index": 2, "experiments": 3, "verdicts": 1}}
    assert spec["contract"]["conventions_rev"] == f["c3"]
    assert len(spec["meta"]["amendments"]) == 1
    entry = spec["meta"]["amendments"][0]
    assert f"-> {{runindex_commit: {f['c2']}" in entry["diff"] and "変わった節: なし" in entry["reason"]
    assert min(changed) >= 4  # 先頭のコメント・spec_version・meta・task_id は変わらない


def test_write_appends_to_existing_block(tmp_path: Path) -> None:
    f = _build(tmp_path, amendments=EXISTING_BLOCK)
    assert _run(f, "--write").returncode == 0
    spec = yaml.safe_load(f["spec"].read_text(encoding="utf-8"))
    assert [a["diff"] for a in spec["meta"]["amendments"]][0] == "前の修正"
    assert len(spec["meta"]["amendments"]) == 2
    assert spec["contract"]["inject_verbatim"] == ["conventions#alpha"]


def test_second_run_reports_no_change(tmp_path: Path) -> None:
    f = _build(tmp_path)
    assert _run(f, "--write").returncode == 0
    before = _sha(f["spec"])
    proc = _run(f, "--write")
    assert proc.returncode == 0 and "変更なし" in proc.stdout
    assert _sha(f["spec"]) == before


def test_unexpected_format_is_refused(tmp_path: Path) -> None:
    f = _build(tmp_path, counts_block=True)
    before = _sha(f["spec"])
    proc = _run(f, "--write")
    assert proc.returncode == 3 and "様式が想定と違う" in proc.stderr
    assert _sha(f["spec"]) == before


def test_changed_injected_section_requires_ack(tmp_path: Path) -> None:
    f = _build(tmp_path, change="alpha")
    before = _sha(f["spec"])
    proc = _run(f, "--write")
    assert proc.returncode == 3 and "ACK_SECTIONS=alpha" in proc.stderr
    assert _sha(f["spec"]) == before
    proc = _run(f, "--write", "--ack-sections", "alpha")
    assert proc.returncode == 0, proc.stderr
    reason = yaml.safe_load(f["spec"].read_text(encoding="utf-8"))["meta"]["amendments"][0]["reason"]
    assert "変わった節: alpha" in reason


def test_uncomparable_old_rev_requires_ack(tmp_path: Path) -> None:
    f = _build(tmp_path, old_rev="PENDING_EXECUTOR_MEASUREMENT")
    proc = _run(f, "--write")
    assert proc.returncode == 3 and "uncomparable" in proc.stderr
    assert _run(f, "--write", "--ack-sections", "uncomparable").returncode == 0


@pytest.mark.parametrize("bad", ["", "not-a-task"])
def test_usage(tmp_path: Path, bad: str) -> None:
    f = _build(tmp_path)
    proc = subprocess.run([sys.executable, str(TOOL), bad], cwd=f["work"], capture_output=True, text=True)
    assert proc.returncode == 2
