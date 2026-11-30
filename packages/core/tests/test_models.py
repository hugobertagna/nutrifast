import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from nutrifast_core.models import (
    DEFAULT_PUBLISHED_FIELDS,
    Basis,
    Category,
    LegalStatus,
    NutritionField,
    NutritionValues,
    ProductKind,
    RunStatus,
    RunTrigger,
    Severity,
    SizeCode,
    SourceKind,
)

MIGRATIONS = Path(__file__).resolve().parents[3] / "supabase" / "migrations"


def _check_values(constraint: str) -> set[str]:
    """Extract the allowed values of a named CHECK ... IN (...) constraint from the migrations."""
    sql = "\n".join(p.read_text(encoding="utf-8") for p in sorted(MIGRATIONS.glob("*.sql")))
    match = re.search(
        rf"constraint\s+{constraint}\s+check\s*\(\s*\w+\s+in\s*\(([^)]*)\)", sql, re.IGNORECASE
    )
    assert match, f"constraint {constraint} not found in migrations"
    return set(re.findall(r"'([^']+)'", match.group(1)))


@pytest.mark.parametrize(
    ("enum", "constraint"),
    [
        (Category, "products_category_check"),
        (ProductKind, "products_kind_check"),
        (SizeCode, "product_variants_size_code_check"),
        (Basis, "nutrition_facts_basis_check"),
        (SourceKind, "brands_source_kind_check"),
        (LegalStatus, "brands_legal_status_check"),
        (RunStatus, "scrape_runs_status_check"),
        (RunTrigger, "scrape_runs_trigger_check"),
        (Severity, "quality_issues_severity_check"),
    ],
)
def test_enums_match_database_constraints(enum: type, constraint: str) -> None:
    assert {m.value for m in enum} == _check_values(constraint)


def test_nutrition_fields_match_columns() -> None:
    assert {f.value for f in NutritionField} <= set(NutritionValues.model_fields)


def test_negative_values_are_rejected() -> None:
    with pytest.raises(ValidationError):
        NutritionValues(basis=Basis.PER_SERVING, energy_kcal=-1)


def test_missing_reports_only_required_fields() -> None:
    values = NutritionValues(basis=Basis.PER_SERVING, energy_kcal=350)
    assert values.missing(DEFAULT_PUBLISHED_FIELDS) == {
        NutritionField.PROTEIN_G,
        NutritionField.CARBS_G,
        NutritionField.FAT_G,
    }
    assert values.missing(frozenset({NutritionField.ENERGY_KCAL})) == set()
