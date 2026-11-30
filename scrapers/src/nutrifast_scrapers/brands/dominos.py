"""Domino's Pizza France — dominos.fr.

Source (verified 2026-11-30, PLAN.md §3.2): server-rendered product pages listed in
``/sitemap.aspx`` (``/la-carte-pizza/``, ``/la-carte-entrees/``, ``/la-carte-dessert/``,
``/la-carte-drinks/``). Each size/crust variant is serialised in an ``onclick`` handler::

    changeSize('Large : 33 cm Cheesy', '276 kcal', '1157 kj', {"Fat":"13 g",...}, '100g', 'Gluten, Lait')

Values are **per 100 g only** (no portion weight is published). One request per product page,
plus robots.txt and the sitemap (about 95 requests, 5 minutes at 3 s per request).
Legal status ``go_reserve``: the CGV forbid collecting the site's content (docs/legal-matrix.md).
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Sequence
from typing import ClassVar

from bs4 import BeautifulSoup

from nutrifast_core.models import (
    Basis,
    Category,
    LegalStatus,
    NormalizedProduct,
    NutritionField,
    SizeCode,
    SourceKind,
)
from nutrifast_core.normalize.categories import categorize
from nutrifast_core.normalize.names import clean_name
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.variants import VariantSplit
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument

BASE_URL = "https://www.dominos.fr"
SITEMAP_URL = f"{BASE_URL}/sitemap.aspx"
_SECTIONS = {
    "la-carte-pizza": Category.PIZZA,
    "la-carte-entrees": None,  # keyword fallback (wings, potatoes, salades...)
    "la-carte-dessert": Category.DESSERT,
    "la-carte-drinks": Category.BOISSON_FROIDE,
}
_PRODUCT_URL = re.compile(r"<loc>\s*(https://www\.dominos\.fr/(la-carte-[a-z]+)/[^<\s]+?)\s*</loc>")
_CHANGE_SIZE = re.compile(r"changeSize\((.*?)\)\s*[;\"']", re.S)
_ARGS = re.compile(r"^\s*'([^']*)',\s*'([^']*)',\s*'([^']*)',\s*(\{.*?\}),\s*'([^']*)'", re.S)
_FIELDS = {
    "Fat": NutritionField.FAT_G,
    "FatSaturated": NutritionField.SAT_FAT_G,
    "Carbohydrate": NutritionField.CARBS_G,
    "Sugar": NutritionField.SUGARS_G,
    "Fibre": NutritionField.FIBER_G,
    "Protein": NutritionField.PROTEIN_G,
    "Salt": NutritionField.SALT_G,
}
_SIZES = {
    "small": SizeCode.S,
    "petite": SizeCode.S,
    "medium": SizeCode.M,
    "large": SizeCode.L,
    "xl": SizeCode.XL,
}
_TITLE_SUFFIX = re.compile(r"\s*(Pizzas?|Entrées?|Desserts?|Boissons?|Drinks?)?\s*-\s*Domino.*$", re.I)


def product_urls(sitemap: str) -> list[tuple[str, str]]:
    """(url, section) of every product page in the sitemap, without duplicates."""
    seen: dict[str, str] = {}
    for url, section in _PRODUCT_URL.findall(sitemap):
        if section in _SECTIONS:
            seen.setdefault(url, section)
    return list(seen.items())


def parse_variants(page_html: str) -> list[dict[str, object]]:
    """Every distinct ``changeSize(...)`` call of a product page."""
    variants: dict[str, dict[str, object]] = {}
    for call in _CHANGE_SIZE.findall(page_html):
        match = _ARGS.match(html.unescape(call))
        if not match:
            continue
        label, kcal, kj, values, basis = match.groups()
        try:
            macros = json.loads(values)
        except json.JSONDecodeError:
            continue
        variants.setdefault(
            label.strip(), {"label": label.strip(), "kcal": kcal, "kj": kj, "macros": macros, "basis": basis}
        )
    return list(variants.values())


def parse_page(page_html: str) -> dict[str, str | None]:
    """Name, description and image of a product page."""
    soup = BeautifulSoup(page_html, "lxml")
    image = soup.select_one('img[itemprop="image"]')
    name = str(image.get("alt") or "") if image else ""
    if not name:
        heading = soup.select_one('[itemprop="name"]')
        name = _TITLE_SUFFIX.sub("", heading.get_text(" ", strip=True)) if heading else ""
    description = soup.select_one('[itemprop="description"]')
    src = str(image.get("data-src") or image.get("src") or "") if image else ""
    return {
        "name": str(name) if name else None,
        "description": description.get_text(" ", strip=True) if description else None,
        "image_url": BASE_URL + str(src) if src and str(src).startswith("/ManagedAssets") else None,
    }


def split_label(label: str) -> VariantSplit:
    """``"Large : 33 cm Cheesy"`` -> size L, label ``Large 33 cm · Cheesy``, attributes."""
    size_word, _, rest = label.partition(":")
    size = _SIZES.get(size_word.strip().lower(), SizeCode.NA)
    match = re.match(r"\s*(\d+)\s*cm\s*(.*)$", rest)
    if match:
        crust = match.group(2).strip() or "Classique"
        return VariantSplit(
            "",
            f"{size_word.strip()} {match.group(1)} cm · {crust}",
            size,
            {"diametre_cm": int(match.group(1)), "pate": crust},
        )
    return VariantSplit("", clean_name(label) or "Standard", size)


@register
class DominosScraper(BaseScraper):
    """Scraper for dominos.fr product pages."""

    slug: ClassVar[str] = "dominos"
    display_name: ClassVar[str] = "Domino's Pizza"
    website: ClassVar[str] = BASE_URL
    source_kind: ClassVar[SourceKind] = SourceKind.HTML
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO_RESERVE
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"www.dominos.fr"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField)
    source_note: ClassVar[str | None] = (
        "Valeurs pour 100 g par taille et pâte (changeSize). CGV : collecte interdite."
    )

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the sitemap, then every product page it lists."""
        sitemap = self.get(client, SITEMAP_URL)
        docs = [sitemap]
        for url, _section in product_urls(sitemap.text):
            docs.append(self.get(client, url))
        return docs

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Extract one record per product page that publishes nutrition values."""
        records: list[RawProduct] = []
        for doc in docs:
            section = next((s for s in _SECTIONS if f"/{s}/" in doc.url), None)
            if section is None:
                continue
            variants = parse_variants(doc.text)
            if not variants:
                continue
            info = parse_page(doc.text)
            if not info["name"]:
                continue
            records.append({"url": doc.url, "section": section, "variants": variants, **info})
        if not records:
            raise ParseError("no product page with changeSize() data")
        return records

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Build products; size x crust combinations become variants (values per 100 g)."""
        items: list[Item] = []
        for record in raw:
            name = clean_name(record["name"])
            section_category = _SECTIONS[record["section"]]
            category = section_category or categorize(name)
            if category is Category.AUTRE:
                category = Category.ACCOMPAGNEMENT
            for variant in record["variants"]:
                values = {
                    NutritionField.ENERGY_KCAL: variant["kcal"],
                    NutritionField.ENERGY_KJ: variant["kj"],
                    **{field: variant["macros"].get(key) for key, field in _FIELDS.items()},
                }
                basis = Basis.PER_100G if "100" in str(variant["basis"]) else Basis.PER_SERVING
                split = split_label(str(variant["label"]))
                items.append(
                    Item(
                        split=VariantSplit(name, split.label, split.size_code, split.attributes),
                        nutrition=[build_values(basis, values)],
                        category=category,
                        source_url=record["url"],
                        image_url=record.get("image_url"),
                    )
                )
        products, _warnings = group_items(items)
        return products
