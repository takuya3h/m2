"""T-2027-01-01-external-detectors-fold-a の共通部分。どの仮想環境でも動く（標準ライブラリだけ）。"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
TASK = "T-2027-01-01-external-detectors-fold-a"
M = Path(os.environ.get("EDF_M", "/home/ubuntu/slocal2/m2"))               # lecun では、置き場だけを環境変数で替える（edf_run.sh）
HOST = os.uname().nodename
O = M / "experiments/analysis/external_detectors_fold_a"
PILOT = Path(os.environ.get("EDF_PILOT", "/home/ubuntu/slocal2/stage2pilot_store"))
S = PILOT / TASK
SRC = {"dfine": PILOT / "hand_detector_prep/src/D-FINE", "tinyformer": S / "src/TinyFormer", "rfdetr": PILOT / "hand_detector_prep/src/rf-detr"}
VENV = {"dfine": M / ".venv-dfine", "tinyformer": M / ".venv-tinyformer", "rfdetr": M / ".venv-rfdetr"}
WEIGHT = {"rfdetr_l": PILOT / "hand_detector_prep/weights/rf-detr-large-2026.pth", "dfine_l_obj2coco": S / "weights/dfine_l_obj2coco_e25.pth",
          "dfine_l_coco": S / "weights/dfine_l_coco.pth", "tinyformer_l_pbm": S / "weights/TinyFormer-L-pbm.pth"}
ANN0 = M / "data/annotations/egosurgery_tool_folds/A"
RAW = M / "data/raw/ego"
ANN = S / "data"
N_TRAIN, N_VAL, N_CLS = 9618, 1515, 15
SIX = ["Syringe", "Bipolar Forceps", "Scalpel", "Scissors", "Raspatory", "Gauze"]
MISSING = "Retractor"                 # val に注釈が無い
TRAIN_V = ["01", "02", "03", "06", "08", "11", "12", "13", "14", "15"]
VAL_V, TEST_V = ["09", "10"], ["04", "05", "07"]
FRAME = re.compile(r"(?:^|/)(\d{2})(?:_\d+)?_\d+\.(?:jpg|png)$")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def load(p):
    return json.loads(Path(p).read_text())


def write_json(p, v, indent=1):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(v, ensure_ascii=False, indent=indent) + "\n")


def video_of(s):
    return Path(str(s)).name.split("_")[0]


def no_test(names):
    v = sorted({video_of(n) for n in names})
    if set(v) & set(TEST_V):
        raise RuntimeError(f"test の動画が混ざっている: {sorted(set(v) & set(TEST_V))}")
    return v


def log_reads(tag):
    """この過程（と fork した worker）が開いたファイルを、保存先の logs/reads/ に 1 度ずつ書く。前の契約の gmd_reads.py と同じ作り。"""
    d = S / "logs/reads"
    d.mkdir(parents=True, exist_ok=True)
    fd = os.open(d / f"{tag}_{os.getpid()}.txt", os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o644)
    seen = set()

    def note(p, mode="r"):
        try:
            p = os.path.abspath(os.fsdecode(p))
        except (TypeError, ValueError):
            return
        if p in seen or not p.startswith("/home/ubuntu/slocal") or any(s in p for s in ("/.venv", "site-packages", "__pycache__", "/.git/")):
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
        for n in ("read_image", "decode_image", "read_file"):
            if hasattr(tio, n):
                g0 = getattr(tio, n)
                setattr(tio, n, lambda p, *a, _g=g0, **k: ((note(p) if isinstance(p, (str, bytes, os.PathLike)) else None), _g(p, *a, **k))[1])
    except ImportError:
        pass
