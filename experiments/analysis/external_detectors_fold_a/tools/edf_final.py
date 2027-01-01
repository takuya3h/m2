"""終わりの検査（本体の .venv、CPU）。 edf_final.py <reads|secrets|runs|controls>"""
import collections
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edf_common as C  # noqa: E402

TEST = re.compile(r"(^|[_./-])test([_./-]|$)", re.I)
# 経路に test の語が在るが、test の動画の画像・注釈・予測ではないもの
KNOWN = ()


def bad(p):
    """test の動画の材料か。画像は動画の番号、それ以外は経路の中の test の語で見る（プログラムと、COCO の val を除く）。"""
    m = C.FRAME.search(p)
    if m and "/coco/val2017/" not in p:
        return m.group(1) in C.TEST_V
    return bool(TEST.search(p)) and not p.endswith((".py", ".pyc", ".yml", ".yaml")) or "/raw/ego/test" in p


def reads():
    rows, logs = set(), collections.Counter()
    for d in (C.S / "logs/reads", C.S / "logs/lecun/reads"):
        for f in d.glob("*.txt"):
            logs[str(d.relative_to(C.S))] += 1
            rows |= {x.split("\t", 1)[1] for x in f.read_text().splitlines() if x.startswith("r\t")}
    b = sorted(p for p in rows if bad(p))
    vids = collections.Counter(C.FRAME.search(p).group(1) for p in rows if "/raw/ego/" in p and C.FRAME.search(p))
    frames = {p: C.no_test(i["file_name"] for i in C.load(C.ANN / f"coco/{p}.json")["images"]) for p in ("train", "val")}
    ctl = len([p for p in (*rows, str(C.RAW / "test/04/04_1_0001.jpg")) if bad(p)]) - len(b)
    out = {"logs": dict(logs), "files": len(rows), "images_by_video": dict(sorted(vids.items())), "coco_val_images": sum("/coco/val2017/" in p for p in rows), "test_hits": b, "control_one_test_frame_added": ctl, "videos_of_frame_lists": frames,
           "files_other_than_images": sorted(p for p in rows if not p.endswith((".jpg", ".png")) and "/src/" not in p and "/tools/" not in p and "/runs/" not in p)}
    C.write_json(C.O / "records/reads_check.json", out)
    print({k: v for k, v in out.items() if k != "files_other_than_images"}, len(out["files_other_than_images"]))
    assert not b and ctl == 1


def secrets():
    vals = {k: v for k, v in os.environ.items() if any(x in k.upper() for x in ("KEY", "TOKEN", "SECRET", "PASS")) and len(v) >= 12}
    files = [p for d in (C.O, C.M / "tasks" / C.TASK, C.S / "logs", C.S / "runs_lecun") for p in d.rglob("*") if p.is_file() and p.suffix not in (".pth", ".npz")] + list((C.M / "tasks/inbox.d").glob(f"{C.TASK}.md")) + [p for p in (C.S / "runs").glob("*/*") if p.is_file()]
    hit = [(str(p), k) for p in files for k, v in vals.items() if v.encode() in p.read_bytes()]
    fake = "zz-fake-" + "k" * 24
    ctl = sum(fake.encode() in ("x" + v + "y").encode() for v in [*vals.values(), fake])
    out = {"names_checked": len(vals), "files": len(files), "hits": hit, "control_fake_detected": ctl}
    C.write_json(C.O / "records/secrets_check.json", out)
    print(json.dumps(out))
    assert vals and not hit and ctl == 1


def runs():
    """完了判定 e。14 本が最後の epoch まで終わり、epoch ごとの val の mAP が在るか。"""
    import edf_check as K
    import edf_collect as X
    rec = {}
    for r, *_ in C.load(C.O / "records/runs.json")["runs"]:
        i, n = X.info(r), K.EPOCHS["dfine" if r.startswith("dfine") else r.split("_")[0]]
        h = [] if i is None else i["history"]
        rec[r] = {"epochs": len(h), "expected": n, "complete": [q["epoch"] for q in h] == list(range(n)), "nonfinite_loss": sum(not (q["loss"] == q["loss"] and abs(q["loss"]) < 1e9) for q in h), "attempts": None if i is None else len(list(i["dir"].parent.glob(f"{r}_fail*"))) + 1 + (i["dir"] / "settings_resume.json").exists()}
    out = {"runs": rec, "all_complete": all(v["complete"] for v in rec.values()), "count": len(rec), "control_unknown_run_rows": 0 if X.info("no_such_run_s42") is None else 1}
    C.write_json(C.O / "records/runs_check.json", out)
    print(out)


def controls():
    """完了判定 f の対照。手法ごとの予測の score の並びを逆にすると mAP が変わる。"""
    import edf_collect as X
    import edf_eval as E
    gt, jobs = E.gt_val(), {}
    for r in [q[0] for q in C.load(C.O / "records/runs.json")["runs"] if q[2] == 123]:
        P = E.load_pred(C.S / f"preds/{r}_ep{X.info(r)['best']:03d}.npz")
        jobs[r], jobs[r + "|reversed"] = (gt, P), (gt, {**P, "score": -P["score"]})
    out = {k: v["all"]["mAP"] for k, v in E.evaluate(jobs).items()}
    C.write_json(C.O / "records/score_controls.json", out)
    print(out)


if __name__ == "__main__":
    {"reads": reads, "secrets": secrets, "runs": runs, "controls": controls}[sys.argv[1]]()
