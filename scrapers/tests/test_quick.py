"""Quick PDF parser on synthetic word layouts mirroring the real PDF (no network, no PDF)."""

from pathlib import Path

import pytest

from nutrifast_core.models import Category
from nutrifast_scrapers.base import ParseError
from nutrifast_scrapers.brands.quick import QuickScraper, Word, find_pdf_url, parse_pages

NAME_FONT = "Avenir Next LT Pro"
RED = "(1.0, 0.0, 0.0)"
BLACK = "(0.0,)"
# x0 of the labels in the real PDF, per portion then per 100 g.
LABEL_X = {
    "Kjoules": (201, 374),
    "Kcal": (222, 396),
    "Matières": (238, 411),
    "Gras": (255, 431),
    "Glucides": (277, 456),
    "Sucres": (297, 476),
    "Protéines": (314, 493),
    "Sel": (338, 517),
    "Fibres": (355, 537),
}
# x0 of the figures in the real PDF, same order as LABEL_X.
FIGURE_X = [
    (203, 376),
    (222, 395),
    (242, 416),
    (261, 437),
    (280, 459),
    (299, 477),
    (318, 497),
    (336, 515),
    (357, 539),
]


def w(
    text: str, x0: float, top: float, *, size: float = 4.2, font: str = NAME_FONT, color: str = BLACK
) -> Word:
    return Word(text=text, x0=x0, top=top, size=size, font=font, color=color)


def header(top: float = 40) -> list[Word]:
    return [
        w(label, x, top + (i % 3), size=3.4, font="Calibri-Bold")
        for i, (label, xs) in enumerate(LABEL_X.items())
        for x in xs
    ]


def section(text: str, top: float) -> list[Word]:
    return [
        w(part, 100 + 12 * i, top, size=5.4, font="Calibri-Bold", color=RED)
        for i, part in enumerate(text.split())
    ]


def name(text: str, top: float, *, x0: float = 42, size: float = 4.2) -> list[Word]:
    return [w(part, x0 + 12 * i, top, size=size) for i, part in enumerate(text.split())]


def figures(top: float, serving: list[str], per100: list[str]) -> list[Word]:
    out: list[Word] = []
    for (x_serving, x_100), a, b in zip(FIGURE_X, serving, per100, strict=True):
        for x, value in ((x_serving, a), (x_100, b)):
            parts = value.split(" ")  # "3 590" is printed as two words
            out.extend(w(p, x + 3 * i, top) for i, p in enumerate(parts))
    return out


BURGER = (
    ["3 590", "859", "58", "17,4", "38", "4,7", "46", "3,12", "2,4"],
    ["1 234", "295", "20", "6,0", "13", "1,6", "16", "1,07", "0,8"],
)
DRINK = (
    ["351", "84", "0", "0", "21", "21,2", "0", "0", "0"],
    ["176", "42", "0", "0", "11", "10,6", "0", "0", "0"],
)


def page_one() -> list[Word]:
    return [
        *header(),
        *section("Nos BURGERS (*)", 76),
        *name("Méga Giant", 84),
        *figures(85, *BURGER),
        # Name on the line above its figures, description in the small font ignored.
        *name("Giant Max Chicken", 128),
        *name("(Pain, steak)", 128, x0=120, size=3.0),
        *figures(129, *BURGER),
        *section("Nos Softs (200 ml)", 236),
        *name("Coca Cola (**)", 253),
        *figures(254, *DRINK),
    ]


def page_two() -> list[Word]:
    return [
        *header(),
        # Template artefact: a "Nos BURGERS" title immediately followed by the real section title.
        *section("Nos BURGERS (*)", 75),
        *section("Nos Softs (500 ml)", 85),
        *name("Coca Cola", 93),
        *figures(94, *DRINK),
        # Template artefact printed over a product: must not reset the section.
        *section("Nos BURGERS (*)", 120),
        *name("Milkshake Gourmand parfum Caramel", 118),
        *figures(121, *DRINK),
        *name("salé", 124),
    ]


