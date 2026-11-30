"""API pieces that need no database."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nutrifast_api.middleware import CacheMiddleware, RateLimitMiddleware
from nutrifast_api.repository import decode_cursor, encode_cursor
from nutrifast_api.settings import Settings


def test_cursor_round_trip() -> None:
    assert decode_cursor(encode_cursor(40)) == 40
    assert decode_cursor(None) == 0
    for bad in ["zz", "e30", encode_cursor(-1)]:
        with pytest.raises(ValueError, match="invalid cursor"):
            decode_cursor(bad)


def test_settings_accept_comma_separated_lists(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NUTRIFAST_HIDDEN_LEGAL_STATUSES", "go_reserve, manual_only")
    monkeypatch.setenv("NUTRIFAST_CORS_ORIGINS", "https://a.test,https://b.test")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@h/db")
    settings = Settings()
    assert settings.hidden_legal_statuses == ["go_reserve", "manual_only"]
    assert settings.cors_origins == ["https://a.test", "https://b.test"]
    assert settings.database_url == "postgresql://u@h/db"


def tiny_app() -> FastAPI:
    app = FastAPI()

    @app.get("/data")
    def data() -> dict[str, int]:
        return {"value": 1}

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def test_cache_middleware_sets_etag_and_answers_304() -> None:
    app = tiny_app()
    app.add_middleware(CacheMiddleware, max_age_s=60)
    client = TestClient(app)
    first = client.get("/data")
    assert first.json() == {"value": 1}
    assert first.headers["cache-control"] == "public, max-age=60"
    etag = first.headers["etag"]
    second = client.get("/data", headers={"if-none-match": etag})
    assert second.status_code == 304 and second.content == b""
    assert "etag" not in client.get("/health").headers


def test_rate_limit_per_ip_and_window() -> None:
    now = {"t": 0.0}
    app = tiny_app()
    app.add_middleware(RateLimitMiddleware, per_minute=3, clock=lambda: now["t"])
    client = TestClient(app)
    assert [client.get("/data").status_code for _ in range(4)] == [200, 200, 200, 429]
    assert client.get("/health").status_code == 200  # never limited
    blocked = client.get("/data")
    assert int(blocked.headers["retry-after"]) > 0
    now["t"] = 61.0  # next minute
    assert client.get("/data").status_code == 200
