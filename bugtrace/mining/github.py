"""GitHub REST client used by the mining module."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import requests


class GitHubAPIError(RuntimeError):
    """Raised for non-successful GitHub API responses."""


@dataclass(slots=True)
class GitHubClient:
    """Rate-aware GitHub REST client with an injectable session."""

    token: str | None = None
    timeout: int = 30
    session: requests.Session | None = None
    api_base: str = "https://api.github.com"
    remaining: int | None = field(init=False, default=None)

    def __post_init__(self) -> None:
        if self.session is None:
            self.session = requests.Session()

    def get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> tuple[Any, dict[str, str]]:
        assert self.session is not None
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        url = path if path.startswith("http") else f"{self.api_base}{path}"
        try:
            response = self.session.get(
                url,
                headers=headers,
                params=params,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise GitHubAPIError(f"GitHub request failed: {exc}") from exc

        if "X-RateLimit-Remaining" in response.headers:
            try:
                self.remaining = int(response.headers["X-RateLimit-Remaining"])
            except ValueError:
                pass

        if response.status_code >= 400:
            message = ""
            try:
                payload = response.json()
                message = str(payload.get("message", ""))
            except ValueError:
                message = response.text[:200]
            raise GitHubAPIError(
                f"GitHub API returned {response.status_code}: {message or url}"
            )

        return response.json(), dict(response.headers)


def _format_comment(comment: dict[str, Any]) -> dict[str, Any]:
    user = comment.get("user") or {}
    return {
        "id": comment.get("id"),
        "author": user.get("login"),
        "created_at": comment.get("created_at"),
        "updated_at": comment.get("updated_at"),
        "body": comment.get("body") or "",
        "url": comment.get("html_url"),
    }


def collect_issues(
    client: GitHubClient,
    target_repo: str,
    *,
    since: str | None = None,
    max_issues: int = 100,
    include_comments: bool = True,
) -> list[dict[str, Any]]:
    """Fetch issues, labels, and comments from a GitHub repository."""

    if max_issues <= 0:
        return []

    issues: list[dict[str, Any]] = []
    seen: set[int] = set()
    page = 1
    per_page = min(max_issues, 100)

    while len(issues) < max_issues and page <= 20:
        params: dict[str, Any] = {
            "state": "all",
            "sort": "updated",
            "direction": "desc",
            "per_page": per_page,
            "page": page,
        }
        if since:
            params["since"] = since

        payload, _ = client.get_json(
            f"/repos/{target_repo}/issues",
            params=params,
        )
        if not isinstance(payload, list):
            raise GitHubAPIError("Unexpected GitHub issues payload.")
        if not payload:
            break

        for item in payload:
            if "pull_request" in item:
                continue

            number = int(item["number"])
            if number in seen:
                continue
            seen.add(number)

            labels = [
                {
                    "name": str(label.get("name", "")),
                    "color": label.get("color"),
                    "description": label.get("description"),
                }
                for label in item.get("labels", [])
                if isinstance(label, dict)
            ]

            comments: list[dict[str, Any]] = []
            comments_complete = True
            raw_comment_count = int(item.get("comments", 0))

            if include_comments and raw_comment_count > 0:
                # Anonymous GitHub API allows 60 requests/hour. Keep one
                # request in reserve for the remaining issue pages.
                has_budget = client.remaining is None or client.remaining > 1
                if has_budget:
                    try:
                        comment_items, _ = client.get_json(
                            f"/repos/{target_repo}/issues/{number}/comments",
                            params={"per_page": 100},
                        )
                        if isinstance(comment_items, list):
                            comments = [
                                _format_comment(comment)
                                for comment in comment_items
                                if isinstance(comment, dict)
                            ]
                    except GitHubAPIError:
                        comments_complete = False
                else:
                    comments_complete = False

            user = item.get("user") or {}
            issues.append(
                {
                    "issue_number": number,
                    "title": item.get("title") or "",
                    "url": item.get("html_url"),
                    "state": item.get("state"),
                    "created_at": item.get("created_at"),
                    "updated_at": item.get("updated_at"),
                    "closed_at": item.get("closed_at"),
                    "author": user.get("login"),
                    "labels": [label["name"] for label in labels],
                    "label_details": labels,
                    "comments": comments,
                    "comments_count": raw_comment_count,
                    "comments_complete": comments_complete,
                    "body": item.get("body") or "",
                }
            )

            if len(issues) >= max_issues:
                break

        if len(payload) < per_page:
            break
        page += 1

    return issues