"""McDonald's France — official nutrition brochure (PDF).

mcdonalds.fr is behind DataDome: even its robots.txt is refused to automated clients, so the site
itself is never scraped (docs/legal-matrix.md, status ``manual_only``). McDonald's France publishes
a nutrition brochure on its asset CDN (``eu-assets.contentstack.com``, robots.txt allows it); the
URL is fixed per edition and must be updated by hand when a new brochure comes out.

Brochure layout (52 pages, text layer): every product is a block with three columns
"POUR 100 G | PAR PRODUIT | APPORT DE RÉFÉRENCE" and the rows énergie (kJ then kcal), matières
grasses, dont acides gras saturés, glucides, dont sucres, fibres, protéines, sel — always in this
order. The product name is printed in bold capitals above its block, followed by the portion
weight ``(232 g)`` or volume ``(40 cL)``. "Exemples de menus" blocks (one column "PAR MENU") are
ignored.
"""

from __future__ import annotations

import io
import itertools
import re
from collections.abc import Sequence
from typing import ClassVar, TypedDict

from nutrifast_core.models import (
    Basis,
    Category,
    LegalStatus,
    NormalizedProduct,
    NutritionField,
    SizeCode,
    SourceKind,
)
from nutrifast_core.normalize.categories import categorize
from nutrifast_core.normalize.names import clean_name, normalize_for_match
from nutrifast_core.normalize.nutrition import build_values
from nutrifast_core.normalize.variants import SIZE_LABELS, VariantSplit, split_variant
from nutrifast_scrapers.base import BaseScraper, ParseError, RawProduct, register
from nutrifast_scrapers.grouping import Item, group_items
from nutrifast_scrapers.http import PoliteHttpClient, RawDocument

BROCHURE_URL = (
    "https://eu-assets.contentstack.com/v3/assets/blt5004e64d3579c43f/blt0ac3dcc958094077/"
    "687f714a5edd8662fc316300/Web_Accessible_Brochure_Nut_McDo_2025_Digitale_complete.pdf"
)
"""2025 edition. Update when McDonald's France publishes a new brochure."""

_GRAMS_ORDER = [
    NutritionField.FAT_G,
    NutritionField.SAT_FAT_G,
    NutritionField.CARBS_G,
    NutritionField.SUGARS_G,
    NutritionField.FIBER_G,
    NutritionField.PROTEIN_G,
    NutritionField.SALT_G,
]
_NUMBER = re.compile(r"^<?\d+(?:,\d+)?$")
_UNITS = {"kJ": "kj", "kcal": "kcal", "g": "g"}  # case-sensitive: "100 G" is a header
_NAME_GAP = 30.0
_ROW_TOLERANCE = 15.0
_COUNT_NOUNS = r"(steaks?|nuggets|pi[eè]ces|tenders|wings|x)\b"
_COLUMN_TOLERANCE = 16.0
_WEIGHT = re.compile(r"\((\d+(?:,\d+)?)\s*g\)", re.IGNORECASE)
_PIECES = re.compile(r"\b(\d+)\s+(?:nuggets|pièces|pieces)\b", re.IGNORECASE)
_PORTION = re.compile(r"\b(petite|moyenne|grande)\s+portion\b", re.IGNORECASE)
_PORTION_SIZES = {"petite": SizeCode.S, "moyenne": SizeCode.M, "grande": SizeCode.L}
_ACRONYMS = {"CBO", "BBQ", "XL", "XXL", "BLT", "USA"}
_SMALL_WORDS = {"de", "du", "des", "et", "à", "au", "aux", "ou", "la", "le", "les", "en", "by"}

