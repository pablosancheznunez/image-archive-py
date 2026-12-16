"""Whether a site allows automated access: robots.txt and TDM reservations.

In the European Union, rights holders can reserve text and data mining
(Directive 2019/790, art. 4). The exception for scientific research by
research organisations (art. 3) cannot be overridden by such a reservation,
but the reservation is always recorded so that the researcher can decide.
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from . import http

__all__ = ["RobotsRules", "SitePolicy", "parse_robots", "robots_allowed", "site_policy"]


@dataclass
class RobotsRules:
    """The rules of robots.txt that apply to one user agent."""

    allow: list[str] = field(default_factory=list)
    disallow: list[str] = field(default_factory=list)
    crawl_delay: float | None = None


@dataclass
class SitePolicy:
    """What a site says about automated access to one URL."""

    url: str
    allowed: bool
    crawl_delay: float | None
    robots_found: bool
    tdm_reservation: bool | None
    tdm_policy: str | None
    checked_at: str

    def to_dict(self) -> dict[str, Any]:
        """Return the policy as a dictionary."""
        return asdict(self)


def parse_robots(text: str, agent: str = "image-archives") -> RobotsRules:
    r"""Return the rules of the robots.txt group that applies to ``agent``.

    The group naming the agent is used if there is one, otherwise the group
    for ``*`` (RFC 9309). Consecutive ``User-agent`` lines share one group.

    Examples
    --------
    >>> from image_archives.policy import parse_robots
    >>> parse_robots("User-agent: *\\nDisallow: /private\\nCrawl-delay: 5").disallow
    ['/private']

    """
    groups: list[dict[str, Any]] = []
    last_was_agent = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = (s.strip() for s in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if not last_was_agent:
                groups.append({"agents": [], "allow": [], "disallow": [], "delay": None})
            groups[-1]["agents"].append(val.lower())
            last_was_agent = True
        elif groups:
            last_was_agent = False
            g = groups[-1]
            if key == "allow":
                g["allow"].append(val)
            elif key == "disallow" and val:
                g["disallow"].append(val)
            elif key == "crawl-delay":
                with contextlib.suppress(ValueError):
                    g["delay"] = float(val)
    me = agent.lower()
    pick = [g for g in groups if any(a != "*" and a in me for a in g["agents"])]
    if not pick:
        pick = [g for g in groups if "*" in g["agents"]]
    if not pick:
        return RobotsRules()
    delays = [g["delay"] for g in pick if g["delay"] is not None]
    return RobotsRules(
        allow=[r for g in pick for r in g["allow"]],
        disallow=[r for g in pick for r in g["disallow"]],
        crawl_delay=max(delays) if delays else None,
    )


def _rule_matches(path: str, rule: str) -> bool:
    anchored = rule.endswith("$")
    body = rule[:-1] if anchored else rule
    rx = "^" + ".*".join(re.escape(part) for part in body.split("*")) + ("$" if anchored else "")
    return re.match(rx, path) is not None


def robots_allowed(path: str, rules: RobotsRules) -> bool:
    """Whether ``path`` may be fetched: the longest matching rule wins and Allow wins ties."""

    def best(rs: list[str]) -> int:
        lengths = [len(r) for r in rs if _rule_matches(path, r)]
        return max(lengths) if lengths else -1

    a, d = best(rules.allow), best(rules.disallow)
    return d < 0 or a >= d


def site_policy(url: str, agent: str = "image-archives") -> SitePolicy:
    """Check whether a site allows automated access to a URL.

    Reads the site's ``robots.txt`` and looks for a text and data mining
    reservation under the TDM Reservation Protocol (TDMRep): the file
    ``/.well-known/tdmrep.json`` and the ``tdm-reservation`` response header.

    Parameters
    ----------
    url
        Any URL of the site.
    agent
        The user agent whose robots.txt rules are checked.

    """
    parts = urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    robots = http.get(base + "/robots.txt")
    rules = parse_robots(robots.body.decode("utf-8", "replace"), agent) if robots.ok else RobotsRules()
    tdm: bool | None = None
    policy: str | None = None
    tdm_file = http.get(base + "/.well-known/tdmrep.json")
    if tdm_file.ok:
        import json

        try:
            data = json.loads(tdm_file.body.decode("utf-8-sig"))
        except ValueError:
            data = None
        entries = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
        for e in entries:
            if isinstance(e, dict) and _rule_matches(path, str(e.get("location", "/*"))):
                tdm = str(e.get("tdm-reservation", 0)) == "1"
                policy = e.get("tdm-policy")
    page = http.get(url)
    header = page.header("tdm-reservation")
    if header is not None:
        tdm = "1" in header
    if tdm is None and page.ok:
        tdm = False
    return SitePolicy(
        url=url,
        allowed=robots_allowed(path, rules),
        crawl_delay=rules.crawl_delay,
        robots_found=robots.ok,
        tdm_reservation=tdm,
        tdm_policy=policy,
        checked_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
