"""SQLite schema, JSONL import, and record access for BugTrace."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bugtrace.common import load_jsonl, utc_now


SCHEMA = """
CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    source TEXT,
    status TEXT,
    created_at TEXT,
    data_json TEXT NOT NULL,
    file_name TEXT,
    imported_at TEXT
);

CREATE TABLE IF NOT EXISTS commits (
    commit_id TEXT PRIMARY KEY,
    date TEXT,
    author TEXT,
    author_email TEXT,
    subject TEXT,
    message TEXT,
    files_json TEXT NOT NULL,
    files_changed INTEGER,
    insertions INTEGER,
    deletions INTEGER,
    is_bugfix INTEGER,
    linked_issues_json TEXT NOT NULL,
    source TEXT,
    artifact_id TEXT
);

CREATE TABLE IF NOT EXISTS issues (
    issue_number INTEGER PRIMARY KEY,
    title TEXT,
    url TEXT,
    state TEXT,
    created_at TEXT,
    updated_at TEXT,
    closed_at TEXT,
    author TEXT,
    labels_json TEXT NOT NULL,
    label_details_json TEXT NOT NULL,
    comments_json TEXT NOT NULL,
    comments_count INTEGER,
    comments_complete INTEGER,
    body TEXT,
    lifecycle_days REAL,
    source TEXT,
    artifact_id TEXT
);

