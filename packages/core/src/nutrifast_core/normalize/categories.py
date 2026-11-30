"""Keyword-based category fallback (PLAN.md §6.3, step 3)."""

from __future__ import annotations

import re

from nutrifast_core.models import Category
from nutrifast_core.normalize.names import normalize_for_match

# Order matters: the first matching rule wins. Patterns run on normalize_for_match() output.
_RULE_SOURCE: list[tuple[str, Category]] = [
    (r"\bsauces?\b|\bdosette\b|\bketchup\b|\bmayonnaise\b|\bsqueeze\b", Category.SAUCE),
    (
        r"\bsundae\b|\bfusion\b|(?<!the )\bglace\b|\bmix mania\b|\bice burger\b|\bice gaufre\b"
        r"|\bmc ?flurry\b|\bsofty\b",
        Category.GLACE,
    ),
    (r"\bmilk ?shake\b|\bshake\b", Category.DESSERT),
    (
        r"\bcafe\b|\bexpresso\b|\bespresso\b|\bcappuccino\b|\blatte\b|\bthes?\b(?! glace)"
        r"|\bchocolat chaud\b|\bmocha\b"
        r"|\bmocaccino\b|\bcacao",
        Category.BOISSON_CHAUDE,
    ),
    (
        r"\bcoca\b|\bfanta\b|\bsprite\b|\bfuze\b|\blipton\b|\boasis\b|\bvittel\b|\bperrier\b"
        r"|\bjus\b|\bnectar\b|\bsoda\b|\bschweppes\b|\bred bull\b|\btropicana\b|\bminute maid\b"
        r"|\beau\b|\bice tea\b|\blimonade\b|\bpepsi\b|\bcristaline\b|\bcapri sun\b|\bfrappe\b"
        r"|\bfizz\b|\bthe glace\b",
        Category.BOISSON_FROIDE,
    ),
    (
        r"\bcookie\b|\bdonut\b|\bmuffin\b|\bbrownie\b|\bmadeleine\b|\bbeignets?\b|\bchurros\b"
        r"|\bgaufre\b|\bpancakes?\b|\bcompote\b|\bpom potes\b|\byaourt\b|\bfruits\b|\btarte\b"
        r"|\bmoelleux\b|\bpops\b|\bcrepe\b",
        Category.DESSERT,
    ),
    (r"\bsalade\b|\bbowl\b", Category.SALADE),
    (
        r"\bfrites\b|\bfries\b|\bpotatoes\b|\brustiques?\b|\bonion rings\b|\bchili cheese\b"
        r"|\bcrousty\b|\bgaufrette\b|\bmozza",
        Category.ACCOMPAGNEMENT,
    ),
    (r"\bwrap\b|\btortilla\b|\btoast\b|\bsandwich\b|\bpanini\b", Category.SANDWICH_WRAP),
    (
        r"\bnuggets\b|\btenders\b|\bwings\b|\bpoulet\b|\bchicken\b|\bbucket\b|\bkingbox\b",
        Category.POULET,
    ),
    (r"\btacos\b", Category.TACOS),
    (r"\bpizza\b", Category.PIZZA),
    (
        r"burger|whopper|\bking\b|\bgiant\b|\bsteakhouse\b|\bmaster\b|\bcbk\b|\bbbk\b|\bfish\b",
        Category.BURGER,
    ),
]
_RULES = [(re.compile(pattern), category) for pattern, category in _RULE_SOURCE]


def categorize(name: str) -> Category:
    """Guess a category from a product name; ``AUTRE`` when nothing matches."""
    key = normalize_for_match(name)
    for pattern, category in _RULES:
        if pattern.search(key):
            return category
    return Category.AUTRE
