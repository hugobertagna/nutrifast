"""Burger King France — burgerking.fr.

Source (verified 2026-11-30, PLAN.md §3.2):

- ``/sitemap.xml`` lists the public product pages (``/produit/<routeId>``).
- Every page is a Next.js App Router page whose React Server Components payload
  (``self.__next_f.push([1, "..."])``) embeds the **whole catalog**: ``products`` (with
  ``nutrition`` per portion and per 100 g) and ``categories``.

So one run costs 3 requests: robots.txt, sitemap, one product page. Products are restricted to
those listed in the sitemap (the catalog also holds menu-internal and expired items).
Legal status ``go_reserve``: the CGV forbid reproducing the site (docs/legal-matrix.md).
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
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.variants import split_variant
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument

BASE_URL = "https://www.burgerking.fr"
SITEMAP_URL = f"{BASE_URL}/sitemap.xml"
PRODUCT_URL = BASE_URL + "/produit/{route}"
PREFERRED_CATALOG_PAGE = "hamburger"

_SITEMAP_PRODUCT = re.compile(r"<loc>\s*https://www\.burgerking\.fr/produit/([^<\s]+)\s*</loc>")
_FLIGHT_CHUNK = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')

_NUTRITION_FIELDS = {
    "product.nutritional.energy": NutritionField.ENERGY_KCAL,
    "product.nutritional.fat": NutritionField.FAT_G,
    "product.nutritional.saturates": NutritionField.SAT_FAT_G,
    "product.nutritional.protein": NutritionField.PROTEIN_G,
    "product.nutritional.carbs": NutritionField.CARBS_G,
    "product.nutritional.sugars": NutritionField.SUGARS_G,
    "product.nutritional.salt": NutritionField.SALT_G,
}

# BK category ids, most specific first. Checked before the keyword fallback.
_SPECIFIC_CATEGORIES: list[tuple[str, Category]] = [
    ("edito-n2-sauces", Category.SAUCE),
    ("sous-categ-kingfusion", Category.GLACE),
    ("sous-categ-kingsundae", Category.GLACE),
    ("extra-king-fusion", Category.GLACE),
    ("burger-ice", Category.GLACE),
    ("order-n2-ice-burger", Category.GLACE),
    ("edito-n2-shakes", Category.DESSERT),
    ("edito-n2-patisserie", Category.DESSERT),
    ("edito-n2-baby-churros", Category.DESSERT),
    ("order-n2-baby-churros", Category.DESSERT),
    ("edito-n2-cafes", Category.BOISSON_CHAUDE),
    ("edito-n2-thes", Category.BOISSON_CHAUDE),
    ("sous-categ-cocacola-zerosucres", Category.BOISSON_FROIDE),
    ("sous-categ-cocacola-cherry-zerosucre", Category.BOISSON_FROIDE),
    ("sous-categ-sprite-original-sanssucre", Category.BOISSON_FROIDE),
    ("sous-categ-fanta-original-sanssucre", Category.BOISSON_FROIDE),
    ("sous-categ-fuzetea-peche-hibiscus", Category.BOISSON_FROIDE),
    ("sous-categ-oasis-tropical", Category.BOISSON_FROIDE),
    ("sous-categ-cocacola-original", Category.BOISSON_FROIDE),
    ("edito-n2-vittel", Category.BOISSON_FROIDE),
    ("n2-red-bull", Category.BOISSON_FROIDE),
    ("sous-categ-kingfries", Category.ACCOMPAGNEMENT),
    ("sous-categ-frites", Category.ACCOMPAGNEMENT),
    ("sous-categ-chilicheese", Category.ACCOMPAGNEMENT),
    ("sous-categ-onionrings", Category.ACCOMPAGNEMENT),
    ("sous-categ-krispertenders", Category.POULET),
    ("sous-categ-king-nuggets", Category.POULET),
    ("sous-categ-kingbox", Category.POULET),
    ("edito-n2-a-partager", Category.POULET),
    ("edito-n2-king-tortillas", Category.SANDWICH_WRAP),
    ("edito-n2-king-wraps", Category.SANDWICH_WRAP),
    ("WRAPS", Category.SANDWICH_WRAP),
    ("SALADS", Category.SALADE),
    ("edito-n2-petits-burgers", Category.BURGER),
    ("sous-categ-babyburgers", Category.BURGER),
    ("BURGERS", Category.BURGER),
    ("TENDERS", Category.POULET),
]
# Broad sections, only used when neither a specific category nor a keyword matched.
_GENERIC_CATEGORIES: list[tuple[str, Category]] = [
    ("SNACKS", Category.ACCOMPAGNEMENT),
    ("SWEETS", Category.DESSERT),
]


def decode_flight(html: str) -> str:
    """Concatenate the decoded strings of every ``self.__next_f.push([1, "..."])`` call."""
    chunks = _FLIGHT_CHUNK.findall(html)
    if not chunks:
        raise ParseError("no React Server Components payload found")
    return "".join(json.loads(f'"{chunk}"') for chunk in chunks)


def extract_object(flight: str, key: str) -> dict[str, Any]:
    """Return the JSON object that follows ``"<key>":`` in the flight payload."""
    match = re.search(rf'"{re.escape(key)}"\s*:\s*\{{', flight)
    if match is None:
        raise ParseError(f"{key!r} not found in the page payload")
    try:
        obj, _ = json.JSONDecoder().raw_decode(flight, match.end() - 1)
    except json.JSONDecodeError as exc:
        raise ParseError(f"invalid JSON for {key!r}: {exc}") from exc
    if not isinstance(obj, dict):
        raise ParseError(f"{key!r} is not an object")
    return obj


def sitemap_routes(xml: str) -> list[str]:
    """Product route ids listed in the sitemap, in document order, without duplicates."""
    return list(dict.fromkeys(_SITEMAP_PRODUCT.findall(xml)))


def _category(raw: RawProduct) -> Category:
    ids = set(raw["category_ids"])
    for cat_id, category in _SPECIFIC_CATEGORIES:
        if cat_id in ids:
            return category
    guessed = categorize(raw["name"])
    if guessed is not Category.AUTRE:
        return guessed
    for cat_id, category in _GENERIC_CATEGORIES:
        if cat_id in ids:
            return category
    return Category.AUTRE


@register
class BurgerKingScraper(BaseScraper):
    """Scraper for burgerking.fr (embedded catalog)."""

    slug: ClassVar[str] = "burger-king"
    display_name: ClassVar[str] = "Burger King"
    website: ClassVar[str] = BASE_URL
    source_kind: ClassVar[SourceKind] = SourceKind.HTML
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO_RESERVE
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"www.burgerking.fr"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(_NUTRITION_FIELDS.values())
    source_note: ClassVar[str | None] = (
        "Catalogue embarqué dans les pages /produit/ (portion + 100 g). CGV : reproduction interdite."
    )

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the sitemap, then one product page carrying the full catalog."""
        sitemap = self.get(client, SITEMAP_URL)
        routes = sitemap_routes(sitemap.text)
        if not routes:
            raise ParseError("sitemap lists no /produit/ page")
        route = PREFERRED_CATALOG_PAGE if PREFERRED_CATALOG_PAGE in routes else routes[0]
        page = self.get(client, PRODUCT_URL.format(route=route))
        return [sitemap, page]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Extract sitemap-listed products from the embedded catalog."""
        sitemap = next((d for d in docs if "xml" in d.content_type or d.url.endswith(".xml")), None)
        page = next((d for d in docs if d is not sitemap), None)
        if sitemap is None or page is None:
            raise ParseError("expected the sitemap and one product page")
        routes = sitemap_routes(sitemap.text)
        flight = decode_flight(page.text)
        products = extract_object(flight, "products")
        categories = extract_object(flight, "categories")

        membership: dict[str, list[str]] = {}
        for category in categories.values():
            for product_id in category.get("items", {}):
                membership.setdefault(product_id, []).append(str(category.get("categoryId", "")))

        by_route = {p.get("routeId"): p for p in products.values() if isinstance(p, dict)}
        records: list[RawProduct] = []
        for route in routes:
            product = by_route.get(route)
            if product is None or not product.get("nutrition"):
                continue
            records.append(
                {
                    "id": str(product["id"]),
                    "route": route,
                    "name": str(product["name"]),
                    "nutrition": list(product["nutrition"]),
                    "category_ids": membership.get(str(product["id"]), []),
                    "image": str(product["image"])
                    if str(product.get("image", "")).startswith("https://")
                    else None,
                }
            )
        if not records:
            raise ParseError("no sitemap product found in the catalog")
        return records

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Build products; sizes (``(40cl)``, ``(6)``, ``Moyennes``) become variants."""
        items: list[Item] = []
        for record in raw:
            per_serving: dict[NutritionField, str | None] = {}
            per_100g: dict[NutritionField, str | None] = {}
            for row in record["nutrition"]:
                field = _NUTRITION_FIELDS.get(row.get("item", ""))
                if field is None:
                    continue
                per_serving[field] = row.get("portion")
                per_100g[field] = row.get("share")
            serving = build_values(Basis.PER_SERVING, per_serving)
            hundred = build_values(Basis.PER_100G, per_100g)
            serving_g = None
            extra: dict[str, str | int | float] = {}
            if serving.energy_kcal and hundred.energy_kcal and hundred.energy_kcal >= 20:
                serving_g = float(round(100 * serving.energy_kcal / hundred.energy_kcal))
                extra["serving_g_estimated"] = 1
            items.append(
                Item(
                    split=split_variant(record["name"]),
                    nutrition=[v for v in (serving, hundred) if v.has_any_value()],
                    category=_category(record),
                    source_url=PRODUCT_URL.format(route=record["route"]),
                    external_id=record["id"],
                    serving_g=serving_g,
                    extra_attributes=extra,
                    # BK's image CDN serves resized renditions with ?w=<width>.
                    image_url=f"{record['image']}?w=512" if record.get("image") else None,
                )
            )
        products, _warnings = group_items(items)
        return products
