"""Export the OpenAPI contract to ``services/api/openapi.json``.

The mobile app generates its TypeScript client from this file (``npm run gen:api``). A test fails
when the committed file is out of date: run ``uv run python -m nutrifast_api.openapi`` after
changing an endpoint or a schema.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from nutrifast_api.main import create_app
from nutrifast_api.settings import Settings

OPENAPI_PATH = Path(__file__).resolve().parents[2] / "openapi.json"


def render() -> str:
    """Return the OpenAPI document as stable, pretty-printed JSON."""
    schema: dict[str, Any] = create_app(Settings()).openapi()
    return json.dumps(schema, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def main() -> int:
    """Write the OpenAPI document next to the API package."""
    OPENAPI_PATH.write_text(render(), encoding="utf-8", newline="\n")
    print(f"wrote {OPENAPI_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
