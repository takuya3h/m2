#!/usr/bin/env python3
"""task_start_classify.py — 契約の開始の前に、作業ツリーの汚れを起点（`origin/phase0`）と比べて分類する。

    python3 scripts/task_start_classify.py                     # 読み取りだけ。分類を表示する
    python3 scripts/task_start_classify.py --adopt-list FILE   # task_start.sh が使う。通す経路を FILE に書く

**分類はここ一か所で行う。** `scripts/task_start.sh` も task スキルの「0. 始める」もこれを呼ぶ。
作業ツリー・索引・`.git/info/exclude` を変えない（`--adopt-list` の FILE だけを書く）。取得（fetch）もしない。
呼ぶ側が先に `git fetch origin` を済ませる。

「同じ経路」は、起点の木がその経路のファイルを追跡していることをいう。

    | 手元のファイル         | 起点の同じ経路     | 扱い                                       |
    |------------------------|--------------------|--------------------------------------------|
    | 追跡下の変更           | 問わない           | 止める                                     |
    | 無視されていない未追跡 | 在り、中身が同じ   | 汚れに数えない（通す）                     |
    | 無視されていない未追跡 | 在り、中身が違う   | 止める。経路を一覧にする                   |
    | 無視されていない未追跡 | 無い               | 止める。経路を一覧にする                   |
    | 無視された未追跡       | 在り、中身が同じ   | 通す                                       |
    | 無視された未追跡       | 在り、中身が違う   | 止める。経路を一覧にする（黙った上書きを防ぐ） |
    | 無視された未追跡       | 無い               | 触れない（数えない）                       |

無視されたファイルは数が多い（仮想環境など）ため全数を列挙しない。起点の木の経路から索引の経路を引き、
手元に在るものだけを中身で比べる。**「無視された未追跡・起点に無い」は列挙しないので件数を出さない。**

中身は、git が切り替えで書く内容と比べる。通常のファイルは `git cat-file --filters <起点>:<経路>`
（属性による変換を経た内容）、シンボリックリンクはリンク先の文字列。手元がディレクトリなどで比べられないものは
「違う」に数える（黙って上書きされうる側へ倒さない）。

出所: 契約 T-2026-10-21-ops-taskstart-resume-folds-val（SPEC §5.1）

**`--auto`（task-start の `--auto`、make の `AUTO=1`）を付けたときだけ**、利用者の決定（2026-12-08、
T-2026-12-08-task-start-defaults-gpu-hold §2.3）の二つの分類を、止めずに task-start が処理する対象にする。
付けなければ上の表のとおりで、出力も変わらない。

    | 手元のファイル（分類）                     | `--auto` のときの扱い                                   |
    |--------------------------------------------|---------------------------------------------------------|
    | 無視されていない未追跡・起点に無い         | 無視の一覧（.git/info/exclude）に足す行を決める         |
    | 追跡下の変更（禁止領域の外）               | task-start が `git stash` で退避する                    |
    | 追跡下の変更（experiments/ data/ runindex/）| 止める                                                  |
    | 中身が違う未追跡・中身が違う無視されたもの | 止める                                                  |

止める分類が一件でもあれば、自動の対象も処理しない（全体を止める）。足す行は直近の親フォルダ単位（`/a/b/`）で、
そのフォルダの下に起点の経路が在るとき（と最上位のファイル）はファイル単位（`/a/b/f`）にする。
**行の範囲に起点の経路と `tasks/<task_id>/` を含めない。** 作れなければその経路を止める理由にする。
決めた行と退避の要否は `--auto-plan FILE` に書く（task_start.sh が読む）。

`--check-outputs TASK_ID --lines-file FILE` は、取り込んだ契約の `outputs.destination` と `contract.allow_write` が
足した行の範囲と重ならないかを確かめる（取り込む前は契約の中身が分からないため、取り込みの後に task-start が呼ぶ）。

終了コード:
    0  通す（最後の行が `[task-start] 分類: 通す`、`--auto` では `[task-start] 分類: 自動で処理して通す` もある）
    3  止める（最後の行が `[task-start] 分類: 止める`。task_start.sh の 3 と同じく前提の不足）
    4  git の照会に失敗した
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

DEFAULT_BASE = "origin/phase0"
PREFIX = "[task-start]"

# 表示の順と名前。止める分類は経路を一覧にする。
TRACKED = "追跡下の変更"
UNTRACKED_SAME = "未追跡・起点に在り中身が同じ"
UNTRACKED_DIFF = "未追跡・起点に在り中身が違う"
UNTRACKED_ABSENT = "未追跡・起点に無い"
IGNORED_SAME = "無視・起点に在り中身が同じ"
IGNORED_DIFF = "無視・起点に在り中身が違う"
IGNORED_ABSENT = "無視・起点に無い"
STOP_CLASSES = (TRACKED, UNTRACKED_DIFF, UNTRACKED_ABSENT, IGNORED_DIFF)
PASS_CLASSES = (UNTRACKED_SAME, IGNORED_SAME)

# --auto のときの分け方。禁止領域は手順書の「禁止領域に属するか」と同じ接頭辞。
FORBIDDEN_PREFIXES = ("experiments/", "data/", "runindex/")
TRACKED_FORBIDDEN = "追跡下の変更（禁止領域）"
AUTO_STASH = "追跡下の変更（退避）"
AUTO_EXCLUDE = "未追跡・起点に無い（無視の一覧へ）"
AUTO_STOP_CLASSES = (TRACKED_FORBIDDEN, UNTRACKED_DIFF, IGNORED_DIFF)
NO_LINE = "未追跡・起点に無い（無視の行を作れない）"


class GitError(RuntimeError):
    pass


def _git(*args: str, input_bytes: bytes | None = None) -> bytes:
    proc = subprocess.run(["git", *args], input=input_bytes, capture_output=True)
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {proc.stderr.decode(errors='replace').strip()}")
    return proc.stdout


def _nul_split(raw: bytes) -> list[str]:
    return [p for p in raw.decode("utf-8", "surrogateescape").split("\0") if p]


def base_tree(base: str) -> dict[str, str]:
    """起点の木の {経路: mode}。"""
    tree: dict[str, str] = {}
    for entry in _nul_split(_git("ls-tree", "-r", "-z", "--full-tree", base)):
        meta, path = entry.split("\t", 1)
        tree[path] = meta.split(" ", 1)[0]
    return tree


def same_content(base: str, path: str, mode: str) -> bool:
    """手元の `path` が、切り替えで git が書く内容と同じか。"""
    if os.path.islink(path):
        if mode != "120000":
            return False
        target = os.fsencode(os.readlink(path))
        return target == _git("cat-file", "blob", f"{base}:{path}")
    if not os.path.isfile(path) or mode not in ("100644", "100755"):
        return False
    with open(path, "rb") as f:
        local = f.read()
    return local == _git("cat-file", "--filters", f"{base}:{path}")


def classify(base: str) -> dict[str, list[str]]:
    """分類ごとの経路の一覧を返す。**作業ツリー・索引を変えない。**"""
    tree = base_tree(base)
    result: dict[str, list[str]] = {name: [] for name in (*STOP_CLASSES, *PASS_CLASSES)}

    result[TRACKED] = [
        line for line in _git("status", "--porcelain", "--untracked-files=no").decode("utf-8", "replace").splitlines()
        if line.strip()
    ]

    untracked = _nul_split(_git("ls-files", "-z", "--others", "--exclude-standard"))
    for path in untracked:
        if path not in tree:
            result[UNTRACKED_ABSENT].append(path)
        elif same_content(base, path, tree[path]):
            result[UNTRACKED_SAME].append(path)
        else:
            result[UNTRACKED_DIFF].append(path)

    # 無視されたものは列挙しない。起点の木 − 索引 − 無視されていない未追跡 のうち手元に在るものだけ。
    index = set(_nul_split(_git("ls-files", "-z")))
    seen = set(untracked)
    for path in sorted(p for p in tree if p not in index and p not in seen and os.path.lexists(p)):
        if same_content(base, path, tree[path]):
            result[IGNORED_SAME].append(path)
        else:
            result[IGNORED_DIFF].append(path)
    return result


def report(base: str, result: dict[str, list[str]]) -> bool:
    """分類を表示し、通すなら True。経路は出すが中身は出さない。"""
    head = _git("rev-parse", "--short", base).decode().strip()
    stop = any(result[name] for name in STOP_CLASSES)
    print(f"{PREFIX} 分類（比較先 {base} {head}）")
    for name in (TRACKED, UNTRACKED_SAME, UNTRACKED_DIFF, UNTRACKED_ABSENT, IGNORED_SAME, IGNORED_DIFF):
        note = "（通す）" if name in PASS_CLASSES else ""
        print(f"{PREFIX}   {name}: {len(result[name])} 件{note}")
    print(f"{PREFIX}   {IGNORED_ABSENT}: 数えない（触れない）")
    if not stop:
        print(f"{PREFIX} 分類: 通す")
        return True
    for name in STOP_CLASSES:
        for path in result[name]:
            print(f"{PREFIX}   止めた理由 [{name}] {path}")
    print(f"{PREFIX} 起点に無いと分類で確かめた経路は、repo の外への退避か、無視の一覧（.git/info/exclude）への"
          "親フォルダ単位の追記で切り替えから外せる（そのフォルダに自分の契約の出力が入らないことを先に確かめる）。"
          "起点に在る経路は無視の一覧で隠さない（中身が違うと切り替えで黙って上書きされる）")
    print(f"{PREFIX} .gitignore の ! 行が追跡へ戻すファイル（experiments/analysis/**/*.py、logs/eval_meta_*.json など）は、"
          "無視の一覧にファイル単位で書いても .gitignore が優先されて効かない")
    print(f"{PREFIX} 同期で届いた他の契約のファイルなら、根本の対処は .stglobalignore の「git が追跡へ戻すファイル」の除外である")
    print(f"{PREFIX} 分類: 止める")
    return False


def tracked_changes() -> list[tuple[str, list[str]]]:
    """追跡下の変更を (表示の行, 関わる経路) で返す。改名と複写は新旧の二つの経路を持つ。"""
    entries = _nul_split(_git("status", "--porcelain=v1", "-z", "--untracked-files=no"))
    changes: list[tuple[str, list[str]]] = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        code, path = entry[:2], entry[3:]
        paths = [path]
        if code[0] in "RC":  # 改名・複写は次の要素が元の経路
            i += 1
            paths.append(entries[i])
        changes.append((f"{code} {' <- '.join(paths)}", paths))
        i += 1
    return changes


def _forbidden(path: str) -> bool:
    return path.startswith(FORBIDDEN_PREFIXES)


def _escape(path: str) -> str:
    """無視の一覧の一行として、経路をそのまま一致させる形にする（glob の文字と末尾の空白を逃がす）。"""
    out = "".join("\\" + ch if ch in "\\*?[" else ch for ch in path)
    stripped = out.rstrip(" ")
    return stripped + "\\ " * (len(out) - len(stripped))


def _overlap(a: str, b: str) -> bool:
    """二つの経路の範囲が重なるか。接頭辞の文字列で両向きに比べる（保守的に重なりへ倒す）。"""
    a, b = a.rstrip("/"), b.rstrip("/")
    return a.startswith(b) or b.startswith(a)


def _base_dirs(tree: dict[str, str]) -> set[str]:
    """起点の木が何かを追跡しているフォルダの集合（祖先をすべて含む）。"""
    dirs: set[str] = set()
    for path in tree:
        parts = path.split("/")[:-1]
        for n in range(1, len(parts) + 1):
            dirs.add("/".join(parts[:n]))
    return dirs


def exclude_line(path: str, tree: dict[str, str], base_dirs: set[str], protected: list[str]) -> tuple[dict | None, str]:
    """起点に無い未追跡 `path` を無視する一行を決める。作れなければ (None, 理由)。"""
    if "\n" in path or "\r" in path:
        return None, "経路に改行を含む"
    rel = path.rstrip("/")
    parent = rel.rsplit("/", 1)[0] if "/" in rel else ""
    if (parent and parent not in base_dirs and parent not in tree
            and not any(_overlap(parent, p) for p in protected)):
        return {"pattern": f"/{_escape(parent)}/", "range": parent, "dir": True}, ""
    if rel in tree or rel in base_dirs:
        return None, "その経路が起点で追跡されている"
    if any(_overlap(rel, p) for p in protected):
        return None, f"契約の出力先（{', '.join(protected)}）と重なる"
    suffix = "/" if path.endswith("/") else ""
    return {"pattern": f"/{_escape(rel)}{suffix}", "range": rel, "dir": bool(suffix)}, ""


def auto_plan(base: str, result: dict[str, list[str]], task_id: str | None) -> dict:
    """--auto の分け方と、task-start が行う処理（退避と無視の行）を決める。**何も変えない。**"""
    tree = base_tree(base)
    base_dirs = _base_dirs(tree)
    protected = [f"tasks/{task_id}"] if task_id else []
    stop: list[tuple[str, str]] = []
    stash: list[str] = []
    for line, paths in tracked_changes():
        if any(_forbidden(p) for p in paths):
            stop.append((TRACKED_FORBIDDEN, line))
        else:
            stash.append(line)
    stop += [(UNTRACKED_DIFF, p) for p in result[UNTRACKED_DIFF]]
    stop += [(IGNORED_DIFF, p) for p in result[IGNORED_DIFF]]
    lines: dict[str, dict] = {}
    for path in result[UNTRACKED_ABSENT]:
        line, reason = exclude_line(path, tree, base_dirs, protected)
        if line is None:
            stop.append((NO_LINE, f"{path}（{reason}）"))
            continue
        lines.setdefault(line["pattern"], {**line, "paths": []})["paths"].append(path)
    # 別の行のフォルダの内側にある行は落とす（重ねて書かない）
    dirs = [v["range"] for v in lines.values() if v["dir"]]
    exclude = [v for v in lines.values()
               if not any(v["range"] != d and v["range"].startswith(d + "/") for d in dirs)]
    return {"stop": stop, "stash": stash, "exclude": sorted(exclude, key=lambda v: v["pattern"])}


def report_auto(base: str, result: dict[str, list[str]], plan: dict) -> str:
    """--auto の分類を表示し、'pass'・'auto'・'stop' のどれかを返す。経路は出すが中身は出さない。"""
    head = _git("rev-parse", "--short", base).decode().strip()
    n_forbidden = sum(1 for cls, _ in plan["stop"] if cls == TRACKED_FORBIDDEN)
    print(f"{PREFIX} 分類（比較先 {base} {head}、自動の処理あり）")
    print(f"{PREFIX}   {TRACKED}: {len(plan['stash']) + n_forbidden} 件（うち禁止領域の下 {n_forbidden} 件）")
    for name in (UNTRACKED_SAME, UNTRACKED_DIFF, UNTRACKED_ABSENT, IGNORED_SAME, IGNORED_DIFF):
        note = "（通す）" if name in PASS_CLASSES else ""
        print(f"{PREFIX}   {name}: {len(result[name])} 件{note}")
    print(f"{PREFIX}   {IGNORED_ABSENT}: 数えない（触れない）")
    auto = [(AUTO_STASH, line) for line in plan["stash"]]
    auto += [(AUTO_EXCLUDE, f"{p} -> {v['pattern']}") for v in plan["exclude"] for p in v["paths"]]
    if plan["stop"]:
        for name, item in plan["stop"]:
            print(f"{PREFIX}   止めた理由 [{name}] {item}")
        for name, item in auto:
            print(f"{PREFIX}   自動の対象（止めるので処理しない） [{name}] {item}")
        print(f"{PREFIX} 禁止領域の下の追跡下の変更、中身が違う未追跡・無視されたもの、無視の行を作れない経路は自動で処理しない"
              "（同期処理が他の台へ伝えうる・切り替えで黙って上書きされうる）")
        print(f"{PREFIX} 分類: 止める")
        return "stop"
    if not auto:
        print(f"{PREFIX} 分類: 通す")
        return "pass"
    for name, item in auto:
        print(f"{PREFIX}   自動で処理する [{name}] {item}")
    print(f"{PREFIX} 分類: 自動で処理して通す")
    return "auto"


def check_outputs(task_id: str, plan: dict) -> list[str]:
    """取り込んだ契約の出力先と、足した無視の行の範囲が重なる組を返す（空なら重ならない）。"""
    import yaml  # 取り込みの後だけ使う。仮想環境の python で動く

    with open(os.path.join("tasks", task_id, "spec.yaml"), encoding="utf-8") as f:
        spec = yaml.safe_load(f) or {}
    areas = [f"tasks/{task_id}"]
    dest = (spec.get("outputs") or {}).get("destination")
    if isinstance(dest, str) and dest.strip():
        areas.append(dest.strip())
    areas += [str(a) for a in ((spec.get("contract") or {}).get("allow_write") or [])]
    return [f"{v['pattern']} と {a}" for v in plan["exclude"] for a in areas if _overlap(v["range"], a)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="契約の開始の前に作業ツリーの汚れを起点と比べて分類する（読み取りだけ）")
    parser.add_argument("--base", default=DEFAULT_BASE, help=f"比べる起点（既定 {DEFAULT_BASE}）")
    parser.add_argument("--adopt-list", help="通す経路（中身が同じ未追跡と無視されたもの）を NUL 区切りで書くファイル")
    parser.add_argument("--auto", action="store_true",
                        help="起点に無い未追跡と禁止領域の外の追跡下の変更を、止めずに task-start の処理の対象にする")
    parser.add_argument("--task-id", help="--auto で、無視の行の範囲から外す契約（tasks/<task_id>/）")
    parser.add_argument("--auto-plan", help="--auto で、task-start が行う処理（退避と無視の行）を JSON で書くファイル")
    parser.add_argument("--check-outputs", metavar="TASK_ID",
                        help="取り込んだ契約の出力先が --auto-plan の無視の行と重ならないかを確かめる")
    args = parser.parse_args(argv)
    try:
        os.chdir(_git("rev-parse", "--show-toplevel").decode().strip())
        if args.check_outputs:
            with open(args.auto_plan, encoding="utf-8") as f:
                clashes = check_outputs(args.check_outputs, json.load(f))
            for clash in clashes:
                print(f"{PREFIX} 足した無視の行が契約の出力先と重なる: {clash}")
            return 3 if clashes else 0
        result = classify(args.base)
        if args.auto:
            plan = auto_plan(args.base, result, args.task_id)
            outcome = report_auto(args.base, result, plan)
            passed = outcome != "stop"
            if outcome == "auto" and args.auto_plan:
                with open(args.auto_plan, "w", encoding="utf-8") as f:
                    json.dump({"stash": plan["stash"], "exclude": plan["exclude"]}, f, ensure_ascii=False)
        else:
            passed = report(args.base, result)
    except GitError as exc:
        print(f"{PREFIX} 分類のための git の照会に失敗しました: {exc}", file=sys.stderr)
        return 4
    if passed and args.adopt_list:
        adopt = result[UNTRACKED_SAME] + result[IGNORED_SAME]
        with open(args.adopt_list, "wb") as f:
            f.write(b"".join(os.fsencode(p) + b"\0" for p in adopt))
    return 0 if passed else 3


if __name__ == "__main__":
    sys.exit(main())
