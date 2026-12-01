"""Load normalized products into PostgreSQL, keeping value history (SCD type 2, PLAN.md §5).

A run is applied inside one transaction. The run-level circuit breaker (PLAN.md §8.2) is evaluated
on the counters of that transaction; when the run is not publishable the transaction is rolled
back, so nothing it changed is visible.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from nutrifast_core.models import (
    NormalizedProduct,
    NutritionField,
    NutritionValues,
    RunStatus,
    RunTrigger,
)
from nutrifast_core.quality.run_rules import PUBLISHABLE, RunStats, decide_run_status
from nutrifast_scrapers.base import BaseScraper

DEFAULT_DATABASE_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
"""Local Supabase database (``supabase start``). Override with ``DATABASE_URL``."""

_VALUE_COLUMNS = [f.value for f in NutritionField]


def database_url() -> str:
    """Return the connection string from ``DATABASE_URL`` or the local Supabase default."""
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


@dataclass(slots=True)
class LoadCounts:
    """What a run changed (or would have changed, when rolled back)."""

    n_new_products: int = 0
    n_new_rows: int = 0
    n_changed: int = 0
    n_existing: int = 0
    n_disappeared: int = 0
    n_loaded_rows: int = 0


@dataclass(frozen=True, slots=True)
class LoadOutcome:
    """Result of :meth:`Loader.apply`."""

    status: RunStatus
    reason: str | None
    counts: LoadCounts


class _Rollback(Exception):  # noqa: N818 - control flow, not an error
    def __init__(self, outcome: LoadOutcome) -> None:
        super().__init__(outcome.reason)
        self.outcome = outcome


_ENERGY_COLUMNS = {NutritionField.ENERGY_KCAL.value, NutritionField.ENERGY_KJ.value}


def _as_stored(column: str, value: Any) -> Decimal | None:
    """Round like PostgreSQL does when storing into the column (numeric(7,1) or numeric(6,2)).

    Sources may publish more decimals than stored (``419.45`` kcal); comparing at the stored
    precision avoids a spurious "changed" row on every run.
    """
    if value is None:
        return None
    scale = Decimal("0.1") if column in _ENERGY_COLUMNS else Decimal("0.01")
    return Decimal(str(value)).quantize(scale, rounding=ROUND_HALF_UP)


def _same_values(current: dict[str, Any], values: NutritionValues) -> bool:
    return (
        all(_as_stored(c, current[c]) == _as_stored(c, getattr(values, c)) for c in _VALUE_COLUMNS)
        and (current["flags"] or {}) == values.flags
    )


class Loader:
    """Writes brands, runs, products, variants, nutrition facts and quality issues."""

    def __init__(self, conn: psycopg.Connection[Any]) -> None:
        """Wrap an open connection (autocommit off)."""
        self.conn = conn

    @classmethod
    def connect(cls, dsn: str | None = None) -> Loader:
        """Open a connection to ``dsn`` (default: :func:`database_url`)."""
        return cls(psycopg.connect(dsn or database_url(), row_factory=dict_row))

    def close(self) -> None:
        """Close the connection."""
        self.conn.close()

    # -- brand and run bookkeeping ------------------------------------------------------------

    def upsert_brand(self, scraper: BaseScraper) -> UUID:
        """Create or update the brand row from the scraper's class attributes."""
        with self.conn.transaction():
            row = self.conn.execute(
                """
                insert into public.brands
                  (slug, name, website, source_kind, legal_status, published_fields, source_note)
                values (%s, %s, %s, %s, %s, %s, %s)
                on conflict (slug) do update set
                  name = excluded.name, website = excluded.website,
                  source_kind = excluded.source_kind, legal_status = excluded.legal_status,
                  published_fields = excluded.published_fields, source_note = excluded.source_note
                returning id
                """,
                (
                    scraper.slug,
                    scraper.display_name,
                    scraper.website,
                    scraper.source_kind.value,
                    scraper.legal_status.value,
                    sorted(f.value for f in scraper.published_fields),
                    scraper.source_note,
                ),
            ).fetchone()
        assert row is not None
        return UUID(str(row["id"]))

    def start_run(self, brand_id: UUID, trigger: RunTrigger, version: str, git_sha: str | None) -> UUID:
        """Insert a ``running`` scrape run and commit it immediately."""
        with self.conn.transaction():
            row = self.conn.execute(
                """
                insert into public.scrape_runs (brand_id, trigger, scraper_version, git_sha)
                values (%s, %s, %s, %s) returning id
                """,
                (brand_id, trigger.value, version, git_sha),
            ).fetchone()
        assert row is not None
        return UUID(str(row["id"]))

    def previous_success_parsed(self, brand_id: UUID) -> int | None:
        """``n_parsed`` of the last published run of the brand, if any."""
        with self.conn.transaction():
            row = self.conn.execute(
                """
                select n_parsed from public.scrape_runs
                where brand_id = %s and status in ('success', 'partial')
                order by started_at desc limit 1
                """,
                (brand_id,),
            ).fetchone()
        return int(row["n_parsed"]) if row else None

    def finish_run(
        self,
        run_id: UUID,
        *,
        status: RunStatus,
        error: str | None,
        n_documents: int,
        n_parsed: int,
        counts: LoadCounts,
        snapshot_path: str | None,
        issues: Sequence[dict[str, Any]] = (),
    ) -> None:
        """Record the outcome of a run and its quality issues."""
        with self.conn.transaction():
            self.conn.execute(
                """
                update public.scrape_runs set
                  status = %s, error = %s, finished_at = now(), n_documents = %s, n_parsed = %s,
                  n_valid = %s, n_new = %s, n_changed = %s, n_disappeared = %s,
                  raw_snapshot_path = %s
                where id = %s
                """,
                (
                    status.value,
                    error,
                    n_documents,
                    n_parsed,
                    counts.n_loaded_rows,
                    counts.n_new_products,
                    counts.n_changed,
                    counts.n_disappeared,
                    snapshot_path,
                    run_id,
                ),
            )
            with self.conn.cursor() as cur:
                cur.executemany(
                    """
                    insert into public.quality_issues (scrape_run_id, rule, severity, details)
                    values (%s, %s, %s, %s)
                    """,
                    [(run_id, i["rule"], i["severity"], Jsonb(i["details"])) for i in issues],
                )

    # -- data -----------------------------------------------------------------------------------

    def apply(
        self,
        brand_id: UUID,
        run_id: UUID,
        products: Sequence[NormalizedProduct],
        *,
        n_parsed: int,
        n_rejected: int,
        previous_success_parsed: int | None,
    ) -> LoadOutcome:
        """Write ``products`` in one transaction; roll it back if the run is not publishable."""
        try:
            with self.conn.transaction():
                counts = self._write(brand_id, run_id, products)
                status, reason = decide_run_status(
                    RunStats(
                        n_parsed=n_parsed,
                        n_rejected=n_rejected,
                        n_changed=counts.n_changed,
                        n_existing=counts.n_existing,
                        previous_success_parsed=previous_success_parsed,
                    )
                )
                outcome = LoadOutcome(status, reason, counts)
                if status not in PUBLISHABLE:
                    raise _Rollback(outcome)
        except _Rollback as rollback:
            return rollback.outcome
        return outcome

    def _write(self, brand_id: UUID, run_id: UUID, products: Sequence[NormalizedProduct]) -> LoadCounts:
        counts = LoadCounts()
        conn = self.conn
        for product in products:
            product_id, inserted = self._upsert_product(brand_id, product)
            counts.n_new_products += int(inserted)
            conn.execute(
                "update public.product_variants set is_default = false where product_id = %s and is_default",
                (product_id,),
            )
            for variant in product.variants:
                row = conn.execute(
                    """
                    insert into public.product_variants
                      (product_id, label, size_code, attributes, serving_g, is_default)
                    values (%s, %s, %s, %s, %s, %s)
                    on conflict (product_id, label) do update set
                      size_code = excluded.size_code, attributes = excluded.attributes,
                      serving_g = excluded.serving_g, is_default = excluded.is_default
                    returning id
                    """,
                    (
                        product_id,
                        variant.label,
                        variant.size_code.value,
                        Jsonb(variant.attributes),
                        variant.serving_g,
                        variant.is_default,
                    ),
                ).fetchone()
                assert row is not None
                variant_id = row["id"]
                for values in variant.nutrition:
                    self._write_values(variant_id, run_id, product.source_url, values, counts)
                # A basis the source no longer publishes (or that is now rejected) must not stay
                # current: close it, keeping it in the history.
                closed = conn.execute(
                    """
                    update public.nutrition_facts set valid_to = now()
                    where variant_id = %s and valid_to is null and basis <> all(%s)
                    returning id
                    """,
                    (variant_id, [v.basis.value for v in variant.nutrition]),
                ).fetchall()
                counts.n_changed += len(closed)

        disappeared = conn.execute(
            """
            update public.products
            set missed_runs = missed_runs + 1, is_available = missed_runs + 1 < 2
            where brand_id = %s and last_seen_at < now()
            returning id
            """,
            (brand_id,),
        ).fetchall()
        counts.n_disappeared = len(disappeared)
        return counts

    def _upsert_product(self, brand_id: UUID, product: NormalizedProduct) -> tuple[Any, bool]:
        conn = self.conn
        params = {
            "brand_id": brand_id,
            "external_id": product.external_id,
            "slug": product.slug,
            "name": product.name,
            "name_normalized": product.name_normalized,
            "category": product.category.value,
            "kind": product.kind.value,
            "source_url": product.source_url,
            "image_url": product.image_url,
        }
        if product.external_id:
            # Renamed product: same brand id, new name/slug -> keep the same row.
            row = conn.execute(
                """
                update public.products set
                  slug = %(slug)s, name = %(name)s, name_normalized = %(name_normalized)s,
                  category = %(category)s, kind = %(kind)s, source_url = %(source_url)s,
                  image_url = %(image_url)s,
                  last_seen_at = now(), missed_runs = 0, is_available = true
                where brand_id = %(brand_id)s and external_id = %(external_id)s
                returning id
                """,
                params,
            ).fetchone()
            if row is not None:
                return row["id"], False
        row = conn.execute(
            """
            insert into public.products
              (brand_id, external_id, slug, name, name_normalized, category, kind, source_url, image_url)
            values (%(brand_id)s, %(external_id)s, %(slug)s, %(name)s, %(name_normalized)s,
                    %(category)s, %(kind)s, %(source_url)s, %(image_url)s)
            on conflict (brand_id, slug) do update set
              external_id = coalesce(excluded.external_id, products.external_id),
              name = excluded.name, name_normalized = excluded.name_normalized,
              category = excluded.category, kind = excluded.kind, source_url = excluded.source_url,
              image_url = excluded.image_url,
              last_seen_at = now(), missed_runs = 0, is_available = true
            returning id, (xmax = 0) as inserted
            """,
            params,
        ).fetchone()
        assert row is not None
        return row["id"], bool(row["inserted"])

    def _write_values(
        self,
        variant_id: Any,
        run_id: UUID,
        source_url: str,
        values: NutritionValues,
        counts: LoadCounts,
    ) -> None:
        conn = self.conn
        current = conn.execute(
            f"""
            select id, flags, {", ".join(_VALUE_COLUMNS)} from public.nutrition_facts
            where variant_id = %s and basis = %s and valid_to is null
            """,
            (variant_id, values.basis.value),
        ).fetchone()
        counts.n_loaded_rows += 1
        if current is not None:
            counts.n_existing += 1
            if _same_values(current, values):
                return
            conn.execute("update public.nutrition_facts set valid_to = now() where id = %s", (current["id"],))
            counts.n_changed += 1
        else:
            counts.n_new_rows += 1
        conn.execute(
            f"""
            insert into public.nutrition_facts
              (variant_id, basis, {", ".join(_VALUE_COLUMNS)}, flags, source_url, scrape_run_id)
            values (%s, %s, {", ".join(["%s"] * len(_VALUE_COLUMNS))}, %s, %s, %s)
            """,
            (
                variant_id,
                values.basis.value,
                *[getattr(values, c) for c in _VALUE_COLUMNS],
                Jsonb(values.flags),
                source_url,
                run_id,
            ),
        )
