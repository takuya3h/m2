import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from validate_task import (  # noqa: E402
    resolve_sigma_policy,
    task_id_conflicts,
    validate_l1,
    validate_l2,
)


def _minimal_impl_spec() -> dict:
    return {
        "spec_version": 1,
        "meta": {
            "task_id": "T-2026-08-03-example-task",
            "kind": "impl",
            "title": "example",
            "origin": "claude-app",
            "created_at": "2026-08-03T00:00:00Z",
            "created_from": {
                "runindex_commit": "762a5c8",
                "counts": {"index": 749, "experiments": 206, "verdicts": 1038},
            },
        },
        "intent": {"question": "q", "decision_at_stake": "d"},
        "inputs": {
            "data": {"dataset": "egosurgery_phase_v1", "split_files": ["data/splits/ego_val.txt"]},
            "code": {"entrypoints": ["scripts/train_haux.py"]},
        },
        "contract": {
            "inject_verbatim": ["conventions#split"],
            "conventions_rev": "762a5c8",
            "prohibitions": ["no_split_redefine"],
            "verbatim_forbidden": True,
        },
        "plan": {
            "phases": [{"id": "A", "name": "impl", "gpu": False}],
            "env": {"venv": ".venv", "preflight": ["venv_active"]},
        },
        "outputs": {
            "must_have": ["notes.md"],
            "destination": "tools/",
            "acceptance": ["make task-validate が exit 0"],
        },
        "governance": {"deviations_required": True, "integrity": ["no_fabrication"]},
    }


def _ids(findings):
    return sorted({finding.check for finding in findings})


def test_minimal_impl_spec_passes():
    spec = _minimal_impl_spec()
    findings = validate_l1(spec, dir_name="T-2026-08-03-example-task")
    assert findings == [], _ids(findings)


def test_exp_without_prereg_fails():
    spec = _minimal_impl_spec()
    spec["meta"]["kind"] = "exp"
    findings = validate_l1(spec, dir_name="T-2026-08-03-example-task")
    assert "L1-1" in _ids(findings)


def test_unknown_key_fails():
    spec = _minimal_impl_spec()
    spec["meta"]["nickname"] = "boom"
    findings = validate_l1(spec, dir_name="T-2026-08-03-example-task")
    assert "L1-1" in _ids(findings)


def test_bad_task_id_format_fails():
    spec = _minimal_impl_spec()
    spec["meta"]["task_id"] = "B-33"
    findings = validate_l1(spec, dir_name="B-33")
    assert "L1-1" in _ids(findings)


def test_dirname_mismatch_fails():
    spec = _minimal_impl_spec()
    findings = validate_l1(spec, dir_name="T-2026-08-03-other-name")
    assert "L1-2" in _ids(findings)


def test_pipe_in_string_fails():
    spec = _minimal_impl_spec()
    spec["intent"]["question"] = "paired_delta | within_run_seed_spread のどちらか"
    findings = validate_l1(spec, dir_name="T-2026-08-03-example-task")
    assert "L1-3" in _ids(findings)


def _hard(findings):
    return [f for f in findings if not f.check.endswith("W")]


def test_pipe_in_gate_check_fails():
    spec = _minimal_impl_spec()
    spec["plan"]["gates"] = [
        {"id": "G1", "after": "A", "check": "a と b のどちらか", "on_fail": "stop"}
    ]
    spec["plan"]["gates"][0]["check"] = "a " + chr(124) + " b のどちらか"
    findings = validate_l1(spec, dir_name="T-2026-08-03-example-task")
    assert "L1-3" in {f.check for f in _hard(findings)}


def test_pipe_outside_table_fields_is_warning_only():
    spec = _minimal_impl_spec()
    spec["meta"]["kind"] = "exp"
    # 文法は識別子の完全形を要求する（REAL_DENOMINATOR_REF は下で定義している）。
    spec["inputs"]["denominator"] = {"ref": REAL_DENOMINATOR_REF, "metric": "accuracy"}
    spec["outputs"]["expected_runs"] = 6
    spec["outputs"]["stamp"] = {"task_id_in": "config.yaml"}
    spec["prereg"] = {
        "prediction": "p",
        "primary_endpoint": "macro_f1",
        "decision_rule": "abs(delta) " + chr(124) + " sigma",
        "stop_conditions": ["s"],
        "committed_at": None,
        "commit": None,
    }
    findings = validate_l1(spec, dir_name="T-2026-08-03-example-task")
    assert _hard(findings) == []
    assert "L1-3W" in {f.check for f in findings}


