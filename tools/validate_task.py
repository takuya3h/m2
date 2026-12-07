#!/usr/bin/env python3
"""TASK 契約 (tasks/<task_id>/spec.yaml) の検証。

L1: 静的検証（repo 状態に非依存）
L2: 参照解決（runindex に依存）

L3（実行直前）は /task skill 側で行う。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = REPO_ROOT / "tasks" / "_schema" / "spec.schema.json"
# 完了報告の構造化された対。契約と違い、起票直後には存在しない。
RESULT_SCHEMA_PATH = REPO_ROOT / "tasks" / "_schema" / "result.schema.json"
# 旧様式の報告を現行 schema の検査から外す一覧（ディレクトリ名の完全一致）。
LEGACY_EXCLUSIONS_PATH = REPO_ROOT / "tasks" / "_schema" / "result_legacy_exclusions.yaml"
TASKS_DIR = REPO_ROOT / "tasks"
EXPERIMENTS_CSV = REPO_ROOT / "runindex" / "experiments.csv"
CONVENTIONS_PATH = REPO_ROOT / "context" / "conventions.md"
COL_EXPERIMENT_ID = "experiment_id"
COL_GROUP = "group"
COL_N_SEEDS = "n_seeds"
COL_SIGMA_SOURCE = "sigma_source"
COL_DELTA_SIGMA_SOURCE = "delta_sigma_source"
_ANCHOR_RE = re.compile(r'<a id="([a-z0-9_]+)"></a>')
_SIGMA_DEFAULT_RE = re.compile(
    r"series:\s*(\w+).*?sigma_source:\s*(\w+).*?delta_sigma_source:\s*(\w+)", re.S
)

_NUMBER_RE = re.compile(r"(?<![\w.-])(\d+\.\d+|\d{4,})(?![\w.-])")
_ALLOW_NUMBER_PATHS = {
    "meta.created_at",
    "meta.created_from.runindex_commit",
    "meta.created_from.counts.index",
    "meta.created_from.counts.experiments",
    "meta.created_from.counts.verdicts",
    "contract.conventions_rev",
}
_NUMBER_SCAN_PATHS = ("intent.", "inputs.denominator.", "prereg.")
# 🔴 終端は $ ではなく \Z を使い、照合は fullmatch で行う。
#    Python の $ は**文字列末尾の改行の直前にも一致する**ため、$ と match の組み合わせは
#    改行を含む値を通してしまう（fetch_task.py で実際に悪用可能な欠陥として見つかった形）。
#    ここは内部の経路文字列を見る箇所だが、書き方を検証系全体で揃える。
_PIPE_STRICT_PATHS = (
    re.compile(r"meta\.title\Z"),
    re.compile(r"intent\.(question|decision_at_stake|hypothesis)\Z"),
    re.compile(r"plan\.phases\.\d+\.name\Z"),
    re.compile(r"plan\.gates\.\d+\.check\Z"),
    re.compile(r"outputs\.acceptance\.\d+\Z"),
)
_WARN_CHECKS = {"L1-3W"}

# 完了判定の表の見出しと、陽性対照の欄の名。様式の版 2 以降で欄を必須にする。
# 🔴 先頭に空白を許してはならない。字下げされた行は markdown の code block であり、
#    契約は新しい欄の書き方を字下げした例示として載せる。`^\s*\|` と書くと**例示の表を
#    本物の完了判定表と誤認し、本物を一度も検査しない**（本契約の SPEC.md で実際に起きた）。
_ACCEPTANCE_HEADER = re.compile(r"^\|\s*#\s*\|\s*判定\s*\|")
POSITIVE_CONTROL_COLUMN = "空振りでないことの確認"


def _is_pipe_strict(path: str) -> bool:
    return any(pattern.fullmatch(path) for pattern in _PIPE_STRICT_PATHS)


@dataclass(frozen=True)
class Finding:
    check: str
    path: str
    message: str

    def __str__(self) -> str:
        return f"[{self.check}] {self.path}: {self.message}"


def _walk_strings(node: Any, prefix: str = "") -> Iterable[tuple[str, str]]:
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk_strings(value, f"{prefix}{key}.")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _walk_strings(value, f"{prefix}{i}.")
    elif isinstance(node, str):
        yield prefix.rstrip("."), node


def _load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_l1(spec: dict, dir_name: str) -> list[Finding]:
    findings: list[Finding] = []

    try:
        from jsonschema import Draft202012Validator
    except ImportError:  # pragma: no cover
        raise SystemExit("jsonschema が必要です: pip install 'jsonschema>=4'")
    validator = Draft202012Validator(_load_schema())
    for err in sorted(validator.iter_errors(spec), key=lambda e: list(e.path)):
        path = ".".join(str(p) for p in err.path) or "(root)"
        findings.append(Finding("L1-1", path, err.message))

    task_id = spec.get("meta", {}).get("task_id")
    if task_id != dir_name:
        findings.append(
            Finding("L1-2", "meta.task_id", f"ディレクトリ名 {dir_name} と一致しません")
        )

    for path, value in _walk_strings(spec):
        if chr(124) not in value:
            continue
        if _is_pipe_strict(path):
            findings.append(
                Finding("L1-3", path, "表へ流れるフィールドに区切り文字を含みます")
            )
        else:
            findings.append(
                Finding("L1-3W", path, "区切り文字を含みます。表へ引用する際は注意してください")
            )

    denom = spec.get("inputs", {}).get("denominator")
    if isinstance(denom, dict):
        ref = denom.get("ref", "")
        # 実験の識別子の**完全形**を受ける。段だけの二区画では基準点が一意に定まらない
        # （群と段の組が一意でない組が実測で 6 件・41 行あり、最多の組は候補が 10 件ある）。
        if not re.fullmatch(
            r"exp:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[A-Za-z0-9_.-]+"
            r"(?:~[A-Za-z0-9_.-]+|#[A-Za-z0-9_.-]+)?",
            ref,
        ):
            findings.append(
                Finding(
                    "L1-4",
                    "inputs.denominator.ref",
                    "exp:<experiments.csv の experiment_id 列の完全形> が必要です"
                    "（例 exp:phase1/s4_phase_baseline/frozen_tecno_phase_baseline@val~relation_detr_seed42）",
                )
            )
    frozen = spec.get("inputs", {}).get("frozen_source")
    if isinstance(frozen, dict):
        ref = frozen.get("ref", "")
        if not re.fullmatch(r"run:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", ref):
            findings.append(
                Finding("L1-4", "inputs.frozen_source.ref", "run:<group>/<run_name> の形式が必要です")
            )

    findings.extend(_check_gate_order(spec))

    if spec.get("contract", {}).get("verbatim_forbidden") is True:
        for path, value in _walk_strings(spec):
            if path in _ALLOW_NUMBER_PATHS or not path.startswith(_NUMBER_SCAN_PATHS):
                continue
            hit = _NUMBER_RE.search(value)
            if hit:
                findings.append(
                    Finding(
                        "L1-5",
                        path,
                        f"数値リテラル {hit.group(0)} が直書きされています。参照で書いてください",
                    )
                )
    return findings


def _check_gate_order(spec: dict) -> list[Finding]:
    """L1-10. ゲートの `after` が実在し、ゲートの並びがフェーズの並びと同じ順である。

    裏付け: `T-2026-09-19-p13-skip-and-enum` の issuer_defects #3。ゲート G1 が
    `after=B` で、それを測るフェーズ C より前に置かれていた。**字面どおり評価すると
    未測定の値を書くことになり** `governance.integrity` の `unknown_if_unmeasured`
    と衝突する。実在しない `after` は、そのゲートがどこでも評価されないことを意味する。

    同じフェーズの直後に複数のゲートを置くことは許す（並びが戻る場合だけを咎める）。
    """
    plan = spec.get("plan") or {}
    phase_ids = [
        str(phase.get("id"))
        for phase in (plan.get("phases") or [])
        if isinstance(phase, dict) and phase.get("id") is not None
    ]
    if not phase_ids:
        return []

    findings: list[Finding] = []
    positions: list[tuple[int, int]] = []
    for index, gate in enumerate(plan.get("gates") or []):
        if not isinstance(gate, dict):
            continue
        after = str(gate.get("after", ""))
        if after not in phase_ids:
            findings.append(
                Finding(
                    "L1-10",
                    f"plan.gates.{index}.after",
                    f"phases に無いフェーズ {after or '(空)'} を指しています"
                    f"（実在するのは {', '.join(phase_ids)}）。このゲートは評価されません",
                )
            )
            continue
        positions.append((index, phase_ids.index(after)))

    for (_, previous), (index, current) in zip(positions, positions[1:]):
        if current < previous:
            findings.append(
                Finding(
                    "L1-10",
                    f"plan.gates.{index}.after",
                    "gates の並びが phases の並びと同じ順ではありません。"
                    "前のゲートより前のフェーズを指しています",
                )
            )
    return findings


def _load_result_schema() -> dict:
    return json.loads(RESULT_SCHEMA_PATH.read_text(encoding="utf-8"))


def load_result(task_dir: Path) -> dict | None:
    """完了報告の対を読む。**無い場合は None**（起票直後には存在しない）。"""
    path = task_dir / "result.yaml"
    if not path.exists():
        return None
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_legacy_result_exclusions(path: Path | None = None) -> dict[str, str]:
    """旧様式として報告の様式検査から外す契約。`{ディレクトリ名: 理由}`。

    **照合は呼び出し側が辞書の完全一致で行う。** 部分一致にすると関係ない契約まで免除する。
    """
    path = path or LEGACY_EXCLUSIONS_PATH
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {
        str(row["task_id"]): " ".join(str(row.get("reason", "")).split())
        for row in data.get("legacy_result_format") or []
    }


def validate_result(result: dict, dir_name: str) -> list[Finding]:
    """完了報告の対を検査する。**散文からは何も読まない。**

    対が存在するときだけ呼ぶ。呼び出し側が有無を判断する。
    """
    findings: list[Finding] = []

    try:
        from jsonschema import Draft202012Validator
    except ImportError:  # pragma: no cover
        raise SystemExit("jsonschema が必要です: pip install 'jsonschema>=4'")
    validator = Draft202012Validator(_load_result_schema())
    for err in sorted(validator.iter_errors(result), key=lambda e: list(e.path)):
        path = "result.yaml:" + (".".join(str(p) for p in err.path) or "(root)")
        findings.append(Finding("L1-6", path, err.message))

    if result.get("task_id") != dir_name:
        findings.append(
            Finding("L1-7", "result.yaml:task_id", f"ディレクトリ名 {dir_name} と一致しません")
        )

    # 部分的な達成や停止を、理由なく記録させない。
    if result.get("status") in ("partial", "stopped"):
        has_reason = bool(result.get("unknowns")) or bool(result.get("followups"))
        if not has_reason:
            findings.append(
                Finding(
                    "L1-8",
                    "result.yaml:status",
                    f"status が {result['status']} ですが理由がありません。"
                    "unknowns か followups に書いてください",
                )
            )
    return findings


def validate_spec_md(spec: dict, task_dir: Path) -> list[Finding]:
    """完了判定の表に陽性対照の欄があることを検査する（様式の版 2 以降）。

    判定が通ったことは、その判定が働いていることを意味しない。**空振りかどうかは
    判定の外から確かめるしかない。** そこで各判定に「何を入力すれば失敗するはずか」を
    書く欄を設け、空なら通さない。

    版 1 の契約には適用しない。**過去の契約を書き換えて通す方法は採らない。**
    既存 35 件はすべて版 1 であり、この検査で落ちる契約は 0 件である（実測）。

    欄に「—」と書くことは許す。適用外であることの明示は書き手の判断であり、
    **欄が見えていること自体が目的である。** 中身の妥当性はここでは判定できない。
    """
    if int(spec.get("spec_version", 1)) < 2:
        return []

    path = task_dir / "SPEC.md"
    if not path.exists():
        return [Finding("L1-9", "SPEC.md", "様式の版 2 は SPEC.md を必要とします")]

    lines = path.read_text(encoding="utf-8").splitlines()
    header_index = next(
        (i for i, line in enumerate(lines) if _ACCEPTANCE_HEADER.match(line)), None
    )
    if header_index is None:
        return [
            Finding(
                "L1-9",
                "SPEC.md",
                "完了判定の表が見つかりません（見出しは | # | 判定 | ... の形）",
            )
        ]

    header = [c.strip() for c in lines[header_index].strip().strip("|").split("|")]
    column = next((i for i, c in enumerate(header) if POSITIVE_CONTROL_COLUMN in c), None)
    if column is None:
        return [
            Finding(
                "L1-9",
                f"SPEC.md:{header_index + 1}",
                f"完了判定の表に「{POSITIVE_CONTROL_COLUMN}」の欄がありません",
            )
        ]

    findings: list[Finding] = []
    for index in range(header_index + 1, len(lines)):
        stripped = lines[index].strip()
        if not stripped.startswith("|"):
            break
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if not cells or not re.fullmatch(r"\d+", cells[0]):
            continue
        if column >= len(cells) or not cells[column]:
            findings.append(
                Finding(
                    "L1-9",
                    f"SPEC.md:{index + 1}",
                    f"判定 {cells[0]} の「{POSITIVE_CONTROL_COLUMN}」が空です",
                )
            )
    return findings


def _iter_task_dirs(only: str | None) -> list[Path]:
    dirs = [d for d in sorted(TASKS_DIR.iterdir()) if d.is_dir() and not d.name.startswith("_")]
    if only:
        dirs = [d for d in dirs if d.name == only]
        if not dirs:
            raise SystemExit(f"task が見つかりません: {only}")
    return dirs


def conventions_anchors() -> set[str]:
    if not CONVENTIONS_PATH.exists():
        return set()
    return set(_ANCHOR_RE.findall(CONVENTIONS_PATH.read_text(encoding="utf-8")))


def conventions_sigma_defaults() -> dict[str, str]:
    """conventions.md#sigma の既定値ブロックを読む。"""
    if not CONVENTIONS_PATH.exists():
        return {}
    match = _SIGMA_DEFAULT_RE.search(CONVENTIONS_PATH.read_text(encoding="utf-8"))
    if not match:
        return {}
    return {"series": match.group(1), "sigma_source": match.group(2), "delta_sigma_source": match.group(3)}


