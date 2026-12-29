"""From analysis to article: methods text, references, figures, plates and permissions.

- :func:`methods_text` drafts the data and methods paragraph of a paper from
  the table itself (sources, dates of retrieval, coverage, rights, sampling,
  reliability), in English or Spanish, with citation keys;
- :func:`bibliography` writes the BibTeX entries those keys refer to: the
  package, the methods used and one entry per collection;
- :func:`figure_style` and :func:`save_figure` give figures the sizes and
  resolution journals ask for;
- :func:`plate` composes a numbered plate of photographs with a credit line
  for each, and :func:`permissions` lists what must be cleared before the
  images are published;
- :func:`quarto_project` starts a reproducible paper (Quarto) wired to the
  package.

The text is a draft built from the data: read it, correct it and complete it
with what only the authors know (why these archives, what was left out).
"""

from __future__ import annotations

import hashlib
import json
import re
import textwrap
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from ._util import is_missing
from ._version import __version__
from .columns import excel_ready
from .images import REUSABLE, image_inputs

__all__ = [
    "METHOD_REFERENCES",
    "Plate",
    "bibliography",
    "credit_line",
    "figure_style",
    "methods_text",
    "permissions",
    "plate",
    "quarto_project",
    "save_figure",
]

METHOD_REFERENCES: dict[str, str] = {
    "image_archive": f"""@software{{image_archive,
  author = {{Sánchez-Núñez, Pablo}},
  title = {{image-archive: Images across digital archives: access, harmonisation, rights and analysis}},
  version = {{{__version__}}},
  year = {{2026}},
  doi = {{10.5281/zenodo.25274619}},
  url = {{https://pablosancheznunez.com/image-archive-py/}}
}}""",
    "krippendorff2004": """@book{krippendorff2004,
  author = {Krippendorff, Klaus},
  title = {Content Analysis: An Introduction to Its Methodology},
  edition = {2},
  publisher = {Sage},
  address = {Thousand Oaks, CA},
  year = {2004}
}""",
    "cohen1960": """@article{cohen1960,
  author = {Cohen, Jacob},
  title = {A Coefficient of Agreement for Nominal Scales},
  journal = {Educational and Psychological Measurement},
  volume = {20},
  number = {1},
  pages = {37--46},
  year = {1960},
  doi = {10.1177/001316446002000104}
}""",
    "radford2021": """@inproceedings{radford2021,
  author = {Radford, Alec and Kim, Jong Wook and Hallacy, Chris and Ramesh, Aditya and Goh, Gabriel and Agarwal, Sandhini and Sastry, Girish and Askell, Amanda and Mishkin, Pamela and Clark, Jack and Krueger, Gretchen and Sutskever, Ilya},
  title = {Learning Transferable Visual Models From Natural Language Supervision},
  booktitle = {Proceedings of the 38th International Conference on Machine Learning},
  series = {Proceedings of Machine Learning Research},
  volume = {139},
  pages = {8748--8763},
  year = {2021}
}""",
    "mann1945": """@article{mann1945,
  author = {Mann, Henry B.},
  title = {Nonparametric Tests Against Trend},
  journal = {Econometrica},
  volume = {13},
  number = {3},
  pages = {245--259},
  year = {1945},
  doi = {10.2307/1907187}
}""",
    "kendall1975": """@book{kendall1975,
  author = {Kendall, Maurice G.},
  title = {Rank Correlation Methods},
  edition = {4},
  publisher = {Charles Griffin},
  address = {London},
  year = {1975}
}""",
    "sen1968": """@article{sen1968,
  author = {Sen, Pranab Kumar},
  title = {Estimates of the Regression Coefficient Based on {Kendall's} Tau},
  journal = {Journal of the American Statistical Association},
  volume = {63},
  number = {324},
  pages = {1379--1389},
  year = {1968},
  doi = {10.1080/01621459.1968.10480934}
}""",
    "bai2003": """@article{bai2003,
  author = {Bai, Jushan and Perron, Pierre},
  title = {Computation and Analysis of Multiple Structural Change Models},
  journal = {Journal of Applied Econometrics},
  volume = {18},
  number = {1},
  pages = {1--22},
  year = {2003},
  doi = {10.1002/jae.659}
}""",
    "holm1979": """@article{holm1979,
  author = {Holm, Sture},
  title = {A Simple Sequentially Rejective Multiple Test Procedure},
  journal = {Scandinavian Journal of Statistics},
  volume = {6},
  number = {2},
  pages = {65--70},
  year = {1979}
}""",
    "benjamini1995": """@article{benjamini1995,
  author = {Benjamini, Yoav and Hochberg, Yosef},
  title = {Controlling the False Discovery Rate: A Practical and Powerful Approach to Multiple Testing},
  journal = {Journal of the Royal Statistical Society: Series B (Methodological)},
  volume = {57},
  number = {1},
  pages = {289--300},
  year = {1995},
  doi = {10.1111/j.2517-6161.1995.tb02031.x}
}""",
    "hedges1981": """@article{hedges1981,
  author = {Hedges, Larry V.},
  title = {Distribution Theory for {Glass's} Estimator of Effect Size and Related Estimators},
  journal = {Journal of Educational Statistics},
  volume = {6},
  number = {2},
  pages = {107--128},
  year = {1981},
  doi = {10.3102/10769986006002107}
}""",
    "bergsma2013": """@article{bergsma2013,
  author = {Bergsma, Wicher},
  title = {A Bias-Correction for {Cram\\'er's} V and {Tschuprow's} T},
  journal = {Journal of the Korean Statistical Society},
  volume = {42},
  number = {3},
  pages = {323--328},
  year = {2013},
  doi = {10.1016/j.jkss.2012.10.002}
}""",
    "cameron2015": """@article{cameron2015,
  author = {Cameron, A. Colin and Miller, Douglas L.},
  title = {A Practitioner's Guide to Cluster-Robust Inference},
  journal = {Journal of Human Resources},
  volume = {50},
  number = {2},
  pages = {317--372},
  year = {2015},
  doi = {10.3368/jhr.50.2.317}
}""",
    "seabold2010": """@inproceedings{seabold2010,
  author = {Seabold, Skipper and Perktold, Josef},
  title = {statsmodels: Econometric and Statistical Modeling with {Python}},
  booktitle = {Proceedings of the 9th Python in Science Conference},
  pages = {92--96},
  year = {2010},
  doi = {10.25080/Majora-92bf1922-011}
}""",
    "manovich2020": """@book{manovich2020,
  author = {Manovich, Lev},
  title = {Cultural Analytics},
  publisher = {MIT Press},
  address = {Cambridge, MA},
  year = {2020}
}""",
}

