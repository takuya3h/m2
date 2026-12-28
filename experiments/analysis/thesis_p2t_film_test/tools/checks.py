"""完了判定（依頼書 4.1 の a・c・d・e・f）の実測値を checks.json に書く。b（学習）は行っていない。GPU は使わない。"""
from __future__ import annotations

import datetime as dt
import subprocess

import film_b as F

C = F.C
T = dt.datetime.fromisoformat


def main():
    push = C.read_json(F.STORE / "push_log.json")
    S = {n: C.read_json(F.SCORES / f"{n}.json") for n in F.RUNS}
    sel = C.read_json(F.SEL)
    first = min(s["started_at"] for s in S.values())
    anc = all(subprocess.run(["git", "merge-base", "--is-ancestor", s["selection"]["commit"], s["head"]], cwd=C.ROOT).returncode == 0 for s in S.values())
    # 陽性対照: 1 フレーム欠けた予測の集合は、注釈の集合と一致しない
    import metrics as MT
    want = {im["id"] for im in C.read_json(C.ANN_DIR / "instances_test.json")["images"]}
    got = {n: {r["image_id"] for r in MT.load_results(s["preds"])} for n, s in S.items()}
    drop = set(sorted(want)[1:])
    sig = F.signal_hashes()
    vc = {p.stem: C.read_json(p) for p in sorted((F.DEST / "valcheck").glob("*.json"))}
    out = {
        "a_val_reproduced": {"rows": {k: v["matches_record_7digits"] for k, v in vc.items() if "_ctlep" not in k},
                             "other_epoch_weights": {k: v["matches_record_7digits"] for k, v in vc.items() if "_ctlep" in k}},
        "b_training": "行っていない（利用者の指示で seed 42・123 だけにした）",
        "c_crossfit_signal": "A を行わないので対象外。参考: andrew の cf_train と pred_train の hash は bengio の記録と一致し、互いに違う",
        "c_reference": {f"seed{s}": {k: sig[f"seed{s}/{k}"]["sha256"][:12] for k in ("cf_train", "pred_train")} for s in (42, 123)},
        "d_order": {"selection_commit": push["commit"], "push_finished_at": push["push_finished_at"], "first_test_started_at": first,
                    "push_before_test": T(push["push_finished_at"]) < T(first), "commit_is_ancestor_of_scoring_head": anc,
                    "same_commit_in_scores": all(s["selection"]["commit"] == push["commit"] and s["selection"]["pushed"] for s in S.values())},
        "e_frames": {n: {"annotation": len(want), "predictions": len(got[n]), "same_set": got[n] == want} for n in S},
        "e_control_one_frame_dropped_is_same_set": drop == want,
        "f_cuda_ext": {"scores": {n: s["ms_deform_attn_ext"] for n, s in S.items()}, "env_check": C.read_json(F.DEST / "ext_check.json")},
        "test_signals": {n: {"sha256": s["signal_test"]["sha256"][:12],
                             "matches_record": s["signal_test"]["sha256"] == sel["signals"][f"seed{sel['runs'][n]['seed']}/{'shuffle' if 'shuffle' in n else 'pred'}_test"]["bengio_record"]}
                         for n, s in S.items()},
        "scored_at": {n: [s["started_at"], s["scored_at"]] for n, s in S.items()},
        "preds_AP_equals_recorded": {n: abs(s["eval_detection_mAP"] - s["metrics"]["AP"]) for n, s in S.items()},
    }
    C.write_json(F.DEST / "checks.json", out)
    import json
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