# McDonald's product names, checked before the generic keyword rules.
_NAME_CATEGORIES: list[tuple[re.Pattern[str], Category]] = [
    (re.compile(p), c)
    for p, c in [
        (r"\bdelifrapp", Category.BOISSON_FROIDE),
        (r"\bsundae\b|\bmcflurry\b|\bp tit glace\b", Category.GLACE),
        (r"\bcheesecake\b", Category.DESSERT),
        (r"\bsauce\b|\bketchup\b|\bnappage\b", Category.SAUCE),
        (
            r"\bp tit(e)?s? (pomme|ananas|nectarine|fruit)|\bbio a boire\b|\bberlingo\b|\bmacaron|\broll\b"
            r"|\bpie\b|\bmuffin\b|\bcookie\b|\bdonut\b|\bbrownie\b|\bcroissant\b|\bpain au\b|\bcake\b",
            Category.DESSERT,
        ),
        (r"\bp tit(e)?s? (tomates?|concombre|carotte|salade)\b", Category.ACCOMPAGNEMENT),
        (
            r"\bristretto\b|\bviennois\b|\bchocolat chaud\b|\bespresso\b|\bcappuccino\b|\bthe clipper\b"
            r"|\bmocha\b|\bcafe allonge\b|\bcafe latte\b(?! glace)",
            Category.BOISSON_CHAUDE,
        ),
        (
            r"\bsmoothie\b|\bcrush\b|\bjus\b|\bnectar\b|\bdelifrapp|\bglace saveur\b|\bcafe latte glace\b"
            r"|\bcapri sun\b|\bcoca\b|\bfanta\b|\bsprite\b|\boasis\b|\blipton\b|\beau\b|\bminute maid\b",
            Category.BOISSON_FROIDE,
        ),
        (r"\bmcflurry\b|\bsundae\b|\bglace\b|\bcornet\b", Category.GLACE),
        (r"\bmilkshake\b|\bshake\b", Category.DESSERT),
        (
            r"\bmcmuffin\b|\begg\b|\bpancake|\bcroissant\b|\bpain au chocolat\b|\bbagel\b",
            Category.PETIT_DEJEUNER,
        ),
        (r"\bnuggets\b|\bmcnuggets\b|\btenders\b|\bwings\b", Category.POULET),
        (r"\bfrites?\b|\bpotatoes\b|\bfries\b", Category.ACCOMPAGNEMENT),
        (r"\bwrap\b|\bmcwrap\b|\bcroque\b|\btoast\b", Category.SANDWICH_WRAP),
        (
            r"\bbig mac\b|\bbig tasty\b|\bbig arch\b|\bmcchicken\b|\bmcveggie\b|\bfilet o fish\b|\bmcfish\b"
            r"|\bcbo\b|\b280\b|\broyal\b|\bcheeseburger\b|\bhamburger\b|\bmcextreme\b|\bmccrispy\b"
            r"|\bdouble cheese\b|\bp tit\b.*\bburger\b|\bmcbacon\b|\bsignature\b",
            Category.BURGER,
        ),
    ]
]


class McWord(TypedDict):
    """A PDF word with the attributes the brochure parser needs."""

    text: str
    x0: float
    x1: float
    top: float
    size: float
    font: str


def pdf_words(pdf: bytes) -> list[list[McWord]]:
    """Extract the words of every page (pdfplumber)."""
    import pdfplumber

    pages: list[list[McWord]] = []
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        for page in document.pages:
            words = page.extract_words(x_tolerance=1.5, y_tolerance=2, extra_attrs=["fontname", "size"])
            pages.append(
                [
                    McWord(
                        text=w["text"],
                        x0=float(w["x0"]),
                        x1=float(w["x1"]),
                        top=float(w["top"]),
                        size=round(float(w["size"]), 1),
                        font=str(w["fontname"]).split("+")[-1],
                    )
                    for w in words
                ]
            )
    return pages


def _center(word: McWord) -> float:
    return (word["x0"] + word["x1"]) / 2


def _is_name_word(word: McWord) -> bool:
    return "Speedee-Bold" in word["font"] and word["size"] >= 6


def _is_capitals(word: McWord) -> bool:
    letters = re.sub(r"Mc", "", word["text"])
    return any(c.isalpha() for c in letters) and letters == letters.upper()


def _is_weight_word(word: McWord) -> bool:
    return "Light" in word["font"] and word["size"] >= 6


def display_name(raw: str) -> str:
    """Turn a capitalised brochure name into a readable one (``McCHICKEN™`` -> ``McChicken``)."""
    words: list[str] = []
    for position, token in enumerate(clean_name(raw).split(" ")):
        if token.upper() in _ACRONYMS or "&" in token or not any(c.isalpha() for c in token):
            words.append(token.upper() if token.upper() in _ACRONYMS or "&" in token else token)
            continue
        if position > 0 and token.lower() in _SMALL_WORDS:
            words.append(token.lower())
            continue
        parts: list[str] = []
        for part in re.split(r"(-|'|’)", token):
            after_apostrophe = bool(parts) and parts[-1] in {"'", "’"}
            if part.startswith(("MC", "Mc")) and len(part) > 2:
                parts.append("Mc" + part[2:3].upper() + part[3:].lower())
            elif after_apostrophe:
                parts.append(part.lower())  # P'TIT -> P'tit, D'ORANGE -> D'orange
            else:
                parts.append(part[:1].upper() + part[1:].lower())
        word = "".join(parts)
        if position > 0 and re.fullmatch(r"[LDld]['’]\w+", word):
            word = word[0].lower() + word[1:]  # à l'huile, jus d'orange
        words.append(word)
    return " ".join(words)


