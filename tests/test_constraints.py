from __future__ import annotations

from pathlib import Path

import pytest
from packaging.specifiers import SpecifierSet
from packaging.version import Version

from bugtrace.common import load_jsonl
from bugtrace.constraints import (
    ConstraintError,
    run_constraint_cases,
    solve_branch_condition,
    solve_constraints,
)


@pytest.mark.parametrize(
    ("constraint", "expected"),
    [
        (">1.0", True),
        (">=1.0", True),
        ("<2.0", True),
        ("<=2.0", True),
        ("==1.2.3", True),
        ("!=1.2.3", True),
    ],
)
def test_all_required_operators_return_valid_models(
    constraint: str,
    expected: bool,
) -> None:
    result = solve_constraints([constraint, "<3.0"])
    assert result["satisfiable"] is expected
    if expected:
        candidate = result["candidate_version"]
        assert SpecifierSet(constraint).contains(Version(candidate), prereleases=True)
        assert "major" in result["model"]


def test_unsatisfiable_range_returns_conflict_core() -> None:
    result = solve_constraints([">=2.0", "<2.0"], source_function="Specifier.contains")
    assert result["satisfiable"] is False
    assert result["model"] is None
    assert result["unsat_core"] == [">=2.0", "<2.0"]
    assert result["source_function"] == "Specifier.contains"


def test_wildcard_and_compatible_release_constraints() -> None:
    wildcard = solve_constraints(["==1.2.*", ">=1.2.5", "<1.3"])
    assert wildcard["satisfiable"] is True
    assert wildcard["candidate_version"].startswith("1.2.")

    compatible = solve_constraints(["~=1.4.2", "!=1.4.9"])
    assert compatible["satisfiable"] is True
    assert compatible["candidate_version"].startswith("1.4.")
    assert Version(compatible["candidate_version"]) < Version("1.5")


def test_simple_branch_conditions_compile_to_z3() -> None:
    satisfiable = solve_branch_condition(
        "version >= '1.0' and version < '2.0' and minor >= 5"
    )
    assert satisfiable["satisfiable"] is True
    assert satisfiable["model"]["major"] == 1
    assert satisfiable["model"]["minor"] >= 5

    unsatisfiable = solve_branch_condition(
        "version >= '2.0' and version < '2.0'"
    )
    assert unsatisfiable["satisfiable"] is False
    assert unsatisfiable["unsat_core"]


def test_invalid_or_unsupported_constraint_is_rejected() -> None:
    with pytest.raises(ConstraintError):
        solve_constraints([">=not-a-version"])
    with pytest.raises(ConstraintError):
        solve_constraints(["==1.0+local"])
    with pytest.raises(ConstraintError):
        solve_branch_condition("unknown_field > 3")


def test_constraint_pipeline_writes_contract_records(tmp_path: Path) -> None:
    output = tmp_path / "constraint_cases.jsonl"
    result = run_constraint_cases(output)
    rows = load_jsonl(output)

    assert result.cases == len(rows)
    assert result.satisfiable > 0
    assert result.unsatisfiable > 0
    assert all(row["type"] == "constraint_case" for row in rows)
    assert all("unsat_core" in row["data"] for row in rows)
