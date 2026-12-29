"""Responsible web harvesting, for archives without an API or data files.

:func:`web` reads public pages with a recipe (see :func:`recipes`):

- ``"world_press_photo"``: the winners of the World Press Photo contest,
  2022 onwards, with captions, stories, camera data and jury comments;
- ``"generic"``: any page that describes a photograph with schema.org
  (JSON-LD), Open Graph or Dublin Core metadata, or the images that a site
  map declares.

Before reading a site it checks ``robots.txt`` and any text and data mining
reservation (TDMRep), identifies itself with your contact, waits between
requests (at least one second, five by default, or the site's
``Crawl-delay``), caches every page, and records in every row how and when
it was obtained and on which legal basis. Pages are read for their
metadata only; images are not downloaded. Images and texts from such sites
are protected by copyright: keep them for your research and do not
redistribute them.
"""

from __future__ import annotations

import contextlib
import json
import re
import warnings
from collections.abc import Iterable, Mapping
from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

import pandas as pd

from . import http
from ._util import num1, plain_text, str1, strs, to_json, utc_now
from .catalogs import on_change, read_catalog
from .policy import RobotsRules, parse_robots, robots_allowed, site_policy
from .table import new_table

__all__ = [
    "page_metadata",
    "recipes",
    "web",
    "wpp_parse_archive_detail",
    "wpp_parse_archive_listing",
    "wpp_parse_detail",
    "wpp_parse_listing",
]

WPP = "https://www.worldpressphoto.org"
ARCHIVE_FIRST = 1955
_RESEARCH = re.compile(r"art\.? ?3|research|investigaci", re.IGNORECASE)


def _soup(html: str) -> Any:
    try:
        from bs4 import BeautifulSoup
    except ImportError as e:  # pragma: no cover - bs4 is a dependency
        raise ImportError("Web harvesting needs beautifulsoup4: pip install beautifulsoup4") from e
    return BeautifulSoup(html, "html.parser")


def _text(node: Any) -> str | None:
    if node is None:
        return None
    return str1(re.sub(r"\s+", " ", node.get_text(" ").replace(" ", " ")).strip())


def recipes() -> pd.DataFrame:
    """Return the recipes :func:`web` knows: ``recipe``, ``site``, ``covers`` and ``checked``."""
    return pd.DataFrame(
        {
            "recipe": ["world_press_photo", "generic"],
            "site": [WPP, "any"],
            "covers": [
                "Photo contest winners 2022 onwards, by region and category (one image per award)",
                "Any page that describes a photograph with schema.org (JSON-LD), Open Graph or Dublin Core "
                "metadata, or the images declared in a site map",
            ],
            "checked": ["2026-11-02", "2026-11-02"],
        }
    )


def web(
    recipe: str = "world_press_photo",
    *,
    contact: str,
    legal_basis: str,
    years: Iterable[int] | None = None,
    delay: float = 5.0,
    details: bool = True,
    max_results: int | None = None,
    urls: Iterable[str] | None = None,
    sitemap: str | None = None,
    pattern: str | None = None,
    images: bool = False,
) -> pd.DataFrame:
    """Harvest photographs from a website, responsibly.

    Parameters
    ----------
    recipe
        A recipe from :func:`recipes`.
    contact
        Your e-mail address or web page, sent with every request so that the
        site can reach you. Required.
    legal_basis
        The legal basis of your use, recorded in every row, for example
        ``"Text and data mining for scientific research (EU Directive
        2019/790, art. 3)"``. Required.
    years
        Contest years to read (``"world_press_photo"``); by default every year
        in the site map.
    delay
        Seconds between requests (at least 1).
    details
        Read each photograph's own page (caption, story, camera data, jury).
    max_results
        Maximum number of photographs.
    urls, sitemap, pattern
        For ``"generic"``: pages to read, and/or a site map whose pages (whose
        URLs match the regular expression ``pattern``) are read.
    images
        For ``"generic"``: list the images that the site map declares
        (``<image:image>``, with title and caption) instead of reading pages.

    Returns
    -------
    pandas.DataFrame
        An image table.

    Examples
    --------
    >>> import image_archive as ia
    >>> basis = "Text and data mining for scientific research (EU Directive 2019/790, art. 3)"
    >>> wpp = ia.web("world_press_photo", years=[2025], contact="you@university.edu",
    ...                legal_basis=basis)  # doctest: +SKIP

    """
    if recipe not in set(recipes()["recipe"]):
        raise ValueError(f"Unknown recipe {recipe!r}; see recipes().")
    if not contact or not str(contact).strip():
        raise ValueError("contact is required: an e-mail address or web page the site can use to reach you.")
    if not legal_basis or not str(legal_basis).strip():
        raise ValueError(
            "legal_basis is required: state the legal basis of your use; it is recorded in every row."
        )
    old = http._settings.contact
    http.configure(contact=contact)
    try:
        n = max_results if max_results is not None else 10**9
        if recipe == "generic":
            if images:
                return _sitemap_images(sitemap, pattern, legal_basis, delay, n)
            return _generic(list(urls or []), sitemap, pattern, legal_basis, delay, n)
        return _wpp(years, legal_basis, delay, details, n)
    finally:
        http._settings.contact = old


