"""Build reproducible constraint cases for the analysis pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bugtrace.common import ArtifactRecord, RecordType, load_jsonl, save_jsonl

from .z3_solver import solve_constraints


DEFAULT_CASES: list[dict[str, Any]] = [
    {
        "source_function": "SpecifierSet.contains",
        "constraints": [">=1.0", "<2.0", "!=1.5"],
    },
    {
        "source_function": "Specifier.contains",
        "constraints": [">23.2", "<=24.0"],
    },
    {
        "source_function": "SpecifierSet.filter",
        "constraints": ["==1.2.*", ">=1.2.5", "<1.3"],
    },
    {
        "source_function": "Specifier.contains",
        "constraints": ["~=1.4.2", "!=1.4.9"],
    },
    {
        "source_function": "Version._cmpkey",
        "constraints": [">=22.0", "<22.0"],
    },
    {
        "source_function": "Requirement.specifier",
        "constraints": ["==24.0", "!=24.0"],
    },
    {
        "source_function": "SpecifierSet.contains",
        "constraints": [">1.0", "<=1.0"],
    },
    {
        "source_function": "SpecifierSet.contains",
        "constraints": ["<1.0", "==1.0"],
    },
    {
        "source_function": "Version.parse",
        "constraints": [">=1.0", ">=2.0", "<2.0"],
    },
]


@dataclass(slots=True)
class ConstraintResult:
    """Summary returned after solving all cases."""

    cases: int
    satisfiable: int
    unsatisfiable: int
    output_path: Path


def solve_case(
    *,
    case_id: str,
    constraints: list[str] | str,
    source_function: str | None = None,
) -> ArtifactRecord:
    """Solve and wrap one constraint case in the common envelope."""

    data = solve_constraints(constraints, source_function=source_function)
    status = "ok" if data["satisfiable"] is not None else "unsupported"
    return ArtifactRecord(
        id=case_id,
        type=RecordType.CONSTRAINT_CASE,
        source="pypa/packaging",
        status=status,
        data=data,
    )


def run_constraint_cases(
    output_path: str | Path = "data/processed/constraint_cases.jsonl",
    *,
    additional_cases: list[dict[str, Any]] | None = None,
    input_path: str | Path | None = None,
) -> ConstraintResult:
    """Solve curated and optional input-file cases, then save JSONL."""

    cases = [dict(case) for case in DEFAULT_CASES]
    if input_path is not None and Path(input_path).exists():
        for record in load_jsonl(input_path):
            data = record.get("data", {})
            if isinstance(data, dict) and data.get("constraints"):
                cases.append(
                    {
                        "source_function": data.get("source_function"),
                        "constraints": data["constraints"],
                    }
                )
    if additional_cases:
        cases.extend(dict(case) for case in additional_cases)

    records: list[ArtifactRecord] = []
    for index, case in enumerate(cases, start=1):
        records.append(
            solve_case(
                case_id=f"constraint-case-{index:03d}",
                constraints=case["constraints"],
                source_function=case.get("source_function"),
            )
        )

    destination = Path(output_path)
    save_jsonl(destination, records)
    satisfiable = sum(
        1 for record in records if record.data.get("satisfiable") is True
    )
    unsatisfiable = sum(
        1 for record in records if record.data.get("satisfiable") is False
    )
    return ConstraintResult(
        cases=len(records),
        satisfiable=satisfiable,
        unsatisfiable=unsatisfiable,
        output_path=destination,
    )
