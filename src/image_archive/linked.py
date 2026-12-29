"""Linked open data: SPARQL queries to Wikidata, the Getty and other endpoints."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import pandas as pd

from . import http

__all__ = ["GETTY_MUSEUM", "WIKIDATA", "sparql", "sparql_literal"]

WIKIDATA = "https://query.wikidata.org/sparql"
GETTY_MUSEUM = "https://data.getty.edu/museum/collection/sparql"


def sparql(query: str, endpoint: str = WIKIDATA, *, delay: float = 1.0, cache: bool = True) -> pd.DataFrame:
    """Run a SPARQL ``SELECT`` query and return one column per variable.

    Parameters
    ----------
    query
        The query.
    endpoint
        The SPARQL endpoint: :data:`WIKIDATA` (the default),
        :data:`GETTY_MUSEUM`, or any other.
    delay
        Seconds between requests to the endpoint.
    cache
        Keep the answer in the disk cache, if one is configured.

    Examples
    --------
    >>> import image_archive as ia
    >>> ia.sparql('SELECT ?p WHERE { ?p wdt:P106 wd:Q33231 } LIMIT 3')  # doctest: +SKIP

    """
    url = f"{endpoint}?format=json&query={quote(query, safe='')}"
    res = http.get_object(
        url, delay=delay, cache=cache, headers={"Accept": "application/sparql-results+json"}
    )
    names = (res.get("head") or {}).get("vars") or []
    rows: list[dict[str, Any]] = [
        {v: (b.get(v) or {}).get("value") for v in names}
        for b in (res.get("results") or {}).get("bindings") or []
    ]
    return pd.DataFrame(rows, columns=names)


def sparql_literal(text: str) -> str:
    """Quote text as a SPARQL string literal."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ")
    return f'"{escaped}"'
