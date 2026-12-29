"""Reading images for analysis, in memory and with rights respected.

Images are read from ``image_local`` when there is a local copy; otherwise
from the archive (the IIIF service at the size needed, or the image link)
into memory only: nothing is written to disk. Images that are not open (in
copyright or with unknown rights) are analysed only when the researcher
declares a legal basis, such as the text and data mining exception for
scientific research (EU Directive 2019/790, art. 3).
"""

from __future__ import annotations

import io
import math
import os
import threading
import warnings
from collections import OrderedDict
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from PIL import Image, ImageOps

from . import http
from ._util import is_missing, progress
from .iiif import iiif_image_url

__all__ = ["ImageAccessWarning", "image_inputs", "read_image"]

REUSABLE = frozenset({"open", "attribution", "non_commercial"})

ImageSource = str | os.PathLike[str]
ImagesLike = pd.DataFrame | ImageSource | Sequence[ImageSource]


class ImageAccessWarning(UserWarning):
    """Some images could not be analysed (rights, missing images or read errors)."""


_CACHE: OrderedDict[str, np.ndarray] = OrderedDict()
_CACHE_LOCK = threading.Lock()
_CACHE_SIZE = 40
IMAGE_DELAY = 0.5


def _flat(im: Image.Image) -> Image.Image:
    """Return an image with transparency as it looks on white paper."""
    rgba = im.convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", rgba.size, (255, 255, 255, 255)), rgba).convert("RGB")


def _bits(im: Image.Image) -> int:
    """Return the bits per channel that a TIFF file declares (8 for the other formats)."""
    return int(np.max(np.asarray(getattr(im, "tag_v2", {}).get(258, 8))))


def _white(im: Image.Image, highest: float) -> float:
    """Return the value that means white in a grey image of more than 8 bits.

    Scanners and cameras of 10, 12 or 14 bits often write files of 16. The
    file may say so (``BitsPerSample``, ``MaxSampleValue``); if not, an image
    that never goes above the 12-bit maximum is taken as one of 12 bits, as
    with 16 it would be all but black.
    """
    tags = getattr(im, "tag_v2", {})
    bits, declared = (np.max(tags[t]) if t in tags else 0 for t in (258, 281))
    if 8 < bits < 16:
        return float(2 ** int(bits) - 1)
    for white in (255, 1023, 4095, 16383):
        if highest <= white and (white in (255, 4095) or declared == white):
            return float(white)
    return 65535.0


def _decode(data: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(data)) as opened:
        opened.load()
        im: Image.Image = ImageOps.exif_transpose(opened)  # as the camera was held
        deep = _bits(opened) > 8
        if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
            im = _flat(im)
        elif im.mode in ("I;16", "I;16B", "I;16L", "I"):
            arr16 = np.asarray(im, dtype=np.float64)
            g = np.clip(arr16 / _white(opened, float(np.max(arr16))), 0, 1)
            return np.repeat(g[:, :, None], 3, axis=2)
        elif im.mode != "RGB":
            im = im.convert("RGB")
        arr = np.asarray(im, dtype=np.float64) / 255.0
        if deep and 0 < float(np.max(arr)) <= 15 / 255:  # colour of 12 bits in a file of 16, read as 8
            warnings.warn(
                "A colour image of 12 bits is read with 16 levels per channel; for exact measures, "
                "save it with 8 bits first.",
                stacklevel=3,
            )
            arr = arr * 17.0
    if arr.ndim == 2:
        arr = np.repeat(arr[:, :, None], 3, axis=2)
    return arr


def open_rgb(file: str | os.PathLike[str]) -> Image.Image:
    """Open an image file as :func:`read_image` sees it, for thumbnails and contact sheets."""
    data = Path(file).read_bytes()
    with Image.open(io.BytesIO(data)) as im:
        if im.mode in ("RGB", "L", "CMYK", "YCbCr") and _bits(im) <= 8:
            return ImageOps.exif_transpose(im).convert("RGB")  # the usual case, without the detour
    return Image.fromarray(np.rint(_decode(data) * 255).astype(np.uint8))


