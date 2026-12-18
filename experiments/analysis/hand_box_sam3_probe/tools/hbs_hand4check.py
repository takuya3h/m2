"""hand4 の読み先の照合（利用者の決定 2026-12-18）。本体の .venv。読み取りだけ。test のファイルは開かない。

egosurgery_tool_hand/instances_{train,val}.json の手の 4 クラスと、退避先 _deprecated/egosurgery_hand4/instances_{train,val}.json が、
フレームの集合と、フレームごとの（クラスの名前、bounding box）の多重集合で一致するかを数える。
対照: 片方の 1 個の bounding box を 1 画素ずらした写しと、1 個のクラスを変えた写しで、違うフレームが 1 になる。"""
from __future__ import annotations

import collections
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hbs_common as B  # noqa: E402


def compare(a, b):
    both = set(a) & set(b)
    diff = [s for s in sorted(both) if collections.Counter((c, tuple(x)) for c, x in a[s]) != collections.Counter((c, tuple(x)) for c, x in b[s])]
    return {"frames_a": len(a), "frames_b": len(b), "only_a": len(set(a) - both), "only_b": len(set(b) - both),
            "hands_a": sum(map(len, a.values())), "hands_b": sum(map(len, b.values())), "frames_different": len(diff), "examples": diff[:5]}


def main():
    res = {"task_id": B.TASK, "parts": {}}
    ok = True
    for part in ("train", "val"):
        pa, pb = B.TOOL_HAND / f"instances_{part}.json", B.HAND4_OLD / f"instances_{part}.json"
        a, b = B.load_hand4(part), B._hands(B.load(pb))
        r = compare(a, b)
        r.update(path_a=str(pa.relative_to(B.PROJ)), sha256_a=B.sha256(pa), path_b=str(pb.relative_to(B.PROJ)), sha256_b=B.sha256(pb),
                 videos=B.videos_checked(a, part),
                 per_class_a=dict(sorted(collections.Counter(c for v in a.values() for c, _ in v).items())))
        s0 = next(s for s in sorted(a) if a[s])
        c1, c2 = copy.deepcopy(a), copy.deepcopy(a)
        c, x = c1[s0][0]
        c1[s0][0] = (c, [x[0] + 1, *x[1:]])
        c2[s0][0] = (B.SWAP_LR[c], x)
        r["control_shift_1px_frames_different"] = compare(c1, b)["frames_different"]
        r["control_class_changed_frames_different"] = compare(c2, b)["frames_different"]
        r["equal"] = r["only_a"] == r["only_b"] == r["frames_different"] == 0
        ok &= r["equal"]
        res["parts"][part] = r
        print(part, r, flush=True)
    res["equal"] = ok
    B.write_json(B.REC / "hand4_source_check.json", res)
    print("equal:", ok)


if __name__ == "__main__":
    main()