# World Press Photo -----------------------------------------------------------------


def _wpp(years: Iterable[int] | None, legal_basis: str, delay: float, details: bool, n: int) -> pd.DataFrame:
    policy = site_policy(WPP)
    if not policy.allowed:
        raise http.ArchiveError(f"The robots.txt of {WPP} does not allow access.")
    if policy.tdm_reservation and not _RESEARCH.search(legal_basis):
        raise http.ArchiveError(
            "The site reserves text and data mining. Only the exception for scientific research "
            "(EU Directive 2019/790, art. 3) applies; state it in legal_basis if it is your case."
        )
    delay = max(1.0, delay, policy.crawl_delay or 0.0)
    prov = {
        "access_mode": "web",
        "robots_status": "allowed",
        "tdm_reservation": "unknown"
        if policy.tdm_reservation is None
        else ("reserved" if policy.tdm_reservation else "none"),
        "legal_basis": legal_basis,
    }
    wanted = None if years is None else sorted({int(y) for y in years})
    archive = [y for y in (wanted or []) if ARCHIVE_FIRST <= y < 2022]
    if wanted and any(y < ARCHIVE_FIRST for y in wanted):
        warnings.warn(f"World Press Photo's contest started in {ARCHIVE_FIRST}.", stacklevel=3)
    entries: list[dict[str, Any]] = []
    for y in archive:
        page = f"{WPP}/collection/photocontest/{y}"
        try:
            found = wpp_parse_archive_listing(http.get_text(page, delay=delay, cache=True), page)
        except http.ArchiveError:
            continue
        entries.extend({**e, "archive": True} for e in found)
        if len(entries) >= n:
            break
    if wanted is None or any(y >= 2022 for y in wanted):
        locs = _sitemap_locs(http.get_text(f"{WPP}/sitemap.xml", delay=delay, cache=True))
        pages = list(
            dict.fromkeys(u for u in locs if re.search(r"/collection/photocontest/20\d{2}/[a-z-]+$", u))
        )
        pages = [p for p in pages if not p.endswith("photo-contest")]
        if wanted is not None:
            pages = [p for p in pages if int(re.search(r"/photocontest/(20\d{2})/", p).group(1)) in wanted]  # type: ignore[union-attr]
        for p in pages:
            if len(entries) >= n:
                break
            try:
                entries.extend(wpp_parse_listing(http.get_text(p, delay=delay, cache=True), p))
            except http.ArchiveError:
                continue
    if not entries:
        warnings.warn(f"No contest pages found for those years ({ARCHIVE_FIRST} onwards).", stacklevel=3)
        return new_table([])
    entries = list({e["url"]: e for e in entries}.values())[:n]
    rows = []
    for e in entries:
        rec = dict(e)
        if details:
            parse = wpp_parse_archive_detail if e.get("archive") else wpp_parse_detail
            with contextlib.suppress(http.ArchiveError):
                rec.update(parse(http.get_text(e["url"], delay=delay, cache=True)))
        if e.get("archive") and rec.get("label") and not re.match(r"\d{4} ", str(rec["label"])):
            rec["label"] = f"{_url_year(e['url'])} Photo Contest - {rec['label']}"
        rows.append(_wpp_row(rec, {**prov, "request_url": e["url"], "retrieved_at": utc_now()}))
    return new_table(rows)


# The archive of earlier contests (1955-2021) ------------------------------------------

