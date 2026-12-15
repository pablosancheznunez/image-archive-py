import io
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image

import archive_image as aimg
from archive_image import images
from archive_image.images import ImageAccessWarning, conv3, luminance, pixels, reduce, srgb_to_lab
from archive_image.visual import classify_harmony


def _png(arr: np.ndarray, mode: str | None = None) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr, mode).save(buf, "PNG") if mode else Image.fromarray(arr).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def grey_file(tmp_path):
    g = np.tile(np.linspace(0, 255, 64, dtype=np.uint8), (48, 1))
    p = tmp_path / "grey.png"
    Image.fromarray(g).save(p)
    return str(p)


def test_read_image_modes_and_cache(tmp_path, grey_file):
    a = aimg.read_image(grey_file)
    assert a.shape == (48, 64, 3) and a.min() == 0 and a.max() == 1
    assert aimg.read_image(grey_file) is a
    rgba = np.zeros((4, 4, 4), dtype=np.uint8)
    rgba[..., 0] = 255
    rgba[..., 3] = 255
    (tmp_path / "a.png").write_bytes(_png(rgba))
    assert aimg.read_image(tmp_path / "a.png")[0, 0].tolist() == [1, 0, 0]
    deep = np.arange(16, dtype=np.uint16).reshape(4, 4) * 4000
    Image.fromarray(deep).save(tmp_path / "d.png")
    assert aimg.read_image(tmp_path / "d.png").max() <= 1
    for i in range(images._CACHE_SIZE + 2):
        Image.fromarray(np.full((2, 2), i, dtype=np.uint8)).save(tmp_path / f"c{i}.png")
        aimg.read_image(tmp_path / f"c{i}.png")
    assert len(images._CACHE) == images._CACHE_SIZE


def test_read_image_from_url_in_memory(grey_file):
    data = Path(grey_file).read_bytes()
    with aimg.http.use_transport({"https://img.example.org/a.png": data}):
        assert aimg.read_image("https://img.example.org/a.png").shape == (48, 64, 3)


def test_image_arithmetic():
    m = np.arange(12, dtype=float).reshape(3, 4)
    k = np.array([[0, 0, 0], [0, 1, 0], [0, 0, 0]])
    assert np.array_equal(conv3(m, k), m)
    lap = conv3(np.ones((5, 5)), [[0, 1, 0], [1, -4, 1], [0, 1, 0]])
    assert np.allclose(lap, 0)
    img = np.random.default_rng(1).random((30, 50, 3))
    small = reduce(img, 10)
    assert max(small.shape[:2]) <= 10 and np.isclose(small.mean(), img[:30, :50].mean(), atol=0.05)
    assert reduce(img, 100) is img
    assert luminance(np.ones((2, 2, 3))).tolist() == [[1, 1], [1, 1]]
    lab = srgb_to_lab(np.array([[1.0, 1.0, 1.0], [0.0, 0.0, 0.0]]))
    assert np.allclose(lab[0], [100, 0, 0], atol=0.05) and np.allclose(lab[1], 0, atol=0.05)
    assert pixels(img, 100).shape == (100, 3) and pixels(img, None).shape == (1500, 3)


def test_features_on_examples(example):
    f = aimg.features(example.head(6))
    assert len(f) == 6 and f["photo_id"].tolist() == example["photo_id"].head(6).tolist()
    assert f["brightness"].between(0, 1).all() and f["entropy"].between(0, 8).all()
    assert set(f["orientation"]) <= {"landscape", "portrait", "square"}
    shares = f["palette_share"].str.split(";").map(lambda v: sum(map(float, v)))
    assert np.allclose(shares, 1, atol=0.01)
    assert f["palette"].str.match(r"^(#[0-9A-F]{6};?)+$").all()
    assert {"file"} <= set(f.columns)


def test_grey_image_is_monochrome(grey_file):
    f = aimg.features(grey_file).iloc[0]
    assert f["colour_mode"] == "bw" and f["saturation"] < 0.01
    q = aimg.qc(grey_file).iloc[0]
    assert {"qc_focus", "qc_blur", "qc_underexposed"} <= set(q.index)


def test_dark_image_is_underexposed(tmp_path):
    p = tmp_path / "dark.png"
    Image.fromarray(np.full((40, 40, 3), 1, dtype=np.uint8)).save(p)
    q = aimg.qc(str(p)).iloc[0]
    assert bool(q["qc_underexposed"]) and not bool(q["qc_overexposed"])
    t = aimg.photo(str(p)).iloc[0]
    assert t["tone_key"] == "low_key"


def test_qc_metadata_counts_dublin_core(example):
    m = aimg.qc_metadata(example)
    assert m["dc_filled"].between(0, 15).all()
    assert m["dc_missing"].str.contains("language").all()


