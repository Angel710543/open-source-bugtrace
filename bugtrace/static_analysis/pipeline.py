"""Repository-level static-analysis pipeline."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bugtrace.common import ArtifactRecord, RecordType, load_jsonl, save_jsonl
from bugtrace.mining.git import first_parent, show_file

from .analyzer import analyze_file_change


@dataclass(slots=True)
class StaticAnalysisResult:
    """Summary returned by a complete static-analysis run."""

    commits_analyzed: int
    files_analyzed: int
    findings: int
    output_path: Path


def _collect_change_targets(
    links_path: str | Path | None,
    commits_path: str | Path | None,
) -> "OrderedDict[str, set[str]]":
    targets: "OrderedDict[str, set[str]]" = OrderedDict()

    if links_path is not None and Path(links_path).exists():
        for record in load_jsonl(links_path):
            if record["type"] != RecordType.BUGFIX_LINK.value:
                continue
            data = record["data"]
            commit_id = str(data.get("commit_id") or "")
            if not commit_id:
                continue
            targets.setdefault(commit_id, set()).update(
                str(path) for path in data.get("files", []) if str(path).endswith(".py")
            )

    if commits_path is not None and Path(commits_path).exists():
        for record in load_jsonl(commits_path):
            if record["type"] != "commit":
                continue
            data = record["data"]
            if not data.get("is_bugfix"):
                continue
            commit_id = str(data.get("commit_id") or "")
            if not commit_id:
                continue
            files = targets.setdefault(commit_id, set())
            files.update(
                str(path)
                for path in data.get("files", [])
                if str(path).endswith(".py")
            )

    return targets


def analyze_repository(
    repo_path: str | Path,
    *,
    links_path: str | Path | None = None,
    commits_path: str | Path | None = None,
    output_path: str | Path = "data/processed/static_findings.jsonl",
    max_commits: int | None = None,
) -> StaticAnalysisResult:
    """Analyze functions modified by bug-fix commits."""

    repo = Path(repo_path).resolve()
    targets = _collect_change_targets(links_path, commits_path)
    if not targets:
        default_links = Path("data/processed/bugfix_links.jsonl")
        default_commits = Path("data/processed/commits.jsonl")
        if links_path is None and default_links.exists():
            targets = _collect_change_targets(default_links, None)
        if not targets and commits_path is None and default_commits.exists():
            targets = _collect_change_targets(None, default_commits)

    findings: list[ArtifactRecord] = []
    files_analyzed = 0
    commits_analyzed = 0

    for commit_id, files in targets.items():
        if max_commits is not None and commits_analyzed >= max_commits:
            break
        commits_analyzed += 1
        parent = first_parent(repo, commit_id)
        for file_path in sorted(files):
            before = show_file(repo, parent, file_path) if parent else None
            after = show_file(repo, commit_id, file_path)
            if before is None and after is None:
                continue
            files_analyzed += 1
            findings.extend(
                analyze_file_change(
                    commit_id=commit_id,
                    file_path=file_path,
                    before_source=before,
                    after_source=after,
                )
            )

    destination = Path(output_path)
    save_jsonl(destination, findings)
    return StaticAnalysisResult(
        commits_analyzed=commits_analyzed,
        files_analyzed=files_analyzed,
        findings=len(findings),
        output_path=destination,
    )
