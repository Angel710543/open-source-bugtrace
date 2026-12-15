"""Standalone entry point for static analysis."""

from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import analyze_repository


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze changed Python functions")
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--links", type=Path)
    parser.add_argument("--commits", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data/processed/static_findings.jsonl"),
    )
    parser.add_argument("--max-commits", type=int)
    args = parser.parse_args()

    result = analyze_repository(
        args.repo,
        links_path=args.links,
        commits_path=args.commits,
        output_path=args.output,
        max_commits=args.max_commits,
    )
    print(
        f"static: {result.commits_analyzed} commits, "
        f"{result.files_analyzed} files, {result.findings} findings"
    )


if __name__ == "__main__":
    main()
