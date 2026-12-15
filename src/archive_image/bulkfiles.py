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

import os
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from . import http
from ._util import num1, plain_text, str1, strs, to_json, utc_now, wikidata_id
from .normalise import parse_cm
from .table import new_table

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
    base = http._settings.cache or Path(os.environ.get("ARCHIVE_IMAGE_CACHE", "~/.cache/archive-image"))
    return Path(base).expanduser() / "bulk"


def _download(url: str, dest: Path) -> None:
    """Stream a large file to disk, identified as archive-image; the file appears only when complete."""
    import requests

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with requests.get(
        url, headers={"User-Agent": http.user_agent()}, stream=True, timeout=http._settings.timeout
    ) as r:
        if r.status_code != 200:
            raise http.ArchiveError(f"Could not download {url}: HTTP {r.status_code}")
        with part.open("wb") as fh:
            for chunk in r.iter_content(chunk_size=1 << 20):
                fh.write(chunk)
    part.replace(dest)


def bulk(
    source: str,
    file: str | os.PathLike[str] | None = None,
    *,
    max_results: int | None = None,
    chunksize: int = 20_000,
) -> pd.DataFrame:
    """Read the photographs of a collection file published in bulk.

    Parameters
    ----------
    source
        ``"met"``, ``"moma"``, ``"cma"`` or ``"nga"`` (National Gallery of
        Art, Washington).
    file
        A file already downloaded (for ``"nga"``, the folder with its four
        files). If ``None``, the files are downloaded once to the cache
        folder (``configure(cache=...)``, or ``~/.cache/archive-image``) and
        reused afterwards.
    max_results
        Maximum number of photographs.
    chunksize
        Rows read at a time.

    Returns
    -------
    pandas.DataFrame
        An image table.

    Examples
    --------
    >>> import archive_image as aimg
    >>> moma = aimg.bulk("moma")  # doctest: +SKIP

    """
    if source == "nga":
        return _bulk_nga(file, max_results)
    if source not in BULK_FILES:
        raise ValueError(f"source must be one of {', '.join([*BULK_FILES, 'nga'])}")
    spec = BULK_FILES[source]
    path = Path(file).expanduser() if file is not None else _cache_dir() / spec["url"].rsplit("/", 1)[-1]
    if file is None and not path.exists():
        import warnings

        warnings.warn(
            f"Downloading the {source} collection file ({spec['size']}) to {path.parent}; "
            "it is reused next time.",
            stacklevel=2,
        )
        _download(spec["url"], path)
    normalise: Callable[[Mapping[str, Any], Mapping[str, Any]], dict[str, Any]] = {
        "met": normalise_met_row,
        "moma": normalise_moma_row,
        "cma": normalise_cma_row,
    }[source]
    prov = {"access_mode": "bulk", "request_url": spec["url"], "retrieved_at": utc_now()}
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
    death = num1(_c(d, "Artist End Date"))
    first = lambda col: str1(_parts(_c(d, col)))  # noqa: E731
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


def _bulk_nga(folder: str | os.PathLike[str] | None, max_results: int | None) -> pd.DataFrame:
    """Read the photographs of the National Gallery of Art, joining its four open data files."""
    import warnings

    root = Path(folder).expanduser() if folder is not None else _cache_dir() / "nga"
    missing = [n for n in NGA_FILES if not (root / f"{n}.csv").exists()]
    if missing and folder is not None:
        raise FileNotFoundError(f"{root} lacks {', '.join(f'{m}.csv' for m in missing)}")
    if missing:
        warnings.warn(
            f"Downloading the National Gallery of Art's open data (about 220 MB) to {root}; "
            "it is reused next time.",
            stacklevel=3,
        )
        for n in missing:
            _download(_NGA.format(n), root / f"{n}.csv")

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
    prov = {"access_mode": "bulk", "request_url": _NGA.format("objects"), "retrieved_at": utc_now()}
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
                "date_start": num1(o.get("beginyear")),
                "date_end": num1(o.get("endyear")),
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
