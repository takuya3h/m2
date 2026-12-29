"""段階 3: P4 の検出塔で、T→P の信号（D0 と D0-RT）を train と val の全フレームから作る。.venv-relation-detr、GPU。

scripts/stage2pilot/extract_det_signals.py（今の信号を作った道具。変えない）と同じ作り方: 画像は torchvision の read_image を cuda へ、fp32・eval・batch 1、
decoder の最終層の class_head の hook、D0 は後処理後（上位 300）のクラスごとの最大 score、D0-RT はクラスごとに prob が最大の query の［prob × embedding］。
足したのは、把持の地図（学習と採点のときと同じ PredView で、画像の大きさへ双線形で戻した uint8）と、interface の重みを入れること。
対照 --plain: 地図も interface も入れない。今の信号（D0・D0-RT）と比べる。

    s3_signals.py --run P4_s42 --part val [--shard 0/2]     → 保存先 phase/raw/<run>_<part>_<i>of<n>.npz、val は予測の AP も照合する
"""
import argparse
import os
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
M = Path(os.environ.get("GMD_M", "/home/ubuntu/slocal2/m2"))
S = Path(os.environ.get("GMD_S", "/home/ubuntu/slocal2/stage2pilot_store/T-2026-12-28-grasp-map-into-detector"))
import gmd_reads  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--run", default="plain")
ap.add_argument("--cfg", default=str(M / "configs/stage2pilot/pd_graspmap_pred5.py"))
ap.add_argument("--part", required=True, choices=["train", "val"])
ap.add_argument("--shard", default="0/1")
ap.add_argument("--plain", action="store_true")
ap.add_argument("--limit", type=int, default=0)
a = ap.parse_args()
i0, n0 = map(int, a.shard.split("/"))
gmd_reads.install(f"s3_signals_{a.run}_{a.part}_{i0}")
sys.path.insert(0, str(M / "scripts"))
import stage2pilot.extract_det_signals as X  # noqa: E402  (third_party/Relation-DETR を sys.path に足す)

os.chdir(X.REPO)
import json  # noqa: E402

import models.bricks.ms_deform_attn as msda  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from grasppilot.pd_grasp import PredView  # noqa: E402
from torchvision.io import ImageReadMode, read_image  # noqa: E402

DET = M / "experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth"


@torch.no_grad()
def main():
    assert msda._C is not None
    ims = json.loads((M / f"data/annotations/egosurgery_tool_folds/A/instances_{a.part}.json").read_text())["images"]
    ims = ims[len(ims) * i0 // n0:len(ims) * (i0 + 1) // n0][:a.limit or None]
    X.C.assert_no_test([Path(x["file_name"]).stem for x in ims], "s3_signals")
    model = X.Config(X.MODEL_CFG if a.plain else a.cfg).model.eval()
    ck = X.load_checkpoint(str(DET))
    X.load_state_dict(model, ck["model"] if isinstance(ck, dict) and "model" in ck else ck)
    if not a.plain:
        st = torch.load(S / f"ckpt/{a.run}/best_t1b.pth", map_location="cpu")
        miss, unexp = model.load_state_dict(st["model"], strict=False)
        assert not unexp and all("phase" in k for k in st["model"]) and not [k for k in miss if "phase" in k]
        view = PredView(S / f"maps/view_P4_{a.part}.json")
    model.to("cuda")
    cap = X.Capture()
    model.transformer.decoder.class_head[-1].register_forward_hook(cap)
    ids, d0, rt, preds, t0 = [], [], [], [], time.monotonic()
    for k, im in enumerate(ims):
        s = Path(im["file_name"]).stem
        img = read_image(str(M / "data/raw/ego" / im["file_name"]), ImageReadMode.RGB).to("cuda")
        assert tuple(img.shape[1:]) == (im["height"], im["width"])
        if not a.plain:
            model.set_grasp_maps([torch.from_numpy(view.get(s, img.shape[1:]))])
        p = model([img])[0]
        sc, lb, bx = p["scores"].float().cpu().numpy(), p["labels"].cpu().numpy().astype(int), p["boxes"].float().cpu().numpy()
        prob = torch.sigmoid(cap.logits)
        v = np.zeros(15, np.float32)
        np.maximum.at(v, lb, sc)
        q = prob.argmax(0)
        ids.append(s)
        d0.append(v)
        rt.append((prob[q, torch.arange(15)][:, None] * cap.tokens[q]).reshape(-1).cpu().numpy())
        if a.part == "val":
            preds += [{"image_id": im["id"], "category_id": int(c), "bbox": [float(b[0]), float(b[1]), float(b[2] - b[0]), float(b[3] - b[1])], "score": float(x)} for b, x, c in zip(bx, sc, lb)]
        if (k + 1) % 500 == 0:
            print(f"[s3] {a.run} {a.part} {k + 1}/{len(ims)} {time.monotonic() - t0:.0f}s", flush=True)
    out = S / "phase/raw"
    out.mkdir(parents=True, exist_ok=True)
    np.savez(out / f"{a.run}_{a.part}_{i0}of{n0}.npz", frame_ids=np.asarray(ids), d0=np.asarray(d0, np.float32), rt=np.asarray(rt, np.float32))
    if preds:
        (out / f"{a.run}_{a.part}_{i0}of{n0}_preds.json").write_text(json.dumps(preds))
    print(f"[s3] DONE {a.run} {a.part} {len(ids)} {time.monotonic() - t0:.0f}s", flush=True)


main()
