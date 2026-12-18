"""Unified command-line interface for BugTrace."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from bugtrace import __version__
from bugtrace.constraints import ConstraintError, run_constraint_cases
from bugtrace.dynamic_fuzz import (
    demo_scenarios,
    packaging_scenarios,
    run_differential_fuzz,
)
from bugtrace.mining import (
    GitError,
    GitHubAPIError,
    collect_repository_data,
    detect_python_import_root,
    ensure_repository,
    materialize_git_ref,
)
from bugtrace.static_analysis import analyze_repository

from .charts import generate_charts
from .db import import_data_dir
from .demo import run_demo
from .pipeline import load_config, run_full_pipeline
from .web import create_app


def _add_data_dir(parser: argparse.ArgumentParser, default: str = "data") -> None:
    parser.add_argument("--data-dir", type=Path, default=Path(default))


def _cmd_mine(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    target = args.target or config.get("target_repo", "pypa/packaging")
    branch = args.branch or config.get("target_branch", "main")
    repository = ensure_repository(
        args.repo or args.data_dir / "raw" / "packaging-source",
        f"https://github.com/{target}.git",
        branch=branch,
        clone=True,
    )
    result = collect_repository_data(
        repository,
        target_repo=target,
        branch=branch,
        lookback_years=args.lookback_years
        or int(config.get("lookback_years", 3)),
        max_commits=args.max_commits or int(config.get("max_commits", 500)),
        max_issues=args.max_issues or int(config.get("max_issues", 100)),
        token=args.token or os.getenv("GITHUB_TOKEN"),
        timeout=int(config.get("timeout_seconds", 30)),
        include_github=not args.no_github,
        output_dir=args.data_dir / "processed",
    )
    print(
        f"mine: {result.commits} commits, {result.bugfix_commits} bugfix commits, "
        f"{result.issues} issues, {result.bugfix_links} links"
    )
    if result.github_error:
        print(f"warning: {result.github_error}", file=sys.stderr)
    return 0


def _cmd_static(args: argparse.Namespace) -> int:
    repository = Path(args.repo or args.data_dir / "raw" / "packaging-source")
    result = analyze_repository(
        repository,
        links_path=args.links or args.data_dir / "processed" / "bugfix_links.jsonl",
        commits_path=args.commits or args.data_dir / "processed" / "commits.jsonl",
        output_path=args.output
        or args.data_dir / "processed" / "static_findings.jsonl",
        max_commits=args.max_commits,
    )
    print(
        f"static: {result.commits_analyzed} commits, {result.files_analyzed} files, "
        f"{result.findings} findings"
    )
    return 0


def _cmd_constraints(args: argparse.Namespace) -> int:
    result = run_constraint_cases(
        args.output or args.data_dir / "processed" / "constraint_cases.jsonl",
        input_path=args.input,
    )
    print(
        f"constraints: {result.cases} cases, {result.satisfiable} satisfiable, "
        f"{result.unsatisfiable} unsatisfiable"
    )
    return 0


def _demo_fixture_paths() -> tuple[Path, Path]:
    root = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "demo_packages"
    return root / "v1", root / "v2"


def _cmd_fuzz(args: argparse.Namespace) -> int:
    old_ref = args.old_ref
    new_ref = args.new_ref
    if args.old_source and args.new_source:
        old_source, new_source = args.old_source, args.new_source
        old_label = args.old_version or old_ref or "old"
        new_label = args.new_version or new_ref or "new"
    elif args.repo and old_ref and new_ref:
        versions_root = args.data_dir / "raw" / "versions"
        old_dir = materialize_git_ref(
            args.repo,
            old_ref,
            versions_root / old_ref.replace("/", "_"),
        )
        new_dir = materialize_git_ref(
            args.repo,
            new_ref,
            versions_root / new_ref.replace("/", "_"),
        )
        module = "demo_pkg" if args.scenario == "demo" else "packaging"
        old_source = detect_python_import_root(old_dir, module)
        new_source = detect_python_import_root(new_dir, module)
        old_label = args.old_version or old_ref
        new_label = args.new_version or new_ref
    elif args.scenario == "demo":
        old_source, new_source = _demo_fixture_paths()
        old_label = old_ref or "demo-1.0.0"
        new_label = new_ref or "demo-2.0.0"
    else:
        raise SystemExit("fuzz requires --old-source/--new-source or --repo/--old-ref/--new-ref")

    scenarios = (
        demo_scenarios() if args.scenario == "demo" else packaging_scenarios()
    )
    result = run_differential_fuzz(
        old_source,
        new_source,
        output_path=args.output
        or args.data_dir / "processed" / "differential_cases.jsonl",
        scenarios=scenarios,
        old_version=old_label,
        new_version=new_label,
        max_examples=args.max_examples,
        timeout_seconds=args.timeout,
    )
    print(
        f"fuzz: {result.scenarios} scenarios, {result.cases} differential cases"
    )
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    counts = import_data_dir(args.data_dir, args.db or args.data_dir / "bugtrace.db")
    print(json.dumps(counts, ensure_ascii=False, indent=2))
    if not args.no_charts:
        generate_charts(
            args.db or args.data_dir / "bugtrace.db",
            args.charts or args.data_dir / "charts",
        )
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    db_path = args.db or args.data_dir / "bugtrace.db"
    if not db_path.exists():
        import_data_dir(args.data_dir, db_path)
    charts = generate_charts(db_path, args.charts or args.data_dir / "charts")
    print(f"report: generated {len(charts)} charts in {charts['timeline'].parent}")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    app = create_app(
        db_path=args.db,
        data_dir=args.data_dir,
        chart_dir=args.charts,
    )
    print(f"BugTrace dashboard: http://{args.host}:{args.port}")
    app.run(
        host=args.host,
        port=args.port,
        debug=args.debug,
        use_reloader=False,
    )
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    result = run_demo(args.output_dir, max_examples=args.max_examples)
    print(f"demo: {result.counts}")
    print(f"database: {result.db_path}")
    print(f"charts: {result.chart_dir}")
    print(
        f"serve: python -m bugtrace serve --data-dir {result.data_dir} "
        f"--db {result.db_path} --charts {result.chart_dir}"
    )
    return 0


def _cmd_pipeline(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    if args.max_commits is not None:
        config["max_commits"] = args.max_commits
    if args.max_issues is not None:
        config["max_issues"] = args.max_issues
    if args.max_fuzz_examples is not None:
        config["max_fuzz_examples"] = args.max_fuzz_examples
    summary = run_full_pipeline(
        config,
        repo_path=args.repo,
        data_dir=args.data_dir,
        token=os.getenv("GITHUB_TOKEN"),
        include_github=not args.no_github,
        skip_mine=args.skip_mine,
        skip_dynamic=args.skip_dynamic,
        old_source=args.old_source,
        new_source=args.new_source,
        old_ref=args.old_ref,
        new_ref=args.new_ref,
        max_examples=args.max_fuzz_examples,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"dashboard: python -m bugtrace serve --data-dir {summary['data_dir']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bugtrace",
        description="BugTrace defect-evolution analysis toolkit",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    mine = subparsers.add_parser("mine", help="collect Git and GitHub data")
    _add_data_dir(mine)
    mine.add_argument("--config", type=Path)
    mine.add_argument("--repo", type=Path)
    mine.add_argument("--target")
    mine.add_argument("--branch")
    mine.add_argument("--lookback-years", type=int)
    mine.add_argument("--max-commits", type=int)
    mine.add_argument("--max-issues", type=int)
    mine.add_argument("--token")
    mine.add_argument("--no-github", action="store_true")
    mine.set_defaults(func=_cmd_mine)

    static = subparsers.add_parser("static", help="run AST/LibCST diff analysis")
    _add_data_dir(static)
    static.add_argument("--repo", type=Path)
    static.add_argument("--links", type=Path)
    static.add_argument("--commits", type=Path)
    static.add_argument("--output", type=Path)
    static.add_argument("--max-commits", type=int)
    static.set_defaults(func=_cmd_static)

    constraints = subparsers.add_parser("constraints", help="solve Z3 constraint cases")
    _add_data_dir(constraints)
    constraints.add_argument("--output", type=Path)
    constraints.add_argument("--input", type=Path)
    constraints.set_defaults(func=_cmd_constraints)

    fuzz = subparsers.add_parser("fuzz", help="run cross-version differential fuzzing")
    _add_data_dir(fuzz)
    fuzz.add_argument("--old-source", type=Path)
    fuzz.add_argument("--new-source", type=Path)
    fuzz.add_argument("--repo", type=Path)
    fuzz.add_argument("--old-ref")
    fuzz.add_argument("--new-ref")
    fuzz.add_argument("--old-version")
    fuzz.add_argument("--new-version")
    fuzz.add_argument("--scenario", choices=["packaging", "demo"], default="packaging")
    fuzz.add_argument("--max-examples", type=int, default=50)
    fuzz.add_argument("--timeout", type=float, default=5.0)
    fuzz.add_argument("--output", type=Path)
    fuzz.set_defaults(func=_cmd_fuzz)

    importer = subparsers.add_parser("import", help="import JSONL files into SQLite")
    _add_data_dir(importer)
    importer.add_argument("--db", type=Path)
    importer.add_argument("--charts", type=Path)
    importer.add_argument("--no-charts", action="store_true")
    importer.set_defaults(func=_cmd_import)

    report = subparsers.add_parser("report", help="generate Matplotlib charts")
    _add_data_dir(report)
    report.add_argument("--db", type=Path)
    report.add_argument("--charts", type=Path)
    report.set_defaults(func=_cmd_report)

    serve = subparsers.add_parser("serve", help="start the Flask dashboard")
    _add_data_dir(serve)
    serve.add_argument("--db", type=Path)
    serve.add_argument("--charts", type=Path)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=5000)
    serve.add_argument("--debug", action="store_true")
    serve.set_defaults(func=_cmd_serve)

    demo = subparsers.add_parser("demo", help="build an offline demonstration dataset")
    demo.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/demo"),
    )
    demo.add_argument("--max-examples", type=int, default=12)
    demo.set_defaults(func=_cmd_demo)

    pipeline = subparsers.add_parser("pipeline", help="run the complete analysis pipeline")
    _add_data_dir(pipeline)
    pipeline.add_argument("--config", type=Path)
    pipeline.add_argument("--repo", type=Path)
    pipeline.add_argument("--no-github", action="store_true")
    pipeline.add_argument("--skip-mine", action="store_true")
    pipeline.add_argument("--skip-dynamic", action="store_true")
    pipeline.add_argument("--old-source", type=Path)
    pipeline.add_argument("--new-source", type=Path)
    pipeline.add_argument("--old-ref")
    pipeline.add_argument("--new-ref")
    pipeline.add_argument("--max-commits", type=int)
    pipeline.add_argument("--max-issues", type=int)
    pipeline.add_argument("--max-fuzz-examples", type=int)
    pipeline.set_defaults(func=_cmd_pipeline)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ConstraintError, GitError, GitHubAPIError) as exc:
        print(f"bugtrace: error: {exc}", file=sys.stderr)
        return 2
