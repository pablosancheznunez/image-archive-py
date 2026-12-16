"""Large collections in DuckDB: query tables, Parquet files and databases with SQL.

A study that gathers hundreds of thousands of records from many archives
outgrows a single table in memory. DuckDB reads Parquet files and pandas
tables in place and answers SQL quickly on a laptop:

>>> import image_archives as ia
>>> ia.sql("SELECT institution, count(*) AS n FROM photos GROUP BY 1", photos=table)  # doctest: +SKIP
>>> ia.sql("SELECT decade, avg(colourfulness) FROM 'measures/*.parquet' GROUP BY 1")  # doctest: +SKIP
>>> ia.to_duckdb("study.duckdb", photos=table, measures=measures)  # doctest: +SKIP
>>> ia.sql("SELECT * FROM photos JOIN measures USING (photo_id)", database="study.duckdb")  # doctest: +SKIP

Needs ``pip install "image-archives[duckdb]"``.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

__all__ = ["sql", "to_duckdb"]

_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _duckdb() -> Any:
    try:
        import duckdb
    except ImportError as e:  # pragma: no cover - depends on the environment
        raise ImportError('This needs DuckDB: pip install "image-archives[duckdb]"') from e
    return duckdb


def _check(names: Mapping[str, Any]) -> None:
    for name in names:
        if not _NAME.fullmatch(name):
            raise ValueError(f"Table names must be identifiers (letters, digits, _): {name!r}")


def sql(
    query: str,
    *,
    database: str | os.PathLike[str] | None = None,
    params: list[Any] | None = None,
    **tables: pd.DataFrame,
) -> pd.DataFrame:
    """Run a SQL query on tables, Parquet or CSV files, or a DuckDB database.

    Parameters
    ----------
    query
        The query. Tables passed as keywords are named by their keyword;
        files are read by quoting their path (``FROM 'data/*.parquet'``).
    database
        A DuckDB file (from :func:`to_duckdb`), opened read-only.
    params
        Values for ``?`` placeholders in the query, so that values from
        users are never pasted into SQL.
    **tables
        pandas tables to query, such as ``photos=table``.

    Returns
    -------
    pandas.DataFrame

    """
    _check(tables)
    duckdb = _duckdb()
    con = duckdb.connect(str(database), read_only=True) if database is not None else duckdb.connect()
    try:
        for name, df in tables.items():
            con.register(name, df)
        return con.execute(query, params or []).df()
    finally:
        con.close()


def to_duckdb(path: str | os.PathLike[str], *, replace: bool = True, **tables: pd.DataFrame) -> Path:
    """Store tables in a DuckDB database file, one SQL table per keyword.

    With ``replace`` (the default) a table of the same name is replaced;
    otherwise rows are appended to it. Returns the path of the database.
    """
    _check(tables)
    duckdb = _duckdb()
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(p))
    try:
        for name, df in tables.items():
            con.register("_incoming", df)
            exists = con.execute(
                "SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [name]
            ).fetchone()[0]
            if replace or not exists:
                con.execute(f'CREATE OR REPLACE TABLE "{name}" AS SELECT * FROM _incoming')
            else:
                con.execute(f'INSERT INTO "{name}" SELECT * FROM _incoming')
            con.unregister("_incoming")
    finally:
        con.close()
    return p
