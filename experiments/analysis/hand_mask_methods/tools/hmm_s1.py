"""S-1: SAM 3 を、自分で手を見つけて 4 クラスの mask を出す形に fine-tune する（SPEC §3）。.venv-sam3tr で動かす。コードは保存先の写し（src/sam3）。

    ann                            学習の注釈を組む（H4box_train.json の mask と、人の bounding box）
    train --run-dir D              公式の学習の入り口（sam3/train/train.py）を、公式の設定を元にした設定で動かす
    infer --run-dir D --epoch E    val の 1,515 フレームの予測（COCO 形式、上位 100）
公式の設定（roboflow_v100_full_ft_100_images.yaml）は mask の loss を切っている。同じファイルのコメントに在る mask 用の loss（loss_mask 200、loss_dice 10、semantic seg）を使い、enable_segmentation を入れる。
学習のデータの枚数が公式（100 枚 × 20 epoch、GPU 2 枚）と違うので、学習率の timescale・warmup・cooldown を、更新の数に比例させる。文の prompt は HTS のクラス名。"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

CODE = C.P / "src/sam3"
W1 = C.P / "inputs/sam3_weights/sam3.pt"
WEIGHT = W1 if W1.exists() else C.S / "hand_box_sam3_probe/inputs/sam3_weights/sam3.pt"
ANN = C.ANN / "s1_train.json"


def cmd_ann(a):
    d = C.load(C.ANN / "H4box_train.json")
    for i in d["images"]:
        i["file_name"] = str(C.REPO / i["file_name"])
    d["annotations"] = [{"id": x["id"], "image_id": x["image_id"], "category_id": x["category_id"], "bbox": x["hbox"], "area": x["hbox"][2] * x["hbox"][3], "iscrowd": 0, "segmentation": x["segmentation"]} for x in d["annotations"]]
    C.write_json(ANN, d, indent=None)
    print(len(d["images"]), len(d["annotations"]), C.sha256(ANN))


def config(run, a):
    import yaml
    from omegaconf import OmegaConf
    src = CODE / "sam3/train/configs/roboflow_v100/roboflow_v100_full_ft_100_images.yaml"
    txt = src.read_text()
    # コメントに在る mask 用の loss を、そのまま使う（クラスの場所の綴りだけ、入っている版の場所に直す）
    i = txt.index("  # NOTE: Loss to be used for training in case of segmentation")
    j = txt.index("# ====", i)
    loss = yaml.safe_load("\n".join(ln[4:] for ln in txt[i:j].splitlines()[1:] if ln.startswith("  # ")))["loss"]
    loss["loss_fn_semantic_seg"]["_target_"] = "sam3.train.loss.loss_fns.SemanticSegCriterion"
    c = OmegaConf.load(src)
    n = a.smoke or len(C.load(ANN)["images"])
    k = n * a.epochs / 2000
    c.paths = {"roboflow_vl_100_root": "/", "experiment_log_dir": str(run / "out"), "bpe_path": str(CODE / "sam3/assets/bpe_simple_vocab_16e6.txt.gz")}
    c.roboflow_train.num_images = a.smoke or None
    c.roboflow_train.supercategory = "hands"
    c.roboflow_train.loss = loss
    s = c.scratch
    s.enable_segmentation, s.num_train_workers, s.max_data_epochs = True, a.workers, a.epochs
    s.scheduler_timescale = s.scheduler_warmup = s.scheduler_cooldown = max(20, round(20 * k))
    t = c.trainer
    t.max_epochs, t.mode, t.skip_saving_ckpts, t.seed_value = a.epochs, "train_only", False, C.SEED
    t.checkpoint.save_freq = 1
    t.data.train.dataset.img_folder, t.data.train.dataset.ann_file = "/", str(ANN)
    t.data.val, t.meters = None, None
    t.model.checkpoint_path, t.model.load_from_HF = str(WEIGHT), False
    t.logging.log_freq = 20
    c.launcher.gpus_per_node, c.submitit.use_cluster = 1, False
    del c["all_roboflow_supercategories"]
    del c.submitit["job_array"]
    return c


def cmd_train(a):
    from omegaconf import OmegaConf
    run = Path(a.run_dir).resolve()
    if run.exists():
        raise SystemExit(f"出力先が在る: {run}")
    run.mkdir(parents=True)
    d = C.load(ANN)
    vids = C.videos_checked([i["stem"] for i in d["images"]], "S-1 の学習", "train")
    c = config(run, a)
    f = CODE / f"sam3/train/configs/hmm/{run.name}.yaml"
    f.parent.mkdir(exist_ok=True)
    f.write_text("# @package _global_\n" + OmegaConf.to_yaml(c))
    commit = subprocess.run(["git", "-C", str(C.PROJ), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    C.write_json(run / "config.json", {"task_id": C.TASK, "candidate": "S-1", "epochs": a.epochs, "train_frames": a.smoke or len(d["images"]), "train_videos": vids, "ann_sha256": C.sha256(ANN), "weight_sha256": C.sha256(WEIGHT), "git_commit": commit, "seed": C.SEED, "host": os.uname().nodename, "smoke": a.smoke, "yaml": OmegaConf.to_yaml(c)})
    (run / "command.sh").write_text(" ".join([sys.executable, *sys.argv]) + "\n")
    (run / "git_commit.txt").write_text(commit + "\n")
    t0 = time.time()
    r = subprocess.run([sys.executable, str(CODE / "sam3/train/train.py"), "-c", f"configs/hmm/{run.name}.yaml", "--use-cluster", "0", "--num-gpus", "1"], cwd=CODE, env={**os.environ, "PYTHONPATH": str(CODE)})
    C.write_json(run / "metrics.json", {"task_id": C.TASK, "returncode": r.returncode, "elapsed_seconds": time.time() - t0, "checkpoints": sorted(str(p) for p in (run / "out/checkpoints").glob("*.pt"))})
    print("DONE rc", r.returncode, time.time() - t0, flush=True)
    sys.exit(r.returncode)


def cmd_infer(a):
    import numpy as np
    import torch
    from PIL import Image
    sys.path.insert(0, str(CODE))
    sys.path.insert(0, str(C.PROJ / "experiments/analysis/hand_box_sam3_probe/tools"))
    from hbs_sam import rles
    from sam3 import build_sam3_image_model
    from sam3.model.sam3_image_processor import Sam3Processor
    run = Path(a.run_dir)
    ck = run / f"out/checkpoints/checkpoint_{a.epoch}.pt" if a.epoch else None
    model = build_sam3_image_model(checkpoint_path=str(WEIGHT), load_from_HF=False)
    if ck:
        model.load_state_dict(torch.load(ck, map_location="cpu", weights_only=False)["model"])
    model.eval()
    proc = Sam3Processor(model, confidence_threshold=0.01)
    d = C.load(C.ANN / "H4_val.json")
    C.videos_checked([i["stem"] for i in d["images"]], "S-1 の評価", "val")
    ims = d["images"][:: a.stride]
    out, t0 = [], time.time()
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
        for i in ims:
            st = proc.set_image(Image.open(C.REPO / i["file_name"]).convert("RGB"))
            rows = []
            for c, name in C.HANDS.items():
                st.pop("geometric_prompt", None)
                r = proc.set_text_prompt(name, st)
                if len(r["scores"]):
                    rows += [(float(s), c, q) for s, q in zip(r["scores"].float().cpu(), rles(r["masks"][:, 0]))]
            rows.sort(key=lambda r: -r[0])
            out += [{"image_id": i["id"], "category_id": c, "segmentation": q, "score": s} for s, c, q in rows[:100]]
    f = run / f"preds_epoch{a.epoch}.json"
    C.write_json(f, out, indent=None)
    rec = {"task_id": C.TASK, "epoch": a.epoch, "images": len(ims), "predictions": len(out), "seconds": time.time() - t0, "preds_sha256": C.sha256(f), "checkpoint_sha256": C.sha256(ck) if ck else C.sha256(WEIGHT), "mean_score": float(np.mean([r["score"] for r in out])) if out else None}
    C.write_json(run / f"infer_epoch{a.epoch}.json", rec)
    print(rec, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["ann", "train", "infer"])
    ap.add_argument("--run-dir")
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--epoch", type=int, default=0)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--smoke", type=int, default=0)
    ap.add_argument("--stride", type=int, default=1)
    a = ap.parse_args()
    {"ann": cmd_ann, "train": cmd_train, "infer": cmd_infer}[a.cmd](a)


if __name__ == "__main__":
    main()
