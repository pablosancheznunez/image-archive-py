# Copied from contentcoding by its tools/sync.py: edit it there, not here.
"""Draft a paper from results: a Word document with APA tables, figures and sentences.

For researchers who do not program: the results of an analysis become the
draft of a paper's method and results sections. :class:`Draft` writes a Word
document (``.docx``) in the APA 7 style: numbered tables with horizontal
rules only, numbered figures with their titles, a hanging-indent reference
list. :func:`auto_figure` draws a publication figure (300 dpi PNG and SVG,
readable in black and white) from a results table, :func:`describe` writes
the sentence that reports it, and :func:`warnings` says when a result rests
on too few cases or an interval is too wide to conclude much.

Needs ``python-docx`` and ``matplotlib`` (the ``app`` extra).
"""

from __future__ import annotations

import io
import math
import numbers
import re
import zipfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any

import pandas as pd

__all__ = [
    "Draft",
    "Figure",
    "Measure",
    "Result",
    "auto_figure",
    "describe",
    "draft_note",
    "figure_files",
    "flow_figure",
    "fmt",
    "pct",
    "unique_headings",
    "warnings",
    "write_paper",
    "zip_files",
]

TIME = ("year", "publication_year", "decade", "month", "period", "date", "week")
VALUE = (
    "share", "rate", "proportion", "percent", "oa_rate", "mean", "median", "value", "n", "count",
    "works", "posts", "images", "photos", "frequency", "freq",
)  # fmt: skip
COUNT = ("n", "count", "works", "posts", "images", "photos", "n_works", "n_posts", "frequency", "freq")
LABEL = (
    "title",
    "name",
    "label",
    "display_name",
    "item",
    "source",
    "term",
    "category",
    "country",
    "platform",
)
_ID = re.compile(r"^(?:[A-Z]\d{4,}|https?://\S+|\d{5,})$")


@dataclass(frozen=True)
class Measure:
    """What to report from one kind of results table.

    ``value`` is the column to report and ``label`` the one that names each row;
    ``share`` says whether ``value`` is a proportion (0 to 1); ``low`` and
    ``high`` are its confidence interval. ``kind`` is ``"network"`` for edge
    lists (``source``, ``target``, ``weight``) and ``"clusters"`` for node
    memberships (``node``, ``cluster``). ``derive`` adds columns before
    reporting, e.g. the open share from counts. Left empty, each is guessed.
    """

    value: str | None = None
    label: str | None = None
    share: bool | None = None
    low: str | None = None
    high: str | None = None
    kind: str | None = None
    sentence: bool = True
    figure: bool = True
    derive: Callable[[pd.DataFrame], pd.DataFrame] | None = None
    words: tuple[str, str] | None = None  # how the sentence names ``value``, in Spanish and English


# -- numbers -----------------------------------------------------------------------------------


def fmt(x: Any, lang: str = "en", digits: int = 2) -> str:
    """Return a number written for a paper: thousands grouped, decimals as the language writes them."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    if isinstance(x, numbers.Integral) or (isinstance(x, numbers.Real) and float(x).is_integer()):
        text = f"{int(float(x)):,}"
    else:
        text = f"{float(x):,.{digits}f}"
    if lang == "es":
        text = text.replace(",", "\u2009").replace(".", ",")
        if len(text.split(",")[0].replace("\u2009", "").lstrip("-")) <= 4:
            text = text.replace("\u2009", "")  # RAE: no separator in four-digit numbers
    return text


def pct(x: float, lang: str = "en", digits: int = 1) -> str:
    """Return a proportion (0 to 1) as a percentage: ``62.5%``, or ``62,5 %`` in Spanish."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    number = f"{100 * float(x):.{digits}f}"
    if lang == "es":
        number = number.replace(".", ",")
    return f"{number}\u00a0%" if lang == "es" else f"{number}%"


def _pick(columns: Iterable[Any], names: Sequence[str]) -> str | None:
    lower = {str(c).lower(): c for c in columns}
    for name in names:
        if name in lower:
            return str(lower[name])
    return None


def _numeric(df: pd.DataFrame, skip: Iterable[str] = ()) -> list[str]:
    skip = {str(s) for s in skip}
    return [
        str(c)
        for c in df.columns
        if str(c) not in skip
        and pd.api.types.is_numeric_dtype(df[c])
        and not pd.api.types.is_bool_dtype(df[c])
    ]


