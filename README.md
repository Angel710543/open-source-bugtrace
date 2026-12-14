# BugTrace

BugTrace 是一个面向 Python 开源项目的缺陷演化分析平台。项目以
`pypa/packaging` 为案例，结合 Git 历史、GitHub Issue、静态分析、
Z3 约束求解、动态追踪和跨版本模糊测试，分析缺陷演化规律与测试薄弱点。

## Repository layout

```text
bugtrace/
├── common/              Shared record schemas and JSONL helpers
├── mining/              Git and GitHub data collection
├── static_analysis/     AST and LibCST analysis
├── constraints/         Z3 constraints and boundary inputs
├── dynamic_fuzz/        Tracing, differential tests, and fuzzing
└── platform/            SQLite, CLI, Flask, and charts
tests/                   Unit and integration tests
configs/                 Runtime configuration
docs/                    Architecture and data contracts
data/                    Generated data (not committed)
```

## Setup

Run these commands in Git Bash from the repository root:

```bash
python --version
python -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pytest
```

The Python version must be 3.11 or newer.

## Module ownership

| Module | Owner | Output |
|---|---|---|
| `bugtrace/mining` | Member 1 | `bugfix_links.jsonl` |
| `bugtrace/static_analysis` | Member 2 | `static_findings.jsonl` |
| `bugtrace/constraints` | Member 3 | `constraint_cases.jsonl` |
| `bugtrace/dynamic_fuzz` | Member 4 | `differential_cases.jsonl` |
| `bugtrace/platform` | Member 5 | SQLite, CLI, Flask |

## Git workflow

All team members work on feature branches and open pull requests into `main`.
Do not commit `.env`, virtual environments, databases, raw data, or trace files.

```text
feature/mining
feature/static-analysis
feature/z3-constraints
feature/dynamic-fuzz
feature/platform
```

See `docs/architecture.md` and `docs/contracts.md` before implementing a module.
