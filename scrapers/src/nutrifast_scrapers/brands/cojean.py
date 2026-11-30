"""Cojean — cojean.fr.

Source (verified 2026-11-30): the "Allergènes & valeurs nutritionnelles" PDFs linked from the site
footer, hosted on ``minio.cojean.fr`` (an S3 bucket without robots.txt: no rule applies).

Layout: one row per product with the name in the "APPELLATION" column, allergens, diet, the
long ingredient list, then 10 figures: kJ, kcal, protein, carbohydrates, sugars, fat, saturates,
salt, fibre (all **per 100 g**) and the portion weight in grams. Names are matched to the
nearest row of figures (names may wrap on two lines). Per-portion values are derived from the
published weight.
Legal status ``go_reserve``: the CGV forbid reproducing the site's content.
"""

from __future__ import annotations

import io
import re
from collections.abc import Sequence
from typing import ClassVar, TypedDict

from nutrifast_core.models import (
    Basis,
    Category,
    LegalStatus,
    NormalizedProduct,
    NutritionField,
    NutritionValues,
    SourceKind,
)
from nutrifast_core.normalize.names import normalize_for_match
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.variants import VariantSplit
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument

PDF_URLS = (
    "https://minio.cojean.fr/www/INFOS_NUTRITIONNELLES_ALLERGENES_PRODUITS.pdf",
    "https://minio.cojean.fr/www/INFOS_NUTRITIONNELLES_ALLERGENES_BOISSONS.pdf",
)
_FIELDS = [
    NutritionField.ENERGY_KJ,
    NutritionField.ENERGY_KCAL,
    NutritionField.PROTEIN_G,
    NutritionField.CARBS_G,
    NutritionField.SUGARS_G,
    NutritionField.FAT_G,
    NutritionField.SAT_FAT_G,
    NutritionField.SALT_G,
    NutritionField.FIBER_G,
]
_FIGURE = re.compile(r"^<?\d+(?:[.,]\d+)?$")
_NAME_X = (80.0, 150.0)
_FIGURES_MIN_X = 572.0  # kJ column starts at ~581; ingredient text ends before ~565
_NAME_DISTANCE = 14.0
# Checked in order; products matching nothing are hot dishes and soups (category "autre").
_CATEGORIES: list[tuple[str, Category]] = [
    (
        r"\bjus\b|\bsmoothie\b|\beau de coco\b|\b10 ?h|\b10 heures\b|\bjardin devaste\b|\bred vival\b"
        r"|\bberry boost\b|\bgreen power\b|\bgreen mango\b|\bthe\b|\binfusion\b|\blimonade\b|\bkombucha\b",
        Category.BOISSON_FROIDE,
    ),
    (r"\bcafe\b|\blatte\b|\bcappuccino\b|\bchocolat chaud\b|\bespresso\b", Category.BOISSON_CHAUDE),
    (
        r"\bmini\b|\bbaguette\b|\bwrap\b|\btoaste\b|\begg bun\b|\bavocado toast\b|\bcroque\b|\btartine\b"
        r"|\bsandwich\b|\bpan bagnat\b",
        Category.SANDWICH_WRAP,
    ),
    (
        r"\bcroissant\b|\bpain au chocolat\b|\bbrioche\b|\bscone\b|\bcanele\b|\bpastel\b"
        r"|\bpetit pain\b|\bflute\b",
        Category.PETIT_DEJEUNER,
    ),
    (
        r"\bcookie\b|\bbrownie\b|\bcake\b|\bsable\b|\bbanana bread\b|\benergy ball\b|\bdelice\b|\bcrumble\b"
        r"|\bmuesli\b|\bacai\b|\bgranola\b|\bchia\b|\bskyr\b|\bfromage blanc\b|\bmousse\b|\btarte\b"
        r"|\bfruits?\b|\bmangue\b|\bananas\b|\bcompote\b|\byaourt\b|\bmuffin\b",
        Category.DESSERT,
    ),
    (
        r"\bsalade\b|\bcaesar\b|\bbowl\b|\btaboul|\bsuperfood\b|\bpasta salad\b|\bon the side\b|\bbeluga\b",
        Category.SALADE,
    ),
]


class CjWord(TypedDict):
    """A PDF word with its position."""

    text: str
    x0: float
    top: float


