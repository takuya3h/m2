"""epoch の選定と選定の記録（非公式 T-2026-12-09-dia-p2t-offline-test-andrew、SPEC 2.3 節「候補」、Task D の後）。

候補は学習前（epoch −1。検出塔単独と同じ出力）と各 epoch の終わり。val の overall mAP（train_t1b.py の eval_detection の値。
COCOeval の stats[0]）が最良のものを選ぶ。同点（小数第四位までの丸めが同じ）は早い方（学習前が最も早い）。test の値は読まない。

選んだ候補の界面の重み（<run>/ckpt/epoch<e>.pth）と val の予測（<run>/work/predictions/val_<tag>_ep<e>.json.gz）の
経路と sha256、凍結部の要約値の前後一致、学ぶパラメータの名前を記録に書く。この記録を commit して push してから test を採点する
（score.py が確かめる。完了判定 i）。

    .venv/bin/python .../select_epoch.py --plan <plan.json> [--waves 1,2,3,4] [--out <selection.json>]
    .venv/bin/python .../select_epoch.py --controls          # 完了判定 e の作り物の対照
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def choose(per_epoch: list[dict], ndigits: int = C.ROUND) -> dict:
    """per_epoch: [{"epoch": e, "mAP": v}, ...]。学習前（−1）を含む。最良（丸めて比べる）で、同点は epoch の早い方。"""
    rows = sorted(per_epoch, key=lambda r: r["epoch"])
    assert rows and rows[0]["epoch"] == -1, "候補に学習前（epoch -1）が無い"
    assert [r["epoch"] for r in rows] == list(range(-1, len(rows) - 1)), [r["epoch"] for r in rows]
    best = rows[0]
    for r in rows[1:]:
        if round(r["mAP"], ndigits) > round(best["mAP"], ndigits):
            best = r
    return {"epoch": best["epoch"], "mAP": best["mAP"], "mAP_rounded": round(best["mAP"], ndigits),
            "candidates": [{"epoch": r["epoch"], "mAP": r["mAP"]} for r in rows]}


def trigger(sel: dict, ndigits: int = C.ROUND) -> bool:
    """契約の修正（2026-12-09）の引き金: 選んだ候補が学習前でなく、最後の epoch の val が選んだ候補と丸めで同じ。"""
    last = max(sel["candidates"], key=lambda r: r["epoch"])
    return sel["epoch"] != -1 and round(last["mAP"], ndigits) == round(sel["mAP"], ndigits)


def diverged(out: Path) -> bool:
    """損失が数でなくなって止まった run（train_t1b.py が "[t1b] loss not finite, stop" を出して exit 1）。"""
    log = out / "train.log"
    return (not (out / "work/t1b_result.json").exists() and log.exists()
            and "[t1b] loss not finite, stop" in log.read_text(errors="replace"))


def run_record(run: str, store: Path) -> dict:
    out = store / "runs" / run
    if diverged(out):
        # 契約の修正 2 の (7): その水準の値は学習前の値（lr_select.py が同じ腕と seed の 1 倍の run の学習前の値を入れる）
        return {"run": run, "diverged": True, "exit_code": (out / "exit_code.txt").read_text().strip(),
                "epoch": -1, "mAP": None, "chosen_is_init": True, "trigger": False, "candidates": [],
                "each_epoch_ckpts": sorted(p.name for p in (out / "ckpt").glob("epoch*.pth")),
                "note": "損失が発散して止まった。値は学習前の値とする（契約の修正 2 の (7)）"}
    res = C.read_json(out / "work/t1b_result.json")
    sel = choose([{"epoch": e["epoch"], "mAP": e["mAP"]} for e in res["per_epoch_eval"]])
    e = sel["epoch"]
    tag = "ctrl" if res.get("zero_ctx") else "inj"
    ck = out / "ckpt" / f"epoch{e}.pth"
    pv = out / "work/predictions" / f"val_{tag}_ep{e}.json.gz"
    each = sorted(p.name for p in (out / "ckpt").glob("epoch*.pth"))
    st = torch.load(ck, map_location="cpu")
    assert st["epoch"] == e, (st["epoch"], e)
    return {"run": run, "seed": res["seed"], "zero_ctx": bool(res.get("zero_ctx")), "epochs": res["epochs"],
            "exit_code": (out / "exit_code.txt").read_text().strip(), **sel,
            "chosen_is_init": e == -1, "trigger": trigger(sel), "iface_ckpt": str(ck), "iface_ckpt_sha256": C.sha256(ck),
            "iface_keys": sorted(st["model"]), "val_preds": str(pv), "val_preds_sha256": C.sha256(pv),
            "each_epoch_ckpts": each,
            "frozen_unchanged": res["frozen_digest_before"] == res["frozen_digest_after"],
            "frozen_digest": res["frozen_digest_after"]}


def controls() -> dict:
    """完了判定 e の作り物: 学習前が最良、最後の epoch が最良、丸めて同点（早い方）、途中が最良。"""
    cases = {
        "init_best": ([0.73, 0.72, 0.725, 0.71, 0.70], -1),
        "last_best": ([0.70, 0.71, 0.72, 0.73, 0.74], 3),
        "tie_rounded_keeps_earlier": ([0.72731, 0.72734, 0.72729, 0.7273, 0.7273], -1),
        "tie_after_init": ([0.70, 0.73001, 0.73004, 0.72, 0.71], 0),
        "middle_best": ([0.70, 0.71, 0.75, 0.72, 0.71], 1),
        "beats_by_rounding": ([0.72734, 0.72736, 0.70, 0.70, 0.70], 0),
    }
    out = {}
    for name, (vals, expect) in cases.items():
        got = choose([{"epoch": i - 1, "mAP": v} for i, v in enumerate(vals)])["epoch"]
        out[name] = {"values": vals, "expected": expect, "chosen": got, "ok": got == expect}
    missing_init = None
    try:
        choose([{"epoch": 0, "mAP": 0.7}, {"epoch": 1, "mAP": 0.8}])
    except AssertionError as e:
        missing_init = str(e)
    out["refuses_without_init"] = {"error": missing_init, "ok": missing_init is not None}
    out["pass"] = all(v["ok"] for v in out.values())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default=None)
    ap.add_argument("--store", default=str(C.STORE))
    ap.add_argument("--out", default=str(C.DEST / "selection.json"))
    ap.add_argument("--waves", default=None, help="計画の中の波を絞る（例 1,2,3,4）。省けば全部")
    ap.add_argument("--controls", action="store_true")
    a = ap.parse_args()
    if a.controls:
        ctl = controls()
        C.write_json(C.DEST / "b_select_controls.json", ctl)
        print({k: v["ok"] if isinstance(v, dict) else v for k, v in ctl.items()})
        return
    plan = C.read_json(a.plan)
    store = Path(a.store)
    waves = sorted(int(w) for w in a.waves.split(",")) if a.waves else None
    runs = [r["run"] for r in plan["runs"] if waves is None or r["wave"] in waves]
    recs = {r: run_record(r, store) for r in runs}
    C.write_json(a.out, {"task_id": C.TASK_ID, "rule": "val の overall mAP が最良（学習前を含む）。同点（小数第四位までの丸め）は早い方",
                         "plan": str(Path(a.plan).resolve().relative_to(C.ROOT)) if Path(a.plan).resolve().is_relative_to(C.ROOT) else a.plan,
                         **({"waves": waves} if waves else {}), "runs": recs})
    for r, v in recs.items():
        if v.get("diverged"):
            print(r, "diverged")
            continue
        print(r, "epoch", v["epoch"], f"{v['mAP']:.4f}", "init" if v["chosen_is_init"] else "", "frozen_ok", v["frozen_unchanged"])


if __name__ == "__main__":
    main()
