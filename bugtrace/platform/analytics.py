"""SQLite and Pandas analytics backing the CLI reports and Flask dashboard."""

from __future__ import annotations

import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pandas as pd

from .db import connect, init_schema


def _scalar(connection: sqlite3.Connection, query: str, default: Any = 0) -> Any:
    row = connection.execute(query).fetchone()
    if row is None or row[0] is None:
        return default
    return row[0]


def _monthly_frame(
    connection: sqlite3.Connection,
    query: str,
    columns: list[str],
) -> pd.DataFrame:
    frame = pd.read_sql_query(query, connection)
    if frame.empty:
        return pd.DataFrame(columns=columns)
    return frame


def timeline(db_path: str | Path) -> list[dict[str, Any]]:
    """Return monthly commit, bugfix, issue, and lifecycle aggregates."""

    with connect(db_path) as connection:
        commits = _monthly_frame(
            connection,
            """
            SELECT substr(date, 1, 7) AS period,
                   COUNT(*) AS total_commits,
                   SUM(is_bugfix) AS bugfix_commits
            FROM commits
            WHERE date IS NOT NULL AND date != ''
            GROUP BY period
            """,
            ["period", "total_commits", "bugfix_commits"],
        )
        opened = _monthly_frame(
            connection,
            """
            SELECT substr(created_at, 1, 7) AS period,
                   COUNT(*) AS issues_opened
            FROM issues
            WHERE created_at IS NOT NULL AND created_at != ''
            GROUP BY period
            """,
            ["period", "issues_opened"],
        )
        closed = _monthly_frame(
            connection,
            """
            SELECT substr(closed_at, 1, 7) AS period,
                   COUNT(*) AS issues_closed,
                   ROUND(AVG(lifecycle_days), 2) AS avg_lifecycle_days
            FROM issues
            WHERE closed_at IS NOT NULL AND closed_at != ''
            GROUP BY period
            """,
            ["period", "issues_closed", "avg_lifecycle_days"],
        )

    frames = [frame for frame in (commits, opened, closed) if not frame.empty]
    if not frames:
        return []
    merged = frames[0]
    for frame in frames[1:]:
        merged = merged.merge(frame, on="period", how="outer")
    merged = merged.sort_values("period").fillna(0)
    for column in ["total_commits", "bugfix_commits", "issues_opened", "issues_closed"]:
        if column not in merged:
            merged[column] = 0
        merged[column] = merged[column].astype(int)
    if "avg_lifecycle_days" not in merged:
        merged["avg_lifecycle_days"] = 0.0
    return [
        {
            "period": str(row["period"]),
            "total_commits": int(row["total_commits"]),
            "bugfix_commits": int(row["bugfix_commits"]),
            "issues_opened": int(row["issues_opened"]),
            "issues_closed": int(row["issues_closed"]),
            "avg_lifecycle_days": round(float(row["avg_lifecycle_days"]), 2),
        }
        for _, row in merged.iterrows()
    ]


def fragile_files(db_path: str | Path, limit: int = 10) -> list[dict[str, Any]]:
    """Rank files by bugfix touches and static-analysis finding weights."""

    files: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "bugfix_touches": 0,
            "commits": set(),
            "issues": set(),
            "static_findings": 0,
            "condition_changes": 0,
            "signature_changes": 0,
            "call_changes": 0,
        }
    )
    with connect(db_path) as connection:
        links = connection.execute(
            "SELECT commit_id, issue_number, files_json FROM bugfix_links"
        ).fetchall()
        static_rows = connection.execute(
            "SELECT file, change_type FROM static_findings"
        ).fetchall()

    for row in links:
        try:
            changed_files = json.loads(row["files_json"]) or []
        except (TypeError, json.JSONDecodeError):
            changed_files = []
        for file_path in changed_files:
            item = files[str(file_path)]
            item["bugfix_touches"] += 1
            if row["commit_id"]:
                item["commits"].add(row["commit_id"])
            if row["issue_number"] is not None:
                item["issues"].add(row["issue_number"])

    for row in static_rows:
        file_path = str(row["file"] or "unknown")
        item = files[file_path]
        change_type = str(row["change_type"] or "")
        item["static_findings"] += 1
        if change_type == "condition_changed":
            item["condition_changes"] += 1
        elif change_type == "signature_changed":
            item["signature_changes"] += 1
        elif change_type == "call_relation_changed":
            item["call_changes"] += 1

    ranking: list[dict[str, Any]] = []
    for file_path, item in files.items():
        score = (
            item["bugfix_touches"] * 3.0
            + item["condition_changes"] * 2.5
            + item["signature_changes"] * 2.0
            + item["call_changes"] * 1.5
            + item["static_findings"] * 1.0
        )
        ranking.append(
            {
                "file": file_path,
                "bugfix_touches": item["bugfix_touches"],
                "affected_commits": len(item["commits"]),
                "linked_issues": len(item["issues"]),
                "static_findings": item["static_findings"],
                "condition_changes": item["condition_changes"],
                "score": round(score, 2),
            }
        )
    ranking.sort(key=lambda item: (-item["score"], item["file"]))
    return ranking[:limit]


