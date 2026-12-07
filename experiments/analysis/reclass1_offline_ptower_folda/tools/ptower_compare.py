"""確定の工程塔の時間ヘッドの手順のまま、因果（既定）と offline を比べる（非公式 T-2026-12-07-reclass1-offline-ptower-folda の追加の測定。
利用者の依頼 2026-12-07「これまでの工程塔と近い設定で、かつオフラインで、比較の可能な数字」。選定と計画（完了判定 i）には使わない）。本体の .venv。

確定の工程塔の時間ヘッド（common.PT_HEAD_RUN）の config.yaml を読み、scripts/stage1_ptower.py の train をそのまま呼ぶ。違いは次の 3 点だけ:
  - --arch TO のとき、TeCNO の各層の causal を False にする（pad を両側に。学習対象の数は同じ）
  - 実験フォルダを版管理の外（O/ptower_compare/runs）に置く
  - eval_recipe の inference_protocol を arch に合わせる（TO は offline）
学習の手順（AdamW 5e-4・warmup 2 epoch の後 cosine・候補 C の平滑化 0.3・patience 10 の早期打ち切り・val の Jaccard で最良 epoch）、
評価（stage1_ptower.evaluate）、特徴（確定の工程塔の保存済みの特徴）、Fold A は確定の工程塔と同じ。repo の他のファイルは変えない。
seed は回す前に 42・123・456・789・1024 と決めた。

    run        .venv/bin/python …/ptower_compare.py run --arch TC --seed 42
    summarize  .venv/bin/python …/ptower_compare.py summarize --out …/ptower_compare.json
"""
from __future__ import annotations

import argparse
import json
import sys

import numpy as np
import rc_common as R
from rc_common import C

sys.path.insert(0, str(R.ROOT / "scripts"))

OUT = R.O / "ptower_compare/runs"
SEEDS = (42, 123, 456, 789, 1024)
KEYS = ("phase_jaccard", "phase_accuracy", "phase_macro_f1", "phase_edit_score", "phase_seg_f1_10", "phase_seg_f1_25",
        "phase_seg_f1_50")


def cmd_run(a):
    import stage1_ptower as S
    from omegaconf import OmegaConf

    from egosurgery.utils import tracking
    from egosurgery.utils.experiment_manager import ExperimentManager
    cfg = OmegaConf.load(C.PT_HEAD_RUN / "config.yaml")
    cfg.seed = a.seed
    cfg.cache = str(C.PT_CACHE)
    cfg.task_id = R.TASK_ID
    cfg.step = "ptower_cmp"
    cfg.desc_suffix = f"_coco_lr0.0001_{a.arch}"
    cfg.arch = a.arch
    cfg.reference_run = str(C.PT_HEAD_RUN)
    cfg.unofficial = f"非公式（{R.TASK_ID} の追加の測定。選定に使わない）"

    def evidence(cfg2, description):
        cfg2 = S.enrich(cfg2, {"source_sha256": S.sha256(S.__file__), "wrapper_sha256": S.sha256(__file__)})
        manager = ExperimentManager(OUT, "phase1", cfg2.step, description, cfg2.seed)
        manager.setup(OmegaConf.to_container(cfg2, resolve=True))
        run = tracking.init(manager.exp_id, config=OmegaConf.to_container(cfg2, resolve=True),
                            group=cfg2.task_id, job_type="train", exp_dir=manager.exp_dir)
        if run is None:
            raise RuntimeError("W&B tracking could not start; no experiment executed")
        orig = manager.log_eval_recipe

        def log_eval_recipe(rec):
            rec["test_cfg"]["inference_protocol"] = "online_causal" if a.arch == "TC" else "offline"
            return orig(rec)
        manager.log_eval_recipe = log_eval_recipe
        return manager

    build = S.build_model

    def build_model(cfg2, classes):
        m = build(cfg2, classes)
        if a.arch == "TO":
            n = 0
            for mod in m.modules():
                if hasattr(mod, "causal"):
                    mod.causal = False
                    n += 1
            assert n == 2 * cfg2.layers, n
        return m

    S.evidence = evidence
    S.build_model = build_model
    S.deterministic(a.seed)
    S.train(cfg)


def cmd_summarize(a):
    rows = {}
    for d in sorted(OUT.glob("phase1/ptower_cmp_*/")):
        m = json.loads((d / "metrics.json").read_text())
        arch = "TC" if "_TC_" in d.name else "TO"
        seed = int(d.name.rsplit("seed", 1)[1])
        rows[f"{arch}_{seed}"] = {"exp_id": d.name, **{k: m[k] for k in KEYS}, "best_epoch": m["epoch"],
                                  "epochs_completed": m["epochs_completed"],
                                  "inference_protocol": m.get("eval_recipe", {}).get("test_cfg", {}).get("inference_protocol")}
    rec = json.loads((C.PT_HEAD_RUN / "metrics.json").read_text())
    tc42 = rows["TC_42"]
    reproduce = {k: tc42[k] == rec[k] for k in KEYS} | {"best_epoch": tc42["best_epoch"] == rec["epoch"],
                                                        "epochs_completed": tc42["epochs_completed"] == rec["epochs_completed"]}
    summ, diff = {}, {}
    for arch in ("TC", "TO"):
        summ[arch] = {k: {"mean": float(np.mean([rows[f"{arch}_{s}"][k] for s in SEEDS])),
                          "sd": float(np.std([rows[f"{arch}_{s}"][k] for s in SEEDS], ddof=1))} for k in KEYS}
    for k in KEYS:
        d = [rows[f"TO_{s}"][k] - rows[f"TC_{s}"][k] for s in SEEDS]
        diff[k] = {"mean": float(np.mean(d)), "sd": float(np.std(d, ddof=1)), "min": float(min(d)), "max": float(max(d)),
                   "to_higher": int(sum(x > 0 for x in d)), "per_seed": d}
    out = {"task_id": R.TASK_ID, "note": "利用者の依頼による追加の測定。選定と計画（完了判定 i）には使わない",
           "reference_run": str(C.PT_HEAD_RUN), "reference_record": {k: rec[k] for k in KEYS},
           "tc42_reproduces_reference": reproduce, "seeds": list(SEEDS), "rows": rows, "summary": summ, "to_minus_tc": diff}
    R.write_json(a.out, out)
    print(json.dumps({"reproduce": all(reproduce.values()), "TC": summ["TC"]["phase_jaccard"], "TO": summ["TO"]["phase_jaccard"],
                      "diff": diff["phase_jaccard"]["mean"]}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "summarize"])
    ap.add_argument("--arch", choices=["TC", "TO"])
    ap.add_argument("--seed", type=int)
    ap.add_argument("--out")
    a = ap.parse_args()
    {"run": cmd_run, "summarize": cmd_summarize}[a.cmd](a)


if __name__ == "__main__":
    main()