def resolve_sigma_policy(spec: dict, defaults: dict[str, str]) -> dict[str, str]:
    """明示指定をconventionsの既定より優先し、完全なdictを返す。"""
    explicit = spec.get("inputs", {}).get("sigma_policy") or {}
    resolved = dict(defaults)
    resolved.update({key: value for key, value in explicit.items() if value is not None})
    return resolved


def _origin_refs() -> list[str]:
    """refs/remotes/origin 配下の ref 名を返す。origin/HEAD は除く。"""
    out = subprocess.run(
        ["git", "for-each-ref", "--format=%(refname)", "refs/remotes/origin"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=False,
    ).stdout
    refs = [line.strip() for line in out.splitlines() if line.strip()]
    return [ref for ref in refs if not ref.endswith("/HEAD")]


def task_identity_on_refs(task_id: str) -> dict[str, list[str]]:
    """task_id を含む ref を meta.created_at 別に集める。

    戻り値は created_at をキー、その値を持つ ref のリストを値とする dict。
    ref に spec.yaml が無い場合と、解析できない場合はその ref を無視する。
    """
    spec_path = f"tasks/{task_id}/spec.yaml"
    identities: dict[str, list[str]] = {}
    for ref in _origin_refs():
        shown = subprocess.run(
            ["git", "show", f"{ref}:{spec_path}"],
            cwd=REPO_ROOT, capture_output=True, text=True, check=False,
        )
        if shown.returncode != 0:
            continue
        try:
            data = yaml.safe_load(shown.stdout) or {}
        except yaml.YAMLError:
            continue
        if not isinstance(data, dict):
            continue
        created_at = str(data.get("meta", {}).get("created_at", "") or "")
        if created_at:
            identities.setdefault(created_at, []).append(ref)
    return identities


def task_id_conflicts(task_id: str, identities: dict[str, list[str]]) -> list[str]:
    """同じ task_id が異なる meta.created_at で複数 ref に存在すれば衝突とみなす。

    squash merge や rebase merge で同一 task が複数 ref に現れるのは正常なので、
    created_at が一致する限り衝突としない。
    """
    if len(identities) <= 1:
        return []
    return [
        f"{created_at} <- {', '.join(sorted(refs))}"
        for created_at, refs in sorted(identities.items())
    ]


def _csv_rows(path: Path) -> list[dict[str, str]]:
    import csv
    with path.open(newline="", encoding="utf-8") as file_handle:
        return list(csv.DictReader(file_handle))


def validate_l2(spec: dict, *, finished: bool = False) -> list[Finding]:
    findings: list[Finding] = []
    task_id = spec.get("meta", {}).get("task_id", "")
    conflicts = task_id_conflicts(task_id, task_identity_on_refs(task_id))
    if conflicts:
        findings.append(
            Finding(
                "L2-1",
                "meta.task_id",
                "同じ task_id が異なる created_at で複数の ref に存在します: "
                + "; ".join(conflicts),
            )
        )

    anchors = conventions_anchors()
    if not anchors:
        findings.append(Finding("L2-5", "contract.inject_verbatim", "context/conventions.md が読めません"))
    for ref in spec.get("contract", {}).get("inject_verbatim", []):
        anchor = ref.split("#", 1)[1]
        if anchors and anchor not in anchors:
            findings.append(Finding("L2-5", "contract.inject_verbatim", f"アンカー {anchor} が存在しません"))

    for key, paths in (
        ("inputs.data.split_files", spec.get("inputs", {}).get("data", {}).get("split_files", [])),
        ("inputs.code.entrypoints", spec.get("inputs", {}).get("code", {}).get("entrypoints", [])),
        ("inputs.caches", spec.get("inputs", {}).get("caches", []) or []),
    ):
        for path in paths:
            if not (REPO_ROOT / path).exists():
                findings.append(Finding("L2-7", key, f"存在しません: {path}"))

    denominator = spec.get("inputs", {}).get("denominator")
    if denominator and EXPERIMENTS_CSV.exists() and COL_EXPERIMENT_ID != "UNKNOWN":
        rows = _csv_rows(EXPERIMENTS_CSV)
        # 参照は識別子の**完全形**である。群を剥ぎ取らない。剥ぎ取ると、群を先頭に含む
        # 識別子の列とは決して一致せず、L1 を通る参照が L2 で必ず落ちる（排他）。
        experiment_id = denominator["ref"].split(":", 1)[1]
        # 群の列との照合は冗長だが残す。識別子の先頭区画は実測で全件が群の列と一致する。
        # 将来ここが食い違ったときに、黙って解決するより落ちるほうがよい。
        group = experiment_id.split("/", 1)[0]
        matches = [row for row in rows if row.get(COL_EXPERIMENT_ID) == experiment_id and row.get(COL_GROUP) == group]
        if not matches:
            findings.append(Finding("L2-2", "inputs.denominator.ref", f"experiments.csv に {experiment_id} がありません"))
        else:
            row = matches[0]
            needed = denominator.get("require", {}).get("n_seeds")
            if needed and COL_N_SEEDS != "UNKNOWN":
                try:
                    actual = int(float(row.get(COL_N_SEEDS, "0") or 0))
                except ValueError:
                    actual = 0
                bound = int(needed.lstrip(">=< "))
                if actual < bound:
                    findings.append(Finding("L2-3", "inputs.denominator.require.n_seeds", f"実測 {actual} が要求 {needed} を満たしません"))
            resolved = resolve_sigma_policy(spec, conventions_sigma_defaults())
            for policy_key, column in (("sigma_source", COL_SIGMA_SOURCE), ("delta_sigma_source", COL_DELTA_SIGMA_SOURCE)):
                actual_value = row.get(column)
                resolved_value = resolved.get(policy_key)
                if actual_value and resolved_value and actual_value != resolved_value:
                    findings.append(Finding("L2-4", f"inputs.sigma_policy.{policy_key}", f"分母の実値 {actual_value} と解決値 {resolved_value} が不一致"))
    _warn_conventions_rev(spec, finished=finished)
    _warn_population_drift(spec)
    return findings


_ANCHOR_LINE_RE = re.compile(r'^<a id="([a-z0-9_]+)"></a>\s*$')
_CONVENTIONS_AT: dict[tuple[str, str], str | None] = {}


def conventions_sections(text: str) -> dict[str, str]:
    """注入の単位の節を切り出す（アンカー名 → 本文）。

    節は `<a id="X"></a>` だけの行から始まり、**その直後の自分の `## ` 見出しを含み**、次のアンカーの行か、
    自分の見出しの次の `## ` 見出しの手前で終わる。アンカーの無い `## ` 見出し（例 `## 変更履歴`）と
    その下は、どの節にも入らない。`###` の小見出しは節に含む。
    """
    sections: dict[str, str] = {}
    current: str | None = None
    seen_heading = False
    lines: list[str] = []
    for line in text.splitlines():
        match = _ANCHOR_LINE_RE.match(line)
        if match:
            if current is not None:
                sections[current] = "\n".join(lines)
            current, seen_heading, lines = match.group(1), False, [line]
            continue
        if current is None:
            continue
        if line.startswith("## "):
            if seen_heading:
                sections[current] = "\n".join(lines)
                current, lines = None, []
                continue
            seen_heading = True
        lines.append(line)
    if current is not None:
        sections[current] = "\n".join(lines)
    return sections


def conventions_at(revision: str, root: Path | None = None) -> str | None:
    """`conventions_rev` の版の conventions.md の本文。commit ならその版、blob ならその本文。

    どちらとしても解決できなければ None。rev ごとに結果を覚える。
    """
    root = root or REPO_ROOT
    key = (str(root), revision)
    if key in _CONVENTIONS_AT:
        return _CONVENTIONS_AT[key]

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)

    kind = git("cat-file", "-t", revision)
    text = None
    if kind.returncode == 0 and kind.stdout.strip() == "commit":
        shown = git("show", f"{revision}:context/conventions.md")
        text = shown.stdout if shown.returncode == 0 else None
    elif kind.returncode == 0 and kind.stdout.strip() == "blob":
        shown = git("cat-file", "-p", revision)
        text = shown.stdout if shown.returncode == 0 else None
    _CONVENTIONS_AT[key] = text
    return text


