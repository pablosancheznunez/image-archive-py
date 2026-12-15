"""Finding the same image across archives with a perceptual hash.

The hash is the 64-bit difference hash of photoarchive: the image is reduced,
averaged on an 8 x 9 grid and each cell compared with its right neighbour. It
is computed in all eight orientations, so the same image is found even when
another copy is rotated or mirrored, slightly recropped, rescaled or saved at
another quality. Hashes are identical to those of the R package, so the same
image can be matched across analyses made in either language.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .images import ImagesLike, image_inputs, luminance, read_image, reduce

__all__ = ["TRANSFORMS", "dhash", "dhash_all", "duplicates", "hash_hex"]

TRANSFORMS = ("original", "rot90", "rot180", "rot270", "mirror", "mirror_rot90", "flip", "mirror_rot270")


def _cut(n: int, k: int) -> np.ndarray:
    """Group indices 1..n into k equal intervals, as R's ``cut(seq_len(n), k)``."""
    x = np.arange(1, n + 1, dtype=float)
    lo, hi = 1.0, float(n)
    dx = hi - lo
    if dx == 0:
        dx = abs(lo)
        breaks = np.linspace(lo - dx / 1000, hi + dx / 1000, k + 1)
    else:
        breaks = np.linspace(lo, hi, k + 1)
        breaks[0], breaks[-1] = lo - dx / 1000, hi + dx / 1000
    # Right-closed intervals (a, b].
    return np.searchsorted(breaks, x, side="left") - 1


def dhash(y: np.ndarray) -> np.ndarray:
    """Return the 64-bit difference hash of a luminance matrix as a boolean vector."""
    h, w = y.shape
    rb, cb = _cut(h, 8), _cut(w, 9)
    m = np.zeros((8, 9))
    np.add.at(m, (rb[:, None], cb[None, :]), y)
    return (m[:, 1:] > m[:, :-1]).ravel(order="F")


def _rot90(m: np.ndarray) -> np.ndarray:
    # R: t(m[nrow(m):1, ]) -- a quarter turn clockwise.
    return m[::-1, :].T


def dhash_all(src: str) -> dict[str, np.ndarray]:
    """Hash an image in its eight orientations."""
    y = luminance(reduce(read_image(src), 128))
    mirror = y[:, ::-1]
    forms = {
        "original": y,
        "rot90": _rot90(y),
        "rot180": y[::-1, ::-1],
        "rot270": _rot90(_rot90(_rot90(y))),
        "mirror": mirror,
        "mirror_rot90": _rot90(mirror),
        "flip": y[::-1, :],
        "mirror_rot270": _rot90(_rot90(_rot90(mirror))),
    }
    return {k: dhash(v) for k, v in forms.items()}


def hash_hex(bits: np.ndarray) -> str:
    """Write a 64-bit hash as 16 hexadecimal digits."""
    value = 0
    for b in bits:
        value = (value << 1) | int(bool(b))
    return f"{value:016x}"


def duplicates(x: ImagesLike, *, threshold: int = 8, legal_basis: str | None = None) -> pd.DataFrame:
    """Find the same image published by different archives (or twice in one).

    Parameters
    ----------
    x
        An image table, or image files or URLs.
    threshold
        Maximum number of differing bits (of 64) for two images to be
        considered the same.
    legal_basis
        Needed to analyse, in memory, images that are not open.

    Returns
    -------
    pandas.DataFrame
        Pairs with ``photo_id_a``, ``photo_id_b``, ``distance`` (bits) and
        ``transform`` (how the second image is oriented relative to the first).

    Examples
    --------
    >>> import archive_image as aimg
    >>> aimg.duplicates(aimg.example()).columns.tolist()
    ['photo_id_a', 'photo_id_b', 'distance', 'transform']

    """
    cols = ["photo_id_a", "photo_id_b", "distance", "transform"]
    inputs = image_inputs(x, legal_basis=legal_basis, size=256)
    ids: list[str] = []
    stacks: list[np.ndarray] = []
    for pid, src in inputs:
        try:
            hs = dhash_all(src)
        except Exception:  # unreadable images are skipped, as in every analysis
            continue
        ids.append(pid)
        stacks.append(np.stack([hs[t] for t in TRANSFORMS]))
    rows = []
    for i in range(len(ids)):
        original = stacks[i][0]
        for j in range(i + 1, len(ids)):
            d = (stacks[j] != original).sum(axis=1)
            k = int(np.argmin(d))
            if d[k] <= threshold:
                rows.append((ids[i], ids[j], int(d[k]), TRANSFORMS[k]))
    out = pd.DataFrame(rows, columns=cols)
    out["distance"] = out["distance"].astype("int64")
    return out
