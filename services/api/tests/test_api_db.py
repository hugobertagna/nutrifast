"""API endpoints against a real PostgreSQL (``pytest -m db``).

A throw-away brand is inserted with known products, then removed. Every query filters on it so
the tests do not depend on whatever else the database contains.
"""

from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from nutrifast_api.main import create_app
from nutrifast_api.settings import Settings

pytestmark = pytest.mark.db

BRAND = f"api-test-{uuid4().hex[:8]}"
HIDDEN_BRAND = f"{BRAND}-hidden"

# name, category, [(label, size, is_default, kcal, protein, carbs, fat, sugars, salt)]
CATALOG: list[tuple[str, str, list[tuple[str, str, bool, float, float, float, float, float, float]]]] = [
    ("Hamburger", "burger", [("Standard", "NA", True, 266, 14, 29, 10, 5.8, 1.3)]),
    ("Big Poulet", "burger", [("Standard", "NA", True, 520, 32, 45, 22, 6.0, 2.4)]),
    (
        "Frites",
        "accompagnement",
        [
            ("Petite", "S", False, 230, 3, 30, 11, 0.3, 0.4),
            ("Moyenne", "M", True, 330, 4, 42, 16, 0.4, 0.6),
            ("Grande", "L", False, 430, 5, 55, 21, 0.5, 0.8),
        ],
    ),
    ("Coca Zéro", "boisson_froide", [("40 cl", "NA", True, 1, 0, 0, 0, 0, 0.02)]),
    ("Crème Brûlée", "dessert", [("Standard", "NA", True, 300, 5, 35, 15, 30, 0.2)]),
]


def _insert(conn: psycopg.Connection[Any], slug: str, legal_status: str) -> dict[str, Any]:
    brand = conn.execute(
        "insert into public.brands (slug, name, website, source_kind, legal_status) "
        "values (%s, %s, 'https://api.test', 'html', %s) returning id",
        (slug, slug.title(), legal_status),
    ).fetchone()
    assert brand is not None
    ids: dict[str, Any] = {"brand": brand["id"]}
    for name, category, variants in CATALOG:
        product = conn.execute(
            "insert into public.products (brand_id, slug, name, name_normalized, category, source_url) "
            "values (%s, %s, %s, %s, %s, 'https://api.test/p') returning id",
            (brand["id"], name.lower().replace(" ", "-"), name, name.lower(), category),
        ).fetchone()
        assert product is not None
        ids[name] = product["id"]
        for label, size, default, kcal, protein, carbs, fat, sugars, salt in variants:
            variant = conn.execute(
                "insert into public.product_variants (product_id, label, size_code, is_default) "
                "values (%s, %s, %s, %s) returning id",
                (product["id"], label, size, default),
            ).fetchone()
            assert variant is not None
            for basis, factor in (("per_serving", 1.0), ("per_100g", 0.5)):
                conn.execute(
                    "insert into public.nutrition_facts (variant_id, basis, energy_kcal, protein_g, carbs_g, "
                    "fat_g, sugars_g, salt_g, source_url, valid_from) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s, 'https://api.test/src', now() - interval '1 day')",
                    (
                        variant["id"],
                        basis,
                        kcal * factor,
                        protein * factor,
                        carbs * factor,
                        fat * factor,
                        sugars * factor,
                        salt * factor,
                    ),
                )
    return ids


@pytest.fixture(scope="module")
def data() -> Iterator[dict[str, Any]]:
    settings = Settings()
    try:
        conn = psycopg.connect(settings.database_url, row_factory=dict_row, autocommit=True)
    except psycopg.OperationalError as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"database unavailable: {exc}")
    ids = _insert(conn, BRAND, "go")
    _insert(conn, HIDDEN_BRAND, "go_reserve")
    # One past value for the history endpoint.
    conn.execute(
        """
        insert into public.nutrition_facts (variant_id, basis, energy_kcal, source_url, valid_from, valid_to)
        select v.id, 'per_serving', 250, 'https://api.test/old', now() - interval '30 days', now() - interval '1 day'
        from public.product_variants v where v.product_id = %s
        """,
        (ids["Hamburger"],),
    )
    yield ids
    conn.execute("delete from public.brands where slug in (%s, %s)", (BRAND, HIDDEN_BRAND))
    conn.close()


@pytest.fixture(scope="module")
def client(data: dict[str, Any]) -> Iterator[TestClient]:
    settings = Settings(hidden_legal_statuses=["go_reserve"], rate_limit_per_minute=0)
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def names(response: Any) -> list[str]:
    return [f"{i['product_name']}/{i['variant_label']}" for i in response.json()["items"]]


def test_brands_lists_visible_brands_only(client: TestClient) -> None:
    brands = {b["slug"]: b for b in client.get("/brands").json()}
    assert BRAND in brands and HIDDEN_BRAND not in brands
    assert brands[BRAND]["product_count"] == len(CATALOG)
    assert brands[BRAND]["is_stale"] is True  # no published run yet


