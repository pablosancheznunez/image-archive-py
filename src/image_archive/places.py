"""Places: country codes, continents and coordinates for the places that records name."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import quote

import numpy as np
import pandas as pd

from . import http
from ._util import is_missing, wikidata_id
from .table import conform
from .webpages import _countries, country_in_text

__all__ = ["country_code", "fill_places", "geocode"]

_ALIASES = {
    "england": "GB",
    "scotland": "GB",
    "wales": "GB",
    "northern ireland": "GB",
    "great britain": "GB",
    "britain": "GB",
    "united states of america": "US",
    "usa": "US",
    "u.s.a.": "US",
    "holland": "NL",
    "the netherlands": "NL",
    "persia": "IR",
    "burma": "MM",
    "ceylon": "LK",
    "siam": "TH",
    "ottoman empire": "TR",
    "prussia": "DE",
    "bohemia": "CZ",
    "soviet union": "RU",
    "ussr": "RU",
    "east germany": "DE",
    "west germany": "DE",
}


def country_code(place: str | None) -> str | None:
    """Return the ISO 3166 code of a country, given its name, code, a historical name or a text naming it.

    Historical names are mapped to today's country (``"Ceylon"`` to ``LK``,
    ``"Prussia"`` to ``DE``); in a longer text, the last country named is
    used.
    """
    if is_missing(place):
        return None
    s = str(place).strip()
    cc = _countries()
    if s.upper() in set(cc["iso2"]):
        return s.upper()
    key = s.lower()
    if key in _ALIASES:
        return _ALIASES[key]
    match = cc.loc[cc["name"].str.lower() == key, "iso2"]
    if len(match):
        return str(match.iloc[0])
    return country_in_text(s)


def fill_places(table: pd.DataFrame) -> pd.DataFrame:
    """Add ``country_iso2`` and ``continent`` to a table.

    The country is taken from ``country`` when the archive gives it, and
    otherwise looked for in ``place_text``.
    """
    out = conform(table)
    where = out["country"].where(out["country"].notna(), out["place_text"])
    iso = where.map(country_code)
    continents = _countries().set_index("iso2")["continent"]
    out["country_iso2"] = iso
    out["continent"] = iso.map(continents)
    return out


# Coordinates ---------------------------------------------------------------------------------


def _coords(entity: Mapping[str, Any]) -> tuple[float, float] | None:
    for claim in (entity.get("claims") or {}).get("P625") or []:
        v = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if isinstance(v, Mapping) and v.get("latitude") is not None:
            return float(v["latitude"]), float(v["longitude"])
    return None


def _wikidata_places(
    ids: Iterable[str], language: str, delay: float
) -> dict[str, tuple[float, float, str | None]]:
    from .wikidata import _entities, _label

    out = {}
    for qid, ent in _entities(ids, "claims|labels", language, delay).items():
        c = _coords(ent)
        if c:
            out[qid] = (c[0], c[1], _label(ent, language))
    return out


def _queries(text: str) -> list[str]:
    """Texts to search, from the most to the least specific."""
    inner = re.findall(r"[(\[]([^)\]]+)[)\]]", text)
    base = re.sub(r"\s*[(\[][^)\]]*[)\]]", " ", text)
    tidy = [re.sub(r"\s+", " ", re.sub(r"[?\[\]]", " ", t)).strip(" ,.;") for t in [text, base, *inner]]
    out = []
    for t in tidy:
        out.append(t)
        out.append(re.split(r"[,;]", t)[0].strip())
    return [q for q in dict.fromkeys(out) if q]


def _search_wikidata(text: str, language: str, delay: float) -> tuple[str, float, float, str | None] | None:
    from .wikidata import _get

    for q in _queries(text):
        res = _get(
            f"action=wbsearchentities&search={quote(q)}&language={language}&uselang={language}&type=item&limit=5",
            delay,
        )
        ids = [str(h["id"]) for h in res.get("search") or []]
        if not ids:
            continue
        found = _wikidata_places(ids, language, delay)
        for qid in ids:  # Wikidata's order: the most likely first
            if qid in found:
                lat, lon, label = found[qid]
                return qid, lat, lon, label
    return None


def _search_nominatim(text: str, server: str, delay: float) -> tuple[float, float, str | None] | None:
    url = f"{server.rstrip('/')}/search?q={quote(text)}&format=jsonv2&limit=1"
    res = http.get_json(url, delay=delay)
    if isinstance(res, list) and res and isinstance(res[0], dict) and res[0].get("lat"):
        return float(res[0]["lat"]), float(res[0]["lon"]), res[0].get("display_name")
    return None


def geocode(
    table: pd.DataFrame,
    *,
    language: str = "en",
    nominatim: str | None = None,
    overwrite: bool = False,
    delay: float = 1.0,
) -> pd.DataFrame:
    """Add coordinates (``lat``, ``lon``) to records from their place.

    Records with a Wikidata place (``place_wikidata``) take its coordinates.
    The others are looked up by their ``place_text`` in Wikidata: the whole
    text first, then its first part ("Osaka, Japan" -> "Osaka"); the first
    search result that has coordinates is kept. Each distinct place is asked
    once. Existing coordinates are kept unless ``overwrite``.

    Parameters
    ----------
    table
        An image table.
    language
        Language of the place names, for the search.
    nominatim
        Base URL of a Nominatim server (OpenStreetMap) to try when Wikidata
        finds nothing. Use your own or one whose terms allow it: the public
        server's usage policy forbids bulk geocoding.
    overwrite
        Replace coordinates the records already have.
    delay
        Seconds between requests.

    Returns
    -------
    pandas.DataFrame
        The table with ``lat`` and ``lon`` filled, and ``geo_source``
        (``record``, ``wikidata:Q...``, ``nominatim``) and ``geo_match`` (the
        place found, to check). Automatic matches can be wrong ("Paris" may be
        Paris, Texas): review ``geo_match`` before mapping.

    """
    out = conform(table).copy()
    had = out["lat"].notna() & out["lon"].notna()
    out["geo_source"] = np.where(had, "record", None)
    out["geo_match"] = None
    need = ~had | overwrite
    qids = out.loc[need, "place_wikidata"].map(lambda v: None if is_missing(v) else wikidata_id(v))
    by_id = (
        _wikidata_places([q for q in qids.dropna().unique()], language, delay) if qids.notna().any() else {}
    )
    for i, q in qids.dropna().items():
        if q in by_id:
            lat, lon, label = by_id[q]
            out.loc[i, ["lat", "lon", "geo_source", "geo_match"]] = [lat, lon, f"wikidata:{q}", label]
    done = out["geo_source"].notna() & (out["geo_source"] != "record") | (had & (not overwrite))
    texts = out.loc[~done, "place_text"].map(lambda v: None if is_missing(v) else str(v).strip())
    found: dict[str, tuple[float, float, str, str | None]] = {}
    for text in texts.dropna().unique():
        hit = _search_wikidata(text, language, delay)
        if hit:
            found[text] = (hit[1], hit[2], f"wikidata:{hit[0]}", hit[3])
        elif nominatim:
            n = _search_nominatim(text, nominatim, delay)
            if n:
                found[text] = (n[0], n[1], "nominatim", n[2])
    for i, text in texts.dropna().items():
        if text in found:
            out.loc[i, ["lat", "lon", "geo_source", "geo_match"]] = list(found[text])
    return out
