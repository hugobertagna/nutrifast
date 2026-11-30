"""FastAPI application.

Phase 0 only ships the health check. Product endpoints arrive in phase 2 (PLAN.md §10).
Run locally with ``uv run uvicorn nutrifast_api.main:app --reload``.
"""

from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel

from nutrifast_api import __version__

app = FastAPI(
    title="NutriFast API",
    version=__version__,
    description="Valeurs nutritionnelles indicatives des fast-foods en France.",
)


class Health(BaseModel):
    """Health check payload."""

    status: str
    version: str


@app.get("/health", tags=["meta"])
def health() -> Health:
    """Liveness probe."""
    return Health(status="ok", version=__version__)
