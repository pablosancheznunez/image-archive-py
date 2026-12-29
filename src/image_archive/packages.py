"""A reproducible data package: the table, its dictionary, analyses and a datasheet.

Journals and data repositories (Zenodo, Dryad, institutional repositories)
ask for data that can be understood and reused without the software that
made it. :func:`package` writes, in one folder:

* ``data/photos.csv`` (or Parquet) and ``data/dictionary.csv``;
* ``analyses/``: every analysis given, as CSV with its notes;
* ``images/``: optionally, local copies of the images whose rights allow it;
* ``datapackage.json``: a `Frictionless Data Package
  <https://specs.frictionlessdata.io/data-package/>`_ with the schema of
  every file;
* ``ro-crate-metadata.json``: an `RO-Crate <https://www.researchobject.org/ro-crate/>`_
  that describes the dataset, its files and the software that made it;
* ``DATASHEET.md``: a datasheet in the manner of Gebru et al. (2021),
  *Datasheets for datasets*: what the data are, where and when they were
  obtained, under which rights and legal basis, how they were processed and
  what is missing.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pandas as pd

from ._util import is_missing
from ._version import __version__
from .analysis import Analysis
from .files import dictionary
from .images import REUSABLE
from .table import conform

__all__ = ["package"]

_TYPES = {"i": "integer", "u": "integer", "f": "number", "b": "boolean", "M": "datetime"}


def _field_type(s: pd.Series) -> str:
    return _TYPES.get(s.dtype.kind, "string")


def _resource(
    path: Path, root: Path, df: pd.DataFrame, description: str, descriptions: Mapping[str, str]
) -> dict:
    rel = path.relative_to(root).as_posix()
    return {
        "name": re.sub(r"[^a-z0-9._-]+", "-", rel.lower().rsplit(".", 1)[0]).strip("-"),
        "path": rel,
        "format": path.suffix.lstrip("."),
        "mediatype": "text/csv" if path.suffix == ".csv" else "application/vnd.apache.parquet",
        "encoding": "utf-8",
        "description": description,
        "schema": {
            "fields": [
                {"name": str(c), "type": _field_type(df[c]), "description": descriptions.get(str(c), "")}
                for c in df.columns
            ]
        },
    }


def _pct(n: int | float, total: int) -> str:
    return f"{100 * n / total:.1f}%" if total else "0%"


def _counts(s: pd.Series, top: int = 12) -> str:
    v = s.astype(object).fillna("(unknown)").astype(str).value_counts()
    lines = [f"| {k} | {n} | {_pct(n, len(s))} |" for k, n in v.head(top).items()]
    if len(v) > top:
        lines.append(
            f"| ({len(v) - top} more) | {int(v.iloc[top:].sum())} | {_pct(v.iloc[top:].sum(), len(s))} |"
        )
    return "| Value | Photographs | Share |\n| --- | --- | --- |\n" + "\n".join(lines)


def _datasheet(
    t: pd.DataFrame,
    title: str,
    description: str | None,
    creators: Sequence[str],
    legal_basis: str | None,
    files: list[str],
    images: int,
) -> str:
    n = len(t)
    hosts = t["request_url"].dropna().map(lambda u: urlsplit(str(u)).netloc or str(u))
    when = pd.to_datetime(t["retrieved_at"], errors="coerce", utc=True).dropna()
    dated = t["date_start"].dropna()
    fields = [
        "title",
        "photographer",
        "date_start",
        "process",
        "place_text",
        "rights_text",
        "image_url",
        "photographer_gender",
        "photographer_nationality",
    ]
    missing = "\n".join(f"| `{f}` | {_pct(int(t[f].isna().sum()), n)} |" for f in fields if f in t.columns)
    by_source = t.groupby("source")["metadata_rights"].first().astype(object).fillna("unknown")
    metadata_rights = "; ".join(f"{k}: {v}" for k, v in by_source.items())
    access = t.groupby(["source", "access_mode"], dropna=False).size().reset_index(name="n")
    access_rows = "\n".join(
        f"| {r['source']} | {'' if is_missing(r['access_mode']) else r['access_mode']} | {r['n']} |"
        for r in access.to_dict("records")
    )
    return f"""# Datasheet: {title}

Written by image-archive {__version__} on {datetime.now(timezone.utc).date().isoformat()}, following the
questions of Gebru et al. (2021), *Datasheets for datasets*, Communications of the ACM 64(12).
Fill in or correct what the software cannot know (marked *to complete*).

