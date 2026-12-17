"""Flask application factory for the BugTrace dashboard."""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_from_directory

from .analytics import dashboard_data
from .charts import generate_charts
from .db import fetch_artifacts, import_data_dir, init_schema

ALLOWED_ARTIFACT_TYPES = {
    "commit",
    "issue",
    "bugfix_link",
    "static_finding",
    "constraint_case",
    "differential_case",
}


def _resolve_runtime_paths(
    db_path: str | Path | None,
    data_dir: str | Path | None,
    chart_dir: str | Path | None,
) -> tuple[Path, Path, Path]:
    data_root = Path(data_dir or os.getenv("BUGTRACE_DATA_DIR", "data")).resolve()
    database = Path(
        db_path or os.getenv("BUGTRACE_DB_PATH") or data_root / "bugtrace.db"
    ).resolve()
    charts = Path(
        chart_dir or os.getenv("BUGTRACE_CHART_DIR") or data_root / "charts"
    ).resolve()
    return database, data_root, charts


def create_app(
    *,
    db_path: str | Path | None = None,
    data_dir: str | Path | None = None,
    chart_dir: str | Path | None = None,
    auto_import: bool = True,
    generate_static_charts: bool = True,
) -> Flask:
    """Create the Flask dashboard app with an existing or imported database."""

    database, data_root, charts = _resolve_runtime_paths(
        db_path, data_dir, chart_dir
    )
    init_schema(database)
    if auto_import:
        import_data_dir(data_root, database)
    if generate_static_charts:
        generate_charts(database, charts)

    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.json.ensure_ascii = False
    app.config.update(
        BUGTRACE_DB=database,
        BUGTRACE_DATA_ROOT=data_root,
        BUGTRACE_CHARTS=charts,
    )

    def charts_for_template() -> dict[str, str]:
        names = (
            "timeline.png",
            "fragile_files.png",
            "change_types.png",
            "constraints.png",
            "differentials.png",
        )
        return {
            Path(name).stem: f"/charts/{name}?v={int((charts / name).stat().st_mtime)}"
            if (charts / name).exists()
            else f"/charts/{name}"
            for name in names
        }

    @app.get("/")
    def dashboard() -> str:
        data = dashboard_data(database)
        return render_template(
            "dashboard.html",
            **data,
            charts=charts_for_template(),
        )

    @app.get("/api/summary")
    def api_summary():
        return jsonify(dashboard_data(database)["summary"])

    @app.get("/api/metrics")
    def api_metrics():
        return jsonify(dashboard_data(database))

    @app.get("/api/artifacts/<record_type>")
    def api_artifacts(record_type: str):
        if record_type not in ALLOWED_ARTIFACT_TYPES:
            return jsonify({"error": "unsupported record type"}), 404
        try:
            limit = int(request.args.get("limit", "100"))
        except ValueError:
            limit = 100
        limit = min(max(limit, 1), 500)
        return jsonify(
            {
                "type": record_type,
                "records": fetch_artifacts(database, record_type, limit=limit),
            }
        )

    @app.get("/charts/<path:filename>")
    def chart_file(filename: str):
        return send_from_directory(charts, filename)

    @app.get("/files/<path:filename>")
    def artifact_file(filename: str):
        root = data_root.resolve()
        candidate = (root / filename).resolve()
        if candidate != root and root not in candidate.parents:
            abort(404)
        if not candidate.is_file():
            abort(404)
        return send_from_directory(candidate.parent, candidate.name)

    @app.get("/healthz")
    def healthz():
        return jsonify(
            {
                "status": "ok",
                "database": str(database),
                "database_exists": database.exists(),
            }
        )

    return app
