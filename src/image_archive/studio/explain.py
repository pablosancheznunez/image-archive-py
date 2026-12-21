"""What each result means, how to report it in a paper, and what to say about its limits.

For people who do not program and must write a paper: next to each table the
studio explains what it measures, gives a sentence to adapt for the results
section, and lists the limitations a reviewer will ask about. The same texts
go into the Word draft (:mod:`image_archive.studio.draft`).

Some results bundle several tables (an :class:`~image_archive.Analysis`); a
paper shows only those in :data:`PAPER_TABLES`. Results with one row per
image are summed up first (:data:`SUMMARY`).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import NamedTuple

import pandas as pd

from ..paper import Measure

__all__ = [
    "EXPLAIN",
    "MEASURE",
    "PAPER_TABLES",
    "SUMMARY",
    "Explanation",
    "function_of",
    "functions_by_name",
    "measure_for",
    "summarise",
]


class Explanation(NamedTuple):
    """Title, meaning, how to report and limits of one analysis, in Spanish and English."""

    title_es: str
    title_en: str
    what_es: str
    what_en: str
    report_es: str
    report_en: str
    limits_es: str
    limits_en: str

    def get(self, part: str, lang: str) -> str:
        """Return one part (``title``, ``what``, ``report``, ``limits``) in the language."""
        return getattr(self, f"{part}_{'es' if lang == 'es' else 'en'}")


_METADATA = ("Depende de lo que cada archivo catalogó y de cómo: los campos vacíos o con criterios distintos entre "
             "archivos sesgan la comparación.",
             "It depends on what each archive catalogued and how: empty fields, or fields filled with different "
             "criteria across archives, bias the comparison.")  # fmt: skip
_PIXELS = ("Se mide sobre la reproducción digital, no sobre el original: el escaneado, la compresión y el tamaño de "
           "la imagen descargada cambian los valores.",
           "It is measured on the digital reproduction, not the original: scanning, compression and the size of "
           "the downloaded image change the values.")  # fmt: skip

EXPLAIN: dict[str, Explanation] = {
    "openness": Explanation(
        "Reutilización", "Reuse",
        "Qué parte de cada archivo se puede reutilizar libremente, y qué obras deberían estar ya en dominio "
        "público aunque el archivo no lo indique.",
        "How much of each archive can be reused freely, and which works should already be in the public domain "
        "even though the archive does not say so.",
        "«El x % de las imágenes era de reutilización abierta; n obras probablemente en dominio público no lo "
        "estaban marcadas».",
        "\"x% of the images were open for reuse; n works likely in the public domain were not marked as open.\"",
        "La estimación de dominio público usa la regla general de 70 años y no las excepciones de cada país; no "
        "es asesoramiento jurídico. " + _METADATA[0],
        "The public domain estimate uses the general 70-year rule, not each country's exceptions; it is not "
        "legal advice. " + _METADATA[1],
    ),
    "diversity": Explanation(
        "Diversidad", "Diversity",
        "Cuántas categorías distintas hay y lo repartidas que están (número efectivo, Gini, peso de la mayor).",
        "How many different categories there are and how evenly they are spread (effective number, Gini, share "
        "of the largest).",
        "«La colección A tenía un número efectivo de k procesos, frente a m en B».",
        "\"Collection A had an effective number of k processes, against m in B.\"",
        "Con pocas imágenes la diversidad se subestima; compara colecciones de tamaño parecido. " + _METADATA[0],
        "With few images diversity is underestimated; compare collections of similar size. " + _METADATA[1],
    ),
    "representation": Explanation(
        "Representación", "Representation",
        "El reparto de los autores por género o nacionalidad, con intervalos de confianza.",
        "How the makers are distributed by gender or nationality, with confidence intervals.",
        "«Las mujeres fueron el x % de los autores identificados (IC 95 %: a–b)».",
        "\"Women were x% of the identified makers (95% CI: a–b).\"",
        "Muchos autores son desconocidos; los datos de Wikidata y ULAN son incompletos y reflejan sus propios "
        "sesgos. Informa de cuántos quedaron sin identificar.",
        "Many makers are unknown; Wikidata and ULAN data are incomplete and carry their own biases. Report how "
        "many could not be identified.",
    ),
    "composition": Explanation(
        "Composición de la colección", "Composition of the collection",
        "De qué está hecha la colección: periodos, procesos, color, autores, lugares, y cuánto se concentra en "
        "pocos autores.",
        "What the collection is made of: periods, processes, colour, makers, places, and how concentrated it is "
        "in a few makers.",
        "«El proceso más frecuente fue … (x %); el 10 % de los autores reúne el y % de las imágenes».",
        "\"The most frequent process was … (x%); the top 10% of makers account for y% of the images.\"",
        _METADATA[0],
        _METADATA[1],
    ),
    "text": Explanation(
        "Términos y temas de los textos", "Terms and themes of the texts",
        "Las palabras más frecuentes de títulos, pies y descripciones, y los temas de un diccionario.",
        "The most frequent words in titles, captions and descriptions, and dictionary themes.",
        "«Los términos más frecuentes fueron A, B y C; el tema más presente fue …».",
        "\"The most frequent terms were A, B and C; the most present theme was ….\"",
        "Los textos son los del catálogo, escritos en épocas y con criterios distintos; el diccionario solo "
        "encuentra las palabras que contiene.",
        "The texts are the catalogue's, written at different times and with different criteria; the dictionary "
        "only finds the words it contains.",
    ),
    "features": Explanation(
        "Rasgos visuales", "Visual features",
        "Brillo, contraste, saturación, colorido, nitidez y otros rasgos medidos en cada imagen.",
        "Brightness, contrast, saturation, colourfulness, sharpness and other features measured on each image.",
        "«El brillo medio fue … y el colorido medio …».",
        "\"Mean brightness was … and mean colourfulness ….\"",
        _PIXELS[0],
        _PIXELS[1],
    ),
    "qc": Explanation(
        "Control de calidad", "Quality control",
        "Qué imágenes están desenfocadas, movidas, subexpuestas o sobreexpuestas.",
        "Which images are blurred, shaken, underexposed or overexposed.",
        "«Se descartaron n imágenes desenfocadas o mal expuestas».",
        "\"n blurred or badly exposed images were excluded.\"",
        "Los umbrales son generales: una foto deliberadamente oscura o movida puede quedar señalada. "
        + _PIXELS[0],
        "The thresholds are general: a deliberately dark or blurred photograph may be flagged. " + _PIXELS[1],
    ),
    "duplicates": Explanation(
        "Imágenes repetidas", "Repeated images",
        "Pares de imágenes casi iguales, también entre archivos, aunque estén recortadas o giradas.",
        "Pairs of near-identical images, also across archives, even when cropped or rotated.",
        "«Se encontraron n pares de imágenes repetidas, que se contaron una sola vez».",
        "\"n pairs of repeated images were found and counted once.\"",
        "Dos tirajes distintos del mismo negativo aparecen como repetidos; revisa los pares antes de borrar.",
        "Two different prints of the same negative show as repeated; check the pairs before removing any.",
    ),
    "compare_features": Explanation(
        "Rasgos visuales por grupo", "Visual features per group",
        "La media de cada rasgo en cada grupo (por ejemplo, década), con su intervalo de confianza.",
        "The mean of each feature in each group (for example, decade), with its confidence interval.",
        "«El brillo medio pasó de … en los años 1920 a … en los 1960».",
        "\"Mean brightness went from … in the 1920s to … in the 1960s.\"",
        "Los grupos con pocas imágenes (marcados) dan medias inestables. " + _PIXELS[0],
        "Groups with few images (flagged) give unstable means. " + _PIXELS[1],
    ),
}  # fmt: skip

# The tables of each bundled result that a paper shows, with their titles.
PAPER_TABLES: dict[str, dict[str, tuple[str, str]]] = {
    "openness": {"reuse": ("Reutilización por archivo", "Reuse per archive"),
                 "public_domain_gap": ("Dominio público sin marcar", "Public domain not marked as open")},
    "representation": {"overall": ("En conjunto", "Overall"), "by_group": ("Por archivo", "Per archive")},
    "composition": {"processes": ("Procesos", "Processes"), "photographers": ("Autores", "Makers"),
                    "concentration": ("Concentración", "Concentration"), "places": ("Lugares", "Places")},
    "text": {"terms": ("Términos", "Terms"), "themes_by_group": ("Temas por archivo", "Themes per archive")},
}  # fmt: skip


def _means(df: pd.DataFrame) -> pd.DataFrame:
    numbers = [c for c in df.select_dtypes("number").columns if not c.endswith("_px")]
    return pd.DataFrame({
        "feature": [c.replace("_", " ") for c in numbers],
        "mean": [df[c].mean() for c in numbers],
        "median": [df[c].median() for c in numbers],
    })  # fmt: skip


def _flags(df: pd.DataFrame) -> pd.DataFrame:
    flags = [c for c in df.columns if df[c].dtype == bool]
    out = pd.DataFrame({
        "flag": [c.removeprefix("qc_").replace("_", " ") for c in flags],
        "images": [int(df[c].sum()) for c in flags],
        "share": [df[c].mean() for c in flags],
    })  # fmt: skip
    return out.sort_values("share", ascending=False, ignore_index=True)


def _from_percent(df: pd.DataFrame) -> pd.DataFrame:
    """Percentages (0-100) as shares (0-1), interval included, so the paper writes them as percentages."""
    out = df.assign(share=df["share_pct"] / 100)
    for c in ("ci_low", "ci_high"):
        if c in out:
            out[c] = out[c] / 100
    return out


# How each per-image result becomes the table a paper shows.
SUMMARY: dict[str, Callable[[pd.DataFrame], pd.DataFrame]] = {"features": _means, "qc": _flags}

# What the paper reports from each table: by function, or by "function:table" for bundled results.
MEASURE: dict[str, Measure] = {
    "openness:reuse": Measure(sentence=False, figure=False),
    "openness:public_domain_gap": Measure(value="likely_public_domain_not_open", label="source", words=("obras probablemente en dominio público sin marcar", "works likely in the public domain not marked as open")),
    "diversity": Measure(value="effective_number", label="source", share=False, words=("número efectivo de categorías", "effective number of categories")),
    "representation:overall": Measure(value="share", share=True, derive=_from_percent, words=("porcentaje de autores", "share of makers")),
    "representation:by_group": Measure(sentence=False, figure=False),
    "composition:processes": Measure(value="n", label="label"),
    "composition:photographers": Measure(value="n", label="photographer", words=("imágenes", "images")),
    "composition:concentration": Measure(sentence=False, figure=False),
    "composition:places": Measure(value="n", label="place", words=("imágenes", "images")),
    "text:terms": Measure(value="n", label="term", words=("apariciones", "occurrences")),
    "text:themes_by_group": Measure(sentence=False, figure=False),
    "features": Measure(value="mean", label="feature", sentence=False, figure=False),
    "qc": Measure(value="share", label="flag", share=True, words=("proporción de imágenes", "share of images")),
    "duplicates": Measure(sentence=False, figure=False),
    "compare_features": Measure(sentence=False, figure=False),
}  # fmt: skip


def measure_for(function: str | None, table: str | None = None) -> Measure | None:
    """Return what to report from ``table`` of a result of ``function``."""
    if function is None:
        return None
    return MEASURE.get(f"{function}:{table}") if table else MEASURE.get(function)


def summarise(function: str | None, table: pd.DataFrame | pd.Series) -> pd.DataFrame | pd.Series:
    """Return the table a paper shows for a result of ``function`` (the result itself when already summed up)."""
    make = SUMMARY.get(function or "")
    if make is None or not isinstance(table, pd.DataFrame) or table.empty:
        return table
    try:
        return make(table)
    except (KeyError, TypeError, ValueError):
        return table


_CALL = re.compile(r"^\s*(\w+)\s*=\s*ia\.([a-z_]+)\(")


def function_of(code: str) -> str | None:
    """Return the image-archive function a line of recorded code calls first, or ``None``."""
    m = re.search(r"\bia\.([a-z_]+)\(", code)
    return m.group(1) if m else None


def functions_by_name(code: Iterable[str]) -> dict[str, str]:
    """Return, for each variable the recorded code assigns, the function that made it."""
    out: dict[str, str] = {}
    for line in code:
        m = _CALL.match(line)
        if m:
            out[m.group(1)] = m.group(2)
    return out
