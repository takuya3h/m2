"""RF-DETR の学習の変換の中身を書き出す（.venv-rfdetr、CPU）。settings.json には Compose の名前しか残らないため。→ records/rfdetr_transforms.json"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402
from rfdetr.config import RFDETRLargeConfig, TrainConfig  # noqa: E402
from rfdetr.datasets import build_dataset  # noqa: E402
from rfdetr.training.module_data import _namespace_from_configs  # noqa: E402


def walk(o, d=0):
    if isinstance(o, (int, float, str, bool, type(None))):
        return o
    if isinstance(o, (list, tuple)):
        return [walk(x, d + 1) for x in o]
    if d > 8 or not hasattr(o, "__dict__"):
        return str(type(o).__name__)
    return {"type": type(o).__name__, **{k: walk(v, d + 1) for k, v in {**vars(o), **vars(o).get("_modules", {})}.items() if not k.startswith("_") and k != "training"}}


ns = _namespace_from_configs(RFDETRLargeConfig(num_classes=15, device="cpu"), TrainConfig(dataset_dir=str(C.ANN / "rfdetr"), batch_size=16, epochs=100))
out = {p: walk(build_dataset(p, ns, 704)._transforms) for p in ("train", "val")}
C.write_json(C.O / "records/rfdetr_transforms.json", out)
print(str(out)[:1500])
