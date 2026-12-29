"""Photojournalism contests: who wins, for whom, and how that changes.

:func:`winners` returns the awards of a contest in one table, whatever the
source:

==================================== =========================================== ==========
Contest                              Source                                      Years
==================================== =========================================== ==========
``"world_press_photo"``              worldpressphoto.org (with :func:`web`)       1955-
``"pulitzer_feature_photography"``   Wikipedia's list of winners and citations   1968-
``"pulitzer_breaking_news_photography"`` Wikipedia (Spot News until 1999)         1968-
``"pulitzer_photography"``           Wikipedia                                   1942-1967
``"pictures_of_the_year"``           poy.org winners lists                       2020-2023
==================================== =========================================== ==========

Every row is one award: ``contest``, ``year``, ``category``, ``prize``,
``photographer``, ``outlet`` (the newspaper, magazine or agency credited),
``outlet_type``, ``title``, ``citation`` (the jury's words, for the
Pulitzers), ``url`` and where and when it was read.

:func:`contest_summary` describes who wins: how concentrated awards are among
outlets (Herfindahl-Hirschman index and the share of the top five), the
share won by news and photo agencies (Associated Press, Reuters, AFP, Getty Images...),
staff awards and repeat winners, by contest and period.

The Pulitzer site and Getty Images block automated reading, so they are not
read; Wikipedia's lists (CC BY-SA) cite the Pulitzer board, and Getty Images
is searched through its own API (``search("getty_images", ..., key=...)``).
"""

from __future__ import annotations

import re
import warnings
from collections.abc import Iterable
from typing import Any

import numpy as np
import pandas as pd

from . import http
from ._util import str1, utc_now

__all__ = ["CONTESTS", "contest_summary", "normalise_outlet", "outlet_type", "winners", "winners_from_table"]

CONTESTS: dict[str, str] = {
    "world_press_photo": "World Press Photo Contest",
    "pulitzer_feature_photography": "Pulitzer Prize for Feature Photography",
    "pulitzer_breaking_news_photography": "Pulitzer Prize for Breaking News Photography",
    "pulitzer_photography": "Pulitzer Prize for Photography",
    "pictures_of_the_year": "Pictures of the Year International",
}
"""Contests :func:`winners` reads, by short name."""

COLUMNS = [
    "contest",
    "year",
    "category",
    "prize",
    "photographer",
    "outlet",
    "outlet_type",
    "title",
    "citation",
    "staff",
    "url",
    "source_url",
    "retrieved_at",
]

_WIKI_API = "https://en.wikipedia.org/w/api.php?action=parse&page={}&prop=text&format=json&formatversion=2"
_WIKI_PAGES = {
    "pulitzer_feature_photography": "Pulitzer_Prize_for_Feature_Photography",
    "pulitzer_breaking_news_photography": "Pulitzer_Prize_for_Breaking_News_Photography",
    "pulitzer_photography": "Pulitzer_Prize_for_Photography",
}
POY = "https://poy.org"
POY_EDITIONS = {77: 2020, 78: 2021, 79: 2022, 80: 2023}
"""Editions of Pictures of the Year whose winners list poy.org publishes, and their year."""

# Outlets ------------------------------------------------------------------------------

