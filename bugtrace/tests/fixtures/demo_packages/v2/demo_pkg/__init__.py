"""Second demo package version used by differential tests."""

from __future__ import annotations


def normalize_version(value: str) -> str:
    """Keep only the three core release segments."""

    parts = value.split(".")
    return ".".join(str(int(part)) for part in parts[:3])


def is_supported(value: str) -> bool:
    """Start support at 1.1."""

    parts = value.split(".")
    major = int(parts[0])
    minor = int(parts[1]) if len(parts) > 1 else 0
    return major > 1 or (major == 1 and minor >= 1)
