"""SQL queries. All user input goes through bound parameters; ORDER BY comes from a whitelist."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql

from nutrifast_api.schemas import SortOrder
from nutrifast_core.models import Basis, Category, NutritionField
from nutrifast_core.normalize.names import normalize_for_match

Conn = psycopg.Connection[dict[str, Any]]
VALUE_COLUMNS = [f.value for f in NutritionField]
PUBLISHED_RUN = "('success', 'partial')"
MIN_KCAL_FOR_RATIO = 50
"""Below this energy the protein share is meaningless (0.5 g in a 1 kcal drink = 200 %)."""

_ORDER: dict[SortOrder, sql.Composable] = {
    SortOrder.RELEVANCE: sql.SQL("relevance desc, product_name, variant_label"),
    SortOrder.KCAL_ASC: sql.SQL("energy_kcal asc nulls last, product_name, variant_label"),
    SortOrder.KCAL_DESC: sql.SQL("energy_kcal desc nulls last, product_name, variant_label"),
    SortOrder.PROTEIN_DESC: sql.SQL("protein_g desc nulls last, product_name, variant_label"),
    SortOrder.PROTEIN_RATIO_DESC: sql.SQL("protein_pct desc nulls last, product_name, variant_label"),
    SortOrder.NAME_ASC: sql.SQL("product_name, brand_name, variant_label"),
}


@dataclass(frozen=True, slots=True)
class ItemQuery:
    """Filters of the search / list endpoints."""

    q: str | None = None
    brands: list[str] | None = None
    categories: list[Category] | None = None
    basis: Basis = Basis.PER_SERVING
    min_kcal: float | None = None
    max_kcal: float | None = None
    min_protein_g: float | None = None
    min_protein_pct: float | None = None
    max_sugars_g: float | None = None
    max_salt_g: float | None = None
    default_only: bool = False
    sort: SortOrder = SortOrder.RELEVANCE
    limit: int = 20
    offset: int = 0


def encode_cursor(offset: int) -> str:
    """Opaque pagination cursor."""
    return base64.urlsafe_b64encode(json.dumps({"o": offset}).encode()).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> int:
    """Offset from a cursor; raises ``ValueError`` on a malformed cursor."""
    if not cursor:
        return 0
    padded = cursor + "=" * (-len(cursor) % 4)
    try:
        offset = int(json.loads(base64.urlsafe_b64decode(padded))["o"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("invalid cursor") from exc
    if offset < 0:
        raise ValueError("invalid cursor")
    return offset


_ITEMS_SQL = """
with items as (
  select
    p.id as product_id, p.slug as product_slug, p.name as product_name, p.category, p.image_url,
    b.slug as brand_slug, b.name as brand_name,
    v.id as variant_id, v.label as variant_label, v.size_code, v.is_default, v.serving_g,
    n.basis, {values}, n.flags, n.source_url, n.valid_from as measured_at,
    case when n.energy_kcal >= %(min_kcal_for_ratio)s and n.protein_g is not null
         then round(400 * n.protein_g / n.energy_kcal, 1) end as protein_pct,
    case when %(q)s::text is null then 0
         else greatest(
           ts_rank(p.search_vector, websearch_to_tsquery('french', public.immutable_unaccent(%(q)s))),
           extensions.word_similarity(%(qn)s, p.name_normalized)
         ) end as relevance
  from public.nutrition_facts n
  join public.product_variants v on v.id = n.variant_id
  join public.products p on p.id = v.product_id
  join public.brands b on b.id = p.brand_id
  where n.valid_to is null
    and n.basis = %(basis)s
    and b.is_active and p.is_available
    and not (b.legal_status = any(%(hidden)s))
    and (%(brands)s::text[] is null or b.slug = any(%(brands)s))
    and (%(categories)s::text[] is null or p.category = any(%(categories)s))
    and (%(min_kcal)s::numeric is null or n.energy_kcal >= %(min_kcal)s)
    and (%(max_kcal)s::numeric is null or n.energy_kcal <= %(max_kcal)s)
    and (%(min_protein)s::numeric is null or n.protein_g >= %(min_protein)s)
    and (%(max_sugars)s::numeric is null or n.sugars_g <= %(max_sugars)s)
    and (%(max_salt)s::numeric is null or n.salt_g <= %(max_salt)s)
    and (%(q)s::text is null
         or p.search_vector @@ websearch_to_tsquery('french', public.immutable_unaccent(%(q)s))
         or extensions.word_similarity(%(qn)s, p.name_normalized) >= 0.45
         or p.name_normalized like '%%' || %(qn)s || '%%')
),
picked as (
  select distinct on (product_id) * from items
  order by product_id, is_default desc, variant_label
),
filtered as (
  select * from {source}
  where (%(min_protein_pct)s::numeric is null or protein_pct >= %(min_protein_pct)s)
)
select *, count(*) over () as total from filtered
order by {order}
limit %(limit)s offset %(offset)s
"""


def search_items(conn: Conn, query: ItemQuery, hidden: list[str]) -> tuple[list[dict[str, Any]], int]:
    """Run the item query; returns rows and the total number of matches."""
    q = query.q.strip() if query.q and query.q.strip() else None
    statement = sql.SQL(_ITEMS_SQL).format(
        values=sql.SQL(", ").join(sql.SQL("n.") + sql.Identifier(c) for c in VALUE_COLUMNS),
        source=sql.Identifier("picked" if query.default_only else "items"),
        order=_ORDER[query.sort if q or query.sort is not SortOrder.RELEVANCE else SortOrder.NAME_ASC],
    )
    params = {
        "q": q,
        "qn": normalize_for_match(q) if q else None,
        "basis": query.basis.value,
        "hidden": hidden,
        "brands": query.brands or None,
        "categories": [c.value for c in query.categories] if query.categories else None,
        "min_kcal": query.min_kcal,
        "max_kcal": query.max_kcal,
        "min_protein": query.min_protein_g,
        "min_protein_pct": query.min_protein_pct,
        "max_sugars": query.max_sugars_g,
        "max_salt": query.max_salt_g,
        "min_kcal_for_ratio": MIN_KCAL_FOR_RATIO,
        "limit": query.limit,
        "offset": query.offset,
    }
    rows = conn.execute(statement, params).fetchall()
    total = int(rows[0]["total"]) if rows else 0
    return rows, total


_BRANDS_SQL = """
select
  b.slug, b.name, b.website, b.published_fields, b.source_note,
  (select count(*) from public.products p where p.brand_id = b.id and p.is_available) as product_count,
  (select max(r.finished_at) from public.scrape_runs r
     where r.brand_id = b.id and r.status in {published}) as last_updated,
  (select r.status from public.scrape_runs r where r.brand_id = b.id
     order by r.started_at desc limit 1) as last_run_status