def _is_interval(name: str) -> bool:
    n = name.lower()
    return any(n.endswith(s) for s in ("ci_low", "ci_high", "ci_lower", "ci_upper", "_lo", "_hi")) or n in (
        "lower", "upper", "low", "high",
    )  # fmt: skip


def _value_column(df: pd.DataFrame, skip: Iterable[str] = ()) -> str | None:
    numeric = [c for c in _numeric(df, skip) if not _is_interval(c)]
    if not numeric:
        return None
    return _pick(numeric, VALUE) or numeric[0]


def _texty(s: pd.Series) -> bool:
    return bool(s.dtype == object or pd.api.types.is_string_dtype(s))


def _label_column(df: pd.DataFrame, skip: Iterable[str] = ()) -> str | None:
    skip = {str(s) for s in skip}
    texts = [str(c) for c in df.columns if str(c) not in skip and _texty(df[c])]
    if not texts:
        return None
    readable = [c for c in texts if not df[c].dropna().astype(str).head(20).str.match(_ID).all()]
    return _pick(readable, LABEL) or (readable[0] if readable else texts[0])


def _interval(df: pd.DataFrame, value: str) -> tuple[str | None, str | None]:
    cols = {str(c).lower(): str(c) for c in df.columns}
    for lo, hi in (("ci_low", "ci_high"), ("ci_lower", "ci_upper"), ("lower", "upper"), ("low", "high")):
        if f"{value.lower()}_{lo}" in cols and f"{value.lower()}_{hi}" in cols:
            return cols[f"{value.lower()}_{lo}"], cols[f"{value.lower()}_{hi}"]
    for lo, hi in (("ci_low", "ci_high"), ("ci_lower", "ci_upper"), ("lower", "upper")):
        if lo in cols and hi in cols:
            return cols[lo], cols[hi]
    return None, None


def _is_share(s: pd.Series, flag: bool | None = None) -> bool:
    if flag is not None:
        return flag
    s = pd.to_numeric(s, errors="coerce").dropna()
    name = str(s.name).lower()
    return (
        len(s) > 0
        and bool(s.between(0, 1).all())
        and any(k in name for k in ("share", "rate", "prop", "percent", "pp_", "top_"))
    )


def _show(value: Any, share: bool, lang: str) -> str:
    return pct(value, lang) if share else fmt(value, lang)


def _flat(table: pd.DataFrame | pd.Series) -> pd.DataFrame:
    df = table.reset_index() if isinstance(table, pd.Series) else table
    if not isinstance(df.index, pd.RangeIndex):
        df = df.reset_index()
    return pd.DataFrame(df)


@dataclass
class _Shape:
    kind: str  # time, ranking, network, clusters
    df: pd.DataFrame
    value: str = ""
    label: str = ""
    time: str = ""
    share: bool = False
    low: str | None = None
    high: str | None = None
    words: tuple[str, str] | None = None

    def name(self, lang: str) -> str:
        if self.words:
            return self.words[0 if lang == "es" else 1]
        return self.value.replace("_", " ")

    def axis(self, lang: str) -> str:
        text = re.sub(r"^(la|el|los|las|the) ", "", self.name(lang))
        return text[:1].upper() + text[1:]


_TIME_WORDS = {"year": ("Año", "Year"), "publication_year": ("Año", "Year"), "decade": ("Década", "Decade"),
               "month": ("Mes", "Month"), "period": ("Periodo", "Period"), "date": ("Fecha", "Date"),
               "week": ("Semana", "Week")}  # fmt: skip


def _time_word(column: str, lang: str) -> str:
    pair = _TIME_WORDS.get(column.lower())
    return pair[0 if lang == "es" else 1] if pair else column.replace("_", " ").capitalize()


def _ticks(share: bool, lang: str) -> Any:
    from matplotlib.ticker import FuncFormatter

    def label(x: float, _pos: int) -> str:
        if share:
            return pct(x, lang, 0 if abs(100 * x - round(100 * x)) < 1e-9 else 1)
        return fmt(x, lang, 1 if abs(x - round(x)) > 1e-9 else 0)

    return FuncFormatter(label)


