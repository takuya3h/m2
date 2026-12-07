"""同期（.stglobalignore）と git（.gitignore）が同じファイルを運ばないことの試験。

同期してよいのは git が無視するものだけである。git が追跡へ戻すファイルを同期でも運ぶと、
別の台で統合前の契約の同じファイルが全台へ未追跡（??）として届き、task-start の分類と
forbidden-check を止める（2026-12-07 実測: bengio 70 件・ilya 81 件）。

照合器は Syncthing の模型である。各行を `p`・`p/**`・`**/p`・`**/p/**` の 4 つへ展開し
（先頭が `/` の行は前の 2 つだけ）、先に一致した行が勝つ。対応しない書き方は例外にして止める。
git 側は、隔離した repo に .gitignore だけを写して `git check-ignore --no-index` で判定する
（手元の `.git/info/exclude` に左右されないため）。
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
STGLOBALIGNORE = REPO_ROOT / ".stglobalignore"
GITIGNORE = REPO_ROOT / ".gitignore"

# 「同期対象の行」から試しの経路を作るときに子として当てはめるファイル名
CHILD_NAMES = ("a.py", "config.yaml", "metrics.json", "x.json", "notes.md", "README.md",
               "20261207_memo.md", "20260528_225228.log.json", "history.json")
# `**/` を具体化する文脈（git がディレクトリごと無視する場所と、そうでない場所の両方）
CONTEXTS = ("", "p1/", "p1/p2/", "p1/logs/", "p1/checkpoints/", "p1/predictions/",
            "p1/visualizations/", "p1/20260525_155843/", "analysis/p1/tools/",
            "g2_main_x/runs/r1/predictions/")


# ---------------------------------------------------------------- 照合器（Syncthing の模型）

def _glob_to_regex(glob: str) -> str:
    out = []
    i = 0
    while i < len(glob):
        ch = glob[i]
        if glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif ch == "*":
            out.append("[^/]*")
            i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        elif ch == "[":
            end = glob.index("]", i)
            out.append(glob[i:end + 1])
            i = end + 1
        else:
            out.append(re.escape(ch))
            i += 1
    return "".join(out)


def parse_rules(text: str) -> list[tuple[bool, str, re.Pattern]]:
    """(同期するか, 元の行, 正規表現) の並び。"""
    rules = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        if line.startswith(("(?", "#include")):
            raise ValueError(f"照合器が対応しない書き方: {line}")
        include = line.startswith("!")
        pattern = line[1:] if include else line
        if pattern.startswith("/"):
            body = _glob_to_regex(pattern[1:])
            regex = rf"^{body}(?:/.*)?$"
        else:
            body = _glob_to_regex(pattern)
            regex = rf"^(?:.*/)?{body}(?:/.*)?$"
        rules.append((include, line, re.compile(regex)))
    return rules


def first_match(rules, path: str) -> tuple[bool, str | None]:
    for include, line, regex in rules:
        if regex.match(path):
            return include, line
    return True, None  # どの行にも当たらなければ Syncthing は同期する


def synced(rules, path: str) -> bool:
    return first_match(rules, path)[0]


RULES = parse_rules(STGLOBALIGNORE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- git の判定（隔離した repo）

@pytest.fixture(scope="module")
def isolated_repo(tmp_path_factory) -> Path:
    repo = tmp_path_factory.mktemp("gitignore_only")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / ".gitignore").write_text(GITIGNORE.read_text(encoding="utf-8"), encoding="utf-8")
    return repo


def git_ignored(repo: Path, paths: list[str]) -> set[str]:
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin"],
        cwd=repo, input="\n".join(paths) + "\n", capture_output=True, text=True, check=False,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr)
    return set(result.stdout.splitlines())


def git_last_match(repo: Path, paths: list[str]) -> dict[str, str]:
    """経路ごとに最後に一致した .gitignore の行（`!` を含む）。"""
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin", "-v", "-n"],
        cwd=repo, input="\n".join(paths) + "\n", capture_output=True, text=True, check=False,
    )
    out = {}
    for line in result.stdout.splitlines():
        source, path = line.split("\t", 1)
        pattern = source.split(":", 2)[2] if source.count(":") >= 2 else ""
        out[path] = pattern
    return out


# ---------------------------------------------------------------- 試しの経路

def _concretize(glob: str) -> str:
    """glob の `*` などを具体的な文字にする（`**/` は文脈で置き換える前提）。"""
    text = re.sub(r"\[[^\]]*\]", "2", glob)
    return text.replace("*", "x").replace("?", "x")


def _expand_contexts(glob: str) -> list[str]:
    if "**/" not in glob:
        return [_concretize(glob)]
    head, tail = glob.split("**/", 1)
    return [_concretize(head) + ctx + _concretize(tail) for ctx in CONTEXTS]


def gitignore_file_reincludes() -> list[str]:
    """.gitignore の `experiments/`・`data/` の、ファイルを追跡へ戻す `!` 行。"""
    lines = []
    for raw in GITIGNORE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("!") and line[1:].startswith(("experiments/", "data/")) and not line.endswith("/"):
            lines.append(line[1:])
    return lines


def probes_from_gitignore() -> list[str]:
    return [p for line in gitignore_file_reincludes() for p in _expand_contexts(line)]


def probes_from_includes(rules=None) -> tuple[list[str], set[str]]:
    """(試しの経路, そのうち同期の行そのものから作った経路)。

    同期の行そのもの（例 `data/raw`、`experiments/p1/checkpoints`）は実物ではディレクトリのことが多い。
    git はディレクトリとファイルを区別して判定するので、これらは末尾に `/` を付けた形でも問う。
    """
    probes, bases = [], set()
    for include, line, _ in rules if rules is not None else RULES:
        if not include or line == "**":
            continue
        pattern = line[1:].lstrip("/")
        for base in _expand_contexts(pattern):
            probes.append(base)
            bases.add(base)
            probes.extend(f"{base}/{name}" for name in CHILD_NAMES)
    return probes, bases


# ---------------------------------------------------------------- 試験

def test_matcher_positive_controls():
    """照合器が働いていることの陽性対照（常に同じ答えを返す壊れ方と区別する）。"""
    assert synced(RULES, "experiments/a/r/logs/history.json")
    assert synced(RULES, "experiments/a/r/checkpoints/e.pth")
    assert synced(RULES, "experiments/analysis/x/visualizations/a.py")
    assert synced(RULES, "experiments/x/visualizations/config.yaml")
    assert synced(RULES, "experiments/x/checkpoints/last_checkpoint")
    assert not synced(RULES, "experiments/analysis/x.py")
    assert synced(RULES, "experiments/x/20260525_155843/vis_data/config.py")
    assert not synced(RULES, ".git/config")
    assert not synced(RULES, "src/egosurgery/x.py")
    assert not synced(RULES, "experiments/analysis/x/tools/a.py")
    assert not synced(RULES, "experiments/x/logs/eval_meta_val.json")
    assert not synced(RULES, "experiments/g2_main_x/runs/r1/predictions/val_preds.json")
    assert not synced(RULES, ".sync-pause")


def test_unsupported_syntax_is_rejected():
    with pytest.raises(ValueError):
        parse_rules("(?d)foo\n")


def test_each_gitignore_reinclude_is_effective_somewhere(isolated_repo):
    """git 側の陽性対照: 各 `!` 行が、試しの経路のどれかで実際に追跡へ戻している。"""
    for line in gitignore_file_reincludes():
        paths = _expand_contexts(line)
        last = git_last_match(isolated_repo, paths)
        assert any(last.get(p) == f"!{line}" for p in paths), f"{line} が効く経路を作れない: {paths}"


def _violations(rules, repo: Path) -> list[str]:
    include_probes, bases = probes_from_includes(rules)
    paths = sorted(set(probes_from_gitignore()) | set(include_probes))
    ignored = git_ignored(repo, paths + [f"{b}/" for b in bases])
    bad = []
    for p in paths:
        include, line = first_match(rules, p)
        as_dir_ok = p in bases and f"{p}/" in ignored
        if include and p not in ignored and not as_dir_ok:
            bad.append(f"{p}  ← 同期の行 {line}（git は無視しない）")
    return bad


def test_synced_paths_are_ignored_by_git(isolated_repo):
    """不変条件: 同期対象になる経路は git が無視する。"""
    bad = _violations(RULES, isolated_repo)
    assert not bad, "同期と git が同じファイルを運ぶ:\n" + "\n".join(bad[:40])


def test_mutation_without_tier2_excludes_breaks_invariant(isolated_repo):
    """変異の対照: 2 段目の除外を外すと試験が落ちる（試験が空振りでないこと）。"""
    text = STGLOBALIGNORE.read_text(encoding="utf-8")
    start = text.index("// --- 2 段目")
    end = text.index("// --- 同期対象 3 段目")
    mutated = parse_rules(text[:start] + text[end:])
    assert _violations(mutated, isolated_repo)


def test_no_tracked_file_is_synced():
    """git が追跡しているファイルを同期が運ばない（2026-12-07 の前は 598 件）。"""
    tracked = subprocess.run(["git", "ls-files"], cwd=REPO_ROOT, capture_output=True, text=True,
                             check=True).stdout.splitlines()
    bad = [p for p in tracked if p and synced(RULES, p)]
    assert not bad, "追跡しているのに同期も運ぶ:\n" + "\n".join(bad[:40])