def _tokens(words: Sequence[McWord]) -> list[tuple[float, float, str, str]]:
    """Pair numbers with their unit on the same line: (center x, top, value, unit)."""
    lines: dict[int, list[McWord]] = {}
    for word in words:
        lines.setdefault(round(word["top"]), []).append(word)
    out = []
    for line in lines.values():
        line.sort(key=lambda w: w["x0"])
        for i, word in enumerate(line[:-1]):
            unit = line[i + 1]
            if _NUMBER.match(word["text"]) and unit["text"] in _UNITS and unit["x0"] - word["x1"] < 6:
                prefix = "<" if i > 0 and line[i - 1]["text"] == "<" else ""
                out.append(
                    ((word["x0"] + unit["x1"]) / 2, word["top"], prefix + word["text"], _UNITS[unit["text"]])
                )
    return out


def parse_page(words: Sequence[McWord], page_no: int) -> list[RawProduct]:
    """Extract the product blocks of one brochure page."""
    headers: list[tuple[float, McWord, McWord]] = []  # (top, "100" word, "PRODUIT" word)
    hundreds = [w for w in words if w["text"] == "100" and "Regular" in w["font"]]
    for word in words:
        if word["text"] != "PRODUIT":
            continue
        # "POUR 100 G" sits left of "PAR PRODUIT", on the same line or the line above.
        near = [
            h
            for h in hundreds
            if abs(h["top"] - word["top"]) <= 10 and h["x1"] <= word["x0"] and word["x0"] - h["x0"] < 70
        ]
        if near:
            headers.append((round(word["top"]), max(near, key=lambda h: h["x0"]), word))
    if not headers:
        return []
    headers.sort(key=lambda h: (h[0], h[2]["x0"]))
    menu_tops = sorted(w["top"] for w in words if w["text"] == "EXEMPLES")
    tokens = _tokens(words)
    page_text = " ".join(w["text"] for w in words).upper()
    offer = (
        "petit_dejeuner"
        if "DÉJEUNER" in page_text and "OFF" in page_text
        else "mccafe"
        if "CAF É" in page_text or "CAFÉ" in page_text.split("RETROUVEZ")[0]
        else ""
    )

    records: list[RawProduct] = []
    for top, hundred, produit in headers:
        # Blocks of the same visual row may have headers a few points apart.
        same_row = sorted((h for h in headers if abs(h[0] - top) <= _ROW_TOLERANCE), key=lambda h: h[2]["x0"])
        index = same_row.index((top, hundred, produit))
        if len(same_row) >= 3:
            # Grid layout: names sit at a constant offset from their "100" column (read per row).
            offset = _grid_offset(words, same_row, top)
            # The first block of a row may carry a name printed further left (big title layout).
            left = hundred["x0"] + offset - 20 if index > 0 else -1.0
            right = (
                same_row[index + 1][1]["x0"] + offset - 20
                if index + 1 < len(same_row)
                else produit["x1"] + 60
            )
        else:
            left = same_row[index - 1][2]["x1"] + 40 if index > 0 else -1.0
            right = produit["x1"] + 40

        def in_column(h: tuple[float, McWord, McWord], left: float = left, right: float = right) -> bool:
            return left < _center(h[2]) <= right

        above = [h[0] for h in headers if h[0] < top - _ROW_TOLERANCE and in_column(h)]
        below = [h[0] for h in headers if h[0] > top + _ROW_TOLERANCE and in_column(h)]
        band_top = max(above) + 1 if above else 0.0
        bottom = min([*below, *[m for m in menu_tops if m > top], 10_000.0])

        # Values of this block.
        c100, cprod = _center(hundred) + 4, _center(produit)
        columns: dict[str, list[tuple[float, str, str]]] = {"100": [], "prod": []}
        for x, y, value, unit in tokens:
            if not top < y < bottom:
                continue
            d100, dprod = abs(x - c100), abs(x - cprod)
            if min(d100, dprod) > _COLUMN_TOLERANCE:
                continue
            columns["100" if d100 < dprod else "prod"].append((y, value, unit))

        # Name: lowest cluster of bold lines written in capitals, inside the block's x-range.
        candidates = [
            w
            for w in words
            if band_top <= w["top"] < top - 4
            and left < _center(w) <= right
            and (_is_name_word(w) or _is_weight_word(w))
        ]
        lines: dict[int, list[McWord]] = {}
        for word in candidates:
            if _is_name_word(word):
                lines.setdefault(round(word["top"]), []).append(word)
        name_lines = [
            (y, sorted(line, key=lambda w: w["x0"]))
            for y, line in sorted(lines.items())
            if _is_name_line(line)
        ]
        clusters: list[list[tuple[int, list[McWord]]]] = []
        for y, line in name_lines:
            if clusters and y - clusters[-1][-1][0] <= _NAME_GAP:
                clusters[-1].append((y, line))
            else:
                clusters.append([(y, line)])
        clusters = [c for c in clusters if any(_is_capitals_line(line) for _, line in c)]
        if not clusters:
            continue
        cluster = clusters[-1]
        span_top, span_bottom = cluster[0][0], cluster[-1][0]
        name_words = [w for _, line in cluster for w in line]
        x_min = min(w["x0"] for w in name_words) - 20
        x_max = max(w["x1"] for w in name_words) + 120
        weights = [
            w
            for w in candidates
            if _is_weight_word(w)
            and span_top - 2 <= w["top"] <= span_bottom + 14
            and x_min <= w["x0"] <= x_max
        ]
        weights.sort(key=lambda w: (round(w["top"]), w["x0"]))
        raw_name = _strip_footnotes(" ".join(w["text"] for w in name_words + weights))

        records.append(
            {
                "page": page_no,
                "name": raw_name,
                "offer": offer,
                "per_100g": sorted(columns["100"]),
                "per_serving": sorted(columns["prod"]),
            }
        )
    return records


