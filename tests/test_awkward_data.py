"""Data and answers as they come: blanks, repeated rows and servers that fail."""

import io
import struct
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import requests

import image_archive as ia
from image_archive import http, images, manuscript
from image_archive.studio.exports import to_excel


def _data(n=60):
    rng = np.random.default_rng(1)
    x = rng.normal(size=n)
    g = np.tile(["a", "b", "c"], n // 3)
    return pd.DataFrame({"x": x, "y": 2 * x + rng.normal(size=n) / 10, "g": g, "w": 1.0})


def test_numbers_with_blanks_are_numbers_in_a_model():
    pytest.importorskip("statsmodels")
    d = _data()
    want = ia.regress("y ~ x", d.iloc[1:])
    blank = d.astype({"x": object})
    blank.loc[0, "x"] = None
    for table in (blank, blank.convert_dtypes()):
        got = ia.regress("y ~ x", table)
        assert got["term"].tolist() == want["term"].tolist()
        assert np.allclose(got["estimate"], want["estimate"])


def test_model_with_clusters_and_repeated_row_labels():
    pytest.importorskip("statsmodels")
    d = _data()
    want = ia.regress("y ~ x", d, cluster="g")
    got = ia.regress("y ~ x", d.set_axis([0] * len(d)), cluster="g")
    assert np.allclose(got["std_error"], want["std_error"])


@pytest.mark.parametrize("table", [_data().head(0), _data().assign(x=None), _data().head(1)])
def test_models_that_cannot_be_fitted_say_so(table):
    pytest.importorskip("statsmodels")
    with pytest.raises(ValueError, match=r"model"):
        ia.mixed_model("y ~ x", table, groups="g")
    if len(table) != 1:
        with pytest.raises(ValueError, match=r"model"):
            ia.regress("y ~ x", table)


def test_decade_with_blank_dates():
    t = pd.DataFrame({"date_start": pd.Series([1931, None], dtype=object), "date_end": [np.nan, np.nan]})
    assert ia.decade(t).tolist() == ["1930s", None]


def test_measures_read_from_a_file_with_numbers_as_ids(example):
    t = example.assign(photo_id=[str(i) for i in range(len(example))])
    m = pd.DataFrame({"photo_id": range(len(t)), "brightness": 0.5})
    assert ia.analysis_table(t, m)["brightness"].notna().all()


def test_reliability_that_could_not_be_computed(example):
    rel = pd.DataFrame(
        {"variable": ["v", "w"], "coders": 2, "units": 9, "alpha": [np.nan, 0.8], "kappa": [np.nan, None]}
    )
    text = ia.methods_text(example, reliability=rel)
    assert "nan" not in text and "w α = 0.80" in text


def test_links_with_the_same_photographer_twice(example):
    who = example["photographer"].dropna().iloc[0]
    links = pd.DataFrame(
        {"photographer": [who, who], "status": "linked", "wikidata": "Q1", "gender": "female",
         "nationality": "x", "birth": pd.array([1837, 1837], dtype="Int64"),
         "death": pd.array([None, None], dtype="Int64"), "ulan": None}
    )  # fmt: skip
    out = ia.fill_makers(example.assign(photographer_birth=None), links)
    assert (out.loc[out["photographer"] == who, "photographer_birth"] == 1837).all()


def test_empty_tables(example):
    assert ia.bibliography(example.head(0)) is not None
    with pytest.raises(ValueError, match="no records"):
        ia.stratified_sample(example.head(0), "source", 5)


@pytest.mark.parametrize("body", [b"null", b"[]"])
@pytest.mark.parametrize("source", ["met", "aic", "cma", "commons", "internet_archive"])
def test_archives_that_answer_something_else(source, body):
    def answer(url, headers, timeout):
        return http.Response(url, 200, body)

    with http.use_transport(answer), pytest.raises(http.ArchiveError, match="expected"):
        ia.search(source, "x", max_results=5, delay=0)


def test_downloads_never_share_a_file(example, tmp_path):
    def answer(url, headers, timeout):
        return http.Response(url, 200, url.encode())

    ids = ["\u5199\u771f", "\u6728\u6751", "a/1", "a_1", "a_1"]
    urls = [f"https://a.org/{n}.png" for n in (1, 2, 3, 4, 4)]
    t = pd.concat([example.head(1)] * 5, ignore_index=True).assign(
        photo_id=ids, image_thumbnail=urls, image_url=urls, image_local=None, reuse="open"
    )
    with http.use_transport(answer):
        out = ia.download(t, tmp_path, delay=0)
    assert [Path(f).read_text() for f in out["image_local"]] == urls


def test_archives_with_names_in_other_scripts_have_their_own_reference(example):
    t = example.head(2).assign(institution=["\u6771\u4eac", "\u5927\u962a"])
    keys = manuscript._collections(t)["key"]
    assert keys.is_unique and (keys != "src_").all()


def test_excel_takes_any_text_and_date(example, tmp_path):
    t = example.head(2).assign(title="a\x0bb", when=pd.Timestamp("2026-01-01", tz="UTC"))
    assert len(pd.read_excel(io.BytesIO(to_excel({"Table": t, "table": t})), sheet_name=None)) == 2
    book = ia.codebook({"v": {"question": "?", "categories": ["a", "b"]}})
    ia.coding_sheet(t, book, tmp_path / "s.xlsx")
    ia.permissions(t, tmp_path / "p.xlsx")


def test_codebooks_and_codes_saved_by_excel(tmp_path):
    rows = pd.DataFrame({"variable": "v", "question": "?", "category": ["sí", "NA"], "definition": None})
    rows.to_csv(tmp_path / "b.csv", sep=";", index=False, encoding="cp1252")
    rows.to_excel(tmp_path / "b.xlsx", index=False)
    for name in ("b.csv", "b.xlsx"):
        assert ia.codebook(tmp_path / name)["v"].categories == ["sí", "NA"]
    (tmp_path / "c.csv").write_text("photo_id;v\n1;NA\n", "utf-16")
    codes = ia.read_codes(tmp_path / "c.csv")
    assert codes[["photo_id", "value"]].values.tolist() == [["1", "NA"]]


@pytest.mark.parametrize(
    "name, text", [("a.csv", ""), ("a.xlsx", "x"), ("a.json", "[1]"), ("a.csv", "x\n1\n")]
)
def test_files_of_another_kind_are_said_to_be_so(tmp_path, name, text):
    (tmp_path / name).write_text(text)
    for read in (ia.codebook, ia.read_codes):
        with pytest.raises(ValueError, match=r"cannot be read|is not|need"):
            read(tmp_path / name)


def test_tables_saved_by_excel(example, tmp_path):
    example.head(2).to_csv(tmp_path / "t.csv", sep=";", index=False)
    assert ia.read_table(tmp_path / "t.csv")["photo_id"].tolist() == example["photo_id"].head(2).tolist()


def test_bibliography_when_some_dates_of_access_are_missing(example):
    dates = [None] * 10 + ["2026-01-01"] * 10
    by = ["aic"] * 10 + ["met"] * 10
    text = ia.bibliography(example.assign(retrieved_at=dates, source=by, institution=by))
    assert text.count("urldate = {2026-01-01}") == 1 and "nan" not in text


def test_a_source_that_does_not_answer_on_the_command_line(monkeypatch, capsys, tmp_path):
    from image_archive import cli

    def down(*args, **kwargs):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(ia, "read_iiif", down)
    assert cli.main(["iiif", "https://a.org/m.json"]) == 1
    assert "error: down" in capsys.readouterr().err


def _tiff(values, bits, *extra):
    """Write a TIFF by hand: Pillow does not write colour with more than 8 bits."""
    data = values.astype("<u2").tobytes()
    height, width = values.shape[:2]
    channels = values.shape[2] if values.ndim == 3 else 1
    tags = {256: width, 257: height, 259: 1, 262: 2 if channels == 3 else 1, 277: channels, 278: height}
    tags |= {279: len(data), **dict(extra)}
    offset = 8 + 2 + 12 * (len(tags) + 2) + 4
    tags |= {258: offset if channels == 3 else bits, 273: offset + 6}
    out = b"II*\0" + struct.pack("<IH", 8, len(tags))
    for tag, value in sorted(tags.items()):
        kind, count = (3, 3) if tag == 258 and channels == 3 else (4, 1)
        out += struct.pack("<HHII", tag, kind, count, value)
    return out + bytes(4) + struct.pack("<3H", bits, bits, bits) + data


def test_images_of_12_bits_in_files_of_16(tmp_path):
    grey = np.linspace(0, 4095, 4096).reshape(64, 64).astype("uint16")
    colour = np.stack([grey] * 3, axis=2)
    ten = (grey // 4, 16, (281, 1023))
    for i, args in enumerate([(grey, 16), (grey * 16, 16), ten, (colour * 16, 16)]):
        (tmp_path / f"{i}.tif").write_bytes(_tiff(*args))
        assert images.read_image(tmp_path / f"{i}.tif").mean() == pytest.approx(0.5, abs=0.01)
        assert np.mean(images.open_rgb(tmp_path / f"{i}.tif")) == pytest.approx(127, abs=3)
    (tmp_path / "c.tif").write_bytes(_tiff(colour, 16))
    with pytest.warns(UserWarning, match="12 bits"):
        assert images.read_image(tmp_path / "c.tif").mean() == pytest.approx(0.5, abs=0.01)