def test_abs_notation_decision_rule_passes():
    spec = _minimal_impl_spec()
    spec["meta"]["kind"] = "exp"
    # 文法は識別子の完全形を要求する（REAL_DENOMINATOR_REF は下で定義している）。
    spec["inputs"]["denominator"] = {"ref": REAL_DENOMINATOR_REF, "metric": "accuracy"}
    spec["outputs"]["expected_runs"] = 6
    spec["outputs"]["stamp"] = {"task_id_in": "config.yaml"}
    spec["prereg"] = {
        "prediction": "非飽和域では正の差が出る",
        "primary_endpoint": "macro_f1",
        "decision_rule": "abs(delta) / sigma >= 1 かつ 全 seed 同符号",
        "stop_conditions": ["G1 不通過"],
        "committed_at": None,
        "commit": None,
    }
    findings = validate_l1(spec, dir_name="T-2026-08-03-example-task")
    assert findings == [], [str(f) for f in findings]


def test_bare_denominator_ref_fails():
    spec = _minimal_impl_spec()
    spec["inputs"]["denominator"] = {"ref": "s4_base_tecno", "metric": "accuracy"}
    findings = validate_l1(spec, dir_name="T-2026-08-03-example-task")
    assert set(_ids(findings)) & {"L1-1", "L1-4"}


def test_verbatim_number_in_intent_fails():
    spec = _minimal_impl_spec()
    spec["intent"]["decision_at_stake"] = "分母は 0.8983 なので比較する"
    findings = validate_l1(spec, dir_name="T-2026-08-03-example-task")
    assert "L1-5" in _ids(findings)


def test_sigma_policy_defaults_are_inherited():
    spec = _minimal_impl_spec()
    resolved = resolve_sigma_policy(spec, defaults={
        "series": "pstd",
        "sigma_source": "paired_delta",
        "delta_sigma_source": "paired",
    })
    assert resolved == {
        "series": "pstd",
        "sigma_source": "paired_delta",
        "delta_sigma_source": "paired",
    }


def test_sigma_policy_explicit_overrides_default():
    spec = _minimal_impl_spec()
    spec["inputs"]["sigma_policy"] = {"series": "sstd"}
    resolved = resolve_sigma_policy(spec, defaults={
        "series": "pstd",
        "sigma_source": "paired_delta",
        "delta_sigma_source": "paired",
    })
    assert resolved["series"] == "sstd"
    assert resolved["sigma_source"] == "paired_delta"


def test_task_id_single_ref_is_not_conflict():
    identities = {"2026-08-05T09:00:00Z": ["refs/remotes/origin/phase0"]}
    assert task_id_conflicts("T-2026-08-05-example-task", identities) == []


def test_task_id_same_created_at_across_refs_is_not_conflict():
    """squash merge 後に旧ブランチが残っている状態の回帰テスト。"""
    identities = {
        "2026-08-05T09:00:00Z": [
            "refs/remotes/origin/phase0",
            "refs/remotes/origin/feat/task-contract-bootstrap",
        ]
    }
    assert task_id_conflicts("T-2026-08-05-example-task", identities) == []


def test_task_id_differing_created_at_is_conflict():
    """別ホストが同じ task_id を独立に起票した状態。"""
    identities = {
        "2026-08-05T09:00:00Z": ["refs/remotes/origin/phase0"],
        "2026-08-05T11:30:00Z": ["refs/remotes/origin/exp/lecun-foo"],
    }
    conflicts = task_id_conflicts("T-2026-08-05-example-task", identities)
    assert len(conflicts) == 2
    assert any("phase0" in c for c in conflicts)


