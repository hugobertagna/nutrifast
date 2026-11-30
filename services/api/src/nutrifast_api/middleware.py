"""HTTP middlewares: conditional caching (ETag) and per-IP rate limiting."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

_NO_CACHE_PATHS = {"/health"}


class CacheMiddleware(BaseHTTPMiddleware):
    """Add ``ETag`` + ``Cache-Control`` to successful GET JSON responses; answer 304 on match.

    Data changes at most weekly, so short public caching is safe and spares the database.
    """

    def __init__(self, app: ASGIApp, max_age_s: int) -> None:
        """Wrap ``app``; ``max_age_s`` is the ``Cache-Control`` max-age."""
        super().__init__(app)
        self.max_age_s = max_age_s

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Compute a weak ETag from the body and honour ``If-None-Match``."""
        response = await call_next(request)
        if (
            request.method != "GET"
            or response.status_code != 200
            or request.url.path in _NO_CACHE_PATHS
            or not response.headers.get("content-type", "").startswith("application/json")
        ):
            return response
        body = b"".join([chunk async for chunk in response.body_iterator])  # type: ignore[attr-defined]
        etag = f'W/"{hashlib.sha1(body, usedforsecurity=False).hexdigest()}"'
        headers = dict(response.headers)
        headers.pop("content-length", None)
        headers["etag"] = etag
        headers["cache-control"] = f"public, max-age={self.max_age_s}"
        if etag in request.headers.get("if-none-match", ""):
            return Response(
                status_code=304, headers={"etag": etag, "cache-control": headers["cache-control"]}
            )
        return Response(content=body, status_code=200, headers=headers, media_type="application/json")


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed one-minute window per client IP (in memory, per process).

    Good enough for a single small instance; a shared store (Redis) or the reverse proxy should
    take over if the API is scaled out.
    """

    def __init__(self, app: ASGIApp, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        """Allow ``per_minute`` requests per IP and per minute (0 disables the limit)."""
        super().__init__(app)
        self.per_minute = per_minute
        self.clock = clock
        self._windows: dict[str, tuple[int, int]] = {}

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Reject with 429 once the client exceeded its quota for the current minute."""
        if self.per_minute <= 0 or request.url.path in _NO_CACHE_PATHS:
            return await call_next(request)
        ip = request.client.host if request.client else "unknown"
        window = int(self.clock() // 60)
        start, count = self._windows.get(ip, (window, 0))
        if start != window:
            start, count = window, 0
        count += 1
        self._windows[ip] = (start, count)
        if len(self._windows) > 10_000:  # forget old windows to bound memory
            self._windows = {k: v for k, v in self._windows.items() if v[0] == window}
        if count > self.per_minute:
            retry_after = int(60 - self.clock() % 60) + 1
            return JSONResponse(
                {"detail": "Trop de requêtes, réessayez dans une minute."},
                status_code=429,
                headers={"retry-after": str(retry_after)},
            )
        return await call_next(request)
