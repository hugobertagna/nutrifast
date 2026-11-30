"""Quick France — quick.fr.

Source (verified 2026-11-30, PLAN.md §3.2): the "Déclaration nutritionnelle" PDF hosted on
``assets.quick.fr``. Its URL changes with every version; the home page publishes the current
one in the ``nutritional_values`` field of ``__NEXT_DATA__``. One run = robots.txt (x2), home
page, PDF.

PDF layout (3 pages, text layer, no OCR needed):

- a header band with column labels (``Kjoules``, ``Kcal``, ``Matières grasses``, ``Gras
  Saturés``, ``Glucides``, ``Sucres``, ``Protéines``, ``Sel``, ``Fibres``), once for "Par
  portion" and once for "Pour 100 g": column positions are read from these labels on every page;
- section titles in red bold (``Nos BURGERS (*)``, ``Nos Softs (200 ml)``…) and sub-sections in
  white bold (``MIX MANIA``, ``MILK-SHAKE``…);
- product names in regular/italic text left of the figures, sometimes on the line above or
  below the figures; descriptions in a smaller font (ignored).

A "Nos BURGERS" title is a template artefact repeated at the top of pages 2 and 3, sometimes
printed over products: titles directly followed by another title, or overlapping product names,
are ignored.

Legal status ``go_reserve``: the CGU forbid any use of the site's content (docs/legal-matrix.md).
"""

from __future__ import annotations

import io
import re
from collections.abc import Sequence
from typing import ClassVar, TypedDict

from nutrifast_core.models import (
    Basis,
    Category,
    LegalStatus,
    NormalizedProduct,
    NutritionField,
    SourceKind,
)
from nutrifast_core.normalize.categories import categorize
from nutrifast_core.normalize.names import clean_name, normalize_for_match
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.variants import split_variant, volume_variant
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument

HOME_URL = "https://www.quick.fr/"
_PDF_URL = re.compile(
    r'"nutritional_values":\{"data":\{.{0,600}?"url":"(https://assets\.quick\.fr/[^"]+?\.pdf)"',
    re.S,
)
_PDF_URL_FALLBACK = re.compile(r"https://assets\.quick\.fr/Decl_Nut[^\"'\s]+?\.pdf")
_NUMERIC = re.compile(r"^(?:<?\d+(?:[.,]\d+)?|-)$")
_MARKERS = re.compile(r"\(\*+\)|\*+")
_VOLUME_IN_SECTION = re.compile(r"\((\d+)\s*ml\)", re.IGNORECASE)

# Header label -> field. The 9 labels appear twice per page (per portion, then per 100 g).
_LABELS: dict[str, NutritionField] = {
    "kjoules": NutritionField.ENERGY_KJ,
    "kcal": NutritionField.ENERGY_KCAL,
    "matières": NutritionField.FAT_G,
    "gras": NutritionField.SAT_FAT_G,
    "glucides": NutritionField.CARBS_G,
    "sucres": NutritionField.SUGARS_G,
    "protéines": NutritionField.PROTEIN_G,
    "sel": NutritionField.SALT_G,
    "fibres": NutritionField.FIBER_G,
}
_MIN_FIGURES_PER_ROW = 14
_NAME_MAX_DISTANCE = 7.0
_LINE_TOLERANCE = 1.6

_SECTION_CATEGORIES: list[tuple[str, Category | None]] = [
    ("burgers", Category.BURGER),
    ("wraps", Category.SANDWICH_WRAP),
    ("frites", Category.ACCOMPAGNEMENT),
    ("salades", Category.SALADE),
    ("finger food", None),  # mixed: keyword fallback, default accompagnement
    ("sauces", Category.SAUCE),
    ("softs", Category.BOISSON_FROIDE),
    ("boissons chaudes", Category.BOISSON_CHAUDE),
    ("autres boissons", Category.BOISSON_FROIDE),
    ("desserts glaces", Category.GLACE),
    ("patisseries", Category.DESSERT),
    ("desserts", Category.DESSERT),
]
_SUBSECTION_CATEGORIES: dict[str, Category | None] = {
    "milk shake": Category.DESSERT,
    "milk shake gourmand": Category.DESSERT,
    "boissons gourmandes": None,  # hot and cold drinks mixed: keyword fallback
}
# Rows printed under the wrong section title in the PDF (normalized name -> category).
_CATEGORY_OVERRIDES: dict[str, Category] = {
    "doritos loaded nacho cheese": Category.ACCOMPAGNEMENT,
}
_SAUCE_PREFIXES = ("sauce ", "sauces ", "dosette ")


class Word(TypedDict):
    """A word of the PDF text layer with the attributes the parser relies on."""

    text: str
    x0: float
    top: float
    size: float
    font: str
    color: str