def _shape(table: pd.DataFrame | pd.Series, measure: Measure | None) -> _Shape | None:
    m = measure or Measure()
    df = _flat(table)
    if m.derive is not None and not df.empty:
        df = m.derive(df)
    if df.empty:
        return None
    cols = {str(c).lower() for c in df.columns}
    if m.kind == "network" or (m.kind is None and {"source", "target", "weight"} <= cols):
        return _Shape("network", df)
    if m.kind == "clusters" or (m.kind is None and {"node", "cluster"} <= cols and len(cols) <= 3):
        return _Shape("clusters", df)
    time = _pick(df.columns, TIME)
    if time is not None and df[time].nunique() < 2:
        time = None
    value = m.value if m.value in df.columns else _value_column(df, skip=[time] if time else [])
    if value is None:
        return None
    share = _is_share(df[value], m.share)
    low, high = (m.low, m.high) if m.low and m.high else _interval(df, value)
    if time is not None:
        return _Shape("time", df, value, "", time, share, low, high, m.words)
    label = m.label if m.label in df.columns else _label_column(df, skip=[value])
    if label is None:
        return None
    return _Shape("ranking", df, value, label, "", share, low, high, m.words)


def _when(x: Any) -> str:
    if isinstance(x, numbers.Real) and not isinstance(x, numbers.Integral) and float(x).is_integer():
        return str(int(float(x)))
    if isinstance(x, pd.Timestamp):
        if x.day == 1 and x.hour == 0 and x.minute == 0:
            return x.strftime("%Y-%m")
        return x.strftime("%Y-%m-%d")
    if isinstance(x, str) and re.fullmatch(r"\d{4}-\d{2}-01", x):
        return x[:7]
    return str(x)


def _short(x: Any, size: int = 60) -> str:
    text = " ".join(str(x).split())
    return text if len(text) <= size else text[: size - 1].rstrip() + "…"


def _join(items: list[str], es: bool) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + (" y " if es else " and ") + items[-1]


# -- sentences and warnings ---------------------------------------------------------------------


def describe(
    table: pd.DataFrame | pd.Series, heading: str, lang: str = "en", measure: Measure | None = None
) -> str | None:
    """Return one sentence (without the final full stop) that reports a results table, or ``None``.

    A table over time is reported by its first, last and highest values; a
    ranking by its first three rows; a network by its size and strongest
    links; clusters by their number and size.
    """
    if measure is not None and not measure.sentence:
        return None
    s = _shape(table, measure)
    if s is None:
        return None
    es = lang == "es"
    df = s.df
    if s.kind == "network":
        nodes = pd.unique(pd.concat([df["source"], df["target"]])).size
        top = df.sort_values("weight", ascending=False).head(3)
        links = _join([f"{a}–{b}" for a, b in zip(top["source"], top["target"], strict=True)], es)
        if es:
            return (
                f"{heading}: la red tiene {fmt(nodes, lang)} nodos y {fmt(len(df), lang)} vínculos; "
                f"los más fuertes son {links}"
            )
        return (
            f"{heading}: the network has {fmt(nodes, lang)} nodes and {fmt(len(df), lang)} links; "
            f"the strongest are {links}"
        )
    if s.kind == "clusters":
        sizes = df.groupby("cluster")["node"].size().sort_values(ascending=False)
        biggest = df[df["cluster"] == sizes.index[0]]["node"].astype(str).head(4).tolist()
        if es:
            return (
                f"{heading}: {fmt(len(sizes), lang)} grupos; el mayor reúne {fmt(int(sizes.iloc[0]), lang)} "
                f"elementos, entre ellos {_join(biggest, es)}"
            )
        return (
            f"{heading}: {fmt(len(sizes), lang)} clusters; the largest gathers "
            f"{fmt(int(sizes.iloc[0]), lang)} items, among them {_join(biggest, es)}"
        )
    label = s.name(lang)
    if s.kind == "time":
        d = df[[s.time, s.value]].dropna()
        if d[s.time].duplicated().any():
            d = pd.DataFrame(d.groupby(s.time, as_index=False)[s.value].agg("mean" if s.share else "sum"))
        d = d.sort_values(s.time)
        if len(d) < 2:
            return None
        d = d.reset_index(drop=True)
        at = [0, len(d) - 1, int(d[s.value].to_numpy().argmax())]
        a, b, c = (_show(d[s.value].iloc[i], s.share, lang) for i in at)
        t0, t1, tc = (_when(d[s.time].iloc[i]) for i in at)
        if es:
            text = f"{heading}: {label} pasó de {a} en {t0} a {b} en {t1}"
            return text + (f", con un máximo de {c} en {tc}" if tc not in (t0, t1) else "")
        text = f"{heading}: {label} went from {a} in {t0} to {b} in {t1}"
        return text + (f", peaking at {c} in {tc}" if tc not in (t0, t1) else "")
    d = df[[s.label, s.value]].dropna().sort_values(s.value, ascending=False)
    if not (d[s.value] != 0).any():  # nothing to rank: every value is zero
        return None
    if (d[s.value] > 0).any():
        d = d[d[s.value] > 0]  # a zero is not among the highest
    d = d.head(3)
    if d.empty:
        return None
    items = [f"{_short(row[s.label])} ({_show(row[s.value], s.share, lang)})" for _, row in d.iterrows()]
    plain = s.value.lower() in COUNT and not s.words
    if len(df) <= len(items):  # every row is named: no ranking to speak of
        return f"{heading}: {_join(items, es)}" + ("" if plain else f" ({label})")
    if es:
        what = "" if plain else f", por {label},"
        return f"{heading}: destacan{what} {_join(items, es)}, de {fmt(len(df), lang)} en total"
    what = "" if plain else f" by {label}"
    return f"{heading}: the highest{what} were {_join(items, es)}, of {fmt(len(df), lang)} in all"


