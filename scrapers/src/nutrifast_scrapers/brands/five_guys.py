"""Five Guys France — fiveguys.fr.

Source (verified 2026-11-30, PLAN.md §3.2): the "Guide nutritionnel — France métropolitaine" PDF
linked from ``/informations-nutritionnelles-et-allergies/`` (its URL is dated and changes with
each edition). robots.txt allows everything with ``Crawl-delay: 10``.

Each product is one text line: the name followed by 18 figures — kJ, kcal, fat, saturates,
carbohydrates, sugars, fibre, protein, salt per average portion, then the same per 100 g.
Components (buns, patties, toppings, milkshake ingredients) are published as well and stored as
``kind=component`` (useful for a meal composer).
Legal status ``go_reserve``: the CGU require written permission to reproduce the site.
"""

from __future__ import annotations

import io
import re
from collections.abc import Sequence
from typing import ClassVar

from nutrifast_core.models import (
    Basis,
    Category,
    LegalStatus,
    NormalizedProduct,
    NutritionField,
    ProductKind,
    SizeCode,
    SourceKind,
)
from nutrifast_core.normalize.names import clean_name, normalize_for_match
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.variants import VariantSplit
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument

PAGE_URL = "https://www.fiveguys.fr/informations-nutritionnelles-et-allergies/"
_PDF_LINK = re.compile(
    r"https://www\.fiveguys\.fr/wp-content/uploads/[^\"'\s]+?nutrition[^\"'\s]*?\.pdf", re.I
)
_NUMBER = re.compile(r"^\d+(?:[.,]\d+)?$")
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
# Section title (normalized prefix) -> (category, kind).
_SECTIONS: list[tuple[str, Category, ProductKind]] = [
    ("viande", Category.COMPOSANT, ProductKind.COMPONENT),
    ("pain", Category.COMPOSANT, ProductKind.COMPONENT),
    ("frites", Category.ACCOMPAGNEMENT, ProductKind.ITEM),
    ("loaded fries", Category.ACCOMPAGNEMENT, ProductKind.ITEM),
    ("garnitures", Category.COMPOSANT, ProductKind.COMPONENT),
    ("milkshakes", Category.COMPOSANT, ProductKind.COMPONENT),
    ("little milkshakes", Category.COMPOSANT, ProductKind.COMPONENT),
    ("burgers", Category.BURGER, ProductKind.ITEM),
    ("hot dogs", Category.SANDWICH_WRAP, ProductKind.ITEM),
    ("sandwichs", Category.SANDWICH_WRAP, ProductKind.ITEM),
    ("autres", Category.COMPOSANT, ProductKind.COMPONENT),
]
_FRY_SIZES = {"mini": SizeCode.XS, "petite": SizeCode.S, "moyenne": SizeCode.M, "grande": SizeCode.L}


def find_pdf_url(page_html: str) -> str:
    """Return the current nutrition guide URL found on the nutrition page."""
    match = _PDF_LINK.search(page_html)
    if not match:
        raise ParseError("nutrition guide link not found")
    return match.group(0)


def _section_of(line: str) -> str | None:
    key = normalize_for_match(line)
    for prefix, _category, _kind in sorted(_SECTIONS, key=lambda s: -len(s[0])):
        if key == prefix or key.startswith(prefix + " "):
            return prefix
    return None


def parse_lines(lines: Sequence[str]) -> list[RawProduct]:
    """Turn the text lines of the guide into product records (pure)."""
    records: list[RawProduct] = []
    section: str | None = None
    pending_name: str | None = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        tokens = line.split()
        figures: list[str] = []
        while tokens and _NUMBER.match(tokens[-1]):
            figures.insert(0, tokens.pop())
        name = clean_name(" ".join(tokens))
        if len(figures) < 9:
            found = _section_of(line)
            if found is not None and not figures:
                section, pending_name = found, None
            elif not figures and "," not in line and len(line) < 60:
                pending_name = name  # a title whose figures come on a later line
            continue
        if not name:
            name = pending_name or ""
        pending_name = None
        if not name or section is None:
            continue
        if len(figures) >= 18:
            serving, hundred = figures[-18:-9], figures[-9:]
        else:
            serving, hundred = [], figures[-9:]
        records.append({"name": name, "section": section, "per_serving": serving, "per_100g": hundred})
    if not records:
        raise ParseError("no product line found in the nutrition guide")
    return records


