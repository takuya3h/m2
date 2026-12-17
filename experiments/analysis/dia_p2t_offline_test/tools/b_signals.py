"""対照用の作り物の八次元の信号（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、Task B-4）。

対の契約の信号が届く前に道具と対照を確かめるためだけに使う。学習の結果には使わない。
Fold A の train・val・test の術具注釈のあるフレームに、seed つきの乱数から作った八次元の確率（softmax）を置く。
置き場は $DIA_STORE/b_signals/seed<seed>/ で、run_arm.sh が読む名前（pred_*、cf_train、shuffle_*）に揃える。
shuffle_* は pred_* の行を split の中で一つの固定の並べ替えで入れ替えたもの（値の集まりは同じ）。

    .venv/bin/python experiments/analysis/dia_p2t_offline_test/tools/b_signals.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

DIM = 8


def frames(split: str) -> list[str]:
    ann = C.read_json(C.ANN_DIR / f"instances_{split}.json")
    return sorted(Path(im["file_name"]).stem for im in ann["images"])


def softmax(z):
    z = z - z.max(1, keepdims=True)
    e = np.exp(z)
    return (e / e.sum(1, keepdims=True)).astype(np.float32)


def main():
    rec = {}
    for seed in C.SEEDS:
        out = C.STORE / "b_signals" / f"seed{seed}"
        out.mkdir(parents=True, exist_ok=True)
        rng = np.random.default_rng(seed)
        r = {}
        for split in C.SPLITS:
            ids = frames(split)
            x = softmax(rng.normal(size=(len(ids), DIM)) * 3)
            np.savez(out / f"pred_{split}.npz", frame_ids=np.asarray(ids), x=x)
            perm = np.random.default_rng(1000 + seed).permutation(len(ids))
            np.savez(out / f"shuffle_{split}.npz", frame_ids=np.asarray(ids), x=x[perm])
            r[split] = {"n": len(ids), "pred_sha256": C.sha256(out / f"pred_{split}.npz"),
                        "shuffle_sha256": C.sha256(out / f"shuffle_{split}.npz")}
        ids = frames("train")
        np.savez(out / "cf_train.npz", frame_ids=np.asarray(ids), x=softmax(rng.normal(size=(len(ids), DIM)) * 3))
        r["cf_train_sha256"] = C.sha256(out / "cf_train.npz")
        rec[seed] = r
    C.write_json(C.DEST / "b_signals.json", {"note": "作り物（対照だけに使う）", "dim": DIM, "seeds": rec})
    print({s: {k: (v["n"] if isinstance(v, dict) else v[:12]) for k, v in r.items()} for s, r in rec.items()})


if __name__ == "__main__":
    main()
