"""Prêt A Manger France — pret.com/fr-FR.

Source (verified 2026-11-30): Next.js pages. The home page lists the menu categories
(``/fr-FR/products/categories/<slug>``); category pages link to product pages
(``/fr-FR/products/FRxxxxxx/<slug>``) whose ``__NEXT_DATA__`` holds
``props.pageProps.product.nutritionalData`` with ``perServing`` and ``per100g`` values.
robots.txt only forbids ``/en-GB/pret-delivers``. No reproduction clause found in the terms.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any, ClassVar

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
from nutrifast_scrapers.labels import field_for

BASE_URL = "https://www.pret.com"
HOME_URL = f"{BASE_URL}/fr-FR"
_CATEGORY = re.compile(r"/products/categories/([a-z0-9-]+)")
_PRODUCT = re.compile(r"/fr-FR/products/(FR\d+)/([a-z0-9-]+)")
_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_CATEGORIES = {
    "boissons-chaudes": Category.BOISSON_CHAUDE,
    "boissons-fraiches": Category.BOISSON_FROIDE,
    "fruits-and-desserts": Category.DESSERT,
    "recettes-chaudes-et-soupes": Category.AUTRE,
    "salades": Category.SALADE,
    "sandwiches-baguettes-and-wraps": Category.SANDWICH_WRAP,
}


def category_slugs(page_html: str) -> list[str]:
    """Menu category slugs linked from a page."""
    return list(dict.fromkeys(_CATEGORY.findall(page_html)))


def product_paths(page_html: str) -> list[str]:
    """Product page paths linked from a category page."""
    return list(dict.fromkeys(f"/fr-FR/products/{sku}/{slug}" for sku, slug in _PRODUCT.findall(page_html)))


def parse_product(page_html: str) -> dict[str, Any] | None:
    """Product record from the page's ``__NEXT_DATA__``."""
    match = _NEXT_DATA.search(page_html)
    if not match:
        return None
    product = json.loads(match.group(1)).get("props", {}).get("pageProps", {}).get("product") or {}
    data = product.get("nutritionalData") or []
    table = data[0] if isinstance(data, list) and data else data
    if not isinstance(table, dict) or not table:
        return None
    per_serving: dict[str, str] = {}
    per_100g: dict[str, str] = {}
    for label, cell in table.items():
        field = field_for(label)
        if field is None or not isinstance(cell, dict):
            continue
        if cell.get("perServing") not in (None, ""):
            per_serving[field.value] = str(cell["perServing"])
        if cell.get("per100g") not in (None, ""):
            per_100g[field.value] = str(cell["per100g"])
    image = (product.get("image") or {}).get("src") or ""
    return {
        "sku": product.get("sku") or product.get("id"),
        "name": product.get("name") or "",
        "image": f"https:{image}" if image.startswith("//") else image,
        "per_serving": per_serving,
        "per_100g": per_100g,
    }


@register
class PretAMangerScraper(BaseScraper):
    """Prêt A Manger France product pages."""

    slug: ClassVar[str] = "pret-a-manger"
    display_name: ClassVar[str] = "Prêt A Manger"
    website: ClassVar[str] = HOME_URL
    source_kind: ClassVar[SourceKind] = SourceKind.JSON
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"www.pret.com"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField) - {
        NutritionField.FIBER_G
    }
    source_note: ClassVar[str | None] = "Fiches produit du site France (par portion et pour 100 g)."

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Home page -> category pages -> product pages."""
        home = self.get(client, HOME_URL)
        docs = [home]
        paths: dict[str, str] = {}
        for page in self.get_all(
            client, (f"{HOME_URL}/products/categories/{slug}" for slug in category_slugs(home.text))
        ):
            docs.append(page)
            for path in product_paths(page.text):
                paths.setdefault(path, page.url)
        docs.extend(self.get_all(client, (BASE_URL + path for path in paths)))
        return docs

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Product records, with the category they were listed in."""
        listed: dict[str, str] = {}
        for doc in docs:
            if "/products/categories/" in doc.url:
                slug = doc.url.rstrip("/").rsplit("/", 1)[-1]
                for path in product_paths(doc.text):
                    listed.setdefault(path, slug)
        records: list[RawProduct] = []
        for doc in docs:
            match = _PRODUCT.search(doc.url)
            if not match:
                continue
            record = parse_product(doc.text)
            if record and record["name"] and (record["per_serving"] or record["per_100g"]):
                path = f"/fr-FR/products/{match.group(1)}/{match.group(2)}"
                records.append({**record, "source_url": doc.url, "category_slug": listed.get(path, "")})
        if not records:
            raise ParseError("no product with nutrition data")
        return records

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Per portion and per 100 g as published."""
        items: list[Item] = []
        for record in raw:
            nutrition = [
                build_values(basis, {NutritionField(k): v for k, v in values.items()})
                for basis, values in (
                    (Basis.PER_SERVING, record["per_serving"]),
                    (Basis.PER_100G, record["per_100g"]),
                )
                if values
            ]
            name = clean_name(record["name"])
            category = _CATEGORIES.get(record["category_slug"]) or categorize(name)
            serving_g = None
            if len(nutrition) == 2 and nutrition[0].energy_kcal and nutrition[1].energy_kcal:
                serving_g = float(round(100 * nutrition[0].energy_kcal / nutrition[1].energy_kcal))
            items.append(
                Item(
                    split=split_variant(name),
                    nutrition=nutrition,
                    category=category,
                    source_url=record["source_url"],
                    external_id=str(record["sku"]) if record["sku"] else None,
                    serving_g=serving_g,
                    extra_attributes={"serving_g_estimated": 1} if serving_g else {},
                    image_url=record["image"] or None,
                )
            )
        products, _warnings = group_items(items)
        return products
