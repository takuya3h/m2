"""共通部品（非公式 T-2026-12-08-offline-redo-aux-arms-bengio）。本体の .venv で使う。

過去の工程側の予備測定（四つの群）の元の run を、command.sh の --task-id と --exp-prefix の完全一致で集め、
受け取り手だけを offline の時間ヘッド（TO42）に替えた本契約の run の引数を作る。
"""
from __future__ import annotations

import glob
import hashlib
import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

TASK_ID = "T-2026-12-08-offline-redo-aux-arms-bengio"
S = Path("/home/ubuntu/slocal2/stage2pilot_store")
O = S / "offline_redo_aux_arms"  # noqa: E741  （本契約の版管理の外の置き場）
OUT = ROOT / "experiments/analysis/offline_redo_aux_arms"
PHASE1 = ROOT / "experiments/phase1"
DP_TRAIN = ROOT / "scripts/stage2pilot/dp_train.py"

TO42_ID = "ptower_cmp_002_P15_C_L8_w0.3_h30_foldA_coco_lr0.0001_TO_seed42"
TO42_ANDREW = S / "reclass1_offline_ptower_folda/ptower_compare/runs/phase1" / TO42_ID   # andrew の元の置き場
TO42_RUN = O / "inputs/to42" / TO42_ID                                                    # bengio の写し
TO42_CKPT = TO42_RUN / "checkpoints/best.pth"
PTOWER_COMPARE = ROOT / "experiments/analysis/reclass1_offline_ptower_folda/ptower_compare.json"

# 群の定義（SPEC §1.1 の表）。元の学習時間の和（分）は起票者の値
GROUPS = {
    "1": {"name": "把持の要約（GA）", "task": "T-2026-11-06-grasp-pilot-arms", "prefixes": ["grasparms_dp"],
          "n": 6, "orig_minutes": 8.7, "host": "bengio"},
    "2": {"name": "VLM の記述", "task": "T-2026-11-26-vlm-caption-signal-pilot",
          "prefixes": [f"vlm_caption_signal_pilot_dp_{w}" for w in ("W1", "W2", "W3")], "n": 63, "orig_minutes": 45.8,
          "host": "ilya"},
    "3": {"name": "把持・手・術具のグラフ", "task": "T-2026-11-21-grasp-hand-graph-t2p-match",
          "prefixes": ["grasp_hand_graph_t2p_gr"], "n": 147, "orig_minutes": 135.0, "host": "andrew"},
    "4": {"name": "T→P の参照の型", "task": "T-2026-11-21-grasp-hand-graph-t2p-match",
          "prefixes": [f"grasp_hand_graph_t2p_tp_{w}" for w in ("W1", "W2", "W3")], "n": 36, "orig_minutes": 30.2,
          "host": "andrew"},
}
# bengio に無かった材料の置き場（andrew の元 → bengio の写し）。写しの記録は audit.md
REMAP = {
    str(S / "vlm_caption_signal_pilot/signals"): str(O / "inputs/vlm_caption_signal_pilot/signals"),
    str(S / "grasp_hand_graph_t2p"): str(O / "inputs/grasp_hand_graph_t2p"),
}
CKPT_DIR = O / "dp_ckpt"
# 材料を写せなかった腕（SPEC §2「写せない群は省く」。andrew に tok_* が無い）
OMIT = {("2", "D3-L2"): "群 2 の D3-L2 は tok_*.npz を読む。andrew の置き場（vlm_caption_signal_pilot/signals）に無く、"
                        "SPEC §2 が写し元に認めるのは andrew だけのため用意できない"}
TEST_VIDEOS = {"04", "05", "07"}


def sha256(path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def write_json(path, value) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def argv_of(command_sh) -> list[str]:
    """command.sh の dp_train.py の行を、スクリプトより後ろの引数の並びにする。"""
    line = [ln for ln in Path(command_sh).read_text().splitlines() if "dp_train.py" in ln]
    if len(line) != 1:
        raise ValueError(f"dp_train.py の行が一つでない: {command_sh}")
    t = shlex.split(line[0])
    i = next(k for k, x in enumerate(t) if x.endswith("dp_train.py"))
    return t[i + 1:]


def opt(argv, key):
    return argv[argv.index(key) + 1] if key in argv else None


def collect(task_id=None, phase1=PHASE1) -> dict[str, list[dict]]:
    """群ごとの元の run（名前順）。task_id を渡すとその識別子で集める（存在しない識別子で 0 件の確認用）。"""
    out = {}
    for g, d in GROUPS.items():
        runs = []
        for f in sorted(glob.glob(str(Path(phase1) / "*/command.sh"))):
            try:
                argv = argv_of(f)
            except (ValueError, StopIteration):
                continue
            if opt(argv, "--task-id") == (task_id or d["task"]) and opt(argv, "--exp-prefix") in d["prefixes"]:
                runs.append({"exp_id": Path(f).parent.name, "dir": str(Path(f).parent), "argv": argv})
        out[g] = runs
    return out


def arm_key(argv) -> dict:
    return {"type": opt(argv, "--type"), "arm": opt(argv, "--arm"), "scope": opt(argv, "--scope") or "W1",
            "N": opt(argv, "--gr-N"), "L": opt(argv, "--gr-L"), "inst_variant": opt(argv, "--inst-variant"),
            "seed": int(opt(argv, "--seed")), "fixed_epochs": int(opt(argv, "--fixed-epochs"))}


def omitted(g, argv):
    return OMIT.get((g, opt(argv, "--type")))


def new_argv(argv, prefix_tag="", head="offline") -> list[str]:
    """元の引数に、識別子（--task-id・--exp-prefix・--ckpt-dir）と受け取り手の引数だけを足す（SPEC §3.1）。

    材料の置き場は bengio の写しへ読み替える（REMAP。SPEC §2 の写す先）。head="default" は既定の受け取り手の確かめ（§4）。
    """
    out, i = [], 0
    while i < len(argv):
        k = argv[i]
        if k in ("--task-id", "--exp-prefix", "--ckpt-dir"):
            i += 2
            continue
        if k in ("--vlm-dir", "--gr-dir"):
            v = argv[i + 1]
            out += [k, REMAP.get(v, v)]
            i += 2
            continue
        out.append(k)
        i += 1
    prefix = "offredo_" + prefix_tag + opt(argv, "--exp-prefix")
    out += ["--task-id", TASK_ID, "--exp-prefix", prefix, "--ckpt-dir", str(CKPT_DIR)]
    if head == "offline":
        out += ["--head-ckpt", str(TO42_CKPT), "--head-offline"]
    return out


def orig_metrics(run_dir, epoch) -> dict:
    """元の run の epoch の値。群 1（--fixed-epochs 4、記録は 4 epoch 目だけ）は metrics.json と val_probs_best。"""
    d = Path(run_dir)
    f = d / f"metrics_ep{epoch}.json"
    if f.exists():
        return json.loads(f.read_text())
    m = json.loads((d / "metrics.json").read_text())
    if m.get("result_epoch") != epoch:
        raise FileNotFoundError(f"{d.name} に epoch {epoch} の記録が無い")
    per_class = json.loads((d / "per_class_ap.json").read_text())
    return {"epoch": epoch, "phase_jaccard": m["phase_jaccard"], "phase_accuracy": m["phase_accuracy"],
            "phase_macro_f1": m.get("phase_macro_f1"), "phase_per_class_jaccard": per_class.get("per_class_ap", per_class),
            "per_video": m.get("per_video")}
