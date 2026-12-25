"""把持塔の学習に渡す手の信号の検査（SPEC 4 章、完了判定 g、G3）と M-4。本体の .venv、CPU だけ。
    gtm_signals.py check [--mark]       交差適合の違反、フレームの集合の一致、対照。違反が 0 なら --mark で signals/TRAIN_READY.json を書く（把持塔の学習はこれを待つ）
    gtm_signals.py content              全体の塔の信号（insample/all_on_train）と中身が同じフレームが無いこと（andrew だけ）
    gtm_signals.py m4                   M-4: 持たれた術具について、持つ手の予測の画素の数が閾値以上の割合
違反 = そのフレームの動画を学習した塔が出した信号。塔の学習の動画は、信号の記録の重みの sha256 を学習の記録（metrics.json と config.json）と突き合わせて引く。"""
from __future__ import annotations

import collections
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gtm_common as C  # noqa: E402

TRAIN = ["H2_onH1_train", "H1_onH2_train"]
READY = C.SIG / "TRAIN_READY.json"
FULL_SHA = "101c9944b301f6e99fa02bd10eb40cbfa941bb3fae416c9fe165123c8bfe9898"      # 前の契約の C-2（seed 42、全体の塔）。bengio には学習の記録が無いので値で持つ


def towers():
    """重みの sha256 → (run の名前, 学習した動画)"""
    out = {FULL_SHA: ("ght15_hmm_C2_seed42", C.FOLD_A["train"])}
    for m in sorted(C.RUNS.glob("*/metrics.json")):
        d, c = C.load(m), C.load(m.parent / "config.json")
        out[d["best_ckpt_sha256"]] = (m.parent.name, c["train_videos"])
    return out


def provenance(prefixes):
    """フレーム → (信号のファイル, 塔, その塔が学習した動画)"""
    tw, out, dup = towers(), {}, 0
    for p in prefixes:
        r = C.load(str(p) + "_report.json")
        name, videos = tw[r["ckpt_sha256"]]
        for s in C.load(str(p) + "_hand_index.json")["frames"]:
            dup += s in out
            out[s] = (Path(p).name, name, videos)
    return out, dup


def violations(pv):
    return sorted(s for s, (_, _, v) in pv.items() if C.video(s) in v)


