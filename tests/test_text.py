from pathlib import Path

import pandas as pd
import pytest

import archive_image as aimg

R = Path(__file__).parent / "parity" / "r"


def test_text_matches_r(example):
    tx = aimg.text(example, by="source")
    r_terms = pd.read_csv(R / "text_terms.csv")
    pd.testing.assert_frame_equal(tx.terms.reset_index(drop=True), r_terms, check_dtype=False)
    keys = ["group", "term"]
    r_key = pd.read_csv(R / "text_keyness.csv").sort_values(keys, ignore_index=True)
    py_key = tx.keyness.sort_values(keys, ignore_index=True)
    pd.testing.assert_frame_equal(py_key, r_key, check_dtype=False)
    r_themes = pd.read_csv(R / "text_themes.csv")
    pd.testing.assert_frame_equal(tx.themes_by_group[r_themes.columns], r_themes, check_dtype=False)


def test_text_options(example):
    tx = aimg.text(example)
    assert tx.themes_by_group["group"].tolist() == ["all"] and tx.keyness.empty
    assert len(tx.themes_by_photo) == len(example)
    own = pd.DataFrame({"theme": ["ferns"], "lang": ["en"], "term": ["fern"]})
    ferns = aimg.text(example, dictionary=own, fields=["title"], lang=["en"])
    assert list(ferns.themes_by_photo.columns) == ["photo_id", "ferns"]
    assert ferns.themes_by_photo["ferns"].sum() >= 1
    empty = aimg.text(example.assign(title=None, description=None, subjects=None), fields=["title"])
    assert empty.terms.empty and empty.themes_by_group.loc[0, "with_text"] == 0
    assert "themes" in repr(aimg.themes().columns.tolist()) or set(aimg.themes().columns) == {
        "theme",
        "lang",
        "term",
    }
    with pytest.raises(ValueError):
        aimg.text(example, by="nothing")


def test_places_match_r(example):
    r = pd.read_csv(R / "places.csv", keep_default_na=False, na_values=[""])
    py = aimg.fill_places(example)[["photo_id", "country_iso2", "continent"]]
    pd.testing.assert_frame_equal(py.reset_index(drop=True), r, check_dtype=False)
    assert [aimg.country_code(x) for x in ["Ceylon", "fr", "Lagos, Nigeria", None, "Atlantis"]] == [
        "LK",
        "FR",
        "NG",
        None,
        None,
    ]


def test_iiif_region_downloads_details(tmp_path, example):
    t = example.head(2).assign(iiif_service=["https://iiif.example.org/a", None], image_local=None)
    data = Path(example["image_local"].iloc[0]).read_bytes()
    asked = []

    def server(url, headers, timeout):
        asked.append(url)
        return aimg.http.Response(url, 200, data)

    with aimg.http.use_transport(server):
        out = aimg.iiif_region(t, tmp_path, region="pct:0,0,50,50", size="200,", delay=0)
    assert asked == ["https://iiif.example.org/a/pct:0,0,50,50/200,/0/default.jpg"]
    assert out.loc[0, "image_local"].endswith("_pct_0_0_50_50_200.jpg") and pd.isna(out.loc[1, "image_local"])
    with pytest.raises(ValueError, match="IIIF"):
        aimg.iiif_region(t.assign(iiif_service=None), tmp_path)


def test_report_is_self_contained(tmp_path, example):
    from bs4 import BeautifulSoup

    out = aimg.report(
        example, tmp_path / "sub" / "r.html", features=aimg.features(example.head(4)), title="A <test>"
    )
    soup = BeautifulSoup(out.read_text(encoding="utf-8"), "html.parser")
    heads = [h.get_text() for h in soup.find_all(["h1", "h2"])]
    assert heads[0] == "A <test>" and "Visual features" in heads and "Contact sheet" in heads
    assert all(i["src"].startswith("data:image/") for i in soup.find_all("img"))
    assert len(soup.find_all("img")) == len(example)  # all example images are open and local
    closed = example.assign(reuse="restricted")
    soup = BeautifulSoup(aimg.report(closed, tmp_path / "c.html").read_text(encoding="utf-8"), "html.parser")
    assert not soup.find_all("img") and "Visual features" not in soup.get_text()


def test_analysis_save_and_cli(tmp_path, example):
    from archive_image.cli import main

    paths = aimg.text(example, by="source").save(tmp_path / "tx")
    assert {p.name for p in paths} >= {"text_terms.csv", "text_keyness.csv", "text_notes.json"}
    src = tmp_path / "t.csv"
    example.to_csv(src, index=False)
    assert main(["text", str(src), "--by", "source", "-o", str(tmp_path / "cli")]) == 0
    assert (tmp_path / "cli" / "text_themes_by_group.csv").exists()
    assert main(["places", str(src), "-o", str(tmp_path / "p.csv")]) == 0
    assert "continent" in pd.read_csv(tmp_path / "p.csv").columns
    assert main(["report", str(src), "-o", str(tmp_path / "r.html")]) == 0
    assert main(["package", str(src), "-o", str(tmp_path / "pk"), "--creator", "A", "--creator", "B"]) == 0
    assert "A, B" in (tmp_path / "pk" / "DATASHEET.md").read_text(encoding="utf-8")
    assert (tmp_path / "r.html").stat().st_size > 1000


def test_package_is_reproducible(tmp_path, example):
    import json

    ex = example.copy()
    ex.loc[0, "reuse"] = "restricted"  # never copied
    root = aimg.package(
        ex,
        tmp_path / "pkg",
        title="Early photographs",
        creators=["A. Researcher"],
        legal_basis="research",
        analyses={"c": aimg.composition(ex)},
        measures=aimg.features(ex.head(3)),
        images=True,
    )
    dp = json.loads((root / "datapackage.json").read_text(encoding="utf-8"))
    paths = {r["path"] for r in dp["resources"]}
    assert {"data/photos.csv", "data/dictionary.csv", "data/measures.csv"} <= paths
    assert any(p.startswith("analyses/composition_") for p in paths)
    photos = next(r for r in dp["resources"] if r["path"] == "data/photos.csv")
    fields = {f["name"]: f for f in photos["schema"]["fields"]}
    assert fields["date_start"]["type"] in ("integer", "number") and fields["title"]["description"]
    assert "source_record" not in fields
    assert len(list((root / "images").iterdir())) == len(ex) - 1
    saved = pd.read_csv(root / "data" / "photos.csv")
    assert (
        saved["image_local"].isna().sum() == 1
        and saved["image_local"].dropna().str.startswith("images/").all()
    )
    crate = json.loads((root / "ro-crate-metadata.json").read_text(encoding="utf-8"))
    ids = {e["@id"] for e in crate["@graph"]}
    assert {"./", "ro-crate-metadata.json", "data/photos.csv", "DATASHEET.md", "#archive-image"} <= ids
    sheet = (root / "DATASHEET.md").read_text(encoding="utf-8")
    assert "A. Researcher" in sheet and "research" in sheet and "| aic | 11 |" in sheet
    with pytest.raises(ValueError):
        aimg.package(ex, tmp_path / "x", fmt="xlsx")
