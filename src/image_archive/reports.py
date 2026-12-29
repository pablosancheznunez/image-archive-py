"""A self-contained HTML report of a collection, to read, share or attach to a paper."""

from __future__ import annotations

import base64
import html
import os
from datetime import date
from pathlib import Path

import pandas as pd

from ._util import is_missing
from .analysis import compare_features, composition, decade, openness, representation
from .images import REUSABLE
from .normalise import processes
from .places import fill_places

__all__ = ["report"]

_CSS = """
:root{--ink:#1d1d1b;--muted:#64625d;--bg:#faf9f6;--card:#fff;--line:#e5e2db;--accent:#7a4e1d;
--bar:#b9905a;--dot:#7a4e1d}
@media (prefers-color-scheme:dark){:root{--ink:#ecebe7;--muted:#aaa69e;--bg:#151412;--card:#1f1d1a;
--line:#35322d;
--accent:#e0b27a;--bar:#a37a45;--dot:#e0b27a}}
body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.55 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:1050px;margin:0 auto;padding:32px 16px 64px}
h1{font-family:Georgia,serif;font-weight:normal;margin:0 0 4px}
h2{margin:40px 0 12px;font-size:1.2em;color:var(--accent)}.muted{color:var(--muted)}
.stats{display:flex;flex-wrap:wrap;gap:12px;margin:20px 0}
.stat{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 16px;
min-width:120px}
.stat b{display:block;font-size:1.5em}.stat span{color:var(--muted);font-size:.9em}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.88em;background:var(--card)}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:600}
.chart{max-width:680px;display:block;margin:8px 0}
.chart .lab,.chart .val,.chart .tick{font-size:12px;fill:var(--ink)}
.chart .bar{fill:var(--bar)}.chart .span{stroke:var(--bar);stroke-width:3}
.chart .dot{fill:var(--dot)}
.sheet{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:6px}
figure img{width:100%;height:auto;display:block}
figcaption{font-size:.72em;color:var(--muted);margin-top:4px}
footer{margin-top:48px;color:var(--muted);font-size:.85em}
"""


def _e(x: object) -> str:
    return "" if is_missing(x) else html.escape(str(x))


def _table(df: pd.DataFrame | None, max_rows: int = 40) -> str:
    if df is None or df.empty:
        return '<p class="muted">No data.</p>'
    d = df.head(max_rows)
    head = "".join(f"<th>{_e(c)}</th>" for c in d.columns)
    body = "".join(
        "<tr>" + "".join(f"<td>{_e(v)}</td>" for v in row) + "</tr>" for row in d.itertuples(index=False)
    )
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def _bars(labels: list[str], values: list[float], unit: str = "") -> str:
    """Draw a horizontal bar chart as inline SVG."""
    if not values:
        return ""
    w, rowh, lab_w = 640, 22, 190
    top = max(max(values), 1)
    rows = []
    for i, (lab, v) in enumerate(zip(labels, values, strict=True)):
        bw = (w - lab_w - 60) * v / top
        y = i * rowh
        rows.append(
            f'<text x="{lab_w - 8}" y="{y + 15}" class="lab" text-anchor="end">{_e(lab)}</text>'
            f'<rect x="{lab_w}" y="{y + 4}" width="{bw:.1f}" height="{rowh - 8}" rx="2" class="bar"/>'
            f'<text x="{lab_w + bw + 6:.1f}" y="{y + 15}" class="val">{v:g}{unit}</text>'
        )
    return (
        f'<svg viewBox="0 0 {w} {len(values) * rowh + 4}" width="100%" role="img" class="chart">'
        + "".join(rows)
        + "</svg>"
    )


