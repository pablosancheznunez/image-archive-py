"""Getty Museum, Wikidata awards and agencies, bulk files and responsible web harvesting."""

import json
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest
from conftest import FIXTURES, load_json, load_text

import archive_image as aimg
from archive_image import webpages
from archive_image.cli import main

GETTY_ID = "824e3b27-232b-4444-a470-bd2eebe370a1"
GETTY_URI = f"https://data.getty.edu/museum/collection/object/{GETTY_ID}"


def sparql_answer(names, rows):
    body = {
        "head": {"vars": names},
        "results": {
            "bindings": [
                {k: {"type": "literal", "value": str(v)} for k, v in r.items() if v is not None} for r in rows
            ]
        },
    }
    return json.dumps(body).encode()


def query_of(url):
    return parse_qs(urlsplit(url).query)["query"][0]


# Getty Museum ------------------------------------------------------------------------


def test_getty_search_reads_linked_art():
    asked = []

    def getty(url, headers, timeout):
        asked.append((url, dict(headers)))
        if url.startswith(aimg.linked.GETTY_MUSEUM):
            q = query_of(url)
            assert "300046300" in q and "LIMIT 5" in q
            if "?name" in q:  # titles first
                assert 'CONTAINS(LCASE(?name), "street")' in q
                return aimg.http.Response(url, 200, sparql_answer(["o"], [{"o": GETTY_URI}]))
            # then makers: the same object again, and another one
            assert "P14_carried_out_by" in q and 'CONTAINS(LCASE(STR(?l)), "street")' in q
            return aimg.http.Response(
                url, 200, sparql_answer(["o"], [{"o": GETTY_URI}, {"o": GETTY_URI + "x"}])
            )
        assert url in (GETTY_URI, GETTY_URI + "x")
        return aimg.http.Response(url, 200, json.dumps(load_json("getty_object.json")).encode())

    with aimg.http.use_transport(getty):
        t = aimg.search("getty", "Street", max_results=5)
    assert len(t) == 2  # the object found by title and by maker is read once
    r = t.iloc[0]
    assert r["photo_id"] == f"getty:{GETTY_ID}" and r["title"] == "Street in the Karabelnaia"
    assert r["photographer"] == "G. Shaw Lefevre" and r["date_start"] == 1855
    assert r["process"] == "albumen" and r["reuse"] == "open"
    assert r["accession"] == "84.XB.216.10" and r["height_cm"] == 13.3
    assert r["iiif_manifest"].endswith("/manifest/3/86799362-7307-44e9-a4c1-e6fead097465")
    assert r["image_url"].startswith("https://media.getty.edu/iiif/image/") and "!1600,1600" in r["image_url"]
    assert r["url"].startswith("https://www.getty.edu/art/collection/object/")
    assert asked[2][1]["Accept"] == "application/ld+json"


def test_getty_any_type_and_restricted_images():
    obj = load_json("getty_object.json")
    obj["referred_to_by"] = [x for x in obj["referred_to_by"] if "License" not in x.get("_label", "")]
    row = aimg.apis.normalise_getty(obj)
    t = aimg.new_table([row])
    assert t.loc[0, "reuse"] != "open" and pd.isna(t.loc[0, "image_url"])

    def getty(url, headers, timeout):
        assert "E22_Human-Made_Object" in query_of(url)
        return aimg.http.Response(url, 200, sparql_answer(["o"], []))

    with aimg.http.use_transport(getty):
        assert aimg.search("getty", None, object_type=None).empty


# Wikidata --------------------------------------------------------------------------


def test_sparql_and_literals():
    with aimg.http.use_transport(
        lambda u, h, t: aimg.http.Response(u, 200, sparql_answer(["a", "b"], [{"a": 1}]))
    ):
        d = aimg.sparql("SELECT ?a ?b WHERE {}")
    assert list(d.columns) == ["a", "b"] and d.loc[0, "a"] == "1" and d.loc[0, "b"] is None
    assert aimg.linked.sparql_literal('say "hi"\\\n') == '"say \\"hi\\"\\\\ "'


