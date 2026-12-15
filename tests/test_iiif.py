import json

import pytest
from conftest import load_json

import archive_image as aimg
from archive_image.iiif import iiif_value


def test_iiif_values_in_every_shape():
    assert iiif_value("plain") == "plain"
    assert iiif_value({"en": ["One", "Two"], "es": ["Uno"]}) == "One\nTwo"
    assert iiif_value({"fr": ["Un"]}) == "Un"
    assert iiif_value({"none": "x"}) == "x"
    assert iiif_value({}) is None
    assert iiif_value({"@value": "<b>bold</b>"}) == "bold"
    assert (
        iiif_value([{"@value": "Hola", "@language": "es"}, {"@value": "Hello", "@language": "en"}]) == "Hello"
    )
    assert iiif_value(["a", "b", "a"]) == "a\nb"
    assert iiif_value(None) is None
    assert iiif_value(3) == "3"


def test_image_url():
    assert (
        aimg.iiif_image_url("https://x.org/iiif/a/") == "https://x.org/iiif/a/full/!1024,1024/0/default.jpg"
    )
    assert aimg.iiif_image_url(None) is None
    assert aimg.iiif_image_url("s", "square", "max", "!90", "gray", "png") == "s/square/max/!90/gray.png"


def test_manifest_v3():
    t = aimg.parse_manifest(load_json("iiif_v3_manifest.json"), url="https://example.org/m.json")
    r = t.iloc[0]
    assert r["title"] == "Street market at dawn (synthetic)"
    assert r["photographer"] == "Ana Example" and r["date_text"] == "ca. 1936"
    assert r["process"] == "gelatin_silver" and r["reuse"] == "open"
    assert r["iiif_service"] == "https://example.org/iiif/img1"
    assert r["image_url"].endswith("/full/!1600,1600/0/default.jpg")
    assert r["access_mode"] == "iiif" and r["request_url"] == "https://example.org/m.json"
    pairs = json.loads(r["metadata_pairs"])
    assert any(p["label"] for p in pairs)


def test_manifest_v2_two_canvases():
    t = aimg.parse_manifest(load_json("iiif_v2_manifest.json"))
    assert len(t) == 2
    assert t["title"].tolist() == ["Travel album (synthetic) - f. 1", "Travel album (synthetic) - f. 2"]
    assert (t["process"] == "albumen").all()
    assert t.loc[0, "rights_label"] == "No Copyright - United States"


def test_read_iiif_with_annotations():
    v3 = load_json("iiif_v3_manifest.json")
    ann = load_json("iiif_v3_annotations.json")
    refs = [a.get("id") for c in v3["items"] for a in c.get("annotations", [])]
    responses = {"https://example.org/manifest.json": v3, **{r: ann for r in refs}}
    with aimg.http.use_transport(responses):
        t = aimg.read_iiif("https://example.org/manifest.json", annotations=True)
    assert len(t) == 1
    if refs:
        assert t.loc[0, "transcription"]


def test_collection_listing_and_follow():
    coll = load_json("iiif_collection.json")
    with aimg.http.use_transport({"https://example.org/coll.json": coll}):
        listing = aimg.read_iiif("https://example.org/coll.json")
    assert {"manifest", "label", "type"} <= set(listing.columns) and len(listing) >= 1
    manifests = listing.loc[listing["type"] == "Manifest", "manifest"].tolist()
    responses = {"https://example.org/coll.json": coll}
    if manifests:
        responses[manifests[0]] = load_json("iiif_v3_manifest.json")
    with aimg.http.use_transport(responses):
        t = aimg.read_iiif("https://example.org/coll.json", follow=True)
    assert len(t) == (1 if manifests else 0)


def test_annotations_v2_and_v3():
    a2 = aimg.read_annotations(load_json("iiif_v2_annotations.json"))
    a3 = aimg.read_annotations(load_json("iiif_v3_annotations.json"))
    assert a2.loc[0, "canvas"].endswith("/canvas/p1") and a2.loc[0, "w"] == 400
    assert len(a3) == 2 and set(a3["motivation"]) == {"supplementing", "commenting"}
    assert a3["text"].notna().all()


def test_annotation_without_region():
    a = aimg.read_annotations(
        {
            "items": [
                {
                    "motivation": "commenting",
                    "body": {"value": "Hi", "language": "en"},
                    "target": "https://x.org/canvas/1",
                }
            ]
        }
    )
    assert a.loc[0, "canvas"] == "https://x.org/canvas/1" and a.loc[0, "x"] is None


def test_build_manifest_roundtrip(tmp_path, example):
    out = aimg.build_manifest(
        example.head(3),
        tmp_path / "sel.json",
        id="https://example.org/sel",
        label="Early processes",
        summary="Three images",
    )
    m = json.loads(out.read_text(encoding="utf-8"))
    assert m["type"] == "Manifest" and len(m["items"]) == 3 and m["summary"]["en"] == ["Three images"]
    canvas = m["items"][0]
    assert canvas["width"] > 0 and canvas["rights"].startswith("https://creativecommons.org")
    body = canvas["items"][0]["items"][0]["body"]
    assert "service" in body
    back = aimg.parse_manifest(m)
    assert len(back) == 3 and back["iiif_service"].notna().all()


def test_build_manifest_needs_images(tmp_path, example):
    empty = example.head(1).assign(iiif_service=None, image_url=None)
    with pytest.raises(ValueError, match="No image"):
        aimg.build_manifest(empty, tmp_path / "x.json", id="https://x", label="x")


def test_maker_lines_and_other_date_labels():
    m = {
        "@context": "http://iiif.io/api/presentation/2/context.json",
        "@id": "https://x.org/m",
        "label": "A scene",
        "metadata": [
            {"label": "Artist / Maker", "value": "William Henry Fox Talbot\nEnglish, 1800-1877"},
            {"label": "Publication/creation", "value": "London : [1845]"},
        ],
        "sequences": [
            {
                "canvases": [
                    {
                        "@id": "https://x.org/c1",
                        "images": [
                            {
                                "resource": {
                                    "@id": "https://x.org/i.jpg",
                                    "service": {"@id": "https://x.org/iiif/i"},
                                }
                            }
                        ],
                    }
                ]
            }
        ],
    }
    r = aimg.parse_manifest(m).iloc[0]
    assert r["photographer"] == "William Henry Fox Talbot"
    assert r["photographer_bio"].endswith("1800-1877")
    assert r["date_start"] == 1845
    nav = {**m, "metadata": [], "navDate": "1951-01-01T00:00:00Z"}
    assert aimg.parse_manifest(nav).iloc[0]["date_start"] == 1951
