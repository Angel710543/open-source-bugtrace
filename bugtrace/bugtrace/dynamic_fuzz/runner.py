"""Subprocess-based differential runner."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from .models import (
    CallScenario,
    DifferentialComparison,
    ExecutionOutcome,
)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _worker_environment() -> dict[str, str]:
    environment = os.environ.copy()
    root = str(_project_root())
    existing = environment.get("PYTHONPATH", "")
    environment["PYTHONPATH"] = (
        root if not existing else root + os.pathsep + existing
    )
    environment.setdefault("PYTHONIOENCODING", "utf-8")
    return environment


def run_worker(
    request: dict[str, Any],
    *,
    python_executable: str | None = None,
    timeout_seconds: float = 5.0,
) -> ExecutionOutcome:
    """Run one request in a fresh Python process."""

    python = python_executable or sys.executable
    try:
        completed = subprocess.run(
            [python, "-m", "bugtrace.dynamic_fuzz.worker"],
            input=json.dumps(request, ensure_ascii=False),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(_project_root()),
            env=_worker_environment(),
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ExecutionOutcome(
            ok=False,
            exception="TimeoutExpired",
            message=f"Execution exceeded {timeout_seconds:g} seconds",
        )

    stdout = completed.stdout.strip()
    if not stdout:
        stderr = completed.stderr.strip()
        return ExecutionOutcome(
            ok=False,
            exception="WorkerProcessError",
            message=stderr or f"Worker exited with code {completed.returncode}",
        )
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return ExecutionOutcome(
            ok=False,
            exception="WorkerProtocolError",
            message=stdout[:500],
        )
    return ExecutionOutcome(
        ok=bool(payload.get("ok")),
        value=payload.get("value"),
        exception=payload.get("exception"),
        message=payload.get("message"),
        trace=list(payload.get("trace") or []),
    )


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def classify_difference(
    old: ExecutionOutcome,
    new: ExecutionOutcome,
) -> str | None:
    """Return a stable difference label, or ``None`` when equivalent."""

    if old.ok != new.ok:
        return "exception_behavior_changed"
    if not old.ok:
        if old.exception != new.exception:
            return "exception_type_changed"
        if old.message != new.message:
            return "exception_message_changed"
    elif _canonical(old.value) != _canonical(new.value):
        return "return_value_changed"
    if old.trace != new.trace:
        return "call_path_changed"
    return None


class DifferentialRunner:
    """Execute the same input against old and new source trees."""

    def __init__(
        self,
        old_source: str | Path,
        new_source: str | Path,
        *,
        old_version: str = "old",
        new_version: str = "new",
        python_executable: str | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        self.old_source = str(Path(old_source).resolve())
        self.new_source = str(Path(new_source).resolve())
        self.old_version = old_version
        self.new_version = new_version
        self.python_executable = python_executable
        self.timeout_seconds = timeout_seconds

    def compare(
        self,
        scenario: CallScenario,
        input_value: Any,
    ) -> DifferentialComparison:
        old = run_worker(
            scenario.request(input_value, trace_root=self.old_source),
            python_executable=self.python_executable,
            timeout_seconds=self.timeout_seconds,
        )
        new = run_worker(
            scenario.request(input_value, trace_root=self.new_source),
            python_executable=self.python_executable,
            timeout_seconds=self.timeout_seconds,
        )
        return DifferentialComparison(
            old=old,
            new=new,
            difference=classify_difference(old, new),
        )
