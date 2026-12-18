"""Connectors to more archives, written by anyone.

A connector is a function that searches one archive and returns rows of the
common schema. Register it in your code with :func:`register_source`, or
publish it as a package that declares an entry point in the group
``image_archive.sources``; it is then found automatically and
:func:`image_archive.search` can use it like a built-in source::

    # pyproject.toml of the package "image-archive-rijks"
    [project.entry-points."image_archive.sources"]
    rijks = "image_archive_rijks:connector"

where ``connector`` is a :class:`Connector`. See the guide *Writing a
connector* for a complete example.
"""

from __future__ import annotations

import inspect
import warnings
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from typing import Any

import pandas as pd

__all__ = ["Connector", "connectors", "get_connector", "register_source"]

ENTRY_POINT_GROUP = "image_archive.sources"
_FORMER_GROUP = "image_archives.sources"  # plugins written for the package under its former name

SearchFunction = Callable[..., "Iterable[Mapping[str, Any]] | pd.DataFrame"]


@dataclass(frozen=True)
class Connector:
    """A searchable archive.

    Attributes
    ----------
    id
        Short name used in ``search(id, ...)`` and in ``photo_id``.
    search
        Function called as ``search(query, max_results=..., object_type=...,
        open_only=..., date_from=..., date_to=..., key=..., delay=...)``; it may
        accept only some of these keyword arguments. It returns rows (mappings
        with columns of the schema, at least ``source_id``) or a DataFrame.
        Use :func:`image_archive.http.get_json` for requests, so that they are
        identified, spaced, cached and testable.
    name
        Name of the archive.
    description
        What the archive holds and how it is searched.
    key_variable
        Environment variable with an API key, if one is needed.
    homepage
        Web page of the archive or its API.
    images, metadata_rights, image_rights
        Short descriptions for :func:`image_archive.sources`.

    """

    id: str
    search: SearchFunction
    name: str = ""
    description: str = ""
    key_variable: str | None = None
    homepage: str | None = None
    images: str = ""
    metadata_rights: str = ""
    image_rights: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def run(self, query: str | None, **options: Any) -> pd.DataFrame:
        """Call the search function with the options it accepts and return a DataFrame of rows."""
        params = inspect.signature(self.search).parameters
        takes_all = any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values())
        used = {k: v for k, v in options.items() if takes_all or k in params}
        out = self.search(query, **used)
        rows = out if isinstance(out, pd.DataFrame) else pd.DataFrame(list(out))
        if len(rows) and "source" not in rows.columns:
            rows["source"] = self.id
        elif len(rows):
            rows["source"] = rows["source"].fillna(self.id)
        return rows


_REGISTRY: dict[str, Connector] = {}
_LOADED_ENTRY_POINTS = False


def register_source(connector: Connector | None = None, /, **kwargs: Any) -> Connector:
    """Make a connector available to :func:`image_archive.search`.

    Pass a :class:`Connector`, or its fields as keyword arguments::

        ia.register_source(id="mymuseum", search=my_search, name="My Museum")

    Registering an ``id`` again replaces the earlier connector; built-in
    sources cannot be replaced.
    """
    from .apis import SOURCES

    c = connector if connector is not None else Connector(**kwargs)
    if not c.id or not c.id.replace("_", "").replace("-", "").isalnum():
        raise ValueError(f"Connector ids are short names of letters, digits, '-' or '_', not {c.id!r}.")
    if c.id in SOURCES:
        raise ValueError(f"{c.id!r} is a built-in source and cannot be replaced.")
    _REGISTRY[c.id] = c
    return c


def _load_entry_points() -> None:
    global _LOADED_ENTRY_POINTS
    if _LOADED_ENTRY_POINTS:
        return
    _LOADED_ENTRY_POINTS = True
    for ep in [*entry_points(group=ENTRY_POINT_GROUP), *entry_points(group=_FORMER_GROUP)]:
        if ep.name in _REGISTRY:
            continue
        try:
            obj = ep.load()
            c = obj if isinstance(obj, Connector) else Connector(id=ep.name, search=obj)
            register_source(c)
        except Exception as e:  # a broken plugin must not break the package
            warnings.warn(f"Could not load the connector {ep.name!r} ({ep.value}): {e}", stacklevel=2)


def get_connector(source: str) -> Connector | None:
    """Return the registered (or installed) connector with this id, if any."""
    _load_entry_points()
    return _REGISTRY.get(source)


def connectors() -> dict[str, Connector]:
    """Return every connector added by registration or by installed packages."""
    _load_entry_points()
    return dict(_REGISTRY)
