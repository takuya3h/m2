"""学習設定の照合（標準ライブラリだけ）。SPEC 2 章・3 章の値を、run が書き出した実際の値（settings.json・inputs.json）と比べる。

    edf_check.py settings [run ...]     → records/settings_check.json（既定は 14 本。試走は名前を渡す → records/settings_trial.json）
"""
import copy
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402

LR = {"rfdetr": 1e-4, "dfine": 2.5e-4, "tinyformer": 5e-4}
BACK = {"dfine": 1.25e-5, "tinyformer": 1.25e-5}
WD = {"rfdetr": 1e-4, "dfine": 1.25e-4, "tinyformer": 1.25e-4}
BATCH = {"rfdetr": 16, "dfine": 32, "tinyformer": 16}
EPOCHS = {"rfdetr": 100, "dfine": 36, "tinyformer": 68}
STOP = {"dfine": 30, "tinyformer": 60}
INPUT = {"rfdetr": 704, "dfine": 640, "tinyformer": 640}
AMP = {"rfdetr": "torch.bfloat16", "dfine": "torch.float16", "tinyformer": "torch.float16"}
MULT = {"third": 1 / 3, "x1": 1.0, "x3": 3.0}


def find(run):
    for d in (C.S / "runs", C.S / "runs_lecun"):
        if (d / run / "settings.json").exists():
            return d / run
    return None


def check(s, i, mult, seed, weight, names):
    m = s["method"]
    lr0 = [g["initial_lr"] if g["initial_lr"] is not None else g["lr"] for g in s["groups"]]
    near = lambda a, b: abs(a - b) <= 1e-9 * max(abs(a), abs(b))          # noqa: E731
    big = max(lr0)
    r = {"lr_main": near(big, LR[m] * mult), "weight_decay": sorted({g["weight_decay"] for g in s["groups"]}) == [0.0, WD[m]], "batch_total": s["batch_total"] == BATCH[m], "accumulate_1": s["accumulate"] == 1, "world_size_1": s["world_size"] == 1,
         "train_images": s["train_images"] == C.N_TRAIN, "train_names": s["train_names_sha256"] in names, "epochs": s["epochs"] == EPOCHS[m], "seed": s["torch_initial_seed"] == seed == s["seed"], "weight": s["weight"] == weight, "weight_loaded": s["weight_check"]["pass"], "class_head": s["class_head_shape"][0] == (16 if m == "rfdetr" else 15),
         "amp": i["amp"] == {"autocast": True, "dtype": AMP[m]}, "input_square_batch": all((x := k.split("x"))[2] == x[3] and int(x[0]) == BATCH[m] for k in i["shapes"]), "base_input_seen": any(k.endswith(f"x{INPUT[m]}x{INPUT[m]}") for k in i["shapes"])}
    if m in BACK:
        r["lr_backbone"] = near(min(lr0), BACK[m] * mult)
        r["augment_stop"] = s["collate"]["stop_epoch"] == STOP[m] and s["yaml_all"]["train_dataloader"]["dataset"]["transforms"]["policy"]["epoch"] in (STOP[m], [4, 34, 60])
        r["eval_input"] = s["eval_spatial_size"] == [640, 640]
    else:
        t = s["train_config"]
        r["lr_backbone"] = near(t["lr_encoder"], 1.5e-4 * mult) and near(max(g["lr"] for g in s["groups"] if g["first"].startswith("backbone.0.encoder")), 1.5e-4 * mult * 0.7 ** 2 * (1.0))
        r["no_test_folder"] = not s["test_folder_exists"] and not t["run_test"]
        r["no_early_stopping"] = not t["early_stopping"]
        r["resolution"] = s["model_config"]["resolution"] == 704
    r["ema"] = s["ema"]["decay"] == {"rfdetr": 0.993, "dfine": 0.9999, "tinyformer": 0.9999}[m] and s["ema"].get("warmups") == {"rfdetr": None, "dfine": 1000, "tinyformer": 1000}[m]          # D-FINE の 1000 は利用者の決定（meta.amendments）
    if m == "tinyformer":
        r["mosaic_0"] = next(o for o in s["yaml_all"]["train_dataloader"]["dataset"]["transforms"]["ops"] if o["type"] == "Mosaic")["probability"] == 0
    return r


