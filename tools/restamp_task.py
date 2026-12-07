"""契約の起票時の値（meta.created_from と contract.conventions_rev）を、分岐の起点で測り直す。

起票者は作業ツリーを持たないため、spec.yaml の runindex_commit・件数・conventions_rev は起票者が
知る最後の値で、古いことが多い。実行者は毎回手で測って meta.amendments に書いていた（27 契約）。
この道具は測って表示し、`--write` のときだけ spec.yaml の 3 行を置き換えて amendment を 1 件足す。

    restamp_task.py <task_id> [--write] [--ack-sections A,B] [--base origin/phase0] [--note TEXT]
    make task-restamp TASK=<task_id> [WRITE=1] [ACK_SECTIONS=A,B]

測る位置は分岐の起点（HEAD と --base の merge-base）である。分岐を作った後に進んだ phase0 は測らない。
- runindex_commit: 起点で runindex/ を最後に変えた commit（%h、8 桁）
- counts: 起点の runindex/{index,experiments,verdicts}.csv を csv.DictReader で数えた行数（見出し行を除く）
- conventions_rev: 起点で context/conventions.md を最後に変えた commit

**規約の変化を隠さない。** conventions_rev を新しくすると L2-6 は出なくなる。そこで、古い rev から新しい
rev までに注入する節（inject_verbatim）が変わったとき、または古い rev を解決できないとき（比較不能）は、
`--ack-sections` に変わった節の名前（比較不能なら `uncomparable`）をそのまま書かない限り書き換えない。
amendment の理由にも、変わった節を必ず書く。

書き換えは YAML を読み書きせず、字下げで固定した行を文字列として置き換える（コメントと書式を保つ）。
置き換える行が想定の様式どおりにちょうど 1 回ずつ無いときは書き換えない。書いた後の内容を
yaml.safe_load で読み、想定の変更だけが入ったこと、L1 の指摘が増えないことを確かめてから保存する。

終了コード: 0 表示・書き換え・変更なし / 2 使い方 / 3 様式違い・確認の不足・検証の失敗（書かない） / 4 git の失敗
"""

from __future__ import annotations

import argparse
import copy
import csv
import io
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_task import (  # noqa: E402
    changed_injected_anchors,
    conventions_at,
    validate_l1,
)

TASK_ID_RE = re.compile(r"^T-[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9-]{3,60}$")
CSV_NAMES = ("index", "experiments", "verdicts")
LINE_RC = re.compile(r'^(    runindex_commit: ).*$', re.M)
LINE_COUNTS = re.compile(r'^(    counts: )\{index: \d+, experiments: \d+, verdicts: \d+\}[ \t]*$', re.M)
LINE_CONV = re.compile(r'^(  conventions_rev: ).*$', re.M)
LINE_AMEND = re.compile(r'^  amendments:(?P<empty> \[\])?[ \t]*$', re.M)
UNCOMPARABLE = "uncomparable"
JST = timezone(timedelta(hours=9))


