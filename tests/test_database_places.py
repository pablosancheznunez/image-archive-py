import json
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest

import image_archives as ia
from image_archives.places import _queries


def _entity(qid, label, lat=None):
    claims = {}
    if lat is not None:
        claims["P625"] = [{"mainsnak": {"datavalue": {"value": {"latitude": lat, "longitude": lat + 100}}}}]
    return {"id": qid, "labels": {"en": {"value": label}}, "claims": claims}


ENTITIES = {
    "Q90": _entity("Q90", "Paris", 48.85),
    "Q35765": _entity("Q35765", "Osaka", 34.69),
    "Q1": _entity("Q1", "Osaka (band)"),  # no coordinates: skipped
}
SEARCH = {"Osaka": ["Q1", "Q35765"], "Paris": ["Q90"]}


def wikidata(url, headers, timeout):
    q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    if q["action"] == "wbsearchentities":
        hits = [{"id": i} for i in SEARCH.get(q["search"], [])]
        return ia.http.Response(url, 200, json.dumps({"search": hits}).encode())
    ids = q["ids"].split("|")
    return ia.http.Response(
        url, 200, json.dumps({"entities": {i: ENTITIES[i] for i in ids if i in ENTITIES}}).encode()
    )


def test_place_queries():
    assert _queries("Kamagasaki (Osaka)") == ["Kamagasaki (Osaka)", "Kamagasaki", "Osaka"]
    assert _queries("New York, NY") == ["New York, NY", "New York"]
    assert _queries("[Madrid?]") == ["Madrid"]


def test_geocode_by_id_then_by_name():
    t = ia.new_table(
        [
            {"photo_id": "a", "place_wikidata": "http://www.wikidata.org/entity/Q90"},
            {"photo_id": "b", "place_text": "Kamagasaki (Osaka)"},
            {"photo_id": "c", "place_text": "Kamagasaki (Osaka)"},
            {"photo_id": "d", "place_text": "Atlantis"},
            {"photo_id": "e", "place_text": "Paris", "lat": 1.0, "lon": 2.0},
        ]
    )
    asked = []

    def transport(url, headers, timeout):
        asked.append(url)
        return wikidata(url, headers, timeout)

    with ia.http.use_transport(transport):
        out = ia.geocode(t, delay=0).set_index("photo_id")
    assert (out.loc["a", "lat"], out.loc["a", "geo_source"], out.loc["a", "geo_match"]) == (
        48.85,
        "wikidata:Q90",
        "Paris",
    )
    assert out.loc["b", "geo_source"] == "wikidata:Q35765" and out.loc["b", "lon"] == pytest.approx(134.69)
    assert out.loc["c", "geo_match"] == "Osaka"
    assert pd.isna(out.loc["d", "lat"]) and pd.isna(out.loc["d", "geo_source"])
    assert (out.loc["e", "lat"], out.loc["e", "geo_source"]) == (1.0, "record")
    # each distinct place is searched once
    assert sum("search=Osaka" in u for u in asked) == 1


def test_geocode_falls_back_on_a_named_nominatim():
    t = ia.new_table([{"photo_id": "d", "place_text": "Atlantis"}])

    def transport(url, headers, timeout):
        if url.startswith("https://geo.example.org/"):
            assert "q=Atlantis" in url
            return ia.http.Response(
                url,
                200,
                json.dumps([{"lat": "10.5", "lon": "-20", "display_name": "Atlantis, Nowhere"}]).encode(),
            )
        return wikidata(url, headers, timeout)

    with ia.http.use_transport(transport):
        out = ia.geocode(t, nominatim="https://geo.example.org", delay=0)
    assert out.loc[0, ["lat", "lon", "geo_source", "geo_match"]].tolist() == [
        10.5,
        -20.0,
        "nominatim",
        "Atlantis, Nowhere",
    ]


def test_sql_and_duckdb_file(tmp_path):
    pytest.importorskip("duckdb")
    photos = pd.DataFrame({"photo_id": ["a", "b", "c"], "institution": ["Met", "Met", "AIC"]})
    measures = pd.DataFrame({"photo_id": ["a", "b", "c"], "brightness": [0.2, 0.4, 0.9]})
    n = ia.sql("SELECT institution, count(*) AS n FROM photos GROUP BY 1 ORDER BY 1", photos=photos)
    assert n.to_dict("records") == [{"institution": "AIC", "n": 1}, {"institution": "Met", "n": 2}]
    got = ia.sql("SELECT photo_id FROM photos WHERE institution = ?", params=["AIC"], photos=photos)
    assert got["photo_id"].tolist() == ["c"]
    measures.to_parquet(tmp_path / "m.parquet")
    avg = ia.sql(f"SELECT avg(brightness) AS b FROM '{(tmp_path / 'm.parquet').as_posix()}'")
    assert avg["b"].iloc[0] == pytest.approx(0.5)
    db = ia.to_duckdb(tmp_path / "study.duckdb", photos=photos, measures=measures)
    joined = ia.sql(
        "SELECT institution, avg(brightness) AS b FROM photos JOIN measures USING (photo_id) GROUP BY 1 ORDER BY 1",
        database=db,
    )
    assert joined["b"].round(2).tolist() == [0.9, 0.3]
    ia.to_duckdb(db, replace=False, photos=photos.head(1))
    assert ia.sql("SELECT count(*) AS n FROM photos", database=db)["n"].iloc[0] == 4
    with pytest.raises(ValueError):
        ia.sql("SELECT 1", **{"bad name": photos})
