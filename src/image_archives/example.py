"""Example images and the table of supported sources."""

from __future__ import annotations

from importlib import resources

import pandas as pd

from .table import conform

__all__ = ["example", "sources"]


def example() -> pd.DataFrame:
    """Return a small table of public-domain photographs, with local images.

    Twenty photographs released under CC0 by The Metropolitan Museum of Art,
    the Art Institute of Chicago and the Cleveland Museum of Art, from the
    daguerreotype to the gelatin silver print, with images reduced to 240
    pixels. It lets every example run without the network. It is the same set
    as ``pa_example()`` in the R package *photoarchive*.

    Examples
    --------
    >>> import image_archives as ia
    >>> ex = ia.example()
    >>> len(ex), ex.source.nunique()
    (20, 3)

    """
    folder = resources.files("image_archives.data").joinpath("example")
    with folder.joinpath("photos.csv").open("r", encoding="utf-8") as fh:
        df = pd.read_csv(fh, dtype=str, keep_default_na=False, na_values=[""])
    df["image_local"] = [str(folder.joinpath(f)) for f in df["image_local"]]
    return conform(df)


def sources() -> pd.DataFrame:
    """Return the archives image-archives can read, how, and on what terms.

    Columns: ``id``, ``name``, ``modes`` (``api``, ``iiif``, ``oai`` or
    ``local``), ``key`` and ``key_variable`` (API keys), ``images``,
    ``metadata_rights``, ``image_rights``, ``status``, ``verified`` (date of
    the last check) and ``notes``. Connectors added by registration or by
    installed packages are listed after the built-in sources, with
    ``status`` set to ``"plugin"``.
    """
    from .plugins import connectors

    with resources.files("image_archives.data").joinpath("sources.csv").open("r", encoding="utf-8") as fh:
        out = pd.read_csv(fh, dtype=str, keep_default_na=False, na_values=[""])
    extra = [
        {
            "id": c.id,
            "name": c.name or c.id,
            "modes": "api",
            "key": "yes" if c.key_variable else "no",
            "key_variable": c.key_variable,
            "images": c.images or None,
            "metadata_rights": c.metadata_rights or None,
            "image_rights": c.image_rights or None,
            "status": "plugin",
            "notes": c.description or None,
        }
        for c in connectors().values()
    ]
    return pd.concat([out, pd.DataFrame(extra, columns=out.columns)], ignore_index=True) if extra else out
