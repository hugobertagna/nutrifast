import pytest

from nutrifast_core.models import Basis, Category, NutritionField, SizeCode
from nutrifast_core.normalize.categories import categorize
from nutrifast_core.normalize.names import clean_name, normalize_for_match, slugify
from nutrifast_core.normalize.numbers import NumberParseError, ParsedNumber, parse_fr_number
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.units import kcal_from_kj, kj_from_kcal, salt_from_sodium
from nutrifast_core.normalize.variants import DEFAULT_LABEL, split_variant


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12,5", ParsedNumber(12.5)),
        ("12.5", ParsedNumber(12.5)),
        ("3 590", ParsedNumber(3590.0)),
        ("3 590", ParsedNumber(3590.0)),
        ("< 0,5", ParsedNumber(0.5, lt_bound=True)),
        ("<0.01", ParsedNumber(0.01, lt_bound=True)),
        ("≤ 1", ParsedNumber(1.0, lt_bound=True)),
        ("traces", ParsedNumber(0.0, trace=True)),
        ("266 kcal", ParsedNumber(266.0)),
        ("0.52 g", ParsedNumber(0.52)),
        ("6.6 g/100g", ParsedNumber(6.6)),
        ("12 g pour 100 ml", ParsedNumber(12.0)),
        ("-", ParsedNumber(None)),
        ("", ParsedNumber(None)),
        (None, ParsedNumber(None)),
        (7, ParsedNumber(7.0)),
    ],
)
def test_parse_fr_number(raw: str | float | None, expected: ParsedNumber) -> None:
    assert parse_fr_number(raw) == expected


@pytest.mark.parametrize("raw", ["abc", "1,2,3", "12 kcal 4", -1])
def test_parse_fr_number_rejects_garbage(raw: str | float) -> None:
    with pytest.raises(NumberParseError):
        parse_fr_number(raw)


def test_units() -> None:
    assert kj_from_kcal(266) == 1113
    assert kcal_from_kj(3590) == 858
    assert salt_from_sodium(0.52) == 1.3


def test_names() -> None:
    assert clean_name("  Big King®  XXL™ ") == "Big King XXL"
    assert clean_name("Cookie Duo Chocolat.") == "Cookie Duo Chocolat"
    assert clean_name("Quick’n Toast") == "Quick'n Toast"
    assert normalize_for_match("Crème Brûlée®") == "creme brulee"
    assert slugify("Qrunchy Doritos Bœuf'N Qrispy") == "qrunchy-doritos-b-uf-n-qrispy"
    assert slugify("Coca-Cola® Zéro Sucres") == "coca-cola-zero-sucres"


@pytest.mark.parametrize(
    ("raw", "base", "label", "size", "attrs"),
    [
        ("Coca-Cola® (40cl)", "Coca-Cola", "40 cl", SizeCode.NA, {"volume_cl": 40}),
        ("Bouteille PET Coca-Cola® 50CL", "Bouteille PET Coca-Cola", "50 cl", SizeCode.NA, {"volume_cl": 50}),
        ("Fizz Pumpkin Spice 35cl", "Fizz Pumpkin Spice", "35 cl", SizeCode.NA, {"volume_cl": 35}),
        ("Jus 200 ml", "Jus", "20 cl", SizeCode.NA, {"volume_cl": 20}),
        ("King Nuggets® (4)", "King Nuggets", "x4", SizeCode.NA, {"pieces": 4}),
        ("Onion rings (par 5)", "Onion rings", "x5", SizeCode.NA, {"pieces": 5}),
        ("Krispper Tenders x10", "Krispper Tenders", "x10", SizeCode.NA, {"pieces": 10}),
        ("Moyennes frites", "Frites", "Moyenne", SizeCode.M, {}),
        ("Petite Rustiques", "Rustiques", "Petite", SizeCode.S, {}),
        ("Grande Gaufrette Fries", "Gaufrette Fries", "Grande", SizeCode.L, {}),
        ("Whopper®", "Whopper", DEFAULT_LABEL, SizeCode.NA, {}),
    ],
)
def test_split_variant(raw: str, base: str, label: str, size: SizeCode, attrs: dict[str, int]) -> None:
    split = split_variant(raw)
    assert (split.base_name, split.label, split.size_code, split.attributes) == (base, label, size, attrs)


@pytest.mark.parametrize(
    ("name", "category"),
    [
        ("Whopper Cheese", Category.BURGER),
        ("Sauce Barbecue", Category.SAUCE),
        ("King Sundae Caramel", Category.GLACE),
        ("Thé Glacé Cerise", Category.BOISSON_FROIDE),
        ("Thé Earl Grey", Category.BOISSON_CHAUDE),
        ("Cappuccino", Category.BOISSON_CHAUDE),
        ("Coca-Cola Zéro", Category.BOISSON_FROIDE),
        ("King Nuggets", Category.POULET),
        ("Moyennes frites", Category.ACCOMPAGNEMENT),
        ("Wrap Chicken Louisiane", Category.SANDWICH_WRAP),
        ("Milkshake parfum Fraise", Category.DESSERT),
        ("Cookie Trois Choco", Category.DESSERT),
        ("Objet mystère", Category.AUTRE),
    ],
)
def test_categorize(name: str, category: Category) -> None:
    assert categorize(name) is category


def test_build_values_derives_kj_and_flags() -> None:
    values = build_values(
        Basis.PER_SERVING,
        {NutritionField.ENERGY_KCAL: "266", NutritionField.FAT_G: "<0.5", NutritionField.SUGARS_G: "traces"},
    )
    assert values.energy_kj == 1113
    assert values.fat_g == 0.5
    assert values.flags == {"lt_bound": ["fat_g"], "trace": ["sugars_g"], "derived": ["energy_kj"]}


def test_build_values_derives_kcal_and_salt() -> None:
    values = build_values(Basis.PER_100G, {NutritionField.ENERGY_KJ: "1 046"}, sodium_g="0,4")
    assert values.energy_kcal == 250
    assert values.salt_g == 1.0
    assert values.flags["derived"] == ["energy_kcal", "salt_g"]


def test_build_values_keeps_both_energies() -> None:
    values = build_values(
        Basis.PER_SERVING, {NutritionField.ENERGY_KCAL: "859", NutritionField.ENERGY_KJ: "3 590"}
    )
    assert (values.energy_kcal, values.energy_kj, values.flags) == (859, 3590, {})


def test_plausible_serving() -> None:
    from nutrifast_core.models import Basis, NutritionField
    from nutrifast_core.normalize.nutrition import build_values, implied_portion_g, plausible_serving

    hundred = build_values(Basis.PER_100G, {NutritionField.ENERGY_KCAL: "500"})
    bar = build_values(Basis.PER_SERVING, {NutritionField.ENERGY_KCAL: "225"})
    broken = build_values(Basis.PER_SERVING, {NutritionField.ENERGY_KCAL: "0"})
    assert implied_portion_g(bar, hundred) == 45
    assert plausible_serving(bar, hundred)
    assert not plausible_serving(broken, hundred)
    water = build_values(Basis.PER_100G, {NutritionField.ENERGY_KCAL: "0"})
    assert plausible_serving(broken, water)
