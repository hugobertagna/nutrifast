"""Sushi Daily France — sushidaily.com/fr-fr.

Source (verified 2026-11-30): server-rendered product pages linked from ``/fr-fr/le-menu/``.
Each product page has a ``nutrition-facts-list`` (Energy kJ/kcal, Carbs, of which sugars, Fat,
of which SFA, Protein, Salt). The basis is not printed; these are pre-packed products whose
legal declaration is per 100 g, and values are stored as such.
robots.txt allows all generic agents (it blocks AI training crawlers, which this bot is not).
Legal status ``go_reserve``: the terms forbid copying the site (art. 5.2).
"""

from __future__ import annotations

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
    SourceKind,
)
from nutrifast_core.normalize.categories import categorize
from nutrifast_core.normalize.names import clean_name
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.variants import split_variant
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument
from nutrifast_scrapers.labels import energy_field, field_for

BASE_URL = "https://sushidaily.com"
MENU_URL = f"{BASE_URL}/fr-fr/le-menu/"
_LINK = re.compile(r'href="(/fr-fr/le-menu/[a-z0-9-]+/)"')


def menu_links(menu_html: str) -> list[str]:
    """Product and category pages linked from the menu."""
    return list(dict.fromkeys(_LINK.findall(menu_html)))


def parse_page(page_html: str) -> RawProduct | None:
    """Name, image and nutrition facts of a product page (``None`` for category pages)."""
    soup = BeautifulSoup(page_html, "lxml")
    values: dict[str, str] = {}
    for fact in soup.select("li.nutrition-fact"):
        label = fact.select_one(".nutrition-fact-property")
        value = fact.select_one(".nutrition-fact-value")
        if not label or not value:
            continue
        field = field_for(label.get_text(" ", strip=True))
        if field is None:
            continue
        text = value.get_text(" ", strip=True)
        values.setdefault(energy_field(text, field).value, text)
    if not values:
        return None
    title = soup.select_one("h1.product-title") or soup.select_one("h1")
    image = soup.select_one('meta[property="og:image"]')
    return {
        "name": title.get_text(" ", strip=True) if title else "",
        "image": str(image.get("content") or "") if image else "",
        "per_100g": values,
    }


@register
class SushiDailyScraper(BaseScraper):
    """Sushi Daily France product pages."""

    slug: ClassVar[str] = "sushi-daily"
    display_name: ClassVar[str] = "Sushi Daily"
    website: ClassVar[str] = MENU_URL
    source_kind: ClassVar[SourceKind] = SourceKind.HTML
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO_RESERVE
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"sushidaily.com"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField) - {
        NutritionField.FIBER_G
    }
    source_note: ClassVar[str | None] = "Fiches produit du site France (valeurs pour 100 g)."

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the menu, then every page it links to."""
        menu = self.get(client, MENU_URL)
        return [menu, *self.get_all(client, (BASE_URL + path for path in menu_links(menu.text)))]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Keep the product pages (those with nutrition facts)."""
        records: list[RawProduct] = []
        for doc in docs:
            if doc.url.rstrip("/").endswith("le-menu"):
                continue
            record = parse_page(doc.text)
            if record and record["name"]:
                records.append({**record, "source_url": doc.url})
        if not records:
            raise ParseError("no product page with nutrition facts")
        return records

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Values per 100 g."""
        items: list[Item] = []
        for record in raw:
            name = clean_name(record["name"])
            category = categorize(name)
            items.append(
                Item(
                    split=split_variant(name),
                    nutrition=[
                        build_values(
                            Basis.PER_100G, {NutritionField(k): v for k, v in record["per_100g"].items()}
                        )
                    ],
                    category=category
                    if category not in (Category.AUTRE, Category.BURGER)
                    else Category.AUTRE,
                    source_url=record["source_url"],
                    image_url=record["image"] if record["image"].startswith("https://") else None,
                )
            )
        products, _warnings = group_items(items)
        return products
