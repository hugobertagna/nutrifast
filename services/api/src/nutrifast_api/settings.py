"""Runtime configuration, read from environment variables."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_DATABASE_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


class Settings(BaseSettings):
    """API settings (``DATABASE_URL`` and ``NUTRIFAST_*`` variables).

    ``hidden_legal_statuses`` must contain ``go_reserve`` on any **public** deployment until the
    brands concerned have authorised publication (docs/legal-matrix.md). Lists are given as
    comma-separated strings, e.g. ``NUTRIFAST_HIDDEN_LEGAL_STATUSES=go_reserve``.
    """

    model_config = SettingsConfigDict(env_prefix="NUTRIFAST_", extra="ignore", populate_by_name=True)

    database_url: str = Field(default=DEFAULT_DATABASE_URL, validation_alias="DATABASE_URL")
    hidden_legal_statuses: Annotated[list[str], NoDecode] = Field(default_factory=list)
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["*"])
    rate_limit_per_minute: int = 120
    cache_max_age_s: int = 300
    stale_after_days: int = 21
    show_images: bool = True
    """Brand-hosted product images; set NUTRIFAST_SHOW_IMAGES=false on public deployments."""
    pool_max_size: int = 10

    @field_validator("hidden_legal_statuses", "cors_origins", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value
