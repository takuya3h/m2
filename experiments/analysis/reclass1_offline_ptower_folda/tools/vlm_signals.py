"""VLM の答えの受け取り・G3 の検査・数値化（非公式 T-2026-12-07-reclass1-offline-ptower-folda、SPEC §4）。本体の .venv。

受け取りの場所: O/vlm_answers（andrew の上、repo の外）。生成は別のホストの別の契約（T-2026-12-07-vlm-frame-choice-answers-bengio）が行い、
本契約は読むだけである。答えのファイルの形は、生成の側のファイルに付く定義（questions.json）と完了の印（DONE.json）から読む:
<動画>.csv（列 frame・質問の記号…・parse_failed）、questions.json（質問ごとの記号と選択肢の数 n_options）、DONE.json（件数と hash）。

    check   G3: 完了の印のファイルの hash と件数が受け取ったファイルと合い、答えのフレームの集合と Fold A の train と val の
            フレームの集合の集合差が両方向とも空であること。結果を --out に書く。合わなければ終了コード 3
    build   数値化: 質問ごとに選んだ選択肢を 1、ほかを 0 にした並び（選択肢の数の次元）を質問の順に並べ、最後に解析の失敗の印 1 を
            足す。解析に失敗したフレームは全て 0 にして印を 1 にする。O/signals/vlm/vec_{train,val}.npz と、T→P の対応表
            （seed 42）でフレームとの対応だけを入れ替えた vec_shuffle_{train,val}.npz を書く
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
import rc_common as R
from rc_common import C

ANS = R.O / "vlm_answers"
MAP = Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle")


def fold_frames():
    split = C.fold_a()
    return {p: [f for _, fr, _ in C.phase_sequences(split[p]) for f in fr] for p in ("train", "val")}, split


def read_answers():
    q = json.loads((ANS / "questions.json").read_text())
    keys = [x["id"] for x in q["questions"]]
    nopt = {x["id"]: int(x["n_options"]) for x in q["questions"]}
    rows = {}
    for path in sorted(ANS.glob("*.csv")):
        with path.open() as fh:
            rd = csv.DictReader(fh)
            assert rd.fieldnames == ["frame", *keys, "parse_failed"], (path, rd.fieldnames)
            for r in rd:
                f = Path(r["frame"]).stem
                if f in rows:
                    raise SystemExit(f"同じフレームが二度ある: {f}")
                rows[f] = r
    return q, keys, nopt, rows


def cmd_check(a):
    fr, split = fold_frames()
    out = {"answers_dir": str(ANS), "exists": ANS.is_dir()}
    done = ANS / "DONE.json"
    if not done.exists() or not (ANS / "questions.json").exists():
        out.update(ok=False, reason="完了の印か定義のファイルが無い", files=sorted(p.name for p in ANS.glob("*")) if ANS.is_dir() else [])
        R.write_json(a.out, out)
        print(json.dumps(out, ensure_ascii=False))
        sys.exit(3)
    marker = json.loads(done.read_text())
    hashes = {}
    for name, sha in marker["files"].items():
        p = ANS / name
        hashes[name] = {"expected": sha, "got": C.sha256(p) if p.exists() else None}
    qsha = C.sha256(ANS / "questions.json")
    q, keys, nopt, rows = read_answers()
    got = set(rows)
    exp = set(fr["train"]) | set(fr["val"])
    per_video = {}
    for f in rows:
        per_video[C.video_of(f)] = per_video.get(C.video_of(f), 0) + 1
    fails = sum(1 for r in rows.values() if r["parse_failed"] == "1")
    out.update(marker=marker, hashes=hashes, questions_sha256=qsha,
               questions_sha256_matches=qsha == marker.get("questions_json_sha256"),
               all_hashes_match=all(h["expected"] == h["got"] for h in hashes.values()),
               frames_answers=len(rows), frames_fold=len(exp), missing_from_answers=len(exp - got),
               extra_in_answers=len(got - exp), test_in_answers=sorted({C.video_of(f) for f in got} & C.TEST_VIDEOS),
               marker_total_matches=marker["frames"]["total"] == len(rows), per_video=per_video,
               control_real_video={"video": "09", "count": per_video.get("09", 0)},
               control_no_video={"video": "99", "count": per_video.get("99", 0)},
               parse_failed=fails, keys=keys, n_options=nopt)
    out["ok"] = (out["all_hashes_match"] and out["questions_sha256_matches"] and out["missing_from_answers"] == 0
                 and out["extra_in_answers"] == 0 and not out["test_in_answers"] and out["marker_total_matches"])
    R.write_json(a.out, out)
    print(json.dumps({k: out[k] for k in ("ok", "frames_answers", "frames_fold", "missing_from_answers", "extra_in_answers",
                                          "all_hashes_match", "questions_sha256_matches", "parse_failed")}, ensure_ascii=False))
    if not out["ok"]:
        sys.exit(3)


def cmd_build(a):
    fr, _ = fold_frames()
    q, keys, nopt, rows = read_answers()
    dim = sum(nopt.values()) + 1
    rep = {"questions_sha256": C.sha256(ANS / "questions.json"), "keys": keys, "n_options": nopt, "dim": dim, "parts": {}}
    for part in ("train", "val"):
        frames = fr[part]
        x = np.zeros((len(frames), dim), np.float32)
        fails = 0
        for i, f in enumerate(frames):
            r = rows[f]
            if r["parse_failed"] == "1":
                x[i, -1] = 1.0
                fails += 1
                continue
            off = 0
            for k in keys:
                v = int(r[k])
                assert 1 <= v <= nopt[k], (f, k, v)
                x[i, off + v - 1] = 1.0
                off += nopt[k]
        out = R.O / f"signals/vlm/vec_{part}.npz"
        sha = C.save_signal(out, frames, x)
        mp = json.loads((MAP / f"mapping_{part}.json").read_text())["mapping"]
        assert set(mp) == set(frames)
        ix = {f: i for i, f in enumerate(frames)}
        xs = x[np.array([ix[mp[f]] for f in frames])]
        outs = R.O / f"signals/vlm/vec_shuffle_{part}.npz"
        shas = C.save_signal(outs, frames, xs)
        same = np.all(x == xs, 1)
        rep["parts"][part] = {"frames": len(frames), "parse_failed": fails, "vec": str(out), "vec_sha256": sha,
                              "shuffle": str(outs), "shuffle_sha256": shas,
                              "shuffle_frac_value_changed": float(1 - same.mean()),
                              "mapping_sha256": C.sha256(MAP / f"mapping_{part}.json")}
    R.write_json(a.out, rep)
    print(json.dumps(rep, ensure_ascii=False)[:800])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "build"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    {"check": cmd_check, "build": cmd_build}[a.cmd](a)


if __name__ == "__main__":
    main()