def changed_injected_anchors(old_text: str, new_text: str, anchors: Iterable[str]) -> list[str]:
    """注入する節のうち、古い版と新しい版で本文が違うもの（古い版に無い節も含む）。"""
    old, new = conventions_sections(old_text), conventions_sections(new_text)
    changed = []
    for anchor in anchors:
        if anchor not in old:
            changed.append(f"{anchor}（古い版に無い）")
        elif old[anchor] != new.get(anchor):
            changed.append(anchor)
    return changed


def _warn_conventions_rev(spec: dict, *, finished: bool = False) -> None:
    """注入する節（inject_verbatim）が conventions_rev 以降に変わったときだけ警告する。

    変更履歴の表などアンカーの無い部分の変更では警告しない。conventions_rev を解決できないときは、
    終わっていない契約（result.yaml が無い）にだけ警告する（終わった契約に毎回出しても行動につながらない）。
    """
    contract = spec.get("contract", {})
    revision = contract.get("conventions_rev")
    if not revision:
        return
    old_text = conventions_at(str(revision))
    if old_text is None:
        if not finished:
            print(f"WARN [L2-6] conventions_rev {revision} を commit としても blob としても解決できません。"
                  "注入する節が変わったかを確かめられません（git fetch origin の後にやり直すか、"
                  "make task-restamp で測り直す）", file=sys.stderr)
        return
    anchors = [ref.split("#", 1)[1] for ref in contract.get("inject_verbatim", []) if "#" in ref]
    new_text = CONVENTIONS_PATH.read_text(encoding="utf-8") if CONVENTIONS_PATH.exists() else ""
    changed = changed_injected_anchors(old_text, new_text, anchors)
    if changed:
        print(f"WARN [L2-6] 注入する節が {revision} 以降に変わっています: {', '.join(changed)}"
              f"（git --no-pager diff {revision} HEAD -- context/conventions.md）", file=sys.stderr)


