import json

import pytest
from conftest import load_json

import archive_image as aimg
from archive_image import apis

MET = "https://collectionapi.metmuseum.org/public/collection"

SMITHSONIAN = {
    "response": {
        "rowCount": 1,
        "rows": [
            {
                "id": "edanmdm-nmah_1",
                "title": "Street scene (synthetic)",
                "content": {
                    "descriptiveNonRepeating": {
                        "record_link": "https://collections.si.edu/1",
                        "data_source": "National Museum of American History",
                        "metadata_usage": {"access": "CC0"},
                        "online_media": {
                            "media": [
                                {
                                    "type": "Images",
                                    "thumbnail": "https://ids.si.edu/t",
                                    "content": "https://ids.si.edu/c",
                                    "usage": {"access": "CC0"},
                                }
                            ]
                        },
                    },
                    "freetext": {
                        "name": [{"label": "Photographer", "content": "Doe, Jane"}],
                        "date": [{"label": "Date", "content": "1930s"}],
                        "physicalDescription": [{"label": "Medium", "content": "gelatin silver print"}],
                        "objectType": [{"label": "Type", "content": "Photographs"}],
                    },
                    "indexedStructured": {"date": ["1930s"]},
                },
            }
        ],
    }
}

COMMONS = {
    "query": {
        "pages": {
            "1": {
                "index": 1,
                "pageid": 1,
                "title": "File:Harbour 1905.jpg",
                "imageinfo": [
                    {
                        "url": "https://upload.wikimedia.org/a.jpg",
                        "thumburl": "https://upload.wikimedia.org/thumb/a.jpg",
                        "descriptionurl": "https://commons.wikimedia.org/wiki/File:Harbour_1905.jpg",
                        "width": 800,
                        "height": 600,
                        "mime": "image/jpeg",
                        "extmetadata": {
                            "ObjectName": {"value": "Harbour"},
                            "Artist": {"value": "<a href='x'>Ann Example</a>"},
                            "DateTimeOriginal": {"value": "1905"},
                            "LicenseShortName": {"value": "Public domain"},
                            "LicenseUrl": {"value": ""},
                            "ImageDescription": {"value": "A <b>harbour</b>"},
                        },
                    }
                ],
            }
        }
    }
}


def test_unknown_source():
    with pytest.raises(ValueError, match="Unknown source"):
        aimg.search("louvre", "x")


def test_met_record():
    r = apis.normalise_met(load_json("met_object.json"))
    assert r["photographer"] == "Edouard Baldus" and r["photographer_wikidata"] == "Q71244"
    assert r["reuse"] == "open" and (r["height_cm"], r["width_cm"]) == (33.9, 44.8)


def test_met_search():
    responses = {
        f"{MET}/v1.1/search": load_json("met_search.json"),
        f"{MET}/v1/objects/265967": load_json("met_object.json"),
    }
    with aimg.http.use_transport(responses):
        t = aimg.search("met", "rocks", max_results=5, delay=0)
    assert len(t) == 1 and t.loc[0, "photo_id"] == "met:265967"
    assert t.loc[0, "process"] == "salted_paper"
    assert json.loads(t.loc[0, "source_record"])["objectID"] == 265967


def test_met_search_skips_missing_objects_and_filters_dates():
    responses = {
        f"{MET}/v1.1/search": {"total": 2, "objectIDs": [1, 265967]},
        f"{MET}/v1/objects/265967": load_json("met_object.json"),
    }
    with aimg.http.use_transport(responses):
        t = aimg.search("met", "rocks", delay=0, date_from=1850, date_to=1860)
        later = aimg.search("met", "rocks", delay=0, date_from=1990)
    assert len(t) == 1 and len(later) == 0


def test_aic_search():
    with aimg.http.use_transport(
        {"https://api.artic.edu/api/v1/artworks/search": load_json("aic_search.json")}
    ):
        t = aimg.search("aic", "york", max_results=1, delay=0)
        everything = aimg.search("aic", "york", object_type=None, delay=0)
    assert len(t) == 1 and len(everything) == 2
    r = t.iloc[0]
    assert r["photographer"] == "William Henry Fox Talbot" and r["reuse"] == "open"
    assert r["iiif_service"].startswith("https://www.artic.edu/iiif/2/")


