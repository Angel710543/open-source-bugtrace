from __future__ import annotations

import subprocess
from pathlib import Path

from bugtrace.common import ArtifactRecord, RecordType, save_jsonl
from bugtrace.static_analysis import analyze_file_change, analyze_repository


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_ast_libcst_extracts_changed_function_facts() -> None:
    before = """
def contains(version, minimum):
    if version > minimum:
        return parse(version)
    return False

def removed(value):
    return value
"""
    after = """
def contains(version, minimum, *, inclusive=False):
    if version >= minimum:
        return parse_version(version)
    return False

def added(value):
    return value + 1
"""
    records = analyze_file_change(
        commit_id="abcdef123456",
        file_path="pkg/specifiers.py",
        before_source=before,
        after_source=after,
    )
    by_type = {record.data["change_type"]: record for record in records}

    assert set(by_type) == {
        "signature_changed",
        "condition_changed",
        "call_relation_changed",
        "function_added",
        "function_removed",
    }
    condition = by_type["condition_changed"].data
    assert condition["function"] == "contains"
    assert condition["before"] == "version > minimum"
    assert condition["after"] == "version >= minimum"
    signature = by_type["signature_changed"].data
    assert "inclusive=False" in signature["parameters_after"][-1]
    calls = by_type["call_relation_changed"].data
    assert calls["calls_before"] == ["parse"]
    assert calls["calls_after"] == ["parse_version"]
    assert by_type["function_added"].data["function"] == "added"
    assert by_type["function_removed"].data["function"] == "removed"


def test_repository_static_analysis_uses_bugfix_link(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.test")
    module = repo / "pkg"
    module.mkdir()
    source = module / "logic.py"
    source.write_text("def check(x):\n    return x > 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Initial")
    first = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    source.write_text(
        "def check(x):\n    if x >= 1:\n        return True\n    return False\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "fix: boundary")
    second = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert first != second

    links = tmp_path / "bugfix_links.jsonl"
    save_jsonl(
        links,
        [
            ArtifactRecord(
                id="link-1",
                type=RecordType.BUGFIX_LINK,
                source="test",
                data={"commit_id": second, "files": ["pkg/logic.py"]},
            )
        ],
    )
    output = tmp_path / "static.jsonl"
    result = analyze_repository(repo, links_path=links, output_path=output)

    assert result.commits_analyzed == 1
    assert result.files_analyzed == 1
    assert result.findings >= 1
    assert output.exists()
