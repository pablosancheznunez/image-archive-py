"""Reference tables that can be updated without a new release.

The package ships with reference tables: the archives it knows, the
photographic processes and their Getty AAT terms, rights statements, themes,
countries, stop words and the vision model used by default. Archives change
their terms and addresses more often than the package needs new code, so these
tables can be updated on their own:

>>> import image_archive as ia
>>> ia.update_catalogs()          # doctest: +SKIP
>>> ia.catalog_info()                 # doctest: +SKIP

:func:`update_catalogs` downloads the tables from the package's repository and
keeps them in a folder of the user's (see :func:`data_dir`); from then on they
are used instead of the copies shipped with the package. A downloaded table is
only kept if it has exactly the columns of the shipped one, so an update can
never break the code that reads it. :func:`catalog_info` says which copy of each
table is in use, with its date and checksum, for the methods section, and
:func:`reset_catalogs` goes back to the shipped copies.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import sys
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path
from typing import IO, Any

import pandas as pd

from .http import get

__all__ = [
    "CATALOGS",
    "catalog_entries",
    "catalog_info",
    "data_dir",
    "open_catalog",
    "read_catalog",
    "reset_catalogs",
    "update_catalogs",
]

_PACKAGE = "image_archive"
_REPO = "pablosancheznunez/image-archive-py"
_ENV = "IMAGE_ARCHIVE_DATA"
_FOLDER = "image-archive"

CATALOGS: tuple[str, ...] = (
    "sources.csv",
    "processes.csv",
    "rights.csv",
    "themes.csv",
    "countries.csv",
    "stopwords.csv",
    "models.csv",
)
"""Tables that :func:`update_catalogs` can update."""

_RECORD = "catalogs.json"
_REFRESH: list[Callable[[], object]] = []


def on_change(refresh: Callable[[], object]) -> Callable[[], object]:
    """Register a function that reloads a table kept in memory when the tables change."""
    _REFRESH.append(refresh)
    return refresh


def _refresh() -> None:
    for refresh in _REFRESH:
        refresh()


def data_dir() -> Path:
    r"""Return the folder where updated tables are kept.

    It is the environment variable ``IMAGE_ARCHIVE_DATA`` if set, else the
    user's data folder (``%LOCALAPPDATA%\image-archive`` on Windows,
    ``~/Library/Application Support/image-archive`` on macOS,
    ``$XDG_DATA_HOME/image-archive`` or ``~/.local/share/image-archive``
    elsewhere). Nothing is written there until :func:`update_catalogs` runs.
    """
    if os.environ.get(_ENV):
        return Path(os.environ[_ENV]).expanduser()
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / _FOLDER


def _check_name(name: str) -> str:
    if name not in CATALOGS:
        raise ValueError(f"Unknown catalog {name!r}; choose from {', '.join(CATALOGS)}.")
    return name


def _bundled(name: str) -> bytes:
    return resources.files(f"{_PACKAGE}.data").joinpath(name).read_bytes()


def _record() -> dict[str, dict[str, str]]:
    path = data_dir() / _RECORD
    try:
        out = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return out if isinstance(out, dict) else {}


def _header(body: bytes) -> list[str]:
    first = body.decode("utf-8-sig").splitlines()[:1]
    return [c.strip() for c in first[0].split(",")] if first else []


def _fields(entries: dict[str, Any]) -> set[str]:
    return {k for v in entries.values() if isinstance(v, dict) for k in v}


def _rows(name: str, body: bytes) -> int:
    if name.endswith(".json"):
        return len(json.loads(body.decode("utf-8-sig")))
    return len(pd.read_csv(io.BytesIO(body), dtype=str, keep_default_na=False))


def _valid(name: str, body: bytes) -> str | None:
    """Return why a downloaded table cannot replace the shipped one, or None."""
    if name.endswith(".json"):
        try:
            entries = json.loads(body.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError) as e:
            return f"not readable JSON ({e})"
        if not isinstance(entries, dict) or not all(isinstance(v, dict) for v in entries.values()):
            return "it is not a mapping of entries"
        if _fields(entries) != _fields(json.loads(_bundled(name))):
            return "its fields differ from those this version of the package reads"
        return None if entries else "it has no entries"
    try:
        table = pd.read_csv(io.BytesIO(body), dtype=str, keep_default_na=False)
    except (ValueError, UnicodeDecodeError) as e:
        return f"not a readable CSV ({e})"
    if _header(body) != _header(_bundled(name)):
        return "its columns differ from those this version of the package reads"
    if table.empty:
        return "it has no rows"
    return None


def _source(name: str) -> tuple[bytes, bool]:
    """Return the table in use and whether it is an updated copy."""
    path = data_dir() / name
    if path.is_file() and name in _record():
        body = path.read_bytes()
        if _valid(name, body) is None:
            return body, True
    return _bundled(name), False


def _current(name: str) -> bytes:
    return _source(name)[0]


@contextlib.contextmanager
def open_catalog(name: str) -> Iterator[IO[str]]:
    """Open a reference table as text: the updated copy if there is one, else the shipped one."""
    yield io.StringIO(_current(_check_name(name)).decode("utf-8-sig"))


def read_catalog(name: str) -> pd.DataFrame:
    """Read a reference table (see :data:`CATALOGS`).

    CSV tables are read with every column as text; JSON tables, which map an
    identifier to an entry, give one row per entry with the identifier as
    the index.
    """
    if name.endswith(".json"):
        return pd.DataFrame.from_dict(catalog_entries(name), orient="index")
    with open_catalog(name) as fh:
        return pd.read_csv(fh, dtype=str, keep_default_na=False, na_values=[""])


def catalog_entries(name: str) -> dict[str, Any]:
    """Read a JSON reference table as a mapping from identifier to entry."""
    out: dict[str, Any] = json.loads(_current(_check_name(name)).decode("utf-8-sig"))
    return out


def update_catalogs(names: str | Iterable[str] | None = None, *, ref: str = "main") -> pd.DataFrame:
    """Download the latest reference tables from the package's repository.

    Parameters
    ----------
    names
        Tables to update (by default all of :data:`CATALOGS`).
    ref
        Branch, tag or commit of the repository to take them from. A tag
        such as ``"v1.0.0"`` gives exactly the tables of that release.

    Returns
    -------
    pandas.DataFrame
        One row per table: ``catalog``, ``status`` (``updated``,
        ``unchanged`` or why it was not), ``rows`` and ``sha256``.

    Notes
    -----
    The new tables are in use at once, and stay in use in later sessions until
    :func:`reset_catalogs`.

    """
    chosen = [names] if isinstance(names, str) else list(names or CATALOGS)
    folder = data_dir()
    record = _record()
    rows = []
    for name in map(_check_name, chosen):
        url = f"https://raw.githubusercontent.com/{_REPO}/{ref}/src/{_PACKAGE}/data/{name}"
        res = get(url, delay=0.2)
        if not res.ok:
            rows.append(_failed(name, str(res.error or res.status)))
            continue
        problem = _valid(name, res.body)
        if problem:
            rows.append(_failed(name, problem))
            continue
        digest = hashlib.sha256(res.body).hexdigest()
        n = _rows(name, res.body)
        same = digest == hashlib.sha256(_current(name)).hexdigest()
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / (name + ".part")
        tmp.write_bytes(res.body)
        tmp.replace(folder / name)
        record[name] = {
            "ref": ref,
            "url": url,
            "sha256": digest,
            "retrieved": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        rows.append(
            {"catalog": name, "status": "unchanged" if same else "updated", "rows": n, "sha256": digest}
        )
    if record:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / _RECORD).write_text(json.dumps(record, indent=2), encoding="utf-8")
    _refresh()
    return pd.DataFrame(rows, columns=["catalog", "status", "rows", "sha256"])


def _failed(name: str, why: str) -> dict[str, object]:
    return {"catalog": name, "status": f"not updated: {why}", "rows": None, "sha256": None}


def reset_catalogs(names: str | Iterable[str] | None = None) -> None:
    """Forget updated tables and go back to the copies shipped with the package."""
    chosen = [names] if isinstance(names, str) else list(names or CATALOGS)
    record = _record()
    for name in map(_check_name, chosen):
        (data_dir() / name).unlink(missing_ok=True)
        record.pop(name, None)
    path = data_dir() / _RECORD
    if record:
        path.write_text(json.dumps(record, indent=2), encoding="utf-8")
    else:
        path.unlink(missing_ok=True)
    _refresh()


def catalog_info() -> pd.DataFrame:
    """Say which copy of each reference table is in use.

    Returns one row per table: ``catalog``, ``source`` (``shipped`` or
    ``updated``), ``ref`` and ``retrieved`` (for updated tables), ``rows`` and
    ``sha256``, so a methods section or a data package can state exactly which
    reference data an analysis used.
    """
    record = _record()
    rows = []
    for name in CATALOGS:
        body, updated = _source(name)
        info = record.get(name, {}) if updated else {}
        rows.append(
            {
                "catalog": name,
                "source": "updated" if updated else "shipped",
                "ref": info.get("ref"),
                "retrieved": info.get("retrieved"),
                "rows": _rows(name, body),
                "sha256": hashlib.sha256(body).hexdigest(),
            }
        )
    return pd.DataFrame(rows)