def warnings(
    table: pd.DataFrame | pd.Series, lang: str = "en", *, min_n: int = 30, measure: Measure | None = None
) -> list[str]:
    """Return the cautions a reader of this table should know: few cases, wide intervals, missing values."""
    df = _flat(table)
    es = lang == "es"
    out: list[str] = []
    if df.empty:
        return ["No hay datos para este resultado." if es else "There are no data for this result."]
    s = _shape(df, measure)
    count = _pick(df.columns, COUNT)
    if count is not None and pd.api.types.is_numeric_dtype(df[count]) and (s is None or s.kind == "time"):
        small = int((df[count] < min_n).sum())
        if small:
            out.append(
                f"{small} de {len(df)} filas se basan en menos de {min_n} casos: tómalas como orientativas."
                if es
                else f"{small} of {len(df)} rows rest on fewer than {min_n} cases: read them as indicative."
            )
    if s is not None and s.low and s.high:
        lo = pd.to_numeric(s.df[s.low], errors="coerce")
        hi = pd.to_numeric(s.df[s.high], errors="coerce")
        scale = 0.2 if s.share or hi.max() <= 1 else 20
        wide = int((hi - lo > scale).sum())
        if wide:
            pts = "20 puntos" if es else "20 points"
            out.append(
                f"{wide} de {len(df)} intervalos de confianza son más anchos de {pts}: "
                "en esas filas los datos no permiten afirmar mucho."
                if es
                else f"{wide} of {len(df)} confidence intervals are wider than {pts}: "
                "in those rows the data say little."
            )
    for c in df.columns:
        missing = df[c].isna().mean()
        if missing > 0.3 and not _is_interval(str(c)):
            out.append(
                f"Falta el {pct(missing, lang, 0)} de los valores de «{c}»."
                if es
                else f"{pct(missing, lang, 0)} of the values of '{c}' are missing."
            )
    return out


# -- figures ------------------------------------------------------------------------------------


@dataclass
class Figure:
    """A figure for a paper: its title, a 300 dpi PNG, an SVG and an optional note."""

    title: str
    png: bytes
    svg: bytes
    note: str = ""


_MARKERS = ("o", "s", "^", "D", "v")
_LINES = ("-", "--", ":", "-.", "-")
_GREYS = ("#111111", "#555555", "#888888", "#333333", "#AAAAAA")


def _style(ax: Any) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(labelsize=8)
    ax.grid(axis="y", color="#DDDDDD", linewidth=0.6)
    ax.set_axisbelow(True)


def _save(fig: Any, title: str, note: str) -> Figure:
    import matplotlib.pyplot as plt

    png, svg = io.BytesIO(), io.BytesIO()
    fig.savefig(png, format="png", dpi=300, bbox_inches="tight")
    fig.savefig(svg, format="svg", bbox_inches="tight")
    plt.close(fig)
    return Figure(title, png.getvalue(), svg.getvalue(), note)