def _warn_population_drift(spec: dict) -> None:
    """母集団が起票時から動いたことを告げる。**分母を宣言する契約に限る。**

    契約を起票してから実行されるまでに母集団は必ず動く。分母を宣言しない契約では
    その差は判定に影響しないため、警告しても実行者にできることが無い。それでも出すと
    実行のたびに承認を求めることになり、**本当に見るべき警告が埋もれる**
    （注入対象が変わったことを告げる L2-6 は分母と無関係に意味があるので残す）。
    """
    if "denominator" not in (spec.get("inputs") or {}):
        return
    counts = spec.get("meta", {}).get("created_from", {}).get("counts", {})
    for name, key in (("index.csv", "index"), ("experiments.csv", "experiments"), ("verdicts.csv", "verdicts")):
        path = REPO_ROOT / "runindex" / name
        if not path.exists():
            continue
        actual = sum(1 for _ in path.open(encoding="utf-8")) - 1
        expected = counts.get(key)
        if expected is not None and actual != expected:
            print(f"WARN [L2-8] {name}: 起票時 {expected} → 現在 {actual}（分母が動いています）", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", default=None)
    parser.add_argument("--level", choices=["l1", "l2"], default="l2")
    args = parser.parse_args()

    total = 0
    failed = 0
    legacy = load_legacy_result_exclusions()
    for task_dir in _iter_task_dirs(args.task):
        spec_path = task_dir / "spec.yaml"
        if not spec_path.exists():
            print(f"SKIP {task_dir.name}: spec.yaml なし")
            continue
        total += 1
        spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
        findings = validate_l1(spec, dir_name=task_dir.name)
        # 完了判定の表の様式。版 1 の契約には適用しない（既存 35 件はすべて版 1）。
        findings += validate_spec_md(spec, task_dir)
        # 完了報告の対は**あれば**検査する。無い契約を失敗にしない。
        result = load_result(task_dir)
        if result is not None:
            if task_dir.name in legacy:
                # 黙って通さない。外すのは報告の様式の検査だけで、spec の検査は続く。
                print(f"除外（旧様式） {task_dir.name}: result.yaml の様式検査を行わない")
            else:
                findings += validate_result(result, dir_name=task_dir.name)
        if args.level == "l2" and not [f for f in findings if f.check not in _WARN_CHECKS]:
            findings += validate_l2(spec, finished=result is not None)
        hard = [f for f in findings if f.check not in _WARN_CHECKS]
        warn = [f for f in findings if f.check in _WARN_CHECKS]
        for f in warn:
            print(f"WARN {task_dir.name}: {f}", file=sys.stderr)
        if hard:
            failed += 1
            print(f"FAIL {task_dir.name}")
            for f in hard:
                print(f"  {f}")
        else:
            print(f"OK   {task_dir.name}")

    print(f"\n{total} task(s), {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
