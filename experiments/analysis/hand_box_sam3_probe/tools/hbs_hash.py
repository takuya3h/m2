"""要約値の道具（T-2026-12-18-hand-box-errors-sam3-box-prompt、SPEC §5.1・§10 の a・f・n）。本体の .venv。GPU は使わない。

    tree      フォルダの下のファイルごとの sha256 と、その一覧の sha256（__pycache__ と *.pyc を除く。symlink は先を書く）。
              --perturb <相対経路> は、そのファイルの中身の末尾に 1 バイト足した写し（メモリの上だけ）で同じ要約値を出す（対照）
    files     ファイルの一覧の sha256 と大きさ（材料の照合）。--expect に経路と sha256 の JSON を渡すと照合する
              （記録が先頭の桁しか持たないときは、その桁数で比べる）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path


def sha_file(p, extra=b""):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    h.update(extra)
    return h.hexdigest()


def walk(root):
    root = Path(root)
    for dp, dns, fns in os.walk(root, followlinks=False):
        dns[:] = sorted(d for d in dns if d != "__pycache__")
        for fn in sorted(fns):
            if fn.endswith(".pyc"):
                continue
            yield Path(dp) / fn


def cmd_tree(a):
    root = Path(a.root)
    lines, n, size = [], 0, 0
    for p in walk(root):
        rel = p.relative_to(root).as_posix()
        if p.is_symlink():
            ent = f"L {rel} -> {os.readlink(p)}"
        else:
            extra = b"\0" if a.perturb == rel else b""
            ent = f"F {rel} {p.stat().st_size} {sha_file(p, extra)}"
            size += p.stat().st_size
        lines.append(ent)
        n += 1
    body = "\n".join(lines) + "\n"
    total = hashlib.sha256(body.encode()).hexdigest()
    if a.manifest:
        Path(a.manifest).write_text(body)
    out = {"root": str(root), "n_files": n, "bytes": size, "tree_sha256": total, "perturb": a.perturb}
    print(json.dumps(out, ensure_ascii=False), flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")


def cmd_files(a):
    paths = [Path(x) for x in a.paths]
    expect = json.loads(Path(a.expect).read_text()) if a.expect else {}
    res = []
    for p in paths:
        ent = {"path": str(p), "exists": p.exists()}
        if p.exists() and p.is_file():
            ent.update(bytes=p.stat().st_size, sha256=sha_file(p))
            if str(p) in expect:      # 前の契約の記録が先頭 16 桁しか持たないものは先頭で比べる（比べた桁数を書く）
                e = expect[str(p)]
                ent["expected_sha256"] = e
                ent["compared_hex_digits"] = len(e)
                ent["match"] = ent["sha256"][:len(e)] == e
        res.append(ent)
        print(json.dumps(ent, ensure_ascii=False), flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    t = sp.add_parser("tree")
    t.add_argument("root")
    t.add_argument("--perturb")
    t.add_argument("--manifest")
    t.add_argument("--out")
    f = sp.add_parser("files")
    f.add_argument("paths", nargs="+")
    f.add_argument("--expect")
    f.add_argument("--out")
    a = ap.parse_args()
    {"tree": cmd_tree, "files": cmd_files}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
