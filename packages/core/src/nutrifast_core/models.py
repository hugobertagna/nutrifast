"""Domain enums and models shared by scrapers, pipeline and API.

Every enum here mirrors a ``CHECK`` constraint in ``supabase/migrations``.
``tests/test_models.py`` keeps both sides in sync.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Category(StrEnum):
    """Closed list of product categories (PLAN.md §6.3)."""

    BURGER = "burger"
    SANDWICH_WRAP = "sandwich_wrap"
    POULET = "poulet"
    TACOS = "tacos"
    PIZZA = "pizza"
    SALADE = "salade"
    ACCOMPAGNEMENT = "accompagnement"
    SAUCE = "sauce"
    BOISSON_FROIDE = "boisson_froide"
    BOISSON_CHAUDE = "boisson_chaude"
    DESSERT = "dessert"
    GLACE = "glace"
    PETIT_DEJEUNER = "petit_dejeuner"
    ENFANT = "enfant"
    COMPOSANT = "composant"
    AUTRE = "autre"


class ProductKind(StrEnum):
    """Whether a product is sold as is, is a building block, or is a bundle."""

    ITEM = "item"
    COMPONENT = "component"
    MENU = "menu"


class SizeCode(StrEnum):
    """Normalized size of a product variant (``NA`` when the brand has no sizes)."""

    XS = "XS"
    S = "S"
    M = "M"
    L = "L"
    XL = "XL"
    NA = "NA"


class Basis(StrEnum):
    """Reference quantity the nutrition values are expressed for."""

    PER_SERVING = "per_serving"
    PER_100G = "per_100g"


class SourceKind(StrEnum):
    """How a brand's data is obtained."""

    HTML = "html"
    JSON = "json"
    PDF = "pdf"
    PLAYWRIGHT = "playwright"
    MANUAL = "manual"


class LegalStatus(StrEnum):
    """Outcome of the per-brand legal review (PLAN.md §9.6)."""

    GO = "go"
    GO_RESERVE = "go_reserve"
    MANUAL_ONLY = "manual_only"
    NO_GO = "no_go"


class RunStatus(StrEnum):
    """Lifecycle and outcome of a scrape run (PLAN.md §8.2)."""

    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    SUSPECT = "suspect"
    BLOCKED = "blocked"
    FAILED = "failed"


class RunTrigger(StrEnum):
    """What started a scrape run."""

    CRON = "cron"
    MANUAL = "manual"
    CI = "ci"


class Severity(StrEnum):
    """Severity of a data quality issue."""

    INFO = "info"
    WARN = "warn"
    ERROR = "error"


class NutritionField(StrEnum):
    """Nutrition columns a brand may publish (values of ``brands.published_fields``)."""

    ENERGY_KCAL = "energy_kcal"
    ENERGY_KJ = "energy_kj"
    PROTEIN_G = "protein_g"
    CARBS_G = "carbs_g"
    SUGARS_G = "sugars_g"
    FAT_G = "fat_g"
    SAT_FAT_G = "sat_fat_g"
    FIBER_G = "fiber_g"
    SALT_G = "salt_g"


DEFAULT_PUBLISHED_FIELDS: frozenset[NutritionField] = frozenset(
    {
        NutritionField.ENERGY_KCAL,
        NutritionField.PROTEIN_G,
        NutritionField.CARBS_G,
        NutritionField.FAT_G,
    }
)
"""Fields required by default when a brand does not declare its own list."""


_NonNegative = Field(default=None, ge=0)


class NutritionValues(BaseModel):
    """Nutrition values for one variant on one basis. ``None`` means "not published"."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    basis: Basis
    energy_kcal: float | None = _NonNegative
    energy_kj: float | None = _NonNegative
    protein_g: float | None = _NonNegative
    carbs_g: float | None = _NonNegative
    sugars_g: float | None = _NonNegative
    fat_g: float | None = _NonNegative
    sat_fat_g: float | None = _NonNegative
    fiber_g: float | None = _NonNegative
    salt_g: float | None = _NonNegative
    flags: dict[str, list[str]] = Field(default_factory=dict)
    """Per-field markers, e.g. ``{"derived": ["energy_kj"], "lt_bound": ["fat_g"]}``."""

    def get(self, field: NutritionField) -> float | None:
        """Return the value of one nutrition field."""
        value: float | None = getattr(self, field.value)
        return value

    def missing(self, required: frozenset[NutritionField]) -> set[NutritionField]:
        """Return the required fields that have no value."""
        return {f for f in required if self.get(f) is None}

    def has_any_value(self) -> bool:
        """Whether at least one nutrition field is filled."""
        return any(self.get(f) is not None for f in NutritionField)


class NormalizedVariant(BaseModel):
    """One sellable size/version of a product, with its nutrition values per basis."""

    model_config = ConfigDict(extra="forbid")

    label: str
    size_code: SizeCode = SizeCode.NA
    attributes: dict[str, str | int | float] = Field(default_factory=dict)
    serving_g: float | None = Field(default=None, gt=0)
    is_default: bool = False
    nutrition: list[NutritionValues]


class NormalizedProduct(BaseModel):
    """Brand-agnostic product, output of ``BaseScraper.normalize()``."""

    model_config = ConfigDict(extra="forbid")

    external_id: str | None = None
    name: str
    name_normalized: str
    slug: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    category: Category = Category.AUTRE
    kind: ProductKind = ProductKind.ITEM
    source_url: str
    image_url: str | None = None
    """Image hosted by the brand (linked, never copied)."""
    variants: list[NormalizedVariant]
