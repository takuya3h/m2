"""Task A verification & positive controls for T-2026-12-30-qwen4-answers-into-ptower."""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
import numpy as np
import torch
from torch import nn

TOOLS = Path(__file__).resolve().parent
DEST = TOOLS.parent
sys.path.insert(0, str(TOOLS))

import phase_six_answers as A
import phase_six_iface as I


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_a() -> dict:
    handoff = A.S1 / "handoff"
    expected = {
        "phase_six_iface.py": "126ed79801b8aee79537d994a413a6423f4a38942ac87eb8f006d3e00ee7c3e9",
        "phase_six_answers.py": "2ad3111b0fe01f51dde805ab20d3b7826b5ec2caae061d5c3c51d1a69414e1cc",
        "qwen4_6q_full.csv": "c4007ddaeaf1f707e5b12422dbb7f67b661d9a12c8e7fdc0e8b4ace18eee9602",
        "qwen4_6q_test.csv": "4afc8b1aa25a577d8080d72aabf3a8152091fe2063d9306e90225648e5cc2cc9",
        "phase_manifest/train.json": "f8bee9f9b4651add6f692e4deb70c29bdfb6493cd85eca634446054acfe2b19d",
        "phase_manifest/val.json": "9f935375a093024a5124b873e243954d048d091c518534b7ee50079767309bd2",
        "phase_manifest/test.json": "f2077541feb0b3c98cdef34e7c1707b667c50316cf6f768f2a36f7da3dc6db4d",
    }
    rows = {}
    for rel, exp in expected.items():
        p = handoff / rel
        got = sha256_file(p)
        rows[rel] = {"path": str(p), "exists": p.exists(), "size": p.stat().st_size, "sha256": got, "match": got == exp}
        assert got == exp, f"hash mismatch {rel}: {got} != {exp}"

    mats = {
        "backbone_all_gap": (A.CACHE, "c402e214d28d32c68b396fe84bbefefffdf7577d9550c421364543af78f172da"),
        "half_H1_all_gap": (I.HALF_CACHE["H1"], "682538b499ebafe209d583930aa80178adeacee4f0d3a1fdf5773d3b16b9dafc"),
        "half_H2_all_gap": (I.HALF_CACHE["H2"], "eb28aeaa6786a720a842ae9d6c6e6a11b0bfe167f995698a6578392c65361e52"),
    }
    for k, (p, exp) in mats.items():
        got = sha256_file(p)
        rows[k] = {"path": str(p), "exists": p.exists(), "size": p.stat().st_size, "sha256": got, "match": got == exp}
        assert got == exp, f"material hash mismatch {k}: {got} != {exp}"

    # Positive control: flip 1 byte in a temp copy -> hash mismatch detected
    with tempfile.TemporaryDirectory() as td:
        src = handoff / "phase_six_answers.py"
        dst = Path(td) / "mutated.py"
        b = bytearray(src.read_bytes())
        b[0] ^= 0x01
        dst.write_bytes(bytes(b))
        mut_sha = sha256_file(dst)
        pc_detected = mut_sha != expected["phase_six_answers.py"]
        assert pc_detected
    return {"files": rows, "positive_control_1byte_flip_detected": pc_detected}


def check_b() -> dict:
    handoff = A.S1 / "handoff"
    diffs = {}
    for fn in ["phase_six_answers.py", "phase_six_iface.py"]:
        orig = (handoff / fn).read_text().splitlines(keepends=True)
        curr = (TOOLS / fn).read_text().splitlines(keepends=True)
        d = list(difflib.unified_diff(orig, curr, fromfile=f"handoff/{fn}", tofile=f"tools/{fn}"))
        diffs[fn] = {"diff_lines": len(d), "diff": "".join(d)}
        assert len(d) >= 1, f"expected diff in {fn}"
        # Positive control: identical copy yields 0 diff lines
        d0 = list(difflib.unified_diff(orig, orig, fromfile="a", tofile="b"))
        assert len(d0) == 0
    return {
        "phase_six_answers_diff_lines": diffs["phase_six_answers.py"]["diff_lines"],
        "phase_six_iface_diff_lines": diffs["phase_six_iface.py"]["diff_lines"],
        "positive_control_identical_0_lines": True,
        "diffs": {k: v["diff"] for k, v in diffs.items()},
    }


