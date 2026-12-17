"""Isolated worker process used for cross-version differential execution."""

from __future__ import annotations

import contextlib
import importlib
import io
import json
import math
import sys
from pathlib import Path
from typing import Any

from .tracer import TraceRecorder


def _resolve_placeholder(value: Any, input_value: Any) -> Any:
    if isinstance(value, dict):
        if value.get("$input") is True:
            return input_value
        if "$field" in value:
            return input_value[value["$field"]]
        return {
            key: _resolve_placeholder(item, input_value)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_resolve_placeholder(item, input_value) for item in value]
    if isinstance(value, tuple):
        return tuple(_resolve_placeholder(item, input_value) for item in value)
    return value


def _serialize(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        return {"type": "float", "value": repr(value)}
    if isinstance(value, (list, tuple)):
        return [_serialize(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _serialize(item) for key, item in value.items()}
    if isinstance(value, bytes):
        return {"type": "bytes", "value": value.decode("utf-8", errors="replace")}
    if type(value).__repr__ is not object.__repr__:
        encoded = repr(value)
    else:
        encoded = str(value)
    return {"type": type(value).__name__, "value": encoded}


def _normalize_message(message: str, trace_root: str) -> str:
    normalized = message.replace("\r\n", "\n").replace("\\", "/")
    root = trace_root.replace("\\", "/").rstrip("/")
    if root:
        normalized = normalized.replace(root + "/", "").replace(root, "")
    return normalized.strip()


def execute(request: dict[str, Any]) -> dict[str, Any]:
    """Resolve and invoke one request, returning a JSON-serializable result."""

    value = request.get("input")
    trace_root = str(request.get("trace_root") or "")
    if trace_root and trace_root not in sys.path:
        sys.path.insert(0, trace_root)
    recorder = TraceRecorder(trace_root or Path.cwd())
    try:
        module = importlib.import_module(str(request["module"]))
        if request.get("factory"):
            factory_args = _resolve_placeholder(
                request.get("factory_args") or [],
                value,
            )
            instance = getattr(module, str(request["factory"]))(*factory_args)
            callable_object = getattr(instance, str(request["method"]))
        else:
            name = str(request.get("direct") or request.get("function") or "")
            callable_object = module
            for part in name.split("."):
                callable_object = getattr(callable_object, part)

        raw_call_args = request.get("call_args")
        if raw_call_args is None:
            raw_call_args = [{"$input": True}]
        call_args = _resolve_placeholder(raw_call_args, value)
        with recorder, contextlib.redirect_stdout(io.StringIO()):
            result = callable_object(*call_args)
        return {
            "ok": True,
            "value": _serialize(result),
            "exception": None,
            "message": None,
            "trace": recorder.events,
        }
    except Exception as exc:
        return {
            "ok": False,
            "value": None,
            "exception": type(exc).__name__,
            "message": _normalize_message(str(exc), trace_root),
            "trace": recorder.events,
        }


def main() -> None:
    try:
        payload = json.loads(sys.stdin.read())
        response = execute(payload)
    except Exception as exc:
        response = {
            "ok": False,
            "value": None,
            "exception": type(exc).__name__,
            "message": str(exc),
            "trace": [],
        }
    json.dump(response, sys.stdout, ensure_ascii=False)


if __name__ == "__main__":
    main()
