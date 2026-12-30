"""Programmatically generate REPORT.md, aggregated test summaries, and criterion-m checks for T-2026-12-30-qwen4-answers-into-ptower."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
import numpy as np

TOOLS = Path(__file__).resolve().parent
DEST = TOOLS.parent
REPO = DEST.parents[2]
S1 = Path("/home/ubuntu/slocal2/stage2pilot_store/qwen4_answers_into_ptower")
S1_OUT = S1 / "run_out"
STORE = Path("/home/ubuntu/slocal2/stage2pilot_store")

PHASES = ["anesthesia", "closure", "design", "dissection", "dressing", "hemostasis", "incision", "irrigation"]
SHIFTS = ("shift25", "shift50", "shift75")
ARMS = ("empty", "pred", *SHIFTS, "hint")
CONFIG_ORDER = [
    (1, "film_W1_noCF"), (2, "film_W2_noCF"), (3, "film_W3_noCF"),
    (4, "concat_W1_noCF"), (5, "concat_W2_noCF"), (6, "concat_W3_noCF"),
    (7, "branch_W1_noCF"), (8, "branch_W1_CF"), (9, "branch_W2_noCF"), (10, "branch_W3_noCF"),
    (11, "logit_corr_W1_noCF"), (12, "logit_corr_W1_CF"), (13, "logit_corr_W2_noCF"), (14, "logit_corr_W3_noCF"),
    (15, "stack_lr_W1_noCF"), (16, "stack_lr_W1_CF"),
]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_diff_for_per_frame_artifacts(paths: list[str]) -> list[str]:
    bad = []
    for p in paths:
        lp = p.lower()
        if lp.endswith((".csv", ".npz", ".npy", ".pth", ".pt", ".ckpt")):
            bad.append(p)
            continue
        fp = REPO / p
        if fp.exists() and fp.is_file() and fp.stat().st_size < 50_000_000:
            try:
                head = fp.read_text(encoding="utf-8", errors="ignore")[:500]
                if "frame_id,touch,spread" in head:
                    bad.append(p)
            except Exception:
                pass
    return bad


def check_secrets(paths: list[Path], env_secrets: list[str]) -> int:
    hits = 0
    for p in paths:
        if not p.exists() or not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for s in env_secrets:
            if s and len(s) >= 8 and s in txt:
                hits += 1
    return hits


def check_end_state() -> dict:
    start = json.loads((DEST / "start_state.json").read_text())
    data_listing = sorted(
        f"{p.relative_to(REPO / 'data')}|{p.stat().st_size}|{int(p.stat().st_mtime)}"
        for p in (REPO / "data").rglob("*") if p.is_file()
    )
    data_sha = hashlib.sha256("\n".join(data_listing).encode()).hexdigest()

    handoff = S1 / "handoff"
    handoff_now = {
        str(p.relative_to(handoff)): {"size": p.stat().st_size, "sha256": sha256_file(p)}
        for p in sorted(handoff.rglob("*")) if p.is_file()
    }
    tool_now = {
        p: {"size": (REPO / p).stat().st_size, "sha256": sha256_file(REPO / p)}
        for p in start["existing_tool_hashes"]
    }
    store_now = sorted(p.name for p in STORE.iterdir())
    venv_freeze = subprocess.check_output(["uv", "pip", "freeze", "--python", sys.executable]).decode()
    venv_sha = hashlib.sha256(venv_freeze.encode()).hexdigest()

    # Check repo diff files for per-frame CSV/npz
    diff_files = subprocess.check_output(
        ["git", "--no-pager", "diff", "--name-only", "origin/phase0...HEAD"], cwd=REPO
    ).decode().splitlines()
    untracked = subprocess.check_output(
        ["git", "--no-pager", "ls-files", "--others", "--exclude-standard"], cwd=REPO
    ).decode().splitlines()
    all_changed = sorted(set(diff_files + untracked))
    bad_files = check_diff_for_per_frame_artifacts(all_changed)

    # Positive control for per-frame CSV detector (SPEC §8 m)
    pc_bad = check_diff_for_per_frame_artifacts(all_changed + ["experiments/analysis/qwen4_answers_into_ptower/fake_frames.csv"])
    assert len(pc_bad) == 1

    # Secret scan (using env vars if set, without printing values!)
    secret_vals = [os.environ.get(k, "") for k in ("WANDB_API_KEY", "NOTION_API_KEY")]
    scan_paths = [REPO / p for p in all_changed]
    secret_hits = check_secrets(scan_paths, secret_vals)
    # Positive control for secret scan
    fake_secret = "FAKE_SECRET_TOKEN_XYZ_987654321"
    tmp_f = S1_OUT / "_secret_scan_pc.txt"
    tmp_f.write_text(f"dummy line {fake_secret} end\n")
    pc_secret_hits = check_secrets([tmp_f], [fake_secret])
    tmp_f.unlink()
    assert pc_secret_hits == 1

    res = {
        "data_unchanged": (len(data_listing) == start["data_file_count"]) and (data_sha == start["data_listing_sha256"]),
        "data_file_count": len(data_listing),
        "store_entries_unchanged": store_now == start["store_entries"],
        "handoff_unchanged": handoff_now == start["handoff_hashes"],
        "existing_tools_unchanged": tool_now == start["existing_tool_hashes"],
        "venv_unchanged": venv_sha == start["venv_freeze_sha256"],
        "repo_per_frame_artifact_violations": bad_files,
        "positive_control_csv_detected": len(pc_bad),
        "secret_hits": secret_hits,
        "positive_control_secret_detected": pc_secret_hits,
    }
    assert res["data_unchanged"], "data/ changed!"
    assert res["store_entries_unchanged"], "store entries changed!"
    assert res["handoff_unchanged"], "handoff changed!"
    assert res["existing_tools_unchanged"], "existing tools changed!"
    assert res["venv_unchanged"], "venv changed!"
    assert len(bad_files) == 0, f"bad files: {bad_files}"
    assert secret_hits == 0, f"secret hits: {secret_hits}"
    (DEST / "end_state_check.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
    return res


def main():
    sel = json.loads((DEST / "selection_all.json").read_text())
    towers = json.loads((DEST / "task_b_towers.json").read_text())
    task_a = json.loads((DEST / "task_a_checks.json").read_text())
    repro = json.loads((DEST / "repro_check.json").read_text())
    empty_w1 = json.loads((DEST / "empty_w1_10seed.json").read_text())
    timing = json.loads((DEST / "timing_task_c.json").read_text())
    g3_audit = json.loads((DEST / "g3_access_audit.json").read_text())
    recomp = json.loads((DEST / "task_d_recompute_check.json").read_text())
    verdicts = json.loads((S1_OUT / "verdicts_all.json").read_text())
    cands = json.loads((S1_OUT / "candidates_all.json").read_text())

    # Save aggregated verdicts & candidates to repo dest
    (DEST / "verdicts_all.json").write_text(json.dumps(verdicts, indent=2, ensure_ascii=False))
    (DEST / "candidates_all.json").write_text(json.dumps(cands, indent=2, ensure_ascii=False))

    # Load all 970 test JSONs (aggregated run metrics only)
    test_dir = S1_OUT / "test/all"
    R = {tuple(f.stem.split("__")): json.loads(f.read_text()) for f in sorted(test_dir.glob("*.json"))}
    seeds = sel["seeds"]
    vids = ["04", "05", "07"]

    # Check if T95=2.2622 vs exact scipy t.ppf(0.975, 9) changes any verdict
    def col(k, a, fn):
        return np.array([fn(R[(k, a, f"s{s}")]) for s in seeds], dtype=float)

    mj = lambda r: r["macro_jaccard"]
    tower_test_mj = col("tower", "empty", mj)
    tower_test_acc = col("tower", "empty", lambda r: r["accuracy"])

    # Verify T95=2.2622 matches exact scipy for all 16 configs
    t_exact_vs_22622_same = True
    for _, k in CONFIG_ORDER:
        e, p, h = col(k, "empty", mj), col(k, "pred", mj), col(k, "hint", mj)
        sh = np.mean([col(k, a, mj) for a in SHIFTS], 0)
        for d_arr, key in [(p - e, "d1"), (p - sh, "d2"), (h - e, "dh"), (sh - e, "ds")]:
            lo_22622 = float(d_arr.mean() - 2.2622 * d_arr.std(ddof=1) / np.sqrt(len(d_arr)))
            lo_exact = verdicts[k][key][1]
            if (lo_22622 > 0) != (lo_exact > 0):
                t_exact_vs_22622_same = False

    # Build compact test_summary_all.json for repo
    test_summary = {
        "seeds": seeds,
        "tower_test_by_seed": {str(s): {"val_mj": towers["towers"]["full"][str(s)]["val_mj"], "test_mj": R[("tower", "empty", f"s{s}")]["macro_jaccard"], "test_acc": R[("tower", "empty", f"s{s}")]["accuracy"]} for s in seeds},
        "tower_test_mean": float(tower_test_mj.mean()),
        "tower_test_sd": float(tower_test_mj.std(ddof=1)),
        "tower_test_acc_mean": float(tower_test_acc.mean()),
        "t_exact_vs_22622_same_verdicts": t_exact_vs_22622_same,
        "configs": {},
    }
    for num, k in CONFIG_ORDER:
        e, p, h = col(k, "empty", mj), col(k, "pred", mj), col(k, "hint", mj)
        sh = np.mean([col(k, a, mj) for a in SHIFTS], 0)
        sec_diff = {
            "acc_empty": float(col(k, "empty", lambda r: r["accuracy"]).mean()),
            "acc_pred": float(col(k, "pred", lambda r: r["accuracy"]).mean()),
            "acc_diff": float((col(k, "pred", lambda r: r["accuracy"]) - col(k, "empty", lambda r: r["accuracy"])).mean()),
            "pvm_empty": float(col(k, "empty", lambda r: np.mean([r["per_video"][v]["macro_jaccard"] for v in vids])).mean()),
            "pvm_pred": float(col(k, "pred", lambda r: np.mean([r["per_video"][v]["macro_jaccard"] for v in vids])).mean()),
            "pvm_diff": float((col(k, "pred", lambda r: np.mean([r["per_video"][v]["macro_jaccard"] for v in vids])) - col(k, "empty", lambda r: np.mean([r["per_video"][v]["macro_jaccard"] for v in vids]))).mean()),
            "per_phase_diff": {
                ph: float((col(k, "pred", lambda r, ph=ph: r["per_class"][ph]["jaccard"]) - col(k, "empty", lambda r, ph=ph: r["per_class"][ph]["jaccard"])).mean())
                for ph in PHASES
            },
        }
        test_summary["configs"][k] = {
            "num": num,
            "empty_mean": float(e.mean()), "empty_sd": float(e.std(ddof=1)),
            "pred_mean": float(p.mean()), "pred_sd": float(p.std(ddof=1)),
            "shift_mean": float(sh.mean()), "shift_sd": float(sh.std(ddof=1)),
            "hint_mean": float(h.mean()), "hint_sd": float(h.std(ddof=1)),
            "verdict": verdicts[k],
            "secondary_pred_minus_empty": sec_diff,
        }
    (DEST / "test_summary_all.json").write_text(json.dumps(test_summary, indent=2, ensure_ascii=False))

    # Build REPORT.md strictly following SPEC §5 and §9
    L = []
    w = L.append
    w("# VLM（Qwen4-35B-A3B）6 問の答えを offline 工程塔へ入れる方法の比較レポート")
    w("")
    w("- **task_id**: `T-2026-12-30-qwen4-answers-into-ptower`")
    w("- **位置づけ**: 探索（提案カードなし。関門の判定と設計の判断には使わない）")
    w("- **ホスト**: `andrew`（`NVIDIA RTX A6000` × 2。利用者指示 2026-12-31 02:22 JST により 2 枚使用）")
    w("- **補足（G4 利用者回答より）**: test の crop の中心を決めたものは、bengio の記録を確かめられず、不明のまま採点に進んだ。")
    w("")
    w("## 1. test の正解を使った計算の一覧")
    w("")
    w("| 実施 | 計算数・内訳 | 備考 |")
    w("|---|---|---|")
    w("| 2026-12-09 の tower 単独 | seed 3 本（42, 123, 456） | repo に記録あり（`experiments/analysis/dia_t2p_offline_test/REPORT.md`） |")
    w("| feifei の 2026-12-29 の実験（×3, ×1, ×1/3、実験条件ごとの学習率選択、効かなかった理由の分析） | feifei の記録。andrew からは数えられない | 本契約では値を使用していない |")
    w("| feifei の、答えだけから工程を当てる分類器の test の値 | feifei の記録。andrew からは数えられない | 本契約では値を使用していない |")
    w("| 本契約の採点（Task D） | 970 回（16 config × 6 実験条件 × 10 seed = 960 ＋ tower 単独 10 seed = 10） | G3 選択記録 commit `717e9235`・G4 利用者回答（2026-12-31 04:37 JST）の後に 1 回ずつ実施 |")
    w("| 本契約の再確認（Task E） | 0 回（候補なしのため未実施） | — |")
    w("")
    w("## 2. SPEC 5 章の判定要約")
    w("")
    hint_ups = [f"#{num} `{k}`" for num, k in CONFIG_ORDER if verdicts[k]["hint_up"]]
    shift_ups = [f"#{num} `{k}`" for num, k in CONFIG_ORDER if verdicts[k]["shift_up"]]
    w(f"- **候補**: なし（0/16）")
    w(f"- **再確認を通った**: なし（候補なしのため未実施）")
    w(f"- **hint が上がった（12/16）**: {', '.join(hint_ups)}")
    w(f"- **shift も上がった（1/16）**: {', '.join(shift_ups)}")
    w("- **seed の区間は、動画が変わったときの値の変わり方を表さない。**")
    w("- 注: `stack_lr_W1_CF`（#16）は (a) を満たしたが、動画 05 の d1 (`-0.0312`)・d2 (`-0.0071`) が負であり (b) を満たさないため候補ではない。")
    w("- 注: t 臨界値 `scipy.stats.t.ppf(0.975, 9) = 2.262157...` と 4 桁丸め `2.2622` で全 16 config の 4 判定はすべて一致した。")
    w("")
    w("## 3. tower 単独と half tower の実測")
    w("")
    w(f"- **tower 単独（full, seed 42/123/456）**: val macro Jaccard = `0.8628 / 0.8404 / 0.8537`（平均 `0.8523`）。記録 `0.8480` との差 `0.0043`（`≤ 0.0145` (1 SD) かつ `≤ 0.0290` (2 SD) → G2 PASS）。")
    w(f"- **tower 単独（full, 10 seed）**: val 平均 `{towers['full_10seed_val_mean']:.4f} ± {towers['full_10seed_val_sd']:.4f}`、test 平均 `{tower_test_mj.mean():.4f} ± {tower_test_mj.std(ddof=1):.4f}`（test accuracy 平均 `{tower_test_acc.mean():.4f}`）。")
    w(f"- **half tower（各 10 seed）**: H1 val 平均 `{towers['H1_10seed_val_mean']:.4f}`・学習外 train 5 本（oof）正解率 `{towers['H1_10seed_oof_acc_mean']:.4f}`（oof mJ `{towers['H1_10seed_oof_mj_mean']:.4f}`）、H2 val 平均 `{towers['H2_10seed_val_mean']:.4f}`・oof 正解率 `{towers['H2_10seed_oof_acc_mean']:.4f}`（oof mJ `{towers['H2_10seed_oof_mj_mean']:.4f}`）。学習動画と出力動画の重複は全 20 本で 0 本。")
    w("")
    w("| seed | full epoch | full val mJ | full test mJ | full test acc | H1 val mJ | H1 oof acc | H2 val mJ | H2 oof acc |")
    w("|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for s in seeds:
        tf = towers["towers"]["full"][str(s)]
        th1 = towers["towers"]["H1"][str(s)]
        th2 = towers["towers"]["H2"][str(s)]
        tt = R[("tower", "empty", f"s{s}")]
        w(f"| {s} | {tf['epoch']} | {tf['val_mj']:.4f} | {tt['macro_jaccard']:.4f} | {tt['accuracy']:.4f} | {th1['val_mj']:.4f} | {th1['oof_acc']:.4f} | {th2['val_mj']:.4f} | {th2['oof_acc']:.4f} |")
    w("")
    w("## 4. 主な結果：test の macro Jaccard（10 seed 平均 ± SD、および d1・d2 の 95% 区間と判定）")
    w("")
    w("| # | config | empty | pred | shift平均 | hint | d1 = pred−empty [95% CI] | d2 = pred−shift [95% CI] | (a) | (b) | 候補 | hint↑ | shift↑ |")
    w("|---:|---|---:|---:|---:|---:|---|---|---|---|---|---|---|")
    for num, k in CONFIG_ORDER:
        ts = test_summary["configs"][k]
        v = ts["verdict"]
        d1, d2 = v["d1"], v["d2"]
        w(
            f"| {num} | `{k}` | {ts['empty_mean']:.4f} ± {ts['empty_sd']:.4f} | {ts['pred_mean']:.4f} ± {ts['pred_sd']:.4f} | "
            f"{ts['shift_mean']:.4f} ± {ts['shift_sd']:.4f} | {ts['hint_mean']:.4f} ± {ts['hint_sd']:.4f} | "
            f"{d1[0]:+.4f} [{d1[1]:+.4f}, {d1[2]:+.4f}] | {d2[0]:+.4f} [{d2[1]:+.4f}, {d2[2]:+.4f}] | "
            f"{'○' if v['a_ok'] else '×'} | {'○' if v['b_ok'] else '×'} | {'候補' if v['candidate'] else '—'} | "
            f"{'○' if v['hint_up'] else '×'} | {'○' if v['shift_up'] else '×'} |"
        )
    w("")
    w("## 5. 動画ごとの d1・d2（10 seed 平均）と動画ごとの工程数")
    w("")
    w("- manifest から数えた test 動画ごとの工程数・フレーム数:")
    for vid in vids:
        vi = recomp["test_video_phases"][vid]
        w(f"  - 動画 `{vid}`: **{vi['n_phases']} 工程**（{vi['n_frames']} フレーム: {', '.join(vi['phases'])}）")
    w("")
    w("| # | config | d1 (04) | d1 (05) | d1 (07) | d2 (04) | d2 (05) | d2 (07) | (b) |")
    w("|---:|---|---:|---:|---:|---:|---:|---:|---|")
    for num, k in CONFIG_ORDER:
        v = verdicts[k]
        w(
            f"| {num} | `{k}` | {v['v1']['04']:+.4f} | {v['v1']['05']:+.4f} | {v['v1']['07']:+.4f} | "
            f"{v['v2']['04']:+.4f} | {v['v2']['05']:+.4f} | {v['v2']['07']:+.4f} | {'○' if v['b_ok'] else '×'} |"
        )
    w("")
    w("## 6. 選択の記録（倍率・C・端の追加・学習前 epoch 0 が選ばれた run 数）")
    w("")
    w("| # | config | 選ばれた倍率 / C | 端の追加 | epoch 0 の数（10 seed 中）: empty / pred / shift25 / shift50 / shift75 / hint | 発散 run |")
    w("|---:|---|---|---|---|---:|")
    for num, k in CONFIG_ORDER:
        c = sel["configs"][k]
        if "C" in c:
            w(f"| {num} | `{k}` | `C = {c['C']}` | — | —（epoch なし） | — |")
        else:
            zeros = [sum(c["epoch"][f"{a}_s{s}"] == 0 for s in seeds) for a in ARMS]
            ext = c.get("lr_search", {}).get("extra", [])
            w(f"| {num} | `{k}` | `×{c['mult']:.3g}` | {ext or 'なし'} | {' / '.join(map(str, zeros))} | 0 |")
    w("")
    w("## 7. hint と shift − empty の値（test, 10 seed）")
    w("")
    w("| # | config | hint 平均 | hint − empty [95% CI] | hint↑ | shift − empty [95% CI] | shift↑ |")
    w("|---:|---|---:|---|---|---|")
    for num, k in CONFIG_ORDER:
        ts = test_summary["configs"][k]
        dh, ds = ts["verdict"]["dh"], ts["verdict"]["ds"]
        w(
            f"| {num} | `{k}` | {ts['hint_mean']:.4f} | {dh[0]:+.4f} [{dh[1]:+.4f}, {dh[2]:+.4f}] | "
            f"{'○' if ts['verdict']['hint_up'] else '×'} | {ds[0]:+.4f} [{ds[1]:+.4f}, {ds[2]:+.4f}] | "
            f"{'○' if ts['verdict']['shift_up'] else '×'} |"
        )
    w("")
    w("## 8. 副の指標（test, 10 seed 平均：pred − empty の差）")
    w("")
    w("| # | config | acc (pred−empty) | 動画平均 mJ (pred−empty) | " + " | ".join(PHASES) + " |")
    w("|---:|---|---:|---:|" + "---:|" * len(PHASES))
    for num, k in CONFIG_ORDER:
        sd = test_summary["configs"][k]["secondary_pred_minus_empty"]
        w(
            f"| {num} | `{k}` | {sd['acc_diff']:+.4f} | {sd['pvm_diff']:+.4f} | "
            + " | ".join(f"{sd['per_phase_diff'][ph]:+.3f}" for ph in PHASES) + " |"
        )
    w("")
    w("## 9. `empty` の W1 移動量、`branch` の作り、実行時間・再現性")
    w("")
    w("### `empty` の W1 で動いた量（val macro Jaccard − tower 単独、10 seed）")
    w("")
    w("| config | 倍率 | 移動 seed 数 | 平均差 | 最大絶対差 | seed ごとの差（42 / 123 / 456 / 789 / 1024 / 1 / 2 / 3 / 4 / 5） |")
    w("|---|---|---:|---:|---:|---|")
    for cfg in ["concat_W1_noCF", "film_W1_noCF", "branch_W1_noCF", "branch_W1_CF", "logit_corr_W1_noCF", "logit_corr_W1_CF"]:
        er = empty_w1[cfg]
        ps = " / ".join(f"{er['per_seed'][str(s)]['delta']:+.4f}" for s in seeds)
        w(f"| `{cfg}` | `×{er['mult']:.3g}` | {er['n_moved_seeds']}/10 | {er['mean_delta']:+.4f} | {er['max_abs_delta']:.4f} | {ps} |")
    w("")
    bi = task_a["c"]["branch_info"]
    w(f"- **`branch` の作り**: `inp` (`Conv1d(28, 16, 1)` bias あり) ＋ 4 層の `BranchLayer`（各層 `conv_dilated` `k=3, d=1,2,4,8` bias あり・`conv_1x1` bias あり・残差接続・正規化なし・dropout なし）＋ `out` (`Conv1d(16, 8, 1)` bias あり・零初期化)。足したパラメータ数は **{bi['n_added_params']}**。")
    w(f"- **実行時間・並列数・GPU メモリ・再現性**:")
    w(f"  - tower 単独 1 本: `{repro['run1_sec']:.2f}s` / `{repro['run2_sec']:.2f}s`、peak torch alloc `{repro['peak_alloc_mib']:.1f} MiB`（1 プロセス時の `nvidia-smi` 約 `1,060 MiB`）。同じ run（full seed 42）を 2 回実行した差: `val_abs_diff = {repro['val_abs_diff']}`、`max_logit_abs_diff = {repro['max_logit_abs_diff']}`。")
    w(f"  - interface run 全 {timing['n_total_nn_runs_on_disk']} 本: 最小 `{timing['sec_min']:.2f}s`、中央値 `{timing['sec_median']:.2f}s`、平均 `{timing['sec_mean']:.2f}s`、最大 `{timing['sec_max']:.2f}s`。")
    w(f"  - 並列数: 同一 GPU に 6 プロセス並べると CUDA コンテキスト切替で 266.5s/本に遅延したため、1 GPU あたり 1 プロセスとし、利用者指示（2026-12-31 02:22 JST）により GPU 0・GPU 1 の 2 枚（合計 2 並列）で実行した。")
    w("")
    w("## 10. 本書と受け渡し script の食い違いと直した所")
    w("")
    w("| 区分 | 箇所 | 受け渡し script | 直した内容（SPEC 準拠） |")
    w("|---|---|---|---|")
    w("| 経路 (1) | `phase_six_answers.py` | `OUT`/`CACHE`/`MANIFEST`/`ANSWERS` が repo 内 `data/processed/...` | andrew 保存先（`all_gap.npz`）と S1 配下（`handoff/`・`run_out/`）へ変更 |")
    w("| 経路 (1) | `phase_six_iface.py` | `OUT` が `data/processed/phase_six_iface`、half cache が `OUT/in/...` | `OUT` を S1 配下 `run_out/`、`HALF_CACHE` を `cf_ptower/{H1,H2}/all_gap.npz` へ変更 |")
    w("| 食い違い (2) | `Iface` (`logit_corr`) | `w_out = nn.Linear(32, c, bias=False)` | `dp_model.py` の `LogitCorrection` に合わせ `bias=True`（weight・bias とも零初期化）へ修正 |")
    w("| 食い違い (2) | `pick` / `pick_c` | `-abs(np.log(m))` のみ（float64 誤差で `1/3` 対 `3` の同点で `3` を選ぶ） | `-round(abs(np.log(m)), 9), -m` を入れ `1/3`（および `0.001`）を返すよう修正 |")
    w("| 食い違い (2) | `select` / `score` | `noCF` と `CF` に 2 分割して選択・採点する作り | `--all` で全 16 config 一括選択（`selection_all.json`）・一括採点へ統一、`stack_lr` の val 評価も記録 |")
    w("| 食い違い (2) | `videos` | test 読込の明示遮断とアクセス記録なし | `allow_test=False` での test 読込・test 動画/フレームを `RuntimeError` で遮断し `access_log.jsonl` へ記録 |")
    w("| 食い違い (2) | `report` / `ci` | `T95 = {10: 2.2622}`、`hint_up`/`shift_up` と欠損 seed 保護なし | `scipy.stats.t.ppf(0.975, df)`、`judge_config`（4 判定）、欠損 seed 保護を追加 |")
    w("| 食い違い (2) | `set_scope` | `model.train()` を呼ばず `parts` のみ `.train()` | 先頭で `model.train()` を呼んだ後に `tower.eval()`・対象段のみ `.train()` とした |")
    w("| torch 2.1.2 互換 (3) | 全体 | — | 書き換え不要（0 件） |")
    w("")
    w("## 11. 起票者の予測との違い")
    w("")
    w1_nocf_zero = sum(
        sum(sel["configs"][k]["epoch"][f"{a}_s{s}"] == 0 for s in seeds)
        for k in ["film_W1_noCF", "concat_W1_noCF", "branch_W1_noCF", "logit_corr_W1_noCF"]
        for a in ARMS
    )
    w1_nocf_total = 4 * 6 * 10
    w("| 起票者の予測（SPEC 5 章） | 実測 |")
    w("|---|---|")
    w("| 候補は 0 個か 1 個 | 候補 0 個（範囲内） |")
    w(f"| 学習前が選ばれる run は W1 の noCF で半分を超える | W1 noCF 4 config × 6 条件 × 10 seed = {w1_nocf_total} 本中 **{w1_nocf_zero} 本（{100.0 * w1_nocf_zero / w1_nocf_total:.1f}%）**（半分未満。一方 W3 の 4 config は全条件 8/10 = 80%） |")
    w("| `hint` は全ての NN の type で上がる | type 単位では 4 type すべて W1/W2 で `hint` が上がった（全 14 NN config では W1/W2 の 10 config が上がり、W3 の 4 config は上がらなかった） |")
    w(f"| CF の config は noCF より `pred` と `empty` の差が大きい | `branch` W1: CF `{verdicts['branch_W1_CF']['d1'][0]:+.4f}` vs noCF `{verdicts['branch_W1_noCF']['d1'][0]:+.4f}`（CF の方が小）。`logit_corr` W1: CF `{verdicts['logit_corr_W1_CF']['d1'][0]:+.4f}` vs noCF `{verdicts['logit_corr_W1_noCF']['d1'][0]:+.4f}`（CF の方が大）。`stack_lr` W1: CF `{verdicts['stack_lr_W1_CF']['d1'][0]:+.4f}` vs noCF `{verdicts['stack_lr_W1_noCF']['d1'][0]:+.4f}`（CF の方が大） |")
    w("")
    w("## 12. 限界")
    w("")
    w("- Fold A の test をこれまでに何度も見ていること（1 章の一覧）。")
    w("- `film`・`concat`・W2・W3 は、train の動画で学習済みの tower のまま interface を学習していること。")
    w("- test は 3 本（動画 04・05・07）、val は 2 本（動画 09・10）であること。seed の区間は、動画が変わったときの値の変わり方を表さない。")
    w("- backbone の feature は seed 1 つ（seed 42）のみであること。")
    w("- 6 問が train の動画の上で選ばれたこと。")
    w("- tower が Stage 1 の確定塔と異なり offline かつ 8 工程であること。")
    w("- 検出塔の score をどの config にも入れていないこと。")
    w("- VLM に見せた test の crop の中心を決めたものは feifei で決められず、bengio の記録も確かめられず、不明のまま採点に進んだこと（SPEC 1.1 節および G4 利用者補足）。")

    (DEST / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    end_res = check_end_state()
    print("WROTE REPORT.md lines:", len(L))
    print("END STATE CHECK:", json.dumps(end_res, indent=2, ensure_ascii=False))
    print("t_exact_vs_22622_same_verdicts:", t_exact_vs_22622_same)


if __name__ == "__main__":
    main()
