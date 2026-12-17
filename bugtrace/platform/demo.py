"""Self-contained demo dataset for offline classroom presentations."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bugtrace.common import ArtifactRecord, RecordType, save_jsonl
from bugtrace.constraints import run_constraint_cases
from bugtrace.dynamic_fuzz import demo_scenarios, run_differential_fuzz

from .charts import generate_charts
from .db import import_data_dir

DEMO_SOURCE = "pypa/packaging (demo)"


@dataclass(slots=True)
class DemoResult:
    data_dir: Path
    db_path: Path
    chart_dir: Path
    counts: dict[str, int]
    differential_cases: int


def _record(
    record_id: str,
    record_type: RecordType,
    data: dict[str, Any],
) -> ArtifactRecord:
    return ArtifactRecord(
        id=record_id,
        type=record_type,
        source=DEMO_SOURCE,
        data=data,
    )


def _demo_mining_records() -> tuple[
    list[ArtifactRecord],
    list[ArtifactRecord],
    list[ArtifactRecord],
]:
    commits_raw = [
        {
            "commit_id": "demo0001a2b3c4d5",
            "commit_date": "2025-09-08T09:20:00+00:00",
            "author": "Maya Chen",
            "author_email": "maya@example.test",
            "subject": "Fix specifier handling for prerelease versions",
            "message": "Fix specifier handling for prerelease versions\n\nCloses #101.",
            "files": ["src/packaging/specifiers.py", "tests/test_specifiers.py"],
            "files_changed": 2,
            "insertions": 34,
            "deletions": 11,
            "is_bugfix": True,
            "linked_issues": [101],
        },
        {
            "commit_id": "demo0002b3c4d5e6",
            "commit_date": "2025-10-19T14:05:00+00:00",
            "author": "Noah Patel",
            "author_email": "noah@example.test",
            "subject": "fix(version): preserve epoch ordering in comparison keys",
            "message": "fix(version): preserve epoch ordering in comparison keys\n\nFixes #102.",
            "files": ["src/packaging/version.py", "tests/test_version.py"],
            "files_changed": 2,
            "insertions": 28,
            "deletions": 14,
            "is_bugfix": True,
            "linked_issues": [102],
        },
        {
            "commit_id": "demo0003c4d5e6f7",
            "commit_date": "2025-11-23T11:40:00+00:00",
            "author": "Maya Chen",
            "author_email": "maya@example.test",
            "subject": "docs: clarify compatible release examples",
            "message": "docs: clarify compatible release examples",
            "files": ["docs/specifiers.md"],
            "files_changed": 1,
            "insertions": 19,
            "deletions": 4,
            "is_bugfix": False,
            "linked_issues": [],
        },
        {
            "commit_id": "demo0004d5e6f7a8",
            "commit_date": "2026-01-16T08:15:00+00:00",
            "author": "Lina Ortiz",
            "author_email": "lina@example.test",
            "subject": "Fix wildcard exclusion edge case",
            "message": "Fix wildcard exclusion edge case\n\nResolves #103.",
            "files": ["src/packaging/specifiers.py", "tests/test_specifiers.py"],
            "files_changed": 2,
            "insertions": 41,
            "deletions": 7,
            "is_bugfix": True,
            "linked_issues": [103],
        },
        {
            "commit_id": "demo0005e6f7a8b9",
            "commit_date": "2026-02-12T16:30:00+00:00",
            "author": "Noah Patel",
            "author_email": "noah@example.test",
            "subject": "refactor: simplify marker evaluation helpers",
            "message": "refactor: simplify marker evaluation helpers",
            "files": ["src/packaging/markers.py"],
            "files_changed": 1,
            "insertions": 22,
            "deletions": 26,
            "is_bugfix": False,
            "linked_issues": [],
        },
        {
            "commit_id": "demo0006f7a8b9c0",
            "commit_date": "2026-03-21T10:10:00+00:00",
            "author": "Avery Kim",
            "author_email": "avery@example.test",
            "subject": "Fix requirement parser URL handling",
            "message": "Fix requirement parser URL handling\n\nCloses #104.",
            "files": ["src/packaging/requirements.py", "tests/test_requirements.py"],
            "files_changed": 2,
            "insertions": 37,
            "deletions": 12,
            "is_bugfix": True,
            "linked_issues": [104],
        },
        {
            "commit_id": "demo0007a8b9c0d1",
            "commit_date": "2026-05-04T13:25:00+00:00",
            "author": "Lina Ortiz",
            "author_email": "lina@example.test",
            "subject": "fix: reject invalid local version separators",
            "message": "fix: reject invalid local version separators\n\nFixes #105.",
            "files": ["src/packaging/version.py", "tests/test_version.py"],
            "files_changed": 2,
            "insertions": 31,
            "deletions": 9,
            "is_bugfix": True,
            "linked_issues": [105],
        },
        {
            "commit_id": "demo0008b9c0d1e2",
            "commit_date": "2026-07-18T07:50:00+00:00",
            "author": "Maya Chen",
            "author_email": "maya@example.test",
            "subject": "ci: update test matrix",
            "message": "ci: update test matrix",
            "files": [".github/workflows/tests.yml"],
            "files_changed": 1,
            "insertions": 8,
            "deletions": 5,
            "is_bugfix": False,
            "linked_issues": [],
        },
        {
            "commit_id": "demo0009c0d1e2f3",
            "commit_date": "2026-09-09T12:00:00+00:00",
            "author": "Noah Patel",
            "author_email": "noah@example.test",
            "subject": "Fix compatible release upper bound",
            "message": "Fix compatible release upper bound\n\nFixes #106.",
            "files": ["src/packaging/specifiers.py", "src/packaging/utils.py"],
            "files_changed": 2,
            "insertions": 44,
            "deletions": 18,
            "is_bugfix": True,
            "linked_issues": [106],
        },
        {
            "commit_id": "demo0010d1e2f3a4",
            "commit_date": "2026-11-02T15:35:00+00:00",
            "author": "Avery Kim",
            "author_email": "avery@example.test",
            "subject": "Add regression coverage for specifier boundaries",
            "message": "Add regression coverage for specifier boundaries",
            "files": ["tests/test_specifiers.py"],
            "files_changed": 1,
            "insertions": 53,
            "deletions": 3,
            "is_bugfix": False,
            "linked_issues": [],
        },
    ]
    issues_raw = [
        {
            "issue_number": 101,
            "title": "Prerelease versions bypass specifier exclusion",
            "url": "https://github.com/pypa/packaging/issues/101",
            "state": "closed",
            "created_at": "2025-08-29T10:00:00+00:00",
            "closed_at": "2025-09-08T09:25:00+00:00",
            "author": "reporter-one",
            "labels": ["bug", "specifiers"],
            "comments_count": 2,
            "comments_complete": True,
            "body": "A prerelease candidate is accepted when it should be excluded.",
            "comments": [
                {
                    "author": "maintainer",
                    "created_at": "2025-09-01T09:00:00+00:00",
                    "body": "Reproduced with a dev release and a strict lower bound.",
                },
                {
                    "author": "Maya Chen",
                    "created_at": "2025-09-08T09:26:00+00:00",
                    "body": "Fixed in demo0001a2b3c4d5.",
                },
            ],
        },
        {
            "issue_number": 102,
            "title": "Epoch ordering differs between parsed versions",
            "url": "https://github.com/pypa/packaging/issues/102",
            "state": "closed",
            "created_at": "2025-10-02T11:00:00+00:00",
            "closed_at": "2025-10-19T14:10:00+00:00",
            "author": "reporter-two",
            "labels": ["bug", "version"],
            "comments_count": 1,
            "comments_complete": True,
            "body": "Comparison keys lose the epoch position.",
            "comments": [
                {
                    "author": "Noah Patel",
                    "created_at": "2025-10-19T14:11:00+00:00",
                    "body": "Comparison keys now preserve epoch ordering.",
                }
            ],
        },
        {
            "issue_number": 103,
            "title": "Wildcard exclusion matches neighboring releases",
            "url": "https://github.com/pypa/packaging/issues/103",
            "state": "closed",
            "created_at": "2026-01-05T08:30:00+00:00",
            "closed_at": "2026-01-16T08:20:00+00:00",
            "author": "reporter-three",
            "labels": ["bug", "specifiers"],
            "comments_count": 2,
            "comments_complete": True,
            "body": "A not-equal wildcard incorrectly excludes versions outside its prefix.",
            "comments": [
                {
                    "author": "maintainer",
                    "created_at": "2026-01-07T12:00:00+00:00",
                    "body": "The prefix comparison needs an epoch check.",
                },
                {
                    "author": "Lina Ortiz",
                    "created_at": "2026-01-16T08:21:00+00:00",
                    "body": "Boundary case added to the regression suite.",
                },
            ],
        },
        {
            "issue_number": 104,
            "title": "Requirement parser drops direct URL extras",
            "url": "https://github.com/pypa/packaging/issues/104",
            "state": "closed",
            "created_at": "2026-03-09T13:20:00+00:00",
            "closed_at": "2026-03-21T10:15:00+00:00",
            "author": "reporter-four",
            "labels": ["bug", "requirements"],
            "comments_count": 1,
            "comments_complete": True,
            "body": "Extras are missing when a requirement uses a direct URL.",
            "comments": [
                {
                    "author": "Avery Kim",
                    "created_at": "2026-03-21T10:16:00+00:00",
                    "body": "Parser now preserves extras for URL requirements.",
                }
            ],
        },
        {
            "issue_number": 105,
            "title": "Invalid local version separators are accepted",
            "url": "https://github.com/pypa/packaging/issues/105",
            "state": "closed",
            "created_at": "2026-04-21T09:10:00+00:00",
            "closed_at": "2026-05-04T13:30:00+00:00",
            "author": "reporter-five",
            "labels": ["bug", "version"],
            "comments_count": 2,
            "comments_complete": True,
            "body": "Two local separators in a row are incorrectly accepted.",
            "comments": [
                {
                    "author": "maintainer",
                    "created_at": "2026-04-22T08:00:00+00:00",
                    "body": "This is a regression from the previous parser cleanup.",
                },
                {
                    "author": "Lina Ortiz",
                    "created_at": "2026-05-04T13:31:00+00:00",
                    "body": "Validation now rejects repeated separators.",
                },
            ],
        },
        {
            "issue_number": 106,
            "title": "Compatible release allows the next minor series",
            "url": "https://github.com/pypa/packaging/issues/106",
            "state": "closed",
            "created_at": "2026-08-25T15:00:00+00:00",
            "closed_at": "2026-09-09T12:05:00+00:00",
            "author": "reporter-six",
            "labels": ["bug", "specifiers", "constraints"],
            "comments_count": 1,
            "comments_complete": True,
            "body": "The compatible release upper bound is one minor series too high.",
            "comments": [
                {
                    "author": "Noah Patel",
                    "created_at": "2026-09-09T12:06:00+00:00",
                    "body": "Upper bound is now derived from the penultimate release segment.",
                }
            ],
        },
    ]

    commit_records = [
        _record(
            f"commit-{item['commit_id'][:12]}",
            RecordType.COMMIT,
            item,
        )
        for item in commits_raw
    ]
    issue_records = [
        _record(
            f"issue-{item['issue_number']}",
            RecordType.ISSUE,
            item,
        )
        for item in issues_raw
    ]
    issue_map = {item["issue_number"]: item for item in issues_raw}
    methods = {
        101: ("explicit_reference", 1.0),
        102: ("explicit_reference", 1.0),
        103: ("explicit_reference", 1.0),
        104: ("explicit_reference", 1.0),
        105: ("explicit_reference", 1.0),
        106: ("explicit_reference", 1.0),
    }
    link_records: list[ArtifactRecord] = []
    for commit in commits_raw:
        for issue_number in commit["linked_issues"]:
            issue = issue_map[issue_number]
            method, confidence = methods[issue_number]
            link_records.append(
                _record(
                    f"bugfix-{issue_number}-{commit['commit_id'][:12]}",
                    RecordType.BUGFIX_LINK,
                    {
                        "issue_number": issue_number,
                        "issue_title": issue["title"],
                        "issue_url": issue["url"],
                        "issue_created_at": issue["created_at"],
                        "issue_closed_at": issue["closed_at"],
                        "issue_state": issue["state"],
                        "issue_labels": issue["labels"],
                        "issue_comments": issue["comments"],
                        "commit_id": commit["commit_id"],
                        "commit_date": commit["commit_date"],
                        "commit_message": commit["message"],
                        "author": commit["author"],
                        "files": commit["files"],
                        "link_method": method,
                        "confidence": confidence,
                    },
                )
            )
    link_records.sort(
        key=lambda item: str(item.data.get("commit_date") or ""),
        reverse=True,
    )
    return commit_records, issue_records, link_records


def _demo_static_findings() -> list[ArtifactRecord]:
    rows = [
        {
            "id": "static-demo-001",
            "commit_id": "demo0001a2b3c4d5",
            "file": "src/packaging/specifiers.py",
            "function": "Specifier._compare_compatible",
            "line": 284,
            "before": "not prerelease and version >= lower",
            "after": "not prereleases and version >= lower",
            "change_type": "condition_changed",
            "parameters_before": ["self", "prospective"],
            "parameters_after": ["self", "prospective"],
            "conditions_before": ["not prerelease and version >= lower"],
            "conditions_after": ["not prereleases and version >= lower"],
            "calls_before": ["Version", "self._compare_less_than", "self._compare_greater_than"],
            "calls_after": ["Version", "self._compare_less_than", "self._compare_greater_than"],
        },
        {
            "id": "static-demo-002",
            "commit_id": "demo0001a2b3c4d5",
            "file": "src/packaging/specifiers.py",
            "function": "Specifier._compare_not_equal_star",
            "line": 318,
            "before": "version.epoch != prefix.epoch",
            "after": "version.epoch == prefix.epoch and not version.release.startswith(prefix.release)",
            "change_type": "condition_changed",
            "parameters_before": ["self", "prospective"],
            "parameters_after": ["self", "prospective"],
            "conditions_before": ["version.epoch != prefix.epoch"],
            "conditions_after": [
                "version.epoch == prefix.epoch and not version.release.startswith(prefix.release)"
            ],
            "calls_before": ["Version", "self._compare_equal_star"],
            "calls_after": ["Version", "self._compare_equal_star"],
        },
        {
            "id": "static-demo-003",
            "commit_id": "demo0002b3c4d5e6",
            "file": "src/packaging/version.py",
            "function": "Version._cmpkey",
            "line": 562,
            "before": "(release, pre, post, dev, local)",
            "after": "(epoch, release, pre, post, dev, local)",
            "change_type": "call_relation_changed",
            "parameters_before": ["self"],
            "parameters_after": ["self"],
            "conditions_before": [],
            "conditions_after": [],
            "calls_before": ["_cmpkey", "_parse_letter_version"],
            "calls_after": ["_cmpkey", "_parse_letter_version", "_parse_local_version"],
        },
        {
            "id": "static-demo-004",
            "commit_id": "demo0004d5e6f7a8",
            "file": "src/packaging/specifiers.py",
            "function": "Specifier._compare_not_equal_star",
            "line": 327,
            "before": "return not version.release[: len(prefix.release)] == prefix.release",
            "after": "return version.epoch != prefix.epoch or not version.release.startswith(prefix.release)",
            "change_type": "condition_changed",
            "parameters_before": ["self", "prospective"],
            "parameters_after": ["self", "prospective"],
            "conditions_before": ["version.release[:len(prefix.release)] == prefix.release"],
            "conditions_after": ["version.epoch != prefix.epoch"],
            "calls_before": ["Version"],
            "calls_after": ["Version"],
        },
        {
            "id": "static-demo-005",
            "commit_id": "demo0006f7a8b9c0",
            "file": "src/packaging/requirements.py",
            "function": "Requirement.__init__",
            "line": 73,
            "before": "(self, requirement_string: str)",
            "after": "(self, requirement_string: str, *, _parse_metadata: bool = True)",
            "change_type": "signature_changed",
            "parameters_before": ["self", "requirement_string: str"],
            "parameters_after": [
                "self",
                "requirement_string: str",
                "_parse_metadata: bool = True",
            ],
            "conditions_before": ["not requirement_string.strip()"],
            "conditions_after": ["not requirement_string.strip()"],
            "calls_before": ["Parser", "Requirement._parse_requirement"],
            "calls_after": ["Parser", "Requirement._parse_requirement", "Requirement._parse_url"],
        },
        {
            "id": "static-demo-006",
            "commit_id": "demo0006f7a8b9c0",
            "file": "src/packaging/requirements.py",
            "function": "Requirement._parse_url",
            "line": 214,
            "before": "",
            "after": "(self) -> None",
            "change_type": "function_added",
            "parameters_before": [],
            "parameters_after": ["self"],
            "conditions_before": [],
            "conditions_after": ["url.endswith('.whl')"],
            "calls_before": [],
            "calls_after": ["urlsplit", "parse_requirement"],
        },
        {
            "id": "static-demo-007",
            "commit_id": "demo0007a8b9c0d1",
            "file": "src/packaging/version.py",
            "function": "Version.__init__",
            "line": 312,
            "before": "if match is None: raise InvalidVersion",
            "after": "if match is None or '--' in local_segment: raise InvalidVersion",
            "change_type": "condition_changed",
            "parameters_before": ["self", "version: str"],
            "parameters_after": ["self", "version: str"],
            "conditions_before": ["match is None"],
            "conditions_after": ["match is None or '--' in local_segment"],
            "calls_before": ["_regex.search", "InvalidVersion"],
            "calls_after": ["_regex.search", "InvalidVersion"],
        },
        {
            "id": "static-demo-008",
            "commit_id": "demo0009c0d1e2f3",
            "file": "src/packaging/specifiers.py",
            "function": "Specifier._compare_compatible",
            "line": 296,
            "before": "prefix = _version_join(version.release[:-1])",
            "after": "prefix = _version_join(version.release[:-1]) + '.*'",
            "change_type": "function_changed",
            "parameters_before": ["self", "prospective"],
            "parameters_after": ["self", "prospective"],
            "conditions_before": ["version.release"],
            "conditions_after": ["len(version.release) > 1"],
            "calls_before": ["_version_join", "Specifier"],
            "calls_after": ["_version_join", "Specifier", "self._compare_equal_star"],
        },
        {
            "id": "static-demo-009",
            "commit_id": "demo0009c0d1e2f3",
            "file": "src/packaging/utils.py",
            "function": "canonicalize_version",
            "line": 105,
            "before": "return str(Version(version))",
            "after": "return _TrimmedRelease(version).__str__()",
            "change_type": "call_relation_changed",
            "parameters_before": ["version: str", "strip_trailing_zero: bool = True"],
            "parameters_after": ["version: str", "strip_trailing_zero: bool = True"],
            "conditions_before": ["not version"],
            "conditions_after": ["not version"],
            "calls_before": ["Version", "str"],
            "calls_after": ["Version", "_TrimmedRelease", "str"],
        },
    ]
    records: list[ArtifactRecord] = []
    for row in rows:
        payload = dict(row)
        record_id = payload.pop("id")
        records.append(_record(record_id, RecordType.STATIC_FINDING, payload))
    return records


def run_demo(
    output_dir: str | Path = "data/demo",
    *,
    max_examples: int = 12,
) -> DemoResult:
    """Create a complete offline demo dataset, SQLite DB, and charts."""

    data_root = Path(output_dir).resolve()
    processed = data_root / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    commits, issues, links = _demo_mining_records()
    save_jsonl(processed / "commits.jsonl", commits)
    save_jsonl(processed / "issues.jsonl", issues)
    save_jsonl(processed / "bugfix_links.jsonl", links)
    save_jsonl(processed / "static_findings.jsonl", _demo_static_findings())
    run_constraint_cases(processed / "constraint_cases.jsonl")

    fixture_root = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "demo_packages"
    old_source = fixture_root / "v1"
    new_source = fixture_root / "v2"
    differential_count = 0
    if old_source.exists() and new_source.exists():
        result = run_differential_fuzz(
            old_source,
            new_source,
            output_path=processed / "differential_cases.jsonl",
            scenarios=demo_scenarios(),
            old_version="demo-1.0.0",
            new_version="demo-2.0.0",
            max_examples=max_examples,
        )
        differential_count = result.cases
    else:  # pragma: no cover - only for an installed wheel without tests
        save_jsonl(processed / "differential_cases.jsonl", [])

    db_path = data_root / "bugtrace.db"
    counts = import_data_dir(data_root, db_path)
    chart_dir = data_root / "charts"
    generate_charts(db_path, chart_dir)
    return DemoResult(
        data_dir=data_root,
        db_path=db_path,
        chart_dir=chart_dir,
        counts=counts,
        differential_cases=differential_count,
    )
