import json
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest

import archive_image as aimg
from archive_image.wikidata import _life_years, clean_name


def claim(prop_value):
    if isinstance(prop_value, int):
        return {"mainsnak": {"datavalue": {"value": {"time": f"+{prop_value}-01-01T00:00:00Z"}}}}
    if prop_value.startswith("Q"):
        return {"mainsnak": {"datavalue": {"value": {"id": prop_value}}}}
    return {"mainsnak": {"datavalue": {"value": prop_value}}}


def person(label, occupation, birth, death, gender="Q6581097", country="Q145", ulan=None, aliases=()):
    claims = {
        "P31": [claim("Q5")],
        "P106": [claim(occupation)],
        "P569": [claim(birth)],
        "P570": [claim(death)],
        "P21": [claim(gender)],
        "P27": [claim(country)],
    }
    if ulan:
        claims["P245"] = [claim(ulan)]
    return {
        "labels": {"en": {"value": label}},
        "aliases": {"en": [{"value": a} for a in aliases]},
        "descriptions": {"en": {"value": f"{label}, test person"}},
        "claims": claims,
    }


ENTITIES = {
    "Q1": person("John Thomson", "Q33231", 1837, 1921, ulan="500001"),
    "Q2": person("John Thomson", "Q82955", 1780, 1852),  # a politician
    "Q3": person("Anna Atkins", "Q33231", 1799, 1871, gender="Q6581072"),
    "Q4": person("Anna Atkins", "Q33231", 1950, 2020),  # a namesake photographer
    "Q5": {"labels": {"en": {"value": "Thomson"}}, "claims": {"P31": [claim("Q4167410")]}},  # not a person
    "Q9": person("Mary Example", "Q1028181", 1900, 1980, gender="Q6581072", country="Q142"),
    "Q6581097": {"labels": {"en": {"value": "male"}}},
    "Q6581072": {"labels": {"en": {"value": "female"}}},
    "Q145": {"labels": {"en": {"value": "United Kingdom"}}},
    "Q142": {"labels": {"en": {"value": "France"}}},
}
SEARCH = {
    "John Thomson": ["Q2", "Q5"],
    "Anna Atkins": ["Q3", "Q4"],
    "Mary Example": ["Q9"],
    "Nobody Here": [],
}
PHOTOGRAPHERS = {"John Thomson": ["Q1"], "Anna Atkins": ["Q3", "Q4"]}


def wikidata(url, headers, timeout):
    q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    if q["action"] == "wbsearchentities":
        body = {"search": [{"id": i} for i in SEARCH.get(q["search"], [])]}
    elif q["action"] == "query":
        name = q["srsearch"].split(" haswbstatement")[0]
        body = {"query": {"search": [{"title": i} for i in PHOTOGRAPHERS.get(name, [])]}}
    else:
        body = {"entities": {i: ENTITIES[i] for i in q["ids"].split("|") if i in ENTITIES}}
    return aimg.http.Response(url, 200, json.dumps(body).encode())


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Williams, Byrd M. (Byrd Moore), 1872-1951", ("Byrd M Williams", 1872, 1951)),
        ("Talbot, William Henry Fox", ("William Henry Fox Talbot", None, None)),
        ("Smith, John, Jr.", ("Smith, John, Jr", None, None)),
        ("Nadar\nFrench, 1820-1910", ("Nadar", None, None)),
        ("Unknown photographer", (None, None, None)),
        ("Anónimo", (None, None, None)),
        (None, (None, None, None)),
    ],
)
def test_clean_name(raw, expected):
    assert clean_name(raw) == expected


def test_life_years():
    assert _life_years(None, "Scottish, 1837–1921") == (1837, 1921)
    assert _life_years("American, born 1950") == (1950, None)
    assert _life_years("no dates") == (None, None)


