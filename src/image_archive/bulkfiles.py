"""Whole collections published as one file: The Met, MoMA and the Cleveland Museum of Art.

Several museums publish their entire collection as a CSV file. Downloaded
once, it can be used without the network or an API, and gives every
photograph a museum holds, not only those a search returns.

| Source | File | Images |
|---|---|---|
| ``met`` | MetObjects.csv, about 340 MB | Not in the file; use :func:`search` for image links |
| ``moma`` | Artworks.csv, about 73 MB | Links; most images are in copyright |
| ``cma`` | data.csv, about 130 MB | Links for CC0 works |
| ``nga`` | Four open data files of the National Gallery of Art, about 220 MB | IIIF; CC0 for open access |
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from . import http
from ._util import num1, plain_text, str1, strs, to_json, utc_now, wikidata_id
from ._version import __version__
from .normalise import parse_cm, parse_date
from .table import conform, new_table

__all__ = ["BULK_FILES", "NGA_FILES", "bulk", "normalise_cma_row", "normalise_met_row", "normalise_moma_row"]

_CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"

BULK_FILES: dict[str, dict[str, str]] = {
    "met": {
        "url": "https://media.githubusercontent.com/media/metmuseum/openaccess/master/MetObjects.csv",
        "size": "about 340 MB",
        "column": "Department",
        "value": "Photographs",
    },
    "moma": {
        "url": "https://media.githubusercontent.com/media/MuseumofModernArt/collection/main/Artworks.csv",
        "size": "about 73 MB",
        "column": "Classification",
        "value": "Photograph",
    },
    "cma": {
        "url": "https://github.com/ClevelandMuseumArt/openaccess/raw/master/data.csv",
        "size": "about 130 MB",
        "column": "type",
        "value": "Photograph",
    },
}


NGA_FILES = ("objects", "published_images", "objects_constituents", "constituents")
_NGA = "https://github.com/NationalGalleryOfArt/opendata/raw/main/data/{}.csv"


def _cache_dir() -> Path:
    base = http.persistent_cache()
    return Path(base).expanduser() / "bulk"


_VERSION_HEADERS = ("etag", "last-modified", "content-length")


def _meta_path(dest: Path) -> Path:
    return dest.with_name(dest.name + ".json")


def _download(url: str, dest: Path) -> None:
    """Stream a large file to disk, identified as image-archive; the file appears only when complete.

    The server's version headers (ETag, Last-Modified, length) are kept next to
    the file, so that ``bulk(update=True)`` can tell whether it has changed.
    """
    import requests

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with requests.get(
        url, headers={"User-Agent": http.user_agent()}, stream=True, timeout=http._settings.timeout
    ) as r:
        if r.status_code != 200:
            raise http.ArchiveError(f"Could not download {url}: HTTP {r.status_code}")
        version = {k: r.headers.get(k) for k in _VERSION_HEADERS if r.headers.get(k)}
        with part.open("wb") as fh:
            for chunk in r.iter_content(chunk_size=1 << 20):
                fh.write(chunk)
    part.replace(dest)
    _meta_path(dest).write_text(
        json.dumps({"url": url, "downloaded": utc_now(), **version}), encoding="utf-8"
    )


def _changed(url: str, dest: Path) -> bool:
    """Whether the file on the server differs from the copy downloaded (a HEAD request)."""
    import requests

    try:
        stored = json.loads(_meta_path(dest).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    r = requests.head(url, headers={"User-Agent": http.user_agent()}, allow_redirects=True, timeout=30)
    if r.status_code != 200:
        return False  # keep the copy when the server cannot say
    now = {k: r.headers.get(k) for k in _VERSION_HEADERS if r.headers.get(k)}
    common = [k for k in now if k in stored]
    return any(now[k] != stored[k] for k in common) if common else False


def _fetch(url: str, dest: Path, update: bool, label: str, size: str) -> None:
    import warnings

    if dest.exists() and not (update and _changed(url, dest)):
        return
    warnings.warn(
        f"Downloading {label} ({size}). It is deleted when Python closes, unless "
        "configure(cache=...) gives a folder to keep it.",
        stacklevel=4,
    )
    _download(url, dest)


def _retrieved(files: list[Path]) -> str:
    """When the files were downloaded (the oldest), for the provenance of every row."""
    for f in files:
        try:
            return str(json.loads(_meta_path(f).read_text(encoding="utf-8"))["downloaded"])
        except (OSError, ValueError, KeyError):
            continue
    stamp = min(f.stat().st_mtime for f in files)
    return datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# Raise when the way bulk files are read changes, so that cached tables are read again.
READER_REVISION = 2


def _table_cache(source: str, files: list[Path]) -> Path:
    key = json.dumps(
        [
            __version__,
            READER_REVISION,
            source,
            [(f.name, f.stat().st_size, f.stat().st_mtime_ns) for f in files],
        ]
    ).encode()
    return _cache_dir() / "tables" / f"{source}-{hashlib.sha1(key).hexdigest()[:16]}"


def _load_table(stem: Path) -> pd.DataFrame | None:
    for suffix in (".parquet", ".pkl"):
        f = stem.with_suffix(suffix)
        if f.exists():
            try:
                return conform(pd.read_parquet(f) if suffix == ".parquet" else pd.read_pickle(f))
            except Exception:  # a damaged or unreadable cache is rebuilt
                f.unlink(missing_ok=True)
    return None


def _save_table(table: pd.DataFrame, stem: Path) -> None:
    stem.parent.mkdir(parents=True, exist_ok=True)
    for old in stem.parent.glob(stem.name.split("-")[0] + "-*"):
        old.unlink(missing_ok=True)  # earlier versions of the same collection
    try:
        table.to_parquet(stem.with_suffix(".parquet"), index=False)
    except Exception:  # without a working pyarrow, pandas' own format
        stem.with_suffix(".parquet").unlink(missing_ok=True)
        table.to_pickle(stem.with_suffix(".pkl"))


def bulk(
    source: str,
    file: str | os.PathLike[str] | None = None,
    *,
    max_results: int | None = None,
    chunksize: int = 20_000,
    update: bool = False,
    cache: bool = True,
) -> pd.DataFrame:
    """Read the photographs of a collection file published in bulk.

    Parameters
    ----------
    source
        ``"met"``, ``"moma"``, ``"cma"`` or ``"nga"`` (National Gallery of
        Art, Washington).
    file
        A file already downloaded (for ``"nga"``, the folder with its four
        files). If ``None``, the files are downloaded to the folder given to
        ``configure(cache=...)`` and reused afterwards; without it, to a
        temporary folder that is deleted when Python closes.
    max_results
        Maximum number of photographs.
    chunksize
        Rows read at a time.
    update
        Ask the server whether the file has changed since it was downloaded
        (a single HEAD request) and download it again if so. Museums update
        these files weekly or monthly.
    cache
        Keep the table of photographs, once read, next to the file: reading
        the whole collection again takes seconds instead of minutes. The
        cache is rebuilt when the file or image-archive changes.

    Returns
    -------
    pandas.DataFrame
        An image table.

    Examples
    --------
    >>> import image_archive as ia
    >>> moma = ia.bulk("moma")  # doctest: +SKIP

    """
    if source == "nga":
        root = Path(file).expanduser() if file is not None else _cache_dir() / "nga"
        files = [root / f"{n}.csv" for n in NGA_FILES]
        if file is not None:
            missing = [f.name for f in files if not f.exists()]
            if missing:
                raise FileNotFoundError(f"{root} lacks {', '.join(missing)}")
        else:
            for f in files:
                _fetch(
                    _NGA.format(f.stem), f, update, "the National Gallery of Art's open data", "220 MB in all"
                )
    elif source in BULK_FILES:
        spec = BULK_FILES[source]
        path = Path(file).expanduser() if file is not None else _cache_dir() / spec["url"].rsplit("/", 1)[-1]
        if file is None:
            _fetch(spec["url"], path, update, f"the {source} collection file", spec["size"])
        files = [path]
    else:
        raise ValueError(f"source must be one of {', '.join([*BULK_FILES, 'nga'])}")
    stem = _table_cache(source, files) if cache else None
    if stem is not None:
        cached = _load_table(stem)
        if cached is not None:
            return cached.head(max_results).reset_index(drop=True) if max_results is not None else cached
    if source == "nga":
        table = _bulk_nga(files[0].parent, None if cache else max_results)
    else:
        table = _read_bulk(source, files[0], None if cache else max_results, chunksize)
    if stem is not None:
        _save_table(table, stem)
        if max_results is not None:
            table = table.head(max_results).reset_index(drop=True)
    return table


def _read_bulk(source: str, path: Path, max_results: int | None, chunksize: int) -> pd.DataFrame:
    spec = BULK_FILES[source]
    normalise: Callable[[Mapping[str, Any], Mapping[str, Any]], dict[str, Any]] = {
        "met": normalise_met_row,
        "moma": normalise_moma_row,
        "cma": normalise_cma_row,
    }[source]
    prov = {"access_mode": "bulk", "request_url": spec["url"], "retrieved_at": _retrieved([path])}
    rows: list[dict[str, Any]] = []
    with pd.read_csv(
        path,
        dtype=str,
        chunksize=chunksize,
        encoding="utf-8-sig",
        keep_default_na=False,
        na_values=[""],
        on_bad_lines="warn",
    ) as reader:
        for chunk in reader:
            keep = (
                chunk[chunk[spec["column"]] == spec["value"]] if spec["column"] in chunk else chunk.iloc[0:0]
            )
            rows.extend(normalise(r, prov) for r in keep.to_dict("records"))
            if max_results is not None and len(rows) >= max_results:
                break
    return new_table(rows[:max_results] if max_results is not None else rows)


def _c(d: Mapping[str, Any], name: str) -> str | None:
    return str1(d.get(name))


def _parts(x: str | None, sep: str = "|") -> list[str]:
    return [p.strip() for p in (x or "").split(sep) if p.strip()]


def _paren(x: str | None) -> str | None:
    return str1(re.sub(r"^\(|\)$", "", x)) if x else None


def normalise_met_row(d: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn a row of The Met's MetObjects.csv into a row of the schema."""
    open_ = (_c(d, "Is Public Domain") or "").lower() == "true"
    h, w = parse_cm(_c(d, "Dimensions"))
    # "A|B" lists the makers in order, with blanks: "|Female" says nothing about the first one.
    first = lambda col: str1((_c(d, col) or "").split("|", 1)[0].strip())  # noqa: E731
    death = num1(first("Artist End Date"))
    return {
        "source": "met",
        "source_id": _c(d, "Object ID"),
        "url": _c(d, "Link Resource"),
        "title": _c(d, "Title"),
        "photographer": first("Artist Display Name"),
        "photographer_wikidata": wikidata_id(first("Artist Wikidata URL")),
        "photographer_ulan": str1((first("Artist ULAN URL") or "").rsplit("/", 1)[-1]),
        "photographer_nationality": first("Artist Nationality"),
        "photographer_gender": str1((first("Artist Gender") or "").lower()),
        "photographer_birth": num1(first("Artist Begin Date")),
        "photographer_death": None if death is not None and death >= 9000 else death,
        "role": _c(d, "Artist Role"),
        "date_text": _c(d, "Object Date"),
        "date_start": num1(_c(d, "Object Begin Date")),
        "date_end": num1(_c(d, "Object End Date")),
        "medium": _c(d, "Medium"),
        "classification": _c(d, "Classification"),
        "format": _c(d, "Object Name"),
        "dimensions": _c(d, "Dimensions"),
        "height_cm": h,
        "width_cm": w,
        "place_text": strs([_c(d, "City"), _c(d, "State"), _c(d, "Country")]),
        "country": _c(d, "Country"),
        "subjects": strs(_parts(_c(d, "Tags"))),
        "tags_aat": strs([u.rsplit("/", 1)[-1] for u in _parts(_c(d, "Tags AAT URL"))]),
        "tags_wikidata": strs([wikidata_id(u) for u in _parts(_c(d, "Tags Wikidata URL"))]),
        "institution": "The Metropolitan Museum of Art",
        "collection": _c(d, "Repository"),
        "department": _c(d, "Department"),
        "credit_line": _c(d, "Credit Line"),
        "accession": _c(d, "Object Number"),
        "metadata_rights": "CC0",
        "rights_text": "Public domain (CC0)"
        if open_
        else (_c(d, "Rights and Reproduction") or "In copyright"),
        "rights_uri": _CC0 if open_ else None,
        "reuse": "open" if open_ else "restricted",
        "source_record": to_json(dict(d)),
        **(prov or {}),
    }


