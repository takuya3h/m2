"""調査 1 の前半（SPEC §3.1〜3.5、完了判定 b）: 動画 16〜22 に付いた注釈を、2 通りの方法で data/ と保存先の全体から探す。本体の .venv。GPU は使わない。

    方法 1（名前）: ファイルとフォルダの名前に、clip の形（NN_M、NN_M_FFFF）か動画の番号だけのフォルダ（NN）が在るかを見る
    方法 2（中身）: ファイルを開いて、文字列の中の フレームの名前 NN_M_FFFF を数える。COCO 形式の JSON は画像ごとに注釈を数え、種類（手・把持・術具の mask と bounding box）を分ける。
                   JSON・jsonl・csv・txt ほかの文字のファイル、npz の文字列の配列、zip の中の JSON を開く。開けなかったものは数と場所を残す
    symlink の先と、先頭がドットのものを含める。test の動画は、フレームの数と注釈の行の数だけを出す（種類ごとに分けない）

    python hdp_survey.py scan <出力名> <根> [<根> ...] [--exclude 経路 ...]
"""
from __future__ import annotations

import argparse
import collections
import gzip
import json
import os
import re
import sys
import zipfile
from multiprocessing import get_context
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hdp_common as C  # noqa: E402

FRAME = re.compile(r"(?<![0-9A-Za-z])(\d{2})_(\d{1,2})_(\d{3,5})(?![0-9])")
CLIPNAME = re.compile(r"(?<![0-9A-Za-z])(\d{2})_(\d{1,2})(?![0-9])")
VIDDIR = re.compile(r"^(\d{2})$")
IMG = {".png", ".jpg", ".jpeg", ".bmp"}
WEIGHT = {".pth", ".pt", ".safetensors", ".ckpt", ".bin", ".so", ".whl"}
TEXT_MAX = 1 << 30


def kind_of(name):
    n = name.lower()
    if "tool" in n and "hand" in n:
        return "把持"
    if "hand" in n:
        return "手"
    return "術具"


def coco_summary(d):
    """画像の file_name から clip を取り、clip ごとに 画像・注釈の在るフレーム・個数 を種類ごとに数える。"""
    cats = {c["id"]: str(c.get("name")) for c in d.get("categories") or [] if isinstance(c, dict) and "id" in c}
    img, bad = {}, 0
    for im in d["images"]:
        m = FRAME.search(str(im.get("file_name", "")))
        if m:
            img[im.get("id")] = m.group(0)
        else:
            bad += 1
    clips = collections.defaultdict(lambda: {"images": set(), "frames_ann": set(), "anns": 0, "kinds": collections.defaultdict(lambda: {"frames": set(), "anns": 0, "mask": 0, "bbox": 0})})
    for f in img.values():
        clips[C.clip(f)]["images"].add(f)
    orphan = 0
    for a in d.get("annotations") or []:
        f = img.get(a.get("image_id"))
        if f is None:
            orphan += 1
            continue
        c = clips[C.clip(f)]
        c["frames_ann"].add(f)
        c["anns"] += 1
        k = c["kinds"][kind_of(cats.get(a.get("category_id"), "?"))]
        k["frames"].add(f)
        k["anns"] += 1
        k["mask"] += bool(a.get("segmentation"))
        k["bbox"] += bool(a.get("bbox"))
    out = {}
    for c, v in clips.items():
        e = {"images": len(v["images"]), "frames_ann": len(v["frames_ann"]), "anns": v["anns"]}
        if C.video(c) not in C.TEST_VIDEOS:
            e["kinds"] = {k: {"frames": len(x["frames"]), "anns": x["anns"], "with_segmentation": x["mask"], "with_bbox": x["bbox"]} for k, x in v["kinds"].items()}
        out[c] = e
    return {"format": "coco", "categories": [cats[k] for k in sorted(cats, key=str)], "images_without_clip_name": bad, "anns_without_image": orphan, "clips": out}


def text_summary(s, fmt):
    fr = collections.defaultdict(set)
    for m in FRAME.finditer(s):
        fr[f"{m.group(1)}_{m.group(2)}"].add(m.group(0))
    return {"format": fmt, "clips": {c: {"images": len(v)} for c, v in fr.items()}}