def test_awards_join_citizenships_and_sort():
    rows = [
        {
            "p": "http://www.wikidata.org/entity/Q2",
            "pLabel": "Bea",
            "year": 2001,
            "genderLabel": "female",
            "countryLabel": "Spain",
            "iso2": "ES",
            "birth": 1970,
        },
        {
            "p": "http://www.wikidata.org/entity/Q2",
            "pLabel": "Bea",
            "year": 2001,
            "genderLabel": "female",
            "countryLabel": "France",
            "iso2": "FR",
            "birth": 1970,
        },
        {"p": "http://www.wikidata.org/entity/Q1", "pLabel": "Al", "year": 1999, "genderLabel": "male"},
    ]

    def wd(url, headers, timeout):
        assert "wd:Q10536251" in query_of(url)
        return aimg.http.Response(
            url,
            200,
            sparql_answer(
                ["p", "pLabel", "year", "genderLabel", "countryLabel", "iso2", "birth", "death"], rows
            ),
        )

    with aimg.http.use_transport(wd):
        a = aimg.awards("international_photography_awards")
    assert a["person"].tolist() == ["Al", "Bea"]
    bea = a.iloc[1]
    assert bea["citizenship"] == "Spain; France" and bea["citizenship_iso2"] == "ES; FR"
    assert bea["birth"] == 1970 and bea["award_wikidata"] == "Q10536251"
    with pytest.raises(ValueError, match="Unknown award"):
        aimg.awards("nobel")


def test_members_of_agencies():
    def wd(url, headers, timeout):
        q = query_of(url)
        assert "wd:Q372899" in q and "P463" in q and "P108" in q
        return aimg.http.Response(
            url,
            200,
            sparql_answer(
                ["p", "pLabel", "start", "end", "genderLabel", "countryLabel", "iso2", "birth", "death"],
                [
                    {
                        "p": "http://www.wikidata.org/entity/Q9",
                        "pLabel": "Ina",
                        "start": 1955,
                        "end": 1970,
                        "genderLabel": "female",
                        "countryLabel": "Austria",
                    }
                ],
            ),
        )

    with aimg.http.use_transport(wd):
        m = aimg.members("magnum")
    assert m.loc[0, "wikidata"] == "Q9" and m.loc[0, "start"] == 1955 and m.loc[0, "agency"] == "magnum"
    with aimg.http.use_transport(lambda u, h, t: aimg.http.Response(u, 200, sparql_answer(["p"], []))):
        empty = aimg.members("Q123")
    assert empty.empty and "person" in empty.columns


# Bulk files ---------------------------------------------------------------------------


def test_bulk_moma_met_and_cma(tmp_path):
    moma = aimg.bulk("moma", FIXTURES / "moma_sample.csv")
    assert moma["photo_id"].tolist() == ["moma:900001", "moma:900002"]
    assert moma.loc[0, "photographer_gender"] == "female" and moma.loc[0, "photographer_birth"] == 1901
    assert (moma["reuse"] == "restricted").all()

    met = pd.DataFrame(
        [
            {
                "Object ID": "1",
                "Department": "Photographs",
                "Title": "Pier",
                "Is Public Domain": "True",
                "Artist Display Name": "Ana|Ben",
                "Artist Wikidata URL": "https://www.wikidata.org/wiki/Q5|",
                "Artist Gender": "Female|",
                "Artist Begin Date": "1880",
                "Artist End Date": "9999",
                "Object Date": "ca. 1910",
                "Object Begin Date": "1905",
                "Object End Date": "1915",
                "Medium": "Gelatin silver print",
                "Dimensions": "20 x 25 cm",
                "Tags": "Boats|Sea",
            },
            {"Object ID": "2", "Department": "Paintings", "Title": "Not a photograph"},
        ]
    )
    met.to_csv(tmp_path / "MetObjects.csv", index=False)
    t = aimg.bulk("met", tmp_path / "MetObjects.csv")
    r = t.iloc[0]
    assert len(t) == 1 and r["photographer"] == "Ana" and r["photographer_wikidata"] == "Q5"
    assert r["photographer_gender"] == "female" and pd.isna(r["photographer_death"])
    assert r["reuse"] == "open" and r["process"] == "gelatin_silver" and r["subjects"] == "Boats; Sea"

    cma = pd.DataFrame(
        [
            {
                "id": "7",
                "type": "Photograph",
                "title": "Dock",
                "share_license_status": "CC0",
                "creators": "[{'description': 'Ana Example (American, 1900-1990)', 'role': 'artist'}]",
                "creation_date": "1935",
                "creation_date_earliest": "1935",
                "creation_date_latest": "1935",
                "technique": "gelatin silver print",
                "image_web": "https://example.org/7.jpg",
            },
        ]
    )
    cma.to_csv(tmp_path / "data.csv", index=False)
    c = aimg.bulk("cma", tmp_path / "data.csv", max_results=1).iloc[0]
    assert c["photographer"] == "Ana Example" and c["photographer_nationality"] == "American"
    assert c["image_url"] == "https://example.org/7.jpg" and c["reuse"] == "open"
    with pytest.raises(ValueError):
        aimg.bulk("louvre")


