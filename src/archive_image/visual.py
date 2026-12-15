"""Visual features, quality control, visual communication and photographic technique.

Every function takes an image table (or image files or URLs) and returns one
row per image with ``photo_id``. The measures, their names and their
algorithms are those of the R package *photoarchive*, so results can be
compared across the two packages. Features describe images; they do not judge
them, and they depend on how each archive digitised its objects.
"""

from __future__ import annotations

import io
import math
import warnings
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd
from PIL import Image

from .images import ImagesLike, conv3, luminance, measure_rows, pixels, read_image, reduce, srgb_to_lab

__all__ = [
    "features",
    "photo",
    "photo_dof",
    "photo_tone",
    "qc",
    "qc_exposure",
    "qc_focus",
    "qc_metadata",
    "vis",
    "vis_balance",
    "vis_clutter",
    "vis_harmony",
    "vis_saliency",
]

LAPLACE = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=float)
SOBEL_X = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=float)
SOBEL_Y = np.array([[-1, -2, -1], [0, 0, 0], [1, 2, 1]], dtype=float)


def _sd(x: np.ndarray) -> float:
    return float(np.std(x, ddof=1)) if x.size > 1 else float("nan")


def _var(x: np.ndarray) -> float:
    return float(np.var(x, ddof=1)) if x.size > 1 else float("nan")


def _r(x: float | None, digits: int) -> float | None:
    if x is None or not np.isfinite(x):
        return None
    return round(float(x), digits)


def _grid(h: int, w: int) -> tuple[np.ndarray, np.ndarray]:
    xs = np.tile((np.arange(1, w + 1) - 0.5) / w, (h, 1))
    ys = np.tile(((np.arange(1, h + 1) - 0.5) / h)[:, None], (1, w))
    return xs, ys


def _visual_weight(y: np.ndarray) -> np.ndarray:
    gx, gy = conv3(y, SOBEL_X), conv3(y, SOBEL_Y)
    grad = np.sqrt(gx**2 + gy**2)
    dev = np.abs(y - y.mean())
    return grad / max(grad.max(), 1e-9) + dev / max(dev.max(), 1e-9)


def _hex(rgb: np.ndarray) -> list[str]:
    # As R's grDevices::rgb(): scale to 0-255 and round half up.
    v = np.clip(np.floor(np.asarray(rgb) * 255 + 0.5), 0, 255).astype(int)
    return ["#{:02X}{:02X}{:02X}".format(*row) for row in v]