_ALIASES = {
    r"^(the )?associated press$|^ap$|^ap photo$": "Associated Press",
    r"^agence france[- ]presse$|^afp$|^afp/getty images$": "Agence France-Presse",
    r"^reuters$|^thomson reuters$|^reuters/.*": "Reuters",
    r"^getty images$|^getty$|^getty images news$|^getty images reportage$": "Getty Images",
    r"^epa$|^european pressphoto agency$|^epa[- ]efe$": "European Pressphoto Agency",
    r"^united press international$|^upi$": "United Press International",
    r"^(the )?new york times$|^nyt$": "The New York Times",
    r"^(the )?washington post$": "The Washington Post",
    r"^(the )?los angeles times$": "Los Angeles Times",
    r"^national geographic( magazine)?$": "National Geographic",
    r"^magnum( photos)?$": "Magnum Photos",
    r"^vii( photo( agency)?)?$": "VII Photo",
    r"^noor( images)?$": "NOOR",
    r"^panos( pictures)?$": "Panos Pictures",
    r"^(an? )?(freelance|freelancer|independent)\b": "Independent",
    r"^bloomberg( news)?$": "Bloomberg",
    r"^anadolu( agency)?$": "Anadolu Agency",
    r"^xinhua( news agency)?$": "Xinhua",
    r"^deutsche presse[- ]agentur$|^dpa$": "Deutsche Presse-Agentur",
    r"^zuma( press)?( wire)?$": "ZUMA Press",
    r"^sportsfile$": "Sportsfile",
    r"^bildbyr[aå]n$": "Bildbyrån",
    r"^efe$|^agencia efe$": "Agencia EFE",
    r"^mti$|^magyar t[aá]virati iroda$": "MTI",
    r"^tass( agency)?$|^itar[- ]tass$": "TASS",
    r"^ria novosti$|^novosti( press agency)?$|^apn$": "RIA Novosti",
    r"^ansa$": "ANSA",
    r"^anp$": "ANP",
    r"^ctk$|^čtk$": "ČTK",
    r"^sygma$": "Sygma",
    r"^gamma( presse)?$|^gamma[- ]rapho$": "Gamma",
    r"^sipa( press)?$": "Sipa Press",
    r"^black star$": "Black Star",
    r"^contact press images$": "Contact Press Images",
    r"^polaris( images)?$": "Polaris Images",
    r"^redux( pictures)?$": "Redux Pictures",
    r"^agence vu'?$|^vu$": "Agence VU",
    r"^laif$": "laif",
    r"^corbis$": "Corbis",
    r"^freelance$|^independent$|^freelancer$|^self[- ]published$": "Independent",
}
_AGENCIES = {
    "Associated Press",
    "Agence France-Presse",
    "Reuters",
    "Getty Images",
    "European Pressphoto Agency",
    "United Press International",
    "Bloomberg",
    "Anadolu Agency",
    "Xinhua",
    "Deutsche Presse-Agentur",
    "ZUMA Press",
    "Sportsfile",
    "Bildbyrån",
    "Agencia EFE",
    "MTI",
    "TASS",
    "RIA Novosti",
    "ANSA",
    "ANP",
    "ČTK",
    "Sygma",
    "Gamma",
    "Sipa Press",
    "Black Star",
    "Contact Press Images",
    "Polaris Images",
    "Redux Pictures",
    "Agence VU",
    "laif",
    "Corbis",
}
_COLLECTIVES = {"Magnum Photos", "VII Photo", "NOOR", "Panos Pictures"}
_MAGAZINE = re.compile(
    r"\b(magazine|time|life|newsweek|geographic|stern|paris match|der spiegel|ebony|new yorker|atlantic|"
    r"mother jones|vanity fair|smithsonian)\b",
    re.I,
)
_PAPER = re.compile(
    r"\b(times|post|news|herald|journal|tribune|chronicle|gazette|star|globe|sun|daily|inquirer|press|"
    r"nyheter|politiken|dagens|zeitung|el pa[ií]s|le monde|guardian|observer|oregonian|register|record|"
    r"courier|dispatch|bee|examiner|republic|sentinel|plain dealer|courant|monitor|american|mercury|ledger|"
    r"traveller|traveler|shimbun|rep[uú]blica|newspapers?|today|clarion|telegram|enquirer|bulletin)\b",
    re.I,
)


def _one_outlet(text: str) -> str | None:
    text = re.sub(r"\s+", " ", text).strip(" .,;")
    text = re.sub(r"(?i)^for\s+", "", text)  # "for The New York Times": on assignment
    if not text:
        return None
    low = text.lower()
    for rx, std in _ALIASES.items():
        if re.search(rx, low):
            return std
    return text


