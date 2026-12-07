"""答えのファイルを andrew の受け取りの場所へ送り、andrew の側の件数と hash を照合する（完了判定 e）。

受け取りの場所は STORE/delivery_target.txt の一行（andrew の上の絶対経路）。無ければ送らずに保留し、記録だけ残す。
generate は動画が終わるたびに try_send_video を呼ぶ（人の操作を挟まない）。経路が後から決まった場合は
`python send.py catchup` が溜まった分を送り、全動画が揃っていれば完了の印を最後に送る。
送るのは答えのファイル、定義のファイル、完了の印だけ。画像と出力の原文は送らない。
"""
from __future__ import annotations

import json
import shlex
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import KEYS, STORE, TASK, TRAIN, VAL, sha256_file  # noqa: E402

HOST = "andrew"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no",
       "-o", "ConnectTimeout=20"]
RSYNC_PATH = "/home/linuxbrew/.linuxbrew/bin/rsync"
ANS = STORE / "answers"
TARGET_FILE = STORE / "delivery_target.txt"
LOG = STORE / "send_log.jsonl"
VIDEOS = list(VAL) + list(TRAIN)


def target() -> str | None:
    if not TARGET_FILE.exists():
        return None
    dest = TARGET_FILE.read_text().strip()
    if not dest.startswith("/"):
        raise ValueError("受け取りの場所は andrew の上の絶対経路で書く")
    return dest


def log(entry: dict):
    entry = {"time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **entry}
    with LOG.open("a") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print("send:", json.dumps(entry, ensure_ascii=False), flush=True)


def data_lines(path: Path) -> int:
    return max(0, len(path.read_text().splitlines()) - 1) if path.suffix == ".csv" else 0


def remote_stat(dest: str, name: str):
    remote = f"{dest.rstrip('/')}/{name}"
    cmd = f"sha256sum {shlex.quote(remote)} && wc -l < {shlex.quote(remote)}"
    r = subprocess.run([*SSH, HOST, cmd], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        return None, None
    lines = r.stdout.split("\n")
    return lines[0].split()[0], int(lines[1].strip())


def send_file(path: Path) -> bool:
    dest = target()
    if dest is None:
        log({"file": path.name, "status": "hold", "reason": "受け取りの場所が未定"})
        return False
    local_sha = sha256_file(path)
    r = subprocess.run(["rsync", "-a", "--chmod=F644", "-e", " ".join(SSH), f"--rsync-path={RSYNC_PATH}",
                        str(path), f"{HOST}:{dest.rstrip('/')}/"], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        log({"file": path.name, "status": "send_failed", "rc": r.returncode, "stderr": r.stderr[-300:]})
        return False
    remote_sha, remote_wc = remote_stat(dest, path.name)
    local_wc = len(path.read_text().splitlines())
    ok = remote_sha == local_sha and remote_wc == local_wc
    log({"file": path.name, "status": "sent" if ok else "verify_failed", "dest": f"{HOST}:{dest}",
         "local_sha256": local_sha, "remote_sha256": remote_sha, "local_lines": local_wc,
         "remote_lines": remote_wc, "data_rows": data_lines(path)})
    return ok


def sent_ok() -> dict[str, str]:
    """最後に照合が通った各ファイルの sha256。"""
    ok = {}
    if LOG.exists():
        for line in LOG.read_text().splitlines():
            e = json.loads(line)
            if e.get("status") == "sent":
                ok[e["file"]] = e["local_sha256"]
            elif e.get("file") in ok and e.get("status") in ("send_failed", "verify_failed"):
                ok.pop(e["file"])
    return ok


def done_videos() -> list[str]:
    names = set((ANS / "videos_done.txt").read_text().split()) if (ANS / "videos_done.txt").exists() else set()
    return [v for v in VIDEOS if v in names and (ANS / f"{v}.csv").exists()]


def needs_send(path: Path, ok: dict) -> bool:
    return ok.get(path.name) != sha256_file(path)


def write_marker() -> Path:
    files = {}
    per_video = {}
    for v in VIDEOS:
        p = ANS / f"{v}.csv"
        files[p.name] = sha256_file(p)
        per_video[v] = data_lines(p)
    definition = ANS / "questions.json"
    prompt_sha = json.loads(definition.read_text())["prompt_sha256"]
    target_ids = json.loads((STORE / "target_frames.json").read_text())
    marker = {"task_id": TASK, "prompt_sha256": prompt_sha, "questions_json_sha256": sha256_file(definition),
              "frames": {"total": sum(per_video.values()),
                         "train": sum(per_video[v] for v in TRAIN), "val": sum(per_video[v] for v in VAL),
                         "per_video": per_video},
              "target_frames": {s: len(ids) for s, ids in target_ids.items()},
              "columns": ["frame", *KEYS, "parse_failed"], "files": files}
    path = ANS / "DONE.json"
    path.write_text(json.dumps(marker, ensure_ascii=False, indent=2) + "\n")
    return path


def try_send_video(video: str):
    """generate から呼ぶ。失敗しても生成は止めない（記録して後で catchup）。"""
    try:
        if target() is None:
            log({"file": f"{video}.csv", "status": "hold", "reason": "受け取りの場所が未定"})
            return
        catchup()
    except Exception as exc:  # noqa: BLE001 - 送り出しの失敗で生成を止めない
        log({"file": f"{video}.csv", "status": "error", "error": repr(exc)[:300]})


def catchup():
    """定義、終わった動画、全部が揃い照合が通っていれば完了の印、の順に送る。"""
    if target() is None:
        log({"status": "hold", "reason": "受け取りの場所が未定"})
        return
    ok = sent_ok()
    definition = ANS / "questions.json"
    if needs_send(definition, ok):
        send_file(definition)
        ok = sent_ok()
    if definition.name not in ok:
        return
    for v in done_videos():
        p = ANS / f"{v}.csv"
        if needs_send(p, ok):
            send_file(p)
    ok = sent_ok()
    if len(done_videos()) == len(VIDEOS) and all(not needs_send(ANS / f"{v}.csv", ok) for v in VIDEOS):
        marker = write_marker()
        if needs_send(marker, ok):
            send_file(marker)


if __name__ == "__main__":
    {"catchup": catchup}[sys.argv[1]]()
