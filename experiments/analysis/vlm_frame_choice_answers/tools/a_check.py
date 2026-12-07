"""Task A: 対象のフレームの集合（乙）を作り、異質な数え方との集合差を両方向で出す（完了判定 a）。

乙 = 工程注釈のある全フレームの manifest（17,233）のうち Fold A の train と val（利用者の決定 2026-12-07）。
照合の相手は工程 CSV（異質な数え方）。甲（Stage 2 の工程塔 p15ctl の特徴の frame_ids）が乙に含まれることも出す。
出力は件数と集合差の件数だけ（フレームごとの行は repo に置かない）。
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import HERE, P15CTL, STORE, TRAIN, VAL, phase_csv_frames, target_frames, video_of  # noqa: E402


def count_video(ids, video: str) -> int:
    """完了判定 a の空振りの対照に使う数え方（実在する動画で 1 以上、存在しない番号で 0）。"""
    return sum(1 for i in ids if video_of(i) == video)


def main():
    import numpy as np
    target = target_frames()
    out = {"target": {}, "diff_vs_phase_csv": {}, "p15ctl": {}, "controls": {}}
    for split, videos in (("train", TRAIN), ("val", VAL)):
        ids = {f for f, _ in target[split]}
        csv_ids = phase_csv_frames(videos)
        out["target"][split] = {"frames": len(ids), "videos": sorted({video_of(i) for i in ids}),
                                "per_video": dict(sorted(Counter(video_of(i) for i in ids).items())),
                                "images_exist": sum(p.is_file() for _, p in target[split])}
        out["diff_vs_phase_csv"][split] = {"target_minus_csv": len(ids - csv_ids),
                                           "csv_minus_target": len(csv_ids - ids), "csv_frames": len(csv_ids)}
        with np.load(P15CTL) as d:
            p15 = {str(x) for x in d["frame_ids"] if video_of(str(x)) in videos}
        out["p15ctl"][split] = {"frames": len(p15), "p15_minus_target": len(p15 - ids),
                                "target_minus_p15": len(ids - p15)}
    all_ids = {f for s in target.values() for f, _ in s}
    out["controls"] = {"count_video_09": count_video(all_ids, "09"),
                       "count_video_99_nonexistent": count_video(all_ids, "99"),
                       "test_videos_in_target": sorted({video_of(i) for i in all_ids} & {"04", "05", "07"})}
    # 陰性対照: 乙から 1 件抜いた写しで集合差が 1 になる
    one = sorted(all_ids)[0]
    csv_all = phase_csv_frames(TRAIN + VAL)
    out["controls"]["drop_one_target_minus_csv_diff"] = len(csv_all - (all_ids - {one}))
    text = json.dumps(out, indent=2, ensure_ascii=False) + "\n"
    (HERE / "results").mkdir(parents=True, exist_ok=True)
    (HERE / "results/task_a_frames.json").write_text(text)
    STORE.mkdir(parents=True, exist_ok=True)
    (STORE / "target_frames.json").write_text(json.dumps(
        {s: [f for f, _ in target[s]] for s in target}) + "\n")
    print(text)


if __name__ == "__main__":
    main()