def _one_type(std: str) -> str:
    if std in _AGENCIES or re.search(
        r"(?i)\b(news agency|press agency|agency|agencia|agence|agentur)\b", std
    ):
        return "agency"
    if std in _COLLECTIVES:
        return "collective"
    if std == "Independent":
        return "independent"
    if _MAGAZINE.search(std):
        return "magazine"
    if _PAPER.search(std):
        return "newspaper"
    return "other"


def normalise_outlet(name: Any) -> str | None:
    """Return a standard name for a newspaper, magazine or agency (``"AP"`` -> ``"Associated Press"``).

    Credits that name several, such as ``"Panos Pictures, for NPR"`` or
    ``"Pulitzer Center, New Zealand Geographic"``, give the first that is a
    news organisation (agency, collective, newspaper or magazine), else the
    first named; ``"for ..."`` (on assignment) counts as the outlet itself.
    """
    text = str1(name)
    if text is None:
        return None
    parts = [o for o in (_one_outlet(p) for p in re.split(r",\s*", text)) if o]
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]
    return next((o for o in parts if _one_type(o) != "other"), parts[0])


def outlet_type(name: Any) -> str | None:
    """Classify an outlet by type.

    ``agency`` (news or photo agency), ``collective``, ``magazine``, ``newspaper``,
    ``independent`` or ``other`` (broadcasters, online media, publishers).
    """
    std = normalise_outlet(name)
    return None if std is None else _one_type(std)


def _frame(rows: list[dict[str, Any]]) -> pd.DataFrame:
    out = pd.DataFrame(rows, columns=COLUMNS)
    out["outlet"] = out["outlet"].map(normalise_outlet)
    out["outlet_type"] = out["outlet"].map(outlet_type)
    out["staff"] = (
        out["photographer"]
        .astype(object)
        .fillna("")
        .str.fullmatch(r"(?i)(the )?staff( of .*)?|staff photographers")
    )
    out.loc[out["staff"], "photographer"] = None
    out["year"] = pd.to_numeric(out["year"], errors="coerce").astype("Int64")
    return out.sort_values(["year", "category", "prize"], na_position="last", ignore_index=True)


# Pulitzer (Wikipedia) -------------------------------------------------------------------


def _clean(text: str | None) -> str | None:
    if text is None:
        return None
    text = re.sub(r"\[\s*[\w ]+\s*\]", "", text)  # [1], [note 2]
    text = re.sub(r"\s+([,.;:!?)]|['’]s\b)", r"\1", re.sub(r"\s+", " ", text))
    return text.strip(' "“”') or None


def _wiki_rows(html: str) -> list[list[str | None]]:
    """Return the rows of the largest wikitable, with row spans filled in."""
    from bs4 import BeautifulSoup

    doc = BeautifulSoup(html, "html.parser")
    tables = doc.find_all("table", class_="wikitable")
    if not tables:
        return []
    table = max(tables, key=lambda t: len(t.find_all("tr")))
    rows: list[list[str | None]] = []
    carry: dict[int, tuple[str | None, int]] = {}
    for tr in table.find_all("tr"):
        cells = tr.find_all(["th", "td"])
        row: list[str | None] = []
        i = 0
        queue = list(cells)
        while queue or i in carry:
            if i in carry:
                value, left = carry.pop(i)
                row.append(value)
                if left > 1:
                    carry[i] = (value, left - 1)
            else:
                c = queue.pop(0)
                value = _clean(c.get_text(" ", strip=True))
                row.append(value)
                raw = c.get("rowspan")
                span = int(raw) if isinstance(raw, str) and raw.isdigit() else 1
                if span > 1:
                    carry[i] = (value, span - 1)
            i += 1
        rows.append(row)
    return rows


