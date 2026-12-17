"""Hypothesis-driven cross-version fuzzing and artifact generation."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bugtrace.common import ArtifactRecord, RecordType, save_jsonl

from .models import CallScenario, DifferentialComparison, packaging_scenarios
from .runner import DifferentialRunner
from .strategies import get_strategy


@dataclass(slots=True)
class DifferentialFuzzResult:
    """Summary returned by one cross-version fuzzing run."""

    scenarios: int
    cases: int
    output_path: Path
    trace_dir: Path
    repro_dir: Path


def _relative_to_root(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return os.path.relpath(path.resolve(), root.resolve()).replace("\\", "/")


def _shrink_string(
    value: str,
    predicate: Any,
) -> str:
    """Delta-debug a string while preserving the differential predicate."""

    best = value
    changed = True
    while changed and best:
        changed = False
        candidate_lengths = [
            max(1, len(best) // 2),
            max(1, len(best) // 4),
            1,
        ]
        for chunk in dict.fromkeys(candidate_lengths):
            for start in range(0, len(best), chunk):
                candidate = best[:start] + best[start + chunk :]
                if predicate(candidate):
                    best = candidate
                    changed = True
                    break
            if changed:
                break
    return best


def _find_with_hypothesis(
    scenario: CallScenario,
    evaluate: Any,
    *,
    max_examples: int,
) -> str | None:
    if max_examples <= 0:
        return None
    from hypothesis import HealthCheck, find, settings
    from hypothesis.errors import NoSuchExample

    strategy = get_strategy(scenario.strategy)
    try:
        witness = find(
            strategy,
            lambda candidate: evaluate(candidate).is_different,
            settings=settings(
                max_examples=max_examples,
                deadline=None,
                database=None,
                derandomize=True,
                suppress_health_check=list(HealthCheck),
            ),
        )
    except NoSuchExample:
        return None
    return str(witness)


def _trace_text(
    case_id: str,
    scenario: CallScenario,
    input_value: str,
    comparison: DifferentialComparison,
    old_version: str,
    new_version: str,
) -> str:
    def format_outcome(label: str, version: str, outcome: Any) -> list[str]:
        lines = [f"[{label}] version={version}"]
        if outcome.ok:
            lines.append(f"result={outcome.value!r}")
        else:
            lines.append(f"exception={outcome.exception}: {outcome.message}")
        lines.append("call_path:")
        if outcome.trace:
            lines.extend(f"  {index:02d} {event}" for index, event in enumerate(outcome.trace))
        else:
            lines.append("  <no in-root call events>")
        return lines

    lines = [
        f"BugTrace differential trace: {case_id}",
        f"scenario: {scenario.name}",
        f"function: {scenario.function}",
        f"input: {input_value!r}",
        f"difference: {comparison.difference}",
        "",
        *format_outcome("OLD", old_version, comparison.old),
        "",
        *format_outcome("NEW", new_version, comparison.new),
        "",
    ]
    return "\n".join(lines)


def _repro_script(
    *,
    case_id: str,
    scenario: CallScenario,
    input_value: str,
    old_source: str,
    new_source: str,
    old_version: str,
    new_version: str,
    timeout_seconds: float,
) -> str:
    project_root = str(Path(__file__).resolve().parents[2])
    return f'''"""Reproduce BugTrace differential case {case_id}."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path({project_root!r})
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bugtrace.dynamic_fuzz import CallScenario, DifferentialRunner

SCENARIO = CallScenario(
    name={scenario.name!r},
    function={scenario.function!r},
    module={scenario.module!r},
    factory={scenario.factory!r},
    factory_args={scenario.factory_args!r},
    method={scenario.method!r},
    direct={scenario.direct!r},
    call_args={scenario.call_args!r},
    strategy={scenario.strategy!r},
)
INPUT = {input_value!r}
OLD_SOURCE = {old_source!r}
NEW_SOURCE = {new_source!r}


def main() -> None:
    runner = DifferentialRunner(
        OLD_SOURCE,
        NEW_SOURCE,
        old_version={old_version!r},
        new_version={new_version!r},
        timeout_seconds={timeout_seconds!r},
    )
    comparison = runner.compare(SCENARIO, INPUT)
    print("difference:", comparison.difference)
    print("old:", comparison.old.result_summary())
    print("new:", comparison.new.result_summary())
    if comparison.difference is None:
        raise SystemExit("The differential behavior was not reproduced.")


if __name__ == "__main__":
    main()
