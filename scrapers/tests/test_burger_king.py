"""Burger King parser on a synthetic page with the same structure as burgerking.fr (no network)."""

import json
from datetime import UTC, datetime

import pytest

from nutrifast_core.models import Basis, Category, SizeCode
from nutrifast_scrapers.base import ParseError
from nutrifast_scrapers.brands.burger_king import BurgerKingScraper, decode_flight, sitemap_routes
from nutrifast_scrapers.http import RawDocument

NOW = datetime(2026, 11, 30, tzinfo=UTC)


def nutrition(
    kcal: str, kcal100: str, fat: str = "10", protein: str = "14", carbs: str = "29"
) -> list[dict[str, str]]:
    rows = [
        ("energy", kcal, kcal100, "kcal"),
        ("fat", fat, fat, "g"),
        ("saturates", "3,9", "3.6", "g"),
        ("protein", protein, protein, "g"),
        ("carbs", carbs, carbs, "g"),
        ("sugars", "5.8", "5.5", "g"),
        ("salt", "1.3", "1.2", "g"),
    ]
    return [{"item": f"product.nutritional.{i}", "portion": p, "share": s, "unit": u} for i, p, s, u in rows]


CATALOG = {
    "categories": {
        "1": {"id": "1", "title": "Burgers", "categoryId": "BURGERS", "items": {"10": "PRODUCT"}},
        "2": {
            "id": "2",
            "title": "Coca",
            "categoryId": "sous-categ-cocacola-original",
            "items": {"20": "PRODUCT", "21": "PRODUCT"},
        },
        "3": {"id": "3", "title": "Snacks", "categoryId": "SNACKS", "items": {"30": "PRODUCT"}},
    },
    "products": {
        "10": {"id": "10", "name": "Hamburger", "routeId": "hamburger", "nutrition": nutrition("266", "250")},
        "20": {
            "id": "20",
            "name": "Coca-Cola® (25cl)",
            "routeId": "coca-25",
            "nutrition": nutrition("105", "42", "0", "0", "26"),
        },
        "21": {
            "id": "21",
            "name": "Coca-Cola® (40cl)",
            "routeId": "coca-40",
            "nutrition": nutrition("168", "42", "0", "0", "42"),
        },
        "30": {
            "id": "30",
            "name": "Objet sans mot-clé",
            "routeId": "objet",
            "nutrition": nutrition("120", "300", "5", "3", "15"),
        },
        "40": {
            "id": "40",
            "name": "Menu interne",
            "routeId": "menu-interne",
            "nutrition": nutrition("900", "250"),
        },
        "50": {"id": "50", "name": "Sans valeurs", "routeId": "sans-valeurs", "nutrition": []},
    },
}


def page_html(payload: dict[str, object]) -> str:
    flight = '0:["$","html"]\n1:' + json.dumps(payload, ensure_ascii=False)
    half = len(flight) // 2
    pushes = "".join(
        f"<script>self.__next_f.push([1,{json.dumps(part, ensure_ascii=False)}])</script>"
        for part in (flight[:half], flight[half:])
    )
    return f"<html><body><h1>Hamburger</h1>{pushes}</body></html>"


def sitemap(*routes: str) -> str:
    urls = "".join(f"<url><loc>https://www.burgerking.fr/produit/{r}</loc></url>" for r in routes)
    return (
        f'<?xml version="1.0"?><urlset>{urls}<url><loc>https://www.burgerking.fr/menu/x</loc></url></urlset>'
    )


def docs(payload: dict[str, object] = CATALOG) -> list[RawDocument]:
    routes = ("hamburger", "coca-25", "coca-40", "objet", "sans-valeurs")
    return [
        RawDocument(
            "https://www.burgerking.fr/sitemap.xml", 200, "application/xml", sitemap(*routes).encode(), NOW
        ),
        RawDocument(
            "https://www.burgerking.fr/produit/hamburger", 200, "text/html", page_html(payload).encode(), NOW
        ),
    ]


def test_sitemap_routes_keep_only_product_pages() -> None:
    assert sitemap_routes(sitemap("a", "b", "a")) == ["a", "b"]


def test_decode_flight_joins_chunks() -> None:
    assert '"products"' in decode_flight(page_html(CATALOG))
    with pytest.raises(ParseError):
        decode_flight("<html></html>")


def test_parse_keeps_sitemap_products_with_nutrition() -> None:
    records = BurgerKingScraper().parse(docs())
    assert [r["route"] for r in records] == ["hamburger", "coca-25", "coca-40", "objet"]
    assert records[0]["category_ids"] == ["BURGERS"]


def test_parse_fails_loudly_when_structure_changes() -> None:
    with pytest.raises(ParseError, match="products"):
        BurgerKingScraper().parse(docs({"categories": {}}))


def test_normalize_groups_sizes_and_maps_categories() -> None:
    scraper = BurgerKingScraper()
    products = {p.slug: p for p in scraper.normalize(scraper.parse(docs()))}
    assert set(products) == {"hamburger", "coca-cola", "objet-sans-mot-cle"}

    coca = products["coca-cola"]
    assert coca.category is Category.BOISSON_FROIDE
    assert [v.label for v in coca.variants] == ["25 cl", "40 cl"]
    assert coca.variants[0].is_default
    assert coca.external_id is None
    assert coca.variants[1].attributes["external_id"] == "21"

    burger = products["hamburger"]
    assert burger.category is Category.BURGER
    assert burger.external_id == "10"
    assert burger.source_url == "https://www.burgerking.fr/produit/hamburger"
    variant = burger.variants[0]
    assert variant.size_code is SizeCode.NA and variant.label == "Standard"
    assert variant.serving_g == 106  # 100 * 266 / 250, estimated
    serving, hundred = variant.nutrition
    assert serving.basis is Basis.PER_SERVING and hundred.basis is Basis.PER_100G
    assert (serving.energy_kcal, serving.energy_kj, serving.sat_fat_g, serving.salt_g) == (
        266,
        1113,
        3.9,
        1.3,
    )
    assert serving.flags == {"derived": ["energy_kj"]}

    # No specific category, no keyword: the generic BK section decides.
    assert products["objet-sans-mot-cle"].category is Category.ACCOMPAGNEMENT


def test_fetch_reads_sitemap_then_one_catalog_page() -> None:
    import httpx

    from nutrifast_scrapers.http import PoliteHttpClient

    requested: list[str] = []
    site_docs = docs()

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /page/confirmation-reclamation")
        if request.url.path == "/sitemap.xml":
            return httpx.Response(
                200, content=site_docs[0].content, headers={"content-type": "application/xml"}
            )
        return httpx.Response(200, content=site_docs[1].content, headers={"content-type": "text/html"})

    client = PoliteHttpClient(transport=httpx.MockTransport(handler), sleep=lambda s: None)
    fetched = BurgerKingScraper().fetch(client)
    assert requested == ["/robots.txt", "/sitemap.xml", "/produit/hamburger"]
    assert len(BurgerKingScraper().parse(fetched)) == 4
