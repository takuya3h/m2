"""追加 C の学習を、12-09 の契約の道具（to_train.py・arm_train.py）で行う入口。本体の .venv。道具は変えず、読み込んで差し替える。

差し替えるもの: 置き場（D.O → 本契約の保存先 phase/）、task_id、受け取り手の checkpoint（andrew で学習し直した 3 本。oracle/c_towers.json）、
条件の一覧と信号のファイル（保存先 phase/signals/<条件>_{train,val}.npz）。学習の手順・評価・選び方・乱数は、元の main をそのまま通す。
信号の npz: vec は x (F, S)。tok は x (F, K, D) と count (F,)（先頭から count 個だけを使う）。どちらも出所の印は、tok の末尾に 0 を足す（元と同じ）。

    c_run.py tower --mult 3 --seed 42
    c_run.py arm --type D1-L1 --arm C5-HELD --mult 1 --seed 42
"""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "experiments/analysis/dia_t2p_offline_test/tools"))
import dt_common as D  # noqa: E402
import numpy as np  # noqa: E402

TASK = "T-2026-12-25-gt-holder-det-rescore"
STORE = Path("/home/ubuntu/slocal2/stage2pilot_store/gt_holder_det_rescore")
ORACLE = ROOT / "experiments/analysis/gt_holder_det_rescore/oracle"
SIG = STORE / "phase/signals"
D.O = STORE / "phase"
D.TASK_ID = TASK


def patch_arm(A):
    import torch

    class Sig:
        def __init__(self, type_name, arm, part):
            self.type, self.arm, self.part, self.empty = type_name, arm, part, False
            self.path = SIG / f"{arm}_{part}.npz"
            with np.load(self.path) as d:
                frames = [str(f) for f in d["frame_ids"]]
                x = d["x"].astype(np.float32)
                count = d["count"] if "count" in d.files else None
            A.C.assert_no_test(frames, f"arm {type_name} {arm} {part}")
            self.ix = {f: i for i, f in enumerate(frames)}
            self.kind = A.T.TYPES[type_name][1]
            assert (x.ndim == 3) == (self.kind == "tok"), (type_name, x.shape)
            self.x = x
            self.dim = x.shape[-1] + (self.kind == "tok")
            if self.kind == "tok":
                count = np.full(len(x), x.shape[1]) if count is None else count
                self.mask = np.arange(x.shape[1])[None] < count[:, None]

        def for_frames(self, frames, device="cuda"):
            rows = [self.ix[f] for f in frames]
            if self.kind == "vec":
                return torch.from_numpy(self.x[rows]).to(device), None
            t = self.x[rows]
            t = np.concatenate([t, np.zeros(t.shape[:2] + (1,), np.float32)], -1)
            return torch.from_numpy(t).to(device), torch.from_numpy(self.mask[rows]).to(device)

        def record(self):
            return {"type": self.type, "arm": self.arm, "part": self.part, "path": str(self.path), "sha256": D.sha256(self.path), "dim": self.dim,
                    "empty": False, "tokens_per_frame_max": None if self.kind == "vec" else int(self.mask.sum(1).max())}

    A.Sig = Sig
    A.ARMS = tuple(sorted({p.name.rsplit("_", 1)[0] for p in SIG.glob("*_train.npz")}))
    A.tower_ckpt = lambda seed: D.read_json(ORACLE / "c_towers.json")["seeds"][str(seed)]["ckpt"]


if __name__ == "__main__":
    kind = sys.argv.pop(1)
    os.chdir(ROOT)
    if kind == "tower":
        import to_train
        to_train.main()
    else:
        import arm_train as A
        patch_arm(A)
        A.main()
