from __future__ import annotations

import subprocess
from pathlib import Path

from bugtrace.platform import run_full_pipeline


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_offline_full_pipeline_runs_on_git_repository(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Pipeline Test")
    _git(repo, "config", "user.email", "pipeline@example.test")
    package = repo / "packaging"
    package.mkdir()
    version_file = package / "version.py"
    version_file.write_text(
        "class Version:\n"
        "    def __init__(self, value):\n"
        "        if not value:\n"
        "            raise ValueError('empty')\n"
        "        self.value = value\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Initial package")
    version_file.write_text(
        "class Version:\n"
        "    def __init__(self, value):\n"
        "        if not value or '..' in value:\n"
        "            raise ValueError('invalid version')\n"
        "        self.value = value\n"
        "\n"
        "    def __str__(self):\n"
        "        return self.value\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "fix(version): reject repeated separators\n\nCloses #7")

    data_dir = tmp_path / "data"
    result = run_full_pipeline(
        {
            "target_repo": "example/packaging",
            "target_branch": "main",
            "lookback_years": 10,
            "max_commits": 20,
            "max_issues": 5,
            "max_static_commits": 10,
            "max_fuzz_examples": 0,
        },
        repo_path=repo,
        data_dir=data_dir,
        include_github=False,
        max_examples=0,
    )

    assert result["mining"]["commits"] == 2
    assert result["mining"]["bugfix_commits"] == 1
    assert result["static"]["findings"] >= 2
    assert result["constraints"]["cases"] > 0
    assert Path(result["db_path"]).exists()
    assert Path(result["chart_dir"], "timeline.png").exists()
    assert (data_dir / "processed" / "static_findings.jsonl").exists()
    assert (data_dir / "processed" / "constraint_cases.jsonl").exists()
    assert (data_dir / "processed" / "differential_cases.jsonl").exists()
