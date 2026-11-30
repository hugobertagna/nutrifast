"""Pokawa — pokawa.com.

Source (verified 2026-11-30): the menu page ``/notre-carte/`` lists every poke bowl with
calories, protein, fat and carbohydrates **per portion** ("calculées sur la taille MED, base riz
vinaigré avec mangue"). Sugars, saturates and salt are not published. Bowl photos are Elementor
flip-box backgrounds, declared in the page's own stylesheet (``post-<page id>.css``), fetched too.
Two requests per run; robots.txt is absent (404), so nothing is disallowed.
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
CSS_URL = "https://pokawa.com/wp-content/uploads/elementor/css/post-{page_id}.css"
_PAGE_ID = re.compile(r"page-id-(\d+)")
_BACKGROUND = re.compile(
    r"\.elementor-element-([0-9a-f]+) \.elementor-flip-box__front\{[^}]*background-image:url\(\"?(https://[^\")]+)"
)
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


def page_css_url(menu_html: str) -> str | None:
    """URL of the menu page's own Elementor stylesheet (holds the bowl photos)."""
    match = _PAGE_ID.search(menu_html)
    return CSS_URL.format(page_id=match.group(1)) if match else None


def bowl_images(menu_html: str, css: str) -> dict[str, str]:
    """Bowl name (upper case) -> photo URL, from the flip-box sitting in the same column."""
    backgrounds = dict(_BACKGROUND.findall(css))
    soup = BeautifulSoup(menu_html, "lxml")
    images: dict[str, str] = {}
    for heading in soup.select("h2.elementor-heading-title"):
        column = heading.find_parent(class_="elementor-column")
        box = column.select_one('[data-widget_type="flip-box.default"]') if column else None
        url = backgrounds.get(str(box.get("data-id"))) if box else None
        if url:
            images.setdefault(heading.get_text(" ", strip=True).upper(), url)
    return images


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
        """Fetch the menu page, then its stylesheet for the photos (skipped if missing)."""
        menu = self.get(client, MENU_URL)
        css_url = page_css_url(menu.text)
        return [menu, *(self.get_all(client, [css_url]) if css_url else [])]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Bowls listed on the menu page, with their photo when found."""
        menu = docs[0]
        css = next((d.text for d in docs[1:] if d.url.endswith(".css") or ".css?" in d.url), "")
        images = bowl_images(menu.text, css) if css else {}
        return [
            dict(r) | {"source_url": menu.url, "image": images.get(r["name"].upper())}
            for r in parse_menu(menu.text)
        ]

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
                image_url=record.get("image"),
            )
            for record in raw
        ]
        products, _warnings = group_items(items)
        return products