def flow_figure(
    steps: Sequence[tuple[str, int]],
    removed: Mapping[int, tuple[str, int]] | None = None,
    *,
    title: str = "",
    lang: str = "en",
    note: str = "",
) -> Figure:
    """Draw a flow diagram in the manner of PRISMA: how many records went in at each step and why some left.

    ``steps`` are ``(label, n)`` from top to bottom; ``removed[i]`` is the
    ``(reason, n)`` of the records that left between step ``i`` and the next,
    drawn to the side.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    removed = dict(removed or {})
    height = 1.25 * len(steps)
    fig, ax = plt.subplots(figsize=(6.5, max(2.5, height)))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, height)
    ax.axis("off")
    box = {"boxstyle": "square,pad=0.6", "facecolor": "white", "edgecolor": "#222222", "linewidth": 0.8}
    ys = [height - 0.6 - 1.25 * i for i in range(len(steps))]
    for i, (label, n) in enumerate(steps):
        ax.text(
            3.2,
            ys[i],
            f"{label}\n(n = {fmt(n, lang)})",
            ha="center",
            va="center",
            fontsize=8.5,
            bbox=box,
            wrap=True,
        )
        if i + 1 < len(steps):
            ax.annotate("", xy=(3.2, ys[i + 1] + 0.38), xytext=(3.2, ys[i] - 0.38),
                        arrowprops={"arrowstyle": "-|>", "color": "#222222", "linewidth": 0.8})  # fmt: skip
        if i in removed:
            reason, k = removed[i]
            middle = (ys[i] + ys[i + 1]) / 2 if i + 1 < len(steps) else ys[i] - 0.6
            side = f"{reason}\n(n = {fmt(k, lang)})"
            arrow = {"arrowstyle": "<|-", "color": "#222222", "linewidth": 0.8}
            ax.annotate(side, xy=(3.2, middle), xytext=(8.0, middle), ha="center", va="center", fontsize=8,
                        bbox=box, arrowprops=arrow)  # fmt: skip
    return _save(fig, title, note)


def auto_figure(
    table: pd.DataFrame | pd.Series, title: str, lang: str = "en", measure: Measure | None = None
) -> Figure | None:
    """Draw the figure a results table calls for, or return ``None`` if it has no clear shape.

    Over time: lines with markers (and a shaded confidence band when the table
    has one). A ranking: horizontal bars of the first 15 rows. Networks and
    cluster lists get no figure here (the studio draws them). Black and greys
    only, so the figure survives printing.
    """
    if measure is not None and not measure.figure:
        return None
    s = _shape(table, measure)
    if s is not None and s.kind == "ranking" and not (s.df[s.value].fillna(0) != 0).any():
        return None  # bars of zero say nothing
    if s is None or s.kind in ("network", "clusters"):
        return None
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    df, es = s.df, lang == "es"
    note = ""
    if s.kind == "time":
        group = _label_column(df, skip=[s.time, s.value])
        low, high = s.low, s.high
        if group is not None and 1 < df[group].nunique() <= 5:
            series = [(str(k), g) for k, g in df.groupby(group)]
            low = high = None
        else:
            if df[s.time].duplicated().any():
                df = pd.DataFrame(
                    df.groupby(s.time, as_index=False)[s.value].agg("mean" if s.share else "sum")
                )
                low = high = None
            series = [("", df)]
        fig, ax = plt.subplots(figsize=(6.5, 3.6))
        for i, (name, g) in enumerate(series):
            g = g.sort_values(s.time)
            ax.plot(g[s.time], g[s.value], marker=_MARKERS[i % 5], linestyle=_LINES[i % 5],
                    color=_GREYS[i % 5], markersize=3.5, linewidth=1.2, label=name or None)  # fmt: skip
            if low and high:
                ax.fill_between(g[s.time], g[low], g[high], color="#BBBBBB", alpha=0.45, linewidth=0)
                note = (
                    "La banda gris es el intervalo de confianza del 95 %."
                    if es
                    else ("The grey band is the 95% confidence interval.")
                )
        ax.set_xlabel(_time_word(s.time, lang), fontsize=9)
        ax.set_ylabel(s.axis(lang), fontsize=9)
        ax.yaxis.set_major_formatter(_ticks(s.share, lang))
        if len(series) > 1:
            ax.legend(fontsize=8, frameon=False)
        _style(ax)
        return _save(fig, title, note)
    d = df[[s.label, s.value]].dropna().sort_values(s.value, ascending=False).head(15).iloc[::-1]
    if d.empty:
        return None
    fig, ax = plt.subplots(figsize=(6.5, 0.28 * len(d) + 0.9))
    labels = [str(x) if len(str(x)) <= 45 else str(x)[:44] + "…" for x in d[s.label]]
    ax.barh(range(len(d)), d[s.value], color="#444444", height=0.65)
    ax.set_yticks(range(len(d)), labels)
    ax.set_xlabel(s.axis(lang), fontsize=9)
    ax.xaxis.set_major_formatter(_ticks(s.share, lang))
    _style(ax)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color="#DDDDDD", linewidth=0.6)
    if len(df) > 15:
        note = (
            f"Se muestran las 15 primeras de {fmt(len(df), lang)} filas."
            if es
            else (f"The first 15 of {fmt(len(df), lang)} rows are shown.")
        )
    return _save(fig, title, note)


# -- the Word document --------------------------------------------------------------------------


def _border(cell: Any, **edges: str) -> None:
    """Set the borders of one table cell, e.g. ``top="single"``; the others stay empty."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    pr = cell._tc.get_or_add_tcPr()
    borders = pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        pr.append(borders)
    for edge in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{edge}")
        style = edges.get(edge, "nil")
        el.set(qn("w:val"), style)
        if style != "nil":
            el.set(qn("w:sz"), "6")
            el.set(qn("w:color"), "000000")
        borders.append(el)


