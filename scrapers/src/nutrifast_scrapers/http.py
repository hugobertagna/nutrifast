"""Polite HTTP client: robots.txt, rate limit, identifiable user-agent, no evasion (PLAN.md §4.2, §9.1).

Every network access of every scraper goes through :class:`PoliteHttpClient`. It never rotates
IPs or user-agents and never retries an anti-bot challenge: a block is treated as a refusal.
"""

from __future__ import annotations

import hashlib
import logging
import os
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx

from nutrifast_scrapers.robots import Robots

log = logging.getLogger(__name__)

BOT_NAME = "NutriFastBot"
DEFAULT_USER_AGENT = f"{BOT_NAME}/0.1 (+https://github.com/hugobertagna/nutrifast)"
"""Overridable with the ``NUTRIFAST_USER_AGENT`` environment variable."""

DEFAULT_MIN_DELAY_S = 3.0
MAX_RETRY_AFTER_S = 60.0

_CHALLENGE_MARKERS = (
    b"captcha-delivery.com",  # DataDome
    b"cf-chl-",  # Cloudflare challenge
    b"<title>Just a moment...</title>",
    b"/cdn-cgi/challenge-platform/h/",
    b"_Incapsula_Resource",
    b"px-captcha",  # PerimeterX
)


class FetchError(RuntimeError):
    """The resource could not be fetched (network error, unexpected status)."""


class DisallowedError(FetchError):
    """The URL is forbidden by robots.txt or outside the scraper's allowed hosts."""


class NotFoundError(FetchError):
    """The page does not exist (HTTP 404 or 410), e.g. a stale sitemap or menu link."""


class BlockedError(FetchError):
    """The site refused the request (403 or anti-bot challenge). Never retried."""


@dataclass(frozen=True, slots=True)
class RawDocument:
    """A fetched document, archived as-is before parsing."""

    url: str
    status: int
    content_type: str
    content: bytes
    fetched_at: datetime

    @property
    def sha256(self) -> str:
        """Hex digest of the content, used to detect unchanged sources."""
        return hashlib.sha256(self.content).hexdigest()

    @property
    def text(self) -> str:
        """Content decoded as UTF-8 (replacement on invalid bytes)."""
        return self.content.decode("utf-8", errors="replace")


def _has_challenge_marker(response: httpx.Response) -> bool:
    if response.headers.get("x-datadome") and response.status_code >= 400:
        return True
    head = response.content[:20_000]
    return any(marker in head for marker in _CHALLENGE_MARKERS)


def _looks_like_challenge(response: httpx.Response) -> bool:
    return response.status_code == 403 or _has_challenge_marker(response)