# what each analysis cites, for methods_text(uses=...)
USES: dict[str, tuple[str, ...]] = {
    "reliability": ("krippendorff2004", "cohen1960"),
    "clip": ("radford2021",),
    "trend": ("mann1945", "kendall1975", "sen1968"),
    "change_points": ("bai2003",),
    "multiple_tests": ("holm1979", "benjamini1995"),
    "effect_sizes": ("hedges1981", "bergsma2013"),
    "regression": ("cameron2015", "seabold2010"),
    "visualisation": ("manovich2020",),
}


# Methods text -----------------------------------------------------------------------------------


def _years(table: pd.DataFrame) -> pd.Series:
    col = table["date_start"] if "date_start" in table else pd.Series(dtype=object)
    found = col.astype(str).str.extract(r"(-?\d{4})", expand=False)
    return pd.to_numeric(found, errors="coerce")


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    if not s:  # a name in another script
        s = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
    return s[:40] or "collection"


def _collections(table: pd.DataFrame) -> pd.DataFrame:
    who = table["institution"] if "institution" in table else pd.Series(None, index=table.index)
    src = table["source"] if "source" in table else pd.Series(None, index=table.index)
    name = who.where(who.map(lambda v: not is_missing(v)), src).fillna("unknown").astype(str)
    out = []
    for n, g in table.groupby(name, sort=False):
        urls = g["url"].dropna().astype(str) if "url" in g else pd.Series(dtype=str)
        host = urlparse(urls.iloc[0]).netloc if len(urls) else ""
        dates = (
            g["retrieved_at"].dropna().astype(str).str[:10] if "retrieved_at" in g else pd.Series(dtype=str)
        )
        out.append(
            {
                "name": n,
                "key": "src_" + _slug(str(n)),
                "n": len(g),
                "sources": sorted(set(g["source"].dropna().astype(str))) if "source" in g else [],
                "host": host,
                "first": dates.min() if len(dates) else None,
                "last": dates.max() if len(dates) else None,
            }
        )
    cols = ["name", "key", "n", "sources", "host", "first", "last"]
    return (
        pd.DataFrame(out, columns=cols)
        .sort_values("n", ascending=False, kind="stable")
        .reset_index(drop=True)
    )