def test_parse_pages_reads_rows_sections_and_names() -> None:
    records = parse_pages([page_one(), page_two()])
    assert [(r["name"], r["section"]) for r in records] == [
        ("Méga Giant", "Nos BURGERS"),
        ("Giant Max Chicken", "Nos BURGERS"),
        ("Coca Cola", "Nos Softs (200 ml)"),
        ("Coca Cola", "Nos Softs (500 ml)"),
        ("Milkshake Gourmand parfum Caramel salé", "Nos Softs (500 ml)"),
    ]
    cells = records[0]["cells"]
    assert cells["energy_kj|per_serving"] == "3590"
    assert cells["energy_kcal|per_serving"] == "859"
    assert cells["sat_fat_g|per_100g"] == "6,0"
    assert cells["fiber_g|per_100g"] == "0,8"
    assert len(cells) == 18


def test_parse_pages_requires_the_header() -> None:
    with pytest.raises(ParseError, match="column header"):
        parse_pages([[w("Kcal", 222, 40)]])


def test_normalize_volumes_from_section_and_categories() -> None:
    scraper = QuickScraper()
    records = [
        r | {"source_url": "https://assets.quick.fr/x.pdf"} for r in parse_pages([page_one(), page_two()])
    ]
    products = {p.slug: p for p in scraper.normalize(records)}
    coca = products["coca-cola"]
    assert coca.category is Category.BOISSON_FROIDE
    assert [v.label for v in coca.variants] == ["20 cl", "50 cl"]
    burger = products["mega-giant"]
    assert burger.category is Category.BURGER
    serving = burger.variants[0].nutrition[0]
    assert (serving.energy_kcal, serving.energy_kj, serving.protein_g, serving.flags) == (859, 3590, 46, {})


def test_find_pdf_url() -> None:
    html = (
        '..."nutritional_values":{"data":{"id":1,"attributes":{"name":"Decl.pdf","hash":"h",'
        '"url":"https://assets.quick.fr/Decl_Nut_QUICK_2026_abc.pdf","previewUrl":null}}}...'
    )
    assert find_pdf_url(html) == "https://assets.quick.fr/Decl_Nut_QUICK_2026_abc.pdf"
    assert (
        find_pdf_url('<a href="https://assets.quick.fr/Decl_Nut_X.pdf">')
        == "https://assets.quick.fr/Decl_Nut_X.pdf"
    )
    with pytest.raises(ParseError):
        find_pdf_url("<html></html>")


RECORDED = sorted(Path(__file__).parent.glob("fixtures/quick/recorded/*/manifest.json"))


@pytest.mark.skipif(not RECORDED, reason="no recorded Quick PDF (run `nutri record quick`)")
def test_recorded_pdf_still_parses() -> None:
    from nutrifast_scrapers.archive import load_snapshot

    scraper = QuickScraper()
    products = scraper.normalize(scraper.parse(load_snapshot(RECORDED[-1].parent)))
    assert len(products) > 100


def test_fetch_follows_the_pdf_link_of_the_home_page() -> None:
    import httpx

    from nutrifast_scrapers.http import PoliteHttpClient

    requested: list[str] = []
    home = (
        '"nutritional_values":{"data":{"id":1,"attributes":{"url":"https://assets.quick.fr/Decl_Nut_A.pdf"}}}'
    )

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(f"{request.url.host}{request.url.path}")
        if request.url.path == "/robots.txt":
            return httpx.Response(
                403 if request.url.host == "assets.quick.fr" else 200, text="User-agent: *\nAllow: /"
            )
        if request.url.host == "assets.quick.fr":
            return httpx.Response(200, content=b"%PDF-1.7 fake", headers={"content-type": "application/pdf"})
        return httpx.Response(200, text=home, headers={"content-type": "text/html"})

    client = PoliteHttpClient(transport=httpx.MockTransport(handler), sleep=lambda s: None)
    fetched = QuickScraper().fetch(client)
    assert requested == [
        "www.quick.fr/robots.txt",
        "www.quick.fr/",
        "assets.quick.fr/robots.txt",
        "assets.quick.fr/Decl_Nut_A.pdf",
    ]
    assert fetched[1].content.startswith(b"%PDF")
