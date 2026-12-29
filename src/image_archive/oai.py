"""OAI-PMH: harvesting catalogues of libraries, archives and repositories.

Many institutions expose their catalogues through the Open Archives
Initiative Protocol for Metadata Harvesting, among them Hispana, Gallica,
Europeana and most institutional repositories. Records are read in simple
Dublin Core (``oai_dc``).
"""

from __future__ import annotations

import json
import os
import re
import warnings
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pandas as pd

from . import http
from ._util import is_missing, str1, to_json, utc_now
from .table import new_table

__all__ = ["DEFAULT_TYPES", "ENDPOINTS", "OaiPage", "harvest", "parse_oai"]

DEFAULT_TYPES = r"photo|fotogr|image|imagen|still|picture|bild"

ENDPOINTS = {
    "bvpb": "https://bvpb.mcu.es/oai/oai.cmd",
}
"""Named OAI-PMH interfaces, usable as ``harvest("bvpb")``.

``bvpb``: Biblioteca Virtual del Patrimonio Bibliográfico (Spain), mostly books
and manuscripts.
"""
"""Records whose type or format matches this expression are kept by default."""

_NS = {
    "oai": "http://www.openarchives.org/OAI/2.0/",
    "dc": "http://purl.org/dc/elements/1.1/",
    "oai_dc": "http://www.openarchives.org/OAI/2.0/oai_dc/",
}
_DC = (
    "title",
    "creator",
    "subject",
    "description",
    "publisher",
    "contributor",
    "date",
    "type",
    "format",
    "identifier",
    "source",
    "language",
    "relation",
    "coverage",
    "rights",
)


@dataclass
class OaiPage:
    """One page of an OAI-PMH response."""

    records: pd.DataFrame
    token: str | None
    error: str | None = None


def parse_oai(xml: str | bytes) -> OaiPage:
    """Parse an OAI-PMH ``ListRecords`` response in Dublin Core.

    Deleted records are dropped. Repeated elements are joined with
    ``" | "``.

    Returns
    -------
    OaiPage
        ``records`` (one row per record, with ``oai_id`` and the fifteen
        Dublin Core elements), the resumption ``token`` if there are more
        pages, and the OAI ``error`` if the repository returned one.

    """
    data = xml.encode("utf-8") if isinstance(xml, str) else xml
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        start = data[:200].decode("utf-8", "replace").strip()
        hint = (
            " (the server sent a web page, not OAI-PMH)"
            if re.match(r"(?is)<!doctype html|<html", start)
            else ""
        )
        raise http.ArchiveError(f"Not an OAI-PMH response{hint}: {e}. It starts: {start[:80]!r}") from None
    err = root.find("oai:error", _NS)
    rows = []
    for rec in root.iter(f"{{{_NS['oai']}}}record"):
        header = rec.find("oai:header", _NS)
        if header is not None and header.get("status") == "deleted":
            continue
        row: dict[str, Any] = {
            "oai_id": str1(header.findtext("oai:identifier", namespaces=_NS)) if header is not None else None
        }
        for f in _DC:
            vals = [str(e.text).strip() for e in rec.iter(f"{{{_NS['dc']}}}{f}") if e.text and e.text.strip()]
            row[f] = " | ".join(dict.fromkeys(vals)) if vals else None
        rows.append(row)
    tok_el = root.find(".//oai:resumptionToken", _NS)
    token = tok_el.text.strip() if tok_el is not None and tok_el.text and tok_el.text.strip() else None
    records = pd.DataFrame(rows, columns=["oai_id", *_DC])
    error = None
    if err is not None:
        error = f"{err.get('code', 'error')}: {(err.text or '').strip()}".strip(": ")
    return OaiPage(records=records, token=token, error=error)


def _split(v: Any) -> list[str]:
    return [] if is_missing(v) else [s.strip() for s in str(v).split("|") if s.strip()]


def _row(r: pd.Series, url: str) -> dict[str, Any]:
    ids = _split(r["identifier"])
    links = [i for i in ids if re.match(r"^https?://", i)]
    images = [i for i in links if re.search(r"\.(jpe?g|png|tiff?)(\?|$)", i, re.IGNORECASE)]
    pages = [i for i in links if i not in images]
    relations = [i for i in _split(r["relation"]) if "manifest" in i.lower()]
    rights_links = [i for i in _split(r["rights"]) if re.match(r"^https?://", i)]
    return {
        "source": "oai",
        "source_id": r["oai_id"],
        "url": str1(pages) or str1(links),
        "title": r["title"],
        "photographer": r["creator"],
        "subjects": r["subject"],
        "description": r["description"],
        "institution": r["publisher"],
        "agency": r["contributor"],
        "date_text": r["date"],
        "format": r["type"],
        "medium": r["format"],
        "collection": r["source"],
        "language": r["language"],
        "iiif_manifest": str1(relations),
        "place_text": r["coverage"],
        "rights_text": r["rights"],
        "rights_uri": str1(rights_links),
        "image_url": str1(images),
        "metadata_rights": "As stated by the repository",
        "access_mode": "oai",
        "request_url": url,
        "retrieved_at": utc_now(),
        "source_record": to_json({k: (None if is_missing(v) else v) for k, v in r.items()}),
    }