def _pdf_lines(pdf: bytes) -> list[str]:
    import pdfplumber

    lines: list[str] = []
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        for page in document.pages:
            lines.extend((page.extract_text() or "").splitlines())
    return lines


@register
class FiveGuysScraper(BaseScraper):
    """Five Guys France nutrition guide (PDF)."""

    slug: ClassVar[str] = "five-guys"
    display_name: ClassVar[str] = "Five Guys"
    website: ClassVar[str] = "https://www.fiveguys.fr"
    source_kind: ClassVar[SourceKind] = SourceKind.PDF
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO_RESERVE
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"www.fiveguys.fr"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField)
    min_delay_s: ClassVar[float] = 10.0
    source_note: ClassVar[str | None] = (
        "Guide nutritionnel officiel (PDF), valeurs par portion et pour 100 g."
    )

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the nutrition page, then the guide it links to."""
        page = self.get(client, PAGE_URL)
        return [page, self.get(client, find_pdf_url(page.text))]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Extract every product line of the guide."""
        pdf = next((d for d in docs if d.content[:5] == b"%PDF-"), None)
        if pdf is None:
            raise ParseError("no PDF among the fetched documents")
        return [dict(r) | {"source_url": pdf.url} for r in parse_lines(_pdf_lines(pdf.content))]

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Build products; fry sizes become variants of "Frites"."""
        items: list[Item] = []
        sections = {prefix: (category, kind) for prefix, category, kind in _SECTIONS}
        for record in raw:
            category, kind = sections[record["section"]]
            name = record["name"]
            if record["section"] == "loaded fries" and not normalize_for_match(name).startswith("loaded"):
                category, kind = Category.COMPOSANT, ProductKind.COMPONENT
            nutrition = [
                build_values(basis, dict(zip(_FIELDS, values, strict=True)))
                for basis, values in (
                    (Basis.PER_SERVING, record["per_serving"]),
                    (Basis.PER_100G, record["per_100g"]),
                )
                if len(values) == len(_FIELDS)
            ]
            name = clean_name(name.replace("*", ""))
            size = _FRY_SIZES.get(normalize_for_match(name)) if record["section"] == "frites" else None
            if size:
                split = VariantSplit("Frites", name, size)
            elif record["section"] in ("milkshakes", "little milkshakes"):
                # "Banane" / "Banane Little" -> "Milkshake : Banane", variants Standard / Little.
                little = record["section"] == "little milkshakes"
                flavour = clean_name(re.sub(r"\blittle\b", "", name, flags=re.I))
                flavour = re.sub(
                    r"(?i)^(five guys )?milkshake base$|^base du milkshake five guys$", "Base", flavour
                )
                split = VariantSplit(f"Milkshake : {flavour}", "Little" if little else "Standard")
            else:
                split = VariantSplit(name)
            serving_g = None
            if len(nutrition) == 2 and nutrition[0].energy_kcal and nutrition[1].energy_kcal:
                serving_g = float(round(100 * nutrition[0].energy_kcal / nutrition[1].energy_kcal))
            items.append(
                Item(
                    split=split,
                    nutrition=nutrition,
                    category=category,
                    kind=kind,
                    source_url=record["source_url"],
                    serving_g=serving_g,
                    extra_attributes={"serving_g_estimated": 1} if serving_g else {},
                )
            )
        products, _warnings = group_items(items)
        return products
