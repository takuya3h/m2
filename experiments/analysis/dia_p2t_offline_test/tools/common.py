"""共通部品（非公式 T-2026-12-09-dia-p2t-offline-test-andrew）。

本体の .venv と検出器の .venv-relation-detr の両方で import できるように、標準ライブラリと numpy だけを使う。
対の契約（bengio の P1）も同じ道具を使うので、ホストに依る経路は環境変数で差し替える。

    DIA_BODY   データ（data/raw、注釈）、仮想環境、third_party/Relation-DETR、検出塔の重みを読む repo（既定は本ファイルの repo）
    DIA_STORE  repo の外の置き場（既定 /home/ubuntu/slocal2/stage2pilot_store/dia_p2t_offline_test）
    DIA_DEST   記録を書く出力先（既定は本ファイルの出力先。対の契約は自分の出力先を渡す）
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import numpy as np

TASK_ID = "T-2026-12-09-dia-p2t-offline-test-andrew"
TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[3]
BODY = Path(os.environ.get("DIA_BODY", ROOT))
STORE = Path(os.environ.get("DIA_STORE", "/home/ubuntu/slocal2/stage2pilot_store/dia_p2t_offline_test"))
DEST = Path(os.environ.get("DIA_DEST", TOOLS.parent))

ANN_DIR = BODY / "data/annotations/egosurgery_tool_folds/A"
EGO_ROOT = BODY / "data/raw/ego"
DET_CKPT = BODY / "experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth"
DET_SHA256 = "30d199b15201cf3c03954852d8acc6fb58fe5349baef2fd200e877237ff682c4"
# 0.3 の 1（tasks/T-2026-11-22-dtower-class-error-breakdown/SPEC.md 1.1 節。記録は 7 桁の表示）
DET_RECORD_VAL = {"AP": 0.7273450, "target_AP": 0.7950748, "control_AP": 0.6726632}
MANIFEST_DIR = BODY / "data/processed/phase_manifest"

SPLITS = ("train", "val", "test")
SEEDS = (42, 123, 456)
TYPES = {"P2L": {"iface": "clsbias_lin", "trainable": "film"}, "P1": {"iface": "film", "trainable": "film"}}
ARMS = ("empty", "pred_noCF", "pred_CF", "shuffle")
EPOCHS = 4
ROUND = 4  # 同点の判定（小数第四位までの丸めが同じ）

# 契約の修正 2（2026-12-09）: interface の学習率の水準。基準は train_t1b.py の --film-lr の既定値（5e-4）。
# 値は文字列で持ち、run_arm.sh が --film-lr にそのまま渡す（float にしたとき計画の値と一致させるため）。
LR_BASE = 5e-4
LR_MULT = {"d10": 1 / 10, "d3": 1 / 3, "x1": 1.0, "x3": 3.0, "x10": 10.0, "x30": 30.0, "x100": 100.0}
LR_VALUE = {k: repr(LR_BASE * m) if k != "x1" else repr(LR_BASE) for k, m in LR_MULT.items()}
LR_MAIN = ("d3", "x1", "x3", "x10", "x30")  # 五水準。端は d3 と x30
LR_OUTER = {"d3": "d10", "x30": "x100"}      # 端が採られたときに一度だけ足す外側
LR_EPOCHS = 8

# 契約の修正 4（2026-12-10）: P1 の W2。学ぶ範囲は interface と decoder の最後の層とそのクラスと枠のヘッド（train_t1b.py --trainable w2）。
# 検出塔の側の学習率は interface 以外の学ぶ重みの学習率で、train_t1b.py の --lr（既定 1e-4。param_dict.finetune_t1b の 0.1 倍の群も
# 同じ比で動く）。interface の学習率（--film-lr）は既定のまま。値は文字列で持ち、run_arm.sh が --lr にそのまま渡す。
W2_ARMS = ("empty", "pred_noCF", "shuffle", "gt")
DET_LR_BASE = 1e-4
DET_LR_MULT = {"d30": 1 / 30, "d10": 1 / 10, "d3": 1 / 3, "x1": 1.0, "x3": 3.0}
DET_LR_VALUE = {k: repr(DET_LR_BASE * m) if k != "x1" else repr(DET_LR_BASE) for k, m in DET_LR_MULT.items()}
DET_LR_MAIN = ("x1", "d3", "d10")          # 三水準。端は x1 と d10
DET_LR_OUTER = {"x1": "x3", "d10": "d30"}  # 端が採られたときに seed 42 で一度だけ足す外側（bengio）


def sha256(path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, allow_nan=True) + "\n")


def read_json(path):
    return json.loads(Path(path).read_text())


def fold_a() -> dict[str, list[str]]:
    """Fold A を正本 docs/stage0/A1_fold_table.md から読む（scripts/stage2pilot/common.fold_a と同じ読み方）。"""
    text = (BODY / "docs/stage0/A1_fold_table.md").read_text()
    for line in text.splitlines():
        cells = [c.strip() for c in line.split("|")[1:-1]]
        if len(cells) == 4 and cells[0] == "A":
            return {k: re.findall(r"\b\d{2}\b", c) for k, c in zip(("test", "val", "train"), cells[1:])}
    raise RuntimeError("Fold A が A1_fold_table.md に無い")


def video_of(name) -> str:
    return Path(str(name)).stem.split("_")[0]


def run_name(typ: str, arm: str, seed: int, epochs: int = EPOCHS, lr: str = "x1", trainable: str = "film",
             det_lr: str = "x1") -> str:
    """4 epoch の run は従来の名前。延長の run（契約の修正 2026-12-09）は _ep<epochs> を付ける。
    学習率の水準（契約の修正 2）は 1 倍（x1）以外で _lr<水準> を付ける（例 _ep8_lrx3、_ep8_lrd3）。
    W2（契約の修正 4）は _w2_dlr<検出塔の側の学習率の水準> を付ける（1 倍も _w2_dlrx1。W1 の名前と重ならない）。"""
    assert lr in LR_MULT and trainable in ("film", "w2") and det_lr in DET_LR_MULT, (lr, trainable, det_lr)
    assert trainable == "w2" or det_lr == "x1", "検出塔の側の学習率の水準は W2 だけ"
    return (f"dia_{typ}_{arm}_seed{seed}" + ("" if epochs == EPOCHS else f"_ep{epochs}")
            + ("" if lr == "x1" else f"_lr{lr}") + (f"_w2_dlr{det_lr}" if trainable == "w2" else ""))


def primary_name(typ: str, arm: str, seed: int, dest: Path | None = None) -> str:
    """報告の主にする run の名前。
    学習率の選定（<dest>/lr_selection.json、契約の修正 2）がその腕の水準を採っていれば、その水準の 8 epoch の run。
    そうでなく延長の判定（<dest>/extend_decision.json）が型を延ばしていれば、延ばした腕は延長の run。"""
    q = Path(dest or DEST) / "lr_selection.json"
    if q.exists():
        a = read_json(q)["types"].get(typ, {}).get("arms", {}).get(arm)
        if a and a.get("chosen"):
            return run_name(typ, arm, seed, LR_EPOCHS, a["chosen"])
    p = Path(dest or DEST) / "extend_decision.json"
    if p.exists():
        t = read_json(p)["types"].get(typ)
        if t and t["extend"] and arm in t["arms_extended"]:
            return run_name(typ, arm, seed, t["epochs"])
    return run_name(typ, arm, seed)


def w2_primary_name(arm: str, seed: int, dest: Path | None = None) -> str | None:
    """P1 の W2 の主の run の名前（契約の修正 4 の C）。水準の選定（<dest>/w2_level.json、w2.py level）でその腕が確定していれば、
    採った水準の run。確定していなければ None。"""
    q = Path(dest or DEST) / "w2_level.json"
    a = read_json(q)["arms"].get(arm) if q.exists() else None
    if not (a and a["final"]):
        return None
    return run_name("P1", arm, seed, a["epochs"], trainable="w2", det_lr=a["chosen_level"])


def git(*args, cwd=ROOT) -> str:
    return subprocess.run(["git", "--no-pager", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def committed_and_pushed(path, remote_ref: str | None = None) -> dict:
    """ファイルが HEAD に今の中身のまま在り、それを入れた commit が遠隔の分岐の祖先であるか。

    test の採点の前提（完了判定 i・j）。remote_ref を省くと origin/<今の分岐>。
    """
    path = Path(path).resolve()
    rel = str(path.relative_to(ROOT))
    out = {"path": rel, "in_head": False, "same_content": False, "commit": None, "pushed": False}
    try:
        head_blob = git("rev-parse", f"HEAD:{rel}")
    except subprocess.CalledProcessError:
        return out
    out["in_head"] = True
    out["same_content"] = git("hash-object", rel) == head_blob
    out["commit"] = git("log", "-1", "--format=%H", "--", rel)
    ref = remote_ref or f"origin/{git('branch', '--show-current')}"
    try:
        git("fetch", "--quiet", "origin")
    except subprocess.CalledProcessError:
        pass
    r = subprocess.run(["git", "merge-base", "--is-ancestor", out["commit"], ref], cwd=ROOT)
    out["pushed"] = r.returncode == 0
    out["remote_ref"] = ref
    out["commit_time"] = git("log", "-1", "--format=%cI", out["commit"])
    return out


def load_signal(path) -> tuple[list[str], np.ndarray]:
    with np.load(path) as d:
        return [str(f) for f in d["frame_ids"]], np.asarray(d["x"])
