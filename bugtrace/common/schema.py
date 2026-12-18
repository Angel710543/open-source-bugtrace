"""Common JSONL record envelope shared by all modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class RecordType(str, Enum):
    COMMIT = "commit"
    ISSUE = "issue"
    BUGFIX_LINK = "bugfix_link"
    STATIC_FINDING = "static_finding"
    CONSTRAINT_CASE = "constraint_case"
    DIFFERENTIAL_CASE = "differential_case"


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(slots=True)
class ArtifactRecord:
    """A versioned data envelope exchanged between BugTrace modules."""

    id: str
    type: RecordType
    source: str
    status: str = "ok"
    created_at: str = field(default_factory=utc_now)
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type.value,
            "source": self.source,
            "created_at": self.created_at,
            "status": self.status,
            "data": self.data,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ArtifactRecord":
        if not isinstance(payload, dict):
            raise TypeError("A record must be a JSON object.")

        required = {"id", "type", "source", "data"}
        missing = required.difference(payload)
        if missing:
            missing_text = ", ".join(sorted(missing))
            raise ValueError(f"Record is missing required fields: {missing_text}")

        try:
            record_type = RecordType(payload["type"])
        except ValueError as exc:
            raise ValueError(f"Unsupported record type: {payload['type']}") from exc

        data = payload["data"]
        if not isinstance(data, dict):
            raise TypeError("The 'data' field must be a JSON object.")

        return cls(
            id=str(payload["id"]),
            type=record_type,
            source=str(payload["source"]),
            status=str(payload.get("status", "ok")),
            created_at=str(payload.get("created_at", utc_now())),
            data=data,
        )
