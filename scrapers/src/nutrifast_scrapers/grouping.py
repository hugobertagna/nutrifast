"""Group brand items into products with size variants (shared by brand modules)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from nutrifast_core.models import (
    Category,
    NormalizedProduct,
    NormalizedVariant,
    NutritionValues,
    ProductKind,
    SizeCode,
)
from nutrifast_core.normalize.names import normalize_for_match, slugify
from nutrifast_core.normalize.variants import VariantSplit

_SIZE_ORDER = {
    SizeCode.XS: 0,
    SizeCode.S: 1,
    SizeCode.M: 2,
    SizeCode.L: 3,
    SizeCode.XL: 4,
    SizeCode.NA: 5,
}


@dataclass(slots=True)
class Item:
    """One brand item already split into base name + variant, with its nutrition rows."""

    split: VariantSplit
    nutrition: list[NutritionValues]
    category: Category
    source_url: str
    external_id: str | None = None
    kind: ProductKind = ProductKind.ITEM
    serving_g: float | None = None
    extra_attributes: dict[str, str | int | float] = field(default_factory=dict)
    image_url: str | None = None


def _variant_sort_key(v: NormalizedVariant) -> tuple[int, float, str]:
    numeric = v.attributes.get("volume_cl", v.attributes.get("pieces", 0))
    return (
        _SIZE_ORDER[v.size_code],
        float(numeric) if isinstance(numeric, int | float) else 0.0,
        v.label,
    )


def group_items(items: Iterable[Item]) -> tuple[list[NormalizedProduct], list[str]]:
    """Merge items sharing the same base name into one product with several variants.

    Returns the products and human-readable warnings (duplicate variant labels are dropped,
    keeping the first occurrence).
    """
    groups: dict[str, list[Item]] = {}
    for item in items:
        groups.setdefault(slugify(item.split.base_name), []).append(item)

    products: list[NormalizedProduct] = []
    warnings: list[str] = []
    for slug, members in groups.items():
        if not slug:
            warnings.append(f"empty name skipped: {members[0].split}")
            continue
        variants: dict[str, NormalizedVariant] = {}
        for item in members:
            label = item.split.label
            if label in variants:
                warnings.append(f"{slug}: duplicate variant {label!r} ignored")
                continue
            attributes = dict(item.split.attributes) | item.extra_attributes
            if item.external_id:
                attributes["external_id"] = item.external_id
            variants[label] = NormalizedVariant(
                label=label,
                size_code=item.split.size_code,
                attributes=attributes,
                serving_g=item.serving_g,
                nutrition=item.nutrition,
            )
        ordered = sorted(variants.values(), key=_variant_sort_key)
        medium = [v for v in ordered if v.size_code is SizeCode.M]
        default = next((v for v in medium if v.attributes.get("pate") == "Classique"), None) or (
            medium[0] if medium else ordered[0]
        )
        default.is_default = True
        first = members[0]
        image_url = next((m.image_url for m in members if m.image_url), None)
        products.append(
            NormalizedProduct(
                external_id=first.external_id if len(members) == 1 else None,
                name=first.split.base_name,
                name_normalized=normalize_for_match(first.split.base_name),
                slug=slug,
                category=first.category,
                kind=first.kind,
                source_url=first.source_url,
                image_url=image_url,
                variants=ordered,
            )
        )
    return products, warnings
