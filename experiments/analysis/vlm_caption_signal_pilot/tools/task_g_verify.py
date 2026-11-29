"""Task G 最終整合性検証（SPEC §9 h・j・k および陽性対照）。"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
STORE = Path("/home/ubuntu/slocal2/stage2pilot_store/vlm_caption_signal_pilot")
P1_DIR = ROOT / "experiments/phase1"
TOOLS_DIR = ROOT / "experiments/analysis/vlm_caption_signal_pilot/tools"
TEST_VIDEOS = {"04", "05", "07"}
URL_RE = re.compile(r"https?://[^\s'\"`<>]+")


def check_h() -> dict:
    v2p_main = sorted(P1_DIR.glob("vlm_caption_signal_pilot_dp_*_ep16_seed42"))
    v2p_ep4 = sorted(P1_DIR.glob("vlm_caption_signal_pilot_dp_*_ep4chk_*_ep4_seed42"))
    v2p_default = sorted(P1_DIR.glob("vlm_caption_signal_pilot_dp_defaultchk_*_ep4_seed42"))
    v2t_main = sorted(P1_DIR.glob("vlm_caption_signal_pilot_pd_*_ep16_seed42"))
    v2t_ep4 = sorted(P1_DIR.glob("vlm_caption_signal_pilot_pd_*_ep4_seed42"))

    v2p_rc_map = {}
    v2p_runs_log = json.loads((STORE / "task_e/v2p_runs.json").read_text())
    for item in v2p_runs_log if isinstance(v2p_runs_log, list) else v2p_runs_log.get("runs", []):
        if isinstance(item, dict) and "rc" in item:
            key = item.get("run_dir") or item.get("name") or f"{item.get('scope')}_{item.get('type')}_{item.get('arm')}_{item.get('epochs')}"
            v2p_rc_map[key] = item["rc"]

    v2p_bad = []
    for d in v2p_main:
        ok = (d / "metrics.json").exists() and (d / "metrics_last.json").exists()
        for ep in (4, 8, 12, 16):
            mp = d / f"metrics_ep{ep}.json"
            pp = d / f"predictions/val_probs_ep{ep}.npz"
            if not (mp.exists() and pp.exists()):
                ok = False
            else:
                m = json.loads(mp.read_text())
                if not m.get("iface_last") or m["iface_last"].get("last_l2") is None:
                    ok = False
        if not ok:
            v2p_bad.append(d.name)
    for d in v2p_ep4:
        if not ((d / "metrics_ep4.json").exists() and (d / "predictions/val_probs_ep4.npz").exists()):
            v2p_bad.append(d.name)
    v2p_nonzero_rc = [k for k, v in v2p_rc_map.items() if v != 0]

    v2t_bad = []
    v2t_hosts = {}
    for d in v2t_main + v2t_ep4:
        mp = d / "v2t_metrics.json"
        rc_ok = (d / "exit_code.txt").exists() and (d / "exit_code.txt").read_text().strip() == "0"
        ok = rc_ok and mp.exists()
        if ok:
            m = json.loads(mp.read_text())
            h = m.get("server", "UNKNOWN")
            v2t_hosts[h] = v2t_hosts.get(h, 0) + 1
            req_eps = ("4",) if d.name.endswith("_ep4_seed42") else ("4", "8", "12", "16")
            for ep in req_eps:
                if ep not in m.get("per_epoch_1idx", {}) or ep not in m.get("iface_last_by_ep1", {}):
                    ok = False
                if h == "ilya" and not (d / f"predictions/val_{'ctrl' if m['arm']=='empty' else 'inj'}_ep{int(ep)-1}.json.gz").exists():
                    ok = False
        if not ok:
            v2t_bad.append(d.name)

    # 陽性対照: 存在しない run 名で 0 件
    nonexist = list(P1_DIR.glob("vlm_caption_signal_pilot_pd_NOEXIST_W1_empty_ep16_seed42"))
    ep4_v2p = json.loads((STORE / "task_e/ep4_compare.json").read_text())
    ep4_v2t = json.loads((STORE / "task_f/v2t_ep4_compare.json").read_text())

    return {
        "v2p_main_count": len(v2p_main),
        "v2p_ep4_count": len(v2p_ep4),
        "v2p_default_count": len(v2p_default),
        "v2p_nonzero_rc": v2p_nonzero_rc,
        "v2t_main_count": len(v2t_main),
        "v2t_ep4_count": len(v2t_ep4),
        "total_runs": len(v2p_main) + len(v2p_ep4) + len(v2p_default) + len(v2t_main) + len(v2t_ep4),
        "v2p_bad": v2p_bad,
        "v2t_bad": v2t_bad,
        "v2t_hosts_all43": v2t_hosts,
        "control_nonexist_count": len(nonexist),
        "v2p_ep4_vs_ep8_ctrl": {k: v["control_ep4_vs_ep8_max_abs_diff"] for k, v in ep4_v2p["by_scope"].items()},
        "v2t_ep4_vs_ep8_ctrl": ep4_v2t["control_ep4_vs_ep8_metric_diffs"],
        "pass": (len(v2p_main) == 63 and len(v2p_ep4) == 3 and len(v2p_default) >= 1
                 and len(v2t_main) == 42 and len(v2t_ep4) == 1
                 and not v2p_bad and not v2p_nonzero_rc and not v2t_bad and len(nonexist) == 0),
    }


def check_j() -> dict:
    overlaps = {}
    cap = json.loads((STORE / "caption_stats.json").read_text())
    overlaps["caption_gen"] = sorted(set(cap["videos"]) & TEST_VIDEOS)
    sig = json.loads((STORE / "signals_manifest.json").read_text())
    sig_vids = set()
    for info in sig.get("files", {}).values():
        sig_vids.update(info.get("videos", []))
    overlaps["signals"] = sorted(sig_vids & TEST_VIDEOS)

    v2p_vids = set()
    for d in sorted(P1_DIR.glob("vlm_caption_signal_pilot_dp_*")):
        mp = d / "metrics.json"
        if mp.exists():
            m = json.loads(mp.read_text())
            v2p_vids.update(m.get("train_videos", []))
            v2p_vids.update(m.get("val_videos", []))
            v2p_vids.update(m.get("per_video", {}).keys())
    overlaps["v2p_runs"] = sorted(v2p_vids & TEST_VIDEOS)

    v2t_ov = set()
    for d in sorted(P1_DIR.glob("vlm_caption_signal_pilot_pd_*")):
        mp = d / "v2t_metrics.json"
        if mp.exists():
            m = json.loads(mp.read_text())
            v2t_ov.update(m.get("videos", {}).get("test_overlap", []))
    overlaps["v2t_runs"] = sorted(v2t_ov)

    ctrl = sorted(({"01", "04", "09"}) & TEST_VIDEOS)
    all_zero = all(len(v) == 0 for v in overlaps.values())
    return {"overlaps": overlaps, "control_with_04": ctrl, "pass": all_zero and ctrl == ["04"]}


def check_k() -> dict:
    base = json.loads((STORE / "start/baseline.json").read_text())

    # 1. protected_stat.jsonl 全件照合
    changed, missing, checked = 0, 0, 0
    changed_samples = []
    with open(STORE / "start/protected_stat.jsonl", encoding="utf-8") as fh:
        for line in fh:
            path_s, sz, mtime_ns = json.loads(line)
            checked += 1
            p = Path(path_s)
            if not p.is_absolute():
                p = ROOT / p
            try:
                st = os.stat(p)
            except FileNotFoundError:
                missing += 1
                if len(changed_samples) < 5:
                    changed_samples.append(("missing", path_s))
                continue
            if st.st_size != sz or st.st_mtime_ns != mtime_ns:
                changed += 1
                if len(changed_samples) < 5:
                    changed_samples.append(("modified", path_s, (sz, st.st_size), (mtime_ns, st.st_mtime_ns)))

    # 2. .venv freeze SHA-256 照合（開始時と同じ uv pip list --format=freeze）
    freeze_out = subprocess.check_output(
        ["uv", "pip", "list", "--format=freeze", "--python", str(ROOT / ".venv/bin/python")],
        text=True,
        stderr=subprocess.DEVNULL,
    )
    venv_sha = hashlib.sha256(freeze_out.encode("utf-8")).hexdigest()
    venv_unchanged = venv_sha == base["original_venv_sha256"]

    # 3. 外部推論 URL 不在監査（生成・埋め込み実装）+ 陽性対照
    audit_files = [TOOLS_DIR / "captions.py", TOOLS_DIR / "redact.py", TOOLS_DIR / "build_signals.py"]
    found_urls = {}
    for p in audit_files:
        txt = p.read_text(encoding="utf-8")
        urls = URL_RE.findall(txt)
        if urls:
            found_urls[p.name] = urls
    # 陽性対照: 外部 URL を 1 つ足した写し
    tampered_txt = audit_files[0].read_text(encoding="utf-8") + "\n# TEST_URL = 'https://api.openai.com/v1/chat/completions'\n"
    ctrl_urls = URL_RE.findall(tampered_txt)

    # 4. W&B offline 確認
    wandb_scripts = [TOOLS_DIR / "run_v2p_all.py", TOOLS_DIR / "run_v2t_one.sh", TOOLS_DIR / "run_v2t_one_andrew.sh"]
    wandb_offline = {p.name: ("WANDB_MODE" in p.read_text() and "offline" in p.read_text()) for p in wandb_scripts}

    return {
        "protected_checked": checked,
        "protected_missing": missing,
        "protected_changed": changed,
        "protected_samples": changed_samples,
        "venv_sha256_before": base["original_venv_sha256"],
        "venv_sha256_after": venv_sha,
        "venv_unchanged": venv_unchanged,
        "external_urls_in_gen_embed": found_urls,
        "control_tampered_urls_detected": ctrl_urls,
        "wandb_offline_scripts": wandb_offline,
        "pass": (checked == base["protected_n"] and missing == 0 and changed == 0
                 and venv_unchanged and not found_urls and len(ctrl_urls) == 1
                 and all(wandb_offline.values())),
    }


def main():
    res = {"h": check_h(), "j": check_j(), "k": check_k()}
    res["all_pass"] = all(v["pass"] for v in res.values())
    out_path = STORE / "task_g/verify_hjk.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if not res["all_pass"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