def normalise_moma_row(d: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn a row of MoMA's Artworks.csv into a row of the schema."""

    def first(col: str) -> str | None:
        return str1(re.split(r"\)\s*\(", _c(d, col) or ""))

    death = num1(_paren(first("EndDate")))
    return {
        "source": "moma",
        "source_id": _c(d, "ObjectID"),
        "url": _c(d, "URL"),
        "title": _c(d, "Title"),
        "photographer": str1(re.split(r",\s*", _c(d, "Artist") or "")),
        "photographer_nationality": _paren(first("Nationality")),
        "photographer_gender": str1((_paren(first("Gender")) or "").lower()),
        "photographer_birth": num1(_paren(first("BeginDate"))) or None,
        "photographer_death": death if death else None,
        "date_text": _c(d, "Date"),
        "medium": _c(d, "Medium"),
        "classification": _c(d, "Classification"),
        "dimensions": _c(d, "Dimensions"),
        "height_cm": num1(_c(d, "Height (cm)")),
        "width_cm": num1(_c(d, "Width (cm)")),
        "institution": "The Museum of Modern Art",
        "department": _c(d, "Department"),
        "credit_line": _c(d, "CreditLine"),
        "accession": _c(d, "AccessionNumber"),
        "image_url": _c(d, "ImageURL"),
        "image_thumbnail": _c(d, "ImageURL"),
        "metadata_rights": "CC0",
        "rights_text": "In copyright unless stated otherwise by MoMA",
        "reuse": "restricted",
        "source_record": to_json(dict(d)),
        **(prov or {}),
    }


def normalise_cma_row(d: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn a row of the Cleveland Museum of Art's data.csv into a row of the schema."""
    open_ = _c(d, "share_license_status") == "CC0"
    m = re.search(r"'description': '((?:[^'\\]|\\.)*)'", _c(d, "creators") or "")
    desc = str1(m.group(1)) if m else None
    nat = re.search(r"(?<=\()[^,)]+(?=,)", desc) if desc else None
    h, w = parse_cm(_c(d, "measurements"))
    return {
        "source": "cma",
        "source_id": _c(d, "id"),
        "url": _c(d, "url"),
        "title": _c(d, "title"),
        "photographer": str1(re.sub(r"\s*\(.*$", "", desc)) if desc else None,
        "photographer_nationality": str1(nat.group(0)) if nat else None,
        "date_text": _c(d, "creation_date"),
        "date_start": num1(_c(d, "creation_date_earliest")),
        "date_end": num1(_c(d, "creation_date_latest")),
        "medium": _c(d, "technique"),
        "classification": _c(d, "type"),
        "dimensions": _c(d, "measurements"),
        "height_cm": h,
        "width_cm": w,
        "place_text": str1(re.sub(r"^\[|\]$|'", "", _c(d, "culture") or "")),
        "description": plain_text(_c(d, "description")),
        "label_text": plain_text(_c(d, "tombstone")),
        "story": plain_text(_c(d, "artlens_description")),
        "notes": plain_text(strs([_c(d, "did_you_know"), _c(d, "early_education_description")], sep="\n\n")),
        "inscriptions": plain_text(_c(d, "inscriptions")),
        "provenance_text": plain_text(_c(d, "provenance")),
        "exhibitions": plain_text(_c(d, "exhibitions")),
        "bibliography": plain_text(_c(d, "citations")),
        "institution": "Cleveland Museum of Art",
        "collection": _c(d, "collection"),
        "department": _c(d, "department"),
        "credit_line": _c(d, "creditline"),
        "accession": _c(d, "accession_number"),
        "image_url": _c(d, "image_web") if open_ else None,
        "image_thumbnail": _c(d, "image_web") if open_ else None,
        "metadata_rights": "CC0",
        "rights_text": "CC0" if open_ else (_c(d, "copyright") or "Copyrighted"),
        "rights_uri": _CC0 if open_ else None,
        "reuse": "open" if open_ else "restricted",
        "source_record": to_json(dict(d)),
        **(prov or {}),
    }


def _nga_dates(o: dict[str, Any]) -> dict[str, Any]:
    d = parse_date(o.get("displaydate"))
    if d.start is not None:
        return {"date_start": d.start, "date_end": d.end}
    return {"date_start": num1(o.get("beginyear")), "date_end": num1(o.get("endyear"))}


def _bulk_nga(root: Path, max_results: int | None) -> pd.DataFrame:
    """Read the photographs of the National Gallery of Art, joining its four open data files."""

    def read(name: str, cols: list[str]) -> pd.DataFrame:
        return pd.read_csv(
            root / f"{name}.csv",
            dtype=str,
            usecols=lambda c: c in cols,
            keep_default_na=False,
            na_values=[""],
            encoding="utf-8-sig",
        )

    objects = read(
        "objects",
        [
            "objectid",
            "uuid",
            "accessionnum",
            "title",
            "displaydate",
            "beginyear",
            "endyear",
            "medium",
            "dimensions",
            "inscription",
            "markings",
            "attribution",
            "provenancetext",
            "creditline",
            "classification",
            "subclassification",
            "departmentabbr",
            "portfolio",
            "series",
            "wikidataid",
        ],
    )
    objects = objects[objects["classification"] == "Photograph"]
    if max_results is not None:
        objects = objects.head(max_results)
    images = read(
        "published_images",
        [
            "depictstmsobjectid",
            "iiifurl",
            "iiifthumburl",
            "viewtype",
            "openaccess",
            "assistivetext",
            "sequence",
        ],
    )
    images = images[images["depictstmsobjectid"].isin(objects["objectid"])]
    images = images.assign(_primary=images["viewtype"] != "primary").sort_values(["_primary", "sequence"])
    images = images.drop_duplicates("depictstmsobjectid").set_index("depictstmsobjectid")
    links = read("objects_constituents", ["objectid", "constituentid", "roletype", "role", "displayorder"])
    links = links[(links["roletype"] == "artist") & links["objectid"].isin(objects["objectid"])]
    links = links.assign(_order=pd.to_numeric(links["displayorder"], errors="coerce")).sort_values("_order")
    people = read(
        "constituents",
        [
            "constituentid",
            "forwarddisplayname",
            "ulanid",
            "wikidataid",
            "nationality",
            "beginyear",
            "endyear",
            "displaydate",
            "constituenttype",
        ],
    ).set_index("constituentid")
    makers = links.merge(people, left_on="constituentid", right_index=True, how="left")
    first = makers.drop_duplicates("objectid").set_index("objectid")
    prov = {
        "access_mode": "bulk",
        "request_url": _NGA.format("objects"),
        "retrieved_at": _retrieved([root / f"{n}.csv" for n in NGA_FILES]),
    }
    rows = []
    for o in objects.to_dict("records"):
        oid = o["objectid"]
        im = images.loc[oid].to_dict() if oid in images.index else {}
        mk = first.loc[oid].to_dict() if oid in first.index else {}
        open_ = str(im.get("openaccess")) == "1"
        service = str1(im.get("iiifurl"))
        h, w = parse_cm(o.get("dimensions"))
        rows.append(
            {
                "source": "nga",
                "source_id": oid,
                "url": f"https://www.nga.gov/collection/art-object-page.{oid}.html",
                "title": str1(o.get("title")),
                "photographer": str1(mk.get("forwarddisplayname")) or str1(o.get("attribution")),
                "photographer_bio": str1(mk.get("displaydate")),
                "photographer_nationality": None
                if str(mk.get("nationality")) in ("Unknown", "nan", "None")
                else str1(mk.get("nationality")),
                "photographer_birth": num1(mk.get("beginyear")),
                "photographer_death": num1(mk.get("endyear")),
                "photographer_ulan": str1(mk.get("ulanid")),
                "photographer_wikidata": wikidata_id(mk.get("wikidataid")),
                "role": str1(mk.get("role")),
                "date_text": str1(o.get("displaydate")),
                # The NGA's beginyear and endyear are often a wide bracket (1819-1869 for a print
                # dated 1855): the date it displays is parsed first, the bracket kept as a fallback.
                **_nga_dates(o),
                "medium": str1(o.get("medium")),
                "classification": str1(o.get("classification")),
                "format": str1(o.get("subclassification")),
                "dimensions": str1(o.get("dimensions")),
                "height_cm": h,
                "width_cm": w,
                "inscriptions": plain_text(strs([o.get("inscription"), o.get("markings")], sep="\n")),
                "provenance_text": plain_text(o.get("provenancetext")),
                "description": str1(im.get("assistivetext")),
                "collection": strs([o.get("portfolio"), o.get("series")]),
                "institution": "National Gallery of Art",
                "department": str1(o.get("departmentabbr")),
                "credit_line": str1(o.get("creditline")),
                "accession": str1(o.get("accessionnum")),
                "iiif_service": service,
                "image_url": f"{service}/full/!1600,1600/0/default.jpg" if service and open_ else None,
                "image_thumbnail": str1(im.get("iiifthumburl")) if open_ else None,
                "metadata_rights": "CC0",
                "rights_text": "CC0 (open access)" if open_ else "In copyright or restricted; see the NGA",
                "rights_uri": _CC0 if open_ else None,
                "reuse": "open" if open_ else "restricted",
                "source_record": to_json({**o, "image": im, "maker": mk}),
                **prov,
            }
        )
    return new_table(rows)
