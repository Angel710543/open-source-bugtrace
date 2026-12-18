"""First demo package version used by differential tests."""

from __future__ import annotations


def normalize_version(value: str) -> str:
    """Normalize every numeric release segment."""

    return ".".join(str(int(part)) for part in value.split("."))


def is_supported(value: str) -> bool:
    """Treat every 1.x release as supported."""

    parts = value.split(".")
    major = int(parts[0])
    minor = int(parts[1]) if len(parts) > 1 else 0
    return major >= 1 and (major > 1 or minor >= 0)