def pdf_words(pdf: bytes) -> list[list[CjWord]]:
    """Extract the words of every page."""
    import pdfplumber

    pages: list[list[CjWord]] = []
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        for page in document.pages:
            pages.append(
                [
                    CjWord(text=w["text"], x0=float(w["x0"]), top=float(w["top"]))
                    for w in page.extract_words(x_tolerance=1.5, y_tolerance=2)
                ]
            )
    return pages


def parse_pages(pages: Sequence[Sequence[CjWord]]) -> list[RawProduct]:
    """Turn positioned words into product records (pure)."""
    records: list[RawProduct] = []
    for words in pages:
        groups: list[list[CjWord]] = []
        figures_words = sorted(
            (w for w in words if w["x0"] >= _FIGURES_MIN_X and _FIGURE.match(w["text"])),
            key=lambda w: w["top"],
        )
        for w in figures_words:
            if groups and w["top"] - groups[-1][0]["top"] <= 2.5:
                groups[-1].append(w)
            else:
                groups.append([w])
        figure_rows = [
            (ws[0]["top"], [w["text"] for w in sorted(ws, key=lambda w: w["x0"])])
            for ws in groups
            if len(ws) == len(_FIELDS) + 1
        ]
        if not figure_rows:
            continue
        name_lines: dict[int, list[CjWord]] = {}
        for w in words:
            if _NAME_X[0] <= w["x0"] < _NAME_X[1] and w["top"] > 100:
                name_lines.setdefault(round(w["top"]), []).append(w)
        names: dict[int, list[tuple[float, str]]] = {}
        for top, ws in name_lines.items():
            text = " ".join(w["text"] for w in sorted(ws, key=lambda w: w["x0"]))
            index = min(range(len(figure_rows)), key=lambda i: abs(figure_rows[i][0] - top))
            if abs(figure_rows[index][0] - top) <= _NAME_DISTANCE:
                names.setdefault(index, []).append((top, text))
        for index, (_top, figures) in enumerate(figure_rows):
            parts = [text for _, text in sorted(names.get(index, []))]
            name = " ".join(parts).strip()
            if name:
                records.append({"name": name, "values": figures[: len(_FIELDS)], "weight": figures[-1]})
    if not records:
        raise ParseError("no product row found in the PDF")
    return records


def _category(name: str) -> Category:
    key = normalize_for_match(name)
    for pattern, category in _CATEGORIES:
        if re.search(pattern, key):
            return category
    return Category.AUTRE  # hot dishes and soups


def _per_serving(per100: NutritionValues, weight: float) -> NutritionValues:
    factor = weight / 100
    scaled = {
        f.value: round(v * factor, 2) if (v := per100.get(f)) is not None else None for f in NutritionField
    }
    flags = {"derived": [f.value for f in NutritionField if scaled[f.value] is not None]}
    return NutritionValues(basis=Basis.PER_SERVING, flags=flags, **scaled)


@register
class CojeanScraper(BaseScraper):
    """Cojean nutrition and allergen PDFs."""

    slug: ClassVar[str] = "cojean"
    display_name: ClassVar[str] = "Cojean"
    website: ClassVar[str] = "https://www.cojean.fr"
    source_kind: ClassVar[SourceKind] = SourceKind.PDF
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO_RESERVE
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"minio.cojean.fr"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField)
    source_note: ClassVar[str | None] = (
        "Tableau officiel des valeurs nutritionnelles (PDF), pour 100 g avec le poids des portions."
    )

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the product and drink PDFs."""
        return [self.get(client, url) for url in PDF_URLS]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Extract every product row of every PDF."""
        records: list[RawProduct] = []
        for doc in docs:
            if doc.content[:5] == b"%PDF-":
                records.extend(dict(r) | {"source_url": doc.url} for r in parse_pages(pdf_words(doc.content)))
        if not records:
            raise ParseError("no PDF among the fetched documents")
        return records

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Values per 100 g, plus per portion derived from the published weight."""
        items: list[Item] = []
        for record in raw:
            per100 = build_values(Basis.PER_100G, dict(zip(_FIELDS, record["values"], strict=True)))
            weight = float(str(record["weight"]).replace(",", "."))
            nutrition = [_per_serving(per100, weight), per100] if weight > 0 else [per100]
            name = record["name"][:1].upper() + record["name"][1:]
            items.append(
                Item(
                    split=VariantSplit(name),
                    nutrition=nutrition,
                    category=_category(name),
                    source_url=record["source_url"],
                    serving_g=weight if weight > 0 else None,
                )
            )
        products, _warnings = group_items(items)
        return products