def test_search_is_accent_and_typo_tolerant(client: TestClient) -> None:
    assert names(client.get("/search", params={"q": "creme brulee", "brand": BRAND})) == [
        "Crème Brûlée/Standard"
    ]
    assert names(client.get("/search", params={"q": "hamburgr", "brand": BRAND}))[0] == "Hamburger/Standard"
    assert client.get("/search", params={"q": "zzzz", "brand": BRAND}).json()["total"] == 0


def test_filters_and_sorts(client: TestClient) -> None:
    under_300 = client.get("/search", params={"brand": BRAND, "max_kcal": 300, "sort": "kcal_asc"})
    assert names(under_300) == [
        "Coca Zéro/40 cl",
        "Frites/Petite",
        "Hamburger/Standard",
        "Crème Brûlée/Standard",
    ]
    band = client.get(
        "/search", params={"brand": BRAND, "min_kcal": 250, "max_kcal": 300, "sort": "kcal_asc"}
    )
    assert names(band) == ["Hamburger/Standard", "Crème Brûlée/Standard"]
    protein = client.get(
        "/search", params={"brand": BRAND, "min_protein_pct": 20, "sort": "protein_ratio_desc"}
    ).json()["items"]
    assert [i["product_name"] for i in protein] == ["Big Poulet", "Hamburger"]
    assert protein[0]["protein_pct"] == round(400 * 32 / 520, 1)
    low_sugar = names(
        client.get("/search", params={"brand": BRAND, "max_sugars_g": 1, "category": "accompagnement"})
    )
    assert low_sugar == ["Frites/Grande", "Frites/Moyenne", "Frites/Petite"]
    per100 = client.get("/search", params={"brand": BRAND, "basis": "per_100g", "q": "hamburger"}).json()
    assert per100["items"][0]["nutrition"]["energy_kcal"] == 133.0


def test_default_only_and_pagination(client: TestClient) -> None:
    first = client.get("/brands/" + BRAND + "/products", params={"limit": 2}).json()
    assert first["total"] == len(CATALOG)
    assert [i["product_name"] for i in first["items"]] == ["Big Poulet", "Coca Zéro"]
    second = client.get(
        "/brands/" + BRAND + "/products", params={"limit": 2, "cursor": first["next_cursor"]}
    ).json()
    assert [i["product_name"] for i in second["items"]] == ["Crème Brûlée", "Frites"]
    assert second["items"][1]["variant_label"] == "Moyenne"  # default variant
    third = client.get(
        "/brands/" + BRAND + "/products", params={"limit": 2, "cursor": second["next_cursor"]}
    ).json()
    assert third["next_cursor"] is None and len(third["items"]) == 1


def test_product_sheet_and_history(client: TestClient, data: dict[str, Any]) -> None:
    sheet = client.get(f"/products/{data['Frites']}").json()
    assert sheet["brand"]["slug"] == BRAND
    assert [v["label"] for v in sheet["variants"]] == ["Moyenne", "Grande", "Petite"]
    assert {n["basis"] for n in sheet["variants"][0]["nutrition"]} == {"per_serving", "per_100g"}
    assert sheet["source"]["url"] == "https://api.test/src"
    assert "Valeurs indicatives" in sheet["disclaimer"]

    history = client.get(f"/products/{data['Hamburger']}/history").json()
    serving = [h for h in history if h["nutrition"]["basis"] == "per_serving"]
    assert [h["nutrition"]["energy_kcal"] for h in serving] == [266.0, 250.0]
    assert serving[0]["valid_to"] is None and serving[1]["valid_to"] is not None


def test_hidden_brand_is_not_reachable(client: TestClient) -> None:
    assert client.get(f"/brands/{HIDDEN_BRAND}/products").status_code == 404
    assert client.get("/search", params={"brand": HIDDEN_BRAND}).json()["total"] == 0


def test_errors(client: TestClient) -> None:
    assert client.get("/products/00000000-0000-0000-0000-000000000000").status_code == 404
    assert client.get("/products/not-a-uuid").status_code == 422
    assert client.get("/search", params={"cursor": "zz"}).status_code == 400
    assert client.get("/search", params={"limit": 1000}).status_code == 422
    assert client.get("/search", params={"sort": "drop table"}).status_code == 422


def test_freshness_and_categories(client: TestClient) -> None:
    freshness = client.get("/meta/freshness").json()
    assert freshness["stale_after_days"] == 21 and "Valeurs indicatives" in freshness["disclaimer"]
    categories = {
        c["category"]: c["product_count"] for c in client.get("/categories", params={"brand": BRAND}).json()
    }
    assert categories == {"burger": 2, "accompagnement": 1, "boisson_froide": 1, "dessert": 1}


def test_api_cannot_write(client: TestClient) -> None:
    # The pool's connections are read-only at session level.
    app = client.app
    with (
        app.state.pool.connection() as conn,  # type: ignore[attr-defined]
        pytest.raises(psycopg.errors.ReadOnlySqlTransaction),
    ):
        conn.execute("delete from public.brands where slug = %s", (BRAND,))
