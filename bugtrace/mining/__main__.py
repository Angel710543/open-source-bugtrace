"""Standalone entry point for repository mining."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from .pipeline import collect_repository_data


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Collect BugTrace repository data"
    )
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--target", default="pypa/packaging")
    parser.add_argument("--branch", default="main")
    parser.add_argument("--lookback-years", type=int, default=3)
    parser.add_argument("--max-commits", type=int, default=500)
    parser.add_argument("--max-issues", type=int, default=100)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed"),
    )
    parser.add_argument("--no-github", action="store_true")
    args = parser.parse_args()

    result = collect_repository_data(
        args.repo,
        target_repo=args.target,
        branch=args.branch,
        lookback_years=args.lookback_years,
        max_commits=args.max_commits,
        max_issues=args.max_issues,
        token=os.getenv("GITHUB_TOKEN"),
        include_github=not args.no_github,
        output_dir=args.output_dir,
    )

    print(
        f"mine: {result.commits} commits, "
        f"{result.bugfix_commits} bugfix commits, "
        f"{result.issues} issues, "
        f"{result.bugfix_links} links"
    )
    if result.github_error:
        print(f"warning: GitHub collection skipped: {result.github_error}")


if __name__ == "__main__":
    main()