def _grid_offset(words: Sequence[McWord], row: Sequence[tuple[float, McWord, McWord]], top: float) -> float:
    """Median x distance between a name and its block's "100" column, for one grid row.

    Uses the bold lines above the row that split into exactly one segment per block.
    """
    starts = [h[1]["x0"] for h in row]
    lines: dict[int, list[McWord]] = {}
    for word in words:
        if _is_name_word(word) and top - 230 < word["top"] < top - 4:
            lines.setdefault(round(word["top"]), []).append(word)
    segments: list[float] = []
    for line in lines.values():
        line.sort(key=lambda w: w["x0"])
        segments.append(line[0]["x0"])
        for previous, word in itertools.pairwise(line):
            if word["x0"] - previous["x1"] > 18:
                segments.append(word["x0"])
    candidates = {round(s - start) for s in segments for start in starts if -160 <= s - start <= 40}
    if not candidates:
        return 8.0

    def score(offset: int) -> int:
        return sum(any(abs(s - (start + offset)) <= 12 for start in starts) for s in segments)

    scores = {c: score(c) for c in candidates}
    best = max(scores.values())
    # With a regular grid, offset and offset - pitch explain the same segments: keep the one
    # closest to the column (names are printed right above their own figures).
    return float(min((c for c, s in scores.items() if s >= best * 0.8), key=abs))


def _is_capitals_line(line: Sequence[McWord]) -> bool:
    alpha = [w for w in line if any(c.isalpha() for c in w["text"])]
    capitals = [w for w in alpha if _is_capitals(w) and len(re.sub(r"[^A-Za-zÀ-ÿ]", "", w["text"])) >= 2]
    return bool(alpha) and len(capitals) * 2 >= len(alpha)


def _is_name_line(line: Sequence[McWord]) -> bool:
    text = " ".join(w["text"] for w in line)
    numbers_only = all(w["text"].isdigit() for w in line)
    return _is_capitals_line(line) or numbers_only or bool(_PIECES.search(text))


def _strip_footnotes(name: str) -> str:
    """Drop footnote call numbers ("SUNDAE 1 NAPPAGE") but keep counts ("2 STEAKS", "4 nuggets")."""
    tokens = name.split(" ")
    kept = []
    for i, token in enumerate(tokens):
        following = tokens[i + 1].lower() if i + 1 < len(tokens) else ""
        if re.fullmatch(r"\d", token) and not re.match(_COUNT_NOUNS, following):
            continue
        kept.append(token)
    return " ".join(kept)


def _values(
    cells: Sequence[tuple[float, str, str]], rows: Sequence[float]
) -> dict[NutritionField, str] | None:
    """Map a column's cells to fields.

    ``rows`` are the y positions of the 9 rows (kJ, kcal, then the 7 gram rows) read from the
    column that has all of them; cells are matched to rows by position, not by printed unit
    (the brochure sometimes shifts units, e.g. "3921 kcal" on the kJ row).
    """
    if len(rows) != 2 + len(_GRAMS_ORDER):
        return None
    fields = [NutritionField.ENERGY_KJ, NutritionField.ENERGY_KCAL, *_GRAMS_ORDER]
    values: dict[NutritionField, str] = {}
    for y, value, _unit in cells:
        index = min(range(len(rows)), key=lambda i: abs(rows[i] - y))
        if abs(rows[index] - y) <= 6 and fields[index] not in values:
            values[fields[index]] = value
    if NutritionField.ENERGY_KCAL not in values or len(values) < 7:
        return None
    return values


