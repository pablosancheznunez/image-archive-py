import json

import pytest

import archive_image as aimg
from archive_image.http import Response
from archive_image.policy import RobotsRules, parse_robots, robots_allowed

ROBOTS = """
# comment
User-agent: badbot
Disallow: /

User-agent: archive-image
User-agent: other
Disallow: /private
Allow: /private/open
Crawl-delay: 3

User-agent: *
Disallow: /search
Disallow:
Crawl-delay: notanumber
"""


def test_parse_robots_picks_the_named_group():
    r = parse_robots(ROBOTS, "archive-image/0.1")
    assert r.disallow == ["/private"] and r.allow == ["/private/open"] and r.crawl_delay == 3


def test_parse_robots_falls_back_to_star_and_empty():
    r = parse_robots(ROBOTS, "someone")
    assert r.disallow == ["/search"] and r.crawl_delay is None
    assert parse_robots("", "x") == RobotsRules()
    assert parse_robots("User-agent: google\nDisallow: /", "x") == RobotsRules()


@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        ("/", True),
        ("/private/x", False),
        ("/private/open/1", True),
        ("/a.pdf", False),
        ("/a.pdf?x", True),
        ("/img/1/raw", False),
    ],
)
def test_robots_allowed_longest_match_and_wildcards(path, allowed):
    rules = RobotsRules(allow=["/private/open"], disallow=["/private", "/*.pdf$", "/img/*/raw"])
    assert robots_allowed(path, rules) is allowed


def test_site_policy_reads_robots_tdmrep_and_headers():
    tdm = [{"location": "/photos/*", "tdm-reservation": 1, "tdm-policy": "https://x.org/policy"}]
    responses = {
        "https://x.org/robots.txt": "User-agent: *\nDisallow: /admin\nCrawl-delay: 2",
        "https://x.org/.well-known/tdmrep.json": json.dumps(tdm),
        "https://x.org/photos/1": "<html></html>",
    }
    with aimg.http.use_transport(responses):
        p = aimg.site_policy("https://x.org/photos/1")
    assert p.allowed and p.crawl_delay == 2 and p.robots_found
    assert p.tdm_reservation is True and p.tdm_policy == "https://x.org/policy"
    assert set(p.to_dict()) >= {"url", "allowed", "checked_at"}


def test_site_policy_header_and_missing_files():
    def transport(url, headers, timeout):
        if url.endswith("/page"):
            return Response(url, 200, b"", {"TDM-Reservation": "1"})
        return Response(url, 404)

    with aimg.http.use_transport(transport):
        p = aimg.site_policy("https://y.org/page")
    assert p.allowed and not p.robots_found and p.tdm_reservation is True


def test_site_policy_without_reservation_and_bad_tdm_file():
    responses = {"https://z.org/.well-known/tdmrep.json": "not json", "https://z.org/?q=1": "ok"}
    with aimg.http.use_transport(responses):
        p = aimg.site_policy("https://z.org/?q=1")
    assert p.tdm_reservation is False


def test_site_policy_unknown_when_page_fails():
    with aimg.http.use_transport({}):
        p = aimg.site_policy("https://down.org/x")
    assert p.tdm_reservation is None and p.allowed