def test_newline_in_task_id_is_rejected():
    """終端一致に改行が紛れ込む経路を塞ぐ。

    Python の $ は文字列末尾の改行に一致するため、改行入り識別子が
    検証を素通りしうる。fetch_task.py で実際に見つかった欠陥の水平展開。
    """
    spec = _minimal_impl_spec()
    evil = "T-2026-08-03-example-task\nmalicious"
    spec["meta"]["task_id"] = evil
    findings = validate_l1(spec, dir_name=evil)
    assert _hard(findings), "改行入り task_id が素通りしました"


def test_trailing_newline_only_is_rejected():
    """末尾の改行だけでも拒否する。これが実際に悪用できた形である。"""
    spec = _minimal_impl_spec()
    evil = "T-2026-08-03-example-task\n"
    spec["meta"]["task_id"] = evil
    findings = validate_l1(spec, dir_name=evil)
    assert _hard(findings), "末尾改行つき task_id が素通りしました"


import validate_task  # noqa: E402

# --- L2-8 母集団の移動 -----------------------------------------------------
#
# 契約を起票してから実行されるまでに母集団は動く。**分母を宣言しない契約では、
# その差は判定に影響しない。** それでも毎回警告が出ると、実行のたびに承認を求める
# ことになり、本当に見るべき警告（注入対象の変更）が埋もれる。

_IMPOSSIBLE_COUNTS = {"index": 1, "experiments": 1, "verdicts": 1}


def _spec_with_counts(*, denominator: bool) -> dict:
    spec = {
        "meta": {"created_from": {"counts": dict(_IMPOSSIBLE_COUNTS)}},
        "inputs": {"data": {"dataset": "x"}},
    }
    if denominator:
        spec["inputs"]["denominator"] = {"ref": "exp:transfer/example"}
    return spec


def test_population_drift_is_silent_without_denominator(capsys):
    validate_task._warn_population_drift(_spec_with_counts(denominator=False))
    assert "L2-8" not in capsys.readouterr().err


def test_population_drift_warns_with_denominator(capsys):
    """陰性側だけを見て満足しない。宣言した契約では従来どおり出ること。"""
    validate_task._warn_population_drift(_spec_with_counts(denominator=True))
    assert "L2-8" in capsys.readouterr().err


# L2-6: 注入する節だけを比べる。分母（denominator）の有無と無関係に意味がある。
_CONV_V1 = """# 規約
<a id="alpha"></a>
## alpha
本文 a1
### 小見出し
本文 a2

<a id="beta"></a>
## beta
本文 b1

## 変更履歴
| 日付 | 内容 |
| 1 | 初版 |
"""
_CONV_V2 = _CONV_V1.replace("| 1 | 初版 |", "| 1 | 初版 |\n| 2 | 表だけ |")   # 変更履歴だけ
_CONV_V3 = _CONV_V2.replace("本文 b1", "本文 b1 改")                          # beta を変える


@pytest.fixture
def conv_repo(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "context").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    revs = {}
    for name, text in (("v1", _CONV_V1), ("v2", _CONV_V2), ("v3", _CONV_V3)):
        (repo / "context" / "conventions.md").write_text(text, encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", name],
                       cwd=repo, check=True)
        revs[name] = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo, check=True,
                                    capture_output=True, text=True).stdout.strip()
    revs["v1_blob"] = subprocess.run(["git", "rev-parse", f"{revs['v1']}:context/conventions.md"], cwd=repo,
                                     check=True, capture_output=True, text=True).stdout.strip()
    monkeypatch.setattr(validate_task, "REPO_ROOT", repo)
    monkeypatch.setattr(validate_task, "CONVENTIONS_PATH", repo / "context" / "conventions.md")
    monkeypatch.setattr(validate_task, "_CONVENTIONS_AT", {})
    return revs


def _l2_6(spec_contract: dict, capsys, finished: bool = False) -> str:
    validate_task._warn_conventions_rev({"contract": spec_contract}, finished=finished)
    return "\n".join(line for line in capsys.readouterr().err.splitlines() if "L2-6" in line)


def test_conventions_rev_unchanged_injected_section_does_not_warn(conv_repo, capsys):
    assert _l2_6({"conventions_rev": conv_repo["v1"], "inject_verbatim": ["conventions#alpha"]}, capsys) == ""


