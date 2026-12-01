"""Paul — paul.fr.

Source (verified 2026-11-30): server-rendered Magento product pages listed in
``/media/sitemap/sitemap.xml`` (about 436 ``*.html`` pages). Each page has a table
"Pour 100.00 g | Par portion"; the product name is the ``h1`` and its family the ``h2`` above it.
robots.txt forbids URLs with query strings only. One request per page (about 22 minutes).
Legal status ``go_reserve``: the CGU forbid reproduction outside personal use.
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
from nutrifast_core.normalize.names import clean_name, normalize_for_match
from nutrifast_core.normalize.nutrition import build_values, implied_portion_g, plausible_serving
from nutrifast_core.normalize.variants import split_variant
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument
from nutrifast_scrapers.labels import field_for

SITEMAP_URL = "https://www.paul.fr/media/sitemap/sitemap.xml"
_PRODUCT_URL = re.compile(r"<loc>\s*(https://www\.paul\.fr/[a-z0-9-]+-\d+\.html)\s*</loc>")
_FAMILIES: list[tuple[str, Category]] = [
    ("sandwich", Category.SANDWICH_WRAP),
    ("wrap", Category.SANDWICH_WRAP),
    ("croque", Category.SANDWICH_WRAP),
    ("salade", Category.SALADE),
    ("boisson", Category.BOISSON_FROIDE),
    ("viennoiserie", Category.PETIT_DEJEUNER),
    ("patisserie", Category.DESSERT),
    ("dessert", Category.DESSERT),
    ("tarte", Category.DESSERT),
    ("macaron", Category.DESSERT),
    ("pain", Category.ACCOMPAGNEMENT),
    ("quiche", Category.AUTRE),
    ("plat", Category.AUTRE),
    ("soupe", Category.AUTRE),
]


def product_urls(sitemap: str) -> list[str]:
    """Product pages of the sitemap, without duplicates."""
    return list(dict.fromkeys(_PRODUCT_URL.findall(sitemap)))


def parse_page(page_html: str) -> RawProduct | None:
    """Name, family, image and the two nutrition columns of a product page."""
    soup = BeautifulSoup(page_html, "lxml")
    header = next(
        (
            t
            for t in soup.select("table thead")
            if "100" in t.get_text() and "portion" in t.get_text().lower()
        ),
        None,
    )
    if header is None:
        return None
    body = header.find_next("tbody")
    if body is None:
        return None
    per_100g: dict[str, str] = {}
    per_serving: dict[str, str] = {}
    for row in body.select("tr"):
        cells = [c.get_text(" ", strip=True) for c in row.select("td")]
        if len(cells) < 2:
            continue
        field = field_for(cells[0])
        if field is None:
            continue
        per_100g[field.value] = cells[1]
        if len(cells) > 2:
            per_serving[field.value] = cells[2]
    title = soup.select_one("h1 .base") or soup.select_one("h1")
    family = soup.select_one(".page-title-wrapper h2")
    image = soup.select_one('meta[property="og:image"]')
    return {
        "name": title.get_text(" ", strip=True) if title else "",
        "family": family.get_text(" ", strip=True) if family else "",
        "image": str(image.get("content") or "") if image else "",
        "per_100g": per_100g,
        "per_serving": per_serving,
    }


def _category(name: str, family: str) -> Category:
    key = normalize_for_match(family)
    for word, category in _FAMILIES:
        if word in key:
            return category
    guessed = categorize(name)
    return guessed if guessed is not Category.AUTRE else Category.AUTRE


@register
class PaulScraper(BaseScraper):
    """Paul product pages."""

    slug: ClassVar[str] = "paul"
    display_name: ClassVar[str] = "Paul"
    website: ClassVar[str] = "https://www.paul.fr"
    source_kind: ClassVar[SourceKind] = SourceKind.HTML
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO_RESERVE
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"www.paul.fr"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField) - {
        NutritionField.ENERGY_KJ
    }
    source_note: ClassVar[str | None] = "Fiches produit du site (pour 100 g et par portion)."

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the sitemap, then every product page."""
        sitemap = self.get(client, SITEMAP_URL)
        return [sitemap, *self.get_all(client, product_urls(sitemap.text))]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Keep the pages that publish a nutrition table."""
        records: list[RawProduct] = []
        for doc in docs:
            if not doc.url.endswith(".html"):
                continue
            record = parse_page(doc.text)
            if record and record["name"] and record["per_100g"]:
                records.append({**record, "source_url": doc.url})
        if not records:
            raise ParseError("no product page with a nutrition table")
        return records

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Per portion and per 100 g; portion weight derived from the energy ratio."""
        items: list[Item] = []
        for record in raw:
            hundred = build_values(
                Basis.PER_100G, {NutritionField(k): v for k, v in record["per_100g"].items()}
            )
            nutrition = [hundred]
            serving_g = None
            if record["per_serving"]:
                serving = build_values(
                    Basis.PER_SERVING, {NutritionField(k): v for k, v in record["per_serving"].items()}
                )
                # A broken portion column (0 kcal chocolate bar, 4 kcal tray of rolls) is dropped;
                # the per-100 g values stay.
                if plausible_serving(serving, hundred):
                    nutrition.insert(0, serving)
                    portion = implied_portion_g(serving, hundred)
                    serving_g = float(round(portion)) if portion else None
            name = clean_name(record["name"])
            items.append(
                Item(
                    split=split_variant(name),
                    nutrition=nutrition,
                    category=_category(name, record["family"]),
                    source_url=record["source_url"],
                    serving_g=serving_g,
                    extra_attributes={"serving_g_estimated": 1} if serving_g else {},
                    image_url=record["image"].split("?")[0] or None,
                )
            )
        products, _warnings = group_items(items)
        return products
