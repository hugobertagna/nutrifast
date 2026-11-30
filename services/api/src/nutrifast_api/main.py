"""FastAPI application: read-only access to fast-food nutrition data (PLAN.md §10, phase 2).

Run locally with ``uv run uvicorn nutrifast_api.main:app --reload`` (needs the database:
``npx supabase@3.4.0 start``). Interactive docs: http://127.0.0.1:8000/docs
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from nutrifast_api import __version__, repository
from nutrifast_api.db import create_pool
from nutrifast_api.middleware import CacheMiddleware, RateLimitMiddleware
from nutrifast_api.schemas import (
    Brand,
    BrandRef,
    CategoryCount,
    Freshness,
    HistoryEntry,
    Item,
    Nutrition,
    Page,
    Product,
    SortOrder,
    Source,
    Variant,
)
from nutrifast_api.settings import Settings
from nutrifast_core.models import Basis, Category

MAX_LIMIT = 100


class Health(BaseModel):
    """Health check payload."""

    status: str
    version: str


def get_conn(request: Request) -> Iterator[repository.Conn]:
    """Borrow a read-only connection from the application pool."""
    with request.app.state.pool.connection() as conn:
        yield conn


ConnDep = Annotated[repository.Conn, Depends(get_conn)]


def _nutrition(row: dict[str, Any]) -> Nutrition:
    return Nutrition(
        basis=row["basis"],
        **{c: (float(row[c]) if row[c] is not None else None) for c in repository.VALUE_COLUMNS},
        flags=row["flags"] or {},
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application (a factory, so tests can inject settings)."""
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.pool = create_pool(settings.database_url, settings.pool_max_size)
        try:
            yield
        finally:
            app.state.pool.close()

    app = FastAPI(
        title="NutriFast API",
        version=__version__,
        description=(
            "Valeurs nutritionnelles indicatives des produits des fast-foods en France, relevées sur "
            "les sources officielles des enseignes. Lecture seule."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(CacheMiddleware, max_age_s=settings.cache_max_age_s)
    app.add_middleware(RateLimitMiddleware, per_minute=settings.rate_limit_per_minute)
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET"], allow_headers=["*"]
    )

    hidden = settings.hidden_legal_statuses

    def to_brand(row: dict[str, Any]) -> Brand:
        last = row["last_updated"]
        stale = last is None or datetime.now(UTC) - last > timedelta(days=settings.stale_after_days)
        return Brand(
            slug=row["slug"],
            name=row["name"],
            website=row["website"],
            product_count=int(row["product_count"]),
            published_fields=list(row["published_fields"]),
            last_updated=last,
            source_note=row["source_note"],
            last_run_status=row["last_run_status"],
            is_stale=stale,
        )

    def to_page(rows: list[dict[str, Any]], total: int, offset: int, limit: int) -> Page:
        items = [
            Item(
                product_id=r["product_id"],
                product_slug=r["product_slug"],
                product_name=r["product_name"],
                variant_id=r["variant_id"],
                variant_label=r["variant_label"],
                size_code=r["size_code"],
                is_default=r["is_default"],
                category=r["category"],
                brand=BrandRef(slug=r["brand_slug"], name=r["brand_name"]),
                serving_g=float(r["serving_g"]) if r["serving_g"] is not None else None,
                image_url=r["image_url"] if settings.show_images else None,
                nutrition=_nutrition(r),
                protein_pct=float(r["protein_pct"]) if r["protein_pct"] is not None else None,
                source=Source(url=r["source_url"], measured_at=r["measured_at"]),
            )
            for r in rows
        ]
        next_offset = offset + limit
        return Page(
            items=items,
            total=total,
            next_cursor=repository.encode_cursor(next_offset) if next_offset < total else None,
        )

    def offset_from(cursor: str | None) -> int:
        try:
            return repository.decode_cursor(cursor)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Curseur invalide") from exc

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        """Send humans to the interactive documentation."""
        return RedirectResponse("/docs")

    @app.get("/health", tags=["meta"])
    def health() -> Health:
        """Liveness probe (does not touch the database)."""
        return Health(status="ok", version=__version__)

    @app.get("/brands", tags=["brands"])
    def brands(conn: ConnDep) -> list[Brand]:
        """List brands with their number of products and the date of their last update."""
        return [to_brand(r) for r in repository.list_brands(conn, hidden)]

    @app.get("/brands/{slug}/products", tags=["brands"])
    def brand_products(
        conn: ConnDep,
        slug: str,
        category: Annotated[Category | None, Query()] = None,
        basis: Basis = Basis.PER_SERVING,
        sort: SortOrder = SortOrder.NAME_ASC,
        limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = 50,
        cursor: str | None = None,
    ) -> Page:
        """Products of a brand (default variant of each product), optionally for one category."""
        if not repository.brand_exists(conn, slug, hidden):
            raise HTTPException(status_code=404, detail="Enseigne inconnue")
        offset = offset_from(cursor)
        query = repository.ItemQuery(
            brands=[slug],
            categories=[category] if category else None,
            basis=basis,
            default_only=True,
            sort=sort,
            limit=limit,
            offset=offset,
        )
        rows, total = repository.search_items(conn, query, hidden)
        return to_page(rows, total, offset, limit)

    @app.get("/search", tags=["products"])
    def search(
        conn: ConnDep,
        q: Annotated[
            str | None, Query(max_length=100, description="Texte libre, tolérant aux fautes")
        ] = None,
        brand: Annotated[list[str] | None, Query(description="Slug(s) d'enseigne")] = None,
        category: Annotated[list[Category] | None, Query()] = None,
        basis: Basis = Basis.PER_SERVING,
        min_kcal: Annotated[float | None, Query(ge=0)] = None,
        max_kcal: Annotated[float | None, Query(ge=0)] = None,
        min_protein_g: Annotated[float | None, Query(ge=0)] = None,
        min_protein_pct: Annotated[
            float | None,
            Query(ge=0, le=100, description="Part minimale de l'énergie venant des protéines (%)"),
        ] = None,
        max_sugars_g: Annotated[float | None, Query(ge=0)] = None,
        max_salt_g: Annotated[float | None, Query(ge=0)] = None,
        default_only: Annotated[
            bool, Query(description="Une ligne par produit (variante par défaut)")
        ] = False,
        sort: SortOrder = SortOrder.RELEVANCE,
        limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = 20,
        cursor: str | None = None,
    ) -> Page:
        """Search variants with filters. Values are compared on the requested ``basis``.

        Without ``q``, ``relevance`` falls back to alphabetical order.
        """
        offset = offset_from(cursor)
        query = repository.ItemQuery(
            q=q,
            brands=brand,
            categories=category,
            basis=basis,
            min_kcal=min_kcal,
            max_kcal=max_kcal,
            min_protein_g=min_protein_g,
            min_protein_pct=min_protein_pct,
            max_sugars_g=max_sugars_g,
            max_salt_g=max_salt_g,
            default_only=default_only,
            sort=sort,
            limit=limit,
            offset=offset,
        )
        rows, total = repository.search_items(conn, query, hidden)
        return to_page(rows, total, offset, limit)

    @app.get("/categories", tags=["products"])
    def categories(conn: ConnDep, brand: str | None = None) -> list[CategoryCount]:
        """Count available products per category, optionally for one brand."""
        return [CategoryCount(**r) for r in repository.list_categories(conn, hidden, brand)]

    @app.get("/products/{product_id}", tags=["products"])
    def product(conn: ConnDep, product_id: UUID) -> Product:
        """Full product sheet: variants, current values per basis, source and date."""
        rows = repository.get_product(conn, product_id, hidden)
        if not rows:
            raise HTTPException(status_code=404, detail="Produit inconnu")
        first = rows[0]
        variants: dict[UUID, Variant] = {}
        measured = [r["valid_from"] for r in rows if r["valid_from"] is not None]
        for r in rows:
            if r["variant_id"] is None:
                continue
            variant = variants.setdefault(
                r["variant_id"],
                Variant(
                    id=r["variant_id"],
                    label=r["label"],
                    size_code=r["size_code"],
                    is_default=r["is_default"],
                    serving_g=float(r["serving_g"]) if r["serving_g"] is not None else None,
                    attributes={k: v for k, v in (r["attributes"] or {}).items() if k != "external_id"},
                    nutrition=[],
                ),
            )
            if r["basis"] is not None:
                variant.nutrition.append(_nutrition(r))
        return Product(
            id=first["id"],
            slug=first["slug"],
            name=first["name"],
            category=first["category"],
            kind=first["kind"],
            is_available=first["is_available"],
            brand=BrandRef(slug=first["brand_slug"], name=first["brand_name"]),
            image_url=first["image_url"] if settings.show_images else None,
            variants=[v for v in variants.values() if v.nutrition],
            source=Source(
                url=next((r["source_url"] for r in rows if r["source_url"]), first["product_url"]),
                measured_at=max(measured) if measured else datetime.now(UTC),
            ),
        )

    @app.get("/products/{product_id}/history", tags=["products"])
    def history(conn: ConnDep, product_id: UUID) -> list[HistoryEntry]:
        """Every value set of the product's variants, newest first (changes over time)."""
        rows = repository.get_history(conn, product_id, hidden)
        if not rows:
            raise HTTPException(status_code=404, detail="Produit inconnu")
        return [
            HistoryEntry(
                variant_label=r["variant_label"],
                nutrition=_nutrition(r),
                valid_from=r["valid_from"],
                valid_to=r["valid_to"],
            )
            for r in rows
        ]

    @app.get("/meta/freshness", tags=["meta"])
    def freshness(conn: ConnDep) -> Freshness:
        """Last update of every brand and the disclaimer to display."""
        return Freshness(
            stale_after_days=settings.stale_after_days,
            brands=[to_brand(r) for r in repository.list_brands(conn, hidden)],
        )

    @app.exception_handler(psycopg.OperationalError)
    async def database_down(request: Request, exc: psycopg.OperationalError) -> Any:
        from fastapi.responses import JSONResponse

        return JSONResponse({"detail": "Base de données indisponible"}, status_code=503)

    return app


app = create_app()