def test_bulk_downloads_once_to_the_cache(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(aimg.bulkfiles, "_cache_dir", lambda: tmp_path)

    def fake_download(url, dest):
        calls.append(url)
        dest.write_bytes((FIXTURES / "moma_sample.csv").read_bytes())

    monkeypatch.setattr(aimg.bulkfiles, "_download", fake_download)
    with pytest.warns(UserWarning, match="Downloading"):
        assert len(aimg.bulk("moma")) == 2
    assert len(aimg.bulk("moma")) == 2 and len(calls) == 1


# Web harvesting -----------------------------------------------------------------------

CONTACT = "researcher@example.org"
BASIS = "Text and data mining for scientific research (EU Directive 2019/790, art. 3)"


def wpp_site(robots="User-agent: *\nAllow: /\n"):
    listing = "https://www.worldpressphoto.org/collection/photocontest/2025/europe"
    sitemap = (
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"<url><loc>{listing}</loc></url>"
        "<url><loc>https://www.worldpressphoto.org/collection/photocontest/2021/europe</loc></url>"
        "</urlset>"
    )
    pages = {
        "https://www.worldpressphoto.org/robots.txt": robots,
        "https://www.worldpressphoto.org/sitemap.xml": sitemap,
        listing: load_text("wpp_listing.html"),
    }

    def site(url, headers, timeout):
        assert CONTACT in headers["User-Agent"]
        if url in pages:
            return aimg.http.Response(url, 200, pages[url].encode())
        if "/photo-contest/" in url:
            return aimg.http.Response(url, 200, load_text("wpp_detail.html").encode())
        if url == "https://www.worldpressphoto.org":
            return aimg.http.Response(url, 200, b"<html></html>")
        return aimg.http.Response(url, 404, b"")

    return site


def test_world_press_photo_recipe():
    with aimg.http.use_transport(wpp_site()):
        t = aimg.web("world_press_photo", contact=CONTACT, legal_basis=BASIS, years=[2025], delay=0)
    assert len(t) == 2 and (t["source"] == "world_press_photo").all()
    r = t.iloc[0]
    assert r["photographer"] == "Ana Example" and r["photographer_birth"] == 1985
    assert r["award"] == "2025 Photo Contest - Europe - Singles" and r["keywords"] == "Europe"
    assert r["camera"] == "Example Camera X" and r["iso"] == "800" and r["country"] == "PT"
    assert r["legal_basis"] == BASIS and r["tdm_reservation"] == "none" and r["reuse"] == "restricted"
    assert aimg.http._settings.contact != CONTACT  # the contact is used for this harvest only
    with aimg.http.use_transport(wpp_site()), pytest.warns(UserWarning, match="No contest pages"):
        assert aimg.web("world_press_photo", contact=CONTACT, legal_basis=BASIS, years=[1990], delay=0).empty


def test_web_refuses_without_contact_basis_or_permission():
    with pytest.raises(ValueError, match="contact"):
        aimg.web("world_press_photo", contact="", legal_basis=BASIS)
    with pytest.raises(ValueError, match="legal_basis"):
        aimg.web("world_press_photo", contact=CONTACT, legal_basis=" ")
    with pytest.raises(ValueError, match="recipe"):
        aimg.web("flickr", contact=CONTACT, legal_basis=BASIS)
    with (
        aimg.http.use_transport(wpp_site("User-agent: *\nDisallow: /\n")),
        pytest.raises(aimg.ArchiveError, match="robots"),
    ):
        aimg.web("world_press_photo", contact=CONTACT, legal_basis=BASIS, delay=0)


def test_generic_recipe_respects_robots_and_tdm():
    page = load_text("generic_page.html")
    site = {
        "https://example.org/robots.txt": "User-agent: *\nDisallow: /private\n",
        "https://example.org/.well-known/tdmrep.json": '[{"location": "/reserved/*", "tdm-reservation": 1}]',
        "https://example.org/photo/1": page,
        "https://example.org/private/2": page,
        "https://example.org/reserved/3": page,
        "https://example.org/sitemap.xml": (
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            "<url><loc>https://example.org/photo/1</loc></url><url><loc>https://example.org/about</loc></url>"
            "</urlset>"
        ),
    }

    def fetch(url, headers, timeout):
        if url in site:
            kind = "text/html" if "/photo" in url or "/private" in url or "/reserved" in url else "text/plain"
            return aimg.http.Response(url, 200, site[url].encode(), {"Content-Type": kind})
        return aimg.http.Response(url, 404, b"")

    urls = ["https://example.org/photo/1", "https://example.org/private/2", "https://example.org/reserved/3"]
    with (
        aimg.http.use_transport(fetch),
        pytest.warns(UserWarning, match="1 disallowed by robots.txt, 1 with a TDM"),
    ):
        t = aimg.web("generic", contact=CONTACT, legal_basis="Teaching", urls=urls, delay=0)
    assert t["url"].tolist() == ["https://example.org/photo/1"]
    assert t.loc[0, "photographer"] == "Ana Example" and t.loc[0, "reuse"] == "attribution"
    with aimg.http.use_transport(fetch), pytest.warns(UserWarning, match="1 disallowed"):
        research = aimg.web("generic", contact=CONTACT, legal_basis=BASIS, urls=urls, delay=0)
    assert len(research) == 2 and research.loc[1, "tdm_reservation"] == "reserved"
    with aimg.http.use_transport(fetch):
        from_map = aimg.web(
            "generic",
            contact=CONTACT,
            legal_basis=BASIS,
            delay=0,
            sitemap="https://example.org/sitemap.xml",
            pattern="/photo/",
        )
    assert from_map["url"].tolist() == ["https://example.org/photo/1"]
    with pytest.raises(ValueError, match="urls or a sitemap"):
        aimg.web("generic", contact=CONTACT, legal_basis=BASIS)


def test_sitemap_images_and_indexes():
    index = (
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<sitemap><loc>https://example.org/s1.xml</loc></sitemap></sitemapindex>"
    )
    child = (
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">'
        "<url><loc>https://example.org/photo/1</loc><image:image><image:loc>https://example.org/1.jpg</image:loc>"
        "<image:title>Harbour</image:title><image:caption>Genoa at night</image:caption>"
        "<image:license>https://creativecommons.org/publicdomain/zero/1.0/</image:license></image:image></url>"
        "<url><loc>https://example.org/private/2</loc><image:image><image:loc>https://example.org/2.jpg"
        "</image:loc></image:image></url></urlset>"
    )
    site = {
        "https://example.org/robots.txt": "User-agent: *\nDisallow: /private\n",
        "https://example.org/sitemap.xml": index,
        "https://example.org/s1.xml": child,
    }

    def fetch(url, headers, timeout):
        return aimg.http.Response(url, 200 if url in site else 404, site.get(url, "").encode())

    with aimg.http.use_transport(fetch):
        t = aimg.web(
            "generic",
            contact=CONTACT,
            legal_basis=BASIS,
            sitemap="https://example.org/sitemap.xml",
            images=True,
            delay=0,
        )
    assert t["image_url"].tolist() == ["https://example.org/1.jpg"]
    assert t.loc[0, "caption"] == "Genoa at night" and t.loc[0, "reuse"] == "open"
    with pytest.raises(ValueError, match="sitemap"):
        aimg.web("generic", contact=CONTACT, legal_basis=BASIS, images=True)
    with pytest.raises(aimg.ArchiveError, match="site map"):
        webpages._sitemap_locs("not xml")


def test_page_metadata_and_countries():
    m = aimg.page_metadata(load_text("generic_page.html"), "https://www.example.org/photo/1")
    assert (
        m["source"] == "example.org"
        and m["title"] == "Harbour at Night"
        and m["place_text"] == "Genoa, Italy"
    )
    bare = aimg.page_metadata(
        '<html><head><title>Plain</title><meta property="og:image" content="https://x.org/a.jpg">'
        '<script type="application/ld+json">{broken</script></head></html>',
        "https://x.org/p",
    )
    assert bare["title"] == "Plain" and bare["image_url"] == "https://x.org/a.jpg"
    assert webpages.country_in_text("From Lisbon, Portugal to Madrid, Spain") == "ES"
    assert webpages.country_in_text(None) is None
    assert set(aimg.recipes()["recipe"]) == {"world_press_photo", "generic"}


def test_sources_list_the_new_archives():
    s = aimg.sources().set_index("id")
    assert s.loc["getty", "status"] == "available" and s.loc["getty_images", "status"] == "not_available"
    assert s.loc["magnum", "status"] == "partial" and "bulk" in s.loc["met", "modes"]


def test_cli_new_commands(capsys, monkeypatch):
    assert main(["bulk", "moma", "--file", str(FIXTURES / "moma_sample.csv")]) == 0
    assert "moma:900001" in capsys.readouterr().out
    answer = sparql_answer(
        ["p", "pLabel", "year"], [{"p": "http://www.wikidata.org/entity/Q1", "pLabel": "Al", "year": 2000}]
    )
    with aimg.http.use_transport(lambda u, h, t: aimg.http.Response(u, 200, answer)):
        assert main(["awards", "hasselblad"]) == 0 and "Al" in capsys.readouterr().out
        assert main(["members", "magnum"]) == 0
    monkeypatch.setattr(aimg.http._settings, "contact", None)
    assert main(["web", "world_press_photo", "--legal-basis", BASIS]) == 1
    assert "contact" in capsys.readouterr().err


def test_bulk_download_streams_and_fails_cleanly(tmp_path, monkeypatch):
    import requests

    class Fake:
        def __init__(self, status, etag="v1"):
            self.status_code = status
            self.headers = {"etag": etag, "content-length": "8"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def iter_content(self, chunk_size):
            yield b"a,b\n"
            yield b"1,2\n"

    seen = {}

    def fake_get(url, headers, stream, timeout):
        seen["ua"] = headers["User-Agent"]
        return Fake(200 if url.endswith("ok.csv") else 500)

    monkeypatch.setattr(requests, "get", fake_get)
    dest = tmp_path / "sub" / "ok.csv"
    aimg.bulkfiles._download("https://example.org/ok.csv", dest)
    assert dest.read_bytes() == b"a,b\n1,2\n" and "archive-image" in seen["ua"]
    with pytest.raises(aimg.ArchiveError, match="HTTP 500"):
        aimg.bulkfiles._download("https://example.org/bad.csv", tmp_path / "bad.csv")
    assert not (tmp_path / "bad.csv").exists()
    # update=True asks the server (HEAD) and downloads again only when the version changed
    head = {"etag": "v1"}
    monkeypatch.setattr(requests, "head", lambda url, **k: Fake(200, head["etag"]))
    assert not aimg.bulkfiles._changed("https://example.org/ok.csv", dest)
    head["etag"] = "v2"
    assert aimg.bulkfiles._changed("https://example.org/ok.csv", dest)
    assert aimg.bulkfiles._changed("https://example.org/ok.csv", tmp_path / "never.csv")


def test_bulk_nga_joins_its_files(tmp_path):
    t = aimg.bulk("nga", FIXTURES / "nga")
    assert len(t) == 2  # the painting in objects.csv is left out
    r = t.set_index("photo_id").loc["nga:71832"]
    assert r["title"] == "The Lone Lagoon" and r["photographer"] == "Peter Henry Emerson"
    assert r["photographer_nationality"] == "British" and r["reuse"] == "open"
    assert r["image_url"].startswith("https://api.nga.gov/iiif/") and r["photographer_wikidata"].startswith(
        "Q"
    )
    with pytest.raises(FileNotFoundError, match=r"objects\.csv"):
        aimg.bulk("nga", tmp_path)


def test_bulk_keeps_the_table_once_read(monkeypatch):
    calls = []
    real = aimg.bulkfiles._bulk_nga
    monkeypatch.setattr(aimg.bulkfiles, "_bulk_nga", lambda *a: calls.append(a) or real(*a))
    first = aimg.bulk("nga", FIXTURES / "nga")
    again = aimg.bulk("nga", FIXTURES / "nga", max_results=1)
    assert len(calls) == 1 and len(again) == 1 and again.loc[0, "photo_id"] == first.loc[0, "photo_id"]
    assert list(again.columns) == list(first.columns)
    aimg.bulk("nga", FIXTURES / "nga", cache=False)
    assert len(calls) == 2
    assert first.loc[0, "retrieved_at"].endswith("Z")  # when the files were obtained, not when read


def test_wpp_story_without_newsletter_invitation():
    from archive_image.webpages import _wpp_clean

    story = "He trains every day. Are you a photographer and/or passionate about press freedom? Sign up."
    assert _wpp_clean(story) == "He trains every day."
    assert _wpp_clean("Are you a photographer? Sign up.") is None and _wpp_clean(None) is None


def test_nga_dates_prefer_the_displayed_date():
    from archive_image.bulkfiles import _nga_dates

    # The NGA gives 1819-1869 as begin and end years of a print it dates 1855.
    assert _nga_dates({"displaydate": "1855", "beginyear": 1819, "endyear": 1869}) == {
        "date_start": 1855,
        "date_end": 1855,
    }
    assert _nga_dates({"displaydate": "undated", "beginyear": 1900, "endyear": 1910}) == {
        "date_start": 1900,
        "date_end": 1910,
    }


def test_process_comes_from_the_medium_before_the_title():
    t = aimg.new_table(
        [
            {
                "source": "x",
                "source_id": "1",
                "title": "La Soupe de Daguerre",
                "medium": "12 chromogenic prints",
            },
            {
                "source": "x",
                "source_id": "2",
                "title": "A daguerreotype portrait",
                "medium": "unknown support",
            },
        ]
    )
    assert t["process"].tolist() == ["chromogenic", "daguerreotype"]