def _list(items: Sequence[str], conj: str) -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + f" {conj} " + items[-1]


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%" if x >= 0.01 or x == 0 else "<1%"


_TEXT: dict[str, dict[str, Any]] = {
    "en": {
        "and": "and",
        "corpus": "The corpus comprises {n:,} photographs from {k} {colls} ({detail}), retrieved {when} with image-archive {v} [@image_archive].",
        "coll1": "collection",
        "colln": "collections",
        "between": "between {a} and {b}",
        "on": "on {a}",
        "dates": "Their dates run from {a} to {b}; {p} of the records carry a date.",
        "nodates": "Few records carry a date.",
        "rights": "{p} of the images are openly reusable ({detail}).",
        "basis": " The remaining images were analysed in memory under the following legal basis, without keeping copies: {basis}.",
        "sample": "A stratified random sample of {n:,} photographs was drawn by {by} with {alloc} allocation (seed {seed}); estimates use design weights, the inverse of each unit's probability of inclusion.",
        "alloc": {"proportional": "proportional", "equal": "equal", "sqrt": "square-root"},
        "rel": "Agreement between {c} coders was measured with Krippendorff's alpha [@krippendorff2004] and Cohen's kappa [@cohen1960] on {u:,} photographs: {detail}.",
        "rel_note": " Variables with alpha below 0.667 should not be used to draw conclusions.",
    },
    "es": {
        "and": "y",
        "corpus": "El corpus reúne {n:,} fotografías de {k} {colls} ({detail}), recuperadas {when} con image-archive {v} [@image_archive].",
        "coll1": "colección",
        "colln": "colecciones",
        "between": "entre el {a} y el {b}",
        "on": "el {a}",
        "dates": "Sus fechas van de {a} a {b}; el {p} de los registros está fechado.",
        "nodates": "Pocos registros están fechados.",
        "rights": "El {p} de las imágenes es de reutilización abierta ({detail}).",
        "basis": " Las demás imágenes se analizaron en memoria, sin conservar copias, con la siguiente base jurídica: {basis}.",
        "sample": "Se extrajo una muestra aleatoria estratificada de {n:,} fotografías por {by} con asignación {alloc} (semilla {seed}); las estimaciones usan pesos de diseño, el inverso de la probabilidad de inclusión de cada unidad.",
        "alloc": {"proportional": "proporcional", "equal": "igual", "sqrt": "por raíz cuadrada"},
        "rel": "La concordancia entre {c} codificadores se midió con el alfa de Krippendorff [@krippendorff2004] y la kappa de Cohen [@cohen1960] sobre {u:,} fotografías: {detail}.",
        "rel_note": " Las variables con alfa inferior a 0,667 no deben usarse para extraer conclusiones.",
    },
}

_REUSE: dict[str, dict[str, str]] = {
    "en": {
        "open": "open",
        "attribution": "with attribution",
        "non_commercial": "non-commercial",
        "restricted": "restricted",
        "unknown": "unknown",
    },
    "es": {
        "open": "abiertas",
        "attribution": "con atribución",
        "non_commercial": "no comerciales",
        "restricted": "restringidas",
        "unknown": "desconocidas",
    },
}


