"""Pokawa — pokawa.com.

Source (verified 2026-11-30): the menu page ``/notre-carte/`` lists every poke bowl with
calories, protein, fat and carbohydrates **per portion** ("calculées sur la taille MED, base riz
vinaigré avec mangue"). Sugars, saturates and salt are not published. One request per run.
Legal status ``go_reserve``: reproduction forbidden without written consent.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import ClassVar

from bs4 import BeautifulSoup

from nutrifast_core.models import (
    Basis,
    Category,
    LegalStatus,
    NormalizedProduct,
    NutritionField,
    SourceKind,
)
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.variants import VariantSplit
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument

MENU_URL = "https://pokawa.com/notre-carte/"
_NUMBER = re.compile(r"^(\d+(?:[.,]\d+)?)\s*g?$", re.I)
_UNITS = {
    "calories": NutritionField.ENERGY_KCAL,
    "proteines": NutritionField.PROTEIN_G,
    "protéines": NutritionField.PROTEIN_G,
    "lipides": NutritionField.FAT_G,
    "glucides": NutritionField.CARBS_G,
}


def parse_menu(menu_html: str) -> list[RawProduct]:
    """Bowls with their four published values (pure)."""
    lines = BeautifulSoup(menu_html, "lxml").get_text("\n", strip=True).split("\n")
    records: dict[str, RawProduct] = {}
    for i, line in enumerate(lines):
        if line.strip().upper() != "CALORIES" or i < 2:
            continue
        values: dict[str, str] = {}
        j = i - 1
        cursor = i
        while cursor < len(lines) and len(values) < 4:
            unit = lines[cursor].strip().lower()
            field = _UNITS.get(unit)
            number = _NUMBER.match(lines[cursor - 1].strip()) if cursor > 0 else None
            if field is not None and number:
                values.setdefault(field.value, number.group(1))
            elif cursor > i + 1 and lines[cursor].strip().upper() == "CALORIES":
                break
            cursor += 1
        # Layout: name, description, calories figure, "CALORIES". Without a description the name
        # sits right above the figure.
        name = lines[j - 2].strip() if j >= 2 else ""
        if name.lower() in _UNITS or _NUMBER.match(name) or name.upper() == "CALORIES":
            name = lines[j - 1].strip()
        if len(name) > 70:  # landed on a description
            name = ""
        if name and len(values) == 4:
            records.setdefault(name.upper(), {"name": name, "values": values})
    if not records:
        raise ParseError("no bowl with nutrition values on the menu page")
    return list(records.values())


def display_name(raw: str) -> str:
    """``LE POKé DE DIEGO POULET TERIYAKI`` -> ``Le Poké de Diego poulet teriyaki``."""
    text = raw.lower().replace("poké", "Poké").replace("poke", "Poké")
    return text[:1].upper() + text[1:]


@register
class PokawaScraper(BaseScraper):
    """Pokawa menu page."""

    slug: ClassVar[str] = "pokawa"
    display_name: ClassVar[str] = "Pokawa"
    website: ClassVar[str] = "https://pokawa.com"
    source_kind: ClassVar[SourceKind] = SourceKind.HTML
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO_RESERVE
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"pokawa.com"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(
        {NutritionField.ENERGY_KCAL, NutritionField.PROTEIN_G, NutritionField.FAT_G, NutritionField.CARBS_G}
    )
    source_note: ClassVar[str | None] = (
        "Carte du site : calories, protéines, lipides et glucides par bol (taille MED, riz vinaigré, mangue)."
    )

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the menu page."""
        return [self.get(client, MENU_URL)]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Bowls listed on the menu page."""
        return [dict(r) | {"source_url": docs[0].url} for r in parse_menu(docs[0].text)]

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """One product per bowl, values per portion."""
        items = [
            Item(
                split=VariantSplit(display_name(record["name"]), "MED"),
                nutrition=[
                    build_values(
                        Basis.PER_SERVING, {NutritionField(k): v for k, v in record["values"].items()}
                    )
                ],
                category=Category.SALADE,
                source_url=record["source_url"],
            )
            for record in raw
        ]
        products, _warnings = group_items(items)
        return products