def test_conventions_rev_changelog_only_does_not_warn(conv_repo, capsys):
    """変更履歴の表だけの変更（2026-12-07 の 4e67202c→2d946b07 と同じ形）では警告しない。"""
    assert validate_task.changed_injected_anchors(_CONV_V1, _CONV_V2, ["alpha", "beta"]) == []


def test_conventions_rev_changed_injected_section_warns_by_name(conv_repo, capsys):
    out = _l2_6({"conventions_rev": conv_repo["v1"],
                 "inject_verbatim": ["conventions#alpha", "conventions#beta"]}, capsys)
    assert "注入する節が" in out and "beta" in out and "alpha" not in out


def test_conventions_rev_blob_is_compared(conv_repo, capsys):
    """conventions_rev に blob の sha を書いた契約（4 件ある）も比べられる。"""
    assert _l2_6({"conventions_rev": conv_repo["v1_blob"], "inject_verbatim": ["conventions#alpha"]}, capsys) == ""
    assert "beta" in _l2_6({"conventions_rev": conv_repo["v1_blob"], "inject_verbatim": ["conventions#beta"]}, capsys)


def test_conventions_rev_unresolvable_warns_only_before_finish(conv_repo, capsys):
    contract = {"conventions_rev": "PENDING_EXECUTOR_MEASUREMENT", "inject_verbatim": ["conventions#alpha"]}
    assert "解決できません" in _l2_6(contract, capsys, finished=False)
    assert _l2_6(contract, capsys, finished=True) == ""


def test_conventions_sections_on_real_file():
    """実物の陽性対照: 全アンカーが本文つきの節になり、小見出しは含み、変更履歴は含まない。"""
    text = validate_task.CONVENTIONS_PATH.read_text(encoding="utf-8")
    sections = validate_task.conventions_sections(text)
    assert set(sections) == validate_task.conventions_anchors()
    for name, body in sections.items():
        rest = [ln for ln in body.splitlines()[2:] if ln.strip()]
        assert rest, f"節 {name} に見出しの後の本文が無い"
    assert "### val と test の重なり" in sections["folds"]
    assert "## 変更履歴" not in sections["naming"]


def test_conventions_history_expectations():
    """実物の履歴での見込み: 変更履歴だけの 2d946b07 は節の変化なし、4e67202c は folds だけ。"""
    anchors = sorted(validate_task.conventions_anchors())
    at = validate_task.conventions_at
    assert validate_task.changed_injected_anchors(at("4e67202c"), at("2d946b07"), anchors) == []
    assert validate_task.changed_injected_anchors(at("5c0eaeeb"), at("4e67202c"), anchors) == ["folds"]


# --------------------------------- 様式の版 2 と 3（陽性対照の強制）
#
# 判定が通ったことは、その判定が働いていることを意味しない。**空振りかどうかは
# 判定の外から確かめるしかない。** 版で分岐して既存の契約と報告を落とさない。

import json  # noqa: E402

from validate_task import POSITIVE_CONTROL_COLUMN, validate_spec_md  # noqa: E402

_TABLE_HEAD = f"| # | 判定 | 期待 | {POSITIVE_CONTROL_COLUMN} |\n|---|---|---|---|\n"


def _spec_md(tmp_path: Path, body: str) -> Path:
    (tmp_path / "SPEC.md").write_text(f"# x\n\n## 完了判定\n\n{body}", encoding="utf-8")
    return tmp_path


def test_v2_filled_positive_control_column_passes(tmp_path):
    body = _TABLE_HEAD + "| 1 | 検査が通る | exit 0 | 規則を 1 つ外すと落ちることを測った |\n"
    assert validate_spec_md({"spec_version": 2}, _spec_md(tmp_path, body)) == []


def test_v2_empty_positive_control_column_fails(tmp_path):
    """欄が空なら失敗する。**これが強制の本体である。**"""
    body = _TABLE_HEAD + "| 1 | 検査が通る | exit 0 |  |\n"
    findings = validate_spec_md({"spec_version": 2}, _spec_md(tmp_path, body))
    assert [f.check for f in findings] == ["L1-9"]
    assert POSITIVE_CONTROL_COLUMN in findings[0].message


