"""Command line entry point: ``nutri`` (PLAN.md §4.3).

Examples::

    nutri brands
    nutri scrape burger-king quick          # fetch + load into DATABASE_URL
    nutri scrape --all --dry-run            # fetch + parse, nothing written to the database
    nutri reparse quick snapshots/quick/20261130T101500Z --load
    nutri record quick                      # save raw documents as local test fixtures
    nutri check-legal quick
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from nutrifast_core.models import RunStatus, RunTrigger, Severity
from nutrifast_scrapers import __version__
from nutrifast_scrapers.archive import load_snapshot, save_snapshot
from nutrifast_scrapers.base import discover, get_scraper
from nutrifast_scrapers.http import PoliteHttpClient
from nutrifast_scrapers.loader import Loader
from nutrifast_scrapers.pipeline import RunReport, run_scraper

RECORD_ROOT = Path("scrapers/tests/fixtures")


def build_parser() -> argparse.ArgumentParser:
    """Build the ``nutri`` argument parser."""
    parser = argparse.ArgumentParser(
        prog="nutri",
        description="NutriFast scrapers: collect, normalize and load fast-food nutrition data.",
    )
    parser.add_argument("--version", action="version", version=f"nutri {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("brands", help="list registered scrapers")

    scrape = sub.add_parser("scrape", help="run scrapers")
    scrape.add_argument("slugs", nargs="*", help="brand slugs (see `nutri brands`)")
    scrape.add_argument("--all", action="store_true", help="run every registered scraper")
    scrape.add_argument("--dry-run", action="store_true", help="do not write to the database")
    scrape.add_argument("--db", help="database URL (default: $DATABASE_URL or local Supabase)")
    scrape.add_argument("--trigger", choices=[t.value for t in RunTrigger], default=RunTrigger.MANUAL.value)
    scrape.add_argument("--snapshots", type=Path, default=Path("snapshots"), help="raw snapshot root")
    scrape.add_argument("--issues", action="store_true", help="print every quality issue")

    reparse = sub.add_parser("reparse", help="re-run parse/normalize on an archived snapshot")
    reparse.add_argument("slug")
    reparse.add_argument("snapshot", type=Path)
    reparse.add_argument("--load", action="store_true", help="also load into the database")
    reparse.add_argument("--db")
    reparse.add_argument("--issues", action="store_true")

    record = sub.add_parser("record", help="save current raw documents as local test fixtures")
    record.add_argument("slug")
    record.add_argument("--out", type=Path, default=RECORD_ROOT)

    legal = sub.add_parser("check-legal", help="show legal status and robots.txt verdict")
    legal.add_argument("slug")
    return parser


def _print_report(report: RunReport, *, show_issues: bool) -> None:
    by_severity = Counter(i.issue.severity for i in report.issues)
    rules = Counter((i.issue.severity.value, i.issue.rule) for i in report.issues)
    print(
        f"\n== {report.slug}: {report.status.value.upper()}"
        + (f" ({report.reason})" if report.reason else "")
    )
    print(
        f"   documents={report.n_documents} requests={report.n_requests} products={report.n_products} "
        f"variants={report.n_variants} rows={report.n_rows} rejected={report.n_rejected}"
    )
    if report.loaded:
        c = report.counts
        print(
            f"   loaded: new products={c.n_new_products} new rows={c.n_new_rows} "
            f"changed rows={c.n_changed} disappeared products={c.n_disappeared}"
        )
    print(
        f"   issues: error={by_severity[Severity.ERROR]} warn={by_severity[Severity.WARN]} "
        f"info={by_severity[Severity.INFO]}  "
        + ", ".join(f"{s}:{r}={n}" for (s, r), n in sorted(rules.items()))
    )
    if report.snapshot:
        print(f"   snapshot: {report.snapshot}")
    if show_issues:
        for located in report.issues:
            if located.issue.severity is Severity.INFO:
                continue
            print(
                f"   - [{located.issue.severity.value}] {located.issue.rule}: {located.product} / "
                f"{located.variant} / {located.basis} {located.issue.details}"
            )


def _cmd_brands() -> int:
    for slug, cls in discover().items():
        source, legal = cls.source_kind.value, cls.legal_status.value
        print(f"{slug:14} {cls.display_name:16} {source:6} {legal:12} v{cls.scraper_version}")
    return 0


def _cmd_scrape(args: argparse.Namespace) -> int:
    slugs = list(discover()) if args.all else args.slugs
    if not slugs:
        print("nothing to scrape: give brand slugs or --all", file=sys.stderr)
        return 2
    loader = None if args.dry_run else Loader.connect(args.db)
    exit_code = 0
    try:
        with PoliteHttpClient() as client:
            for slug in slugs:
                scraper = get_scraper(slug)
                client.min_delay_s = scraper.min_delay_s
                report = run_scraper(
                    scraper,
                    client=client,
                    loader=loader,
                    snapshot_root=args.snapshots,
                    trigger=RunTrigger(args.trigger),
                )
                _print_report(report, show_issues=args.issues)
                if report.status not in (RunStatus.SUCCESS, RunStatus.PARTIAL):
                    exit_code = 1
    finally:
        if loader is not None:
            loader.close()
    return exit_code


def _cmd_reparse(args: argparse.Namespace) -> int:
    scraper = get_scraper(args.slug)
    loader = Loader.connect(args.db) if args.load else None
    try:
        report = run_scraper(scraper, docs=load_snapshot(args.snapshot), loader=loader, snapshot_root=None)
    finally:
        if loader is not None:
            loader.close()
    _print_report(report, show_issues=args.issues)
    return 0 if report.status in (RunStatus.SUCCESS, RunStatus.PARTIAL) else 1


def _cmd_record(args: argparse.Namespace) -> int:
    scraper = get_scraper(args.slug)
    with PoliteHttpClient(min_delay_s=scraper.min_delay_s) as client:
        docs = scraper.fetch(client)
    directory = save_snapshot(args.out / scraper.slug / "recorded", "", docs)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    print(f"recorded {len(docs)} documents for {scraper.slug} ({stamp}) in {directory}")
    print(
        "raw brand documents are not committed (public repo): keep them local or in the private fixtures repo"
    )
    return 0


def _cmd_check_legal(args: argparse.Namespace) -> int:
    scraper = get_scraper(args.slug)
    print(f"{scraper.display_name}: legal_status={scraper.legal_status.value} (see docs/legal-matrix.md)")
    with PoliteHttpClient(min_delay_s=scraper.min_delay_s) as client:
        for host in sorted(scraper.allowed_hosts):
            url = f"https://{host}/"
            print(
                f"  {url}: robots.txt allows={client.is_allowed(url)} crawl_delay={client.crawl_delay(url)}s"
            )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    match args.command:
        case "brands":
            return _cmd_brands()
        case "scrape":
            return _cmd_scrape(args)
        case "reparse":
            return _cmd_reparse(args)
        case "record":
            return _cmd_record(args)
        case "check-legal":
            return _cmd_check_legal(args)
        case _:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
