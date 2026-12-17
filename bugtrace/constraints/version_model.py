"""Restricted PEP 440 version model used by the Z3 encoder."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from packaging.version import InvalidVersion, Version


class ConstraintError(ValueError):
    """Raised for malformed or unsupported constraints."""


@dataclass(frozen=True, slots=True)
class VersionTerm:
    epoch: int
    release: tuple[int, ...]
    category: int
    stage: int = 0
    pre_num: int = 0
    dev_flag: int = 1
    dev_num: int = 0
    post_num: int = 0

    def fields(self, release_width: int) -> tuple[int, ...]:
        padded = self.release + (0,) * (release_width - len(self.release))
        return (
            self.epoch,
            *padded[:release_width],
            self.category,
            self.stage,
            self.pre_num,
            self.dev_flag,
            self.dev_num,
            self.post_num,
        )

    def format(self, release_width: int) -> str:
        padded_release = self.release + (0,) * (release_width - len(self.release))
        release_text = ".".join(str(part) for part in padded_release[:release_width])
        prefix = f"{self.epoch}!" if self.epoch else ""
        if self.category == 0:
            suffix = f".dev{self.dev_num}"
        elif self.category == 1:
            stage = ("a", "b", "rc")[min(max(self.stage, 0), 2)]
            suffix = f"{stage}{self.pre_num}"
            if self.dev_flag == 0:
                suffix += f".dev{self.dev_num}"
        elif self.category == 4:
            suffix = f".post{self.post_num}"
            if self.dev_flag == 0:
                suffix += f".dev{self.dev_num}"
        else:
            suffix = ""
        return f"{prefix}{release_text}{suffix}"


@dataclass(frozen=True, slots=True)
class Specifier:
    operator: str
    raw_version: str
    term: VersionTerm
    prefix: tuple[int, ...] | None = None
    wildcard: bool = False


SPECIFIER_PATTERN = re.compile(r"^\s*(===|~=|==|!=|<=|>=|<|>)\s*(\S+)\s*$")


def parse_version(raw: str) -> VersionTerm:
    """Parse a stable, pre-release, dev, or post release (no local label)."""

    try:
        parsed = Version(raw)
    except InvalidVersion as exc:
        raise ConstraintError(f"Invalid version: {raw!r}") from exc
    if parsed.local is not None:
        raise ConstraintError(f"Local version labels are not supported: {raw!r}")

    release = tuple(int(part) for part in parsed.release) or (0,)
    epoch = int(parsed.epoch)
    dev_num = int(parsed.dev) if parsed.dev is not None else 0

    if parsed.pre is not None and parsed.post is not None:
        raise ConstraintError(
            f"Post-releases of pre-releases are not supported: {raw!r}"
        )
    if parsed.pre is not None:
        label_to_stage = {
            "a": 0,
            "alpha": 0,
            "b": 1,
            "beta": 1,
            "c": 2,
            "rc": 2,
            "pre": 2,
            "preview": 2,
        }
        pre_label, pre_number = parsed.pre
        return VersionTerm(
            epoch=epoch,
            release=release,
            category=1,
            stage=label_to_stage[pre_label],
            pre_num=int(pre_number),
            dev_flag=0 if parsed.dev is not None else 1,
            dev_num=dev_num,
        )
    if parsed.post is not None:
        return VersionTerm(
            epoch=epoch,
            release=release,
            category=4,
            dev_flag=0 if parsed.dev is not None else 1,
            dev_num=dev_num,
            post_num=int(parsed.post),
        )
    if parsed.dev is not None:
        return VersionTerm(
            epoch=epoch,
            release=release,
            category=0,
            dev_flag=0,
            dev_num=dev_num,
        )
    return VersionTerm(epoch=epoch, release=release, category=3)


def parse_specifier(text: str) -> Specifier:
    match = SPECIFIER_PATTERN.match(text)
    if not match:
        raise ConstraintError(f"Unsupported constraint syntax: {text!r}")
    operator, raw_version = match.groups()
    if operator == "===":
        raise ConstraintError("Arbitrary equality (===) is not supported.")
    wildcard = raw_version.endswith(".*")
    if wildcard:
        if operator not in {"==", "!="}:
            raise ConstraintError(f"Wildcard is not valid with {operator!r}.")
        prefix_text = raw_version[:-2]
        term = parse_version(prefix_text)
        return Specifier(
            operator=operator,
            raw_version=raw_version,
            term=term,
            prefix=term.release,
            wildcard=True,
        )
    return Specifier(operator, raw_version, parse_version(raw_version))


def normalize_constraints(
    constraints: str | Iterable[str] | Mapping[str, Any],
) -> list[str]:
    """Normalize list, mapping, comma-separated, or ``and`` constraints."""

    raw_items: list[str] = []
    if isinstance(constraints, str):
        raw_items = [constraints]
    elif isinstance(constraints, Mapping):
        for operator, values in constraints.items():
            if isinstance(values, (list, tuple, set)):
                raw_items.extend(f"{operator}{value}" for value in values)
            else:
                raw_items.append(f"{operator}{values}")
    else:
        raw_items = [str(item) for item in constraints]

    result: list[str] = []
    for item in raw_items:
        parts = re.split(r"\s*,\s*|\s+(?:and|AND)\s+|\s*;\s*", item.strip())
        for part in parts:
            cleaned = part.strip()
            if cleaned:
                result.append(cleaned)
    return result
