import math

import pandas as pd
import pytest

import image_archive as ia
from image_archive.normalise import parse_cm, parse_date


@pytest.mark.parametrize(
    ("text", "start", "end", "precision"),
    [
        ("1936", 1936, 1936, "year"),
        ("ca. 1936", 1934, 1938, "approximate"),
        ("c.1936", 1934, 1938, "approximate"),
        ("1936?", 1934, 1938, "approximate"),
        ("hacia 1920", 1918, 1922, "approximate"),
        ("1930s", 1930, 1939, "decade"),
        ("1876-77", 1876, 1877, "range"),
        ("1919/20", 1919, 1920, "range"),
        ("1850–1860", 1850, 1860, "range"),
        ("July 28, 1845", 1845, 1845, "year"),
        ("before 1900", 1890, 1900, "approximate"),
        ("after 1945", 1945, 1955, "approximate"),
        ("19th century", 1800, 1899, "century"),
        ("early 20th century", 1900, 1949, "century"),
        ("late 19th century", 1850, 1899, "century"),
        ("mid 19th century", 1825, 1875, "century"),
        ("s. XIX", 1800, 1899, "century"),
        ("siglo XX", 1900, 1999, "century"),
        ("XIXe siècle", 1800, 1899, "century"),
        ("1854, printed 1979", 1854, 1979, "range"),
    ],
)
def test_parse_dates(text, start, end, precision):
    d = parse_date(text)
    assert (d.start, d.end, d.precision) == (start, end, precision)


@pytest.mark.parametrize("text", [None, "", "   ", "n.d.", "undated", float("nan")])
def test_parse_dates_missing(text):
    d = parse_date(text)
    assert d.start is None and d.precision is None


def test_parse_dates_table():
    t = ia.parse_dates(["1936", None])
    assert t.columns.tolist() == ["text", "start", "end", "precision"]
    assert t.loc[0, "start"] == 1936 and math.isnan(t.loc[1, "start"])
    assert pd.isna(t.loc[1, "text"])


@pytest.mark.parametrize(
    ("medium", "process", "colour"),
    [
        ("Albumen silver print from glass negative", "albumen", "bw"),
        ("gelatina de plata", "gelatin_silver", "bw"),
        ("Gelatin silver print", "gelatin_silver", "bw"),
        ("Chromogenic print", "chromogenic", "colour"),
        ("Daguerreotype", "daguerreotype", "bw"),
        ("Cianotipo", "cyanotype", "toned"),
        ("Autochrome", "autochrome", "colour"),
        ("Polaroid", "instant", "colour"),
        ("papel salado", "salted_paper", "bw"),
        ("oil on canvas", None, None),
        (None, None, None),
    ],
)
def test_classify_process(medium, process, colour):
    r = ia.classify_process([medium]).iloc[0]
    assert r["process"] == process and r["colour"] == colour


def test_process_without_aat_identifier():
    r = ia.classify_process(["chromogenic print"]).iloc[0]
    assert r["aat"] is None


def test_processes_vocabulary():
    p = ia.processes()
    assert {"id", "en", "es", "aat", "colour", "patterns"} <= set(p.columns)
    assert "_rx" not in p.columns
    assert p["id"].is_unique


@pytest.mark.parametrize(
    ("statement", "label", "reuse"),
    [
        ("http://creativecommons.org/publicdomain/zero/1.0/", "CC0 1.0", "open"),
        ("CC0", "CC0 1.0", "open"),
        ("Public domain", "Public domain", "open"),
        ("Dominio público", "Public domain", "open"),
        ("http://rightsstatements.org/vocab/InC/1.0/", "In Copyright", "restricted"),
        ("http://rightsstatements.org/vocab/NoC-US/1.0/", "No Copyright - United States", "open"),
        (
            "http://rightsstatements.org/vocab/InC-NC/1.0/",
            "In Copyright - Non-Commercial Use Permitted",
            "non_commercial",
        ),
        ("https://creativecommons.org/licenses/by-sa/4.0/", "CC BY-SA", "attribution"),
        ("https://creativecommons.org/licenses/by-nc/4.0/", "CC BY-NC", "non_commercial"),
        ("CC BY 4.0", "CC BY", "attribution"),
        ("(c) The photographer", "In copyright", "restricted"),
        ("No known copyright restrictions", "No known copyright restrictions", "open"),
        ("Ask the archive", None, "unknown"),
        (None, None, "unknown"),
    ],
)
def test_classify_rights(statement, label, reuse):
    r = ia.classify_rights([statement]).iloc[0]
    assert r["label"] == label and r["reuse"] == reuse


def test_rights_vocabulary():
    v = ia.normalise.rights_vocabulary()
    assert {"pattern", "rights_label", "reuse"} == set(v.columns)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Image: 16.2 x 20,4 cm", (16.2, 20.4)),
        ("14 × 10.6 cm (plate)", (14.0, 10.6)),
        ("5 x 7 in.", (None, None)),
        (None, (None, None)),
    ],
)
def test_parse_cm(text, expected):
    assert parse_cm(text) == expected


def test_full_dates_are_not_read_as_ranges():
    got = ia.parse_dates(["1905-07-01", "2005-07-12", "1905/07/01", "1876-77", "1910-12"])
    assert got["start"].tolist() == [1905, 2005, 1905, 1876, 1910]
    assert got["end"].tolist() == [1905, 2005, 1905, 1877, 1912]
