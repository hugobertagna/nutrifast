from nutrifast_scrapers.robots import Robots

QUICK = """
User-agent: *
Allow: /
Disallow: /api
Allow: /api/*
Disallow: /download/*
Disallow: /order
"""


def test_longest_match_wins_with_wildcards() -> None:
    robots = Robots.parse(QUICK)
    assert robots.can_fetch("NutriFastBot", "https://www.quick.fr/api/category/v2/burgers/products")
    assert not robots.can_fetch("NutriFastBot", "https://www.quick.fr/api")
    assert not robots.can_fetch("NutriFastBot", "https://www.quick.fr/download/file.pdf")
    assert not robots.can_fetch("NutriFastBot", "https://www.quick.fr/order/123")
    assert robots.can_fetch("NutriFastBot", "https://www.quick.fr/produits")


def test_specific_agent_group_and_end_anchor() -> None:
    robots = Robots.parse(
        "User-agent: *\nDisallow: /\n\nUser-agent: NutriFastBot\nDisallow: /*.pdf$\nCrawl-delay: 10\n"
    )
    assert robots.can_fetch("NutriFastBot/0.1", "https://a.test/page")
    assert not robots.can_fetch("NutriFastBot/0.1", "https://a.test/doc.pdf")
    assert robots.can_fetch("NutriFastBot/0.1", "https://a.test/doc.pdf?x=1")
    assert not robots.can_fetch("OtherBot", "https://a.test/page")
    assert robots.crawl_delay("NutriFastBot") == 10


def test_tie_goes_to_allow_and_empty_disallow() -> None:
    assert Robots.parse("User-agent: *\nDisallow: /a\nAllow: /a\n").can_fetch("X", "https://a.test/a")
    assert Robots.parse("User-agent: *\nDisallow:\n").can_fetch("X", "https://a.test/anything")
    assert Robots.allow_all().can_fetch("X", "https://a.test/")
    assert not Robots.deny_all().can_fetch("X", "https://a.test/")


def test_grouped_user_agents_share_rules() -> None:
    robots = Robots.parse(
        "User-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
    )
    assert not robots.can_fetch("ClaudeBot", "https://a.test/")
    assert robots.can_fetch("NutriFastBot", "https://a.test/")
