"""Task A: 開始状態と材料の実在（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、完了判定 a）。GPU を使わない。

材料の一覧（名前、在りか、バイト数、sha256）と、Fold A の train・val・test の画像の数と動画の集合を a_materials.json に書く。
画像の hash は、split ごとにファイル名の昇順で各画像の sha256 を並べた文字列の sha256。
陽性・陰性の対照: 実在の動画番号（04）で一件以上、存在しない動画番号（99）で零件。

    .venv/bin/python experiments/analysis/dia_p2t_offline_test/tools/a_materials.py
"""
from __future__ import annotations

import hashlib
import shutil
import socket
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

CEB = C.ROOT / "experiments/analysis/dtower_class_error_breakdown/tools"


def item(name: str, path: Path, **extra) -> dict:
    path = Path(path)
    return {"name": name, "path": str(path), "exists": path.exists(),
            "bytes": path.stat().st_size if path.exists() else None,
            "sha256": C.sha256(path) if path.is_file() else None, **extra}


def images(split: str) -> dict:
    ann = C.read_json(C.ANN_DIR / f"instances_{split}.json")
    files = sorted(im["file_name"] for im in ann["images"])
    h, total, missing, by_video = hashlib.sha256(), 0, [], {}
    for f in files:
        p = C.EGO_ROOT / f
        if not p.exists():
            missing.append(f)
            continue
        total += p.stat().st_size
        h.update(f"{f}\t{C.sha256(p)}\n".encode())
        v = C.video_of(f)
        by_video[v] = by_video.get(v, 0) + 1
    return {"split": split, "root": str(C.EGO_ROOT), "n_images": len(files), "n_annotations": len(ann["annotations"]),
            "missing_files": len(missing), "bytes": total, "sha256_of_list": h.hexdigest(), "by_video": by_video,
            "videos": sorted(by_video), "videos_equal_fold": sorted(by_video) == sorted(C.fold_a()[split])}


def count_video(video: str) -> int:
    n = 0
    for split in C.SPLITS:
        ann = C.read_json(C.ANN_DIR / f"instances_{split}.json")
        n += sum(1 for im in ann["images"] if C.video_of(im["file_name"]) == video)
    return n


def sh(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def main():
    venv = C.BODY / ".venv-relation-detr/bin/python"
    out = {"task_id": C.TASK_ID, "host": socket.gethostname(), "branch": C.git("branch", "--show-current"),
           "head": C.git("rev-parse", "HEAD"), "origin_phase0": C.git("rev-parse", "origin/phase0"),
           "sync_pause": (C.ROOT / ".sync-pause").read_text() if (C.ROOT / ".sync-pause").exists() else None,
           "gpus": sh(["nvidia-smi", "--query-gpu=index,name,memory.total", "--format=csv,noheader"]).splitlines(),
           "store": str(C.STORE), "store_free_bytes": shutil.disk_usage(C.STORE).free,
           "fold_a": C.fold_a()}
    out["materials"] = [
        item("検出塔の checkpoint（D*-COCO Fold A seed 42）", C.DET_CKPT, expected_sha256=C.DET_SHA256),
        *[item(f"Fold A の {s} の注釈", C.ANN_DIR / f"instances_{s}.json") for s in C.SPLITS],
        *[item(f"工程のマニフェスト {s}", C.MANIFEST_DIR / f"{s}.json") for s in (*C.SPLITS, "phase_vocab")],
        item("検出の側の仮想環境の python", venv, resolves_to=str(venv.resolve()),
             version=sh([str(venv), "-c", "import sys, torch; print(sys.version.split()[0], torch.__version__)"])),
        item("過去の測定の道具 run_pd_fix.sh", C.ROOT / "scripts/stage2pilot/run_pd_fix.sh"),
        item("過去の測定の道具 pd_model.py", C.ROOT / "scripts/stage2pilot/pd_model.py"),
        item("過去の測定の道具 pd_eval.py", C.ROOT / "scripts/stage2pilot/pd_eval.py"),
        item("過去の測定の道具 det_metrics.py", C.ROOT / "scripts/stage2pilot/det_metrics.py"),
        item("過去の測定の道具 train_t1b.py（本契約で選択肢を一つ足した後）", C.ROOT / "scripts/train_t1b.py",
             before_sha256="501f4413ec29e7edd8b9a9d433d38dccf4e3424bc0b68f58f8a986a098a228f0"),
        item("過去の測定の設定 pd_clsbias_lin_d9.py", C.ROOT / "configs/stage2pilot/pd_clsbias_lin_d9.py"),
        item("過去の測定の設定 pd_film_d9.py", C.ROOT / "configs/stage2pilot/pd_film_d9.py"),
        item("取り違えの集計の道具 c_decomp.py（11-22）", CEB / "c_decomp.py"),
        item("取り違えの集計の道具 common.py（11-22）", CEB / "common.py"),
        item("取り違えの集計の記録 decomp_T2_A.json（11-22）", C.ROOT / "experiments/analysis/dtower_class_error_breakdown/c/decomp_T2_A.json"),
    ]
    out["materials_all_exist"] = all(m["exists"] for m in out["materials"])
    out["det_ckpt_sha256_ok"] = out["materials"][0]["sha256"] == C.DET_SHA256
    out["images"] = {s: images(s) for s in C.SPLITS}
    out["control_video_04"] = count_video("04")
    out["control_video_99"] = count_video("99")
    out["pass"] = bool(out["materials_all_exist"] and out["det_ckpt_sha256_ok"]
                       and all(v["missing_files"] == 0 and v["videos_equal_fold"] for v in out["images"].values())
                       and out["control_video_04"] > 0 and out["control_video_99"] == 0)
    C.write_json(C.DEST / "a_materials.json", out)
    print({s: (v["n_images"], v["missing_files"], v["videos"], v["bytes"]) for s, v in out["images"].items()})
    print("04:", out["control_video_04"], "99:", out["control_video_99"], "pass", out["pass"], "free", out["store_free_bytes"])


if __name__ == "__main__":
    main()
