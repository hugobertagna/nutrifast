"""O'Tacos — o-tacos.com (``otacos.com`` is a parked domain, never use it).

Source (verified 2026-11-30, PLAN.md §3.2): the "Valeurs nutritionnelles" PDF linked from the
menu of ``https://o-tacos.com/fr`` and hosted on Cloudflare R2 (its file name changes with each
version). Values are **per 100 g, per component** (tortillas, meats, sauces, toppings, sides,
desserts, drinks): O'Tacos publishes no finished tacos and no portion weights, so no tacos total
can be computed.

Layout: a table "CATÉGORIE | PRODUIT | Unité | 9 figures". Figures are assigned to columns by x
position, using the unit tokens of the header (``(en KJ)``, ``(en kcal)``, ``(en g)``...). Some
rows are printed one point apart from part of their figures: lines are grouped with a tolerance.
Legal status ``go``: no reproduction clause found in the legal notice.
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
    ProductKind,
    SourceKind,
)
from nutrifast_core.normalize.names import normalize_for_match
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.variants import VariantSplit
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument

HOME_URL = "https://o-tacos.com/fr"
PDF_HOST = "pub-3e289d306c7a4cbe92ad05c129a9823b.r2.dev"
_PDF_LINK = re.compile(r"https://pub-[0-9a-f]+\.r2\.dev/VN_[^\"'\s<>]+?\.pdf", re.I)
_FIELDS = [
    NutritionField.ENERGY_KJ,
    NutritionField.ENERGY_KCAL,
    NutritionField.FAT_G,
    NutritionField.SAT_FAT_G,
    NutritionField.CARBS_G,
    NutritionField.SUGARS_G,
    NutritionField.FIBER_G,
    NutritionField.PROTEIN_G,
    NutritionField.SALT_G,
]
_UNIT_HEADER = re.compile(r"^(KJ\)|kcal\)|g\))$")
_FIGURE = re.compile(r"^<?\d+(?:[.,]\d+)?$")
_UNIT = re.compile(r"^(100\s?g|100\s?ml)$", re.I)
_LINE_TOLERANCE = 2.5
_CATEGORY_MAX_X = 120.0
_SECTIONS: dict[str, tuple[Category, ProductKind]] = {
    "tortilla": (Category.COMPOSANT, ProductKind.COMPONENT),
    "sauce fromagere": (Category.COMPOSANT, ProductKind.COMPONENT),
    "frites": (Category.ACCOMPAGNEMENT, ProductKind.ITEM),
    "salade": (Category.SALADE, ProductKind.ITEM),
    "riz": (Category.ACCOMPAGNEMENT, ProductKind.ITEM),
    "viande": (Category.COMPOSANT, ProductKind.COMPONENT),
    "sauce": (Category.SAUCE, ProductKind.ITEM),
    "supplement": (Category.COMPOSANT, ProductKind.COMPONENT),
    "finger food": (Category.ACCOMPAGNEMENT, ProductKind.ITEM),
    "dessert": (Category.DESSERT, ProductKind.ITEM),
    "boisson": (Category.BOISSON_FROIDE, ProductKind.ITEM),
    "huile": (Category.COMPOSANT, ProductKind.COMPONENT),
}
_SMALL = {"de", "du", "des", "et", "a", "à", "au", "aux", "la", "le", "les", "&"}


class OtWord(TypedDict):
    """A PDF word with its position."""

    text: str
    x0: float
    top: float


def pdf_words(pdf: bytes) -> list[list[OtWord]]:
    """Extract the words of every page."""
    import pdfplumber

    pages: list[list[OtWord]] = []
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        for page in document.pages:
            pages.append(
                [
                    OtWord(text=w["text"], x0=float(w["x0"]), top=float(w["top"]))
                    for w in page.extract_words(x_tolerance=1.5, y_tolerance=2)
                ]
            )
    return pages


def title_case(raw: str) -> str:
    """``SAUCE FROMAGE BLANC & HERBES`` -> ``Sauce fromage blanc & herbes``."""
    words = raw.lower().split()
    out = [w if i and w in _SMALL else (w.capitalize() if i == 0 else w) for i, w in enumerate(words)]
    return " ".join(out).replace(" cm", " cm")


def parse_pages(pages: Sequence[Sequence[OtWord]]) -> list[RawProduct]:
    """Turn positioned words into product records (pure)."""
    records: list[RawProduct] = []
    columns: list[float] = []
    for words in pages:
        headers = sorted((w for w in words if _UNIT_HEADER.match(w["text"])), key=lambda w: w["x0"])
        if len(headers) >= len(_FIELDS):
            columns = [w["x0"] for w in headers[: len(_FIELDS)]]
        if len(columns) != len(_FIELDS):
            raise ParseError("column header not recognised")
        header_bottom = max((w["top"] for w in headers), default=0.0)
        lines: list[list[OtWord]] = []
        for word in sorted(
            (w for w in words if w["top"] > header_bottom + 2), key=lambda w: (w["top"], w["x0"])
        ):
            if lines and word["top"] - lines[-1][0]["top"] <= _LINE_TOLERANCE:
                lines[-1].append(word)
            else:
                lines.append([word])
        for line in lines:
            unit = next((w for w in line if _UNIT.match(w["text"])), None)
            if unit is None:
                continue
            figures = sorted(
                (w for w in line if w["x0"] > unit["x0"] + 20 and _FIGURE.match(w["text"])),
                key=lambda w: w["x0"],
            )
            if len(figures) < 7:
                continue
            values: dict[str, str] = {}
            for figure in figures:
                index = min(range(len(columns)), key=lambda i: abs(columns[i] - figure["x0"]))
                values.setdefault(_FIELDS[index].value, figure["text"])
            texts = sorted((w for w in line if w["x0"] < unit["x0"]), key=lambda w: w["x0"])
            category = " ".join(w["text"] for w in texts if w["x0"] < _CATEGORY_MAX_X)
            name = " ".join(w["text"] for w in texts if w["x0"] >= _CATEGORY_MAX_X)
            if name:
                records.append(
                    {"category": category.replace("*", "").strip(), "name": name, "values": values}
                )
    if not records:
        raise ParseError("no product row found in the PDF")
    return records


def find_pdf_url(home_html: str) -> str:
    """Return the nutrition PDF URL linked from the home page."""
    match = _PDF_LINK.search(home_html)
    if not match:
        raise ParseError("nutrition PDF link not found on the home page")
    return match.group(0)


@register
class OTacosScraper(BaseScraper):
    """O'Tacos nutrition table (components per 100 g)."""

    slug: ClassVar[str] = "otacos"
    display_name: ClassVar[str] = "O'Tacos"
    website: ClassVar[str] = "https://o-tacos.com"
    source_kind: ClassVar[SourceKind] = SourceKind.PDF
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"o-tacos.com", PDF_HOST})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField)
    source_note: ClassVar[str | None] = (
        "Valeurs pour 100 g par ingrédient (tortillas, viandes, sauces...), sans poids de portion."
    )

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the home page, then the PDF it links to."""
        home = self.get(client, HOME_URL)
        return [home, self.get(client, find_pdf_url(home.text))]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Extract every row of the table."""
        pdf = next((d for d in docs if d.content[:5] == b"%PDF-"), None)
        if pdf is None:
            raise ParseError("no PDF among the fetched documents")
        return [dict(r) | {"source_url": pdf.url} for r in parse_pages(pdf_words(pdf.content))]

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """One product per row, values per 100 g."""
        items: list[Item] = []
        for record in raw:
            category, kind = _SECTIONS.get(
                normalize_for_match(record["category"]), (Category.AUTRE, ProductKind.ITEM)
            )
            values = {NutritionField(k): v for k, v in record["values"].items()}
            items.append(
                Item(
                    split=VariantSplit(title_case(record["name"])),
                    nutrition=[build_values(Basis.PER_100G, values)],
                    category=category,
                    kind=kind,
                    source_url=record["source_url"],
                )
            )
        products, _warnings = group_items(items)
        return products
