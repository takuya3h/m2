"""task_start.sh --auto が、利用者の決定（§2.3）の二つの分類だけを止めずに処理し、ほかは従来どおり止めること。

隔離した場（一時ディレクトリの git repo）で実物のスクリプトを走らせる。作り方は
`tests/test_task_start_classify.py` と同じで、取り込みの段（`make task-notion`）は Makefile ごと差し替え、
環境変数 `FAIL_NOTION` で失敗させる。取り込みは `DEST` を出力先に持つ spec.yaml を置く。
**§2.3 の各行に陽性と陰性の対照を置く。** 巻き戻しは、戻す処理を外した写しで差が出ることも確かめる。

場の形: 起点 `origin/phase0` は `p0/same.txt` と `p0/other.txt` を追跡する。作業の分岐 `orig` はその一つ前の commit で、
二つを追跡しない。どちらも `notes.txt`（禁止領域の外）と `experiments/run.txt`（禁止領域）を追跡する。

出所: T-2026-12-08-task-start-defaults-gpu-hold（Task B、完了判定 b・c）
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "task_start.sh"
CLASSIFY = REPO_ROOT / "scripts" / "task_start_classify.py"
TASK_ID = "T-2026-12-08-sample-auto"
BRANCH = "feat/sample-auto"
SAME = "p0/same.txt"
OTHER = "p0/other.txt"
SAME_BODY = "phase0 の中身\n"
MAKEFILE = (
    "task-notion:\n"
    "\t@test -z \"$$FAIL_NOTION\"\n"
    "\t@mkdir -p tasks/$(TASK) && printf 'outputs:\\n  destination: \"%s\"\\n' \"$${DEST:-tasks/$(TASK)/}\""
    " > tasks/$(TASK)/spec.yaml\n"
)

pytestmark = pytest.mark.skipif(shutil.which("git") is None or shutil.which("make") is None,
                                reason="git と make が要る")

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV})


@pytest.fixture
def sandbox(tmp_path: Path) -> Path:
    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    _git(tmp_path, "init", "-q", "--bare", "-b", "phase0", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(work))
    _git(work, "checkout", "-q", "-b", "phase0")
    (work / "scripts").mkdir()
    shutil.copy2(SCRIPT, work / "scripts" / "task_start.sh")
    shutil.copy2(CLASSIFY, work / "scripts" / "task_start_classify.py")
    shutil.copy2(CLASSIFY.parent / "task_release.py", work / "scripts" / "task_release.py")
    (work / "Makefile").write_text(MAKEFILE, encoding="utf-8")
    (work / ".gitignore").write_text(".sync-pause*\n!p0/*.py\n", encoding="utf-8")
    (work / "notes.txt").write_text("禁止領域の外\n", encoding="utf-8")
    (work / "experiments").mkdir()
    (work / "experiments" / "run.txt").write_text("禁止領域\n", encoding="utf-8")
    _git(work, "add", ".")
    _git(work, "commit", "-q", "-m", "init")
    _git(work, "branch", "orig")
    (work / "p0").mkdir()
    (work / SAME).write_text(SAME_BODY, encoding="utf-8")
    (work / OTHER).write_text("もう一つ\n", encoding="utf-8")
    _git(work, "add", "p0")
    _git(work, "commit", "-q", "-m", "phase0 adds p0")
    _git(work, "push", "-q", "origin", "phase0")
    _git(work, "checkout", "-q", "orig")
    (work / "p0").mkdir()
    return work


def _run(work: Path, auto: bool = True, fail_notion: bool = False, dest: str | None = None,
         script: str = "scripts/task_start.sh") -> subprocess.CompletedProcess:
    env = {**os.environ, "VIRTUAL_ENV": "/nonexistent-venv", "NOTION_API_KEY": "placeholder-not-a-key",
           "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}"}
    for key in ("FAIL_NOTION", "DEST"):
        env.pop(key, None)
    if fail_notion:
        env["FAIL_NOTION"] = "1"
    if dest is not None:
        env["DEST"] = dest
    args = ["bash", script, TASK_ID] + (["--auto"] if auto else [])
    return subprocess.run(args, cwd=work, env=env, capture_output=True, text=True)


def _ignore(work: Path, *paths: str) -> None:
    with (work / ".git" / "info" / "exclude").open("a", encoding="utf-8") as f:
        f.writelines(f"/{p}\n" for p in paths)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _state(work: Path) -> dict:
    """作業ツリー（中身）・索引・無視の一覧・退避の一覧・分岐・目印の要約値。**読み取りだけ。**

    退避は作業ツリーのファイルを書き直すため、ここでは inode ではなく中身で比べる。
    """
    files = {}
    for path in sorted(work.rglob("*")):
        rel = path.relative_to(work).as_posix()
        if rel == ".git" or rel.startswith(".git/") or not path.is_file():
            continue
        files[rel] = _sha(path)
    marker = work / ".sync-pause"
    return {
        "branch": _git(work, "branch", "--show-current").stdout.strip(),
        "branches": _git(work, "branch", "--list").stdout,
        "index": hashlib.sha256(_git(work, "ls-files", "-s").stdout.encode()).hexdigest(),
        "exclude": _sha(work / ".git" / "info" / "exclude"),
        "stash": _git(work, "stash", "list", "--format=%H %gs").stdout,
        "marker": _sha(marker) if marker.exists() else None,
        "files": files,
    }


def _ignored(work: Path, path: str) -> bool:
    return _git(work, "check-ignore", "-q", path, check=False).returncode == 0


def _auto_passed(proc: subprocess.CompletedProcess, work: Path) -> None:
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "[task-start] 分類: 自動で処理して通す" in proc.stdout
    assert "[task-start] 完了。" in proc.stdout
    assert _git(work, "branch", "--show-current").stdout.strip() == BRANCH


def _stopped_untouched(proc: subprocess.CompletedProcess, work: Path, before: dict, cls: str, item: str) -> None:
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "[task-start] 分類: 止める" in proc.stdout
    assert f"止めた理由 [{cls}] {item}" in proc.stdout
    assert _state(work) == before  # 自動の処理を一切していない


def _put_auto_targets(work: Path) -> None:
    """自動の対象を一件ずつ置く（禁止領域の外の追跡下の変更、起点に無い未追跡）。"""
    (work / "notes.txt").write_text("手元で変えた\n", encoding="utf-8")
    (work / "newdir").mkdir()
    (work / "newdir" / "a.txt").write_text("起点に無い\n", encoding="utf-8")


# --- 行 1: 無視されていない未追跡・起点に無い → 無視の一覧へ（移動も削除もしない） --------------

def test_untracked_absent_folder_is_excluded_without_moving(sandbox: Path) -> None:
    (sandbox / "newdir").mkdir()
    (sandbox / "newdir" / "a.txt").write_text("起点に無い\n", encoding="utf-8")
    ino = (sandbox / "newdir" / "a.txt").stat().st_ino
    proc = _run(sandbox)
    _auto_passed(proc, sandbox)
    exclude = (sandbox / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert f"# task-start {TASK_ID} " in exclude
    assert exclude.rstrip("\n").endswith("/newdir/")
    assert (sandbox / "newdir" / "a.txt").stat().st_ino == ino  # 同じファイルのまま（移していない）
    assert _ignored(sandbox, "newdir/a.txt")
    assert "[task-start] 自動: 無視の一覧" in proc.stdout and "/newdir/" in proc.stdout
    assert _git(sandbox, "stash", "list").stdout == ""


def test_untracked_absent_next_to_base_paths_uses_file_line(sandbox: Path) -> None:
    """親フォルダ p0/ には起点の経路があるので、フォルダ単位では書かずファイル単位にする。"""
    (sandbox / "p0" / "new.txt").write_text("起点に無い\n", encoding="utf-8")
    proc = _run(sandbox)
    _auto_passed(proc, sandbox)
    lines = (sandbox / ".git" / "info" / "exclude").read_text(encoding="utf-8").splitlines()
    assert "/p0/new.txt" in lines and "/p0/" not in lines
    assert _ignored(sandbox, "p0/new.txt")
    assert not _ignored(sandbox, SAME)  # 起点の経路は無視の範囲に入らない


def test_untracked_absent_control_without_auto_stops(sandbox: Path) -> None:
    """行 1 の対照。--auto を付けなければ従来どおり止まり、何も変えない。"""
    (sandbox / "newdir").mkdir()
    (sandbox / "newdir" / "a.txt").write_text("起点に無い\n", encoding="utf-8")
    before = _state(sandbox)
    proc = _run(sandbox, auto=False)
    _stopped_untouched(proc, sandbox, before, "未追跡・起点に無い", "newdir/a.txt")


def test_ineffective_file_line_is_undone_and_stops(sandbox: Path) -> None:
    """ファイル単位の行が .gitignore の ! 行に負けて効かない場合、分類のやり直しで止まり、足した行を戻す。"""
    (sandbox / "p0" / "new.py").write_text("x = 1\n", encoding="utf-8")
    before = _state(sandbox)
    proc = _run(sandbox)
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "自動で処理した後の分類が通りません" in proc.stderr
    assert _state(sandbox) == before


def test_line_covering_own_contract_dir_stops(sandbox: Path) -> None:
    """足す行の範囲に本契約の tasks/<task_id>/ を含めない。作れなければ止める。"""
    (sandbox / "tasks" / TASK_ID).mkdir(parents=True)
    (sandbox / "tasks" / TASK_ID / "x.txt").write_text("前の残り\n", encoding="utf-8")
    before = _state(sandbox)
    proc = _run(sandbox)
    _stopped_untouched(proc, sandbox, before, "未追跡・起点に無い（無視の行を作れない）",
                       f"tasks/{TASK_ID}/x.txt")


# --- 行 2: 追跡下の変更（禁止領域の外） → git stash で退避 ---------------------------------------

def test_tracked_change_outside_forbidden_is_stashed(sandbox: Path) -> None:
    (sandbox / "notes.txt").write_text("手元で変えた\n", encoding="utf-8")
    proc = _run(sandbox)
    _auto_passed(proc, sandbox)
    entries = _git(sandbox, "stash", "list", "--format=%H %gs").stdout.splitlines()
    assert len(entries) == 1 and f"task-start {TASK_ID}: 追跡下の変更の退避" in entries[0]
    sha = entries[0].split()[0]
    assert f"stash {sha}" in proc.stdout and f"git stash apply --index {sha}" in proc.stdout
    assert "手元で変えた" in _git(sandbox, "stash", "show", "-p", sha).stdout
    assert (sandbox / "notes.txt").read_text(encoding="utf-8") == "禁止領域の外\n"
    assert _git(sandbox, "status", "--porcelain", "--untracked-files=no").stdout == ""


def test_tracked_change_control_without_auto_stops(sandbox: Path) -> None:
    """行 2 の対照。--auto を付けなければ従来どおり止まる。"""
    (sandbox / "notes.txt").write_text("手元で変えた\n", encoding="utf-8")
    before = _state(sandbox)
    proc = _run(sandbox, auto=False)
    assert proc.returncode == 3
    assert "追跡下の変更: 1 件" in proc.stdout
    assert _state(sandbox) == before


def test_untracked_files_are_not_stashed(sandbox: Path) -> None:
    """未追跡は退避に含めない（無視の一覧へ足すだけ）。"""
    _put_auto_targets(sandbox)
    proc = _run(sandbox)
    _auto_passed(proc, sandbox)
    sha = _git(sandbox, "rev-parse", "refs/stash").stdout.strip()
    assert _git(sandbox, "rev-parse", "-q", "--verify", f"{sha}^3", check=False).returncode != 0
    assert (sandbox / "newdir" / "a.txt").exists()


# --- 行 3: 追跡下の変更（禁止領域の下） → 止める。自動の処理を一切しない ---------------------------

def test_forbidden_tracked_change_stops_everything(sandbox: Path) -> None:
    _put_auto_targets(sandbox)
    (sandbox / "experiments" / "run.txt").write_text("手元で変えた\n", encoding="utf-8")
    before = _state(sandbox)
    proc = _run(sandbox)
    _stopped_untouched(proc, sandbox, before, "追跡下の変更（禁止領域）", " M experiments/run.txt")
    assert "自動の対象（止めるので処理しない）" in proc.stdout


def test_forbidden_control_outside_area_is_stashed(sandbox: Path) -> None:
    """行 3 の対照。同じ変更を禁止領域の外で行えば退避で通る（行 2）。"""
    (sandbox / "notes.txt").write_text("手元で変えた\n", encoding="utf-8")
    _auto_passed(_run(sandbox), sandbox)


# --- 行 4: 中身が違う未追跡・中身が違う無視されたもの → 止める --------------------------------------

def test_untracked_different_content_stops_everything(sandbox: Path) -> None:
    _put_auto_targets(sandbox)
    (sandbox / SAME).write_text("違う\n", encoding="utf-8")
    before = _state(sandbox)
    _stopped_untouched(_run(sandbox), sandbox, before, "未追跡・起点に在り中身が違う", SAME)


def test_ignored_different_content_stops_everything(sandbox: Path) -> None:
    _put_auto_targets(sandbox)
    (sandbox / SAME).write_text("手元で変えた中身\n", encoding="utf-8")
    _ignore(sandbox, SAME)
    before = _state(sandbox)
    _stopped_untouched(_run(sandbox), sandbox, before, "無視・起点に在り中身が違う", SAME)


# --- 行 5: 通す分類は従来どおり ----------------------------------------------------------------------

def test_pass_classes_unchanged_with_auto(sandbox: Path) -> None:
    (sandbox / SAME).write_text(SAME_BODY, encoding="utf-8")       # 未追跡・同じ
    (sandbox / OTHER).write_text("もう一つ\n", encoding="utf-8")
    _ignore(sandbox, OTHER)                                         # 無視・同じ
    (sandbox / "p0" / "local.txt").write_text("起点に無い\n", encoding="utf-8")
    _ignore(sandbox, "p0/local.txt")                                # 無視・起点に無い
    before = _state(sandbox)
    proc = _run(sandbox)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "[task-start] 分類: 通す" in proc.stdout
    assert "自動:" not in proc.stdout
    after = _state(sandbox)
    assert after["exclude"] == before["exclude"] and after["stash"] == ""
    assert after["files"]["p0/local.txt"] == before["files"]["p0/local.txt"]


def test_classifier_with_auto_is_read_only(sandbox: Path) -> None:
    _put_auto_targets(sandbox)
    _git(sandbox, "fetch", "-q", "origin")
    before = _state(sandbox)
    proc = subprocess.run(["python3", "scripts/task_start_classify.py", "--auto", "--task-id", TASK_ID],
                          cwd=sandbox, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.splitlines()[-1] == "[task-start] 分類: 自動で処理して通す"
    assert _state(sandbox) == before


# --- 出力先との重なり（取り込みの後） -------------------------------------------------------------

def test_line_overlapping_contract_destination_rolls_back(sandbox: Path) -> None:
    _put_auto_targets(sandbox)
    before = _state(sandbox)
    proc = _run(sandbox, dest="newdir/")
    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "足した無視の行が契約の出力先と重なる: /newdir/ と newdir/" in proc.stdout
    assert _state(sandbox) == before  # 退避・無視の一覧・取り込んだ契約も含めて実行前と同じ
    assert not (sandbox / "tasks" / TASK_ID).exists()


def test_destination_control_elsewhere_passes(sandbox: Path) -> None:
    """重なりの対照。出力先が別の場所なら通る。"""
    _put_auto_targets(sandbox)
    _auto_passed(_run(sandbox, dest=f"tasks/{TASK_ID}/"), sandbox)


# --- 巻き戻し（完了判定 c） ----------------------------------------------------------------------

def test_failed_import_after_auto_restores_everything(sandbox: Path) -> None:
    _put_auto_targets(sandbox)
    (sandbox / SAME).write_text(SAME_BODY, encoding="utf-8")  # 通す分類も混ぜる（索引へ載せる経路）
    before = _state(sandbox)
    proc = _run(sandbox, fail_notion=True)
    assert proc.returncode == 4, proc.stdout + proc.stderr
    assert "自動: 追跡下の変更 1 件を退避した" in proc.stdout
    assert "実行前の状態へ戻しました" in proc.stderr
    assert _state(sandbox) == before


def test_rollback_without_unauto_is_detected(sandbox: Path) -> None:
    """陽性対照。巻き戻しから自動の処理の戻しを外した写しでは、試験が差を検出する。"""
    text = SCRIPT.read_text(encoding="utf-8")
    mutated = text.replace("    unauto   # 元の分岐へ戻ってから", "    true   # 元の分岐へ戻ってから")
    assert mutated != text
    copy = sandbox.parent / "task_start_mutated.sh"
    copy.write_text(mutated, encoding="utf-8")
    _put_auto_targets(sandbox)
    before = _state(sandbox)
    proc = _run(sandbox, fail_notion=True, script=str(copy))
    assert proc.returncode == 4
    after = _state(sandbox)
    assert after != before
    assert after["stash"] != before["stash"] and after["exclude"] != before["exclude"]


def test_makefile_passes_auto(tmp_path: Path) -> None:
    """make の AUTO=1 が --auto になり、付けなければ付かない。"""
    for extra, expected in ((["AUTO=1"], "--auto"), ([], "")):
        proc = subprocess.run(["make", "-n", "-f", str(REPO_ROOT / "Makefile"), "task-start", "TASK=T-x", *extra],
                              cwd=tmp_path, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        assert proc.stdout.strip() == f"bash scripts/task_start.sh T-x {expected}".rstrip()