def test_v2_missing_column_fails(tmp_path):
    body = "| # | 判定 | 期待 |\n|---|---|---|\n| 1 | 検査が通る | exit 0 |\n"
    findings = validate_spec_md({"spec_version": 2}, _spec_md(tmp_path, body))
    assert [f.check for f in findings] == ["L1-9"]


def test_v2_missing_table_fails(tmp_path):
    findings = validate_spec_md({"spec_version": 2}, _spec_md(tmp_path, "表が無い。\n"))
    assert [f.check for f in findings] == ["L1-9"]


def test_v2_dash_counts_as_filled(tmp_path):
    """適用外の明示は書き手の判断として通す。**欄が見えていることが目的である。**"""
    body = _TABLE_HEAD + "| 1 | 契約検証が通る | exit 0 | — |\n"
    assert validate_spec_md({"spec_version": 2}, _spec_md(tmp_path, body)) == []


def test_v1_without_column_is_untouched(tmp_path):
    """既存の契約を落とさない。**過去を書き換えて通す方法は採らない。**"""
    body = "| # | 判定 | 期待 |\n|---|---|---|\n| 1 | 検査が通る | exit 0 |\n"
    assert validate_spec_md({"spec_version": 1}, _spec_md(tmp_path, body)) == []
    assert validate_spec_md({}, _spec_md(tmp_path, body)) == []


def _result_validator():
    from jsonschema import Draft202012Validator

    path = Path(__file__).resolve().parents[1] / "tasks" / "_schema" / "result.schema.json"
    return Draft202012Validator(json.loads(path.read_text(encoding="utf-8")))


def _result(**over) -> dict:
    base = {
        "task_id": "T-2026-08-11-positive-control",
        "status": "pass",
        "host": "h",
        "branch": "b",
        "pr": None,
        "merged": False,
        "gates": [{"id": "G1", "verdict": "pass", "note": "実測した"}],
        "tests": {"before_failed": 5, "after_failed": 5, "after_passed": 404},
        "deviations": [{"type": "judgement", "note": "n"}],
        "issuer_defects": [],
        "followups": [],
        "unknowns": [],
        "commits": ["abc1234"],
    }
    base.update(over)
    return base


_PC = [{"judgement": "判定 4", "breaking_input": "規則を 1 つ外す", "observed": "11/16 から 10/16 へ落ちた"}]


def test_result_v3_with_positive_controls_passes():
    assert not list(_result_validator().iter_errors(
        _result(result_version=3, positive_controls=_PC)
    ))


def test_result_v3_without_positive_controls_fails():
    """項目そのものが無ければ失敗する。"""
    errors = list(_result_validator().iter_errors(_result(result_version=3)))
    assert any("positive_controls" in e.message for e in errors)


def test_result_v3_empty_positive_controls_fails():
    """空配列も失敗する。**空にできるなら強制になっていない。**"""
    errors = list(_result_validator().iter_errors(
        _result(result_version=3, positive_controls=[])
    ))
    assert any("non-empty" in e.message for e in errors)


def test_result_v3_empty_observed_fails():
    """実測の欄が空なら失敗する。期待だけ書いて測らないことを許さない。"""
    bad = [{"judgement": "a", "breaking_input": "b", "observed": ""}]
    errors = list(_result_validator().iter_errors(
        _result(result_version=3, positive_controls=bad)
    ))
    assert any("non-empty" in e.message for e in errors)


def test_result_v3_inherits_v2_requirements():
    """版 3 は版 2 の要件を含む。**minimum で受けているため const 2 に戻すと失われる。**"""
    errors = list(_result_validator().iter_errors(
        _result(result_version=3, positive_controls=_PC,
                gates=[{"id": "G1", "verdict": "pass"}])
    ))
    assert any("note" in e.message for e in errors)


def test_result_v1_and_v2_do_not_require_positive_controls():
    """既存の報告が落ちない。**過去の記録は教師データであり履歴である。**"""
    validator = _result_validator()
    assert not list(validator.iter_errors(_result(result_version=2)))
    assert not list(validator.iter_errors(
        _result(result_version=1, deviations=3, gates=[{"id": "G1", "verdict": "pass"}])
    ))


