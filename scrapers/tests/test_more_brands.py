"""Parsers of the brands added for the "top 50" (synthetic inputs, no network)."""

import json
from datetime import UTC, datetime

from nutrifast_core.models import NutritionField
from nutrifast_scrapers.brands import (
    five_guys,
    la_mie_caline,
    otacos,
    paul,
    pokawa,
    pomme_de_pain,
    pret_a_manger,
)
from nutrifast_scrapers.labels import energy_field, field_for


def test_labels_map_french_and_english() -> None:
    assert field_for("Dont Acides Gras Saturés") is NutritionField.SAT_FAT_G
    assert field_for("of which SFA") is NutritionField.SAT_FAT_G
    assert field_for("Dont sucres") is NutritionField.SUGARS_G
    assert field_for("Matière grasses") is NutritionField.FAT_G
    assert field_for("Fats") is NutritionField.FAT_G
    assert field_for("Energy (kJ)") is NutritionField.ENERGY_KJ
    assert field_for("Valeurs énergétiques") is NutritionField.ENERGY_KCAL
    assert field_for("Sodium") is None
    assert energy_field("803kj", NutritionField.ENERGY_KCAL) is NutritionField.ENERGY_KJ


def test_five_guys_lines() -> None:
    lines = [
        "BURGERS",
        "Hamburger 2781 666 39 16 35 6,8 3,4 42 1,14 1312 314 19 7,5 17 3,2 1,6 20 0,54",
        "Wrap Salade",
        "Steak haché, tomates, cornichons,",
        "1030 246 14 6 5 3.7 1.8 24 0.76 393 94 5.4 2.3 1.9 1.4 0.7 9.1 0.29",
        "Frites - cuites dans l'huile d'arachide",
        "Petite 2741 659 39 5.4 70 1.0 6.3 10 1.1 1128 271 16 2.2 29 0 2.6 4.1 0.43",
    ]
    records = five_guys.parse_lines(lines)
    assert [(r["name"], r["section"]) for r in records] == [
        ("Hamburger", "burgers"),
        ("Wrap Salade", "burgers"),
        ("Petite", "frites"),
    ]
    assert records[0]["per_serving"][1] == "666" and records[0]["per_100g"][1] == "314"


def test_pokawa_menu() -> None:
    html = (
        "<div><h3>Poké Saumon</h3><p>Base au choix, saumon, avocat.</p>"
        "<p>662</p><p>CALORIES</p><p>25g</p><p>PROTÉINES</p><p>22g</p><p>lipides</p><p>88g</p><p>glucides</p>"
        "<h3>Poké Thon</h3><p>Base au choix, thon.</p>"
        "<p>617</p><p>CALORIES</p><p>29g</p><p>PROTÉINES</p><p>15g</p><p>lipides</p><p>90g</p><p>glucides</p></div>"
    )
    records = pokawa.parse_menu(html)
    assert [r["name"] for r in records] == ["Poké Saumon", "Poké Thon"]
    assert records[0]["values"] == {"energy_kcal": "662", "protein_g": "25", "fat_g": "22", "carbs_g": "88"}


def test_paul_page() -> None:
    html = (
        '<div class="page-title-wrapper"><h2>Sandwich</h2><h1><span class="base">Le sandwich mixte</span></h1></div>'
        "<table><thead><tr><th>Pour</th><th>100.00 g</th><th>Par portion</th></tr></thead>"
        "<table><tbody><tr><td>Valeurs énergétiques</td><td>290.72 kcal</td><td>610.51 kcal</td></tr>"
        "<tr><td>Protéines</td><td>11.87 g</td><td>24.93 g</td></tr></tbody></table></table>"
    )
    record = paul.parse_page(html)
    assert record is not None
    assert record["name"] == "Le sandwich mixte" and record["family"] == "Sandwich"
    assert record["per_100g"] == {"energy_kcal": "290.72 kcal", "protein_g": "11.87 g"}
    assert record["per_serving"]["energy_kcal"] == "610.51 kcal"