class Draft:
    """A paper in the making, written to Word in the APA 7 style.

    >>> d = Draft("Open access in Spanish universities", lang="en")
    >>> d.heading("Method"); d.paragraph("We downloaded ...")
    >>> d.table(frame, "Open access by year"); d.figure(auto_figure(frame, "Open access by year"))
    >>> data = d.to_docx()
    """

    def __init__(self, title: str, lang: str = "en", *, font: str = "Times New Roman") -> None:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt

        self.lang = lang
        self.doc = Document()
        normal = self.doc.styles["Normal"]
        normal.font.name = font
        normal.font.size = Pt(12)
        normal.paragraph_format.line_spacing = 2.0
        normal.paragraph_format.space_after = Pt(0)
        for level in (1, 2, 3):
            style = self.doc.styles[f"Heading {level}"]
            style.font.name = font
            style.font.size = Pt(12)
            style.font.bold = True
            style.font.italic = level == 3
            style.font.color.rgb = None
            style.paragraph_format.space_before = Pt(12)
            style.paragraph_format.space_after = Pt(0)
            style.paragraph_format.alignment = (
                WD_ALIGN_PARAGRAPH.CENTER if level == 1 else WD_ALIGN_PARAGRAPH.LEFT
            )
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(title)
        run.bold = True
        self.tables = 0
        self.figures = 0

    def heading(self, text: str, level: int = 1) -> None:
        """Add a section heading (level 1 centred, 2 flush left, 3 italic)."""
        self.doc.add_heading(text, level=level)

    def paragraph(self, text: str, *, italic: bool = False, indent: bool = True) -> None:
        """Add a paragraph; ``**bold**`` and ``*italic*`` marks are honoured."""
        from docx.shared import Inches

        p = self.doc.add_paragraph()
        if indent:
            p.paragraph_format.first_line_indent = Inches(0.5)
        for part in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text):
            if not part:
                continue
            if part.startswith("**"):
                p.add_run(part[2:-2]).bold = True
            elif part.startswith("*"):
                p.add_run(part[1:-1]).italic = True
            else:
                p.add_run(part).italic = italic

    def bullets(self, items: Iterable[str]) -> None:
        """Add a bulleted list."""
        for item in items:
            self.doc.add_paragraph(item, style="List Bullet")

    def references(self, items: Iterable[str]) -> None:
        """Add references with a hanging indent, as APA asks."""
        from docx.shared import Inches

        for item in items:
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.5)
            p.paragraph_format.first_line_indent = Inches(-0.5)
            for part in re.split(r"(\*[^*]+\*)", item):
                if part.startswith("*") and part.endswith("*") and len(part) > 2:
                    p.add_run(part[1:-1]).italic = True
                elif part:
                    p.add_run(part)

    def _caption(self, kind: str, number: int, title: str) -> None:
        from docx.shared import Pt

        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        p.add_run(f"{kind} {number}").bold = True
        p.paragraph_format.keep_with_next = True
        q = self.doc.add_paragraph()
        q.add_run(title).italic = True
        q.paragraph_format.keep_with_next = True

    def _note(self, note: str) -> None:
        if not note:
            return
        p = self.doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.0
        p.add_run("Nota. " if self.lang == "es" else "Note. ").italic = True
        p.add_run(note)

    def table(
        self, frame: pd.DataFrame | pd.Series, title: str, note: str = "", *, max_rows: int = 25
    ) -> int:
        """Add a numbered APA table (horizontal rules only); return its number."""
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt

        df = _flat(frame)
        if len(df) > max_rows:
            extra = (
                f"Se muestran las {max_rows} primeras de {fmt(len(df), self.lang)} filas; "
                "todas están en el Excel."
                if self.lang == "es"
                else f"The first {max_rows} of {fmt(len(df), self.lang)} rows are shown; "
                "all are in the Excel file."
            )
            note = f"{note} {extra}".strip()
            df = df.head(max_rows)
        df = df[[c for c in df.columns if not str(c).startswith("_")]].iloc[:, :8]
        self.tables += 1
        self._caption("Tabla" if self.lang == "es" else "Table", self.tables, title)
        t = self.doc.add_table(rows=len(df) + 1, cols=len(df.columns))
        numeric = {c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])}
        for j, c in enumerate(df.columns):
            cell = t.cell(0, j)
            cell.text = str(c).replace("_", " ")
            _border(cell, top="single", bottom="single")
            for i, value in enumerate(df[c], start=1):
                cell = t.cell(i, j)
                if isinstance(value, (list, tuple, set)):
                    text = "; ".join(map(str, value))
                elif c in numeric:
                    text = _show(value, _is_share(df[c]), self.lang) if value == value else "–"
                else:
                    text = "" if value is None or value != value else str(value)
                cell.text = text if len(text) <= 80 else text[:79] + "…"
                _border(cell, bottom="single" if i == len(df) else "nil")
                if c in numeric:
                    cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.line_spacing = 1.0
                    for run in p.runs:
                        run.font.size = Pt(10)
        self._note(note)
        return self.tables

    def figure(self, figure: Figure | None) -> int | None:
        """Add a numbered figure with its title and note; return its number."""
        from docx.shared import Inches

        if figure is None:
            return None
        self.figures += 1
        self._caption("Figura" if self.lang == "es" else "Figure", self.figures, figure.title)
        self.doc.add_picture(io.BytesIO(figure.png), width=Inches(6.0))
        self._note(figure.note)
        return self.figures

    def markdown(self, text: str, *, level: int = 1) -> None:
        """Add text written in simple Markdown: ``##`` headings, ``-`` lists, paragraphs.

        A section whose heading is *References* or *Referencias* is written
        with hanging indents.
        """
        refs = False
        for block in text.strip().split("\n\n"):
            block = block.strip()
            if block.startswith("#"):
                title = block.lstrip("#").strip()
                refs = title.lower() in ("references", "referencias", "bibliography", "bibliografía")
                self.heading(title, level)
            elif block.startswith("- "):
                items = [x[2:] for x in block.splitlines() if x.startswith("- ")]
                self.references(items) if refs else self.bullets(items)
            elif block:
                self.references([block]) if refs else self.paragraph(" ".join(block.splitlines()))

    def to_docx(self) -> bytes:
        """Return the document as the bytes of a ``.docx`` file."""
        out = io.BytesIO()
        self.doc.save(out)
        return out.getvalue()