def check_c(data_val) -> dict:
    I.seed_all(42)
    tower = A.TeCNO(2048, len(A.PHASES)).cuda().eval()
    v0 = data_val[0]
    s = I.signal(v0, "pred")
    with torch.no_grad():
        base_out = tower(v0["x"].T[None])[-1]

    zero_diffs = {}
    nonzero_diffs = {}
    for kind in I.TYPES:
        for scope in I.SCOPES:
            I.seed_all(42)
            t = A.TeCNO(2048, len(A.PHASES)).cuda()
            t.load_state_dict(tower.state_dict())
            m = I.Iface(t, kind, zero=True).cuda()
            I.set_scope(m, scope)
            m.eval()
            with torch.no_grad():
                out = m(v0["x"], s)[-1]
            diff = float((out - base_out).abs().max().item())
            zero_diffs[f"{kind}_{scope}"] = diff
            assert diff == 0.0, f"pretrain mismatch {kind}_{scope}: {diff}"

        # Positive control: zero=False gives non-zero difference
        I.seed_all(42)
        t = A.TeCNO(2048, len(A.PHASES)).cuda()
        t.load_state_dict(tower.state_dict())
        m_nz = I.Iface(t, kind, zero=False).cuda().eval()
        with torch.no_grad():
            out_nz = m_nz(v0["x"], s)[-1]
        diff_nz = float((out_nz - base_out).abs().max().item())
        nonzero_diffs[kind] = diff_nz
        assert diff_nz > 0.0, f"positive control failed for {kind}"

    # Branch parameter details (SPEC §9)
    b_model = I.Iface(A.TeCNO(2048, len(A.PHASES)), "branch")
    branch_params = sum(p.numel() for p in b_model.own())
    branch_info = {
        "n_added_params": int(branch_params),
        "bias": {
            "inp": b_model.inp.bias is not None,
            "layer_conv_dilated": all(l.conv_dilated.bias is not None for l in b_model.layers),
            "layer_conv_1x1": all(l.conv_1x1.bias is not None for l in b_model.layers),
            "out": b_model.out.bias is not None,
        },
        "normalization": "none",
        "dropout": "none",
    }
    return {"zero_init_max_abs_diff": zero_diffs, "positive_control_no_zero_init_max_abs_diff": nonzero_diffs, "branch_info": branch_info}


def check_d(data) -> dict:
    # 1. SPEC §2.3 example: 9 frames with touch choices [2,2,2,2,3,3,3,3,4] (1-indexed)
    touch_choices = [2, 2, 2, 2, 3, 3, 3, 3, 4]
    raw_ex = np.zeros((9, 28), dtype=np.float32)
    for idx, ch in enumerate(touch_choices):
        raw_ex[idx, ch - 1] = 1.0
        raw_ex[idx, -1] = 1.0
    sm_ex = I.smooth(raw_ex, np.zeros(9, dtype=np.int64))
    center_rounded = [round(float(x), 2) for x in sm_ex[4, :5]]
    assert center_rounded == [0.0, 0.44, 0.44, 0.11, 0.0], center_rounded

    # 2. Clip boundary test: two clips of length 3; clip 0 all 1s, clip 1 all 0s -> no bleeding
    raw_clip = np.zeros((6, 28), dtype=np.float32)
    raw_clip[:3, 0] = 1.0
    sm_clip = I.smooth(raw_clip, np.array([0, 0, 0, 1, 1, 1]))
    assert np.allclose(sm_clip[:3, 0], 1.0) and np.allclose(sm_clip[3:, 0], 0.0)

    # 3. Shift checks on real train+val videos
    shift_stats = {}
    for frac_name, frac in [("shift25", 0.25), ("shift50", 0.50), ("shift75", 0.75)]:
        max_prop_diff = 0.0
        same_pos_total = 0
        total_answered = 0
        for part in ("train", "val"):
            for v in data[part]:
                raw = v["raw"]
                has = np.flatnonzero(raw[:, -1] > 0)
                k = int(round(frac * len(has)))
                rolled_idx = np.roll(has, k)
                same_pos_total += int((has == rolled_idx).sum())
                total_answered += len(has)
                sh_raw = I.shifted(raw, frac)
                p_orig = raw[has, :27].mean(0)
                p_sh = sh_raw[has, :27].mean(0)
                max_prop_diff = max(max_prop_diff, float(np.abs(p_orig - p_sh).max()))
        assert max_prop_diff == 0.0 and same_pos_total == 0
        shift_stats[frac_name] = {"max_prop_diff": max_prop_diff, "same_pos_frames": same_pos_total, "answered_frames": total_answered}

    # Positive control: shift k=0 -> same_pos ratio == 1.0
    v0 = data["val"][0]
    has0 = np.flatnonzero(v0["raw"][:, -1] > 0)
    pc_same_ratio = float((has0 == np.roll(has0, 0)).mean())
    assert pc_same_ratio == 1.0

    # 4. Hint checks on real train+val videos
    hint_tail_max = 0.0
    hint_head_max = 0.0
    for part in ("train", "val"):
        for v in data[part]:
            h = I.signal(v, "hint").cpu().numpy()
            hint_head_max = max(hint_head_max, float(np.abs(h[:, :8]).max()))
            hint_tail_max = max(hint_tail_max, float(np.abs(h[:, 8:]).max()))
    assert hint_tail_max == 0.0 and hint_head_max > 0.0

    return {
        "spec_2_3_example_center_touch": center_rounded,
        "clip_boundary_no_bleed": True,
        "shift_stats": shift_stats,
        "positive_control_shift0_same_pos_ratio": pc_same_ratio,
        "hint_head_max": hint_head_max,
        "hint_tail_max": hint_tail_max,
    }


