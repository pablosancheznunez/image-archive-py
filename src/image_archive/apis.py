"""Search the public APIs of museums and aggregators.

| Source          | Collection                                              | Key |
|-----------------|---------------------------------------------------------|-----|
| ``met``         | The Metropolitan Museum of Art                          | No  |
| ``aic``         | Art Institute of Chicago                                | No  |
| ``cma``         | Cleveland Museum of Art                                 | No  |
| ``europeana``   | Europeana (thousands of European institutions)          | Free, ``EUROPEANA_API_KEY`` |
| ``smithsonian`` | Smithsonian Open Access                                 | Free, ``SMITHSONIAN_API_KEY`` |
| ``commons``     | Wikimedia Commons                                       | No  |
| ``getty``       | J. Paul Getty Museum (Linked Art and IIIF); titles, then makers | No |
| ``getty_images``| Getty Images editorial: metadata | Customer key, ``GETTY_IMAGES_API_KEY`` |
| ``rijksmuseum`` | Rijksmuseum, Amsterdam (Linked Art data services)        | No  |
| ``internet_archive`` | Internet Archive images                            | No  |
| ``dpla``        | Digital Public Library of America (includes NYPL)       | Free, ``DPLA_API_KEY`` |

``getty_images`` uses Getty Images' own API, under its terms; the site forbids
automated reading. It returns metadata and watermarked thumbnails only, marked
``restricted``: analysing the images needs a legal basis and, depending on your
agreement with Getty Images, its permission.

Some archives are left out on purpose. The Library of Congress and the
Biblioteca Nacional de España answer automated requests with a challenge or a
block page, and the API hosts of Trove and Flickr disallow automated agents in
their robots.txt; their data can reach you through Europeana or DPLA, or
through their own tools under their terms. Spanish collections aggregated by
Hispana are in ``europeana``; the BVPB has an OAI-PMH interface
(``harvest("bvpb")``), mostly of books and manuscripts.

The package never requests API keys on your behalf.
"""

from __future__ import annotations

import os
import re
import time
import warnings
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import quote, urlsplit

import pandas as pd

from . import http
from ._util import num1, plain_text, str1, strs, texts_of, to_json, utc_now, wikidata_id
from .normalise import classify_rights, parse_cm
from .table import new_table

__all__ = [
    "SOURCES",
    "normalise_aic",
    "normalise_cma",
    "normalise_commons",
    "normalise_dpla",
    "normalise_europeana",
    "normalise_getty",
    "normalise_getty_images",
    "normalise_internet_archive",
    "normalise_met",
    "normalise_rijksmuseum",
    "normalise_smithsonian",
    "search",
]

SOURCES = (
    "met",
    "aic",
    "cma",
    "europeana",
    "smithsonian",
    "commons",
    "getty",
    "getty_images",
    "rijksmuseum",
    "internet_archive",
    "dpla",
)
_CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
RETRY_SECONDS = 5.0
"""Seconds to wait before asking a busy MediaWiki server again (doubled on the second try)."""


def _enc(x: Any) -> str:
    return quote(str(x), safe="")


def _prov(mode: str, url: str) -> dict[str, Any]:
    return {"access_mode": mode, "request_url": http._redact(url), "retrieved_at": utc_now()}


def search(
    source: str,
    query: str | None = None,
    *,
    max_results: int = 100,
    object_type: str | None = "photograph",
    open_only: bool = False,
    date_from: int | None = None,
    date_to: int | None = None,
    key: str | None = None,
    delay: float = 0.5,
) -> pd.DataFrame:
    """Search images through an archive's public API.

    Results are returned in the common schema; every record keeps the full
    original response in ``source_record``.

    Parameters
    ----------
    source
        One of :data:`SOURCES`, or a connector added with
        :func:`~image_archive.plugins.register_source` or by an installed
        package (see :func:`~image_archive.plugins.connectors`).
    query
        Search terms.
    max_results
        Maximum number of records.
    object_type
        ``"photograph"`` (the default) restricts the search to photographs
        where the API allows it; ``None`` searches every type of object with
        images (paintings, prints, drawings, maps, ...).
    open_only
        Keep only images that can be reused freely.
    date_from, date_to
        Years to restrict the search to.
    key
        API key for sources that need one; otherwise the environment variable
        ``<SOURCE>_API_KEY`` is used.
    delay
        Seconds between requests to the same host.

    Examples
    --------
    >>> import image_archive as ia
    >>> streets = ia.search("aic", "street", max_results=20)  # doctest: +SKIP

    """
    if source not in SOURCES:
        from .plugins import connectors, get_connector

        plugin = get_connector(source)
        if plugin is None:
            known = ", ".join([*SOURCES, *connectors()])
            raise ValueError(f"Unknown source {source!r}; choose one of {known}.")
        env = plugin.key_variable or f"{source.upper()}_API_KEY"
        rows = plugin.run(
            query,
            max_results=max_results,
            object_type=object_type,
            open_only=open_only,
            date_from=date_from,
            date_to=date_to,
            key=key if key is not None else os.environ.get(env, ""),
            delay=delay,
        )
        return _filter(new_table(rows.head(max_results).to_dict("records")), open_only, date_from, date_to)
    key = key if key is not None else os.environ.get(f"{source.upper()}_API_KEY", "")
    photo = object_type is not None and object_type.lower().startswith("photo")
    fns: dict[str, Callable[[], list[dict[str, Any]]]] = {
        "met": lambda: _search_met(query, max_results, photo, date_from, date_to, delay),
        "aic": lambda: _search_aic(query, max_results, object_type, delay),
        "cma": lambda: _search_cma(query, max_results, object_type, open_only, date_from, date_to, delay),
        "europeana": lambda: _search_europeana(query, max_results, photo, open_only, key, delay),
        "smithsonian": lambda: _search_smithsonian(query, max_results, photo, key, delay),
        "commons": lambda: _search_commons(query, max_results, photo, delay),
        "getty": lambda: _search_getty(query, max_results, photo, delay),
        "getty_images": lambda: _search_getty_images(query, max_results, key, date_from, date_to, delay),
        "rijksmuseum": lambda: _search_rijksmuseum(query, max_results, photo, delay),
        "internet_archive": lambda: _search_internet_archive(
            query, max_results, photo, date_from, date_to, delay
        ),
        "dpla": lambda: _search_dpla(query, max_results, photo, key, date_from, date_to, delay),
    }
    return _filter(new_table(fns[source]()[:max_results]), open_only, date_from, date_to)


