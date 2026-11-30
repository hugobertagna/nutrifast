"""Parsing of numbers as printed by French brands: ``"12,5"``, ``"< 0,5"``, ``"1 234"``, ``"traces"``."""

from __future__ import annotations

import re
from dataclasses import dataclass

_MISSING = {"", "-", "–", "—", "nc", "n.c.", "n/a", "na", "/", "nd"}
_TRACE = {"traces", "trace", "tr", "tr."}
_BASIS_SUFFIX = re.compile(r"\s*(/|pour|par)\s*(100\s*(g|ml)|portion)\s*$", re.IGNORECASE)
_UNIT_SUFFIX = re.compile(r"\s*(kcal|kj|mg|g|ml|cl|%)\s*$", re.IGNORECASE)
_SPACES = re.compile(r"[\s   ]+")
_NUMBER = re.compile(r"^(?P<lt><\s*)?(?P<num>\d+(?:[.,]\d+)?)$")


class NumberParseError(ValueError):
    """Raised when a value is neither a number nor a known placeholder."""


@dataclass(frozen=True, slots=True)
class ParsedNumber:
    """A parsed value. ``value`` is ``None`` when the source publishes no value."""

    value: float | None
    lt_bound: bool = False
    trace: bool = False


def parse_fr_number(raw: str | float | None) -> ParsedNumber:
    """Parse a French-formatted number.

    >>> parse_fr_number("12,5").value
    12.5
    >>> parse_fr_number("< 0,5")
    ParsedNumber(value=0.5, lt_bound=True, trace=False)
    >>> parse_fr_number("3 590").value
    3590.0
    """
    if raw is None:
        return ParsedNumber(None)
    if isinstance(raw, int | float):
        if raw < 0:
            raise NumberParseError(f"negative value: {raw!r}")
        return ParsedNumber(float(raw))
    text = raw.strip().lower().replace("≤", "<")
    if text in _MISSING:
        return ParsedNumber(None)
    if text in _TRACE:
        return ParsedNumber(0.0, trace=True)
    text = _BASIS_SUFFIX.sub("", text)
    text = _UNIT_SUFFIX.sub("", text)
    text = _SPACES.sub("", text)
    match = _NUMBER.match(text)
    if not match:
        raise NumberParseError(f"not a number: {raw!r}")
    value = float(match["num"].replace(",", "."))
    return ParsedNumber(value, lt_bound=bool(match["lt"]))
