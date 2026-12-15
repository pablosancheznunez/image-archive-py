import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from conftest import FIXTURES
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

import archive_image as aimg
from archive_image.images import ImageAccessWarning


def _exif_jpeg(path: Path) -> None:
    # Sub-IFDs are given as dictionaries, which every supported Pillow writes.
    img = Image.fromarray(np.full((20, 30, 3), 128, dtype=np.uint8))
    exif = Image.Exif()
    exif[0x013B] = "Ana Example"  # Artist
    exif[0x8298] = "(c) Ana Example"  # Copyright
    exif[0x010F] = "Leica"  # Make
    exif[0x0110] = "M6"  # Model
    exif[0x8769] = {
        0x9003: "1985:06:12 10:00:00",  # DateTimeOriginal
        0x829D: IFDRational(28, 10),  # FNumber
        0x829A: IFDRational(1, 250),  # ExposureTime
        0x920A: IFDRational(35, 1),  # FocalLength
    }
    exif[0x8825] = {
        1: "N",
        2: (IFDRational(40, 1), IFDRational(25, 1), IFDRational(0, 1)),
        3: "W",
        4: (IFDRational(3, 1), IFDRational(42, 1), IFDRational(0, 1)),
    }
    img.save(path, exif=exif)


def test_read_folder_with_exif_and_metadata(tmp_path):
    (tmp_path / "sub").mkdir()
    _exif_jpeg(tmp_path / "sub" / "street.jpg")
    Image.fromarray(np.zeros((5, 5, 3), dtype=np.uint8)).save(tmp_path / "plain.png")
    (tmp_path / "notes.txt").write_text("ignored")
    meta = tmp_path / "meta.csv"
    pd.DataFrame(
        {"file": ["plain.png"], "title": ["A plain square"], "rights_text": ["CC0"], "not_a_column": ["x"]}
    ).to_csv(meta, index=False)
    t = aimg.read_folder(tmp_path, metadata=meta)
    assert len(t) == 2 and set(t["source"]) == {"local"}
    plain = t[t["source_id"] == "plain.png"].iloc[0]
    assert plain["title"] == "A plain square" and plain["reuse"] == "open"
    street = t[t["source_id"] == "sub/street.jpg"].iloc[0]
    assert street["photographer"] == "Ana Example" and street["reuse"] == "restricted"
    assert street["camera"] == "Leica M6" and street["aperture"] == "f/2.8" and street["exposure"] == "1/250"
    assert street["focal_length"] == "35 mm" and street["date_start"] == 1985
    assert street["lat"] == pytest.approx(40.4167, abs=1e-3) and street["lon"] == pytest.approx(
        -3.7, abs=1e-3
    )
    assert len(aimg.read_folder(tmp_path, recursive=False, exif=False)) == 1


def test_read_folder_needs_images(tmp_path):
    with pytest.raises(FileNotFoundError):
        aimg.read_folder(tmp_path)


def test_embedded_iptc_and_xmp_fill_the_table(tmp_path):
    shutil.copy(FIXTURES / "iptc_sample.jpg", tmp_path / "harbour.jpg")
    m = aimg.embedded_metadata([str(tmp_path / "harbour.jpg")])
    r = m.iloc[0]
    assert bool(r["embedded"]) and r["iptc_title"] == "Harbour at night (synthetic)"
    assert r["iptc_keywords"] == "harbour; night" and r["xmp_usage_terms"] == "Research use only"
    t = aimg.read_folder(tmp_path, exif=False)
    m2 = aimg.embedded_metadata(t.assign(reuse="open"))
    filled = aimg.fill_from_embedded(t.assign(title=None), m2)
    f = filled.iloc[0]
    assert f["title"] == "Harbour at night (synthetic)" and f["photographer"] == "Ana Example"
    assert f["place_text"] == "Genoa, Italy" and f["credit_line"] == "Example Agency"


def test_embedded_metadata_without_any(example_files):
    m = aimg.embedded_metadata(example_files[:1])
    assert not m.loc[0, "embedded"]
    assert len(aimg.embedded_metadata([])) == 0


def test_download_respects_rights(tmp_path, example):
    sample = example.head(3).assign(image_local=None)
    sample.loc[sample.index[2], "reuse"] = "restricted"
    data = Path(example["image_local"].iloc[0]).read_bytes()
    urls = list(sample["image_thumbnail"].fillna(sample["image_url"]))
    with aimg.http.use_transport({u: data for u in urls}):
        with pytest.warns(ImageAccessWarning, match="not downloaded"):
            out = aimg.download(sample, tmp_path / "imgs", delay=0)
        assert out["image_local"].notna().sum() == 2
        out2 = aimg.download(
            sample, tmp_path / "imgs", research_cache=True, legal_basis="TDM research", delay=0
        )
    cache = tmp_path / "imgs" / "research-cache"
    assert (cache / "README.txt").exists() and len(list(cache.glob("*.jpg"))) == 1
    manifest = pd.read_csv(tmp_path / "imgs" / "manifest.csv")
    assert len(manifest) == 3 and "TDM research" in manifest["legal_basis"].tolist()
    assert out2["image_local"].notna().all()


def test_download_checks_arguments(tmp_path, example):
    with pytest.raises(ValueError, match="legal_basis"):
        aimg.download(example, tmp_path, research_cache=True)
    with pytest.raises(ValueError, match="size"):
        aimg.download(example, tmp_path, size="huge")


def test_download_resumes_and_reports_failures(tmp_path, example):
    sample = example.head(4).assign(image_local=None)
    data = Path(example["image_local"].iloc[0]).read_bytes()
    urls = list(sample["image_thumbnail"].fillna(sample["image_url"]))
    asked = []

    def first_run(url, headers, timeout):
        asked.append(url)
        ok = url != urls[3]
        return aimg.http.Response(url, 200 if ok else 503, data if ok else b"")

    with (
        aimg.http.use_transport(first_run),
        pytest.warns(ImageAccessWarning, match="could not be downloaded"),
    ):
        out = aimg.download(sample, tmp_path, delay=0)
    assert out["image_local"].notna().sum() == 3 and not list(tmp_path.glob("*.part"))
    assert len(pd.read_csv(tmp_path / "manifest.csv")) == 3
    asked.clear()

    def second_run(url, headers, timeout):
        asked.append(url)
        return aimg.http.Response(url, 200, data)

    with aimg.http.use_transport(second_run):
        again = aimg.download(sample, tmp_path, delay=0)
    assert asked == [urls[3]]  # only the missing image is requested again
    assert again["image_local"].notna().all()
    assert len(pd.read_csv(tmp_path / "manifest.csv")) == 4


def test_workers_setting_and_sequential_mode(example):
    aimg.configure(workers=1)
    try:
        assert len(aimg.features(example.head(3))) == 3
        with pytest.raises(ValueError):
            aimg.configure(workers=0)
    finally:
        aimg.configure(workers=4)
