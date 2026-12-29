"""完了判定 m・n の検査。本体の .venv。

    gmd_checks.py reads      読んだファイルとフレームの一覧に、動画 04・05・07 と test の材料が無いこと → records/reads_check.json
    gmd_checks.py secrets    本契約の出力に、環境の資格情報の値が現れないこと（値は出さない）→ records/secrets_check.json
"""
import collections
import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gmd_common as C  # noqa: E402

FRAME = re.compile(r"(?:^|/)(\d{2})(?:_\d+)?_\d+\.(?:jpg|png)$")
TEST = re.compile(r"(^|[_./-])test([_./-]|$)", re.I)


# 経路に test の語が在るが、test の画像・注釈・予測ではないもの（中身を見て確かめた）
KNOWN = {"data/splits/ego_test.txt": "test の動画の番号 04・05・07 の 3 行だけ。前の契約の道具が、test を除く検査のために読む",
         "experiments/analysis/dia_t2p_offline_test/phase_groups.json": "工程の名前の分け方。フォルダの名前に test の語が在るだけ"}


def bad(p):
    """test の材料か。画像は動画の番号、それ以外は経路の中の test の語（道具の test は除く）で見る。"""
    m = FRAME.search(p)
    if m:
        return m.group(1) in C.TEST_V
    return bool(TEST.search(p)) and not p.endswith((".py", ".pyc")) or bool(re.search(r"/raw/ego/test(/|$)", p))


def reads():
    rows, by = set(), collections.Counter()
    for d in ("reads", "reads_lecun"):
        for f in sorted((C.S / "logs" / d).glob("*")):
            by[d] += 1
            for x in f.read_text().splitlines():
                rows.add(json.loads(x)["path"] if x.startswith("{") else x.split("\t", 1)[1])
    imgs = [p for p in rows if FRAME.search(p)]
    vids = collections.Counter(FRAME.search(p).group(1) for p in imgs)
    b = sorted(p for p in rows if bad(p))
    known = {p: v for p in b for k, v in KNOWN.items() if p == str(C.M / k)}
    b = [p for p in b if p not in known]
    ctl = [p for p in (*rows, str(C.M / "data/raw/ego/test/04/04_1_0001.jpg")) if bad(p)]
    # フレームの一覧（学習・採点に渡したもの）
    fr = {}
    for p in ("train", "val"):
        fr[p] = C.no_test([i["stem"] for i in C.det_images(p)])
    other = sorted(p.replace(str(C.M), "$M").replace(str(C.PILOT), "$PILOT") for p in rows if not FRAME.search(p))
    out = {"logs": dict(by), "files": len(rows), "images": len(imgs), "images_by_video": dict(sorted(vids.items())), "test_hits": b, "names_with_test_but_not_test_material": known, "control_one_test_frame_added": len([p for p in ctl if p not in known]) - len(b), "videos_of_frames": fr, "files_other_than_images": other}
    C.write_json(C.O / "records/reads_check.json", out)
    print({k: v for k, v in out.items() if k != "files_other_than_images"}, "画像の外", len(other))


def secrets():
    vals = {k: v for k, v in os.environ.items() if any(x in k for x in ("KEY", "TOKEN", "SECRET", "PASS")) and len(v) >= 12}
    files = [p for d in (C.O, C.M / "tasks" / C.TASK) for p in d.rglob("*") if p.is_file()] + list((C.M / "tasks/inbox.d").glob(f"{C.TASK}.md"))
    fake = "zz-fake-" + "k" * 24
    hit = [(str(p.relative_to(C.M)), k) for p in files for k, v in vals.items() if v.encode() in p.read_bytes()]
    ctl = sum(v in ("x" + fake + "y") for v in [*vals.values(), fake])
    out = {"names_checked": sorted(vals), "files": len(files), "hits": hit, "control_fake_detected": ctl}
    C.write_json(C.O / "records/secrets_check.json", out)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    {"reads": reads, "secrets": secrets}[sys.argv[1]]()
