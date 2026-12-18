"""Charts of image-archive studio, in Altair; reuse rights keep their colours everywhere."""

from __future__ import annotations

import altair as alt
import pandas as pd

from .theme import REUSE_COLOURS

__all__ = ["bars", "by_decade", "reuse", "scatter"]


def by_decade(table: pd.DataFrame, colour: str = "process", *, y_title: str = "photographs") -> alt.Chart:
    """Photographs per decade, stacked by ``colour`` (process, source, reuse...)."""
    d = table.assign(_c=table[colour].fillna("?").astype(str))
    d = d.dropna(subset=["decade"]).groupby(["decade", "_c"]).size().rename("n").reset_index()
    return (
        alt.Chart(d)
        .mark_bar()
        .encode(
            x=alt.X(
                "decade:O", title=None, axis=alt.Axis(labelAngle=0 if d["decade"].nunique() < 14 else -45)
            ),
            y=alt.Y("n:Q", title=y_title),
            color=alt.Color("_c:N", title=None),
            tooltip=["decade", alt.Tooltip("_c:N", title=colour), "n"],
        )
        .properties(height=280)
    )


def reuse(
    table: pd.DataFrame,
    *,
    by: str = "source",
    x_title: str = "share",
    labels: dict[str, str] | None = None,
) -> alt.Chart:
    """Share of open, restricted and unknown reuse in each group; ``labels`` names them on the chart."""
    words = {k: k for k in REUSE_COLOURS} | (labels or {})
    kind = table["reuse"].where(table["reuse"].isin(list(REUSE_COLOURS)), "unknown")
    d = table.assign(reuse=kind.map(words))
    d = d.groupby([by, "reuse"]).size().rename("n").reset_index()
    present = set(d["reuse"])
    keys = [k for k in REUSE_COLOURS if words[k] in present]
    return (
        alt.Chart(d)
        .mark_bar()
        .encode(
            y=alt.Y(f"{by}:N", title=None),
            x=alt.X("n:Q", stack="normalize", title=x_title, axis=alt.Axis(format="%")),
            color=alt.Color(
                "reuse:N",
                title=None,
                scale=alt.Scale(domain=[words[k] for k in keys], range=[REUSE_COLOURS[k] for k in keys]),
            ),
            tooltip=[by, "reuse", "n"],
        )
        .properties(height=110 + 34 * d[by].nunique())
    )


def bars(table: pd.DataFrame, x: str, y: str, *, x_title: str | None = None) -> alt.Chart:
    """Horizontal bars, longest on top."""
    return (
        alt.Chart(table)
        .mark_bar()
        .encode(
            x=alt.X(f"{x}:Q", title=x_title if x_title is not None else x),
            y=alt.Y(f"{y}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
            tooltip=[y, x],
        )
        .properties(height=70 + 24 * len(table))
    )


def scatter(table: pd.DataFrame, x: str, y: str, colour: str = "process") -> alt.Chart:
    """One dot per photograph, coloured by ``colour``, with its title on hover."""
    d = table.assign(_c=table[colour].fillna("?").astype(str))
    return (
        alt.Chart(d)
        .mark_circle(size=90, opacity=0.8)
        .encode(
            x=alt.X(f"{x}:Q"),
            y=alt.Y(f"{y}:Q"),
            color=alt.Color("_c:N", title=None),
            tooltip=[
                "title",
                "photographer",
                "date_text",
                alt.Tooltip(f"{x}:Q", format=".2f"),
                alt.Tooltip(f"{y}:Q", format=".2f"),
            ],
        )
        .properties(height=320)
    )