_ARCHIVE_ENTRY = re.compile(r"^/collection/photo-contest/(\d{4})/[^/]+/\d+$")
_PLACEHOLDER = re.compile(r"limited-access", re.IGNORECASE)


def _present(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v is not None}


def _url_year(url: str) -> str:
    m = re.search(r"/(\d{4})/", url)
    return m.group(1) if m else ""


def wpp_parse_archive_listing(html: str, page_url: str) -> list[dict[str, Any]]:
    """Parse the page of a contest of the archive (1955-2021) into entries.

    Each entry has ``url``, ``label`` (such as ``"Singles - 1st prize"``) and ``photographer``.
    """
    doc = _soup(html)
    out: dict[str, dict[str, Any]] = {}
    for a in doc.find_all("a", href=_ARCHIVE_ENTRY):
        url = WPP + a["href"]
        label = _text(a.find(**_cls("winners-grid__item-prize"))) or _text(
            a.find(**_cls("winners-teaser__prize"))
        )
        who = _text(a.find(**_cls("winners-grid__item-photographer"))) or _text(
            a.find(**_cls("winners-teaser__photographer"))
        )
        if who is None:
            teaser = a.find(title=True)
            if teaser is not None and "," in teaser["title"]:
                label, who = (x.strip() for x in teaser["title"].rsplit(",", 1))
        known = out.get(url)
        if known is None or (known["photographer"] is None and who):
            out[url] = {"url": url, "label": label, "photographer": who, "listing": page_url}
    return list(out.values())


def wpp_parse_archive_detail(html: str) -> dict[str, Any]:
    """Parse the page of a photograph of the archive (1955-2021) into its fields."""
    doc = _soup(html)
    fixed = doc.find(**_cls("photo-details__fixed-column-content"))
    if fixed is None:
        return {}
    who = fixed.find(**_cls("photo-details__fixed-column-photographer"))
    paras = []
    info = doc.find(**_cls("photo-details__section--general-info"))
    if info is not None:
        paras = [t for t in (_text(p) for p in info.find_all("p", recursive=False)) if t]
    date = paras[0] if paras and re.search(r"\b(1[89]|20)\d{2}$", paras[0]) else None
    texts = [
        re.sub(r"^Original caption from World Press Photo \(\d{4}\)\s*", "", t)
        for t in paras[1 if date else 0 :]
    ]
    tech = {}
    for item in doc.find_all(**_cls("photo-details__feature")):
        key = _text(item.find(**_cls("photo-details__feature-description")))
        if key:
            tech[key] = _text(item.find(**_cls("photo-details__feature-value")))
    bio = doc.find(**_cls("photo-details__photographer-bio"))
    bio_text = None
    if bio is not None:
        name = _text(bio.find(**_cls("photo-details__photographer-name")))
        bio_text = _text(bio)
        if bio_text and name and bio_text.startswith(name):
            bio_text = bio_text[len(name) :].strip() or None
    m = re.search(r"url\('(/getmedia/[^']+)'", html)
    image = WPP + m.group(1).split("?")[0] if m and not _PLACEHOLDER.search(m.group(1)) else None
    out = {
        "label": _text(fixed.find("h5")),
        "title": _text(fixed.find("h1")),
        "photographer": _text(who.find("h2")) if who else None,
        "agency": _text(who.find("p")) if who else None,
        "date_taken": date,
        "caption": texts[0] if texts else None,
        "story": " ".join(texts[1:]) or None,
        "bio": bio_text,
        "image": image,
        "technical": _present(
            {
                "Camera": tech.get("Camera"),
                "Lens": tech.get("Lens"),
                "Shutter Speed": tech.get("Exposure time") or tech.get("Shutter Speed"),
                "Aperture": tech.get("F-Stop") or tech.get("Aperture"),
                "ISO": tech.get("ISO"),
                "Focal Length": tech.get("Focal length"),
            }
        ),
    }
    return {k: v for k, v in out.items() if v not in (None, {}, "")}


def _cls(name: str) -> dict[str, Any]:
    return {"class_": lambda c: c is not None and name in str(c).split()}


