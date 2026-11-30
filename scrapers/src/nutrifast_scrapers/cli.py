"""Command line entry point: ``nutri``.

Phase 0 only exposes ``--version``. Scrape, record and reparse commands arrive in phase 1
(PLAN.md §4.3).
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from nutrifast_scrapers import __version__


def build_parser() -> argparse.ArgumentParser:
    """Build the ``nutri`` argument parser."""
    parser = argparse.ArgumentParser(
        prog="nutri",
        description="NutriFast scrapers: collect, normalize and load fast-food nutrition data.",
    )
    parser.add_argument("--version", action="version", version=f"nutri {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    build_parser().parse_args(argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
