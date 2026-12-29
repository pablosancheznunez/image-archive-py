"""Describing collections: composition, representation, openness and features by group.

The analyses are descriptive, indicator by indicator; none of them adds up to
a score of a collection. Shares come with Wilson confidence intervals where
they estimate a proportion.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field, fields
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .normalise import processes
from .table import conform

__all__ = [
    "Analysis",
    "analysis_table",
    "compare_features",
    "composition",
    "decade",
    "openness",
    "representation",
]


@dataclass
class Analysis:
    """A set of tables describing a collection, with notes on how they were made."""

    name: str
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    notes: dict[str, Any] = field(default_factory=dict)

    def __getitem__(self, key: str) -> pd.DataFrame:
        return self.tables[key]

    def __getattr__(self, key: str) -> Any:
        if key in ("name", "tables", "notes") or key.startswith("_"):
            raise AttributeError(key)
        try:
            return self.tables[key]
        except KeyError:
            raise AttributeError(key) from None

    def __repr__(self) -> str:
        lines = [f"<{self.name}: {', '.join(self.tables)}>"]
        for k, v in self.notes.items():
            lines.append(f"  {k}: {v}")
        return "\n".join(lines)

    def __dir__(self) -> list[str]:
        return [*(f.name for f in fields(self)), "save", *self.tables]

    def save(self, folder: str | os.PathLike[str]) -> list[Path]:
        """Write each table as CSV, and the notes as JSON, to a folder.

        Files are named after the analysis and the table, such as
        ``composition_by_period.csv``, ready to attach to a paper as
        supplementary material. Returns the paths written.
        """
        out = Path(folder).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        written = []
        for key, df in self.tables.items():
            path = out / f"{self.name}_{key}.csv"
            df.to_csv(path, index=False, lineterminator="\n")
            written.append(path)
        notes = out / f"{self.name}_notes.json"
        notes.write_text(
            json.dumps(self.notes, indent=2, default=str, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        return [*written, notes]


def _text_id(measures: pd.DataFrame) -> pd.DataFrame:
    """Return measures with ``photo_id`` as text, as records have it (a CSV file gives numbers)."""
    ids = [str(v) for v in measures["photo_id"]]
    return measures.assign(photo_id=pd.Series(ids, index=measures.index, dtype=object))


def decade(table: pd.DataFrame) -> pd.Series:
    """Return the decade of each record (``"1930s"``), from the middle of its date range."""
    start, end = (
        pd.to_numeric(table[c], errors="coerce").astype("float64") for c in ("date_start", "date_end")
    )
    mid = np.where(end.isna(), start, (start + end) / 2)
    return pd.Series(
        [None if not np.isfinite(m) else f"{int(math.floor(m / 10) * 10)}s" for m in mid],
        index=table.index,
        dtype="object",
    )


def _group(table: pd.DataFrame, by: str) -> pd.Series:
    if by == "decade":
        return decade(table)
    if by == "year":
        return table["date_start"].map(lambda v: None if pd.isna(v) else str(int(v)))
    if by in table.columns and by != "source_record":
        return table[by].where(table[by].astype(str).str.strip() != "", None)
    raise ValueError(f"Unknown grouping {by!r}: use 'decade', 'year' or a column of the table.")


def wilson(x: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion ``x / n``."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = x / n
    d = 1 + z**2 / n
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
    return ((p + z**2 / (2 * n) - half) / d, (p + z**2 / (2 * n) + half) / d)


def _counts(group: pd.Series, value: pd.Series, name: str) -> pd.DataFrame:
    ok = group.notna()
    d = pd.DataFrame({"group": group[ok], name: value[ok].where(value[ok].notna(), "(unknown)")})
    if d.empty:
        return pd.DataFrame(columns=["group", name, "n", "share_pct"])
    t = d.groupby(["group", name]).size().rename("n").reset_index()
    t["share_pct"] = (100 * t["n"] / t.groupby("group")["n"].transform("sum")).round(1)
    return t.sort_values(["group", "n"], ascending=[True, False], kind="stable").reset_index(drop=True)


def composition(table: pd.DataFrame, *, by: str = "decade", top: int = 15) -> Analysis:
    """Describe what a collection holds: periods, sources, processes, colour, makers and places.

    Tables: ``by_period`` (sources by period), ``processes``,
    ``process_timeline`` (first, median and last year of each process),
    ``colour``, ``photographers`` (the ``top`` most represented),
    ``concentration`` (how concentrated the collection is in a few makers),
    ``lorenz`` (the Lorenz curve of images per maker), ``places`` and
    ``sources``.
    """
    t = conform(table)
    per = _group(t, by)
    proc = t["process"].where(t["process"].notna(), "(unrecognised)")
    p = proc.value_counts().rename_axis("process").reset_index(name="n")
    labels = processes().set_index("id")["en"]
    p["label"] = p["process"].map(labels)
    p["share_pct"] = (100 * p["n"] / p["n"].sum()).round(1) if len(p) else []
    dated = t[t["date_start"].notna() & t["process"].notna()]
    timeline = (
        dated.groupby("process")
        .agg(
            first=("date_start", "min"),
            median=("date_start", "median"),
            last=("date_end", "max"),
            n=("photo_id", "size"),
        )
        .reset_index()
        .sort_values("median", kind="stable")
        .reset_index(drop=True)
    )
    who = t["photographer"].dropna()
    pt = who.value_counts()
    photographers = pt.rename_axis("photographer").reset_index(name="n")
    photographers["share_pct"] = (100 * photographers["n"] / max(1, len(who))).round(1)
    k = max(1, math.ceil(len(pt) / 10))
    conc = pd.DataFrame(
        [
            {
                "images": len(t),
                "with_maker": len(who),
                "makers": len(pt),
                "images_per_maker": round(len(who) / len(pt), 2) if len(pt) else None,
                "top_tenth_share_pct": round(100 * pt.iloc[:k].sum() / len(who), 1) if len(pt) else None,
                "single_image_makers_pct": round(100 * float((pt == 1).mean()), 1) if len(pt) else None,
            }
        ]
    )
    xs = np.sort(pt.to_numpy())
    lorenz = pd.DataFrame(
        {
            "makers_pct": np.round(100 * np.arange(1, len(xs) + 1) / max(1, len(xs)), 1),
            "images_pct": np.round(100 * np.cumsum(xs) / max(1, xs.sum()), 1),
        }
    )
    places = t["country"].value_counts().rename_axis("place").reset_index(name="n")
    sources = t.groupby(["source", "institution"], dropna=True).size().rename("n").reset_index()
    return Analysis(
        name="composition",
        tables={
            "by_period": _counts(per, t["source"], "source"),
            "processes": p,
            "process_timeline": timeline,
            "colour": _counts(per, t["colour"], "colour"),
            "photographers": photographers.head(top),
            "concentration": conc,
            "lorenz": lorenz,
            "places": places,
            "sources": sources,
        },
        notes={
            "by": by,
            "images": len(t),
            "undated_pct": round(100 * float(t["date_start"].isna().mean()), 1) if len(t) else None,
        },
    )


def representation(table: pd.DataFrame, *, by: str = "decade", attribute: str = "gender") -> Analysis:
    """Who is represented: makers by gender or nationality, overall and by group.

    Shares come with 95% Wilson confidence intervals. Unknown values are
    counted as ``"(unknown)"`` and their share is reported, because
    missingness is itself unevenly distributed across archives.
    """
    columns = {"gender": "photographer_gender", "nationality": "photographer_nationality"}
    if attribute not in columns:
        raise ValueError(f"attribute must be one of {', '.join(columns)}")
    t = conform(table)
    value = t[columns[attribute]].where(t[columns[attribute]].astype(str).str.strip() != "", None)

    def with_ci(group: pd.Series) -> pd.DataFrame:
        out = _counts(group, value, attribute)
        if out.empty:
            return out.assign(ci_low=[], ci_high=[])
        totals = out.groupby("group")["n"].transform("sum")
        ci = [wilson(int(n), int(tot)) for n, tot in zip(out["n"], totals, strict=True)]
        out["ci_low"] = [round(100 * a, 1) for a, _ in ci]
        out["ci_high"] = [round(100 * b, 1) for _, b in ci]
        return out

    overall = with_ci(pd.Series("all", index=t.index)).drop(columns="group")
    return Analysis(
        name=f"representation of {attribute} by {by}",
        tables={"overall": overall, "by_group": with_ci(_group(t, by))},
        notes={"missing_pct": round(100 * float(value.isna().mean()), 1) if len(t) else None},
    )


def openness(
    table: pd.DataFrame,
    *,
    by: str = "source",
    term: int = 70,
    anonymous_term: int = 120,
    year: int | None = None,
) -> Analysis:
    """How open a collection is, and the gap between public domain and open access.

    Tables: ``reuse`` (reuse categories by group), ``public_domain_gap``
    (images whose maker died more than ``term`` years ago, or that were made
    more than ``anonymous_term`` years ago when the maker is unknown, but are
    not marked open) and ``completeness`` (share of records with each key
    field, by source). The public domain rule is a rough screen, not legal
    advice: terms differ between countries and works.
    """
    t = conform(table)
    year = year or date.today().year
    likely = np.where(
        t["photographer_death"].notna(),
        t["photographer_death"] + term < year,
        t["date_end"].notna() & (t["date_end"] + anonymous_term < year),
    ).astype(bool)
    gap = []
    for src, idx in t.groupby("source").groups.items():
        lp = likely[t.index.get_indexer(idx)]
        reuse = t.loc[idx, "reuse"]
        gap.append(
            {
                "source": src,
                "images": len(idx),
                "likely_public_domain": int(lp.sum()),
                "marked_open": int((reuse == "open").sum()),
                "likely_public_domain_not_open": int((lp & (reuse != "open").to_numpy()).sum()),
            }
        )
    key_fields = [
        "photographer",
        "date_start",
        "process",
        "medium",
        "place_text",
        "country",
        "description",
        "subjects",
        "photographer_gender",
        "photographer_nationality",
        "image_url",
        "rights_text",
    ]

    def filled(s: pd.Series) -> float:
        return round(100 * float(s.notna().mean()), 1)

    completeness = t.groupby("source")[key_fields].agg(filled).reset_index()
    return Analysis(
        name=f"openness by {by}",
        tables={
            "reuse": _counts(_group(t, by), t["reuse"], "reuse"),
            "public_domain_gap": pd.DataFrame(gap),
            "completeness": completeness,
        },
        notes={
            "rule": f"death + {term} years, or creation + {anonymous_term} years if the maker is unknown, "
            f"before {year}"
        },
    )


DEFAULT_FEATURES = (
    "brightness",
    "contrast",
    "colourfulness",
    "saturation",
    "sharpness",
    "entropy",
    "edge_density",
    "symmetry_lr",
    "thirds_distance",
    "complexity",
)


def compare_features(
    table: pd.DataFrame,
    measures: pd.DataFrame,
    *,
    by: str = "decade",
    variables: tuple[str, ...] | list[str] = DEFAULT_FEATURES,
    ci: str = "t",
    min_n: int = 10,
    resamples: int = 2000,
    seed: int = 1,
) -> pd.DataFrame:
    """Summarise features by group, with means and 95% confidence intervals.

    Parameters
    ----------
    table, measures
        An image table and its measures (``features()``, ``qc()``...).
    by
        ``"decade"``, ``"year"``, any column of the table (such as
        ``"source"``, ``"process"`` or ``"photographer_gender"``) or a column
        of ``measures`` such as ``"colour_mode"``.
    variables
        Measures to summarise.
    ci
        ``"t"`` (Student's t) or
        ``"bootstrap"`` (percentile bootstrap of the mean). The bootstrap
        makes no assumption of normality and its interval stays within the
        values observed, so it suits small groups and bounded measures such
        as colourfulness or shares, where the t interval can go below zero.
    min_n
        Groups with fewer photographs are flagged in the column ``few`` and
        a warning is given: their intervals are wide and fragile.
    resamples, seed
        Bootstrap resamples and random seed, for reproducible intervals.

    Returns
    -------
    pandas.DataFrame
        One row per group and measure: ``n``, ``mean``, ``median``, ``sd``,
        ``ci_low``, ``ci_high`` and ``few``.

    """
    if ci not in ("t", "bootstrap"):
        raise ValueError("ci must be 't' or 'bootstrap'")
    rng = np.random.default_rng(seed)
    d = conform(table).merge(_text_id(measures), on="photo_id", how="inner", suffixes=("", "_m"))
    group = d[by] if by in measures.columns and by != "photo_id" else _group(d, by)
    rows = []
    for g in sorted(group.dropna().unique(), key=str):
        for v in [v for v in variables if v in measures.columns]:
            x = pd.to_numeric(d.loc[group == g, v], errors="coerce").dropna().to_numpy()
            if not len(x):
                continue
            n = len(x)
            sd = float(np.std(x, ddof=1)) if n > 1 else float("nan")
            if ci == "bootstrap" and n > 1:
                means = x[rng.integers(0, n, size=(resamples, n))].mean(axis=1)
                low, high = (float(q) for q in np.quantile(means, [0.025, 0.975]))
            else:
                tq = _t_quantile(0.975, n - 1) if n > 1 else float("nan")
                se = sd / math.sqrt(n) if n > 1 else float("nan")
                low, high = float(x.mean()) - tq * se, float(x.mean()) + tq * se
            rows.append(
                {
                    by: g,
                    "feature": v,
                    "n": n,
                    "mean": round(float(x.mean()), 4),
                    "median": round(float(np.median(x)), 4),
                    "sd": round(sd, 4),
                    "ci_low": round(low, 4),
                    "ci_high": round(high, 4),
                    "few": n < min_n,
                }
            )
    cols = [by, "feature", "n", "mean", "median", "sd", "ci_low", "ci_high", "few"]
    out = pd.DataFrame(rows, columns=cols)
    small = out.loc[out["few"], by].nunique() if len(out) else 0
    if small:
        import warnings

        warnings.warn(
            f"{small} groups have fewer than {min_n} photographs (column 'few'): "
            "their intervals are wide and fragile; consider grouping more broadly"
            + (" or ci='bootstrap'." if ci == "t" else "."),
            stacklevel=2,
        )
    return out


def _t_quantile(p: float, df: int) -> float:
    """Quantile of Student's t distribution (bisection on the regularised incomplete beta)."""
    if df <= 0:
        return float("nan")

    def cdf(t: float) -> float:
        x = df / (df + t * t)
        ib = _betainc(df / 2, 0.5, x)
        return 1 - 0.5 * ib if t >= 0 else 0.5 * ib

    lo, hi = 0.0, 1000.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _betainc(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta function (continued fraction, Numerical Recipes)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log(1 - x))
    if x > (a + 1) / (a + b + 2):
        return 1 - _betainc(b, a, 1 - x)
    f, c, d = 1.0, 1.0, 0.0
    for i in range(400):
        m = i // 2
        if i == 0:
            num = 1.0
        elif i % 2 == 0:
            num = m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m))
        else:
            num = -((a + m) * (a + b + m) * x) / ((a + 2 * m) * (a + 2 * m + 1))
        d = 1 + num * d
        d = 1 / (d if abs(d) > 1e-30 else 1e-30)
        c = 1 + num / (c if abs(c) > 1e-30 else 1e-30)
        f *= c * d
        if abs(1 - c * d) < 1e-12:
            break
    return front * (f - 1) / a


def analysis_table(
    table: pd.DataFrame, *measures: pd.DataFrame, include_record: bool = False
) -> pd.DataFrame:
    """Join records with tables of measures into one row per image, ready for statistics.

    Adds a ``decade`` column. The ``file`` column of measures and columns
    already present in the table are dropped from the measures.
    """
    out = conform(table)
    if not include_record:
        out = out.drop(columns="source_record")
    out["decade"] = decade(out)
    for m in measures:
        if "photo_id" not in m.columns:
            raise ValueError("Every table of measures must have a photo_id column.")
        keep = ["photo_id", *[c for c in m.columns if c not in out.columns and c != "file"]]
        out = out.merge(_text_id(m[keep]), on="photo_id", how="left", sort=False)
    return out
