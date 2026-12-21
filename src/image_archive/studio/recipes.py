"""Ready questions: one click runs a whole study and returns its results pack.

A recipe is a research question and the analyses that answer it. Each step
is one line of Python, and that line is what runs: the code the studio
records and exports is the analysis itself. Steps whose columns the data
lack, or that fail on them, are skipped and said so. :func:`results_pack`
puts the answer in one zip: a report, every table in Excel, the code, a
draft of the methods section and its references in BibTeX.
"""

from __future__ import annotations

import io
import warnings
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from typing import Any

import pandas as pd

import image_archive as ia

from ..analysis import Analysis
from .exports import flat, script, to_excel
from .methods import BIBTEX_KEYS, METHODS, methods_text, used

__all__ = ["RECIPES", "Recipe", "Step", "results_pack", "run_recipe", "tables_of"]


@dataclass(frozen=True)
class Step:
    """One analysis: its line of code, the columns it needs and the heading of its table."""

    code: str
    needs: tuple[str, ...]
    heading: tuple[str, str]

    @property
    def name(self) -> str:
        """The variable the step assigns."""
        return self.code.split("=", 1)[0].strip()


@dataclass(frozen=True)
class Recipe:
    """A research question and the analyses that answer it."""

    id: str
    title: tuple[str, str]
    question: tuple[str, str]
    steps: tuple[Step, ...]


RECIPES: dict[str, Recipe] = {
    r.id: r
    for r in (
        Recipe(
            "reuse",
            ("¿Qué se puede reutilizar?", "What can be reused?"),
            (
                "¿Qué imágenes pueden reutilizarse libremente, cuáles deberían serlo ya y cuán completos son sus registros?",
                "Which images can be reused freely, which should be already, and how complete are their records?",
            ),
            (
                Step("openness = ia.openness(table)", ("reuse",), ("Reutilización por archivo", "Reuse per archive")),
                Step('rights = ia.diversity(table, "reuse", by="source")', ("reuse", "source"), ("Mezcla de derechos por archivo", "Mix of rights per archive")),
            ),
        ),
        Recipe(
            "representation",
            ("¿Quién y qué está representado?", "Who and what is represented?"),
            (
                "¿Quién hizo las fotografías, con qué técnicas, de qué lugares y sobre qué temas?",
                "Who made the photographs, with which techniques, of which places and on which themes?",
            ),
            (
                Step('gender = ia.representation(table, by="source", attribute="gender")', (), ("Género de los autores", "Gender of the makers")),
                Step('nationality = ia.representation(table, by="source", attribute="nationality")', (), ("Nacionalidad de los autores", "Nationality of the makers")),
                Step('processes = ia.diversity(table, "process", by="source")', ("process", "source"), ("Diversidad de procesos", "Diversity of processes")),
                Step('composition = ia.composition(table, by="source")', ("source",), ("Composición de la colección", "Composition of the collection")),
                Step("texts = ia.text(table)", (), ("Términos y temas de los textos", "Terms and themes of the texts")),
            ),
        ),
        Recipe(
            "visual",
            ("¿Cómo son las imágenes y cómo cambian?", "What are the images like, and how do they change?"),
            (
                "¿Cómo varían el tono, el color y la nitidez de las fotografías con el tiempo, y hay imágenes repetidas o defectuosas?",
                "How do the tone, colour and sharpness of the photographs vary over time, and are there repeated or faulty images?",
            ),
            (
                Step("table = table.assign(decade=ia.decade(table))", ("date_start",), ("Décadas", "Decades")),
                Step("features = ia.features(table)", (), ("Rasgos visuales", "Visual features")),
                Step("quality = ia.qc(table)", (), ("Control de calidad", "Quality control")),
                Step("duplicates = ia.duplicates(table)", (), ("Imágenes repetidas", "Repeated images")),
                Step('by_decade = ia.compare_features(table, features, by="decade", min_n=2)', ("date_start",), ("Rasgos visuales por década", "Visual features per decade")),
            ),
        ),
    )
}  # fmt: skip


def run_recipe(recipe: Recipe, table: pd.DataFrame) -> tuple[dict[str, Any], list[Step]]:
    """Run the steps of ``recipe`` that the data allow; return their results and the steps skipped."""
    space: dict[str, Any] = {"ia": ia, "table": table}
    results: dict[str, Any] = {}
    skipped: list[Step] = []
    for step in recipe.steps:
        if not all(c in space["table"].columns and space["table"][c].notna().any() for c in step.needs):
            skipped.append(step)
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # small groups: the tables say so themselves
                exec(step.code, space)  # the recipe's own constant code, never text from the user
        except Exception:  # a step that fails on these data is skipped, not fatal
            skipped.append(step)
            continue
        if step.name != "table":
            results[step.name] = space[step.name]
    return results, skipped


def tables_of(results: dict[str, Any]) -> dict[str, pd.DataFrame]:
    """Return every table of the results, opening each :class:`Analysis` into its tables."""
    out: dict[str, pd.DataFrame] = {}
    for name, value in results.items():
        if isinstance(value, Analysis):
            out.update({f"{name}_{k}": v for k, v in value.tables.items()})
        elif isinstance(value, pd.DataFrame | pd.Series):
            out[name] = flat(value)
    return out