def flat(d, p=""):
    if isinstance(d, dict):
        return {k2: v2 for k, v in d.items() for k2, v2 in flat(v, f"{p}/{k}").items()}
    if isinstance(d, list) and any(isinstance(x, (dict, list)) for x in d):
        return {k2: v2 for k, v in enumerate(d) for k2, v2 in flat(v, f"{p}/{k}").items()}
    return {p: d}


SKIP = ("/name", "/weight_check", "/yaml_all/output_dir", "/yaml_all/summary_dir", "/yaml_all/config", "/yaml_all/__include__", "/weight_file", "/train_ann", "/yaml_all/tuning", "/yaml_all/resume", "/train_config/output_dir", "/train_config/dataset_dir", "ann_file", "/transforms/0", "/model_config/pretrain_weights", "/lr_scheduler/lr_func")


def diff(a, b):
    """run どうしの設定の違い（置き場の名前を除く）。"""
    x, y = ({k: re.sub(r"0x[0-9a-f]+", "0x", str(v)) for k, v in flat(d).items()} for d in (a, b))          # オブジェクトの番地は設定ではない
    return sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k) and not any(q in k for q in SKIP))


def unexpected(keys):
    """3 章で変えた項目（学習率の倍率、seed、始める重み）から来る違いを除いた残り。"""
    ok = re.compile(r"^/groups/\d+/(initial_)?lr$|^/mult$|^/seed$|^/torch_initial_seed$|^/weight$|^/yaml_all/optimizer/(lr|params/\d+/lr)$|^/yaml_all/seed$|^/lr_scheduler/(base|min)_lrs$|^/train_config/(lr|lr_encoder|seed)$")
    return [k for k in keys if not ok.match(k)]


def main(runs, out):
    import hashlib
    tr = C.load(C.S / "data/tower_loader_names.json")["train"]          # 試走の 1 回目だけは、絶対の経路の名前で要約値を取っていた
    names = [hashlib.sha256("\n".join(q + n for n in tr).encode()).hexdigest() for q in ("", str(C.RAW) + "/")]
    rec, base = {}, {}
    for run, mult, seed, weight in runs:
        d = find(run)
        if d is None or not (d / "inputs.json").exists():
            rec[run] = {"pass": False, "reason": "記録が無い"}
            continue
        s, i = C.load(d / "settings.json"), C.load(d / "inputs.json")
        c = check(s, i, mult, seed, weight, names)
        base.setdefault(s["method"], (run, s))
        df = diff(base[s["method"]][1], s)
        c["only_planned_differences"] = not unexpected(df)
        wrong = copy.deepcopy(s)
        for g in wrong["groups"]:
            g["lr"], g["initial_lr"] = g["lr"] * 3, None if g["initial_lr"] is None else g["initial_lr"] * 3
        rec[run] = {"pass": all(c.values()), "checks": c, "differs_from": base[s["method"]][0], "differences": df, "differences_unexpected": unexpected(df), "input_shapes": i["shapes"], "optimizer_steps": i["steps"], "steps_per_epoch": s["steps_per_epoch"], "host": C.load(d / "command.json").get("host"),
                    "control_lr_x3_detected": not all(check(wrong, i, mult, seed, weight, names).values()), "groups_lr_wd": sorted({(g["initial_lr"] or g["lr"], g["weight_decay"]) for g in s["groups"]}), "head_not_loaded_or_sliced": {k: len(v) for k, v in s["weight_check"].items() if isinstance(v, list) and v}}
        print(run, rec[run]["pass"], [k for k, v in c.items() if not v], "control", rec[run]["control_lr_x3_detected"], rec[run]["differences_unexpected"])
    C.write_json(C.O / f"records/{out}", rec)
    print("すべて通った" if all(r["pass"] for r in rec.values()) else "通らないものが在る", len(rec))


if __name__ == "__main__":
    if sys.argv[2:]:
        main([(r, 1.0, 42, {"rfdetr": "rfdetr_l", "dfine": "dfine_l_obj2coco", "tinyformer": "tinyformer_l_pbm"}[r.split("_")[1]]) for r in sys.argv[2:]], "settings_trial.json")
    else:
        main(C.load(C.O / "records/runs.json")["runs"], "settings_check.json")
