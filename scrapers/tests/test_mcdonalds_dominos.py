"""Pure helpers of the McDonald's brochure and Domino's parsers (no network, no PDF)."""

import json

import pytest

from nutrifast_core.models import SizeCode
from nutrifast_scrapers.brands import dominos, mcdonalds


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("BIG MAC™", "Big Mac"),
        ("McCHICKEN™", "McChicken"),
        ("CBO™", "CBO"),
        ("FILET-O-FISH™", "Filet-O-Fish"),
        ("LE P’TIT WRAP RANCH", "Le P'tit Wrap Ranch"),
        ("JUS D’ORANGE MCCAFÉ", "Jus d'orange McCafé"),
        ("EAU BY McDO® PLATE OU PÉTILLANTE", "Eau by McDo Plate ou Pétillante"),
        ("McFLURRY™ M&M’S®", "McFlurry M&M'S"),
    ],
)
def test_display_name(raw: str, expected: str) -> None:
    assert mcdonalds.display_name(raw) == expected


def test_variants_from_pieces_and_portions() -> None:
    nuggets = mcdonalds._split("Chicken McNuggets 6 nuggets")
    assert (nuggets.base_name, nuggets.label, nuggets.attributes) == (
        "Chicken McNuggets",
        "x6",
        {"pieces": 6},
    )
    fries = mcdonalds._split("Frite Moyenne Portion")
    assert (fries.base_name, fries.label, fries.size_code) == ("Frites", "Moyenne", SizeCode.M)
    drink = mcdonalds._split("Coca-Cola (40 cL)")
    assert (drink.base_name, drink.label) == ("Coca-Cola", "40 cl")


def test_footnote_numbers_are_dropped_but_counts_kept() -> None:
    assert mcdonalds._strip_footnotes("SUNDAE 1 NAPPAGE AU CARAMEL") == "SUNDAE NAPPAGE AU CARAMEL"
    assert mcdonalds._strip_footnotes("BIG TASTY™ 2 STEAKS HACHÉS") == "BIG TASTY™ 2 STEAKS HACHÉS"
    assert mcdonalds._strip_footnotes("CHICKEN McNUGGETS™ 4 nuggets") == "CHICKEN McNUGGETS™ 4 nuggets"


def test_values_follow_row_positions_not_printed_units() -> None:
    rows = [304, 320, 337, 355, 373, 389, 406, 422, 439]
    # The brochure printed "3921 kcal" on the kJ row and "940 g" on the kcal row; salt is missing.
    cells = [
        (304, "3921", "kcal"),
        (320, "940", "g"),
        (337, "58", "g"),
        (355, "21", "g"),
        (373, "44", "g"),
        (389, "11", "g"),
        (406, "3,0", "g"),
        (422, "59", "g"),
    ]
    values = mcdonalds._values(cells, rows)
    assert values is not None
    assert values[mcdonalds.NutritionField.ENERGY_KJ] == "3921"
    assert values[mcdonalds.NutritionField.ENERGY_KCAL] == "940"
    assert values[mcdonalds.NutritionField.PROTEIN_G] == "59"
    assert mcdonalds.NutritionField.SALT_G not in values


def test_dominos_variants_and_labels() -> None:
    macros = json.dumps({"Fat": "11 g", "Protein": "12 g", "Salt": "1,2 g"}).replace('"', "&quot;")
    page = (
        f"<a onclick=\"changeSize('Medium : 28cm Classique', '265 kcal', '1110 kj', {macros}, '100g', 'Gluten');\">M</a>"
        f"<a onclick=\"changeSize('Large : 33 cm Pâte Fine', '268 kcal', '1121 kj', {macros}, '100g', 'Gluten');\">L</a>"
        f"<a onclick=\"changeSize('Medium : 28cm Classique', '265 kcal', '1110 kj', {macros}, '100g', 'Gluten');\">M</a>"
    )
    variants = dominos.parse_variants(page)
    assert [v["label"] for v in variants] == ["Medium : 28cm Classique", "Large : 33 cm Pâte Fine"]
    split = dominos.split_label("Large : 33 cm Pâte Fine")
    assert (split.label, split.size_code, split.attributes) == (
        "Large 33 cm · Pâte Fine",
        SizeCode.L,
        {"diametre_cm": 33, "pate": "Pâte Fine"},
    )


def test_dominos_sitemap_keeps_menu_sections_only() -> None:
    xml = (
        "<loc>https://www.dominos.fr/la-carte-pizza/reine-prei</loc>"
        "<loc>https://www.dominos.fr/la-carte-lespromos/offre-1</loc>"
        "<loc>https://www.dominos.fr/la-carte-drinks/coca-cola-33cl</loc>"
        "<loc>https://www.dominos.fr/la-carte/</loc>"
    )
    assert dominos.product_urls(xml) == [
        ("https://www.dominos.fr/la-carte-pizza/reine-prei", "la-carte-pizza"),
        ("https://www.dominos.fr/la-carte-drinks/coca-cola-33cl", "la-carte-drinks"),
    ]