def check(mark):
    pv, dup = provenance([C.SIG / p for p in TRAIN])
    bad = violations(pv)
    want = {k: {i["stem"] for i in C.load(C.ANN / f"withextra/G3fb_{k}.json")["images"]} for k in ("train", "val")}
    va = provenance([C.SIG / "all_val"])[0]
    mix = dict(pv)
    k = sorted(pv)[:: len(pv) // 5][:5]
    for s in k:                                                   # 対照: 全体の塔の信号を 5 フレーム混ぜた写し
        mix[s] = ("all_on_train", *towers()[FULL_SHA])
    shas = {p: [C.load(str(C.SIG / p) + "_report.json")["hand_u8_sha256"], C.sha256(str(C.SIG / p) + "_hand.u8")] for p in TRAIN}
    toks = {p: [C.load(str(C.SIG / p) + "_report.json")["tok_sha256"], C.sha256(str(C.SIG / p) + "_tok.npz")] for p in TRAIN}
    res = {"task_id": C.TASK, "written_at": C.now(), "train_frames": len(pv), "duplicated_frames": dup, "violations": len(bad), "violation_examples": bad[:5],
           "frames_by_tower": {f"{t}（学習 {'・'.join(v)}）": n for (t, v), n in collections.Counter((t, tuple(v)) for _, t, v in pv.values()).items()},
           "train_set_equal": set(pv) == want["train"], "train_missing": len(want["train"] - set(pv)), "train_extra": len(set(pv) - want["train"]), "val_set_equal_or_superset": want["val"] <= set(va), "val_frames": len(want["val"]),
           "val_signal_frames": len(va), "val_signal_frames_not_in_grasp_val": sorted(set(va) - want["val"]), "val_tower": sorted({t for _, t, _ in va.values()}), "val_tower_trained_on_val": len(violations(va)),
           "files_match_report_sha256": all(a == b for a, b in [*shas.values(), *toks.values()]), "control_mixed_full_tower_5_frames": {"violations": len(violations(mix)), "frames": violations(mix)}}
    ok = not bad and not dup and res["train_set_equal"] and res["val_set_equal_or_superset"] and not res["val_tower_trained_on_val"] and res["files_match_report_sha256"] and len(violations(mix)) == 5
    res["G3"] = "通過" if ok else "不通過"
    C.write_json(C.GT / "signals_check.json", res)
    if ok and mark:
        C.write_json(READY, {"written_at": C.now(), "G3": res["G3"], "check": str(C.GT / "signals_check.json")})
    print(res)
    sys.exit(0 if ok else 1)


def u8(p):
    x = C.load(str(p) + "_hand_index.json")
    return np.memmap(str(p) + "_hand.u8", dtype=np.uint8, mode="r", shape=tuple(x["shape"])), {s: i for i, s in enumerate(x["frames"])}


def content():
    full, fi = u8(C.GT / "insample/all_on_train")
    same, both_zero, n = [], 0, 0
    for p in TRAIN:
        m, ix = u8(C.SIG / p)
        for s, i in ix.items():
            a, b = np.asarray(m[i]), np.asarray(full[fi[s]])
            n += 1
            if np.array_equal(a, b):
                both_zero += not a.any()
                if a.any():
                    same.append(s)
    k = next(iter(fi))
    res = {"task_id": C.TASK, "written_at": C.now(), "frames": n, "identical_nonzero": len(same), "identical_both_zero": both_zero, "control_full_vs_itself": bool(np.array_equal(full[fi[k]], full[fi[k]]))}
    C.write_json(C.GT / "signals_content.json", res)
    print(res)


def m4():
    tau = C.load(C.REC / "crop_threshold.json")["threshold"]["tau"]
    out = {"task_id": C.TASK, "written_at": C.now(), "tau": tau, "rule": "左手の術具は自分の左手、右手の術具は自分の右手、両手の術具は両方の予測の画素の数（手の channel で値が 128 以上）が閾値以上"}
    for part, ps in (("val", [C.SIG / "all_val"]), ("train_crossfit", [C.SIG / p for p in TRAIN]), ("train_insample_full_tower", [C.GT / "insample/all_on_train"]), ("val_gt", [C.SIG / "gt_val"]), ("train_gt", [C.SIG / "gt_train"])):
        px = {}
        for p in ps:
            if not Path(str(p) + "_tok.npz").exists():
                continue
            z = np.load(str(p) + "_tok.npz")
            px.update(zip(map(str, z["frame_ids"]), z["hand_px"]))
        if not px:
            continue
        d = C.load(C.ANN / f"withextra/G3fb_{part.split('_')[0]}.json")
        stem = {i["id"]: i["stem"] for i in d["images"]}
        hit = collections.defaultdict(list)
        for a in d["annotations"]:
            c = a["category_id"]
            if c <= 3:
                h = px[stem[a["image_id"]]]
                hit[c].append(bool(h[c - 1] >= tau) if c <= 2 else bool((h >= tau).all()))
        al = sum(hit.values(), [])
        out[part] = {"tools": len(al), "share": float(np.mean(al)), "missed": int(len(al) - sum(al)), "by_class": {n: {"tools": len(hit[c]), "share": float(np.mean(hit[c])), "missed": int(len(hit[c]) - sum(hit[c]))} for c, n in ((1, "左手"), (2, "右手"), (3, "両手"))}}
    C.write_json(C.REC / "m4.json", out)
    for k, v in out.items():
        print(k, v)


if __name__ == "__main__":
    {"check": lambda: check("--mark" in sys.argv), "content": content, "m4": m4}[sys.argv[1]]()
