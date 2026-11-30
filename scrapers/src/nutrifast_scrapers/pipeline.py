"""Run orchestration: fetch → archive → parse → normalize → quality → load (PLAN.md §1)."""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nutrifast_core.models import NormalizedProduct, RunStatus, RunTrigger, Severity
from nutrifast_core.quality.product_rules import QualityIssue, check_nutrition, has_error
from nutrifast_core.quality.run_rules import RunStats, decide_run_status
from nutrifast_scrapers.archive import save_snapshot
from nutrifast_scrapers.base import BaseScraper, ParseError
from nutrifast_scrapers.http import (
    BlockedError,
    DisallowedError,
    FetchError,
    PoliteHttpClient,
    RawDocument,
)
from nutrifast_scrapers.loader import LoadCounts, Loader

log = logging.getLogger(__name__)

DEFAULT_SNAPSHOT_ROOT = Path("snapshots")


@dataclass(frozen=True, slots=True)
class LocatedIssue:
    """A quality issue with the product it was found on."""

    product: str
    variant: str
    basis: str
    issue: QualityIssue

    def as_record(self) -> dict[str, Any]:
        """Row for ``quality_issues``."""
        return {
            "rule": self.issue.rule,
            "severity": self.issue.severity.value,
            "details": {
                "product": self.product,
                "variant": self.variant,
                "basis": self.basis,
                **{
                    k: v if isinstance(v, int | float | str) else str(v)
                    for k, v in self.issue.details.items()
                },
            },
        }


@dataclass(slots=True)
class Validated:
    """Products cleaned of rows that failed a blocking quality rule."""

    products: list[NormalizedProduct]
    issues: list[LocatedIssue]
    n_rows: int
    n_rejected: int


@dataclass(slots=True)
class RunReport:
    """Summary of one run, printed by the CLI."""

    slug: str
    status: RunStatus
    reason: str | None = None
    n_documents: int = 0
    n_requests: int = 0
    n_products: int = 0
    n_variants: int = 0
    n_rows: int = 0
    n_rejected: int = 0
    counts: LoadCounts = field(default_factory=LoadCounts)
    issues: list[LocatedIssue] = field(default_factory=list)
    snapshot: Path | None = None
    loaded: bool = False


def validate(products: Sequence[NormalizedProduct], scraper: BaseScraper) -> Validated:
    """Apply product-level rules; drop rows with an error, then empty variants and products."""
    kept: list[NormalizedProduct] = []
    issues: list[LocatedIssue] = []
    n_rows = n_rejected = 0
    for product in products:
        variants = []
        for variant in product.variants:
            rows = []
            for values in variant.nutrition:
                n_rows += 1
                found = check_nutrition(values, scraper.published_fields)
                issues.extend(LocatedIssue(product.name, variant.label, values.basis.value, i) for i in found)
                if has_error(found):
                    n_rejected += 1
                else:
                    rows.append(values)
            if rows:
                variants.append(variant.model_copy(update={"nutrition": rows}))
        if variants:
            if not any(v.is_default for v in variants):
                variants[0] = variants[0].model_copy(update={"is_default": True})
            kept.append(product.model_copy(update={"variants": variants}))
    return Validated(kept, issues, n_rows, n_rejected)


def process(scraper: BaseScraper, docs: Sequence[RawDocument]) -> Validated:
    """Parse, normalize and validate already-fetched documents (no network)."""
    return validate(scraper.normalize(scraper.parse(docs)), scraper)


def run_scraper(
    scraper: BaseScraper,
    *,
    client: PoliteHttpClient | None = None,
    docs: Sequence[RawDocument] | None = None,
    loader: Loader | None = None,
    snapshot_root: Path | None = DEFAULT_SNAPSHOT_ROOT,
    trigger: RunTrigger = RunTrigger.MANUAL,
) -> RunReport:
    """Run one scraper end to end.

    Pass ``docs`` to skip fetching (reparse of a snapshot). Without ``loader`` nothing is written
    to the database (dry run) and the run status is computed without history.
    """
    report = RunReport(scraper.slug, RunStatus.RUNNING)
    brand_id = run_id = None
    previous = None
    if loader is not None:
        brand_id = loader.upsert_brand(scraper)
        run_id = loader.start_run(brand_id, trigger, scraper.scraper_version, os.environ.get("GITHUB_SHA"))
        previous = loader.previous_success_parsed(brand_id)

    validated: Validated | None = None
    try:
        if docs is None:
            own_client = client is None
            http = client or PoliteHttpClient(min_delay_s=scraper.min_delay_s)
            requests_before = http.request_count
            try:
                docs = scraper.fetch(http)
            finally:
                report.n_requests = http.request_count - requests_before
                if own_client:
                    http.close()
        report.n_documents = len(docs)
        if snapshot_root is not None:
            report.snapshot = save_snapshot(snapshot_root, scraper.slug, docs)
        validated = process(scraper, docs)
    except BlockedError as exc:
        report.status, report.reason = RunStatus.BLOCKED, str(exc)
    except (DisallowedError, FetchError, ParseError) as exc:
        report.status, report.reason = RunStatus.FAILED, f"{type(exc).__name__}: {exc}"
    except Exception as exc:  # a parser bug must still close the run, not leave it "running"
        log.exception("%s: unexpected error", scraper.slug)
        report.status, report.reason = RunStatus.FAILED, f"{type(exc).__name__}: {exc}"

    if validated is not None:
        report.issues = validated.issues
        report.n_rows, report.n_rejected = validated.n_rows, validated.n_rejected
        report.n_products = len(validated.products)
        report.n_variants = sum(len(p.variants) for p in validated.products)
        if loader is not None and brand_id is not None and run_id is not None:
            outcome = loader.apply(
                brand_id,
                run_id,
                validated.products,
                n_parsed=validated.n_rows,
                n_rejected=validated.n_rejected,
                previous_success_parsed=previous,
            )
            report.status, report.reason, report.counts = (
                outcome.status,
                outcome.reason,
                outcome.counts,
            )
            report.loaded = outcome.status in (RunStatus.SUCCESS, RunStatus.PARTIAL)
        else:
            report.status, report.reason = decide_run_status(
                RunStats(validated.n_rows, validated.n_rejected, 0, 0, None)
            )

    if loader is not None and run_id is not None:
        loader.finish_run(
            run_id,
            status=report.status,
            error=report.reason,
            n_documents=report.n_documents,
            n_parsed=report.n_rows,
            counts=report.counts,
            snapshot_path=str(report.snapshot) if report.snapshot else None,
            issues=[i.as_record() for i in report.issues if i.issue.severity is not Severity.INFO],
        )
    log.info("%s: %s %s", scraper.slug, report.status.value, report.reason or "")
    return report
