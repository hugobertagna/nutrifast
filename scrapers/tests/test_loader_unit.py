from decimal import Decimal

from nutrifast_core.models import Basis, NutritionValues
from nutrifast_scrapers.loader import _as_stored, _same_values


def test_values_compared_at_stored_precision() -> None:
    # Brands sometimes publish more decimals than the columns keep (numeric(7,1) for energy).
    assert _as_stored("energy_kcal", 419.45) == Decimal("419.5")
    assert _as_stored("salt_g", 0.645) == Decimal("0.65")
    assert _as_stored("protein_g", None) is None

    stored = {
        "energy_kcal": Decimal("419.5"),
        "energy_kj": Decimal("1755.0"),
        "protein_g": Decimal("20.00"),
        "carbs_g": Decimal("30.00"),
        "sugars_g": None,
        "fat_g": Decimal("22.00"),
        "sat_fat_g": None,
        "fiber_g": None,
        "salt_g": Decimal("0.65"),
        "flags": {"derived": ["energy_kj"]},
    }
    fresh = NutritionValues(
        basis=Basis.PER_SERVING,
        energy_kcal=419.45,
        energy_kj=1755,
        protein_g=20,
        carbs_g=30,
        fat_g=22,
        salt_g=0.645,
        flags={"derived": ["energy_kj"]},
    )
    assert _same_values(stored, fresh)
    assert not _same_values(stored, fresh.model_copy(update={"protein_g": 21}))
    assert not _same_values(stored, fresh.model_copy(update={"flags": {}}))
