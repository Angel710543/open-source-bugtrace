"""Member 4: Dynamic tracing, differential checks, and fuzzing."""

from .models import (
    CallScenario,
    DifferentialComparison,
    ExecutionOutcome,
    demo_scenarios,
    packaging_scenarios,
)
from .pipeline import DifferentialFuzzResult, run_differential_fuzz
from .runner import (
    DifferentialRunner,
    classify_difference,
    run_worker,
)
from .strategies import get_strategy
from .tracer import TraceRecorder, trace_with_pysnooper

__all__ = [
    "CallScenario",
    "DifferentialComparison",
    "DifferentialFuzzResult",
    "DifferentialRunner",
    "ExecutionOutcome",
    "TraceRecorder",
    "classify_difference",
    "demo_scenarios",
    "get_strategy",
    "packaging_scenarios",
    "run_differential_fuzz",
    "run_worker",
    "trace_with_pysnooper",
]