def json_summary(raw, fmt="json"):
    d = json.loads(raw)
    if isinstance(d, dict) and isinstance(d.get("images"), list) and d["images"] and isinstance(d["images"][0], dict) and "file_name" in d["images"][0]:
        return coco_summary(d)
    return text_summary(raw if isinstance(raw, str) else raw.decode("utf-8", "replace"), fmt)


def npz_summary(p):
    fr, skipped = collections.defaultdict(set), []
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        kinds = {}
        for n in names:
            with z.open(n) as f:
                ver = np.lib.format.read_magic(f)
                hdr = np.lib.format.read_array_header_1_0(f) if ver == (1, 0) else np.lib.format.read_array_header_2_0(f)
                kinds[n] = (hdr[2].kind, hdr[0])
    with np.load(p, allow_pickle=True) as z:
        for n, (k, _sh) in kinds.items():
            key = n[:-4] if n.endswith(".npy") else n
            if k in "USO":
                try:
                    for m in FRAME.finditer("\n".join(str(x) for x in np.ravel(z[key]))):
                        fr[f"{m.group(1)}_{m.group(2)}"].add(m.group(0))
                except Exception as e:  # noqa: BLE001
                    skipped.append(f"{key}: {type(e).__name__}")
    return {"format": "npz", "arrays": {n: [k, list(s)] for n, (k, s) in kinds.items()}, "clips": {c: {"images": len(v)} for c, v in fr.items()}, "skipped_arrays": skipped}


def open_one(p):
    """方法 2。返す: (経路, 結果 か {"unopened": 理由})"""
    p = Path(p)
    ext = p.suffix.lower()
    try:
        if ext in IMG:
            return str(p), {"format": "image"}
        if ext in WEIGHT:
            return str(p), {"unopened": f"重みか実行の形 {ext}"}
        if p.stat().st_size == 0:
            return str(p), {"format": "empty", "clips": {}}
        if ext == ".npz":
            return str(p), npz_summary(p)
        if ext == ".npy":
            a = np.load(p, mmap_mode="r", allow_pickle=False)
            return str(p), ({"format": "npy", "clips": {}} if a.dtype.kind not in "US" else text_summary("\n".join(map(str, a.ravel())), "npy"))
        if ext == ".zip":
            clips, mem = collections.Counter(), {}
            with zipfile.ZipFile(p) as z:
                for n in z.namelist():
                    if n.lower().endswith(".json"):
                        try:
                            mem[n] = json_summary(z.read(n))
                        except Exception as e:  # noqa: BLE001
                            mem[n] = {"unopened": f"{type(e).__name__}"}
                    for m in FRAME.finditer(n):
                        clips[f"{m.group(1)}_{m.group(2)}"] += 1
            return str(p), {"format": "zip", "members": mem, "n_members": len(zipfile.ZipFile(p).namelist()), "clips_in_member_names": dict(clips)}
        if p.stat().st_size > TEXT_MAX:
            return str(p), {"unopened": f"大きすぎる {p.stat().st_size} B"}
        raw = gzip.decompress(p.read_bytes()) if ext == ".gz" else p.read_bytes()
        if ext == ".json" or p.name.endswith(".json.bak"):
            try:
                return str(p), json_summary(raw)
            except json.JSONDecodeError:      # 1 行に 1 つの JSON が並ぶ記録。文字として見る
                return str(p), text_summary(raw.decode("utf-8", "replace"), "json（1 つの JSON ではない）")
        if b"\0" in raw[:4096]:
            return str(p), {"unopened": f"文字でない {ext or '拡張子なし'}"}
        return str(p), text_summary(raw.decode("utf-8", "replace"), ext.lstrip(".") or "text")
    except Exception as e:  # noqa: BLE001
        return str(p), {"unopened": f"{type(e).__name__}: {str(e)[:120]}"}


