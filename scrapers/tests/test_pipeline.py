from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar

from nutrifast_core.models import (
    Basis,
    LegalStatus,
    NormalizedProduct,
    NormalizedVariant,
    NutritionField,
    NutritionValues,
    RunStatus,
    SourceKind,
)
from nutrifast_scrapers.archive import load_snapshot, save_snapshot
from nutrifast_scrapers.base import BaseScraper, RawProduct, discover
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument
from nutrifast_scrapers.pipeline import run_scraper, validate

NOW = datetime(2026, 11, 30, tzinfo=UTC)


def values(kcal: float, protein: float, carbs: float, fat: float, sugars: float = 1) -> NutritionValues:
    return NutritionValues(
        basis=Basis.PER_SERVING,
        energy_kcal=kcal,
        protein_g=protein,
        carbs_g=carbs,
        fat_g=fat,
        sugars_g=sugars,
    )


class FakeScraper(BaseScraper):
    slug: ClassVar[str] = "fake"
    display_name: ClassVar[str] = "Fake"
    website: ClassVar[str] = "https://fake.test"
    source_kind: ClassVar[SourceKind] = SourceKind.JSON
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"fake.test"})
    scraper_version: ClassVar[str] = "0.0.1"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(
        {NutritionField.ENERGY_KCAL, NutritionField.PROTEIN_G, NutritionField.CARBS_G, NutritionField.FAT_G}
    )

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        raise AssertionError("fetch must not be called when docs are given")

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        return [{"name": line} for d in docs for line in d.text.splitlines() if line]

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        out = []
        for record in raw:
            name = record["name"]
            nutrition = [values(500, 10, 10, 10, sugars=50)] if name == "bad" else [values(250, 10, 30, 10)]
            out.append(
                NormalizedProduct(
                    name=name,
                    name_normalized=name,
                    slug=name,
                    source_url="https://fake.test",
                    variants=[NormalizedVariant(label="Standard", nutrition=nutrition, is_default=True)],
                )
            )
        return out


def doc(text: str) -> RawDocument:
    return RawDocument("https://fake.test/list.txt", 200, "text/plain", text.encode(), NOW)


def test_validate_drops_rows_with_errors_and_empty_products() -> None:
    scraper = FakeScraper()
    result = validate(scraper.normalize([{"name": "good"}, {"name": "bad"}]), scraper)
    assert [p.slug for p in result.products] == ["good"]
    assert (result.n_rows, result.n_rejected) == (2, 1)
    assert {i.issue.rule for i in result.issues if i.product == "bad"} >= {"sugars_over_carbs"}


def test_dry_run_from_documents(tmp_path: Path) -> None:
    report = run_scraper(FakeScraper(), docs=[doc("a\nb\nbad\n")], snapshot_root=tmp_path)
    assert report.status is RunStatus.PARTIAL  # 1/3 rows rejected > 10 %
    assert (report.n_products, report.n_rows, report.n_rejected) == (2, 3, 1)
    assert report.snapshot is not None and (report.snapshot / "manifest.json").exists()
    assert not report.loaded


def test_snapshot_round_trip(tmp_path: Path) -> None:
    original = [doc("x"), RawDocument("https://a.test/f.pdf", 200, "application/pdf", b"%PDF-1", NOW)]
    directory = save_snapshot(tmp_path, "fake", original)
    restored = load_snapshot(directory)
    assert [(d.url, d.content, d.sha256) for d in restored] == [
        (d.url, d.content, d.sha256) for d in original
    ]
    assert sorted(p.suffix for p in directory.iterdir()) == [".bin", ".json", ".pdf"]


def test_registry_discovers_brand_modules() -> None:
    registry = discover()
    assert {"burger-king", "quick"} <= set(registry)
    for cls in registry.values():
        assert cls.allowed_hosts and cls.scraper_version and cls.legal_status
