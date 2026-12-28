import math

import numpy as np
import pandas as pd
import pytest

import image_archive as ia
from image_archive.stats import chi2_sf


def _population():
    return pd.DataFrame(
        {
            "photo_id": range(1000),
            "decade": [1900] * 600 + [1950] * 300 + [2000] * 100,
            "institution": (["A", "B"] * 500),
        }
    )


def test_stratified_sample_allocations_and_weights():
    pop = _population()
    s = ia.stratified_sample(pop, "decade", 100)
    assert len(s) == 100
    assert s.groupby("stratum")["stratum_n"].first().to_dict() == {"1900": 60, "1950": 30, "2000": 10}
    assert np.allclose(s["weight"], 10)
    assert s["photo_id"].is_unique
    assert s.attrs["sampling"]["seed"] == 1
    eq = ia.stratified_sample(pop, "decade", 90, allocation="equal", seed=3)
    assert eq["stratum"].value_counts().tolist() == [30, 30, 30]
    # design weights recover the population make-up from an unequal sample
    est = eq.groupby("decade")["weight"].sum()
    assert np.allclose(est.to_numpy(), [600, 300, 100])
    assert (
        ia.stratified_sample(pop, "decade", 90, allocation="equal", seed=3)["photo_id"].tolist()
        == eq["photo_id"].tolist()
    )
    two = ia.stratified_sample(pop, ["decade", "institution"], 60, allocation="sqrt")
    assert len(two) == 60 and two["stratum"].nunique() == 6
    with pytest.raises(ValueError):
        ia.stratified_sample(pop, "decade", 10, allocation="odd")


def test_representativeness():
    pop = _population()
    s = ia.stratified_sample(pop, "decade", 90, allocation="equal")
    raw = ia.representativeness(s, pop, "decade").set_index("category")
    assert raw.loc["1900", "population_share"] == 0.6
    assert raw.loc["1900", "sample_share"] == round(1 / 3, 4)
    assert raw["tvd"].iloc[0] == pytest.approx(0.2667, abs=1e-4)
    assert raw["p_value"].iloc[0] < 0.001
    weighted = ia.representativeness(s, pop, "decade", weight="weight")
    assert weighted["tvd"].iloc[0] == 0
    ref = ia.representativeness(pop, {"institution": {"A": 1, "B": 1}}, "institution")
    assert ref["tvd"].iloc[0] == 0 and ref["p_value"].iloc[0] == pytest.approx(1.0)


def test_chi2_sf_known_values():
    assert chi2_sf(3.841459, 1) == pytest.approx(0.05, abs=1e-6)
    assert chi2_sf(11.0705, 5) == pytest.approx(0.05, abs=1e-5)
    assert chi2_sf(0.5, 2) == pytest.approx(math.exp(-0.25))
    assert chi2_sf(30, 10) == pytest.approx(0.000857, abs=1e-6)


def test_diversity():
    t = pd.DataFrame({"outlet": list("aaab") + list("abcd"), "decade": [1] * 4 + [2] * 4})
    d = ia.diversity(t, "outlet", by="decade").set_index("decade")
    assert d.loc[1, "richness"] == 2 and d.loc[1, "hhi"] == 6250 and d.loc[1, "top_share"] == 0.75
    assert d.loc[2, "evenness"] == 1 and d.loc[2, "effective_number"] == 4 and d.loc[2, "gini"] == 0
    assert d.loc[2, "simpson"] == 0.75
    assert d.loc[1, "shannon"] == round(-(0.75 * math.log(0.75) + 0.25 * math.log(0.25)), 4)
    assert ia.diversity(t, "outlet")["n"].iloc[0] == 8


def test_trends_and_breaks():
    mk = ia.mann_kendall(pd.Series(np.arange(10.0), index=range(2000, 2010)))
    assert mk["tau"] == 1 and mk["z"] == pytest.approx(3.9355, abs=1e-4) and mk["sen_slope"] == 1
    flat = ia.mann_kendall([3, 3, 3, 3])
    assert flat["z"] == 0 and flat["p_value"] == 1
    y = pd.Series([1, 1.2, 0.9, 1.1, 1, 5, 5.2, 4.9, 5.1, 5, 5.3, 2, 2.1, 1.9, 2], index=range(1990, 2005))
    cp = ia.change_points(y)
    assert cp["start"].tolist() == [1990, 1995, 2001]
    assert cp["change"].iloc[1] == pytest.approx(4.0433, abs=1e-3)
    assert min(cp.attrs["bic"], key=cp.attrs["bic"].get) == 2
    assert len(ia.change_points(pd.Series([1.0, 1.1, 0.9, 1.0, 1.05, 0.95]))) == 1


def test_effect_sizes_and_multiple_tests():
    assert ia.cohens_d([1, 2, 3, 4], [3, 4, 5, 6]) == pytest.approx(1.3471, abs=1e-4)
    assert ia.cohens_d([1, 2, 3, 4], [3, 4, 5, 6], hedges=False) == pytest.approx(2 / math.sqrt(5 / 3))
    v = ia.cramers_v(list("aabb") * 10, list("xxyy") * 10)
    assert v["v"] == 1 and v["df"] == 1
    assert ia.cramers_v(list("ab") * 20, list("xxyy") * 10)["v"] == 0
    p = [0.01, 0.04, 0.03, 0.2, np.nan]
    assert np.allclose(ia.adjust_pvalues(p, "holm")[:4], [0.04, 0.09, 0.09, 0.2])
    assert np.allclose(ia.adjust_pvalues(p, "fdr_bh")[:4], [0.04, 0.16 / 3, 0.16 / 3, 0.2])
    assert np.allclose(ia.adjust_pvalues(p, "bonferroni")[:4], [0.04, 0.16, 0.12, 0.8])
    assert np.isnan(ia.adjust_pvalues(p)[4])


def test_regression_with_clusters_and_mixed_model():
    pytest.importorskip("statsmodels")
    rng = np.random.default_rng(0)
    archives = np.repeat(np.arange(20), 30)
    shift = rng.normal(0, 1, 20)[archives]
    x = rng.normal(size=600)
    d = pd.DataFrame({"x": x, "archive": archives, "y": 2 * x + shift + rng.normal(0, 0.5, 600)})
    d.loc[0, "x"] = np.nan
    ols = ia.regress("y ~ x", d, cluster="archive").set_index("term")
    assert ols.loc["x", "estimate"] == pytest.approx(2, abs=0.1)
    assert ols.attrs["n"] == 599
    naive = ia.regress("y ~ x", d).set_index("term")
    assert ols.loc["Intercept", "std_error"] > naive.loc["Intercept", "std_error"]
    d["hit"] = (d["y"] > 0).astype(int)
    logit = ia.regress("hit ~ x", d, family="logit", cluster="archive").set_index("term")
    assert logit.loc["x", "estimate"] > 0
    mm = ia.mixed_model("y ~ x", d.dropna(), groups="archive").set_index("term")
    assert mm.loc["x", "estimate"] == pytest.approx(2, abs=0.1)
    assert float(np.asarray(mm.attrs["random_variance"]).ravel()[0]) > 0.3


def test_stratified_sample_of_a_table_with_repeated_labels():
    table = pd.concat([pd.DataFrame({"source": ["a"] * 10, "n": range(k, k + 10)}) for k in (0, 10)])
    out = ia.stratified_sample(table, "source", 6)
    assert len(out) == 6 and out["n"].is_unique
