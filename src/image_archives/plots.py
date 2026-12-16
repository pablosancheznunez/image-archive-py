"""See collections: montages, image plots, palettes, timelines and grids.

Looking at many images at once, ordered by a date or a measure, is often the
quickest way to see what a collection holds and to check what the measures
say. These functions follow the "media visualisation" approach of Lev
Manovich's Cultural Analytics: the images themselves are the marks.

Montages and image plots respect the rights gate of every analysis: images
that are not open are drawn only with a ``legal_basis``, in memory. Keep such
figures for research; publish them only if the images allow it.
"""

from __future__ import annotations

import html
import math
from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from ._util import is_missing
from .images import REUSABLE, image_inputs, read_image
from .table import conform

__all__ = ["image_plot", "montage", "palette_strip", "show_grid", "timeline"]

_BACKGROUND = (250, 250, 248)
_INK = (60, 60, 60)


def _thumbnail(src: str, side: int, square: bool) -> Image.Image:
    arr = (np.clip(read_image(src), 0, 1) * 255).astype(np.uint8)
    im = Image.fromarray(arr)
    if square:
        s = min(im.size)
        left, top = (im.width - s) // 2, (im.height - s) // 2
        return im.crop((left, top, left + s, top + s)).resize((side, side), Image.Resampling.LANCZOS)
    im.thumbnail((side, side), Image.Resampling.LANCZOS)
    return im


def _ordered(x: pd.DataFrame, sort_by: str | None, ascending: bool) -> pd.DataFrame:
    if sort_by is None:
        return x
    if sort_by not in x.columns:
        raise ValueError(
            f"No column {sort_by!r} to sort by; join measures first (for example with analysis_table)."
        )
    return x.sort_values(sort_by, ascending=ascending, na_position="last", kind="stable")


def montage(
    x: pd.DataFrame | Sequence[str],
    *,
    sort_by: str | None = None,
    ascending: bool = True,
    columns: int = 20,
    thumb: int = 96,
    square: bool = True,
    gap: int = 2,
    legal_basis: str | None = None,
) -> Image.Image:
    """Arrange images in a grid, optionally ordered by a column.

    Parameters
    ----------
    x
        An image table (with measures joined, to sort by them), or image files
        or URLs.
    sort_by
        Column to order by, such as ``"date_start"``, ``"brightness"`` or
        ``"colourfulness"``.
    ascending
        Order from low to high.
    columns
        Images per row.
    thumb
        Side of each image, in pixels.
    square
        Crop images to squares (a regular grid); otherwise fit them whole.
    gap
        Pixels between images.
    legal_basis
        Needed to draw images that are not open.

    Returns
    -------
    PIL.Image.Image
        Save it with ``.save("montage.jpg")``.

    """
    items = image_inputs(
        _ordered(x, sort_by, ascending) if isinstance(x, pd.DataFrame) else list(x),
        legal_basis=legal_basis,
        size=max(thumb * 2, 128),
    )
    if not items:
        raise ValueError("No images to draw.")
    columns = max(1, min(columns, len(items)))
    rows = math.ceil(len(items) / columns)
    cell = thumb + gap
    canvas = Image.new("RGB", (columns * cell + gap, rows * cell + gap), _BACKGROUND)
    for k, (_, src) in enumerate(items):
        try:
            im = _thumbnail(src, thumb, square)
        except Exception:  # an unreadable image leaves an empty cell
            continue
        r, c = divmod(k, columns)
        x0 = gap + c * cell + (thumb - im.width) // 2
        y0 = gap + r * cell + (thumb - im.height) // 2
        canvas.paste(im, (x0, y0))
    return canvas


def _ticks(lo: float, hi: float, n: int = 5) -> list[float]:
    if not np.isfinite(lo) or not np.isfinite(hi) or lo == hi:
        return [lo]
    step = 10 ** math.floor(math.log10((hi - lo) / n))
    for m in (1, 2, 5, 10):
        if (hi - lo) / (step * m) <= n:
            step *= m
            break
    start = math.ceil(lo / step) * step
    return [round(v, 10) for v in np.arange(start, hi + step / 2, step)]