def test_vis_and_photo_columns(example):
    v = aimg.vis(example.head(3))
    assert {"sal_x1", "balance_offset", "clutter_edges", "harmony"} <= set(v.columns)
    assert v[["sal_x1", "sal_y1"]].stack().between(0, 1).all()
    p = aimg.photo(example.head(3))
    assert set(p["dof_class"]) <= {"shallow", "deep", "uncertain"}
    for fn in (
        aimg.vis_saliency,
        aimg.vis_balance,
        aimg.vis_clutter,
        aimg.vis_harmony,
        aimg.photo_tone,
        aimg.photo_dof,
        aimg.qc_focus,
        aimg.qc_exposure,
    ):
        assert len(fn(example.head(1))) == 1


@pytest.mark.parametrize(
    ("hues", "expected"),
    [
        ([], "achromatic"),
        ([10.0], "monochromatic"),
        ([10.0, 40.0], "analogous"),
        ([10.0, 190.0], "complementary"),
        ([0.0, 120.0, 240.0], "triadic"),
    ],
)
def test_harmony_classes(hues, expected):
    assert classify_harmony(hues) == expected


def test_rights_gate(example):
    closed = example.head(2).assign(
        reuse="restricted",
        image_local=None,
        image_url=["https://img.example.org/1.jpg", "https://img.example.org/2.jpg"],
    )
    with pytest.warns(ImageAccessWarning, match="not open"):
        out = aimg.features(closed)
    assert len(out) == 0 and list(out.columns) == ["photo_id"]
    data = Path(example["image_local"].iloc[0]).read_bytes()
    with aimg.http.use_transport({"https://img.example.org/": data}), warnings.catch_warnings():
        warnings.simplefilter("error", ImageAccessWarning)
        allowed = aimg.features(
            closed.assign(iiif_service=None, image_thumbnail=None),
            legal_basis="TDM for research (EU 2019/790, art. 3)",
        )
    assert len(allowed) == 2


def test_iiif_images_are_requested_at_analysis_size(example):
    row = example.head(1).assign(image_local=None, iiif_service="https://iiif.example.org/img")
    pairs = images.image_inputs(row, size=300)
    assert pairs[0][1] == "https://iiif.example.org/img/full/!300,300/0/default.jpg"


def test_missing_and_broken_images(tmp_path, example):
    (tmp_path / "broken.jpg").write_bytes(b"not an image")
    with pytest.warns(ImageAccessWarning, match="could not be read"):
        out = aimg.features([str(tmp_path / "broken.jpg")])
    assert len(out) == 0
    none = example.head(1).assign(image_local=None, image_url=None, image_thumbnail=None, iiif_service=None)
    with pytest.warns(ImageAccessWarning, match="no image"):
        assert len(aimg.qc(none)) == 0


def test_duplicates_find_transformed_copies(tmp_path, example_files):
    src = Image.open(example_files[0]).convert("RGB")
    src.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(tmp_path / "mirror.png")
    src.resize((src.width // 2, src.height // 2)).save(tmp_path / "small.png")
    files = [example_files[0], example_files[5], str(tmp_path / "mirror.png"), str(tmp_path / "small.png")]
    d = aimg.duplicates(files)
    pairs = {frozenset((a, b)) for a, b in zip(d["photo_id_a"], d["photo_id_b"], strict=True)}
    first = files[0].replace("\\", "/").split("/")[-1]
    assert frozenset((first, "mirror.png")) in pairs and frozenset((first, "small.png")) in pairs
    assert d["distance"].dtype == "int64" and (d["distance"] <= 8).all()
    assert len(aimg.duplicates(files[:1])) == 0
    assert isinstance(aimg.duplicates(files, threshold=0), pd.DataFrame)


def test_refused_iiif_size_falls_back_to_other_forms(example):
    data = Path(example["image_local"].iloc[0]).read_bytes()
    row = example.head(1).assign(
        image_local=None,
        iiif_service="https://www.artic.edu/iiif/2/abc",
        image_thumbnail=None,
        image_url=None,
    )
    asked = []

    def transport(url, headers, timeout):
        asked.append(url)
        ok = url.endswith("/full/843,/0/default.jpg")
        return aimg.http.Response(url, 200 if ok else 403, data if ok else b"Forbidden")

    with aimg.http.use_transport(transport):
        out = aimg.features(row)
    assert len(out) == 1
    assert asked[0].endswith("/full/!512,512/0/default.jpg") and asked[-1].endswith(
        "/full/843,/0/default.jpg"
    )


def test_server_errors_do_not_try_every_form(example):
    row = example.head(1).assign(image_local=None, iiif_service="https://iiif.example.org/x")
    asked = []

    def transport(url, headers, timeout):
        asked.append(url)
        return aimg.http.Response(url, 500, b"")

    with aimg.http.use_transport(transport), pytest.warns(ImageAccessWarning, match="could not be read"):
        assert len(aimg.features(row)) == 0
    assert len(set(asked)) == 1


def test_combined_measures_warn_once(example):
    closed = example.head(2).assign(reuse="restricted", image_local=None)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        aimg.vis(closed)
    assert sum("not open" in str(w.message) for w in caught) == 1
