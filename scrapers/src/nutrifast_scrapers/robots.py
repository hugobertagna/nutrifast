"""robots.txt parsing and matching per RFC 9309.

Python's ``urllib.robotparser`` applies the first matching rule and ignores ``*`` / ``$``
wildcards, which wrongly refuses paths such as ``/api/x`` under ``Disallow: /api`` +
``Allow: /api/*``. RFC 9309 says: pick the group of the most specific matching user-agent (or
``*``), then the **longest** matching rule; on a tie, ``Allow`` wins.
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit


@dataclass(slots=True)
class _Group:
    agents: list[str] = field(default_factory=list)
    rules: list[tuple[bool, str]] = field(default_factory=list)  # (allow, pattern)
    crawl_delay: float | None = None


def _pattern_regex(pattern: str) -> re.Pattern[str]:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = "".join(".*" if c == "*" else re.escape(c) for c in body)
    return re.compile(regex + ("$" if anchored else ""))


class Robots:
    """Parsed robots.txt for one origin."""

    def __init__(self, groups: list[_Group]) -> None:
        """Use :meth:`parse`, :meth:`allow_all` or :meth:`deny_all`."""
        self._groups = groups

    @classmethod
    def allow_all(cls) -> Robots:
        """No robots.txt: everything is allowed."""
        return cls([])

    @classmethod
    def deny_all(cls) -> Robots:
        """Unknown rules (robots.txt behind an anti-bot wall): nothing is allowed."""
        return cls([_Group(agents=["*"], rules=[(False, "/")])])

    @classmethod
    def parse(cls, text: str) -> Robots:
        """Parse a robots.txt body."""
        groups: list[_Group] = []
        current: _Group | None = None
        last_was_agent = False
        for raw_line in text.splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (part.strip() for part in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if current is None or not last_was_agent:
                    current = _Group()
                    groups.append(current)
                current.agents.append(value.lower())
                last_was_agent = True
                continue
            last_was_agent = False
            if current is None:
                continue
            if key in ("allow", "disallow") and value:
                current.rules.append((key == "allow", value))
            elif key == "crawl-delay":
                with contextlib.suppress(ValueError):
                    current.crawl_delay = float(value)
        return cls(groups)

    def _group_for(self, agent: str) -> _Group | None:
        token = agent.lower()
        specific = [g for g in self._groups if any(a != "*" and a in token for a in g.agents)]
        if specific:
            return specific[0]
        return next((g for g in self._groups if "*" in g.agents), None)

    def can_fetch(self, agent: str, url: str) -> bool:
        """Whether ``agent`` may fetch ``url``."""
        group = self._group_for(agent)
        if group is None:
            return True
        parts = urlsplit(url)
        path = unquote(parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        best_length, allowed = -1, True
        for allow, pattern in group.rules:
            if _pattern_regex(pattern).match(path):
                length = len(pattern)
                if length > best_length or (length == best_length and allow):
                    best_length, allowed = length, allow
        return allowed

    def crawl_delay(self, agent: str) -> float | None:
        """``Crawl-delay`` of the group that applies to ``agent``, if any."""
        group = self._group_for(agent)
        return group.crawl_delay if group else None
