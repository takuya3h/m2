"""VLM の答えの読み直し（非公式 T-2026-12-08-remeasure-vlm-reread-joint-arms-folda、SPEC §4・Task B-1、完了判定 a・b）。本体の .venv。

入力: 前の契約（生成 T-2026-12-07-vlm-frame-choice-answers-bengio）が保存した VLM の出力の原文の写し
（O/vlm_raw/generate-976c9b20eb12a2fa/<動画>/part-*.jsonl。bengio の原文を読むだけで写し、sha256 を全件で照合した）。

規則（SPEC §4）:
    v0（前の版） 生成の側の validate（experiments/analysis/vlm_frame_choice_answers/tools/common.py）をそのまま使う
    v1（本契約） 出力を JSON として読み、鍵の文字列の前後のスペース（スペース・タブ・改行 = " \\t\\n"）を除く。
                 そのうえで前の版と同じ検査（validate: 12 の記号がそろう、値が整数で選択肢の範囲の中）を行う。ほかの補完はしない。
                 除いた後に鍵が重なれば失敗（keys）にする（値を選ばない）

    reread  v0 と v1 で全行を読み、v1 の答えを版を分けた別のファイル O/vlm_answers_v1/<動画>.csv（前の版と同じ列）に書く。
            前の版の答え（前の契約の受け取りの場所 OLD_O/vlm_answers）は読むだけ。v0 の読みが前の版の答えと全行で一致することを確かめる。
            集計（失敗の件数、理由ごとの件数、読めるようになった件数）と完了判定 a・b の対照を --out に書く
    build   v1 の答えを前の契約の SPEC §4 と同じ規則で数値化する（質問ごとに選んだ選択肢を 1、ほかを 0、失敗は全て 0 と印 1）。
            O/signals/vlm_v1/vec_{train,val}.npz と、前の契約と同じ T→P の対応表（seed 42）で入れ替えた vec_shuffle_{train,val}.npz。
            対照として、同じ数値化を前の版の答えに当てると前の契約の vec の値と全て一致することを確かめる
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import io
import json
import shutil
from collections import Counter
from pathlib import Path

import numpy as np
import rr_common as RR
from rr_common import C

VLM_TOOLS = RR.ROOT / "experiments/analysis/vlm_frame_choice_answers/tools"
_spec = importlib.util.spec_from_file_location("vlm_choice_common", VLM_TOOLS / "common.py")
V = importlib.util.module_from_spec(_spec)          # 生成の側の定義（KEYS・N_OPTIONS・validate）。名前の衝突を避けて経路で読む
_spec.loader.exec_module(V)

RAW = RR.O / "vlm_raw/generate-976c9b20eb12a2fa"
ANS_V0 = RR.OLD_O / "vlm_answers"
ANS_V1 = RR.O / "vlm_answers_v1"
MAP = Path("/home/ubuntu/slocal2/stage2pilot_store/T-2026-10-19-stage2-pilot-fix-epoch4-shuffle/signals/shuffle")
WS = " \t\n"
VIDEOS = {"train": V.TRAIN, "val": V.VAL}


def validate_v1(text: str):
    """v1 の規則。鍵の前後の空白（WS）を除いてから、前の版と同じ検査（V.validate）を当てる。"""
    try:
        value = json.loads(text.strip())
    except ValueError:
        return None, "json"
    if not isinstance(value, dict):
        return None, "keys"
    stripped = {}
    for k, v in value.items():
        ks = k.strip(WS)
        if ks in stripped:
            return None, "keys"                   # 除いた後に鍵が重なる。どちらの値も選ばない
        stripped[ks] = v
    return V.validate(json.dumps(stripped))


def raw_rows():
    rows = []
    for vdir in sorted(p for p in RAW.iterdir() if p.is_dir()):
        if vdir.name in V.TEST or vdir.name not in V.TRAIN + V.VAL:
            raise SystemExit(f"Fold A の train と val の外の動画: {vdir.name}")
        for part in sorted(vdir.glob("part-*.jsonl")):
            rows.extend(json.loads(x) for x in part.read_text().splitlines())
    frames = [r["frame"] for r in rows]
    if len(set(frames)) != len(frames):
        raise SystemExit("原文に同じフレームが二度ある")
    C.assert_no_test(frames, "vlm reread raw")
    return rows


def read_csv_dir(d):
    out = {}
    for path in sorted(Path(d).glob("*.csv")):
        with path.open() as fh:
            rd = csv.DictReader(fh)
            assert rd.fieldnames == ["frame", *V.KEYS, "parse_failed"], (path, rd.fieldnames)
            for r in rd:
                out[r["frame"]] = r
    return out


def answer_of(parsed):
    return None if parsed is None else tuple(int(parsed[k]) for k in V.KEYS)


def csv_answer(r):
    return None if r["parse_failed"] == "1" else tuple(int(r[k]) for k in V.KEYS)


def tower_frames():
    split = C.fold_a()
    return {p: {f for _, fr, _ in C.phase_sequences(split[p]) for f in fr} for p in ("train", "val")}


def counts(rows, key, tower):
    """失敗の件数（全体・train・val・本契約のフレームの集合の中）と理由ごとの件数。"""
    out = {"all": 0, "train": 0, "val": 0, "tower_train": 0, "tower_val": 0, "reasons": Counter(), "reasons_tower": Counter()}
    for r in rows:
        err = r[key]
        if not err:
            continue
        part = "train" if r["video"] in V.TRAIN else "val"
        out["all"] += 1
        out[part] += 1
        out["reasons"][err] += 1
        if r["frame"] in tower[part]:
            out[f"tower_{part}"] += 1
            out["reasons_tower"][err] += 1
    out["tower"] = out["tower_train"] + out["tower_val"]
    out["reasons"] = dict(sorted(out["reasons"].items()))
    out["reasons_tower"] = dict(sorted(out["reasons_tower"].items()))
    return out


def write_v1(rows):
    ANS_V1.mkdir(parents=True, exist_ok=True)
    files = {}
    by_video = {}
    for r in rows:
        by_video.setdefault(r["video"], []).append(r)
    for video, rs in sorted(by_video.items()):
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["frame", *V.KEYS, "parse_failed"])
        for r in sorted(rs, key=lambda r: r["frame"]):
            if r["v1_error"]:
                w.writerow([r["frame"], *([""] * len(V.KEYS)), 1])
            else:
                w.writerow([r["frame"], *[r["v1_parsed"][k] for k in V.KEYS], 0])
        path = ANS_V1 / f"{video}.csv"
        path.write_text(buf.getvalue())
        files[path.name] = C.sha256(path)
    shutil.copyfile(ANS_V0 / "questions.json", ANS_V1 / "questions.json")
    return files


def cmd_reread(a):
    rows = raw_rows()
    v0_csv = read_csv_dir(ANS_V0)
    tower = tower_frames()
    stored_mismatch = csv_mismatch = 0
    for r in rows:
        p0, e0 = V.validate(r["raw"])
        p1, e1 = validate_v1(r["raw"])
        r["v0_error"], r["v0_parsed"], r["v1_error"], r["v1_parsed"] = e0, p0, e1, p1
        if (e0 or None) != (r["parse_error"] or None) or answer_of(p0) != answer_of(r["parsed"]):
            stored_mismatch += 1                 # 原文の行に記録された前の版の読みと、今 v0 で読んだ値の食い違い
        if r["frame"] not in v0_csv or csv_answer(v0_csv[r["frame"]]) != answer_of(p0):
            csv_mismatch += 1                    # 前の版の答えのファイルとの食い違い
    files = write_v1(rows)
    newly = [r for r in rows if r["v0_error"] and not r["v1_error"]]
    lost = [r for r in rows if not r["v0_error"] and r["v1_error"]]
    both = [r for r in rows if not r["v0_error"] and not r["v1_error"]]
    diff_both = sum(answer_of(r["v0_parsed"]) != answer_of(r["v1_parsed"]) for r in both)
    # 完了判定 b の対照: 写しの答えを一件書き換えると差が一件になる
    copy_v1 = {r["frame"]: list(answer_of(r["v1_parsed"])) for r in both}
    f0 = both[0]["frame"]
    copy_v1[f0][0] = copy_v1[f0][0] % V.N_OPTIONS[V.KEYS[0]] + 1
    diff_ctl = sum(answer_of(r["v0_parsed"]) != tuple(copy_v1[r["frame"]]) for r in both)
    # 完了判定 a の対照: 作り物の出力
    ok_obj = {k: 1 for k in V.KEYS}
    spaced = "{" + ", ".join(f'" {k} ": {v}' for k, v in ok_obj.items()) + "}"
    tabbed = "{" + ", ".join(f'"\\t{k}\\n": {v}' for k, v in ok_obj.items()) + "}"
    out_range = "{" + ", ".join(f'" {k}": {V.N_OPTIONS[k] + 1 if k == "A2" else 1}' for k in V.KEYS) + "}"
    dup = "{" + ", ".join(f'"{k}": 1' for k in V.KEYS) + ', " A1": 2}'
    synth = {name: {"text": t, "v0": V.validate(t)[1], "v1": validate_v1(t)[1]}
             for name, t in (("spaced_keys_in_range", spaced), ("tab_newline_keys_in_range", tabbed),
                             ("spaced_keys_A2_out_of_range", out_range), ("duplicate_after_strip", dup))}
    v0c, v1c = counts(rows, "v0_error", tower), counts(rows, "v1_error", tower)
    newly_by_old = Counter(r["v0_error"] for r in newly)
    newly_tower = sum(1 for r in newly if r["frame"] in tower["train" if r["video"] in V.TRAIN else "val"])
    rep = {
        "task_id": RR.TASK_ID, "raw_dir": str(RAW), "answers_v0": str(ANS_V0), "answers_v1": str(ANS_V1),
        "rule_v1": f"json.loads(text.strip()) → 鍵ごとに str.strip({WS!r}) → 重なれば keys → 前の版の validate",
        "rows": len(rows), "frames_train": sum(r["video"] in V.TRAIN for r in rows),
        "frames_val": sum(r["video"] in V.VAL for r in rows),
        "tower_frames": {p: len(s) for p, s in tower.items()},
        "videos": sorted({r["video"] for r in rows}),
        "v0_matches_stored_parse": stored_mismatch == 0, "v0_stored_mismatch": stored_mismatch,
        "v0_matches_previous_answers_csv": csv_mismatch == 0, "v0_csv_mismatch": csv_mismatch,
        "previous_answers_rows": len(v0_csv),
        "failures_v0": v0c, "failures_v1": v1c,
        "newly_readable": len(newly), "newly_readable_by_old_reason": dict(newly_by_old),
        "newly_readable_tower": newly_tower, "newly_failing": len(lost),
        "a_expected_v0_failures": 2747, "a_v0_failures_match": v0c["all"] == 2747,
        "a_prediction_1": 1895, "a_newly_matches_prediction_1": len(newly) == 1895,
        "a_controls": synth,
        "b_both_readable": len(both), "b_answer_diff": diff_both,
        "b_control": {"changed_frame": f0, "changed_key": V.KEYS[0], "diff_after_change": diff_ctl},
        "files_v1": files, "questions_sha256": C.sha256(ANS_V1 / "questions.json"),
        "v0_files_sha256": {p.name: C.sha256(p) for p in sorted(ANS_V0.glob("*.csv"))},
    }
    RR.write_json(a.out, rep)
    print(json.dumps({k: rep[k] for k in ("rows", "v0_matches_stored_parse", "v0_matches_previous_answers_csv",
                                          "newly_readable", "newly_readable_by_old_reason", "newly_failing",
                                          "b_answer_diff", "b_control")}, ensure_ascii=False))
    print("v0", {k: v0c[k] for k in ("all", "train", "val", "tower", "reasons")})
    print("v1", {k: v1c[k] for k in ("all", "train", "val", "tower", "reasons")})
    print("controls", {k: (v["v0"], v["v1"]) for k, v in synth.items()})


def numericize(rows, frames):
    q = json.loads((ANS_V0 / "questions.json").read_text())
    keys = [x["id"] for x in q["questions"]]
    nopt = {x["id"]: int(x["n_options"]) for x in q["questions"]}
    assert keys == V.KEYS
    dim = sum(nopt.values()) + 1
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
    return x, fails, dim


def shuffled(x, frames, part):
    mp = json.loads((MAP / f"mapping_{part}.json").read_text())["mapping"]
    assert set(mp) == set(frames)
    ix = {f: i for i, f in enumerate(frames)}
    return x[np.array([ix[mp[f]] for f in frames])]


def cmd_build(a):
    split = C.fold_a()
    fr = {p: [f for _, frs, _ in C.phase_sequences(split[p]) for f in frs] for p in ("train", "val")}
    v1 = read_csv_dir(ANS_V1)
    v0 = read_csv_dir(ANS_V0)
    RR.VLM_V1.mkdir(parents=True, exist_ok=True)
    rep = {"task_id": RR.TASK_ID, "answers": str(ANS_V1), "parts": {}, "v0_reproduces_previous": {}}
    for part in ("train", "val"):
        frames = fr[part]
        C.assert_no_test(frames, f"vlm build {part}")
        x, fails, dim = numericize(v1, frames)
        out = RR.VLM_V1 / f"vec_{part}.npz"
        sha = C.save_signal(out, frames, x)
        xs = shuffled(x, frames, part)
        outs = RR.VLM_V1 / f"vec_shuffle_{part}.npz"
        shas = C.save_signal(outs, frames, xs)
        same = np.all(x == xs, 1)
        x0, fails0, _ = numericize(v0, frames)
        with np.load(RR.VLM_V0 / f"vec_{part}.npz") as d:
            prev_frames, prev_x = [str(f) for f in d["frame_ids"]], d["x"]
        with np.load(RR.VLM_V0 / f"vec_shuffle_{part}.npz") as d:
            prev_xs = d["x"]
        rep["v0_reproduces_previous"][part] = {
            "frames_equal": prev_frames == frames, "vec_equal": bool(np.array_equal(prev_x, x0)),
            "shuffle_equal": bool(np.array_equal(prev_xs, shuffled(x0, frames, part))), "parse_failed_v0": fails0}
        rep["parts"][part] = {"frames": len(frames), "dim": dim, "parse_failed": fails, "vec": str(out), "vec_sha256": sha,
                              "shuffle": str(outs), "shuffle_sha256": shas,
                              "shuffle_frac_value_changed": float(1 - same.mean()),
                              "rows_changed_vs_v0": int(np.any(x != x0, 1).sum()),
                              "mapping_sha256": C.sha256(MAP / f"mapping_{part}.json")}
    RR.write_json(a.out, rep)
    print(json.dumps(rep, ensure_ascii=False)[:1500])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["reread", "build"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    {"reread": cmd_reread, "build": cmd_build}[a.cmd](a)


if __name__ == "__main__":
    main()
