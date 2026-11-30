"""Unit conversions (PLAN.md §6.1)."""

from __future__ import annotations

KJ_PER_KCAL = 4.184
SALT_PER_SODIUM = 2.5


def kj_from_kcal(kcal: float) -> float:
    """Convert kilocalories to kilojoules, rounded to the unit."""
    return float(round(kcal * KJ_PER_KCAL))


def kcal_from_kj(kj: float) -> float:
    """Convert kilojoules to kilocalories, rounded to the unit."""
    return float(round(kj / KJ_PER_KCAL))


def salt_from_sodium(sodium_g: float) -> float:
    """Convert sodium (g) to salt (g) as required by the EU INCO regulation."""
    return round(sodium_g * SALT_PER_SODIUM, 2)
