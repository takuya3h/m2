"""W&B（手元だけの記録、offline）に、W&B の部品を持たない仮想環境で学習した run の epoch ごとの値を流す。本体の .venv。
使い方: WANDB_MODE=offline WANDB_API_KEY=offline WANDB_DIR=$P/wandb PYTHONPATH=src hmm_wandb.py <run の場所> ..."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

from egosurgery.utils import tracking  # noqa: E402


def flat(r):
    return {k: v for k, v in r.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and k != "epoch"}


def main():
    done = {}
    for run in map(Path, sys.argv[1:]):
        f = next((p for p in (run / "logs/history.json", run / "history.json") if p.exists()), None)
        cfg = C.load(run / "config.json")
        tracking.init(run.name, config=cfg, group="hand_mask_methods", exp_dir=run)
        hist = C.load(f) if f else []
        if (run / "cls.json").exists():
            d = C.load(run / "cls.json")
            hist += [{"epoch": h["epoch"], **{f"{p}/{k}": v for k, v in flat(h).items()}} for p in ("P1", "P2") for h in d[p]["history"]]
        for r in hist:
            tracking.log({**flat(r), "epoch": r["epoch"]})
        tracking.finish()
        done[run.name] = len(hist)
    print(done)


if __name__ == "__main__":
    main()
