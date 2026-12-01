"""Loader against a real PostgreSQL (``pytest -m db``; needs the migrated schema at DATABASE_URL)."""

from collections.abc import Iterator
from typing import Any, ClassVar
from uuid import uuid4

import pytest

from nutrifast_core.models import (
    Basis,
    LegalStatus,
    NormalizedProduct,
    NormalizedVariant,
    NutritionValues,
    RunStatus,
    RunTrigger,
    SourceKind,
)
from nutrifast_scrapers.base import BaseScraper
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument
from nutrifast_scrapers.loader import Loader
from nutrifast_scrapers.pipeline import run_scraper

pytestmark = pytest.mark.db


def product(slug: str, kcal: float = 250) -> NormalizedProduct:
    nutrition = NutritionValues(basis=Basis.PER_SERVING, energy_kcal=kcal, protein_g=10, carbs_g=30, fat_g=10)
    return NormalizedProduct(
        name=slug.title(),
        name_normalized=slug,
        slug=slug,
        source_url=f"https://fake.test/{slug}",
        variants=[NormalizedVariant(label="Standard", nutrition=[nutrition], is_default=True)],
    )


class DbScraper(BaseScraper):
    slug: ClassVar[str] = f"test-{uuid4().hex[:8]}"
    display_name: ClassVar[str] = "Test brand"
    website: ClassVar[str] = "https://fake.test"
    source_kind: ClassVar[SourceKind] = SourceKind.JSON
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"fake.test"})
    scraper_version: ClassVar[str] = "0.0.1"
    catalog: ClassVar[list[NormalizedProduct]] = []

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        raise AssertionError("no network in tests")

    def parse(self, docs: Any) -> list[dict[str, Any]]:
        return [{}]

    def normalize(self, raw: Any) -> list[NormalizedProduct]:
        return list(self.catalog)


@pytest.fixture
def loader() -> Iterator[Loader]:
    try:
        loader = Loader.connect()
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"database unavailable: {exc}")
    yield loader
    with loader.conn.transaction():
        loader.conn.execute("delete from public.brands where slug = %s", (DbScraper.slug,))
    loader.close()


def run(loader: Loader, catalog: list[NormalizedProduct]) -> Any:
    DbScraper.catalog = catalog
    return run_scraper(DbScraper(), docs=[], loader=loader, snapshot_root=None, trigger=RunTrigger.CI)


def facts(loader: Loader, slug: str) -> list[dict[str, Any]]:
    with loader.conn.transaction():
        return loader.conn.execute(
            """
            select n.energy_kcal, n.valid_to from public.nutrition_facts n
            join public.product_variants v on v.id = n.variant_id
            join public.products p on p.id = v.product_id
            join public.brands b on b.id = p.brand_id
            where b.slug = %s and p.slug = %s order by n.valid_from
            """,
            (DbScraper.slug, slug),
        ).fetchall()


def test_history_and_idempotence(loader: Loader) -> None:
    catalog = [product(f"p{i}") for i in range(10)]
    first = run(loader, catalog)
    assert first.status is RunStatus.SUCCESS
    assert (first.counts.n_new_products, first.counts.n_new_rows) == (10, 10)

    second = run(loader, catalog)
    assert second.status is RunStatus.SUCCESS
    assert (second.counts.n_new_products, second.counts.n_new_rows, second.counts.n_changed) == (0, 0, 0)

    changed = [product("p0", kcal=260), *catalog[1:]]
    third = run(loader, changed)
    assert third.counts.n_changed == 1
    rows = facts(loader, "p0")
    assert [float(r["energy_kcal"]) for r in rows] == [250.0, 260.0]
    assert rows[0]["valid_to"] is not None and rows[1]["valid_to"] is None


def test_suspect_run_is_rolled_back(loader: Loader) -> None:
    run(loader, [product(f"p{i}") for i in range(10)])
    # 3 rows instead of 10 (< 70 %) with a changed value: suspect, nothing written.
    report = run(loader, [product("p0", kcal=999), product("p1"), product("p2")])
    assert report.status is RunStatus.SUSPECT
    assert [float(r["energy_kcal"]) for r in facts(loader, "p0")] == [250.0]
    with loader.conn.transaction():
        status = loader.conn.execute(
            "select r.status from public.scrape_runs r join public.brands b on b.id = r.brand_id "
            "where b.slug = %s order by r.started_at desc limit 1",
            (DbScraper.slug,),
        ).fetchone()
    assert status is not None and status["status"] == "suspect"


def test_product_unavailable_after_two_missed_runs(loader: Loader) -> None:
    base = [product(f"p{i}") for i in range(10)]
    run(loader, base)
    shorter = base[:9]  # p9 disappears (10 % fewer rows: still publishable)
    run(loader, shorter)
    run(loader, shorter)
    with loader.conn.transaction():
        row = loader.conn.execute(
            "select p.is_available, p.missed_runs from public.products p "
            "join public.brands b on b.id = p.brand_id where b.slug = %s and p.slug = 'p9'",
            (DbScraper.slug,),
        ).fetchone()
    assert row is not None and (row["is_available"], row["missed_runs"]) == (False, 2)


def test_basis_no_longer_published_is_closed(loader: Loader) -> None:
    def with_bases(bases: list[Basis]) -> NormalizedProduct:
        base = product("both")
        nutrition = [
            NutritionValues(basis=b, energy_kcal=250, protein_g=10, carbs_g=30, fat_g=10) for b in bases
        ]
        variant = base.variants[0].model_copy(update={"nutrition": nutrition})
        return base.model_copy(update={"variants": [variant]})

    catalog = [product(f"p{i}") for i in range(9)]
    run(loader, [with_bases([Basis.PER_SERVING, Basis.PER_100G]), *catalog])
    second = run(loader, [with_bases([Basis.PER_100G]), *catalog])
    assert second.status is RunStatus.SUCCESS
    assert second.counts.n_changed == 1
    rows = facts(loader, "both")
    assert len(rows) == 2 and sum(r["valid_to"] is None for r in rows) == 1
