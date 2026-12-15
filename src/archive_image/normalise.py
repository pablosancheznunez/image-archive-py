"""Normalisation of dates, photographic processes, rights and dimensions.

Archives describe the same things in many ways. These functions turn the
descriptions into comparable values, with the same rules as the R package
*photoarchive*: dates become ranges of years with a precision (in the spirit
of the Extended Date/Time Format), medium descriptions in several languages
become processes of the Getty Art and Architecture Thesaurus, and rights
statements become a label and a reuse category.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

import numpy as np
import pandas as pd

__all__ = [
    "classify_process",
    "classify_rights",
    "normalise_table",
    "parse_cm",
    "parse_dates",
    "processes",
    "rights_vocabulary",
]

_ROMAN = {
    "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10,
    "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15, "XVI": 16, "XVII": 17, "XVIII": 18,
    "XIX": 19, "XX": 20, "XXI": 21,
}  # fmt: skip

_APPROX = re.compile(r"\b(ca\.?|c\.|circa|about|around|hacia|h\.|aprox|vers|um)\s*\d")
_CENTURY = re.compile(r"(\d{1,2})(st|nd|rd|th)\s+century")
_ROMAN_CENTURY = re.compile(r"(?:^|\bS\.?\s*|SIGLO\s+)([XVI]{1,5})(?:E)?\b")
_ROMAN_CONTEXT = re.compile("s\\.|siglo|siècle|siecle|^[xvi]+$")
_DECADE = re.compile(r"(1[6-9]\d|20[0-2])0s\b")
_YEAR = re.compile(r"(?<!\d)(1[5-9]\d{2}|20[0-3]\d)(?!\d)")
_SHORT_RANGE = re.compile(r"(1[5-9]\d{2}|20[0-3]\d)\s*[-/]\s*(\d{2})(?!\d)")
_BEFORE = re.compile(r"before|antes de|avant|vor\b")
_AFTER = re.compile("after|después de|despues de|après|nach\\b")
_CM = re.compile("([0-9]+(?:[.,][0-9]+)?)\\s*[x×]\\s*([0-9]+(?:[.,][0-9]+)?)\\s*cm")
_UNKNOWN_AUTHOR = re.compile(
    "^(unknown|anonymous|unidentified|artist unknown|desconocido|an[oó]nimo|inconnu|unbekannt)\\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DateRange:
    """A date normalised to a range of years."""

    start: float | None
    end: float | None
    precision: str | None


_NONE = DateRange(None, None, None)


def _century(c: int, s: str) -> DateRange:
    start = (c - 1) * 100
    end = start + 99
    if re.search("early|first half|principios|primera mitad|début", s):
        end = start + 49
    if re.search("late|second half|finales|segunda mitad|fin", s):
        start = start + 50
    if re.search("mid|mediados|milieu", s):
        start = start + 25
        end = start + 50
    return DateRange(float(start), float(end), "century")


def parse_date(text: Any) -> DateRange:
    """Parse one date as written by an archive; see :func:`parse_dates`."""
    if text is None or (isinstance(text, float) and math.isnan(text)):
        return _NONE
    raw = str(text).strip()
    if not raw:
        return _NONE
    s = raw.lower()
    approx = bool(_APPROX.search(s)) or "?" in s
    s = re.sub("[–—]", "-", s)
    m = _CENTURY.search(s)
    if m:
        return _century(int(m.group(1)), s)
    m = _ROMAN_CENTURY.search(s.upper())
    if m and m.group(1) in _ROMAN and _ROMAN_CONTEXT.search(s):
        return _century(_ROMAN[m.group(1)], s)
    m = _DECADE.search(s)
    if m:
        d = float(m.group(1) + "0")
        return DateRange(d, d + 9, "decade")
    years = [float(y) for y in _YEAR.findall(s)]
    short = _SHORT_RANGE.search(s)
    if short and len(years) == 1:
        y1 = float(short.group(1))
        y2 = float(short.group(1)[:2] + short.group(2))
        if y2 >= y1:
            return DateRange(y1, y2, "range")
    if not years:
        return _NONE
    if _BEFORE.search(s):
        return DateRange(min(years) - 10, min(years), "approximate")
    if _AFTER.search(s):
        return DateRange(max(years), max(years) + 10, "approximate")
    start, end = min(years), max(years)
    precision = "approximate" if approx else ("year" if start == end else "range")
    if approx and start == end:
        start, end = start - 2, end + 2
    return DateRange(start, end, precision)


def parse_dates(dates: Iterable[Any]) -> pd.DataFrame:
    """Parse the dates of images as written by archives.

    Archives write dates in many ways: ``"1936"``, ``"ca. 1936"``,
    ``"1930s"``, ``"1876-77"``, ``"July 28, 1845"``, ``"before 1900"``,
    ``"19th century"``, ``"s. XIX"``. Each is turned into a range of years
    with its precision, in the spirit of the Extended Date/Time Format (EDTF).

    Parameters
    ----------
    dates
        Dates as written by the source.

    Returns
    -------
    pandas.DataFrame
        Columns ``text``, ``start``, ``end`` and ``precision`` (``"year"``,
        ``"decade"``, ``"range"``, ``"century"``, ``"approximate"`` or
        missing).

    Examples
    --------
    >>> import archive_image as aimg
    >>> aimg.parse_dates(["ca. 1936", "1930s", "s. XIX"])[["start", "end", "precision"]].values.tolist()
    [[1934.0, 1938.0, 'approximate'], [1930.0, 1939.0, 'decade'], [1800.0, 1899.0, 'century']]

    """
    values = list(dates)
    parsed = [parse_date(v) for v in values]
    return pd.DataFrame(
        {
            "text": [None if v is None else str(v) for v in values],
            "start": pd.array([p.start for p in parsed], dtype="float64"),
            "end": pd.array([p.end for p in parsed], dtype="float64"),
            "precision": [p.precision for p in parsed],
        }
    )


def _read_csv(name: str) -> pd.DataFrame:
    with resources.files("archive_image.data").joinpath(name).open("r", encoding="utf-8") as fh:
        return pd.read_csv(fh, dtype=str, keep_default_na=False, na_values=[""])


@cache
def _processes() -> pd.DataFrame:
    p = _read_csv("processes.csv")
    p["_rx"] = pd.Series([re.compile(pat) for pat in p["patterns"]], index=p.index, dtype=object)
    return p


@cache
def _rights() -> pd.DataFrame:
    r = _read_csv("rights.csv")
    r["_rx"] = pd.Series([re.compile(pat) for pat in r["pattern"]], index=r.index, dtype=object)
    return r


def processes() -> pd.DataFrame:
    """Return the vocabulary of photographic processes.

    Labels in English and Spanish, the identifier in the Getty Art and
    Architecture Thesaurus (AAT) where one has been verified, whether the
    process gives black and white, toned or colour images, and the patterns
    (regular expressions, several languages) used to recognise it.
    """
    return _processes().drop(columns="_rx").copy()


def rights_vocabulary() -> pd.DataFrame:
    """Return the patterns used to recognise rights statements and licences."""
    return _rights().drop(columns="_rx").copy()


def _missing(v: Any) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or (isinstance(v, str) and not v.strip())


def classify_process(descriptions: Iterable[Any]) -> pd.DataFrame:
    """Recognise the photographic process in medium descriptions.

    Parameters
    ----------
    descriptions
        Medium or technique descriptions, such as ``"Gelatin silver print"``
        or ``"Albúmina sobre papel"``.

    Returns
    -------
    pandas.DataFrame
        Columns ``process``, ``aat`` and ``colour``; missing when no process
        is recognised.

    Examples
    --------
    >>> import archive_image as aimg
    >>> aimg.classify_process(["Albumen silver print", "gelatina de plata", "oil on canvas"]).process.tolist()
    ['albumen', 'gelatin_silver', None]

    """
    p = _processes()
    out: list[tuple[Any, Any, Any]] = []
    for d in descriptions:
        hit = None
        if not _missing(d):
            s = str(d).lower()
            for i, rx in enumerate(p["_rx"]):
                if rx.search(s):
                    hit = i
                    break
        if hit is None:
            out.append((None, None, None))
        else:
            row = p.iloc[hit]
            out.append((row["id"], None if pd.isna(row["aat"]) else row["aat"], row["colour"]))
    return pd.DataFrame(out, columns=["process", "aat", "colour"]).astype("object")


def classify_rights(statements: Iterable[Any]) -> pd.DataFrame:
    """Recognise reuse rights in statements, licence URIs and free text.

    The reuse categories are ``"open"`` (public domain or CC0),
    ``"attribution"`` (CC BY and CC BY-SA), ``"non_commercial"``,
    ``"restricted"`` (in copyright or other restrictions) and ``"unknown"``.
    Metadata and images often have different rights; apply this function to
    the rights of the image.

    Examples
    --------
    >>> import archive_image as aimg
    >>> aimg.classify_rights(["http://creativecommons.org/publicdomain/zero/1.0/",
    ...                     "http://rightsstatements.org/vocab/InC/1.0/", None]).reuse.tolist()
    ['open', 'restricted', 'unknown']

    """
    r = _rights()
    out: list[tuple[Any, str]] = []
    for st in statements:
        hit = None
        if not _missing(st):
            s = str(st).lower()
            for i, rx in enumerate(r["_rx"]):
                if rx.search(s):
                    hit = i
                    break
        if hit is None:
            out.append((None, "unknown"))
        else:
            out.append((r["rights_label"].iloc[hit], r["reuse"].iloc[hit]))
    return pd.DataFrame(out, columns=["label", "reuse"]).astype("object")


def parse_cm(text: Any) -> tuple[float | None, float | None]:
    """Read the first ``height x width cm`` pair in a dimensions statement.

    Examples
    --------
    >>> from archive_image.normalise import parse_cm
    >>> parse_cm("Image: 16.2 x 20,4 cm")
    (16.2, 20.4)

    """
    if _missing(text):
        return (None, None)
    m = _CM.search(str(text))
    if not m:
        return (None, None)
    return (float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", ".")))


def _attribution(row: pd.Series) -> str | None:
    parts: list[str] = []
    if not _missing(row["photographer"]):
        parts.append(str(row["photographer"]))
    if not _missing(row["title"]):
        parts.append("“" + str(row["title"]) + "”")
    for c in ("date_text", "institution", "rights_label"):
        if not _missing(row[c]):
            parts.append(str(row[c]))
    return ", ".join(parts) if parts else None


def _join_present(values: Sequence[Any]) -> str | None:
    present = [str(v) for v in values if not _missing(v)]
    return " ".join(present) if present else None


def normalise_table(df: pd.DataFrame) -> pd.DataFrame:
    """Normalise an image table in place of the source's raw values.

    * makers recorded as unknown or anonymous are left empty;
    * dates are parsed into ``date_start``, ``date_end`` and
      ``date_precision`` where the source does not give them;
    * the photographic process is recognised from the medium, classification,
      format and title;
    * rights are classified into ``rights_label`` and ``reuse``;
    * an attribution text and the identifier ``photo_id`` are built.

    Values given by the source are never overwritten.
    """
    df = df.copy()
    who = df["photographer"]
    df.loc[who.notna() & who.astype(str).str.match(_UNKNOWN_AUTHOR), "photographer"] = None

    parsed = parse_dates(df["date_text"].tolist())
    fill = df["date_start"].isna().to_numpy()
    df.loc[fill, "date_start"] = parsed["start"].to_numpy()[fill]
    no_end = df["date_end"].isna().to_numpy()
    df.loc[no_end, "date_end"] = parsed["end"].to_numpy()[no_end]
    no_end = df["date_end"].isna().to_numpy()
    df.loc[no_end, "date_end"] = df["date_start"].to_numpy()[no_end]
    span = (df["date_end"] - df["date_start"]).to_numpy()
    prec = np.where(
        df["date_start"].isna(), None, np.where(span == 0, "year", np.where(span <= 10, "decade", "range"))
    )
    chosen = np.where(fill, parsed["precision"].to_numpy(dtype=object), prec)
    need_prec = df["date_precision"].isna().to_numpy()
    df["date_precision"] = np.where(need_prec, chosen, df["date_precision"].to_numpy(dtype=object))
    df["date_precision"] = df["date_precision"].astype("object")

    need = df["process"].isna().to_numpy()
    if need.any():
        # The medium first: a title such as "La Soupe de Daguerre" must not override "chromogenic prints".
        p = classify_process(df["medium"][need].tolist())
        rest = p["process"].isna().to_numpy()
        if rest.any():
            text = [
                _join_present([m, c, f, t])
                for m, c, f, t in zip(
                    df["medium"][need][rest],
                    df["classification"][need][rest],
                    df["format"][need][rest],
                    df["title"][need][rest],
                    strict=True,
                )
            ]
            p.loc[rest] = classify_process(text).to_numpy()
        idx = df.index[need]
        df.loc[idx, "process"] = p["process"].to_numpy()
        aat_missing = df.loc[idx, "process_aat"].isna().to_numpy()
        df.loc[idx[aat_missing], "process_aat"] = p["aat"].to_numpy()[aat_missing]
        colour_missing = df.loc[idx, "colour"].isna().to_numpy()
        df.loc[idx[colour_missing], "colour"] = p["colour"].to_numpy()[colour_missing]

    src = np.where(df["rights_uri"].isna(), df["rights_text"], df["rights_uri"])
    r = classify_rights(src.tolist())
    lab = df["rights_label"].isna().to_numpy()
    df.loc[lab, "rights_label"] = r["label"].to_numpy()[lab]
    reu = df["reuse"].isna().to_numpy()
    df.loc[reu, "reuse"] = r["reuse"].to_numpy()[reu]
    att = df["attribution_text"].isna().to_numpy()
    if att.any():
        df.loc[att, "attribution_text"] = [_attribution(row) for _, row in df[att].iterrows()]
    pid = df["photo_id"].isna().to_numpy()
    df.loc[pid, "photo_id"] = (df["source"].astype(str) + ":" + df["source_id"].astype(str))[pid]
    for c in ("photographer", "date_precision", "process", "process_aat", "colour", "rights_label", "reuse"):
        df[c] = df[c].astype("object").where(df[c].notna(), None)
    return df.reset_index(drop=True)
