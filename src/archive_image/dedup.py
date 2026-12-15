"""Finding the same image across archives with a perceptual hash.

The hash is the 64-bit difference hash of photoarchive: the image is reduced,
averaged on an 8 x 9 grid and each cell compared with its right neighbour. It
is computed in all eight orientations, so the same image is found even when
another copy is rotated or mirrored, slightly recropped, rescaled or saved at
another quality. Hashes are identical to those of the R package, so the same
image can be matched across analyses made in either language.

Images of the same kind (dark portraits, landscapes with a bright sky) can
have close hashes without being the same picture. Each pair found is
therefore also compared pixel by pixel, at 32 x 32 and in the orientation
the hash found: ``similarity`` is the correlation of the two images.
``verify=True`` keeps only pairs above ``min_similarity``; see the
validation page for how these defaults were chosen.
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


def _orient(y: np.ndarray) -> dict[str, np.ndarray]:
    mirror = y[:, ::-1]
    return {
        "original": y,
        "rot90": _rot90(y),
        "rot180": y[::-1, ::-1],
        "rot270": _rot90(_rot90(_rot90(y))),
        "mirror": mirror,
        "mirror_rot90": _rot90(mirror),
        "flip": y[::-1, :],
        "mirror_rot270": _rot90(_rot90(_rot90(mirror))),
    }


def _small(y: np.ndarray, n: int = 32) -> np.ndarray:
    """Average a luminance matrix on an n x n grid."""
    h, w = y.shape
    rb, cb = _cut(h, n), _cut(w, n)
    s = np.zeros((n, n))
    np.add.at(s, (rb[:, None], cb[None, :]), y)
    counts = np.zeros((n, n))
    np.add.at(counts, (rb[:, None], cb[None, :]), 1)
    return (s / np.maximum(counts, 1)).astype(np.float32)


def _similarity(a: np.ndarray, b: np.ndarray) -> float:
    a = a.ravel() - a.mean()
    b = b.ravel() - b.mean()
    den = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return round(float((a * b).sum()) / den, 4) if den > 0 else 0.0


def dhash_all(src: str) -> dict[str, np.ndarray]:
    """Hash an image in its eight orientations."""
    y = luminance(reduce(read_image(src), 128))
    return {k: dhash(v) for k, v in _orient(y).items()}


def hash_hex(bits: np.ndarray) -> str:
    """Write a 64-bit hash as 16 hexadecimal digits."""
    value = 0
    for b in bits:
        value = (value << 1) | int(bool(b))
    return f"{value:016x}"


def _popcount(x: np.ndarray) -> np.ndarray:
    """Count the bits set in an array of unsigned 64-bit integers."""
    if hasattr(np, "bitwise_count"):
        return np.bitwise_count(x).astype(np.int64)
    table = np.array([bin(i).count("1") for i in range(256)], dtype=np.int64)
    return table[x[..., None].view(np.uint8)].sum(axis=-1)  # pragma: no cover


def _pack(bits: np.ndarray) -> np.ndarray:
    """Pack boolean hashes (..., 64) into unsigned 64-bit integers."""
    weights = (np.uint64(1) << np.arange(63, -1, -1, dtype=np.uint64)).astype(np.uint64)
    return (bits.astype(np.uint64) * weights).sum(axis=-1, dtype=np.uint64)


def _trim(y: np.ndarray, tol: float = 0.02) -> np.ndarray:
    """Remove uniform margins (mounts, scanner borders), up to a quarter of each side."""
    h, w = y.shape
    top, bottom, left, right = 0, h, 0, w
    while top < h // 4 and y[top, :].std() < tol:
        top += 1
    while bottom > h - h // 4 and y[bottom - 1, :].std() < tol:
        bottom -= 1
    while left < w // 4 and y[:, left].std() < tol:
        left += 1
    while right > w - w // 4 and y[:, right - 1].std() < tol:
        right -= 1
    return y[top:bottom, left:right]


def _centre(y: np.ndarray, scale: float) -> np.ndarray:
    if scale >= 1:
        return y
    h, w = y.shape
    dh, dw = round(h * (1 - scale) / 2), round(w * (1 - scale) / 2)
    return y[dh : h - dh, dw : w - dw]


ROBUST_SCALES = (1.0, 0.9, 0.8)


def duplicates(
    x: ImagesLike,
    *,
    threshold: int = 8,
    verify: bool = False,
    min_similarity: float = 0.9,
    robust: bool = False,
    legal_basis: str | None = None,
) -> pd.DataFrame:
    """Find the same image published by different archives (or twice in one).

    Parameters
    ----------
    x
        An image table, or image files or URLs.
    threshold
        Maximum number of differing bits (of 64) for two images to be
        considered the same.
    verify
        Keep only pairs whose images, aligned, correlate at least
        ``min_similarity``. Recommended: it removes most pairs of different
        images that happen to have close hashes.
    min_similarity
        Threshold for ``verify``.
    robust
        Also find copies that are cropped or framed by a margin: each image
        is compared as it is, without its uniform margins, and at centre
        crops of 90% and 80%. Slower (16 times more comparisons). Use it
        with ``verify=True``: ``duplicates(x, robust=True, verify=True)``
        gave the best balance in the validation (84% of altered copies
        found, 6 false pairs per million, against 69% and 1,344 with the
        defaults).
    legal_basis
        Needed to analyse, in memory, images that are not open.

    Returns
    -------
    pandas.DataFrame
        Pairs with ``photo_id_a``, ``photo_id_b``, ``distance`` (bits),
        ``transform`` (how the second image is oriented relative to the
        first) and ``similarity`` (correlation of the aligned images, from -1
        to 1).

    Notes
    -----
    With the defaults the pairs are those of ``pa_duplicates()`` in the R
    package photoarchive. The validation page reports how many altered copies
    each setting finds and how many false pairs it gives.

    Examples
    --------
    >>> import archive_image as aimg
    >>> aimg.duplicates(aimg.example()).columns.tolist()
    ['photo_id_a', 'photo_id_b', 'distance', 'transform', 'similarity']

    """
    cols = ["photo_id_a", "photo_id_b", "distance", "transform", "similarity"]
    n_variants = 1 + len(ROBUST_SCALES) if robust else 1
    inputs = image_inputs(x, legal_basis=legal_basis, size=256)
    ids: list[str] = []
    hashes: list[np.ndarray] = []  # per image: (scales * 8,) packed hashes
    smalls: list[list[np.ndarray]] = []  # per image and scale: 32 x 32 luminance
    for pid, src in inputs:
        try:
            y = luminance(reduce(read_image(src), 128))
        except Exception:  # unreadable images are skipped, as in every analysis
            continue
        # The image itself, then (robust) without margins and at centre crops.
        variants = [y]
        if robust:
            trimmed = _trim(y)
            variants += [_centre(trimmed, sc) for sc in ROBUST_SCALES]
        hs, sm = [], []
        for ys in variants:
            forms = _orient(ys)
            hs.append(np.stack([dhash(forms[t]) for t in TRANSFORMS]))
            sm.append(_small(ys))
        ids.append(pid)
        hashes.append(_pack(np.concatenate(hs)))
        smalls.append(sm)
    rows = []
    n_forms = len(TRANSFORMS)
    if ids:
        allh = np.stack(hashes)  # (n, scales * 8)
        for i in range(len(ids) - 1):
            queries = allh[i, ::n_forms]  # the original orientation of each variant
            rest = allh[i + 1 :]
            d = _popcount(rest[:, None, :] ^ queries[None, :, None])  # (m, variants, variants * 8)
            flat = d.reshape(len(rest), -1)
            best = flat.argmin(axis=1)
            dist = flat[np.arange(len(rest)), best]
            for m in np.nonzero(dist <= threshold)[0]:
                j = i + 1 + int(m)
                # Alignments within the threshold, closest first; the pair keeps the most similar.
                close = np.argsort(flat[m], kind="stable")[: 1 if n_variants == 1 else 6]
                best_sim, best_k = -2.0, 0
                for c in close:
                    if flat[m, c] > threshold:
                        break
                    si, rest_k = divmod(int(c), n_variants * n_forms)
                    sj, k = divmod(rest_k, n_forms)
                    sim = _similarity(smalls[i][si], _orient(smalls[j][sj])[TRANSFORMS[k]])
                    if sim > best_sim:
                        best_sim, best_k = sim, k
                if verify and best_sim < min_similarity:
                    continue
                rows.append((ids[i], ids[j], int(dist[m]), TRANSFORMS[best_k], best_sim))
    out = pd.DataFrame(rows, columns=cols)
    out["distance"] = out["distance"].astype("int64")
    out["similarity"] = out["similarity"].astype("float64")
    return out
