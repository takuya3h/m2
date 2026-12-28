"""読んだファイルの一覧を残す（完了判定 m）。Python の open の監査の hook で、repo と保存先の下の経路を 1 度ずつ書く。

    python gmd_reads.py <印> <script.py> [引数...]     既存の道具をそのまま動かし、開いたファイルを保存先の logs/reads/ に書く

DataLoader の worker は fork で hook を引き継ぐ。cv2 と torchvision の read_image は Python の open を通らないので、名前を別に書く。
"""
from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

M = os.environ.get("GMD_M", "/home/ubuntu/slocal2/m2")
STORE = os.environ.get("GMD_S", "/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-28-grasp-map-into-detector")
ROOTS = ("/home/ubuntu/slocal2/", "/home/ubuntu/slocal/")
SKIP = ("/.venv", "site-packages", "__pycache__", "/.git/")


def install(tag):
    d = Path(STORE) / "logs/reads"
    d.mkdir(parents=True, exist_ok=True)
    fd = os.open(d / f"{tag}_{os.getpid()}.txt", os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o644)
    seen = set()

    def note(p, mode="r"):
        try:
            p = os.path.abspath(os.fsdecode(p))
        except (TypeError, ValueError):
            return
        if p in seen or not p.startswith(ROOTS) or any(s in p for s in SKIP):
            return
        seen.add(p)
        os.write(fd, f"{mode}\t{p}\n".encode())

    def hook(ev, args):
        if ev == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
            m = args[1]
            w = (isinstance(m, str) and any(c in m for c in "wax+")) or (m is None and isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR))
            note(args[0], "w" if w else "r")

    sys.addaudithook(hook)
    try:
        import cv2
        f0 = cv2.imread
        cv2.imread = lambda p, *a, **k: (note(p), f0(p, *a, **k))[1]
    except ImportError:
        pass
    try:
        import torchvision.io as tio
        g0 = tio.read_image
        tio.read_image = lambda p, *a, **k: (note(p), g0(p, *a, **k))[1]
    except ImportError:
        pass
    return note


if __name__ == "__main__":
    tag, script = sys.argv[1], os.path.abspath(sys.argv[2])
    install(tag)
    sys.argv = [script] + sys.argv[3:]
    sys.path[0] = os.path.dirname(script)
    runpy.run_path(script, run_name="__main__")
