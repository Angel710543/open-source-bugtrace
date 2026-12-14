from __future__ import annotations

import json

import pytest

from bugtrace import __version__
from bugtrace.common import (
    ArtifactRecord,
    RecordType,
    append_jsonl,
    load_jsonl,
    save_jsonl,
)


def test_package_version() -> None:
    assert __version__ == "0.1.0"


def test_jsonl_round_trip(tmp_path) -> None:
    path = tmp_path / "records.jsonl"
    first = ArtifactRecord(
        id="bugfix-001",
        type=RecordType.BUGFIX_LINK,
        source="fixture",
        data={"issue_number": 12, "commit_id": "abc123"},
    )
    second = ArtifactRecord(
        id="constraint-001",
        type=RecordType.CONSTRAINT_CASE,
        source="fixture",
        data={"constraints": [">=1.0", "<2.0"], "satisfiable": True},
    )

    assert save_jsonl(path, [first]) == 1
    assert append_jsonl(path, [second]) == 1

    loaded = load_jsonl(path)
    assert loaded == [first.to_dict(), second.to_dict()]


def test_invalid_jsonl_reports_line_number(tmp_path) -> None:
    path = tmp_path / "broken.jsonl"
    path.write_text("{broken}\n", encoding="utf-8")

    with pytest.raises(ValueError, match=":1:"):
        load_jsonl(path)


def test_unknown_record_type_is_rejected() -> None:
    payload = {
        "id": "bad-001",
        "type": "unknown",
        "source": "fixture",
        "data": {},
    }

    with pytest.raises(ValueError, match="Unsupported record type"):
        ArtifactRecord.from_dict(payload)