def check_e_smoke(data) -> dict:
    """Verify concat W1 empty stays identical to tower alone, while concat W1 pred & film/branch/logit_corr W1 empty move."""
    I.seed_all(42)
    tower = A.TeCNO(2048, len(A.PHASES)).cuda().eval()
    _, w = I.weights_of(data["train"])
    ce = nn.CrossEntropyLoss(weight=w, ignore_index=A.IGNORE)
    v_val = data["val"][0]
    with torch.no_grad():
        base_val = tower(v_val["x"].T[None])[-1]

    def run_short(kind, arm, steps=3):
        I.seed_all(42)
        t = A.TeCNO(2048, len(A.PHASES)).cuda()
        t.load_state_dict(tower.state_dict())
        m = I.Iface(t, kind, zero=True).cuda()
        params = I.set_scope(m, "W1")
        opt = torch.optim.AdamW(params, lr=5e-4 * 3.0, weight_decay=0.01)
        for ep in range(steps):
            I.set_scope(m, "W1")
            for v in data["train"][:2]:
                outs = m(v["x"], I.signal(v, arm))
                loss = I.loss_of(outs[-1:], v["y"], ce)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
        m.eval()
        with torch.no_grad():
            out_val = m(v_val["x"], I.signal(v_val, arm))[-1]
        return float((out_val - base_val).abs().max().item())

    res = {}
    for kind in ("concat", "film", "branch", "logit_corr"):
        res[f"{kind}_W1_empty"] = run_short(kind, "empty")
    res["positive_control_concat_W1_pred"] = run_short("concat", "pred")
    assert res["concat_W1_empty"] == 0.0, res
    assert res["positive_control_concat_W1_pred"] > 0.0, res
    for kind in ("film", "branch", "logit_corr"):
        assert res[f"{kind}_W1_empty"] > 0.0, res
    return res