def wpp_parse_listing(html: str, page_url: str) -> list[dict[str, Any]]:
    """Parse a World Press Photo listing page into entries.

    Each entry has ``url``, ``label``, ``title`` and ``photographer``.
    """
    doc = _soup(html)
    out = []
    for card in doc.find_all("figure", **_cls("regions-vertical__card")):
        a = card.find("a", href=True)
        if a is None:
            continue
        by = _text(card.find(**_cls("regions-vertical__card-text"))) or ""
        out.append(
            {
                "url": WPP + a["href"] if a["href"].startswith("/") else a["href"],
                "label": _text(card.find(**_cls("regions-vertical__card-text-category"))),
                "title": _text(card.find("h3")),
                "photographer": str1(re.sub(r"^.*\bby\s+", "", by)),
                "listing": page_url,
            }
        )
    return out


def wpp_parse_detail(html: str) -> dict[str, Any]:
    """Parse a World Press Photo photograph page into its fields (caption, story, camera data, jury...)."""
    doc = _soup(html)
    tech = {}
    for item in doc.find_all(**_cls("photo-details-new__tec-list-item")):
        key = _text(item.find("span"))
        if key:
            tech[key] = _text(item.find(**_cls("photo-details-new__tec-list-item-spec")))
    img = doc.find("img", class_=lambda c: c is not None and "js-can-full-screen" in str(c))
    src = img.get("src") if img is not None else None
    top = doc.find(**_cls("photo-details-new__top-info-title"))
    split = doc.find(**_cls("split-text"))
    out = {
        "label": _text(top.find("span", **_cls("label"))) if top else None,
        "title": _text(top.find("h1")) if top else None,
        "photographer": _text(doc.find(**_cls("photo-details-new__top-info-photographer-name"))),
        "agency": _text(doc.find(**_cls("photo-details-new__top-info-photographer-company"))),
        "date_taken": _text(split.find("span")) if split else None,
        "caption": _text(doc.find(**_cls("split-text__title"))),
        "story": _wpp_clean(_text(doc.find(**_cls("photo-details-new__content-right-text")))),
        "bio": _text(doc.find(**_cls("photo-details-new__author-text"))),
        "jury": _text(doc.find(**_cls("photo-details-new__jury-text"))),
        "image": (src if str(src).startswith("http") else WPP + str(src)).split("?")[0] if src else None,
        "technical": tech,
    }
    return {k: v for k, v in out.items() if v not in (None, {}, "")}


_WPP_PROMO = re.compile(r"\s*Are you a photographer\b.*$", re.IGNORECASE | re.DOTALL)


def _wpp_clean(text: str | None) -> str | None:
    """Remove the newsletter invitation that the site appends to every story."""
    if not text:
        return text
    return _WPP_PROMO.sub("", text).strip() or None


_PRIZE = re.compile(r"(prize|mention|of the year|nominee|winner)", re.IGNORECASE)


def _wpp_label(label: str | None) -> dict[str, Any]:
    """Split a World Press Photo label into year, contest, region, category and prize.

    ``"2025 Photo Contest - Europe - Singles"`` (2022 onwards: regions) and
    ``"1990 Photo Contest - Daily Life - 3rd prize"`` (the archive: prizes).
    """
    parts = [p.strip() for p in (label or "").split(" - ") if p.strip()]
    year = num1(parts[0][:4]) if parts else None
    if year is not None and year < 2022:
        rest = parts[1:]
        prize = rest[-1] if rest and _PRIZE.search(rest[-1]) else None
        cats = rest[:-1] if prize else rest
        return {
            "year": year,
            "contest": parts[0],
            "region": None,
            "category": " - ".join(cats) or prize,
            "prize": prize if cats else None,
        }
    return {
        "year": year,
        "contest": parts[0] if parts else None,
        "region": parts[1] if len(parts) >= 3 else None,
        "category": parts[-1] if parts else None,
        "prize": None,
    }


@lru_cache(maxsize=1)
def _countries() -> pd.DataFrame:
    return read_catalog("countries.csv")


on_change(_countries.cache_clear)


def country_in_text(text: str | None) -> str | None:
    """Return the ISO code of the last country named in a text, such as a caption."""
    if not text:
        return None
    found = [
        (m.start(), m.end(), iso2)
        for iso2, name in zip(_countries()["iso2"], _countries()["name"], strict=True)
        for m in re.finditer(rf"\b{re.escape(str(name))}\b", text)
    ]
    # "Guinea" inside "Papua New Guinea" is not a country named
    whole = [f for f in found if not any(g[0] <= f[0] and f[1] <= g[1] and g[:2] != f[:2] for g in found)]
    return max(whole)[2] if whole else None


