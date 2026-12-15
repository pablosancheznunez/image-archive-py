"""Validate image measures with controlled changes to real photographs.

Without human ratings, a measure can still be checked against changes whose
direction is known: blurring an image must lower its sharpness, saturating
it must raise its colourfulness, and so on. Each photograph is altered at
five increasing levels; for each image the Spearman correlation between the
level and the measure is computed. A measure that follows its change gives
correlations of 1 (or -1 when the measure should fall).

    python validation/measures_controlled.py FOLDER_OF_IMAGES [N]

FOLDER_OF_IMAGES can be the originals written by duplicates_nga.py (open
images of the National Gallery of Art). Results go to validation/results/.
"""

from __future__ import annotations

import sys
import tempfile
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageEnhance, ImageFilter

import archive_image as aimg

HERE = Path(__file__).parent

# change -> (levels, function(image, level), measure, expected sign, applies to greyscale images)
CHANGES = {
    "blur": (
        [0, 1, 2, 4, 8],
        lambda im, v: im.filter(ImageFilter.GaussianBlur(v)) if v else im,
        "sharpness",
        -1,
        True,
    ),
    "blur_focus": (
        [0, 1, 2, 4, 8],
        lambda im, v: im.filter(ImageFilter.GaussianBlur(v)) if v else im,
        "qc_focus",
        -1,
        True,
    ),
    "brightness": (
        [0.6, 0.8, 1.0, 1.2, 1.4],
        lambda im, v: ImageEnhance.Brightness(im).enhance(v),
        "brightness",
        1,
        True,
    ),
    "contrast": (
        [0.5, 0.75, 1.0, 1.25, 1.5],
        lambda im, v: ImageEnhance.Contrast(im).enhance(v),
        "contrast",
        1,
        True,
    ),
    "saturation": (
        [0.0, 0.5, 1.0, 1.5, 2.0],
        lambda im, v: ImageEnhance.Color(im).enhance(v),
        "colourfulness",
        1,
        False,
    ),
    "saturation_mean": (
        [0.0, 0.5, 1.0, 1.5, 2.0],
        lambda im, v: ImageEnhance.Color(im).enhance(v),
        "saturation",
        1,
        False,
    ),
    "noise": ([0, 5, 10, 20, 40], None, "entropy", 1, True),
}


def noisy(im: Image.Image, sd: float, seed: int) -> Image.Image:
    if not sd:
        return im
    a = np.asarray(im).astype(float)
    a = a + np.random.default_rng(seed).normal(0, sd, a.shape)
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


def spearman(x: list[float], y: list[float]) -> float:
    rx = pd.Series(x).rank()
    ry = pd.Series(y).rank()
    if ry.nunique() < 2:
        return 0.0
    return float(np.corrcoef(rx, ry)[0, 1])


def main() -> None:
    folder = Path(sys.argv[1])
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    aimg.configure(progress=False)
    warnings.simplefilter("ignore")
    files = sorted(folder.glob("*.jpg"))[:n]
    work = Path(tempfile.mkdtemp(prefix="aimg-controlled-"))
    rows = []
    for k, f in enumerate(files):
        im = Image.open(f).convert("RGB")
        colour = aimg.features([str(f)])["colour_mode"].iloc[0] == "colour"
        for change, (levels, fn, measure, sign, grey_ok) in CHANGES.items():
            if not colour and not grey_ok:
                continue
            paths = []
            for i, v in enumerate(levels):
                g = noisy(im, v, k) if change == "noise" else fn(im, v)
                p = work / f"{k}_{change}_{i}.png"
                g.save(p)
                paths.append(str(p))
            table = aimg.qc(paths) if measure.startswith("qc_") else aimg.features(paths)
            values = table[measure].astype(float).tolist()
            rho = sign * spearman(levels, values)
            rows.append({"image": f.name, "change": change, "measure": measure, "rho": rho})
    d = pd.DataFrame(rows)
    summary = (
        d.groupby(["change", "measure"])["rho"]
        .agg(
            images="size",
            median_rho="median",
            follows_pct=lambda r: round(100 * (r >= 0.9).mean(), 1),
            reversed_pct=lambda r: round(100 * (r <= -0.5).mean(), 1),
        )
        .reset_index()
    )
    summary["median_rho"] = summary["median_rho"].round(3)
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    summary.to_csv(out / "measures_controlled.csv", index=False, lineterminator="\n")
    d.to_csv(out / "measures_controlled_by_image.csv", index=False, lineterminator="\n")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