def _filter(out: pd.DataFrame, open_only: bool, date_from: int | None, date_to: int | None) -> pd.DataFrame:
    if open_only:
        out = out[out["reuse"] == "open"]
    if date_from is not None:
        out = out[out["date_end"].isna() | (out["date_end"] >= date_from)]
    if date_to is not None:
        out = out[out["date_start"].isna() | (out["date_start"] <= date_to)]
    return out.reset_index(drop=True)


# The Met ---------------------------------------------------------------------

_MET = "https://collectionapi.metmuseum.org/public/collection"


def _search_met(
    query: str | None, n: int, photo: bool, date_from: int | None, date_to: int | None, delay: float
) -> list[dict[str, Any]]:
    ids: list[int] = []
    offset = 0
    while True:
        url = f"{_MET}/v1.1/search?hasImages=true&q={_enc(query or '*')}"
        if photo:
            url += "&departmentId=19"
        if date_from is not None:
            url += f"&dateBegin={date_from}"
        if date_to is not None:
            url += f"&dateEnd={date_to}"
        url += f"&limit=100&offset={offset}"
        res = http.get_object(url, delay=delay)
        got = res.get("objectIDs") or []
        ids.extend(got)
        offset += 100
        if not got or len(ids) >= n or offset >= (res.get("total") or 0):
            break
    rows = []
    for oid in ids[:n]:
        url = f"{_MET}/v1/objects/{oid}"
        try:
            obj = http.get_object(url, delay=max(delay, 0.1))
        except http.ArchiveError:
            continue
        rows.append(normalise_met(obj, _prov("api", url)))
    return rows