def _wpp_row(rec: Mapping[str, Any], prov: Mapping[str, Any]) -> dict[str, Any]:
    lab = _wpp_label(rec.get("label"))
    tech = rec.get("technical") or {}
    m = re.search(r"(?<=b\. )\d{4}", rec.get("bio") or "")
    return {
        "source": "world_press_photo",
        "source_id": re.sub(r"^.*/photo-contest/", "", str(rec["url"])),
        "url": rec["url"],
        "title": str1(rec.get("title")),
        "photographer": str1(rec.get("photographer")),
        "agency": str1(rec.get("agency")),
        "photographer_birth": int(m.group(0)) if m else None,
        "date_text": str1(rec.get("date_taken")) or (str(int(lab["year"]) - 1) if lab["year"] else None),
        "caption": str1(rec.get("caption")),
        "description": str1(rec.get("caption")),
        "story": str1(rec.get("story")),
        "jury_comment": str1(rec.get("jury")),
        "photographer_bio": str1(rec.get("bio")),
        "country": country_in_text(rec.get("caption")) or country_in_text(rec.get("story")),
        "place_text": str1(rec.get("caption")),
        "camera": str1(tech.get("Camera")),
        "lens": str1(tech.get("Lens")),
        "exposure": str1(tech.get("Shutter Speed")),
        "aperture": str1(tech.get("Aperture")),
        "iso": str1(tech.get("ISO")),
        "focal_length": str1(tech.get("Focal Length")),
        "institution": "World Press Photo",
        "collection": lab["contest"],
        "award": strs([lab["contest"], lab["region"], lab["category"], lab["prize"]], sep=" - "),
        "department": lab["category"],
        "keywords": lab["region"],
        "image_url": str1(rec.get("image")),
        "metadata_rights": "In copyright (World Press Photo)",
        "rights_text": "© The photographer; courtesy of World Press Photo",
        "reuse": "restricted",
        "source_record": to_json(dict(rec)),
        **prov,
    }


# Site maps and the generic recipe ----------------------------------------------------


def _sitemap_locs(xml: str, *, index: bool | None = None) -> list[str]:
    """``<loc>`` of pages (or of child site maps when ``index``), not of images."""
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(xml.encode("utf-8"))
    except ET.ParseError as e:
        raise http.ArchiveError(f"Not a site map: {e}") from None
    local = lambda el: el.tag.rsplit("}", 1)[-1]  # noqa: E731
    is_index = local(root) == "sitemapindex"
    if index is not None and index != is_index:
        return []
    parent = "sitemap" if is_index else "url"
    return [
        (child.text or "").strip()
        for el in root
        if local(el) == parent
        for child in el
        if local(child) == "loc" and child.text
    ]


def _walk_sitemap(sitemap: str, delay: float, depth: int = 0) -> Iterable[tuple[str, str]]:
    """Yield ``(sitemap_url, xml)`` for a site map and the site maps it lists (two levels)."""
    try:
        xml = http.get_text(sitemap, delay=delay, cache=True)
    except http.ArchiveError:
        return
    children = _sitemap_locs(xml, index=True)
    if children and depth < 2:
        for c in children:
            yield from _walk_sitemap(c, delay, depth + 1)
    else:
        yield sitemap, xml


class _Site:
    """robots.txt and TDMRep of one site, read once."""

    def __init__(self, base: str) -> None:
        res = http.get(base + "/robots.txt")
        self.rules = (
            parse_robots(res.body.decode("utf-8", "replace"), "image-archive") if res.ok else RobotsRules()
        )
        tdm = http.get(base + "/.well-known/tdmrep.json")
        try:
            data = json.loads(tdm.body.decode("utf-8-sig")) if tdm.ok else []
        except ValueError:
            data = []
        self.tdm = data if isinstance(data, list) else [data] if isinstance(data, dict) else []

    def reserved(self, path: str, headers: Mapping[str, str]) -> bool:
        from .policy import _rule_matches

        out = False
        for e in self.tdm:
            if isinstance(e, Mapping) and _rule_matches(path, str(e.get("location", "/*"))):
                out = str(e.get("tdm-reservation", 0)) == "1"
        h = {k.lower(): v for k, v in headers.items()}.get("tdm-reservation")
        return ("1" in h) if h is not None else out