'''


def _case_record(
    *,
    case_id: str,
    scenario: CallScenario,
    input_value: str,
    comparison: DifferentialComparison,
    old_version: str,
    new_version: str,
    trace_file: str,
    repro_file: str,
    minimized: bool,
    generated_by: str,
) -> ArtifactRecord:
    return ArtifactRecord(
        id=case_id,
        type=RecordType.DIFFERENTIAL_CASE,
        source=f"{old_version}..{new_version}",
        data={
            "function": scenario.function,
            "scenario": scenario.name,
            "input": input_value,
            "old_version": old_version,
            "new_version": new_version,
            "old_result": comparison.old.result_summary(),
            "new_result": comparison.new.result_summary(),
            "difference": comparison.difference,
            "trace_file": trace_file,
            "repro_file": repro_file,
            "old_call_path_length": len(comparison.old.trace),
            "new_call_path_length": len(comparison.new.trace),
            "minimized": minimized,
            "generated_by": generated_by,
        },
    )


def run_differential_fuzz(
    old_source: str | Path,
    new_source: str | Path,
    *,
    output_path: str | Path = "data/processed/differential_cases.jsonl",
    trace_dir: str | Path | None = None,
    repro_dir: str | Path | None = None,
    scenarios: list[CallScenario] | None = None,
    old_version: str = "old",
    new_version: str = "new",
    max_examples: int = 50,
    timeout_seconds: float = 5.0,
    python_executable: str | None = None,
) -> DifferentialFuzzResult:
    """Find and minimize behavioral differences between two source versions."""

    destination = Path(output_path)
    data_root = (
        destination.parent.parent
        if destination.parent.name == "processed"
        else destination.parent
    )
    traces = Path(trace_dir) if trace_dir else data_root / "traces"
    reproductions = Path(repro_dir) if repro_dir else data_root / "reproductions"
    traces.mkdir(parents=True, exist_ok=True)
    reproductions.mkdir(parents=True, exist_ok=True)

    active_scenarios = scenarios or packaging_scenarios()
    runner = DifferentialRunner(
        old_source,
        new_source,
        old_version=old_version,
        new_version=new_version,
        python_executable=python_executable,
        timeout_seconds=timeout_seconds,
    )
    records: list[ArtifactRecord] = []

    for scenario in active_scenarios:
        cache: dict[str, DifferentialComparison] = {}

        def evaluate(candidate: Any) -> DifferentialComparison:
            key = repr(candidate)
            if key not in cache:
                cache[key] = runner.compare(scenario, candidate)
            return cache[key]

        found_inputs: list[tuple[Any, str, str]] = []
        for seed in scenario.seeds:
            comparison = evaluate(seed)
            if comparison.is_different:
                assert comparison.difference is not None
                found_inputs.append(
                    (seed, "seed+delta_debugging", comparison.difference)
                )
                break

        if not found_inputs:
            witness = _find_with_hypothesis(
                scenario,
                evaluate,
                max_examples=max_examples,
            )
            if witness is not None:
                outcome = evaluate(witness)
                if outcome.is_different:
                    assert outcome.difference is not None
                    found_inputs.append(
                        (witness, "hypothesis+delta_debugging", outcome.difference)
                    )

        unique_inputs: dict[str, tuple[Any, str, str]] = {}
        for item in found_inputs:
            unique_inputs.setdefault(repr(item[0]), item)

        minimized_inputs: set[Any] = set()
        for original_input, method, target_difference in unique_inputs.values():
            minimized = _shrink_string(
                str(original_input),
                lambda candidate: (
                    evaluate(candidate).difference == target_difference
                ),
            )
            if minimized in minimized_inputs:
                continue
            comparison = evaluate(minimized)
            if comparison.difference != target_difference:
                comparison = evaluate(original_input)
                minimized = str(original_input)
            if minimized in minimized_inputs:
                continue
            minimized_inputs.add(minimized)

            index = len(records) + 1
            digest = hashlib.sha1(
                f"{scenario.name}:{minimized}".encode("utf-8")
            ).hexdigest()[:8]
            case_id = f"differential-{index:03d}-{digest}"
            trace_path = traces / f"case_{index:03d}_{digest}.trace.txt"
            repro_path = reproductions / f"case_{index:03d}_{digest}.py"
            trace_path.write_text(
                _trace_text(
                    case_id,
                    scenario,
                    minimized,
                    comparison,
                    old_version,
                    new_version,
                ),
                encoding="utf-8",
                newline="\n",
            )
            repro_path.write_text(
                _repro_script(
                    case_id=case_id,
                    scenario=scenario,
                    input_value=minimized,
                    old_source=runner.old_source,
                    new_source=runner.new_source,
                    old_version=old_version,
                    new_version=new_version,
                    timeout_seconds=timeout_seconds,
                ),
                encoding="utf-8",
                newline="\n",
            )
            records.append(
                _case_record(
                    case_id=case_id,
                    scenario=scenario,
                    input_value=minimized,
                    comparison=comparison,
                    old_version=old_version,
                    new_version=new_version,
                    trace_file=_relative_to_root(trace_path, data_root),
                    repro_file=_relative_to_root(repro_path, data_root),
                    minimized=True,
                    generated_by=method,
                )
            )

    save_jsonl(destination, records)
    return DifferentialFuzzResult(
        scenarios=len(active_scenarios),
        cases=len(records),
        output_path=destination,
        trace_dir=traces,
        repro_dir=reproductions,
    )
