"""Places: country codes and continents for the places that records name."""

from __future__ import annotations

import pandas as pd

from ._util import is_missing
from .table import conform
from .webpages import _countries, country_in_text

__all__ = ["country_code", "fill_places"]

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
    otherwise looked for in ``place_text``. Same method as
    ``pa_enrich(what = "places")`` in the R package photoarchive.
    """
    out = conform(table)
    where = out["country"].where(out["country"].notna(), out["place_text"])
    iso = where.map(country_code)
    continents = _countries().set_index("iso2")["continent"]
    out["country_iso2"] = iso
    out["continent"] = iso.map(continents)
    return out