def _timeline(tl: pd.DataFrame) -> str:
    """Draw each process from its first to its last year, with a dot at the median."""
    tl = tl.dropna(subset=["first", "last"])
    if tl.empty:
        return ""
    w, lab_w, rowh = 640, 150, 22
    y0 = int(tl["first"].min() // 10 * 10)
    y1 = int(-(-tl["last"].max() // 10) * 10)

    def sx(y: float) -> float:
        return lab_w + (w - lab_w - 20) * (y - y0) / max(1, y1 - y0)

    names = processes().set_index("id")["en"]
    rows = []
    for i, r in enumerate(tl.to_dict("records")):
        y = i * rowh + 12
        label = names.get(r["process"], r["process"])
        rows.append(
            f'<text x="{lab_w - 8}" y="{y + 4}" class="lab" text-anchor="end">{_e(label)}</text>'
            f'<line x1="{sx(r["first"]):.1f}" x2="{sx(r["last"]):.1f}" y1="{y}" y2="{y}" class="span"/>'
            f'<circle cx="{sx(r["median"]):.1f}" cy="{y}" r="4" class="dot"/>'
        )
    step = 20 if y1 - y0 > 100 else 10
    axis = "".join(
        f'<text x="{sx(t):.1f}" y="{len(tl) * rowh + 16}" class="tick" text-anchor="middle">{t}</text>'
        for t in range(y0, y1 + 1, step)
    )
    return (
        f'<svg viewBox="0 0 {w} {len(tl) * rowh + 24}" width="100%" role="img" class="chart">'
        + "".join(rows)
        + axis
        + "</svg>"
    )


def report(
    table: pd.DataFrame,
    file: str | os.PathLike[str],
    *,
    features: pd.DataFrame | None = None,
    title: str = "Photographs across archives",
    contact_sheet: bool = True,
) -> Path:
    """Write a self-contained HTML report of a collection.

    Composition, processes over time, photographers, representation (with
    missing data shown, not hidden), places, openness and rights, metadata
    completeness and, if ``features`` are given, the visual features by
    decade, in one HTML file with no external resources. The contact sheet
    shows only images that can be reused and are held locally
    (``image_local``).

    Parameters
    ----------
    table
        An image table.
    file
        The HTML file to write.
    features
        The result of :func:`image_archive.features`, optional.
    title
        Title of the report.
    contact_sheet
        Include a contact sheet of reusable local images.

    Returns
    -------
    pathlib.Path
        The path of the report.

    """
    if table.empty:
        raise ValueError("The table has no photographs to report.")
    t = fill_places(table)
    comp = composition(t)
    opened = openness(t)
    gender = representation(t, by="source", attribute="gender")
    nationality = representation(t, by="source", attribute="nationality")
    n = len(t)

    decades = decade(t).value_counts().sort_index()
    procs = comp.processes[comp.processes["process"] != "(unrecognised)"].head(12)
    feats = ""
    if features is not None and not features.empty:
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # small groups are flagged in the table itself
            cmp = compare_features(
                t,
                features,
                by="decade",
                variables=["brightness", "contrast", "colourfulness", "sharpness", "entropy", "complexity"],
                ci="bootstrap",
            )
        modes = features["colour_mode"].value_counts() if "colour_mode" in features else pd.Series(dtype=int)
        feats = (
            "<h2>Visual features</h2>"
            '<p class="muted">Computed on copies reduced to the same size. '
            "They describe the digitised images, "
            "including the scanning and the mount, not only the original print.</p>"
            + _bars([str(i) for i in modes.index], [float(v) for v in modes.to_numpy()])
            + _table(cmp, 80)
        )
    sheet = ""
    if contact_sheet:
        cells = []
        for r in t.to_dict("records"):
            f = r["image_local"]
            if r["reuse"] not in REUSABLE or is_missing(f) or not Path(str(f)).exists():
                continue
            mime = "image/png" if str(f).lower().endswith(".png") else "image/jpeg"
            data = base64.b64encode(Path(str(f)).read_bytes()).decode()
            cells.append(
                f'<figure><img src="data:{mime};base64,{data}" alt="{_e(r["title"])}">'
                f"<figcaption>{_e(r['attribution_text'])}</figcaption></figure>"
            )
        if cells:
            sheet = (
                '<h2>Contact sheet</h2><p class="muted">Only images whose rights allow reuse are shown.</p>'
                '<div class="sheet">' + "".join(cells) + "</div>"
            )

    def stat(value: object, what: str) -> str:
        return f'<div class="stat"><b>{_e(value)}</b><span>{_e(what)}</span></div>'

    open_pct = round(100 * float((t["reuse"] == "open").mean()), 1) if n else 0.0
    parts = [
        "<!doctype html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{_e(title)}</title><style>{_CSS}</style></head><body><main>",
        f"<h1>{_e(title)}</h1>",
        '<div class="stats">',
        stat(n, "photographs"),
        stat(t["source"].nunique(), "sources"),
        stat(
            int(comp.concentration["makers"].iloc[0]) if not comp.concentration.empty else 0, "photographers"
        ),
        stat(f"{open_pct:g}%", "open for reuse"),
        stat(f"{comp.notes.get('undated_pct', 0):g}%", "undated"),
        "</div>",
        "<h2>Photographs by decade</h2>",
        _bars([str(i) for i in decades.index], [float(v) for v in decades.to_numpy()]),
        "<h2>Processes</h2>",
        _bars(
            [
                str(lab) if not is_missing(lab) else str(p)
                for p, lab in zip(procs["process"], procs["label"], strict=True)
            ],
            [float(v) for v in procs["n"]],
        ),
        "<h3>When each process appears</h3>",
        '<p class="muted">Line from the earliest to the latest dated photograph; '
        "the dot marks the median year.</p>",
        _timeline(comp.process_timeline),
        "<h2>Sources</h2>",
        _table(comp.sources),
        "<h2>Photographers</h2>",
        _table(comp.concentration),
        _table(comp.photographers),
        "<h2>Representation</h2>",
        f"<p>Gender unknown for {gender.notes.get('missing_pct', 0):g}% of photographs; "
        f"nationality unknown for {nationality.notes.get('missing_pct', 0):g}%. "
        "Missing data are shown, not hidden.</p>",
        "<h3>Gender</h3>",
        _table(gender.overall),
        "<h3>Nationality</h3>",
        _table(nationality.overall),
        "<h3>Places</h3>",
        _table(comp.places),
        _table(
            t["continent"].fillna("(unknown)").value_counts().rename_axis("continent").reset_index(name="n")
        ),
        "<h2>Openness and rights</h2>",
        _table(opened.reuse),
        f'<p class="muted">Public domain gap estimated with the rule: {_e(opened.notes.get("rule"))}. '
        "Not legal advice.</p>",
        _table(opened.public_domain_gap),
        "<h3>Metadata completeness (% of photographs with each field)</h3>",
        _table(opened.completeness),
        feats,
        sheet,
        f"<footer>Generated with image-archive on {date.today().isoformat()}. Each record keeps its source, "
        "how it was obtained and its rights.</footer>",
        "</main></body></html>",
    ]
    out = Path(file).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    return out.resolve()
