"""常駐同期の一時停止の記録と、停止中も遠隔の参照だけは更新することの試験。

HOME を一時の場へ差し替え、`~/slocal2/m2` に git repo を作って実物の `scripts/sync/m2-sync.sh` を回す。
記録は `~/claude-sync/sync-alerts.log` に書かれる。実物の `$M2DIR` と記録には触れない。
`gh` は PATH の先頭に置いた偽物（常に失敗）に差し替える。

出所: 2026-12-07 andrew の自動同期が、外し忘れの目印で 11 日止まっていた件
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNC = REPO_ROOT / "scripts" / "sync" / "m2-sync.sh"
OWNER = "T-2026-12-07-sample-pause"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git が要る")


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def field(tmp_path: Path) -> dict:
    home = tmp_path / "home"
    origin = tmp_path / "origin.git"
    m2 = home / "slocal2" / "m2"
    _git(tmp_path, "init", "-q", "--bare", "-b", "phase0", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(m2))
    _git(m2, "checkout", "-q", "-b", "phase0")
    (m2 / "README.md").write_text("x\n", encoding="utf-8")
    _git(m2, "add", ".")
    _git(m2, "commit", "-q", "-m", "init")
    _git(m2, "push", "-q", "origin", "phase0")
    _git(m2, "checkout", "-q", "-b", "feat/current")
    # phase0 を一つ進める（停止中の fetch が参照を進めることを見るため）
    other = tmp_path / "other"
    _git(tmp_path, "clone", "-q", "-b", "phase0", str(origin), str(other))
    (other / "new.txt").write_text("y\n", encoding="utf-8")
    _git(other, "add", ".")
    _git(other, "commit", "-q", "-m", "advance")
    _git(other, "push", "-q", "origin", "phase0")
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    (fakebin / "gh").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    (fakebin / "gh").chmod(0o755)
    return {"home": home, "m2": m2, "tip": _git(other, "rev-parse", "HEAD"), "bin": fakebin}


def _marker(f: dict, text: str, days: int = 3) -> None:
    marker = f["m2"] / ".sync-pause"
    marker.write_text(text, encoding="utf-8")
    t = time.time() - days * 86400 - 60
    os.utime(marker, (t, t))


def _run(f: dict) -> str:
    env = {**os.environ, "HOME": str(f["home"]), "SERVERNAME": "t", "PATH": f"{f['bin']}:{os.environ['PATH']}"}
    subprocess.run(["bash", str(SYNC)], env=env, capture_output=True, text=True, check=False, timeout=120)
    log = f["home"] / "claude-sync" / "sync-alerts.log"
    return log.read_text(encoding="utf-8") if log.exists() else ""


def test_pause_alert_names_owner_and_age(field: dict) -> None:
    _marker(field, f"task_id={OWNER}\nbranch=feat/current\n")
    head = _git(field["m2"], "rev-parse", "HEAD")
    log = _run(field)
    assert f"一時停止中: {field['m2']}/.sync-pause があるため分岐へ書き込まない（消せば再開） 所有={OWNER} 経過=3日" in log
    assert "古い目印の疑い" not in log
    # 停止中も遠隔の参照は進む。作業分岐と HEAD は動かない
    assert _git(field["m2"], "rev-parse", "origin/phase0") == field["tip"]
    assert _git(field["m2"], "rev-parse", "HEAD") == head
    assert _git(field["m2"], "branch", "--show-current") == "feat/current"
    assert _git(field["m2"], "branch", "--list", "phase0") != ""  # 手元の phase0 は動かさない
    assert _git(field["m2"], "rev-parse", "phase0") != field["tip"]


def test_pause_alert_flags_stale_marker(field: dict) -> None:
    _marker(field, f"task_id={OWNER}\nbranch=feat/old-contract\n")
    log = _run(field)
    assert "古い目印の疑い（目印の分岐 feat/old-contract / 今の分岐 feat/current）" in log


def test_pause_alert_without_owner_record(field: dict) -> None:
    _marker(field, "maintenance by hand\n", days=0)
    log = _run(field)
    assert "所有=記録なし 経過=0日" in log
    assert "古い目印の疑い" not in log


def test_no_marker_is_not_paused(field: dict) -> None:
    """陰性対照: 目印が無ければ一時停止の記録は出ない（常に出す壊れ方と区別する）。"""
    log = _run(field)
    assert "一時停止中" not in log
