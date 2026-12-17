from __future__ import annotations

import sqlite3
from pathlib import Path

from bugtrace.platform import create_app, dashboard_data, import_data_dir
from bugtrace.platform.cli import main


def test_demo_cli_builds_database_charts_and_dashboard(tmp_path: Path, capsys) -> None:
    demo_dir = tmp_path / "demo"
    code = main(
        [
            "demo",
            "--output-dir",
            str(demo_dir),
            "--max-examples",
            "0",
        ]
    )
    assert code == 0
    output = capsys.readouterr().out
    assert "database:" in output

    db_path = demo_dir / "bugtrace.db"
    chart_dir = demo_dir / "charts"
    assert db_path.exists()
    for chart in (
        "timeline.png",
        "fragile_files.png",
        "change_types.png",
        "constraints.png",
        "differentials.png",
    ):
        path = chart_dir / chart
        assert path.exists()
        assert path.stat().st_size > 1000

    with sqlite3.connect(db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM commits").fetchone()[0] == 10
        assert connection.execute("SELECT COUNT(*) FROM issues").fetchone()[0] == 6
        assert connection.execute("SELECT COUNT(*) FROM bugfix_links").fetchone()[0] == 6
        assert connection.execute("SELECT COUNT(*) FROM static_findings").fetchone()[0] >= 9
        assert connection.execute("SELECT COUNT(*) FROM constraint_cases").fetchone()[0] >= 9
        assert connection.execute("SELECT COUNT(*) FROM differential_cases").fetchone()[0] == 2

    before = import_data_dir(demo_dir, db_path)
    after = import_data_dir(demo_dir, db_path)
    assert before == after

    data = dashboard_data(db_path)
    assert data["summary"]["total_commits"] == 10
    assert data["summary"]["bugfix_commits"] == 6
    assert data["summary"]["differential_cases"] == 2
    assert data["timeline"]
    assert data["fragile_files"][0]["score"] > 0
    assert data["constraint_summary"]["unsatisfiable"] >= 3

    app = create_app(
        db_path=db_path,
        data_dir=demo_dir,
        chart_dir=chart_dir,
        auto_import=False,
        generate_static_charts=False,
    )
    app.config.update(TESTING=True)
    client = app.test_client()

    page = client.get("/")
    assert page.status_code == 200
    assert "缺陷演化总览" in page.get_data(as_text=True)
    assert "脆弱文件排行" in page.get_data(as_text=True)

    summary = client.get("/api/summary")
    assert summary.status_code == 200
    assert summary.get_json()["total_commits"] == 10

    metrics = client.get("/api/metrics")
    assert metrics.status_code == 200
    assert metrics.get_json()["summary"]["static_findings"] >= 9

    artifacts = client.get("/api/artifacts/bugfix_link?limit=2")
    assert artifacts.status_code == 200
    assert len(artifacts.get_json()["records"]) == 2

    health = client.get("/healthz")
    assert health.get_json()["status"] == "ok"
    assert client.get("/charts/timeline.png").status_code == 200

    differential = data["differential_cases"][0]
    trace = client.get(f"/files/{differential['trace_file']}")
    assert trace.status_code == 200
    assert b"[OLD]" in trace.data

    assert client.get("/api/artifacts/not-a-type").status_code == 404
    assert client.get("/files/../../etc/passwd").status_code == 404