## Motivation

{description or "*To complete: for what purpose was the dataset created, and by whom?*"}

Creators: {", ".join(creators) if creators else "*to complete*"}.

## Composition

* {n} records of photographs from {t["source"].nunique()} sources and {t["institution"].nunique()} institutions.
* Dates: {f"{int(dated.min())} to {int(dated.max())}" if len(dated) else "none"}; {_pct(int(t["date_start"].isna().sum()), n)} undated.
* {int(t["image_url"].notna().sum())} records link to an image; {images} image files are included in `images/`.
* Each record keeps its source identifier (`source`, `source_id`) and a link to the record (`url`).

### By source

{_counts(t["source"])}

### By photographic process

{_counts(t["process"])}

### Missing values

| Field | Missing |
| --- | --- |
{missing}

Missing values are left empty; they are not imputed. Analyses of gender or nationality describe only the
photographers for whom these are known.

## Collection process

* Obtained with image-archive {__version__} (Python {platform.python_version()}, pandas {pd.__version__}).
* Retrieved {f"between {when.min():%Y-%m-%d} and {when.max():%Y-%m-%d}" if len(when) else "at an unknown time"},
  from {hosts.nunique()} hosts: {", ".join(sorted(hosts.unique())[:12]) or "none recorded"}.
* Requests identified the project and waited between requests to each host; robots.txt and text and data
  mining reservations were checked for websites.

| Source | How | Records |
| --- | --- | --- |
{access_rows}

Every record keeps `request_url`, `retrieved_at` and `access_mode`, so its origin can be traced.

## Rights and legal basis

{_counts(t["reuse"])}

* Metadata rights, by source: {metadata_rights}.
* Legal basis for analysing images that are not open: {legal_basis or "none given; only open images were analysed"}.
* Images that are not open are not included in this package and must not be redistributed; the links in
  `image_url` point to the holding institutions.
* `reuse` is a reading of each institution's rights statement (`rights_text`, `rights_uri`), not legal advice.

## Preprocessing

* Dates parsed to year ranges (`date_start`, `date_end`) from the archives' text (`date_text`).
* Photographic processes recognised in the medium descriptions and linked to the Getty AAT (`process`, `process_aat`).
* Rights statements classified (`reuse`).
* The original record of each archive is kept as JSON in `source_record` when the package includes it.

## Uses

*To complete: tasks the dataset has been used for, and uses to avoid.* Collections reflect what institutions
chose to acquire, catalogue, digitise and open; they are not samples of the photographs that were made.

## Distribution and maintenance

Files: {", ".join(f"`{f}`" for f in files)}.