def _generic(
    urls: list[str], sitemap: str | None, pattern: str | None, legal_basis: str, delay: float, n: int
) -> pd.DataFrame:
    if not urls and not sitemap:
        raise ValueError('The "generic" recipe needs urls or a sitemap.')
    if sitemap:
        for _, xml in _walk_sitemap(sitemap, max(1.0, delay)):
            locs = _sitemap_locs(xml, index=False)
            urls += [u for u in locs if pattern is None or re.search(pattern, u)]
            if len(urls) >= n:
                break
    research = bool(_RESEARCH.search(legal_basis))
    sites: dict[str, _Site] = {}
    rows = []
    skipped = {"robots": 0, "tdm": 0, "error": 0}
    for u in list(dict.fromkeys(urls))[:n]:
        parts = urlsplit(u)
        base, path = (
            f"{parts.scheme}://{parts.netloc}",
            (parts.path or "/") + (f"?{parts.query}" if parts.query else ""),
        )
        if base not in sites:
            sites[base] = _Site(base)
        site = sites[base]
        if not robots_allowed(path, site.rules):
            skipped["robots"] += 1
            continue
        res = http.get(u, delay=max(1.0, delay, site.rules.crawl_delay or 0.0), cache=True)
        kind = res.header("content-type") or "text/html"
        if not res.ok or "html" not in kind.lower() or b"\x00" in res.body[:4]:
            skipped["error"] += 1
            continue
        reserved = site.reserved(path, res.headers)
        if reserved and not research:
            skipped["tdm"] += 1
            continue
        try:
            fields = page_metadata(http.decode(res), u)
        except Exception:  # a malformed page must not stop the harvest
            skipped["error"] += 1
            continue
        rows.append(
            {
                **fields,
                "access_mode": "web",
                "request_url": u,
                "retrieved_at": utc_now(),
                "robots_status": "allowed",
                "tdm_reservation": "reserved" if reserved else "none",
                "legal_basis": legal_basis,
            }
        )
    if any(skipped.values()):
        warnings.warn(
            f"Skipped: {skipped['robots']} disallowed by robots.txt, {skipped['tdm']} with a TDM reservation "
            f"(no research basis declared), {skipped['error']} not readable.",
            stacklevel=3,
        )
    return new_table(rows)


def _sitemap_images(
    sitemap: str | None, pattern: str | None, legal_basis: str, delay: float, n: int
) -> pd.DataFrame:
    import xml.etree.ElementTree as ET

    if not sitemap:
        raise ValueError("images=True needs a sitemap.")
    parts = urlsplit(sitemap)
    base = f"{parts.scheme}://{parts.netloc}"
    site = _Site(base)
    local = lambda el: el.tag.rsplit("}", 1)[-1]  # noqa: E731
    rows: list[dict[str, Any]] = []
    for _, xml in _walk_sitemap(sitemap, max(1.0, delay, site.rules.crawl_delay or 0.0)):
        for url in ET.fromstring(xml.encode("utf-8")):
            if local(url) != "url":
                continue
            page = next((c.text.strip() for c in url if local(c) == "loc" and c.text), None)
            if page is None or (pattern and not re.search(pattern, page)):
                continue
            if not robots_allowed(urlsplit(page).path or "/", site.rules):
                continue
            for im in (c for c in url if local(c) == "image"):
                f = {local(x): (x.text or "").strip() or None for x in im}
                rows.append(
                    {
                        "source": parts.netloc.removeprefix("www."),
                        "source_id": f.get("loc"),
                        "url": page,
                        "title": f.get("title"),
                        "caption": f.get("caption"),
                        "image_url": f.get("loc"),
                        "place_text": f.get("geo_location"),
                        "rights_uri": f.get("license"),
                        "rights_text": f.get("license"),
                        "metadata_rights": "As published by the site",
                        "access_mode": "web",
                        "request_url": sitemap,
                        "retrieved_at": utc_now(),
                        "robots_status": "allowed",
                        "tdm_reservation": "see tdmrep.json" if site.tdm else "none",
                        "legal_basis": legal_basis,
                    }
                )
        if len(rows) >= n:
            break
    return new_table(rows[:n])


# Metadata of any page ---------------------------------------------------------------


