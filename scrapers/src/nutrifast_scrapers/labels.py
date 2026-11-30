"""Map nutrition-table labels (French or English) to fields, shared by HTML scrapers."""

from __future__ import annotations

import re

from nutrifast_core.models import NutritionField
from nutrifast_core.normalize.names import normalize_for_match

# Order matters: sub-nutrients ("dont sucres", "of which saturates") before their parents.
_RULES: list[tuple[re.Pattern[str], NutritionField | None]] = [
    (re.compile(p), f)
    for p, f in [
        (r"\bsodium\b", None),
        (r"satur|\bsfa\b|\bags\b", NutritionField.SAT_FAT_G),
        (r"\bsucres?\b|\bsugars?\b", NutritionField.SUGARS_G),
        (r"\bfibres?\b|\bfibers?\b|\bfibre\b", NutritionField.FIBER_G),
        (r"\bprot", NutritionField.PROTEIN_G),
        (r"\bsel\b|\bsalt\b", NutritionField.SALT_G),
        (r"\bglucides?\b|\bcarb", NutritionField.CARBS_G),
        (r"\bgrass|\blipides?\b|\bfats?\b", NutritionField.FAT_G),
        (r"\bkj\b|kilojoule", NutritionField.ENERGY_KJ),
        (r"\bkcal\b|\bcalor|\benerg", NutritionField.ENERGY_KCAL),
    ]
]


def field_for(label: str) -> NutritionField | None:
    """Field for a table label, or ``None`` (sodium, unknown rows)."""
    key = normalize_for_match(label)
    for pattern, field in _RULES:
        if pattern.search(key):
            return field
    return None


def energy_field(value: str, label_field: NutritionField) -> NutritionField:
    """Disambiguate energy cells by their unit (``"803kj"`` vs ``"192kcal"``)."""
    text = value.lower().replace(" ", "")
    if label_field in (NutritionField.ENERGY_KJ, NutritionField.ENERGY_KCAL):
        if text.endswith("kj"):
            return NutritionField.ENERGY_KJ
        if text.endswith("kcal"):
            return NutritionField.ENERGY_KCAL
    return label_field
