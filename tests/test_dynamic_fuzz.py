from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from bugtrace.common import load_jsonl
from bugtrace.dynamic_fuzz import (
    CallScenario,
    DifferentialRunner,
    ExecutionOutcome,
    classify_difference,
    demo_scenarios,
    packaging_scenarios,
    run_differential_fuzz,
)


FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "demo_packages"


def test_differential_runner_detects_return_and_trace_difference() -> None:
    scenario = demo_scenarios()[0]
    runner = DifferentialRunner(
        FIXTURE_ROOT / "v1",
        FIXTURE_ROOT / "v2",
        old_version="v1",
        new_version="v2",
    )
    result = runner.compare(scenario, "1.0.0.1")

    assert result.difference == "return_value_changed"
    assert result.old.value == "1.0.0.1"
    assert result.new.value == "1.0.0"
    assert any("normalize_version" in event for event in result.old.trace)
    assert any("normalize_version" in event for event in result.new.trace)


def test_difference_classifier_covers_call_paths_and_exceptions() -> None:
    old = ExecutionOutcome(ok=True, value="same", trace=["call a"])
    new = ExecutionOutcome(ok=True, value="same", trace=["call b"])
    assert classify_difference(old, new) == "call_path_changed"

    old_exception = ExecutionOutcome(ok=False, exception="ValueError", message="bad")
    new_exception = ExecutionOutcome(ok=False, exception="TypeError", message="bad")
    assert classify_difference(old_exception, new_exception) == "exception_type_changed"


def test_packaging_scenarios_cover_public_parsers_and_epoch_regression() -> None:
    scenarios = {scenario.name: scenario for scenario in packaging_scenarios()}
    assert {"version_parse", "specifier_parse", "requirement_parse"} <= scenarios.keys()
    assert "Specifier.contains" in {
        scenario.function for scenario in scenarios.values()
    }
    epoch = scenarios["epoch_prefix_contains"]
    assert epoch.factory_args == ("==2!1.0.0.0.*",)
    assert "2!1.0.0" in epoch.seeds


def test_fuzz_pipeline_generates_minimal_case_trace_and_repro(tmp_path: Path) -> None:
    output = tmp_path / "processed" / "differential_cases.jsonl"
    result = run_differential_fuzz(
        FIXTURE_ROOT / "v1",
        FIXTURE_ROOT / "v2",
        output_path=output,
        scenarios=[demo_scenarios()[0]],
        old_version="demo-1.0.0",
        new_version="demo-2.0.0",
        max_examples=3,
    )
    rows = load_jsonl(output)

    assert result.cases == 1
    assert len(rows) == 1
    data = rows[0]["data"]
    assert data["difference"] in {
        "return_value_changed",
        "exception_behavior_changed",
    }
    assert data["minimized"] is True
    assert data["old_version"] == "demo-1.0.0"
    assert data["new_result"] != data["old_result"]

    trace_path = tmp_path / data["trace_file"]
    repro_path = tmp_path / data["repro_file"]
    assert trace_path.exists()
    assert repro_path.exists()
    trace_text = trace_path.read_text(encoding="utf-8")
    assert "[OLD]" in trace_text and "[NEW]" in trace_text
    assert "normalize_version" in trace_text

    completed = subprocess.run(
        [sys.executable, str(repro_path)],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert completed.returncode == 0, completed.stderr + completed.stdout
    assert data["difference"] in completed.stdout


def test_hypothesis_discovers_difference_without_seed(tmp_path: Path) -> None:
    scenario = CallScenario(
        name="normalize_version_hypothesis",
        function="normalize_version",
        module="demo_pkg",
        direct="normalize_version",
        strategy="version",
        seeds=(),
    )
    output = tmp_path / "processed" / "differential_cases.jsonl"
    result = run_differential_fuzz(
        FIXTURE_ROOT / "v1",
        FIXTURE_ROOT / "v2",
        output_path=output,
        scenarios=[scenario],
        max_examples=20,
    )
    rows = load_jsonl(output)

    assert result.cases == 1
    assert rows[0]["data"]["generated_by"] == "hypothesis+delta_debugging"
