"""調査 1 の前半のまとめ（SPEC §3.3〜3.5、完了判定 b）: hdp_survey.py の走査の結果（$P/survey/*.json）から、動画 16〜22 の場所の表と対照を作る。本体の .venv。
出力: records/videos_16_22.json"""
from __future__ import annotations

import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402

SCANS = {"data": "data/（symlink の先を含む）", "store": "版管理の外の保存先 $S（本契約の $P を除く）", "repo_rest": "repo のほかの場所（data・.git・仮想環境を除く）"}
VIDEOS = [str(v) for v in range(16, 23)]
IMG = {".png", ".jpg", ".jpeg", ".bmp"}


def kind(path, ext):
    p = path.lower()
    if ext in IMG:
        return "画像"
    if "gaze" in p or "gap.npz" in p or "stage1_features" in p:
        return "特徴か視線"
    if "phase" in p and ext == ".csv":
        return "工程の CSV"
    return "そのほか"


def main():
    res = {"task_id": C.TASK, "scans": {}, "videos": {v: {"method1_names": {}, "method2_content": {}, "coco_files_with_frames": []} for v in VIDEOS}, "controls": {}}
    s = {k: C.load(C.P / f"survey/{k}.json") for k in SCANS}
    for k, d in s.items():
        un = collections.Counter(r.split(":")[0].split(" ")[0] + (" " + r.split(" ")[1] if r.startswith(("重みか", "文字でない")) and " " in r else "") for _, r in d["unopened"])
        places = collections.Counter("/".join(p.removeprefix("/home/ubuntu/slocal2/stage2pilot_store/").split("/")[:3]) for p, _ in d["unopened"])
        coco = {p: r for p, r in d["method2_content"].items() if r["format"] == "coco"}
        res["scans"][k] = {"what": SCANS[k], "roots": d["roots"], "excluded": d["excluded"], "n_files": d["n_files"], "n_image_files": d["n_image_files"], "n_opened": d["n_opened"], "n_unopened": len(d["unopened"]),
                           "unopened_by_reason": dict(un.most_common()), "unopened_by_place_top20": places.most_common(20), "n_coco_files": len(coco), "videos_in_coco_files": sorted({c[:2] for r in coco.values() for c in r["clips"]})}
        for v in VIDEOS:
            t = res["videos"][v]
            n = collections.Counter()
            for dr, ext, c in d["method1_names"].get(v, {}).get("files_by_dir", []):
                n[kind(dr, ext), dr] += c
            t["method1_names"][k] = {"dirs": d["method1_names"].get(v, {}).get("dirs", [])[:20], "files": [{"kind": a, "dir": b, "files": c} for (a, b), c in n.most_common(12)], "n_files_total": sum(n.values()), "n_dirs_total": len(n)}
            hit = [(p, r, sum(x["images"] for c, x in r["clips"].items() if c[:2] == v)) for p, r in d["method2_content"].items()]
            hit = [h for h in hit if h[2]]
            t["method2_content"][k] = [{"kind": "COCO の注釈" if r["format"] == "coco" else kind(p, Path(p).suffix.lower()), "file": p, "format": r["format"], "frame_names": n_} for p, r, n_ in sorted(hit, key=lambda h: -h[2])[:30]]
            t["coco_files_with_frames"] += [p for p, r, _ in hit if r["format"] == "coco"]

    def m1(k, v):
        return sum(x[2] for x in s[k]["method1_names"].get(v, {}).get("files_by_dir", []))

    def m2(k, v, want=lambda p, r: True):
        return sorted(p for p, r in s[k]["method2_content"].items() if want(p, r) and any(c[:2] == v for c in r["clips"]))

    hand01 = [p for p in m2("data", "01", lambda p, r: r["format"] == "coco") if any("手" in x.get("kinds", {}) for c, x in s["data"]["method2_content"][p]["clips"].items() if c[:2] == "01")]
    ph = {v: {"method1": [f for f in s["data"]["method1_names"].get(v, {}).get("files_by_dir", []) if "phase" in f[0].lower() and f[1] == ".csv"], "method2": [p for p in m2("data", v) if "phase" in p.lower()]} for v in ("17", "18", "19", "20", "21")}
    res["controls"] = {"動画 01 の手（方法 2 の COCO のファイル数）": len(hand01), "動画 01（方法 1 の名前のファイル数）": m1("data", "01"), "動画 17〜21 の工程の CSV": {v: {"方法 1": sum(f[2] for f in x["method1"]), "方法 2": len(x["method2"])} for v, x in ph.items()},
                       "動画 99（存在しない番号）": {k: {"方法 1": m1(k, "99"), "方法 2": len(m2(k, "99"))} for k in SCANS}, "動画 99 の方法 2 の当たり": {k: m2(k, "99")[:5] for k in SCANS},
                       "動画 99 の方法 1 の当たり": {k: s[k]["method1_names"].get("99", {}).get("files_by_dir", [])[:5] for k in SCANS}}
    res["conclusion"] = {"coco_annotation_files_with_videos_16_22": {v: res["videos"][v]["coco_files_with_frames"] for v in VIDEOS}}
    C.write_json(C.REC / "videos_16_22.json", res)
    for k, v in res["scans"].items():
        print(k, {a: b for a, b in v.items() if a not in ("unopened_by_place_top20", "roots", "excluded")})
    for v in VIDEOS:
        t = res["videos"][v]
        print(v, "方法1", {k: x["n_files_total"] for k, x in t["method1_names"].items()}, "方法2", {k: len(x) for k, x in t["method2_content"].items()}, "COCO", t["coco_files_with_frames"])
    print(res["controls"])


if __name__ == "__main__":
    main()
