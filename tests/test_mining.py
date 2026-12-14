from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bugtrace.common import load_jsonl
from bugtrace.mining import (
    build_bugfix_links,
    collect_git_commits,
    collect_issues,
    collect_repository_data,
    extract_issue_references,
    is_bugfix_commit,
)
from bugtrace.mining.github import GitHubClient


def _git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return completed.stdout.strip()


def _make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test Author")
    _git(repo, "config", "user.email", "test@example.test")

    source = repo / "src"
    source.mkdir()
    (source / "parser.py").write_text(
        "def parse(value):\n    return value > 0\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Initial parser")

    (source / "parser.py").write_text(
        "def parse(value):\n    return value >= 0\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(
        repo,
        "commit",
        "-m",
        "fix(parser): reject negative values\n\nCloses #12",
    )
    return repo


def _load_plain_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_collect_git_commits_and_bugfix_identification(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    commits = collect_git_commits(repo, branch="main")

    assert len(commits) == 2
    latest = commits[0]
    assert latest["subject"].startswith("fix(parser)")
    assert latest["files"] == ["src/parser.py"]
    assert latest["insertions"] == 1
    assert latest["deletions"] == 1
    assert is_bugfix_commit(latest)
    assert not is_bugfix_commit(commits[1])


def test_issue_link_resolution_by_reference_and_commit_hash() -> None:
    now = datetime.now(timezone.utc)
    commits = [
        {
            "commit_id": "abcdef1234567890",
            "commit_date": now.isoformat(),
            "subject": "fix: boundary handling",
            "message": "fix: boundary handling\n\nCloses #12",
            "body": "Closes #12",
            "parents": ["parent"],
            "files": ["pkg/a.py"],
            "author": "dev",
        },
        {
            "commit_id": "1234567890abcdef",
            "commit_date": (now + timedelta(days=1)).isoformat(),
            "subject": "Fix wildcard mismatch",
            "message": "Fix wildcard mismatch",
            "body": "",
            "parents": ["parent"],
            "files": ["pkg/b.py"],
            "author": "dev2",
        },
    ]
    issues = [
        {
            "issue_number": 12,
            "title": "Boundary issue",
            "body": "A boundary problem.",
            "created_at": (now - timedelta(days=2)).isoformat(),
            "comments": [],
            "labels": ["bug"],
            "url": "https://example.test/12",
        },
        {
            "issue_number": 34,
            "title": "Wildcard mismatch",
            "body": (
                "This was caused by commit 1234567890abcdef "
                "and needs a fix."
            ),
            "created_at": (now - timedelta(days=1)).isoformat(),
            "comments": [],
            "labels": ["bug"],
            "url": "https://example.test/34",
        },
    ]

    links = build_bugfix_links(
        commits,
        issues,
        target_repo="example/project",
    )
    methods = {
        (record.data["issue_number"], record.data["link_method"])
        for record in links
    }

    assert (12, "explicit_reference") in methods
    assert (34, "commit_reference") in methods
    assert extract_issue_references("Fixes #7 and closes #8") == [7, 8]
    assert commits[0]["linked_issues"] == [12]
    assert commits[1]["linked_issues"] == [34]


class _FakeResponse:
    def __init__(self, payload, headers=None, status_code=200) -> None:
        self._payload = payload
        self.headers = headers or {"X-RateLimit-Remaining": "50"}
        self.status_code = status_code
        self.text = ""

    def json(self):
        return self._payload


class _FakeSession:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def get(self, url: str, **kwargs):
        self.urls.append(url)

        if url.endswith("/issues"):
            return _FakeResponse(
                [
                    {
                        "number": 5,
                        "title": "Parser bug",
                        "html_url": "https://example.test/5",
                        "state": "closed",
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-01-02T00:00:00Z",
                        "closed_at": "2026-01-02T00:00:00Z",
                        "user": {"login": "reporter"},
                        "labels": [{"name": "bug", "color": "ff0000"}],
                        "comments": 1,
                        "body": "Broken parser",
                    },
                    {
                        "number": 6,
                        "title": "Pull request",
                        "pull_request": {
                            "url": "https://example.test/pr/6"
                        },
                    },
                ]
            )

        return _FakeResponse(
            [
                {
                    "id": 9,
                    "user": {"login": "maintainer"},
                    "created_at": "2026-01-01T12:00:00Z",
                    "updated_at": "2026-01-01T12:00:00Z",
                    "body": "Confirmed",
                    "html_url": "https://example.test/5#comment",
                }
            ]
        )


def test_github_issue_collection_includes_labels_and_comments() -> None:
    session = _FakeSession()
    client = GitHubClient(
        token="token",
        session=session,  # type: ignore[arg-type]
    )
    issues = collect_issues(client, "example/project", max_issues=10)

    assert len(issues) == 1
    assert issues[0]["issue_number"] == 5
    assert issues[0]["labels"] == ["bug"]
    assert issues[0]["comments"][0]["body"] == "Confirmed"
    assert any(
        url.endswith("/issues/5/comments")
        for url in session.urls
    )


def test_mining_pipeline_writes_jsonl_and_csv(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)

    result = collect_repository_data(
        repo,
        target_repo="example/project",
        include_github=False,
        output_dir=tmp_path / "processed",
    )

    assert result.commits == 2
    assert result.bugfix_commits == 1
    assert result.issues == 0
    assert result.bugfix_links == 0

    commit_records = _load_plain_jsonl(result.commits_path)
    issue_records = _load_plain_jsonl(result.issues_path)

    assert len(commit_records) == 2
    assert commit_records[0]["type"] == "commit"
    assert issue_records == []
    assert load_jsonl(result.links_path) == []

    assert (tmp_path / "processed" / "commits.csv").exists()
    assert (tmp_path / "processed" / "issues.csv").exists()