def methods_text(
    table: pd.DataFrame,
    *,
    sample: pd.DataFrame | None = None,
    reliability: pd.DataFrame | None = None,
    language: str = "en",
    cite: str = "pandoc",
    width: int | None = None,
) -> str:
    """Draft the data and methods paragraphs of a paper from the table.

    Parameters
    ----------
    table
        The corpus (the whole collection studied).
    sample
        A sample from :func:`stratified_sample`, to describe the design.
    reliability
        The result of :func:`reliability`, to report agreement between coders.
    language
        ``en`` or ``es``.
    cite
        ``pandoc`` keeps citation keys such as ``[@image_archive]`` (resolved
        by Quarto or Pandoc with :func:`bibliography`); ``none`` drops them.
    width
        Wrap lines at this width.

    """
    if language not in _TEXT:
        raise ValueError("language must be 'en' or 'es'")
    if table.empty:
        raise ValueError("The table has no photographs to describe.")
    t = _TEXT[language]
    sep = "." if language == "en" else ","
    paras = []
    colls = _collections(table)
    detail = "; ".join(f"{r['name']}, {r['n']:,}" for _, r in colls.head(8).iterrows())
    if len(colls) > 8:
        detail += "; …"
    firsts, lasts = colls["first"].dropna(), colls["last"].dropna()
    if len(firsts):
        a, b = min(firsts), max(lasts)
        when = t["on"].format(a=a) if a == b else t["between"].format(a=a, b=b)
    else:
        when = ""
    corpus = t["corpus"].format(
        n=len(table),
        k=len(colls),
        colls=t["coll1"] if len(colls) == 1 else t["colln"],
        detail=detail,
        when=when,
        v=__version__,
    )
    years = _years(table)
    dated = years.notna().mean() if len(years) else 0
    if dated >= 0.05:
        dates = t["dates"].format(a=int(years.min()), b=int(years.max()), p=_pct(float(dated)))
    else:
        dates = t["nodates"]
    reuse = (
        table["reuse"].astype(object).fillna("unknown").astype(str)
        if "reuse" in table
        else pd.Series("unknown", index=table.index)
    )
    shares = reuse.value_counts(normalize=True)
    rights = t["rights"].format(
        p=_pct(float(reuse.isin(REUSABLE).mean())),
        detail=", ".join(
            f"{_REUSE[language].get(str(k), str(k))} {_pct(float(v))}" for k, v in shares.items()
        ),
    )
    bases = sorted(set(table["legal_basis"].dropna().astype(str))) if "legal_basis" in table else []
    if bases and not reuse.isin(REUSABLE).all():
        rights += t["basis"].format(basis="; ".join(bases))
    paras.append(" ".join([corpus.replace(" ()", ""), dates, rights]))
    design = sample.attrs.get("sampling") if sample is not None else None
    if design:
        by = _list([str(c) for c in design["by"]], t["and"])
        paras.append(
            t["sample"].format(
                n=design["n"],
                by=by,
                alloc=t["alloc"].get(design["allocation"], design["allocation"]),
                seed=design["seed"],
            )
        )
    if reliability is not None and len(reliability):
        parts = []
        for _, r in reliability.iterrows():
            if pd.isna(r["alpha"]):  # not computable: the coders share no photographs
                continue
            ci = ""
            if pd.notna(r.get("alpha_low")) and pd.notna(r.get("alpha_high")):
                ci = f" [{r['alpha_low']:.2f}, {r['alpha_high']:.2f}]"
            kappa = f", κ = {r['kappa']:.2f}" if pd.notna(r.get("kappa")) else ""
            parts.append(f"{r['variable']} α = {r['alpha']:.2f}{ci}" + kappa)
        text = t["rel"].format(
            c=int(reliability["coders"].max()), u=int(reliability["units"].max()), detail="; ".join(parts)
        )
        if (pd.to_numeric(reliability["alpha"], errors="coerce") < 0.667).any():
            text += t["rel_note"]
        if parts:
            paras.append(text)
    out = "\n\n".join(paras)
    if language == "es":
        out = re.sub(r"(?<=\d)(?<!\b0),(?=\d{3})", ".", out)  # 1,234 -> 1.234
        out = (
            re.sub(r"(?<=\d)(?<!\.\d)(?<!\.\d\d)\.(?=\d{2}\b)(?!\d+\.\d)", sep, out) if sep == "," else out
        )  # 0.81 -> 0,81
        out = out.replace("<1%", "<1 %")
    if cite == "none":
        out = re.sub(r"\s*\[@[^\]]+\]", "", out)
    if width:
        out = "\n\n".join(textwrap.fill(p, width) for p in out.split("\n\n"))
    return out


# References -----------------------------------------------------------------------------------