_CSS = """
body{font-family:Georgia,serif;color:#3B2A20;background:#E9E7E3;max-width:980px;margin:2rem auto;padding:0 1rem;line-height:1.55}
h1{font-family:'Arial Narrow',Arial,sans-serif;font-stretch:condensed;font-size:2.2rem;margin-bottom:.2rem}
h2{font-family:'Arial Narrow',Arial,sans-serif;font-stretch:condensed;font-size:1.25rem;margin-top:2rem;padding:.3rem .7rem;background:#fff;border:1px solid #CFCAC2;display:inline-block}
h3{font-size:1rem;margin:.8rem 0 .2rem}table{border-collapse:collapse;font-size:.85rem;background:#fff;margin:.4rem 0}
td,th{border:1px solid #DDD8D0;padding:.25rem .5rem;text-align:left}th{background:#F3F1ED}.q{font-size:1.15rem;font-style:italic}.note{color:#6D6158;font-size:.9rem}
"""


def _md_to_html(text: str) -> str:
    out = []
    for block in text.strip().split("\n\n"):
        if block.startswith("## "):
            out.append(f"<h2>{escape(block[3:])}</h2>")
        elif block.startswith("- "):
            items = "".join(f"<li>{escape(x[2:])}</li>" for x in block.splitlines())
            out.append(f"<ul>{items}</ul>")
        else:
            out.append(f"<p>{escape(block)}</p>")
    return "\n".join(out)


def _number(x: float) -> str:
    return f"{x:,.3g}"


def _html_table(df: pd.DataFrame, es: bool) -> str:
    if len(df) == 0:
        return f'<p class="note">{"Nada que señalar con estos datos." if es else "Nothing to report with these data."}</p>'
    return flat(df).head(30).to_html(index=False, border=0, float_format=_number, na_rep="")


def results_pack(
    recipe: Recipe,
    table: pd.DataFrame,
    results: dict[str, Any],
    code: Sequence[str],
    *,
    lang: str = "en",
    skipped: Sequence[Step] = (),
    paper: bool = True,
) -> bytes:
    """Return the answer to a recipe as a zip: report, tables, code, methods, references and paper draft.

    ``code`` is the whole analysis as recorded (loading the data included), so
    that ``analysis.py`` runs on its own. With ``paper`` (and python-docx and
    matplotlib installed), the zip also holds ``paper.docx``, a Word draft of
    the paper, and its figures.
    """
    es = lang == "es"
    i = 0 if es else 1
    methods = methods_text(code, table, lang=lang)
    head = recipe.title[i]
    parts = [
        f"<h1>{escape(head)}</h1>",
        f'<p class="q">{escape(recipe.question[i])}</p>',
        f'<p class="note">{len(table):,} {"fotografías" if es else "photographs"}, '
        f"{datetime.now(timezone.utc):%Y-%m-%d}</p>",
    ]
    headings = {s.name: s.heading[i] for s in recipe.steps}
    for name, value in results.items():
        parts.append(f"<h2>{escape(headings.get(name, name))}</h2>")
        if isinstance(value, Analysis):
            for key, sub in value.tables.items():
                parts.append(f"<h3>{escape(key.replace('_', ' '))}</h3>{_html_table(sub, es)}")
        elif isinstance(value, pd.DataFrame | pd.Series):
            parts.append(_html_table(flat(value), es))
    if skipped:
        names = ", ".join(s.heading[i] for s in skipped)
        lead = "No se pudo calcular con estos datos" if es else "Could not be computed with these data"
        parts.append(f'<p class="note">{lead}: {escape(names)}.</p>')
    parts.append(_md_to_html(methods))
    html = (
        f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><title>{escape(head)}</title>'
        f"<style>{_CSS}</style></head><body>{''.join(parts)}</body></html>"
    )
    keys = [k for name in used(code) for k in METHODS[name][2] if k in BIBTEX_KEYS]
    readme = (
        "report.html: el informe. tables.xlsx: todas las tablas. analysis.py: el código que lo repite.\n"
        "methods.md: un borrador de la sección de métodos. references.bib: sus referencias y las colecciones.\n"
        if es
        else "report.html: the report. tables.xlsx: every table. analysis.py: the code that repeats it.\n"
        "methods.md: a draft of the methods section. references.bib: its references and the collections.\n"
    )
    draft = _paper(results, code, table, lang, recipe, headings) if paper else None
    if draft:
        readme += (
            "paper.docx: un borrador del artículo en Word, con tablas APA y figuras. figures/: las figuras (PNG y SVG).\n"
            if es
            else "paper.docx: a Word draft of the paper, with APA tables and figures. figures/: the figures (PNG and SVG).\n"
        )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("report.html", html)
        zf.writestr("tables.xlsx", to_excel(tables_of(results) or {"table": table}))
        zf.writestr("analysis.py", script(code))
        zf.writestr("methods.md", methods)
        zf.writestr("references.bib", ia.bibliography(table, keys=list(dict.fromkeys(keys))))
        if draft:
            zf.writestr("paper.docx", draft[0])
            for fname, data in draft[1].items():
                zf.writestr(f"figures/{fname}", data)
        zf.writestr("README.txt", readme)
    return buffer.getvalue()


def _paper(
    results: dict[str, Any],
    code: Sequence[str],
    table: pd.DataFrame,
    lang: str,
    recipe: Recipe,
    headings: dict[str, str],
) -> tuple[bytes, dict[str, bytes]] | None:
    """Return the Word draft and its figures, or None when python-docx or matplotlib is missing."""
    try:
        import docx  # noqa: F401
        import matplotlib  # noqa: F401
    except ImportError:
        return None
    from .draft import figures, paper_draft

    i = 0 if lang == "es" else 1
    doc = paper_draft(
        results, code, table, lang=lang, title=recipe.title[i], question=recipe.question[i], headings=headings
    )
    return doc, figures(results, code, lang, headings)
