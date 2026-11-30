"""Response models (the public contract, exported to ``openapi.json``)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field

from nutrifast_core.models import Basis, Category, ProductKind, SizeCode

DISCLAIMER = (
    "Valeurs indicatives, issues des informations publiées par l'enseigne. Les recettes peuvent "
    "varier. Se référer à l'enseigne pour toute information officielle, notamment sur les allergènes."
)


class Nutrition(BaseModel):
    """Current nutrition values of a variant for one basis."""

    basis: Basis
    energy_kcal: float | None
    energy_kj: float | None
    protein_g: float | None
    carbs_g: float | None
    sugars_g: float | None
    fat_g: float | None
    sat_fat_g: float | None
    fiber_g: float | None
    salt_g: float | None
    flags: dict[str, list[str]] = Field(
        default_factory=dict, description='e.g. {"derived": ["energy_kj"], "lt_bound": ["fat_g"]}'
    )


class Source(BaseModel):
    """Where and when the values were read."""

    url: str
    measured_at: datetime


class BrandRef(BaseModel):
    """Brand summary embedded in product responses."""

    slug: str
    name: str


class Brand(BrandRef):
    """A brand and the freshness of its data."""

    website: str
    product_count: int
    published_fields: list[str]
    last_updated: datetime | None = Field(description="End of the last published scrape run")
    source_note: str | None = Field(
        default=None, description="Where the data comes from, or why it is missing"
    )
    last_run_status: str | None = Field(
        default=None, description="Outcome of the latest scrape run (success, blocked...)"
    )
    is_stale: bool = Field(description="True when the data is older than the staleness threshold")


class Item(BaseModel):
    """A search/list result: one variant of a product with its nutrition on the requested basis."""

    product_id: UUID
    product_slug: str
    product_name: str
    variant_id: UUID
    variant_label: str
    size_code: SizeCode
    is_default: bool
    category: Category
    brand: BrandRef
    serving_g: float | None
    image_url: str | None = Field(default=None, description="Image hosted by the brand")
    nutrition: Nutrition
    protein_pct: float | None = Field(
        description="Share of energy from protein, in % (null under 50 kcal, where it is meaningless)"
    )
    source: Source


class Page(BaseModel):
    """A page of results. Pass ``next_cursor`` back as ``cursor`` to get the next page."""

    items: list[Item]
    total: int
    next_cursor: str | None


class Variant(BaseModel):
    """A size/version of a product with its current values per basis."""

    id: UUID
    label: str
    size_code: SizeCode
    is_default: bool
    serving_g: float | None
    attributes: dict[str, str | int | float]
    nutrition: list[Nutrition]


class Product(BaseModel):
    """Full product sheet."""

    id: UUID
    slug: str
    name: str
    category: Category
    kind: ProductKind
    is_available: bool
    brand: BrandRef
    image_url: str | None = None
    variants: list[Variant]
    source: Source
    disclaimer: str = DISCLAIMER


class HistoryEntry(BaseModel):
    """A past or current value set of a variant."""

    variant_label: str
    nutrition: Nutrition
    valid_from: datetime
    valid_to: datetime | None


class CategoryCount(BaseModel):
    """Number of available products in a category."""

    category: Category
    product_count: int


class Freshness(BaseModel):
    """Data freshness for every brand."""

    disclaimer: str = DISCLAIMER
    stale_after_days: int
    brands: list[Brand]


class SortOrder(StrEnum):
    """Sort orders accepted by the search endpoint."""

    RELEVANCE = "relevance"
    KCAL_ASC = "kcal_asc"
    KCAL_DESC = "kcal_desc"
    PROTEIN_DESC = "protein_desc"
    PROTEIN_RATIO_DESC = "protein_ratio_desc"
    NAME_ASC = "name_asc"
