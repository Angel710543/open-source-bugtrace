"""Call-path recording with sys.monitoring and a profile fallback."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable


class TraceRecorder:
    """Record call/return/exception events inside one source root."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.events: list[str] = []
        self._monitoring_id: int | None = None
        self._old_profile: Callable[..., Any] | None = None

    def _location(self, code: Any) -> str | None:
        filename = code.co_filename
        if not filename or filename.startswith("<"):
            return None
        try:
            relative = Path(filename).resolve().relative_to(self.root).as_posix()
        except (ValueError, OSError):
            return None
        qualname = getattr(code, "co_qualname", code.co_name)
        return f"{relative}:{qualname}"

    def _append(self, event: str, code: Any) -> None:
        location = self._location(code)
        if location is not None:
            self.events.append(f"{event} {location}")

    def _on_start(self, code: Any, offset: int) -> None:
        self._append("call", code)

    def _on_return(self, code: Any, offset: int, retval: Any) -> None:
        self._append("return", code)

    def _on_exception(self, code: Any, offset: int, exception: Any) -> None:
        self._append("exception", code)

    def _profile(self, frame: Any, event: str, arg: Any) -> None:
        if event in {"call", "return", "exception"}:
            self._append(event, frame.f_code)

    def __enter__(self) -> "TraceRecorder":
        monitoring = getattr(sys, "monitoring", None)
        if monitoring is not None:
            try:
                for tool_id in (3, 4, 5, 2, 1, 0):
                    if monitoring.get_tool(tool_id) is None:
                        monitoring.use_tool_id(tool_id, "bugtrace")
                        events = (
                            monitoring.events.PY_START
                            | monitoring.events.PY_RETURN
                            | monitoring.events.PY_RAISE
                        )
                        monitoring.register_callback(
                            tool_id, monitoring.events.PY_START, self._on_start
                        )
                        monitoring.register_callback(
                            tool_id, monitoring.events.PY_RETURN, self._on_return
                        )
                        monitoring.register_callback(
                            tool_id, monitoring.events.PY_RAISE, self._on_exception
                        )
                        monitoring.set_events(tool_id, events)
                        self._monitoring_id = tool_id
                        return self
            except (AttributeError, ValueError):
                if self._monitoring_id is not None:
                    monitoring.free_tool_id(self._monitoring_id)
                    self._monitoring_id = None

        self._old_profile = sys.getprofile()
        sys.setprofile(self._profile)
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        monitoring = getattr(sys, "monitoring", None)
        if self._monitoring_id is not None and monitoring is not None:
            try:
                monitoring.set_events(self._monitoring_id, 0)
                monitoring.register_callback(
                    self._monitoring_id, monitoring.events.PY_START, None
                )
                monitoring.register_callback(
                    self._monitoring_id, monitoring.events.PY_RETURN, None
                )
                monitoring.register_callback(
                    self._monitoring_id, monitoring.events.PY_RAISE, None
                )
                monitoring.free_tool_id(self._monitoring_id)
            finally:
                self._monitoring_id = None
        elif self._old_profile is not None or sys.getprofile() is not None:
            sys.setprofile(self._old_profile)


def trace_with_pysnooper(
    function: Callable[..., Any],
    args: tuple[Any, ...],
    output_path: str | Path,
) -> tuple[Any, str]:
    """Optional PySnooper-backed line trace for standalone reproduction."""

    import pysnooper

    @pysnooper.snoop(
        output=str(output_path),
        overwrite=True,
        color=False,
        threaded=False,
    )
    def wrapped(*call_args: Any) -> Any:
        return function(*call_args)

    value = wrapped(*args)
    return value, Path(output_path).read_text(encoding="utf-8", errors="replace")