def harvest(
    endpoint: str,
    *,
    set: str | None = None,
    from_: str | None = None,
    until: str | None = None,
    types: str | None = DEFAULT_TYPES,
    max_records: int = 1000,
    max_pages: int = 50,
    delay: float = 1.0,
    checkpoint: str | os.PathLike[str] | None = None,
) -> pd.DataFrame:
    """Harvest records from an OAI-PMH repository.

    Records are read in Dublin Core, resumption tokens are followed, and
    (unless ``types`` is ``None``) only records whose ``dc:type`` or
    ``dc:format`` matches the regular expression ``types`` are kept.

    Parameters
    ----------
    endpoint
        Base URL of the OAI-PMH interface, or a name in :data:`ENDPOINTS`.
    set
        Optional set to harvest.
    from_, until
        Optional dates (``"YYYY-MM-DD"``).
    types
        Regular expression applied to type and format, or ``None`` to keep all.
    max_records
        Maximum number of records returned.
    max_pages
        Maximum number of pages requested. With a ``types`` filter, a
        repository with few images could otherwise be read to the end; a
        warning says when the limit stopped the harvest.
    delay
        Seconds between requests.
    checkpoint
        A JSON file where the harvest is saved after every page. If the
        harvest stops (a network error, a closed laptop), calling
        ``harvest()`` again with the same arguments continues from the last
        page instead of starting over. ``max_pages`` counts the pages of each
        call. Delete the file to start a new harvest.

    Returns
    -------
    pandas.DataFrame
        An image table.

    """
    endpoint = ENDPOINTS.get(endpoint, endpoint)
    rows: list[dict[str, Any]] = []
    token: str | None = None
    rx = re.compile(types, re.IGNORECASE) if types else None
    seen_tokens: list[str] = []
    scanned = 0
    query = {"endpoint": endpoint, "set": set, "from": from_, "until": until, "types": types}
    state_file = Path(checkpoint).expanduser() if checkpoint is not None else None
    if state_file is not None and state_file.exists():
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if state.get("query") != query:
            raise ValueError(
                f"The checkpoint {state_file} belongs to another harvest ({state.get('query')}); "
                "use another file or delete it."
            )
        rows, token, seen_tokens, scanned = (
            state["rows"],
            state["token"],
            state["seen_tokens"],
            state["scanned"],
        )
        if state.get("complete") or len(rows) >= max_records:
            return new_table(rows).drop_duplicates("photo_id").head(max_records).reset_index(drop=True)

    def save(complete: bool) -> None:
        if state_file is None:
            return
        state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = state_file.with_name(state_file.name + ".tmp")
        state = {
            "query": query,
            "token": token,
            "seen_tokens": seen_tokens,
            "scanned": scanned,
            "complete": complete,
            "saved_at": utc_now(),
            "rows": rows,
        }
        tmp.write_text(json.dumps(state, ensure_ascii=False, default=str), encoding="utf-8")
        tmp.replace(state_file)

    for page_number in range(1, max_pages + 1):
        if token is None:
            url = f"{endpoint}?verb=ListRecords&metadataPrefix=oai_dc"
            if set:
                url += f"&set={quote(set, safe='')}"
            if from_:
                url += f"&from={from_}"
            if until:
                url += f"&until={until}"
        else:
            url = f"{endpoint}?verb=ListRecords&resumptionToken={quote(token, safe='')}"
        page = parse_oai(http.get_text(url, delay=delay))
        if page.error and not page.error.startswith("noRecordsMatch"):
            raise http.ArchiveError(f"OAI-PMH error from {endpoint}: {page.error}")
        recs = page.records
        scanned += len(recs)
        if rx is not None and len(recs):
            text = recs["type"].astype(object).fillna("") + " " + recs["format"].astype(object).fillna("")
            recs = recs[text.str.contains(rx)]
        rows.extend(_row(r, url) for _, r in recs.iterrows())
        token = page.token
        save(complete=not token)
        if token and token in seen_tokens:
            warnings.warn(
                f"{endpoint} sent the resumption token {token!r} twice; stopping the harvest.", stacklevel=2
            )
            break
        if not token or len(rows) >= max_records:
            break
        if page_number == max_pages:
            warnings.warn(
                f"Stopped after {max_pages} pages ({scanned} records read, {len(rows)} kept) of {endpoint}; "
                "raise max_pages, narrow the harvest with set= or from_=, or pass types=None.",
                stacklevel=2,
            )
        seen_tokens.append(token)
    out = new_table(rows)
    return out.drop_duplicates("photo_id").head(max_records).reset_index(drop=True)
