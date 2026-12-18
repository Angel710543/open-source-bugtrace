"""Unified end-to-end BugTrace pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from bugtrace.common import load_jsonl
from bugtrace.constraints import run_constraint_cases
from bugtrace.dynamic_fuzz import packaging_scenarios, run_differential_fuzz
from bugtrace.mining import (
    collect_repository_data,
    detect_python_import_root,
    ensure_repository,
    first_parent,
    materialize_git_ref,
)
from bugtrace.static_analysis import analyze_repository

from .charts import generate_charts
from .db import import_data_dir


def _latest_bugfix_commit(
    links_path: Path,
    commits_path: Path,
) -> str | None:
    if links_path.exists():
        links = load_jsonl(links_path)
        for record in links:
            commit_id = record.get("data", {}).get("commit_id")
            if commit_id:
                return str(commit_id)
    if commits_path.exists():
        for record in load_jsonl(commits_path):
            data = record.get("data", {})
            if data.get("is_bugfix") and data.get("commit_id"):
                return str(data["commit_id"])
    return None


def run_full_pipeline(
    config: dict[str, Any],
    *,
    repo_path: str | Path | None = None,
    data_dir: str | Path = "data",
    token: str | None = None,
    include_github: bool = True,
    skip_mine: bool = False,
    skip_dynamic: bool = False,
    old_source: str | Path | None = None,
    new_source: str | Path | None = None,
    old_ref: str | None = None,
    new_ref: str | None = None,
    max_examples: int | None = None,
) -> dict[str, Any]:
    """Run mining, analysis, database import, and chart generation."""

    root = Path(data_dir).resolve()
    processed = root / "processed"
    raw = root / "raw"
    processed.mkdir(parents=True, exist_ok=True)
    raw.mkdir(parents=True, exist_ok=True)

    target = str(config.get("target_repo", "pypa/packaging"))
    branch = str(config.get("target_branch", "main"))
    repository = ensure_repository(
        repo_path or raw / "packaging-source",
        f"https://github.com/{target}.git",
        branch=branch,
        clone=True,
    )

    mining_summary: dict[str, Any] | None = None
    if not skip_mine:
        mined = collect_repository_data(
            repository,
            target_repo=target,
            branch=branch,
            lookback_years=int(config.get("lookback_years", 3)),
            max_commits=int(config.get("max_commits", 500)),
            max_issues=int(config.get("max_issues", 100)),
            token=token,
            timeout=int(config.get("timeout_seconds", 30)),
            include_github=include_github,
            output_dir=processed,
        )
        mining_summary = {
            "commits": mined.commits,
            "bugfix_commits": mined.bugfix_commits,
            "issues": mined.issues,
            "bugfix_links": mined.bugfix_links,
            "github_error": mined.github_error,
        }

    static = analyze_repository(
        repository,
        links_path=processed / "bugfix_links.jsonl",
        commits_path=processed / "commits.jsonl",
        output_path=processed / "static_findings.jsonl",
        max_commits=int(config.get("max_static_commits", 150)),
    )
    constraints = run_constraint_cases(processed / "constraint_cases.jsonl")

    dynamic_summary: dict[str, Any] = {"cases": 0, "skipped": skip_dynamic}
    if not skip_dynamic:
        scenario_limit = (
            max_examples
            if max_examples is not None
            else int(config.get("max_fuzz_examples", 50))
        )
        if old_source is not None and new_source is not None:
            old_root = detect_python_import_root(old_source, "packaging")
            new_root = detect_python_import_root(new_source, "packaging")
            old_label = old_ref or "old"
            new_label = new_ref or "new"
        else:
            commit_id = _latest_bugfix_commit(
                processed / "bugfix_links.jsonl",
                processed / "commits.jsonl",
            )
            if commit_id is None:
                old_root = new_root = None
                old_label = new_label = ""
            else:
                parent = first_parent(repository, commit_id)
                if parent is None:
                    old_root = new_root = None
                    old_label = new_label = ""
                else:
                    old_label = old_ref or parent[:12]
                    new_label = new_ref or commit_id[:12]
                    old_dir = materialize_git_ref(
                        repository,
                        old_ref or parent,
                        raw / "versions" / old_label.replace("/", "_"),
                    )
                    new_dir = materialize_git_ref(
                        repository,
                        new_ref or commit_id,
                        raw / "versions" / new_label.replace("/", "_"),
                    )
                    old_root = detect_python_import_root(old_dir, "packaging")
                    new_root = detect_python_import_root(new_dir, "packaging")
        if old_root is not None and new_root is not None:
            fuzzed = run_differential_fuzz(
                old_root,
                new_root,
                output_path=processed / "differential_cases.jsonl",
                scenarios=packaging_scenarios(),
                old_version=old_label,
                new_version=new_label,
                max_examples=scenario_limit,
            )
            dynamic_summary = {
                "cases": fuzzed.cases,
                "scenarios": fuzzed.scenarios,
                "old_version": old_label,
                "new_version": new_label,
                "skipped": False,
            }
        else:
            from bugtrace.common import save_jsonl

            save_jsonl(processed / "differential_cases.jsonl", [])

    db_path = root / "bugtrace.db"
    counts = import_data_dir(root, db_path)
    chart_dir = root / "charts"
    generate_charts(db_path, chart_dir)
    return {
        "data_dir": str(root),
        "db_path": str(db_path),
        "chart_dir": str(chart_dir),
        "mining": mining_summary,
        "static": {
            "commits": static.commits_analyzed,
            "files": static.files_analyzed,
            "findings": static.findings,
        },
        "constraints": {
            "cases": constraints.cases,
            "satisfiable": constraints.satisfiable,
            "unsatisfiable": constraints.unsatisfiable,
        },
        "dynamic": dynamic_summary,
        "imported": counts,
    }


def load_config(path: str | Path | None) -> dict[str, Any]:
    if path is None:
        candidate = Path("configs/default.json")
        if not candidate.exists():
            return {}
        path = candidate
    return json.loads(Path(path).read_text(encoding="utf-8"))
