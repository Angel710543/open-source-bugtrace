"""Member 1: Git and GitHub repository data collection."""

from .git import (
    GitError,
    collect_git_commits,
    detect_python_import_root,
    ensure_repository,
    first_parent,
    materialize_git_ref,
    show_file,
)
from .github import GitHubAPIError, GitHubClient, collect_issues
from .links import (
    build_bugfix_links,
    extract_issue_references,
    is_bugfix_commit,
)
from .pipeline import MiningResult, collect_repository_data

__all__ = [
    "GitError",
    "GitHubAPIError",
    "GitHubClient",
    "MiningResult",
    "build_bugfix_links",
    "collect_git_commits",
    "collect_issues",
    "collect_repository_data",
    "detect_python_import_root",
    "ensure_repository",
    "extract_issue_references",
    "first_parent",
    "is_bugfix_commit",
    "materialize_git_ref",
    "show_file",
]