"""Static Matplotlib chart generation for reports and the web dashboard."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from .analytics import dashboard_data

INK = "#17211c"
MUTED = "#66736c"
GRID = "#dce4de"
GREEN = "#0b745f"
ORANGE = "#c65f2e"
BLUE = "#496b7a"
GOLD = "#c4972f"
RED = "#b9453c"


def _style_axis(axis: Any) -> None:
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.spines["left"].set_color(GRID)
    axis.spines["bottom"].set_color(GRID)
    axis.tick_params(colors=MUTED, labelsize=9)
    axis.grid(axis="y", color=GRID, linewidth=0.8, alpha=0.8)
    axis.set_axisbelow(True)
    axis.yaxis.set_major_locator(MaxNLocator(integer=True))


def _empty(axis: Any, title: str) -> None:
    axis.text(
        0.5,
        0.5,
        title,
        ha="center",
        va="center",
        color=MUTED,
        transform=axis.transAxes,
        fontsize=11,
    )
    axis.set_axis_off()


def _finish(fig: Any, path: Path) -> Path:
    fig.patch.set_facecolor("white")
    fig.tight_layout(pad=1.5)
    fig.savefig(path, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def _timeline_chart(data: dict[str, Any], path: Path) -> Path:
    rows = data["timeline"]
    fig, axis = plt.subplots(figsize=(10, 3.8))
    if not rows:
        _empty(axis, "No timeline data")
        return _finish(fig, path)
    periods = [row["period"] for row in rows]
    positions = list(range(len(periods)))
    total = [row["total_commits"] for row in rows]
    bugfixes = [row["bugfix_commits"] for row in rows]
    opened = [row["issues_opened"] for row in rows]
    closed = [row["issues_closed"] for row in rows]
    axis.bar(
        [x - 0.18 for x in positions],
        total,
        width=0.36,
        color="#cfdad4",
        label="All commits",
    )
    axis.bar(
        [x + 0.18 for x in positions],
        bugfixes,
        width=0.36,
        color=GREEN,
        label="Bugfix commits",
    )
    axis.plot(
        positions,
        opened,
        color=ORANGE,
        linewidth=2,
        marker="o",
        markersize=3.5,
        label="Issues opened",
    )
    axis.plot(
        positions,
        closed,
        color=BLUE,
        linewidth=1.8,
        marker="s",
        markersize=3,
        label="Issues closed",
    )
    axis.set_xticks(positions, periods, rotation=30 if len(periods) > 10 else 0)
    axis.set_ylabel("Count", color=MUTED, fontsize=9)
    _style_axis(axis)
    axis.legend(frameon=False, fontsize=8, ncol=4, loc="upper left")
    return _finish(fig, path)


def _fragile_chart(data: dict[str, Any], path: Path) -> Path:
    rows = list(reversed(data["fragile_files"][:10]))
    fig, axis = plt.subplots(figsize=(7.2, 4.2))
    if not rows:
        _empty(axis, "No changed-file data")
        return _finish(fig, path)
    labels = [Path(row["file"]).name for row in rows]
    scores = [row["score"] for row in rows]
    colors = [GREEN if index >= len(rows) - 3 else "#80aa9d" for index in range(len(rows))]
    axis.barh(labels, scores, color=colors, height=0.62)
    for y, value in enumerate(scores):
        axis.text(value + max(scores) * 0.015, y, f"{value:g}", va="center", fontsize=8, color=INK)
    axis.set_xlabel("Fragility score", color=MUTED, fontsize=9)
    axis.set_xlim(0, max(scores) * 1.16 if scores else 1)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.spines["left"].set_color(GRID)
    axis.spines["bottom"].set_color(GRID)
    axis.tick_params(colors=MUTED, labelsize=8.5)
    axis.grid(axis="x", color=GRID, linewidth=0.8, alpha=0.8)
    axis.set_axisbelow(True)
    return _finish(fig, path)


def _change_chart(data: dict[str, Any], path: Path) -> Path:
    rows = data["static_change_counts"]
    fig, axis = plt.subplots(figsize=(6.8, 3.3))
    if not rows:
        _empty(axis, "No static findings")
        return _finish(fig, path)
    labels = [str(row["change_type"]).replace("_", " ") for row in rows]
    values = [int(row["count"]) for row in rows]
    palette = [GREEN, ORANGE, BLUE, GOLD, RED, "#6c877c"]
    axis.bar(labels, values, color=[palette[index % len(palette)] for index in range(len(rows))], width=0.62)
    for index, value in enumerate(values):
        axis.text(index, value, str(value), ha="center", va="bottom", fontsize=8, color=INK)
    axis.tick_params(axis="x", rotation=22)
    _style_axis(axis)
    return _finish(fig, path)


def _constraint_chart(data: dict[str, Any], path: Path) -> Path:
    summary = data["constraint_summary"]
    labels = ["Satisfiable", "Unsatisfiable", "Unknown"]
    values = [
        summary.get("satisfiable", 0),
        summary.get("unsatisfiable", 0),
        summary.get("unknown", 0),
    ]
    fig, axis = plt.subplots(figsize=(5.4, 2.8))
    if not any(values):
        _empty(axis, "No constraint cases")
        return _finish(fig, path)
    axis.bar(labels, values, color=[GREEN, RED, GOLD], width=0.58)
    for index, value in enumerate(values):
        axis.text(index, value, str(value), ha="center", va="bottom", fontsize=9, color=INK)
    _style_axis(axis)
    return _finish(fig, path)


def _differential_chart(data: dict[str, Any], path: Path) -> Path:
    grouped: dict[str, int] = {}
    for row in data["differential_summary"]:
        function = str(row["function"] or "unknown")
        grouped[function] = grouped.get(function, 0) + int(row["count"])
    rows = sorted(grouped.items(), key=lambda item: (-item[1], item[0]))[:10]
    fig, axis = plt.subplots(figsize=(6.8, 3.3))
    if not rows:
        _empty(axis, "No differential cases")
        return _finish(fig, path)
    labels = [item[0] for item in reversed(rows)]
    values = [item[1] for item in reversed(rows)]
    axis.barh(labels, values, color=ORANGE, height=0.58)
    for index, value in enumerate(values):
        axis.text(value + max(values) * 0.02, index, str(value), va="center", fontsize=8, color=INK)
    axis.set_xlim(0, max(values) * 1.18 if values else 1)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.spines["left"].set_color(GRID)
    axis.spines["bottom"].set_color(GRID)
    axis.tick_params(colors=MUTED, labelsize=8.5)
    axis.grid(axis="x", color=GRID, linewidth=0.8, alpha=0.8)
    axis.set_axisbelow(True)
    axis.xaxis.set_major_locator(MaxNLocator(integer=True))
    return _finish(fig, path)


def generate_charts(
    db_path: str | Path,
    output_dir: str | Path,
) -> dict[str, Path]:
    """Generate all dashboard charts and return their paths."""

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    data = dashboard_data(db_path)
    return {
        "timeline": _timeline_chart(data, destination / "timeline.png"),
        "fragile_files": _fragile_chart(data, destination / "fragile_files.png"),
        "change_types": _change_chart(data, destination / "change_types.png"),
        "constraints": _constraint_chart(data, destination / "constraints.png"),
        "differentials": _differential_chart(
            data, destination / "differentials.png"
        ),
    }