def normalise_met(obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn a record of The Met's API into a row of the schema."""
    pd_ = bool(obj.get("isPublicDomain"))
    tags = obj.get("tags") or []
    h, w = parse_cm(obj.get("dimensions"))
    death = num1(obj.get("artistEndDate"))
    return {
        "source": "met",
        "source_id": str1(obj.get("objectID")),
        "url": str1(obj.get("objectURL")),
        "title": str1(obj.get("title")),
        "photographer": str1(obj.get("artistDisplayName")),
        "photographer_wikidata": wikidata_id(obj.get("artistWikidata_URL")),
        "photographer_ulan": str1(re.sub(r"^.*/", "", str1(obj.get("artistULAN_URL")) or "")),
        "photographer_nationality": str1(obj.get("artistNationality")),
        "photographer_gender": str1((obj.get("artistGender") or "").lower()),
        "photographer_birth": num1(obj.get("artistBeginDate")),
        "photographer_death": None if death is not None and death >= 9000 else death,
        "role": str1(obj.get("artistRole")),
        "date_text": str1(obj.get("objectDate")),
        "date_start": num1(obj.get("objectBeginDate")),
        "date_end": num1(obj.get("objectEndDate")),
        "medium": str1(obj.get("medium")),
        "classification": str1(obj.get("classification")),
        "format": str1(obj.get("objectName")),
        "dimensions": str1(obj.get("dimensions")),
        "height_cm": h,
        "width_cm": w,
        "place_text": strs([obj.get("city"), obj.get("state"), obj.get("country")]),
        "country": str1(obj.get("country")),
        "subjects": strs([t.get("term") for t in tags]),
        "tags_aat": strs([re.sub(r"^.*/", "", t.get("AAT_URL") or "") for t in tags]),
        "tags_wikidata": strs([wikidata_id(t.get("Wikidata_URL")) for t in tags]),
        "institution": "The Metropolitan Museum of Art",
        "collection": str1(obj.get("repository")),
        "department": str1(obj.get("department")),
        "credit_line": str1(obj.get("creditLine")),
        "accession": str1(obj.get("accessionNumber")),
        "image_url": str1(obj.get("primaryImage")) if pd_ else None,
        "image_thumbnail": str1(obj.get("primaryImageSmall")) if pd_ else None,
        "metadata_rights": "CC0",
        "rights_text": "Public domain (CC0)"
        if pd_
        else (str1(obj.get("rightsAndReproduction")) or "In copyright"),
        "rights_uri": _CC0 if pd_ else None,
        "reuse": "open" if pd_ else "restricted",
        "source_record": to_json(obj),
        **(prov or {}),
    }


# Art Institute of Chicago -------------------------------------------------------

_AIC_FIELDS = (
    "id,title,artist_title,artist_display,artist_id,date_display,date_start,date_end,medium_display,"
    "dimensions,place_of_origin,department_title,credit_line,is_public_domain,image_id,subject_titles,"
    "term_titles,classification_titles,style_titles,theme_titles,copyright_notice,main_reference_number,"
    "description,short_description,inscriptions,provenance_text,exhibition_history,publication_history,"
    "latitude,longitude,artwork_type_title,api_link"
)


def _search_aic(query: str | None, n: int, object_type: str | None, delay: float) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    page = 1
    while True:
        url = f"https://api.artic.edu/api/v1/artworks/search?q={_enc(query or '')}"
        if object_type:
            url += f"&query[term][artwork_type_title.keyword]={_enc(object_type.capitalize())}"
        url += f"&limit=100&page={page}&fields={_AIC_FIELDS}"
        res = http.get_object(url, delay=delay)
        iiif = (res.get("config") or {}).get("iiif_url") or "https://www.artic.edu/iiif/2"
        data = res.get("data") or []
        rows.extend(normalise_aic(o, _prov("api", url), iiif=iiif) for o in data)
        page += 1
        total = (res.get("pagination") or {}).get("total_pages") or 0
        if not data or len(rows) >= n or page > total:
            break
        if page > 10:
            warnings.warn(
                "The Art Institute of Chicago gives at most 1,000 results per search; narrow the query.",
                stacklevel=4,
            )
            break
    return rows


def normalise_aic(
    obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None, iiif: str = "https://www.artic.edu/iiif/2"
) -> dict[str, Any]:
    """Turn a record of the Art Institute of Chicago's API into a row of the schema."""
    pd_ = bool(obj.get("is_public_domain"))
    img = str1(obj.get("image_id"))
    h, w = parse_cm(obj.get("dimensions"))
    bio = str1(obj.get("artist_display"))
    nat = None
    if bio and "\n" in bio:
        m = re.match(r"^([^,\n(]+)(?=,)", bio.split("\n", 1)[1])
        nat = str1(m.group(1)) if m else None
    # The Art Institute serves IIIF images at its recommended width of 843 pixels.
    small = f"{iiif}/{img}/full/843,/0/default.jpg" if img and pd_ else None
    return {
        "source": "aic",
        "source_id": str1(obj.get("id")),
        "url": f"https://www.artic.edu/artworks/{obj.get('id')}",
        "title": str1(obj.get("title")),
        "photographer": str1(obj.get("artist_title")),
        "photographer_nationality": nat,
        "date_text": str1(obj.get("date_display")),
        "date_start": num1(obj.get("date_start")),
        "date_end": num1(obj.get("date_end")),
        "medium": str1(obj.get("medium_display")),
        "classification": strs(obj.get("classification_titles")),
        "format": str1(obj.get("artwork_type_title")),
        "dimensions": str1(obj.get("dimensions")),
        "height_cm": h,
        "width_cm": w,
        "place_text": str1(obj.get("place_of_origin")),
        "country": str1(obj.get("place_of_origin")),
        "lat": num1(obj.get("latitude")),
        "lon": num1(obj.get("longitude")),
        "description": plain_text(obj.get("description")),
        "label_text": plain_text(obj.get("short_description")),
        "inscriptions": plain_text(obj.get("inscriptions")),
        "provenance_text": plain_text(obj.get("provenance_text")),
        "exhibitions": plain_text(obj.get("exhibition_history")),
        "bibliography": plain_text(obj.get("publication_history")),
        "photographer_bio": bio,
        "subjects": strs(obj.get("subject_titles")),
        "keywords": strs([obj.get("theme_titles"), obj.get("style_titles")]),
        "institution": "Art Institute of Chicago",
        "department": str1(obj.get("department_title")),
        "credit_line": str1(obj.get("credit_line")),
        "accession": str1(obj.get("main_reference_number")),
        "image_url": small,
        "image_thumbnail": small,
        "iiif_service": f"{iiif}/{img}" if img else None,
        "metadata_rights": "CC0; descriptions CC BY 4.0",
        "rights_text": "Public domain (CC0)"
        if pd_
        else (str1(obj.get("copyright_notice")) or "In copyright"),
        "rights_uri": _CC0 if pd_ else None,
        "reuse": "open" if pd_ else "restricted",
        "source_record": to_json(obj),
        **(prov or {}),
    }


# Cleveland Museum of Art -----------------------------------------------------------


def _search_cma(
    query: str | None,
    n: int,
    object_type: str | None,
    open_only: bool,
    date_from: int | None,
    date_to: int | None,
    delay: float,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    skip = 0
    while True:
        url = "https://openaccess-api.clevelandart.org/api/artworks/?has_image=1"
        if object_type:
            url += f"&type={_enc(object_type.capitalize())}"
        url += f"&limit=100&skip={skip}"
        if query:
            url += f"&q={_enc(query)}"
        if open_only:
            url += "&cc0=1"
        if date_from is not None:
            url += f"&created_after={date_from}"
        if date_to is not None:
            url += f"&created_before={date_to}"
        res = http.get_object(url, delay=delay)
        data = res.get("data") or []
        rows.extend(normalise_cma(o, _prov("api", url)) for o in data)
        skip += 100
        if not data or len(rows) >= n or skip >= ((res.get("info") or {}).get("total") or 0):
            break
    return rows


def normalise_cma(obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn a record of the Cleveland Museum of Art's API into a row of the schema."""
    open_ = str1(obj.get("share_license_status")) == "CC0"
    creators = obj.get("creators") or []
    first = creators[0] if creators else {}
    desc = str1(first.get("description"))
    nat = None
    if desc:
        m = re.search(r"(?<=\()[^,)]+(?=,)", desc)
        nat = str1(m.group(0)) if m else None
    meas = obj.get("measurements")
    meas = str1(meas) if isinstance(meas, (list, dict)) else meas
    h, w = parse_cm(meas)
    images = obj.get("images") or {}
    web = images.get("web") if isinstance(images, Mapping) else None
    web_url = web.get("url") if isinstance(web, Mapping) else web
    return {
        "source": "cma",
        "source_id": str1(obj.get("id")),
        "url": str1(obj.get("url")),
        "title": str1(obj.get("title")),
        "photographer": str1(re.sub(r"\s*\(.*$", "", desc)) if desc else None,
        "photographer_nationality": nat,
        "photographer_birth": num1(first.get("birth_year")),
        "photographer_death": num1(first.get("death_year")),
        "role": str1(first.get("role")),
        "date_text": str1(obj.get("creation_date")),
        "date_start": num1(obj.get("creation_date_earliest")),
        "date_end": num1(obj.get("creation_date_latest")),
        "medium": str1(obj.get("technique")),
        "classification": str1(obj.get("type")),
        "dimensions": str1(meas),
        "height_cm": h,
        "width_cm": w,
        "place_text": strs(obj.get("culture")),
        "description": plain_text(obj.get("description")),
        "label_text": plain_text(obj.get("tombstone")),
        "keywords": strs(obj.get("artists_tags")),
        "story": plain_text(strs([obj.get("artlens_description"), obj.get("wall_description")], sep="\n\n")),
        "notes": plain_text(
            strs([obj.get("did_you_know"), obj.get("early_education_description")], sep="\n\n")
        ),
        "photographer_bio": plain_text(first.get("biography")),
        "inscriptions": texts_of(
            obj.get("inscriptions"), ("inscription", "inscription_translation", "inscription_remark")
        ),
        "provenance_text": texts_of(obj.get("provenance")),
        "exhibitions": texts_of(obj.get("exhibitions")),
        "bibliography": texts_of(obj.get("citations")),
        "conservation": texts_of(obj.get("conservation_statement")),
        "institution": "Cleveland Museum of Art",
        "collection": str1(obj.get("collection")),
        "department": str1(obj.get("department")),
        "credit_line": str1(obj.get("creditline")),
        "accession": str1(obj.get("accession_number")),
        "image_url": str1(web_url) if open_ else None,
        "image_thumbnail": str1(web_url) if open_ else None,
        "metadata_rights": "CC0",
        "rights_text": "CC0" if open_ else (str1(obj.get("copyright")) or "Copyrighted"),
        "rights_uri": _CC0 if open_ else None,
        "reuse": "open" if open_ else "restricted",
        "source_record": to_json(obj),
        **(prov or {}),
    }


# Europeana --------------------------------------------------------------------------


def _search_europeana(
    query: str | None, n: int, photo: bool, open_only: bool, key: str, delay: float
) -> list[dict[str, Any]]:
    if not key:
        raise ValueError(
            "Europeana needs a free API key: request one from Europeana and set the "
            "environment variable EUROPEANA_API_KEY (or pass key=...)."
        )
    rows: list[dict[str, Any]] = []
    start = 1
    while True:
        url = (
            f"https://api.europeana.eu/record/v2/search.json?wskey={_enc(key)}&query={_enc(query or '*')}"
            "&qf=TYPE:IMAGE"
        )
        if photo:
            url += f"&qf={_enc('what:photograph')}"
        if open_only:
            url += "&reusability=open"
        url += f"&profile=rich&rows=100&start={start}"
        res = http.get_object(url, delay=delay)
        items = res.get("items") or []
        rows.extend(normalise_europeana(o, _prov("api", url)) for o in items)
        start += 100
        if not items or len(rows) >= n or start > (res.get("totalResults") or 0) or start > 1000:
            break
    return rows


def normalise_europeana(obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn a record of Europeana's Search API into a row of the schema."""
    rights = str1(obj.get("rights"))

    def lang_aware(x: Any) -> str | None:
        if isinstance(x, Mapping):
            return str1(x.get("en") or x.get("def") or next(iter(x.values()), None))
        return str1(x)

    concepts = obj.get("edmConceptPrefLabelLangAware") or {}
    return {
        "source": "europeana",
        "source_id": str1(obj.get("id")),
        "url": str1(re.sub(r"\?.*$", "", str1(obj.get("guid")) or "")),
        "title": str1(obj.get("title")),
        "photographer": str1(obj.get("dcCreator")),
        "date_text": str1(obj.get("year") or obj.get("edmTimespanLabel")),
        "description": plain_text(strs(obj.get("dcDescription"), sep="\n\n")),
        "notes": plain_text(strs((obj.get("dcDescriptionLangAware") or {}).get("en"), sep="\n\n")),
        "place_text": lang_aware(obj.get("edmPlaceLabelLangAware")),
        "country": str1(obj.get("country")),
        "lat": num1(obj.get("edmPlaceLatitude")),
        "lon": num1(obj.get("edmPlaceLongitude")),
        "subjects": strs(
            concepts.get("en")
            if isinstance(concepts, Mapping) and concepts.get("en")
            else obj.get("edmConceptLabel")
        ),
        "language": str1(obj.get("language")),
        "institution": str1(obj.get("dataProvider")),
        "collection": str1(obj.get("provider")),
        "image_url": str1(obj.get("edmIsShownBy")),
        "image_thumbnail": str1(obj.get("edmPreview")),
        "metadata_rights": "CC0",
        "rights_text": rights,
        "rights_uri": rights,
        "source_record": to_json(obj),
        **(prov or {}),
    }


# Smithsonian ------------------------------------------------------------------------


def _search_smithsonian(
    query: str | None, n: int, photo: bool, key: str, delay: float
) -> list[dict[str, Any]]:
    if not key:
        import warnings

        warnings.warn(
            "No SMITHSONIAN_API_KEY found; using api.data.gov's DEMO_KEY, which has a low hourly "
            "limit. Get a free key at api.data.gov.",
            stacklevel=3,
        )
        key = "DEMO_KEY"
    # Photographs with images are catalogued in the art and design category (SAAM, NPG, Freer|Sackler,
    # Hirshhorn...); the general search returns mostly records of objects without images.
    endpoint = "category/art_design/search" if photo else "search"
    rows: list[dict[str, Any]] = []
    start = 0
    for _ in range(_SMITHSONIAN_MAX_PAGES):
        q = f"{query or ('photograph' if photo else '*')} AND online_media_type:Images"
        url = (
            f"https://api.si.edu/openaccess/api/v1.0/{endpoint}?api_key={_enc(key)}&q={_enc(q)}"
            f"&rows=100&start={start}"
        )
        res = http.get_object(url, delay=max(delay, 1.0))
        if isinstance(res, Mapping) and res.get("error"):
            err = res["error"]
            raise http.ArchiveError(f"Smithsonian answered {err.get('code', '')}: {err.get('message', '')}")
        got = (res.get("response") or {}).get("rows") or []
        rows.extend(normalise_smithsonian(o, _prov("api", url)) for o in got if _smithsonian_has_image(o))
        start += 100
        if not got or len(rows) >= n or start >= ((res.get("response") or {}).get("rowCount") or 0):
            break
    return rows


_SMITHSONIAN_MAX_PAGES = 10


def _smithsonian_has_image(obj: Mapping[str, Any]) -> bool:
    dn = (obj.get("content") or {}).get("descriptiveNonRepeating") or {}
    media = (dn.get("online_media") or {}).get("media") or []
    return any(m.get("type") == "Images" for m in media)


def normalise_smithsonian(obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn a record of Smithsonian Open Access into a row of the schema."""
    content = obj.get("content") or {}
    ft = content.get("freetext") or {}
    dn = content.get("descriptiveNonRepeating") or {}
    ix = content.get("indexedStructured") or {}

    def lab(fld: str, pattern: str = ".") -> str | None:
        rx = re.compile(pattern, re.IGNORECASE)
        vals = [v.get("content") or "" for v in ft.get(fld) or [] if rx.search(v.get("label") or "")]
        return plain_text("\n".join(vals)) if vals else None

    media = (dn.get("online_media") or {}).get("media") or []
    imgs = [m for m in media if m.get("type") == "Images"]
    img = imgs[0] if imgs else {}
    # The rights of the image, not of its record: the metadata are CC0 even when the image is not.
    open_ = str1((img.get("usage") or {}).get("access")) == "CC0"
    return {
        "source": "smithsonian",
        "source_id": str1(obj.get("id")),
        "url": str1(dn.get("record_link")) or str1(dn.get("guid")),
        "title": str1(obj.get("title")),
        "photographer": lab("name", "artist|photographer|maker|creator|author"),
        "date_text": lab("date"),
        "medium": lab("physicalDescription", "medium|physical"),
        "dimensions": lab("physicalDescription", "dimension|measurement"),
        "description": lab("notes", "description|summary|label"),
        "notes": lab("notes", "^(?!.*(description|summary|location)).*$"),
        "subjects": strs([ix.get("topic"), ix.get("object_type")]),
        "place_text": strs(ix.get("place")),
        "institution": str1(dn.get("data_source")),
        "collection": lab("setName"),
        "credit_line": lab("creditLine"),
        "accession": lab("identifier"),
        "format": lab("objectType"),
        "image_url": f"{img['content']}&max=1600" if open_ and img.get("content") else None,
        "image_thumbnail": str1(img.get("thumbnail")) if open_ else None,
        "metadata_rights": "CC0",
        "rights_text": lab("objectRights") or ("CC0" if open_ else "See the record"),
        "rights_uri": _CC0 if open_ else None,
        "reuse": "open" if open_ else "unknown",
        "source_record": to_json(obj),
        **(prov or {}),
    }


# Getty Images (official API) ---------------------------------------------------------------

GETTY_IMAGES_API = "https://api.gettyimages.com/v3/search/images/editorial"
_GETTY_FIELDS = (
    "id,title,caption,artist,collection_name,collection_code,date_created,editorial_segments,"
    "keywords,display_sizes,referral_destinations,max_dimensions,credit_line,event_ids"
)


def _search_getty_images(
    query: str | None, n: int, key: str, date_from: int | None, date_to: int | None, delay: float
) -> list[dict[str, Any]]:
    if not key:
        raise http.ArchiveError(
            "getty_images needs a Getty Images API key (GETTY_IMAGES_API_KEY or key=), which Getty Images "
            "gives to its customers and partners. The site itself may not be read automatically."
        )
    rows: list[dict[str, Any]] = []
    page = 1
    while len(rows) < n:
        url = (
            f"{GETTY_IMAGES_API}?phrase={_enc(query or '')}&page_size=100&page={page}"
            f"&fields={_GETTY_FIELDS}&sort_order=best_match"
        )
        if date_from:
            url += f"&date_from={int(date_from)}-01-01"
        if date_to:
            url += f"&date_to={int(date_to)}-12-31"
        res = http.get_object(
            url, delay=max(delay, 1.0), headers={"Api-Key": key, "Accept": "application/json"}
        )
        got = res.get("images") or []
        rows.extend(normalise_getty_images(o, _prov("api", url)) for o in got)
        if not got or page * 100 >= int(res.get("result_count") or 0):
            break
        page += 1
    return rows


def normalise_getty_images(obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn an image of the Getty Images API into a row of the schema."""
    sizes = {str(d.get("name")): str1(d.get("uri")) for d in obj.get("display_sizes") or []}
    dims = obj.get("max_dimensions") or {}
    page = next(
        (
            str1(r.get("uri"))
            for r in obj.get("referral_destinations") or []
            if "gettyimages" in str(r.get("uri"))
        ),
        None,
    )
    keywords = [str1(k.get("text")) for k in obj.get("keywords") or [] if isinstance(k, Mapping)]
    return {
        "source": "getty_images",
        "source_id": str1(obj.get("id")),
        "url": page or f"https://www.gettyimages.com/detail/{obj.get('id')}",
        "title": str1(obj.get("title")),
        "photographer": str1(obj.get("artist")),
        "agency": "Getty Images",
        "date_text": str1(obj.get("date_created")),
        "caption": str1(obj.get("caption")),
        "description": str1(obj.get("caption")),
        "keywords": strs(keywords),
        "collection": str1(obj.get("collection_name")),
        "department": strs(obj.get("editorial_segments")),
        "institution": "Getty Images",
        "credit_line": str1(obj.get("credit_line")),
        "image_thumbnail": sizes.get("thumb") or sizes.get("comp"),
        "notes": f"Largest size {dims.get('width')} x {dims.get('height')} px" if dims else None,
        "metadata_rights": "Getty Images API terms",
        "rights_text": "© Getty Images; licensed use only",
        "reuse": "restricted",
        "source_record": to_json(obj),
        **(prov or {}),
    }


# Wikimedia Commons --------------------------------------------------------------------


_MEDIAWIKI_BUSY = ("maxlag", "cirrussearch-too-busy-error", "ratelimited", "readonly")


def _mediawiki_json(url: str, delay: float, attempts: int = 4) -> Any:
    """Read the MediaWiki API, which reports errors with HTTP 200 in the JSON body."""
    for attempt in range(attempts):
        res = http.get_object(url, delay=delay)
        err = res.get("error") if isinstance(res, Mapping) else None
        if not err:
            return res
        code = str(err.get("code", "error"))
        if code in _MEDIAWIKI_BUSY and attempt < attempts - 1:
            time.sleep(RETRY_SECONDS * (attempt + 1))
            continue
        site = urlsplit(url).netloc or "Wikimedia"
        raise http.ArchiveError(f"{site} answered {code}: {err.get('info', '')}".strip())
    raise AssertionError("unreachable")  # pragma: no cover


def _search_commons(query: str | None, n: int, photo: bool, delay: float) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 0
    terms = f"filetype:bitmap {query or ('photograph' if photo else '')}".strip()
    while True:
        url = (
            "https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search"
            f"&gsrnamespace=6&gsrlimit=50&gsroffset={offset}&gsrsearch={_enc(terms)}"
            "&prop=imageinfo&iiprop=url|extmetadata|size|mime&iiurlwidth=1024&maxlag=5"
        )
        res = _mediawiki_json(url, delay)
        pages = (res.get("query") or {}).get("pages") or {}
        items = (
            sorted(pages.values(), key=lambda p: p.get("index", 0)) if isinstance(pages, Mapping) else pages
        )
        rows.extend(normalise_commons(p, _prov("api", url)) for p in items)
        cont = (res.get("continue") or {}).get("gsroffset")
        if cont is None or len(rows) >= n:
            break
        offset = int(cont)
    return rows


def normalise_commons(obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn a page of the Wikimedia Commons API into a row of the schema."""
    ii = (obj.get("imageinfo") or [{}])[0]
    em = ii.get("extmetadata") or {}

    def meta(k: str) -> str | None:
        return plain_text((em.get(k) or {}).get("value"))

    lic_url = str1((em.get("LicenseUrl") or {}).get("value"))
    lic = meta("LicenseShortName")
    rights_src = lic_url or lic
    title = re.sub(r"\.[A-Za-z0-9]+$", "", re.sub(r"^File:", "", str1(obj.get("title")) or ""))
    cats = str1((em.get("Categories") or {}).get("value")) or ""
    return {
        "source": "commons",
        "source_id": str1(obj.get("pageid")),
        "url": str1(ii.get("descriptionurl")),
        "title": meta("ObjectName") or title or None,
        "photographer": meta("Artist"),
        "date_text": meta("DateTimeOriginal") or meta("DateTime"),
        "description": meta("ImageDescription"),
        "subjects": strs(cats.split("|")),
        "credit_line": meta("Credit"),
        "lat": num1((em.get("GPSLatitude") or {}).get("value")),
        "lon": num1((em.get("GPSLongitude") or {}).get("value")),
        "institution": "Wikimedia Commons",
        "image_url": str1(ii.get("thumburl")) or str1(ii.get("url")),
        "image_thumbnail": str1(ii.get("thumburl")),
        "metadata_rights": "CC0 (structured data); descriptions as the file",
        "rights_text": strs([lic, meta("UsageTerms")]),
        "rights_uri": rights_src,
        "reuse": classify_rights([rights_src])["reuse"].iloc[0],
        "source_record": to_json(obj),
        **(prov or {}),
    }


# J. Paul Getty Museum ----------------------------------------------------------

_GETTY_PHOTOGRAPHS = "http://vocab.getty.edu/aat/300046300"


def _search_getty(query: str | None, n: int, photo: bool, delay: float) -> list[dict[str, Any]]:
    from .linked import GETTY_MUSEUM, sparql, sparql_literal

    terms = [t for t in re.split(r"\s+", (query or "").lower()) if t]
    filters = " ".join(f"FILTER(CONTAINS(LCASE(?name), {sparql_literal(t)}))" for t in terms)
    kind = f"?o crm:P2_has_type <{_GETTY_PHOTOGRAPHS}> ." if photo else "?o a crm:E22_Human-Made_Object ."
    q = (
        "PREFIX crm: <http://www.cidoc-crm.org/cidoc-crm/> "
        f"SELECT DISTINCT ?o WHERE {{ {kind} ?o crm:P138i_has_representation ?r ; "
        f"crm:P1_is_identified_by ?n . ?n crm:P190_has_symbolic_content ?name . {filters} }} LIMIT {int(n)}"
    )
    found = sparql(q, GETTY_MUSEUM, delay=delay)
    uris = found.get("o", pd.Series(dtype=object)).dropna().tolist()
    phrase = " ".join(terms)
    if len(uris) < n and len(phrase) >= 3:
        # Then works by a maker whose name contains the query, such as "carleton watkins".
        by_maker = (
            "PREFIX crm: <http://www.cidoc-crm.org/cidoc-crm/> "
            "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> "
            f"SELECT DISTINCT ?o WHERE {{ {kind} ?o crm:P138i_has_representation ?r ; "
            "crm:P108i_was_produced_by/crm:P14_carried_out_by ?p . ?p rdfs:label ?l . "
            f"FILTER(CONTAINS(LCASE(STR(?l)), {sparql_literal(phrase)})) }} LIMIT {int(n)}"
        )
        try:
            more = sparql(by_maker, GETTY_MUSEUM, delay=delay)
            uris += [u for u in more.get("o", pd.Series(dtype=object)).dropna().tolist() if u not in uris]
        except http.ArchiveError:
            pass  # the title search alone still answers
    rows = []
    for uri in uris[: int(n)]:
        obj = http.get_object(uri, delay=delay, cache=True, headers={"Accept": "application/ld+json"})
        rows.append(normalise_getty(obj, _prov("api", uri)))
    return rows


def _labelled(items: Any, label: str) -> list[str]:
    """Contents of Linked Art statements whose label contains ``label``."""
    out = []
    for x in items or []:
        if isinstance(x, Mapping) and label.lower() in str(x.get("_label", "")).lower() and x.get("content"):
            out.append(str(x["content"]))
    return out


def normalise_getty(obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn a Linked Art record of the J. Paul Getty Museum into a row of the schema."""
    names = obj.get("identified_by") or []
    title = next(
        (
            str(x["content"])
            for x in names
            if x.get("type") == "Name"
            and any("primary" in str(c.get("_label", "")).lower() for c in x.get("classified_as") or [])
        ),
        next((str(x["content"]) for x in names if x.get("type") == "Name" and x.get("content")), None),
    )
    accession = next((str(x["content"]) for x in names if x.get("_label") == "Accession Number"), None)
    production = obj.get("produced_by") or {}
    statements = production.get("referred_to_by") or []
    makers = [str(p.get("_label")) for p in production.get("carried_out_by") or [] if p.get("_label")]
    span = production.get("timespan") or {}
    shown = next((str(x["content"]) for x in span.get("identified_by") or [] if x.get("content")), None)
    refs = obj.get("referred_to_by") or []
    licence = next((x for x in refs if "license" in str(x.get("_label", "")).lower()), None)
    rights_uri = str1(licence.get("id")) if licence else None
    rights = strs([str1(licence.get("content")) if licence else None, rights_uri])
    pages = obj.get("subject_of") or []
    home = next((str(x["id"]) for x in pages if "homepage" in str(x.get("_label", "")).lower()), None)
    manifests = [str(x["id"]) for x in pages if "iiif manifest" in str(x.get("_label", "")).lower()]
    manifest = next((m for m in manifests if "/manifest/3/" in m), manifests[0] if manifests else None)
    image = next((str(r["id"]) for r in obj.get("representation") or [] if r.get("id")), None)
    service = re.sub(r"/full/[^/]+/0/default\.jpg$", "", image) if image else None
    h, w = parse_cm(next(iter(_labelled(refs, "Dimensions Statement")), None))
    reuse = classify_rights([rights]).iloc[0]
    open_ = reuse["reuse"] == "open"
    return {
        "source": "getty",
        "source_id": str(obj.get("id", "")).rsplit("/", 1)[-1],
        "url": home or str1(obj.get("id")),
        "title": title,
        "photographer": strs(makers) or str1(_labelled(statements, "Producer) Name")),
        "photographer_bio": str1(_labelled(statements, "Producer) Description")),
        "date_text": shown,
        "date_start": num1(str(span.get("begin_of_the_begin", ""))[:4]),
        "date_end": num1(str(span.get("end_of_the_end", ""))[:4]),
        "medium": str1(_labelled(refs, "Materials Description")),
        "format": str1(_labelled(refs, "Object Type")),
        "dimensions": str1(_labelled(refs, "Dimensions Statement")),
        "height_cm": h,
        "width_cm": w,
        "description": strs(sorted(set(_labelled(refs, "Object Description"))), sep="\n\n"),
        "place_text": str1(_labelled(refs, "Place Created")),
        "keywords": str1(_labelled(refs, "Culture Statement")),
        "inscriptions": strs(_labelled(obj.get("carries"), "Marking"), sep="\n"),
        "institution": "J. Paul Getty Museum",
        "department": str1([k.get("_label") for k in obj.get("current_keeper") or []]),
        "accession": accession,
        "iiif_manifest": manifest,
        "iiif_service": service,
        "image_url": f"{service}/full/!1600,1600/0/default.jpg" if service and open_ else None,
        "image_thumbnail": f"{service}/full/!400,400/0/default.jpg" if service and open_ else None,
        "metadata_rights": "CC0",
        "rights_text": rights or "See the record",
        "rights_uri": rights_uri,
        "source_record": to_json(obj),
        **(prov or {}),
    }


# Internet Archive -------------------------------------------------------------------

IA_SEARCH = "https://archive.org/advancedsearch.php"
_IA_FIELDS = (
    "identifier",
    "title",
    "creator",
    "date",
    "year",
    "description",
    "subject",
    "licenseurl",
    "rights",
    "collection",
    "contributor",
)


def _search_internet_archive(
    query: str | None, n: int, photo: bool, date_from: int | None, date_to: int | None, delay: float
) -> list[dict[str, Any]]:
    q = f"({query}) AND mediatype:image" if query else "mediatype:image"
    if photo:
        q += " AND (subject:photograph* OR title:photograph* OR description:photograph*)"
    if date_from or date_to:
        q += f" AND year:[{int(date_from or 0)} TO {int(date_to or 9999)}]"
    fields = "".join(f"&fl%5B%5D={f}" for f in _IA_FIELDS)
    rows: list[dict[str, Any]] = []
    page = 1
    while len(rows) < n:
        url = f"{IA_SEARCH}?q={_enc(q)}{fields}&rows={min(100, n)}&page={page}&output=json"
        res = http.get_object(url, delay=delay).get("response") or {}
        docs = res.get("docs") or []
        rows.extend(normalise_internet_archive(d, _prov("api", url)) for d in docs)
        if not docs or page * min(100, n) >= int(res.get("numFound") or 0):
            break
        page += 1
    return rows


def normalise_internet_archive(
    obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Turn a document of the Internet Archive's advanced search into a row of the schema."""
    ident = str1(obj.get("identifier"))
    rights = str1(obj.get("licenseurl")) or str1(plain_text(obj.get("rights")))
    year = num1(obj.get("year"))
    date = str1(obj.get("date"))
    contributor = strs(obj.get("contributor"))
    return {
        "source": "internet_archive",
        "source_id": ident,
        "url": f"https://archive.org/details/{ident}",
        "title": str1(obj.get("title")),
        "photographer": strs(obj.get("creator")),
        "date_text": date[:10] if date else (str(int(year)) if year else None),
        "date_start": year,
        "date_end": year,
        "description": plain_text(strs(obj.get("description"), sep="\n")),
        "subjects": strs(obj.get("subject")),
        "institution": contributor or "Internet Archive",
        "collection": strs(obj.get("collection")),
        "image_thumbnail": f"https://archive.org/services/img/{ident}",
        "iiif_manifest": f"https://iiif.archive.org/iiif/3/{ident}/manifest.json",
        "metadata_rights": "Internet Archive terms of use",
        "rights_text": rights,
        "rights_uri": rights if rights and rights.startswith("http") else None,
        "reuse": classify_rights([rights])["reuse"].iloc[0],
        "source_record": to_json(obj),
        **(prov or {}),
    }


# Rijksmuseum (Linked Art) ------------------------------------------------------------------

RIJKS_SEARCH = "https://data.rijksmuseum.nl/search/collection"
_EN, _NL = "300388277", "300388256"


def _search_rijksmuseum(query: str | None, n: int, photo: bool, delay: float) -> list[dict[str, Any]]:
    url = f"{RIJKS_SEARCH}?imageAvailable=true"
    if photo:
        url += "&type=photograph"
    if query:
        url += f"&title={_enc(query)}"
    rows: list[dict[str, Any]] = []
    next_url: str | None = url
    while next_url and len(rows) < n:
        page = http.get_object(next_url, delay=delay)
        for item in page.get("orderedItems") or []:
            if len(rows) >= n:
                break
            obj_url = str(item.get("id"))
            obj = http.get_object(obj_url, delay=delay, headers={"Accept": "application/ld+json"})
            rows.append(normalise_rijksmuseum(obj, _prov("api", obj_url)))
        next_url = (page.get("next") or {}).get("id")
    return rows


def _lang_of(x: Mapping[str, Any]) -> str:
    return next((str(lg.get("id", "")).rsplit("/", 1)[-1] for lg in x.get("language") or []), "")


def _pick(items: list[Mapping[str, Any]]) -> str | None:
    """Return the English text among language variants, else the Dutch, else the first."""
    texts = [(_lang_of(i), str1(i.get("content"))) for i in items if str1(i.get("content"))]
    for want in (_EN, _NL, ""):
        for lang, t in texts:
            if lang == want or want == "":
                return t
    return None


def _notation(x: Mapping[str, Any]) -> str | None:
    n = x.get("notation")
    items = n if isinstance(n, list) else [n] if isinstance(n, Mapping) else []
    by = {str(i.get("@language")): str1(i.get("@value")) for i in items}
    return by.get("en") or by.get("nl") or next(iter(by.values()), None)


def _classes(x: Mapping[str, Any]) -> set[str]:
    out: set[str] = set()
    for c in x.get("classified_as") or []:
        for ref in [c, *(c.get("equivalent") or [])]:
            out.add(str(ref.get("id", "")).rsplit("/", 1)[-1])
    return out


def normalise_rijksmuseum(obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn a Rijksmuseum object (Linked Art, from data.rijksmuseum.nl) into a row of the schema."""
    names = [i for i in obj.get("identified_by") or [] if i.get("type") == "Name"]
    ids = [i for i in obj.get("identified_by") or [] if i.get("type") == "Identifier"]
    accession = next((str1(i.get("content")) for i in ids if "300312355" in _classes(i)), None)
    prod = obj.get("produced_by") or {}
    spans = prod.get("timespan")
    span = (spans[0] if spans else {}) if isinstance(spans, list) else (spans or {})
    begin, end = str(span.get("begin_of_the_begin") or ""), str(span.get("end_of_the_end") or "")
    maker, place, roles = None, None, []
    for part in prod.get("part") or []:
        role = next((_notation(t) for t in part.get("technique") or []), None)
        who = [r for r in part.get("referred_to_by") or [] if "300435417" in _classes(r)]
        name = _pick(who)
        if not name:
            name = next((str1(p.get("_label")) for p in part.get("carried_out_by") or []), None)
        if name:
            name = re.sub(r"\s*\([^)]*\)\s*$", "", name)
        roles.append(role)
        if maker is None or (role or "").startswith("photographer"):
            maker = name or maker
        if place is None or (role or "").startswith("photographer"):
            place = next((_notation(p) for p in part.get("took_place_at") or []), place)
    image = page = rights = None
    for subj in obj.get("subject_of") or []:
        for carrier in subj.get("digitally_carried_by") or []:
            for ap in carrier.get("access_point") or []:
                link = str(ap.get("id", ""))
                if "iiif" in link and image is None:
                    image = link
                    rights = next(
                        (
                            str1(r.get("content"))
                            for r in carrier.get("referred_to_by") or []
                            if r.get("_label") == "Copyright"
                        ),
                        rights,
                    )
                elif "rijksmuseum.nl" in link and "/object/" in link and page is None:
                    page = link
    service = re.sub(r"/full/[^/]+/\d+/default\.\w+$", "", image) if image else None
    texts = [r for r in obj.get("referred_to_by") or [] if _lang_of(r) in (_EN, "")]
    notes = [str1(r.get("content")) for r in texts]
    credit = next((t for t in notes if t and re.match(r"(On loan|Gift|Purchase|Bequest|Transfer)", t)), None)
    dims: dict[str, float] = {}
    for d in obj.get("dimension") or []:
        kind = next((_notation(c) for c in d.get("classified_as") or []), None)
        scope = next((str1(n.get("content")) for n in d.get("identified_by") or []), None)
        value = num1(d.get("value"))
        unit = str((d.get("unit") or {}).get("id", ""))
        if (
            kind in ("height", "width")
            and value is not None
            and scope in ("beeld", "image", None)
            and kind not in dims
        ):
            dims[kind] = value / 10 if unit.endswith("300379097") else value  # millimetres
    reuse = classify_rights([rights]).iloc[0]
    year0, year1 = num1(begin[:4]) if begin else None, num1(end[:4]) if end else None
    return {
        "source": "rijksmuseum",
        "source_id": str1(obj.get("id")),
        "url": page or str1(obj.get("id")),
        "title": _pick(names),
        "photographer": maker,
        "role": strs([r for r in roles if r]),
        "date_text": _pick(span.get("identified_by") or []),
        "date_start": year0,
        "date_end": year1,
        "medium": strs([_notation(m) for m in obj.get("made_of") or []]),
        "process": strs([_notation(t) for t in prod.get("technique") or []]),
        "classification": "photograph" if "300046300" in _classes(obj) else None,
        "height_cm": dims.get("height"),
        "width_cm": dims.get("width"),
        "place_text": place,
        "description": strs([t for t in notes if t and t != credit], sep="\n"),
        "institution": "Rijksmuseum",
        "credit_line": credit,
        "accession": accession,
        "image_url": image if reuse["reuse"] == "open" else None,
        "image_thumbnail": f"{service}/full/400,/0/default.jpg" if service else None,
        "iiif_service": service,
        "metadata_rights": "CC0",
        "rights_text": reuse["label"] or rights,
        "rights_uri": rights,
        "reuse": reuse["reuse"],
        "source_record": to_json(obj),
        **(prov or {}),
    }


# DPLA --------------------------------------------------------------------------------------

DPLA_API = "https://api.dp.la/v2/items"


def _search_dpla(
    query: str | None, n: int, photo: bool, key: str, date_from: int | None, date_to: int | None, delay: float
) -> list[dict[str, Any]]:
    if not key:
        raise http.ArchiveError(
            "dpla needs a free API key (DPLA_API_KEY or key=); request one as described at https://pro.dp.la/developers."
        )
    rows: list[dict[str, Any]] = []
    page = 1
    while len(rows) < n:
        url = f"{DPLA_API}?api_key={key}&page_size={min(100, n)}&page={page}&sourceResource.type=image"
        if query:
            url += f"&q={_enc(query)}"
        if photo:
            url += "&sourceResource.format=photograph*"
        if date_from:
            url += f"&sourceResource.date.after={int(date_from)}"
        if date_to:
            url += f"&sourceResource.date.before={int(date_to)}"
        res = http.get_object(url, delay=delay)
        docs = res.get("docs") or []
        rows.extend(normalise_dpla(d, _prov("api", url)) for d in docs)
        if not docs or page * min(100, n) >= int(res.get("count") or 0):
            break
        page += 1
    return rows


def _names(x: Any) -> list[str]:
    items = x if isinstance(x, list) else [x]
    return [str(i.get("name")) if isinstance(i, Mapping) else str(i) for i in items if i]


def normalise_dpla(obj: Mapping[str, Any], prov: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Turn an item of the Digital Public Library of America's API into a row of the schema."""
    sr = obj.get("sourceResource") or {}
    dates = sr.get("date") or []
    date = (dates[0] if isinstance(dates, list) and dates else dates) or {}
    rights = str1(obj.get("rights")) or strs(sr.get("rights"))
    reuse = classify_rights([rights]).iloc[0]
    provider = _names(obj.get("dataProvider"))
    return {
        "source": "dpla",
        "source_id": str1(obj.get("id")),
        "url": str1(obj.get("isShownAt")),
        "title": strs(sr.get("title")),
        "photographer": strs(sr.get("creator")),
        "date_text": str1(date.get("displayDate")) if isinstance(date, Mapping) else str1(date),
        "date_start": num1(str(date.get("begin") or "")[:4]) if isinstance(date, Mapping) else None,
        "date_end": num1(str(date.get("end") or "")[:4]) if isinstance(date, Mapping) else None,
        "format": strs(sr.get("format")),
        "description": strs(sr.get("description"), sep="\n"),
        "subjects": strs(_names(sr.get("subject"))),
        "place_text": strs(_names(sr.get("spatial"))),
        "language": strs(_names(sr.get("language"))),
        "institution": strs(provider) or strs(_names(obj.get("provider"))),
        "collection": strs(_names(sr.get("collection")) if sr.get("collection") else None),
        "accession": strs(sr.get("identifier")),
        "image_thumbnail": str1(obj.get("object")),
        "metadata_rights": "CC0",
        "rights_text": reuse["label"] or rights,
        "rights_uri": rights if rights and rights.startswith("http") else None,
        "reuse": reuse["reuse"],
        "source_record": to_json(obj),
        **(prov or {}),
    }
