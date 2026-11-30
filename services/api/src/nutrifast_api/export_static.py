"""Export the API's public data as static JSON files for a server-less website.

The dataset is small (a few hundred products), so the web app can load it once and search,
filter and sort in the browser. Files are produced through the real API (same schemas, same
visibility rules), with images hidden unless ``--with-images`` is passed.

    uv run python -m nutrifast_api.export_static --out apps/mobile/public/data
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from fastapi.testclient import TestClient

from nutrifast_api.main import create_app
from nutrifast_api.settings import Settings


def _write(path: Path, payload: Any) -> int:
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    path.write_text(text, encoding="utf-8", newline="\n")
    return len(text.encode("utf-8"))


def export(out: Path, settings: Settings) -> dict[str, int]:
    """Write ``brands.json``, ``products.json`` and ``meta.json`` into ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    hidden = settings.hidden_legal_statuses
    with psycopg.connect(settings.database_url) as conn:
        ids = [
            str(row[0])
            for row in conn.execute(
                """
                select p.id from public.products p join public.brands b on b.id = p.brand_id
                where b.is_active and p.is_available and not (b.legal_status = any(%s))
                order by b.name, p.name
                """,
                (hidden,),
            ).fetchall()
        ]
    with TestClient(create_app(settings)) as client:
        brands = client.get("/brands").json()
        freshness = client.get("/meta/freshness").json()
        products = []
        for product_id in ids:
            response = client.get(f"/products/{product_id}")
            if response.status_code == 200 and response.json()["variants"]:
                products.append(response.json())
    sizes = {
        "brands.json": _write(out / "brands.json", brands),
        "products.json": _write(out / "products.json", products),
        "meta.json": _write(
            out / "meta.json",
            {
                "generated_at": datetime.now(UTC).isoformat(),
                "disclaimer": freshness["disclaimer"],
                "product_count": len(products),
                "images": settings.show_images,
            },
        ),
    }
    return sizes


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="output directory")
    parser.add_argument("--with-images", action="store_true", help="keep brand-hosted image URLs")
    parser.add_argument(
        "--hide",
        default="",
        help="comma-separated legal statuses to exclude (e.g. go_reserve)",
    )
    args = parser.parse_args(argv)
    settings = Settings(
        show_images=args.with_images,
        rate_limit_per_minute=0,
        hidden_legal_statuses=[s for s in args.hide.split(",") if s],
    )
    sizes = export(args.out, settings)
    for name, size in sizes.items():
        print(f"{name}: {size / 1024:.0f} KiB", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
