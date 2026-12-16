# Sampling and statistics

## Samples

```python
sample = ia.stratified_sample(photos, by="decade", n=400, allocation="proportional")
sample = ia.stratified_sample(photos, by=["source", "decade"], n=300, allocation="equal", minimum=5)
ia.representativeness(sample, photos, ["source", "decade"], weight="weight")
```

Allocation is proportional, equal or by the square root of each stratum's
size. Every row records its stratum, the size of the stratum, its
probability of inclusion and its design `weight`; the sample's settings are
in `sample.attrs["sampling"]` for the methods section.
`representativeness()` compares shares in the sample and the population
(total variation distance and chi-square).

## Diversity and concentration

```python
ia.diversity(photos, "photographer", by="decade")
```

Shannon entropy and evenness, effective number, Simpson, Gini, HHI and the
share of the largest category.

## Trends and change

```python
ia.mann_kendall(series)                   # monotonic trend, Kendall's tau, Sen's slope
ia.change_points(series, max_points=3)    # periods with different means, chosen by BIC
```

## Differences and associations

```python
ia.cohens_d(a, b)                         # Hedges' g (hedges=False: Cohen's d)
ia.cramers_v(x, y)                        # with Bergsma's correction, chi-square and p
ia.adjust_pvalues(p, method="holm")       # or "bonferroni", "fdr_bh"
```

## Models

```python
ia.regress("colourfulness ~ decade + C(source)", data, family="ols", cluster="source")
ia.regress("open ~ decade", data, family="logit")
ia.mixed_model("brightness ~ decade", data, groups="source")
```

Robust (HC1) or clustered standard errors. Needs
`pip install "image-archives[stats]"` (statsmodels).
