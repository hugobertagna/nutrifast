"""Product name cleaning, matching keys and slugs (PLAN.md §6.2)."""

from __future__ import annotations

import re
import unicodedata

_MARKS = re.compile(r"[®™©℠]")
_SPACES = re.compile(r"\s+")
_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "«": '"', "»": '"'})
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def clean_name(raw: str) -> str:
    """Return the display name: trademark signs removed, spaces and quotes normalized."""
    text = unicodedata.normalize("NFC", raw).translate(_QUOTES)
    text = _MARKS.sub("", text)
    text = _SPACES.sub(" ", text).strip()
    return text.rstrip(".").strip()


def strip_accents(text: str) -> str:
    """Remove diacritics (``é`` -> ``e``)."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def normalize_for_match(raw: str) -> str:
    """Return a lowercase, accent-free, punctuation-free key used for matching and search."""
    text = strip_accents(clean_name(raw)).casefold()
    return _NON_ALNUM.sub(" ", text).strip()


def slugify(raw: str) -> str:
    """Return a URL-safe slug (``"Big King® XXL"`` -> ``"big-king-xxl"``)."""
    return normalize_for_match(raw).replace(" ", "-")