def draft_note(software: str, lang: str = "en") -> str:
    """Return the line that opens a draft: what wrote it and that it needs a human reading."""
    day = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    if lang == "es":
        return (
            f"Borrador escrito por {software} el {day} a partir de tu análisis. Revisa cada frase, "
            "completa lo que solo tú sabes (pregunta, contexto, interpretación) y borra esta nota."
        )
    return (
        f"Draft written by {software} on {day} from your analysis. Check every sentence, add what only "
        "you know (question, context, interpretation) and delete this note."
    )


@dataclass(frozen=True)
class Result:
    """One result as the paper reports it: heading, table, what to report and the method's limits."""

    name: str
    heading: str
    table: pd.DataFrame | pd.Series
    measure: Measure | None = None
    limits: str = ""  # what the method cannot tell, said once per method


def _split_references(methods: str) -> tuple[str, str]:
    m = re.search(r"^## (Referencias|References)\s*$", methods, flags=re.M)
    if not m:
        return methods, ""
    return methods[: m.start()], methods[m.start() :]


def unique_headings(results: Sequence[Result]) -> list[Result]:
    """Add the result's name to headings that repeat, so each table has its own title."""
    titles = [r.heading for r in results]
    return [
        r if titles.count(r.heading) == 1 else replace(r, heading=f"{r.heading} ({r.name.replace('_', ' ')})")
        for r in results
    ]


