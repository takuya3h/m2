"""受け渡しの印（T-2026-12-09-dia-t2p-offline-test-bengio、SPEC §3・完了判定 m）。GPU を使わない。

印は $A/handoff/handoff.json に置く一覧で、項目は 名前・ホスト・在りか・バイト数・sha256・作った commit・説明。
実体は repo に置かない（repo の中の集計は repo の経路で指す）。相手は origin のこの分岐を取得して読む。

    add     --name N --path P [--commit C] [--note T] [--missing]   一件足す（同じ名前は置き換える）。--missing は欠けたことを書く
    verify  [--tamper]   印の sha256 と実体を突き合わせる。--tamper は一バイト変えた写しで一致しないことを示す（陽性対照）
"""
from __future__ import annotations

import argparse
import json
import shutil
import socket
import tempfile
from pathlib import Path

import dt_common as D

HANDOFF = D.ANALYSIS / "handoff/handoff.json"


def load():
    if HANDOFF.exists():
        return json.loads(HANDOFF.read_text())
    return {"task_id": D.TASK_ID, "pair_task_id": "T-2026-12-09-dia-p2t-offline-test-andrew",
            "branch": "feat/dia-t2p-offline-test-bengio", "how_to_read": "origin のこの分岐を取得し、在りかの実体を自分のホストへ写して sha256 を突き合わせる",
            "items": []}


def cmd_add(a):
    rec = load()
    p = Path(a.path)
    item = {"name": a.name, "host": socket.gethostname(), "path": str(p.resolve()) if p.is_absolute() else a.path,
            "note": a.note, "commit": a.commit or D.git_head()}
    if a.missing:
        item.update(missing=True, bytes=None, sha256=None)
    else:
        full = p if p.is_absolute() else D.ROOT / p
        item.update(missing=False, bytes=full.stat().st_size, sha256=D.sha256(full))
    rec["items"] = [x for x in rec["items"] if x["name"] != a.name] + [item]
    D.write_json(HANDOFF, rec)
    print(json.dumps(item, ensure_ascii=False))


def cmd_verify(a):
    rec = load()
    rows = []
    for x in rec["items"]:
        if x.get("missing"):
            rows.append({"name": x["name"], "missing": True})
            continue
        full = Path(x["path"]) if Path(x["path"]).is_absolute() else D.ROOT / x["path"]
        rows.append({"name": x["name"], "equal": full.exists() and D.sha256(full) == x["sha256"]})
    out = {"n": len(rows), "all_equal": all(r.get("equal", True) for r in rows), "rows": rows}
    if a.tamper and rec["items"]:
        x = next(i for i in rec["items"] if not i.get("missing"))
        full = Path(x["path"]) if Path(x["path"]).is_absolute() else D.ROOT / x["path"]
        with tempfile.TemporaryDirectory() as td:
            cp = Path(td) / full.name
            shutil.copyfile(full, cp)
            b = bytearray(cp.read_bytes())
            b[len(b) // 2] ^= 0x01
            cp.write_bytes(bytes(b))
            out["tamper_control"] = {"name": x["name"], "equal_after_one_byte_change": D.sha256(cp) == x["sha256"]}
    print(json.dumps(out, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add")
    s.add_argument("--name", required=True)
    s.add_argument("--path", required=True)
    s.add_argument("--commit")
    s.add_argument("--note", default="")
    s.add_argument("--missing", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("--tamper", action="store_true")
    a = ap.parse_args()
    {"add": cmd_add, "verify": cmd_verify}[a.cmd](a)


if __name__ == "__main__":
    main()
