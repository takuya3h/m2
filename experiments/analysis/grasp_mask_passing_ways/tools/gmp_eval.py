"""val の採点。scripts/grasppilot/pd_grasp_eval.py を、変えずに動かす（.venv-relation-detr、GPU）。引数は pd_grasp_eval.py と同じ。

差し替えるのは、mask の読み方の足し（gmp_view）、使われない HTS の索引（前の契約の s0a.py と同じ）、学習する集合の検査（名前が phase で始まるものの全部か）だけ。
"""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import gmd_reads  # noqa: E402

OUT = Path(sys.argv[sys.argv.index("--out") + 1]).resolve()
gmd_reads.install("eval_" + OUT.stem)
M = os.environ["EGO_BODY"]
sys.path.insert(0, M + "/scripts")
import grasppilot.pd_grasp_eval as E  # noqa: E402
import gmp_view  # noqa: E402

gmp_view.install()
E.G.HTSIndex = type("NoIndex", (), {"__init__": lambda self, parts=(): None})


def trainable_check(model):
    E.t1b.set_trainable(model, "film")
    tr = {n for n, p in model.named_parameters() if p.requires_grad}
    ph = {n for n, _ in model.named_parameters() if n.startswith("phase")}
    return {"trainable_names": sorted(tr), "equal": tr == ph, "equal_with_one_outside_param_mixed": (tr | {"backbone.conv1.weight"}) == ph, "n_trainable": int(sum(p.numel() for p in model.parameters() if p.requires_grad))}


E.trainable_check = trainable_check
sys.argv[sys.argv.index("--out") + 1] = str(OUT)
E.main()
r = json.loads(OUT.read_text())
r["task_id"], r["tool_task_id"] = "T-2026-12-29-grasp-mask-passing-ways", r["task_id"]
OUT.write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n")
