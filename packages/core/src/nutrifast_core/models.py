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

    def missing(self, required: frozenset[NutritionField]) -> set[NutritionField]:
        """Return the required fields that have no value."""
        return {f for f in required if getattr(self, f.value) is None}