*To complete: where the dataset is deposited (DOI), its licence, and who maintains it.*
"""


def package(
    table: pd.DataFrame,
    folder: str | os.PathLike[str],
    *,
    title: str = "Photographs across archives",
    description: str | None = None,
    creators: Sequence[str] = (),
    legal_basis: str | None = None,
    analyses: Mapping[str, Analysis] | Sequence[Analysis] | None = None,
    measures: pd.DataFrame | None = None,
    images: bool = False,
    include_record: bool = False,
    fmt: str = "csv",
) -> Path:
    """Write a reproducible data package of a table, ready to deposit with a paper.

    Parameters
    ----------
    table
        An image table.
    folder
        Folder to write (created if needed).
    title, description
        Title and description of the dataset.
    creators
        Names of the people who made the dataset; nothing is assumed.
    legal_basis
        The legal basis under which images that are not open were analysed,
        if they were.
    analyses
        Results of analyses (:func:`~image_archive.composition`,
        :func:`~image_archive.text`...), saved in ``analyses/``.
    measures
        Image measures (``features()``, ``qc()``...), saved as
        ``data/measures.csv``.
    images
        Copy the local images (``image_local``) whose rights allow reuse to
        ``images/``. Images that are not open are never copied.
    include_record
        Keep the original records (``source_record``), which can be large.
    fmt
        ``"csv"`` or ``"parquet"`` for the data files.

    Returns
    -------
    pathlib.Path
        The folder written.

    """
    if fmt not in ("csv", "parquet"):
        raise ValueError("fmt must be 'csv' or 'parquet'")
    root = Path(folder).expanduser()
    (root / "data").mkdir(parents=True, exist_ok=True)
    t = conform(table)
    out = t if include_record else t.drop(columns="source_record")
    descriptions = dict(zip(dictionary(out)["column"], dictionary(out)["description"], strict=True))
    resources = []
    written: list[Path] = []

    def write(df: pd.DataFrame, path: Path, what: str) -> None:
        if path.suffix == ".parquet":
            df.to_parquet(path, index=False)
        else:
            df.to_csv(path, index=False, lineterminator="\n")
        resources.append(_resource(path, root, df, what, descriptions))
        written.append(path)

    ext = ".parquet" if fmt == "parquet" else ".csv"
    copied = 0
    if images:
        (root / "images").mkdir(exist_ok=True)
        local: list[str | None] = []
        for pid, f, reuse in zip(out["photo_id"], out["image_local"], out["reuse"], strict=True):
            if reuse in REUSABLE and not is_missing(f) and Path(str(f)).exists():
                dest = root / "images" / (re.sub(r"[^\w.-]+", "_", str(pid)) + Path(str(f)).suffix.lower())
                shutil.copyfile(str(f), dest)
                local.append(dest.relative_to(root).as_posix())
                copied += 1
            else:
                local.append(None)
        out = out.assign(image_local=pd.Series(local, index=out.index, dtype=object))
    write(out, root / "data" / f"photos{ext}", "One row per photograph, in the schema of image-archive")
    dic = dictionary(out)
    write(dic, root / "data" / "dictionary.csv", "Meaning, type and completeness of each column of photos")
    if measures is not None:
        m = measures.drop(columns=[c for c in ("file",) if c in measures.columns])
        write(m, root / "data" / f"measures{ext}", "Measures computed on the images, one row per photograph")
    if analyses:
        items = analyses.values() if isinstance(analyses, Mapping) else analyses
        for a in items:
            for p in a.save(root / "analyses"):
                if p.suffix == ".csv":
                    resources.append(_resource(p, root, pd.read_csv(p), f"{a.name}: {p.stem}", descriptions))
                written.append(p)

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    names = [p.relative_to(root).as_posix() for p in written]
    sheet = _datasheet(
        t, title, description, creators, legal_basis, [*names, "images/"] if copied else names, copied
    )
    (root / "DATASHEET.md").write_text(sheet, encoding="utf-8")
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "photographs"
    datapackage: dict[str, Any] = {
        "name": slug,
        "title": title,
        "description": description or "",
        "created": now,
        "contributors": [{"title": c, "role": "author"} for c in creators],
        "sources": [{"title": str(i)} for i in sorted(t["institution"].dropna().unique())],
        "resources": resources,
        "x-generator": f"image-archive {__version__}",
    }
    (root / "datapackage.json").write_text(
        json.dumps(datapackage, indent=2, ensure_ascii=False) + "\n", "utf-8"
    )

    parts = [*names, "DATASHEET.md", "datapackage.json"] + (["images/"] if copied else [])
    graph: list[dict[str, Any]] = [
        {
            "@id": "ro-crate-metadata.json",
            "@type": "CreativeWork",
            "conformsTo": {"@id": "https://w3id.org/ro/crate/1.1"},
            "about": {"@id": "./"},
        },
        {
            "@id": "./",
            "@type": "Dataset",
            "name": title,
            "description": description or title,
            "datePublished": now,
            "author": [{"@id": f"#creator-{i}"} for i in range(len(creators))],
            "hasPart": [{"@id": p} for p in parts],
            "isBasedOn": [{"@id": str(u)} for u in sorted(t["institution"].dropna().unique())],
        },
        {
            "@id": "#image-archive",
            "@type": "SoftwareApplication",
            "name": "image-archive",
            "version": __version__,
            "url": "https://github.com/pablosancheznunez/image-archive-py",
        },
        {
            "@id": "#making",
            "@type": "CreateAction",
            "instrument": {"@id": "#image-archive"},
            "result": {"@id": "./"},
            "endTime": now,
        },
    ]
    graph += [{"@id": f"#creator-{i}", "@type": "Person", "name": c} for i, c in enumerate(creators)]
    for part in parts:
        graph.append({"@id": part, "@type": "Dataset" if part.endswith("/") else "File", "name": part})
    crate = {"@context": "https://w3id.org/ro/crate/1.1/context", "@graph": graph}
    (root / "ro-crate-metadata.json").write_text(
        json.dumps(crate, indent=2, ensure_ascii=False) + "\n", "utf-8"
    )
    return root.resolve()
