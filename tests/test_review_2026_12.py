"""Bugs found by reading the modules again (December 2026)."""

import io
import os
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest
from PIL import Image

import image_archive as ia
from image_archive import apis, bulkfiles, files, http, iiif, images, vision, webpages, wikidata


def test_smithsonian_rights_are_those_of_the_image():
    def record(usage):
        media = {"type": "Images", "content": "https://ids.si.edu/x?id=1", "usage": {"access": usage}}
        dn = {"metadata_usage": {"access": "CC0"}, "online_media": {"media": [media]}}
        return apis.normalise_smithsonian({"id": "x", "content": {"descriptiveNonRepeating": dn}})

    closed = record("Usage conditions apply")
    assert closed["reuse"] == "unknown" and closed["rights_uri"] is None and closed["image_url"] is None
    assert record("CC0")["reuse"] == "open"


def test_art_institute_search_stops_at_its_limit():
    def answer(url, headers, timeout):
        page = int(url.split("&page=")[1].split("&")[0])
        if page > 10:
            return http.Response(url, 403)
        body = {"data": [{"id": page * 1000 + i} for i in range(100)], "pagination": {"total_pages": 99}}
        return http.Response(url, 200, __import__("json").dumps(body).encode())

    with http.use_transport(answer), pytest.warns(UserWarning, match="1,000"):
        assert len(ia.search("aic", "x", max_results=1500, delay=0)) == 1000


def test_met_row_describes_the_first_maker():
    row = bulkfiles.normalise_met_row(
        {
            "Object ID": "1",
            "Artist Display Name": "A|B",
            "Artist Gender": "|Female",
            "Artist Nationality": "|French",
            "Artist Begin Date": "1820|1830",
            "Artist End Date": "1890|1900",
        }
    )
    assert row["photographer"] == "A" and row["photographer_death"] == 1890
    assert row["photographer_gender"] is None and row["photographer_nationality"] is None


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Juba, South Sudan", "SS"),
        ("Port Moresby, Papua New Guinea", "PG"),
        ("Bissau, Guinea-Bissau", "GW"),
        ("Kinshasa, Democratic Republic of the Congo", "CD"),
        ("From South Sudan to Sudan", "SD"),
    ],
)
def test_country_inside_the_name_of_another(text, code):
    assert webpages.country_in_text(text) == code


def test_world_press_photo_country_is_that_of_the_caption():
    rec = {"url": "https://x/photo-contest/1", "caption": "Kyiv, Ukraine.", "story": "They fled to Poland."}
    assert webpages._wpp_row(rec, {})["country"] == "UA"
    assert webpages._wpp_row({**rec, "caption": "A street."}, {})["country"] == "PL"


def test_generic_harvest_reads_robots_once_and_the_encoding_of_the_page(tmp_path, monkeypatch):
    monkeypatch.setattr(http._settings, "cache", tmp_path)
    asked = []

    def answer(url, headers, timeout):
        asked.append(url)
        if url.endswith((".txt", ".json")):
            return http.Response(url, 404)
        body = "<html><head><meta charset='iso-8859-1'><title>Cami\u00f3n</title></head></html>"
        return http.Response(url, 200, body.encode("latin-1"), {"Content-Type": "text/html"})

    with http.use_transport(answer):
        t = ia.web(
            "generic",
            contact="x@example.org",
            legal_basis="research",
            urls=["https://a.org/1", "https://a.org/2"],
        )
    assert sum(u.endswith("robots.txt") for u in asked) == 1
    assert t["title"].tolist() == ["Cami\u00f3n"] * 2


def test_names_in_other_scripts_are_compared():
    human = {"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q5"}}}}]}
    entity = {"claims": human, "labels": {"ja": {"value": "\u6728\u6751\u4f0a\u5175\u885b"}}}
    other = wikidata._score("\u571f\u9580\u62f3", entity, None, None, "ja")
    same = wikidata._score("\u6728\u6751\u4f0a\u5175\u885b", entity, None, None, "ja")
    assert other[1] == ["found by search"] and same[1] == ["same name"]
    assert wikidata._fold("Jos\u00e9  Ortiz-Echag\u00fce") == "jose ortiz echague"


def test_a_century_is_not_a_year():
    def claim(precision):
        value = {"time": "+1850-00-00T00:00:00Z", "precision": precision}
        return {"P569": [{"mainsnak": {"datavalue": {"value": value}}}]}

    assert wikidata._year(claim(7), "P569") is None and wikidata._year(claim(9), "P569") == 1850