def _name(x: Any) -> str | None:
    if x is None:
        return None
    if isinstance(x, str):
        return str1(x)
    if isinstance(x, Mapping):
        return str1(x.get("name") or x.get("@id"))
    if isinstance(x, list):
        return strs([_name(i) for i in x])
    return str1(x)


def page_metadata(html: str, url: str) -> dict[str, Any]:
    """Read what a web page says about the photograph it shows.

    Uses schema.org in JSON-LD (types such as ``Photograph``,
    ``ImageObject``, ``VisualArtwork`` or ``CreativeWork``), Open Graph and
    Dublin Core meta tags, and the page's title. Every tag found is kept in
    ``metadata_pairs``.

    Returns
    -------
    dict
        One row of the schema.

    """
    doc = _soup(html)
    tags: dict[str, str] = {}
    for m in doc.find_all("meta", content=True):
        key = (m.get("property") or m.get("name") or "").lower()
        if key and m["content"].strip() and key not in tags:
            tags[key] = m["content"]

    def tag(*keys: str) -> str | None:
        for k in keys:
            if k in tags:
                return plain_text(tags[k])
        return None

    flat: list[Mapping[str, Any]] = []

    def walk(x: Any) -> None:
        if isinstance(x, Mapping):
            if "@type" in x:
                flat.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    for s in doc.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(s.string or s.get_text() or ""))
        except ValueError:
            continue

    def types(o: Mapping[str, Any]) -> str:
        t = o.get("@type")
        return " ".join(t) if isinstance(t, list) else str(t)

    pick = [o for o in flat if re.search("Photograph|ImageObject|VisualArtwork", types(o))] + [
        o for o in flat if re.search("CreativeWork|Article|NewsArticle|WebPage", types(o))
    ]
    obj: Mapping[str, Any] = pick[0] if pick else {}
    img = obj.get("contentUrl") or obj.get("image")
    if isinstance(img, list):
        img = img[0] if img else None
    if isinstance(img, Mapping):
        img = img.get("contentUrl") or img.get("url")
    licence = _name(obj.get("license")) or tag("dc.rights", "dcterms.rights", "dcterms.license", "license")
    title = str1(obj.get("name") or obj.get("headline")) or tag(
        "og:title", "dc.title", "dcterms.title", "twitter:title"
    )
    if title is None and doc.title is not None:
        title = _text(doc.title)
    keywords = obj.get("keywords")
    return {
        "source": urlsplit(url).netloc.removeprefix("www."),
        "source_id": url,
        "url": tag("og:url") or url,
        "title": title,
        "photographer": _name(obj.get("creator") or obj.get("author"))
        or tag("dc.creator", "dcterms.creator", "author", "article:author"),
        "date_text": str1(obj.get("dateCreated") or obj.get("datePublished"))
        or tag("dc.date", "dcterms.created", "dcterms.date", "article:published_time"),
        "description": plain_text(obj.get("description"))
        or tag("og:description", "dc.description", "dcterms.description", "description"),
        "caption": plain_text(obj.get("caption")) or tag("og:image:alt"),
        "keywords": (strs(keywords) if isinstance(keywords, list) else str1(keywords))
        or tag("keywords", "article:tag"),
        "subjects": tag("dc.subject", "dcterms.subject"),
        "place_text": _name(obj.get("contentLocation") or obj.get("locationCreated"))
        or tag("dc.coverage", "dcterms.spatial"),
        "medium": str1(obj.get("artMedium") or obj.get("material")) or tag("dc.format", "dcterms.medium"),
        "institution": _name(obj.get("copyrightHolder") or obj.get("publisher"))
        or tag("og:site_name", "dc.publisher"),
        "credit_line": str1(obj.get("creditText") or obj.get("copyrightNotice")),
        "image_url": str1(img) or tag("og:image", "og:image:url", "twitter:image"),
        "image_thumbnail": str1(obj.get("thumbnailUrl")) or tag("og:image", "twitter:image"),
        "rights_text": licence or str1(obj.get("copyrightNotice")),
        "rights_uri": licence if licence and re.match(r"^https?://", licence) else None,
        "metadata_rights": "As published by the site",
        "metadata_pairs": to_json({**tags, **({"schema_org": obj} if obj else {})}),
        "source_record": to_json({"meta": tags, "schema_org": obj}),
    }
