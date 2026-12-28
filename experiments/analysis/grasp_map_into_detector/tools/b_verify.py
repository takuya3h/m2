"""把持塔の推論の照合: val の予測を、保存済みの最良 epoch（6）の予測（T-2026-12-20 の preds_ep06.json、1,338 枚）と全数で比べる → records/infer_check.json。本体の .venv、CPU"""
import collections
import glob
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402

old = C.load(C.GTM / "ckpt/ght15_gtmlr_G0_seed43_prelowlr/preds_ep06.json")["results"]["main"]
by = collections.defaultdict(list)
for r in old:
    by[r["image_id"]].append(r)
cand = {}
for f in [str(C.GRASP_ANN / "G3f_val.json"), *glob.glob(str(C.GTM / "ann/*val*.json"))]:
    im = {i["id"]: i.get("stem") or Path(i["file_name"]).stem for i in C.load(f)["images"]}
    if set(by) <= set(im):
        cand[f] = im
z, r = np.load(C.S / "grasp/val_0of1.npz"), np.load(C.S / "grasp/val_0of1_rle.npz")
ids = {str(f): i for i, f in enumerate(z["frame_ids"])}
blob, off = r["rle_blob"].tobytes(), r["rle_offsets"]
start = np.r_[0, np.cumsum([(z["labels"][i] >= 0).sum() for i in range(len(ids))])]
for f, im in cand.items():
    n = same = rle = 0
    mx = 0.0
    for q, rs in by.items():
        i = ids[im[q]]
        m = int((z["labels"][i] >= 0).sum())
        rs = sorted(rs, key=lambda x: -x["score"])
        k = min(m, len(rs))
        s = np.array([x["score"] for x in rs[:k]])
        mx = max(mx, float(np.abs(s - z["scores"][i, :k]).max()))
        n += k
        same += int(sum(x["category_id"] == z["labels"][i, j] + 1 for j, x in enumerate(rs[:k])))
        rle += sum(x["segmentation"]["counts"].encode() == blob[off[start[i] + j]:off[start[i] + j + 1]] for j, x in enumerate(rs[:k]))
    rec = {"annotation": Path(f).name, "frames": len(by), "predictions_compared": n, "per_frame_ours_vs_saved": [int((z["labels"] >= 0).sum(1).max()), max(map(len, by.values()))], "max_abs_score_diff": mx, "same_class": same, "same_mask_rle": rle}
    print(rec)
    if mx < 1e-3:
        C.write_json(C.O / "records/infer_check.json", rec)
