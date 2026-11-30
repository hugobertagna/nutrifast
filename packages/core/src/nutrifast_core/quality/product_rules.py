"""Per-product quality rules (PLAN.md §8.1)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from nutrifast_core.models import (
    DEFAULT_PUBLISHED_FIELDS,
    Basis,
    NutritionField,
    NutritionValues,
    Severity,
)
from nutrifast_core.normalize.units import KJ_PER_KCAL

_TOLERANCE_G = 0.5


@dataclass(frozen=True, slots=True)
class QualityIssue:
    """A rule violation found on one nutrition row."""

    rule: str
    severity: Severity
    details: Mapping[str, object] = field(default_factory=dict)


def atwater_kcal(values: NutritionValues) -> float | None:
    """Energy computed from macros: 4 kcal/g protein and carbs, 9 kcal/g fat, 2 kcal/g fibre."""
    p, c, f = values.protein_g, values.carbs_g, values.fat_g
    if p is None or c is None or f is None:
        return None
    return 4 * p + 4 * c + 9 * f + 2 * (values.fiber_g or 0)


def check_nutrition(values: NutritionValues, published: frozenset[NutritionField]) -> list[QualityIssue]:
    """Run every product-level rule on one nutrition row and return the violations.

    ``published`` is the brand's ``published_fields``. Core fields (kcal, protein, carbs, fat)
    among them are required (error when missing); other published fields are secondary (info).
    """
    issues: list[QualityIssue] = []

    required = published & DEFAULT_PUBLISHED_FIELDS or published
    missing = values.missing(required)
    if missing:
        issues.append(QualityIssue("required_missing", Severity.ERROR, {"fields": sorted(missing)}))
    secondary = values.missing(published - required)
    if secondary:
        issues.append(QualityIssue("secondary_missing", Severity.INFO, {"fields": sorted(secondary)}))

    kcal = values.energy_kcal
    if values.basis is Basis.PER_100G:
        macros = [values.protein_g, values.carbs_g, values.fat_g]
        if all(m is not None for m in macros) and sum(m or 0 for m in macros) > 100 + _TOLERANCE_G:
            issues.append(
                QualityIssue("macros_over_100g", Severity.ERROR, {"sum": sum(m or 0 for m in macros)})
            )
        if kcal is not None and kcal > 900:
            issues.append(QualityIssue("kcal_per_100g_too_high", Severity.ERROR, {"kcal": kcal}))
    else:
        if kcal is not None and kcal > 2500:
            issues.append(QualityIssue("kcal_per_serving_high", Severity.WARN, {"kcal": kcal}))
        if values.salt_g is not None and values.salt_g > 10:
            issues.append(QualityIssue("salt_per_serving_high", Severity.WARN, {"salt_g": values.salt_g}))

    if (
        values.sugars_g is not None
        and values.carbs_g is not None
        and values.sugars_g > values.carbs_g + _TOLERANCE_G
    ):
        issues.append(
            QualityIssue(
                "sugars_over_carbs",
                Severity.ERROR,
                {"sugars_g": values.sugars_g, "carbs_g": values.carbs_g},
            )
        )
    if (
        values.sat_fat_g is not None
        and values.fat_g is not None
        and values.sat_fat_g > values.fat_g + _TOLERANCE_G
    ):
        issues.append(
            QualityIssue(
                "sat_fat_over_fat",
                Severity.ERROR,
                {"sat_fat_g": values.sat_fat_g, "fat_g": values.fat_g},
            )
        )

    computed = atwater_kcal(values)
    if kcal is not None and computed is not None:
        diff = abs(kcal - computed)
        details = {"kcal": kcal, "computed": round(computed, 1), "diff": round(diff, 1)}
        if diff > max(0.30 * kcal, 30):
            issues.append(QualityIssue("atwater_mismatch", Severity.ERROR, details))
        elif diff > max(0.15 * kcal, 15):
            issues.append(QualityIssue("atwater_mismatch", Severity.WARN, details))

    derived = set(values.flags.get("derived", []))
    kj = values.energy_kj
    if (
        kcal is not None
        and kj is not None
        and kcal >= 5
        and not {NutritionField.ENERGY_KJ.value, NutritionField.ENERGY_KCAL.value} & derived
        and abs(kj / kcal - KJ_PER_KCAL) / KJ_PER_KCAL > 0.03
    ):
        issues.append(QualityIssue("kj_kcal_ratio", Severity.WARN, {"kcal": kcal, "kj": kj}))

    return issues


def has_error(issues: list[QualityIssue]) -> bool:
    """Whether any issue blocks publication."""
    return any(i.severity is Severity.ERROR for i in issues)