class Refused(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def git(root: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if proc.returncode != 0:
        raise Refused(4, f"git {' '.join(args)} が失敗した（exit {proc.returncode}）: {proc.stderr.strip()[:200]}")
    return proc.stdout


def measure(root: Path, start: str) -> dict:
    rc = git(root, "log", "-1", "--format=%h", "--abbrev=8", start, "--", "runindex/").strip()
    conv = git(root, "log", "-1", "--format=%h", "--abbrev=8", start, "--", "context/conventions.md").strip()
    counts = {}
    for name in CSV_NAMES:
        text = git(root, "show", f"{start}:runindex/{name}.csv")
        counts[name] = sum(1 for _ in csv.DictReader(io.StringIO(text)))
    if not rc or not conv:
        raise Refused(4, "起点で runindex/ か context/conventions.md の commit を見つけられない")
    return {"runindex_commit": rc, "counts": counts, "conventions_rev": conv}


def _q(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def _counts_text(counts: dict) -> str:
    return "{" + ", ".join(f"{k}: {counts.get(k)}" for k in CSV_NAMES) + "}"


def rewrite(text: str, new: dict, amendment: dict) -> str:
    """字下げで固定した行だけを置き換え、amendment を 1 件足す。様式が違えば Refused(3)。"""
    for regex, label in ((LINE_RC, "runindex_commit"), (LINE_COUNTS, "counts"), (LINE_CONV, "conventions_rev"),
                         (LINE_AMEND, "amendments")):
        n = len(regex.findall(text))
        if n != 1:
            raise Refused(3, f"様式が想定と違うため書き換えない: {label} の行が {n} 回（ちょうど 1 回を要する）")
    text = LINE_RC.sub(lambda m: m.group(1) + _q(new["runindex_commit"]), text)
    text = LINE_COUNTS.sub(lambda m: m.group(1) + _counts_text(new["counts"]), text)
    text = LINE_CONV.sub(lambda m: m.group(1) + _q(new["conventions_rev"]), text)
    entry = [f'    - date: {_q(amendment["date"])}',
             f'      diff: {_q(amendment["diff"])}',
             f'      reason: {_q(amendment["reason"])}']
    lines = text.split("\n")
    idx = next(i for i, ln in enumerate(lines) if LINE_AMEND.fullmatch(ln))
    if LINE_AMEND.fullmatch(lines[idx]).group("empty"):
        lines[idx:idx + 1] = ["  amendments:", *entry]
    else:
        end = idx + 1
        while end < len(lines) and (lines[end].startswith("    ") or not lines[end].strip()):
            end += 1
        while end - 1 > idx and not lines[end - 1].strip():   # 末尾の空行の手前へ入れる
            end -= 1
        lines[end:end] = entry
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="契約の起票時の値を分岐の起点で測り直す")
    ap.add_argument("task_id")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--ack-sections", default="")
    ap.add_argument("--base", default="origin/phase0")
    ap.add_argument("--note", default="")
    args = ap.parse_args(argv)
    if not TASK_ID_RE.match(args.task_id):
        print(f"restamp: 識別子の形式が不正: {args.task_id}", file=sys.stderr)
        return 2
    try:
        root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
        spec_path = root / "tasks" / args.task_id / "spec.yaml"
        if not spec_path.exists():
            print(f"restamp: spec.yaml が無い: {spec_path}", file=sys.stderr)
            return 2
        try:
            start = git(root, "merge-base", "HEAD", args.base).strip()
        except Refused as exc:
            raise Refused(4, f"{args.base} との起点を求められない（先に git fetch origin）: {exc}") from exc
        start_short = git(root, "rev-parse", "--short=8", start).strip()
        text = spec_path.read_text(encoding="utf-8")
        spec = yaml.safe_load(text)
        meta, contract = spec.get("meta", {}), spec.get("contract", {})
        old = {"runindex_commit": str(meta.get("created_from", {}).get("runindex_commit", "")),
               "counts": dict(meta.get("created_from", {}).get("counts", {})),
               "conventions_rev": str(contract.get("conventions_rev", ""))}
        new = measure(root, start)

        anchors = [ref.split("#", 1)[1] for ref in contract.get("inject_verbatim", []) if "#" in ref]
        old_text = conventions_at(old["conventions_rev"], root) if old["conventions_rev"] else None
        new_text = git(root, "show", f"{new['conventions_rev']}:context/conventions.md")
        if old_text is None:
            changed, changed_note = None, "比較不能（古い conventions_rev を解決できない）"
        else:
            changed = changed_injected_anchors(old_text, new_text, anchors)
            changed_note = "なし" if not changed else "、".join(changed)

        print(f"restamp: {args.task_id}（起点 {args.base} との merge-base {start_short}）")
        print(f"  runindex_commit: {old['runindex_commit']} -> {new['runindex_commit']}")
        print(f"  counts: {_counts_text(old['counts'])} -> {_counts_text(new['counts'])}")
        print(f"  conventions_rev: {old['conventions_rev']} -> {new['conventions_rev']}")
        print(f"  注入する節（{', '.join(anchors) or 'なし'}）のうち変わったもの: {changed_note}")
        if old == new:
            print("restamp: 変更なし（書き換えない）")
            return 0
        if not args.write:
            print("restamp: 表示だけ。書き換えるには --write（make では WRITE=1）")
            return 0

        if changed is None or changed:
            expected = UNCOMPARABLE if changed is None else ",".join(a.split("（")[0] for a in changed)
            given = ",".join(x.strip() for x in args.ack_sections.split(",") if x.strip())
            if given != expected:
                raise Refused(3, f"注入する節が変わっている（{changed_note}）。利用者に示して了承を得たうえで "
                                 f"--ack-sections {expected}（make では ACK_SECTIONS={expected}）を付ける")

        date = datetime.now(JST).strftime("%Y-%m-%d")
        diff = (f"meta.created_from: {{runindex_commit: {old['runindex_commit']}, counts: {_counts_text(old['counts'])}}}"
                f" -> {{runindex_commit: {new['runindex_commit']}, counts: {_counts_text(new['counts'])}}}; "
                f"contract.conventions_rev: {old['conventions_rev']} -> {new['conventions_rev']}")
        reason = (f"起点（{args.base} との merge-base {start_short}）で測って差し替えた（tools/restamp_task.py）。"
                  "runindex_commit は git log -1 -- runindex/、件数は csv.DictReader（見出し行を除く）。"
                  "conventions_rev は git log -1 -- context/conventions.md。"
                  f"注入する節のうち {old['conventions_rev']} から {new['conventions_rev']} で変わった節: {changed_note}。"
                  + (args.note or ""))
        amendment = {"date": date, "diff": diff, "reason": reason}
        new_text_spec = rewrite(text, new, amendment)

        expected_spec = copy.deepcopy(spec)
        expected_spec["meta"]["created_from"]["runindex_commit"] = new["runindex_commit"]
        expected_spec["meta"]["created_from"]["counts"] = new["counts"]
        expected_spec["contract"]["conventions_rev"] = new["conventions_rev"]
        expected_spec["meta"]["amendments"] = [*(spec["meta"].get("amendments") or []), amendment]
        parsed = yaml.safe_load(new_text_spec)
        if parsed != expected_spec:
            raise Refused(3, "書き換えた後の内容が想定と違う（書かない）")
        before = {str(f) for f in validate_l1(spec, dir_name=args.task_id)}
        after = {str(f) for f in validate_l1(parsed, dir_name=args.task_id)}
        if after - before:
            raise Refused(3, f"書き換えで L1 の指摘が増える（書かない）: {sorted(after - before)}")
        spec_path.write_text(new_text_spec, encoding="utf-8")
        print(f"restamp: 書き換えた（amendment を 1 件足した）。次: make task-validate TASK={args.task_id}")
        return 0
    except Refused as exc:
        print(f"restamp: {exc}", file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    sys.exit(main())
