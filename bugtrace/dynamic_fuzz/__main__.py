"""Standalone entry point for differential fuzzing."""

from __future__ import annotations

import argparse
from pathlib import Path

from .models import packaging_scenarios
from .pipeline import run_differential_fuzz


def main() -> None:
    parser = argparse.ArgumentParser(description="Run cross-version differential fuzzing")
    parser.add_argument("--old-source", required=True, type=Path)
    parser.add_argument("--new-source", required=True, type=Path)
    parser.add_argument("--old-version", default="old")
    parser.add_argument("--new-version", default="new")
    parser.add_argument("--max-examples", type=int, default=50)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/processed/differential_cases.jsonl"),
    )
    args = parser.parse_args()

    result = run_differential_fuzz(
        args.old_source,
        args.new_source,
        output_path=args.output,
        scenarios=packaging_scenarios(),
        old_version=args.old_version,
        new_version=args.new_version,
        max_examples=args.max_examples,
    )
    print(
        f"fuzz: {result.scenarios} scenarios, {result.cases} differential cases"
    )


if __name__ == "__main__":
    main()
