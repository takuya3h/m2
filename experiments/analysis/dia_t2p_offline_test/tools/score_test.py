"""Task H: test の採点（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC §2.7・完了判定 j・k）。本体の .venv。

順序（SPEC §2.7）: 全ての構成の選定を終えて選定の記録を分岐に push → baseline（工程塔単独と空の腕）の test を採点 → w を記録して push
→ 予測と入れ替えの腕の test を採点。採点は構成と seed ごとに一度（記録が在れば採点しない）。

鍵: 採点の前に、選定の記録（tower_selection.json・arm_selection.json）が版管理に在り、作業ツリーで変わっておらず、
その commit が origin の分岐に含まれることを確かめる。予測と入れ替えの腕では w の記録（w_record.json）も同じく確かめる。
鍵が通らなければ test を一行も読まない。

    baseline          工程塔単独と空の腕を採点（seed ごと）
    arms              予測（交差適合なし・あり）と入れ替えの腕を採点
    refuse-control    選定の記録が無い状態（別の場所を指す）で採点が拒まれることを示す（完了判定 j の空振りでないこと）
"""
from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path

import arm_train as A
import dt_common as D
import numpy as np
import phase_metrics as PM
import to_train as TT
import torch
from dt_common import C
from stage2pilot import dp_train as T  # noqa: E402

BRANCH = "feat/dia-t2p-offline-test-bengio"
SCORES = D.ANALYSIS / "test_scores"
PREDS = D.O / "test_preds"


def git(*args, check=True):
    return subprocess.run(["git", "-C", str(D.ROOT), *args], capture_output=True, text=True, check=check).stdout.strip()


def committed_and_pushed(path: Path):
    rel = str(path.relative_to(D.ROOT))
    if not path.exists():
        return {"file": rel, "ok": False, "why": "無い"}
    tracked = subprocess.run(["git", "-C", str(D.ROOT), "ls-files", "--error-unmatch", rel], capture_output=True).returncode == 0
    clean = subprocess.run(["git", "-C", str(D.ROOT), "diff", "--quiet", "HEAD", "--", rel]).returncode == 0
    commit = git("log", "-1", "--format=%H", "--", rel) if tracked else ""
    subprocess.run(["git", "-C", str(D.ROOT), "fetch", "-q", "origin", BRANCH], check=False)
    pushed = bool(commit) and subprocess.run(["git", "-C", str(D.ROOT), "merge-base", "--is-ancestor", commit,
                                              f"origin/{BRANCH}"]).returncode == 0
    ts = git("log", "-1", "--format=%cI", commit) if commit else None
    return {"file": rel, "tracked": tracked, "clean": clean, "commit": commit, "commit_time": ts, "pushed": pushed,
            "sha256": D.sha256(path), "ok": tracked and clean and pushed}


def gate(stage, sel_dir=None):
    sel_dir = Path(sel_dir or D.ANALYSIS)
    need = [sel_dir / "tower_selection.json", sel_dir / "arm_selection.json"]
    if stage == "arms":
        need.append(sel_dir / "w_record.json")
    rows = [committed_and_pushed(p) if p.exists() else {"file": str(p), "ok": False, "why": "無い"} for p in need]
    if not all(r["ok"] for r in rows):
        raise SystemExit(f"採点を拒む（記録が版管理と origin にそろっていない）: {json.dumps(rows, ensure_ascii=False)}")
    return rows


def test_data(sig=None):
    vids = D.fold()["test"]
    feats = D.load_features(D.PT_CACHE, vids, allow_test=D.TEST_KEY)
    seqs = D.sequences(vids, allow_test=D.TEST_KEY)
    if sig is None:
        return D.video_tensors(seqs, feats)
    return A.make_data(seqs, feats, sig)


def val_data(sig=None):
    vids = D.fold()["val"]
    feats = D.load_features(D.PT_CACHE, vids)
    seqs = D.sequences(vids)
    return D.video_tensors(seqs, feats) if sig is None else A.make_data(seqs, feats, sig)


