from pathlib import Path

import numpy as np
import pandas as pd

import archive_image as aimg
from archive_image.table import COLUMNS, NUMERIC_COLUMNS, empty_table


def test_schema_describes_every_column_once():
    s = aimg.schema()
    assert list(s["column"]) == list(COLUMNS)
    assert s["column"].is_unique
    assert set(s["group"]) >= {"identity", "rights", "provenance", "image"}
    assert (s["description"].str.len() > 0).all()


def test_schema_matches_photoarchive():
    # Written by pa_schema() in the R package photoarchive: same columns, same order.
    r = pd.read_csv(Path(__file__).parent / "parity" / "r" / "schema.csv")
    assert r["column"].tolist() == list(COLUMNS)
    assert r["group"].tolist() == aimg.schema()["group"].tolist()


def test_measures_are_described():
    m = aimg.measures()
    assert {"brightness", "qc_focus", "harmony", "tone_key", "dof_class"} <= set(m["column"])
    assert m["column"].is_unique


def test_empty_table_has_types():
    e = empty_table()
    assert len(e) == 0 and list(e.columns) == list(COLUMNS)
    for c in NUMERIC_COLUMNS:
        assert e[c].dtype == "float64"


def test_new_table_fills_converts_and_normalises():
    t = aimg.new_table(
        [
            {
                "source": "x",
                "source_id": 7,
                "title": "  A  ",
                "date_text": "ca. 1936",
                "medium": "Albumen print",
                "rights_uri": "http://creativecommons.org/publicdomain/zero/1.0/",
                "lat": "40.4",
                "unknown_key": 1,
            },
            {
                "source": "x",
                "source_id": "8",
                "photographer": "Unknown",
                "rights_text": "(c) someone",
                "date_start": 1900,
                "date_end": 1910,
            },
        ]
    )
    assert list(t.columns) == list(COLUMNS)
    assert t.loc[0, "photo_id"] == "x:7"
    assert t.loc[0, "title"] == "A"
    assert t.loc[0, "lat"] == 40.4
    assert (t.loc[0, "date_start"], t.loc[0, "date_end"], t.loc[0, "date_precision"]) == (
        1934,
        1938,
        "approximate",
    )
    assert t.loc[0, "process"] == "albumen" and t.loc[0, "process_aat"] == "300127121"
    assert t.loc[0, "reuse"] == "open" and t.loc[0, "rights_label"] == "CC0 1.0"
    assert t.loc[0, "attribution_text"].startswith("“A”")
    assert t.loc[1, "photographer"] is None
    assert t.loc[1, "reuse"] == "restricted"
    assert t.loc[1, "date_precision"] == "decade"


def test_new_table_without_normalising_and_empty():
    assert len(aimg.new_table([])) == 0
    t = aimg.new_table([{"source": "s", "source_id": "1"}], normalise=False)
    assert t.loc[0, "photo_id"] is None


def test_values_from_the_source_are_kept():
    t = aimg.new_table(
        [
            {
                "source": "s",
                "source_id": "1",
                "date_text": "1930s",
                "date_start": 1931,
                "date_precision": "year",
                "process": "digital",
                "reuse": "unknown",
                "rights_uri": "http://creativecommons.org/publicdomain/zero/1.0/",
            }
        ]
    )
    assert t.loc[0, "date_start"] == 1931 and t.loc[0, "date_end"] == 1939
    assert t.loc[0, "date_precision"] == "year"
    assert t.loc[0, "process"] == "digital"
    assert t.loc[0, "reuse"] == "unknown"


def test_booleans_and_numbers_become_text():
    t = aimg.new_table([{"source": "s", "source_id": np.int64(3), "tdm_reservation": False, "iso": 200.5}])
    assert t.loc[0, "source_id"] == "3"
    assert t.loc[0, "tdm_reservation"] == "FALSE"
    assert t.loc[0, "iso"] == "200.5"


def test_combine_removes_repeats_and_keeps_extra_columns(example):
    extra = example.head(2).assign(note="x")
    out = aimg.combine(example, extra, "not a table")
    assert len(out) == len(example)
    assert "note" in out.columns
    assert len(aimg.combine()) == 0


def test_conform_reads_partial_tables():
    out = aimg.conform(pd.DataFrame({"title": ["a"], "date_start": ["1900"], "mine": [1]}))
    assert out.columns[: len(COLUMNS)].tolist() == list(COLUMNS)
    assert out.loc[0, "date_start"] == 1900.0 and out.columns[-1] == "mine"


def test_source_record_given_as_a_mapping_is_kept_as_json():
    import json

    t = aimg.new_table([{"source": "x", "source_id": "1", "source_record": {"a": [1, "é"]}}])
    assert json.loads(t.loc[0, "source_record"]) == {"a": [1, "é"]}