def _pulitzer(contest: str, delay: float) -> pd.DataFrame:
    from bs4 import BeautifulSoup

    page = _WIKI_PAGES[contest]
    url = _WIKI_API.format(page)
    html = http.get_object(url, delay=delay, cache=True).get("parse")
    html = html.get("text") if isinstance(html, dict) else None
    if not html:
        raise http.ArchiveError(f"Wikipedia did not return the page {page}.")
    source = f"https://en.wikipedia.org/wiki/{page}"
    when = utc_now()
    name = CONTESTS[contest]
    rows: list[dict[str, Any]] = []
    table = _wiki_rows(html)
    if table:
        head = [str(h or "").lower() for h in table[0]]

        def col(row: list[str | None], *keys: str) -> str | None:
            for k in keys:
                for j, h in enumerate(head):
                    if k in h and j < len(row):
                        return row[j]
            return None

        for r in table[1:]:
            year = col(r, "year")
            if not year or not re.match(r"\d{4}", year):
                continue
            citation = col(r, "rationale", "citation")
            rows.append(
                {
                    "contest": name,
                    "year": int(year[:4]),
                    "category": name.replace("Pulitzer Prize for ", ""),
                    "prize": "winner",
                    "photographer": col(r, "name"),
                    "outlet": col(r, "publication"),
                    "title": _title_in(citation),
                    "citation": citation,
                    "source_url": source,
                    "retrieved_at": when,
                }
            )
    if contest == "pulitzer_breaking_news_photography":
        doc = BeautifulSoup(html, "html.parser")
        for li in doc.find_all("li"):
            text = _clean(li.get_text(" ", strip=True)) or ""
            m = re.match(r"(19\d{2})\s*:\s*(.+)$", text)
            if not m:
                continue
            who, outlet, rest = _split_spot(m.group(2))
            rows.append(
                {
                    "contest": name,
                    "year": int(m.group(1)),
                    "category": "Spot News Photography",
                    "prize": "winner",
                    "photographer": who,
                    "outlet": outlet,
                    "title": _title_in(rest),
                    "citation": rest,
                    "source_url": source,
                    "retrieved_at": when,
                }
            )
    return _frame(rows)


def _split_spot(text: str) -> tuple[str | None, str | None, str | None]:
    """Split ``"Rocco Morabito, Jacksonville Journal, for his photograph..."``."""
    staff = re.match(r"(?i)((?:the )?(?:photo(?:graphy)? )?staff) of (?:the )?([^,]+),\s*(.*)$", text)
    if staff:  # "Photo staff of the Oakland Tribune, California, for ..."
        rest = re.sub(r"^[^,]*?,\s*(?=(?:for|of)\b)", "", staff.group(3))
        return "staff", staff.group(2).strip(), rest or None
    m = re.match(r"(.+?),\s*(.+?),\s*((?:for|of)\b.*)$", text)
    if m:
        return m.group(1), m.group(2), m.group(3)
    parts = [p.strip() for p in text.split(",")]
    return (parts[0] if parts else None), (parts[1] if len(parts) > 1 else None), ", ".join(parts[2:]) or None


def _title_in(text: str | None) -> str | None:
    """Return the quoted title in a citation: ``Homecoming`` in ``for his photo entitled, "Homecoming."``."""
    if not text:
        return None
    m = re.search(r"[\"“'‘]\s*([^\"“”'‘’]{3,120}?)[\s.,]*[\"”'’]", text)
    return m.group(1).strip() if m else None


# Pictures of the Year (poy.org) -----------------------------------------------------------


def poy_parse_winners(html: str, year: int, url: str) -> list[dict[str, Any]]:
    """Parse a Pictures of the Year winners list into awards."""
    from bs4 import BeautifulSoup

    doc = BeautifulSoup(html, "html.parser")
    rows: list[dict[str, Any]] = []
    for table in doc.find_all("table"):
        division = table.find_previous("h2")
        div = division.get_text(" ", strip=True).title() if division else None
        category = None
        for tr in table.find_all("tr"):
            cells = tr.find_all("td")
            if len(cells) == 1 and cells[0].get("colspan"):
                category = _clean(cells[0].get_text(" ", strip=True))
                continue
            place = tr.find("td", class_="place01") or tr.find("td", id="place01")
            if place is None or len(cells) < 2:
                continue
            who, outlet, title = _split_poy(cells[1].get_text(" ", strip=True))
            link = cells[1].find("a", href=True)
            entry = None
            if link is not None:
                href = str(link.get("href") or "")
                entry = (
                    href if href.startswith("http") else POY + ("" if href.startswith("/") else "/") + href
                )
            rows.append(
                {
                    "contest": CONTESTS["pictures_of_the_year"],
                    "year": year,
                    "category": " - ".join(x for x in (div, category.title() if category else None) if x)
                    or None,
                    "prize": _clean(place.get_text(" ", strip=True)),
                    "photographer": who,
                    "outlet": outlet,
                    "title": title,
                    "url": entry,
                    "source_url": url,
                }
            )
    return rows


