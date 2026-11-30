from collections.abc import Callable

import httpx
import pytest

from nutrifast_scrapers.http import (
    BlockedError,
    DisallowedError,
    FetchError,
    PoliteHttpClient,
)

Handler = Callable[[httpx.Request], httpx.Response]


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def make_client(handler: Handler, clock: FakeClock | None = None, **kwargs: float) -> PoliteHttpClient:
    clock = clock or FakeClock()
    return PoliteHttpClient(
        user_agent="TestBot/1.0",
        transport=httpx.MockTransport(handler),
        sleep=clock.sleep,
        clock=clock.clock,
        **kwargs,
    )


def site(robots: str, pages: dict[str, httpx.Response] | None = None) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        return (pages or {}).get(request.url.path, httpx.Response(200, text="ok"))

    return handler


def test_sends_identifiable_user_agent() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["user-agent"])
        return httpx.Response(200, text="")

    make_client(handler).get("https://a.test/page", allowed_hosts={"a.test"})
    assert seen == ["TestBot/1.0", "TestBot/1.0"]


def test_rejects_hosts_outside_allow_list() -> None:
    with pytest.raises(DisallowedError, match="allowed hosts"):
        make_client(site("")).get("https://evil.test/", allowed_hosts={"a.test"})


def test_respects_robots_disallow() -> None:
    client = make_client(site("User-agent: *\nDisallow: /private"))
    assert client.get("https://a.test/public", allowed_hosts={"a.test"}).status == 200
    with pytest.raises(DisallowedError, match=r"robots\.txt"):
        client.get("https://a.test/private/x", allowed_hosts={"a.test"})


def test_rules_for_our_bot_apply() -> None:
    client = make_client(site("User-agent: NutriFastBot\nDisallow: /\n\nUser-agent: *\nAllow: /"))
    with pytest.raises(DisallowedError):
        client.get("https://a.test/", allowed_hosts={"a.test"})


def test_waits_min_delay_and_crawl_delay() -> None:
    clock = FakeClock()
    client = make_client(site("User-agent: *\nCrawl-delay: 10"), clock, min_delay_s=3.0)
    client.get("https://a.test/1", allowed_hosts={"a.test"})
    client.get("https://a.test/2", allowed_hosts={"a.test"})
    # The crawl delay (10 s, longer than the 3 s minimum) applies after robots.txt too.
    assert clock.sleeps == [10.0, 10.0]


def test_challenge_page_raises_blocked() -> None:
    blocked = httpx.Response(200, text='<script src="https://geo.captcha-delivery.com/c.js"></script>')
    client = make_client(site("", {"/page": blocked}))
    with pytest.raises(BlockedError):
        client.get("https://a.test/page", allowed_hosts={"a.test"})


def test_403_raises_blocked_without_retry() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(403)

    with pytest.raises(BlockedError):
        make_client(handler).get("https://a.test/page", allowed_hosts={"a.test"})
    assert calls == ["/robots.txt", "/page"]


def test_robots_behind_challenge_disallows_everything() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, headers={"x-datadome": "protected"}, text="blocked")

    client = make_client(handler)
    assert client.is_allowed("https://a.test/anything") is False


def test_plain_403_robots_means_no_robots_file() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(403, text="<Error><Code>AccessDenied</Code></Error>")
        return httpx.Response(200, content=b"%PDF-1.7")

    doc = make_client(handler).get("https://assets.test/file.pdf", allowed_hosts={"assets.test"})
    assert doc.content.startswith(b"%PDF")


def test_retries_transient_errors_then_succeeds() -> None:
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        attempts["n"] += 1
        if attempts["n"] < 3:
            return httpx.Response(503, headers={"retry-after": "5"})
        return httpx.Response(200, text="ok")

    clock = FakeClock()
    doc = make_client(handler, clock).get("https://a.test/x", allowed_hosts={"a.test"})
    assert doc.text == "ok"
    assert attempts["n"] == 3
    assert clock.sleeps.count(5.0) == 2


def test_gives_up_after_retries() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(500)

    with pytest.raises(FetchError, match="HTTP 500"):
        make_client(handler).get("https://a.test/x", allowed_hosts={"a.test"})


def test_robots_server_error_aborts() -> None:
    with pytest.raises(FetchError, match=r"robots\.txt unavailable"):
        make_client(lambda r: httpx.Response(500)).get("https://a.test/", allowed_hosts={"a.test"})
