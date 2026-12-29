"""Writing tables to files that any software can read, with a data dictionary."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from .analysis import Analysis
from .table import measures, schema

__all__ = ["dictionary", "export", "read_table"]

FORMATS = ("csv", "tsv", "json", "parquet")


def dictionary(table: pd.DataFrame) -> pd.DataFrame:
    """Describe the columns of a table: group, meaning, type, how filled it is and an example.

    Examples
    --------
    >>> import image_archive as ia
    >>> d = ia.dictionary(ia.example())
    >>> d.columns.tolist()
    ['column', 'group', 'description', 'type', 'filled_pct', 'example']

    """
    known = pd.concat([schema(), measures()], ignore_index=True).drop_duplicates("column").set_index("column")
    rows = []
    for c in table.columns:
        v = table[c]
        present = v[v.notna() & (v.astype(str).str.strip() != "")]
        rows.append(
            {
                "column": c,
                "group": known["group"].get(c, "other"),
                "description": known["description"].get(c, ""),
                "type": str(v.dtype),
                "filled_pct": round(100 * len(present) / len(v), 1) if len(v) else 0.0,
                "example": str(present.iloc[0])[:80] if len(present) else "",
            }
        )
    return pd.DataFrame(rows)


def _write(df: pd.DataFrame, path: Path, fmt: str, excel: bool) -> None:
    if fmt == "csv":
        df.to_csv(path, index=False, encoding="utf-8-sig" if excel else "utf-8")
    elif fmt == "tsv":
        clean = df.apply(
            lambda c: c.map(lambda v: re.sub(r"[\t\r\n]+", " ", v) if isinstance(v, str) else v)
        )
        clean.to_csv(path, index=False, sep="\t", encoding="utf-8")
    elif fmt == "json":
        path.write_text(df.to_json(orient="records", force_ascii=False, indent=2), encoding="utf-8")
    elif fmt == "parquet":
        df.to_parquet(path, index=False)
    else:  # pragma: no cover - checked by the caller
        raise ValueError(fmt)


def export(
    x: pd.DataFrame | Analysis | Mapping[str, pd.DataFrame],
    path: str | os.PathLike[str],
    *,
    fmt: str | None = None,
    include_record: bool = False,
    with_dictionary: bool = True,
    excel: bool = False,
) -> list[Path]:
    """Export a table, or a set of tables, to CSV, TSV, JSON or Parquet.

    * A table is written to ``path``, and (unless ``with_dictionary`` is
      false) a data dictionary next to it, so the file can be analysed
      without this package.
    * An :class:`~image_archive.analysis.Analysis` or a mapping of tables is
      written as one file per table inside the folder ``path``.

    The ``source_record`` column, which keeps each original record as JSON,
    is left out unless ``include_record`` is true, because it makes files very
    large.

    Parameters
    ----------
    x
        What to export.
    path
        Destination file, or folder for several tables.
    fmt
        ``"csv"``, ``"tsv"``, ``"json"`` or ``"parquet"``; by default taken
        from the extension (CSV when there is none).
    include_record
        Keep the ``source_record`` column.
    with_dictionary
        Write a data dictionary next to a single table.
    excel
        For CSV, add a byte-order mark so that Excel shows accents correctly.

    Returns
    -------
    list of pathlib.Path
        The files written.

    """
    p = Path(path)
    fmt = (fmt or p.suffix.lstrip(".").lower() or "csv").lower()
    if fmt not in FORMATS:
        raise ValueError(f"Unknown format {fmt!r}; choose one of {', '.join(FORMATS)}.")
    if isinstance(x, pd.DataFrame):
        df = x if include_record or "source_record" not in x.columns else x.drop(columns="source_record")
        p.parent.mkdir(parents=True, exist_ok=True)
        _write(df, p, fmt, excel)
        written = [p]
        if with_dictionary:
            # A Parquet table gets a CSV dictionary, readable without any library.
            dfmt = "csv" if fmt == "parquet" else fmt
            d = p.with_name(f"{p.stem}_dictionary.{dfmt}")
            _write(dictionary(df), d, dfmt, excel)
            written.append(d)
        return written
    tables = x.tables if isinstance(x, Analysis) else dict(x)
    tables = {k: v for k, v in tables.items() if isinstance(v, pd.DataFrame)}
    if not tables:
        raise ValueError("Nothing to export: no tables.")
    p.mkdir(parents=True, exist_ok=True)
    out = []
    for name, df in tables.items():
        f = p / f"{name}.{fmt}"
        _write(df, f, fmt, excel)
        out.append(f)
    if isinstance(x, Analysis) and x.notes:
        notes = p / "notes.json"
        notes.write_text(
            json.dumps({"analysis": x.name, **x.notes}, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        out.append(notes)
    return out


def read_table(path: str | os.PathLike[str]) -> pd.DataFrame:
    """Read an image table written by :func:`export`."""
    from .table import conform

    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".parquet":
        df = pd.read_parquet(p)
    elif suffix == ".json":
        df = pd.read_json(p, orient="records", dtype=False)
    else:
        df = pd.read_csv(
            p,
            sep="\t" if suffix == ".tsv" else ",",
            dtype=str,
            keep_default_na=False,
            na_values=[""],
            encoding="utf-8-sig",
        )
    return conform(df)


def read_spreadsheet(
    path: str | os.PathLike[str],
    columns: Mapping[str, str] | None = None,
    *,
    source: str = "own",
) -> pd.DataFrame:
    """Read your own catalogue of images from a spreadsheet (Excel, CSV with any separator, JSON or Parquet).

    ``columns`` says which of your columns is which column of the image table:
    ``{"Autor": "photographer", "Fecha": "date_text", "Técnica": "medium"}``
    (see :func:`image_archive.schema`). Columns already named as in the table
    need no entry. Dates, processes and rights are normalised as for the
    archives; rows without ``source_id`` are numbered, and ``source`` names
    the collection.
    """
    from .columns import read_spreadsheet as read_any
    from .table import new_table

    raw = read_any(Path(path))
    rename = {k: v for k, v in (columns or {}).items() if k in raw.columns}
    raw = raw.drop(columns=[v for v in rename.values() if v in raw.columns and v not in rename])
    raw = raw.rename(columns=rename)
    rows = []
    for i, rec in enumerate(raw.to_dict("records"), start=1):
        rec = {k: v for k, v in rec.items() if not (isinstance(v, float) and pd.isna(v))}
        rec.setdefault("source", source)
        rec.setdefault("source_id", str(i))
        rec.setdefault("photo_id", f"{rec['source']}:{rec['source_id']}")
        rows.append(rec)
    return new_table(rows)