def score_tower(seed, sel, groups):
    D.seed_all(seed)  # 学習と同じ決定論の設定（TF32 なし）。無いと cuDNN の既定の TF32 で logit が 1e-4 ほどずれ、際どいフレームが入れ替わる
    rec = sel["final"]["seeds"][str(seed)]
    model = TT.build().cuda()
    st = torch.load(rec["ckpt"], map_location="cpu")
    model.load_state_dict(st["model"])
    mv, _ = TT.evaluate(model, val_data(), groups)
    mt, probs = TT.evaluate(model, test_data(), groups)
    return mv, mt, probs, {"ckpt": rec["ckpt"], "ckpt_sha256": D.sha256(rec["ckpt"]), "epoch": st["epoch"],
                           "recorded_val": rec["val"]}


def score_arm(t, w, arm, seed, row, groups):
    D.seed_all(seed)  # score_tower と同じ
    rec = row["seeds"][str(seed)]
    st = torch.load(rec["ckpt"], map_location="cpu")
    head, _ = A.load_head(st["tower_ckpt"], seed)
    s_va, s_te = A.Sig(t, arm, "val"), A.Sig(t, arm, "test")
    model = A.build(t, head, s_va.dim)
    model.iface.load_state_dict(st["iface"])
    model.head.load_state_dict(st["receiver"])
    mv, _, _ = A.evaluate(model, val_data(s_va), groups)
    mt, probs, _ = A.evaluate(model, test_data(s_te), groups)
    return mv, mt, probs, {"ckpt": rec["ckpt"], "ckpt_sha256": D.sha256(rec["ckpt"]), "epoch": st["epoch"],
                           "recorded_val": rec["val"], "signal_test": s_te.record(), "tower_ckpt": st["tower_ckpt"]}


def write_score(name, seed, mv, mt, probs, info, gate_rows):
    out = SCORES / f"{name}_s{seed}.json"
    if out.exists():
        print(f"SKIP {out.name}（採点済み。採点は一度）")
        return
    pred_path = PREDS / f"{name}_s{seed}.npz"
    sha = D.save_probs(pred_path, probs)
    rec = {"name": name, "seed": seed, "scored_at": datetime.now().astimezone().isoformat(), "git_head": D.git_head(),
           "gate": gate_rows, "val_recomputed_equals_recorded": round(mv["macro_jaccard"], 12) == round(info["recorded_val"], 12),
           "val": mv, "test": mt, "test_probs": str(pred_path), "test_probs_sha256": sha, **info}
    D.write_json(out, rec)
    print(f"SCORED {name} s{seed} test macro Jaccard {mt['macro_jaccard']:.4f} val {mv['macro_jaccard']:.4f} "
          f"(recorded val {info['recorded_val']:.4f})", flush=True)


def cmd_score(a):
    rows = gate(a.cmd)
    groups = D.read_json(D.ANALYSIS / "phase_groups.json")
    tsel = D.read_json(D.ANALYSIS / "tower_selection.json")
    asel = D.read_json(D.ANALYSIS / "arm_selection.json")
    arms = ("empty",) if a.cmd == "baseline" else ("pred_noCF", "pred_CF", "shuffle")
    if a.cmd == "baseline":
        for sd in D.SEEDS:
            if not (SCORES / f"tower_s{sd}.json").exists():
                write_score("tower", sd, *score_tower(sd, tsel, groups), rows)
    for row in asel["configs"]:
        _, t, w, arm = row["key"]
        if arm not in arms:
            continue
        for sd in D.SEEDS:
            name = f"{t}_{w}_{arm}"
            if (SCORES / f"{name}_s{sd}.json").exists():
                continue
            write_score(name, sd, *score_arm(t, w, arm, sd, row, groups), rows)


def cmd_refuse_control(_):
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        try:
            gate("baseline", sel_dir=td)
            print(json.dumps({"refused": False}))
        except SystemExit as e:
            print(json.dumps({"refused": True, "message": str(e)[:200]}, ensure_ascii=False))
    try:
        D.sequences(D.fold()["test"])
        print(json.dumps({"sequences_without_key_refused": False}))
    except RuntimeError as e:
        print(json.dumps({"sequences_without_key_refused": True, "message": str(e)}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("baseline")
    sub.add_parser("arms")
    sub.add_parser("refuse-control")
    a = ap.parse_args()
    if a.cmd == "refuse-control":
        cmd_refuse_control(a)
    else:
        cmd_score(a)


if __name__ == "__main__":
    np.set_printoptions(precision=4)
    _ = (C, T, PM)
    main()
