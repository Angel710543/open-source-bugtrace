"""Standalone entry point for Z3 constraint case generation."""

from __future__ import annotations

import argparse
from pathlib import Path

from .cases import run_constraint_cases


def main() -> None:
    parser = argparse.ArgumentParser(description="Solve BugTrace version constraints")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/processed/constraint_cases.jsonl"),
    )
    parser.add_argument("--input", type=Path)
    args = parser.parse_args()

    result = run_constraint_cases(args.output, input_path=args.input)
    print(
        f"constraints: {result.cases} cases, {result.satisfiable} satisfiable, "
        f"{result.unsatisfiable} unsatisfiable"
    )


if __name__ == "__main__":
    main()