def pdf_words(pdf: bytes) -> list[list[Word]]:
    """Extract the words of every page (pdfplumber)."""
    import pdfplumber  # local import: heavy, only needed when a PDF is actually parsed

    pages: list[list[Word]] = []
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        for page in document.pages:
            words = page.extract_words(
                x_tolerance=1.5,
                y_tolerance=2,
                extra_attrs=["fontname", "size", "non_stroking_color"],
            )
            pages.append(
                [
                    Word(
                        text=w["text"],
                        x0=float(w["x0"]),
                        top=float(w["top"]),
                        size=round(float(w["size"]), 1),
                        font=str(w["fontname"]).split("+")[-1],
                        color=str(w["non_stroking_color"]),
                    )
                    for w in words
                ]
            )
    return pages


def _is_red(word: Word) -> bool:
    return word["color"].startswith("(1.0, 0.0, 0.0")


def _is_section(word: Word) -> bool:
    return _is_red(word) and word["size"] >= 5 and "Calibri" in word["font"]


def _is_subsection(word: Word) -> bool:
    return "Trebuchet" in word["font"] and word["color"] == "(1.0,)"


def _is_name(word: Word) -> bool:
    return (
        "Avenir" in word["font"] and "Bold" not in word["font"] and not _is_red(word) and word["size"] >= 3.5
    )


def _lines(words: Sequence[Word]) -> list[list[Word]]:
    """Group words into visual lines (sorted top to bottom, then left to right)."""
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda w: (w["top"], w["x0"])):
        if lines and abs(lines[-1][0]["top"] - word["top"]) <= _LINE_TOLERANCE:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def _columns(words: Sequence[Word]) -> tuple[list[tuple[float, NutritionField, Basis]], float]:
    """Read the 18 column labels of a page. Returns (label x0, field, basis) and header bottom."""
    found: list[tuple[float, float, NutritionField]] = []
    for word in words:
        field = _LABELS.get(word["text"].lower())
        if field is not None:
            found.append((word["x0"], word["top"], field))
    by_field: dict[NutritionField, list[tuple[float, float]]] = {}
    for x0, top, field in found:
        by_field.setdefault(field, []).append((x0, top))
    if len(by_field) != len(_LABELS) or any(len(v) < 2 for v in by_field.values()):
        raise ParseError(f"column header not recognised (labels found: {sorted(by_field)})")
    columns: list[tuple[float, NutritionField, Basis]] = []
    for field, positions in by_field.items():
        first, second = sorted(positions)[:2]
        columns.append((first[0], field, Basis.PER_SERVING))
        columns.append((second[0], field, Basis.PER_100G))
    columns.sort()
    header_bottom = max(top for _, top, _ in found)
    return columns, header_bottom


def _column_index(x0: float, columns: Sequence[tuple[float, NutritionField, Basis]]) -> int | None:
    xs = [c[0] for c in columns]
    if x0 < xs[0] - 12:
        return None
    for i in range(len(xs) - 1):
        if x0 < (xs[i] + xs[i + 1]) / 2:
            return i
    return len(xs) - 1


def parse_pages(pages: Sequence[Sequence[Word]]) -> list[RawProduct]:
    """Turn the words of every page into product records (pure, testable without a PDF)."""
    records: list[RawProduct] = []
    section = ""
    subsection = ""
    for page_no, words in enumerate(pages, start=1):
        columns, header_bottom = _columns(words)
        numeric_left = columns[0][0] - 12
        body = [w for w in words if w["top"] > header_bottom + 2]

        rows: list[tuple[float, dict[tuple[NutritionField, Basis], str]]] = []
        name_lines: list[tuple[float, str]] = []
        events: list[tuple[float, str, str]] = []  # (top, kind, text) for (sub)sections

        lines = _lines(body)
        name_tops = [
            line[0]["top"] for line in lines if any(_is_name(w) and w["x0"] < numeric_left for w in line)
        ]
        section_lines = [line for line in lines if any(_is_section(w) for w in line)]
        for idx, line in enumerate(section_lines):
            top = line[0]["top"]
            text = clean_name(_MARKERS.sub("", " ".join(w["text"] for w in line if _is_section(w))))
            followed = idx + 1 < len(section_lines) and section_lines[idx + 1][0]["top"] - top < 12
            overlapped = any(abs(t - top) <= 4 for t in name_tops)
            if not followed and not overlapped:
                events.append((top, "section", text))

        for line in lines:
            top = line[0]["top"]
            figures = [w for w in line if w["x0"] >= numeric_left and _NUMERIC.match(w["text"])]
            if len(figures) >= _MIN_FIGURES_PER_ROW:
                cells: dict[tuple[NutritionField, Basis], list[str]] = {}
                for word in figures:
                    index = _column_index(word["x0"], columns)
                    if index is None:
                        continue
                    _, field, basis = columns[index]
                    cells.setdefault((field, basis), []).append(word["text"])
                rows.append((top, {key: "".join(parts) for key, parts in cells.items()}))
            name = " ".join(w["text"] for w in line if _is_name(w) and w["x0"] < numeric_left)
            if name:
                name_lines.append((top, name))
            sub = " ".join(w["text"] for w in line if _is_subsection(w))
            if sub:
                events.append((top, "subsection", clean_name(_MARKERS.sub("", sub))))

        names: dict[int, list[str]] = {}
        for top, text in name_lines:
            if not rows:
                break
            distances = [abs(top - row_top) for row_top, _ in rows]
            best = min(range(len(rows)), key=lambda i: (distances[i], rows[i][0] < top))
            if distances[best] <= _NAME_MAX_DISTANCE:
                names.setdefault(best, []).append(text)

        events.sort()
        for index, (row_top, row_cells) in enumerate(rows):
            for _top, kind, text in [e for e in events if e[0] < row_top]:
                if kind == "section":
                    section, subsection = text, ""
                else:
                    subsection = text
            events = [e for e in events if e[0] >= row_top]
            name = clean_name(_MARKERS.sub("", " ".join(names.get(index, []))))
            if not name:
                continue
            records.append(
                {
                    "name": name,
                    "section": section,
                    "subsection": subsection,
                    "page": page_no,
                    "cells": {
                        f"{field.value}|{basis.value}": value for (field, basis), value in row_cells.items()
                    },
                }
            )
    if not records:
        raise ParseError("no product row found in the PDF")
    return records


