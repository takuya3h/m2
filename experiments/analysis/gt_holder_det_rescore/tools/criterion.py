"""5 章の基準。測る前に固定した。比べる値は丸める前のもの。

    .venv/bin/python .../criterion.py          対照（作り物 3 つ）だけを走らせて表示する
"""
from __future__ import annotations

import json

TOWERS = ["D-now", "D-42", "D-123", "D-456"]
MIN_MEAN = 0.006


def judge(diff_all: dict, diff_video: dict) -> dict:
    """diff_all: 検出塔 → mAP の差。diff_video: 動画 → {検出塔 → mAP の差}。"""
    mean = sum(diff_all[t] for t in TOWERS) / 4
    vm = {v: sum(d[t] for t in TOWERS) / 4 for v, d in diff_video.items()}
    c = {"1_mean_ge_0.006": {"value": mean, "ok": mean >= MIN_MEAN},
         "2_all_positive": {"value": {t: diff_all[t] for t in TOWERS}, "ok": all(diff_all[t] > 0 for t in TOWERS)},
         "3_each_video_mean_positive": {"value": vm, "ok": sorted(vm) == ["09", "10"] and all(x > 0 for x in vm.values())}}
    miss = [k for k, x in c.items() if not x["ok"]]
    return {"conditions": c, "missed": miss, "verdict": "届かない" if miss else "基準に届いた"}


def control() -> dict:
    vid = {"09": dict.fromkeys(TOWERS, 0.01), "10": dict.fromkeys(TOWERS, 0.01)}
    neg = dict(zip(TOWERS, [0.02, 0.02, 0.02, -0.001]))
    out = {"0.0059": judge(dict.fromkeys(TOWERS, 0.0059), vid)["verdict"], "0.006": judge(dict.fromkeys(TOWERS, 0.006), vid)["verdict"],
           "one_negative": judge(neg, vid)["verdict"],
           "video10_negative": judge(dict.fromkeys(TOWERS, 0.01), {**vid, "10": dict.fromkeys(TOWERS, -0.001)})["verdict"]}
    out["pass"] = [out[k] for k in ("0.0059", "0.006", "one_negative", "video10_negative")] == ["届かない", "基準に届いた", "届かない", "届かない"]
    return out


if __name__ == "__main__":
    print(json.dumps(control(), ensure_ascii=False))