def by_name(p, root):
    """方法 1。名前だけから clip（NN_M）か動画（NN）を取る。"""
    r = os.path.relpath(p, root)
    parts = r.split("/")
    cl = {f"{m.group(1)}_{m.group(2)}" for x in parts for m in CLIPNAME.finditer(x)}
    vd = {m.group(1) for x in [*parts[:-1], Path(parts[-1]).stem] for m in [VIDDIR.match(x)] if m}
    return cl, vd


def walk(root, exclude):
    """実体のフォルダを先に歩き、symlink のフォルダは後で歩く（同じ実体は 1 回だけ数え、実体の側の経路で書く）。"""
    seen, links, ex = set(), [], [os.path.realpath(e) for e in exclude]

    def one(top):
        for dp, dns, fns in os.walk(top, followlinks=False):
            rp = os.path.realpath(dp)
            if rp in seen or any(rp == e or rp.startswith(e + "/") for e in ex):
                dns[:] = []
                continue
            seen.add(rp)
            links.extend(os.path.join(dp, d) for d in dns if os.path.islink(os.path.join(dp, d)))
            dns[:] = sorted(d for d in dns if d != "__pycache__" and not os.path.islink(os.path.join(dp, d)))
            yield dp, dns, sorted(fns)
    yield from one(root)
    while links:
        yield from one(links.pop(0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("roots", nargs="+")
    ap.add_argument("--exclude", nargs="*", default=[])
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()
    files, names, dirs = [], collections.defaultdict(lambda: collections.Counter()), collections.defaultdict(list)
    for root in a.roots:
        for dp, dns, fns in walk(root, a.exclude):
            for d in dns:
                cl, vd = by_name(os.path.join(dp, d), root)
                if (m := VIDDIR.match(d)) or CLIPNAME.fullmatch(d):
                    dirs[d[:2]].append(C.rel(os.path.join(dp, d)))
            for fn in fns:
                p = os.path.join(dp, fn)
                files.append(p)
                cl, vd = by_name(p, root)
                vids = {c[:2] for c in cl} | vd
                for v in vids:
                    names[v][(C.rel(dp), Path(fn).suffix.lower() or "なし")] += 1
    with get_context("fork").Pool(a.workers) as pool:
        res = dict(pool.imap_unordered(open_one, [p for p in files if Path(p).suffix.lower() not in IMG], chunksize=1))
    n_img = sum(Path(p).suffix.lower() in IMG for p in files)
    content, unopened, fmts = {}, [], collections.Counter()
    for p, r in sorted(res.items()):
        if "unopened" in r:
            unopened.append([C.rel(p), r["unopened"]])
            continue
        fmts[r["format"]] += 1
        if r["format"] == "zip":
            for m, x in r["members"].items():
                if "unopened" in x:
                    unopened.append([f"{C.rel(p)}!{m}", x["unopened"]])
                elif x["clips"]:
                    content[f"{C.rel(p)}!{m}"] = x
        elif r.get("clips"):
            content[C.rel(p)] = r
        elif r["format"] == "coco":
            content[C.rel(p)] = r
    vids2 = collections.defaultdict(lambda: collections.defaultdict(int))
    for p, r in content.items():
        for c, x in r["clips"].items():
            vids2[c[:2]][p] += x["images"]
    out = {"task_id": C.TASK, "roots": a.roots, "excluded": a.exclude, "n_files": len(files), "n_image_files": n_img, "n_opened": len(res) - len([u for u in unopened if "!" not in u[0]]),
           "formats": dict(fmts), "unopened": unopened,
           "method1_names": {v: {"dirs": dirs.get(v, []), "files_by_dir": [[d, e, n] for (d, e), n in sorted(c.items())]} for v, c in sorted(names.items())},
           "method2_content": content}
    C.write_json(C.P / f"survey/{a.name}.json", out)
    print(a.name, "files", len(files), "images", n_img, "opened", out["n_opened"], "unopened", len(unopened), dict(fmts))
    print("方法1 動画:", {v: sum(c.values()) for v, c in sorted(names.items())})
    print("方法2 動画（ファイルの数）:", {v: len(x) for v, x in sorted(vids2.items())})


if __name__ == "__main__":
    main()