def read_image(src: ImageSource) -> np.ndarray:
    """Read an image file or URL into an array of RGB values between 0 and 1.

    URLs are read into memory only. The last decoded images are kept in a
    small in-memory cache so that several analyses of the same image
    download it once.

    Returns
    -------
    numpy.ndarray
        Array of shape ``(height, width, 3)``.

    """
    key = os.fspath(src)
    with _CACHE_LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    data = _get_with_fallbacks(key) if key.startswith(("http://", "https://")) else Path(key).read_bytes()
    img = _decode(data)
    with _CACHE_LOCK:
        _CACHE[key] = img
        while len(_CACHE) > _CACHE_SIZE:
            _CACHE.popitem(last=False)
    return img


def _get_with_fallbacks(url: str) -> bytes:
    """Download an image; if the server refuses it, try the other forms recorded for it."""
    tried = [url, *_FALLBACKS.get(url, [])]
    last: http.ArchiveError | None = None
    for u in tried:
        res = http.get(u, delay=IMAGE_DELAY)
        if res.ok:
            return res.body
        last = http.ArchiveError(f"HTTP {res.status} for {http._redact(u)}" if res.status else f"{res.error}")
        if res.status not in (400, 401, 403, 404, 406, 501):  # only a refused size is worth another form
            break
    assert last is not None
    raise last


def clear_cache() -> None:
    """Forget the images kept in memory."""
    _CACHE.clear()
    _FALLBACKS.clear()


# Other forms of the same image, tried when a server refuses the first one (some IIIF servers,
# such as the Art Institute of Chicago's, only serve a few sizes).
_FALLBACKS: dict[str, list[str]] = {}


def _remote_candidates(r: pd.Series, size: int) -> list[str]:
    out: list[str | None] = []
    svc = r.get("iiif_service")
    if not is_missing(svc):
        out += [iiif_image_url(svc, size=f"!{size},{size}"), iiif_image_url(svc, size=f"{size},")]
    for col in ("image_thumbnail", "image_url"):
        if not is_missing(r.get(col)):
            out.append(str(r[col]))
    if not is_missing(svc) and "artic.edu/iiif" in str(svc):
        out.append(iiif_image_url(svc, size="843,"))  # the size the Art Institute serves to everyone
    return [u for u in dict.fromkeys(out) if u is not None]


def _names(paths: Sequence[str]) -> list[str]:
    """Return the file name of each path, or the whole path when two different ones share a name."""
    names = [Path(p.split("?", 1)[0]).name or p for p in paths]
    paths_of: dict[str, set[str]] = {}
    for n, p in zip(names, paths, strict=True):
        paths_of.setdefault(n, set()).add(p)
    return [n if len(paths_of[n]) == 1 else p for n, p in zip(names, paths, strict=True)]


def image_inputs(x: ImagesLike, *, legal_basis: str | None = None, size: int = 512) -> list[tuple[str, str]]:
    """List the images to analyse as ``(photo_id, source)`` pairs.

    Parameters
    ----------
    x
        An image table, or image files or URLs.
    legal_basis
        Needed to analyse images that are not open.
    size
        Longer side requested from IIIF services.

    """
    if not isinstance(x, pd.DataFrame):
        items = [x] if isinstance(x, (str, os.PathLike)) else list(x)
        paths = [os.fspath(s) for s in items]
        return list(zip(_names(paths), paths, strict=True))
    blocked = none = 0
    out = []
    for _, r in x.iterrows():
        local = r.get("image_local")
        if not is_missing(local) and Path(str(local)).exists():
            out.append((str(r["photo_id"]), str(local)))
            continue
        candidates = _remote_candidates(r, size)
        if not candidates:
            none += 1
            continue
        remote = candidates[0]
        if len(candidates) > 1:
            _FALLBACKS[remote] = candidates[1:]
        if r.get("reuse") not in REUSABLE and legal_basis is None:
            blocked += 1
            continue
        out.append((str(r["photo_id"]), str(remote)))
    if blocked:
        warnings.warn(
            f"{blocked} image(s) are not open and were not analysed; pass legal_basis= (such as "
            "'Text and data mining for scientific research (EU Directive 2019/790, art. 3)') "
            "to analyse them in memory, without keeping copies.",
            ImageAccessWarning,
            stacklevel=3,
        )
    if none:
        warnings.warn(f"{none} record(s) have no image to analyse.", ImageAccessWarning, stacklevel=3)
    return out