def static_change_summary(db_path: str | Path) -> list[dict[str, Any]]:
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT change_type, COUNT(*) AS count
            FROM static_findings
            GROUP BY change_type
            ORDER BY count DESC, change_type ASC
            """
        ).fetchall()
    return [{"change_type": row["change_type"], "count": int(row["count"])} for row in rows]


def recent_static_findings(
    db_path: str | Path,
    limit: int = 12,
) -> list[dict[str, Any]]:
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT id, commit_id, file, function, line, before_text, after_text,
                   change_type, status
            FROM static_findings
            ORDER BY change_type, file, line
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def constraint_cases(
    db_path: str | Path,
    limit: int = 24,
) -> list[dict[str, Any]]:
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT id, constraints_json, satisfiable, model_json,
                   candidate_version, unsat_core_json, source_function
            FROM constraint_cases
            ORDER BY id
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    result = []
    for row in rows:
        result.append(
            {
                "id": row["id"],
                "constraints": json.loads(row["constraints_json"]),
                "satisfiable": None
                if row["satisfiable"] is None
                else bool(row["satisfiable"]),
                "model": json.loads(row["model_json"]) if row["model_json"] else None,
                "candidate_version": row["candidate_version"],
                "unsat_core": json.loads(row["unsat_core_json"]),
                "source_function": row["source_function"],
            }
        )
    return result


def constraint_summary(db_path: str | Path) -> dict[str, int]:
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT satisfiable, COUNT(*) AS count
            FROM constraint_cases GROUP BY satisfiable
            """
        ).fetchall()
    summary = {"satisfiable": 0, "unsatisfiable": 0, "unknown": 0}
    for row in rows:
        if row["satisfiable"] == 1:
            summary["satisfiable"] = int(row["count"])
        elif row["satisfiable"] == 0:
            summary["unsatisfiable"] = int(row["count"])
        else:
            summary["unknown"] = int(row["count"])
    return summary


def differential_cases(
    db_path: str | Path,
    limit: int = 24,
) -> list[dict[str, Any]]:
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT id, function, scenario, input_json, old_version, new_version,
                   old_result_json, new_result_json, difference, trace_file,
                   repro_file, minimized, generated_by
            FROM differential_cases
            ORDER BY id
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "function": row["function"],
            "scenario": row["scenario"],
            "input": json.loads(row["input_json"]),
            "old_version": row["old_version"],
            "new_version": row["new_version"],
            "old_result": json.loads(row["old_result_json"])
            if row["old_result_json"]
            else None,
            "new_result": json.loads(row["new_result_json"])
            if row["new_result_json"]
            else None,
            "difference": row["difference"],
            "trace_file": row["trace_file"],
            "repro_file": row["repro_file"],
            "minimized": bool(row["minimized"]),
            "generated_by": row["generated_by"],
        }
        for row in rows
    ]


def differential_summary(db_path: str | Path) -> list[dict[str, Any]]:
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT function, difference, COUNT(*) AS count
            FROM differential_cases
            GROUP BY function, difference
            ORDER BY count DESC, function ASC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def recent_bugfix_links(
    db_path: str | Path,
    limit: int = 8,
) -> list[dict[str, Any]]:
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT id, issue_number, issue_title, issue_url, commit_id,
                   commit_date, commit_message, author, files_json,
                   link_method, confidence
            FROM bugfix_links
            ORDER BY commit_date DESC, id ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [
        {
            **dict(row),
            "files": json.loads(row["files_json"]),
        }
        for row in rows
    ]


