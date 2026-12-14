"""End-to-end repository mining orchestration."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from bugtrace.common import ArtifactRecord, save_jsonl, utc_now

from .git import collect_git_commits
from .github import GitHubAPIError, GitHubClient, collect_issues
from .links import build_bugfix_links


@dataclass(slots=True)
class MiningResult:
    """Summary and output paths from one mining run."""

    commits: int
    issues: int
    bugfix_links: int
    bugfix_commits: int
    commits_path: Path
    issues_path: Path
    links_path: Path
    github_error: str | None = None


def _write_envelope_jsonl(
    path: Path,
    records: list[dict[str, Any]],
) -> None:
    """Write commit/issue envelopes without changing common.RecordType."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _write_csv(
    path: Path,
    rows: list[dict[str, Any]],
    fieldnames: list[str],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=fieldnames,
            extrasaction="ignore",
        )
        writer.writeheader()

        for row in rows:
            normalized = dict(row)
            for key, value in normalized.items():
                if isinstance(value, (list, dict)):
                    normalized[key] = json.dumps(value, ensure_ascii=False)
            writer.writerow(
                {key: normalized.get(key) for key in fieldnames}
            )


def collect_repository_data(
    repo_path: str | Path,
    *,
    target_repo: str = "pypa/packaging",
    branch: str = "main",
    lookback_years: int = 3,
    max_commits: int = 500,
    max_issues: int = 100,
    token: str | None = None,
    timeout: int = 30,
    include_github: bool = True,
    strict_github: bool = False,
    output_dir: str | Path = "data/processed",
) -> MiningResult:
    """Collect Git/GitHub data and write JSONL plus CSV summaries."""

    now = datetime.now(timezone.utc)
    since_dt = now - timedelta(days=max(lookback_years, 0) * 365)
    since = since_dt.isoformat(timespec="seconds").replace("+00:00", "Z")

    processed = Path(output_dir)
    processed.mkdir(parents=True, exist_ok=True)

    commits = collect_git_commits(
        repo_path,
        branch=branch,
        since=since,
        max_commits=max_commits,
    )

    issues: list[dict[str, Any]] = []
    github_error: str | None = None

    if include_github:
        client = GitHubClient(token=token, timeout=timeout)
        try:
            issues = collect_issues(
                client,
                target_repo,
                since=since,
                max_issues=max_issues,
            )
        except GitHubAPIError as exc:
            github_error = str(exc)
            if strict_github:
                raise

    links = build_bugfix_links(
        commits,
        issues,
        target_repo=target_repo,
    )

    created_at = utc_now()
    commit_records = [
        {
            "id": f"commit-{str(commit['commit_id'])[:12]}",
            "type": "commit",
            "source": target_repo,
            "created_at": created_at,
            "status": "ok",
            "data": commit,
        }
        for commit in commits
    ]

    issue_records = [
        {
            "id": f"issue-{int(issue['issue_number'])}",
            "type": "issue",
            "source": target_repo,
            "created_at": created_at,
            "status": "ok",
            "data": issue,
        }
        for issue in issues
    ]

    commits_path = processed / "commits.jsonl"
    issues_path = processed / "issues.jsonl"
    links_path = processed / "bugfix_links.jsonl"

    _write_envelope_jsonl(commits_path, commit_records)
    _write_envelope_jsonl(issues_path, issue_records)
    save_jsonl(links_path, links)

    _write_csv(
        processed / "commits.csv",
        commits,
        [
            "commit_id",
            "commit_date",
            "author",
            "author_email",
            "subject",
            "files_changed",
            "insertions",
            "deletions",
            "is_bugfix",
            "linked_issues",
            "files",
        ],
    )

    _write_csv(
        processed / "issues.csv",
        issues,
        [
            "issue_number",
            "title",
            "state",
            "created_at",
            "closed_at",
            "author",
            "labels",
            "comments_count",
            "url",
        ],
    )

    return MiningResult(
        commits=len(commits),
        issues=len(issues),
        bugfix_links=len(links),
        bugfix_commits=sum(
            1 for commit in commits if commit.get("is_bugfix")
        ),
        commits_path=commits_path,
        issues_path=issues_path,
        links_path=links_path,
        github_error=github_error,
    )