def test_cma_search_and_open_only():
    with aimg.http.use_transport(
        {"https://openaccess-api.clevelandart.org/api/artworks/": load_json("cma_search.json")}
    ):
        t = aimg.search("cma", "street", delay=0, open_only=True)
    assert len(t) == 1
    assert t.loc[0, "photographer"] == "John Thomson" and t.loc[0, "photographer_nationality"] == "Scottish"


def test_europeana_needs_a_key_and_reads_items(monkeypatch):
    monkeypatch.delenv("EUROPEANA_API_KEY", raising=False)
    with pytest.raises(ValueError, match="API key"):
        aimg.search("europeana", "x")
    with aimg.http.use_transport(
        {"https://api.europeana.eu/record/v2/search.json": load_json("europeana_search.json")}
    ):
        t = aimg.search("europeana", "film", key="SECRET", delay=0)
    assert t.loc[0, "rights_uri"] == "http://rightsstatements.org/vocab/InC/1.0/"
    assert t.loc[0, "reuse"] == "restricted"
    assert "SECRET" not in t.loc[0, "request_url"]


def test_smithsonian_uses_demo_key_with_warning(monkeypatch):
    monkeypatch.delenv("SMITHSONIAN_API_KEY", raising=False)
    with (
        aimg.http.use_transport({"https://api.si.edu/openaccess/api/v1.0/": SMITHSONIAN}),
        pytest.warns(UserWarning, match="DEMO_KEY"),
    ):
        t = aimg.search("smithsonian", "street", delay=0)
    r = t.iloc[0]
    assert r["title"] == "Street scene (synthetic)" and r["reuse"] == "open"
    assert r["process"] == "gelatin_silver" and r["date_start"] == 1930


def test_commons_search():
    with aimg.http.use_transport({"https://commons.wikimedia.org/w/api.php": COMMONS}):
        t = aimg.search("commons", "harbour", delay=0)
    r = t.iloc[0]
    assert r["photographer"] == "Ann Example" and r["description"] == "A harbour"
    assert r["reuse"] == "open" and r["date_start"] == 1905
    assert r["image_thumbnail"].endswith("thumb/a.jpg")


def test_commons_retries_when_busy_and_reports_errors(monkeypatch):
    monkeypatch.setattr(apis, "RETRY_SECONDS", 0)
    busy = {"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy."}}
    answers = [busy, COMMONS]

    def transport(url, headers, timeout):
        return aimg.http.Response(url, 200, json.dumps(answers.pop(0)).encode())

    with aimg.http.use_transport(transport):
        assert len(aimg.search("commons", "harbour", delay=0)) == 1
    bad = {"error": {"code": "badvalue", "info": "Unrecognised value"}}
    with (
        aimg.http.use_transport({"https://commons.wikimedia.org/w/api.php": bad}),
        pytest.raises(aimg.ArchiveError, match="badvalue"),
    ):
        aimg.search("commons", "harbour", delay=0)


def test_smithsonian_skips_records_without_images_and_reports_errors():
    no_image = json.loads(json.dumps(SMITHSONIAN))
    del no_image["response"]["rows"][0]["content"]["descriptiveNonRepeating"]["online_media"]
    seen = []

    def transport(url, headers, timeout):
        seen.append(url)
        return aimg.http.Response(url, 200, json.dumps(no_image).encode())

    with aimg.http.use_transport(transport):
        assert len(aimg.search("smithsonian", "street", key="k", delay=0)) == 0
        aimg.search("smithsonian", "street", key="k", delay=0, object_type=None)
    assert "/category/art_design/search?" in seen[0] and "/v1.0/search?" in seen[-1]
    limit = {"error": {"code": "OVER_RATE_LIMIT", "message": "Too many requests"}}
    with (
        aimg.http.use_transport({"https://api.si.edu/": limit}),
        pytest.raises(aimg.ArchiveError, match="OVER_RATE_LIMIT"),
    ):
        aimg.search("smithsonian", "street", key="k", delay=0)
