"""見積もりと割り当ての記録（SPEC §5、G2）を records/plan.json に書く。hmm_queue.py がこれを読んで動かす。"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hmm_common as C  # noqa: E402

T = "$R/experiments/analysis/hand_mask_methods/tools"
VENV = "/home/ubuntu/slocal2/m2"
CLEAN = "env -u LD_LIBRARY_PATH -u PYTHONPATH XDG_CACHE_HOME=$P/cache/xdg TORCH_HOME=$P/cache/torch"


def tower(c, arch, est, env=None):
    n, e = f"ght15_hmm_{c}_seed42", "best last"
    ev = "; ".join(f"PYTHONPATH=src {VENV}/.venv/bin/python {T}/hmm_tower.py evalckpt --tower H4 --arch {arch} --ckpt $P/ckpt/{n}/{x}.pth --ann-dir $P/ann --save-preds $P/ckpt/{n}/preds_{x}.json --out $P/runs/{n}/eval_{x}.json" for x in e.split())
    return {"id": c, "training": True, "est_hours": est, "env": env or {}, "cmd": f"PYTHONPATH=src {VENV}/.venv/bin/python {T}/hmm_tower.py train --tower H4 --arch {arch} --aug lsj --run-dir $P/runs/{n} --ckpt-dir $P/ckpt/{n} --ann-dir $P/ann --videos all --micro 2 --workers 8 && {{ {ev}; }}"}


def d2(c, arch, micro, est):
    return {"id": c, "training": True, "est_hours": est, "cmd": f"{CLEAN} {VENV}/.venv-d2/bin/python {T}/hmm_d2.py train --arch {arch} --micro {micro} --workers 8 --run-dir $P/runs/hmm_{c}_seed42 --ckpt-dir $P/ckpt/hmm_{c}_seed42"}


def det(model, k, est):
    n = f"det_{model}{k}_seed42"
    py = f"{CLEAN} {VENV}/.venv-{model}/bin/python {T}/hmm_det.py"
    parts = ["val"] + (["train"] if k == 1 else [])
    inf = " && ".join(f"{py} infer {model} --cls {k} --run-dir $P/runs/{n} --part {x}" for x in parts)
    cls = f" && {VENV}/.venv/bin/python {T}/hmm_cls.py --run-dir $P/runs/{n}" if k == 1 else ""
    return {"id": n, "group": f"det_{model}", "training": True, "est_hours": est, "cmd": f"mkdir -p $P/cwd/{n} && cd $P/cwd/{n} && {py} train {model} --cls {k} --run-dir $P/runs/{n} && {inf}{cls}"}


RUNS = " ".join(f"$P/runs/det_{m}{k}_seed42" for m in ("rfdetr", "dfine") for k in (4, 1))


def sam(tag, w):
    s = "bash $P/setup/sam.sh $R"
    f = f"$P/sam/{tag}"
    return f"{s} run --prompts $P/sam/prompts.jsonl --out {f}.jsonl --report {f}.report.json{w} && {s} collect --det-run {RUNS} --sam {f}.jsonl --out-dir $P/preds --tag {tag}"


def s1(n, ep, est):
    r = f"$P/runs/hmm_{n}_seed42"
    inf = " ; ".join(f"bash $P/setup/s1.sh $R infer --run-dir {r} --epoch {e}" for e in range(1, ep + 1))
    return {"id": n, "claim": "S-1", "training": True, "est_hours": est, "cmd": f"bash $P/setup/s1.sh $R train --run-dir {r} --epochs {ep} && {{ {inf} ; }}"}


def main():
    need = [f"{C.P}/runs/det_{m}{k}_seed42/infer_val.json" for m in ("rfdetr", "dfine") for k in (4, 1)]
    lanes = {
        "andrew0": {"host": "andrew", "gpu": 0, "jobs": [
            tower("C1", "swinl", 9.6),
            det("rfdetr", 4, 3.0), det("rfdetr", 1, 3.0), det("dfine", 4, 4.6), det("dfine", 1, 4.6),
            {"id": "D1", "needs": need, "cmd": f"mkdir -p $P/sam $P/preds && bash $P/setup/sam.sh $R prompts --det-run {RUNS} --out $P/sam/prompts.jsonl && {sam('D1', '')}"},
            {"id": "D2", "training": True, "est_hours": 2.4, "cmd": "bash $P/setup/sam.sh $R d2train --run-dir $P/runs/hmm_D2_seed42"},
            {"id": "D2_infer", "needs": [f"{C.P}/runs/hmm_D2_seed42/metrics.json"], "cmd": " && ".join(sam(f"D2{x}", f" --weights $P/runs/hmm_D2_seed42/{x}.pth") for x in ("best", "last"))}]},
        "andrew1": {"host": "andrew", "gpu": 1, "jobs": [tower("C2", "cnxl", 6.8), tower("C5", "vitl", 12.4, {"HMM_CP": "0"})]},
        "bengio0": {"host": "bengio", "gpu": 0, "jobs": [d2("C3", "maskdino", 1, 17.6), s1("S1", 2, 7.3), s1("S1short", 1, 3.8)]},
        "bengio1": {"host": "bengio", "gpu": 1, "jobs": [d2("C4", "vitdet_l", 2, 14.8), s1("S1", 2, 7.3), s1("S1short", 1, 3.8)]},
    }
    trials = {
        "C-1": {"秒/更新": 2.22, "出所": "前の契約の H4x_all の実測（9 epoch で停止、最良 5）", "1 epoch の秒（学習＋評価）": 3830, "GPU メモリ GiB": 24},
        "C-2": {"秒/更新": 1.47, "1 epoch の秒（学習＋評価）": 2700, "GPU メモリ GiB": 16.7},
        "C-3": {"秒/更新": 4.17, "1 epoch の秒（学習＋評価）": 7050, "GPU メモリ GiB": 22.5, "注": "1 度に 1 枚。2 枚だと 4.41 秒、41 GiB"},
        "C-4": {"秒/更新": 3.40, "1 epoch の秒（学習＋評価）": 5900, "GPU メモリ GiB": 33.8, "注": "ViT-L。ViT-H は 5.89 秒で、9 epoch に 24.6 時間"},
        "C-5": {"秒/更新": 2.87, "1 epoch の秒（学習＋評価）": 4930, "GPU メモリ GiB": 26.6, "注": "checkpointing なし。ありは 3.45 秒、15.7 GiB"},
        "検出 RF-DETR L": {"秒/反復": 0.130, "1 epoch の秒（学習＋評価）": 440, "GPU メモリ GiB": 5.8, "注": "400 反復の試走が単独 72 秒、2 本同時 129 秒"},
        "検出 D-FINE X": {"秒/反復": 0.453, "1 epoch の秒（学習＋評価）": 756, "GPU メモリ GiB": 19.6, "注": "200 反復の試走が単独 138 秒、2 本同時 224 秒"},
        "D-1": {"秒/フレーム": 0.2, "注": "画像 0.10 秒、bounding box 1 個 0.003 秒ほか"},
        "D-2": {"秒/更新": 0.43, "1 epoch の秒（学習＋評価）": 1560, "GPU メモリ GiB": 8.6},
        "S-1": {"秒/更新": 0.94, "1 epoch の秒（学習）": 11900, "GPU メモリ GiB": 18.0, "推論の秒": 540},
    }
    out = {"task_id": C.TASK, "written_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds"),
           "rule": "最初の学習の開始から 24 時間。見積もりを足すと超える学習は始めない。走っている学習は止めない",
           "epochs_assumed": "手の塔 C-1〜C-5 は、今の手の塔と同じ 9 epoch と置いた。検出は 12〜13 epoch と置いた（実際は停止規則で決まる）",
           "trials": trials, "total_gpu_hours": 79, "longest_lane_hours": 22.1,
           "left_out": "見積もりの時点で残す候補は無い。S-1 は優先が最も低いので、bengio の先に空いた GPU で動かす。残りが 7.3 時間より短ければ 1 epoch に縮め、3.8 時間より短ければ回さない",
           "lanes": lanes}
    C.write_json(C.REC / "plan.json", out)
    for k, v in lanes.items():
        print(k, [(j["id"], j.get("est_hours")) for j in v["jobs"]])


if __name__ == "__main__":
    main()
