"""PostgreSQL connection pool. Every connection is read-only: the API never writes."""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def _configure(conn: psycopg.Connection[Any]) -> None:
    conn.autocommit = True
    # Session-level guard: any write attempt fails, whatever the database role allows.
    conn.execute("set default_transaction_read_only = on")
    conn.execute("set statement_timeout = '5s'")


def create_pool(database_url: str, max_size: int) -> ConnectionPool[psycopg.Connection[dict[str, Any]]]:
    """Open a pool of read-only connections returning rows as dicts."""
    return ConnectionPool(
        database_url,
        min_size=1,
        max_size=max_size,
        kwargs={"row_factory": dict_row},
        configure=_configure,
        open=True,
        name="nutrifast-api",
    )