def write_paper(
    results: Sequence[Result],
    methods: str,
    *,
    software: str,
    data_note: str,
    lang: str = "en",
    title: str | None = None,
    question: str | None = None,
) -> bytes:
    """Return a Word draft of a paper: introduction, methods, results, limitations, data and references.

    ``methods`` is the methods section in Markdown with its ``## References``;
    each result gets a sentence that reports it, an APA table and, when the
    table has a clear shape, a figure. ``data_note`` is the data and code
    availability statement.
    """
    es = lang == "es"
    d = Draft(title or ("Título del artículo" if es else "Title of the paper"), lang)
    d.paragraph(draft_note(software, lang), italic=True, indent=False)
    d.heading("Introducción" if es else "Introduction")
    ask = f" {question}" if question else ""
    d.paragraph(
        f"[Presenta aquí el problema y la pregunta de investigación.{ask}]"
        if es
        else f"[State the problem and the research question here.{ask}]"
    )
    body, references = _split_references(methods)
    d.markdown(body)
    d.heading("Resultados" if es else "Results")
    limits: list[str] = []
    seen: set[str] = set()
    for r in unique_headings(results):
        d.heading(r.heading, 2)
        table = _flat(r.table)
        if table.empty:
            d.paragraph(
                "No hubo nada que señalar con estos datos."
                if es
                else "There was nothing to report with these data."
            )
            continue
        sentence = describe(table, r.heading, lang, r.measure)
        figure = auto_figure(table, r.heading, lang, r.measure)
        refs = f"{'la Tabla' if es else 'Table'} {d.tables + 1}"
        if figure is not None:
            refs += f"{' y la Figura' if es else ' and Figure'} {d.figures + 1}"
        if sentence:
            d.paragraph(f"{sentence} ({'véase ' if es else 'see '}{refs}).")
        else:
            d.paragraph(f"{'Véase' if es else 'See'} {refs}.")
        d.table(table, r.heading)
        d.figure(figure)
        limits += [f"{r.heading}: {w}" for w in warnings(table, lang, measure=r.measure)]
        if r.limits and r.limits not in seen:
            seen.add(r.limits)
            limits.append(r.limits)
    if not results:
        d.paragraph(
            "[Aún no hay resultados: calcula algún análisis.]" if es else "[No results yet: run an analysis.]"
        )
    d.heading("Limitaciones" if es else "Limitations")
    d.paragraph(
        "[Revisa estas limitaciones, quédate con las que afectan a tus conclusiones y explícalas.]"
        if es
        else "[Review these limitations, keep those that affect your conclusions and explain them.]"
    )
    d.bullets(limits or ["–"])
    d.heading("Disponibilidad de los datos y del código" if es else "Data and code availability")
    d.paragraph(data_note)
    if references:
        d.markdown(references)
    return d.to_docx()


def figure_files(results: Sequence[Result], lang: str = "en") -> dict[str, bytes]:
    """Return ``{file name: bytes}``: a 300 dpi PNG and an SVG for each result with a clear shape."""
    out: dict[str, bytes] = {}
    k = 0
    for r in unique_headings(results):
        figure = auto_figure(_flat(r.table), r.heading, lang, r.measure)
        if figure is None:
            continue
        k += 1
        out[f"figure_{k:02d}_{r.name}.png"] = figure.png
        out[f"figure_{k:02d}_{r.name}.svg"] = figure.svg
    return out


def zip_files(files: dict[str, bytes]) -> bytes:
    """Return ``files`` as a zip."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buffer.getvalue()