def _bib_escape(s: str) -> str:
    return s.replace("&", r"\&").replace("%", r"\%").replace("_", r"\_").replace("#", r"\#")


def bibliography(
    table: pd.DataFrame | None = None,
    *,
    uses: Sequence[str] = (),
    keys: Sequence[str] = (),
    file: str | Path | None = None,
) -> str:
    """Write BibTeX entries for the package, the methods used and the collections studied.

    Parameters
    ----------
    table
        The corpus: one ``@misc`` entry per collection (key ``src_<name>``),
        with the number of records and the dates of access.
    uses
        Analyses used, which add their references: ``reliability``, ``clip``,
        ``trend``, ``change_points``, ``multiple_tests``, ``effect_sizes``,
        ``regression``, ``visualisation``.
    keys
        Further keys from :data:`METHOD_REFERENCES`.
    file
        Write the entries to this ``.bib`` file.

    """
    wanted = ["image_archive"]
    for u in uses:
        if u not in USES:
            raise ValueError(f"Unknown use {u!r}; choose from {sorted(USES)}")
        wanted += USES[u]
    wanted += list(keys)
    entries = [METHOD_REFERENCES[k] for k in dict.fromkeys(wanted)]
    if table is not None:
        for _, c in _collections(table).iterrows():
            accessed = "" if is_missing(c["last"]) else c["last"]
            note = f"{c['n']:,} records retrieved with image-archive"
            if c["sources"]:
                note += f" (source: {', '.join(c['sources'])})"
            if accessed and c["first"] != c["last"]:
                note += f" between {c['first']} and {c['last']}"
            fields = [
                f"  title = {{{_bib_escape(str(c['name']))}: collection data}}",
                f"  author = {{{{{_bib_escape(str(c['name']))}}}}}",
                f"  note = {{{_bib_escape(note)}}}",
            ]
            if c["host"]:
                fields.append(f"  url = {{https://{c['host']}/}}")
            if accessed:
                fields.append(f"  urldate = {{{accessed}}}")
                fields.append(f"  year = {{{accessed[:4]}}}")
            entries.append("@misc{" + c["key"] + ",\n" + ",\n".join(fields) + "\n}")
    text = "\n\n".join(entries) + "\n"
    if file is not None:
        Path(file).parent.mkdir(parents=True, exist_ok=True)
        Path(file).write_text(text, "utf-8")
    return text


# Figures ---------------------------------------------------------------------------------------

_WIDTHS = {"single": 3.5, "one_half": 5.5, "double": 7.2}  # inches: common journal column widths