def author_ranking(db_path: str | Path, limit: int = 6) -> list[dict[str, Any]]:
    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT author,
                   COUNT(*) AS bugfix_commits,
                   SUM(files_changed) AS files_touched
            FROM commits
            WHERE is_bugfix = 1 AND author IS NOT NULL
            GROUP BY author
            ORDER BY bugfix_commits DESC, author ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def label_distribution(db_path: str | Path) -> list[dict[str, Any]]:
    with connect(db_path) as connection:
        rows = connection.execute("SELECT labels_json FROM issues").fetchall()
    counter: Counter[str] = Counter()
    for row in rows:
        try:
            labels = json.loads(row["labels_json"]) or []
        except (TypeError, json.JSONDecodeError):
            labels = []
        counter.update(str(label) for label in labels)
    return [
        {"label": label, "count": count}
        for label, count in counter.most_common()
    ]


def dashboard_data(db_path: str | Path) -> dict[str, Any]:
    """Return every aggregate needed by the web dashboard and report."""

    init_schema(db_path)
    with connect(db_path) as connection:
        total_commits = int(_scalar(connection, "SELECT COUNT(*) FROM commits"))
        bugfix_commits = int(
            _scalar(connection, "SELECT COUNT(*) FROM commits WHERE is_bugfix = 1")
        )
        total_issues = int(_scalar(connection, "SELECT COUNT(*) FROM issues"))
        closed_issues = int(
            _scalar(
                connection,
                "SELECT COUNT(*) FROM issues WHERE closed_at IS NOT NULL AND closed_at != ''",
            )
        )
        avg_lifecycle = _scalar(
            connection,
            "SELECT ROUND(AVG(lifecycle_days), 2) FROM issues WHERE lifecycle_days IS NOT NULL",
            0.0,
        )
        static_findings = int(_scalar(connection, "SELECT COUNT(*) FROM static_findings"))
        constraint_count = int(_scalar(connection, "SELECT COUNT(*) FROM constraint_cases"))
        unsat_count = int(
            _scalar(connection, "SELECT COUNT(*) FROM constraint_cases WHERE satisfiable = 0")
        )
        differential_count = int(
            _scalar(connection, "SELECT COUNT(*) FROM differential_cases")
        )
        linked_issues = int(
            _scalar(connection, "SELECT COUNT(DISTINCT issue_number) FROM bugfix_links")
        )
        total_insertions = int(_scalar(connection, "SELECT SUM(insertions) FROM commits"))
        total_deletions = int(_scalar(connection, "SELECT SUM(deletions) FROM commits"))

        source_rows = connection.execute(
            "SELECT source, COUNT(*) AS count FROM commits GROUP BY source ORDER BY count DESC"
        ).fetchall()
        file_rows = connection.execute(
            "SELECT COUNT(DISTINCT file) FROM static_findings"
        ).fetchone()

    source = source_rows[0]["source"] if source_rows else "pypa/packaging"
    summary = {
        "total_commits": total_commits,
        "bugfix_commits": bugfix_commits,
        "bugfix_ratio": round(
            (bugfix_commits / total_commits * 100) if total_commits else 0,
            1,
        ),
        "total_issues": total_issues,
        "closed_issues": closed_issues,
        "linked_issues": linked_issues,
        "avg_lifecycle_days": round(float(avg_lifecycle or 0.0), 2),
        "static_findings": static_findings,
        "static_files": int(file_rows[0] if file_rows else 0),
        "constraint_cases": constraint_count,
        "unsat_cases": unsat_count,
        "differential_cases": differential_count,
        "insertions": total_insertions,
        "deletions": total_deletions,
        "source": source,
    }
    return {
        "summary": summary,
        "timeline": timeline(db_path),
        "fragile_files": fragile_files(db_path),
        "static_change_counts": static_change_summary(db_path),
        "recent_static": recent_static_findings(db_path),
        "constraint_summary": constraint_summary(db_path),
        "constraint_cases": constraint_cases(db_path),
        "differential_summary": differential_summary(db_path),
        "differential_cases": differential_cases(db_path),
        "recent_links": recent_bugfix_links(db_path),
        "authors": author_ranking(db_path),
        "labels": label_distribution(db_path),
    }
