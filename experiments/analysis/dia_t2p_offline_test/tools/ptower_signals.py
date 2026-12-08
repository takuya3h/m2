"""Task E と入れ替えの材料（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC §3・§2.5・完了判定 h・i）。本体の .venv。

    phase        工程塔の信号（八次元の softmax。形は scripts/stage2pilot/phase_signals.py と同じ npz: frame_ids, x）を seed ごとに作る
                 P8_{train,val,test}: 確定の塔（tower_selection.json の選んだ checkpoint）の出力。test は正解を読まない経路
                 P8cf_train: 交差適合用の塔が学んでいない半分に出した出力を合わせたもの（どの半分の塔がどの動画に出したかを記録）
                 P8shuf_{train,val,test}: P8 の値をフレームとの対応だけ入れ替えたもの（対応は下の mapping）
    det-shuffle  test の検出の信号（D0・D0-RT・D0-INST-UQ）の入れ替え
    det-check    test の検出の信号の記録と、同じ経路で val を作り直した信号が 10-18 の val の信号と一致すること。
                 陽性対照: 別の名前の信号と比べると一致しない
    mapping      入れ替えの対応。train・val は fix 契約の mapping_{train,val}.json（同じ規則で作り直して一致を確かめる）、
                 test は同じ規則（scripts/stage2pilot/shuffle_signals.make_mapping、名前の昇順、seed 42）で作る
    crossfit-check   完了判定 i: train の各動画の交差適合の信号を出した塔の学んだ動画に、その動画が無いこと（検出塔と工程塔の両方）。
                     陽性対照: 確定の塔の信号を交差適合の信号として渡すと落ちる
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import dt_common as D
import numpy as np
import to_train as TT
import torch
from dt_common import C
from stage2pilot import shuffle_signals as SH  # noqa: E402

PH = D.O / "signals/phase"
DET = D.O / "signals/det"
MAP = D.O / "signals/shuffle_map"


def predict_probs(ckpt, cache, videos, allow_test=None):
    model = TT.build().cuda()
    st = torch.load(ckpt, map_location="cpu")
    model.load_state_dict(st["model"])
    feats = D.load_features(cache, videos, allow_test=allow_test)
    seqs = D.sequences(videos, allow_test=allow_test, frames_only=True)
    data = D.video_tensors(seqs, feats)
    _, probs = TT.predict(model, data)
    ids = [f for _, frames, _ in seqs for f in frames]
    x = np.concatenate([probs[v] for v, _, _ in seqs]).astype(np.float32)
    return ids, x, st


def mapping(part):
    if part in ("train", "val"):
        rec = json.loads((D.SHUF / f"mapping_{part}.json").read_text())
        return rec["mapping"], str(D.SHUF / f"mapping_{part}.json")
    path = MAP / "mapping_test.json"
    return json.loads(path.read_text())["mapping"], str(path)


def cmd_mapping(_):
    out = {}
    for part in ("train", "val", "test"):
        seqs = D.sequences(D.fold()[part], allow_test="material", frames_only=True)
        frames = [f for _, fr, _ in seqs for f in fr]
        remade = SH.make_mapping(frames)
        if part == "test":
            C.write_json(MAP / "mapping_test.json", {"seed": SH.SEED, "rule": "frame f gets the value of mapping[f]",
                                                     "mapping": dict(sorted(remade.items())), "task_id": D.TASK_ID})
        m, path = mapping(part)
        out[part] = {"path": path, "sha256": D.sha256(path), "remade_equals_file": remade == m, **SH.mapping_stats(m)}
    out["identity_control"] = {k: v for k, v in SH.mapping_stats({f: f for f in m}).items() if k != "mapping_sha256"}
    D.write_json(D.ANALYSIS / "e_shuffle_mapping.json", out)
    print(json.dumps({p: {k: out[p][k] for k in ("remade_equals_file", "changed_fraction", "is_bijection", "frames")}
                      for p in ("train", "val", "test")}, ensure_ascii=False), out["identity_control"])


def shuffle_rec(src, dst, part, extra_key=None):
    ids, x, cnt = SH.load(src)
    m, mpath = mapping(part)
    if set(m) != set(ids):
        raise SystemExit(f"対応表のフレームが信号と違う: {src}")
    y, ycnt = SH.apply(ids, x, cnt, m)
    extra = {} if ycnt is None else {"count": ycnt}
    sha = C.save_signal(dst, ids, y, **extra)
    back = SH.load(dst)
    return {"source": str(src), "source_sha256": D.sha256(src), "out": str(dst), "out_sha256": sha, "mapping": mpath,
            "value_set_equal": SH.sorted_digest(x, cnt) == SH.sorted_digest(back[1], back[2]),
            "sorted_digest": SH.sorted_digest(back[1], back[2]),
            "same_value_fraction": SH.same_value_fraction(x, cnt, back[1], back[2]),
            "changed_fraction": SH.mapping_stats(m)["changed_fraction"]}


def cmd_det_shuffle(_):
    out = {}
    for s in ("D0", "D0-RT", "D0-INST-UQ"):
        out[s] = shuffle_rec(DET / f"final/{s}_test.npz", DET / f"shuffle/{s}_test.npz", "test")
    D.write_json(D.ANALYSIS / "e_det_shuffle_test.json", out)
    print(json.dumps({s: {k: r[k] for k in ("value_set_equal", "same_value_fraction", "changed_fraction")} for s, r in out.items()}))


def cmd_det_check(_):
    names = ("D0", "D-GT", "D0-RT", "D0-INST", "D0-INST-UQ", "D-GT-INST")
    regen = {n: D.sha256(DET / f"val_regen/{n}_val.npz") for n in names}
    orig = {n: D.sha256(D.F18 / f"final/{n}_val.npz") for n in names}
    test = json.loads((DET / "final/record_test.json").read_text())
    out = {"val_regen_equal": {n: regen[n] == orig[n] for n in names}, "val_regen_sha256": regen,
           "control_other_name_equal": regen["D0"] == orig["D0-RT"],
           "test_record": {k: test[k] for k in ("task_id", "ckpt", "ckpt_sha256", "part", "videos", "frames", "k",
                                                 "gt_boxes_total", "gt_present_total")},
           "test_files": {n: test["files"][n] for n in sorted(test["files"])}}
    out["all_ok"] = all(out["val_regen_equal"].values()) and not out["control_other_name_equal"] and test["frames"] == 4265 \
        and not any(n.startswith("D-GT") for n in test["files"])
    D.write_json(D.ANALYSIS / "e_det_test_signals.json", out)
    print(json.dumps({k: out[k] for k in ("val_regen_equal", "control_other_name_equal", "all_ok")}, ensure_ascii=False))


def cmd_phase(a):
    sel = D.read_json(D.ANALYSIS / "tower_selection.json")
    fold, halves = D.fold(), D.halves()
    rec = {"task_id": D.TASK_ID, "class_order": D.phase8(), "format": "npz: frame_ids (N,), x (N, 8) softmax、offline", "seeds": {}}
    for sd in D.SEEDS:
        sdir = PH / f"s{sd}"
        r = {"files": {}}
        ck = sel["final"]["seeds"][str(sd)]["ckpt"]
        for part in ("train", "val", "test"):
            ids, x, st = predict_probs(ck, D.PT_CACHE, fold[part], allow_test="material" if part == "test" else None)
            path = sdir / f"P8_{part}.npz"
            r["files"][f"P8_{part}"] = {"path": str(path), "sha256": C.save_signal(path, ids, x), "rows": len(ids),
                                        "tower_ckpt": ck, "tower_epoch": st["epoch"], "videos": sorted({C.video_of(f) for f in ids})}
        ids_all, x_all, prov = [], [], {}
        for h, other in (("H1", "H2"), ("H2", "H1")):
            hck = sel["halves"][h]["seeds"][str(sd)]["ckpt"]
            ids, x, st = predict_probs(hck, D.HALF_CACHE[h], halves[other])
            ids_all += ids
            x_all.append(x)
            for v in halves[other]:
                prov[v] = {"tower_half": h, "tower_trained_videos": halves[h], "ckpt": hck, "epoch": st["epoch"],
                           "features": str(D.HALF_CACHE[h])}
        order = {f: i for i, f in enumerate(ids_all)}
        ref = [fr for _, frames, _ in D.sequences(fold["train"]) for fr in frames]
        x_cf = np.concatenate(x_all)[[order[f] for f in ref]]
        path = sdir / "P8cf_train.npz"
        r["files"]["P8cf_train"] = {"path": str(path), "sha256": C.save_signal(path, ref, x_cf), "rows": len(ref),
                                    "provenance": prov}
        for part in ("train", "val", "test"):
            r["files"][f"P8shuf_{part}"] = shuffle_rec(sdir / f"P8_{part}.npz", sdir / f"P8shuf_{part}.npz", part)
        C.write_json(sdir / "record.json", r)
        rec["seeds"][str(sd)] = r
    D.write_json(D.ANALYSIS / "e_phase_signals.json", rec)
    for sd, r in rec["seeds"].items():
        print(sd, {k: (v["sha256"][:12] if "sha256" in v else v["out_sha256"][:12]) for k, v in r["files"].items()})


def trained_videos_det(h):
    ann = json.loads((C.ROOT / "experiments/analysis/stage2_pilot_folda/crossfit/annotations.json").read_text())
    return ann["halves"][h]["videos"]


def crossfit_check(prov_phase, det_records):
    rows = []
    for v in D.fold()["train"]:
        p = prov_phase.get(v)
        rows.append({"side": "phase", "video": v, "ok": p is not None and v not in p["tower_trained_videos"]})
    for h, r in det_records.items():
        for v in r["videos_predicted"]:
            rows.append({"side": "det", "video": v, "ok": v not in r["trained"]})
    det_cov = sorted(v for r in det_records.values() for v in r["videos_predicted"])
    return {"all_ok": all(r["ok"] for r in rows) and det_cov == sorted(D.fold()["train"]), "n": len(rows),
            "det_videos_covered": det_cov, "fail": [r for r in rows if not r["ok"]]}


def cmd_crossfit_check(_):
    rec = D.read_json(D.ANALYSIS / "e_phase_signals.json")
    det = {}
    for h in ("H1", "H2"):
        r = json.loads((C.ROOT / f"experiments/analysis/stage2_pilot_folda/crossfit/record_det_from_{h}.json").read_text())
        det[h] = {"ckpt": r["ckpt"], "videos_predicted": r["videos"], "trained": trained_videos_det(h)}
    out = {"seeds": {}}
    for sd, r in rec["seeds"].items():
        out["seeds"][sd] = crossfit_check(r["files"]["P8cf_train"]["provenance"], det)
    sd0 = next(iter(rec["seeds"]))
    final_as_cf = {v: {"tower_trained_videos": D.fold()["train"]} for v in D.fold()["train"]}
    det_bad = {"final": {"videos_predicted": D.fold()["train"], "trained": D.fold()["train"]}}
    out["control_final_tower_as_cf_phase"] = crossfit_check(final_as_cf, det)["all_ok"]
    out["control_final_tower_as_cf_det"] = crossfit_check(rec["seeds"][sd0]["files"]["P8cf_train"]["provenance"], det_bad)["all_ok"]
    out["det_records"] = det
    D.write_json(D.ANALYSIS / "i_crossfit_check.json", out)
    print(json.dumps({k: (v if k != "seeds" else {s: x["all_ok"] for s, x in v.items()}) for k, v in out.items()
                      if k != "det_records"}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("phase", "det-shuffle", "det-check", "mapping", "crossfit-check"):
        sub.add_parser(c)
    a = ap.parse_args()
    {"phase": cmd_phase, "det-shuffle": cmd_det_shuffle, "det-check": cmd_det_check, "mapping": cmd_mapping, "crossfit-check": cmd_crossfit_check}[a.cmd](a)


if __name__ == "__main__":
    _ = Path
    main()
