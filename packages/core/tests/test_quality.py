from nutrifast_core.models import (
    DEFAULT_PUBLISHED_FIELDS,
    Basis,
    NutritionField,
    NutritionValues,
    RunStatus,
    Severity,
)
from nutrifast_core.quality.product_rules import atwater_kcal, check_nutrition, has_error
from nutrifast_core.quality.run_rules import RunStats, decide_run_status

ALL = frozenset(NutritionField)


def rules(values: NutritionValues, published: frozenset[NutritionField] = ALL) -> dict[str, Severity]:
    return {i.rule: i.severity for i in check_nutrition(values, published)}


def hamburger(**overrides: float | None) -> NutritionValues:
    base: dict[str, float | None] = {
        "energy_kcal": 266,
        "energy_kj": 1113,
        "protein_g": 14,
        "carbs_g": 29,
        "sugars_g": 5.8,
        "fat_g": 10,
        "sat_fat_g": 3.9,
        "fiber_g": 1.9,
        "salt_g": 1.3,
    }
    base.update(overrides)
    return NutritionValues(basis=Basis.PER_SERVING, **base)


def test_consistent_product_has_no_issue() -> None:
    assert rules(hamburger()) == {}
    assert atwater_kcal(hamburger()) == 4 * 14 + 4 * 29 + 9 * 10 + 2 * 1.9


def test_core_fields_are_required_secondary_are_info() -> None:
    found = rules(hamburger(protein_g=None, sat_fat_g=None))
    assert found["required_missing"] is Severity.ERROR
    assert found["secondary_missing"] is Severity.INFO


def test_kcal_only_brand_requires_only_kcal() -> None:
    values = NutritionValues(basis=Basis.PER_SERVING, energy_kcal=350)
    assert not has_error(check_nutrition(values, frozenset({NutritionField.ENERGY_KCAL})))
    assert has_error(check_nutrition(values, DEFAULT_PUBLISHED_FIELDS))


def test_atwater_thresholds() -> None:
    assert rules(hamburger(energy_kcal=320, energy_kj=None))["atwater_mismatch"] is Severity.WARN
    assert rules(hamburger(energy_kcal=500, energy_kj=None))["atwater_mismatch"] is Severity.ERROR
    # Small values use the absolute tolerance (15 kcal): a zero drink is fine.
    drink = NutritionValues(basis=Basis.PER_SERVING, energy_kcal=2, protein_g=0, carbs_g=0.5, fat_g=0)
    assert "atwater_mismatch" not in rules(drink, DEFAULT_PUBLISHED_FIELDS)


def test_sub_components_cannot_exceed_parent() -> None:
    assert rules(hamburger(sugars_g=40))["sugars_over_carbs"] is Severity.ERROR
    assert rules(hamburger(sat_fat_g=11))["sat_fat_over_fat"] is Severity.ERROR


def test_per_100g_physical_bounds() -> None:
    values = NutritionValues(basis=Basis.PER_100G, energy_kcal=950, protein_g=40, carbs_g=40, fat_g=30)
    found = rules(values, DEFAULT_PUBLISHED_FIELDS)
    assert found["macros_over_100g"] is Severity.ERROR
    assert found["kcal_per_100g_too_high"] is Severity.ERROR


def test_kj_ratio_ignored_when_derived() -> None:
    assert rules(hamburger(energy_kj=2000))["kj_kcal_ratio"] is Severity.WARN
    derived = hamburger(energy_kj=2000).model_copy(update={"flags": {"derived": ["energy_kj"]}})
    assert "kj_kcal_ratio" not in rules(derived)


def test_run_status() -> None:
    ok = RunStats(n_parsed=100, n_rejected=2, n_changed=3, n_existing=98, previous_success_parsed=100)
    assert decide_run_status(ok) == (RunStatus.SUCCESS, None)
    assert decide_run_status(RunStats(0, 0, 0, 0, 100))[0] is RunStatus.FAILED
    assert decide_run_status(RunStats(60, 0, 0, 60, 100))[0] is RunStatus.SUSPECT
    assert decide_run_status(RunStats(100, 0, 30, 100, 100))[0] is RunStatus.SUSPECT
    assert decide_run_status(RunStats(100, 15, 0, 0, None))[0] is RunStatus.PARTIAL
    # First run: no history, everything new.
    assert decide_run_status(RunStats(100, 0, 0, 0, None))[0] is RunStatus.SUCCESS
