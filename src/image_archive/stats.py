"""Sampling and statistics for studies of image collections.

Collections are not random samples of the past: what survived, was
catalogued and was digitised is uneven. These functions help draw samples
that can be defended, say how far a sample or a collection departs from a
reference, and report the usual quantities of a paper:

- :func:`stratified_sample` draws a sample by strata (decade, archive...)
  with inclusion probabilities and design weights;
- :func:`representativeness` compares the make-up of a sample with that of
  its population (or a collection with a reference);
- :func:`diversity` gives richness, Shannon and Simpson diversity, evenness,
  the effective number of categories, Gini and Herfindahl-Hirschman indices;
- :func:`mann_kendall` and :func:`change_points` describe trends and breaks
  in yearly series; :func:`cohens_d`, :func:`cramers_v` and
  :func:`adjust_pvalues` give effect sizes and correct for multiple tests;
- :func:`regress` and :func:`mixed_model` fit regressions with standard
  errors clustered by archive or photographer, and mixed models, through
  statsmodels (``pip install "image-archive[stats]"``).

Everything except the last two needs only numpy and pandas.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from itertools import pairwise
from typing import Any

import numpy as np
import pandas as pd

__all__ = [
    "adjust_pvalues",
    "change_points",
    "chi2_sf",
    "cohens_d",
    "cramers_v",
    "diversity",
    "mann_kendall",
    "mixed_model",
    "regress",
    "representativeness",
    "stratified_sample",
]


# Sampling --------------------------------------------------------------------------------


def _allocate(sizes: pd.Series, n: int, allocation: str, minimum: int) -> pd.Series:
    if allocation == "equal":
        want = pd.Series(n / len(sizes), index=sizes.index)
    elif allocation == "proportional":
        want = sizes / sizes.sum() * n
    elif allocation == "sqrt":
        root = np.sqrt(sizes)
        want = root / root.sum() * n
    else:
        raise ValueError("allocation must be 'proportional', 'equal' or 'sqrt'")
    base = np.floor(want).astype(int)
    # largest remainders, so that the total is n
    rest = n - int(base.sum())
    if rest > 0:
        order = (want - base).sort_values(ascending=False, kind="stable").index[:rest]
        base[order] += 1
    base = base.clip(lower=min(minimum, n // max(len(sizes), 1)))
    return base.clip(upper=sizes).astype(int)


def stratified_sample(
    table: pd.DataFrame,
    by: str | Sequence[str],
    n: int,
    *,
    allocation: str = "proportional",
    minimum: int = 1,
    seed: int = 1,
) -> pd.DataFrame:
    """Draw a stratified random sample, with inclusion probabilities and design weights.

    Parameters
    ----------
    table
        The population (a collection, or the results of a search).
    by
        Column or columns that define the strata, such as ``"decade"`` or
        ``["institution", "decade"]``. Missing values form their own stratum.
    n
        Total sample size.
    allocation
        ``proportional`` (each stratum in proportion to its size),
        ``equal`` (the same number per stratum, to compare strata) or
        ``sqrt`` (in proportion to the square root of the size, a compromise
        that keeps small strata analysable).
    minimum
        Smallest number of units per stratum, when the stratum has them.
    seed
        Seed, to be reported, so that the sample can be drawn again.

    Returns
    -------
    pandas.DataFrame
        The sampled rows with ``stratum``, ``stratum_size``, ``stratum_n``,
        ``inclusion_prob`` and ``weight`` (its inverse: the number of
        population units each sampled unit stands for). Use ``weight`` to
        estimate population shares from an ``equal`` or ``sqrt`` sample.

    """
    if table.empty:
        raise ValueError("The table has no records to sample.")
    cols = [by] if isinstance(by, str) else list(by)
    keys = table[cols].astype("object").where(table[cols].notna(), "(missing)").astype(str).to_numpy()
    strata = pd.Series([" | ".join(r) for r in keys], index=table.index)
    sizes = strata.value_counts().sort_index()
    take = _allocate(sizes, n, allocation, minimum)
    rng = np.random.default_rng(seed)
    parts = []
    size_of = {str(key): int(v) for key, v in sizes.items()}
    for key, k in take.items():
        name = str(key)
        if k <= 0:
            continue
        rows = np.flatnonzero(strata.to_numpy() == name)  # positions: labels may repeat after a concat
        pick = rng.choice(len(rows), size=int(k), replace=False)
        part = table.iloc[rows[np.sort(pick)]].copy()
        part["stratum"] = name
        part["stratum_size"] = size_of[name]
        part["stratum_n"] = int(k)
        part["inclusion_prob"] = k / size_of[name]
        part["weight"] = size_of[name] / k
        parts.append(part)
    out = pd.concat(parts) if parts else table.iloc[0:0].assign(stratum=None, weight=None)
    out.attrs["sampling"] = {"by": cols, "n": int(out.shape[0]), "allocation": allocation, "seed": seed}
    return out


# Representativeness ------------------------------------------------------------------------


def _gammq(a: float, x: float) -> float:
    """Regularised upper incomplete gamma Q(a, x) (Numerical Recipes)."""
    if x <= 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1:
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(1000):
            ap += 1
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 1e-15:
                break
        return max(0.0, 1.0 - s * math.exp(-x + a * math.log(x) - gln))
    b = x + 1 - a
    c, d = 1e300, 1 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        h *= d * c
        if abs(d * c - 1) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def chi2_sf(x: float, df: int) -> float:
    """Upper tail probability of a chi-square distribution (a p-value)."""
    return _gammq(df / 2, x / 2) if df > 0 else float("nan")


def _shares(values: pd.Series, weights: pd.Series | None = None) -> pd.Series:
    v = values.astype("object").where(values.notna(), "(missing)").astype(str)
    if weights is None:
        return v.value_counts(normalize=True)
    w = pd.to_numeric(weights, errors="coerce").fillna(0).to_numpy()
    s = pd.Series(w, index=v.index).groupby(v).sum()
    return s / s.sum()


def representativeness(
    sample: pd.DataFrame,
    population: pd.DataFrame | dict[str, dict[str, float]],
    columns: str | Sequence[str],
    *,
    weight: str | None = None,
) -> pd.DataFrame:
    """Compare the make-up of a sample with that of its population (or of a reference).

    Parameters
    ----------
    sample
        The sample, or a collection to be judged.
    population
        The population table, or reference shares ``{column: {category: share}}``
        (from a census of production, for example).
    columns
        Columns to compare.
    weight
        Column of design weights in ``sample`` (``"weight"`` after
        :func:`stratified_sample`), to compare weighted estimates.

    Returns
    -------
    pandas.DataFrame
        One row per column and category: ``population_share``,
        ``sample_share`` and ``difference`` (in points of share); and per
        column the total variation distance ``tvd`` (half the sum of absolute
        differences, 0 = same make-up, 1 = nothing in common) and, unweighted,
        a chi-square goodness-of-fit test (``chi2``, ``df``, ``p_value``).

    """
    cols = [columns] if isinstance(columns, str) else list(columns)
    rows = []
    for col in cols:
        if isinstance(population, pd.DataFrame):
            ref = _shares(population[col])
        else:
            ref = pd.Series(population[col], dtype=float)
            ref = ref / ref.sum()
        got = _shares(sample[col], sample[weight] if weight else None)
        cats = ref.index.union(got.index)
        ref, got = ref.reindex(cats, fill_value=0.0), got.reindex(cats, fill_value=0.0)
        tvd = float((ref - got).abs().sum() / 2)
        chi2 = df = p = np.nan
        if weight is None:
            n = int(sample[col].shape[0])
            expected = ref * n
            observed = got * n
            keep = expected > 0
            chi2 = float(((observed[keep] - expected[keep]) ** 2 / expected[keep]).sum())
            df = int(keep.sum() - 1)
            p = chi2_sf(chi2, df) if df > 0 else np.nan
        for cat in cats:
            rows.append(
                {
                    "column": col,
                    "category": cat,
                    "population_share": round(float(ref[cat]), 4),
                    "sample_share": round(float(got[cat]), 4),
                    "difference": round(float(got[cat] - ref[cat]), 4),
                    "tvd": round(tvd, 4),
                    "chi2": round(chi2, 3) if np.isfinite(chi2) else np.nan,
                    "df": df,
                    "p_value": p,
                }
            )
    return pd.DataFrame(rows)


# Diversity and concentration -----------------------------------------------------------------


def _diversity(counts: np.ndarray) -> dict[str, float]:
    c = counts[counts > 0].astype(float)
    n = c.sum()
    k = len(c)
    if n == 0:
        return {"n": 0, "richness": 0}
    p = c / n
    shannon = float(-(p * np.log(p)).sum())
    srt = np.sort(c)
    gini = float((2 * np.arange(1, k + 1) - k - 1).dot(srt) / (k * srt.sum())) if k > 1 else 0.0
    return {
        "n": int(n),
        "richness": k,
        "shannon": round(shannon, 4),
        "evenness": round(shannon / math.log(k), 4) if k > 1 else np.nan,
        "effective_number": round(math.exp(shannon), 3),
        "simpson": round(float(1 - (p**2).sum()), 4),
        "gini": round(gini, 4),
        "hhi": round(float((p**2).sum() * 10000), 1),
        "top_share": round(float(np.max(p)), 4),
    }


def diversity(table: pd.DataFrame, column: str, *, by: str | None = None) -> pd.DataFrame:
    """Diversity and concentration of a categorical column, overall or per group.

    Returns ``n``, ``richness`` (number of categories), ``shannon`` (entropy,
    natural log), ``evenness`` (Pielou: Shannon over its maximum),
    ``effective_number`` (Hill number of order 1: how many equally common
    categories would give the same diversity), ``simpson`` (Gini-Simpson:
    the probability that two items differ), ``gini`` (inequality of the
    category counts), ``hhi`` (Herfindahl-Hirschman, 0-10,000) and
    ``top_share``. Missing values are left out.
    """
    if by is None:
        return pd.DataFrame([_diversity(table[column].dropna().value_counts().to_numpy())])
    rows = []
    for key, g in table.groupby(by, sort=True):
        rows.append({by: key, **_diversity(g[column].dropna().value_counts().to_numpy())})
    return pd.DataFrame(rows)


# Trends and breaks -------------------------------------------------------------------------------


def _norm_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def mann_kendall(series: pd.Series | Sequence[float]) -> dict[str, float]:
    """Mann-Kendall test of a monotonic trend, with Sen's slope.

    Give a series in time order (a pandas Series indexed by year, for
    example). Returns ``n``, ``s``, ``tau`` (Kendall's tau-a), ``z``,
    ``p_value`` (two-sided, normal approximation corrected for ties) and
    ``sen_slope`` (median of pairwise slopes, per step of the index when it
    is numeric).
    """
    s_ = pd.Series(series).dropna()
    y = s_.to_numpy(dtype=float)
    x = (
        s_.index.to_numpy(dtype=float)
        if pd.api.types.is_numeric_dtype(s_.index)
        else np.arange(len(y), dtype=float)
    )
    n = len(y)
    if n < 3:
        return {"n": n, "s": np.nan, "tau": np.nan, "z": np.nan, "p_value": np.nan, "sen_slope": np.nan}
    i, j = np.triu_indices(n, 1)
    s = float(np.sign(y[j] - y[i]).sum())
    _, ties = np.unique(y, return_counts=True)
    var = (n * (n - 1) * (2 * n + 5) - (ties * (ties - 1) * (2 * ties + 5)).sum()) / 18
    z = 0.0 if s == 0 or var == 0 else (s - np.sign(s)) / math.sqrt(var)
    dx = x[j] - x[i]
    slopes = (y[j] - y[i])[dx != 0] / dx[dx != 0]
    return {
        "n": n,
        "s": s,
        "tau": round(s / (n * (n - 1) / 2), 4),
        "z": round(float(z), 4),
        "p_value": 2 * _norm_sf(abs(z)),
        "sen_slope": float(np.median(slopes)) if slopes.size else np.nan,
    }


def change_points(
    series: pd.Series | Sequence[float], *, max_points: int = 3, min_size: int = 3
) -> pd.DataFrame:
    """Find breaks in the level of a series (optimal segmentation by least squares, chosen by BIC).

    Every segmentation of the series into up to ``max_points + 1`` segments
    of at least ``min_size`` points is considered; the number of breaks is the
    one with the lowest Bayesian information criterion. Suited to yearly
    shares or counts (a few hundred points at most).

    Returns
    -------
    pandas.DataFrame
        One row per segment: ``start``, ``end`` (index labels), ``n``,
        ``mean`` and ``change`` (difference with the previous segment's mean).
        ``attrs["bic"]`` holds the BIC per number of breaks.

    """
    s_ = pd.Series(series).dropna()
    y = s_.to_numpy(dtype=float)
    n = len(y)
    c1 = np.concatenate([[0.0], np.cumsum(y)])
    c2 = np.concatenate([[0.0], np.cumsum(y**2)])

    def sse(a: int, b: int) -> float:  # points a..b-1
        m = b - a
        return float(c2[b] - c2[a] - (c1[b] - c1[a]) ** 2 / m)

    kmax = min(max_points, n // min_size - 1) if n >= 2 * min_size else 0
    inf = float("inf")
    # cost[k][t]: best SSE of y[:t] with k breaks; back[k][t]: start of the last segment
    cost = np.full((kmax + 1, n + 1), inf)
    back = np.zeros((kmax + 1, n + 1), dtype=int)
    for t in range(min_size, n + 1):
        cost[0, t] = sse(0, t)
    for k in range(1, kmax + 1):
        for t in range((k + 1) * min_size, n + 1):
            best, arg = inf, 0
            for u in range(k * min_size, t - min_size + 1):
                v = cost[k - 1, u] + sse(u, t)
                if v < best:
                    best, arg = v, u
            cost[k, t], back[k, t] = best, arg
    bic: dict[int, float] = {}
    for k in range(kmax + 1):
        rss = max(cost[k, n], 1e-12 * max(1.0, float((y**2).sum())))
        bic[k] = n * math.log(rss / n) + (2 * k + 1) * math.log(n)
    k = min(bic, key=lambda kk: bic[kk])
    bounds = [n]
    t = n
    for kk in range(k, 0, -1):
        t = int(back[kk, t])
        bounds.append(t)
    bounds.append(0)
    bounds = bounds[::-1]
    labels = s_.index
    rows = []
    prev = None
    for a, b in pairwise(bounds):
        mean = float(y[a:b].mean())
        rows.append(
            {
                "start": labels[a],
                "end": labels[b - 1],
                "n": b - a,
                "mean": mean,
                "change": None if prev is None else mean - prev,
            }
        )
        prev = mean
    out = pd.DataFrame(rows)
    out.attrs["bic"] = {kk: round(v, 2) for kk, v in bic.items()}
    return out


# Effect sizes and multiple tests -------------------------------------------------------------------


def cohens_d(a: Sequence[float] | pd.Series, b: Sequence[float] | pd.Series, *, hedges: bool = True) -> float:
    """Standardised difference of means (b - a), with Hedges' small-sample correction by default."""
    x = pd.Series(a, dtype=float).dropna().to_numpy()
    y = pd.Series(b, dtype=float).dropna().to_numpy()
    n1, n2 = len(x), len(y)
    if n1 < 2 or n2 < 2:
        return float("nan")
    pooled = math.sqrt(((n1 - 1) * x.var(ddof=1) + (n2 - 1) * y.var(ddof=1)) / (n1 + n2 - 2))
    if pooled == 0:
        return float("nan")
    d = (y.mean() - x.mean()) / pooled
    if hedges:
        d *= 1 - 3 / (4 * (n1 + n2) - 9)
    return float(d)


def cramers_v(
    x: Sequence[Any] | pd.Series, y: Sequence[Any] | pd.Series, *, correct: bool = True
) -> dict[str, float]:
    """Association between two categorical variables: Cramér's V with its chi-square test.

    With ``correct`` the bias correction of Bergsma (2013) is applied.
    Returns ``v``, ``chi2``, ``df``, ``p_value`` and ``n``.
    """
    t = pd.crosstab(pd.Series(list(x), name="x"), pd.Series(list(y), name="y")).to_numpy(dtype=float)
    n = float(t.sum())
    r, k = t.shape
    if n == 0 or r < 2 or k < 2:
        return {"v": np.nan, "chi2": np.nan, "df": 0, "p_value": np.nan, "n": int(n)}
    expected = t.sum(axis=1, keepdims=True) * t.sum(axis=0, keepdims=True) / n
    chi2 = float(((t - expected) ** 2 / expected).sum())
    df = (r - 1) * (k - 1)
    phi2 = chi2 / n
    if correct and n > 1:
        phi2 = max(0.0, phi2 - (k - 1) * (r - 1) / (n - 1))
        r_, k_ = r - (r - 1) ** 2 / (n - 1), k - (k - 1) ** 2 / (n - 1)
        denom = float(min(k_ - 1, r_ - 1))
    else:
        denom = float(min(k - 1, r - 1))
    v = math.sqrt(phi2 / denom) if denom > 0 else np.nan
    return {"v": round(v, 4), "chi2": round(chi2, 3), "df": df, "p_value": chi2_sf(chi2, df), "n": int(n)}


def adjust_pvalues(p: Sequence[float] | pd.Series, method: str = "holm") -> np.ndarray:
    """Correct p-values for multiple tests: ``holm``, ``bonferroni`` or ``fdr_bh`` (Benjamini-Hochberg)."""
    v = np.asarray(p, dtype=float)
    out = np.full_like(v, np.nan)
    ok = ~np.isnan(v)
    q = v[ok]
    m = len(q)
    if m == 0:
        return out
    order = np.argsort(q)
    if method == "bonferroni":
        adj = np.minimum(q * m, 1)
    elif method == "holm":
        s = np.maximum.accumulate((m - np.arange(m)) * q[order])
        adj = np.empty(m)
        adj[order] = np.minimum(s, 1)
    elif method in ("fdr_bh", "bh"):
        s = np.minimum.accumulate(m / np.arange(m, 0, -1) * q[order[::-1]])[::-1]
        adj = np.empty(m)
        adj[order] = np.minimum(s, 1)
    else:
        raise ValueError("method must be 'holm', 'bonferroni' or 'fdr_bh'")
    out[ok] = adj
    return out


# Regression (statsmodels) ---------------------------------------------------------------------------


def _statsmodels() -> Any:
    try:
        import statsmodels.formula.api as smf
    except ImportError as e:  # pragma: no cover - depends on the environment
        raise ImportError('Regression needs statsmodels: pip install "image-archive[stats]"') from e
    return smf


def _tidy(res: Any) -> pd.DataFrame:
    ci = res.conf_int()
    out = pd.DataFrame(
        {
            "term": res.params.index,
            "estimate": res.params.to_numpy(),
            "std_error": res.bse.to_numpy(),
            "p_value": res.pvalues.to_numpy(),
            "ci_low": ci.iloc[:, 0].to_numpy(),
            "ci_high": ci.iloc[:, 1].to_numpy(),
        }
    )
    out.attrs["model"] = res
    out.attrs["n"] = int(res.nobs)
    return out


def _model_data(data: pd.DataFrame, needed: Sequence[str]) -> pd.DataFrame:
    """Return the rows for a model, with numbers as numbers and labels of rows that do not repeat.

    A column of numbers with blanks may come as objects, and the formula would take each for a category.
    """
    d = data.dropna(subset=list(needed)).reset_index(drop=True)
    for c in d.columns:
        s = d[c].dropna()
        if d[c].dtype == object or pd.api.types.is_extension_array_dtype(d[c].dtype):
            if isinstance(d[c].dtype, pd.CategoricalDtype):
                continue
            if len(s) and s.map(lambda v: isinstance(v, (int, float, np.number, np.bool_))).all():
                d[c] = d[c].astype(object).where(d[c].notna(), np.nan).astype("float64")
            else:
                d[c] = d[c].astype(object).where(d[c].notna(), None)
    if d.empty:
        raise ValueError("The table has no complete rows for this model.")
    return d


def regress(
    formula: str,
    data: pd.DataFrame,
    *,
    family: str = "ols",
    cluster: str | None = None,
    weights: str | None = None,
) -> pd.DataFrame:
    """Fit a regression from a formula, with standard errors clustered by a column.

    Parameters
    ----------
    formula
        A patsy formula, such as ``"colour ~ C(decade) + C(institution)"``.
    data
        The table.
    family
        ``ols``, ``logit`` (a 0/1 outcome) or ``poisson`` (counts).
    cluster
        Column whose groups share unobserved traits (``institution``,
        ``photographer``): standard errors robust to that dependence.
        Without it, heteroskedasticity-robust (HC1) errors are used.
    weights
        Column of weights (``ols`` only), such as the design weights of
        :func:`stratified_sample`.

    Returns
    -------
    pandas.DataFrame
        ``term``, ``estimate``, ``std_error``, ``p_value``, ``ci_low``,
        ``ci_high``; the fitted statsmodels result is in ``attrs["model"]``.
        Logit and Poisson estimates are on the log-odds and log scales.

    """
    smf = _statsmodels()
    cols = [c for c in (cluster, weights) if c]
    if family not in ("ols", "logit", "poisson"):
        raise ValueError("family must be 'ols', 'logit' or 'poisson'")
    d = _model_data(data, cols)
    try:
        return _tidy(_fit(smf, formula, d, family, cluster, weights))
    except Exception as e:  # patsy, numpy and statsmodels each fail in their own way
        raise ValueError(f"The model {formula!r} cannot be fitted to this table: {e}") from e


def _fit(
    smf: Any, formula: str, d: pd.DataFrame, family: str, cluster: str | None, weights: str | None
) -> Any:
    if family == "ols":
        model = smf.wls(formula, d, weights=d[weights]) if weights else smf.ols(formula, d)
    elif family == "logit":
        model = smf.logit(formula, d)
    else:
        model = smf.poisson(formula, d)
    # patsy drops rows with missing values; the clusters must follow
    if cluster:
        groups = pd.factorize(d.loc[model.data.row_labels, cluster])[0]
        kw: dict[str, Any] = {"cov_type": "cluster", "cov_kwds": {"groups": groups}}
    else:
        kw = {"cov_type": "HC1"}
    if family != "ols":
        kw["disp"] = 0
    return model.fit(**kw)


def mixed_model(formula: str, data: pd.DataFrame, *, groups: str, slopes: str | None = None) -> pd.DataFrame:
    """Fit a linear mixed model with random intercepts (and optionally slopes) by group.

    For photographs nested in archives or photographers, a random intercept
    per ``groups`` separates differences between groups from effects within
    them. ``slopes`` is a formula for random slopes, such as ``"~decade"``.
    Returns the fixed effects as :func:`regress` does, with the variance of
    the random effects in ``attrs["random_variance"]``.
    """
    smf = _statsmodels()
    d = _model_data(data, [groups])
    try:
        res = smf.mixedlm(formula, d, groups=d[groups], re_formula=slopes, missing="drop").fit()
    except Exception as e:  # patsy, numpy and statsmodels each fail in their own way
        raise ValueError(f"The model {formula!r} cannot be fitted to this table: {e}") from e
    out = _tidy(res)
    out = out[~out["term"].str.endswith(" Var") & ~out["term"].str.contains(" Cov")].reset_index(drop=True)
    out.attrs["model"] = res
    out.attrs["random_variance"] = res.cov_re
    return out
