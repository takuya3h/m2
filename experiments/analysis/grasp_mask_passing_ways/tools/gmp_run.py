"""学習 1 本。前の契約の t_run.py（scripts/train_t1b.py を変えずに動かす。自動の commit と push を止める）を読み込み、mask の読み方の足し（gmp_view）だけを当てる。"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
import t_run as T  # noqa: E402

assert Path(T.__file__).parts[-3] == "grasp_map_into_detector"
import gmp_view  # noqa: E402

gmp_view.install()
if __name__ == "__main__":
    T.t1b.main()
    import torch
    print(f"[gmp_run] gpu_max_memory_allocated_MiB={torch.cuda.max_memory_allocated() / 2**20:.0f} reserved_MiB={torch.cuda.max_memory_reserved() / 2**20:.0f}", flush=True)
