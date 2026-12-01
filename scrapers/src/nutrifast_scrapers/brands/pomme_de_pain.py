"""Pomme de Pain — pommedepain.fr.

Source (verified 2026-11-30): WordPress product pages listed in ``/pdp-product-sitemap1.xml``
(about 100). Each page has a table "Pour 100 g | Par produit" where some cells hold two rows
separated by ``<br>`` ("Matières grasses / dont acides gras saturés").
Legal status ``go_reserve``: reproduction forbidden by the legal notice.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import ClassVar

from bs4 import BeautifulSoup, Tag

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
from nutrifast_core.normalize.nutrition import build_values, implied_portion_g, plausible_serving
from nutrifast_core.normalize.variants import split_variant
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument
from nutrifast_scrapers.labels import field_for

SITEMAP_URL = "https://www.pommedepain.fr/pdp-product-sitemap1.xml"
_PRODUCT_URL = re.compile(r"<loc>\s*(https://(?:www\.)?pommedepain\.fr/produit/[a-z0-9-]+/)\s*</loc>")


def product_urls(sitemap: str) -> list[str]:
    """Product pages of the sitemap (normalized to the www host)."""
    urls = (
        u.replace("https://pommedepain.fr/", "https://www.pommedepain.fr/")
        for u in _PRODUCT_URL.findall(sitemap)
    )
    return list(dict.fromkeys(urls))


def _lines(cell: Tag) -> list[str]:
    for br in cell.find_all("br"):
        br.replace_with("\n")
    return [line.strip() for line in cell.get_text().split("\n") if line.strip()]


def parse_page(page_html: str) -> RawProduct | None:
    """Name, image and both nutrition columns of a product page."""
    soup = BeautifulSoup(page_html, "lxml")
    table = soup.select_one("figure.nutrition-table table")
    if table is None:
        return None
    per_100g: dict[str, str] = {}
    per_product: dict[str, str] = {}
    for row in table.select("tbody tr"):
        cells = row.select("td")
        if len(cells) < 3:
            continue
        labels, hundred, product = _lines(cells[0]), _lines(cells[1]), _lines(cells[2])
        for i, label in enumerate(labels):
            field = field_for(label)
            if field is None:
                continue
            if i < len(hundred):
                per_100g[field.value] = hundred[i]
            if i < len(product):
                per_product[field.value] = product[i]
    if not per_100g:
        return None
    title = soup.select_one("h1")
    image = soup.select_one(".wp-block-post-featured-image img, figure img")
    return {
        "name": title.get_text(" ", strip=True) if title else "",
        "image": str(image.get("src") or "") if image else "",
        "per_100g": per_100g,
        "per_serving": per_product,
    }


@register
class PommeDePainScraper(BaseScraper):
    """Pomme de Pain product pages."""

    slug: ClassVar[str] = "pomme-de-pain"
    display_name: ClassVar[str] = "Pomme de Pain"
    website: ClassVar[str] = "https://www.pommedepain.fr"
    source_kind: ClassVar[SourceKind] = SourceKind.HTML
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO_RESERVE
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"www.pommedepain.fr", "pommedepain.fr"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField) - {
        NutritionField.ENERGY_KJ
    }
    source_note: ClassVar[str | None] = "Fiches produit du site (pour 100 g et par produit)."

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the product sitemap, then every product page."""
        sitemap = self.get(client, SITEMAP_URL)
        return [sitemap, *self.get_all(client, product_urls(sitemap.text))]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Keep pages that publish a nutrition table."""
        records: list[RawProduct] = []
        for doc in docs:
            if "/produit/" not in doc.url:
                continue
            record = parse_page(doc.text)
            if record and record["name"]:
                records.append({**record, "source_url": doc.url})
        if not records:
            raise ParseError("no product page with a nutrition table")
        return records

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Per product and per 100 g as published."""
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
            category = categorize(name)
            items.append(
                Item(
                    split=split_variant(name),
                    nutrition=nutrition,
                    category=category if category is not Category.AUTRE else Category.SANDWICH_WRAP,
                    source_url=record["source_url"],
                    serving_g=serving_g,
                    extra_attributes={"serving_g_estimated": 1} if serving_g else {},
                    image_url=record["image"] if record["image"].startswith("https://") else None,
                )
            )
        products, _warnings = group_items(items)
        return products