def test_link_and_fill_makers():
    table = aimg.new_table(
        [
            {
                "source": "x",
                "source_id": "1",
                "photographer": "John Thomson",
                "photographer_bio": "Scottish, 1837-1921",
            },
            {"source": "x", "source_id": "2", "photographer": "John Thomson"},
            {"source": "x", "source_id": "3", "photographer": "Anna Atkins"},
            {
                "source": "x",
                "source_id": "4",
                "photographer": "Mary Example",
                "photographer_nationality": "French",
            },
            {"source": "x", "source_id": "5", "photographer": "Nobody Here"},
            {
                "source": "x",
                "source_id": "6",
                "photographer": "Already Linked",
                "photographer_wikidata": "Q9",
            },
            {"source": "x", "source_id": "7", "photographer": "Anonymous"},
        ]
    )
    with aimg.http.use_transport(wikidata):
        links = aimg.link_makers(table, delay=0)
    by = links.set_index("photographer")
    assert by.loc["John Thomson", "status"] == "linked" and by.loc["John Thomson", "wikidata"] == "Q1"
    assert by.loc["John Thomson", "images"] == 2 and by.loc["John Thomson", "ulan"] == "500001"
    assert "same birth year" in by.loc["John Thomson", "reasons"]
    assert by.loc["Anna Atkins", "status"] == "ambiguous"  # two photographers with the same name, no dates
    assert by.loc["Mary Example", "status"] == "ambiguous"  # a painter, not a photographer: 0.65 < 0.7
    assert by.loc["Nobody Here", "status"] == "not found"
    assert by.loc["Already Linked", "score"] == 1.0 and by.loc["Already Linked", "label"] == "Mary Example"
    assert set(links["photographer"]) == {
        "John Thomson",
        "Anna Atkins",
        "Mary Example",
        "Nobody Here",
        "Already Linked",
    }

    filled = aimg.fill_makers(table, links)
    j = filled[filled["photographer"] == "John Thomson"].iloc[0]
    assert (j["photographer_wikidata"], j["photographer_gender"], j["photographer_nationality"]) == (
        "Q1",
        "male",
        "United Kingdom",
    )
    assert j["photographer_birth"] == 1837 and j["photographer_ulan"] == "500001"
    assert pd.isna(filled[filled["photographer"] == "Anna Atkins"].iloc[0]["photographer_wikidata"])

    links.loc[links["photographer"] == "Mary Example", "status"] = "linked"  # accepted after review
    mary = aimg.fill_makers(table, links)
    mary = mary[mary["photographer"] == "Mary Example"].iloc[0]
    assert mary["photographer_nationality"] == "French"  # the archive's value is kept
    assert mary["photographer_gender"] == "female"


def test_fill_makers_with_no_links(example):
    empty = pd.DataFrame(
        columns=["photographer", "status", "wikidata", "gender", "nationality", "birth", "death", "ulan"]
    )
    out = aimg.fill_makers(example, empty)
    assert out["photographer_wikidata"].equals(aimg.conform(example)["photographer_wikidata"])


def test_link_makers_survives_busy_search_and_failures(monkeypatch):
    monkeypatch.setattr(aimg.apis, "RETRY_SECONDS", 0)

    def flaky(url, headers, timeout):
        q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        if q["action"] == "query":  # the photographer search is too busy
            body = {"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy."}}
            return aimg.http.Response(url, 200, json.dumps(body).encode())
        if q.get("search") == "Nobody Here":
            return aimg.http.Response(url, 503, b"down")
        return wikidata(url, headers, timeout)

    table = aimg.new_table(
        [
            {
                "source": "x",
                "source_id": "1",
                "photographer": "John Thomson",
                "photographer_bio": "1837-1921",
            },
            {"source": "x", "source_id": "2", "photographer": "Nobody Here"},
        ]
    )
    with aimg.http.use_transport(flaky), pytest.warns(UserWarning) as caught:
        links = aimg.link_makers(table, delay=0)
    by = links.set_index("photographer")
    assert by.loc["Nobody Here", "status"] == "error" and "503" in by.loc["Nobody Here", "reasons"]
    assert by.loc["John Thomson", "status"] in ("linked", "ambiguous", "not found")  # searched by name only
    text = " ".join(str(w.message) for w in caught)
    assert "too busy" in text and "could not be searched" in text