def _split_poy(text: str) -> tuple[str | None, str | None, str | None]:
    """Split ``Name, Outlet, “Title”`` (2021-2023) or ``Name / Outlet`` (2020)."""
    text = re.sub(r"\s+", " ", text).strip()
    title = None
    if " / " in text:
        who, _, rest = text.partition(" / ")
        return who.strip() or None, rest.strip(" ,") or None, None
    m = re.search(r"[“\"]([^”\"]+)[”\"]\s*$", text)
    if m:
        title = m.group(1).strip()
        text = text[: m.start()].strip(" ,")
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if title is None and len(parts) > 2 and parts[-1].lower() == "untitled":
        title = parts.pop()
    if not parts:
        return None, None, title
    return parts[0], ", ".join(parts[1:]) or None, title


def _poy(years: Iterable[int] | None, delay: float) -> pd.DataFrame:
    wanted = set(POY_EDITIONS.values()) if years is None else {int(y) for y in years}
    rows: list[dict[str, Any]] = []
    for edition, year in POY_EDITIONS.items():
        if year not in wanted:
            continue
        url = f"{POY}/{edition}/winners.html"
        try:
            html = http.get_text(url, delay=max(delay, 2.0), cache=True)
        except http.ArchiveError as e:
            warnings.warn(f"Pictures of the Year {year}: {e}", stacklevel=3)
            continue
        when = utc_now()
        rows.extend({**r, "retrieved_at": when} for r in poy_parse_winners(html, year, url))
    missing = sorted(wanted - set(POY_EDITIONS.values()))
    if missing:
        warnings.warn(
            f"poy.org publishes winners lists for {min(POY_EDITIONS.values())}-{max(POY_EDITIONS.values())} "
            f"only; not read: {missing}.",
            stacklevel=3,
        )
    return _frame(rows)


# World Press Photo ----------------------------------------------------------------------


def winners_from_table(table: pd.DataFrame) -> pd.DataFrame:
    """Turn a table of :func:`web` (``"world_press_photo"``) into one row per award."""
    rows = []
    for r in table.to_dict("records"):
        award = str1(r.get("award")) or ""
        parts = [p.strip() for p in award.split(" - ") if p.strip()]
        year = int(parts[0][:4]) if parts and parts[0][:4].isdigit() else None
        prize = (
            parts[-1] if len(parts) >= 3 and re.search(r"prize|mention|nominee", parts[-1], re.I) else None
        )
        cats = parts[1:-1] if prize else parts[1:]
        rows.append(
            {
                "contest": CONTESTS["world_press_photo"],
                "year": year,
                "category": " - ".join(cats) or None,
                "prize": prize or ("winner" if year else None),
                "photographer": str1(r.get("photographer")),
                "outlet": str1(r.get("agency")),
                "title": str1(r.get("title")),
                "citation": str1(r.get("jury_comment")),
                "url": str1(r.get("url")),
                "source_url": str1(r.get("request_url")),
                "retrieved_at": str1(r.get("retrieved_at")),
            }
        )
    return _frame(rows)


# Entry point ----------------------------------------------------------------------------


