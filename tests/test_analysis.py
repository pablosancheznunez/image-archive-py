import json
import math

import numpy as np
import pandas as pd
import pytest

import image_archives as ia
from image_archives.analysis import _t_quantile, wilson


def test_decade_uses_the_middle_of_the_range():
    t = pd.DataFrame({"date_start": [1931, 1895, np.nan], "date_end": [1931, 1910, np.nan]})
    assert ia.decade(t).tolist() == ["1930s", "1900s", None]


def test_composition(example):
    c = ia.composition(example)
    assert c.notes["images"] == 20 and c.notes["undated_pct"] == 0
    assert c.processes["n"].sum() == 20 and c["processes"] is c.tables["processes"]
    assert {"by_period", "process_timeline", "photographers", "concentration"} <= set(c.tables)
    assert "processes" in dir(c) and "composition" in repr(c)
    with pytest.raises(AttributeError):
        _ = c.nothing
    by_source = ia.composition(example, by="source")
    assert set(by_source.by_period["group"]) == {"aic", "cma", "met"}
    with pytest.raises(ValueError, match="grouping"):
        ia.composition(example, by="not_a_column")


def test_representation_with_confidence_intervals(example):
    t = example.assign(photographer_gender=["female"] * 5 + ["male"] * 10 + [None] * 5)
    r = ia.representation(t, by="source")
    o = r.overall.set_index("gender")
    assert o.loc["male", "n"] == 10 and o.loc["(unknown)", "share_pct"] == 25
    assert (o["ci_low"] <= o["share_pct"]).all() and (o["share_pct"] <= o["ci_high"]).all()
    assert r.notes["missing_pct"] == 25
    assert len(ia.representation(example, attribute="nationality").overall) >= 1
    with pytest.raises(ValueError):
        ia.representation(example, attribute="age")


def test_wilson_interval():
    lo, hi = wilson(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-4) and hi == pytest.approx(0.7634, abs=1e-4)
    assert all(math.isnan(v) for v in wilson(0, 0))


@pytest.mark.parametrize(("df", "q"), [(1, 12.7062), (5, 2.5706), (10, 2.2281), (30, 2.0423), (200, 1.9719)])
def test_t_quantiles(df, q):
    assert _t_quantile(0.975, df) == pytest.approx(q, abs=1e-3)


def test_openness_and_public_domain_gap(example):
    t = example.copy()
    t.loc[t.index[0], ["reuse", "photographer_death"]] = ["restricted", 1880]
    o = ia.openness(t, year=2026)
    gap = o.public_domain_gap.set_index("source")
    assert gap.loc["aic", "likely_public_domain_not_open"] == 1
    assert {"reuse", "completeness"} <= set(o.tables)
    assert "70" in o.notes["rule"]


def test_compare_features_and_analysis_table(example):
    f = ia.features(example)
    c = ia.compare_features(example, f, by="source", variables=["brightness", "entropy"])
    assert set(c["source"]) == {"aic", "cma", "met"} and set(c["feature"]) == {"brightness", "entropy"}
    assert (c["ci_low"] <= c["mean"]).all() and (c["mean"] <= c["ci_high"]).all()
    by_mode = ia.compare_features(example, f, by="colour_mode")
    assert len(by_mode) >= 1
    a = ia.analysis_table(example, f, ia.qc(example))
    assert len(a) == 20 and {"decade", "brightness", "qc_focus"} <= set(a.columns)
    assert "source_record" not in a.columns and "file" not in a.columns
    with pytest.raises(ValueError, match="photo_id"):
        ia.analysis_table(example, pd.DataFrame({"x": [1]}))


def _parquet() -> bool:
    try:
        import pyarrow.parquet  # noqa: F401
    except ImportError:  # some managed Windows machines block the Parquet library
        return False
    return True


def test_export_formats_and_dictionary(tmp_path, example):
    files = ia.export(example, tmp_path / "photos.csv")
    assert [p.name for p in files] == ["photos.csv", "photos_dictionary.csv"]
    back = ia.read_table(files[0])
    assert list(back.columns[:5]) == list(ia.COLUMNS[:5]) and len(back) == 20
    assert back["source_record"].isna().all()
    for ext in ("tsv", "json", *(["parquet"] if _parquet() else [])):
        f = ia.export(example, tmp_path / f"photos.{ext}", include_record=True)[0]
        again = ia.read_table(f)
        assert len(again) == 20 and again.loc[0, "photo_id"] == example.loc[0, "photo_id"]
    assert (tmp_path / "photos_dictionary.csv").exists()
    if _parquet():
        assert (tmp_path / "photos_dictionary.csv").exists() and not (
            tmp_path / "photos_dictionary.parquet"
        ).exists()
    d = ia.dictionary(example)
    assert d.set_index("column").loc["title", "filled_pct"] == 100
    with pytest.raises(ValueError, match="format"):
        ia.export(example, tmp_path / "x.xlsx")
    bom = ia.export(example, tmp_path / "excel.csv", excel=True, with_dictionary=False)[0]
    assert bom.read_bytes().startswith(b"\xef\xbb\xbf")


def test_export_analysis_folder(tmp_path, example):
    files = ia.export(ia.composition(example), tmp_path / "composition")
    names = {p.name for p in files}
    assert "processes.csv" in names and "notes.json" in names
    notes = json.loads((tmp_path / "composition" / "notes.json").read_text(encoding="utf-8"))
    assert notes["images"] == 20
    with pytest.raises(ValueError, match="Nothing"):
        ia.export({}, tmp_path / "empty")


def test_compare_features_by_any_column(example):
    feats = ia.features(example.head(6))
    out = ia.compare_features(example.head(6), feats, by="colour", variables=["brightness"])
    assert set(out["colour"] if "colour" in out else out.iloc[:, 0]) <= {"bw", "colour", "toned", "unknown"}


def test_compare_features_bootstrap_and_small_groups(example):
    f = ia.features(example)
    with pytest.warns(UserWarning, match="fewer than 10"):
        t = ia.compare_features(example, f, by="source", variables=["colourfulness"])
    with pytest.warns(UserWarning, match="fewer than 10"):
        b = ia.compare_features(example, f, by="source", variables=["colourfulness"], ci="bootstrap")
    assert t["few"].tolist() == [False, True, True] and list(b.columns) == list(t.columns)  # aic has 11
    assert (b["ci_low"] >= 0).all()  # within the values observed, unlike the t interval
    assert (b["ci_low"] <= b["mean"]).all() and (b["mean"] <= b["ci_high"]).all()
    again = ia.compare_features(example, f, by="source", variables=["colourfulness"], ci="bootstrap", min_n=1)
    pd.testing.assert_frame_equal(
        again.drop(columns="few"), b.drop(columns="few")
    )  # same seed, same interval
    with pytest.raises(ValueError):
        ia.compare_features(example, f, ci="normal")
