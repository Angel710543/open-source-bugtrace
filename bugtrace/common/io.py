"""UTF-8 JSON Lines helpers used by every BugTrace module."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from .schema import ArtifactRecord

PathLike = str | Path
RecordInput = ArtifactRecord | Mapping[str, Any]


def _record_to_dict(record: RecordInput) -> dict[str, Any]:
    if isinstance(record, ArtifactRecord):
        return record.to_dict()
    if isinstance(record, Mapping):
        return ArtifactRecord.from_dict(dict(record)).to_dict()
    raise TypeError("Records must be ArtifactRecord instances or mappings.")


def load_jsonl(path: PathLike) -> list[dict[str, Any]]:
    """Load and validate all non-empty JSONL records from a file."""

    file_path = Path(path)
    records: list[dict[str, Any]] = []

    with file_path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                payload = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON at {file_path}:{line_number}: {exc.msg}"
                ) from exc
            records.append(ArtifactRecord.from_dict(payload).to_dict())

    return records


def save_jsonl(path: PathLike, records: Iterable[RecordInput]) -> int:
    """Overwrite a JSONL file and return the number of saved records."""

    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0

    with file_path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            payload = _record_to_dict(record)
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
            count += 1

    return count


def append_jsonl(path: PathLike, records: Iterable[RecordInput]) -> int:
    """Append validated records to a JSONL file and return the count."""

    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0

    with file_path.open("a", encoding="utf-8", newline="\n") as handle:
        for record in records:
            payload = _record_to_dict(record)
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
            count += 1

    return count
