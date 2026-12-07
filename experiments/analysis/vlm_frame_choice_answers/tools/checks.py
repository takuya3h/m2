"""完了判定 b・c・d・e・f の検査と、空振りでないことの対照。出力は件数と割合だけ。

b 全フレームに答えが在り、番号が範囲の中（対照: 範囲の外の番号を一つ入れた写しで落ちる）
c 繰り返しの一致の割合を質問ごとに（対照: 片方の答えを書き換えた写しで下がる）
d 読んだ動画の集合が Fold A の train と val と 17〜21 に含まれる（対照: test の動画を一つ混ぜると落ちる）
e andrew に届いた件数と hash が送り元と一致（対照: 一行欠いた写しは hash が合わない）
f 分岐の追跡対象に画像と答えの行が無い（対照: 答えの形の行を持つ試しのファイルを拾う。commit しない）
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (HERE, KEYS, N_OPTIONS, ROOT, STORE, TRAIN, VAL, check_videos, equidistant,  # noqa: E402
                    sha256_file, target_frames, video_of)

ANS = STORE / "answers"
VIDEOS = list(VAL) + list(TRAIN)
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".webp", ".tif", ".tiff"}
ANSWER_ROW = re.compile(r"\b\d{2}_\d_\d{4}\b[,\t ]+(?:\d{0,2}[,\t ]+){11}\d{0,2}[,\t ]+[01]\b")


def read_answers(path: Path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def check_b_rows(rows, expected_frames) -> dict:
    frames = [r["frame"] for r in rows]
    bad_range = 0
    bad_failed_flag = 0
    for r in rows:
        if r["parse_failed"] == "1":
            if any(r[k] != "" for k in KEYS):
                bad_failed_flag += 1
            continue
        if r["parse_failed"] != "0":
            bad_failed_flag += 1
            continue
        for k in KEYS:
            if not r[k].isdigit() or not 1 <= int(r[k]) <= N_OPTIONS[k]:
                bad_range += 1
    return {"rows": len(rows), "missing": len(set(expected_frames) - set(frames)),
            "extra": len(set(frames) - set(expected_frames)), "duplicates": len(frames) - len(set(frames)),
            "out_of_range": bad_range, "bad_failed_flag": bad_failed_flag,
            "parse_failed": sum(r["parse_failed"] == "1" for r in rows)}


def b_ok(res: dict) -> bool:
    return res["missing"] == res["extra"] == res["duplicates"] == res["out_of_range"] == res["bad_failed_flag"] == 0


def check_b(target):
    by_video = {}
    for split, rows in target.items():
        for f, _ in rows:
            by_video.setdefault(video_of(f), []).append(f)
    per = {v: check_b_rows(read_answers(ANS / f"{v}.csv"), by_video[v]) for v in VIDEOS}
    # 対照: 範囲の外の番号を一つ入れた写し
    rows = read_answers(ANS / "09.csv")
    i = next(j for j, r in enumerate(rows) if r["parse_failed"] == "0")
    rows[i] = {**rows[i], "A1": str(N_OPTIONS["A1"] + 1)}
    control = check_b_rows(rows, by_video["09"])
    return {"pass": all(b_ok(x) for x in per.values()),
            "rows_total": sum(x["rows"] for x in per.values()),
            "parse_failed_total": sum(x["parse_failed"] for x in per.values()),
            "per_video": per, "control_out_of_range": {"result": control, "pass": b_ok(control)}}


def agreement(first: dict, second: dict, frames) -> dict:
    out = {}
    for k in KEYS:
        same = sum(1 for f in frames if first[f] is not None and second[f] is not None and first[f][k] == second[f][k])
        out[k] = same / len(frames)
    return out


def check_c(target):
    frames = [f for f, _ in equidistant(target["val"], 50)]
    first = {}
    for v in VAL:
        for r in read_answers(ANS / f"{v}.csv"):
            if r["frame"] in frames:
                first[r["frame"]] = None if r["parse_failed"] == "1" else {k: int(r[k]) for k in KEYS}
    rep_dir = next((STORE / "raw").glob("repeat-*/repeat"))
    second = {}
    for part in sorted(rep_dir.glob("part-*.jsonl")):
        for line in part.read_text().splitlines():
            r = json.loads(line)
            second[r["frame"]] = r["parsed"]
    assert set(first) == set(second) == set(frames), "繰り返しの 50 枚が揃っていない"
    agree = agreement(first, second, frames)
    # 対照: 二回目の一枚の答えを全質問で書き換えた写し
    j = next(f for f in frames if second[f] is not None)
    altered = dict(second)
    altered[j] = {k: (second[j][k] % N_OPTIONS[k]) + 1 for k in KEYS}
    agree_ctrl = agreement(first, altered, frames)
    return {"frames": len(frames), "agreement": agree,
            "both_parsed": sum(first[f] is not None and second[f] is not None for f in frames),
            "first_failed": sum(first[f] is None for f in frames),
            "second_failed": sum(second[f] is None for f in frames),
            "control_altered_one": {"agreement": agree_ctrl,
                                    "all_questions_lower": all(agree_ctrl[k] < agree[k] or agree[k] == 0 for k in KEYS),
                                    "questions_lower": sum(agree_ctrl[k] < agree[k] for k in KEYS)}}


def check_d():
    videos = set()
    for part in (STORE / "raw").glob("*/*/part-*.jsonl"):
        for line in part.read_text().splitlines():
            videos.add(json.loads(line)["video"])
    return {"videos_read": sorted(videos), "outside": check_videos(videos), "pass": not check_videos(videos),
            "control_with_04": check_videos(videos | {"04"})}


def check_e():
    log = [json.loads(x) for x in (STORE / "send_log.jsonl").read_text().splitlines()] \
        if (STORE / "send_log.jsonl").exists() else []
    last = {}
    for e in log:
        if "file" in e and e.get("status") in ("sent", "verify_failed", "send_failed"):
            last[e["file"]] = e
    names = ["questions.json", *[f"{v}.csv" for v in VIDEOS], "DONE.json"]
    res = {}
    for n in names:
        e = last.get(n)
        local = sha256_file(ANS / n) if (ANS / n).exists() else None
        res[n] = {"status": e["status"] if e else "not_sent",
                  "local_sha256_now": local, "sent_sha256": e and e.get("local_sha256"),
                  "remote_sha256": e and e.get("remote_sha256"),
                  "lines_local": e and e.get("local_lines"), "lines_remote": e and e.get("remote_lines")}
    ok = all(r["status"] == "sent" and r["local_sha256_now"] == r["sent_sha256"] == r["remote_sha256"]
             and r["lines_local"] == r["lines_remote"] for r in res.values())
    # 対照: 一行欠いた写し
    lines = (ANS / "09.csv").read_text().splitlines(keepends=True)
    dropped = hashlib.sha256("".join(lines[:-1]).encode()).hexdigest()
    return {"pass": ok, "files": res, "hold_events": sum(e.get("status") == "hold" for e in log),
            "control_drop_one_line_sha_equal": dropped == sha256_file(ANS / "09.csv")}


def scan_for_answers(paths) -> dict:
    images, answer_files = [], []
    for p in paths:
        if p.suffix.lower() in IMAGE_EXT:
            images.append(str(p))
            continue
        try:
            text = p.read_text(errors="strict")
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue
        if ANSWER_ROW.search(text):
            answer_files.append(str(p))
    return {"images": images, "answer_like_files": answer_files}


def check_f():
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True)
    base = subprocess.run(["git", "merge-base", "HEAD", "origin/phase0"], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()
    changed = subprocess.run(["git", "diff", "--name-only", "-z", base], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.split("\0")
    new_untracked = subprocess.run(["git", "ls-files", "-z", "--others", "--exclude-standard", "--",
                                    "experiments/analysis/vlm_frame_choice_answers", "tasks/" + "T-2026-12-07-vlm-frame-choice-answers-bengio"],
                                   cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
    # 本契約が足す/変える経路（commit 済みの差分と、これから commit する未追跡）を走査する
    paths = sorted({ROOT / p for p in [*changed, *new_untracked] if p})
    found = scan_for_answers([p for p in paths if p.is_file()])
    with tempfile.TemporaryDirectory() as d:
        trial = Path(d) / "trial.csv"
        trial.write_text("frame," + ",".join(KEYS) + ",parse_failed\n09_1_0169,1,1,1,1,1,1,1,1,1,2,2,1,0\n")
        ctrl = scan_for_answers([trial])
    frame_img = re.compile(r"(^|/)\d{2}_\d_\d{4}\.(jpe?g|png)$", re.I)
    frame_images_all = [p for p in tracked.stdout.split("\0") if p and frame_img.search(p)]
    return {"scanned_files": len(paths), "tracked_files_total": len(tracked.stdout.split("\0")) - 1,
            "frame_images_tracked_whole_tree": len(frame_images_all),
            "control_frame_image_name_detected": bool(frame_img.search("data/raw/ego/val/09/09_1_0169.jpg")),
            "found": found, "pass": not found["images"] and not found["answer_like_files"] and not frame_images_all,
            "control_trial_detected": bool(ctrl["answer_like_files"])}


def main():
    which = sys.argv[1:] or ["b", "c", "d", "e", "f"]
    target = target_frames()
    out = {}
    for w in which:
        out[w] = {"b": lambda: check_b(target), "c": lambda: check_c(target), "d": check_d,
                  "e": check_e, "f": check_f}[w]()
    (HERE / "results").mkdir(parents=True, exist_ok=True)
    path = HERE / "results" / f"checks_{'_'.join(which)}.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(out, indent=2, ensure_ascii=False)[:6000])


if __name__ == "__main__":
    main()