def palette_kmeans(img: np.ndarray, k: int, iterations: int = 30) -> tuple[list[str], np.ndarray]:
    """Return the ``k`` main colours of an image (hex) and their shares.

    k-means on the pixels, started from evenly spaced luminance quantiles so
    that results are reproducible without a random seed.
    """
    px = pixels(img)
    lum = px @ np.array([0.2126, 0.7152, 0.0722])
    order = np.argsort(lum, kind="stable")
    k = min(k, len(np.unique(np.round(px, 2), axis=0)))
    idx = np.round(np.linspace(1, len(order), k + 2)).astype(int)[1:-1] - 1
    centers = np.unique(np.round(px[order[idx]], 3), axis=0) if k > 0 else np.empty((0, 3))
    if len(centers) < 2:
        m = px.mean(axis=0, keepdims=True)
        return _hex(m), np.array([1.0])
    labels = np.zeros(len(px), dtype=int)
    for _ in range(iterations):
        d = ((px[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        new = d.argmin(axis=1)
        if _ > 0 and np.array_equal(new, labels):
            break
        labels = new
        for c in range(len(centers)):
            members = px[labels == c]
            if len(members):
                centers[c] = members.mean(axis=0)
    share = np.bincount(labels, minlength=len(centers)) / len(labels)
    keep = share > 0
    centers, share = centers[keep], share[keep]
    o = np.argsort(-share, kind="stable")
    return _hex(np.clip(centers[o], 0, 1)), share[o]


def _image_features(src: str, max_side: int, n_palette: int) -> dict[str, Any]:
    full = read_image(src)
    img = reduce(full, max_side)
    r, g, b = img[:, :, 0], img[:, :, 1], img[:, :, 2]
    h, w = r.shape
    y = luminance(img)
    mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    chroma = mx - mn
    sat = np.where(mx > 0, chroma / np.where(mx > 0, mx, 1), 0)
    rg = (r - g) * 255
    yb = (0.5 * (r + g) - b) * 255
    colourfulness = math.sqrt(_sd(rg) ** 2 + _sd(yb) ** 2) + 0.3 * math.sqrt(rg.mean() ** 2 + yb.mean() ** 2)
    hue = np.arctan2(math.sqrt(3) * (g - b), 2 * r - g - b)
    wsum = chroma.sum()
    cx, cy = (chroma * np.cos(hue)).sum(), (chroma * np.sin(hue)).sum()
    hue_conc = math.sqrt(cx**2 + cy**2) / wsum if wsum > 0 else 0.0
    dom_hue = (math.degrees(math.atan2(cy, cx)) % 360) if wsum > 0 else None
    if chroma.mean() < 0.02:
        mode = "bw"
    elif colourfulness < 20 and hue_conc > 0.75:
        mode = "toned"
    else:
        mode = "colour"
    lap = conv3(y, LAPLACE)
    gx, gy = conv3(y, SOBEL_X), conv3(y, SOBEL_Y)
    grad = np.sqrt(gx**2 + gy**2)
    hist = (
        np.bincount(np.minimum(64, 1 + np.floor(y * 64).astype(int)).ravel() - 1, minlength=64)[:64] / y.size
    )
    nz = hist[hist > 0]
    entropy = float(-(nz * np.log2(nz)).sum())
    weight = _visual_weight(y)
    xs, ys = _grid(h, w)
    centre_x = float((weight * xs).sum() / weight.sum())
    centre_y = float((weight * ys).sum() / weight.sum())
    thirds = [(tx, ty) for ty in (1 / 3, 2 / 3) for tx in (1 / 3, 2 / 3)]
    thirds_distance = min(math.hypot(tx - centre_x, ty - centre_y) for tx, ty in thirds)
    sym_lr = 1 - float(np.abs(y - y[:, ::-1]).mean())
    sym_tb = 1 - float(np.abs(y - y[::-1, :]).mean())
    bh, bw = max(1, h // 16), max(1, w // 16)
    blocks = [
        _sd(y[i : i + bh, j : j + bw].ravel())
        for i in range(0, h - bh + 1, bh)
        for j in range(0, w - bw + 1, bw)
    ]
    valid = [s for s in blocks if np.isfinite(s)]
    negative = 100 * float(np.mean([s < 0.02 for s in valid])) if valid else float("nan")
    buf = io.BytesIO()
    Image.fromarray(np.clip(np.round(img * 255), 0, 255).astype(np.uint8)).save(buf, "JPEG", quality=75)
    hexes, shares = palette_kmeans(img, n_palette)
    q5, q95 = np.quantile(y, [0.05, 0.95])
    fh, fw = full.shape[:2]
    orientation = "landscape" if fw > fh * 1.05 else "portrait" if fh > fw * 1.05 else "square"
    return {
        "width_px": fw,
        "height_px": fh,
        "aspect": _r(fw / fh, 3),
        "orientation": orientation,
        "brightness": _r(y.mean(), 4),
        "contrast": _r(_sd(y.ravel()), 4),
        "dynamic_range": _r(q95 - q5, 4),
        "shadows_pct": _r(100 * (y < 0.1).mean(), 2),
        "highlights_pct": _r(100 * (y > 0.9).mean(), 2),
        "colour_mode": mode,
        "saturation": _r(sat.mean(), 4),
        "colourfulness": _r(colourfulness, 2),
        "hue": _r(dom_hue, 1) if dom_hue is not None else None,
        "warmth": _r((r - b).mean(), 4),
        "palette": ";".join(hexes),
        "palette_share": ";".join(f"{round(float(s), 3):g}" for s in shares),
        "sharpness": _r(_var(lap.ravel()) * 1000, 3),
        "edge_density": _r(100 * (grad > 0.25).mean(), 2),
        "entropy": _r(entropy, 3),
        "centre_x": _r(centre_x, 3),
        "centre_y": _r(centre_y, 3),
        "thirds_distance": _r(thirds_distance, 3),
        "symmetry_lr": _r(sym_lr, 4),
        "symmetry_tb": _r(sym_tb, 4),
        "negative_space_pct": _r(negative, 2),
        "complexity": _r(buf.tell() / (h * w), 4),
    }


def features(
    x: ImagesLike, *, max_side: int = 256, palette: int = 5, legal_basis: str | None = None
) -> pd.DataFrame:
    """Compute descriptive visual features of each image.

    Features are computed on a copy reduced so that its longer side has
    ``max_side`` pixels, so they are comparable across archives that publish
    images at different sizes.

    ============  =========================================================
    Group         Features
    ============  =========================================================
    Size          ``width_px``, ``height_px`` (of the file), ``aspect``,
                  ``orientation``
    Light         ``brightness`` (mean luminance, 0-1), ``contrast``,
                  ``dynamic_range``, ``shadows_pct``, ``highlights_pct``
    Colour        ``colour_mode`` (``bw``, ``toned`` or ``colour``),
                  ``saturation``, ``colourfulness`` (Hasler and
                  Suesstrunk, 2003), ``hue``, ``warmth``
    Palette       ``palette`` (hex colours) and ``palette_share``, by k-means
    Texture       ``sharpness`` (variance of the Laplacian),
                  ``edge_density``, ``entropy`` (bits)
    Composition   ``centre_x``, ``centre_y`` (visual centre of mass),
                  ``thirds_distance``, ``symmetry_lr``, ``symmetry_tb``,
                  ``negative_space_pct``
    Complexity    ``complexity`` (JPEG bytes per pixel)
    ============  =========================================================

    Parameters
    ----------
    x
        An image table, or image files or URLs.
    max_side
        Longer side, in pixels, of the reduced copy.
    palette
        Number of colours in the palette.
    legal_basis
        Needed to analyse, in memory, images that are not open.

    Examples
    --------
    >>> import archive_image as aimg
    >>> f = aimg.features(aimg.example())
    >>> sorted(f.colour_mode.unique())
    ['bw', 'colour', 'toned']

    """
    return measure_rows(
        x,
        lambda s: _image_features(s, max_side, palette),
        legal_basis=legal_basis,
        size=max(512, max_side),
        keep_file=True,
    )


# Quality control -----------------------------------------------------------------


def _directional(a: int, b: int) -> np.ndarray:
    # Positions numbered column by column, as in R: 1 2 3 down the first column.
    m = np.zeros(9)
    m[a - 1], m[b - 1] = -1, 1
    return m.reshape(3, 3, order="F")


_DIRECTIONS = [_directional(4, 6), _directional(2, 8), _directional(1, 9), _directional(3, 7)]


def qc_focus(x: ImagesLike, *, blur_ratio: float = 0.25, legal_basis: str | None = None) -> pd.DataFrame:
    """Measure sharpness and flag blurred images, relative to the set.

    Blur is judged relative to the set because absolute sharpness depends on
    the subject, the process and the digitisation. ``qc_blur`` flags images
    whose focus is below ``blur_ratio`` times the median; ``qc_motion`` flags
    probable motion blur (strongly directional gradients in a soft image).
    """

    def f(src: str) -> dict[str, Any]:
        y = luminance(reduce(read_image(src), 512))
        lap = conv3(y, LAPLACE)
        gx, gy = conv3(y, SOBEL_X), conv3(y, SOBEL_Y)
        energy = [float((conv3(y, k) ** 2).mean()) for k in _DIRECTIONS]
        return {
            "qc_focus": _r(_var(lap.ravel()) * 1000, 3),
            "qc_tenengrad": _r(float((gx**2 + gy**2).mean()) * 1000, 3),
            "qc_motion_ratio": _r(max(energy) / max(min(energy), 1e-9), 2),
        }

    out = measure_rows(x, f, legal_basis=legal_basis)
    if not len(out):
        return out
    med = float(out["qc_focus"].median())
    out["qc_blur"] = out["qc_focus"] < blur_ratio * med
    out["qc_motion"] = (out["qc_motion_ratio"] > 3) & (out["qc_focus"] < med)
    return out


def qc_exposure(
    x: ImagesLike, *, clip_threshold: float = 2.0, legal_basis: str | None = None
) -> pd.DataFrame:
    """Measure clipped shadows and highlights and flag under- or overexposure."""

    def f(src: str) -> dict[str, Any]:
        img = reduce(read_image(src), 512)
        y = luminance(img)
        ch = [100 * float(((img[:, :, k] <= 1 / 255) | (img[:, :, k] >= 254 / 255)).mean()) for k in range(3)]
        low = 100 * float((y <= 1 / 255).mean())
        high = 100 * float((y >= 254 / 255).mean())
        return {
            "qc_clip_low_pct": _r(low, 3),
            "qc_clip_high_pct": _r(high, 3),
            "qc_clip_channel_pct": _r(max(ch), 3),
            "qc_underexposed": low > clip_threshold,
            "qc_overexposed": high > clip_threshold,
        }

    return measure_rows(x, f, legal_basis=legal_basis)


def qc(
    x: ImagesLike, *, blur_ratio: float = 0.25, clip_threshold: float = 2.0, legal_basis: str | None = None
) -> pd.DataFrame:
    """Quality control of digitised images: focus and exposure.

    These checks help to find images to look at; they do not replace a
    technical assessment against a standard such as FADGI or ISO 19264-1,
    which needs a colour target measured with its reference values.
    """
    return _combine(
        lambda: qc_focus(x, blur_ratio=blur_ratio, legal_basis=legal_basis),
        lambda: qc_exposure(x, clip_threshold=clip_threshold, legal_basis=legal_basis),
    )


def _combine(*parts: Callable[[], pd.DataFrame]) -> pd.DataFrame:
    """Join several tables of measures, giving each distinct warning of the parts only once."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        tables = [part() for part in parts]
    seen: set[tuple[type[Warning], str]] = set()
    for w in caught:
        key = (w.category, str(w.message))
        if key not in seen:
            seen.add(key)
            warnings.warn(w.message, stacklevel=3)
    out = tables[0]
    for t in tables[1:]:
        out = out.merge(t, on="photo_id", how="inner", sort=False)
    return out


DUBLIN_CORE = {
    "title": "title", "creator": "photographer", "subject": "subjects", "description": "description",
    "publisher": "institution", "contributor": "agency", "date": "date_text", "type": "format",
    "format": "medium", "identifier": "url", "source": "collection", "language": "language",
    "relation": "iiif_manifest", "coverage": "place_text", "rights": "rights_text",
}  # fmt: skip


def qc_metadata(table: pd.DataFrame) -> pd.DataFrame:
    """Check the descriptive metadata of each record against the 15 Dublin Core elements.

    Examples
    --------
    >>> import archive_image as aimg
    >>> int(aimg.qc_metadata(aimg.example()).dc_filled.max()) <= 15
    True

    """
    filled = pd.DataFrame(
        {
            dc: table[col].notna() & (table[col].astype(str).str.strip() != "")
            for dc, col in DUBLIN_CORE.items()
        }
    )
    return pd.DataFrame(
        {
            "photo_id": table["photo_id"].to_numpy(),
            "dc_filled": filled.sum(axis=1).to_numpy(),
            "dc_missing": ["; ".join(c for c in DUBLIN_CORE if not row[c]) for _, row in filled.iterrows()],
        }
    )


# Visual communication -------------------------------------------------------------------


def saliency_map(y: np.ndarray) -> np.ndarray:
    """Saliency by the spectral residual method (Hou and Zhang, 2007), scaled to 0-1."""
    spec = np.fft.fft2(y)
    amplitude = np.log(np.abs(spec) + 1e-9)
    phase = np.angle(spec)
    residual = amplitude - conv3(amplitude, np.full((3, 3), 1 / 9))
    s = np.abs(np.fft.ifft2(np.exp(residual + 1j * phase))) ** 2
    for _ in range(3):
        s = conv3(s, np.full((3, 3), 1 / 9))
    return (s - s.min()) / max(s.max() - s.min(), 1e-12)


def _first_max(m: np.ndarray) -> tuple[int, int]:
    # The first maximum in column-major order, as R's which(arr.ind = TRUE).
    flat = m.ravel(order="F")
    i = int(np.argmax(flat))
    return int(i % m.shape[0]), int(i // m.shape[0])


def vis_saliency(x: ImagesLike, *, top: int = 3, legal_basis: str | None = None) -> pd.DataFrame:
    """Estimate where the eye is drawn first (spectral residual saliency).

    Returns the ``top`` most salient regions, how concentrated saliency is and
    its centre. Saliency models predict where attention may go from image
    statistics alone; they are not eye-tracking data.
    """

    def f(src: str) -> dict[str, Any]:
        s = saliency_map(luminance(reduce(read_image(src), 64)))
        h, w = s.shape
        work = s.copy()
        rad = max(2, round(0.15 * max(h, w)))
        res: dict[str, Any] = {}
        for k in range(1, top + 1):
            r0, c0 = _first_max(work)
            res[f"sal_x{k}"] = _r((c0 + 0.5) / w, 3)
            res[f"sal_y{k}"] = _r((r0 + 0.5) / h, 3)
            work[max(0, r0 - rad) : min(h, r0 + rad + 1), max(0, c0 - rad) : min(w, c0 + rad + 1)] = -np.inf
        v = np.sort(s.ravel())[::-1]
        xs, ys = _grid(h, w)
        total = float(s.sum())
        res["sal_concentration"] = _r(float(v[: math.ceil(len(v) / 10)].sum()) / float(v.sum()), 3)
        res["sal_centre_x"] = _r(float((s * xs).sum()) / total, 3)
        res["sal_centre_y"] = _r(float((s * ys).sum()) / total, 3)
        return res

    return measure_rows(x, f, legal_basis=legal_basis)


def vis_balance(x: ImagesLike, *, legal_basis: str | None = None) -> pd.DataFrame:
    """Describe visual balance: the centre of visual weight and its distribution over the halves."""

    def f(src: str) -> dict[str, Any]:
        y = luminance(reduce(read_image(src), 256))
        wt = _visual_weight(y)
        h, w = y.shape
        xs, ys = _grid(h, w)
        total = float(wt.sum())
        cx, cy = float((wt * xs).sum()) / total, float((wt * ys).sum()) / total
        return {
            "balance_offset": _r(math.hypot(cx - 0.5, cy - 0.5), 3),
            "balance_lr": _r(float(wt[:, xs[0] < 0.5].sum()) / total, 3),
            "balance_tb": _r(float(wt[ys[:, 0] < 0.5, :].sum()) / total, 3),
        }

    return measure_rows(x, f, legal_basis=legal_basis)


def vis_clutter(x: ImagesLike, *, legal_basis: str | None = None) -> pd.DataFrame:
    """Describe visual clutter: edges, variety of edge orientations, spread and number of colours."""

    def f(src: str) -> dict[str, Any]:
        img = reduce(read_image(src), 256)
        y = luminance(img)
        gx, gy = conv3(y, SOBEL_X), conv3(y, SOBEL_Y)
        strong = np.sqrt(gx**2 + gy**2) > 0.25
        ang = np.degrees(np.arctan2(gy, gx)[strong]) % 180
        hst = np.bincount(np.floor(ang / 22.5).astype(int), minlength=8)[:8] / max(1, int(strong.sum()))
        px = pixels(img)
        lab = srgb_to_lab(px)
        q = np.round(px * 7).astype(int)
        _, counts = np.unique(q, axis=0, return_counts=True)
        share = counts / len(q)
        nz = hst[hst > 0]
        return {
            "clutter_edges": _r(100 * strong.mean(), 2),
            "clutter_orientation_entropy": _r(-(nz * np.log2(nz)).sum(), 3),
            "clutter_colour_spread": _r(math.sqrt(sum(_var(lab[:, i]) for i in range(3))), 2),
            "clutter_colours": int((share >= 0.01).sum()),
        }

    return measure_rows(x, f, legal_basis=legal_basis)


def _hue_gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def classify_harmony(hues: list[float], tolerance: float = 25) -> str:
    """Classify a set of hue angles (degrees) into a colour scheme."""
    if not hues:
        return "achromatic"
    hues = [h % 360 for h in hues]
    spread = max(_hue_gap(a, b) for a in hues for b in hues)
    if spread <= tolerance:
        return "monochromatic"
    if spread <= 60 + tolerance / 2:
        return "analogous"
    ordered = sorted(hues)
    groups: list[list[float]] = [[ordered[0]]]
    for h in ordered[1:]:
        if _hue_gap(h, groups[-1][-1]) <= tolerance:
            groups[-1].append(h)
        else:
            groups.append([h])
    if len(groups) > 1 and _hue_gap(groups[0][0], groups[-1][-1]) <= tolerance:
        groups[0] = groups[-1] + groups[0]
        groups.pop()
    centres = [
        math.degrees(math.atan2(np.mean(np.sin(np.radians(g))), np.mean(np.cos(np.radians(g))))) % 360
        for g in groups
    ]
    if len(centres) == 2 and abs(_hue_gap(centres[0], centres[1]) - 180) <= tolerance:
        return "complementary"
    if len(centres) == 3:
        gaps = sorted(
            [
                _hue_gap(centres[0], centres[1]),
                _hue_gap(centres[1], centres[2]),
                _hue_gap(centres[0], centres[2]),
            ]
        )
        if all(abs(gp - 120) <= tolerance for gp in gaps):
            return "triadic"
        if (
            abs(gaps[2] - 180) > tolerance
            and any(abs(gp - 150) <= tolerance for gp in gaps)
            and abs(gaps[0] - 60) <= tolerance + 10
        ):
            return "split_complementary"
    return "mixed"


def _hsv_hue(rgb: np.ndarray) -> np.ndarray:
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    mx, mn = rgb.max(axis=1), rgb.min(axis=1)
    d = mx - mn
    h = np.zeros(len(rgb))
    nz = d > 0
    rr = nz & (mx == r)
    gg = nz & (mx == g) & ~rr
    bb = nz & ~rr & ~gg
    h[rr] = ((g - b)[rr] / d[rr]) % 6
    h[gg] = (b - r)[gg] / d[gg] + 2
    h[bb] = (r - g)[bb] / d[bb] + 4
    return (h * 60) % 360


def vis_harmony(x: ImagesLike, *, tolerance: float = 25, legal_basis: str | None = None) -> pd.DataFrame:
    """Classify the colour scheme of each image.

    Schemes: achromatic, monochromatic, analogous, complementary, split
    complementary, triadic or mixed.

    Hue angles are taken on the colour wheel used in design (HSV); chroma and
    lightness are measured in CIELAB.
    """

    def f(src: str) -> dict[str, Any]:
        img = reduce(read_image(src), 128)
        hexes, share = palette_kmeans(img, 6)
        rgb = np.array([[int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)] for h in hexes])
        lab = srgb_to_lab(rgb)
        chroma = np.sqrt(lab[:, 1] ** 2 + lab[:, 2] ** 2)
        hue = _hsv_hue(rgb)
        chromatic = (chroma > 12) & (share >= 0.05)
        hues = [float(v) for v in hue[chromatic]]
        warm = [(hv < 90 or hv > 330) for hv in hues]
        cs = share[chromatic]
        return {
            "harmony": classify_harmony(hues, tolerance),
            "harmony_hues": ";".join(str(round(hv)) for hv in hues) if hues else None,
            "harmony_chroma": _r(float((chroma * share).sum()), 2),
            "harmony_lightness_range": _r(float(lab[:, 0].max() - lab[:, 0].min()), 2),
            "harmony_warm_share": _r(float(cs[np.array(warm)].sum() / cs.sum()), 3) if hues else None,
        }

    return measure_rows(x, f, legal_basis=legal_basis)


def vis(x: ImagesLike, *, legal_basis: str | None = None) -> pd.DataFrame:
    """Run :func:`vis_saliency`, :func:`vis_balance`, :func:`vis_clutter` and :func:`vis_harmony`."""
    return _combine(
        lambda: vis_saliency(x, legal_basis=legal_basis),
        lambda: vis_balance(x, legal_basis=legal_basis),
        lambda: vis_clutter(x, legal_basis=legal_basis),
        lambda: vis_harmony(x, legal_basis=legal_basis),
    )


# Photographic technique -----------------------------------------------------------------

NOISE = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=float)


def photo_tone(x: ImagesLike, *, legal_basis: str | None = None) -> pd.DataFrame:
    """Describe tone: key, tonal range, Zone System and noise.

    The tonal key (high, middle or low), the range of lightness, the
    distribution over the eleven zones of Ansel Adams's Zone System, and the
    level of noise or film grain with Immerkaer's (1996) fast estimator.
    """

    def f(src: str) -> dict[str, Any]:
        img = reduce(read_image(src), 512)
        lightness = srgb_to_lab(pixels(img, None))[:, 0]
        zone_idx = np.clip(1 + np.floor(lightness / (100 / 11)).astype(int), 1, 11) - 1
        zones = np.bincount(zone_idx, minlength=11)[:11] / len(lightness)
        med = float(np.median(lightness))
        if med >= 65 and (lightness < 25).mean() < 0.1:
            key = "high_key"
        elif med <= 35 and (lightness > 75).mean() < 0.1:
            key = "low_key"
        else:
            key = "middle_key"
        y = luminance(img) * 255
        h, w = y.shape
        conv = conv3(y, NOISE)[1:-1, 1:-1]
        sigma = math.sqrt(math.pi / 2) * float(np.abs(conv).sum()) / (6 * (w - 2) * (h - 2))
        q1, q99 = np.quantile(lightness, [0.01, 0.99])
        return {
            "tone_key": key,
            "tone_median_l": _r(med, 1),
            "tone_range": _r(q99 - q1, 1),
            "tone_zone": int(np.argmax(zones)),
            "tone_zones": ";".join(f"{round(100 * float(z), 1):g}" for z in zones),
            "tone_noise": _r(sigma, 3),
        }

    return measure_rows(x, f, legal_basis=legal_basis)


def photo_dof(x: ImagesLike, *, legal_basis: str | None = None) -> pd.DataFrame:
    """Estimate depth of field from a 6 x 6 map of local sharpness.

    Depth of field and noise are estimated from the image alone, so they mix
    the photograph with its digitisation; compare them within a collection
    rather than across very different sources.
    """

    def f(src: str) -> dict[str, Any]:
        y = luminance(reduce(read_image(src), 384))
        lap = conv3(y, LAPLACE)
        g = 6
        h, w = y.shape
        cells = np.empty((g, g))
        for i in range(g):
            rows = np.minimum((i * h) // g + np.arange(h // g), h - 1)
            for j in range(g):
                cols = np.minimum((j * w) // g + np.arange(w // g), w - 1)
                cells[i, j] = _var(lap[np.ix_(rows, cols)].ravel())
        centre = cells[2:4, 2:4]
        border = np.concatenate([cells[[0, g - 1], :].ravel(), cells[1 : g - 1][:, [0, g - 1]].ravel()])
        top = float(np.max(cells))
        sharp = float((cells > 0.5 * top).mean())
        ratio = float(centre.mean() / max(border.mean(), 1e-12))
        iso = top / max(float(np.median(cells)), 1e-12)
        cls = "shallow" if sharp <= 0.2 and iso >= 6 else "deep" if sharp >= 0.5 and iso < 3 else "uncertain"
        return {
            "dof_sharp_share": _r(sharp, 3),
            "dof_centre_border": _r(ratio, 3),
            "dof_isolation": _r(iso, 2),
            "dof_class": cls,
        }

    return measure_rows(x, f, legal_basis=legal_basis)


def photo(x: ImagesLike, *, legal_basis: str | None = None) -> pd.DataFrame:
    """Run :func:`photo_tone` and :func:`photo_dof`."""
    return _combine(
        lambda: photo_tone(x, legal_basis=legal_basis),
        lambda: photo_dof(x, legal_basis=legal_basis),
    )