def test_v2_ignores_indented_example_table(tmp_path):
    """字下げされた例示の表を本物と誤認しない。

    契約は新しい欄の書き方を字下げして載せる。それを拾うと、後続の行が表でないため
    走査が即座に終わり、**本物の完了判定表を一度も検査しないまま合格する。**
    本契約の SPEC.md で実際に起きた。ここで固定する。
    """
    body = (
        f"    | # | 判定 | 期待 | {POSITIVE_CONTROL_COLUMN} |\n\n"
        "本物の表は次である。\n\n"
        + _TABLE_HEAD
        + "| 1 | 検査が通る | exit 0 |  |\n"
    )
    findings = validate_spec_md({"spec_version": 2}, _spec_md(tmp_path, body))
    assert [f.check for f in findings] == ["L1-9"], "例示を拾って本物を検査していない"


# --------------------------------------------------------------------------
# 第二層 — 分母の参照の解決
#
# **これらの試験は索引の実データに依存する。** 下の識別子が
# `runindex/experiments.csv` から消えれば落ちる。索引が変われば試験も変わる。
# 依存を隠すと、落ちたときに実装と索引のどちらが原因かを切り分けられない。
#
# 第二層の試験は長らくゼロであった。そのため「第一層を通る参照は第二層で必ず落ちる」
# という排他が、導入時から誰にも気づかれずに残った。ここで固定する。
# --------------------------------------------------------------------------

# 実在する識別子の完全形（group=phase1 / step=s4_phase_baseline / 種は 3 本）。
REAL_DENOMINATOR_REF = (
    "exp:phase1/s4_phase_baseline/frozen_tecno_phase_baseline@val~relation_detr_seed42"
)
# 同じ群と段を指すが段までしか書かない旧い書式。**今回の回帰そのもの。**
LEGACY_TWO_SEGMENT_REF = "exp:phase1/s4_phase_baseline"


def _exp_spec_with_denominator(ref: str, require: dict | None = None) -> dict:
    """分母を持つ exp の spec。**分母以外では指摘が出ない形**にしてある。"""
    spec = _minimal_impl_spec()
    spec["meta"]["kind"] = "exp"
    denominator = {"ref": ref, "metric": "macro_f1"}
    if require is not None:
        denominator["require"] = require
    spec["inputs"]["denominator"] = denominator
    spec["outputs"]["expected_runs"] = 6
    spec["outputs"]["stamp"] = {"task_id_in": "config.yaml"}
    spec["prereg"] = {
        "prediction": "非飽和域では正の差が出る",
        "primary_endpoint": "macro_f1",
        "decision_rule": "abs(delta) / sigma >= 1 かつ 全 seed 同符号",
        "stop_conditions": ["G1 不通過"],
        "committed_at": None,
        "commit": None,
    }
    return spec


def _l2_checks(spec: dict) -> set:
    return {finding.check for finding in validate_l2(spec)}


def test_l2_resolves_real_full_experiment_id():
    """実在する完全形の参照が第二層を通る。

    参照から群を剥ぎ取ると、群を先頭に含む識別子の列とは決して一致しない。
    剥ぎ取りが戻れば、この試験が落ちる。
    """
    findings = validate_l2(_exp_spec_with_denominator(REAL_DENOMINATOR_REF))
    hard = [f for f in findings if not f.check.endswith("W")]
    assert "L2-2" not in {f.check for f in findings}, [str(f) for f in findings]
    assert hard == [], [str(f) for f in hard]


def test_l2_rejects_nonexistent_experiment_id():
    """実在しない参照は落ちる。**通ることだけを確かめると空振りに気づけない。**"""
    ref = "exp:phase1/s4_phase_baseline/no_such_description@val~no_such_recipe"
    assert "L2-2" in _l2_checks(_exp_spec_with_denominator(ref))


def test_l2_rejects_legacy_two_segment_ref():
    """段までしか書かない旧い書式は、**第一層と第二層の双方で**落ちる。

    群と段の組は一意ではない（実測で 6 組・41 行、最多の組は候補 10 件）。
    通してしまうと実装は先頭の候補を黙って採り、**分母が静かにずれる。**

    第二層だけを見ても足りない。直す前の実装は**どんな参照でも**第二層で落ちたため、
    第二層の指摘だけでは直す前と直した後を区別できない。区別が付くのは第一層である。
    直す前はこの書式が第一層を通っていた（それが排他の片側であった）。
    """
    spec = _exp_spec_with_denominator(LEGACY_TWO_SEGMENT_REF)
    assert "L1-4" in _ids(validate_l1(spec, dir_name="T-2026-08-03-example-task"))
    assert "L2-2" in _l2_checks(spec)