class PoliteHttpClient:
    """Rate-limited, robots-aware HTTP client shared by all scrapers."""

    def __init__(
        self,
        *,
        user_agent: str | None = None,
        min_delay_s: float = DEFAULT_MIN_DELAY_S,
        timeout_s: float = 30.0,
        max_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Create a client. ``transport``, ``sleep`` and ``clock`` exist for tests."""
        self.user_agent = user_agent or os.environ.get("NUTRIFAST_USER_AGENT") or DEFAULT_USER_AGENT
        self.min_delay_s = min_delay_s
        self.max_retries = max_retries
        self._sleep = sleep
        self._clock = clock
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, Robots] = {}
        self.request_count = 0
        self._client = httpx.Client(
            headers={"User-Agent": self.user_agent, "Accept-Language": "fr-FR,fr;q=0.9"},
            timeout=timeout_s,
            follow_redirects=True,
            transport=transport,
        )

    def __enter__(self) -> PoliteHttpClient:
        """Use as a context manager to close connections."""
        return self

    def __exit__(self, *exc: object) -> None:
        """Close the underlying connection pool."""
        self.close()

    def close(self) -> None:
        """Close the underlying connection pool."""
        self._client.close()

    # -- robots.txt -------------------------------------------------------------------------

    def _robots_for(self, origin: str) -> Robots:
        if origin in self._robots:
            return self._robots[origin]
        url = f"{origin}/robots.txt"
        response = self._send(url)
        if _has_challenge_marker(response):
            # robots.txt hidden behind an anti-bot wall: rules unknown, so nothing is allowed.
            robots = Robots.deny_all()
        elif 400 <= response.status_code < 500:
            # No robots.txt (plain 4xx, e.g. a static bucket answering 403): everything allowed
            # (RFC 9309 §2.3.1.3). The document requests themselves still fail on 403.
            robots = Robots.allow_all()
        elif response.status_code >= 500:
            raise FetchError(f"robots.txt unavailable ({response.status_code}) for {origin}")
        else:
            robots = Robots.parse(response.text)
        self._robots[origin] = robots
        return robots

    def crawl_delay(self, url: str) -> float:
        """Effective delay between two requests to the host of ``url``."""
        parts = urlsplit(url)
        delay = self._robots_for(f"{parts.scheme}://{parts.netloc}").crawl_delay(BOT_NAME)
        return max(self.min_delay_s, float(delay or 0))

    def is_allowed(self, url: str) -> bool:
        """Whether robots.txt allows our bot to fetch ``url``."""
        parts = urlsplit(url)
        parser = self._robots_for(f"{parts.scheme}://{parts.netloc}")
        return parser.can_fetch(BOT_NAME, url)

    # -- requests ---------------------------------------------------------------------------

    def _wait_turn(self, host: str, delay: float) -> None:
        last = self._last_request.get(host)
        if last is not None:
            remaining = delay - (self._clock() - last)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request[host] = self._clock()

    def _send(self, url: str, delay: float | None = None) -> httpx.Response:
        host = urlsplit(url).netloc
        attempt = 0
        while True:
            self._wait_turn(host, self.min_delay_s if delay is None else delay)
            self.request_count += 1
            try:
                response = self._client.get(url)
            except httpx.TransportError as exc:
                if attempt >= self.max_retries:
                    raise FetchError(f"network error on {url}: {exc}") from exc
                attempt += 1
                self._sleep(2**attempt)
                continue
            if response.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                attempt += 1
                self._sleep(self._retry_after(response, default=2**attempt))
                continue
            return response

    @staticmethod
    def _retry_after(response: httpx.Response, default: float) -> float:
        header = response.headers.get("retry-after")
        if not header:
            return default
        try:
            seconds = float(header)
        except ValueError:
            try:
                seconds = (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds()
            except (TypeError, ValueError):
                return default
        return min(max(seconds, 0.0), MAX_RETRY_AFTER_S)

    def get(self, url: str, *, allowed_hosts: Iterable[str]) -> RawDocument:
        """Fetch ``url`` politely.

        Raises:
            DisallowedError: host not in ``allowed_hosts`` or path disallowed by robots.txt.
            BlockedError: 403 or anti-bot challenge.
            FetchError: any other failure (network, 4xx/5xx after retries).

        """
        host = urlsplit(url).netloc
        if host not in set(allowed_hosts):
            raise DisallowedError(f"{host} is not in the scraper's allowed hosts")
        if not self.is_allowed(url):
            raise DisallowedError(f"robots.txt disallows {url}")
        response = self._send(url, delay=self.crawl_delay(url))
        if _looks_like_challenge(response):
            raise BlockedError(f"blocked on {url} (HTTP {response.status_code})")
        if response.status_code in (404, 410):
            raise NotFoundError(f"HTTP {response.status_code} on {url}")
        if response.status_code >= 400:
            raise FetchError(f"HTTP {response.status_code} on {url}")
        log.info("GET %s -> %s (%d bytes)", url, response.status_code, len(response.content))
        return RawDocument(
            url=str(response.url),
            status=response.status_code,
            content_type=response.headers.get("content-type", ""),
            content=response.content,
            fetched_at=datetime.now(UTC),
        )