def measure_rows(
    x: ImagesLike,
    fun: Callable[[str], dict[str, Any]],
    *,
    legal_basis: str | None = None,
    size: int = 512,
    keep_file: bool = False,
) -> pd.DataFrame:
    """Apply ``fun`` to every image and gather one row per image, in the order of the input.

    Images are processed by :func:`~image_archive.http.configure`'s
    ``workers`` at a time.
    """
    inputs = image_inputs(x, legal_basis=legal_basis, size=size)

    def run(item: tuple[str, str]) -> tuple[str, str, dict[str, Any] | None, str | None]:
        pid, src = item
        try:
            return pid, src, fun(src), None
        except Exception as e:  # an unreadable image must not stop a large analysis
            return pid, src, None, f"{pid} ({type(e).__name__}: {e})"

    workers = min(http._settings.workers, max(1, len(inputs)))
    if workers > 1:
        with ThreadPoolExecutor(workers) as pool:
            results = list(progress(pool.map(run, inputs), total=len(inputs), desc="images"))
    else:
        results = [run(i) for i in progress(inputs, total=len(inputs), desc="images")]
    rows = []
    failed: list[str] = []
    for pid, src, res, err in results:
        if res is None:
            failed.append(err or pid)
            continue
        row: dict[str, Any] = {"photo_id": pid}
        if keep_file:
            row["file"] = src
        row.update(res)
        rows.append(row)
    if failed:
        shown = "; ".join(failed[:5]) + (" ..." if len(failed) > 5 else "")
        warnings.warn(f"{len(failed)} image(s) could not be read: {shown}", ImageAccessWarning, stacklevel=3)
    if not rows:
        return pd.DataFrame({"photo_id": pd.Series(dtype="object")})
    return pd.DataFrame(rows)


# Image arithmetic shared by the measures, written to give the same results as
# the R implementation used in validation/.


def reduce(img: np.ndarray, max_side: int) -> np.ndarray:
    """Reduce an image by area averaging so its longer side is at most ``max_side``."""
    h, w = img.shape[:2]
    f = max(1, math.ceil(max(h, w) / max_side))
    if f == 1:
        return img
    h2, w2 = h // f, w // f
    a = img[: h2 * f, : w2 * f].reshape(h2, f, w2, f, img.shape[2])
    return a.mean(axis=(1, 3))


def conv3(m: np.ndarray, k: np.ndarray | Sequence[Sequence[float]]) -> np.ndarray:
    """Correlate a matrix with a 3 x 3 kernel, replicating the edges."""
    k = np.asarray(k, dtype=np.float64)
    h, w = m.shape
    p = np.pad(m, 1, mode="edge")
    out = np.zeros((h, w))
    for i in range(3):
        for j in range(3):
            if k[i, j] != 0:
                out += k[i, j] * p[i : i + h, j : j + w]
    return out


def luminance(img: np.ndarray) -> np.ndarray:
    """Relative luminance (Rec. 709 weights) of an RGB image."""
    return 0.2126 * img[:, :, 0] + 0.7152 * img[:, :, 1] + 0.0722 * img[:, :, 2]


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """Convert sRGB values (``n x 3``, 0-1) to CIELAB (D65)."""
    rgb = np.asarray(rgb, dtype=np.float64)
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    m = np.array(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ]
    )
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.column_stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])])


def pixels(img: np.ndarray, limit: int | None = 20000) -> np.ndarray:
    """Pixels as an ``n x 3`` array in column-major order, evenly subsampled to ``limit``."""
    px = np.column_stack([img[:, :, c].ravel(order="F") for c in range(3)])
    if limit is not None and len(px) > limit:
        idx = np.round(np.linspace(1, len(px), limit)).astype(int) - 1
        px = px[idx]
    return px


def iter_sources(x: Iterable[ImageSource]) -> list[str]:
    """Return the sources as strings."""
    return [os.fspath(s) for s in x]
