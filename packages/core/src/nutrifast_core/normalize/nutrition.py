"""Build :class:`NutritionValues` from raw brand values, with derivations and flags."""

from __future__ import annotations

from collections.abc import Mapping

from nutrifast_core.models import Basis, NutritionField, NutritionValues
from nutrifast_core.normalize.numbers import parse_fr_number
from nutrifast_core.normalize.units import kcal_from_kj, kj_from_kcal, salt_from_sodium

RawValue = str | float | None


def build_values(
    basis: Basis,
    raw: Mapping[NutritionField, RawValue],
    *,
    sodium_g: RawValue = None,
) -> NutritionValues:
    """Parse raw values and derive what the source omits.

    - ``energy_kj`` is derived from ``energy_kcal`` (and the reverse) when only one is given.
    - ``salt_g`` is derived from ``sodium_g`` when the source gives sodium only.

    Derived fields are listed in ``flags["derived"]``; ``"< x"`` values in ``flags["lt_bound"]``
    and ``"traces"`` in ``flags["trace"]``.

    Raises:
        NumberParseError: when a raw value is not a number nor a known placeholder.

    """
    values: dict[str, float | None] = {}
    flags: dict[str, list[str]] = {}

    def flag(name: str, field: str) -> None:
        flags.setdefault(name, []).append(field)

    for field, raw_value in raw.items():
        parsed = parse_fr_number(raw_value)
        values[field.value] = parsed.value
        if parsed.lt_bound:
            flag("lt_bound", field.value)
        if parsed.trace:
            flag("trace", field.value)

    kcal = values.get(NutritionField.ENERGY_KCAL.value)
    kj = values.get(NutritionField.ENERGY_KJ.value)
    if kcal is not None and kj is None:
        values[NutritionField.ENERGY_KJ.value] = kj_from_kcal(kcal)
        flag("derived", NutritionField.ENERGY_KJ.value)
    elif kj is not None and kcal is None:
        values[NutritionField.ENERGY_KCAL.value] = kcal_from_kj(kj)
        flag("derived", NutritionField.ENERGY_KCAL.value)

    if values.get(NutritionField.SALT_G.value) is None and sodium_g is not None:
        sodium = parse_fr_number(sodium_g).value
        if sodium is not None:
            values[NutritionField.SALT_G.value] = salt_from_sodium(sodium)
            flag("derived", NutritionField.SALT_G.value)

    return NutritionValues(basis=basis, flags=flags, **values)