def _reference_rows(*columns: Sequence[tuple[float, str, str]]) -> list[float]:
    """Row positions from the first column with exactly 9 cells whose units look right."""
    for cells in columns:
        units = [u for _, _, u in cells]
        if len(cells) == 9 and units.count("g") >= 6:
            return [y for y, _, _ in cells]
    return []


def _split(name: str) -> VariantSplit:
    """Variant from a piece count ("4 nuggets"), a portion size ("Moyenne Portion") or the name."""
    if pieces := _PIECES.search(name):
        count = int(pieces.group(1))
        return VariantSplit(
            clean_name(name[: pieces.start()] + name[pieces.end() :]),
            f"x{count}",
            attributes={"pieces": count},
        )
    if portion := _PORTION.search(name):
        size = _PORTION_SIZES[portion.group(1).lower()]
        base = clean_name(name[: portion.start()] + name[portion.end() :])
        return VariantSplit(
            "Frites" if normalize_for_match(base) == "frite" else base, SIZE_LABELS[size], size
        )
    return split_variant(name)


def _category(name: str, offer: str) -> Category:
    key = normalize_for_match(name)
    for pattern, category in _NAME_CATEGORIES:
        if pattern.search(key):
            if offer == "petit_dejeuner" and category in (Category.BURGER, Category.SANDWICH_WRAP):
                return Category.PETIT_DEJEUNER
            return category
    guessed = categorize(name)
    if offer == "petit_dejeuner" and guessed in (Category.AUTRE, Category.BURGER):
        return Category.PETIT_DEJEUNER
    if offer == "mccafe" and guessed is Category.AUTRE:
        return Category.DESSERT
    return guessed


@register
class McDonaldsScraper(BaseScraper):
    """McDonald's France nutrition brochure (the website itself is never scraped)."""

    slug: ClassVar[str] = "mcdonalds"
    display_name: ClassVar[str] = "McDonald's"
    website: ClassVar[str] = "https://www.mcdonalds.fr"
    source_kind: ClassVar[SourceKind] = SourceKind.PDF
    legal_status: ClassVar[LegalStatus] = LegalStatus.MANUAL_ONLY
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"eu-assets.contentstack.com"})
    scraper_version: ClassVar[str] = "1.0.0"
    published_fields: ClassVar[frozenset[NutritionField]] = frozenset(NutritionField)
    source_note: ClassVar[str | None] = (
        "Brochure nutritionnelle officielle 2025 (PDF sur le CDN McDonald's France). "
        "Site mcdonalds.fr non collecté (DataDome)."
    )

    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Download the current brochure (about 38 MB)."""
        return [self.get(client, BROCHURE_URL)]

    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Extract every product block of the brochure."""
        pdf = next((d for d in docs if d.content[:5] == b"%PDF-"), None)
        if pdf is None:
            raise ParseError("no PDF among the fetched documents")
        records: list[RawProduct] = []
        for page_no, words in enumerate(pdf_words(pdf.content), start=1):
            records.extend(dict(r) | {"source_url": pdf.url} for r in parse_page(words, page_no))
        if not records:
            raise ParseError("no product block found in the brochure")
        return records

    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Build products; ``(232 g)`` gives the portion weight, ``(40 cL)`` a volume variant."""
        items: list[Item] = []
        for record in raw:
            rows = _reference_rows(record["per_100g"], record["per_serving"])
            serving = _values(record["per_serving"], rows)
            hundred = _values(record["per_100g"], rows)
            if serving is None and hundred is None:
                continue
            weight = _WEIGHT.search(record["name"])
            name = display_name(_WEIGHT.sub("", record["name"]))
            nutrition = [
                build_values(basis, values)
                for basis, values in ((Basis.PER_SERVING, serving), (Basis.PER_100G, hundred))
                if values is not None
            ]
            items.append(
                Item(
                    split=_split(name),
                    nutrition=nutrition,
                    category=_category(name, record["offer"]),
                    source_url=record["source_url"],
                    serving_g=float(weight.group(1).replace(",", ".")) if weight else None,
                )
            )
        products, _warnings = group_items(items)
        return products