from public.brands b
where b.is_active and not (b.legal_status = any(%(hidden)s))
order by b.name
"""


def list_brands(conn: Conn, hidden: list[str]) -> list[dict[str, Any]]:
    """Active brands with product counts and last publication date."""
    statement = sql.SQL(_BRANDS_SQL).format(published=sql.SQL(PUBLISHED_RUN))
    return conn.execute(statement, {"hidden": hidden}).fetchall()


def list_categories(conn: Conn, hidden: list[str], brand: str | None) -> list[dict[str, Any]]:
    """Count available products per category."""
    return conn.execute(
        """
        select p.category, count(*) as product_count
        from public.products p join public.brands b on b.id = p.brand_id
        where p.is_available and b.is_active and not (b.legal_status = any(%(hidden)s))
          and (%(brand)s::text is null or b.slug = %(brand)s)
        group by p.category order by product_count desc, p.category
        """,
        {"hidden": hidden, "brand": brand},
    ).fetchall()


def get_product(conn: Conn, product_id: UUID, hidden: list[str]) -> list[dict[str, Any]]:
    """One row per (variant, basis) of a product with its current values (empty if not found)."""
    values = sql.SQL(", ").join(sql.SQL("n.") + sql.Identifier(c) for c in VALUE_COLUMNS)
    statement = sql.SQL(
        """
        select
          p.id, p.slug, p.name, p.category, p.kind, p.is_available, p.source_url as product_url, p.image_url,
          b.slug as brand_slug, b.name as brand_name,
          v.id as variant_id, v.label, v.size_code, v.is_default, v.serving_g, v.attributes,
          n.basis, {values}, n.flags, n.source_url, n.valid_from
        from public.products p
        join public.brands b on b.id = p.brand_id
        left join public.product_variants v on v.product_id = p.id
        left join public.nutrition_facts n on n.variant_id = v.id and n.valid_to is null
        where p.id = %(id)s and b.is_active and not (b.legal_status = any(%(hidden)s))
        order by v.is_default desc, v.label, n.basis desc
        """
    ).format(values=values)
    return conn.execute(statement, {"id": product_id, "hidden": hidden}).fetchall()


def get_history(conn: Conn, product_id: UUID, hidden: list[str]) -> list[dict[str, Any]]:
    """Every value set (current and past) of every variant of a product."""
    values = sql.SQL(", ").join(sql.SQL("n.") + sql.Identifier(c) for c in VALUE_COLUMNS)
    statement = sql.SQL(
        """
        select v.label as variant_label, n.basis, {values}, n.flags, n.valid_from, n.valid_to
        from public.nutrition_facts n
        join public.product_variants v on v.id = n.variant_id
        join public.products p on p.id = v.product_id
        join public.brands b on b.id = p.brand_id
        where p.id = %(id)s and b.is_active and not (b.legal_status = any(%(hidden)s))
        order by v.label, n.basis, n.valid_from desc
        """
    ).format(values=values)
    return conn.execute(statement, {"id": product_id, "hidden": hidden}).fetchall()


def brand_exists(conn: Conn, slug: str, hidden: list[str]) -> bool:
    """Whether an active, visible brand has this slug."""
    row = conn.execute(
        "select 1 from public.brands where slug = %s and is_active and not (legal_status = any(%s))",
        (slug, hidden),
    ).fetchone()
    return row is not None
