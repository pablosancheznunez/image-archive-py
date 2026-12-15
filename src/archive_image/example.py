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
    >>> import archive_image as aimg
    >>> ex = aimg.example()
    >>> len(ex), ex.source.nunique()
    (20, 3)

    """
    folder = resources.files("archive_image.data").joinpath("example")
    with folder.joinpath("photos.csv").open("r", encoding="utf-8") as fh:
        df = pd.read_csv(fh, dtype=str, keep_default_na=False, na_values=[""])
    df["image_local"] = [str(folder.joinpath(f)) for f in df["image_local"]]
    return conform(df)


def sources() -> pd.DataFrame:
    """Return the archives archive-image can read, how, and on what terms.

    Columns: ``id``, ``name``, ``modes`` (``api``, ``iiif``, ``oai`` or
    ``local``), ``key`` and ``key_variable`` (API keys), ``images``,
    ``metadata_rights``, ``image_rights``, ``status``, ``verified`` (date of
    the last check) and ``notes``.
    """
    with resources.files("archive_image.data").joinpath("sources.csv").open("r", encoding="utf-8") as fh:
        return pd.read_csv(fh, dtype=str, keep_default_na=False, na_values=[""])
