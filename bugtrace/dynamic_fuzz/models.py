"""Shared models for differential execution."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

INPUT_PLACEHOLDER: dict[str, Any] = {"$input": True}


@dataclass(frozen=True, slots=True)
class CallScenario:
    """A callable invocation pattern executed against two versions."""

    name: str
    function: str
    module: str
    factory: str | None = None
    factory_args: tuple[Any, ...] = ()
    method: str | None = None
    direct: str | None = None
    call_args: tuple[Any, ...] = (INPUT_PLACEHOLDER,)
    strategy: str = "version"
    seeds: tuple[str, ...] = ()

    def request(self, value: Any, *, trace_root: str) -> dict[str, Any]:
        return {
            "module": self.module,
            "factory": self.factory,
            "factory_args": list(self.factory_args),
            "method": self.method,
            "direct": self.direct,
            "call_args": list(self.call_args),
            "input": value,
            "trace_root": trace_root,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class ExecutionOutcome:
    """Serialized result and trace from one isolated Python process."""

    ok: bool
    value: Any = None
    exception: str | None = None
    message: str | None = None
    trace: list[str] = field(default_factory=list)

    def result_summary(self) -> Any:
        if self.ok:
            return self.value
        return {"exception": self.exception, "message": self.message}

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "value": self.value,
            "exception": self.exception,
            "message": self.message,
            "trace": self.trace,
        }


@dataclass(slots=True)
class DifferentialComparison:
    """Comparison outcome for one input across two versions."""

    old: ExecutionOutcome
    new: ExecutionOutcome
    difference: str | None

    @property
    def is_different(self) -> bool:
        return self.difference is not None


def packaging_scenarios() -> list[CallScenario]:
    """Return differential scenarios for the pypa/packaging case study."""

    return [
        CallScenario(
            name="specifier_contains",
            function="Specifier.contains",
            module="packaging.specifiers",
            factory="Specifier",
            factory_args=(">=1.0",),
            method="contains",
            strategy="version",
            seeds=("1.0", "1.0.dev1", "1.9", "2.0a1", "2.0", "1.5.post1"),
        ),
        CallScenario(
            name="epoch_prefix_contains",
            function="Specifier.contains",
            module="packaging.specifiers",
            factory="Specifier",
            factory_args=("==2!1.0.0.0.*",),
            method="contains",
            strategy="version",
            seeds=("2!1.0.0",),
        ),
        CallScenario(
            name="version_parse",
            function="Version",
            module="packaging.version",
            direct="Version",
            strategy="version",
            seeds=("1.0", "1.0.dev1", "1.0a1", "1.0.post1", "1!2.0"),
        ),
        CallScenario(
            name="specifier_parse",
            function="Specifier",
            module="packaging.specifiers",
            direct="Specifier",
            strategy="specifier",
            seeds=(
                ">=1.0",
                "~=1.4.2",
                "==1.2.*",
                "!=1.0+local",
                "==1.0+local",
            ),
        ),
        CallScenario(
            name="requirement_parse",
            function="Requirement",
            module="packaging.requirements",
            direct="Requirement",
            strategy="requirement",
            seeds=(
                "demo>=1.0",
                "demo>=1.0,<2.0",
                "demo[extra]~=1.4",
                "demo==1.2.*",
                "demo>=1.0; python_version >= '3.11'",
            ),
        ),
    ]


def demo_scenarios(module_name: str = "demo_pkg") -> list[CallScenario]:
    """Scenarios for the self-contained bundled demo package."""

    return [
        CallScenario(
            name="normalize_version",
            function="normalize_version",
            module=module_name,
            direct="normalize_version",
            strategy="version",
            seeds=("1.0.0.1", "01.0.0", "1.0", "0.0.0.7"),
        ),
        CallScenario(
            name="is_supported",
            function="is_supported",
            module=module_name,
            direct="is_supported",
            strategy="version",
            seeds=("1.0", "1.1", "0.9", "2.0", "1.0.4"),
        ),
    ]
