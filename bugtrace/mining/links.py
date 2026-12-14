"""Bugfix-commit detection and issue/commit association."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from bugtrace.common import ArtifactRecord, RecordType

BUGFIX_PATTERN = re.compile(
    r"(?i)(?:\bfix(?:e[sd]?|ing)?\b|\bbug(?:fix)?\b|\bhotfix\b|"
    r"\bcrash\b|\bregression\b|\bincorrect(?:ly)?\b|\bprevent(?:s|ed|ing)?\b|"
    r"\bresolve[sd]?\b|\bpatch(?:es|ed)?\b)"
)

EXPLICIT_ISSUE_PATTERN = re.compile(
    r"(?i)(?:[\w.-]+/[\w.-]+)?#(\d+)|/issues/(\d+)"
)

HEX_TOKEN_PATTERN = re.compile(r"\b[0-9a-f]{7,40}\b", re.IGNORECASE)

STOPWORDS = {
    "about", "after", "again", "also", "and", "are", "because", "before",
    "being", "bug", "bugs", "can", "could", "does", "fix", "fixed", "fixes",
    "for", "from", "have", "into", "issue", "not", "now", "only", "prevent",
    "regression", "resolve", "resolved", "should", "that", "the", "this",
    "use", "when", "with", "would",
}


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def is_bugfix_commit(commit: dict[str, Any]) -> bool:
    """Identify likely bug-fix commits while excluding merge-only commits."""

    parents = commit.get("parents") or []
    message = str(commit.get("message") or "")

    if len(parents) > 1 and not EXPLICIT_ISSUE_PATTERN.search(message):
        return False

    subject = str(
        commit.get("subject") or (message.splitlines()[0] if message else "")
    )
    if subject.lower().startswith(("revert", "merge ")):
        return bool(EXPLICIT_ISSUE_PATTERN.search(message)) or subject.lower().startswith(
            "revert"
        )

    return bool(BUGFIX_PATTERN.search(message))


def extract_issue_references(text: str) -> list[int]:
    """Extract explicit GitHub issue numbers from a commit or issue body."""

    numbers: list[int] = []
    for match in EXPLICIT_ISSUE_PATTERN.finditer(text or ""):
        value = match.group(1) or match.group(2)
        if value:
            number = int(value)
            if number not in numbers:
                numbers.append(number)
    return numbers


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z][a-z0-9_-]{2,}", (text or "").lower())
        if token not in STOPWORDS
    }


def _text_similarity(issue: dict[str, Any], commit: dict[str, Any]) -> float:
    issue_text = " ".join(
        [
            str(issue.get("title") or ""),
            str(issue.get("body") or ""),
            " ".join(
                str(comment.get("body") or "")
                for comment in issue.get("comments", [])
            ),
        ]
    )
    issue_tokens = _tokens(issue_text)
    commit_tokens = _tokens(
        f"{commit.get('subject', '')} {commit.get('body', '')}"
    )

    if len(issue_tokens) < 2 or len(commit_tokens) < 2:
        return 0.0

    shared = issue_tokens & commit_tokens
    if len(shared) < 2:
        return 0.0

    union = issue_tokens | commit_tokens
    jaccard = len(shared) / len(union)
    containment = len(shared) / min(len(issue_tokens), len(commit_tokens))
    score = 0.55 * containment + 0.45 * jaccard

    if score < 0.28:
        return 0.0
    return round(min(score, 0.9), 3)


def _issue_text(issue: dict[str, Any]) -> str:
    comments = issue.get("comments") or []
    return "\n".join(
        [
            str(issue.get("body") or ""),
            *(
                str(comment.get("body") or "")
                for comment in comments
            ),
        ]
    ).lower()


def _make_link(
    target_repo: str,
    commit: dict[str, Any],
    issue: dict[str, Any],
    method: str,
    confidence: float,
) -> ArtifactRecord:
    commit_id = str(commit["commit_id"])
    issue_number = int(issue["issue_number"])

    return ArtifactRecord(
        id=f"bugfix-{issue_number}-{commit_id[:12]}",
        type=RecordType.BUGFIX_LINK,
        source=target_repo,
        data={
            "issue_number": issue_number,
            "issue_title": issue.get("title") or "",
            "issue_url": issue.get("url"),
            "issue_created_at": issue.get("created_at"),
            "issue_closed_at": issue.get("closed_at"),
            "issue_state": issue.get("state"),
            "issue_labels": issue.get("labels") or [],
            "issue_comments": issue.get("comments") or [],
            "commit_id": commit_id,
            "commit_date": commit.get("commit_date"),
            "commit_message": commit.get("message") or "",
            "author": commit.get("author"),
            "files": commit.get("files") or [],
            "link_method": method,
            "confidence": confidence,
        },
    )


def build_bugfix_links(
    commits: list[dict[str, Any]],
    issues: list[dict[str, Any]],
    *,
    target_repo: str,
    commits_as_records: bool = False,
) -> list[ArtifactRecord]:
    """Associate bug-fix commits with GitHub issues.

    Explicit issue references and commit hashes win. A conservative text
    similarity fallback is used only when neither signal exists.
    """

    del commits_as_records
    issue_map = {int(issue["issue_number"]): issue for issue in issues}
    issue_texts = {
        number: _issue_text(issue)
        for number, issue in issue_map.items()
    }

    links: list[ArtifactRecord] = []
    seen_pairs: set[tuple[int, str]] = set()

    for commit in commits:
        commit["is_bugfix"] = is_bugfix_commit(commit)
        linked_issue_numbers: list[int] = []

        if not commit["is_bugfix"]:
            commit["linked_issues"] = linked_issue_numbers
            continue

        commit_id = str(commit["commit_id"])
        text = str(commit.get("message") or "")

        for number in extract_issue_references(text):
            issue = issue_map.get(number)
            if issue is None or (number, commit_id) in seen_pairs:
                continue
            links.append(
                _make_link(
                    target_repo,
                    commit,
                    issue,
                    "explicit_reference",
                    1.0,
                )
            )
            seen_pairs.add((number, commit_id))
            linked_issue_numbers.append(number)

        hash_matches: list[int] = []
        short_id = commit_id.lower()

        for number, issue_content in issue_texts.items():
            for token in HEX_TOKEN_PATTERN.findall(issue_content):
                if len(token) >= 7 and (
                    short_id.startswith(token)
                    or token.startswith(short_id[:40])
                ):
                    if number not in hash_matches:
                        hash_matches.append(number)
                    break

        for number in hash_matches:
            if (number, commit_id) in seen_pairs:
                continue
            links.append(
                _make_link(
                    target_repo,
                    commit,
                    issue_map[number],
                    "commit_reference",
                    0.95,
                )
            )
            seen_pairs.add((number, commit_id))
            linked_issue_numbers.append(number)

        if not linked_issue_numbers and issue_map:
            commit_time = _parse_timestamp(commit.get("commit_date"))
            best: tuple[float, dict[str, Any]] | None = None

            for issue in issue_map.values():
                issue_time = _parse_timestamp(issue.get("created_at"))
                if commit_time and issue_time:
                    if commit_time < issue_time - timedelta(days=1):
                        continue
                    if commit_time > issue_time + timedelta(days=365 * 3):
                        continue

                score = _text_similarity(issue, commit)
                if best is None or score > best[0]:
                    best = (score, issue)

            if best and best[0] >= 0.42:
                issue = best[1]
                number = int(issue["issue_number"])
                links.append(
                    _make_link(
                        target_repo,
                        commit,
                        issue,
                        "text_similarity",
                        best[0],
                    )
                )
                seen_pairs.add((number, commit_id))
                linked_issue_numbers.append(number)

        commit["linked_issues"] = linked_issue_numbers

    links.sort(
        key=lambda record: str(record.data.get("commit_date") or ""),
        reverse=True,
    )
    return links