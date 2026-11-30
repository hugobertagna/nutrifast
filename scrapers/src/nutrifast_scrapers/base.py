"""``BaseScraper`` contract and the scraper registry (PLAN.md §4.1).

Adding a brand means adding one module in ``nutrifast_scrapers.brands`` that defines one
``@register``-decorated subclass of :class:`BaseScraper`. Nothing else has to change.
"""

from __future__ import annotations

import importlib
import pkgutil
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from typing import Any, ClassVar

from nutrifast_core.models import (
    DEFAULT_PUBLISHED_FIELDS,
    LegalStatus,
    NormalizedProduct,
    NutritionField,
    SourceKind,
)
from nutrifast_scrapers.http import DEFAULT_MIN_DELAY_S, PoliteHttpClient, RawDocument

RawProduct = Mapping[str, Any]
"""Brand-specific, loosely typed record produced by ``parse()``."""


class ParseError(ValueError):
    """The document does not have the structure the parser expects (site probably changed)."""


class BaseScraper(ABC):
    """Template for a brand scraper: ``fetch`` (network) → ``parse`` (pure) → ``normalize`` (pure)."""

    slug: ClassVar[str]
    display_name: ClassVar[str]
    website: ClassVar[str]
    source_kind: ClassVar[SourceKind]
    legal_status: ClassVar[LegalStatus]
    allowed_hosts: ClassVar[frozenset[str]]
    scraper_version: ClassVar[str]
    published_fields: ClassVar[frozenset[NutritionField]] = DEFAULT_PUBLISHED_FIELDS
    min_delay_s: ClassVar[float] = DEFAULT_MIN_DELAY_S
    source_note: ClassVar[str | None] = None

    @abstractmethod
    def fetch(self, client: PoliteHttpClient) -> list[RawDocument]:
        """Download the raw documents. The only method allowed to touch the network."""

    @abstractmethod
    def parse(self, docs: Sequence[RawDocument]) -> list[RawProduct]:
        """Turn raw documents into brand-specific records. Must not use the network.

        Raises:
            ParseError: when the documents do not have the expected structure.

        """

    @abstractmethod
    def normalize(self, raw: Sequence[RawProduct]) -> list[NormalizedProduct]:
        """Map brand records to the shared schema. Must not use the network."""

    def get(self, client: PoliteHttpClient, url: str) -> RawDocument:
        """Fetch ``url`` restricted to this scraper's allowed hosts."""
        return client.get(url, allowed_hosts=self.allowed_hosts)


_REGISTRY: dict[str, type[BaseScraper]] = {}


def register[S: type[BaseScraper]](cls: S) -> S:
    """Class decorator adding a scraper to the registry under its ``slug``."""
    if cls.slug in _REGISTRY and _REGISTRY[cls.slug] is not cls:
        raise ValueError(f"duplicate scraper slug: {cls.slug}")
    _REGISTRY[cls.slug] = cls
    return cls


def discover() -> dict[str, type[BaseScraper]]:
    """Import every module of ``nutrifast_scrapers.brands`` and return the registry."""
    package = importlib.import_module("nutrifast_scrapers.brands")
    for module in pkgutil.iter_modules(package.__path__):
        importlib.import_module(f"{package.__name__}.{module.name}")
    return dict(sorted(_REGISTRY.items()))


def get_scraper(slug: str) -> BaseScraper:
    """Instantiate the scraper registered under ``slug``."""
    registry = discover()
    try:
        return registry[slug]()
    except KeyError:
        known = ", ".join(registry) or "none"
        raise KeyError(f"unknown brand {slug!r} (known: {known})") from None
