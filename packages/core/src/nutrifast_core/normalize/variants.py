"""Split a product name into a base name and a variant (size, volume, piece count)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from nutrifast_core.models import SizeCode
from nutrifast_core.normalize.names import clean_name

DEFAULT_LABEL = "Standard"

_VOLUME = re.compile(r"\s*\(?\s*(?P<n>\d+(?:[.,]\d+)?)\s*(?P<u>cl|ml)\s*\)?\s*$", re.IGNORECASE)
_COUNT_PAREN = re.compile(r"\s*\((?:par\s+)?(?P<n>\d+)\)\s*$", re.IGNORECASE)
_COUNT_X = re.compile(r"\s+[xX]\s?(?P<n>\d+)\s*$")
_SIZE_WORD = re.compile(r"^(?P<w>petites?|moyennes?|grandes?)\s+(?P<rest>.+)$", re.IGNORECASE)
_SIZE_CODES = {"petit": SizeCode.S, "moyen": SizeCode.M, "grand": SizeCode.L}
SIZE_LABELS = {SizeCode.S: "Petite", SizeCode.M: "Moyenne", SizeCode.L: "Grande"}


@dataclass(frozen=True, slots=True)
class VariantSplit:
    """Result of :func:`split_variant`."""

    base_name: str
    label: str = DEFAULT_LABEL
    size_code: SizeCode = SizeCode.NA
    attributes: dict[str, float | int | str] = field(default_factory=dict)


def _fmt(n: float) -> str:
    return str(int(n)) if n == int(n) else str(n).replace(".", ",")


def volume_variant(base: str, volume_cl: float) -> VariantSplit:
    """Build a variant for a drink volume expressed in centilitres."""
    vol: float | int = int(volume_cl) if volume_cl == int(volume_cl) else volume_cl
    return VariantSplit(base, f"{_fmt(volume_cl)} cl", attributes={"volume_cl": vol})


def split_variant(raw_name: str) -> VariantSplit:
    """Detect a trailing volume, piece count or leading size word.

    >>> split_variant("Coca-Cola® (40cl)").label
    '40 cl'
    >>> split_variant("King Nuggets® (4)").base_name
    'King Nuggets'
    >>> split_variant("Moyennes frites").label
    'Moyenne'
    """
    name = clean_name(raw_name)

    if m := _VOLUME.search(name):
        base = name[: m.start()].strip(" -")
        n = float(m["n"].replace(",", "."))
        if base:
            return volume_variant(base, n / 10 if m["u"].lower() == "ml" else n)

    for pattern in (_COUNT_PAREN, _COUNT_X):
        if m := pattern.search(name):
            base = name[: m.start()].strip(" -")
            if base:
                pieces = int(m["n"])
                return VariantSplit(base, f"x{pieces}", attributes={"pieces": pieces})

    if m := _SIZE_WORD.match(name):
        word = m["w"].lower()
        code = next(c for prefix, c in _SIZE_CODES.items() if word.startswith(prefix))
        rest = m["rest"].strip()
        return VariantSplit(rest[:1].upper() + rest[1:], SIZE_LABELS[code], code)

    return VariantSplit(name)
