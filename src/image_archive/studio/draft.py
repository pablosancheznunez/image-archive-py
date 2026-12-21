"""The draft of a paper, in Word: method, results with tables and figures, limitations, references.

:func:`paper_draft` turns what was done in the studio into a ``.docx`` that a
researcher who does not program can open, correct and complete: the methods
text with its references, one subsection per result (a sentence that reports
it, an APA table and, when the table has a clear shape, a figure ready for a
journal), the limitations of each method and of these data, and a data
availability statement. :func:`figures` gives the figures on their own, as
300 dpi PNG and SVG. The writing itself is shared with the other studios
(:mod:`image_archive.paper`); this module says what each image-archive result is.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd

from ..analysis import Analysis
from ..paper import Result, figure_files, unique_headings, write_paper, zip_files
from .explain import EXPLAIN, PAPER_TABLES, functions_by_name, measure_for, summarise
from .methods import methods_text

__all__ = ["figures", "figures_zip", "paper_draft", "results_of"]

SOFTWARE = "image-archive studio"


def results_of(
    results: Mapping[str, Any],
    code: Sequence[str],
    lang: str = "en",
    headings: Mapping[str, str] | None = None,
) -> list[Result]:
    """Return the tables a paper shows, as :class:`~image_archive.paper.Result`, in order.

    A bundled result (:class:`~image_archive.Analysis`) gives the tables listed
    in :data:`~image_archive.studio.explain.PAPER_TABLES`; results with one row
    per image are summed up.
    """
    from .recipes import RECIPES

    i = 0 if lang == "es" else 1
    known = {s.name: s.heading[i] for r in RECIPES.values() for s in r.steps}
    known.update(headings or {})
    made_by = functions_by_name(code)
    out = []
    for name, value in results.items():
        fn = made_by.get(name, "")
        part = None
        if not fn:  # a table of a bundled result, kept by the studio as "<name>_<table>"
            owner = next((v for v in made_by if name.startswith(f"{v}_")), None)
            if owner:
                fn, part = made_by[owner], name[len(owner) + 1 :]
                name = owner
        if part is not None:
            titles = PAPER_TABLES.get(fn, {}).get(part)
            if titles is None:
                if fn in PAPER_TABLES:
                    continue  # a working table that the paper does not show
            else:
                heading = known.get(name) or (EXPLAIN[fn].get("title", lang) if fn in EXPLAIN else name)
                title = (
                    heading
                    if titles[i].lower() in heading.lower()
                    else f"{heading}: {titles[i][:1].lower()}{titles[i][1:]}"
                )
                limits = (
                    f"{EXPLAIN[fn].get('title', lang)}: {EXPLAIN[fn].get('limits', lang)}"
                    if fn in EXPLAIN
                    else ""
                )
                out.append(Result(f"{name}_{part}", title, value, measure_for(fn, part), limits))
                continue
        explain = EXPLAIN.get(fn)
        heading = known.get(name) or (
            explain.get("title", lang) if explain else name.replace("_", " ").capitalize()
        )
        limits = f"{explain.get('title', lang)}: {explain.get('limits', lang)}" if explain else ""
        if isinstance(value, Analysis):
            for part, titles in PAPER_TABLES.get(fn, {}).items():
                table = value.tables.get(part)
                if isinstance(table, pd.DataFrame | pd.Series):
                    part_title = titles[i]
                    title = (
                        heading
                        if part_title.lower() in heading.lower()
                        else f"{heading}: {part_title[:1].lower()}{part_title[1:]}"
                    )
                    out.append(Result(f"{name}_{part}", title, table, measure_for(fn, part), limits))
        elif isinstance(value, pd.DataFrame | pd.Series):
            out.append(Result(name, heading, summarise(fn, value), measure_for(fn), limits))
    return unique_headings(out)


def _data_note(lang: str) -> str:
    if lang == "es":
        return (
            "Los registros y las imágenes proceden de los archivos indicados en el método, con los derechos que cada uno "
            "declara. Las tablas de resultados (tables.xlsx), las referencias de las colecciones (references.bib) y el "
            "código en Python que reproduce el análisis (analysis.py), escrito por image-archive studio, se depositan en "
            "[repositorio, p. ej. Zenodo u OSF, con su DOI]. Las imágenes se enlazan en su archivo de origen."
        )
    return (
        "The records and images come from the archives given in the method, under the rights each one states. The "
        "results tables (tables.xlsx), the references of the collections (references.bib) and the Python code that "
        "reproduces the analysis (analysis.py), written by image-archive studio, are deposited at [repository, e.g. "
        "Zenodo or OSF, with its DOI]. The images are linked in their archive of origin."
    )


def paper_draft(
    results: Mapping[str, Any],
    code: Sequence[str],
    table: pd.DataFrame | None = None,
    *,
    lang: str = "en",
    title: str | None = None,
    question: str | None = None,
    headings: Mapping[str, str] | None = None,
) -> bytes:
    """Return the Word draft of a paper made from the studio's results, recorded code and catalogue ``table``."""
    return write_paper(
        results_of(results, code, lang, headings),
        methods_text(code, table, lang=lang),
        software=SOFTWARE,
        data_note=_data_note(lang),
        lang=lang,
        title=title,
        question=question,
    )


def figures(
    results: Mapping[str, Any],
    code: Sequence[str],
    lang: str = "en",
    headings: Mapping[str, str] | None = None,
) -> dict[str, bytes]:
    """Return ``{file name: bytes}``: a figure (300 dpi PNG and SVG) for each result table with a clear shape."""
    return figure_files(results_of(results, code, lang, headings), lang)


def figures_zip(results: Mapping[str, Any], code: Sequence[str], lang: str = "en") -> bytes:
    """Return the figures of :func:`figures` as a zip."""
    return zip_files(figures(results, code, lang))
