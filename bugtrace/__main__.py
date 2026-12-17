"""Package entry point for the unified BugTrace CLI."""

from __future__ import annotations

import sys


def main() -> None:
    from bugtrace.platform.cli import main as cli_main

    raise SystemExit(cli_main())


if __name__ == "__main__":
    sys.exit(main())
