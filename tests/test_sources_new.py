"""Rijksmuseum, Internet Archive and DPLA connectors, read through a fake transport."""

import json
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest
from conftest import load_json

import image_archive as ia

RIJKS_ID = "https://id.rijksmuseum.nl/200100940"


def test_rijksmuseum_reads_linked_art():
    asked = []

    def rijks(url, headers, timeout):
        asked.append((url, dict(headers)))
        if url.startswith(ia.apis.RIJKS_SEARCH):
            q = parse_qs(urlsplit(url).query)
            assert (
                q["type"] == ["photograph"] and q["title"] == ["straat"] and q["imageAvailable"] == ["true"]
            )
            page = {
                "orderedItems": [{"id": RIJKS_ID, "type": "HumanMadeObject"}] * 3,
                "next": {"id": url + "&pageToken=x"},
            }
            return ia.http.Response(url, 200, json.dumps(page).encode())
        assert url == RIJKS_ID
        return ia.http.Response(url, 200, json.dumps(load_json("rijksmuseum_object.json")).encode())

    with ia.http.use_transport(rijks):
        t = ia.search("rijksmuseum", "straat", max_results=2)
    assert len(t) == 2 and len([u for u, _ in asked if u == RIJKS_ID]) == 2
    assert asked[1][1]["Accept"] == "application/ld+json"
    r = t.iloc[0]
    assert r["title"] == "Twee Yakuza-leden op straat in Kamagasaki, Osaka"
    assert r["photographer"] == "Ed van der Elsken"
    assert (r["date_text"], r["date_start"]) == ("1960-02", 1960)
    assert r["accession"] == "RP-F-2019-299-6-7" and r["medium"] == "baryta paper"
    assert r["place_text"] == "Osaka" and r["classification"] == "photograph"
    assert r["reuse"] == "restricted" and pd.isna(r["image_url"])
    assert r["iiif_service"] == "https://iiif.micr.io/uzuRJ"
    assert r["image_thumbnail"] == "https://iiif.micr.io/uzuRJ/full/400,/0/default.jpg"
    assert r["credit_line"] == "On loan from Anneke Hilhorst, Warder"
    assert r["url"].startswith("https://www.rijksmuseum.nl/nl/collectie/object/RP-F-2019-299-6-7")
    assert r["height_cm"] == pytest.approx(19.6)


def test_internet_archive_search():
    def archive_org(url, headers, timeout):
        q = parse_qs(urlsplit(url).query)
        assert "mediatype:image" in q["q"][0] and "year:[1930 TO 1940]" in q["q"][0]
        docs = [
            {
                "identifier": "ccarm_009165",
                "title": "Carmel Dairy",
                "creator": "Unknown",
                "year": "1935",
                "description": ["Visit the site.", "Early street scene."],
                "subject": ["Streets", "Street photography"],
                "collection": ["harrisonmemoriallibrary", "americana"],
                "licenseurl": "http://creativecommons.org/publicdomain/mark/1.0/",
            }
        ]
        return ia.http.Response(url, 200, json.dumps({"response": {"numFound": 1, "docs": docs}}).encode())

    with ia.http.use_transport(archive_org):
        t = ia.search("internet_archive", "street", max_results=5, date_from=1930, date_to=1940)
    r = t.iloc[0]
    assert r["url"] == "https://archive.org/details/ccarm_009165" and r["date_start"] == 1935
    assert r["description"] == "Visit the site.\nEarly street scene."
    assert r["image_thumbnail"] == "https://archive.org/services/img/ccarm_009165"
    assert r["iiif_manifest"].endswith("/ccarm_009165/manifest.json")
    assert r["reuse"] == "open" and r["institution"] == "Internet Archive"


def test_named_oai_endpoint():
    assert ia.oai.ENDPOINTS["bvpb"].startswith("https://bvpb.mcu.es/")
