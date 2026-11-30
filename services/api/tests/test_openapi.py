from nutrifast_api.openapi import OPENAPI_PATH, render


def test_committed_openapi_is_up_to_date() -> None:
    assert OPENAPI_PATH.read_text(encoding="utf-8") == render(), (
        "services/api/openapi.json is stale: run `uv run python -m nutrifast_api.openapi` "
        "then `npm run gen:api` in apps/mobile"
    )


def test_contract_exposes_the_phase_2_endpoints() -> None:
    import json

    paths = set(json.loads(render())["paths"])
    assert paths == {
        "/health",
        "/brands",
        "/brands/{slug}/products",
        "/search",
        "/categories",
        "/products/{product_id}",
        "/products/{product_id}/history",
        "/meta/freshness",
    }