def image_plot(
    x: pd.DataFrame,
    x_col: str,
    y_col: str,
    *,
    width: int = 1600,
    height: int = 1000,
    thumb: int = 56,
    margin: int = 70,
    legal_basis: str | None = None,
) -> Image.Image:
    """Draw each image at the position given by two columns (an "image plot").

    For example ``image_plot(study, "date_start", "brightness")`` shows how the
    tone of a collection changes over time, with the images themselves as
    points. Later images are drawn over earlier ones.
    """
    for col in (x_col, y_col):
        if col not in x.columns:
            raise ValueError(f"No column {col!r}; join measures first (for example with analysis_table).")
    d = x.assign(_x=pd.to_numeric(x[x_col], errors="coerce"), _y=pd.to_numeric(x[y_col], errors="coerce"))
    d = d.dropna(subset=["_x", "_y"])
    items = dict(image_inputs(d, legal_basis=legal_basis, size=max(thumb * 2, 128)))
    d = d[d["photo_id"].astype(str).isin(items)]
    if d.empty:
        raise ValueError(f"No images with values of {x_col!r} and {y_col!r} to draw.")
    xlo, xhi, ylo, yhi = d["_x"].min(), d["_x"].max(), d["_y"].min(), d["_y"].max()
    xs = (xhi - xlo) or 1.0
    ys = (yhi - ylo) or 1.0
    canvas = Image.new("RGB", (width, height), _BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    pw, ph = width - 2 * margin - thumb, height - 2 * margin - thumb

    def px(v: float) -> float:
        return margin + thumb / 2 + (v - xlo) / xs * pw

    def py(v: float) -> float:
        return height - margin - thumb / 2 - (v - ylo) / ys * ph

    draw.line([(margin, height - margin), (width - margin, height - margin)], fill=_INK)
    draw.line([(margin, margin), (margin, height - margin)], fill=_INK)
    for t in _ticks(xlo, xhi):
        draw.line([(px(t), height - margin), (px(t), height - margin + 5)], fill=_INK)
        draw.text((px(t) - 12, height - margin + 8), f"{t:g}", fill=_INK, font=font)
    for t in _ticks(ylo, yhi):
        draw.line([(margin - 5, py(t)), (margin, py(t))], fill=_INK)
        draw.text((8, py(t) - 6), f"{t:g}", fill=_INK, font=font)
    draw.text((width // 2 - 30, height - margin + 30), x_col, fill=_INK, font=font)
    draw.text((8, margin - 30), y_col, fill=_INK, font=font)
    for _, r in d.iterrows():
        try:
            im = _thumbnail(items[str(r["photo_id"])], thumb, square=False)
        except Exception:
            continue
        canvas.paste(im, (int(px(r["_x"]) - im.width / 2), int(py(r["_y"]) - im.height / 2)))
    return canvas


def palette_strip(
    features: pd.DataFrame,
    *,
    sort_by: str | None = None,
    ascending: bool = True,
    width: int = 600,
    row: int = 12,
) -> Image.Image:
    """Draw the palette of every image as a horizontal bar of its colours, sized by their share.

    ``features`` is the result of :func:`image_archives.features` (or a table
    joined with it); one row is drawn per image, in the order of ``sort_by``.
    """
    if "palette" not in features.columns:
        raise ValueError("Pass the result of features(), which has the palette columns.")
    d = _ordered(features, sort_by, ascending).dropna(subset=["palette"])
    canvas = Image.new("RGB", (width, max(1, len(d)) * row), _BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    for k, (_, r) in enumerate(d.iterrows()):
        colours = str(r["palette"]).split(";")
        shares = [float(s) for s in str(r.get("palette_share", "")).split(";") if s] or [
            1 / len(colours)
        ] * len(colours)
        total = sum(shares) or 1.0
        x0 = 0.0
        for c, s in zip(colours, shares, strict=False):
            x1 = x0 + width * s / total
            draw.rectangle([int(x0), k * row, int(x1), (k + 1) * row - 1], fill=c)
            x0 = x1
    return canvas


def timeline(table: pd.DataFrame, *, by: str = "process", top: int = 15, ax: Any = None) -> Any:
    """Plot when each category appears: first, middle half and last year, with the number of images.

    ``by`` is a column such as ``"process"``, ``"source"``, ``"photographer"``
    or ``"colour"``. Needs matplotlib (``pip install "image-archives[plot]"``).

    Returns
    -------
    matplotlib.axes.Axes

    """
    try:
        import matplotlib.pyplot as plt
    except ImportError as e:  # pragma: no cover - depends on the installation
        raise ImportError('timeline() needs matplotlib: pip install "image-archives[plot]"') from e
    t = conform(table)
    if by not in t.columns:
        raise ValueError(f"No column {by!r}.")
    year = np.where(t["date_end"].notna(), (t["date_start"] + t["date_end"]) / 2, t["date_start"])
    d = pd.DataFrame({"group": t[by], "year": year}).dropna()
    if d.empty:
        raise ValueError("No dated records to plot.")
    stats = d.groupby("group")["year"].describe(percentiles=[0.25, 0.5, 0.75])
    stats = stats.sort_values("count", ascending=False).head(top).sort_values("50%")
    if ax is None:
        _, ax = plt.subplots(figsize=(9, 0.45 * len(stats) + 1.2))
    ypos = np.arange(len(stats))
    ax.hlines(ypos, stats["min"], stats["max"], color="#9aa5b1", linewidth=1.5)
    ax.hlines(ypos, stats["25%"], stats["75%"], color="#2f6db5", linewidth=6)
    ax.plot(stats["50%"], ypos, "o", color="white", markeredgecolor="#2f6db5", markersize=5)
    ax.set_yticks(ypos, [f"{g}  ({int(n)})" for g, n in zip(stats.index, stats["count"], strict=True)])
    ax.set_xlabel("Year")
    ax.set_title(f"{by.replace('_', ' ').capitalize()} over time: range, middle half and median")
    ax.grid(axis="x", alpha=0.3)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    return ax


def show_grid(
    table: pd.DataFrame,
    *,
    n: int = 60,
    thumb: int = 140,
    caption: Sequence[str] = ("title", "photographer", "date_text"),
    legal_basis: str | None = None,
) -> Any:
    """Show a grid of thumbnails with captions in a Jupyter notebook.

    Thumbnails are loaded by the browser from the archives; images that are
    not open are left out unless a ``legal_basis`` is given. Outside a
    notebook the HTML is returned as a string.
    """
    t = conform(table).head(n)
    cells = []
    for _, r in t.iterrows():
        if r["reuse"] not in REUSABLE and legal_basis is None:
            continue
        src = next((str(r[c]) for c in ("image_thumbnail", "image_url") if not is_missing(r[c])), None)
        if src is None:
            continue
        text = " · ".join(html.escape(str(r[c])) for c in caption if c in r and not is_missing(r[c]))
        link = html.escape(str(r["url"])) if not is_missing(r["url"]) else html.escape(src)
        cells.append(
            f'<figure style="width:{thumb}px;margin:4px;font:11px sans-serif;color:#444">'
            f'<a href="{link}" target="_blank"><img src="{html.escape(src)}" loading="lazy" '
            f'style="width:{thumb}px;height:{thumb}px;object-fit:cover;background:#eee"></a>'
            f'<figcaption style="overflow:hidden;max-height:3.6em">{text}</figcaption></figure>'
        )
    out = f'<div style="display:flex;flex-wrap:wrap">{"".join(cells)}</div>'
    try:
        from IPython.display import HTML
    except ImportError:
        return out
    return HTML(out)