def test_pomme_de_pain_split_cells() -> None:
    html = (
        '<h1>Comté</h1><figure class="nutrition-table"><table><thead><tr><th></th>'
        "<th>Pour 100 g</th><th>Par produit</th></tr></thead><tbody>"
        "<tr><td><strong>Matières grasses<br/> dont acides gras saturés</strong></td>"
        "<td>9,9 g<br/> 6,4 g</td><td>18,8 g<br/> 12,2 g</td></tr></tbody></table></figure>"
    )
    record = pomme_de_pain.parse_page(html)
    assert record is not None
    assert record["per_100g"] == {"fat_g": "9,9 g", "sat_fat_g": "6,4 g"}
    assert record["per_serving"] == {"fat_g": "18,8 g", "sat_fat_g": "12,2 g"}


def test_la_mie_caline_page_and_portion() -> None:
    html = (
        "<h1>SANDWICH JAMBON</h1><table>"
        '<tr class="jet-dynamic-table__row"><td class="jet-dynamic-table__col--nom">Énergie (kj)</td>'
        '<td class="jet-dynamic-table__col--valeur">803kj</td></tr>'
        '<tr class="jet-dynamic-table__row"><td class="jet-dynamic-table__col--nom">Énergie (kcal)</td>'
        '<td class="jet-dynamic-table__col--valeur">192kcal</td></tr></table><div>Poids net : 346 g</div>'
    )
    record = la_mie_caline.parse_page(html)
    assert record is not None
    assert record["per_100g"] == {"energy_kj": "803kj", "energy_kcal": "192kcal"}
    assert record["weight"] == "346"
    assert la_mie_caline.title_case(record["name"]) == "Sandwich jambon"
    empty = (
        '<h1>CROISSANT</h1><table><tr class="jet-dynamic-table__row">'
        '<td class="jet-dynamic-table__col--nom">Énergie (kcal)</td>'
        '<td class="jet-dynamic-table__col--valeur"> </td></tr>'
        '<tr class="jet-dynamic-table__row"><td class="jet-dynamic-table__col--nom">Sucres</td>'
        '<td class="jet-dynamic-table__col--valeur">0,0g</td></tr></table>'
    )
    assert la_mie_caline.parse_page(empty) is None


def test_pret_product_next_data() -> None:
    data = {
        "props": {
            "pageProps": {
                "product": {
                    "sku": "FR1",
                    "name": "Sandwich Saumon",
                    "image": {"src": "//images.example/x.jpg"},
                    "nutritionalData": [
                        {
                            "Energy (KCal)": {"perServing": "384", "per100g": "240"},
                            "Sodium": {"perServing": "1", "per100g": "1"},
                        }
                    ],
                }
            }
        }
    }
    html = f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'
    record = pret_a_manger.parse_product(html)
    assert record is not None
    assert record["per_serving"] == {"energy_kcal": "384"} and record["per_100g"] == {"energy_kcal": "240"}
    assert record["image"] == "https://images.example/x.jpg"
    assert pret_a_manger.product_paths('<a href="/fr-FR/products/FR1/sandwich-saumon">') == [
        "/fr-FR/products/FR1/sandwich-saumon"
    ]


def test_otacos_title_case() -> None:
    assert otacos.title_case("SAUCE FROMAGE BLANC & HERBES") == "Sauce fromage blanc & herbes"
    assert otacos.title_case("TORTILLA 30 CM") == "Tortilla 30 cm"


def test_get_all_skips_missing_pages() -> None:
    from typing import Any, cast

    import pytest

    from nutrifast_scrapers.base import get_scraper
    from nutrifast_scrapers.http import BlockedError, NotFoundError, PoliteHttpClient, RawDocument

    class Stub:
        def get(self, url: str, *, allowed_hosts: Any) -> RawDocument:
            if url.endswith("gone"):
                raise NotFoundError(url)
            if url.endswith("blocked"):
                raise BlockedError(url)
            return RawDocument(
                url=url, status=200, content_type="text/html", content=b"", fetched_at=datetime.now(UTC)
            )

    scraper = get_scraper("paul")
    client = cast(PoliteHttpClient, Stub())
    docs = scraper.get_all(client, ["https://www.paul.fr/a", "https://www.paul.fr/gone"])
    assert [d.url for d in docs] == ["https://www.paul.fr/a"]
    with pytest.raises(BlockedError):
        scraper.get_all(client, ["https://www.paul.fr/blocked"])
