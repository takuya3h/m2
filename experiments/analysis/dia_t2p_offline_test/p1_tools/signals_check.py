"""受け取った工程塔の信号の照合（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task C、完了判定 g・h）。

h: 写した信号の sha256 が対の契約の印と一致し、フレームの集合が Fold A の split の術具注釈のあるフレームと一致し、次元が八、
   seed が三つ。交差適合ありの信号は、印の「どの半分の塔がどの動画に出したか」で、各動画がその塔の学んだ動画に入っていない
g: 入れ替えの信号について、値の集まり（行を並べ直した多重集合）の hash が予測（交差適合なし）と一致し、
   対応が変わった割合（フレームの行が予測の行と違う割合）を記録する

関数は Task B の対照（過去の九次元の信号と一バイト変えた写し）と Task C の本番で同じものを使う。
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def fold_frames(split: str) -> set[str]:
    ann = C.read_json(C.ANN_DIR / f"instances_{split}.json")
    return {Path(im["file_name"]).stem for im in ann["images"]}


def hash_ok(path, expected_sha256: str) -> dict:
    got = C.sha256(path)
    return {"path": str(path), "sha256": got, "expected": expected_sha256, "ok": got == expected_sha256,
            "bytes": Path(path).stat().st_size}


def shape_ok(path, split: str, dim: int = 8) -> dict:
    ids, x = C.load_signal(path)
    want = fold_frames(split)
    got = set(ids)
    return {"n_rows": len(ids), "n_unique": len(got), "dim": int(x.shape[1]) if x.ndim == 2 else None,
            "dim_ok": x.ndim == 2 and x.shape[1] == dim, "finite": bool(np.isfinite(x).all()),
            "frames_equal_fold": got == want and len(ids) == len(got), "missing": len(want - got), "extra": len(got - want),
            "videos": sorted({C.video_of(f) for f in got})}


def multiset_hash(x: np.ndarray) -> str:
    """行の多重集合の hash（行を辞書順に並べ直してから hash する）。"""
    x = np.ascontiguousarray(np.asarray(x, dtype=np.float32))
    order = np.lexsort(x.T[::-1])
    return hashlib.sha256(x[order].tobytes()).hexdigest()


def shuffle_check(shuffle_path, pred_path) -> dict:
    sid, sx = C.load_signal(shuffle_path)
    pid, px = C.load_signal(pred_path)
    pmap = {f: i for i, f in enumerate(pid)}
    same_frames = set(sid) == set(pid) and len(sid) == len(pid)
    aligned = px[[pmap[f] for f in sid]] if same_frames else None
    changed = float(np.mean(np.any(sx != aligned, axis=1))) if same_frames else None
    same_video_src = None
    return {"same_frames": same_frames, "multiset_hash_shuffle": multiset_hash(sx), "multiset_hash_pred": multiset_hash(px),
            "multiset_equal": multiset_hash(sx) == multiset_hash(px), "changed_fraction": changed,
            "same_video_src": same_video_src, "n": len(sid)}


def crossfit_ok(producer_of_video: dict[str, str], trained_videos: dict[str, list[str]], train_videos: list[str]) -> dict:
    """train の各動画について、信号を出した塔の学んだ動画の集合にその動画が無いこと。全ての train の動画に出した塔が在ること。"""
    bad = [v for v, t in producer_of_video.items() if v in set(trained_videos.get(t, []))]
    missing = sorted(set(train_videos) - set(producer_of_video))
    return {"violations": bad, "videos_without_producer": missing, "ok": not bad and not missing}


def controls() -> dict:
    """Task B の対照。過去の九次元の信号（T-2026-10-18 の final と T-2026-10-19 の shuffle）を読むだけで使う。"""
    old = Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-18-stage2-pilot-folda/signals/final")
    sh = Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle")
    out = {}
    # g: 入れ替えの信号では多重集合が一致し割合が正、予測そのものでは割合が零
    out["g_shuffle_vs_pred"] = shuffle_check(sh / "P0_val.npz", old / "P0_val.npz")
    out["g_pred_vs_pred"] = shuffle_check(old / "P0_val.npz", old / "P0_val.npz")
    # h: sha256 の一致と、一バイト変えた写しでの不一致
    src = old / "P0_val.npz"
    sha = C.sha256(src)
    tmp = C.STORE / "b_controls" / "P0_val_1byte.npz"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    data = bytearray(src.read_bytes())
    data[len(data) // 2] ^= 0x01
    tmp.write_bytes(bytes(data))
    out["h_hash_same"] = hash_ok(src, sha)
    out["h_hash_1byte"] = hash_ok(tmp, sha)
    out["h_shape_val_dim9"] = shape_ok(src, "val", dim=9)
    out["h_shape_val_dim8_expected_fail"] = shape_ok(src, "val", dim=8)
    out["h_shape_train_as_val_expected_fail"] = shape_ok(old / "P0_train.npz", "val", dim=9)
    # h（交差適合）: 学んだ動画に出した塔があれば落ちる
    tv = C.fold_a()["train"]
    halves = {"h0": tv[:5], "h1": tv[5:]}
    good = {v: ("h1" if v in halves["h0"] else "h0") for v in tv}
    bad = {v: ("h0" if v in halves["h0"] else "h1") for v in tv}
    out["h_crossfit_good"] = crossfit_ok(good, halves, tv)
    out["h_crossfit_final_tower_as_cf"] = crossfit_ok({v: "final" for v in tv}, {"final": tv, **halves}, tv)
    out["h_crossfit_bad"] = crossfit_ok(bad, halves, tv)
    g1, g0 = out["g_shuffle_vs_pred"], out["g_pred_vs_pred"]
    out["pass"] = bool(g1["multiset_equal"] and g1["changed_fraction"] > 0 and g0["changed_fraction"] == 0.0 and g0["multiset_equal"]
                       and out["h_hash_same"]["ok"] and not out["h_hash_1byte"]["ok"]
                       and out["h_shape_val_dim9"]["frames_equal_fold"] and out["h_shape_val_dim9"]["dim_ok"]
                       and not out["h_shape_val_dim8_expected_fail"]["dim_ok"]
                       and not out["h_shape_train_as_val_expected_fail"]["frames_equal_fold"]
                       and out["h_crossfit_good"]["ok"] and not out["h_crossfit_final_tower_as_cf"]["ok"]
                       and not out["h_crossfit_bad"]["ok"])
    return out


if __name__ == "__main__":
    ctl = controls()
    C.write_json(C.DEST / "b_signal_controls.json", ctl)
    print({k: (v.get("ok", v.get("changed_fraction")) if isinstance(v, dict) else v) for k, v in ctl.items()})