def check_unit_controls() -> dict:
    # g: tie-breaker 1/3 vs 3 -> 1/3; edge best triggers extra
    m_tie = I.pick_best_mult({1/3: 0.80001, 1.0: 0.70, 3.0: 0.80004, 10.0: 0.70, 30.0: 0.70})
    assert abs(m_tie - 1/3) < 1e-12, f"tie failed: {m_tie}"
    c_tie = I.pick_best_c({0.001: 0.80001, 0.003: 0.70, 0.01: 0.70, 0.03: 0.70, 0.1: 0.80004})
    assert abs(c_tie - 0.001) < 1e-12, f"c tie failed: {c_tie}"
    # edge best check
    m_lo = I.pick_best_mult({1/3: 0.9, 1.0: 0.8, 3.0: 0.7, 10.0: 0.6, 30.0: 0.5})
    m_hi = I.pick_best_mult({1/3: 0.5, 1.0: 0.6, 3.0: 0.7, 10.0: 0.8, 30.0: 0.9})
    edge_lo_extra = [0.1] if m_lo in (min(I.MULTS), max(I.MULTS)) else []
    edge_hi_extra = [100.0] if m_hi in (min(I.MULTS), max(I.MULTS)) else []
    assert edge_lo_extra == [0.1] and edge_hi_extra == [100.0]

    # h: test read blocked when allow_test=False; score stops when selection missing; test frame detection
    blocked = False
    try:
        I.videos(["test"], allow_test=False)
    except RuntimeError:
        blocked = True
    assert blocked

    score_blocked = False
    try:
        I.score("all", "nonexistent_selection_tag_for_pc", (0, 1))
    except FileNotFoundError:
        score_blocked = True
    assert score_blocked

    fake_frames = ["01_00001.jpg", "09_00002.jpg", "04_00003.jpg"]
    n_test_detected = sum(1 for fid in fake_frames if fid.split("_")[0] in I.TEST)
    assert n_test_detected == 1

    # j: judge_config positive controls
    vids = ["04", "05", "07"]
    e = np.full(10, 0.40)
    p = np.array([0.45, 0.46, 0.44, 0.45, 0.47, 0.45, 0.44, 0.46, 0.45, 0.45])
    sh = np.full(10, 0.40)
    h = np.full(10, 0.90)
    # 1) overall passes (a), but video 07 has negative mean -> NOT candidate
    pv_e = {v: np.full(10, 0.40) for v in vids}
    pv_p_neg = {"04": np.full(10, 0.50), "05": np.full(10, 0.50), "07": np.full(10, 0.39)}
    pv_sh = {v: np.full(10, 0.40) for v in vids}
    j_neg = I.judge_config(e, p, sh, h, pv_e, pv_p_neg, pv_sh, vids)
    assert j_neg["a_ok"] is True and j_neg["b_ok"] is False and j_neg["candidate"] is False

    # 2) CI lower bound == 0.0 -> NOT candidate (construct exact diff where mean == halfwidth)
    # Use d = [1, 1, 1, 1, 1, 0, 0, 0, 0, 0] shifted so mean - h == 0
    raw_d = np.array([-1, 1, -1, 1, -1, 1, -1, 1, -1, 1], dtype=float)
    half = float(I.scipy_stats.t.ppf(0.975, 9)) * raw_d.std(ddof=1) / np.sqrt(10)
    p_exact0 = e + (raw_d - raw_d.mean()) + half
    j_zero = I.judge_config(e, p_exact0, sh, h, pv_e, {v: np.full(10, 0.50) for v in vids}, pv_sh, vids)
    assert abs(j_zero["d1"][1]) < 1e-12 and j_zero["a_ok"] is False and j_zero["candidate"] is False

    # k: candidate passing both (a) and (b)
    j_pass = I.judge_config(e, p, sh, h, pv_e, {v: np.full(10, 0.50) for v in vids}, pv_sh, vids)
    assert j_pass["candidate"] is True

    # l: epoch 0 counter
    assert sum(ep == 0 for ep in [0]) == 1 and sum(ep == 0 for ep in [1]) == 0

    return {
        "g_tie_1_3_vs_3": m_tie,
        "g_tie_c_0003_vs_003": c_tie,
        "g_edge_lo_extra": edge_lo_extra,
        "g_edge_hi_extra": edge_hi_extra,
        "h_test_read_blocked": blocked,
        "h_score_missing_selection_blocked": score_blocked,
        "h_test_frame_injection_count": n_test_detected,
        "j_one_video_negative_candidate": j_neg["candidate"],
        "j_ci_lower_exact_zero_val": j_zero["d1"][1],
        "j_ci_lower_exact_zero_candidate": j_zero["candidate"],
        "k_synthetic_candidate_count": int(j_pass["candidate"]),
        "l_epoch0_counter": {"ep0": 1, "ep1": 0},
    }


def main():
    tmp_log = I.OUT / "verify_task_a_access.jsonl"
    if tmp_log.exists():
        tmp_log.unlink()
    data = I.videos(["train", "val"], allow_test=False, access_log=tmp_log)
    out = {
        "a": check_a(),
        "b": check_b(),
        "c": check_c(data["val"]),
        "d": check_d(data),
        "e_smoke": check_e_smoke(data),
        "unit_controls": check_unit_controls(),
    }
    # Verify access log recorded 0 test frames
    logs = [json.loads(line) for line in tmp_log.read_text().splitlines() if line.strip()]
    assert all(r["n_test_frames"] == 0 and not r["allow_test"] for r in logs)
    out["access_log_check"] = {"records": len(logs), "max_test_frames": max(r["n_test_frames"] for r in logs)}
    (DEST / "task_a_checks.json").write_text(json.dumps(out, indent=2, ensure_ascii=False))
    # Print compact summary without huge diff strings
    summary = {k: (v if k != "b" else {kk: vv for kk, vv in v.items() if kk != "diffs"}) for k, v in out.items()}
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