def winners(
    contest: str,
    *,
    years: Iterable[int] | None = None,
    contact: str | None = None,
    legal_basis: str | None = None,
    delay: float = 2.0,
    details: bool = True,
) -> pd.DataFrame:
    """Awards of a photojournalism contest, one row per award.

    Parameters
    ----------
    contest
        A name in :data:`CONTESTS`.
    years
        Years to keep (the year of the contest; photographs are usually from
        the year before).
    contact, legal_basis
        Needed for ``"world_press_photo"``, which reads the contest's site
        with :func:`web`; see there.
    delay
        Seconds between requests.
    details
        For ``"world_press_photo"``: read every photograph's page (outlet,
        jury). Slower; without it only category, prize and photographer.

    Returns
    -------
    pandas.DataFrame
        Columns ``contest``, ``year``, ``category``, ``prize``,
        ``photographer``, ``outlet``, ``outlet_type``, ``title``,
        ``citation``, ``staff`` (an award to a newspaper's staff), ``url``,
        ``source_url`` and ``retrieved_at``.

    Examples
    --------
    >>> import image_archive as ia
    >>> feature = ia.winners("pulitzer_feature_photography")  # doctest: +SKIP
    >>> ia.contest_summary(feature, by="decade")  # doctest: +SKIP

    """
    if contest not in CONTESTS:
        raise ValueError(f"Unknown contest {contest!r}; one of {', '.join(CONTESTS)}.")
    if contest == "world_press_photo":
        if not contact or not legal_basis:
            raise ValueError("world_press_photo reads the contest's site: give contact= and legal_basis=.")
        from .webpages import web

        return winners_from_table(
            web("world_press_photo", contact=contact, legal_basis=legal_basis, years=years, details=details)
        )
    if contest == "pictures_of_the_year":
        return _poy(years, delay)
    out = _pulitzer(contest, delay)
    if years is not None:
        out = out[out["year"].isin({int(y) for y in years})].reset_index(drop=True)
    return out


# Analysis -------------------------------------------------------------------------------


def _hhi(counts: pd.Series) -> float:
    shares = counts / counts.sum()
    return float(round((shares**2).sum() * 10000, 1))


def contest_summary(awards: pd.DataFrame, *, by: str | None = None, top: int = 5) -> pd.DataFrame:
    """Describe who wins: concentration among outlets, agencies, staff awards and repeat winners.

    Parameters
    ----------
    awards
        One or several tables from :func:`winners` (concatenate them).
    by
        ``"decade"``, ``"year"`` or a column, to compare periods or
        categories; by default the whole span of each contest.
    top
        How many leading outlets to report.

    Returns
    -------
    pandas.DataFrame
        One row per contest (and group): ``awards``, ``outlets``,
        ``hhi_outlets`` (Herfindahl-Hirschman index, 0-10,000; above 2,500
        is usually read as highly concentrated), ``top_share`` (share of the
        ``top`` leading outlets), ``top_outlets``, ``agency_share``,
        ``staff_share``, ``photographers`` and ``repeat_share`` (share of
        awards won by photographers who won more than once in the group).

    """
    d = awards.copy()
    keys = ["contest"]
    if by == "decade":
        d["decade"] = (d["year"] // 10 * 10).astype("Int64")
        keys.append("decade")
    elif by is not None:
        keys.append(by)
    rows = []
    for key, g in d.groupby(keys, dropna=False, sort=True):
        key = key if isinstance(key, tuple) else (key,)
        outlets = g["outlet"].dropna()
        counts = outlets.value_counts()
        people = g["photographer"].dropna()
        per = people.value_counts()
        rows.append(
            {
                **dict(zip(keys, key, strict=True)),
                "awards": len(g),
                "outlets": int(counts.size),
                "hhi_outlets": _hhi(counts) if counts.size else np.nan,
                "top_share": round(float(counts.head(top).sum() / counts.sum()), 3)
                if counts.size
                else np.nan,
                "top_outlets": "; ".join(f"{k} ({v})" for k, v in counts.head(top).items()),
                "agency_share": round(float((g["outlet_type"] == "agency").sum() / max(outlets.size, 1)), 3),
                "staff_share": round(float(g["staff"].eq(True).fillna(False).mean()), 3),
                "photographers": int(per.size),
                "repeat_share": round(float(per[per > 1].sum() / max(people.size, 1)), 3),
            }
        )
    return pd.DataFrame(rows)