CREATE TABLE IF NOT EXISTS bugfix_links (
    id TEXT PRIMARY KEY,
    issue_number INTEGER,
    issue_title TEXT,
    issue_url TEXT,
    issue_created_at TEXT,
    issue_closed_at TEXT,
    issue_state TEXT,
    issue_labels_json TEXT NOT NULL,
    issue_comments_json TEXT NOT NULL,
    commit_id TEXT,
    commit_date TEXT,
    commit_message TEXT,
    author TEXT,
    files_json TEXT NOT NULL,
    link_method TEXT,
    confidence REAL,
    source TEXT,
    status TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS static_findings (
    id TEXT PRIMARY KEY,
    commit_id TEXT,
    file TEXT,
    function TEXT,
    line INTEGER,
    before_text TEXT,
    after_text TEXT,
    change_type TEXT,
    parameters_before_json TEXT NOT NULL,
    parameters_after_json TEXT NOT NULL,
    conditions_before_json TEXT NOT NULL,
    conditions_after_json TEXT NOT NULL,
    calls_before_json TEXT NOT NULL,
    calls_after_json TEXT NOT NULL,
    error_text TEXT,
    source TEXT,
    status TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS constraint_cases (
    id TEXT PRIMARY KEY,
    constraints_json TEXT NOT NULL,
    satisfiable INTEGER,
    model_json TEXT,
    candidate_version TEXT,
    unsat_core_json TEXT NOT NULL,
    source_function TEXT,
    reason TEXT,
    source TEXT,
    status TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS differential_cases (
    id TEXT PRIMARY KEY,
    function TEXT,
    scenario TEXT,
    input_json TEXT NOT NULL,
    old_version TEXT,
    new_version TEXT,
    old_result_json TEXT,
    new_result_json TEXT,
    difference TEXT,
    trace_file TEXT,
    repro_file TEXT,
    old_call_path_json TEXT NOT NULL,
    new_call_path_json TEXT NOT NULL,
    minimized INTEGER,
    generated_by TEXT,
    source TEXT,
    status TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS import_history (
    file_name TEXT PRIMARY KEY,
    record_count INTEGER NOT NULL,
    imported_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_artifacts_type ON artifacts(type);
CREATE INDEX IF NOT EXISTS idx_commits_date ON commits(date);
CREATE INDEX IF NOT EXISTS idx_bugfix_commit ON bugfix_links(commit_id);
CREATE INDEX IF NOT EXISTS idx_bugfix_issue ON bugfix_links(issue_number);
CREATE INDEX IF NOT EXISTS idx_static_file ON static_findings(file);
CREATE INDEX IF NOT EXISTS idx_static_type ON static_findings(change_type);
CREATE INDEX IF NOT EXISTS idx_diff_function ON differential_cases(function);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection configured for row access."""

    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_schema(db_path: str | Path) -> None:
    """Create all BugTrace tables and indexes."""

    with connect(db_path) as connection:
        connection.executescript(SCHEMA)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _lifecycle_days(created_at: str | None, closed_at: str | None) -> float | None:
    if not created_at or not closed_at:
        return None
    try:
        created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        closed = datetime.fromisoformat(closed_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if closed.tzinfo is None:
        closed = closed.replace(tzinfo=timezone.utc)
    return round((closed - created).total_seconds() / 86400, 2)


def _insert_artifact(
    connection: sqlite3.Connection,
    record: dict[str, Any],
    *,
    file_name: str,
    imported_at: str,
) -> None:
    connection.execute(
        """
        INSERT INTO artifacts
            (id, type, source, status, created_at, data_json, file_name, imported_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            type=excluded.type,
            source=excluded.source,
            status=excluded.status,
            created_at=excluded.created_at,
            data_json=excluded.data_json,
            file_name=excluded.file_name,
            imported_at=excluded.imported_at
        """,
        (
            str(record["id"]),
            str(record["type"]),
            record.get("source"),
            record.get("status"),
            record.get("created_at"),
            _json(record.get("data", {})),
            file_name,
            imported_at,
        ),
    )


def _import_commit(
    connection: sqlite3.Connection,
    record: dict[str, Any],
) -> None:
    data = record["data"]
    connection.execute(
        """
        INSERT INTO commits (
            commit_id, date, author, author_email, subject, message,
            files_json, files_changed, insertions, deletions, is_bugfix,
            linked_issues_json, source, artifact_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(commit_id) DO UPDATE SET
            date=excluded.date, author=excluded.author,
            author_email=excluded.author_email, subject=excluded.subject,
            message=excluded.message, files_json=excluded.files_json,
            files_changed=excluded.files_changed, insertions=excluded.insertions,
            deletions=excluded.deletions, is_bugfix=excluded.is_bugfix,
            linked_issues_json=excluded.linked_issues_json,
            source=excluded.source, artifact_id=excluded.artifact_id
        """,
        (
            str(data.get("commit_id") or ""),
            data.get("commit_date") or data.get("date"),
            data.get("author"),
            data.get("author_email"),
            data.get("subject"),
            data.get("message"),
            _json(data.get("files") or []),
            int(data.get("files_changed") or len(data.get("files") or [])),
            int(data.get("insertions") or 0),
            int(data.get("deletions") or 0),
            1 if data.get("is_bugfix") else 0,
            _json(data.get("linked_issues") or []),
            record.get("source"),
            record["id"],
        ),
    )


def _import_issue(
    connection: sqlite3.Connection,
    record: dict[str, Any],
) -> None:
    data = record["data"]
    number = data.get("issue_number")
    if number is None:
        return
    created_at = data.get("created_at")
    closed_at = data.get("closed_at")
    connection.execute(
        """
        INSERT INTO issues (
            issue_number, title, url, state, created_at, updated_at, closed_at,
            author, labels_json, label_details_json, comments_json,
            comments_count, comments_complete, body, lifecycle_days, source,
            artifact_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(issue_number) DO UPDATE SET
            title=excluded.title, url=excluded.url, state=excluded.state,
            created_at=excluded.created_at, updated_at=excluded.updated_at,
            closed_at=excluded.closed_at, author=excluded.author,
            labels_json=excluded.labels_json,
            label_details_json=excluded.label_details_json,
            comments_json=excluded.comments_json,
            comments_count=excluded.comments_count,
            comments_complete=excluded.comments_complete, body=excluded.body,
            lifecycle_days=excluded.lifecycle_days, source=excluded.source,
            artifact_id=excluded.artifact_id
        """,
        (
            int(number),
            data.get("title") or "",
            data.get("url"),
            data.get("state"),
            created_at,
            data.get("updated_at"),
            closed_at,
            data.get("author"),
            _json(data.get("labels") or []),
            _json(data.get("label_details") or []),
            _json(data.get("comments") or []),
            int(data.get("comments_count") or len(data.get("comments") or [])),
            1 if data.get("comments_complete", True) else 0,
            data.get("body") or "",
            _lifecycle_days(created_at, closed_at),
            record.get("source"),
            record["id"],
        ),
    )


def _import_bugfix_link(
    connection: sqlite3.Connection,
    record: dict[str, Any],
) -> None:
    data = record["data"]
    connection.execute(
        """
        INSERT INTO bugfix_links (
            id, issue_number, issue_title, issue_url, issue_created_at,
            issue_closed_at, issue_state, issue_labels_json,
            issue_comments_json, commit_id, commit_date, commit_message,
            author, files_json, link_method, confidence, source, status,
            created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            issue_number=excluded.issue_number,
            issue_title=excluded.issue_title, issue_url=excluded.issue_url,
            issue_created_at=excluded.issue_created_at,
            issue_closed_at=excluded.issue_closed_at,
            issue_state=excluded.issue_state,
            issue_labels_json=excluded.issue_labels_json,
            issue_comments_json=excluded.issue_comments_json,
            commit_id=excluded.commit_id, commit_date=excluded.commit_date,
            commit_message=excluded.commit_message, author=excluded.author,
            files_json=excluded.files_json, link_method=excluded.link_method,
            confidence=excluded.confidence, source=excluded.source,
            status=excluded.status, created_at=excluded.created_at
        """,
        (
            record["id"],
            data.get("issue_number"),
            data.get("issue_title") or "",
            data.get("issue_url"),
            data.get("issue_created_at"),
            data.get("issue_closed_at"),
            data.get("issue_state"),
            _json(data.get("issue_labels") or []),
            _json(data.get("issue_comments") or []),
            data.get("commit_id"),
            data.get("commit_date"),
            data.get("commit_message"),
            data.get("author"),
            _json(data.get("files") or []),
            data.get("link_method"),
            float(data.get("confidence") or 0.0),
            record.get("source"),
            record.get("status"),
            record.get("created_at"),
        ),
    )


def _import_static_finding(
    connection: sqlite3.Connection,
    record: dict[str, Any],
) -> None:
    data = record["data"]
    connection.execute(
        """
        INSERT INTO static_findings (
            id, commit_id, file, function, line, before_text, after_text,
            change_type, parameters_before_json, parameters_after_json,
            conditions_before_json, conditions_after_json, calls_before_json,
            calls_after_json, error_text, source, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            commit_id=excluded.commit_id, file=excluded.file,
            function=excluded.function, line=excluded.line,
            before_text=excluded.before_text, after_text=excluded.after_text,
            change_type=excluded.change_type,
            parameters_before_json=excluded.parameters_before_json,
            parameters_after_json=excluded.parameters_after_json,
            conditions_before_json=excluded.conditions_before_json,
            conditions_after_json=excluded.conditions_after_json,
            calls_before_json=excluded.calls_before_json,
            calls_after_json=excluded.calls_after_json,
            error_text=excluded.error_text, source=excluded.source,
            status=excluded.status, created_at=excluded.created_at
        """,
        (
            record["id"],
            data.get("commit_id"),
            data.get("file"),
            data.get("function"),
            data.get("line"),
            data.get("before"),
            data.get("after"),
            data.get("change_type"),
            _json(data.get("parameters_before") or []),
            _json(data.get("parameters_after") or []),
            _json(data.get("conditions_before") or []),
            _json(data.get("conditions_after") or []),
            _json(data.get("calls_before") or []),
            _json(data.get("calls_after") or []),
            data.get("error"),
            record.get("source"),
            record.get("status"),
            record.get("created_at"),
        ),
    )


def _import_constraint_case(
    connection: sqlite3.Connection,
    record: dict[str, Any],
) -> None:
    data = record["data"]
    satisfiable = data.get("satisfiable")
    connection.execute(
        """
        INSERT INTO constraint_cases (
            id, constraints_json, satisfiable, model_json, candidate_version,
            unsat_core_json, source_function, reason, source, status,
            created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            constraints_json=excluded.constraints_json,
            satisfiable=excluded.satisfiable, model_json=excluded.model_json,
            candidate_version=excluded.candidate_version,
            unsat_core_json=excluded.unsat_core_json,
            source_function=excluded.source_function, reason=excluded.reason,
            source=excluded.source, status=excluded.status,
            created_at=excluded.created_at
        """,
        (
            record["id"],
            _json(data.get("constraints") or []),
            None if satisfiable is None else (1 if satisfiable else 0),
            None if data.get("model") is None else _json(data.get("model")),
            data.get("candidate_version"),
            _json(data.get("unsat_core") or []),
            data.get("source_function"),
            data.get("reason"),
            record.get("source"),
            record.get("status"),
            record.get("created_at"),
        ),
    )


def _import_differential_case(
    connection: sqlite3.Connection,
    record: dict[str, Any],
) -> None:
    data = record["data"]
    connection.execute(
        """
        INSERT INTO differential_cases (
            id, function, scenario, input_json, old_version, new_version,
            old_result_json, new_result_json, difference, trace_file, repro_file,
            old_call_path_json, new_call_path_json, minimized, generated_by,
            source, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            function=excluded.function, scenario=excluded.scenario,
            input_json=excluded.input_json, old_version=excluded.old_version,
            new_version=excluded.new_version,
            old_result_json=excluded.old_result_json,
            new_result_json=excluded.new_result_json,
            difference=excluded.difference, trace_file=excluded.trace_file,
            repro_file=excluded.repro_file,
            old_call_path_json=excluded.old_call_path_json,
            new_call_path_json=excluded.new_call_path_json,
            minimized=excluded.minimized, generated_by=excluded.generated_by,
            source=excluded.source, status=excluded.status,
            created_at=excluded.created_at
        """,
        (
            record["id"],
            data.get("function"),
            data.get("scenario"),
            _json(data.get("input")),
            data.get("old_version"),
            data.get("new_version"),
            _json(data.get("old_result")),
            _json(data.get("new_result")),
            data.get("difference"),
            data.get("trace_file"),
            data.get("repro_file"),
            _json(data.get("old_call_path") or []),
            _json(data.get("new_call_path") or []),
            1 if data.get("minimized") else 0,
            data.get("generated_by"),
            record.get("source"),
            record.get("status"),
            record.get("created_at"),
        ),
    )


IMPORTERS = {
    "commit": _import_commit,
    "issue": _import_issue,
    "bugfix_link": _import_bugfix_link,
    "static_finding": _import_static_finding,
    "constraint_case": _import_constraint_case,
    "differential_case": _import_differential_case,
}


def import_jsonl_file(
    connection: sqlite3.Connection,
    path: str | Path,
) -> int:
    """Import one validated JSONL file into generic and typed tables."""

    file_path = Path(path)
    records = load_jsonl(file_path)
    imported_at = utc_now()
    for record in records:
        _insert_artifact(
            connection,
            record,
            file_name=file_path.name,
            imported_at=imported_at,
        )
        importer = IMPORTERS.get(str(record["type"]))
        if importer is not None:
            importer(connection, record)
    connection.execute(
        """
        INSERT INTO import_history(file_name, record_count, imported_at)
        VALUES (?, ?, ?)
        ON CONFLICT(file_name) DO UPDATE SET
            record_count=excluded.record_count, imported_at=excluded.imported_at
        """,
        (file_path.name, len(records), imported_at),
    )
    return len(records)


def _locate_input_files(data_dir: Path) -> dict[str, Path]:
    names = [
        "commits.jsonl",
        "issues.jsonl",
        "bugfix_links.jsonl",
        "static_findings.jsonl",
        "constraint_cases.jsonl",
        "differential_cases.jsonl",
    ]
    folders = [data_dir / "processed", data_dir, data_dir / "raw"]
    found: dict[str, Path] = {}
    for name in names:
        for folder in folders:
            candidate = folder / name
            if candidate.exists():
                found[name] = candidate
                break
    return found


def import_data_dir(
    data_dir: str | Path,
    db_path: str | Path,
) -> dict[str, int]:
    """Import all known JSONL artifacts from a data directory."""

    root = Path(data_dir)
    init_schema(db_path)
    counts: dict[str, int] = {}
    files = _locate_input_files(root)
    with connect(db_path) as connection:
        for name, path in files.items():
            counts[name] = import_jsonl_file(connection, path)
    return counts


def fetch_artifacts(
    db_path: str | Path,
    record_type: str,
    *,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Read common-envelope records of one type from SQLite."""

    with connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT id, type, source, status, created_at, data_json
            FROM artifacts
            WHERE type = ?
            ORDER BY created_at DESC, id ASC
            LIMIT ?
            """,
            (record_type, max(0, limit)),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "type": row["type"],
            "source": row["source"],
            "status": row["status"],
            "created_at": row["created_at"],
            "data": json.loads(row["data_json"]),
        }
        for row in rows
    ]
