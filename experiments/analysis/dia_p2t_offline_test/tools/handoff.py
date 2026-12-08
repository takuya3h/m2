"""受け渡しの印（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、SPEC 3 節）。

    handoff.py tools          本契約から対の契約へ渡す道具の印を handoff/tools.json に書く。道具は HEAD に commit 済みで、
                              作業ツリーの中身が HEAD と同じであること（違えば書かない）。印の commit は HEAD
    handoff.py verify <印>    受け取った印の各実体の sha256 を、手元に写したファイルと突き合わせる（signals_check を使う）

印の一覧の各行: 名前、ホスト、在りか、バイト数、sha256、作った commit。
"""
from __future__ import annotations

import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

TOOL_FILES = ["common.py", "run_arm.sh", "select_epoch.py", "score.py", "metrics.py", "w_record.py", "order_check.py",
              "signals_check.py", "plan.py", "aggregate.py", "configs/pd_clsbias_lin_d8.py", "configs/pd_film_d8.py"]
EXTRA = ["scripts/train_t1b.py", "scripts/stage2pilot/pd_model.py", "scripts/stage2pilot/det_metrics.py",
         "scripts/stage2pilot/pd_eval.py",
         "experiments/analysis/dtower_class_error_breakdown/tools/c_decomp.py",
         "experiments/analysis/dtower_class_error_breakdown/tools/common.py"]

USAGE = """\
対の契約（bengio、P1・W1）の使い方（この印の commit を git worktree などで取り出して使う。道具は変えない）:
1. 信号を $DIA_SIG_DIR/seed<seed>/ に次の名前で置く（npz の frame_ids と x。八次元）:
   pred_train.npz pred_val.npz pred_test.npz cf_train.npz shuffle_train.npz shuffle_val.npz shuffle_test.npz
2. 学習: DIA_BODY=<repo> DIA_STORE=<置き場> DIA_SIG_DIR=<信号> DIA_TASK_ID=<task_id> CUDA_VISIBLE_DEVICES=<n> \\
   bash <tools>/run_arm.sh P1 <empty|pred_noCF|shuffle> <42|123|456>
   （学習設定は scripts/stage2pilot/run_pd_fix.sh の P1-W1 と同じ: 4 epoch 固定、学習率一定、bf16、--trainable film）
3. 選定: plan.json（runs の各行に run、type、arm、seed）を自分の出力先に置き、
   DIA_DEST=<出力先> DIA_STORE=<置き場> .venv/bin/python <tools>/select_epoch.py --plan <plan.json>
   → <出力先>/selection.json を commit して push
4. val の値: DIA_DEST=... .venv/bin/python <tools>/score.py --split val --plain（塔単独の val の予測は
   pd_eval.py --cfg plain --save-preds <置き場>/plain/plain_val_preds.json.gz で作る）と --split val --run <run>
5. test: DIA_DEST=... DIA_STORE=... DIA_SIG_DIR=... .venv-relation-detr/bin/python <tools>/score.py --split test --w-from empty \\
   --plain、続けて --run <空の腕>。w: .venv/bin/python <tools>/w_record.py --arm empty --type P1 → w.json を commit して push。
   その後 --run <入れ替え>、--run <予測>（score.py が選定の記録と w の記録の commit と push を確かめ、無ければ採点しない）
6. 順序の検査: order_check.py。計画との差: plan.py diff（plan.py write は P2L の計画を作るので P1 では使わず、plan.json を自分で書く）
注意: common.py の既定の経路は andrew の位置（/home/ubuntu/slocal2/...）。DIA_BODY、DIA_STORE、DIA_DEST、DIA_DET_CKPT で差し替える。
検出塔の重みの sha256 は score.py が 30d199b1...（DET_SHA256）と照合する。
"""


def tools_marker() -> dict:
    head = C.git("rev-parse", "HEAD")
    rows = []
    for rel in [str((C.TOOLS / f).relative_to(C.ROOT)) for f in TOOL_FILES] + EXTRA:
        p = C.ROOT / rel
        blob_head = C.git("rev-parse", f"HEAD:{rel}")
        same = C.git("hash-object", rel) == blob_head
        if not same:
            raise SystemExit(f"[handoff] 作業ツリーの {rel} が HEAD と違う。commit してから印を書く")
        rows.append({"name": Path(rel).name, "host": socket.gethostname(), "path": rel, "bytes": p.stat().st_size,
                     "sha256": C.sha256(p), "commit": head, "git_blob": blob_head})
    return {"task_id": C.TASK_ID, "kind": "tools", "commit": head, "branch": C.git("branch", "--show-current"),
            "files": rows, "usage": USAGE,
            "controls": {k: C.read_json(C.DEST / f).get("pass") for k, f in (
                ("b_default_path", "b_default_path.json"), ("c_iface", "b_iface_c.json"), ("d_iface", "b_iface_d.json"),
                ("e_select", "b_select_controls.json"), ("f_metrics", "b_metrics_controls.json"),
                ("g_h_signals", "b_signal_controls.json"), ("i_j_order", "b_order_controls.json"),
                ("k_plan", "b_plan_controls.json"))}}


def main():
    cmd = sys.argv[1]
    if cmd == "tools":
        m = tools_marker()
        if not all(m["controls"].values()):
            raise SystemExit(f"[handoff] 対照が通っていない: {m['controls']}")
        C.write_json(C.DEST / "handoff/tools.json", m)
        print("commit", m["commit"], "files", len(m["files"]), m["controls"])
    else:
        raise SystemExit(f"不明: {cmd}")


if __name__ == "__main__":
    main()
