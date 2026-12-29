"""Small helpers shared by the readers."""

from __future__ import annotations

import html
import json
import math
import re
from collections.abc import Iterable
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any, TypeVar, cast

import pandas as pd

T = TypeVar("T")


def utc_now() -> str:
    """Return the current time in UTC, ISO 8601."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_missing(v: Any) -> bool:
    """Whether a value is missing: None, NaN, NA or blank text."""
    if v is None or v is pd.NA or v is pd.NaT:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    return isinstance(v, str) and not v.strip()


def _flatten(x: Any) -> list[Any]:
    if x is None:
        return []
    if isinstance(x, (list, tuple)):
        out: list[Any] = []
        for i in x:
            out.extend(_flatten(i))
        return out
    if isinstance(x, dict):
        out = []
        for i in x.values():
            out.extend(_flatten(i))
        return out
    return [x]


def str1(x: Any) -> str | None:
    """Return the first non-empty value as stripped text."""
    for v in _flatten(x):
        if not is_missing(v):
            return str(v).strip()
    return None


def strs(x: Any, sep: str = "; ") -> str | None:
    """Join all the distinct non-empty values."""
    seen: list[str] = []
    for v in _flatten(x):
        if is_missing(v):
            continue
        s = str(v).strip()
        if s not in seen:
            seen.append(s)
    return sep.join(seen) if seen else None


def num1(x: Any) -> float | None:
    """Return the first value as a number, if it is one."""
    s = str1(x)
    if s is None:
        return None
    try:
        return float(s)
    except ValueError:
        return None


class _TextParser(HTMLParser):
    _BREAKS = frozenset({"br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._BREAKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._BREAKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def plain_text(x: Any) -> str | None:
    """Turn HTML or rich text into plain text, keeping paragraph breaks."""
    s = str1(x)
    if s is None:
        return None
    if not re.search(r"<|&[a-zA-Z#0-9]+;", s):
        return s
    p = _TextParser()
    try:
        p.feed(s)
        p.close()
        txt = "".join(p.parts)
    except Exception:  # pragma: no cover - HTMLParser is lenient
        txt = re.sub(r"<[^>]+>", "", html.unescape(s))
    txt = re.sub("[ \t ]+", " ", txt)
    txt = re.sub(r" *\n *", "\n", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
    return txt or None


def texts_of(
    x: Any, fields: Iterable[str] = ("description", "citation", "inscription", "title", "text")
) -> str | None:
    """Collect the text of a list of records such as ``[{"description": ...}]``."""
    if x is None:
        return None
    if isinstance(x, str):
        return plain_text(x)
    fields = tuple(fields)
    vals: list[Any] = []
    for item in x if isinstance(x, list) else [x]:
        if isinstance(item, dict):
            picked = [item[f] for f in fields if f in item]
            vals.extend(_flatten(picked) if picked else _flatten(item))
        else:
            vals.extend(_flatten(item))
    joined = strs(vals, sep="\n")
    return plain_text(joined) if joined else None


def to_json(x: Any) -> str | None:
    """Serialise a record as compact JSON."""
    if x is None:
        return None
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"), default=str)


def wikidata_id(x: Any) -> str | None:
    """Extract a Wikidata identifier (Q...) from a URL or text."""
    s = str1(x)
    if s is None:
        return None
    m = re.search(r"Q[0-9]+", s)
    return m.group(0) if m else None


def progress(items: Iterable[T], *, total: int | None = None, desc: str = "") -> Iterable[T]:
    """Wrap ``items`` in a progress bar for long tasks, when ``tqdm`` is installed and progress is on."""
    from . import http

    if not http._settings.progress or (total is not None and total < 20):
        return items
    try:
        from tqdm.auto import tqdm
    except ImportError:
        return items
    return cast("Iterable[T]", tqdm(items, total=total, desc=desc, leave=False))