def test_iiif_creator_is_not_a_date():
    pattern_label = [("Creator", "Ana"), ("Date", "1890")]
    body = {"id": "https://a/i.jpg", "type": "Image"}
    canvas = {
        "id": "https://a/c", "type": "Canvas", "width": 9, "height": 9,
        "items": [{"type": "AnnotationPage", "items": [{"type": "Annotation", "motivation": "painting", "body": body}]}],  # noqa: E501
    }  # fmt: skip
    manifest = {
        "@context": "http://iiif.io/api/presentation/3/context.json",
        "id": "https://a/m",
        "type": "Manifest",
        "label": {"en": ["L"]},
        "metadata": [{"label": {"en": [k]}, "value": {"en": [v]}} for k, v in pattern_label],
        "items": [canvas],
    }
    row = iiif.parse_manifest(manifest).iloc[0]
    assert row["photographer"] == "Ana" and row["date_text"] == "1890"
    manifest["metadata"][1]["label"] = {"en": ["Created"]}
    assert iiif.parse_manifest(manifest).iloc[0]["date_text"] == "1890"


def test_images_are_upright_on_white_and_with_their_own_id(tmp_path):
    b = io.BytesIO()
    Image.new("RGBA", (4, 4), (255, 0, 0, 0)).save(b, "PNG")
    assert np.allclose(images._decode(b.getvalue()), 1)
    exif = Image.Exif()
    exif[274] = 6
    b = io.BytesIO()
    Image.new("RGB", (4, 8)).save(b, "JPEG", exif=exif)
    assert images._decode(b.getvalue()).shape == (4, 8, 3)
    assert [i for i, _ in images.image_inputs(["a/1.png", "b/1.png", "b/2.png"])] == [
        "a/1.png",
        "b/1.png",
        "2.png",
    ]


def test_tsv_keeps_one_line_per_photograph(tmp_path):
    t = pd.DataFrame({"photo_id": ["a", "b"], "notes": ["x\ty\nz", None], "n": [1, 2]})
    files._write(t, tmp_path / "t.tsv", "tsv", False)
    assert (tmp_path / "t.tsv").read_text("utf-8").splitlines() == [
        "photo_id\tnotes\tn",
        "a\tx y z\t1",
        "b\t\t2",
    ]


def test_methods_text_in_spanish_and_without_photographs():
    rel = {"variable": "v", "coders": 2, "units": 1200, "alpha": 0.5, "kappa": 0.5}
    text = ia.methods_text(ia.example(), reliability=pd.DataFrame([rel]), language="es")
    assert "0,667" in text and "0,50" in text and "1.200" in text
    with pytest.raises(ValueError, match="no photographs"):
        ia.methods_text(ia.example().head(0))


def test_methods_text_keeps_the_version(monkeypatch):
    monkeypatch.setattr("image_archive.manuscript.__version__", "0.10.12")
    assert "image-archive 0.10.12" in ia.methods_text(ia.example(), language="es")


def test_report_without_photographs(tmp_path):
    with pytest.raises(ValueError, match="no photographs"):
        ia.report(ia.example().head(0), tmp_path / "r.html")


def test_quarto_title_with_quotes(tmp_path):
    paper = ia.quarto_project(tmp_path / "p", title='Say "cheese"') / "paper.qmd"
    assert 'title: "Say \\"cheese\\""' in paper.read_text("utf-8")


def test_figures_with_a_number_after_a_point(tmp_path):
    class Fig:
        def savefig(self, p, dpi):
            p.write_bytes(b"")

    names = [p.name for n in ("fig_2.1", "fig_2.2", "map.pdf") for p in ia.save_figure(Fig(), tmp_path / n)]
    assert names == ["fig_2.1.pdf", "fig_2.1.png", "fig_2.2.pdf", "fig_2.2.png", "map.pdf", "map.png"]


def test_date_model_with_a_repeated_record():
    class E:
        ids = tuple(str(i) for i in range(20))
        vectors = np.random.default_rng(0).normal(size=(20, 3))
        model = "m"

    t = pd.DataFrame({"photo_id": [*E.ids, "1"], "date_start": [*range(1900, 1920), 1901]})
    assert vision.date_model(E, t).summary["n"] == 20


def test_command_line_writes_utf8_and_single_line_ends(tmp_path):
    table = tmp_path / "t.csv"
    table.write_text("photo_id,source,title\na,met,\u6728\u6751\n", "utf-8")
    env = {**os.environ, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}
    run = subprocess.run(
        [sys.executable, "-m", "image_archive.cli", "places", str(table)],
        env=env,
        capture_output=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    assert "\u6728\u6751" in run.stdout.decode("utf-8") and b"\r\r\n" not in run.stdout
