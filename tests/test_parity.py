"""Same images, same numbers as the R package photoarchive.

``tests/parity/r`` was written by ``validation/r_reference.R`` (photoarchive
0.2.0) from the lossless images in ``tests/parity/images``. Measures are
rounded the same way in both packages, so values must agree up to one unit in
the last rounded digit. The colour palette and the measures of colour harmony
use k-means, which R computes with the Hartigan-Wong algorithm and Python with
Lloyd's: they are compared in ``validation/`` instead.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import archive_image as aimg
from archive_image.dedup import dhash_all, hash_hex

HERE = Path(__file__).parent / "parity"
FILES = sorted(str(p) for p in (HERE / "images").glob("*.png"))
KMEANS = {
    "palette",
    "palette_share",
    "harmony_hues",
    "harmony_chroma",
    "harmony_lightness_range",
    "harmony_warm_share",
    "complexity",
}


def _compare(name, py):
    r = pd.read_csv(HERE / "r" / f"{name}.csv")
    m = r.merge(py, on="photo_id", suffixes=("_r", "_py"))
    assert len(m) == len(FILES)
    checked = 0
    for c in r.columns:
        if c == "photo_id" or c in KMEANS:
            continue
        a, b = m[f"{c}_r"], m[f"{c}_py"]
        if a.dtype == bool or b.dtype == bool:
            assert (a.astype(bool) == b.astype(bool)).all(), c
        elif pd.api.types.is_numeric_dtype(a):
            b = pd.to_numeric(b)
            assert (a.isna() == b.isna()).all(), c
            np.testing.assert_allclose(b[a.notna()], a[a.notna()], atol=1.01e-3, rtol=1e-6, err_msg=c)
        else:
            assert (a.fillna("").astype(str) == b.fillna("").astype(str)).all(), c
        checked += 1
    return checked


@pytest.mark.parametrize(
    ("name", "fn"), [("features", aimg.features), ("qc", aimg.qc), ("vis", aimg.vis), ("photo", aimg.photo)]
)
def test_measures_match_r(name, fn):
    assert _compare(name, fn(FILES)) >= 6


def test_complexity_matches_r_closely():
    # Complexity combines edges and the colour palette, so it inherits a small k-means difference.
    r = pd.read_csv(HERE / "r" / "features.csv").set_index("photo_id")["complexity"]
    py = aimg.features(FILES).set_index("photo_id")["complexity"]
    assert (py[r.index] - r).abs().max() <= 0.002


def test_hashes_match_r_bit_for_bit():
    ref = pd.read_csv(HERE / "r" / "dhash.csv", dtype=str)
    for f in FILES:
        for t, bits in dhash_all(f).items():
            want = ref.loc[(ref["photo_id"] == Path(f).name) & (ref["transform"] == t), "hash"].iloc[0]
            assert hash_hex(bits) == want, (f, t)


def test_duplicates_match_r():
    r = pd.read_csv(HERE / "r" / "duplicates.csv")
    py = aimg.duplicates(FILES)
    key = ["photo_id_a", "photo_id_b"]
    pd.testing.assert_frame_equal(
        py.sort_values(key).reset_index(drop=True)[[*key, "distance", "transform"]],
        r.sort_values(key).reset_index(drop=True)[[*key, "distance", "transform"]],
        check_dtype=False,
    )
    assert len(py) >= 1  # the mirrored copy is found


@pytest.mark.parametrize(
    ("name", "fn", "cols"),
    [
        ("dates", aimg.parse_dates, ["start", "end", "precision"]),
        ("processes", aimg.classify_process, ["process", "aat", "colour"]),
        ("rights", aimg.classify_rights, ["label", "reuse"]),
    ],
)
def test_normalisation_matches_r(name, fn, cols):
    r = pd.read_csv(HERE / "r" / f"{name}.csv", keep_default_na=False, na_values=[""])
    py = fn([None if pd.isna(t) else t for t in r["text"]])
    for c in cols:
        a = r[c].astype(object).where(r[c].notna(), None)
        b = py[c].astype(object).where(py[c].notna(), None)
        if c in ("start", "end"):
            a = [None if v is None else int(v) for v in a]
            b = [None if v is None else int(v) for v in b]
        elif c == "aat":
            a = [None if v is None else str(int(v)) if isinstance(v, float) else str(v) for v in a]
            b = [None if v is None else str(v) for v in b]
        assert list(a) == list(b), c
