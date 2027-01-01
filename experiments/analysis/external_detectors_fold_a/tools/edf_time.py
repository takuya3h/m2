"""val の 1 枚あたりの推論の時間と parameter の数（手法ごとの仮想環境、GPU 1 枚に単独）。4 つで同じ測り方をする。

    edf_time.py <tower|rfdetr|dfine|tinyformer> [<run の名前> <epoch>]
val の先頭から等間隔に 200 枚。画像は先に読み込み、元の大きさ（1080×1920）の uint8 のまま GPU に置く。測るのは、そこからの縮小・正規化・モデル・後処理（元の大きさの bounding box と score）まで。
batch 1、fp32、cuda の同期つき。始めの 20 枚は捨てる。縮小は GPU で行う（公式の CPU の縮小の時間は入れない）。"""
import os
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402
from PIL import Image  # noqa: E402

MEAN, STD = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1), torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)


def resize(x, s):
    return F.interpolate(x[None].float() / 255, size=(s, s), mode="bilinear", antialias=True)


def main():
    what = sys.argv[1]
    C.log_reads("time_" + what)
    d = C.load(C.ANN / "coco/val.json")["images"]
    files = [i["file_name"] for i in d[:: len(d) // 200][:200]]
    C.no_test(files)
    mean, std, size = MEAN.cuda(), STD.cuda(), torch.tensor([[1920, 1080]]).cuda()
    if what == "tower":
        repo = C.M / "third_party/Relation-DETR"
        os.environ.update(EGO_ROOT=str(C.RAW), EGO_ANN_DIR=str(C.ANN0), RELDETR_OUTPUT_DIR="/nonexistent-not-written")
        os.chdir(repo)
        sys.path.insert(0, str(repo))
        from util.lazy_load import Config
        from util.utils import load_checkpoint, load_state_dict
        cfg = Config("configs/train_config_egosurgery_seed42.py", partials=("lr_scheduler", "optimizer", "param_dicts"))
        net = Config(cfg.model_path).model.eval()
        ck = load_checkpoint(str(C.M / "experiments/baselines/stage1_dtower_r2/dcoco_foldA_seed42/work/best_ap.pth"))
        load_state_dict(net, ck.get("model", ck))
        net = net.cuda()

        def f(x):
            return net([x.float() / 255])            # 縮小・正規化・後処理はモデルの中で行う
    else:
        import edf_det as D
        run, ep = C.S / "runs" / sys.argv[2], int(sys.argv[3])
        ck = run / f"ema/ep{ep:03d}.pth"
        if what == "rfdetr":
            _, net, _ = D.rf_model(C.WEIGHT["rfdetr_l"], C.N_CLS, torch.load(ck, map_location="cpu", weights_only=False)["model"])
            from rfdetr.models.postprocess import PostProcess
            post, hw = PostProcess(num_select=300), size.flip(1)

            def f(x):
                return post(net((resize(x, 704) - mean) / std), hw)
        else:
            cfg, net, _ = D.ds_model(what, run / "config.yml", ck)
            post = cfg.postprocessor.cuda().eval()

            def f(x):
                y = resize(x, 640)
                return post(net((y - mean) / std if what == "tinyformer" else y), size)
    apps = os.popen("nvidia-smi --query-compute-apps=pid,gpu_uuid --format=csv,noheader").read().strip().split("\n")
    xs = [torch.from_numpy(np.array(Image.open(p).convert("RGB"))).permute(2, 0, 1).cuda() for p in files]
    ms = []
    with torch.no_grad():
        for x in xs:
            torch.cuda.synchronize()
            t = time.perf_counter()
            f(x)
            torch.cuda.synchronize()
            ms.append((time.perf_counter() - t) * 1e3)
    ms = ms[20:]
    out = {"task_id": C.TASK, "what": what, "run": sys.argv[2:], "median_ms": statistics.median(ms), "mean_ms": statistics.mean(ms), "p90_ms": sorted(ms)[int(len(ms) * 0.9)], "images": len(ms), "parameters": sum(p.numel() for p in net.parameters()), "parameters_trainable_flag": sum(p.numel() for p in net.parameters() if p.requires_grad), "torch": torch.__version__, "gpu": torch.cuda.get_device_name(0), "compute_apps_seen": len(apps), "peak_alloc_gib": torch.cuda.max_memory_allocated() / 2**30}
    C.write_json(C.O / f"records/time_{what}.json", out)
    print(out)


if __name__ == "__main__":
    main()
