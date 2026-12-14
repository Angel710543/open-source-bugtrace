"""Git history collection and version-tree helpers."""

from __future__ import annotations

import io
import re
import subprocess
import tarfile
from pathlib import Path
from typing import Any


class GitError(RuntimeError):
    """Raised when a Git operation cannot be completed."""


def run_git(
    repo: str | Path,
    args: list[str],
    *,
    check: bool = True,
    text: bool = True,
) -> str | bytes:
    """Run Git in *repo* and return decoded output."""

    command = ["git", "-C", str(Path(repo)), *args]
    completed = subprocess.run(command, capture_output=True, check=False)

    if check and completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise GitError(message or f"Git command failed: {' '.join(command)}")

    if text:
        return completed.stdout.decode("utf-8", errors="replace")
    return completed.stdout


def ensure_repository(
    repo_path: str | Path,
    repo_url: str,
    *,
    branch: str = "main",
    clone: bool = True,
) -> Path:
    """Return an existing checkout or clone it into *repo_path*."""

    destination = Path(repo_path).resolve()
    if (destination / ".git").exists():
        return destination

    if destination.exists() and any(destination.iterdir()):
        raise GitError(f"{destination} exists but is not a Git repository.")

    if not clone:
        raise GitError(f"{destination} is not a Git repository.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(
        [
            "git",
            "clone",
            "--filter=blob:none",
            "--branch",
            branch,
            repo_url,
            str(destination),
        ],
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise GitError(message or f"Unable to clone {repo_url}")
    return destination


def _normalize_changed_path(path: str) -> str:
    path = path.strip()
    if " => " in path:
        path = path.rsplit(" => ", 1)[-1].strip()
    return path


def collect_git_commits(
    repo_path: str | Path,
    *,
    branch: str = "main",
    since: str | None = None,
    max_commits: int = 500,
) -> list[dict[str, Any]]:
    """Collect commit metadata and changed files from local Git history."""

    if max_commits <= 0:
        return []

    args = [
        "log",
        branch,
        f"--max-count={max_commits}",
        "--date=iso-strict",
        "--format=%x1e%H%x1f%P%x1f%aI%x1f%an%x1f%ae%x1f%s%x1f%b%x1f",
        "--numstat",
        "--no-renames",
    ]
    if since:
        args.insert(2, f"--since={since}")

    output = str(run_git(repo_path, args))
    commits: list[dict[str, Any]] = []

    for chunk in output.split("\x1e"):
        if not chunk.strip():
            continue

        fields = chunk.split("\x1f", 7)
        if len(fields) != 8:
            continue

        commit_id, parents, commit_date, author, email, subject, body, stats = fields
        files: list[str] = []
        insertions = 0
        deletions = 0

        for line in stats.splitlines():
            match = re.match(r"^(\d+|-)\t(\d+|-)\t(.+)$", line)
            if not match:
                continue

            added, removed, path = match.groups()
            normalized = _normalize_changed_path(path)
            if normalized and normalized not in files:
                files.append(normalized)
            if added != "-":
                insertions += int(added)
            if removed != "-":
                deletions += int(removed)

        commits.append(
            {
                "commit_id": commit_id.strip(),
                "parents": [parent for parent in parents.split() if parent],
                "commit_date": commit_date.strip(),
                "author": author.strip(),
                "author_email": email.strip(),
                "subject": subject.strip(),
                "message": "\n".join(
                    part for part in (subject.strip(), body.strip()) if part
                ),
                "body": body.strip(),
                "files": files,
                "files_changed": len(files),
                "insertions": insertions,
                "deletions": deletions,
            }
        )

    return commits


def first_parent(repo_path: str | Path, commit_id: str) -> str | None:
    """Return the first parent commit for *commit_id*, if one exists."""

    completed = subprocess.run(
        ["git", "-C", str(Path(repo_path)), "rev-parse", f"{commit_id}^"],
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        return None
    value = completed.stdout.decode("utf-8", errors="replace").strip()
    return value or None


def show_file(
    repo_path: str | Path,
    revision: str,
    file_path: str,
) -> str | None:
    """Read one file at a Git revision, returning None if absent."""

    completed = subprocess.run(
        ["git", "-C", str(Path(repo_path)), "show", f"{revision}:{file_path}"],
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        return None
    return completed.stdout.decode("utf-8", errors="replace")


def materialize_git_ref(
    repo_path: str | Path,
    ref: str,
    destination: str | Path,
) -> Path:
    """Extract a Git tree into *destination* without touching the checkout."""

    target = Path(destination).resolve()
    if target.exists() and any(target.iterdir()):
        return target

    target.mkdir(parents=True, exist_ok=True)
    archive = run_git(repo_path, ["archive", "--format=tar", ref], text=False)
    assert isinstance(archive, bytes)

    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as handle:
        members = []
        for member in handle.getmembers():
            member_path = (target / member.name).resolve()
            if target != member_path and target not in member_path.parents:
                raise GitError(f"Unsafe path in Git archive: {member.name}")
            members.append(member)

        try:
            handle.extractall(target, members=members, filter="data")
        except TypeError:
            # Python 3.11 before the filter argument was backported.
            handle.extractall(target, members=members)

    return target


def detect_python_import_root(
    version_dir: str | Path,
    module_name: str,
) -> Path:
    """Locate the directory that should be placed on sys.path."""

    root = Path(version_dir).resolve()
    for candidate in (root / "src", root, root / "lib"):
        if (candidate / module_name).exists():
            return candidate
    return root