"""scripts/train_t1b.py を、変えずにそのまま動かす（.venv-relation-detr）。差し替えるのは次の 2 つだけで、学習の計算には関わらない。

- 終わりの自動の commit と push（_autosync_evidence）を何もしない関数にする（契約の外部送信の決まり）
- 予測の地図の経路では使われない HTS の注釈の索引（grasp_signals.HTSIndex）を、空の代わりのものにする（記憶の節約）。使われれば AttributeError で止まる
"""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gmd_reads  # noqa: E402

gmd_reads.install("t_run_" + os.environ["GMD_RUN"])
sys.path.insert(0, os.environ.get("GMD_M", "/home/ubuntu/slocal2/m2") + "/scripts")
import train_t1b as t1b  # noqa: E402
from grasppilot import grasp_signals  # noqa: E402


class NoIndex:
    def __init__(self, parts=()):
        self.parts = parts


t1b._autosync_evidence = lambda *a, **k: print("[t_run] 自動の commit と push は行わない", flush=True)
grasp_signals.HTSIndex = NoIndex
if __name__ == "__main__":
    t1b.main()
    import torch
    print(f"[t_run] gpu_max_memory_allocated_MiB={torch.cuda.max_memory_allocated() / 2**20:.0f} reserved_MiB={torch.cuda.max_memory_reserved() / 2**20:.0f}", flush=True)