def test_l1_accepts_full_form_and_rejects_missing_segment():
    """第一層は完全形を受け、区画の欠けを拒む。"""
    ok = validate_l1(
        _exp_spec_with_denominator(REAL_DENOMINATOR_REF), dir_name="T-2026-08-03-example-task"
    )
    assert "L1-4" not in _ids(ok), _ids(ok)
    assert _hard(ok) == [], [str(f) for f in _hard(ok)]

    # 分割の区画が無い（`@` から先が欠けている）。
    missing = validate_l1(
        _exp_spec_with_denominator("exp:phase1/s4_phase_baseline/frozen_tecno_phase_baseline"),
        dir_name="T-2026-08-03-example-task",
    )
    assert "L1-4" in _ids(missing), _ids(missing)


def test_l2_reads_seed_count_from_resolved_row():
    """確定した一行から種の数が読める。

    要求を満たす側と満たさない側の双方を見る。**片側だけでは、読めていない場合と
    区別できない。** 参照した行の種は 3 本である。
    """
    satisfied = _l2_checks(_exp_spec_with_denominator(REAL_DENOMINATOR_REF, {"n_seeds": ">=3"}))
    assert "L2-3" not in satisfied, satisfied

    unsatisfied = _l2_checks(_exp_spec_with_denominator(REAL_DENOMINATOR_REF, {"n_seeds": ">=4"}))
    assert "L2-3" in unsatisfied, unsatisfied


# ------------------------------------------- L1-10 ゲートの after と並び（2026-09-23）

def _spec_with_gates(gates: list[dict]) -> dict:
    """三フェーズの契約にゲートを差し込む。**フェーズ側は固定する。**"""
    spec = _minimal_impl_spec()
    spec["plan"]["phases"] = [
        {"id": "A", "name": "a", "gpu": False},
        {"id": "B", "name": "b", "gpu": False},
        {"id": "C", "name": "c", "gpu": False},
    ]
    spec["plan"]["gates"] = gates
    return spec


def _gate_findings(gates: list[dict]):
    spec = _spec_with_gates(gates)
    return [f for f in validate_l1(spec, dir_name="T-2026-08-03-example-task") if f.check == "L1-10"]


def test_gates_in_phase_order_pass():
    """陰性対照。フェーズの並びと同じ順なら該当しない。"""
    assert _gate_findings(
        [
            {"id": "G1", "after": "A", "check": "x", "on_fail": "stop"},
            {"id": "G2", "after": "C", "check": "y", "on_fail": "stop"},
        ]
    ) == []


def test_two_gates_after_the_same_phase_pass():
    """同じフェーズの直後に二つ置くのは許す。**戻る場合だけを咎める。**"""
    assert _gate_findings(
        [
            {"id": "G1", "after": "B", "check": "x", "on_fail": "stop"},
            {"id": "G2", "after": "B", "check": "y", "on_fail": "stop"},
        ]
    ) == []


def test_gates_out_of_phase_order_fail():
    """陽性対照。順序を入れ替えた契約で落ちる。"""
    findings = _gate_findings(
        [
            {"id": "G1", "after": "C", "check": "x", "on_fail": "stop"},
            {"id": "G2", "after": "A", "check": "y", "on_fail": "stop"},
        ]
    )
    assert len(findings) == 1
    assert "同じ順ではありません" in findings[0].message


def test_gate_after_unknown_phase_fails():
    """陽性対照。実在しないフェーズを指すゲートはどこでも評価されない。"""
    findings = _gate_findings([{"id": "G1", "after": "Z", "check": "x", "on_fail": "stop"}])
    assert len(findings) == 1
    assert "phases に無いフェーズ Z" in findings[0].message


def test_contract_without_gates_is_not_checked():
    """ゲートを置かない契約は対象外。**無いことを誤りにしない。**"""
    assert _gate_findings([]) == []
