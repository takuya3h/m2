"""Task C: 工程の群の固定（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC §2.3・完了判定 d）。GPU を使わない。

Fold A の train の、術具注釈のあるフレームだけで数える（instances_train.json の枠と、マニフェストの工程の正解）。
1. 専属の術具: その術具クラスが写るフレームのうち、八割以上が一つの工程に在る術具クラス。その工程の専属とする
2. 工程の偏り: その工程のフレームのうち、その工程の専属の術具が一つ以上写るフレームの割合
3. 偏りが五割以上の工程を signature class、一割未満の工程を陰性対照群。間はどちらにも入れない。disinfection はどちらにも入れない

読み: 分母のフレームには disinfection の工程のフレーム（train の 11 枚）も含める（「train の術具注釈のあるフレーム」の字面）。

    .venv/bin/python …/groups.py            一覧と途中の数を phase_groups.json に書く
    .venv/bin/python …/groups.py --check    一覧の数えた動画が train に含まれるか（と陽性対照: val の動画を一つ混ぜると落ちる）
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import dt_common as D
from dt_common import C

EXCL, SIG, NEG = 0.8, 0.5, 0.1


def count(videos):
    seqs = D.sequences(videos)                                     # test を含めば止まる
    phase_of = {f: D.phase9()[y] for _, frames, ys in seqs for f, y in zip(frames, ys)}
    blob = json.loads((C.DET_ANN_A / "instances_train.json").read_text())
    cat = {c["id"]: c["name"] for c in blob["categories"]}
    name_of = {im["id"]: Path(im["file_name"]).stem for im in blob["images"]}
    tools_in = defaultdict(set)
    for a in blob["annotations"]:
        f = name_of[a["image_id"]]
        if f in phase_of:
            tools_in[f].add(cat[a["category_id"]])
    frames = sorted(phase_of)
    tool_phase = defaultdict(Counter)
    for f in frames:
        for t in tools_in.get(f, ()):
            tool_phase[t][phase_of[f]] += 1
    exclusive = {}
    tool_rows = {}
    for t in sorted(cat.values()):
        c = tool_phase.get(t, Counter())
        n = sum(c.values())
        top, top_n = (c.most_common(1)[0] if n else (None, 0))
        share = top_n / n if n else None
        tool_rows[t] = {"frames": n, "by_phase": dict(sorted(c.items())), "top_phase": top, "top_share": share,
                        "exclusive_to": top if (n and share >= EXCL) else None}
        if n and share >= EXCL:
            exclusive[t] = top
    phase_rows = {}
    for p in D.phase9():
        fr = [f for f in frames if phase_of[f] == p]
        own = {t for t, q in exclusive.items() if q == p}
        hit = sum(1 for f in fr if tools_in.get(f, set()) & own)
        bias = hit / len(fr) if fr else None
        group = None
        if p != D.DROP and bias is not None:
            group = "signature" if bias >= SIG else ("negative_control" if bias < NEG else None)
        phase_rows[p] = {"frames": len(fr), "exclusive_tools": sorted(own), "frames_with_exclusive_tool": hit,
                         "bias": bias, "group": group}
    used_videos = sorted({C.video_of(f) for f in frames})
    return {"videos_counted": used_videos, "n_frames": len(frames), "tools": tool_rows, "phases": phase_rows,
            "signature": [p for p, r in phase_rows.items() if r["group"] == "signature"],
            "negative_control": [p for p, r in phase_rows.items() if r["group"] == "negative_control"]}


def check(rec):
    """数えた動画の集合が Fold A の train に含まれ、val・test を含まないこと。"""
    train = set(D.fold()["train"])
    vids = set(rec["videos_counted"])
    return {"videos_counted": sorted(vids), "subset_of_train": vids <= train, "equal_train": vids == train,
            "outside_train": sorted(vids - train)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    out = D.ANALYSIS / "phase_groups.json"
    if a.check:
        rec = json.loads(out.read_text())
        ok = check(rec)
        bad = dict(rec, videos_counted=sorted(set(rec["videos_counted"]) | {D.fold()["val"][0]}))
        neg = check(bad)
        print(json.dumps({"check": ok, "positive_control_val_mixed": neg,
                          "control_fails_as_expected": not neg["subset_of_train"]}, ensure_ascii=False))
        return
    train = D.fold()["train"]
    rec = {"task_id": D.TASK_ID, "rule": {"exclusive_share": EXCL, "signature_bias_ge": SIG, "negative_bias_lt": NEG,
                                         "excluded": D.DROP, "denominator": "Fold A train の術具注釈のあるフレーム（disinfection を含む）"},
           "source": {"tools": str(C.DET_ANN_A / "instances_train.json"), "phases": str(C.MANIFEST_DIR / "train.json"),
                      "tools_sha256": D.sha256(C.DET_ANN_A / "instances_train.json"),
                      "phases_sha256": D.sha256(C.MANIFEST_DIR / "train.json")},
           "fold_train": train, **count(train),
           "issuer_expectation": {"signature": ["design", "anesthesia", "incision", "hemostasis", "closure"],
                                  "negative_control": ["irrigation", "dressing"]}}
    rec["check"] = check(rec)
    D.write_json(out, rec)
    print(json.dumps({k: rec[k] for k in ("videos_counted", "n_frames", "signature", "negative_control", "check")},
                     ensure_ascii=False))
    for p, r in rec["phases"].items():
        print(p, r["frames"], r["exclusive_tools"], r["frames_with_exclusive_tool"],
              None if r["bias"] is None else round(r["bias"], 4), r["group"])
    for t, r in rec["tools"].items():
        print(t, r["frames"], r["top_phase"], None if r["top_share"] is None else round(r["top_share"], 4), r["exclusive_to"])


if __name__ == "__main__":
    main()