def _category(record: RawProduct) -> Category:
    name = normalize_for_match(record["name"])
    if name in _CATEGORY_OVERRIDES:
        return _CATEGORY_OVERRIDES[name]
    if name.startswith(_SAUCE_PREFIXES):
        return Category.SAUCE
    guessed = categorize(record["name"])
    sub = normalize_for_match(record["subsection"])
    if sub in _SUBSECTION_CATEGORIES:
        sub_category = _SUBSECTION_CATEGORIES[sub]
        if sub_category is not None:
            return sub_category
        return guessed if guessed is not Category.AUTRE else Category.BOISSON_FROIDE
    section = normalize_for_match(_VOLUME_IN_SECTION.sub("", record["section"]))
    for key, category in _SECTION_CATEGORIES:
        if key in section:
            if category is not None:
                return category
            break
    return guessed if guessed is not Category.AUTRE else Category.ACCOMPAGNEMENT


def find_pdf_url(home_html: str) -> str:
    """Return the URL of the current nutrition PDF published on the home page."""
    match = _PDF_URL.search(home_html) or _PDF_URL_FALLBACK.search(home_html)
    if not match:
        raise ParseError("nutrition PDF link not found on the home page")
    return match.group(1) if match.re is _PDF_URL else match.group(0)


@register
class QuickScraper(BaseScraper):
    """Scraper for the Quick France nutrition PDF."""

    slug: ClassVar[str] = "quick"
    display_name: ClassVar[str] = "Quick"
    website: ClassVar[str] = "https://www.quick.fr"
    source_kind: ClassVar[SourceKind] = SourceKind.PDF
    legal_status: ClassVar[LegalStatus] = LegalStatus.GO_RESERVE
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"www.quick.fr", "assets.quick.fr"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField)
    source_note: ClassVar[str | None] = (
        "PDF « Déclaration nutritionnelle » (lien dans __NEXT_DATA__ de l'accueil). CGU restrictives."
    )

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Fetch the home page, then the PDF it links to."""
        home = self.get(client, HOME_URL)
        pdf = self.get(client, find_pdf_url(home.text))
        return [home, pdf]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Extract product rows from the PDF."""
        pdf = next((d for d in docs if d.content[:5] == b"%PDF-"), None)
        if pdf is None:
            raise ParseError("no PDF among the fetched documents")
        records = parse_pages(pdf_words(pdf.content))
        return [dict(r) | {"source_url": pdf.url} for r in records]

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Build products. Drinks get their volume from the section title (``Softs (200 ml)``)."""
        items: list[Item] = []
        for record in raw:
            per_basis: dict[Basis, dict[NutritionField, str]] = {
                Basis.PER_SERVING: {},
                Basis.PER_100G: {},
            }
            for key, value in record["cells"].items():
                field_name, basis_name = key.split("|")
                per_basis[Basis(basis_name)][NutritionField(field_name)] = value
            nutrition = [build_values(basis, values) for basis, values in per_basis.items() if values]
            # "Nos Softs (200 ml)": the volume applies to the section's own rows, not to a
            # sub-section printed below it (BOISSONS GOURMANDES carry their volume in the name).
            volume = None if record["subsection"] else _VOLUME_IN_SECTION.search(record["section"])
            split = (
                volume_variant(clean_name(record["name"]), int(volume.group(1)) / 10)
                if volume
                else split_variant(record["name"])
            )
            serving_g = None
            serving, hundred = nutrition[0].energy_kcal, nutrition[-1].energy_kcal
            if len(nutrition) == 2 and serving and hundred and hundred >= 20:
                serving_g = float(round(100 * serving / hundred))
            items.append(
                Item(
                    split=split,
                    nutrition=nutrition,
                    category=_category(record),
                    source_url=record["source_url"],
                    serving_g=serving_g,
                    extra_attributes={"serving_g_estimated": 1} if serving_g else {},
                )
            )
        products, _warnings = group_items(items)
        return products
