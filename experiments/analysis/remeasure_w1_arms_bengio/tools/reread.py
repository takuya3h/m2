"""Task A-2: VLM の答えの読み直し（非公式 T-2026-12-08-remeasure-w1-arms-bengio、SPEC §4、完了判定 a・b）。本体の .venv。

入力: VLM の契約が保存した出力の原文のうち本番の生成（raw/generate-<プロンプトの hash 16 桁>/<動画>/part-*.jsonl の各行の raw）。
repeat・format の原文は読まない。前の版の答え（answers/<動画>.csv）は読むだけで書き換えない。

規則（利用者の決定 2026-12-08）: 出力を JSON として読み、鍵の文字列の前後のスペース・タブ・改行（" \\t\\r\\n"）を除く。そのうえで前の版と
同じ検査（VLM の契約の common.validate と同じ: 十二の記号がそろう、値が整数で選択肢の範囲の中）を行う。ほかの補完はしない。
鍵が変わらない出力では前の版と同じ結果になる（同じ鍵が二度あれば後の値。json.loads の dict と同じ）。

出力: 版を分けた別のファイル O/vlm_answers_v2_keystrip/<動画>.csv（列は前の版と同じ）、questions.json（前の版の写し）、
REREAD.json（規則・件数・各ファイルの sha256）。repo には件数と hash だけを --out に書く（答えの中身は書かない）。

    .venv/bin/python …/reread.py --out experiments/analysis/remeasure_w1_arms_bengio/a_reread.json
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import shutil
from collections import Counter
from pathlib import Path

import rw_common as W

V = W.vlm_common()
KEYS, N_OPTIONS = V.KEYS, V.N_OPTIONS
WS = " \t\r\n"
ANS = W.VLM_STORE / "answers"
OUT_DIR = W.O / "vlm_answers_v2_keystrip"


class _Pairs(list):
    pass


def validate_v2(text: str):
    """鍵の前後の空白を除いてから、前の版と同じ検査。戻り値 (値, 理由, 鍵の除去で同じ名前になった数)。"""
    try:
        pairs = json.loads(text.strip(), object_pairs_hook=_Pairs)
    except ValueError:
        return None, "json", 0
    if not isinstance(pairs, _Pairs):
        return None, "keys", 0
    stripped = [(k.strip(WS), v) for k, v in pairs]
    collide = len({k for k, _ in pairs}) - len({k for k, _ in stripped})
    value = dict(stripped)
    if set(value) != set(KEYS) or len(value) != len(KEYS):
        return None, "keys", collide
    for key in KEYS:
        v = value[key]
        if isinstance(v, bool) or not isinstance(v, int):
            return None, f"type:{key}", collide
        if not 1 <= v <= N_OPTIONS[key]:
            return None, f"range:{key}", collide
    return value, None, collide


def read_old_answers():
    rows = {}
    for path in sorted(ANS.glob("*.csv")):
        with path.open() as fh:
            rd = csv.DictReader(fh)
            assert rd.fieldnames == ["frame", *KEYS, "parse_failed"], (path, rd.fieldnames)
            for r in rd:
                if r["frame"] in rows:
                    raise SystemExit(f"前の版の答えに同じフレームが二度ある: {r['frame']}")
                rows[r["frame"]] = r
    return rows


def read_raw(gen_dir: Path):
    rows, videos = {}, []
    for vdir in sorted(p for p in gen_dir.iterdir() if p.is_dir()):
        videos.append(vdir.name)
        for part in sorted(vdir.glob("part-*.jsonl")):
            for line in part.read_text().splitlines():
                r = json.loads(line)
                if r["frame"] in rows:
                    raise SystemExit(f"原文に同じフレームが二度ある: {r['frame']}")
                rows[r["frame"]] = r
    return rows, videos


def as_answer(value):
    return None if value is None else [int(value[k]) for k in KEYS]


def old_answer(r):
    return None if r["parse_failed"] == "1" else [int(r[k]) for k in KEYS]


def diff_count(a: dict, b: dict, frames):
    return sum(1 for f in frames if a[f] != b[f])


def write_csv(path: Path, items):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["frame", *KEYS, "parse_failed"])
    for frame, ans in items:
        w.writerow([frame, *([""] * len(KEYS)), 1] if ans is None else [frame, *ans, 0])
    tmp = path.with_name(f".{path.name}.partial")
    tmp.write_text(buf.getvalue())
    tmp.replace(path)


def synthetic_controls():
    ok = {k: 1 for k in KEYS}
    pads = [(" ", ""), ("", "\t"), ("\n", " "), ("  ", "\r\n")] * 3       # json.dumps が \t・\n・\r をエスケープして書く
    spaced_keys = {f"{pad}{k}{post}": 1 for (pad, post), k in zip(pads, KEYS)}
    spaced = json.dumps(spaced_keys)
    spaced_bad = json.dumps({k: (99 if k.strip(WS) == KEYS[1] else v) for k, v in spaced_keys.items()})
    numeric = "{" + ", ".join(f'"{i + 1}": 1' for i in range(len(KEYS))) + "}"
    cases = {"plain": json.dumps(ok), "spaced_keys": spaced, "spaced_keys_out_of_range": spaced_bad, "numeric_keys": numeric}
    out = {}
    for name, text in cases.items():
        o, oe = V.validate(text)
        n, ne, _ = validate_v2(text)
        out[name] = {"old_ok": o is not None, "old_reason": oe, "new_ok": n is not None, "new_reason": ne}
    out["pass"] = (out["plain"]["old_ok"] and out["plain"]["new_ok"]
                   and not out["spaced_keys"]["old_ok"] and out["spaced_keys"]["new_ok"]
                   and not out["spaced_keys_out_of_range"]["new_ok"]
                   and out["spaced_keys_out_of_range"]["new_reason"] == f"range:{KEYS[1]}"
                   and not out["numeric_keys"]["old_ok"] and not out["numeric_keys"]["new_ok"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--expected-old-failures", type=int, default=2747, help="SPEC 完了判定 a（VLM の契約の記録）")
    ap.add_argument("--predicted-newly-readable", type=int, default=1895, help="SPEC §6 の予測 5")
    a = ap.parse_args()
    done = json.loads((ANS / "DONE.json").read_text())
    gen_dir = W.VLM_STORE / f"raw/generate-{done['prompt_sha256'][:16]}"
    old = read_old_answers()
    raw, videos = read_raw(gen_dir)
    read_videos = W.C.assert_no_test(videos, "reread")
    frames = sorted(raw)
    if set(frames) != set(old) or len(frames) != done["frames"]["total"]:
        raise SystemExit(f"原文と前の版の答えのフレームの集合が違う: raw {len(frames)}, old {len(old)}, DONE {done['frames']['total']}")

    reasons_old, reasons_new = Counter(), Counter()
    old_from_raw, new, prev = {}, {}, {}
    mismatch_old_rule, collide_frames, raw_record_mismatch = [], 0, 0
    for f in frames:
        text = raw[f]["raw"]
        ov, oe = V.validate(text)
        nv, ne, collide = validate_v2(text)
        old_from_raw[f], new[f], prev[f] = as_answer(ov), as_answer(nv), old_answer(old[f])
        if oe:
            reasons_old[oe.split(":")[0] if oe.startswith("type") else oe] += 1
        if ne:
            reasons_new[ne] += 1
        if old_from_raw[f] != prev[f]:
            mismatch_old_rule.append(f)
        if (raw[f]["parse_error"] or None) != oe:
            raw_record_mismatch += 1
        collide_frames += collide > 0

    old_fail = {f for f in frames if old_from_raw[f] is None}
    new_fail = {f for f in frames if new[f] is None}
    both_ok = [f for f in frames if f not in old_fail and f not in new_fail]
    newly_readable = sorted(old_fail - new_fail)
    newly_failing = sorted(new_fail - old_fail)

    # b の空振りでないことの確認: 写しの答えを一件書き換えると差が一件になる
    tampered = dict(new)
    f0 = both_ok[0]
    tampered[f0] = [tampered[f0][0] % N_OPTIONS[KEYS[0]] + 1, *tampered[f0][1:]]
    b_control_diff = diff_count(prev, tampered, both_ok)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = {}
    for video in read_videos:
        vf = [f for f in frames if W.C.video_of(f) == video]
        path = OUT_DIR / f"{video}.csv"
        write_csv(path, [(f, new[f]) for f in vf])
        files[path.name] = W.C.sha256(path)
    shutil.copyfile(ANS / "questions.json", OUT_DIR / "questions.json")
    files["questions.json"] = W.C.sha256(OUT_DIR / "questions.json")
    manifest = "".join(f"{files[n]}  {n}\n" for n in sorted(files))
    manifest_sha = hashlib.sha256(manifest.encode()).hexdigest()
    by_part = {p: {"old_fail": sum(1 for f in old_fail if W.C.video_of(f) in vids),
                   "new_fail": sum(1 for f in new_fail if W.C.video_of(f) in vids)}
               for p, vids in (("train", V.TRAIN), ("val", V.VAL))}
    rep = {
        "task_id": W.TASK_ID, "rule": "json.loads 後に鍵の前後の ' \\t\\r\\n' を除き、common.validate と同じ検査（ほかの補完なし）",
        "input_raw_dir": str(gen_dir), "input_old_answers": str(ANS), "output_dir": str(OUT_DIR),
        "videos_read": read_videos, "frames": len(frames), "done_total": done["frames"]["total"],
        "old_rule_reproduces_old_answers": not mismatch_old_rule, "old_rule_mismatch_frames": len(mismatch_old_rule),
        "raw_record_parse_error_mismatch": raw_record_mismatch,
        "old_failures": len(old_fail), "old_failures_expected": a.expected_old_failures,
        "old_failures_match_record": len(old_fail) == a.expected_old_failures,
        "old_reasons": dict(sorted(reasons_old.items())),
        "new_failures": len(new_fail), "new_reasons": dict(sorted(reasons_new.items())),
        "newly_readable": len(newly_readable), "predicted_newly_readable": a.predicted_newly_readable,
        "newly_readable_matches_prediction": len(newly_readable) == a.predicted_newly_readable,
        "newly_failing": len(newly_failing), "frames_with_key_collision_after_strip": collide_frames,
        "by_part": by_part,
        "b_frames_ok_under_both": len(both_ok), "b_answer_diff": diff_count(prev, new, both_ok),
        "b_control_one_changed_diff": b_control_diff,
        "a_synthetic_controls": synthetic_controls(),
        "files_sha256": files, "manifest_sha256": manifest_sha,
    }
    rep["a_pass"] = (rep["old_rule_reproduces_old_answers"] and rep["old_failures_match_record"]
                     and rep["newly_failing"] == 0 and rep["a_synthetic_controls"]["pass"])
    rep["b_pass"] = rep["b_answer_diff"] == 0 and b_control_diff == 1
    (OUT_DIR / "REREAD.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
    W.write_json(a.out, rep)
    print(json.dumps({k: rep[k] for k in ("frames", "old_rule_reproduces_old_answers", "old_failures", "old_reasons",
                                          "new_failures", "new_reasons", "newly_readable", "newly_failing",
                                          "b_answer_diff", "b_control_one_changed_diff", "a_pass", "b_pass",
                                          "manifest_sha256")}, ensure_ascii=False, indent=1))
    print("synthetic", json.dumps(rep["a_synthetic_controls"], ensure_ascii=False))


if __name__ == "__main__":
    main()
