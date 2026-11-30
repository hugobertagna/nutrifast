"""La Mie Câline — lamiecaline.com.

Source (verified 2026-11-30): WordPress product pages listed in ``/produits-sitemap.xml``
(about 170). Each page has a two-column table (label, value) **per 100 g** and the net weight
("Poids net : 346 g"), from which per-portion values are derived. Cloudflare in front, no
challenge observed. Legal status ``go_reserve``: reproduction forbidden without written consent.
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
    NutritionValues,
    SourceKind,
)
from nutrifast_core.normalize.categories import categorize
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.variants import split_variant
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument
from nutrifast_scrapers.labels import energy_field, field_for

SITEMAP_URL = "https://www.lamiecaline.com/produits-sitemap.xml"
_PRODUCT_URL = re.compile(r"<loc>\s*(https://www\.lamiecaline\.com/produits/[a-z0-9-]+/)\s*</loc>")
_WEIGHT = re.compile(r"Poids\s+net\s*:\s*(\d+(?:[.,]\d+)?)\s*g", re.I)
_SMALL = {"de", "du", "des", "et", "à", "au", "aux", "la", "le", "les", "en"}


def product_urls(sitemap: str) -> list[str]:
    """Product pages of the sitemap."""
    return list(dict.fromkeys(_PRODUCT_URL.findall(sitemap)))


def title_case(raw: str) -> str:
    """``SANDWICH EXTRA COMPLET JAMBON`` -> ``Sandwich extra complet jambon``."""
    text = raw.strip().lower()
    return text[:1].upper() + text[1:]


def parse_page(page_html: str) -> RawProduct | None:
    """Name, weight, image and per-100 g values of a product page."""
    soup = BeautifulSoup(page_html, "lxml")
    values: dict[str, str] = {}
    for row in soup.select("tr.jet-dynamic-table__row"):
        label = row.select_one(".jet-dynamic-table__col--nom")
        value = row.select_one(".jet-dynamic-table__col--valeur")
        if not label or not value:
            continue
        field = field_for(label.get_text(" ", strip=True))
        if field is None:
            continue
        text = value.get_text(" ", strip=True)
        if not text:
            continue
        values.setdefault(energy_field(text, field).value, text)
    # Some pages carry an empty template (energy blank, every other row "0,0g"): no data.
    if not values or not ({"energy_kcal", "energy_kj"} & values.keys()):
        return None
    title = soup.select_one("h1")
    weight = _WEIGHT.search(soup.get_text(" ", strip=True))
    image = soup.select_one('meta[property="og:image"]')
    return {
        "name": title.get_text(" ", strip=True) if title else "",
        "weight": weight.group(1).replace(",", ".") if weight else None,
        "image": str(image.get("content") or "") if image else "",
        "per_100g": values,
    }


def scale_to_portion(per100: NutritionValues, weight: float) -> NutritionValues:
    """Per-portion values computed from per-100 g values and the net weight (flagged derived)."""
    factor = weight / 100
    scaled = {
        f.value: round(v * factor, 2) if (v := per100.get(f)) is not None else None for f in NutritionField
    }
    return NutritionValues(
        basis=Basis.PER_SERVING,
        flags={"derived": [k for k, v in scaled.items() if v is not None]},
        **scaled,
    )


@register
class LaMieCalineScraper(BaseScraper):
    """La Mie Câline product pages."""

    slug: ClassVar[str] = "la-mie-caline"
    display_name: ClassVar[str] = "La Mie Câline"
    website: ClassVar[str] = "https://www.lamiecaline.com"
    source_kind: ClassVar[SourceKind] = SourceKind.HTML
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO_RESERVE
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"www.lamiecaline.com"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField)
    source_note: ClassVar[str | None] = "Fiches produit du site (pour 100 g et poids net)."

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the product sitemap, then every product page."""
        sitemap = self.get(client, SITEMAP_URL)
        return [sitemap, *self.get_all(client, product_urls(sitemap.text))]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Keep pages that publish a nutrition table."""
        records: list[RawProduct] = []
        for doc in docs:
            if "/produits/" not in doc.url:
                continue
            record = parse_page(doc.text)
            if record and record["name"]:
                records.append({**record, "source_url": doc.url})
        if not records:
            raise ParseError("no product page with a nutrition table")
        return records

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Per 100 g as published, per portion derived from the net weight."""
        items: list[Item] = []
        for record in raw:
            per100 = build_values(
                Basis.PER_100G, {NutritionField(k): v for k, v in record["per_100g"].items()}
            )
            weight = float(record["weight"]) if record["weight"] else None
            nutrition = [scale_to_portion(per100, weight), per100] if weight else [per100]
            name = title_case(record["name"])
            category = categorize(name)
            items.append(
                Item(
                    split=split_variant(name),
                    nutrition=nutrition,
                    category=category if category is not Category.AUTRE else Category.DESSERT,
                    source_url=record["source_url"],
                    serving_g=weight,
                    image_url=record["image"] or None,
                )
            )
        products, _warnings = group_items(items)
        return products