def figure_style(
    width: str | float = "single", *, ratio: float = 0.68, font_size: float = 8
) -> tuple[float, float]:
    """Set matplotlib for print and return a figure size in inches.

    ``width`` is ``single`` (one column, 89 mm), ``one_half`` (140 mm),
    ``double`` (two columns, 183 mm) or a number of inches. Fonts, lines and
    ticks are sized for that width; text stays editable in PDF and SVG.
    """
    import matplotlib as mpl

    w = _WIDTHS[width] if isinstance(width, str) else float(width)
    mpl.rcParams.update(
        {
            "figure.figsize": (w, w * ratio),
            "font.size": font_size,
            "axes.titlesize": font_size + 1,
            "axes.labelsize": font_size,
            "xtick.labelsize": font_size - 1,
            "ytick.labelsize": font_size - 1,
            "legend.fontsize": font_size - 1,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.linewidth": 0.6,
            "lines.linewidth": 1.2,
            "xtick.major.width": 0.6,
            "ytick.major.width": 0.6,
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.02,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )
    return (w, w * ratio)


def save_figure(
    fig: Any, path: str | Path, *, formats: Sequence[str] = ("pdf", "png"), dpi: int = 600
) -> list[Path]:
    """Save a figure in several formats (vector PDF or SVG for print, PNG or TIFF at ``dpi``)."""
    base = Path(path)
    base.parent.mkdir(parents=True, exist_ok=True)
    out = []
    for fmt in formats:
        # "figure_2.1" has no extension: ".1" is part of its name
        stem = base.stem if re.fullmatch(r"\.[A-Za-z]\w*", base.suffix) else base.name
        p = base.with_name(f"{stem}.{fmt.lstrip('.')}")
        fig.savefig(p, dpi=dpi)
        out.append(p)
    return out


# Plates and permissions ----------------------------------------------------------------------------


def _get(row: Any, col: str) -> str | None:
    v = row.get(col) if hasattr(row, "get") else None
    return None if is_missing(v) else str(v).strip()


def credit_line(row: Any) -> str:
    """Caption and credit for one photograph: title, maker, date; institution, accession; rights."""
    first = [x for x in (_get(row, "title"), _get(row, "photographer"), _get(row, "date_text")) if x]
    second = [x for x in (_get(row, "credit_line") or _get(row, "institution"), _get(row, "accession")) if x]
    rights = _get(row, "attribution_text") or _get(row, "rights_label") or _get(row, "rights_text")
    parts = [", ".join(first), ", ".join(second), rights or ""]
    text = ". ".join(p.rstrip(".") for p in parts if p)
    return text + "." if text else ""


@dataclass
class Plate:
    """A plate of photographs: the image, one caption per photograph and what must be cleared."""

    image: Image.Image
    captions: list[str]
    photo_ids: list[str]
    to_clear: list[str] = field(default_factory=list)

    def save(self, file: str | Path, *, dpi: int = 300) -> Path:
        """Save the plate and, beside it, its captions (``*_captions.txt``)."""
        path = Path(file)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.image.save(path, dpi=(dpi, dpi))
        lines = list(self.captions)
        if self.to_clear:
            lines += ["", "Permission needed before publication: " + ", ".join(self.to_clear)]
        path.with_name(path.stem + "_captions.txt").write_text("\n".join(lines) + "\n", "utf-8")
        return path


def _font(size: int) -> Any:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def plate(
    table: pd.DataFrame,
    *,
    columns: int = 3,
    side: int = 600,
    gap: int = 24,
    labels: str = "abcdefghijklmnopqrstuvwxyz",
    figure: str | int | None = None,
    legal_basis: str | None = None,
) -> Plate:
    """Compose a plate of photographs, each with a letter, and their captions with credits.

    Images are fitted whole (not cropped) in cells of ``side`` pixels. The
    captions (``Figure 3a. Title, photographer, date. Institution, accession.
    Rights.``) come from :func:`credit_line`. Images that are not open are
    drawn only with a ``legal_basis`` and are listed in ``to_clear``: a plate
    for a manuscript under review is research use, but publishing them needs
    the holder's permission (track it with :func:`permissions`).
    """
    allowed = dict(image_inputs(table, legal_basis=legal_basis, size=max(side, 800)))
    rows = [r for _, r in table.iterrows() if str(r["photo_id"]) in allowed]
    if not rows:
        raise ValueError("No image could be drawn (missing images, or not open and no legal_basis).")
    if len(rows) > len(labels):
        raise ValueError(f"At most {len(labels)} photographs per plate.")
    from .plots import _thumbnail

    images = {str(r["photo_id"]): _thumbnail(allowed[str(r["photo_id"])], side, square=False) for r in rows}
    # Small images are not blown up (they would print blurred): the cells shrink to the largest of them.
    side = min(side, max(max(im.size) for im in images.values()))
    n = len(rows)
    cols = min(columns, n)
    nrows = -(-n // cols)
    label_h = side // 12
    width = cols * side + (cols + 1) * gap
    height = nrows * (side + label_h) + (nrows + 1) * gap
    canvas = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    font = _font(max(12, label_h - 8))
    prefix = f"Figure {figure}" if figure is not None else ""
    captions, ids, to_clear = [], [], []
    for i, r in enumerate(rows):
        pid = str(r["photo_id"])
        im = images[pid]
        x0 = gap + (i % cols) * (side + gap)
        y0 = gap + (i // cols) * (side + label_h + gap)
        canvas.paste(im, (x0 + (side - im.width) // 2, y0 + (side - im.height) // 2))
        draw.text((x0, y0 + side + 4), labels[i], fill=(0, 0, 0), font=font)
        captions.append(f"{prefix}{labels[i]}. {credit_line(r)}".strip())
        ids.append(pid)
        if r.get("reuse") not in REUSABLE:
            to_clear.append(pid)
    return Plate(canvas, captions, ids, to_clear)


def permissions(table: pd.DataFrame, file: str | Path | None = None) -> pd.DataFrame:
    """List the photographs to publish and what each needs: a tracker to fill in while clearing rights.

    Open images need only the credit; images under attribution or
    non-commercial terms need the stated credit and a check of the
    publisher's terms; restricted or unknown ones need permission from the
    holder. Columns ``requested_on``, ``granted_on``, ``fee`` and ``notes``
    are left for the authors. Writes CSV or Excel when ``file`` is given.
    """
    need = {
        "open": "credit only",
        "attribution": "credit as stated",
        "non_commercial": "check the publisher's terms (non-commercial licence)",
    }
    rows = []
    for _, r in table.iterrows():
        reuse = _get(r, "reuse") or "unknown"
        rows.append(
            {
                "photo_id": r.get("photo_id"),
                "title": _get(r, "title"),
                "institution": _get(r, "institution"),
                "accession": _get(r, "accession"),
                "url": _get(r, "url"),
                "reuse": reuse,
                "rights": _get(r, "rights_label") or _get(r, "rights_text"),
                "rights_uri": _get(r, "rights_uri"),
                "request_url": _get(r, "request_url"),
                "credit": credit_line(r),
                "action": need.get(reuse, "request permission from the holder"),
                "status": "cleared" if reuse == "open" else "to do",
                "requested_on": None,
                "granted_on": None,
                "fee": None,
                "notes": None,
            }
        )
    out = pd.DataFrame(rows)
    if file is not None:
        path = Path(file)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() in (".xlsx", ".xls"):
            excel_ready(out).to_excel(path, index=False)
        else:
            out.to_csv(path, index=False, lineterminator="\n")
    return out


# Quarto -------------------------------------------------------------------------------------------

_QUARTO_YML = """project:
  type: default
  output-dir: _output

lang: {lang}
bibliography: references.bib
csl: https://www.zotero.org/styles/apa
format:
  html:
    toc: true
    embed-resources: true
  docx: default
  pdf:
    documentclass: article
execute:
  echo: false
  warning: false
  cache: true
"""

_PAPER = """---
title: {title}
author: {author}
date: today
abstract: |
  Write the abstract here.
---

```{{python}}
#| label: setup
import image_archive as ia
import pandas as pd

ia.configure(contact="{contact}", cache="cache")
corpus = pd.read_parquet("data/corpus.parquet") if __import__("pathlib").Path("data/corpus.parquet").exists() else ia.example()
ia.figure_style("single")
```

# Introduction

# Data and methods

```{{python}}
#| output: asis
print(ia.methods_text(corpus, language="{lang}"))
```

# Results

```{{python}}
#| label: fig-timeline
#| fig-cap: "Photographs by decade and process."
fig = ia.timeline(corpus).figure
```

# Discussion

# References {{.unnumbered}}

::: {{#refs}}
:::
"""


def quarto_project(
    folder: str | Path,
    *,
    title: str = "Untitled study",
    author: str = "Author",
    contact: str = "https://pablosancheznunez.com/image-archive-py/",
    language: str = "en",
    uses: Sequence[str] = (),
) -> Path:
    """Start a reproducible paper: a Quarto project that runs the analysis and cites it.

    Creates ``_quarto.yml``, ``paper.qmd`` (sections and code that drafts the
    methods text and a first figure), ``references.bib`` (from
    :func:`bibliography` with ``uses``) and empty ``data/`` and ``figures/``
    folders. Existing files are not overwritten. Render with ``quarto render``.
    """
    root = Path(folder)
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "figures").mkdir(exist_ok=True)
    files = {
        "_quarto.yml": _QUARTO_YML.format(lang=language),
        "paper.qmd": _PAPER.format(
            title=json.dumps(title, ensure_ascii=False),  # quoted as YAML asks
            author=json.dumps(author, ensure_ascii=False),
            contact=contact,
            lang=language,
        ),
        "references.bib": bibliography(uses=uses),
        ".gitignore": "_output/\n.quarto/\ncache/\n*_cache/\n",
    }
    for name, text in files.items():
        p = root / name
        if not p.exists():
            p.write_text(text, "utf-8")
    return root
